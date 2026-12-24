package demonstrate.bridge;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import forge.LobbyPlayer;
import forge.deck.CardPool;
import forge.game.GameEntityView;
import forge.game.GameView;
import forge.util.Localizer;
import forge.game.card.CardView;
import forge.game.event.GameEvent;
import forge.game.phase.PhaseType;
import forge.game.player.DelayedReveal;
import forge.game.player.PlayerView;
import forge.game.spellability.SpellAbilityView;
import forge.game.spellability.StackItemView;
import forge.game.zone.ZoneType;
import forge.gamemodes.match.AbstractGuiGame;
import forge.gamemodes.match.NextGameDecision;
import forge.gamemodes.match.YieldController;
import forge.gamemodes.match.Selection;
import forge.interfaces.IGameController;
import forge.item.PaperCard;
import forge.localinstance.skin.FSkinProp;
import forge.player.PlayerZoneUpdate;
import forge.trackable.TrackableCollection;
import forge.trackable.TrackableObject;
import forge.trackable.TrackableTypes;
import forge.util.FSerializableFunction;
import forge.util.ITriggerEvent;
import forge.game.player.IHasIcon;

/**
 * Forge's per-match GUI (IGuiGame) implemented as a JSON protocol.
 *
 * Three kinds of traffic leave here:
 *  - "state": a full snapshot of what the local player can see, plus the current prompt
 *    (message, button labels, which cards/players are selectable). Coalesced, sent often.
 *  - "ask": a blocking question (choose from a list, confirm, order, distribute...). The
 *    engine thread waits in Wire.ask() until the app answers.
 *  - "notice"/"gameOver": one-way events.
 */
final class BridgeGui extends AbstractGuiGame {
    private static final int FLUSH_DELAY_MS = 20;

    private final Wire wire;
    private final StateWriter writer = new StateWriter(this::mayView);
    private final ScheduledExecutorService flusher = Executors.newSingleThreadScheduledExecutor(r -> {
        Thread t = new Thread(r, "demonstrate-flush");
        t.setDaemon(true);
        return t;
    });
    private final AtomicBoolean flushScheduled = new AtomicBoolean();
    private final Object flushLock = new Object();

    private volatile PlayerView me;
    private volatile String promptMessage = "";
    /** The card the prompt is about, e.g. the one being scried; often not in any zone the app draws. */
    private volatile CardView promptCard;
    private volatile String okLabel = "OK";
    private volatile String cancelLabel = "Cancel";
    private volatile boolean okEnabled;
    private volatile boolean cancelEnabled;
    private int logSent;

    /** Phases at which the local player wants priority even with an empty stack. */
    private static final Set<PhaseType> myStops = Collections.synchronizedSet(new HashSet<>(List.of(PhaseType.MAIN1, PhaseType.MAIN2)));
    private static final Set<PhaseType> theirStops = Collections.synchronizedSet(new HashSet<>());

    BridgeGui(Wire wire) {
        this.wire = wire;
    }

    // ------------------------------------------------------------------ state push

    private void touch() {
        if (flushScheduled.compareAndSet(false, true)) {
            flusher.schedule(this::flush, FLUSH_DELAY_MS, TimeUnit.MILLISECONDS);
        }
    }

    /** Builds and sends a snapshot. The engine may be mutating views concurrently, so retry on failure. */
    private void flush() {
        flushScheduled.set(false);
        GameView gv = getGameView();
        if (gv == null) {
            return;
        }
        synchronized (flushLock) {
            if (settingUp) {
                return;   // half a board; the setup sends the whole one itself when it is in place
            }
            for (int attempt = 0; attempt < 4; attempt++) {
                try {
                    writeState(gv);
                    return;
                } catch (RuntimeException ex) {
                    // most likely a concurrent modification while the engine is mid-update
                }
            }
            touch(); // try again shortly
        }
    }

    /** Call with flushLock held. */
    private void writeState(GameView gv) {
        // A run of repeated log lines ends when the stack is empty, but only at a moment the game itself stands
        // still: waiting for the local player, or over. A snapshot is built on its own thread 20 ms after the last
        // change, and on a busy machine one fell between a trigger resolving and the trigger it sets off going on
        // the stack. The stack was empty for that instant, the run was closed there, and the rest of the same
        // triggers was written out in full: 28 log lines for a turn that takes 23 (docs/open-bugs.md A11).
        writer.holdRun = loopCount >= 2 || !(gv.isGameOver() || waitingForPlayer());
        JsonObject state = writer.game(gv, me, logSent);
        state.addProperty("t", "state");
        watchForLoop(gv);
        keepResolving(gv);
        state.add("prompt", prompt());
        logSent = state.get("logSize").getAsInt();
        out(state);
    }

    // A trigger that comes straight back each time it resolves, with nothing else on the stack: Transcendence at 20
    // life or more beside Platinum Angel ("you lose the game", "you can't lose the game"). Forge calls the game a
    // draw after 50 repeats (MagicStack.isRepeatingTrigger), but hands the local player priority on every one of
    // them, which is 50 presses of OK on a stack that never changes. From the fourth repeat on we pass for them.
    private static final int LOOP_REPEATS = 4;
    private int loopItem = -1;
    private int loopPassed = -1;
    private int loopCount;
    private String loopKey = "";
    /** While we are passing for the player: what to tell them instead of "Priority: You". */
    private String loopNote;

    private void watchForLoop(GameView gv) {
        loopNote = null;
        forge.util.collect.FCollectionView<StackItemView> stack = gv.getStack();
        if (gv.isGameOver() || stack == null || stack.isEmpty()) {
            return;   // between two repeats the stack is empty for a moment: keep the count
        }
        StackItemView top = stack.getFirst();
        if (stack.size() != 1 || !top.isTrigger() || top.isOptionalTrigger() || top.getSourceCard() == null) {
            loopCount = 0;
            loopKey = "";
            return;
        }
        // the same trigger of the same card, in the same step of the same turn
        String key = gv.getTurn() + "|" + gv.getPhase() + "|" + top.getSourceCard().getId() + "|" + top.getText();
        if (top.getId() != loopItem) {
            loopCount = key.equals(loopKey) ? loopCount + 1 : 1;
            loopKey = key;
            loopItem = top.getId();
        }
        // (parkedAtPriority: the prompt fields are those of my last priority and stay as they were while the
        // opponents hold theirs. A pass sent then went nowhere, it was not sent again for the same trigger, and the
        // game stood still with the note on screen and OK off: Ayli g201 in phase 8, twice in three runs, on The
        // Gitrog Monster's and Moraug's triggers. The prompt that parks the game thread brings the next snapshot.)
        if (loopCount >= LOOP_REPEATS && okEnabled && promptMessage.startsWith("Priority") && !parkedAtPriority()
                && loopPassed != top.getId()) {
            // not parked yet (the prompt is written before the input is queued), or the prompt is an old one: look
            // again shortly, because nothing else may bring another snapshot
            flusher.schedule(this::touch, 100, TimeUnit.MILLISECONDS);
            return;
        }
        if (loopCount >= LOOP_REPEATS && okEnabled && promptMessage.startsWith("Priority")) {
            loopNote = top.getSourceCard().getName() + "'s trigger comes back every time it resolves and nothing changes (repeat "
                    + loopCount + "). Passing for you: if nobody breaks the loop, the game is a draw after 50 repeats.";
            if (loopPassed != top.getId()) {
                loopPassed = top.getId();
                HeadlessGui.later(() -> {
                    IGameController gc = getGameController();
                    if (gc != null && !settingUp) {
                        gc.selectButtonOk();
                    }
                });
            }
        }
    }

    // "Always yes" on a pair of "you may" triggers that set each other off (two Enduring Scalelords: a counter on one
    // is the other's reason to ask) never ends: Forge answers each one from its store without a question, and its
    // repeat guard counts mandatory triggers only. So the answer is held back for a trigger that has come back more
    // than ASK_AFTER times in a row, and the player is asked again with the count. "In a row" is a chain: each trigger
    // was put on the stack by the one that resolved just before it. Six Suture Priest triggers from six creatures
    // entering together are six first links, not a chain of six. The answer stays held back until the stack is
    // empty: the loop usually has a second way in (the other Scalelord's first trigger is still under it), and a No
    // followed by ten more silent repeats would be no answer at all.
    private static final int ASK_AFTER = 10;
    /** "Always yes" answers held back, by the key Forge stores them under: how often the trigger has come back. */
    private final Map<String, Integer> heldBack = new java.util.concurrent.ConcurrentHashMap<>();

    private static String storedKey(IGameController gc, String key) {
        return gc.getYieldController().isAbilityScope() ? forge.player.AutoYieldStore.abilitySuffix(key) : key;
    }

