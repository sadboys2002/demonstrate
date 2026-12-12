package demonstrate.bridge;

import java.util.List;
import java.util.function.Predicate;

import com.google.common.collect.Multiset;
import com.google.gson.JsonArray;
import com.google.gson.JsonObject;

import forge.card.MagicColor;
import forge.game.GameEntityView;
import forge.game.GameLogEntry;
import forge.game.GameView;
import forge.game.card.CardView;
import forge.game.card.CardView.CardStateView;
import forge.game.card.CounterType;
import forge.game.combat.CombatView;
import forge.game.player.PlayerView;
import forge.game.spellability.StackItemView;
import forge.game.zone.ZoneType;
import forge.util.collect.FCollection;

/** Turns Forge's view objects into the JSON the app renders. Only what the local player may see is written. */
final class StateWriter {
    private static final String[] MANA_NAMES = { "W", "U", "B", "R", "G", "C" };
    // the pool is keyed by mana type, where colorless is its own bit (ManaAtom.COLORLESS, 32) and not MagicColor's 0:
    // with MagicColor.COLORLESS here, colorless mana (Sol Ring, what Kruphix keeps) never reached the app
    private static final byte[] MANA_BYTES = { MagicColor.WHITE, MagicColor.BLUE, MagicColor.BLACK, MagicColor.RED,
            MagicColor.GREEN, (byte) forge.card.mana.ManaAtom.COLORLESS };

    private final Predicate<CardView> mayView;
    /** "Can't lose" and "can't win" log lines already sent in the current turn. */
    private final java.util.Set<String> saidThisTurn = new java.util.HashSet<>();
    private final java.util.Set<String> saidLastTurn = new java.util.HashSet<>();
    /** Stack lines of the run of repeats being read, with how often each has come, and how many were left out. */
    private final java.util.Map<String, Integer> run = new java.util.LinkedHashMap<>();
    private int runSkipped;
    /** The local player goes by "You" (the default name): stack texts are corrected for it, see youVerbs. */
    private boolean youNamed;
    /** Set while a trigger keeps coming back by itself: its run goes on across the moments the stack is empty. */
    boolean holdRun;
    /** How many different stack lines one run may hold: a lifegain turn has a line or two for each payoff on the table. */
    private static final int RUN_LINES = 8;
    private static final java.util.regex.Pattern LIFE_LINE = java.util.regex.Pattern.compile("(Life: .+) (-?\\d+) > (-?\\d+)");
    /** Life changes left out of the run: "Life: You" -> the total before the first and after the last. */
    private final java.util.Map<String, String[]> runLife = new java.util.LinkedHashMap<>();

    /** Closes the run of repeats: says how often each line was left out, and where the life totals ended up. */
    private void endRun(JsonArray log) {
        if (runSkipped > 0) {
            java.util.Map<String, Integer> left = new java.util.LinkedHashMap<>();
            run.forEach((line, n) -> { if (n > 3) left.put(line, n - 3); });
            if (new java.util.HashSet<>(left.values()).size() == 1) {
                note(log, "(the same " + (left.size() == 1 ? "line" : left.size() + " lines") + " "
                        + left.values().iterator().next() + " more times)");
            } else {
                left.forEach((line, n) -> note(log, "(" + n + " more times: " + line + ")"));
            }
            runLife.forEach((who, span) -> note(log, who + " " + span[0] + " > " + span[1]));
        }
        run.clear();
        runLife.clear();
        runSkipped = 0;
    }

    private static void note(JsonArray log, String text) {
        JsonObject more = new JsonObject();
        more.addProperty("type", "INFORMATION");
        more.addProperty("text", text);
        log.add(more);
    }

    StateWriter(Predicate<CardView> mayView) {
        this.mayView = mayView;
    }

    /**
     * An opponent's mana as it stood the last time the game was between two decisions. Forge's AI tries payments out on
     * the real pool and puts the mana back, and a snapshot taken in the middle showed 239, 199, 157 and 239 again for a
     * pool nobody had spent from. BridgeGui.Watch calls settle() on the game thread whenever the pools are what they
     * really are (a player gets priority, a spell is cast or has resolved, a step begins); opponents' pools are
     * written from that copy, the local player's from the live one.
     */
    private record Pool(int[] amounts, int persistent, String persistentTypes) { }
    private final java.util.Map<Integer, Pool> settled = new java.util.concurrent.ConcurrentHashMap<>();

