package demonstrate.bridge;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileDescriptor;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.EnumSet;
import java.util.List;
import java.util.Random;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;

import forge.deck.Deck;
import forge.deck.io.DeckSerializer;
import forge.game.GameRules;
import forge.game.GameType;
import forge.game.player.RegisteredPlayer;
import forge.gamemodes.match.HostedMatch;
import forge.gui.GuiBase;
import forge.localinstance.properties.ForgeConstants;
import forge.localinstance.properties.ForgePreferences.FPref;
import forge.model.FModel;
import forge.player.GamePlayerUtil;
import forge.util.MyRandom;

/**
 * Entry point: boots Forge with no GUI and serves one Commander game at a time over stdin/stdout.
 *
 *   app -> engine: {"t":"start","human":"<deck>","ai":["<deck>","<deck>","<deck>"]}
 *                  ("humanAi":true gives the first seat to an AI as well: nobody is asked anything, the game is only watched;
 *                   "difficulty":"easy"|"normal"|"hard" sets the opponents' look-ahead, left out: Forge's own setting;
 *                   "pileOn":0..200, how strongly the AIs attack the player closest to losing, percent, left out: 100;
 *                   "planechase":true adds Planechase, see Planechase; the state then has "planechase", see StateWriter;
 *                   "draft":{"name","opponent"} plays my deck of a saved draft against an AI drafter's, 1v1, see Draft;
 *                   "draft":{"name","tournament":true} plays my match of its tournament's round, see Tournament)
 *                  {"t":"classify","decks":["<deck>",...]}   answered by {"t":"tags","decks":[...]}, see Classifier
 *                  {"t":"importCheck"|"importSave"|"myDecks"|"deckView"|"deckRename", ...}   deck import, see DeckImport
 *                  {"t":"draftSets"|"draftStart"|"draftPick"|"draftSuggest"|"draftSave"|"draftList"|"draftOpen", ...}
 *                                      booster draft, see Draft; {"t":"draftTournament", ...} its tournament, see Tournament
 *                  {"t":"ok"|"cancel"|"card"|"player"|"stack"|"mana"|"undo"|"attackAll"|"concede", ...}
 *                  {"t":"endTurn"|"resolveStack"|"alwaysYes"|"askAgain"}   (see BridgeGui.act)
 *                  {"t":"answer","id":N,"value":...}   {"t":"stops","mine":[...],"theirs":[...]}
 *   engine -> app: {"t":"ready","decks":[...],"strong":[<the strongest precons, best first>],"commanders":{"<precon>":["<card>",...]},"ours":[{"path","name","commanders","cards","tags","combos"},...],"mine":[...]}
 *                  ("ours": the test decks in decks/; "mine": decks the user imported, see DeckImport)
 *                   {"t":"state",...}  {"t":"ask","id":N,...}
 *                  {"t":"notice",...}  {"t":"gameOver","winner":"..."}  {"t":"error","message":"..."}
 */
public final class Main {
    private static Wire wire;

    /** The line to the app, for messages sent by themselves (Tournament's standings after a game). */
    static Wire wire() {
        return wire;
    }
    private static volatile BridgeGui gui;
    private static volatile HostedMatch match;
    /** The project folder: the test decks are in decks/, the combo list in bridge/data/. */
    private static File root;

    /**
     * The one random stream of the engine. Forge keeps a stream per thread, which a new thread takes over from the
     * thread that starts it, and runs a game on pooled threads that outlive it. A seed set on the thread that reads
     * the commands therefore reached a first game and not the next: a second game on the same seed carried on the
     * streams of the threads it happened to get, and a board set up in it played differently from run to run
     * (docs/open-bugs.md, the Kenrith board of defence_test.py). So this stream is put in place before Forge starts
     * any thread, every thread shares it, and a seed is set on it instead of on a new stream. Without a seed it
     * draws from SecureRandom, as Forge's own streams do.
     */
    static final class GameDice extends Random {
        private static final long serialVersionUID = 1L;
        private final java.security.SecureRandom free = new java.security.SecureRandom();
        private volatile Random seeded;

        void seed(long seed) { seeded = new Random(seed); }
        void unseed() { seeded = null; }

        @Override
        protected int next(int bits) {
            Random r = seeded;
            return (r != null ? r.nextInt() : free.nextInt()) >>> (32 - bits);
        }

