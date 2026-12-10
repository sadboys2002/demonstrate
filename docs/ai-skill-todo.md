# AI skill: strategy items to work on (2026-12-09)

What the bug work (phases 1–7 in `docs/open-bugs.md`) found that is not a bug. These are not broken card rules or
engine errors, but places where the AI plays legally and weakly, or where how strong or how focused it should be
is a design choice. They were moved here from `open-bugs.md`, which keeps the bugs. The evidence is the replays in
`build/deck_games/` (phase 7's are in `final/`) and the deck notes in `decks/*-notes.md`.

## How to measure (what the bug phases learned)

- Two runs of one seed differ within a few turns, because the look-ahead is timed. Eight games of one deck scatter by
  ±2 wins, so a change shows only as a tendency unless many more games are played. The lab's AI-only pods found the
  same thing: there the deals decide and the decisions barely register (lab notes: Forge's Default, Hard and Hardest
  profiles showed no measurable difference).
- The share of attackers blocked is a poor measure of blocking. Phase 4 looked at 15 unblocked attackers one by one: 8
  met an empty board, 4 flew over a board without flyers, 3 were small attackers at 30 life or more. Life lost per
  game and per round says more.
- Counting tools: `bridge/block_stats.py` (blocks, combat damage, life lost), `bridge/table_stats.py` (where attacks
  went against each player's distance from losing; reads the `TABLE` lines `deck_games.py` writes), and
  `bridge/resource_stats.py` (X spells, tutors, wipes, commander casts).

## Items, most games decided first

### S1. Dying to life with a thin board

62 of 96 AI games in the phase 7 replay were lost to life. The decks go from 18–25 life to out inside one round of
three attacks, with few or no creatures in play. Phase 4 made blocks count the opponents still to attack, but that only
helps when there is something to block with. No single rule causes it. Things to look at: how much of its mana the AI
puts into its board against card draw, rocks and its own plan, whether it reads that three opponents' attacks add up
before its next turn, and flyers against a board with no reach.
(From C2.1 and the phase 7 summary in `open-bugs.md`.)

### S2. Holding creatures back on an ordinary attack

When no kill is in sight, whether to attack or keep creatures home is still Forge's own judgement. The only change is
that the danger line now scales with starting life (8 life at 40 instead of 4). (From "Still open in C2".)

### S3. How hard the table gangs up on the player closest to winning

Phase 5 (`TableRead`) made the AIs attack the deck closest to winning by its own route. That works: the Gate deck
draws every attack from seven Gates on. But it costs those decks. In the phase 7 replay Kenrith (Maze's End) won 1 of
8, against 5 of 8 in the first run, and took twice the combat damage. Phenax (mill) went from 3 wins to 1, and Ixhel
(poison) from 2 to 1. Total wins over all decks were unchanged (24 of 88 then, 23 now). Questions:
- How strongly should an AI focus the leader, and should it weigh its own plan against stopping someone else's?
- **The human player is read the same way as the AIs:** three AIs will turn on a human with eight Gates. Should that
  differ by difficulty (Easy ignoring the human's progress, say)? This ties to the lab's open question on how Easy and
  Hard should differ.
- A side effect of phase 4: the AI now predicts that opponents low on life will trade and chump block earlier, so its
  attacks are planned against that.

### S4. Threats the table doesn't see

`TableRead` reads a win only when the card counts something toward it ("you win the game" at N of a thing). Alternate
wins of other shapes are not read, so the deck is judged by its board only. Examples: Approach of the Second Sun's
second cast, Mechanized Production, and Simic Ascendancy if its script counts differently. (From "Still open in C3".)

### S5. Whether to go into a risky win at all

- **Lich's Mastery cast into a table that is dealing damage** (C1.14). The fix of C1.1 holds: the Mastery is exiled
  last. But the deck is then exiled down to nothing by ordinary damage. Ayli g104 (cast on T34, lost on T42 to 17
  damage and Mogis) and g201 (cast on T49, lost on T50). Nothing judges whether casting it is worth it.
- Ayli (can't lose) won 0 of 10 AI games and Ramirez (Treasure) 1 of 8. Neither is a resource problem the phase 6 rules
  touch. Both decks need the AI to pilot a plan over several turns.

### S6. Holding mana up through other players' turns

Optional payments are mostly skipped: Well of Lost Dreams was paid on 14 of 77 triggers and Dawn of Hope on about 10
of 26, and Karn's Bastion and Contagion Clasp were almost never activated. Most of these need mana left open on
other players' turns, which the AI does not plan. A related case is Helix Pinnacle (C1.11, left as is on purpose). It
is fed a counter at a time on other players' turns instead of banking the mana for one big turn. The drip loses
nothing toward 100, but the mana could have paid for spells. (From C4.5 and C1.11.)

### S7. What something is worth

- **Karlov's counters** (C1.10). Below lethal size, Karlov still spends its counters at six to exile something.
  Whether an exile is worth six counters depends on what it exiles.
- **Jace, Memory Adept** (C4.7). It used +1 instead of 0 the turn before he died, in mill g303. The planeswalker's
  choice doesn't weigh whether he survives the next round.
- **Abyssal Persecutor** (C1.4). It is now sacrificed when an outlet is in play, but nothing makes the AI look for or
  keep an outlet.
- **Grafted Exoskeleton on a creature that already poisons** (C4.4, phase 8). Listed as a misplay, but on Tyrranax
  Rex (8/8 trample, haste, toxic 4) it makes a 10/10 with infect that puts a player out in one hit, and on the fixed
  board both the fixed rules and the look-ahead choose it. Which creature the Exoskeleton is best on is a judgement;
  what phase 8 fixed is moving it once it is on (the move sacrifices the wearer).
- **Skullclamp on a creature card that lives** (C4.4, phase 8). With no token left it goes on Ajani's Pridemate (a 3/1
  with it) or the commander. It no longer goes on a creature card it kills; whether a card worth less than two cards
  should be cashed in the same way as a token is not judged.
- **Mind Grind into a library with no land** (phase 8, seen on a board). Forge's rule for "reveal until" spells looks
  for the card type in the AI's own library even when the spell goes at the opponents; with no land left in its own
  library the AI never casts Mind Grind. Not seen in a game.

## Constants the bug fixes added (candidates for tuning)

Each was set by hand on fixed boards. None has been measured against alternatives. File names are in the patch-owner
table in `open-bugs.md`.

| Rule | Value now | Phase, patch |
|---|---|---|
| "In danger" after this combat | a fifth of starting life (8 at 40) | 4, `forge-ai-defence` |
| Trades are made below | about half of starting life | 4, `forge-ai-defence` |
| Kenrith-style lifegain used at | a fifth of starting life or less, for 3 or more life | 4, `forge-ai-defence` |
| Distance to losing (0–100) | life lost of starting life, poison of 10, library below 30, commander damage of 21; the furthest along counts | 5, `forge-ai-table` |
| Poison and mill decks' progress to a win | in full for the AI's own counters and library, half for other players' | 5, `forge-ai-table` |
| How close an attack brings a player | halved when they have a blocker for every attacker | 5, `forge-ai-table` |
| Removal that gives life (Swords) not aimed at | an opponent at 16 life or less (of 40) | 5, `forge-ai-table` |
| Board wipe due | opposing power of 6 or more that would take half its life in a round, its own creatures worth less than half of theirs | 6, `forge-ai-resources` |
| Kicker kept in hand for | a kicker costing 3 or more, at most 2 land drops away | 6, `forge-ai-resources` |
| X spell with no target not cast | for X under 3, or under half the turn's mana (unless in danger or about to discard) | 6, `forge-ai-resources` |
| Tutor waits until | the card it would fetch costs at most its lands + 2 (+1 when it goes on top of the library) | 6, `forge-ai-resources` |
| No counterspell on | a spell of mana value 2 or less not aimed at the AI, with more than two players | 6, `forge-ai-resources` |
| Maze's End kept untapped | from nine Gate names on; from fewer when a spell in hand brings the missing names and the other lands pay for it and for the activation (spell + 3) | 3 and 8, `forge-ai-wins` |
| Skullclamp-style equipment cashed in on a token | the cheapest own token it kills, while the library has 6 cards or more | 8, `forge-ai-altwin` |
| Heroic Intervention-style spell not cast for a blocker | when this combat leaves the AI below 1 life anyway | 8, `forge-ai-cards` |
| X spell aimed at players only (cards, not damage) | the same limits as an X spell with no target | 8, `forge-ai-resources` |
| "You may draw" declined | when it would leave no card for the next draw step | 8, `forge-ai-manapool` |
| "Each opponent must attack": the creature sent | one nothing can kill in a block, else the one worth least, at the player with the fewest blockers that kill it | 8, `forge-engine` |
| Angel of Destiny held until | within 15 of the life it needs | 3, `forge-ai-wins` |
| Enchanter's Bane: permanent sacrificed when | the damage would kill or leave 3 life or less | 3, `forge-ai-wins` |
| Forced draws stopped at | 12 cards or fewer in library; Genesis Wave's X stops 4 short | 3, `forge-ai-wins` |