    void settle(forge.game.Game game) {
        for (forge.game.player.Player p : game.getRegisteredPlayers()) {
            int[] amounts = new int[MANA_BYTES.length];
            for (int i = 0; i < MANA_BYTES.length; i++) {
                amounts[i] = p.getManaPool().getAmountOfColor(MANA_BYTES[i]);
            }
            int turn = 0;
            StringBuilder types = new StringBuilder();
            for (forge.game.mana.Mana m : p.getManaPool()) {
                if (m.isPersistentMana()) {
                    turn++;
                    String l = manaLetter(m.getColor());
                    if (types.indexOf(l) < 0) {
                        types.append(l);
                    }
                }
            }
            settled.put(p.getId(), new Pool(amounts, turn, types.toString()));
        }
    }

    /** Who put each card's spell or ability on the stack last, by card name: the one to name when it makes a player lose. */
    private final java.util.Map<String, Integer> lastUsedBy = new java.util.concurrent.ConcurrentHashMap<>();

    void usedBy(String cardName, int player) {
        lastUsedBy.put(cardName, player);
    }

    /** A new board: nothing known about the old one holds. */
    void forget() {
        settled.clear();
        lastUsedBy.clear();
    }

    private static final java.util.regex.Pattern YOU_VERB = java.util.regex.Pattern.compile("(^|[.:\\-] |\\n)You ([a-z]+s)\\b");
    private static final java.util.Set<String> NOT_VERBS = java.util.Set.of("as", "was", "this", "its", "always", "unless", "plus", "minus", "thus", "perhaps", "less");

    /**
     * Forge writes an effect's text around the player's name, and the local player is called "You": "You gets three
     * energy counters. You chooses a number." Where a sentence starts with "You", its verb loses the third person.
     */
    static String youVerbs(String s) {
        if (s == null || !s.contains("You ")) {
            return s;
        }
        java.util.regex.Matcher m = YOU_VERB.matcher(s);
        StringBuilder out = new StringBuilder();
        while (m.find()) {
            String verb = m.group(2);
            String fixed = NOT_VERBS.contains(verb) || verb.endsWith("ss") ? verb
                    : verb.equals("is") ? "are" : verb.equals("has") ? "have" : verb.equals("does") ? "do" : verb.equals("goes") ? "go"
                    : verb.endsWith("ies") ? verb.substring(0, verb.length() - 3) + "y"
                    : verb.matches(".*(ch|sh|x|zz)es") ? verb.substring(0, verb.length() - 2)
                    : verb.substring(0, verb.length() - 1);
            m.appendReplacement(out, java.util.regex.Matcher.quoteReplacement(m.group(1) + "You " + fixed));
        }
        m.appendTail(out);
        return out.toString();
    }