        @Override
        public void setSeed(long seed) { }   // called by Random's constructor; seeds come through seed()
    }

    private static final GameDice DICE = new GameDice();

    /** A seed for what comes next (a game, a draft), or none: Forge's own unseeded dice. */
    static void seedDice(Long seed) {
        if (seed != null) {
            DICE.seed(seed);
        } else {
            DICE.unseed();
        }
    }

    public static void main(String[] args) throws Exception {
        String assets = null;
        for (int i = 0; i < args.length - 1; i++) {
            if ("--assets".equals(args[i])) {
                assets = args[i + 1];
            }
        }
        if (assets == null) {
            System.err.println("usage: demonstrate-bridge --assets <dir containing res/>");
            System.exit(2);
        }

        // Every engine thread is started from here on and takes over this thread's random stream (see GameDice).
        MyRandom.setRandom(DICE);

        // The protocol owns the real stdout; anything Forge prints goes to stderr instead.
        PrintStream protocolOut = new PrintStream(new FileOutputStream(FileDescriptor.out), false, StandardCharsets.UTF_8);
        System.setOut(System.err);
        System.setProperty("java.awt.headless", "true");
        wire = new Wire(protocolOut);

        Thread.setDefaultUncaughtExceptionHandler((t, ex) -> {
            System.err.println("Uncaught exception in thread " + t.getName() + ":");
            ex.printStackTrace();
            error("engine error in " + t.getName() + ": " + ex);
        });

        root = new File(assets).getAbsoluteFile().getParentFile();
        // Forge asks for a GUI of its own only for a game nobody plays in ("humanAi"), to watch it with
        GuiBase.setInterface(HeadlessGui.create(assets, () -> {
            BridgeGui g = new BridgeGui(wire);
            gui = g;
            return g;
        }));
        HeadlessGui.onCrash = report -> {
            JsonObject o = new JsonObject();
            o.addProperty("t", "crash");
            // the first lines name the exception and where it happened; the rest is in the log
            String[] lines = report.split("\n");
            o.addProperty("message", String.join("\n", Arrays.copyOf(lines, Math.min(lines.length, 4))).trim());
            wire.send(o);
        };
        FModel.initialize(null, prefs -> {
            prefs.setPref(FPref.UI_ENABLE_SOUNDS, false);
            prefs.setPref(FPref.UI_ENABLE_MUSIC, false);
            prefs.setPref(FPref.UI_RECORD_REPLAYS, false);
            // card choices from libraries, graveyards and revealed hands come as dialogs, not as clicks on zone windows we do not have
            prefs.setPref(FPref.UI_SELECT_FROM_CARD_DISPLAYS, false);
            // the app highlights what can be played or tapped for mana
            prefs.setPref(FPref.UI_SHOW_ACTIONABLE_HIGHLIGHTS, true);
            prefs.setPref(FPref.UI_SHOW_AUTOTAP_PREVIEW, true);
            if (prefs.getPref(FPref.PLAYER_NAME).isBlank()) {
                prefs.setPref(FPref.PLAYER_NAME, "You");
            }
            return null;
        });

        JsonObject ready = new JsonObject();
        ready.addProperty("t", "ready");
        JsonArray decks = new JsonArray();
        for (String name : preconNames()) {
            decks.add(name);
        }
        ready.add("decks", decks);
        ready.add("strong", strongPrecons());
        ready.add("commanders", preconCommanders());
        Classifier.loadCombos(new File(root, "bridge/data/combos.txt"));
        ready.add("ours", ourDecks());
        ready.add("mine", DeckImport.myDecks());
        ready.addProperty("myDecksDir", DeckImport.dir().getAbsolutePath());
        wire.send(ready);

        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        String line;
        while ((line = in.readLine()) != null) {
            if (line.isBlank()) {
                continue;
            }
            try {
                handle(JsonParser.parseString(line).getAsJsonObject());
            } catch (RuntimeException ex) {
                ex.printStackTrace();
                error("bad command: " + ex);
            }
        }
        // stdin closed: the app is gone
        wire.cancelAll();
        System.exit(0);
    }

