# Open bugs and the plan to fix them (2026-12-08)

Gathered from the deck chats' notes (`decks/*-notes.md`), their final reports and the deck-game logs in
`build/deck_games/`. Already fixed and committed items are left out. Each entry names the deck chat and game where
it was seen.

Three kinds:
- **A. Engine and bridge bugs**: errors, hangs, wrong rules. These are bugs whoever is playing.
- **B. App bugs**: what the window shows.
- **C. AI misplays**: Forge's AI choosing badly. Legal plays, bad decisions.

Strategy findings and other items that are not bugs (2026-12-09) were moved to `docs/ai-skill-todo.md`, the to-do list for
the AI skill work.

## Found after phase 9

- **A20. The look-ahead fails while a player has rad counters. Fixed in `forge-ai-lookahead.patch`** (found and fixed 2026-12-26).
  In 776 four-player lab games every one with more than five failed look-aheads (up to 153) had Mutant Menace at the table;
  the AI then falls back on its fixed rules. Setting a copied player's rad counters makes a new Radiation effect, before the
  card ids are in step with the real game: it had a low id and no original, and the copy threw (NullPointerException on
  `origCard`) unless a real card happened to have that id. The copy of the real effect had no trigger, as card copies don't.
  Now the effect is made once, in its own place, and stands for the original. `engine_test.py rad_counters`: 5 or more
  failures in two turns before, none now.