    JsonObject game(GameView gv, PlayerView me, int logFrom) {
        JsonObject o = new JsonObject();
        o.addProperty("turn", gv.getTurn());
        o.addProperty("phase", gv.getPhase() == null ? null : gv.getPhase().name());
        o.addProperty("activePlayer", gv.getPlayerTurn() == null ? null : gv.getPlayerTurn().getId());
        o.addProperty("me", me == null ? null : me.getId());
        o.addProperty("gameOver", gv.isGameOver());
        JsonObject planechase = planechase(gv.getGame(), me);
        if (planechase != null) {
            o.add("planechase", planechase);
        }

        JsonArray players = new JsonArray();
        if (gv.getPlayers() != null) {
            for (PlayerView p : gv.getPlayers()) {
                players.add(player(p, gv, me));
            }
        }
        o.add("players", players);

        JsonArray stack = new JsonArray();
        if (gv.getStack() != null) {
            for (StackItemView si : gv.getStack()) {
                stack.add(stackItem(si));
            }
        }
        o.add("stack", stack);
        o.add("combat", combat(gv.getCombat()));

        youNamed = me != null && "You".equals(me.getName());
        JsonArray log = new JsonArray();
        int logSize = logFrom;
        if (gv.getGameLog() != null) {
            // chronological; an undo can truncate the log, in which case resend from the new end
            List<GameLogEntry> all = gv.getGameLog().getAllEntries();
            logSize = all.size();
            for (int i = Math.min(logFrom, logSize); i < logSize; i++) {
                GameLogEntry e = all.get(i);
                if (e.message() != null && e.message().endsWith("has restored control over themself")) {
                    continue;   // Forge says this of every player as a game ends; it tells the reader nothing
                }
                // Forge logs "You can't lose the game" each time its state check is stopped by Platinum Angel and the
                // like: with a player at 0 life that is several lines per spell, 198 in two turns of one test game.
                // It is said once, and again only after a whole turn in which it did not come up.
                if (e.type() == forge.game.GameLogEntryType.TURN) {
                    saidLastTurn.clear();
                    saidLastTurn.addAll(saidThisTurn);
                    saidThisTurn.clear();
                } else if (e.type() == forge.game.GameLogEntryType.EFFECT_REPLACED && e.message() != null
                        // (the same for Kruphix and Horizon Stone, "If you would lose unspent mana, that mana becomes
                        // colorless instead": one line per step of every turn while mana floats; the name bar shows it)
                        && (e.message().contains("lose the game") || e.message().contains("win the game") || e.message().contains("lose unspent mana"))
                        && (!saidThisTurn.add(e.message()) || saidLastTurn.contains(e.message()))) {
                    continue;
                }
                // A trigger that keeps coming back (Transcendence beside Platinum Angel, 50 times before Forge calls the
                // draw) writes the same two lines each time; six creatures entering beside three Soul Wardens and an
                // Ajani's Pridemate write four lines eighteen times. Three of each stack line are shown, then a count
                // when the run stops. Life changes in between do not stop it: once lines are being left out they are
                // left out too, and come back as one line from the first total to the last.
                boolean stackLine = e.message() != null
                        && (e.type() == forge.game.GameLogEntryType.STACK_ADD || e.type() == forge.game.GameLogEntryType.STACK_RESOLVE);
                // (compared as shown: the raw line carries the id of the creature that entered)
                String shown = stackLine ? BridgeGui.tidy(e.message()) : null;
                if (stackLine && (run.containsKey(shown) || run.size() < RUN_LINES)) {
                    int seen = run.merge(shown, 1, Integer::sum);
                    if (seen > 3) {
                        runSkipped++;
                        continue;
                    }
                } else if (e.type() == forge.game.GameLogEntryType.LIFE && e.message() != null && runSkipped > 0
                        && LIFE_LINE.matcher(e.message()).matches()) {
                    java.util.regex.Matcher m = LIFE_LINE.matcher(e.message());
                    m.matches();
                    String[] span = runLife.computeIfAbsent(m.group(1), k -> new String[] {m.group(2), null});
                    span[1] = m.group(3);
                    continue;
                } else if (e.type() != forge.game.GameLogEntryType.LIFE || run.isEmpty()) {
                    endRun(log);
                    if (stackLine) {
                        run.put(shown, 1);
                    }
                }
                JsonObject le = new JsonObject();
                le.addProperty("type", e.type().name());
                le.addProperty("text", youNamed ? youVerbs(BridgeGui.tidy(e.message())) : BridgeGui.tidy(e.message()));
                log.add(le);
            }
        }
        if (!holdRun && (gv.getStack() == null || gv.getStack().isEmpty())) {
            endRun(log);   // the stack is empty: say now what was left out, not at the next line some turns later
        }
        o.add("log", log);
        o.addProperty("logSize", logSize);
        return o;
    }

    private JsonObject player(PlayerView p, GameView gv, PlayerView me) {
        JsonObject o = new JsonObject();
        o.addProperty("id", p.getId());
        o.addProperty("name", p.getName());
        o.addProperty("ai", p.isAI());
        o.addProperty("life", p.getLife());
        o.addProperty("lost", p.getHasLost());
        outcome(o, p, gv);
        o.add("shields", shields(p, gv));
        o.addProperty("hasPriority", p.getHasPriority());
        o.add("counters", counters(p));

        // an opponent's pool as it last stood between two decisions, not in the middle of the AI's trial payments
        Pool held = me != null && p.getId() != me.getId() ? settled.get(p.getId()) : null;
        JsonObject mana = new JsonObject();
        for (int i = 0; i < MANA_NAMES.length; i++) {
            int n = held != null ? held.amounts()[i] : p.getMana(MANA_BYTES[i]);
            if (n > 0) {
                mana.addProperty(MANA_NAMES[i], n);
            }
        }
        o.add("mana", mana);
        o.add("manaStays", manaStays(p, gv, held));

        o.addProperty("handCount", p.getZoneSize(ZoneType.Hand));
        o.addProperty("libraryCount", p.getZoneSize(ZoneType.Library));
        o.add("hand", cards(p.getHand(), true));
        o.add("battlefield", cards(p.getBattlefield(), false));
        o.add("graveyard", cards(p.getGraveyard(), false));
        o.add("exile", cards(p.getExile(), false));
        o.add("command", cards(p.getCommand(), false));

        JsonArray commanders = new JsonArray();
        List<CardView> cmds = p.getCommanders();
        if (cmds != null) {
            for (CardView c : cmds) {
                JsonObject co = new JsonObject();
                co.addProperty("id", c.getId());
                co.addProperty("name", c.getName());
                co.addProperty("casts", p.getCommanderCast(c));
                commanders.add(co);
            }
        }
        o.add("commanders", commanders);

        // Commander damage this player has taken, keyed by the dealing commander's card id.
        JsonObject dmg = new JsonObject();
        if (gv.getPlayers() != null) {
            for (PlayerView other : gv.getPlayers()) {
                List<CardView> oc = other.getCommanders();
                if (oc == null) {
                    continue;
                }
                for (CardView c : oc) {
                    int d = p.getCommanderDamage(c);
                    if (d > 0) {
                        dmg.addProperty(String.valueOf(c.getId()), d);
                    }
                }
            }
        }
        o.add("commanderDamage", dmg);
        return o;
    }

