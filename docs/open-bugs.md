# Open bugs and the plan to fix them (2026-12-08)

Gathered from the deck chats' notes (`decks/*-notes.md`), their final reports and the deck-game logs in
`build/deck_games/`. Already fixed and committed items are left out. Each entry names the deck chat and game where
it was seen.

Three kinds:
- **A. Engine and bridge bugs**: errors, hangs, wrong rules. These are bugs whoever is playing.
- **B. App bugs**: what the window shows.
- **C. AI misplays**: Forge's AI choosing badly. Legal plays, bad decisions.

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
- **A11 (new). Log folding depends on timing.** With ten suites running at once, `lifegain_test.py`'s 36-trigger turn
  logged 28 lines instead of 23: the repeated groups were folded line by line ("15 more times: You triggered Soul
  Warden", one per line) instead of as one block ("the same 4 lines 15 more times"), and the last trigger pair was not
  folded at all. Alone it passes. The bridge folds what arrives together, so a busy machine gets a longer log; the
  check's limit is 24.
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

Still open in C1: Karlov's counters below lethal size (C1.10), Helix Pinnacle's drip (C1.11, left on purpose), the
Persecutor without an outlet in play (C1.4), Platinum Angel cast after Transcendence (C1.2).

### C2. It doesn't defend itself

| # | Misplay | Seen | Now |
|---|---|---|---|
| C2.1 | **Hardly blocks**: 17 blocks against 79 unblocked attackers (poison), 13 of 79 (mill); no block at lethal with an untapped 3/7. | poison g302, mill g304 | **Partly fixed.** Why it declined: both of the suspected reasons. It valued its creatures over its life, because the two numbers that decide it were written for 20 life: "in danger" meant 4 life or less after this combat, and a trade was only made below about half of 20 life, so at 40 never. Both now scale with the starting life. And it judged only the combat in front of it: with more opponents still to attack before it untaps, it now adds the worst of their attacks, so it chump blocks when the two together would kill it and keeps a blocker out of a block it dies in when the next player's attacker is the bigger one. Not reproduced: the missed lethal block of mill g304 (Nemesis of Reason blocks Yidris on the fixed board, before and after) and the unblocked 11 damage of poison g302 (blocked before the fix too); what the boards in those games had that mine lack is not in the logs. |
| C2.2 | Leaves no blocker before a lethal swing (Kenrith attacks); doesn't defend a planeswalker carrying its emblem. | Maze's End g304, g400; can't-lose g106 | **Emblem fixed**: with Gideon of the Trials' emblem as all that keeps it in, attackers at Gideon are blocked first (chump blocks included) and its blockers stay home on its own turn. **The kill attacks of phase 3 fixed**: an attack that kills one opponent no longer sends everything when the other opponents' return attacks would kill it; what the kill does not need stays home. With the look-ahead the rollouts used to thin or cancel such an attack; a kill is now declared as built. **Kenrith's attack of g304 not reproduced**: at 17 life against 18 power it stays home on the fixed board, before and after. |
| C2.3 | Blocks with the card that keeps it alive when the block looks even (Platinum Angel at 3 life). | can't-lose g101 | **Fixed.** A permanent that says "you can't lose the game" only blocks where it survives; never as a trade, a chump or one of a gang. The cause: with the Angel out, the life check says "no danger", so it was a 4/4 like any other. |
| C2.4 | Kenrith's lifegain: 0 of 127 activations, including at 5 life before a lethal drain. | Maze's End g401 | **Fixed on the board, not seen in a game yet.** At a fifth of the starting life or less (8), in its own main phase, a mana-only ability that gives it three or more life is used before anything is cast; with the permanent still in hand it is cast first when the mana covers both. In the ten replays it never began a turn at 8 or less (it went out from 18 to 25 life within one round), so the rule had no occasion: 0 of 51 activations. |
| C2.5 | Heroic Intervention cast mid-combat with nothing to answer. | poison g302, g305 | **Fixed.** It was the look-ahead that added it as a "combat trick" after blocks, against the fixed rules' own verdict; that is refused now for spells that protect all of its permanents until end of turn. Still cast in answer to Wrath of God. Not cast in the eight replays (twice in the first run). |
| C2.6 | The control deck doesn't defend while it waits for its win (all five Elminster losses to life). | alternate wins | **Open; the cause is not the blocking.** In four of the five lost games it met the last attacks with no creature or one: its mana went to recasting its commander (four times in g103, each time killed by an attack on the planeswalker), to card draw and to mana rocks, and a board wipe came late (at 8 life in g104) or never (g103). What would help is C4 work: hold up a wipe by the size of the boards against it, and count commander tax against what the planeswalker gives. Replay: still 3 of 8 won, 5 lost to life. |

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
Maze's End g304's attack); Kenrith's lifegain has no game to show for it; holding creatures back from an ordinary
attack (no kill in sight) is still Forge's own judgement, with the danger line at 8 life instead of 4. One side effect
to know: the scaled numbers are also used where the AI predicts an opponent's blocks, so its attacks are planned
against opponents who trade and chump earlier than before.

### C3. It reads the table wrong (whom to attack, whom to target)

