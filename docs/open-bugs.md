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

| # | Misplay | Seen |
|---|---|---|
| C1.1 | **Lich's Mastery exiles itself** when it loses life, and the AI loses on the spot with lands and tokens to spare. | can't-lose g104, g201 |
| C1.2 | **Transcendence cast beside a "can't lose" card**; once past 20 life the trigger loops and the whole table draws. | can't-lose g105, fixed board |
| C1.3 | **Maze's End never activated when it would win**: 8 turns with nine or more Gates, mostly because it was tapped for mana. Forge's `SpecialCardAi.MazesEnd` only approves the end step before its turn and never counts Gates. | Maze's End g300, g302, g306 |
| C1.4 | **Abyssal Persecutor never sacrificed** with all three opponents at 0 or less and a sac outlet beside it. | can't-lose |
| C1.5 | **Poison lethal left on the table**: creatures that can't block stay home when their attack is lethal poison; Tyrranax Rex not sent at a player on 8; no split attack (22 attackers at one player). | poison g303, g304, g307 |
| C1.6 | **It decks itself**: Genesis Wave for 18 plus draw engines, then keeps casting creatures that force draws. | mana pool g7 |
| C1.7 | **Angel's Grace never cast** in twelve games, discarded at 1 life. | can't-lose g100 |
| C1.8 | Enchanter's Bane: took 5 three upkeeps running rather than sacrifice Sanguine Bond; the third was lethal. | lifegain g104 |
| C1.9 | Revel in Riches in hand: Treasures still spent; with it out, Treasures still sacrificed to other costs (Deadly Dispute, Ruthless Knave). | alternate wins |
| C1.10 | Angel of Destiny cast far below the 55 life it needs; Karlov below lethal size still spends its counters at six. | lifegain |
| C1.11 | Helix Pinnacle fed a counter or two at a time on other players' turns instead of banking the mana for one big turn. | mana pool |
| C1.12 | Door to Nothingness aimed only at the opponent Forge rates strongest, and not used at all if that one can't be targeted. | Maze's End (fixed board) |

### C2. It doesn't defend itself

| # | Misplay | Seen |
|---|---|---|
| C2.1 | **Hardly blocks**: 17 blocks against 79 unblocked attackers (poison), 13 of 79 (mill); no block at lethal with an untapped 3/7. | poison g302, mill g304 |
| C2.2 | Leaves no blocker before a lethal swing (Kenrith attacks); doesn't defend a planeswalker carrying its emblem. | Maze's End g304, g400; can't-lose g106 |
| C2.3 | Blocks with the card that keeps it alive when the block looks even (Platinum Angel at 3 life). | can't-lose g101 |
| C2.4 | Kenrith's lifegain: 0 of 127 activations, including at 5 life before a lethal drain. | Maze's End g401 |
| C2.5 | Heroic Intervention cast mid-combat with nothing to answer. | poison g302, g305 |
| C2.6 | The control deck doesn't defend while it waits for its win (all five Elminster losses to life). | alternate wins |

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