- **A19. The AI pays for one more combat for ever. Fixed in `forge-engine.patch`** (found and fixed 2026-12-25). Three
  lab games with the same decks and seed (1586688595, turn 29, Creative Energy against Ayli's "can't lose" deck) ran into
  the 15-minute limit. Lightning Runner ("you may pay eight {E}: untap your creatures, one more combat") had enough
  energy coming in to pay every time. Endless combats win the game, but not against a player who can't lose it. The AI now
  pays for no more than 20 combats a turn. `engine_test.py combat_loop` (three players with Platinum Angel): never ended
  before, now 53 seconds.
- **Transcendence beside "you can't lose the game" still came up once** (seed 1587688600, Timeless Wisdom against Ayli):
  its trigger repeated and Forge called the game a draw. The AI should refuse that pair (`forge-ai-wins.patch`); how both
  came into play was not looked into.
- **A18. A trigger that copies its own card loops for ever. Fixed in `forge-ai-lookahead.patch`** (found and fixed 2026-12-25).
  Seen once in the cloud lab's 200 four-player games: seed 2079478593, turn 49, stopped at the 20-minute limit
  (Miracle Worker, Undead Unleashed, Revival Trance, Living Energy). Ondu Spiritdancer ("whenever an enchantment you
  control enters, you may create a token that's a copy of it, only once each turn") copied itself without end.
  - **What it takes:** the Spiritdancer has to be an enchantment. Miracle Worker holds Secret Arcade ("nonland permanents
    you control are enchantments"); that it was in play is inferred, since the log's end does not show it. Each token sees itself
    enter, and "only once each turn" is counted per token.
  - **Cause:** the A1 fix, after which the AI says no to a "you may" trigger that keeps coming back, counts by the
    trigger's id, and each new token's trigger has a new one.
  - **Fix:** the trigger is also counted by its card's name and text, along a chain in which each one was set off by the one that
    resolved just before it. Past ten the AI says no to that trigger until a player does something else. Two Enduring
    Scalelords (A1) now share a count and stop after five counters each. The bridge already counted this way for
    the player's own "Always yes" (A9).
  - **Test:** `engine_test.py token_loop`, with Enchanted Evening for Secret Arcade: the turn never ended before; now it takes
    8 seconds and leaves 11 Spiritdancers, with the fixed rules and with the look-ahead.
- **A17. A game ends in an error at declare attackers after Eon Frolicker. Fixed in `forge-engine.patch`** (found and fixed 2026-12-24).
  Seen once in the lab's 185 four-player games: game 5935 (experiment 22, seed 2068116671, turn 37, bracket 3 decks
  Deadly Disguise, Sneak Attack, Planeswalker Party, Arcane Maelstrom). The game stopped with
  `NullPointerException: Cannot invoke "Card.getController()" because "card" is null`.
  - **What happened:** Kalamax's player cast Eon Frolicker on Kaust's player ("you and planeswalkers you control gain
    protection from that player"). On the next turn Anowon's player, not the one named, declared attackers.
  - **Cause, reproduced on a fixed board:** `AiAttackController.isDamageProtected`
    asks whether each attacker matches the protection and passes no source card. "Protection from a player" is
    `ControlledBy Player...`; for an attacker of any other player `CardProperty` goes on to
    `AbilityUtils.getDefinedPlayers(source, ...)`, which reads `card.getController()` on that null. These lines are
    upstream Forge's, not a patch's.
  - **Reach:** an AI choosing attacks, so real games can hit it too when a card gives a player protection from one
    player. One on one it should not show, since the only attacker is the named player.
  - **Fix:** the attacker itself is passed as the source card. `engine_test.py player_protection` has the board (four
    players, I cast Eon Frolicker on opponent 1, opponent 2 attacks), with the fixed rules and with the look-ahead: it
    crashed before, and the round now comes back to me. By their scripts Guardian Archon and Noble Heritage give a
    player the same protection; no board for those.

## Status after phase 1 (2026-12-08)

Fixed: A1, A2, A3, A5 and the main causes of A4 in `3f22deb` (`forge-engine.patch`, `bridge/engine_test.py`); A7, A8 and
B1–B4 in `c4a9b83` (bridge and app). Still open from sections A and B:

- **A4, the rest.** Replays still log repairs (poison g301: 190, mill g305: 57), all but 4 inside look-ahead copies.
  Probably declarations cut short by a rollout's time limit, which is what the repair is for; not confirmed.
- **A6.** Not reproduced on six boards, and Mind Grind wasn't cast in the replay. A guard now resizes or refuses a
  play whose X is below its cost's minimum, and logs a stack trace if one still gets through.
- **A5, the rest.** The 21-Sliver test board's turn takes about 155 s with no AI timeouts (before: over 12 minutes for
  the first priority). What is left is Forge's own state checking.
- **A9. Fixed in the bridge.** "Always yes" in the app looped for ever on a pair like the two Scalelords (only the AI
  declined after ten repeats). The bridge now counts how often an optional trigger has been set off by the one before
  it; past ten, "Always yes" is held back and the player is asked, with "This has repeated 10 times." in the prompt,
  for every such trigger until the stack is empty. Then "Always yes" holds again. `lifegain_test.py always_yes_loop`.
- **A10. Fixed.** Tests that waited for a player to be active could miss a fast AI turn. `lifegain_test.py` had been
  changed to wait for the turn number; the three waits in `altwin_test.py` and `cantlose_test.py` now do the same.
- **A11. Log folding depended on timing: fixed in the bridge in phase 8, not reproduced.** With ten suites running
  at once, `lifegain_test.py`'s 36-trigger turn logged 28 lines instead of 23: the repeated groups were folded line by
  line instead of as one block, and the last trigger pair was not folded at all. A run of repeated lines was closed
  whenever a snapshot found the stack empty, and a snapshot is built on its own thread 20 ms after the last change:
  on a busy machine one fell between a trigger resolving and the next going on the stack. A run is now closed on an
  empty stack only when the game stands still (it waits for the player, or is over). Under CPU load (24 busy
  processes on 10 cores) the check passed 10 of 10 times on the old bridge and 10 of 10 on the new, so the cause is
  read from the code, not shown; see the suites in phase 8.
- **A12. The board setup: fixed in the bridge. The lost "end my turn" was not reproduced in phase 8; the test's wait is robust now.**
  `resources_test.py`, which sets up some forty boards in one long game, timed out "waiting for the new board" once
  with thirteen suites at once (`never_cast`) and twice alone (`discard`, `door_gates`), and in `door_gates` the engine
  thread died with a `ConcurrentModificationException`. Reproduced: 3 stalls in 3 runs of the suite, and a loop of
  the same setups stalled at the fourth board. Two races, both inside the bridge's `setup`:
  - **The stall: the board had taken; the test never saw it.** A snapshot is built 20 ms after the last change, on
    its own thread. One built in the middle of the setup (new life totals, turn not yet given to the view) could be
    written *after* "setupDone". The test, told the setup was over, looked at that snapshot, found a turn that was not
    5 and an enabled OK, and pressed it, as it does while it waits. That passed priority on the new board before any
    snapshot had shown turn 5, and from then on the test passed every priority it was given. The "old game's turn 65"
    in the first report was the new board's turn 5 plus sixty turns of passing (libraries 30 − 15 = 15 draws each);
    here it was turn 77 with libraries at 12.
  - **The crash: a press still on its way.** Commands other than "setup" are handed to the bridge's UI thread; "setup"
    started on an engine thread straight from the reader. An "ok" read just before it (the tests press OK until
    their main phase shows) could still be queued, or the game's own thread still on its way from that press to
    the next prompt, and then two engine threads were in the game at once while one emptied the zones. The whole trace: `Tracker.unfreeze` ← `GameAction.checkStaticAbilities` ←
    `checkStateEffects` ← `PhaseHandler.mainLoopStep` on `Game-0`, with `GameState.applyGameOnThread` on `Game-1`;
    also seen as "Undo snapshot failed … ConcurrentModificationException", an `IndexOutOfBoundsException` in
    `applyGameOnThread`, and "Non-matching number of players (3 vs. 4)" once the first crash had cost a player.
    Nothing in Forge puts the old turn and phase back: `devModeSet` holds.
  The fix (`BridgeGui.setupWhenParked`, `afterSetup`, `setupOver`; `Main.setup`): the setup takes its turn on the UI
  thread behind every earlier command and starts only when the game's thread is parked in the "pass priority?"
  prompt (it waits up to twenty seconds for that, then reports "the player does not hold priority"); from then until
  "setupDone" commands are dropped with a line on stderr, the bridge's two automatic passes hold off and no snapshot
  is sent; the last thing before "setupDone" is the snapshot of the finished board with its prompt. So "setupDone"
  means the board, turn, phase and prompt are in place, the client has them, and nothing else is running. No Forge
  change. `bridge/setup_test.py` sets up sixty boards in one game, every third with an "ok" sent just ahead, and
  checks the snapshot at "setupDone"; on the old bridge it fails on the first board and crashes the engine.
  After it: `resources_test.py` alone three times in a row, 54 of 54 each time; 450 setups in the loop that used to
  stall at the fourth; then the thirteen suites and `setup_test.py` at once, all fourteen with 0 failed.
  **`never_cast`'s Splendid Reclamation** did not depend on lands left behind: its board names its own graveyard, and
  the check passes when that board is the first of the game. Forge's AI for "return all" spells casts on four tries
  in five (`ChangeZoneAllAi`, `nextFloat() < .8`) and considers the card twice in a turn; the game's seed is fixed, so
  the boards before it decide the roll, and after `never_cast`'s own first six it comes up "no" twice. The board now
  gets two turns (the third try said yes).
  **Still open: `play_test.py monarch_vote`, "end my turn" lost**, seen once with twelve suites at once: turn 9, main
  phase 1, my priority, OK enabled, empty stack, and the turn never ended. No board is set up at that point, so it is
  not the race above. "End turn" sets Forge's pass-until-end-of-turn yield (`YieldController.endTurn`), and the test
  sends it straight after a loop that presses OK on a 0.4 s old snapshot; a yield that an opponent's vote or a late
  press cancels would look like this. Not reproduced.
  **Phase 8:** `monarch_vote` alone under CPU load, 10 of 10 passed with one press each. Forge ends this yield when
  an opponent casts a spell, attacks or reveals something, and the person then presses End turn again; the test now
  does the same (it repeats the press when the game waits for it again, and prints how many presses it took), so a
  second press would show in the output instead of failing the suite.
- **B1, app check.** The bridge test shows the count only goes down; the app screenshots don't prove it either way.

## A. Engine and bridge bugs

| # | Bug | Seen | Where it lives |
|---|---|---|---|
| A1 | **Optional triggers loop for ever.** Bright-Palm, Soul Awakener with Enduring Scalelord and another "whenever counters are put" card answer each other's "you may" triggers; the AI says yes each time and Forge's repeat guard counts only mandatory triggers. 10,000 repeats until stopped by hand. | can't-lose, game 108 | Forge loop guard (`MagicStack`/`TriggerHandler`); AI "may" answers |
| A2 | **Guardian Archon throws in the AI's look-ahead.** `NumberFormatException: "ChosenPlayerUID"`: the "protection from the chosen player" keyword reaches `PlayerProperty` with its placeholder unreplaced, during a can-block check. The AI loses that decision. | energy-patched g10, manapool g10 (Silverquill Statement precon) | `PlayerProperty.java:47`, keyword set-up of the chosen player |
| A3 | **Sewer Nemesis's "choose a player" throws in the look-ahead copy.** 5 rollouts lost in one game. | mill g307 | `GameCopier` (the chosen player is not copied) |
| A4 | **The AI still leaves forced attackers out of its attack.** Goad and "attacks each combat" creatures; the repair from `forge-ai-lookahead.patch` adds them back, but it fires 30–140 times a game and the cause was never traced (real declarations or simulated ones?). | energy, every deck since | `AiAttackController` |
| A5 | **One turn of token-copied Slivers runs the AI into its time limit on every trigger.** 78 timeouts of about 40 s; the game hit the 40-minute runner limit. | mill g305 (Taunting Sliver copies) | AI look-ahead cost per trigger |
| A6 | **Mind Grind resolves for X = 0**, although its script asks for at least 1. | mill g302 | X-cost minimum not enforced for the AI |
| A7 | Mills that reveal until a land (Mind Grind, Consuming Aberration, Mirko Vosk) write no log line per card. | mill | Forge log / bridge log |
| A8 | Forge's stack text: "You gets three energy counters. You chooses a number." | energy | Forge's text for "You" (or the bridge can rewrite it) |

## B. App bugs

| # | Bug | Seen |
|---|---|---|
| B1 | **An opponent's floating mana flickers while its AI thinks** (239, 199, 157, 239): Forge's trial payments use the real pool and the state is sent in between. | mana pool |
| B2 | **Auto on a cost that can't be finished** takes off the part it could pay ({1} of {1}{G}) while the pool still shows that mana. Cancel puts it back. | mana pool |
| B3 | The knocked-out screen names the card but not whose it was ("Estrid's Door to Nothingness"); the bridge must send the controller. | Maze's End |
| B4 | After a board setup the turn strip says "Turn 1" until the next turn, and no cards are highlighted as playable until the first action. Scripted boards only. | Maze's End, energy |

## C. AI misplays

Grouped by what fixing them means, most harmful first. Each group is one kind of change to Forge's AI.

### C1. It loses a game it has already won, or throws itself out

| # | Misplay | Seen | Now |
|---|---|---|---|
| C1.1 | **Lich's Mastery exiles itself** when it loses life, and the AI loses on the spot with lands and tokens to spare. | can't-lose g104, g201 | **Fixed.** The graveyard goes first, and a permanent that loses the game by leaving is never chosen while there is anything else. |
| C1.2 | **Transcendence cast beside a "can't lose" card**; once past 20 life the trigger loops and the whole table draws. | can't-lose g105, fixed board | **Fixed.** It stays in hand while a blanket "you can't lose the game" holds. Open: the other order (Platinum Angel cast with Transcendence already out) is still allowed; there the Angel turns a certain loss at 20 life into a draw. |
| C1.3 | **Maze's End never activated when it would win**: 8 turns with nine or more Gates, mostly because it was tapped for mana. Forge's `SpecialCardAi.MazesEnd` only approves the end step before its turn and never counts Gates. | Maze's End g300, g302, g306 | **Fixed.** With nine names out and a tenth in the library it activates at its first priority with the mana, before any other play, and Maze's End is no mana source meanwhile. The simple board (nothing else to do) already won before the fix; the board with a hand and Kenrith did not. |
| C1.4 | **Abyssal Persecutor never sacrificed** with all three opponents at 0 or less and a sac outlet beside it. | can't-lose | **Fixed.** With any opponent at 0 or less (or ten poison) the cheapest way to sacrifice it is played at once, and a sacrifice cost takes the Persecutor first. Open: it needs an outlet; nothing makes the AI look for one. |
| C1.5 | **Poison lethal left on the table**: creatures that can't block stay home when their attack is lethal poison; Tyrranax Rex not sent at a player on 8; no split attack (22 attackers at one player). | poison g303, g304, g307 | **Fixed.** The cause was not poison: the kill was only ever worked out against the one opponent picked by board size. Every opponent is looked at now (life as well as poison), and what a kill does not need goes at a second player it kills too. |
| C1.6 | **It decks itself**: Genesis Wave for 18 plus draw engines, then keeps casting creatures that force draws. | mana pool g7 | **Fixed** for forced draws from its own triggers and spells with twelve cards or fewer left, and Genesis Wave's X stops four short of the library. Open: optional draws and activated draw abilities still go through `DrawAi`'s own check. |
| C1.7 | **Angel's Grace never cast** in twelve games, discarded at 1 life. | can't-lose g100 | **Not a misplay as recorded, nothing changed.** It is cast on a fixed board under a lethal attack, with and without the look-ahead. In the twelve games it was in hand once (g100): Soul Echo kept the deck in through that attack and an opponent's Syphon Mind made it discard. |
| C1.8 | Enchanter's Bane: took 5 three upkeeps running rather than sacrifice Sanguine Bond; the third was lethal. | lifegain g104 | **Fixed.** The permanent is sacrificed when the damage would kill or leave three life or less; above that the damage is still taken. |
| C1.9 | Revel in Riches in hand: Treasures still spent; with it out, Treasures still sacrificed to other costs (Deadly Dispute, Ruthless Knave). | alternate wins | **Fixed.** In hand: Treasures are kept once there are seven and the lands can pay for Revel, and Revel is cast first when ten are out. Out: kept Treasures are no fodder for a sacrifice cost (this half did not reproduce on a fixed board before the fix either). |
| C1.10 | Angel of Destiny cast far below the 55 life it needs; Karlov below lethal size still spends its counters at six. | lifegain | **Angel fixed** (held until within 15 of the life it needs). **Karlov open**: whether an exile is worth six counters depends on what it exiles, which is C3/C4 work. |
| C1.11 | Helix Pinnacle fed a counter or two at a time on other players' turns instead of banking the mana for one big turn. | mana pool | **Open, and left on purpose.** A counter costs one mana either way and Pinnacle has shroud, so the drip loses nothing towards 100; banked mana is lost with Kruphix. What it costs is spells the mana could have paid for, a C4 question. |
| C1.12 | Door to Nothingness aimed only at the opponent Forge rates strongest, and not used at all if that one can't be targeted. | Maze's End (fixed board) | **Fixed.** Of the opponents it can target and who can lose, the one with the most on the table. |

Fixed in `patches/forge-ai-wins.patch` and, for files other patches own, in those patches; a board for each in
`bridge/wins_test.py`. The games the items came from were played again on their seeds (`build/deck_games/c1/`, 25 games, no look-ahead
errors, nothing unanswered). They diverge from the first runs within a few turns, so this shows the rules at work, not a
like-for-like score:

| Deck, seeds | First run | Now |
|---|---|---|
| Ayli g104, g201 | lost to its own Lich's Mastery at 22 life, lands and tokens left | the Mastery is the last thing exiled (58 and 17 life lost in one attack, nothing else left); both lost to that attack |
| Ayli g105 | Transcendence beside Herald of Eternal Dawn, a draw for the table on turn 52 | Transcendence not cast (the log does not say whether it was drawn); no draw, the deck lost to life on turn 38 |
| Kenrith g300–g306 | 4 of 7 won, 3 by Maze's End (turns 65, 49, 39) | 4 of 7 won, g302 by Maze's End on turn 29 instead of 49; g301 won, g306 lost to life |
| Ixhel g303–g307 | 1 of 5 won, 4 players killed by poison | 0 of 5 won, 2 players killed by poison; no attack in these games had a second kill to split for |
| Kruphix g7 | Genesis Wave for 18, decked | Genesis Wave was not cast in the replay; did not deck, lost to life on turn 46 |
| Karlov g104 | took Enchanter's Bane's damage three times | the Bane never aimed at its enchantments in the replay |
| Ramirez g100–g107 | 1 of 8 won (Mechanized Production) | 0 of 8; Revel in Riches cast in two games and never reached ten Treasures |

Still open in C1: Platinum Angel cast after Transcendence (C1.2). Karlov's counters (C1.10), Helix Pinnacle's drip
(C1.11) and the Persecutor's outlet (C1.4) are strategy items, now in `docs/ai-skill-todo.md` (S6, S7).

### C2. It doesn't defend itself

| # | Misplay | Seen | Now |
|---|---|---|---|
| C2.1 | **Hardly blocks**: 17 blocks against 79 unblocked attackers (poison), 13 of 79 (mill); no block at lethal with an untapped 3/7. | poison g302, mill g304 | **Partly fixed.** Why it declined: both of the suspected reasons. It valued its creatures over its life, because the two numbers that decide it were written for 20 life: "in danger" meant 4 life or less after this combat, and a trade was only made below about half of 20 life, so at 40 never. Both now scale with the starting life. And it judged only the combat in front of it: with more opponents still to attack before it untaps, it now adds the worst of their attacks, so it chump blocks when the two together would kill it and keeps a blocker out of a block it dies in when the next player's attacker is the bigger one. Not reproduced: the missed lethal block of mill g304 (Nemesis of Reason blocks Yidris on the fixed board, before and after) and the unblocked 11 damage of poison g302 (blocked before the fix too); what the boards in those games had that mine lack is not in the logs. |
| C2.2 | Leaves no blocker before a lethal swing (Kenrith attacks); doesn't defend a planeswalker carrying its emblem. | Maze's End g304, g400; can't-lose g106 | **Emblem fixed**: with Gideon of the Trials' emblem as all that keeps it in, attackers at Gideon are blocked first (chump blocks included) and its blockers stay home on its own turn. **The kill attacks of phase 3 fixed**: an attack that kills one opponent no longer sends everything when the other opponents' return attacks would kill it; what the kill does not need stays home. With the look-ahead the rollouts used to thin or cancel such an attack; a kill is now declared as built. **Kenrith's attack of g304 not reproduced**: at 17 life against 18 power it stays home on the fixed board, before and after. |
| C2.3 | Blocks with the card that keeps it alive when the block looks even (Platinum Angel at 3 life). | can't-lose g101 | **Fixed.** A permanent that says "you can't lose the game" only blocks where it survives; never as a trade, a chump or one of a gang. The cause: with the Angel out, the life check says "no danger", so it was a 4/4 like any other. |
| C2.4 | Kenrith's lifegain: 0 of 127 activations, including at 5 life before a lethal drain. | Maze's End g401 | **Fixed on the board, not seen in a game yet.** At a fifth of the starting life or less (8), in its own main phase, a mana-only ability that gives it three or more life is used before anything is cast; with the permanent still in hand it is cast first when the mana covers both. In the ten replays it never began a turn at 8 or less (it went out from 18 to 25 life within one round), so the rule had no occasion: 0 of 51 activations. |
| C2.5 | Heroic Intervention cast mid-combat with nothing to answer. | poison g302, g305 | **Fixed.** It was the look-ahead that added it as a "combat trick" after blocks, against the fixed rules' own verdict; that is refused now for spells that protect all of its permanents until end of turn. Still cast in answer to Wrath of God. Not cast in the eight replays (twice in the first run). |
| C2.6 | The control deck doesn't defend while it waits for its win (all five Elminster losses to life). | alternate wins | **Fixed in phase 6 for the wipe and the recast (see C4); 5 of 8 won.** The cause was not the blocking. In four of the five lost games it met the last attacks with no creature or one: its mana went to recasting its commander (four times in g103, each time killed by an attack on the planeswalker), to card draw and to mana rocks, and a board wipe came late (at 8 life in g104) or never (g103). What would help is C4 work: hold up a wipe by the size of the boards against it, and count commander tax against what the planeswalker gives. Replay: still 3 of 8 won, 5 lost to life. |

Fixed in the new `patches/forge-ai-defence.patch` (`AiBlockController`, `ComputerUtilCombat`, `AiCardMemory`) and, for
files other patches own, in those patches; a board for each in `bridge/defence_test.py`, with three opponents where
it matters. Before the fix these failed: the trade at 40 life, both three-opponent boards, the kill attack (sent
all-in on the fixed rules, thinned to one attacker by the look-ahead), both emblem boards, both Angel boards, Heroic
Intervention with the look-ahead, and Kenrith's lifegain with Kenrith still in hand.

Replays on the first runs' seeds (`build/deck_games/c2/`, 54 games: no game stalled or left a question unanswered;
two look-ahead errors, both of known kinds and neither in the changed code). The games diverge from the first runs
within a few turns, and the first runs were played on earlier builds, so this is not a like-for-like score. Counted
by `bridge/block_stats.py` for the deck under test: attackers blocked of attackers faced, combat damage and life lost
per game, games won.

| Deck, seeds | First run | Now |
|---|---|---|
| Ixhel (poison) g300–g307 | 17 of 96 blocked (17%), 33.8 combat damage, 44.8 life lost, 2 won | 28 of 94 (29%), 32.1, 42.1, 1 won |
| Phenax (mill) g300–g307 | 14 of 91 (15%), 26.0, 35.5, 3 won | 15 of 80 (18%), 26.5, 37.4, 3 won |
| Kenrith (Maze's End) g300–g307 | 5 of 54 (9%), 18.5, 29.1, 5 won | 2 of 52 (3%), 22.8, 26.8, 4 won |
| Kenrith g400, g401 (script passes, never blocks) | 0 of 15, 30.0, 50.0, 0 won | 0 of 13, 45.5, 53.0, 0 won |
| Elminster g100–g107 | 32 of 104 (30%), 35.4, 49.1, 3 won | 14 of 77 (18%), 23.1, 32.8, 3 won |
| Ayli (can't lose) g100–g107 | 7 of 112 (6%), 49.0, 65.5, 0 won | 6 of 106 (5%), 86.0, 65.8, 0 won |
| Ezuri g100, g101 | 5 of 19, 36.0, 43.5, 1 won | 4 of 30, 85.5, 95.5, 0 won |
| Ramirez g100, g101 | 4 of 21, 44.0, 57.5, 0 won | 5 of 13, 30.0, 42.0, 0 won |
| Karlov (lifegain) g100, g101 | 4 of 20, 32.0, 40.5, 1 won | 9 of 27, 42.5, 55.0, 0 won |
| Kruphix (mana pool) g1, g2 | 0 of 27, 47.0, 55.5, 0 won | 0 of 8, 33.5, 45.5, 1 won |
| Satya (energy) g1, g2 | 5 of 43, 62.0, 64.0, 0 won | 2 of 32, 41.5, 43.0, 1 won |
| Atraxa g1, g2 | no first run | 14 of 113, 87.5, 112.5, 1 won |

What the table shows: the poison deck, which has the creatures, blocks more; nothing else moved beyond what eight
games scatter. The share of attackers blocked turned out to be a poor measure of the block decision. Three games
were played again with the deck's own creatures written down at every block (Kenrith g306, Ayli g101, Phenax g304):
of 15 attackers left unblocked, 8 met an empty board, 4 flew over a board without flyers, and 3 were small
attackers at 30 life or more. The decks do not lose to a block they decline at 6 life; they go out from
18 to 25 life inside one round of three attacks, with few or no creatures, which the new look at "who else attacks
before I untap" only helps when there is something to block with.

Still open in C2: the control deck (C2.6); the two game positions that did not reproduce (mill g304's block,
Maze's End g304's attack); Kenrith's lifegain has no game to show for it. Holding creatures back from an ordinary
attack, and the side effect on predicted blocks, moved to `docs/ai-skill-todo.md` (S2, S3).

### C3. It reads the table wrong (whom to attack, whom to target)

| # | Misplay | Seen | Now |
|---|---|---|---|
| C3.1 | **Opponents ignore alternate-win progress**: attacks on the poison, mill and Gate decks match an even pick among living players, whatever the poison count, library size or Gate count. | poison, mill, Maze's End | **Fixed.** The attack code picked the opponent with the biggest board, with a bonus below 20 life. It now adds, on the scale of the biggest board at the table, how close the opponent is to winning by their deck's own way and how close this attack can bring them to losing (life, its own commander's damage, poison when it has creatures that give it). On the boards: at 7 poison its Angels go at the infect deck, with eight cards left at the mill deck, at the player with eight Gates in any case; with nothing to show yet (no poison given, two Gates) the big board is attacked as before. Its own infect creatures go at the player with six counters. |
| C3.2 | Drain (Vito, Sanguine Bond) stays on one opponent rather than the one closest to dying. Court of Cunning aimed at one player although it may take any number. | lifegain, mill g302 | **Fixed.** "Target opponent loses life" went at the first opponent in seat order. It goes at the player it puts out, otherwise the one closest to going by life (a player close to winning by a card counts as lower). "Any number of target players" mills every opponent; a mill of one player takes the smallest library. |
| C3.3 | Swords to Plowshares on a creature whose controller is about to die, giving them the 5 life they survive on. | lifegain g100 | **Fixed.** Removal that gives the creature's controller life is not aimed at a creature of an opponent at 16 life or less (of 40); with no other target it stays in hand. The creature that is attacking the AI while its own life is in danger is taken all the same. |
| C3.4 | Clones go on whatever is biggest when Biovisionary isn't out yet. | alternate wins | **Fixed.** A copy effect takes the card whose copies win the game when it is among the choices (on the fixed rules a Clone took a Shivan Dragon with Biovisionary in play), and a clone stays in hand while that card is in hand and not in play. With it still in the library the clone is cast as before: holding thirteen clones for one card would leave the deck without a board. |
| C3.5 | Poison creatures attack planeswalkers. | poison g303, g304, g307 | **Fixed.** A creature that would give the defending player poison is not sent at their planeswalker or battle. Three Plague Stingers alone already went at the player before the fix; beside other attackers the Mites were sent at Jace with them. |
| C3.6 | Tutors: any-land tutors don't fetch the deck's win land (Maze's End); "basic or Gate" tutors take basics, 6 of 6. | Maze's End | **Fixed.** A search of its own library takes the card that wins by counting permanents when it is neither in play nor in hand, otherwise a permanent that card counts and the AI does not have yet (a Gate with a new name). Before the fix: Expedition Map took Command Tower with the look-ahead on (Maze's End on the fixed rules), and Open the Gates took a Plains whenever Maze's End was in hand, where it is after every use. |

All six ask one class, `TableRead.java` (`patches/forge-ai-table.patch`, with `LifeLoseAi`, `MillAi`, `CloneAi` and
`CopyPermanentAi`; the lines in files other patches own are in those patches). It gives, from 0 to 100, how close a
player is to losing (life lost of the starting life, poison of ten, library cards missing below thirty, commander
damage of 21; the furthest along counts) and how close to winning by a card. The second number is read from the
card's script, not from a list of cards: a trigger or ability that ends in "you win the game" and the count it waits
for. A deck that poisons or mills is as close to winning as its victims are to losing, in full for the AI's own
counters and library and by half for the other players'.

A board for each in `bridge/table_test.py`, three opponents each, 38 checks. Before the fix 20 of them failed (in
`build/deck_games/c3-before/table_test.before.txt`, from an earlier version of some boards). Two things to know.
The phase 4 note: a player low on life is now predicted to chump block and trade, so being low does not make them a
quick kill; "how close this attack brings them" is halved when they have a blocker for every attacker. And
`play_test.py`'s commander-control board: the AI now finishes the player who already has 11 damage from its
commander, so the test starts a fresh game after it.

Replays on the seeds of the notes, all four AIs (`build/deck_games/c3-before/` on the build of phase 4,
`build/deck_games/c3/` now; 34 games each, none stalled or left a question unanswered; the scripted-pass games 400–401
and 200–201 were not replayed). Two runs of one seed on one build already differ within a few turns (the look-ahead
is timed), so this is a tendency, not a like-for-like score. `deck_games.py` now writes a `TABLE` line to the game
log whenever a player's life, poison, library, Gates or commander damage changes, and `bridge/table_stats.py` counts
the attacks against it. An attack is one player sending creatures at one other player.

| Other players' attacks at the deck, by how far its theme had come | Before | Now | Even pick |
|---|---|---|---|
| Kenrith: 0–3 Gates | 5 of 38 (13%) | 5 of 37 (13%) | 33% |
| Kenrith: 4–6 Gates | 8 of 42 (19%) | 19 of 33 (57%) | 35–37% |
| Kenrith: 7 or more Gates | 8 of 15 (53%) | 9 of 9 (100%) | 35–47% |
| Phenax: attacker's library 30 or more | 27 of 73 (36%) | 31 of 71 (43%) | 34–36% |
| Phenax: attacker's library 15–29 | 3 of 6 | 6 of 7 | 33–42% |
| Phenax: attacker's library under 15 | 1 of 5 | 0 of 1 | 33–37% |
| Ixhel: attacker has 0 poison | 14 of 38 (36%) | 13 of 32 (40%) | 36–37% |
| Ixhel: attacker has 1–3 poison | 12 of 26 (46%) | 13 of 29 (44%) | 34–38% |
| Ixhel: attacker has 4–6 poison | 3 of 5 | 2 of 5 | 33–40% |
| Ixhel: attacker has 7 or more | 2 of 2 | 2 of 2 | 33–42% |

| All attacks with a choice: at the opponent closest to losing | Before | Now | Even pick |
|---|---|---|---|
| Ixhel games | 64 of 99 (64%) | 56 of 90 (62%) | 38% |
| Phenax games | 54 of 95 (56%) | 53 of 103 (51%) | 37–40% |
| Kenrith games | 54 of 95 (56%) | 58 of 100 (58%) | 40% |
| Karlov games | 72 of 107 (67%) | 91 of 124 (73%) | 38–39% |

| Deck, seeds | Before | Now |
|---|---|---|
| Ixhel g300–g307 | 0 won; 3 players put out by poison | 1 won; 6 by poison; no attack at a planeswalker (1 before) |
| Phenax g300–g307 | 1 won; 2 players put out by an empty library | 1 won; 5 by an empty library |
| Kenrith g300–g307 | 4 won, 2 by Maze's End (turns 60, 42); 2 lost to an empty library | 5 won, all by Maze's End (turns 29, 36, 46, 49, 55); 3 lost to life |
| Karlov g100–g109 | 5 won; 19 of 31 drains with a choice at the lowest life | 8 won; 40 of 40 |

What the tables show. The Gate deck is now attacked for its Gates: from four Gates on it takes more than an even
share and from seven on every attack, where before it was left alone until seven. It still won five of eight, sooner
than before, which is the tutors: Maze's End was found and the Gates had new names. The mill deck is attacked more
once libraries are below thirty, on few attacks. For poison the counts are too small to say anything (seven attacks
by a player at four or more counters, in both runs). The share of attacks at the opponent closest to losing was high
before the fix (the old bonus below 20 life) and did not move beyond what eight games scatter. Drains follow the
lowest life total every time. Not seen in the replays, so shown on the boards only: Swords to Plowshares (cast twice
in ten games in both runs, neither time at a player near death), Court of Cunning (its trigger did not come up in the
new run; six times at one player before), the clones (the Ezuri deck was not replayed).

Still open in C3: nothing as a bug. Damage spells at a player, discard and Door to Nothingness were moved to
`TableRead` in phase 6 (see C4). Karlov's counters, alternate wins that are not a count on the card, and the human
being read the same way as the AIs moved to `docs/ai-skill-todo.md` (S3, S4, S7).

### C4. It spends resources badly

| # | Misplay | Seen | Now |
|---|---|---|---|
| C4.1 | X and kicker: Maddening Cacophony unkicked with the mana spent on small spells; Secure the Wastes for X = 1–2; X ≤ 2 spells still cast with banked mana (3 left after the mana-pool patch). | mill g306, lifegain, mana pool | **Fixed.** A kicker that costs three or more and is at most two land drops away keeps the spell in hand; with the mana there, the kicked spell is cast before a cheaper spell can take its mana (the look-ahead's list holds only the plain spell, so the kicked one is built for it). An X spell with no target is not cast for X under 3, or under half of the turn's mana, unless the AI is in danger or would discard. Replays: X of 2 or less went from 8 of 29 to 2 of 30 X spells (mana pool); Secure the Wastes once for X = 2 before, not now; Cacophony kicked 2 of 3 times (0 of 2 before; the third was cast on its fourth turn, the kicker out of reach). Targeted X spells are not covered: Mind Grind was cast for 2 once. |
| C4.2 | Tutors cast as soon as possible: Mystical Tutor turn 2 then Ponder the same turn; Solve the Equation on turns 3–6 for a seven-mana spell. | alternate wins | **Fixed.** An instant or sorcery that searches its own library for a nonland card waits until the card it would take (the win card, else the best) costs at most its lands plus two (plus one when the card goes on top of the library). Elminster replays: the earliest tutor was on table turn 6 (its second turn), then 15 and 21; now 31 (its eighth). Creature and land tutors are left alone. |
| C4.3 | Energy: dumps all of it at once (Aether Refinery took 10), or hoards it when gains outrun sinks (died with 36); paid one of two Voltstorm Angel triggers. | energy g1 | **Fixed on the board; no effect in the games.** "Pay any amount of energy" now leaves what the other energy costs on its board will ask for this turn, and an energy-only "you may pay" trigger Forge declines is paid on its own turn when the energy is there (the board: both Angels paid and a Refinery token of six, before one or none and a token of ten). The hoarding was not a refusal: Sphinx of the Revelation is activated on the board, before and after; the deck has few sinks and holds its mana. Aether Refinery is only activated with the look-ahead on, never by the fixed rules. Replays: 3 of 10 won before, 2 now. |
| C4.4 | Equipment: Skullclamp never on a token (0 of 17), re-equipped to the same creature three times a turn, used on its own Plague Stinger; Grafted Exoskeleton on a creature that already has toxic. | lifegain, poison | **Open, not looked at** (`AttachAi`). |
| C4.5 | Optional payments skipped: Well of Lost Dreams paid on 14 of 77 triggers, Dawn of Hope about 10 of 26; Karn's Bastion and Contagion Clasp almost never activated. | lifegain, poison | **Open, not looked at.** Most of these need mana held open through other players' turns, which the AI does not plan. Moved to `docs/ai-skill-todo.md` (S6). |
| C4.6 | Sequencing: Soul Warden cast after the turn's other creatures; Archangel of Thune and Elspeth after combat when before would have made the attack lethal. | lifegain g100, g108, g201 | **Fixed.** A permanent that makes creatures or grows the team is cast in the first main phase when what it adds makes this turn's attack kill a player; Elspeth's tokens are made before combat on such a turn. A creature that triggers on other creatures entering is cast before them. On the board Elspeth comes first and the player at 12 is out; before, she came after combat. Not seen in the ten replays (Archangel cast once, Elspeth once, neither on a kill turn). |
| C4.7 | Phenax attacks instead of milling (costs 7 cards each time); Jace, Memory Adept +1 instead of 0 the turn before he died. | mill g303 | **Phenax fixed**: a creature with its own "{T}: mill" that mills more than it would hit for stays home and mills, unless the attack kills. Replays: 4 attacks and 3 mills before, 2 and 3 now. **Jace** moved to `docs/ai-skill-todo.md` (S7). |
| C4.8 | Counterspells on small spells. | mill g303 | **Fixed.** With more than two players, a counterspell is not cast on a spell of mana value 2 or less that is not aimed at the AI or its permanents; the look-ahead's own list of answers is cut the same way. Replays: too few to count (5 counterspells in eight mill games before and now; Elminster 15 and 11). |
| C4.9 | Cards never cast across 7–10 games: Rise of the Dark Realms, Syr Konrad, Psychic Corrosion, Drowned Secrets, Mind Funeral, Guild Summit, Constant Mists, Life from the Loam, Splendid Reclamation; Nephalia Drownyard unused. | mill, Maze's End | **Not a misplay, nothing changed.** Each is cast on a board with the mana for it and something to do (old build and new), and the four later runs show them: Rise of the Dark Realms cast 2 and discarded 2 (nine mana), Syr Konrad triggered 47 times, Psychic Corrosion cast 7, Drowned Secrets 1, Mind Funeral 2, Guild Summit 5, Splendid Reclamation 1 (discarded 5: few lands in the graveyard), Nephalia Drownyard activated about 7 times. Life from the Loam is refused for want of three lands in its graveyard (11 times, rightly). Constant Mists was never cast in a game and is cast on the board under a lethal attack; in the games the deck was not holding two mana at that moment. The first runs were simply too few games for seven- to nine-mana cards. |

C2.6, the control deck. A creature board wipe is now judged against all opponents' boards together (Forge compared
one opponent's creatures with its own, so three medium boards never added up, and the seat of the empty-handed
opponent decided it), and one that is due is cast before anything else in the main phase: opposing power of 6 or
more that would take half its life in a round, with its own creatures worth less than half of theirs. A planeswalker
commander that has been cast before is not recast into a board that kills it on the next attack (one opponent's
attackers, less what its blockers stop, against the loyalty it would have after a plus). The first cast and a cast
onto a quiet board are made as before. Elminster replays, eight games on seeds 100–107: 3 won after phase 4, 2 on
the build before this phase, 5 now, with 3 losses to life instead of 5 or 6; Approach of the Second Sun was cast 10
times (3 before). It cast fewer wipes (10, before 14) and its commander as often (17); eight games cannot say which
rule made the difference.

The "Still open in C3" effects were cheap to move: damage at a player (`DamageDealAi`, `DamageAiBase`) asks
`TableRead.lifeLossTarget`, discard sorts its targets with `TableRead.sortForDiscard` (a player close to winning by a
card first, then the fullest hand), and Door to Nothingness takes a player close to winning before the biggest board.

New rules are in `Resources.java` (`patches/forge-ai-resources.patch`, with `ComputerUtilAbility`, `DestroyAllAi`,
`ImmediateTriggerAi`, `TokenAi`, `DiscardAi`, `DamageAiBase`, `DamageDealAi`); the lines in files other patches own
are in those patches. A board for each in `bridge/resources_test.py`, 54 checks, with and without the look-ahead
where the two take different paths; on the build before, 23 checks failed (`build/deck_games/c4-before/
resources_test.before*.txt`, three partial runs). The setup hook takes `"casts": {"p1": 2}` for commander tax.

Replays on the notes' seeds (`build/deck_games/c4/`, 78 games, none stalled or left a question unanswered; one
look-ahead error, a card the game copier could not map, not in the changed code). Before is the build of phase 5:
`build/deck_games/c4-before/` for the five decks phase 5 did not replay and `build/deck_games/c3/` for the rest.
Counted by `bridge/resource_stats.py`. Two runs of one seed differ within a few turns, so read these as tendencies.

| Deck, seeds | Before | Now |
|---|---|---|
| Satya (energy) g1–g10 | 3 won; Aether Refinery used 5 times | 2 won; 3 times |
| Kruphix (mana pool) g1–g10 | 1 won; 29 X spells, 8 for X ≤ 2 | 1 won; 30 X spells, 2 for X ≤ 2 |
| Elminster g100–g107 | 2 won, 6 lost (5 to life); first tutor on table turn 6; 14 wipes; Approach cast 3 times | 5 won, 3 lost to life; first tutor on turn 31; 10 wipes; Approach 10 times |
| Ezuri g100–g107 | 2 won; Biovisionary cast 3 times, Simic Ascendancy never | 2 won; 6 times, twice |
| Ramirez g100–g107 | 0 won | 0 won |
| Karlov (lifegain) g100–g109 | 8 won; Secure the Wastes for 2 once | 7 won; none for 2 or less |
| Ixhel (poison) g300–g307 | 1 won | 1 won |
| Phenax (mill) g300–g307 | 1 won; Phenax attacked 4 times, milled 3; Cacophony kicked 0 of 2 | 2 won; attacked 2, milled 3; kicked 2 of 3 |
| Kenrith (Maze's End) g300–g307 | 5 won | 4 won |

What the table shows: the control deck is the one that moved, and small X is nearly gone. Everything else is inside
what eight or ten games scatter. Ramirez (treasure) still wins nothing and Ixhel one game; neither is a resource
problem these rules touch.

Still open in C4: equipment (C4.4), targeted X spells, Aether Refinery on the fixed rules. Optional payments and
held-up mana (C4.5), Jace's 0 (C4.7) and the C3 leftovers moved to `docs/ai-skill-todo.md`.

## Phase 7: full replay (2026-12-09)

All eleven decks on the build of `fb1991d`, on the seeds of their first runs: 96 all-AI games (deck in seat 1) and 20
games with the app's scripted human passing (deck in seat 2 as an AI; for energy the script plays the deck itself, as
in its first run). Atraxa had no first run and played seeds 1–8. Three games at a time, as in phases 3–6. No code was
changed. Results, logs and the two scripts: `build/deck_games/final/` (`run.sh`, `suites.sh`).

Two runs of one seed differ within a few turns, and the first runs were played on earlier builds against the same
precons, so every row is a tendency, not a like-for-like score.

**All 116 games ended. No stall, no timeout of the runner, no unanswered question, no engine crash.** The first runs
had two games that did not end (Ayli g108, the trigger loop; Phenax g305, the Sliver turn).

### Errors, by game

The engine log carries no turn numbers, so a turn is given only where the game log shows the same event.

| What | Where | Count |
|---|---|---|
| A4 repair lines ("required attackers added") | Ixhel g301 115, Ayli g201 73, Kenrith g301 57, Phenax g305 46, Kenrith g305 33, Atraxa g8 18, Satya g8 8 | 350 in 7 games; 340 in look-ahead copies, 10 in real declarations |
| A4, the 10 real declarations | Ixhel g301 ×3 (Giant Adephage T33, Grateful Apparition T34, Riku), Kenrith g305 ×2 (Slivers), Kenrith g301 (Ghired), Phenax g305 (Slivers), Ayli g201 (Eumidian Wastewaker), Atraxa g8 (Angel of Indemnity, T44), Satya g8 (Angel of Indemnity) | all goaded or "attacks each combat" creatures of other decks |
| AI thinking limit reached (`TimeoutException`) | Atraxa g6 ×9 (95 turns, 12.5 minutes), Ezuri g200 ×5, Atraxa g8, Kruphix g3, Satya g22, Kenrith g303 | 18 in 6 games |
| Look-ahead: card the game copier could not map | Elminster g201 ×5, Satya g8, Phenax g301 | 7 (known kind) |
| Look-ahead: `NullPointerException` in a rollout | Ezuri g200 (`paperCard` is null), Ixhel g300 (`Pair.getLeft()`) | 2 |
| **New, A13.** `StackOverflowError` while the AI lists its plays: `EffectAi.checkApiLogic` → `ComputerUtil.targetPlayableSpellCard` → `AiController.canPlaySa` → `EffectAi.checkApiLogic` … | Satya g22 (pass game) ×3 | the AI lost those decisions; upstream Forge code, in no patch |
| **New, A14.** `NullPointerException` in `CopySpellAbilityAi.checkApiLogic` → `SpellApiToAi.get` (a null API key), in a real decision | Kenrith g303 ×2 | the AI lost those decisions; upstream Forge code, in no patch |
| "[bridge] could not remove the playback pauses" at start-up | Ezuri g101, Kenrith g303 | 2 (seen in every phase; harmless) |

### Results per deck

AI games first; the scripted-pass games are in the last column. "After its phase" is the replay of the phase that
worked on that deck's items. Wins: A = by the deck's win card, L = as the last player left. Minutes are wall time for
a whole game.

| Deck (AI seeds) | Run | Won | How won | How lost | Turns | Min | Errors | Pass games |
|---|---|---|---|---|---|---|---|---|
| Elminster (100–107) | first | 3 of 8 | 3 A (Approach) | 5 life | 54 | 4.1 | 5 repairs | 2 of 2 (Approach) |
| | phase 6 | 5 of 8 | 5 A | 3 life | 47 | 3.1 | none | not played |
| | now | 4 of 8 | 3 A, 1 L | 4 life | 46 | 2.9 | none | 1 of 2 (L); 1 life |
| Ezuri (100–107) | first | 1 of 8 | 1 L | 7 life | 44 | 2.5 | 5 look-ahead | 1 of 2 |
| | phase 6 | 2 of 8 | 1 A (Simic Ascendancy), 1 L | 6 life | 43 | 2.9 | 5 AI timeouts | not played |
| | now | 3 of 8 | 3 L | 5 life | 41 | 2.7 | none | 0 of 2; 2 life |
| Ramirez (100–107) | first | 1 of 8 | 1 L | 7 life | 51 | 3.8 | none | 0 of 2 |
| | its patch | 1 of 8 | 1 A (Mechanized Production) | 7 life | 47 | 8.1 | 223 AI timeouts | 1 of 2 (A) |
| | phase 3 | 0 of 8 | – | 8 life | 50 | 3.7 | none | not played |
| | now | 1 of 8 | 1 A (Revel in Riches, g104 T50) | 7 life | 44 | 3.0 | none | 0 of 2; 2 life |
| Ayli (100–109) | first | 1 of 10 | 1 L | 4 life, 2 commander, 1 Lich's Mastery, 1 draw, 1 not finished | 51 | 5.2 | g108 loop, 6 AI timeouts | 1 of 2; 1 Lich's Mastery |
| | phase 4 (100–107) | 0 of 8 | – | 7 life, 1 commander | 47 | 4.0 | none | not played |
| | now | 0 of 10 | – | 6 life, 1 poison, 1 Lich's Mastery, 1 Transcendence, 1 draw | 49 | 3.6 | none | 1 of 2 (L); 1 Lich's Mastery |
| Karlov (100–109) | first | 5 of 10 | 1 A (Felidar Sovereign), 4 L | 4 life, 1 to an opponent's Simic Ascendancy | 45 | 3.1 | 1 AI timeout | 2 of 2 |
| | its patch | 8 of 10 | 8 L | 2 life | 45 | 4.3 | none | 1 of 2 |
| | phase 5 | 8 of 10 | 1 A, 7 L | 2 life | 41 | 2.7 | none | not played |
| | now | 6 of 10 | 2 A (g105, g107), 4 L | 4 life | 40 | 2.4 | none | 1 of 2; 1 life |
| Kruphix (1–10) | first | 1 of 10 | 1 L | 8 life, 1 empty library | 50 | 3.0 | 61 repairs, 1 Guardian Archon error | 1 of 2 |
| | its patch | 1 of 10 | 1 L | 9 life | 51 | 3.4 | 88 repairs | 0 of 2 |
| | phase 6 | 1 of 10 | 1 L | 7 life, 1 poison, 1 empty library | 54 | 3.8 | none | not played |
| | now | 2 of 10 | 1 A (Helix Pinnacle, g3), 1 L | 7 life, 1 poison | 49 | 3.4 | 1 AI timeout | 1 of 2; 1 life |
| Satya (1–10) | first | 2 of 10 | 2 L | 6 life, 1 commander, 1 poison | 45 | 2.8 | 81 illegal attacks | 0 of 2 |
| | phase 6 | 2 of 10 | 2 L | 8 life | 45 | 2.9 | 1 look-ahead | not played |
| | now | 4 of 10 | 4 L | 6 life | 45 | 3.5 | 1 look-ahead, 8 repairs | 0 of 2; 2 life; A13 |
| Atraxa (1–8) | phase 4 (1–2) | 1 of 2 | 1 L | 1 life | 72 | 4.5 | none | – |
| | now | 4 of 8 | 4 L | 3 life, 1 empty library (g6, T90, at 102 life) | 68 | 5.9 | 10 AI timeouts, 18 repairs | – |
| Ixhel (300–307) | first | 2 of 8 | 2 L; 5 players out by poison | 6 life | 45 | 3.4 | 114 repairs | 1 of 2; 2 by poison |
| | phase 5 | 1 of 8 | 1 L; 6 by poison | 7 life | 41 | 2.8 | 72 repairs | not played |
| | now | 1 of 8 | 1 L; 4 by poison | 6 life, 1 commander | 44 | 3.2 | 115 repairs, 1 look-ahead | 0 of 2; 2 by poison |
| Phenax (300–307) | first | 3 of 8 | 3 L; 7 players out by an empty library | 4 life, 1 not finished | 43 | 8.1 | g305 at the 40-minute limit, 79 AI timeouts | 2 of 2 |
| | phase 6 | 2 of 8 | 2 L; 6 by library | 6 life | 46 | 4.0 | 12 repairs | not played |
| | now | 1 of 8 | 1 L; 5 by library | 7 life | 45 | 3.2 | 46 repairs, 1 look-ahead | 1 of 2; 1 life |
| Kenrith (300–307) | first | 5 of 8 | 3 A (Maze's End, turns 65, 49, 39), 2 L | 3 life | 49 | 3.6 | 47 repairs, 7 AI timeouts | 0 of 2 |
| | phase 5 | 5 of 8 | 5 A (turns 29–55) | 3 life | 45 | 3.3 | 144 repairs | not played |
| | phase 6 | 4 of 8 | 4 A | 4 life | 42 | 3.0 | 58 repairs | not played |
| | now | 1 of 8 | 1 A (g302, turn 21) | 7 life | 48 | 4.0 | 90 repairs, A14 | 1 of 2 (A, g400 turn 21); 1 life |

Ten decks with a first run: 24 of 88 AI games won then, 23 of 88 now. By the deck's own win card: 7 then, 8 now.

### Blocks and life lost (`block_stats.py`, AI games)

| Deck | First run | Now |
|---|---|---|
| Ixhel | 17 of 96 blocked (17%), 33.8 combat damage, 44.8 life lost a game | 11 of 78 (14%), 34.5, 46.4 |
| Phenax | 14 of 91 (15%), 26.0, 35.5 | 22 of 102 (21%), 32.2, 43.8 |
| Kenrith | 5 of 54 (9%), 18.5, 29.1 | 11 of 74 (14%), 39.0, 42.1 |
| Elminster | 32 of 104 (30%), 35.4, 49.1 | 14 of 59 (23%), 29.8, 40.4 |
| Ayli (100–107; g108 took 7,567 in one attack and is left out) | 7 of 112 (6%), 49.0, 65.5 | 8 of 104 (7%), 43.6, 62.4 |
| Ezuri | 15 of 83 (18%), 41.5, 55.0 | 1 of 48 (2%), 30.9, 37.0 |
| Ramirez | 18 of 71 (25%), 27.9, 46.9 | 14 of 77 (18%), 26.2, 43.9 |
| Karlov | 24 of 126 (19%), 34.5, 50.0 | 16 of 82 (19%), 23.4, 35.5 |
| Kruphix | 17 of 129 (13%), 44.1, 48.3 | 4 of 101 (3%), 33.5, 37.5 |
| Satya | 12 of 109 (11%), 46.5, 48.9 | 23 of 141 (16%), 40.3, 44.3 |
| Atraxa | no first run | 19 of 179 (10%), 44.0, 52.1 |

The share blocked did not move in any one direction, as phase 4 already found. Seven of ten decks lose less life a
game than in their first run; the three that lose more are the three whose theme the table now reads (Kenrith: twice
the combat damage).

### Where the attacks went (`table_stats.py`, AI games)

The first runs have no `TABLE` lines, so "before" is the build of phase 4 (`c3-before`) and "phase 5" is `c3`.

| Other players' attacks at the deck | Before | Phase 5 | Now | Even pick |
|---|---|---|---|---|
| Kenrith: 0–3 Gates | 5 of 38 (13%) | 5 of 37 (13%) | 3 of 34 (8%) | 33% |
| Kenrith: 4–6 Gates | 8 of 42 (19%) | 19 of 33 (57%) | 16 of 34 (47%) | 37% |
| Kenrith: 7 or more | 8 of 15 (53%) | 9 of 9 | 8 of 8 | 35% |
| Phenax: attacker's library 30 or more | 27 of 73 (36%) | 31 of 71 (43%) | 37 of 70 (52%) | 34% |
| Phenax: 15–29 | 3 of 6 | 6 of 7 | 5 of 6 | 42% |
| Phenax: under 15 | 1 of 5 | 0 of 1 | 4 of 4 | 46% |
| Ixhel: attacker has 0 poison | 14 of 38 (36%) | 13 of 32 (40%) | 10 of 33 (30%) | 34% |
| Ixhel: 1–3 poison | 12 of 26 (46%) | 13 of 29 (44%) | 20 of 34 (58%) | 37% |
| Ixhel: 4–6 | 3 of 5 | 2 of 5 | 2 of 3 | 44% |
| Ixhel: 7 or more | 2 of 2 | 2 of 2 | 1 of 1 | 50% |

| Attacks with a choice, at the opponent closest to losing | Before | Phase 5 | Now | Even pick |
|---|---|---|---|---|
| Ixhel games | 64 of 99 (64%) | 56 of 90 (62%) | 63 of 102 (61%) | 39% |
| Phenax games | 54 of 95 (56%) | 53 of 103 (51%) | 60 of 93 (64%) | 39% |
| Kenrith games | 54 of 95 (56%) | 58 of 100 (58%) | 66 of 98 (67%) | 40% |
| Karlov games | 72 of 107 (67%) | 91 of 124 (73%) | 84 of 108 (77%) | 39% |

Now, all games of the other decks: Elminster 80 of 117 (68%), Ezuri 90 of 132 (68%), Ramirez 81 of 115 (70%), Ayli
98 of 149 (65%), Kruphix 90 of 148 (60%), Satya 130 of 184 (70%); Atraxa 45 of 97 (46%), with 60 more attacks at its
planeswalkers.

### Resources (`resource_stats.py`, AI games)

| Deck | First run (from the notes, all its games) | Phase 6 | Now |
|---|---|---|---|
| Kruphix: X spells, and for X of 2 or less | 48, 21 (12 games) | 30, 2 | 25, 1 (Pull from Tomorrow for 2) |
| Elminster: first tutor, table turn | 6 (phase 5 build) | 31 | 31 (six tutors, turns 31–57) |
| Elminster: board wipes cast | 14 (phase 5 build) | 10 | 16 |
| Elminster: Approach of the Second Sun cast | 3 (phase 5 build) | 10 | 7 |
| Elminster: commander cast | 17 (phase 5 build) | 17 | 13 |
| Ezuri: Biovisionary, Simic Ascendancy cast | in 4 games, never | 6 times, twice | 5 times, never |
| Ramirez: Revel in Riches, Mechanized Production cast | in 3 games, in 4 | twice, never | twice (one win), never |
| Karlov: Secure the Wastes | for 1 and 2 | once, not small | once, not small |
| Phenax: attacks, mills by its own ability | 6, 39 (10 games) | 2, 3 | 3, 5 |
| Phenax: Maddening Cacophony kicked | 1 kicked, 1 not | 2 of 3 | 2 of 3 |
| Satya: Aether Refinery used | – | 3 | 0 |

### The fixed items, one by one

"Holds": the situation came up and the fix did its work. "Nothing": it did not come up. "Back": the misplay was seen.

| Item | Verdict | What the games show |
|---|---|---|
| A1 trigger loop | Holds | Ayli g108, the seed of the loop, with Bright-Palm at the table, ended on turn 55. No game stalled. |
| A2 Guardian Archon | Holds | The card is in three games (Atraxa g6, Satya g10, Kruphix g10); no error. |
| A3 Sewer Nemesis | Holds | In Phenax g302 and g307; no rollout lost. |
| A4 forced attackers | Open, as before | 350 repair lines, 340 in look-ahead copies, 10 in real declarations (table above). |
| A5 Sliver turn | Holds for the Slivers | Phenax g305, the same Sliver deck: 45 turns in 165 s, no AI timeout. 18 AI timeouts elsewhere, 9 of them in Atraxa g6. |
| A6 Mind Grind for 0 | Nothing | Mind Grind was not cast. |
| A7 mill log lines | Holds | "… milled Angel of the Ruins and Stitcher's Supplier" before each mill resolves, Mirko Vosk included (Phenax g302 T34). |
| A8 "You gets" | Holds | In no log. |
| A9 "Always yes" loop | Holds | `lifegain_test.py always_yes_loop` passes in both suite runs. Not a game matter. |
| A10 test waits | Holds | No missed turn in either suite run. |
| C1.1 Lich's Mastery | Holds | Exiled four times (Ayli g100, g104, g109, g201), each time as the last thing it had. Two of those are losses "to Lich's Mastery" at 17 and 2 life (g104 T42, g201 T50): see the new entry C1.14. |
| C1.2 Transcendence | **Back** | Ayli g105 T66: cast with Platinum Angel in play (and Gideon cast the same turn); a draw on turn 68, as in the first run. New entry C1.2b. |
| C1.3 Maze's End | Holds, with a gap | Activated at once with the tenth name in g302 and g400 (both won on turn 21). g301 T38 it entered tapped with 14 Gates and the deck died on T41: not a misplay. g307 T33: new entry C1.3b. |
| C1.4 Abyssal Persecutor | Nothing | Cast three times; no opponent was at 0 or less while it was in play. |
| C1.5 poison lethal | Holds | Twice an opponent stood at 8: g305 T31 attacked and put out; g307 T35 put out with Ichor Rats and Karn's Bastion before combat. |
| C1.6 decking itself | Holds | Kruphix lost no game to an empty library (1 in the first run, 1 in phase 6); Genesis Wave cast once. |
| C1.7 Angel's Grace | Nothing | Not cast. |
| C1.8 Enchanter's Bane | Nothing | Cast once by an opponent, never aimed at the deck. |
| C1.9 Revel in Riches | Holds | Ramirez g104: cast on T42, no Treasure spent after it, won on T50. The first Revel win in an AI game. |
| C1.10 Angel of Destiny | Holds | Cast once, at 44 life. Felidar Sovereign at 62, 81, 42 (two wins) and once at 17 as a body. Karlov's counters: still open. |
| C1.11 Helix Pinnacle | Left on purpose | Kruphix g3 won by Helix Pinnacle on turn 56, the first such win. |
| C1.12 Door to Nothingness | Nothing | Not activated. |
| C2.1 blocks | No change to see | Table above. |
| C2.2 Gideon's emblem, kill attacks | Nothing clear | Ayli g107 T35 at −1 life: Storm Crow (a flyer) at Gideon, not blocked; out by poison two turns later. What it had to block with is not in the log. |
| C2.3 Platinum Angel blocks | Nothing | One block, at 37 life (g108 T47); the attacker was pumped after blocks and the Angel was sacrificed to Ayli. |
| C2.4 Kenrith's lifegain | Nothing | 0 of 16 activations. It began one turn at 8 life or less (g306 T36, 3 life), with Kenrith dead and five lands. |
| C2.5 Heroic Intervention | **Back** | Ixhel g305 T32, the seed of the first report: cast after it had declared no blocks against four Slivers, with nothing on the stack. New entry C2.5b. |
| C2.6 control deck | Holds, less clearly | 4 of 8, between the first run (3) and phase 6 (5); 16 wipes, commander cast 13 times. |
| C3.1 attacks at the theme | Holds | Kenrith from four Gates on, Phenax and Ixhel once the counts show (table above). |
| C3.2 drains | Holds | Karlov: 23 of 23 drains with a choice at the lowest life. Court of Cunning did not come up. |
| C3.3 Swords to Plowshares | **Back** | Karlov g106 T31: on Meren's Scourge of Nel Toth with Meren at 10 life, on its own turn at 37 life; Meren went to 16 and was out five turns later. New entry C3.3b. The other three casts were at players above 16 or with one opponent left. |
| C3.4 clones | Holds | With Biovisionary out the copies took it (Cackling Counterpart three times, Quasiduplicate once, two clones entering). No Biovisionary win: it died within three turns each time. |
| C3.5 poison at planeswalkers | Holds | No attack of Ixhel's at a planeswalker in 10 games. |
| C3.6 tutors | Holds, indirectly | The log does not name the card fetched. Two Maze's End wins on turn 21; 14 and 18 Gates in two more games. |
| C4.1 X and kicker | Holds | Small X: 1 of 25. Cacophony kicked twice; the third (g302 T32) was its only spell that turn, unkicked, after nine land drops (lands in play not in the log). |
| C4.2 tutors | Holds | Earliest on table turn 31. |
| C4.3 energy | Nothing | Aether Refinery not used; 4 of 10 won. |
| C4.6 sequencing | Nothing | Archangel of Thune twice, Elspeth once, none on a kill turn. |
| C4.7 Phenax | Holds | 3 attacks, 5 mills. Jace, Memory Adept was not activated. |
| C4.8 counterspells | Nothing to count | 9 in the Elminster games, 3 in the Phenax games. |
| C4.4, C4.5, C4.9 | Not fixed items | Not looked at. |

### New entries (fixed in phase 8, see below)

| # | What | Deck, seed, turn |
|---|---|---|
| C1.2b | **Transcendence cast beside Platinum Angel**, the case C1.2 fixed on the board. Gideon of the Trials, Transcendence and Lich's Mastery were cast in one turn at 3 life with four cards in the library; two turns later the trigger looped and the table drew. | Ayli g105, T66 (draw T68) |
| C1.13 | **Transcendence cast at 16 life with nothing that says "can't lose"**, then life paid to Erebos twice: each payment gains double, 15 → 19 → 21, and the deck lost on the spot. Forge's hint for the card is "not above 5 life". | Ayli g102, T49 (lost T50) |
| C1.14 | **Lich's Mastery cast, then lost to.** The fix holds (the Mastery goes last), but the deck is exiled down to nothing by ordinary damage: 17 life and 2 damage from Mogis ended g104. Whether to cast the Mastery at all into a table that is dealing damage is not judged. Moved to `docs/ai-skill-todo.md` (S5). | Ayli g104 T34 (lost T42), g201 T49 (lost T50) |
| C1.3b | **Maze's End tapped for mana with eight Gates out to cast Reshape the Earth**, which put ten more Gates in: 18 names, Maze's End tapped, no activation, dead on the next turn. The rule of C1.3 keeps Maze's End untapped only from nine names on. | Kenrith g307, T33 (lost T34) |
| C2.5b | **Heroic Intervention cast in combat with nothing to answer**: after its own "no blocks" against four attacking Slivers, at 3 life. Indestructible permanents do not stop the damage. | Ixhel g305, T32 |
| C3.3b | **Swords to Plowshares on a creature of an opponent at 10 life**, on its own turn at 37 life. The rule of C3.3 should have kept it in hand. | Karlov g106, T31 |
| A13 | `StackOverflowError` in the AI's list of plays (`EffectAi` ↔ `targetPlayableSpellCard`); the card is not named in the log. | Satya g22, three times |
| A14 | `NullPointerException` in `CopySpellAbilityAi.checkApiLogic` (`SpellApiToAi.get` with no API). | Kenrith g303, twice |

### The suites

All fourteen at once with nothing else running, twice (`build/deck_games/final/suites/`), 4 minutes 40 seconds and
4 minutes 30 seconds.

| Run | Result |
|---|---|
| 1 | 13 suites with 0 failed; `lifegain_test.py` 1 failed: **A11**, "the log stays short (28 lines for 36 triggers)". The repeats were folded line by line ("15 more times: You triggered Soul Warden", four such lines) instead of as one block. |
| 2 | all 14 with 0 failed (the same check: passed) |

A12's open part did not show: `play_test.py monarch_vote` passed in both runs, and no suite stalled or timed out.
`setup_test.py` and `resources_test.py` passed both times (the fixed half of A12).

### Summary

**What got better**
- Every game ends. The loop (A1) and the Sliver turn (A5) are gone on their own seeds; the Guardian Archon and Sewer
  Nemesis errors are gone; the ten decks' games take 2.4 to 4 minutes on average where the worst first runs took 8
  (Atraxa's long games: 5.9).
- Win cards win: 8 wins by the deck's own card against 7, two of them for the first time in an AI game
  (Revel in Riches, Helix Pinnacle), and Felidar Sovereign twice. Maze's End wins on turn 21 where it took 39 to 65.
- The table is read: the Gate deck is attacked from four Gates on, the mill deck as libraries shrink, drains go at
  the lowest life every time, small X spells and early tutors are gone.
- Most decks lose less life a game (seven of ten).

**What didn't move**
- Games won: 24 of 88 in the first runs, 23 of 88 now. The gains (Satya 2 → 4, Ezuri 1 → 3, Elminster 3 → 4, Karlov
  5 → 6, Kruphix 1 → 2) are the size of the losses (Kenrith 5 → 1, Phenax 3 → 1, Ixhel 2 → 1, Ayli 1 → 0).
- The three theme decks win less because the fix of C3.1 works against them: the other three players now attack the
  deck that is closest to winning. Kenrith takes twice the combat damage of its first run.
- The share of attackers blocked, Ramirez (1 win), Ayli (none), and how the decks lose: 62 of the 96 AI games were
  lost to life.

**What is still open, by the games it decided here**
1. **Dying to life with a thin board** (C2, the part phase 4 could not reach): 62 of 96 AI games. No single rule.
   A strategy item, now in `docs/ai-skill-todo.md` (S1).
2. **Transcendence** (C1.2b, C1.13): 2 games, a draw and a loss, both Ayli's.
3. **Lich's Mastery cast into damage** (C1.14): 2 games. Now in `docs/ai-skill-todo.md` (S5).
4. **Maze's End tapped for Reshape the Earth** (C1.3b): 1 game.
5. **Swords to Plowshares at a player on 10 life** (C3.3b) and **Heroic Intervention in combat** (C2.5b): seen once
   each; neither decided its game (the first was lost 26 turns later, the second was lost to that attack either way).
6. **A11**, the log folding under load: 1 of 2 suite runs. A test matter.
7. **A4** repairs (10 real declarations in 116 games), **A13**, **A14**, the look-ahead's unmapped cards, AI timeouts
   (18): the AI lost single decisions; no game shows a result changed by one.
8. Not seen this time, still open: A12's lost "end my turn", A6, Kenrith's lifegain in a game (C2.4), equipment
   (C4.4). Karlov's counters, optional payments and Jace's 0 are in `docs/ai-skill-todo.md`.

## Phase 8: what the full replay left (2026-12-09)

Every entry of "New entries" above, the engine errors of the replay's error table and the two test flakes. Each has
a fixed board in the new `bridge/remaining_test.py` (39 boards, most on the fixed rules and with the look-ahead):
**28 checks failed on the engine as phase 7 left it, none fail now.** The games the items came from were replayed on
their seeds, and the lifegain and poison decks whole (32 games, `build/deck_games/phase8/`; "before" is
`build/deck_games/final/`). The replays ran before the last four changes of the phase (the copied spell on the stack,
the second land-drop rule, the clone rule in `LastWord`, the loop guard); the two games those came from were replayed
again (`phase8/again/`), the rest is covered by the boards and suites.

### Why the misplays came back: more ways to the stack than the two that were guarded

The rules of phases 3 to 6 are asked where the fixed rules weigh a play and where the look-ahead builds its list. A
play reaches the stack by other ways too: a shortcut that takes a play before anything is weighed, a candidate the
look-ahead aims itself, a card's own cast preference that only the fixed rules read. The new `LastWord.java` is asked
once more in `PlayerControllerAi.playWithRollback`, the one place every play of the AI's passes just before it goes
on the stack in the real game, with its targets chosen. A play it refuses is not tried again that turn, and the
engine log says "[last word] … does not play …" with the reason (`LAST_WORD_TRACE=1` adds the stack trace of who
asked).

| # | Cause | Fix | Board, before → after | In the replay |
|---|---|---|---|---|
| C1.2b | **The look-ahead.** On the board (Platinum Angel out at 3 life; Gideon, Transcendence, Lich's Mastery in hand) the fixed rules kept Transcendence in hand and the look-ahead cast it: C1.2's rule was asked for its list, but the play that reached the stack was not the one that had been checked. Gideon in the same turn was not needed for it. | `LastWord` refuses a loss-at-a-life-total card beside "you can't lose the game". | cast with the look-ahead → not cast, either mode | Ayli g105: Transcendence not cast; before, a draw for the table on turn 68. The deck lost to life on turn 64. |
| C1.2, the other order | Not covered at all: with Transcendence out, Platinum Angel was cast in both modes, and Gideon's emblem made with the look-ahead. | The same rule in both directions: a "can't lose" permanent, or an emblem that says so, is refused while a permanent of the AI's loses the game at a life total. Gideon is still cast and used for his other abilities. | Angel cast in both modes, emblem with the look-ahead → neither | – |
| C1.13 | Forge's hint for Transcendence is `AICastPreference: NeverCastIfLifeAbove$ 5`. Only the fixed rules read it; the look-ahead cast the card at 16 life. | `WinGuard.outsideItsLifeTotal` reads the hint for every path (`NeverCastIfLifeAbove`, `NeverCastIfLifeBelow`). | cast with the look-ahead → not cast | Ayli g102: not cast (before: cast on turn 49, lost to it on turn 50). Lost to life on turn 53. |
| C1.3b | Three things. "Maze's End wins now" asked for ten names *and* a Gate left in the library; after Reshape the Earth there was none, so the rule let go and Maze's End was mana again. With fewer than nine names nothing kept it untapped. And the end-step activation of the turn before returned it to hand, where it stayed: the AI's land drop was a Swamp, twice. | Ten names win whatever the library holds. With a spell in hand that brings the missing names from the library, and other lands for the spell and the activation, Maze's End is no mana source, the end-step activation is skipped and the spell is cast first. A land whose own ability wins the game is the land drop before any other, and after it a land that win counts and is not in play under that name yet (with Maze's End played first, a fetched Gate stayed in hand while a freshly drawn Island was played: `table_test.py tutor_gate` caught it). | 12 other lands: no win on the fixed rules → Reshape, activation, win in one turn, both modes. 9 other lands: no win on the second turn → win in the second turn's upkeep. | Kenrith g307: Reshape on turn 33 again, this time from no Gates to nine; the deck won on turn 47 by life (before: lost on turn 34). g301 and g303, replayed for their errors, were won by Maze's End on turns 18 and 28 (both lost before). |
| C2.5b | Not the look-ahead, and not "no blocks": Ixhel had blocked one Sliver with its commander. Forge's rule for such a spell is "cast it when it saves a creature in combat", and it did, in a combat whose unblocked damage killed the AI whatever became of the blocker. | `PumpAllAi`: in the declare-blockers step of an opponent's turn, a spell that only saves creatures is not cast when this combat leaves the AI below 1 life anyway. Where the block is the whole combat it is still cast (second board). | cast at 2 life under four attackers, both modes → not cast; the saving cast stays | Ixhel g300–g307: Heroic Intervention not cast by the deck (once before, g305). |
| C3.3b | **The look-ahead.** The fixed rules kept Swords in hand; the look-ahead's candidate carried a target the rule of C3.3 had never seen. | `TableRead.feedsTheDying`: the rule of C3.3 asked with the targets chosen, by `LastWord`. | cast at the creature of the player at 10 life (look-ahead) → cast at another player's creature | Karlov g100–g109: Swords cast twice, at creatures of players at 24 life and above (before: four times, once at a player at 10). |
| C4.4 Skullclamp | Forge leaves out every creature the equipment would kill, so a token never got it, and nothing stopped a second "equip" on the creature that already wore it (seven times on Ajani's Pridemate in g102, a mana each). | `AttachAi.tokenToCashIn`: an equipment that draws when its creature dies and takes toughness goes on the cheapest own token it kills, before anything else. `LastWord` refuses an equip onto the wearer, and onto a creature *card* of the AI's that it kills (Plague Stinger). | never on a token (no card drawn) → both tokens, four cards | See the table below. |
| C4.4 Grafted Exoskeleton | On a creature that already has toxic: judged a strong play, not a bug (see `docs/ai-skill-todo.md`). What was a bug waiting to happen: moving it sacrifices the creature that wore it. | `LastWord` refuses to move an equipment whose "unattached" trigger sacrifices, off a creature of its own. | (the move was not made before either) | Exoskeleton equipped 3 times before, 0 after: it was not cast in the after games. |

Equipment in the two decks' games (all seats, "activated … targeting"):

| | Before (18 games) | After (18 games) |
|---|---|---|
| Skullclamp on a token | 0 | 14 (Soldier 6, Bird 4, Vampire 2, Phyrexian Mite 2) |
| Skullclamp on Ajani's Pridemate | 7, all in one turn | 1 |
| Skullclamp on Plague Stinger, Contaminant Grafter | 2 | 0 (refused once for each deck: "it would kill a creature card of its own") |
| Skullclamp on a commander or another creature that lives | 7 | 7 |
| Equip onto the creature that already wears it, refused | – | 4 (Skullclamp twice, Swiftfoot Boots, Bitterthorn) |
| Karlov won | 6 of 10 | 8 of 10 |
| Ixhel won | 1 of 8 | 0 of 8 |

The optional three:

| What | Cause | Fix | Board, before → after |
|---|---|---|---|
| Targeted X for a small X | The small-X rule of C4.1 skipped every spell with a target, as removal. Mind Grind has no target and was covered; the one cast "for 2" came by a path that did not ask. | A spell aimed at players only whose X is cards counts like one without a target (damage and life loss still take the X their target asks for), and `LastWord` asks the rule for every path. | Stroke of Genius for 2 with five Islands: cast in both modes → not cast. Mind Grind: 2 with four lands not cast, 7 with nine lands cast (before and after). |
| Draws that deck the AI (C1.6's open part) | A draw spell aimed at itself was not counted as a forced draw, and "you may draw" was accepted down to the last card. | A targeted draw counts once it is aimed at the AI; `LastWord` asks; "you may draw" is declined when it leaves no card for the next draw step. | Archivist and Deep Analysis with three cards left: the board passed before too (Forge's own check held here); it is kept as a guard. |
| Aether Refinery on the fixed rules (C4.3) | "You get {E}" names a player. The counter rule looked for a card to put counters on, found none and refused. | Counters for the AI itself are taken. | never activated → three times in two turns, tokens of 2 and 6 |

### Engine errors

| # | Card and cause | Fix | Board | In the replay |
|---|---|---|---|---|
| A13 | **Havengul Lich**, one in play and one in a graveyard. Its ability ("you may cast target creature card in a graveyard this turn") asks whether the target can be cast; for the Lich in the graveyard that asked whether *its* ability can be played, which asked about the first Lich's target again. | `ComputerUtil.targetPlayableSpellCard` does not ask abilities of a card that is not in play, and never the same card twice at once. | `StackOverflowError` in the log → none | Satya g22: 3 errors → 0 |
| A14 | A spell with no API on the stack: a creature cast face down (morph), with Strionic Resonator or another "copy target spell" in an AI's hand. `CopySpellAbilityAi` looked up the AI rule of the top spell by its API. | No API, nothing to copy. | `NullPointerException` → none | Kenrith g303: 2 errors → 0 |
| Look-ahead, `paperCard` null | A creature mutated onto a token (Ezuri g200 against the Enhanced Evolution deck): the merged card's view asked for the printed card of a token. | `CardView`: only when there is one. | – | Ezuri g200: 1 → 0 |
| Look-ahead, `Pair.getLeft()` | The copy of the game shared the turn's damage records with the game but not the cards they name, so "was dealt damage by this turn" found an entry without its card. | The copy gets its own records, mapped to its cards; the lookups are null-safe. | – | Ixhel g300: 1 → 0 |
| Look-ahead, "Couldn't map" | Two kinds of stack entry the copy left out. A spell cast another way than from its card's own text (Chaos Warp from exile with Stolen Strategy, a flashback) is an ability object made for that cast, and the copied card has none of that description. A response aimed at an ability on the stack: abilities are not copied at all. Found in the replay after the first fix: the *copy* of a spell (Vandal's Edit copied by its casualty) sits on a card in no zone, and that threw away the whole copy of the game. | The card's own spell of the same effect stands in for the first; a play aimed at something the copied stack does not carry is skipped; a stack entry whose card is not in the game is left out. | – | Elminster g201 5 → 0, Satya g8 1 → 0, Phenax g301 1 → 0. Phenax g305 0 → 4 (Vandal's Edit) → 0 after the last fix. |
| A4, the real declarations | Two causes, both in the fixed rules' attack (`ATTACK_TRACE=1` makes a repair line say which stage left the creature out). **Encore tokens** (Angel of Indemnity, Eumidian Wastewaker, Sliver Gravemother's Slivers): each "attacks that opponent this turn if able", and all were sent at the one defender chosen for the attack. **Seeker of Slaanesh**, "each opponent must attack with at least one creature": a requirement on the player, which the attack code never read; the AI declared nothing, and the repair then sent *every* creature it could. | A creature whose requirement names one player goes there. `AiAttackController.meetPlayerRequirements` adds one creature for the player's requirement: one that nothing can kill in a block, otherwise the one worth least. Asked again after the look-ahead has refined the attack. | repaired in both modes, both cards → declared without a repair; the Seeker's victims attack with one creature, not all | Real repairs in the seven games that had them: 10 → 0. Repairs in look-ahead copies: 340 → 0. |

AI thinking limits in the replayed games: 8 before, 4 after (Kenrith g307 three, Ixhel g303 one).

### Found on the way: the loop guard's pass could go nowhere (bridge)

Ayli g201, a pass game, **stalled** in the replay, and again in one of two reruns: turn 34, a trigger on the stack
(Moraug's, then The Gitrog Monster's), the bridge's note "comes back every time it resolves … Passing for you" on
screen and OK off. From the fourth repeat of a trigger the bridge presses OK for the player. It decided that from the
prompt of the player's *last* priority, which stays as it was while the opponents hold theirs: the press went
nowhere, was not made again for the same trigger, and the game stood. The guard now passes only when the game thread
is parked at the player's priority, and looks again every 100 ms until it is (see the suites: the first version of this fix could miss the pass the other way round). Five reruns of the game since: all ended. (Nothing of phase 8 caused it; the
replay took a line with four Gitrog triggers in one cleanup step.)

### The test flakes

- **A11**, log folding: fixed in the bridge by reading the code, not reproduced (see the entry at the top).
- **A12's open part**, the lost "end my turn": not reproduced in ten loaded runs; the test repeats the press as a
  person would and prints the count.

### The suites

The fourteen suites and `remaining_test.py` at once, twice, nothing else playing (`build/deck_games/phase8/suites/`):
**all fifteen with 0 failed, in both runs.** A11's check passed both times (23 lines), `monarch_vote` ended its turn
with one press both times.

That is the fifth pair. The four before it each showed something, all of it since changed:

| Pair | What failed | What it was |
|---|---|---|
| 1 | `table_test.py tutor_gate` (both runs, and alone) | A side effect of this phase: with Maze's End as the land drop, the Gate that Open the Gates had fetched stayed in hand and a freshly drawn Island was played. Fixed by the second land-drop rule (C1.3b above). |
| 1 | `resources_test.py`, "both Voltstorm Angels were paid (6 paid)" | The check asked for exactly 4. Since the fixed rules activate Aether Refinery there is energy for a third trigger; the check asks for at least 4. |
| 1–4 | `table_test.py clone_waits`, "two creatures named Biovisionary", 5 of 8 runs, never alone | The test, not the AI. With fifteen suites running the board is looked at one or two turns late, and by then one of the two Biovisionaries had died in a double block (the log printed under `VERBOSE_LOG=1` shows both in play). The check counts the one in the graveyard. On the way `LastWord` got the clone rule of C3.4 too (a clone is not cast while the card it should copy is still in hand). |
| 3 | `lifegain_test.py many_triggers` and the four boards after it, 1 of 2 runs | The loop guard as first changed in this phase: it passed only when the game thread was parked, and when it was not yet (the prompt is written before the input is queued) nothing brought another snapshot, so the pass was never made. It now looks again every 100 ms until the game is parked. Passed in the three runs since. |
| 4 | `energy_test.py`, 1 of 2 runs: "pay: nothing left to tap" on the first payment, then every later board "setup never finished" | **Not explained, not seen again** (8 other runs of the suite at once, before and after, passed). The snapshot showed a payment prompt with no land to tap; the bridge changes of this phase touch the log folding and the loop guard only. Open as A15. |

- **A15 (new, open).** `energy_test.py` with fifteen suites at once, once: a mana payment prompt with nothing selectable
  ("Pay Mana Cost: {U}", seven untapped lands, `selectable: []`), and the game stayed in that prompt, so every later
  board setup timed out. Not reproduced.

### Still open after phase 8

- A15, the energy suite's payment prompt with nothing to tap, once under load (see the suites). **Fixed in the
  bridge in phase 9** (below).

- A6 (Mind Grind for X = 0) and Kenrith's lifegain in a game (C2.4): not seen again, guards in place.
- AI thinking limits: four in these 32 games. Single decisions lost, no game shows a result changed by one.
- Ixhel won none of its eight games (one before). No item of this phase explains it; the deck's play is a matter
  for `docs/ai-skill-todo.md`.
- The judgement items of this phase are in `docs/ai-skill-todo.md`: Grafted Exoskeleton's best wearer, Skullclamp
  on creature cards that live, Mind Grind with no land in its own library.

- **Explained in phase 9, not a bug (2026-12-11): one attack for thousands of damage.** Seed 544, four random
  precons, all AI, on the build with S2a's change (`build/deck_games/s2a/pchange/precon/g544.log`; the same seed on
  the build without it, `pbase`, shows nothing like it). On turn 61 the board has Soul of Eternity at 86/86; in one
  combat it deals 3333 damage to Forgotten Ancient, Elemental tokens deal about 600 each, a Dinosaur token 1666,
  and a player goes from 60 life to -62376. The same game has 21 AI thinking limits (TimeoutException). Whether
  the sizes are legal (counters doubled each turn) or an engine fault is not known. Not looked into. **Legal**, see
  phase 9 below.

- **Fixed in phase 9 (2026-12-11): a null in `PlayAi.getPlayableCards`.** Seed 662, four random precons
  (Rose Tyler, Ghave, Inalla, Kadena), all AI, main at `2f1f61a` (`build/precon_check/now/s648/g662.stderr`): 48
  times `NullPointerException: Cannot invoke "java.util.List.remove(Object)" because "cards" is null` at
  `PlayAi.java:289`, from `checkApiLogic` while the AI looks for a spell to play; the engine log around it names The
  Tenth Doctor. The game went on and ended. `PlayAi` is upstream code no patch touches; the upstream side of the
  same seed took another course and did not meet it. The card was The Face of Boe, not The Tenth Doctor; see
  phase 9 below.

- **Fixed (2026-12-10): a seed did not reach the game after the first one, and a board had no seed of its own
  (bridge).** Seen as a flake: `defence_test.py`, C2.4 "Maze's End g401" on the fixed rules, "at 30 life nothing is
  held back for the lifegain", check "it casts from its hand as before": 16 of 16 passed before S2a, then it failed
  in about half the runs of the suite and never when the board ran alone.
  - *What the AI did when it failed:* it attacked with Kenrith, put three +1/+1 counters on him in combat (six
    mana), cast Expedition Map and used it up in the same turn (the "Looking at cards" prompt in the failing logs is
    the Map's land being revealed). Nine mana spent, a card cast from the hand, nothing new left in play, so the
    check, which looks at the battlefield, failed. Not a misplay and nothing held back for the lifegain. Replayed 45
    times in one game the board takes this line 6 times, Tracker and Bears 22 times, the Tracker alone 14 times, the
    Map kept 3 times.
  - *Why it varied:* which line it takes hangs on coin flips Forge makes by design (a counter in combat or not, a
    spell now or held: `ComputerUtilCard`, `CountersPutAi`), drawn from the game's random stream, and the board got
    whatever the games before it had left of that stream. That was not repeatable: Forge keeps a stream per thread,
    a new thread takes over the stream of the thread that starts it, and games run on pooled threads that outlive
    them. `start`'s seed was set on the thread that reads the commands, so it reached the first game of a bridge;
    a second game on the same seed (the suite starts one after a player has gone out) carried on the old threads'
    streams. Shown by the board three times, a new game on seed 7, the board five times: the five differed from a
    fresh bridge's first five. S2a did not make the stream unrepeatable; most likely it only shifted where
    this board landed on it, by moving the attack's draws to a stream of their own (not shown).
  - *Fix:* the bridge puts one stream in place before Forge starts any thread (`Main.GameDice`); every engine
    thread shares it. `start` with a seed and a board `setup` with a seed set the seed on it; a game without a seed
    draws from SecureRandom as before, so the app's games are unchanged. The three Kenrith boards (both versions)
    are set with a seed, and the check also prints and checks the cast in the log. The check itself is as it was.
  - *After:* a new game on the same seed replays a fresh bridge's sequence; the Kenrith boards alone three times and
    the whole of `defence_test.py` ten times in a row: 0 failed every time, the same line each time (Tracker and
    Bears).

## Plan of execution

### How the work is split

- **Forge chats go one at a time.** Each Forge rebuild replaces the jars every bridge test, game runner and app run
  loads, so a rebuild under another chat's games breaks them (it broke the lab's results once). One app-only chat
  may run beside a Forge chat.
- **Patch files keep owning their files.** A Forge file already in a patch (see the table below) is changed in that
  patch, which is then regenerated; a file in no patch goes in the phase's new patch. Before committing, every patch
  must apply on its own to upstream `71f1d26` and all of them together must equal `vendor/forge`'s diff.
- **Every fix comes with a fixed-board check** in a bridge test (the way `lifegain_test.py`'s `ai_win_cards` does it),
  so a later chat can't undo it unnoticed. Then the affected decks are replayed on the same seeds as a before/after.
- **All bridge suites pass before each commit** (`bridge/*_test.py`; fifteen through phase 8, sixteen with
  `skill_test.py` of `docs/ai-skill-todo.md`), run while nothing else is playing games.

| Patch | Files it owns now |
|---|---|
| `forge-ai-lookahead` | AiController, ComputerUtilCost, GameCopier, AbilityUtils, DamageDealEffect, Card, CardProperty, PhaseHandler, MagicStack |
| `forge-ai-altwin` | ComputerUtilMana, AttachAi, ChangeZoneAi, mechanized_production.txt |
| `forge-ai-manapool` | SpellAbilityAi, CountersPutAi, DrawAi, ManaAi |
| `forge-ai-lifegain` | AiCostDecision, PermanentAi, SpellAbilityPicker |
| `forge-ai-wins` | SpecialCardAi, GameLossAi, DigAi, SacrificeWorth |
| `forge-ai-defence` | AiBlockController, ComputerUtilCombat, AiCardMemory |
| `forge-ai-table` | TableRead (new), LifeLoseAi, MillAi, CloneAi, CopyPermanentAi |
| `forge-ai-resources` | Resources (new), ComputerUtilAbility, DestroyAllAi, ImmediateTriggerAi, TokenAi, DiscardAi, DamageAiBase, DamageDealAi |
| `forge-engine` | AiAttackController, ComputerUtil, ComputerUtilCard, PlayerControllerAi, FlatMonteCarloPicker, GameAction, GameActionUtil, PlayerProperty |
| `forge-ai-cards` (phase 8) | LastWord (new), PumpAllAi, CopySpellAbilityAi, GameSimulator, CardView, GameEntity, Game |
| `forge-ai-skill` (`docs/ai-skill-todo.md`) | AttackDice, RoundDanger (both new) |

### Order

Phases 1–8 are done. A12's board setup was fixed between phases 6 and 7 (`fb1991d`).

| Phase | What | Why this order | Runs beside | Status |
|---|---|---|---|---|
| 1 | **Engine bugs** A1–A6 | Errors and hangs spoil every other test: a lost look-ahead or a 40-minute game makes the misplay numbers noisy. A1 also blocks the combo/loop deck work. | Phase 2 | Done (`3f22deb`) |
| 2 | **App bugs** B1–B4, plus A7 and A8 if they can be fixed in the bridge | Small and visible; app and bridge files only. | Phase 1 | Done (`c4a9b83`) |
| 3 | **Don't throw the game away** C1 | Each one decides a game outright; most are one card's AI rule (`SpecialCardAi`, `AILogic`), so they are small and testable on a fixed board. | — | Done (`a6232dd`) |
| 4 | **Defence** C2 | Blocking is shared code that every deck goes through; it needs its own careful chat and the widest replay. | — | Done (`d0d4ff4`) |
| 5 | **Reading the table** C3 | Needs one shared "how close is each player to losing" score (life, poison, library, commander damage, alternate-win progress) used for attacks, drains and removal. The largest change; best done after 3 and 4 so the replays measure it alone. | — | Done (`2a69845`) |
| 6 | **Resource use** C4 | Many small card-by-card rules with the least effect per fix; take the ones the replays show matter. | — | Done (`f5825f5`) |
| 7 | **Full replay** | All eleven decks on their original seeds, compared with the first runs. | — | Done (2026-12-09, see "Phase 7: full replay") |
| 8 | **What the full replay left** | The misplays that came back by another path, the engine errors of the replay, the two test flakes. | — | Done (2026-12-09, see "Phase 8") |

The combo/loop deck prompt and the custom game options can run after phase 1 (A1 is the combo deck's loop), and the
game options don't touch Forge's AI, so they can run beside phases 3–6.

### Prompts

**Phase 1: engine bugs**
> Read `docs/open-bugs.md`, section A, and fix A1–A6 in Forge (`vendor/forge`). For A1, a repeated optional trigger
> pair must end: make the repeat guard count optional triggers too, or have the AI decline after a few repeats; the
> board is Bright-Palm, Soul Awakener + Enduring Scalelord + a second "whenever counters are put" card. For A2 the card
> is Guardian Archon (Silverquill Statement precon), A3 Sewer Nemesis, A4 trace why the AI's attack lacks forced
> attackers (real declarations or look-ahead ones), A5 the Taunting Sliver token turn in mill g305, A6 Mind Grind for
> X = 0. Reproduce each on a fixed board in a bridge test first. Follow the patch rules in the plan: change files in the
> patch that owns them, new files in `patches/forge-engine.patch`; check every patch applies alone to upstream. Run all
> bridge suites with nothing else playing, commit only your own files to main, don't push.

**Phase 2: app bugs**
> Read `docs/open-bugs.md`, section B, and fix B1–B4 in the app and the bridge (no Forge changes; a Forge chat may be
> rebuilding beside you, so rerun any test that times out before calling it a failure). B1: don't send a player's pool
> while their AI is trying payments. B2: Auto on a cost it can't finish should leave the cost and the pool as they
> were. B3: the bridge sends the controller of the card a player lost to. B4: a board setup sets the turn and the
> playable highlights. If A7 or A8 can be done in the bridge, do them too. Add checks to the bridge tests, commit only
> your own files to main, don't push.

**Phases 3–6: one chat per group**
> Read `docs/open-bugs.md`, group C1 [or C2, C3, C4]. For each item, reproduce it on a fixed board with the real AI in
> a bridge test, find the AI rule behind it in `vendor/forge/forge-ai`, and fix it. Follow the patch rules in the plan
> (new files in `patches/forge-ai-<group>.patch`). Then replay the decks the items came from on their original seeds
> (the notes give them) and report before/after. You are the only chat rebuilding Forge; run all bridge suites with
> nothing else playing, commit only your own files to main, don't push.

## Phase 9: the known bugs before playing a v1 (2026-12-11)

What was still open or unexplained from the game runs, before the user plays the app themself.

- **The null in `PlayAi.getPlayableCards` (seed 662): fixed** (`forge-engine.patch`). The card was **The Face of
  Boe** in the Timey-Wimey precon, "{T}: You may cast a spell with suspend from your hand" (`AB$ Play | Valid$
  Card.withSuspend`, no `ValidZone`). Forge's AI built its list of cards only from targets, `Defined` or a
  `ValidZone`, so with `Valid` alone the list stayed null and every look at the ability threw (48 times in the game,
  each a lost decision of the AI's list of plays). The effect itself plays from the hand when no zone is named
  (`PlayEffect`); the AI now takes the hand too, and an ability with none of these gets an empty list. Upstream code:
  the bug is Forge's, not a patch's. `remaining_test.py face_of_boe` (fixed rules and look-ahead): The Face of Boe and
  Ancestral Vision in hand; 2 NullPointerExceptions before the fix (the board fails on the build without it), none
  after. The seed's replay on the fixed build took another course and never brought the card out (no null either).
- **The attack for thousands of damage (seed 544): legal play, nothing changed.** Trostani's lifegain deck was at
  1666 life on turn 61. Soul of Eternity's power and toughness are its controller's life total; Ghalta and Mavren's
  attack trigger made a Dinosaur as big as the greatest attacker (1666); Trostani gains life equal to the toughness of
  each creature that enters, plus one (1666 → 3333), so the Soul hit for 3333 and the other attackers (Elemental and
  Pegasus tokens grown by the deck's counters and anthems) for 437 to 602 each. The 86/86 Soul of Eternity in the
  board line is the defending player's own copy, not the attacker (it was blocked by that player's Forgotten Ancient).
- **AI thinking limits: Forge's time limit doing its job, nothing changed.** Most of them in the S2b runs came from
  one game, seed 633 (16 on main, 38 on another build): two token decks put **151 creatures** on the table by turn 53.
  The samples Forge prints at each limit are in the combat prediction: deciding on a pump spell runs a whole block
  assignment (`ComputerUtilCard.shouldPumpCard` → `ComputerUtil.predictNextCombatsRemainingLife` →
  `AiBlockController.assignBlockersForCombat`), which on such a board takes longer than the limit. The AI drops that
  decision and goes on; the game does not wait for it. Making combat prediction fast on boards of that size would be
  a performance project of its own (`docs/ai-skill-todo.md` has no item for it yet).
- **A15, the payment prompt with no source to tap: fixed in the bridge.** Not once: the suite logs show it in six
  runs (`energy_test.py` three times, `lifegain_test.py` twice, `losses_test.py` once), always right after the first
  source was tapped: "Pay Mana Cost: {U}" with untapped Islands, `selectable: []` and `actionable: []`. A payment
  marks its sources only as Forge's highlights (actionable cards), worked out after each tap on the pooled game
  thread that made it while other threads read the game; once in a while that list came out empty and nothing made
  it be worked out again, so no land was marked until the payment ended. The tests tap only marked lands, so they
  gave up (and once left the game in the prompt, failing every board after). In the app it showed as lands no longer
  lit for that payment; a click on one still paid. The bridge now works the list out itself as it builds the
  snapshot when a payment (not in the middle of a tap) shows no source, and once more 150 ms later for the same
  prompt; it writes "[bridge] payment prompt came with no source to tap; worked out again: N" to its log when that
  helps. The cause inside Forge's threads is not pinned down, and the fix is not shown by a reproduction (none could
  be forced); the log line will say whether it fires.
- **A16 (new, a test flake): `lifegain_test.py` A9's second round, once.** In the suite run of the picker and dial
  (one at a time, nothing else running), the second pair of Enduring Scalelords needed three "No"s to end the loop
  instead of two, and one question came without "This has repeated 10 times" in it; no counters were added (10, 10
  as asked). Passed in 24 earlier runs, and twice alone right after. Not reproduced, not looked into further.