| # | Misplay | Seen |
|---|---|---|
| C3.1 | **Opponents ignore alternate-win progress**: attacks on the poison, mill and Gate decks match an even pick among living players, whatever the poison count, library size or Gate count. | poison, mill, Maze's End |
| C3.2 | Drain (Vito, Sanguine Bond) stays on one opponent rather than the one closest to dying. Court of Cunning aimed at one player although it may take any number. | lifegain, mill g302 |
| C3.3 | Swords to Plowshares on a creature whose controller is about to die, giving them the 5 life they survive on. | lifegain g100 |
| C3.4 | Clones go on whatever is biggest when Biovisionary isn't out yet. | alternate wins |
| C3.5 | Poison creatures attack planeswalkers. | poison g303, g304, g307 |
| C3.6 | Tutors: any-land tutors don't fetch the deck's win land (Maze's End); "basic or Gate" tutors take basics, 6 of 6. | Maze's End |

### C4. It spends resources badly

| # | Misplay | Seen |
|---|---|---|
| C4.1 | X and kicker: Maddening Cacophony unkicked with the mana spent on small spells; Secure the Wastes for X = 1–2; X ≤ 2 spells still cast with banked mana (3 left after the mana-pool patch). | mill g306, lifegain, mana pool |
| C4.2 | Tutors cast as soon as possible: Mystical Tutor turn 2 then Ponder the same turn; Solve the Equation on turns 3–6 for a seven-mana spell. | alternate wins |
| C4.3 | Energy: dumps all of it at once (Aether Refinery took 10), or hoards it when gains outrun sinks (died with 36); paid one of two Voltstorm Angel triggers. | energy g1 |
| C4.4 | Equipment: Skullclamp never on a token (0 of 17), re-equipped to the same creature three times a turn, used on its own Plague Stinger; Grafted Exoskeleton on a creature that already has toxic. | lifegain, poison |
| C4.5 | Optional payments skipped: Well of Lost Dreams paid on 14 of 77 triggers, Dawn of Hope about 10 of 26; Karn's Bastion and Contagion Clasp almost never activated. | lifegain, poison |
| C4.6 | Sequencing: Soul Warden cast after the turn's other creatures; Archangel of Thune and Elspeth after combat when before would have made the attack lethal. | lifegain g100, g108, g201 |
| C4.7 | Phenax attacks instead of milling (costs 7 cards each time); Jace, Memory Adept +1 instead of 0 the turn before he died. | mill g303 |
| C4.8 | Counterspells on small spells. | mill g303 |
| C4.9 | Cards never cast across 7–10 games: Rise of the Dark Realms, Syr Konrad, Psychic Corrosion, Drowned Secrets, Mind Funeral, Guild Summit, Constant Mists, Life from the Loam, Splendid Reclamation; Nephalia Drownyard unused. | mill, Maze's End |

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
- **All eight bridge suites pass before each commit**, run while nothing else is playing games.

| Patch | Files it owns now |
|---|---|
| `forge-ai-lookahead` | AiController, ComputerUtilCost, GameCopier, AbilityUtils, DamageDealEffect, Card, CardProperty, PhaseHandler, MagicStack |
| `forge-ai-altwin` | ComputerUtilMana, AttachAi, ChangeZoneAi, mechanized_production.txt |
| `forge-ai-manapool` | SpellAbilityAi, CountersPutAi, DrawAi, ManaAi |
| `forge-ai-lifegain` | AiCostDecision, PermanentAi, SpellAbilityPicker |
| `forge-ai-wins` | SpecialCardAi, GameLossAi, DigAi, SacrificeWorth |
| `forge-ai-defence` | AiBlockController, ComputerUtilCombat, AiCardMemory |
| `forge-engine` | AiAttackController, ComputerUtil, ComputerUtilCard, PlayerControllerAi, FlatMonteCarloPicker, GameAction, GameActionUtil, PlayerProperty |

### Order

| Phase | What | Why this order | Runs beside |
|---|---|---|---|
| 1 | **Engine bugs** A1–A6 | Errors and hangs spoil every other test: a lost look-ahead or a 40-minute game makes the misplay numbers noisy. A1 also blocks the combo/loop deck work. | Phase 2 |
| 2 | **App bugs** B1–B4, plus A7 and A8 if they can be fixed in the bridge | Small and visible; app and bridge files only. | Phase 1 |
| 3 | **Don't throw the game away** C1 | Each one decides a game outright; most are one card's AI rule (`SpecialCardAi`, `AILogic`), so they are small and testable on a fixed board. | — |
| 4 | **Defence** C2 | Blocking is shared code that every deck goes through; it needs its own careful chat and the widest replay. | — |
| 5 | **Reading the table** C3 | Needs one shared "how close is each player to losing" score (life, poison, library, commander damage, alternate-win progress) used for attacks, drains and removal. The largest change; best done after 3 and 4 so the replays measure it alone. | — |
| 6 | **Resource use** C4 | Many small card-by-card rules with the least effect per fix; take the ones the replays show matter. | — |
| 7 | **Full replay** | All eleven decks on their original seeds, compared with the first runs. | — |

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