    /**
     * Why this player is out, or that they have won, as Forge recorded it:
     *   "lossReason": life | poison | commanderDamage | decking | conceded | effect | opponentWon | draw
     *   "lossSource": the card behind "effect" (it said "you lose the game") or "opponentWon" (it won the game for someone else)
     *   "lossSourceController": the id of the player whose card that was, when it is known
     *   "won": true, with "winSource" when a card won the game rather than being the last player left.
     * Nothing is added while the player is still playing.
     */
    private void outcome(JsonObject o, PlayerView p, GameView gv) {
        forge.game.Game game = gv.getGame();
        forge.game.player.Player model = game == null ? null : game.getPlayer(p);
        forge.game.player.PlayerOutcome out = model == null ? null : model.getOutcome();
        if (out == null) {
            return;
        }
        if (out.lossState == null) {
            o.addProperty("won", true);
            if (out.altWinSourceName != null) {
                o.addProperty("winSource", out.altWinSourceName);
            }
            return;
        }
        o.addProperty("lossReason", switch (out.lossState) {
            case LifeReachedZero -> "life";
            case Poisoned -> "poison";
            case CommanderDamage -> "commanderDamage";
            case Milled -> "decking";
            case Conceded -> "conceded";
            case SpellEffect -> "effect";
            case OpponentWon -> "opponentWon";
            case IntentionalDraw -> "draw";
        });
        if (out.loseConditionSpell != null) {
            o.addProperty("lossSource", out.loseConditionSpell);
            Integer whose = sourceController(game, out);
            if (whose != null) {
                o.addProperty("lossSourceController", whose);
            }
        }
    }

    /**
     * Whose card it was. Forge keeps the name only. A card that won the game belongs to the winner; one that said "you
     * lose the game" to whoever last put it or its ability on the stack, or, never having been on the stack, to
     * the one player who has a card of that name.
     */
    private Integer sourceController(forge.game.Game game, forge.game.player.PlayerOutcome out) {
        String name = out.loseConditionSpell;
        if (out.lossState == forge.game.player.GameLossReason.OpponentWon) {
            for (forge.game.player.Player other : game.getRegisteredPlayers()) {
                forge.game.player.PlayerOutcome theirs = other.getOutcome();
                if (theirs != null && theirs.lossState == null && name.equals(theirs.altWinSourceName)) {
                    return other.getId();
                }
            }
            return null;
        }
        Integer used = lastUsedBy.get(name);
        if (used != null) {
            return used;
        }
        try {
            java.util.Set<Integer> holders = new java.util.HashSet<>();
            for (forge.game.card.Card c : game.getCardsInGame()) {
                if (name.equals(c.getName()) && c.getController() != null) {
                    holders.add(c.getController().getId());
                }
            }
            return holders.size() == 1 ? holders.iterator().next() : null;
        } catch (RuntimeException ex) {
            return null;   // the game thread is moving cards: the next snapshot will have it
        }
    }

