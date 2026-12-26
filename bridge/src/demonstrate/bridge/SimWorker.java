package demonstrate.bridge;

import java.io.BufferedReader;
import java.io.FileDescriptor;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.io.PrintWriter;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Random;

import com.google.common.eventbus.Subscribe;
import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;

import forge.LobbyPlayer;
import forge.ai.AiController;
import forge.ai.AiProfileUtil;
import forge.ai.PlayerControllerAi;
import forge.ai.simulation.FlatMonteCarloPicker;
import forge.deck.Deck;
import forge.game.Game;
import forge.game.GameLogEntry;
import forge.game.GameOutcome;
import forge.game.GameRules;
import forge.game.GameType;
import forge.game.Match;
import forge.game.event.GameEvent;
import forge.game.event.GameEventTurnBegan;
import forge.game.player.Player;
import forge.game.player.RegisteredPlayer;
import forge.gamemodes.match.HostedMatch;
import forge.gui.GuiBase;
import forge.localinstance.properties.ForgePreferences.FPref;
import forge.model.FModel;
import forge.player.GamePlayerUtil;
import forge.util.MyRandom;

/**
 * AI-only games for the AI lab (lab/server.py): boots Forge once, then plays one four-player Commander game per
 * "play" command and answers with the result. Every seat is a Forge AI with its own profile and search mode.
 *
 *   lab -> worker: {"t":"play","id":N,"seed":S,"timeout":secs,"log":"<file>","timeScale":1.0,
 *                   "seats":[{"deck":"<precon or .dck path>","profile":"Default","search":"max"|"maxruleattack"|"broad"|"profile"|"off"} x4]}
 *                  {"t":"quit"}
 *   worker -> lab: {"t":"ready","decks":[...],"profiles":[...]}
 *                  {"t":"progress","id":N,"turn":T}
 *                  {"t":"result","id":N,"status":"ok"|"draw"|"timeout"|"error","winner":seat|-1,"turns":T,"ms":...,
 *                   "seats":[{"lossReason":..,"lostTurn":..,"life":..,"ownTurns":..,"turnMs":..,"mulligans":..}],...}
 *
 * Search modes: "max" is what the app does on a desktop (every profile raised to Forge's maximum look-ahead),
 * "broad" is the app's Normal (the profile's sizes plus the attack search and broad discovery), "profile" uses the
 * look-ahead sizes written in the profile, "off" is the plain heuristic AI. "maxruleattack" is "max" with the attack
 * left to the heuristics, to measure what the attack search is worth.
 * "timeScale" multiplies the AI timeout; the lab multiplies the look-ahead's own limits in the profiles it hands over.
 * A seat's "rollouts" are the look-ahead samples played during its own turns (whoever decided them).
 * After a timeout the game thread cannot be stopped, so the worker reports and exits; the lab starts a new one.
 */
public final class SimWorker {
    private static Wire wire;

    public static void main(String[] args) throws Exception {
        String assets = null;
        String profiles = null;
        for (int i = 0; i < args.length - 1; i++) {
            if ("--assets".equals(args[i])) {
                assets = args[i + 1];
            } else if ("--profiles".equals(args[i])) {
                profiles = args[i + 1];
            }
        }
        if (assets == null) {
            System.err.println("usage: SimWorker --assets <dir containing res/> [--profiles <dir of .ai files>]");
            System.exit(2);
        }
        PrintStream protocolOut = new PrintStream(new FileOutputStream(FileDescriptor.out), false, StandardCharsets.UTF_8);
        System.setOut(System.err);
        System.setProperty("java.awt.headless", "true");
        wire = new Wire(protocolOut);

        GuiBase.setInterface(HeadlessGui.create(assets, () -> null));
        FModel.initialize(null, prefs -> {
            prefs.setPref(FPref.UI_ENABLE_SOUNDS, false);
            prefs.setPref(FPref.UI_ENABLE_MUSIC, false);
            prefs.setPref(FPref.UI_RECORD_REPLAYS, false);
            return null;
        });
        if (profiles != null) {
            // Forge's own profiles plus the lab's variants, merged into one folder by the lab
            AiProfileUtil.loadAllProfiles(profiles);
        }

        JsonObject ready = new JsonObject();
        ready.addProperty("t", "ready");
        JsonArray decks = new JsonArray();
        Main.preconNames().forEach(decks::add);
        ready.add("decks", decks);
        JsonArray profs = new JsonArray();
        AiProfileUtil.getAvailableProfiles().forEach(profs::add);
        ready.add("profiles", profs);
        wire.send(ready);

        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        String line;
        while ((line = in.readLine()) != null) {
            if (line.isBlank()) {
                continue;
            }
            JsonObject cmd = JsonParser.parseString(line).getAsJsonObject();
            String t = cmd.get("t").getAsString();
            if ("play".equals(t)) {
                play(cmd);
            } else if ("quit".equals(t)) {
                break;
            }
        }
        System.exit(0);
    }