    private static void handle(JsonObject cmd) {
        String type = cmd.get("t").getAsString();
        switch (type) {
            case "answer" -> {
                // completes the waiting engine thread directly; must not queue behind the EDT
                JsonElement value = cmd.get("value");
                wire.answer(cmd.get("id").getAsInt(), value);
            }
            case "start" -> {
                Thread t = new Thread(() -> start(cmd), "demonstrate-start");
                t.setDaemon(true);
                t.start();
            }
            case "stops" -> {
                BridgeGui.setStops(cmd);
            }
            case "setup" -> setup(cmd);
            case "classify" -> {
                JsonObject o = new JsonObject();
                o.addProperty("t", "tags");
                JsonArray list = new JsonArray();
                for (JsonElement e : cmd.getAsJsonArray("decks")) {
                    JsonObject d = Classifier.deck(loadDeck(e.getAsString()));
                    d.addProperty("deck", e.getAsString());
                    list.add(d);
                }
                o.add("decks", list);
                wire.send(o);
            }
            case "importCheck", "deckView", "importSave", "deckRename", "myDecks" -> deckCommand(type, cmd);
            case "draftSets", "cubeImport", "draftStart", "draftPick", "draftSuggest", "draftSave", "draftList", "draftOpen", "draftTournament" -> Draft.command(type, cmd, wire);
            // test hook: an uncaught exception on a game thread, to see that it reaches the app
            case "crashTest" -> forge.util.ThreadUtil.invokeInGameThread(() -> {
                throw new IllegalStateException("crash test");
            });
            case "quit" -> System.exit(0);
            default -> {
                BridgeGui g = gui;
                if (g != null) {
                    HeadlessGui.later(() -> g.act(cmd));
                }
            }
        }
    }

    /** Deck import (DeckImport); a failure is answered in the reply the app waits for, not as a game error. */
    private static void deckCommand(String type, JsonObject cmd) {
        try {
            switch (type) {
                case "importCheck" -> wire.send(DeckImport.importCheck(cmd));
                case "deckView" -> wire.send(DeckImport.view(cmd));
                case "myDecks" -> wire.send(DeckImport.myDecksMessage());
                default -> {
                    JsonObject result = type.equals("importSave") ? DeckImport.importSave(cmd) : DeckImport.rename(cmd);
                    wire.send(result);
                    if (result.get("ok").getAsBoolean()) {
                        wire.send(DeckImport.myDecksMessage());
                    }
                }
            }
        } catch (RuntimeException ex) {
            ex.printStackTrace();
            JsonObject o = new JsonObject();
            boolean check = type.equals("importCheck") || type.equals("deckView");
            o.addProperty("t", check ? "deckCheck" : type.equals("myDecks") ? "error" : "deckSaved");
            o.addProperty("message", "The engine could not read this: " + ex);
            if (cmd.has("id")) o.add("id", cmd.get("id"));
            if (type.equals("deckView") && cmd.has("path")) o.add("path", cmd.get("path"));
            if (!check) o.addProperty("ok", false);
            wire.send(o);
        }
    }