    /**
     * The cards that stand between this player and the end of their game, asked of Forge the way its own state check
     * asks: [{"kind", "source", "controller"}], where kind is
     *   cantLose   "you can't lose the game" (Platinum Angel; for an opponent of its controller, Abyssal Persecutor)
     *   zeroLife   "you don't lose the game for having 0 or less life" (Phyrexian Unlife)
     *   rescue     "if you would lose the game, instead ..." (Exquisite Archangel): it works once
     *   lifeFloor  "damage that would reduce your life total to less than 1 reduces it to 1 instead" (Worship)
     *   drawWins   with an empty library: this player's next draw wins the game (Jace, Wielder of Mysteries)
     *   cantWin    this player can't win the game (an opponent's Platinum Angel, their own Abyssal Persecutor)
     * "source" is the card to name: for a spell's or an emblem's lasting effect, the card it came from.
     * Empty for a player who is out and once the game is over.
     */
    /**
     * What keeps this player's unspent mana from emptying at the end of a step, asked of Forge the way its own pool
     * does (ManaPool.clearPool): [{"kind", "types", "source", "count"}], "types" being letters of W U B R G C.
     *   keep     a card says this mana is not lost (Upwelling: every type; Omnath, Locus of Mana: green)
     *   convert  a card turns mana that would be lost into the type in "types" (Kruphix, Horizon Stone: colorless)
     *   turn     "count" mana now in the pool stays until end of turn (Shizuko, Karn, Legacy Reforged, Tanuki Transplanter)
     */
    private JsonArray manaStays(PlayerView p, GameView gv, Pool held) {
        JsonArray a = new JsonArray();
        forge.game.Game game = gv.getGame();
        forge.game.player.Player pl = game == null ? null : game.getPlayer(p);
        if (pl == null || gv.isGameOver() || pl.getOutcome() != null) {
            return a;
        }
        try {
            for (forge.game.card.Card c : game.getCardsIn(ZoneType.STATIC_ABILITIES_SOURCE_ZONES)) {
                for (forge.game.staticability.StaticAbility st : c.getStaticAbilities()) {
                    if (st.checkConditions(forge.game.staticability.StaticAbilityMode.UnspentMana) && st.matchesValidParam("ValidPlayer", pl)) {
                        manaStay(a, "keep", st.hasParam("ManaType") ? manaLetter(MagicColor.fromName(st.getParam("ManaType"))) : "WUBRGC", c, 0);
                    }
                }
            }
            for (forge.game.replacement.ReplacementEffect re : game.getReplacementHandler().getReplacementList(
                    forge.game.replacement.ReplacementType.LoseMana, forge.game.ability.AbilityKey.mapFromAffected(pl),
                    forge.game.replacement.ReplacementLayer.Other)) {
                manaStay(a, "convert", "C", re.getHostCard(), 0);
            }
            int turn = held != null ? held.persistent() : 0;
            StringBuilder types = new StringBuilder(held != null ? held.persistentTypes() : "");
            for (forge.game.mana.Mana m : held != null ? List.<forge.game.mana.Mana>of() : pl.getManaPool()) {
                if (m.isPersistentMana()) {
                    turn++;
                    String l = manaLetter(m.getColor());
                    if (types.indexOf(l) < 0) {
                        types.append(l);
                    }
                }
            }
            if (turn > 0) {
                manaStay(a, "turn", types.toString(), null, turn);
            }
        } catch (RuntimeException ex) {
            // the pool changed under us on the game thread: the next snapshot will have it
        }
        return a;
    }

    private static String manaLetter(byte type) {
        for (int i = 0; i < MANA_BYTES.length; i++) {
            if (MANA_BYTES[i] == type) {
                return MANA_NAMES[i];
            }
        }
        return "C";   // MagicColor's colorless is 0
    }

    private static void manaStay(JsonArray a, String kind, String types, forge.game.card.Card host, int count) {
        forge.game.card.Card from = host == null ? null : host.getEffectSource();
        String name = from != null ? from.getName() : host == null ? "" : host.getName();
        for (com.google.gson.JsonElement e : a) {
            JsonObject x = e.getAsJsonObject();
            if (x.get("kind").getAsString().equals(kind) && x.get("source").getAsString().equals(name) && x.get("types").getAsString().equals(types)) {
                return;   // two copies of a card say it once
            }
        }
        JsonObject o = new JsonObject();
        o.addProperty("kind", kind);
        o.addProperty("types", types);
        o.addProperty("source", name);
        if (count > 0) {
            o.addProperty("count", count);
        }
        a.add(o);
    }

