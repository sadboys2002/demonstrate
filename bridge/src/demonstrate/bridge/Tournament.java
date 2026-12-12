package demonstrate.bridge;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Random;
import java.util.Set;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonNull;
import com.google.gson.JsonObject;

import forge.deck.Deck;
import forge.deck.DeckGroup;
import forge.gamemodes.limited.LimitedDeckEvaluator;
import forge.localinstance.properties.ForgeConstants;

/**
 * The tournament after a draft (docs/draft-mode-plan.md, phase 5): you and the AI drafters play three Swiss rounds,
 * best-of-one. Each round pairs players with the same record who have not met yet (the first round across the table,
 * as at a real draft). Your match is a real game (Main's start with "draft": {"name","tournament":true}); the AI's
 * matches are decided at once by a coin flip weighted by Forge's deck ratings (LimitedDeckEvaluator, higher is
 * better): the deck rated a and the one rated b win a²:b².
 *
 * The tournament is kept beside the draft, in demonstrate.json in its folder (Forge's own files there are untouched),
 * so it can be left and picked up after a restart:
 *   {"landSet","tournament":{"rounds","seed","players":[{"seat","name"}...],"matches":[[{"a","b","winner"}...]...]}}
 * Seat 0 is me, 1 to 7 the AI drafters; "b" is null for a bye, "winner" null until played, -1 for a draw.
 *
 *   app -> engine: {"t":"draftTournament","name"[,"start":true][,"seed":N]}   the tournament's standings; "start"
 *                                              begins it if there is none yet (my deck must be saved)
 *   engine -> app: {"t":"draftStandings","name","tournament":null|{...}}       see standings(); also sent by itself
 *                                              when a tournament game ends
 *
 * Points: 3 for a win (a bye counts as one), 1 for a draw. Places by points, then the opponents' match-win
 * percentage (each at least a third, as tournaments count it), then seat.
 */
final class Tournament {
    private Tournament() {}

    private static final Gson GSON = new GsonBuilder().setPrettyPrinting().serializeNulls().create();

    /**
     * My tournament game being played: the draft, the round, and my opponent's name in the game (the winner is told
     * by name, and mine may be anything: "You", or an AI's name when one plays for me).
     */
    private record Pending(String name, int round, String opponent) {}
    private static volatile Pending pending;

    // ------------------------------------------------------------------ the file beside the draft

    static File file(DeckGroup g) {
        return new File(new File(ForgeConstants.DECK_DRAFT_DIR, g.getBestFileName()), "demonstrate.json");
    }

    static JsonObject meta(DeckGroup g) {
        File f = file(g);
        if (!f.exists()) {
            return new JsonObject();
        }
        try {
            return GSON.fromJson(Files.readString(f.toPath(), StandardCharsets.UTF_8), JsonObject.class);
        } catch (Exception ex) {
            System.err.println("[bridge] tournament: could not read " + f + ": " + ex);
            return new JsonObject();
        }
    }

    static void writeMeta(DeckGroup g, JsonObject meta) {
        File f = file(g);
        try {
            f.getParentFile().mkdirs();
            Files.writeString(f.toPath(), GSON.toJson(meta), StandardCharsets.UTF_8);
        } catch (Exception ex) {
            throw new IllegalStateException("could not save the tournament: " + ex, ex);
        }
    }

    // ------------------------------------------------------------------ commands

    static JsonObject command(JsonObject cmd) {
        DeckGroup g = Draft.group(cmd);
        JsonObject meta = meta(g);
        if (!meta.has("tournament") && cmd.has("start") && cmd.get("start").getAsBoolean()) {
            Draft.checkMyDeck(g);
            long seed = cmd.has("seed") ? cmd.get("seed").getAsLong() : System.nanoTime();
            meta.add("tournament", create(g, seed));
            writeMeta(g, meta);
            System.err.println("[bridge] tournament: " + g.getName() + ", " + (g.getAiDecks().size() + 1) + " players");
        }
        return message(g, meta);
    }