    /** Counts the chains; Forge posts its events on the game thread. */
    public final class Repeats {
        private final forge.game.Game game;
        /** Stack item id: how many times each optional trigger is in the chain that ends with this item. */
        private final Map<Integer, Map<String, Integer>> chainOf = new HashMap<>();
        private Map<String, Integer> resolved = Map.of();

        Repeats(forge.game.Game game) {
            this.game = game;
        }

        @com.google.common.eventbus.Subscribe
        public void onPriority(forge.game.event.GameEventPlayerPriority ev) {
            if (game.getStack().isEmpty()) {   // nothing came back: every chain is over, "Always yes" holds again
                resolved = Map.of();
                chainOf.clear();
                IGameController gc = getGameController();
                for (String stored : new ArrayList<>(heldBack.keySet())) {
                    heldBack.remove(stored);
                    if (gc != null) {
                        gc.getYieldController().setTriggerDecision(stored, forge.player.AutoYieldStore.TriggerDecision.ACCEPT, false);
                    }
                }
            }
        }

        @com.google.common.eventbus.Subscribe
        public void onResolved(forge.game.event.GameEventSpellResolved ev) {
            forge.game.spellability.SpellAbilityStackInstance top = game.getStack().peek();   // still there
            Map<String, Integer> chain = top == null ? null : chainOf.remove(top.getId());
            resolved = chain == null ? Map.of() : chain;
        }

        @com.google.common.eventbus.Subscribe
        public void onCast(forge.game.event.GameEventSpellAbilityCast ev) {
            StackItemView si = ev.si();
            if (si == null || !si.isTrigger()) {
                resolved = Map.of();   // a player did something: what follows is a new chain
                return;
            }
            Map<String, Integer> chain = new HashMap<>(resolved);
            IGameController gc = getGameController();
            String key = si.getKey();
            if (si.isOptionalTrigger() && key != null && !key.isEmpty() && gc != null) {
                // counted by what the ability says, so that a loop through ever new tokens is one loop
                int times = chain.merge(forge.player.AutoYieldStore.abilitySuffix(key), 1, Integer::sum);
                String stored = storedKey(gc, key);
                if (times > ASK_AFTER && (heldBack.containsKey(stored)
                        || gc.getTriggerDecision(key) == forge.player.AutoYieldStore.TriggerDecision.ACCEPT)) {
                    heldBack.merge(stored, times - 1, Math::max);
                    gc.getYieldController().setTriggerDecision(stored, forge.player.AutoYieldStore.TriggerDecision.ASK, false);
                }
            }
            chainOf.put(si.getId(), chain);
        }
    }

    /**
     * Forge can still hand a prompt to a player who has just left the game: a concede (or a loss) lands while
     * the game thread is between two inputs, and the next "pass priority?" is then put to someone who can no
     * longer answer, which stops the game for the three AIs as well. Any input waiting on an eliminated player
     * is let go; doing it whenever a snapshot is built catches the ones that arrive late.
     */
    private void releaseInputsOfEliminatedPlayer() {
        GameView gv = getGameView();
        if (gv != null && !gv.isGameOver() && getGameController() instanceof forge.player.PlayerControllerHuman pch) {
            pch.getInputQueue().onGameOver(true);
        }
    }

    /**
     * Conceding changes who is in the game, and Forge's turn loop reads that with no locking. Doing it from
     * this thread while the game thread is mid-step can leave the player marked as lost but still in the turn
     * order, after which priority goes round the three AIs for ever. So the concession is carried out by the
     * game thread itself, the next time it is about to give anyone priority; whatever it is waiting to hear
     * from this player is let go first, so that it gets there.
     */
    private void concedeOnGameThread(GameView gv, IGameController gc) {
        forge.game.Game game = gv.getGame();
        PlayerView local = me;
        forge.game.player.Player human = game == null || local == null ? null : game.getPlayer(local);
        if (human == null || !human.isInGame() || game.isGameOver()) {
            return;
        }
        ConcedeAtNextPriority pending = new ConcedeAtNextPriority(game, human);
        game.subscribeToEvents(pending);
        pendingConcede = pending;
        wire.cancelAll(); // a dialog that is open now would otherwise have to be answered before the concession counts
        releaseInputsForPendingConcede();
        touch();
    }

    private volatile ConcedeAtNextPriority pendingConcede;

    /** Set once the app has left this game: nothing more is reported from it. */
    private volatile boolean retired;

    private void out(JsonObject o) {
        if (!retired) {
            wire.send(o);
        }
    }

    /**
     * The app has gone back to the lobby. Forge only detaches from a game that is still running (three AIs
     * playing on after a concession), so it would keep thinking in the background and its updates would be
     * mixed into the next game's. Go quiet, and have the game thread end the game at its next priority.
     */
    void retire() {
        if (retired) {
            return;
        }
        retired = true;
        wire.cancelAll();
        GameView gv = getGameView();
        forge.game.Game game = gv == null ? null : gv.getGame();
        if (game != null && !game.isGameOver()) {
            game.subscribeToEvents(new EndAtNextPriority(game));
            if (getGameController() instanceof forge.player.PlayerControllerHuman pch) {
                pch.getInputQueue().onGameOver(true);
            }
        }
    }

    /** One-shot listener; Forge posts its events on the game thread. */
    public static final class EndAtNextPriority {
        private final forge.game.Game game;

        EndAtNextPriority(forge.game.Game game) {
            this.game = game;
        }

        @com.google.common.eventbus.Subscribe
        public void onPriority(forge.game.event.GameEventPlayerPriority ev) {
            if (!game.isGameOver()) {
                game.setGameOver(forge.game.GameEndReason.Draw);
                forge.gamemodes.match.DrawOfferCoordinator.releaseInputQueues(game);
            }
        }
    }

    /**
     * Until the game thread has carried the concession out, let go of anything it asks this player. Called for
     * every snapshot, because the question may only arrive after the concede was requested (Forge leaves a gap
     * of up to a quarter second between two prompts).
     */
    private void releaseInputsForPendingConcede() {
        ConcedeAtNextPriority pending = pendingConcede;
        if (pending == null) {
            return;
        }
        if (pending.done || pending.game.isGameOver()) {
            pendingConcede = null;
            return;
        }
        if (getGameController() instanceof forge.player.PlayerControllerHuman pch) {
            pch.getInputQueue().onGameOver(true);
        }
        touch(); // look again shortly
    }

    /** One-shot listener; Forge posts its events on the game thread. */
    public static final class ConcedeAtNextPriority {
        private final forge.game.Game game;
        private final forge.game.player.Player player;
        private volatile boolean done;

        ConcedeAtNextPriority(forge.game.Game game, forge.game.player.Player player) {
            this.game = game;
            this.player = player;
        }

        @com.google.common.eventbus.Subscribe
        public void onPriority(forge.game.event.GameEventPlayerPriority ev) {
            if (done || game.isGameOver()) {
                return;
            }
            done = true;
            if (player.isInGame()) {
                player.concede();
                game.getAction().checkGameOverCondition();
                forge.gamemodes.match.DrawOfferCoordinator.releaseInputQueues(game);
            }
        }
    }

    /**
     * Listens to the game on its own thread (Forge posts its events there), for what a snapshot taken from another
     * thread cannot know:
     *  - the moments at which every mana pool is what it really is, see StateWriter.settle;
     *  - who put each spell or ability on the stack, for "you lost the game to Estrid's Door to Nothingness";
     *  - cards that went from a library to a graveyard with no log line. Forge logs a mill ("X milled A, B and C") but
     *    not the cards of "reveal until you reveal a land, put them all into your graveyard" (Mind Grind, Consuming
     *    Aberration, Mirko Vosk), so a library shrank by twenty cards with nothing said. They get one line per player.
     */
    public static final class Watch {
        private final forge.game.Game game;
        private final StateWriter writer;
        /** Library-to-graveyard moves nothing has been logged for yet: the owner's name, then the cards in order. */
        private final Map<String, List<String>> unlogged = new java.util.LinkedHashMap<>();

        Watch(forge.game.Game game, StateWriter writer) {
            this.game = game;
            this.writer = writer;
        }

        @com.google.common.eventbus.Subscribe
        public void onPriority(forge.game.event.GameEventPlayerPriority ev) {
            sayUnlogged(null);
            writer.settle(game);
        }

        @com.google.common.eventbus.Subscribe
        public void onPhase(forge.game.event.GameEventTurnPhase ev) {
            writer.settle(game);
        }

        @com.google.common.eventbus.Subscribe
        public void onCast(forge.game.event.GameEventSpellAbilityCast ev) {
            writer.settle(game);
            StackItemView si = ev.si();
            if (si != null && si.getSourceCard() != null && si.getActivatingPlayer() != null) {
                writer.usedBy(si.getSourceCard().getName(), si.getActivatingPlayer().getId());
            }
        }

        @com.google.common.eventbus.Subscribe
        public void onResolved(forge.game.event.GameEventSpellResolved ev) {
            CardView host = ev.spell() == null ? null : ev.spell().getHostCard();
            sayUnlogged(host == null ? null : host.getName());
            writer.settle(game);
        }