    private static void start(JsonObject cmd) {
        try {
            // nothing else may be drawing from the dice when the seed is set (see Draft.settle)
            Draft.settle();
            // a seeded game rolls the same every time; a game without a seed rolls as Forge does on its own
            if (cmd.has("seed")) {
                DICE.seed(cmd.get("seed").getAsLong());
            } else {
                DICE.unseed();
            }
            // the AI's attack dice are drawn from this seed, the turn and the player (docs/ai-skill-todo.md S2a)
            forge.ai.AttackDice.setSeed(cmd.has("seed") ? cmd.get("seed").getAsLong() : null);
            List<RegisteredPlayer> players = new ArrayList<>();

            boolean humanAi = cmd.has("humanAi") && cmd.get("humanAi").getAsBoolean();
            // "draft": {"name":"<saved draft>","opponent":seat} plays my deck of that draft against that AI drafter's,
            // one on one at 20 life by Forge's draft rules (GameType.Draft); "human" and "ai" are not needed then
            JsonObject draft = cmd.has("draft") ? cmd.getAsJsonObject("draft") : null;
            List<Deck> draftDecks = draft == null ? null : Draft.matchDecks(draft);
            if (draft == null) {
                Tournament.notATournamentGame();
            }
            Deck humanDeck = draftDecks != null ? draftDecks.get(0) : loadDeck(cmd.get("human").getAsString());
            RegisteredPlayer human = draftDecks != null ? new RegisteredPlayer(humanDeck) : RegisteredPlayer.forCommander(humanDeck);
            java.util.Set<String> names = new java.util.HashSet<>();
            human.setPlayer(humanAi ? GamePlayerUtil.createAiPlayer(aiName(humanDeck, names), 0) : GamePlayerUtil.getGuiPlayer());
            players.add(human);
            // "planechase": true plays Commander with Planechase (CR 901): each player brings a planar deck of ten
            // drawn at random (Planechase.planarDeck), the dice of a seeded game drawing the same ones
            boolean planechase = cmd.has("planechase") && cmd.get("planechase").getAsBoolean();

            // How hard the opponents play. Forge's profiles (Default, Hard, Hardest) made no measurable difference in
            // AI-only games (the lab's difficulty ladder), the look-ahead did, so the difficulty sets that instead:
            // easy = the heuristic AI alone, normal = the look-ahead sized by the Default profile, plus the
            // attack search and broad discovery (one on one on bracket 3 decks: 54% against the same without them, level
            // with hard at under half its time a turn; docs/difficulty-plan.md),
            // hard = Forge's desktop maximum (what every game got before). Without a difficulty nothing is overridden.
            String search = null;
            if (cmd.has("difficulty")) {
                String difficulty = cmd.get("difficulty").getAsString();
                search = switch (difficulty) {
                    case "easy" -> "off";
                    case "normal" -> "broad";
                    case "hard" -> "max";
                    default -> {
                        System.err.println("[bridge] unknown AI difficulty " + difficulty + ", using hard");
                        yield "max";
                    }
                };
                System.err.println("[bridge] AI difficulty: " + difficulty + " (look-ahead " + search + ")");
            }
            // How strongly attacks go to the player closest to losing (TableRead's reach term, docs/ai-skill-todo.md
            // S3a): 100 as measured, 0 leaves it out. Every game sets it, so one game's dial never carries to the next.
            int pileOn = cmd.has("pileOn") ? cmd.get("pileOn").getAsInt() : 100;
            forge.ai.TableRead.setReachPercent(pileOn);
            if (pileOn != 100) {
                System.err.println("[bridge] AI pile-on: " + forge.ai.TableRead.getReachPercent() + "%");
            }

            int i = 1;
            if (draftDecks != null) {
                Deck d = draftDecks.get(1);
                RegisteredPlayer rp = new RegisteredPlayer(d);
                String opponent = aiName(d, names);
                rp.setPlayer(GamePlayerUtil.createAiPlayer(opponent, 1));
                Tournament.opponentIs(opponent);
                players.add(rp);
            } else {
                for (JsonElement e : cmd.getAsJsonArray("ai")) {
                    Deck d = loadDeck(e.getAsString());
                    RegisteredPlayer rp = RegisteredPlayer.forCommander(d);
                    rp.setPlayer(GamePlayerUtil.createAiPlayer(aiName(d, names), i));
                    players.add(rp);
                    i++;
                }
            }

            BridgeGui previous = gui;
            if (previous != null) {
                previous.retire();
            }
            BridgeGui g = humanAi ? null : new BridgeGui(wire);
            gui = g;
            if (g != null) {
                g.setAiSearch(search);
            }
            EnumSet<GameType> variants = draftDecks != null ? (planechase ? EnumSet.of(GameType.Planechase) : null)
                    : planechase ? EnumSet.of(GameType.Commander, GameType.Planechase) : EnumSet.of(GameType.Commander);
            if (planechase) {
                for (RegisteredPlayer rp : players) {
                    rp.setPlanes(Planechase.planarDeck());
                }
            }
            GameRules rules = HostedMatch.getDefaultRules(draftDecks != null ? GameType.Draft : GameType.Commander);
            rules.setGamesPerMatch(1);
            rules.setWarnAboutAICards(false); // three pop-ups listing cards the AI plays badly, before every game
            HostedMatch hm = new HostedMatch();
            match = hm;
            hm.startMatch(rules, variants, players, human, g);
            if (humanAi) {
                dropPlaybackPauses(hm);
            }
        } catch (IllegalArgumentException ex) {
            // a draft game refused (Draft.matchDecks): the reason is meant for the player
            System.err.println("[bridge] start refused: " + ex.getMessage());
            error(ex.getMessage());
        } catch (Throwable ex) {
            ex.printStackTrace();
            error("could not start game: " + ex);
        }
    }