    static JsonObject message(DeckGroup g, JsonObject meta) {
        JsonObject o = new JsonObject();
        o.addProperty("t", "draftStandings");
        o.addProperty("name", g.getName());
        o.add("tournament", meta.has("tournament") ? standings(g, meta.getAsJsonObject("tournament")) : JsonNull.INSTANCE);
        return o;
    }

    private static JsonObject create(DeckGroup g, long seed) {
        JsonObject t = new JsonObject();
        int n = g.getAiDecks().size() + 1;
        t.addProperty("rounds", Math.min(3, n % 2 == 0 ? n - 1 : n));
        t.addProperty("seed", seed);
        JsonArray players = new JsonArray();
        for (int seat = 0; seat < n; seat++) {
            JsonObject p = new JsonObject();
            p.addProperty("seat", seat);
            p.addProperty("name", seat == 0 ? "You" : g.getAiDecks().get(seat - 1).getName());
            players.add(p);
        }
        t.add("players", players);
        t.add("matches", new JsonArray());
        advance(g, t);
        return t;
    }

    // ------------------------------------------------------------------ my games

    /** My opponent's seat this round, for Main's start; the game is then recorded when it ends. */
    static int myOpponent(DeckGroup g) {
        JsonObject meta = meta(g);
        if (!meta.has("tournament")) {
            throw new IllegalArgumentException("This draft has no tournament yet.");
        }
        JsonObject t = meta.getAsJsonObject("tournament");
        JsonArray rounds = t.getAsJsonArray("matches");
        if (finished(t)) {
            throw new IllegalArgumentException("The tournament is over.");
        }
        JsonObject m = mine(rounds.get(rounds.size() - 1).getAsJsonArray());
        if (m == null || m.get("b").isJsonNull()) {
            throw new IllegalArgumentException("You have no match to play this round.");
        }
        pending = new Pending(g.getName(), rounds.size(), null);
        int a = m.get("a").getAsInt(), b = m.get("b").getAsInt();
        return a == 0 ? b : a;
    }

    /** The name my opponent of the tournament game being started plays under (Main's start). */
    static void opponentIs(String name) {
        Pending p = pending;
        if (p != null) {
            pending = new Pending(p.name(), p.round(), name);
        }
    }

    /** A game that is not a tournament game started: whatever was pending is not recorded. */
    static void notATournamentGame() {
        pending = null;
    }

    /**
     * The game ended (BridgeGui.finishGame): if it was my tournament game, its result goes in, the round is
     * finished (the AI's matches decided) and the next one paired, and the app gets the new standings.
     * A game left before its end (quitMatch) records nothing: the match is still to be played.
     */
    static void gameOver(String winner) {
        Pending p = pending;
        pending = null;
        if (p == null || p.opponent() == null) {
            return;
        }
        Boolean iWon = winner == null ? null : !winner.equals(p.opponent());
        Draft.later(() -> {
            DeckGroup g = forge.model.FModel.getDecks().getDraft().get(p.name());
            if (g == null) {
                return;
            }
            JsonObject meta = meta(g);
            JsonObject t = meta.has("tournament") ? meta.getAsJsonObject("tournament") : null;
            if (t == null || t.getAsJsonArray("matches").size() != p.round() || finished(t)) {
                return;
            }
            JsonObject m = mine(t.getAsJsonArray("matches").get(p.round() - 1).getAsJsonArray());
            if (m == null || !m.get("winner").isJsonNull()) {
                return;
            }
            int other = m.get("a").getAsInt() == 0 ? m.get("b").getAsInt() : m.get("a").getAsInt();
            m.addProperty("winner", iWon == null ? -1 : iWon ? 0 : other);
            System.err.println("[bridge] tournament: round " + p.round() + " "
                    + (iWon == null ? "drawn" : iWon ? "won" : "lost") + " against seat " + other);
            advance(g, t);
            writeMeta(g, meta);
            Main.wire().send(message(g, meta));
        });
    }