        @com.google.common.eventbus.Subscribe
        public void onMove(forge.game.event.GameEventCardChangeZone ev) {
            if (ev.card() != null && ev.from() != null && ev.to() != null && ev.from().zoneType() == ZoneType.Library
                    && ev.to().zoneType() == ZoneType.Graveyard && ev.from().player() != null) {
                unlogged.computeIfAbsent(ev.from().player().getName(), k -> new ArrayList<>()).add(ev.card().getName());
            }
        }

        @com.google.common.eventbus.Subscribe
        public void onLog(forge.game.event.GameEventAddLog ev) {
            if (ev.message() != null && ev.message().contains(" milled ")) {
                unlogged.clear();   // Forge has named them itself
            }
        }

        @com.google.common.eventbus.Subscribe
        public void onSurveil(forge.game.event.GameEventSurveil ev) {
            unlogged.clear();   // logged as a count; what went to the graveyard is that player's own business to announce
        }

        private void sayUnlogged(String source) {
            if (unlogged.isEmpty()) {
                return;
            }
            unlogged.forEach((who, cards) -> game.getGameLog().add(forge.game.GameLogEntryType.ZONE_CHANGE,
                    (source == null ? "" : source + ": ") + who + " put " + cards.size() + (cards.size() == 1 ? " card" : " cards")
                    + " from library into graveyard: " + String.join(", ", cards) + "."));
            unlogged.clear();
        }
    }

    private boolean watching;

    // ---- the "setup" test hook
    //
    // The board is replaced on a second engine thread, which is only safe while the game's own thread stands still:
    // parked in the local player's "pass priority?" prompt, with nothing on its way that would release it. Three
    // things used to get in between (docs/open-bugs.md, A12):
    //  - a command read just before the setup ("ok" from a test that passes until its turn comes) was still queued
    //    for the UI thread when the setup started on its own thread, and set the game going under it;
    //  - a snapshot built in the middle of the setup (new life totals, old turn) could be written after "setupDone",
    //    and a test that pressed OK on it passed priority on the new board before any snapshot had shown that board:
    //    it waited for turn 5 while the game ran on to turn 77;
    //  - the snapshot thread read zones the setup was emptying.
    // So the setup takes its turn on the UI thread behind every earlier command, starts only when the game thread is
    // parked at priority, and from then until "setupDone" commands are dropped, the automatic passes hold off and no
    // snapshot is sent. The last thing before "setupDone" is the snapshot of the finished board with its prompt.

    private volatile boolean settingUp;

    /** The game thread is waiting for the local player in some prompt: nothing changes until they answer. */
    private boolean waitingForPlayer() {
        return getGameController() instanceof forge.player.PlayerControllerHuman pch && pch.getInputQueue().getInput() != null;
    }

    /** The game thread is waiting in the local player's "pass priority?" prompt (the input is taken off before the thread is released). */
    private boolean parkedAtPriority() {
        return getGameController() instanceof forge.player.PlayerControllerHuman pch
                && pch.getInputQueue().getInput() instanceof forge.gamemodes.match.input.InputPassPriority;
    }

    /**
     * Runs `replace` once the game thread stands still at the local player's priority; `setupOver` must follow it.
     * Gives up through `fail` when that has not come about in twenty seconds (a question is up, or it is nobody's
     * turn to act but an opponent's).
     */
    void setupWhenParked(Runnable replace, java.util.function.Consumer<String> fail) {
        setupWhenParked(replace, fail, System.nanoTime() + TimeUnit.SECONDS.toNanos(20));
    }

    private void setupWhenParked(Runnable replace, java.util.function.Consumer<String> fail, long deadline) {
        HeadlessGui.later(() -> {
            if (retired) {
                fail.accept("that game is over");
            } else if (parkedAtPriority()) {
                synchronized (flushLock) {   // a snapshot being built is written out first
                    settingUp = true;
                }
                replace.run();
            } else if (System.nanoTime() > deadline) {
                fail.accept("the player does not hold priority");
            } else {
                flusher.schedule(() -> setupWhenParked(replace, fail, deadline), 10, TimeUnit.MILLISECONDS);
            }
        });
    }

    /**
     * The board has been replaced by the "setup" test hook; called on a game thread once it is in place. Forge's dev
     * mode sets the turn number without telling the view (the app said "Turn 1" until the next turn began), and the
     * prompt that was up keeps the marks worked out for the old board (no card was highlighted as playable until
     * something was done). So: the turn goes to the view, the pools of the new board are taken as settled, the
     * "pass priority?" prompt is shown again, which works its marks out afresh, and the new board is sent.
     */
    void afterSetup(forge.game.Game game) {
        game.updateTurnForView();
        writer.forget();
        writer.settle(game);
        // the snapshot below waits for this (two seconds at most), so that it carries the new prompt
        java.util.concurrent.CountDownLatch shown = new java.util.concurrent.CountDownLatch(1);
        HeadlessGui.later(() -> {
          try {
            if (getGameController() instanceof forge.player.PlayerControllerHuman pch
                    && pch.getInputProxy().getInput() instanceof forge.gamemodes.match.input.InputPassPriority waiting) {
                try {
                    // the playable cards are worked out once, as priority is given, and kept: drop the old board's
                    java.lang.reflect.Field kept = forge.player.PlayerControllerHuman.class.getDeclaredField("cachedActionableCards");
                    kept.setAccessible(true);
                    kept.set(pch, null);
                } catch (ReflectiveOperationException | RuntimeException ex) {
                    System.err.println("[bridge] setup: could not drop the playable cards of the old board: " + ex);
                }
                waiting.showMessageInitial();
            }
          } finally {
            shown.countDown();
          }
        });
        try {
            shown.await(2, TimeUnit.SECONDS);
        } catch (InterruptedException ex) {
            Thread.currentThread().interrupt();
        }
        GameView gv = getGameView();
        synchronized (flushLock) {
            for (int attempt = 0; gv != null && attempt < 100; attempt++) {
                try {
                    writeState(gv);
                    return;
                } catch (RuntimeException ex) {
                    try {
                        Thread.sleep(10);
                    } catch (InterruptedException ie) {
                        Thread.currentThread().interrupt();
                        return;
                    }
                }
            }
        }
        System.err.println("[bridge] setup: the new board could not be sent before \"setupDone\"");
    }

    /** The setup has ended, whether or not it worked: commands and snapshots go their usual way again. */
    void setupOver() {
        settingUp = false;
        touch();
    }

    // Auto on a cost that what is floating and what can still be tapped cannot finish ({1}{G} with four colorless):
    // Forge disables the button, but a press that arrives anyway (Return, a script, a click that was already on its
    // way) was carried out, and the AI's payment routine took the part it could find mana for off the cost and then
    // gave up, leaving "Pay Mana Cost: {G}" beside a pool that still showed all its mana. Such a press is refused
    // here, and the prompt says why the button is off.
    private static java.lang.reflect.Field payField(String name) {
        try {
            java.lang.reflect.Field f = forge.gamemodes.match.input.InputPayMana.class.getDeclaredField(name);
            f.setAccessible(true);
            return f;
        } catch (ReflectiveOperationException | RuntimeException ex) {
            System.err.println("[bridge] InputPayMana." + name + " is not there: " + ex);
            return null;
        }
    }

    private static final java.lang.reflect.Field AUTO_KNOWN = payField("autoPayManaSourcesKnown");
    private static final java.lang.reflect.Field AUTO_SOURCES = payField("autoPayManaSources");
    private static final java.lang.reflect.Field COST_LEFT = payField("manaCost");

    /** Why Auto cannot pay the cost that is being asked for, or null when it can (or nothing is being paid). */
    private String autoPayBlocked() {
        try {
            if (AUTO_KNOWN == null || AUTO_SOURCES == null || !(getGameController() instanceof forge.player.PlayerControllerHuman pch)
                    || !(pch.getInputProxy().getInput() instanceof forge.gamemodes.match.input.InputPayMana paying)
                    || !Localizer.getInstance().getMessage("lblAuto").equals(okLabel)
                    || !AUTO_KNOWN.getBoolean(paying) || AUTO_SOURCES.get(paying) != null) {
                return null;
            }
            Object left = COST_LEFT == null ? null : COST_LEFT.get(paying);
            return "Auto can't pay " + (left == null ? "this" : left) + ": your floating mana and what you can still tap don't cover it. "
                    + "Pay what you can by hand, or cancel.";
        } catch (ReflectiveOperationException | RuntimeException ex) {
            return null;
        }
    }