    /** Follows the game on its own thread: whose turn it is, how long each player's turns took, who is out when. */
    public static final class Tracker {
        final long id;
        final Game game;
        final List<Player> seats;
        final long[] turnNanos;
        final int[] ownTurns;
        final int[] lostTurn;
        final int[] rollouts;
        int rolloutMark;
        volatile int turn;
        int current = -1;
        long turnStart;

        Tracker(long id, Game game, List<Player> seats) {
            this.id = id;
            this.game = game;
            this.seats = seats;
            turnNanos = new long[seats.size()];
            ownTurns = new int[seats.size()];
            lostTurn = new int[seats.size()];
            rollouts = new int[seats.size()];
        }

        @Subscribe
        public void on(GameEvent ev) {
            if (!(ev instanceof GameEventTurnBegan tb)) {
                return;
            }
            long now = System.nanoTime();
            closeTurn(now);
            current = seats.indexOf(game.getPlayer(tb.turnOwner()));
            turnStart = now;
            rolloutMark = FlatMonteCarloPicker.getTotalRollouts();
            if (current >= 0) {
                ownTurns[current]++;
            }
            turn = tb.turnNumber();
            markLosses();
            JsonObject p = new JsonObject();
            p.addProperty("t", "progress");
            p.addProperty("id", id);
            p.addProperty("turn", turn);
            wire.send(p);
        }

        void closeTurn(long now) {
            if (current >= 0) {
                turnNanos[current] += now - turnStart;
                rollouts[current] += FlatMonteCarloPicker.getTotalRollouts() - rolloutMark;
                current = -1;
            }
        }

        void markLosses() {
            for (int i = 0; i < seats.size(); i++) {
                if (lostTurn[i] == 0 && seats.get(i).hasLost()) {
                    lostTurn[i] = Math.max(1, turn);
                }
            }
        }
    }