    // ------------------------------------------------------------------ rounds

    private static boolean finished(JsonObject t) {
        JsonArray rounds = t.getAsJsonArray("matches");
        return rounds.size() == t.get("rounds").getAsInt() && roundDone(rounds.get(rounds.size() - 1).getAsJsonArray());
    }

    private static boolean roundDone(JsonArray round) {
        for (JsonElement e : round) {
            if (e.getAsJsonObject().get("winner").isJsonNull()) {
                return false;
            }
        }
        return true;
    }

    private static JsonObject mine(JsonArray round) {
        for (JsonElement e : round) {
            JsonObject m = e.getAsJsonObject();
            if (m.get("a").getAsInt() == 0 || (!m.get("b").isJsonNull() && m.get("b").getAsInt() == 0)) {
                return m;
            }
        }
        return null;
    }

    /**
     * Moves the tournament on as far as it goes without me: once my match of the round is in, the AI's are decided
     * and the next round paired; a round where I have a bye is finished at once.
     */
    private static void advance(DeckGroup g, JsonObject t) {
        JsonArray rounds = t.getAsJsonArray("matches");
        int total = t.get("rounds").getAsInt();
        while (true) {
            if (!rounds.isEmpty()) {
                JsonArray round = rounds.get(rounds.size() - 1).getAsJsonArray();
                JsonObject my = mine(round);
                if (my != null && my.get("winner").isJsonNull()) {
                    return; // my game first
                }
                decideAiMatches(g, t, rounds.size(), round);
                if (rounds.size() == total) {
                    return;
                }
            }
            rounds.add(pair(t, rounds.size() + 1));
        }
    }

    private static void decideAiMatches(DeckGroup g, JsonObject t, int roundNo, JsonArray round) {
        Random random = new Random(t.get("seed").getAsLong() * 31 + roundNo);
        for (JsonElement e : round) {
            JsonObject m = e.getAsJsonObject();
            if (!m.get("winner").isJsonNull()) {
                continue;
            }
            int a = m.get("a").getAsInt(), b = m.get("b").getAsInt();
            double va = rating(g, a), vb = rating(g, b);
            double pa = va <= 0 || vb <= 0 ? 0.5 : va * va / (va * va + vb * vb);
            m.addProperty("winner", random.nextDouble() < pa ? a : b);
        }
    }

    /** Forge's draft value of a deck (seat 0 is mine): the better its cards by the pick rankings, the higher. */
    static double rating(DeckGroup g, int seat) {
        Deck d = seat == 0 ? g.getHumanDeck() : g.getAiDecks().get(seat - 1);
        return LimitedDeckEvaluator.getDeckDraftValue(d);
    }