    /**
     * A15: in a mana payment the sources to tap come only as Forge's highlights, worked out on the pooled game thread
     * that has just tapped the last source. Now and then (six suite runs in many, always right after the first tap)
     * that list came out empty while untapped lands of the right color were there, and nothing changed afterwards to
     * work it out again: no land was marked until the payment ended (clicking one still paid). When a payment shows no
     * source and is not in the middle of a tap, the bridge works the list out itself as the snapshot is built, and
     * looks once more a moment later for the same prompt.
     */
    private void paymentSources(JsonArray actionable) {
        if (!actionable.isEmpty() || !(getGameController() instanceof forge.player.PlayerControllerHuman pch)
                || !(pch.getInputProxy().getInput() instanceof forge.gamemodes.match.input.InputPayMana paying)
                || paying.isActivatingManaAbility()) {
            return;
        }
        try {
            for (CardView c : pch.getActionableCards(true, null)) {
                actionable.add(c.getId());
            }
            if (!actionable.isEmpty()) {
                System.err.println("[bridge] payment prompt came with no source to tap; worked out again: " + actionable.size());
            }
        } catch (RuntimeException ex) {
            System.err.println("[bridge] payment sources: " + ex);
        }
        if (actionable.isEmpty() && rechecked != paying) {
            rechecked = paying;
            flusher.schedule(this::touch, 150, TimeUnit.MILLISECONDS);
        }
    }

    /** The payment prompt whose empty sources were looked at again (paymentSources), so it is done once each. */
    private volatile Object rechecked;

    private JsonObject prompt() {
        releaseInputsForPendingConcede();
        JsonObject p = new JsonObject();
        PlayerView local = me;
        if (local != null && local.getHasLost()) {
            // an eliminated player gets no further input, so the last prompt would otherwise stay up for good
            releaseInputsOfEliminatedPlayer();
            p.addProperty("message", "You are out of the game.");
            p.addProperty("okLabel", "OK");
            p.addProperty("cancelLabel", "Cancel");
            p.addProperty("okEnabled", false);
            p.addProperty("cancelEnabled", false);
            for (String key : List.of("selectableCards", "actionableCards", "selectablePlayers", "selectableStack", "chosen", "chosenPlayers")) {
                p.add(key, new JsonArray());
            }
            return p;
        }
        String looping = loopNote;
        p.addProperty("message", looping != null ? looping : energyQuestion(tidy(promptMessage)));
        p.addProperty("okLabel", okLabel);
        // Proliferate turns Cancel into a button that selects in turns everything of mine, everything, nothing;
        // Forge labels it with the bare word for what the next press selects.
        String cancelWords = cancelLabel;
        if (promptMessage != null && promptMessage.contains("for proliferate") && cancelWords != null) {
            cancelWords = switch (cancelWords.toLowerCase(java.util.Locale.ROOT)) {
                case "mine" -> "Select mine";
                case "all" -> "Select all";
                case "none", "clear all" -> "Clear";
                default -> cancelWords;
            };
        }
        p.addProperty("cancelLabel", cancelWords);
        String noAuto = looping == null ? autoPayBlocked() : null;
        if (noAuto != null) {
            p.addProperty("autoWhy", noAuto);
        }
        p.addProperty("okEnabled", okEnabled && looping == null && noAuto == null);
        p.addProperty("cancelEnabled", cancelEnabled && looping == null);
        IGameController controller = getGameController();
        GameView view = getGameView();
        if (controller instanceof forge.player.PlayerControllerHuman pch && view != null && looping == null) {
            StackItemView top = view.peekStack();
            if (top != null && top.isOptionalTrigger() && pch.getInputProxy().getInput() instanceof forge.gamemodes.match.input.InputConfirm) {
                Integer repeats = top.getKey() == null ? null : heldBack.get(storedKey(controller, top.getKey()));
                if (repeats == null) {
                    p.addProperty("optionalTrigger", true);   // "Always yes" can be offered beside Yes and No
                } else {
                    // "Always yes" was the answer until now: say why the question is back (see Repeats)
                    p.addProperty("repeats", repeats);
                    p.addProperty("message", p.get("message").getAsString() + "\nThis has repeated " + repeats + " times.");
                }
            }
            int kept = heldBack.size();
            for (var e : controller.getYieldController().getAutoTriggers()) {
                kept += e.getValue() == forge.player.AutoYieldStore.TriggerDecision.ASK ? 0 : 1;
            }
            if (kept > 0) {
                p.addProperty("autoAnswers", kept);
            }
        }
        CardView about = promptCard;
        if (about != null) {
            p.add("card", writer.card(about));
        }
        Selection sel = getSelection();
        JsonArray selectable = new JsonArray();
        JsonArray actionable = new JsonArray();
        JsonArray chosen = new JsonArray();
        JsonArray chosenPlayers = new JsonArray();
        JsonArray players = new JsonArray();
        JsonArray stackItems = new JsonArray();
        if (sel != null) {
            for (CardView c : sel.cards()) {
                selectable.add(c.getId());
            }
            for (CardView c : sel.actionable()) {
                actionable.add(c.getId());
            }
            for (TrackableObject t : sel.targets()) {
                if (t instanceof PlayerView) {
                    players.add(t.getId());
                } else if (t instanceof StackItemView) {
                    stackItems.add(t.getId());
                } else if (t instanceof CardView) {
                    selectable.add(t.getId());
                }
            }
            for (TrackableObject t : sel.chosen()) {
                // card and player ids are separate number spaces
                if (t instanceof PlayerView) {
                    chosenPlayers.add(t.getId());
                } else if (t instanceof CardView) {
                    chosen.add(t.getId());
                }
            }
            p.addProperty("min", sel.min());
            p.addProperty("max", sel.max());
        }
        // The London-mulligan prompt accepts clicks on the hand without announcing them as selectable.
        GameView gv = getGameView();
        if (local != null && gv != null && gv.isMulligan() && !okEnabled && local.getHand() != null) {
            for (CardView c : local.getHand()) {
                selectable.add(c.getId());
            }
        }
        paymentSources(actionable);
        p.add("selectableCards", selectable);
        p.add("actionableCards", actionable);
        p.add("selectablePlayers", players);
        p.add("selectableStack", stackItems);
        p.add("chosen", chosen);
        p.add("chosenPlayers", chosenPlayers);
        return p;
    }

    // ------------------------------------------------------------------ commands from the app

    static void setStops(JsonObject cmd) {
        readStops(cmd.getAsJsonArray("mine"), myStops);
        readStops(cmd.getAsJsonArray("theirs"), theirStops);
        // Forge's "auto-pass if no actions": a priority prompt is passed for me when nothing in my hand, on the
        // battlefield or in the command zone, graveyard or exile can be played (mana abilities do not count), the
        // same scan that lights up playable cards. Left as it is when the message does not say (the bridge tests).
        if (cmd.has("autoPass")) {
            forge.model.FModel.getPreferences().setPref(forge.localinstance.properties.ForgePreferences.FPref.YIELD_AUTO_PASS_NO_ACTIONS,
                    cmd.get("autoPass").getAsBoolean());
        }
    }

    private static void readStops(JsonArray names, Set<PhaseType> into) {
        if (names == null) {
            return;
        }
        Set<PhaseType> next = new HashSet<>();
        for (JsonElement e : names) {
            try {
                next.add(PhaseType.valueOf(e.getAsString()));
            } catch (IllegalArgumentException ignored) {
            }
        }
        synchronized (into) {
            into.clear();
            into.addAll(next);
        }
    }

    // "Resolve all": Forge's own yield until the stack is empty. Set in the moment the engine is putting up its next
    // "pass priority?" prompt, the yield is on but nothing answers that prompt. So the request is kept here until the
    // stack is empty or Forge interrupts it (an opponent's spell, an attack), and a prompt left waiting is answered.
    private volatile boolean resolvingStack;

    @Override
    public void applyYieldUpdate(forge.gamemodes.match.YieldUpdate update) {
        if (update instanceof forge.gamemodes.match.YieldUpdate.StackYield u && !u.active()) {
            stopResolving();   // interrupted
        }
        super.applyYieldUpdate(update);
    }

    private void keepResolving(GameView gv) {
        if (!resolvingStack) {
            return;
        }
        if (gv.isGameOver() || gv.peekStack() == null) {
            stopResolving();
            return;
        }
        IGameController gc = getGameController();
        if (gc == null || me == null || !okEnabled || !promptMessage.startsWith("Priority")) {
            return;
        }
        int top = gv.peekStack().getId();
        HeadlessGui.later(() -> {
            if (!resolvingStack || settingUp) {
                return;
            }
            if (!gc.getYieldController().autoPassUntilStackEmpty()) {
                gc.sendYieldUpdate(new forge.gamemodes.match.YieldUpdate.StackYield(me, true, true));
            } else if (gc instanceof forge.player.PlayerControllerHuman pch
                    && pch.getInputProxy().getInput() instanceof forge.gamemodes.match.input.InputPassPriority) {
                // the yield is set, but this prompt was put up just before it was: answer it, once
                if (nudged != top) {
                    nudged = top;
                    gc.selectButtonOk();
                }
            } else {
                touch();   // the engine is still busy: look again
            }
        });
    }