    /**
     * Test hook: replaces the board with a Forge game-state description (the puzzle/dev-mode format,
     * players are p0..p3 with p0 the human). Only meaningful while the human holds priority.
     */
    private static void setup(JsonObject cmd) {
        HostedMatch hm = match;
        if (hm == null || hm.getGame() == null) {
            error("setup: no game in progress");
            return;
        }
        try {
            List<String> lines = new ArrayList<>();
            for (JsonElement e : cmd.getAsJsonArray("lines")) {
                lines.add(e.getAsString());
            }
            forge.game.GameState state = new forge.game.GameState();
            state.parse(lines);
            // "seed": the dice of the board's turns, the attack's and all others (a board on one seed plays the same
            // way every time, whatever was played before it). The game's thread stands still while a board is set.
            if (cmd.has("seed")) {
                forge.ai.AttackDice.setSeed(cmd.get("seed").getAsLong());
                DICE.seed(cmd.get("seed").getAsLong());
            }
            // "pileOn": the reach term's weight for this board, percent (see start); a board without it gets 100, so a
            // board never keeps the dial of the board before it
            forge.ai.TableRead.setReachPercent(cmd.has("pileOn") ? cmd.get("pileOn").getAsInt() : 100);
            forge.game.Game game = hm.getGame();
            // "decks": {"p1": "<precon name or .dck path>"}: that AI's attack profile (aggro or not) is read from the
            // deck as at the start of a game (PlayerControllerAi.setupAutoProfile). Every other AI's is read again from
            // the deck it started with, so a board never keeps the profile of the board before it.
            java.util.Map<Integer, Deck> profileDecks = new java.util.HashMap<>();
            if (cmd.has("decks")) {
                JsonObject named = cmd.getAsJsonObject("decks");
                for (int i = 0; i < game.getPlayers().size(); i++) {
                    if (named.has("p" + i)) {
                        profileDecks.put(i, loadDeck(named.get("p" + i).getAsString()));
                    }
                }
            }
            BridgeGui g = gui;
            // The board is replaced on another engine thread while the game's own thread waits for the player. Nothing
            // may set the game going in the middle of it (seen as a ConcurrentModificationException in
            // Tracker.unfreeze), so the bridge starts only when that thread stands still and keeps it there (see
            // BridgeGui.setupWhenParked). "setupDone" says the board, its turn and phase and the prompt are in place
            // and the snapshot of them has been sent: what is sent after it is acted on, what came before is not.
            Runnable replace = () -> game.getAction().invoke(() -> {
              try {
                // Forge empties a pool only when the new board names one, and by way of "lose unspent mana": with
                // Kruphix on the old board the old mana turned colorless and stayed.
                for (forge.game.player.Player p : game.getPlayers()) {
                    p.getManaPool().resetPool();
                    p.updateManaForView();
                }
                state.applyToGame(game);
                for (int i = 0; i < game.getPlayers().size(); i++) {
                    forge.game.player.Player p = game.getPlayers().get(i);
                    if (p.getController() instanceof forge.ai.PlayerControllerAi aic) {
                        aic.setupAutoProfile(profileDecks.getOrDefault(i, p.getRegisteredPlayer().getDeck()));
                    }
                }
                // "ai": "rules" keeps the opponents on Forge's fixed rules, so a scripted scenario plays out the same
                // way every time; otherwise they think ahead as they do in a real game.
                boolean rulesOnly = cmd.has("ai") && "rules".equals(cmd.get("ai").getAsString());
                game.AI_FLAT_MONTE_CARLO = !rulesOnly
                        && forge.model.FModel.getPreferences().getPrefBoolean(forge.localinstance.properties.ForgePreferences.FPref.MATCH_AI_FLAT_MONTE_CARLO);
                // The setup empties zones without telling the views (the command zone kept showing commanders that were gone).
                for (forge.game.player.Player p : game.getPlayers()) {
                    p.updateAllZonesForView();
                    dropOrphanedCommanderEffect(p);
                    p.resetCommanderStats(); // cast counts and commander damage of cards the setup has just removed
                    refreshCommanderDamageView(p);
                }
                // "casts": {"p1": 2} says how often that player's commanders have been cast already (their tax)
                if (cmd.has("casts")) {
                    JsonObject casts = cmd.getAsJsonObject("casts");
                    for (int i = 0; i < game.getPlayers().size(); i++) {
                        if (!casts.has("p" + i)) continue;
                        forge.game.player.Player p = game.getPlayers().get(i);
                        for (forge.game.card.Card c : p.getCommanders()) {
                            for (int n = casts.get("p" + i).getAsInt(); n > 0; n--) p.incCommanderCast(c);
                        }
                    }
                }
                if (g != null) {
                    g.afterSetup(game);
                }
              } finally {
                if (g != null) {
                    g.setupOver();
                }
                JsonObject done = new JsonObject();
                done.addProperty("t", "setupDone");
                // the AIs that play the board as a non-aggro deck, by seat ("p1")
                JsonArray nonAggro = new JsonArray();
                for (int i = 0; i < game.getPlayers().size(); i++) {
                    if (game.getPlayers().get(i).getController() instanceof forge.ai.PlayerControllerAi aic && aic.pilotsNonAggroDeck()) {
                        nonAggro.add("p" + i);
                    }
                }
                done.add("nonAggro", nonAggro);
                wire.send(done);
              }
            });
            if (g == null) {
                replace.run();   // a game with no local player: nobody's command can come in between
            } else {
                g.setupWhenParked(replace, why -> error("setup: " + why));
            }
        } catch (Throwable ex) {
            ex.printStackTrace();
            error("setup failed: " + ex);
        }
    }