    /**
     * The pairings of a round. The first: across the table (seat i against i + n/2). Later ones: by points, each
     * against the next player down who is not a rematch (backtracking when the bottom of the table gets stuck);
     * players on the same points are taken in an order drawn from the seed. An odd player out gets a bye, the
     * lowest-placed one who hasn't had one.
     */
    private static JsonArray pair(JsonObject t, int roundNo) {
        int n = t.getAsJsonArray("players").size();
        List<int[]> pairs = new ArrayList<>();
        Integer bye = null;
        if (roundNo == 1) {
            int half = n / 2;
            for (int i = 0; i < half; i++) {
                pairs.add(new int[] {i, i + half});
            }
            if (n % 2 == 1) {
                bye = n - 1;
            }
        } else {
            List<Record> table = records(t);
            Random random = new Random(t.get("seed").getAsLong() * 17 + roundNo);
            List<Integer> shuffle = new ArrayList<>();
            for (int i = 0; i < n; i++) {
                shuffle.add(i);
            }
            java.util.Collections.shuffle(shuffle, random);
            List<Integer> order = new ArrayList<>(shuffle);
            order.sort(Comparator.comparingInt((Integer s) -> -table.get(s).points()));
            if (n % 2 == 1) {
                for (int i = order.size() - 1; i >= 0; i--) {
                    if (!table.get(order.get(i)).hadBye()) {
                        bye = order.remove(i);
                        break;
                    }
                }
                if (bye == null) {
                    bye = order.remove(order.size() - 1);
                }
            }
            Set<Long> met = new HashSet<>();
            for (JsonElement r : t.getAsJsonArray("matches")) {
                for (JsonElement e : r.getAsJsonArray()) {
                    JsonObject m = e.getAsJsonObject();
                    if (!m.get("b").isJsonNull()) {
                        met.add(key(m.get("a").getAsInt(), m.get("b").getAsInt()));
                    }
                }
            }
            if (!pairUp(order, met, pairs)) {
                pairs.clear();
                pairUp(order, new HashSet<>(), pairs); // no way around a rematch
            }
        }
        JsonArray round = new JsonArray();
        for (int[] p : pairs) {
            JsonObject m = new JsonObject();
            m.addProperty("a", p[0]);
            m.addProperty("b", p[1]);
            m.add("winner", JsonNull.INSTANCE);
            round.add(m);
        }
        if (bye != null) {
            JsonObject m = new JsonObject();
            m.addProperty("a", bye);
            m.add("b", JsonNull.INSTANCE);
            m.addProperty("winner", bye);
            round.add(m);
        }
        return round;
    }

    private static boolean pairUp(List<Integer> left, Set<Long> met, List<int[]> pairs) {
        if (left.isEmpty()) {
            return true;
        }
        int first = left.get(0);
        for (int i = 1; i < left.size(); i++) {
            int other = left.get(i);
            if (met.contains(key(first, other))) {
                continue;
            }
            List<Integer> rest = new ArrayList<>(left);
            rest.remove(i);
            rest.remove(0);
            pairs.add(new int[] {first, other});
            if (pairUp(rest, met, pairs)) {
                return true;
            }
            pairs.remove(pairs.size() - 1);
        }
        return false;
    }

    private static long key(int a, int b) {
        return Math.min(a, b) * 100L + Math.max(a, b);
    }

    // ------------------------------------------------------------------ standings

    private record Record(int wins, int losses, int draws, boolean hadBye, List<Integer> opponents) {
        int points() { return wins * 3 + draws; }
        double matchWin() {
            int played = wins + losses + draws;
            return played == 0 ? 0 : Math.max(1.0 / 3, (wins * 3 + draws) / (3.0 * played));
        }
    }

    private static List<Record> records(JsonObject t) {
        int n = t.getAsJsonArray("players").size();
        int[] w = new int[n], l = new int[n], d = new int[n];
        boolean[] bye = new boolean[n];
        List<List<Integer>> opp = new ArrayList<>();
        for (int i = 0; i < n; i++) {
            opp.add(new ArrayList<>());
        }
        for (JsonElement r : t.getAsJsonArray("matches")) {
            for (JsonElement e : r.getAsJsonArray()) {
                JsonObject m = e.getAsJsonObject();
                if (m.get("winner").isJsonNull()) {
                    continue;
                }
                int a = m.get("a").getAsInt(), win = m.get("winner").getAsInt();
                if (m.get("b").isJsonNull()) {
                    w[a]++;
                    bye[a] = true;
                    continue;
                }
                int b = m.get("b").getAsInt();
                opp.get(a).add(b);
                opp.get(b).add(a);
                if (win == -1) {
                    d[a]++;
                    d[b]++;
                } else {
                    w[win]++;
                    l[win == a ? b : a]++;
                }
            }
        }
        List<Record> out = new ArrayList<>();
        for (int i = 0; i < n; i++) {
            out.add(new Record(w[i], l[i], d[i], bye[i], opp.get(i)));
        }
        return out;
    }