    private JsonArray shields(PlayerView p, GameView gv) {
        JsonArray a = new JsonArray();
        forge.game.Game game = gv.getGame();
        forge.game.player.Player pl = game == null ? null : game.getPlayer(p);
        if (pl == null || gv.isGameOver() || pl.getOutcome() != null) {
            return a;
        }
        forge.game.replacement.ReplacementHandler rh = game.getReplacementHandler();
        java.util.Set<forge.game.replacement.ReplacementEffect> seen = new java.util.HashSet<>();
        // a loss to a card's effect is stopped only by a blanket "can't lose"; what else stops a loss for life is narrower
        for (forge.game.player.GameLossReason reason : List.of(forge.game.player.GameLossReason.SpellEffect,
                forge.game.player.GameLossReason.LifeReachedZero)) {
            java.util.Map<forge.game.ability.AbilityKey, Object> params = forge.game.ability.AbilityKey.mapFromAffected(pl);
            params.put(forge.game.ability.AbilityKey.LoseReason, reason);
            for (forge.game.replacement.ReplacementEffect re : rh.getReplacementList(forge.game.replacement.ReplacementType.GameLoss, params, null)) {
                if (!seen.add(re)) {
                    continue;
                }
                boolean cant = re.getLayer() == forge.game.replacement.ReplacementLayer.CantHappen;
                shield(a, !cant ? "rescue" : reason == forge.game.player.GameLossReason.SpellEffect ? "cantLose" : "zeroLife", re);
            }
        }
        for (forge.game.replacement.ReplacementEffect re : rh.getReplacementList(forge.game.replacement.ReplacementType.GameWin,
                forge.game.ability.AbilityKey.mapFromAffected(pl), null)) {
            if (re.getLayer() == forge.game.replacement.ReplacementLayer.CantHappen) {
                shield(a, "cantWin", re);
            }
        }
        if (pl.getZone(forge.game.zone.ZoneType.Library).isEmpty()) {
            // "if you would draw a card while your library has no cards in it, you win the game instead"
            // (Laboratory Maniac, Jace, Wielder of Mysteries): the next draw is a win, not the loss it is for anyone else
            try {
                for (forge.game.replacement.ReplacementEffect re : rh.getReplacementList(forge.game.replacement.ReplacementType.Draw,
                        forge.game.ability.AbilityKey.mapFromAffected(pl), null)) {
                    forge.game.card.Card host = re.getHostCard();
                    String with = re.getParam("ReplaceWith");
                    if (host != null && with != null && host.getSVar(with).contains("WinsGame")) {
                        shield(a, "drawWins", re);
                    }
                }
            } catch (RuntimeException ex) {
                System.err.println("[bridge] shields: could not ask about a draw from an empty library: " + ex);
            }
        }
        if (pl.getLife() >= 1) {
            // "what if damage took all of it?"
            java.util.Map<forge.game.ability.AbilityKey, Object> params = forge.game.ability.AbilityKey.mapFromAffected(pl);
            params.put(forge.game.ability.AbilityKey.Amount, pl.getLife());
            params.put(forge.game.ability.AbilityKey.IsDamage, true);
            for (forge.game.replacement.ReplacementEffect re : rh.getReplacementList(forge.game.replacement.ReplacementType.LifeReduced, params, null)) {
                if ("LT1".equals(re.getParam("Result"))) {
                    shield(a, "lifeFloor", re);
                }
            }
        }
        return a;
    }

    private static void shield(JsonArray a, String kind, forge.game.replacement.ReplacementEffect re) {
        forge.game.card.Card host = re.getHostCard();
        forge.game.card.Card from = host == null ? null : host.getEffectSource();
        String name = from != null ? from.getName() : host == null ? "" : host.getName();
        for (com.google.gson.JsonElement e : a) {
            JsonObject x = e.getAsJsonObject();
            if (x.get("kind").getAsString().equals(kind) && x.get("source").getAsString().equals(name)) {
                return;   // one line per card: Platinum Angel's two halves, or two copies of it
            }
        }
        JsonObject o = new JsonObject();
        o.addProperty("kind", kind);
        o.addProperty("source", name);
        if (host != null && host.getController() != null) {
            o.addProperty("controller", host.getController().getId());
        }
        a.add(o);
    }

    /** Hidden zones list only the cards the local player may look at; the count is sent separately. */
    private JsonArray cards(Iterable<CardView> cards, boolean hiddenZone) {
        JsonArray a = new JsonArray();
        if (cards == null) {
            return a;
        }
        for (CardView c : cards) {
            if (c == null) {
                continue;
            }
            if (hiddenZone && !mayView.test(c)) {
                continue;
            }
            a.add(card(c));
        }
        return a;
    }