    private int nudged = -1;

    /** Forge waits 0.4 s before each automatic pass so that a resolving spell can be seen: 14 s for 36 triggers. */
    private static final int FAST_FROM = 6;

    private void stopResolving() {
        resolvingStack = false;
        IGameController gc = getGameController();
        if (gc != null) {
            gc.getYieldController().setPref(forge.localinstance.properties.ForgePreferences.FPref.YIELD_SKIP_RESOLVE_DELAY, "false");
        }
    }

    /** Runs on the bridge's EDT thread. */
    void act(JsonObject cmd) {
        IGameController gc = getGameController();
        GameView gv = getGameView();
        if (gc == null || gv == null) {
            return;
        }
        String type = cmd.get("t").getAsString();
        if (settingUp) {
            // meant for the board that is being taken away; on the new one it would be a press nobody made
            System.err.println("[bridge] setup: \"" + type + "\" arrived while the board was being replaced and was dropped");
            return;
        }
        switch (type) {
            case "ok" -> {
                if (autoPayBlocked() != null) {
                    flashIncorrectAction();   // the cost and the pool stay as they are; the prompt says why
                } else {
                    gc.selectButtonOk();
                }
            }
            case "cancel" -> gc.selectButtonCancel();
            case "card" -> {
                CardView c = gv.getTracker().getObj(TrackableTypes.CardViewType, cmd.get("id").getAsInt());
                boolean secondary = cmd.has("button") && cmd.get("button").getAsInt() == 3;
                if (c == null || !gc.selectCard(c, null, secondary ? SECONDARY_CLICK : PRIMARY_CLICK)) {
                    flashIncorrectAction();
                }
            }
            case "player" -> {
                PlayerView p = gv.getTracker().getObj(TrackableTypes.PlayerViewType, cmd.get("id").getAsInt());
                if (p != null) {
                    gc.selectPlayer(p, null);
                }
            }
            case "stack" -> {
                StackItemView s = gv.getTracker().getObj(TrackableTypes.StackItemViewType, cmd.get("id").getAsInt());
                if (s != null) {
                    gc.selectStackItem(s);
                }
            }
            case "mana" -> gc.useMana(manaByte(cmd.get("color").getAsString()));
            case "undo" -> gc.undoLastAction();
            case "attackAll" -> gc.alphaStrike();
            case "resolveStack" -> {
                // pass priority for me until the stack is empty; an opponent's spell or attack stops it (Forge's
                // YIELD_INTERRUPT_* settings), and so does any question the engine has for me
                if (me != null && gv.peekStack() != null) {
                    resolvingStack = true;
                    gc.getYieldController().setPref(forge.localinstance.properties.ForgePreferences.FPref.YIELD_SKIP_RESOLVE_DELAY, String.valueOf(gv.getStack().size() >= FAST_FROM));
                    gc.sendYieldUpdate(new forge.gamemodes.match.YieldUpdate.StackYield(me, true, true));
                }
            }
            case "alwaysYes" -> {
                // Forge's "Always Yes" for the optional trigger being asked about (Soul's Attendant's "you may gain
                // 1 life"): the ability is used without a question for the rest of the game. Forge answers the
                // question that is up as well.
                StackItemView top = gv.peekStack();
                if (top != null && top.isOptionalTrigger() && top.getKey() != null) {
                    gc.setTriggerDecision(top.getKey(), forge.player.AutoYieldStore.TriggerDecision.ACCEPT, gc.getYieldController().isAbilityScope());
                }
            }
            case "askAgain" -> {
                heldBack.clear();
                List<String> keys = new ArrayList<>();
                gc.getYieldController().getAutoTriggers().forEach(e -> keys.add(e.getKey()));
                for (String key : keys) {
                    gc.setTriggerDecision(key, forge.player.AutoYieldStore.TriggerDecision.ASK, false);
                }
            }
            case "endTurn" -> {
                if (me != null) {
                    YieldController.endTurn(gc, me);
                }
            }
            case "concede" -> {
                concedeOnGameThread(gv, gc);
            }
            case "quitMatch" -> {
                retire();
                gc.nextGameDecision(NextGameDecision.QUIT);
            }
            default -> System.err.println("[bridge] unknown action: " + type);
        }
        touch();
    }

    private static ITriggerEvent click(int button) {
        return new ITriggerEvent() {
            @Override public int getButton() { return button; }
            @Override public int getX() { return 0; }
            @Override public int getY() { return 0; }
        };
    }

    /** A click by the person; without an event Forge means "the rules are putting this ability on the stack". */
    private static final ITriggerEvent PRIMARY_CLICK = click(1);
    /** What Forge's inputs read as a right click: "take this creature out of combat". */
    private static final ITriggerEvent SECONDARY_CLICK = click(3);

    @Override
    public boolean canPickStackTargets() {
        return true;
    }

    private static byte manaByte(String color) {
        return switch (color) {
            case "W" -> forge.card.MagicColor.WHITE;
            case "U" -> forge.card.MagicColor.BLUE;
            case "B" -> forge.card.MagicColor.BLACK;
            case "R" -> forge.card.MagicColor.RED;
            case "G" -> forge.card.MagicColor.GREEN;
            default -> (byte) forge.card.mana.ManaAtom.COLORLESS;   // a mana type, not MagicColor's 0
        };
    }

    // ------------------------------------------------------------------ asks

    private JsonObject item(Object o, String label) {
        JsonObject it = new JsonObject();
        it.addProperty("label", tidy(label != null ? label : String.valueOf(o)));
        try {
            if (o instanceof CardView c) {
                it.add("card", writer.card(c));
            } else if (o instanceof PlayerView p) {
                it.addProperty("player", p.getId());
            } else if (o instanceof SpellAbilityView sa) {
                it.addProperty("enabled", sa.canPlay());
                if (sa.getHostCard() != null) {
                    it.addProperty("hostCard", sa.getHostCard().getId());
                }
            } else if (o instanceof StackItemView si) {
                it.addProperty("stackItem", si.getId());
            } else if (o instanceof PaperCard pc) {
                it.addProperty("cardName", pc.getName());
            }
        } catch (RuntimeException ex) {
            // label alone is enough to choose by
        }
        return it;
    }

    private <T> JsonArray items(List<T> list, FSerializableFunction<T, String> display) {
        JsonArray a = new JsonArray();
        if (list != null) {
            for (T o : list) {
                a.add(item(o, display != null ? display.apply(o) : null));
            }
        }
        return a;
    }

    private JsonElement ask(JsonObject request) {
        for (String key : List.of("title", "message")) {
            if (request.has(key) && request.get(key).isJsonPrimitive()) {
                request.addProperty(key, tidy(request.get(key).getAsString()));
            }
        }
        if (retired) {
            return com.google.gson.JsonNull.INSTANCE;
        }
        ConcedeAtNextPriority conceding = pendingConcede;
        if (conceding != null && !conceding.done) {
            return com.google.gson.JsonNull.INSTANCE; // on the way out: every question gets its default answer
        }
        flush(); // the app should see the board this question is about
        return wire.ask(request);
    }

    private static List<Integer> indices(JsonElement answer, int size) {
        List<Integer> out = new ArrayList<>();
        if (answer != null && answer.isJsonArray()) {
            for (JsonElement e : answer.getAsJsonArray()) {
                int i = e.getAsInt();
                if (i >= 0 && i < size && !out.contains(i)) {
                    out.add(i);
                }
            }
        }
        return out;
    }

    @Override
    public <T> List<T> getChoices(String message, int min, int max, List<T> choices, List<T> selected, FSerializableFunction<T, String> display) {
        if (choices == null || choices.isEmpty()) {
            return new ArrayList<>();
        }
        JsonObject req = new JsonObject();
        req.addProperty("kind", "choose");
        req.addProperty("title", message);
        req.addProperty("min", min);
        req.addProperty("max", max);
        req.add("items", items(choices, display));
        JsonArray pre = new JsonArray();
        if (selected != null) {
            for (T s : selected) {
                int i = choices.indexOf(s);
                if (i >= 0) {
                    pre.add(i);
                }
            }
        }
        req.add("preselected", pre);
        List<Integer> picked = indices(ask(req), choices.size());
        List<T> result = new ArrayList<>();
        for (int i : picked) {
            if (max < 0 || result.size() < max) {
                result.add(choices.get(i));
            }
        }
        // never hand the engine fewer than it required
        for (int i = 0; result.size() < min && i < choices.size(); i++) {
            if (!result.contains(choices.get(i))) {
                result.add(choices.get(i));
            }
        }
        return result;
    }