    private static void play(JsonObject cmd) {
        final long id = cmd.get("id").getAsLong();
        final long started = System.currentTimeMillis();
        JsonObject res = new JsonObject();
        res.addProperty("t", "result");
        res.addProperty("id", id);
        Game game = null;
        Tracker tracker = null;
        List<RegisteredPlayer> regs = new ArrayList<>();
        try {
            MyRandom.setRandom(new Random(cmd.get("seed").getAsLong()));
            JsonArray seats = cmd.getAsJsonArray("seats");
            List<LobbyPlayer> lobby = new ArrayList<>();
            for (int i = 0; i < seats.size(); i++) {
                JsonObject s = seats.get(i).getAsJsonObject();
                Deck d = Main.loadDeck(s.get("deck").getAsString());
                RegisteredPlayer rp = RegisteredPlayer.forCommander(d);
                String commander = d.getCommanders().isEmpty() ? d.getName() : d.getCommanders().get(0).getName();
                LobbyPlayer lp = GamePlayerUtil.createAiPlayer("P" + (i + 1) + " " + commander, i, s.get("profile").getAsString());
                rp.setPlayer(lp);
                regs.add(rp);
                lobby.add(lp);
            }
            GameRules rules = HostedMatch.getDefaultRules(GameType.Commander);
            rules.setGamesPerMatch(1);
            rules.setWarnAboutAICards(false);
            Match match = new Match(rules, regs, "AI lab");
            game = match.createGame();
            game.setNoGUIUser();
            double timeScale = cmd.has("timeScale") ? cmd.get("timeScale").getAsDouble() : 1;
            game.AI_TIMEOUT = (int) Math.ceil(FModel.getPreferences().getPrefInt(FPref.MATCH_AI_TIMEOUT) * timeScale);
            game.AI_FLAT_MONTE_CARLO = true;
            game.AI_FLAT_MONTE_CARLO_MAX = false;
            game.AI_FLAT_MONTE_CARLO_LITE = false;

            List<Player> bySeat = new ArrayList<>(Collections.nCopies(regs.size(), (Player) null));
            for (Player p : game.getPlayers()) {
                bySeat.set(lobby.indexOf(p.getLobbyPlayer()), p);
            }
            for (int i = 0; i < bySeat.size(); i++) {
                String search = seats.get(i).getAsJsonObject().get("search").getAsString();
                AiController ai = ((PlayerControllerAi) bySeat.get(i).getController()).getAi();
                boolean ruleAttack = "maxruleattack".equals(search);
                BridgeGui.setLookAhead(ai, ruleAttack ? "max" : search); // the same switches the app's difficulty sets
                if (ruleAttack) {
                    ai.setFlatMonteCarloAttackOverride(false);
                }
            }
            tracker = new Tracker(id, game, bySeat);
            game.subscribeToEvents(tracker);

            final int rolloutsBefore = FlatMonteCarloPicker.getTotalRollouts();
            final int failuresBefore = FlatMonteCarloPicker.getTotalFailures();
            final Throwable[] failure = new Throwable[1];
            final Game g = game;
            Thread t = new Thread(() -> {
                try {
                    match.startGame(g);
                } catch (Throwable ex) {
                    failure[0] = ex;
                }
            }, "lab-game-" + id);
            t.setDaemon(true);
            t.start();
            t.join(cmd.get("timeout").getAsLong() * 1000L);

            boolean timedOut = t.isAlive();
            tracker.closeTurn(System.nanoTime());
            tracker.markLosses();
            res.addProperty("rollouts", FlatMonteCarloPicker.getTotalRollouts() - rolloutsBefore);
            res.addProperty("mcFailures", FlatMonteCarloPicker.getTotalFailures() - failuresBefore);
            GameOutcome outcome = game.getOutcome();
            if (timedOut) {
                res.addProperty("status", "timeout");
                res.addProperty("winner", -1);
                res.addProperty("turns", tracker.turn);
            } else if (failure[0] != null || outcome == null) {
                res.addProperty("status", "error");
                res.addProperty("winner", -1);
                res.addProperty("turns", tracker.turn);
                res.addProperty("error", failure[0] == null ? "game ended without an outcome" : failure[0].toString());
                if (failure[0] != null) {
                    failure[0].printStackTrace();
                }
            } else if (outcome.isDraw()) {
                res.addProperty("status", "draw");
                res.addProperty("winner", -1);
                res.addProperty("turns", outcome.getLastTurnNumber());
            } else {
                res.addProperty("status", "ok");
                res.addProperty("winner", regs.indexOf(outcome.getWinningPlayer()));
                res.addProperty("turns", outcome.getLastTurnNumber());
                res.addProperty("winCondition", String.valueOf(outcome.getWinCondition()));
            }
            JsonArray out = new JsonArray();
            for (int i = 0; i < bySeat.size(); i++) {
                Player p = bySeat.get(i);
                JsonObject o = new JsonObject();
                o.addProperty("lossReason", p.getOutcome() == null || p.getOutcome().lossState == null ? null : p.getOutcome().lossState.name());
                o.addProperty("lostTurn", tracker.lostTurn[i]);
                o.addProperty("life", p.getLife());
                o.addProperty("ownTurns", tracker.ownTurns[i]);
                o.addProperty("turnMs", tracker.turnNanos[i] / 1_000_000L);
                o.addProperty("rollouts", tracker.rollouts[i]);
                o.addProperty("mulligans", p.getStats().getMulliganCount());
                out.add(o);
            }
            res.add("seats", out);
        } catch (Throwable ex) {
            ex.printStackTrace();
            res.addProperty("status", "error");
            res.addProperty("winner", -1);
            res.addProperty("error", ex.toString());
        }
        res.addProperty("ms", System.currentTimeMillis() - started);
        if (game != null && cmd.has("log")) {
            writeLog(game, cmd.get("log").getAsString());
        }
        wire.send(res);
        if ("timeout".equals(res.get("status").getAsString())) {
            System.exit(3); // the stuck game thread keeps running; a fresh worker is cheaper than a wrong result
        }
    }

    private static void writeLog(Game game, String path) {
        try (PrintWriter w = new PrintWriter(path, StandardCharsets.UTF_8)) {
            List<GameLogEntry> entries = new ArrayList<>(game.getGameLog().getLogEntries(null));
            Collections.reverse(entries);
            for (GameLogEntry e : entries) {
                w.println(e.type() + "\t" + e.message());
            }
        } catch (Exception ex) {
            System.err.println("[lab] could not write the game log: " + ex);
        }
    }
}