    JsonObject card(CardView c) {
        JsonObject o = new JsonObject();
        o.addProperty("id", c.getId());
        boolean visible = mayView.test(c) && !(c.isFaceDown() && !mayViewFaceDown(c));
        CardStateView s = c.getCurrentState();
        o.addProperty("faceDown", c.isFaceDown());
        if (visible && s != null) {
            o.addProperty("name", s.getName());
            o.addProperty("type", s.getType() == null ? "" : s.getType().toString());
            o.addProperty("cost", s.getManaCost() == null ? "" : s.getManaCost().toString());
            String text = c.getText();
            o.addProperty("text", text == null ? "" : text);
            if (c.getZone() == forge.game.zone.ZoneType.Command && (text == null || text.isBlank())) {
                marker(o, s.getName());
            }
            if (s.isCreature() || s.isVehicle()) {
                o.addProperty("power", s.getPower());
                o.addProperty("toughness", s.getToughness());
            }
            if (s.isPlaneswalker()) {
                o.addProperty("loyalty", s.getLoyalty());
            }
            o.addProperty("set", s.getSetCode());
            o.addProperty("colors", s.getColors() == null ? "" : s.getColors().toString());
            o.addProperty("land", s.isLand());
            o.addProperty("creature", s.isCreature());
            if (c.getZone() == forge.game.zone.ZoneType.Battlefield) {
                JsonArray icons = abilityIcons(s);
                if (!icons.isEmpty()) {
                    o.add("icons", icons);
                }
            }
        } else {
            o.addProperty("name", "Face-down card");
            o.addProperty("type", "");
            o.addProperty("cost", "");
            o.addProperty("text", "");
        }
        o.addProperty("zone", c.getZone() == null ? null : c.getZone().name());
        o.addProperty("controller", c.getController() == null ? null : c.getController().getId());
        o.addProperty("owner", c.getOwner() == null ? null : c.getOwner().getId());
        o.addProperty("tapped", c.isTapped());
        o.addProperty("sick", c.isSick());
        o.addProperty("token", c.isToken());
        o.addProperty("commander", c.isCommander());
        o.addProperty("attacking", c.isAttacking());
        o.addProperty("blocking", c.isBlocking());
        o.addProperty("damage", c.getDamage());
        o.add("counters", counters(c));
        GameEntityView att = c.getEntityAttachedTo();
        if (att instanceof CardView ac) {
            o.addProperty("attachedTo", ac.getId());
        } else if (att instanceof PlayerView ap) {
            o.addProperty("attachedToPlayer", ap.getId());
        }
        return o;
    }

    /**
     * A game of Planechase: the planes and phenomena face up (in the command zone of whoever's turn it is, CR 901.6),
     * the local player's planar die (the "Planar Dice" effect whose special action rolls it), how often the die was
     * rolled this turn (the next roll costs that much, CR 901.9), and the cards left in each planar deck.
     * Null in other games.
     */
    static JsonObject planechase(forge.game.Game game, PlayerView me) {
        if (game == null || !game.getRules().hasAppliedVariant(forge.game.GameType.Planechase)) {
            return null;
        }
        JsonObject o = new JsonObject();
        JsonArray planes = new JsonArray();
        JsonObject decks = new JsonObject();
        for (forge.game.player.Player p : game.getPlayers()) {
            for (forge.game.card.Card c : p.getCardsIn(ZoneType.Command)) {
                if (c.getType().isPlane() || c.getType().isPhenomenon()) {
                    planes.add(c.getId());
                }
                if (me != null && p.getId() == me.getId() && "Planar Dice".equals(c.getName())) {
                    o.addProperty("die", c.getId());
                }
            }
            decks.addProperty(String.valueOf(p.getId()), p.getCardsIn(ZoneType.PlanarDeck).size());
        }
        o.add("planes", planes);
        o.addProperty("rolls", game.getPhaseHandler().getPlanarDiceSpecialActionThisTurn());
        o.add("planarDecks", decks);
        return o;
    }