    @Override
    public <T> OrderResult<T> order(String title, String top, int remainingObjectsMin, int remainingObjectsMax, List<T> sourceChoices,
            List<T> destChoices, CardView referenceCard, boolean sideboardingMode, boolean showRememberCheckbox) {
        List<T> all = new ArrayList<>();
        if (sourceChoices != null) {
            all.addAll(sourceChoices);
        }
        int sourceCount = all.size();
        if (destChoices != null) {
            all.addAll(destChoices);
        }
        if (title != null && title.contains("simultaneous abilities") && interchangeable(all)) {
            // Soul Warden three times over and six creatures entering: eighteen abilities that say the same thing.
            // Whatever order they go on the stack, the result is the same, so nobody is asked.
            return new OrderResult<>(all, false);
        }
        JsonObject req = new JsonObject();
        req.addProperty("kind", "order");
        req.addProperty("title", title);
        if (showRememberCheckbox) {
            req.addProperty("canRemember", true);
        }
        req.addProperty("top", top);
        req.addProperty("sourceCount", sourceCount);
        req.addProperty("remainingMin", remainingObjectsMin);
        req.addProperty("remainingMax", remainingObjectsMax);
        req.add("items", items(all, null));
        if (referenceCard != null) {
            req.add("card", writer.card(referenceCard));
        }
        JsonElement answer = ask(req);
        // {"order": [...], "remember": true}: the same abilities triggering together again are put in this order unasked
        boolean remember = false;
        if (answer != null && answer.isJsonObject()) {
            JsonObject a = answer.getAsJsonObject();
            remember = showRememberCheckbox && a.has("remember") && a.get("remember").getAsBoolean();
            answer = a.get("order");
        }
        List<T> ordered = new ArrayList<>();
        if (answer != null && answer.isJsonArray()) {
            for (int i : indices(answer, all.size())) {
                ordered.add(all.get(i));
            }
        } else {
            // cancelled: keep the engine's order, moving exactly as many as it requires
            if (destChoices != null) {
                ordered.addAll(destChoices);
            }
            int mustMove = Math.max(0, sourceCount - Math.max(0, remainingObjectsMax));
            for (int i = 0; i < mustMove; i++) {
                ordered.add(all.get(i));
            }
        }
        return new OrderResult<>(ordered, remember);
    }

    /**
     * Simultaneous abilities whose order cannot matter: the same words from cards of the same name, none of them
     * with a target. Forge only skips its question when the triggering object is the same too, which is never the
     * case for "whenever another creature enters" and several creatures.
     */
    private static <T> boolean interchangeable(List<T> abilities) {
        if (abilities == null || abilities.size() < 2) {
            return false;
        }
        String first = null;
        for (T o : abilities) {
            if (!(o instanceof SpellAbilityView sa) || sa.getHostCard() == null) {
                return false;
            }
            String text = String.valueOf(sa);
            int context = text.indexOf(" [");
            if (context > 0 && text.indexOf("Target", context) >= 0) {
                return false;
            }
            String key = sa.getHostCard().getName() + "|" + (context > 0 ? text.substring(0, context) : text);
            if (first == null) {
                first = key;
            } else if (!first.equals(key)) {
                return false;
            }
        }
        return true;
    }

    private int option(String kind, String title, String message, List<String> options, int defaultOption, CardView card) {
        JsonObject req = new JsonObject();
        req.addProperty("kind", kind);
        req.addProperty("title", title);
        req.addProperty("message", message);
        JsonArray opts = new JsonArray();
        for (String s : options) {
            opts.add(s);
        }
        req.add("options", opts);
        req.addProperty("default", defaultOption);
        if (card != null) {
            req.add("card", writer.card(card));
        }
        JsonElement answer = ask(req);
        if (answer != null && answer.isJsonPrimitive()) {
            int i = answer.getAsInt();
            if (i >= 0 && i < options.size()) {
                return i;
            }
        }
        return defaultOption;
    }

    @Override
    public boolean showConfirmDialog(String message, String title, String yesButtonText, String noButtonText, boolean defaultYes) {
        return option("confirm", title, message, List.of(yesButtonText, noButtonText), defaultYes ? 0 : 1, null) == 0;
    }

    @Override
    public int showOptionDialog(String message, String title, FSkinProp icon, List<String> options, int defaultOption) {
        return option("confirm", title, message, options, defaultOption, null);
    }

    @Override
    public boolean confirm(CardView c, String question, boolean defaultIsYes, List<String> options) {
        List<String> opts = options == null || options.size() < 2 ? List.of("Yes", "No") : options;
        return option("confirm", c == null ? "" : c.getName(), question, opts, defaultIsYes ? 0 : 1, c) == 0;
    }

    @Override
    public String showInputDialog(String message, String title, FSkinProp icon, String initialInput, List<String> inputOptions, boolean isNumeric) {
        JsonObject req = new JsonObject();
        req.addProperty("kind", "input");
        req.addProperty("title", title);
        req.addProperty("message", message);
        req.addProperty("initial", initialInput);
        req.addProperty("numeric", isNumeric);
        JsonArray opts = new JsonArray();
        if (inputOptions != null) {
            for (String s : inputOptions) {
                opts.add(s);
            }
        }
        req.add("options", opts);
        JsonElement answer = ask(req);
        return answer != null && answer.isJsonPrimitive() ? answer.getAsString() : null;
    }

    @Override
    public SpellAbilityView getAbilityToPlay(CardView hostCard, List<SpellAbilityView> abilities, ITriggerEvent triggerEvent) {
        if (abilities == null || abilities.isEmpty()) {
            return null;
        }
        if (triggerEvent == null && abilities.size() == 1) {
            // not a click: the rules are playing this (a triggered ability, say), which is never "playable" by hand
            return abilities.get(0);
        }
        if (abilities.size() == 1 && !abilities.get(0).promptIfOnlyPossibleAbility()) {
            return abilities.get(0).canPlay() ? abilities.get(0) : null;
        }
        JsonObject req = new JsonObject();
        req.addProperty("kind", "choose");
        req.addProperty("title", "Choose ability to play");
        req.addProperty("min", 0);
        req.addProperty("max", 1);
        JsonArray rows = items(abilities, null);
        explainLoyaltyAbilities(hostCard, rows);
        req.add("items", rows);
        req.add("preselected", new JsonArray());
        if (hostCard != null) {
            req.add("card", writer.card(hostCard));
        }
        List<Integer> picked = indices(ask(req), abilities.size());
        if (picked.isEmpty()) {
            return null;
        }
        SpellAbilityView sa = abilities.get(picked.get(0));
        return triggerEvent == null || sa.canPlay() ? sa : null;
    }

    private static final java.util.regex.Pattern LOYALTY_COST = java.util.regex.Pattern.compile("^\\s*([+\\-\u2212]?)(\\d+|X):");

    /**
     * A planeswalker's abilities: each row gets its loyalty cost apart from the words ("loyalty": "+1", "-3", "0"), and a
     * row that cannot be chosen says why ("why"): used this turn already, not enough loyalty, or not the moment for it.
     */
    private void explainLoyaltyAbilities(CardView hostCard, JsonArray rows) {
        try {
            GameView gv = getGameView();
            forge.game.Game game = gv == null ? null : gv.getGame();
            forge.game.card.Card card = game == null || hostCard == null ? null : game.findById(hostCard.getId());
            if (card == null || !card.isPlaneswalker()) {
                return;
            }
            int loyalty = card.getCurrentLoyalty();
            forge.game.player.Player turn = game.getPhaseHandler().getPlayerTurn();
            PhaseType phase = game.getPhaseHandler().getPhase();
            boolean myMain = turn != null && turn.equals(card.getController()) && phase != null && phase.isMain() && game.getStack().isEmpty();
            for (JsonElement e : rows) {
                JsonObject row = e.getAsJsonObject();
                java.util.regex.Matcher m = LOYALTY_COST.matcher(row.get("label").getAsString());
                if (!m.find()) {
                    continue;
                }
                boolean minus = !m.group(1).isEmpty() && !"+".equals(m.group(1));
                row.addProperty("loyalty", (minus ? "\u2212" : "0".equals(m.group(2)) ? "" : "+") + m.group(2));
                if (!row.has("enabled") || row.get("enabled").getAsBoolean()) {
                    continue;
                }
                int need = "X".equals(m.group(2)) ? 0 : Integer.parseInt(m.group(2));
                if (card.getPlaneswalkerAbilityActivated() > 0) {
                    row.addProperty("why", "Already used an ability this turn");
                } else if (minus && need > loyalty) {
                    row.addProperty("why", "Needs " + need + " loyalty, has " + loyalty);
                } else if (!myMain) {
                    row.addProperty("why", "Only in your main phase, with an empty stack");
                }
            }
        } catch (RuntimeException ex) {
            System.err.println("[bridge] loyalty abilities: " + ex);
        }
    }