    /**
     * What the app shows: {"rounds","round","finished","standings":[{"seat","name","colors","wins","losses","draws",
     * "points","place"}...] (in place order), "matches":[[{"a","b","aName","bName","winner"}...]...],
     * "next":{"seat","name","colors"}|null (my opponent this round), "me":{"wins","losses","draws","place"}}.
     */
    static JsonObject standings(DeckGroup g, JsonObject t) {
        List<Record> table = records(t);
        JsonArray players = t.getAsJsonArray("players");
        int n = players.size();
        List<Integer> order = new ArrayList<>();
        for (int i = 0; i < n; i++) {
            order.add(i);
        }
        Comparator<Integer> byPoints = Comparator.comparingInt((Integer s) -> -table.get(s).points());
        order.sort(byPoints.thenComparingDouble(s -> -opponentsMatchWin(table, s)).thenComparingInt(s -> s));
        JsonObject o = new JsonObject();
        JsonArray rounds = t.getAsJsonArray("matches");
        o.addProperty("rounds", t.get("rounds").getAsInt());
        o.addProperty("round", rounds.size());
        boolean over = finished(t);
        o.addProperty("finished", over);
        JsonArray st = new JsonArray();
        int[] place = new int[n];
        for (int i = 0; i < order.size(); i++) {
            int s = order.get(i);
            place[s] = i + 1;
            Record r = table.get(s);
            JsonObject p = new JsonObject();
            p.addProperty("seat", s);
            p.addProperty("name", players.get(s).getAsJsonObject().get("name").getAsString());
            p.addProperty("colors", colors(g, s));
            p.addProperty("wins", r.wins());
            p.addProperty("losses", r.losses());
            p.addProperty("draws", r.draws());
            p.addProperty("points", r.points());
            p.addProperty("place", i + 1);
            st.add(p);
        }
        o.add("standings", st);
        JsonArray ms = new JsonArray();
        for (JsonElement r : rounds) {
            JsonArray round = new JsonArray();
            for (JsonElement e : r.getAsJsonArray()) {
                JsonObject m = e.getAsJsonObject().deepCopy();
                m.addProperty("aName", players.get(m.get("a").getAsInt()).getAsJsonObject().get("name").getAsString());
                m.addProperty("bName", m.get("b").isJsonNull() ? "" : players.get(m.get("b").getAsInt()).getAsJsonObject().get("name").getAsString());
                round.add(m);
            }
            ms.add(round);
        }
        o.add("matches", ms);
        JsonObject next = null;
        if (!over && !rounds.isEmpty()) {
            JsonObject m = mine(rounds.get(rounds.size() - 1).getAsJsonArray());
            if (m != null && m.get("winner").isJsonNull()) {
                int s = m.get("a").getAsInt() == 0 ? m.get("b").getAsInt() : m.get("a").getAsInt();
                next = new JsonObject();
                next.addProperty("seat", s);
                next.addProperty("name", players.get(s).getAsJsonObject().get("name").getAsString());
                next.addProperty("colors", colors(g, s));
            }
        }
        o.add("next", next == null ? JsonNull.INSTANCE : next);
        JsonObject me = new JsonObject();
        me.addProperty("wins", table.get(0).wins());
        me.addProperty("losses", table.get(0).losses());
        me.addProperty("draws", table.get(0).draws());
        me.addProperty("place", place[0]);
        o.add("me", me);
        return o;
    }

    private static double opponentsMatchWin(List<Record> table, int seat) {
        List<Integer> opp = table.get(seat).opponents();
        if (opp.isEmpty()) {
            return 0;
        }
        double sum = 0;
        for (int s : opp) {
            sum += Math.max(1.0 / 3, table.get(s).matchWin());
        }
        return sum / opp.size();
    }

    private static String colors(DeckGroup g, int seat) {
        Deck d = seat == 0 ? g.getHumanDeck() : g.getAiDecks().get(seat - 1);
        List<forge.item.PaperCard> main = new ArrayList<>(d.getMain().toFlatList());
        main.removeIf(c -> c.getRules().getType().isLand());
        return Draft.colors(main);
    }
}