    /**
     * The keyword icons Forge's own card views draw for a permanent (flying, trample, deathtouch, hexproof or
     * protection from a color...), as [name, x, y] of the 80x80 picture in res/skins/default/sprite_ability.png.
     * Forge picks them (FSkinProp.iconsFromCardState: double strike hides first strike, protection from several
     * colors is one icon). The commander mark is left out: the app writes "Cmdr" on the tile.
     */
    static JsonArray abilityIcons(CardStateView s) {
        JsonArray out = new JsonArray();
        try {
            for (forge.localinstance.skin.FSkinProp prop : forge.localinstance.skin.FSkinProp.iconsFromCardState(s)) {
                if (prop.getType() != forge.localinstance.skin.FSkinProp.PropType.ABILITY
                        || prop == forge.localinstance.skin.FSkinProp.IMG_ABILITY_COMMANDER) {
                    continue; // the ring-bearer's icon lives on another sprite
                }
                JsonArray icon = new JsonArray();
                icon.add(prop.name().substring("IMG_ABILITY_".length()).toLowerCase(java.util.Locale.ROOT));
                icon.add(prop.getCoords()[0]);
                icon.add(prop.getCoords()[1]);
                out.add(icon);
            }
        } catch (RuntimeException ex) {
            System.err.println("[bridge] keyword icons of " + s.getName() + ": " + ex);
        }
        return out;
    }

    /**
     * Some cards keep count with a nameless-looking effect in the command zone: Approach of the Second Sun leaves
     * "ApproachingSuns" there each time it is cast. Give such a marker a name and a line of text a player can read.
     */
    private static void marker(JsonObject o, String name) {
        if (name == null || name.isEmpty() || name.contains(" ")) {
            return;
        }
        if (name.equals("ApproachingSuns")) {
            o.addProperty("name", "Approach of the Second Sun");
            o.addProperty("text", "You have cast Approach of the Second Sun this game. Cast it again from your hand to win.");
        } else {
            o.addProperty("name", name.replaceAll("(?<=[a-z])(?=[A-Z])", " "));
        }
        o.addProperty("type", "Reminder");
    }

    private boolean mayViewFaceDown(CardView c) {
        // A face-down permanent's real face is only known to players allowed to look at it;
        // mayView already covers that for the local player's own morphs and manifests.
        return c.getController() == null || mayView.test(c);
    }

    private JsonObject counters(GameEntityView e) {
        JsonObject o = new JsonObject();
        Multiset<CounterType> counters = e.getCounters();
        if (counters != null) {
            for (Multiset.Entry<CounterType> entry : counters.entrySet()) {
                o.addProperty(entry.getElement().getName(), entry.getCount());
            }
        }
        return o;
    }

    JsonObject stackItem(StackItemView si) {
        JsonObject o = new JsonObject();
        o.addProperty("id", si.getId());
        o.addProperty("text", youNamed ? youVerbs(BridgeGui.tidy(si.getText())) : BridgeGui.tidy(si.getText()));
        o.addProperty("source", si.getSourceCard() == null ? null : si.getSourceCard().getId());
        o.addProperty("sourceName", si.getSourceCard() == null ? null : si.getSourceCard().getName());
        o.addProperty("controller", si.getActivatingPlayer() == null ? null : si.getActivatingPlayer().getId());
        o.addProperty("ability", si.isAbility());
        JsonArray tc = new JsonArray();
        if (si.getTargetCards() != null) {
            for (CardView c : si.getTargetCards()) {
                tc.add(c.getId());
            }
        }
        o.add("targetCards", tc);
        JsonArray tp = new JsonArray();
        if (si.getTargetPlayers() != null) {
            for (PlayerView p : si.getTargetPlayers()) {
                tp.add(p.getId());
            }
        }
        o.add("targetPlayers", tp);
        return o;
    }

    private JsonArray combat(CombatView cv) {
        JsonArray a = new JsonArray();
        if (cv == null) {
            return a;
        }
        for (CardView attacker : cv.getAttackers()) {
            JsonObject o = new JsonObject();
            o.addProperty("attacker", attacker.getId());
            GameEntityView def = cv.getDefender(attacker);
            if (def instanceof PlayerView dp) {
                o.addProperty("defenderPlayer", dp.getId());
            } else if (def instanceof CardView dc) {
                o.addProperty("defenderCard", dc.getId());
            }
            JsonArray blockers = new JsonArray();
            // declared blockers, or while blocks are still being chosen, the planned ones
            FCollection<CardView> bl = cv.getBlockers(attacker);
            if (bl == null || bl.isEmpty()) {
                bl = cv.getPlannedBlockers(attacker);
            }
            if (bl != null) {
                for (CardView b : bl) {
                    blockers.add(b.getId());
                }
            }
            o.add("blockers", blockers);
            a.add(o);
        }
        return a;
    }
}