    private List<Integer> distribute(String title, int total, JsonArray targets, boolean atLeastOne, boolean maySkip, JsonObject extra) {
        JsonObject req = extra != null ? extra : new JsonObject();
        req.addProperty("kind", "distribute");
        req.addProperty("title", title);
        req.addProperty("total", total);
        req.addProperty("atLeastOne", atLeastOne);
        req.addProperty("maySkip", maySkip);
        req.add("items", targets);
        JsonElement answer = ask(req);
        if (answer == null || !answer.isJsonArray() || answer.getAsJsonArray().size() != targets.size()) {
            return null;
        }
        List<Integer> amounts = new ArrayList<>();
        int sum = 0;
        for (JsonElement e : answer.getAsJsonArray()) {
            int n = Math.max(0, e.getAsInt());
            amounts.add(n);
            sum += n;
        }
        return sum == total ? amounts : null;
    }

    /** Damage that counts as lethal for the assignment rules: 1 from a deathtouch source, life or loyalty for the defender. */
    private static int lethalFor(GameEntityView target, CardView attacker) {
        try {
            if (target instanceof PlayerView p) {
                return Math.max(0, p.getLife());
            }
            if (target instanceof CardView c) {
                int lethal = Math.max(0, c.getLethalDamage());
                if (c.getCurrentState().isPlaneswalker()) {
                    lethal = Integer.parseInt(c.getCurrentState().getLoyalty());
                } else if (attacker.getCurrentState().hasDeathtouch()) {
                    lethal = Math.min(lethal, 1);
                }
                return lethal;
            }
        } catch (RuntimeException ex) {
            // fall through
        }
        return 0;
    }

    /**
     * Mirrors Forge's desktop dialog: the defending player or planeswalker is only offered for trample (or free
     * division), and may only take damage once every blocker has lethal. With "ordered" (legacy combatant order)
     * a blocker may only take damage once the ones before it have lethal.
     */
    @Override
    public Map<CardView, Integer> assignCombatDamage(CardView attacker, List<CardView> blockers, int damage, GameEntityView defender,
            boolean overrideOrder, boolean maySkip) {
        boolean divide = overrideOrder && attacker.getCurrentState().hasDivideDamage();
        boolean toDefender = defender != null && (attacker.getCurrentState().hasTrample() || divide);
        JsonArray targets = new JsonArray();
        for (CardView b : blockers) {
            JsonObject it = item(b, b.getName());
            it.addProperty("lethal", lethalFor(b, attacker));
            targets.add(it);
        }
        if (toDefender) {
            JsonObject it = item(defender, defender.toString());
            it.addProperty("lethal", lethalFor(defender, attacker));
            it.addProperty("defender", true);
            targets.add(it);
        }
        JsonObject extra = new JsonObject();
        extra.addProperty("rule", divide ? "free" : overrideOrder ? "defenderLast" : "ordered");
        extra.add("card", writer.card(attacker));
        List<Integer> amounts = distribute("Assign " + damage + " combat damage from " + attacker.getName(), damage, targets, false, maySkip, extra);
        Map<CardView, Integer> result = new HashMap<>();
        if (amounts == null) {
            if (maySkip) {
                return null;
            }
            // fall back to lethal-in-order, remainder to the defender if allowed, else to the last blocker
            int left = damage;
            for (CardView b : blockers) {
                int n = Math.min(left, lethalFor(b, attacker));
                result.put(b, n);
                left -= n;
            }
            if (left > 0) {
                if (toDefender) {
                    result.put(null, left);
                } else if (!blockers.isEmpty()) {
                    result.merge(blockers.get(blockers.size() - 1), left, Integer::sum);
                }
            }
            return result;
        }
        for (int i = 0; i < blockers.size(); i++) {
            if (amounts.get(i) > 0) {
                result.put(blockers.get(i), amounts.get(i));
            }
        }
        if (toDefender && amounts.get(blockers.size()) > 0) {
            result.put(null, amounts.get(blockers.size())); // null key means the defender
        }
        return result;
    }

    @Override
    public Map<Object, Integer> assignGenericAmount(CardView effectSource, Map<Object, Integer> target, int amount, boolean atLeastOne,
            String amountLabel) {
        List<Object> keys = new ArrayList<>(target.keySet());
        JsonArray targets = new JsonArray();
        for (Object k : keys) {
            JsonObject it = item(k, null);
            it.addProperty("maxAmount", target.get(k));
            targets.add(it);
        }
        String title = "Distribute " + amount + " " + (amountLabel == null ? "" : amountLabel)
                + (effectSource == null ? "" : " (" + effectSource.getName() + ")");
        List<Integer> amounts = distribute(title, amount, targets, atLeastOne, false, null);
        Map<Object, Integer> result = new HashMap<>();
        if (amounts == null) {
            // even split as a fallback
            int left = amount;
            for (int i = 0; i < keys.size(); i++) {
                int n = left / (keys.size() - i);
                result.put(keys.get(i), n);
                left -= n;
            }
            return result;
        }
        for (int i = 0; i < keys.size(); i++) {
            result.put(keys.get(i), amounts.get(i));
        }
        return result;
    }

    /** Forge's title for these stops at "Looking at cards in"; its own windows add whose zone it is. */
    private String revealTitle(DelayedReveal reveal) {
        String prefix = reveal.getMessagePrefix() == null ? "" : reveal.getMessagePrefix().trim();
        PlayerView owner = reveal.getOwner();
        List<String> zones = new ArrayList<>();
        if (reveal.getZone() != null) {
            for (forge.game.zone.ZoneType z : reveal.getZone()) {
                zones.add(z.getTranslatedName().toLowerCase());
            }
        }
        if (owner == null || zones.isEmpty()) {
            return prefix;
        }
        String whose = owner.equals(me) ? "your" : owner.getName() + "'s";
        return prefix + " " + whose + " " + String.join(" and ", zones);
    }

    @Override
    public GameEntityView chooseSingleEntityForEffect(String title, List<? extends GameEntityView> optionList, DelayedReveal delayedReveal,
            boolean isOptional) {
        if (delayedReveal != null) {
            reveal(revealTitle(delayedReveal), new ArrayList<>(delayedReveal.getCards()));
        }
        List<GameEntityView> options = new ArrayList<>(optionList);
        List<GameEntityView> picked = getChoices(title, isOptional ? 0 : 1, 1, options, null, null);
        return picked.isEmpty() ? null : picked.get(0);
    }

    @Override
    public List<GameEntityView> chooseEntitiesForEffect(String title, List<? extends GameEntityView> optionList, int min, int max,
            DelayedReveal delayedReveal) {
        if (delayedReveal != null) {
            reveal(revealTitle(delayedReveal), new ArrayList<>(delayedReveal.getCards()));
        }
        return getChoices(title, min, max, new ArrayList<>(optionList), null, null);
    }

    @Override
    public List<CardView> manipulateCardList(String title, Iterable<CardView> cards, Iterable<CardView> manipulable, ZoneType secondPile) {
        List<CardView> all = new ArrayList<>();
        for (CardView c : cards) {
            all.add(c);
        }
        Set<CardView> movable = new HashSet<>();
        for (CardView c : manipulable) {
            movable.add(c);
        }
        JsonObject req = new JsonObject();
        req.addProperty("kind", "arrange");
        req.addProperty("title", title);
        JsonArray its = new JsonArray();
        for (CardView c : all) {
            JsonObject it = item(c, c.getName());
            it.addProperty("movable", movable.contains(c));
            its.add(it);
        }
        req.add("items", its);
        List<Integer> order = indices(ask(req), all.size());
        if (order.size() != all.size()) {
            return all;
        }
        List<CardView> result = new ArrayList<>();
        for (int i : order) {
            result.add(all.get(i));
        }
        return result;
    }

    @Override
    public List<PaperCard> sideboard(CardPool sideboard, CardPool main, String message) {
        return null; // Commander: no sideboarding between games
    }

    // ------------------------------------------------------------------ one-way notifications

    private void notice(String kind, String title, String message) {
        JsonObject o = new JsonObject();
        o.addProperty("t", "notice");
        o.addProperty("kind", kind);
        o.addProperty("title", title);
        o.addProperty("message", message);
        out(o);
    }

    @Override
    public void message(String message, String title) {
        notice("info", tidy(title), tidyVote(message));
    }

    private static final java.util.regex.Pattern CARD_ID = java.util.regex.Pattern.compile(" \\(\\d+\\)");
    private static final java.util.regex.Pattern VOTE_ENTRY = java.util.regex.Pattern.compile("(?:^|, )([^=\\[\\]]+)=\\[([^\\]]*)\\]");

    /** Card names without Forge's internal "(123)" id. */
    private static final java.util.regex.Pattern SPEND_ENERGY = java.util.regex.Pattern.compile("Do you want to spend (\\d+) Energy counters?\\?");

