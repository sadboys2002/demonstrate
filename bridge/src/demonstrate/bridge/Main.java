package demonstrate.bridge;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileDescriptor;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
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
 *   app -> engine: {"t":"start","human":"<deck>","ai":["<deck>","<deck>","<deck>"],"difficulty":"easy"|"normal"|"hard"}
 *                  {"t":"ok"|"cancel"|"card"|"player"|"stack"|"mana"|"undo"|"attackAll"|"concede", ...}
 *                  {"t":"answer","id":N,"value":...}   {"t":"stops","mine":[...],"theirs":[...]}
 *   engine -> app: {"t":"ready","decks":[...]}  {"t":"state",...}  {"t":"ask","id":N,...}
 *                  {"t":"notice",...}  {"t":"gameOver","winner":"..."}  {"t":"error","message":"..."}
 */
public final class Main {
    private static Wire wire;
    private static volatile BridgeGui gui;
    private static volatile HostedMatch match;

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

        GuiBase.setInterface(HeadlessGui.create(assets, () -> new BridgeGui(wire)));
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

    private static void start(JsonObject cmd) {
        try {
            if (cmd.has("seed")) {
                MyRandom.setRandom(new Random(cmd.get("seed").getAsLong()));
            }
            List<RegisteredPlayer> players = new ArrayList<>();

            Deck humanDeck = loadDeck(cmd.get("human").getAsString());
            RegisteredPlayer human = RegisteredPlayer.forCommander(humanDeck);
            human.setPlayer(GamePlayerUtil.getGuiPlayer());
            players.add(human);

            // How hard the opponents play. Forge's profiles (Default, Hard, Hardest) made no measurable difference in
            // AI-only games (lab/, difficulty ladder), the look-ahead did, so the difficulty sets that instead:
            // easy = the heuristic AI alone, normal = the look-ahead sized by the Default profile,
            // hard = Forge's desktop maximum (what every game got before). Without a difficulty nothing is overridden.
            String search = null;
            if (cmd.has("difficulty")) {
                String difficulty = cmd.get("difficulty").getAsString();
                search = switch (difficulty) {
                    case "easy" -> "off";
                    case "normal" -> "profile";
                    case "hard" -> "max";
                    default -> {
                        System.err.println("[bridge] unknown AI difficulty " + difficulty + ", using hard");
                        yield "max";
                    }
                };
                System.err.println("[bridge] AI difficulty: " + difficulty + " (look-ahead " + search + ")");
            }

            int i = 1;
            for (JsonElement e : cmd.getAsJsonArray("ai")) {
                Deck d = loadDeck(e.getAsString());
                RegisteredPlayer rp = RegisteredPlayer.forCommander(d);
                String commander = d.getCommanders().isEmpty() ? d.getName() : d.getCommanders().get(0).getName();
                rp.setPlayer(GamePlayerUtil.createAiPlayer(commander, i, "Default"));
                players.add(rp);
                i++;
            }

            BridgeGui previous = gui;
            if (previous != null) {
                previous.retire();
            }
            BridgeGui g = new BridgeGui(wire);
            gui = g;
            g.setAiSearch(search);
            GameRules rules = HostedMatch.getDefaultRules(GameType.Commander);
            rules.setGamesPerMatch(1);
            rules.setWarnAboutAICards(false); // three pop-ups listing cards the AI plays badly, before every game
            HostedMatch hm = new HostedMatch();
            match = hm;
            hm.startMatch(rules, EnumSet.of(GameType.Commander), players, human, g);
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
            forge.game.Game game = hm.getGame();
            // The board is replaced on another engine thread while the game's own thread waits for the player. Anything
            // sent before "setupDone" could set the game going in the middle of it (seen as a
            // ConcurrentModificationException in Tracker.unfreeze), so a test waits for that message.
            game.getAction().invoke(() -> {
              try {
                state.applyToGame(game);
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
                }
              } finally {
                JsonObject done = new JsonObject();
                done.addProperty("t", "setupDone");
                wire.send(done);
              }
            });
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

    private static File preconDir() {
        return new File(ForgeConstants.RES_DIR + "quest/commanderprecons");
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