    /**
     * The setup takes the commander effect card out of the command zone but leaves the player pointing at it.
     * The AI's look-ahead copies the game zone by zone, cannot find that card, and gives up on every simulation
     * ("Couldn't map Commander Effect"), so on a test board it would play by its fallback rules only.
     */
    private static void dropOrphanedCommanderEffect(forge.game.player.Player p) {
        try {
            java.lang.reflect.Field f = forge.game.player.Player.class.getDeclaredField("commanderEffect");
            f.setAccessible(true);
            Object effect = f.get(p);
            if (effect instanceof forge.game.card.Card c && !p.getZone(forge.game.zone.ZoneType.Command).contains(c)) {
                f.set(p, null);
            }
        } catch (ReflectiveOperationException | RuntimeException ex) {
            System.err.println("[bridge] setup: could not clear the commander effect: " + ex);
        }
    }

    /** An AI is called after its commander; the same deck twice at one table gets "(2)", so a result names one player. */
    private static String aiName(Deck d, java.util.Set<String> taken) {
        String base = d.getCommanders().isEmpty() ? d.getName() : d.getCommanders().get(0).getName();
        String name = base;
        for (int n = 2; !taken.add(name); n++) {
            name = base + " (" + n + ")";
        }
        return name;
    }

    /**
     * For a game with no human in it Forge adds a listener that sleeps 200-400 ms at every phase, spell and
     * combat, so that someone watching can follow. Nobody watches a test game; take the listener off again.
     * It is created on the game thread just before the first turn, hence the wait.
     */
    private static void dropPlaybackPauses(HostedMatch hm) {
        try {
            java.lang.reflect.Field control = HostedMatch.class.getDeclaredField("playbackControl");
            control.setAccessible(true);
            java.lang.reflect.Field bus = forge.game.Game.class.getDeclaredField("events");
            bus.setAccessible(true);
            for (int tries = 0; tries < 500; tries++) {
                Object playback = control.get(hm);
                forge.game.Game game = hm.getGame();
                if (playback != null && game != null) {
                    ((com.google.common.eventbus.EventBus) bus.get(game)).unregister(playback);
                    return;
                }
                Thread.sleep(10);
            }
            System.err.println("[bridge] the playback pauses were not found; the game will run slowly");
        } catch (ReflectiveOperationException | RuntimeException | InterruptedException ex) {
            System.err.println("[bridge] could not remove the playback pauses: " + ex);
        }
    }