    /**
     * Forge asks for energy that is not part of an activation cost (Satya's "sacrifice that token unless you pay",
     * Harnessed Lightning) as "Do you want to spend 4 Energy counter?", with no word on what it is for or how much
     * there is. Ask it the way activation costs are asked, "Pay {E}{E}{E}{E}? (You have 6 {E})", and add the
     * ability on top of the stack when the question does not already carry its effect.
     */
    private String energyQuestion(String message) {
        java.util.regex.Matcher m = message == null ? null : SPEND_ENERGY.matcher(message);
        PlayerView local = me;
        if (m == null || !m.find() || local == null) {
            return message;
        }
        int amount = Integer.parseInt(m.group(1));
        int have = local.getCounters(forge.game.card.CounterEnumType.ENERGY);
        String cost = amount == 0 ? "Pay no {E}" : amount <= 6 ? "Pay " + "{E}".repeat(amount) : "Pay " + amount + " {E}";
        String rest = message.substring(m.end()).trim();
        if (rest.startsWith("-")) {
            rest = rest.substring(1).trim();
        }
        if (rest.isEmpty()) {
            GameView gv = getGameView();
            StackItemView top = gv == null ? null : gv.peekStack();
            if (top != null && top.getText() != null) {
                rest = tidy(top.getText()).replaceAll("\\(\\[([^\\]]*)\\]\\)", "($1)").replaceAll("\\s*\\[[^\\]]*\\]\\s*$", "").trim();
            }
        }
        return message.substring(0, m.start()) + cost + "? (You have " + have + " {E})" + (rest.isEmpty() ? "" : "\n" + rest);
    }

    static String tidy(String s) {
        return s == null ? null : CARD_ID.matcher(s).replaceAll("");
    }

    /**
     * Forge announces a vote as "Bruna vote Sol Ring (629)" plus the raw vote table,
     * "Current Votes:{Sol Ring (629)=[You, Bruna, the Fading Light]}". Say it in words with a tally instead.
     */
    private String tidyVote(String message) {
        String marker = Localizer.getInstance().getMessage("lblCurrentVote") + ":{";
        int at = message == null ? -1 : message.indexOf(marker);
        if (at < 0 || !message.trim().endsWith("}")) {
            return tidy(message);
        }
        String head = message.substring(0, at).trim();
        String table = message.trim();
        table = table.substring(table.indexOf(marker) + marker.length(), table.length() - 1);

        // player names can hold commas ("Bruna, the Fading Light"), so count known names, longest first
        List<String> names = new ArrayList<>();
        GameView gv = getGameView();
        if (gv != null) {
            for (PlayerView p : gv.getPlayers()) {
                names.add(p.getName());
            }
        }
        names.sort((x, y) -> y.length() - x.length());

        for (String name : names) {
            String raw = name + " vote ";
            if (head.startsWith(raw)) {
                head = name + " voted for " + head.substring(raw.length());
                break;
            }
        }
        List<String> tally = new ArrayList<>();
        java.util.regex.Matcher m = VOTE_ENTRY.matcher(table);
        while (m.find()) {
            String voters = m.group(2);
            int count = 0;
            for (String name : names) {
                int i;
                while ((i = voters.indexOf(name)) >= 0) {
                    count++;
                    voters = voters.substring(0, i) + voters.substring(i + name.length());
                }
            }
            if (count == 0) {
                count = m.group(2).isBlank() ? 0 : 1; // an unknown voter still voted
            }
            tally.add(m.group(1).trim() + " " + count);
        }
        if (tally.isEmpty()) {
            return tidy(message);
        }
        return tidy(head + "\nVotes so far: " + String.join(", ", tally));
    }

    @Override
    public void showErrorDialog(String message, String title) {
        notice("error", title, message);
    }

    @Override
    public void flashIncorrectAction() {
        notice("flash", "", "");
    }

    @Override
    public void alertUser() {
    }

    @Override
    public void finishGame() {
        flush();
        GameView gv = getGameView();
        JsonObject o = new JsonObject();
        o.addProperty("t", "gameOver");
        o.addProperty("winner", gv == null ? null : gv.getWinningPlayerName());
        out(o);
        // a tournament game after a draft: its result goes into the tournament
        if (!retired && gv != null) {
            Tournament.gameOver(gv.getWinningPlayerName());
        }
    }

    // ------------------------------------------------------------------ prompt + board updates

    @Override
    public void openView(TrackableCollection<PlayerView> myPlayers) {
        if (myPlayers != null && !myPlayers.isEmpty()) {
            me = myPlayers.get(0);
        }
        logSent = 0;
        GameView gv = getGameView();
        if (!watching && gv != null && gv.getGame() != null) {
            watching = true;
            writer.settle(gv.getGame());
            gv.getGame().subscribeToEvents(new Watch(gv.getGame(), writer));
            gv.getGame().subscribeToEvents(new Repeats(gv.getGame()));
        }
        applyAiTuning();
        touch();
    }

    /** The opponents' look-ahead from the lobby's difficulty: "off", "broad", "max", or null to leave Forge's setting. */
    private volatile String aiSearch;

    void setAiSearch(String search) {
        aiSearch = search;
    }

    /**
     * Sets one AI's look-ahead: "off" = Forge's rules of thumb alone, "broad" = the profile's search sizes with the
     * two features maximum strength adds (the attack search and broad discovery), "max" = Forge's desktop maximum.
     */
    static void setLookAhead(forge.ai.AiController ai, String search) {
        Boolean broad = "broad".equals(search) ? Boolean.TRUE : null; // null follows the profile, or the maximum
        ai.setFlatMonteCarloOverride(!"off".equals(search));
        ai.setFlatMonteCarloMaxOverride("max".equals(search));
        ai.setFlatMonteCarloAttackOverride(broad);
        ai.setFlatMonteCarloBroadDiscoveryOverride(broad);
    }

    /** Experiment switches, read from the environment: DEMONSTRATE_AI_SEARCH=max|standard|lite, DEMONSTRATE_AI_TIMEOUT=seconds. */
    private void applyAiTuning() {
        GameView gv = getGameView();
        forge.game.Game game = gv == null ? null : gv.getGame();
        if (game == null) {
            return;
        }
        String search = System.getenv("DEMONSTRATE_AI_SEARCH");
        if (search != null) {
            game.AI_FLAT_MONTE_CARLO_MAX = "max".equals(search);
            game.AI_FLAT_MONTE_CARLO_LITE = "lite".equals(search);
        } else if (aiSearch != null) {
            // The lobby's difficulty, set on each AI opponent: "off", "broad" or "max" (see Main.start)
            for (forge.game.player.Player p : game.getPlayers()) {
                if (p.getController() instanceof forge.ai.PlayerControllerAi pc) {
                    setLookAhead(pc.getAi(), aiSearch);
                }
            }
        }
        String timeout = System.getenv("DEMONSTRATE_AI_TIMEOUT");
        if (timeout != null) {
            game.AI_TIMEOUT = Integer.parseInt(timeout);
        }
    }

    @Override
    protected void updateCurrentPlayer(PlayerView player) {
        touch();
    }

    @Override
    public void showPromptMessage(PlayerView playerView, String message, CardView card) {
        promptMessage = message == null ? "" : message;
        promptCard = card;
        touch();
    }

    @Override
    public void showPromptMessageNoCancel(PlayerView playerView, String message) {
        promptMessage = message == null ? "" : message;
        promptCard = null;
        touch();
    }

    @Override
    public void updateButtons(PlayerView owner, String label1, String label2, boolean enable1, boolean enable2, boolean focus1) {
        okLabel = label1;
        cancelLabel = label2;
        okEnabled = enable1;
        cancelEnabled = enable2;
        touch();
    }

    @Override
    public void setSelection(Selection next) {
        super.setSelection(next);
        touch();
    }

    @Override
    public boolean isUiSetToSkipPhase(PlayerView playerTurn, PhaseType phase) {
        boolean mine = me != null && playerTurn != null && playerTurn.getId() == me.getId();
        return !(mine ? myStops : theirStops).contains(phase);
    }

    @Override
    public void handleGameEvent(GameEvent event) {
        super.handleGameEvent(event);
        touch();
    }

    @Override public void showCombat() { touch(); }
    @Override public void updatePhase(boolean saveState) { touch(); }
    @Override public void updateTurn(PlayerView player) { touch(); }
    @Override public void updatePlayerControl() { touch(); }
    @Override public void updateStack() { touch(); }
    @Override public void updateZones(Iterable<PlayerZoneUpdate> zonesToUpdate) { touch(); }
    @Override public void updateCards(Iterable<CardView> cards) { touch(); }
    @Override public void refreshCardDetails(Iterable<CardView> cards) { touch(); }
    @Override public void refreshField() { touch(); }
    @Override public void updateManaPool(Iterable<PlayerView> manaPoolUpdate) { touch(); }
    @Override public void updateLives(Iterable<PlayerView> livesUpdate) { touch(); }

    @Override public void setPanelSelection(CardView hostCard) { }
    @Override public void setCard(CardView card) { }
    @Override public void setPlayerAvatar(LobbyPlayer player, IHasIcon ihi) { }
}