    /** The test decks: every .dck in the project's decks/ folder, each with its tags. */
    private static JsonArray ourDecks() {
        JsonArray list = new JsonArray();
        File[] files = new File(root, "decks").listFiles((dir, name) -> name.endsWith(".dck"));
        if (files == null) {
            return list;
        }
        Arrays.sort(files);
        for (File f : files) {
            try {
                JsonObject d = Classifier.deck(loadDeck(f.getAbsolutePath()));
                d.addProperty("path", f.getAbsolutePath());
                list.add(d);
            } catch (RuntimeException ex) {
                System.err.println("[bridge] could not read " + f + ": " + ex);
            }
        }
        return list;
    }

    /**
     * resetCommanderStats clears the player's commander damage but not the copy the views are drawn from, so the
     * app went on showing damage from a commander of the previous board.
     */
    private static void refreshCommanderDamageView(forge.game.player.Player p) {
        try {
            java.lang.reflect.Method m = forge.game.player.PlayerView.class.getDeclaredMethod("updateCommanderDamage", forge.game.player.Player.class);
            m.setAccessible(true);
            m.invoke(p.getView(), p);
        } catch (ReflectiveOperationException | RuntimeException ex) {
            System.err.println("[bridge] setup: could not refresh the commander damage view: " + ex);
        }
    }

    private static File preconDir() {
        return new File(ForgeConstants.RES_DIR + "quest/commanderprecons");
    }

    /** Precon name -> its commanders' names, read from the [Commander] section of each file (no deck is loaded for it). */
    private static JsonObject preconCommanders() {
        JsonObject out = new JsonObject();
        File[] files = preconDir().listFiles((dir, name) -> name.endsWith(".dck"));
        if (files == null) {
            return out;
        }
        for (File f : files) {
            JsonArray names = new JsonArray();
            try {
                boolean in = false;
                for (String line : java.nio.file.Files.readAllLines(f.toPath(), java.nio.charset.StandardCharsets.UTF_8)) {
                    line = line.trim();
                    if (line.startsWith("[")) {
                        in = line.equalsIgnoreCase("[Commander]");
                    } else if (in && !line.isEmpty()) {
                        // "1 Felothar the Steadfast|TDC|1"
                        String card = line.replaceFirst("^\\d+\\s+", "");
                        int bar = card.indexOf('|');
                        names.add(bar < 0 ? card : card.substring(0, bar));
                    }
                }
            } catch (java.io.IOException e) {
                continue;
            }
            if (names.size() > 0) {
                out.add(f.getName().substring(0, f.getName().length() - 4), names);
            }
        }
        return out;
    }

    static List<String> preconNames() {
        List<String> names = new ArrayList<>();
        File[] files = preconDir().listFiles((dir, name) -> name.endsWith(".dck"));
        if (files != null) {
            Arrays.sort(files);
            for (File f : files) {
                names.add(f.getName().substring(0, f.getName().length() - 4));
            }
        }
        return names;
    }

    /** The strongest precons by the lab's games (lab/precon_strength.py), those bundled here; Hard opponents draw from them. */
    static JsonArray strongPrecons() {
        JsonArray out = new JsonArray();
        List<String> bundled = preconNames();
        try {
            for (String line : Files.readAllLines(new File(root, "bridge/data/strong-precons.txt").toPath(), StandardCharsets.UTF_8)) {
                if (!line.startsWith("#") && bundled.contains(line.strip())) {
                    out.add(line.strip());
                }
            }
        } catch (java.io.IOException e) {
            System.err.println("no list of strong precons, Hard opponents draw from all: " + e);
        }
        return out;
    }

    /** A deck is either the name of a bundled Commander precon or an absolute path to a .dck file. */
    static Deck loadDeck(String nameOrPath) {
        File f = new File(nameOrPath);
        if (!f.isAbsolute()) {
            f = new File(preconDir(), nameOrPath + ".dck");
        }
        if (!f.isFile()) {
            throw new IllegalArgumentException("deck not found: " + nameOrPath);
        }
        Deck d = DeckSerializer.fromFile(f);
        if (d == null) {
            throw new IllegalArgumentException("could not read deck: " + nameOrPath);
        }
        return d;
    }

    private static void error(String message) {
        JsonObject o = new JsonObject();
        o.addProperty("t", "error");
        o.addProperty("message", message);
        wire.send(o);
    }
}
