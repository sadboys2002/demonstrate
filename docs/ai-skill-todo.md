# AI skill: strategy items to work on (2026-12-09)

What the bug work (phases 1–7 in `docs/open-bugs.md`) found that is not a bug. These are not broken card rules or
engine errors, but places where the AI plays legally and weakly, or where how strong or how focused it should be
is a design choice. They were moved here from `open-bugs.md`, which keeps the bugs. The evidence is the replays in
`build/deck_games/` (phase 7's are in `final/`) and the deck notes in `decks/*-notes.md`.

## Ordinary games: the precon check (2026-12-10)

Every whole game before this had one of the user's eleven unusual decks at the table. This is the first measurement
of what the app's lobby gives by default: four random precons. Question: did the AI work of the bug phases and S2a
make ordinary games worse? Measured and reported only; no AI change.

**Builds.** "Before": upstream Forge `71f1d26` with no patch at all (`build/precon_check/jars-before`). The bridge
needed nothing from `forge-engine.patch` to run; the one thing it lacked was the class `AttackDice` (S2a's step 1),
replaced by an empty stand-in compiled beside the bridge, so the attack keeps upstream's dice. "Now": main at
`2f1f61a` (`jars-now`, the same bytes as the live jars). Side builds only; `vendor/forge`, `tools/m2` and the
patches were not touched.

**Games.** 96 all-AI games a side, seeds 600 to 695, the same seeds and so the same four decks on both sides, 162
different commanders. Every game ended with a winner on both sides. The noise is twice the standard error: of the
difference game by game for `gangup_stats.py` (new), between games for `death_stats.py --per-run`.

| measure, a game | before | now | difference | noise |
|---|---|---|---|---|
| deaths to life | 2.81 | 2.81 | 0.00 | 0.14 |
| turn of death | 43.2 | 42.2 | -1.0 | 3.1 |
| game length in turns | 48.1 | 48.5 | +0.4 | 2.7 |
| first player out, turn | 36.5 | 35.1 | -1.4 | 1.8 |
| turns from first to second out | 7.8 | 8.0 | +0.2 | 2.1 |
| **attacks at the player closest to losing** (of those with a choice) | 53% | 67% | +14 | 5 |
| **life of the other three when the first goes out** | 30.7 | 34.9 | +4.2 | 1.5 |
| one player attacked by two or more between its turns (share of spans) | 0.04 | 0.05 | 0.00 | 0.01 |
| by all three | 0.00 | 0.01 | | |
| first out: turns from 20 life to out | 6.2 | 5.4 | -0.7 | 1.2 |
| **rounds lived in danger** (8 life or less) | 0.60 | 0.40 | -0.20 | 0.17 |
| life lost a round in danger | 12.3 | 11.2 | -1.1 | 3.9 |
| deaths: own attack tapped the blockers | 0.39 | 0.39 | 0.00 | 0.17 |
| deaths: untapped creatures idle | 0.45 | 0.44 | -0.01 | 0.19 |
| creatures when attacked | 3.88 | 3.44 | -0.44 | 0.49 |
| unused mana a turn | 1.33 | 1.25 | -0.08 | 0.18 |
| share of mana into creatures | 0.57 | 0.59 | +0.02 | 0.02 |
| attackers sent an own turn | 1.01 | 0.94 | -0.07 | 0.12 |
| wipes cast | 1.15 | 1.26 | +0.11 | 0.23 |
| counterspells cast | 0.24 | 0.30 | +0.06 | 0.11 |
| tutors cast (to hand, not lands) | 0.06 | 0.05 | -0.01 | 0.05 |
| commander casts | 8.3 | 8.7 | +0.4 | 0.8 |
| seconds a game | 195 | 222 | +28 | 28 |

X spells (`resource_stats.py`, all four seats): 101 cast before, 56 of them for X of 2 or less (55%); 89 now, 27 for
2 or less (30%). Life lost and combat damage are not compared: games with one attack for thousands of damage (seed
621 on both sides, 688 before, 636 now) decide the mean.

**Health.**

| a side, 96 games | before | now |
|---|---|---|
| look-ahead errors | 11,772 (123 a game) | 27 |
| the AI declared an attack the rules do not allow | 292 | 3 |
| AI thinking limits (TimeoutException) | 39 in 10 games | 21 in 9 games |
| other engine errors | 4 (two StackOverflowError, one index, one null) | 48, all in game 662: a null in `PlayAi.getPlayableCards`, a file no patch touches (`docs/open-bugs.md`) |
| games stalled or not finished | 0 | 0 |

**What moved, and which rule.**

1. *The table gangs up more: 53% to 67% of attacks at the player closest to losing.* The rule is the second term of
   `TableRead.attackWeight` (phase 5, `forge-ai-table`): what an attack can bring a player to (`reachByAttack`,
   squared, a player at 65 counting like the biggest board again). With no alternate win at the table the first
   term (the threat) is 0 and this is all `TableRead` adds. Turning `forge-ai-table` off does not build (eight
   patches call `TableRead`), so a side build of "now" with only that term set to 0 played seeds 600 to 647
   (48 games, `build/precon_check/jars-noreach`): 52% at the closest, against 50% before and 66% now on those seeds;
   the others' life when the first goes out 31.9, against 32.1 and 35.5. So the term is the cause, alone.
   What it does to the games: the first player out is the weakest sooner and the others are 4 life healthier, but
   nobody dies earlier beyond the noise (first out 1.4 turns sooner, noise 1.8; with the term off 2.5 turns later
   than now on 48 seeds, noise 2.3), deaths to life and game length are level, and three attackers on one player
   between its turns stays rare (1% of spans).
2. *Rounds lived in danger: 0.60 to 0.40.* Just above the noise. Not the reach term: 0.39 with it off. The rule was
   not found; the candidates are phase 4's defence rules (the danger line at a fifth of starting life, blocks
   counting the opponents still to attack). Deaths to life and turn of death did not move with it.
3. *X spells for 2 or less: 55% to 30%.* The X threshold of phase 6 (`forge-ai-resources`) doing what it was set for.
4. *Errors.* The look-ahead works (123 errors a game to 0.3) and illegal attacks are gone.

Own-attack deaths are level with upstream at 0.39. S2a's own precon set (seeds 500 to 547) had 0.46 on the dice-only
build and 0.27 with the change; here upstream has what "now" has. The sets are different seeds and the noise at this
size is 0.17 to 0.22, so this neither confirms nor contradicts S2a; it says the bug phases plus S2a together left
this measure where upstream had it.

**Verdict per rule.**

| rule | in ordinary games |
|---|---|
| blocks counting the opponents still to attack; danger line at a fifth; trades below half (`forge-ai-defence`) | fine: deaths to life, turn of death and idle-blocker deaths level. Fewer rounds lived in danger, cause not isolated |
| TableRead: the threat term (closest to winning) | no effect: nothing to read in these decks |
| TableRead: the reach term (closest to losing by this attack) | **new item, S3a below**: 14 points more attacks at the weakest player. No earlier deaths beyond the noise |
| wipe, tutor, counterspell, kicker thresholds (`forge-ai-resources`) | fine: counts level |
| X threshold | fine: small X halved, as meant |
| "each opponent must attack", "you may draw" declined (phase 8) | fine: no measure moved |
| S2a's round-sum | fine: nothing worse than upstream; its own effect is in S2a |

Whether to change the reach term is the user's decision; it is filed as S3a with these numbers.

Suites at this state (no patch touched, so the patch check of `2f1f61a` stands): the sixteen at once, 0 failed in
fifteen; `remaining_test.py` failed one timed look-ahead check (C1.3b, "Maze's End won on the second") and passed
alone, 0 failed. Another chat's new `import_test.py` ran beside them, which the earlier runs did not have.

## How to measure (what the bug phases learned)

- Two runs of one seed differ within a few turns, because the look-ahead is timed. Eight games of one deck scatter by
  ±2 wins, so a change shows only as a tendency unless many more games are played. The lab's AI-only pods found the
  same thing: there the deals decide and the decisions barely register (lab notes: Forge's Default, Hard and Hardest
  profiles showed no measurable difference).
- The share of attackers blocked is a poor measure of blocking. Phase 4 looked at 15 unblocked attackers one by one: 8
  met an empty board, 4 flew over a board without flyers, 3 were small attackers at 30 life or more. Life lost per
  game and per round says more.
- Counting tools: `bridge/block_stats.py` (blocks, combat damage, life lost), `bridge/table_stats.py` (where attacks
  went against each player's distance from losing; reads the `TABLE` lines `deck_games.py` writes), 
  `bridge/resource_stats.py` (X spells, tutors, wipes, commander casts), `bridge/gangup_stats.py` (two sets on the
  same seeds, game by game: attacks at the weakest, how many attack one player between its turns, when players go
  out, spells by kind, errors and time), and `bridge/death_stats.py` (each death to
  life sorted by cause, with the board, mana and hand behind it; `--per-run` prints the measures per game for several
  runs of the same seeds with their spread; reads the `BOARD` lines `deck_games.py` writes). Since S2a `--per-run`
  also prints what a more careful attack costs: combat damage dealt to players (a game and an own turn), attackers
  sent and attacks made an own turn, players put out on the player's own turn, and the game's length in turns.
- An attack on a fixed board is repeatable since S2a: the attack's dice come from the seed, the turn and the player
  (`AttackDice`), and the board `setup` command takes a `seed`. A board for an attack can fail before a change.
- Measured in S1 (three runs of 24 games, same seeds): deaths to life per game and the share of mana spent on
  creatures are steady between runs; life lost per round once in danger and wins are not. A change needs about 48
  games a side to show a fifth on deaths to life.

## Items, most games decided first

### S1. Dying to life with a thin board

62 of 96 AI games in the phase 7 replay were lost to life. The decks go from 18–25 life to out inside one round of
three attacks, with few or no creatures in play. Phase 4 made blocks count the opponents still to attack, but that only
helps when there is something to block with. (From C2.1 and the phase 7 summary in `open-bugs.md`.)

**State (2026-12-09): the deaths are sorted and a baseline is measured; no change to the AI was kept.** The two large
causes a decision could change are both S2 questions (how many creatures stay home) and wait for a design choice;
see "What is left".

#### The deaths, sorted (step 1)

Counted with `bridge/death_stats.py`. It takes every death to life in finished all-AI games and prints the board at
the killing attack, life and danger at the start of the last round, who attacked, the mana of the last three own
turns by kind, and the hand at the end of the last own turn. Exact boards and hands need the `BOARD` lines
`deck_games.py` now writes; for older logs the board is rebuilt from the log and is approximate.

Each death gets the first cause that fits, in this order: not combat; untapped creatures that did not block could
have absorbed enough; creatures tapped by its own attack could have; no creature; flyers it could not block; one or
two creatures; three or more and still overrun.

| Cause | Old logs, test seat (final + phase8, rebuilt boards) | Old logs, all seats | Baseline, all seats (72 games, exact boards) | Baseline, test seat |
|---|---|---|---|---|
| Deaths to life | 78 | 311 | 170 | 58 |
| Its own attack had tapped the blockers that would have saved it | 9 | 41 | 31 (18%) | 9 |
| One or two creatures, overrun | 18 | 63 | 30 | 12 |
| Three or more creatures, overrun | 6 | 39 | 30 | 7 |
| No creature | 13 | 38 | 23 | 11 |
| Untapped creatures did not block and could have saved it (upper bound) | 24 | 71 | 22 (12%) | 7 |
| Not combat | 5 | 37 | 19 | 6 |
| Flyers, nothing with flying or reach | 3 | 22 | 15 | 6 |

The "did not block" row is an upper bound: the tool reads flying, reach, trample and menace from the card, but not
evasion a spell or another permanent grants. The rebuilt boards of the old logs overstate it (24 against 7); the
baseline columns are the ones to trust.

What the baseline's 170 deaths show:

- **Board.** The dying player had 3.1 creatures (2.3 untapped) with power 12.9, against 6.3 attackers with power
  34.5. The test seat had 1.9 creatures (1.4 untapped) against 5.6 attackers with power 24.9.
- **Much of the thin board is the decks.** The eleven test decks hold 7 to 32 creatures (Elminster 8, Atraxa 7,
  Ayli and Kenrith 17, Ramirez 18, Phenax 21, Kruphix 24, Ezuri 32); the 32 precons they play against average 29.9
  (15 to 45). The test seat put 36% of its last three turns' mana into creatures, the table as a whole 46%.
- **Three attacks adding up is the small part.** One opponent attacked in the last round in 117 deaths, two in 34,
  three in 7 (none in 12). The player was already in danger by the phase 4 rule (8 life or less) at the start of the
  round in 47 (27%); median life then was 13. Of the 123 not in danger, one opponent's board alone was enough to kill
  in 97, only all the boards together in 18, and in 8 the damage was not on the board yet. One player's turn did all
  of it in 98.
- **Flyers.** Flyers dealt damage in 65 deaths and were needed for the kill in 37; in 30 the dying player had nothing
  with flying or reach.
- **Mana, last three own turns.** 26.8 used and 8.1 left unused (23%). Of all of it: creatures 46%, other permanents
  and spells 14%, abilities 7%, answers 2%.
- **Hand at the end of the last own turn.** 3.5 cards. A creature was held in 95 deaths, a removal spell or
  counterspell in 42, a board wipe in 19. Payable with the mana left unused: a creature 16, an answer 20, a wipe 2.
  Payable instead of what it did cast: creature 32, answer 22, wipe 14. One or the other in 89 of 169, but most of
  those are overruns where one more card would not have changed the round. The ten wipes held and payable in two runs:
  Aetherize three times (needs the mana open on another player's turn, S6), Toxic Deluge twice at 1–2 life, Let the
  Galaxy Burn three times, Damnation, Eyeblight Massacre.
- **Deaths no play could prevent**: the 19 not from combat are mostly drain and combo; the 60 overruns (one or two, or
  three and more creatures) and most of the 23 with no creature were decided turns earlier, by the deck and the draws.

Own-attack deaths, looked at one by one (run 1, 11 that could be followed): in 4 no single opponent could kill past
the blockers kept home, but the three together could (The Mimeoplasm, Terra, Ramirez in g100, Anowon in g101); in 2 a
single opponent's kill was on the board and the AI attacked anyway (Clavileño on a kill attempt at 1 life, Eshki); in
the rest the board changed after the attack.

#### Baseline and noise (step 2)

Six decks, four seeds each (Ramirez 100–103, Ayli "can't lose" 100–103, Kruphix 1–4, Phenax 300–303, Kenrith
300–303, Ezuri 100–103), 24 games a run, three runs of the same seeds on main at `831d9e2`
(`build/deck_games/s1/run.sh`, results in `base1`–`base3`; about 40 minutes a run at three games at once). Print with
`python3 bridge/death_stats.py --per-run build/deck_games/s1/base1 base2 base3`.

Per game, all four players counted. "Needed" is the difference between two sets of games that is twice the standard
error, from the spread between games.

| Measure | Run 1 / 2 / 3 | SD between runs | SD between games | Needed at 24 / 48 / 96 games |
|---|---|---|---|---|
| Deaths to life | 2.38 / 2.29 / 2.42 | 0.06 | 1.08 | 0.62 / 0.44 / 0.31 |
| Turn of death | 42.7 / 44.4 / 43.1 | 0.88 | 8.74 | 5.0 / 3.6 / 2.5 |
| Life lost | 39.3 / 39.0 / 41.8 | 1.50 | 15.3 | 8.8 / 6.3 / 4.4 |
| Creatures in play when attacked | 3.50 / 2.90 / 2.96 | 0.33 | 2.04 | 1.18 / 0.83 / 0.59 |
| Untapped creatures when attacked | 2.49 / 1.96 / 1.91 | | | |
| Share of mana spent on creatures | 0.58 / 0.58 / 0.57 | 0.01 | 0.08 | 0.05 / 0.03 / 0.02 |
| Unused mana a turn | 1.37 / 1.27 / 1.25 | | | |
| Deaths after its own attack tapped the blockers | 0.54 / 0.25 / 0.50 | | 0.62 | 0.25 at 48 |
| Deaths with idle untapped blockers | 0.21 / 0.38 / 0.33 | | | |
| Deaths holding a payable answer | 0.75 / 0.71 / 0.79 | | | |
| Deaths holding a payable creature | 0.54 / 0.62 / 0.75 | | | |
| Life lost a round once in danger | 10.3 / 14.9 / 25.6 | | | too noisy to use |

Test seat alone: creatures when attacked 1.35 / 1.80 / 1.99, share of mana on creatures 0.44 / 0.47 / 0.42, wins 2 /
5 / 3 of 24.

How many games a change needs: the steadiest measures are the share of mana spent on creatures (a change of 0.03
shows in 48 games) and deaths to life per game (0.44 in 48, about a fifth). Creatures when attacked needs a change of
0.8 at 48 games. A change aimed at one cause has to be read on that cause's own count: own-attack deaths are 0.43 a
game, so halving them shows only at about 48 games against 48 (two runs each side, 80 minutes a side). Wins (2 to 5
of 24 on the same seeds) decide nothing below several hundred games.

#### Changes (step 3)

None kept.

Tried and taken out again before any build went into a commit: a "round sum" for the attack, so that
`ComputerUtil.predictNextCombatsRemainingLife` (which tells the attack how many creatures are not needed as blockers,
and judges each opponent alone) also adds up the attacks of the opponents likely to come before the AI untaps. No
board could be made that fails before it: with three Hill Giants at 24 life against two players with two Craw Wurms
each the unchanged AI already keeps all three home, and so it does on the real Ramirez g100 board. The attacks that
cost the games come from further up in `AiAttackController`:

- The aggression level is worked out against the one opponent it chose to attack, and part of it is dice
  (`chanceToAttackToTrade` and the like), so the same board attacks in one run and not in the next.
- Forge sets each AI's profile from its deck: "non-aggro" only for a deck named "Control" or with an average mana
  value above 3, and the average is cut to a whole number, so it takes 4.0. All eleven test decks (2.59–3.64) and 26
  of the 32 precons are played as aggro, which keeps blockers home only against a single lethal attack and skips the
  check on the life trade.

Without a board that fails first the change was not kept, and it would have covered 4 of 11 own-attack deaths at best.
No new constants.

#### What is left

Design choices (S2 territory, not taken here). The user's decision (2026-12-09): all three are to be addressed in
the AI skill training; they are filed as S2a, S2b and S6a below.

1. **Keeping creatures home when the opponents' boards can kill.** 31 of 170 deaths (18%, 0.43 a game) came after the
   AI's own attack tapped the blockers that would have saved it. Fixing it means more creatures stay home, which
   weakens the AI's attack; to be testable on a fixed board the dice in the aggression level would have to go or be
   seeded.
2. **The aggro profile for nearly every deck.** Reading the average mana value without cutting it would make every deck
   averaging above 3.0 non-aggro (the test decks run from 2.59 to 3.64); that is a general turn to defence for the
   whole table.
3. **Mana held for instants on other players' turns** (Aetherize held three times with the mana to cast it): S6.

Not a decision of the dying AI: the creature count of the test decks (deck building; see `decks/*-notes.md`), and
overruns with a full board.

Smaller, open: the 22 deaths with untapped creatures that did not block need the granted evasion read before they
can be called block errors (phase 4's ground); flyers with no reach in play (15 deaths) are also the deck's doing
unless the AI held a flyer or reach creature it could pay for, which the tool can count but has not yet split out.

### S2. Holding creatures back on an ordinary attack

When no kill is in sight, whether to attack or keep creatures home is still Forge's own judgement. The only change is
that the danger line now scales with starting life (8 life at 40 instead of 4). (From "Still open in C2".)

To address in training (from S1, decided 2026-12-09):

- **S2a. Keep creatures home when the opponents' boards can kill.** 31 of 170 deaths to life (18%, 0.43 a game) came
  after the AI's own attack tapped the blockers that would have saved it. Worked on: see "S2a" below.
- **S2b. The aggro profile.** `PlayerControllerAi.setupAutoProfile` calls a deck non-aggro only when it is named
  "Control" or its average mana value, cut to a whole number, is above 3, so only from 4.0. All eleven test decks
  (2.59–3.64) and 26 of the 32 precons play as aggro: blockers stay home only against a single lethal attack and the
  life trade is not checked. To try: compare the uncut average, or set the profile from the deck's creature count and
  plan instead of its mana values. It turns the whole table to defence, so measure both sides: deaths to life and
  turn of death (S1's baseline) and game length.
  Tried, not kept (2026-12-11): see "S2b" below.

#### S2a. Creatures kept home when the opponents' boards can kill

**State (2026-12-10): the attack's dice are repeatable, `bridge/skill_test.py` has the boards, and the round-sum change is in. It passed on the two sets pooled, 96 games a side (own-attack deaths 0.42 to 0.24 a game, a difference of 0.18 against noise of 0.16), not on either set of 48 alone. Deaths to life and turn of death did not get worse in either set.**

##### The dice (step 1)

S1 could not make a board fail first, and put that down to dice in the aggression level. Reading where the attack
draws from the game's random stream gave a different picture. All games here play Forge's `Default` profile:

- The three rolls in the aggression level (`AiAttackController`, "attack into a trade") never come up: the profile's
  `CHANCE_TO_ATTACK_INTO_TRADE` is 0, and the roll for an opponent with open mana is only reached after it.
- The "in danger" line (`ComputerUtilCombat.lifeInDanger`) draws, but between a lowest and a highest value that are
  both 4, so the draw changes nothing.
- What does roll: **whom to attack** when several opponents are within 10 + the turn number of the top score
  (`choosePreferredDefenderPlayer`, and the second pick when nothing can attack the first); **whether a predicted
  blocker trades** (30–70%, `AiBlockController.wouldLikeToRandomlyTrade`), which feeds the counter-attacks the attack
  is judged against; and **the seeds of the look-ahead's rollouts**.

All of these came from the game's one stream (`MyRandom`). How many draws came before depends on timing (the look-ahead
is timed), so the game seed did not fix them: a board attacked one player in one run and another in the next.

Chosen: **the attack's dice come from their own stream** (`AttackDice.java`, new, in `forge-ai-skill.patch`). While
the AI declares its attack in the real game, the thread's stream is replaced by one seeded from the game's seed, the
turn, the combat of that turn and the player, and put back afterwards (`AiController.declareAttackers`). Games keep
their variety, because another seed, turn or player rolls differently; one board on one seed always rolls the same.

- Why not a switch that only the tests set: the tests would then run a path the games don't. This way a position from
  a game's log rolls in a test as it did in the game.
- Why the whole stream and not a `Random` handed to each draw: the draws are in five files of three patches and in the
  block prediction the attack calls. One swap covers them all, and any not found.
- Look-ahead copies of the game are left alone; a rollout already runs on a stream seeded for it.
- The bridge passes the seed: the `start` command's `seed`, and a new `seed` on the board `setup` command. A game
  without a seed (the app) gets one per process and game, so it varies as before.
- After the declaration one draw is taken from the game's stream if the attack drew at all, so undo still sees that
  chance was involved.

What it does not fix: with the look-ahead the rollouts' seeds are now the same, but how many rollouts fit into the time
is not. The look-ahead boards below gave the same attack in every run so far (three to five each); a board where the
rollouts are close could still differ. Main-phase choices (what is cast before the attack) still draw from the game's
stream.

The suites: all fifteen pass on the dice alone (two runs of all at once), with one check failing in one of the runs:
`defence_test.py kenrith_life_think`, "at 30 life nothing is held back for the lifegain" (the look-ahead spent the
mana on Kenrith's ability instead of the hand). It passed in the other run and alone 3 of 3. It is a main-phase choice
of the timed look-ahead, not an attack, and it failed with sixteen suites at once; noted here, not changed.

##### The boards (step 2)

`bridge/skill_test.py`: opponent 1 gets the board at the end of my turn and plays its turn, then the other two play
theirs; I pass. Every board is set with seed 1. "Before" is the attack rules as they were at `831d9e2` with the dice
of step 1 (`build/deck_games/s2a/skill_before.txt`).

| Board | From | Before |
|---|---|---|
| `same_dice`: two opponents equally worth attacking, the same seed three times, then seeds 2–9 | | the same attack three times; both defenders appear over the eight seeds |
| `single`, `single_think`: at 8 life with four creatures, the next player has 27 power in ten attackers: lethal past three blockers, not past four | Ramirez g102, Eshki (base1) | Scourge of the Throne attacks in both combats of its turn and is tapped; -2 life, out (both modes) |
| `together`, `together_think`: at 10 life with three Hill Giants, two opponents with two Hill Giants each (6 and 6), a third with nothing untapped | the shape of Ramirez g100 and Anowon g101 | all three attack; -2 life, out (both modes) |
| `together_narrow`: the same with five Giants; one at home is enough | | all five attack; out |
| `together_anowon_think`: at 8 life with seven creatures; 16 power in five attackers, then 14 in five | Ramirez g101, Anowon (base1) | three evasive creatures attack, the four at home stop too little; -1 life, out |
| control `wins`, `wins_think`: six Hill Giants, every opponent at 3 life | | two Giants at each; the game is won |
| control `kill`: the attack takes out the player whose Wurms would kill it together with another's Giants | | all three attack, that player is out, it lives |
| control `not_needed`: two Walls of Stone at home are enough against 6 and 6 | | all three Giants attack; no life lost |
| control `cant_kill`: three Giants at 30 life against 6 and 6 | | all three attack |
| control `dead_anyway`: at 4 life against 12, 12 and 9: nothing kept home saves it | | it attacks as the single-opponent rule lets it (one Giant) |

Two things the boards showed that S1's list did not have:

- **The single opponent's kill went past the blocker check by a side door.** Eshki's Scourge of the Throne is sent by
  the rule for creatures whose first attack adds a combat phase (`ExtraCombatPlan`), which asks whether a blocker
  kills it and not whether the AI needs it at home.
- **"Together" also counts the player whose turn comes last.** With my own three Giants merely tapped, the board was
  lost whatever stayed home (6, 6 and my 9); the boards give me Walls instead.

##### The change (step 3)

`RoundDanger.java` (new, `forge-ai-skill.patch`) adds up what the opponents' attacks can do before the AI untaps: S1's
round-sum. It is an estimate on purpose, not a block prediction:

- Every opponent who has a turn before the AI's next one attacks the AI with every creature that can attack, in turn
  order.
- The AI blocks the strongest attackers first, with a creature that lives through the block where it has one and its
  cheapest creature where it has none. A blocker that dies is gone for the opponents after it. What is not blocked,
  and what tramples over, is added up.
- The AI lives through the round when the sum leaves it at 1 life or more.

Where it is asked, all in `AiAttackController` (`forge-engine.patch`) unless said:

1. **The creatures kept home** (`notNeededAsBlockers`). Forge releases possible blockers for the attack one by one,
   strongest first, and stops at the first whose absence lets a single opponent kill. A creature is now also kept
   when the round kills without it; the ones after it are still tried, so a smaller creature can go where a bigger
   one has to stay. **The round only counts when keeping everything at home does save the AI.** When it dies over the
   round whatever stays, the attack is decided as before (control `dead_anyway`).
2. **An attack that kills a player** (`heldBackFromAssault`, phase 4). What the kill does not need stayed home when
   one other opponent could kill past it; now also when the others together can. The kill itself always goes
   (controls `wins`, `kill`), and the players the attack takes out are not counted.
3. **Creatures whose first attack adds a combat phase** (`ExtraCombatPlan`, Scourge of the Throne, Aurelia). They
   were sent whenever no blocker kills them; not any more when they are among the creatures kept home.
4. **The look-ahead** (`AiController.declareAttackers`, `forge-ai-lookahead.patch`). The rollouts may add attackers
   to the fixed rules' attack, and they end before the other players' turns do. A creature the fixed rules kept
   home as a blocker is taken out of the rollouts' attack again. With `ATTACK_TRACE` set the engine log says so
   ("S2A look-ahead attacker kept at home as a blocker").

Not changed: **the aggression level.** It is worked out against the one opponent chosen for the attack, as S1 said,
but it only chooses among the creatures the blocker check has already released, and its dice never roll on this
profile (see "The dice"). Putting the round into the level would make every attack at a table of four more careful,
which is S2b's question; here only the creatures the AI dies without are held.

The boards, before and after (`build/deck_games/s2a/skill_before.txt`, `skill_after.txt`):

| Board | Before | After |
|---|---|---|
| `single`, `single_think` (Eshki) | Scourge of the Throne attacks twice; -2 life, out | nothing attacks; the counter-attack leaves it at 1 life, in |
| `together`, `together_think` (three Giants, 6 and 6) | all three attack; -2, out | two attack, one stays; 1 life, in |
| `together_narrow` (five Giants) | all five attack; -2, out | four attack, one stays; in |
| `together_anowon_think` (Anowon) | three attack; -1, out | Marang River Prowler (can't block) attacks alone; 8 life, in |
| controls `wins`, `wins_think`, `kill`, `not_needed`, `cant_kill`, `dead_anyway` | pass | the same attacks, pass |

Before: 11 checks failed on six boards. After: none. All sixteen suites at once: 0 failed.

##### The measurement (step 4)

Two sets, both on frozen builds so the sides differ only in the change: "before" has the dice of step 1 alone,
"after" has the change as well. Per game, all four seats; the noise is the spread between games at that many games
a side (`death_stats.py --per-run`, column "needs").

**The user's decks** (S1's 24 games, twice a side, 48 a side; `build/deck_games/s2a/base1`, `base2`, `change1`, `change2`):

| measure | before | after | difference | noise at 48 |
|---|---|---|---|---|
| deaths: own attack tapped the blockers | 0.38 (0.42, 0.33) | 0.21 (0.17, 0.25) | -0.17 | 0.23 |
| deaths to life | 2.52 | 2.27 | -0.25 | 0.44 |
| turn of death | 43.9 | 43.3 | -0.6 | 3.9 |
| combat damage dealt to players | 35.6 | 34.6 | -1.0 | 8.0 |
| attackers sent an own turn | 0.91 | 0.84 | -0.07 | 0.19 |
| players put out on its own turn | 0.74 | 0.71 | -0.03 | 0.04 |
| game length in turns | 47.1 | 47.0 | -0.1 | 4.4 |

The deck in seat 1 alone dies after its own attack 0.04 times a game on both sides: the effect is at the precons
around it. Its wins: 0.17 before, 0.23 after (noise 0.16).

**Precons only** (four random precons, seeds 500 to 547, 48 a side, 116 different precons; `pbase`, `pchange`),
asked for by the coordinating chat because no game without one of the user's decks had been measured:

| measure | before | after | difference | noise at 48 |
|---|---|---|---|---|
| deaths: own attack tapped the blockers | 0.46 | 0.27 | -0.19 | 0.22 |
| deaths to life | 2.75 | 2.77 | +0.02 | 0.26 |
| turn of death | 38.1 | 39.8 | +1.7 | 3.8 |
| combat damage dealt to players (without g544) | 40.5 | 38.2 | -2.3 | 10.4 |
| attackers sent an own turn | 1.12 | 1.06 | -0.06 | 0.20 |
| players put out on its own turn | 0.73 | 0.72 | -0.01 | 0.04 |
| game length in turns | 43.0 | 44.1 | +1.1 | 4.1 |

Game 544 is left out of the damage row on both sides: with the change one attack in it dealt 3333 and 1666 damage,
which moves the mean of 48 games from 38 to 364.

**Both sets together** (96 a side): own-attack deaths 40 before, 23 after, 0.42 against 0.24 a game; the difference
of 0.18 is just above the noise at 96 (0.16). In neither set alone is it above the noise at 48.

Health: every game ended on both sides. The look-ahead's attacker was kept home 52 times in the 48 games with the
user's decks and 39 times in the 48 precon games, never before. AI thinking limits (TimeoutException): user's decks
4 before, 6 after; precons 9 in 6 games before, 28 in 5 games after, 21 of them in game 544. Seconds a precon game:
median 172 before, 166 after.

##### What is left

- **The cost to the attack, to watch in S2b.** Players put out on the AI's own turn were 0.03 lower with the user's
  decks (0.74 to 0.71, noise 0.04) and 0.01 lower in precon games; damage dealt and attackers sent were a little
  lower too, all inside the noise. S2b's runs include this change: read these measures there.
- **Whom the round's attackers aim at.** The sum sends every opponent's whole board at the AI. A narrower sum
  (only opponents for whom the AI is the likely target, S3's TableRead) would keep fewer creatures home. Not tried:
  no cost showed above the noise.
- **The aggression level** is unchanged (see "The change"). With the aggro profile on nearly every deck it is S2b. S2b
  left the profile as it was.
- **The look-ahead** can still choose an attack that the round-sum then trims; the trimmed attack is not searched
  again. 91 trims in 96 games.
- **Precon game 544** with the change: one attack for 3333 and 1666 damage, and 21 of the set's 28 AI thinking
  limits. Filed in `docs/open-bugs.md` as unexplained, not looked into.
- **Dice outside the attack** were not repeatable either. Since the fix of 2026-12-10 (`docs/open-bugs.md`, the
  Kenrith board) a board's `seed` sets all the dice of its turns, and a second game on the same seed plays like the
  first; the look-ahead's choices still depend on its time limit.

#### S2b. The aggro profile

**State (2026-12-11): tried, not kept.** Two rules were tried in place of upstream's: the uncut average mana value
above 3.0, and fewer than a quarter of the deck creatures. Neither cut deaths beyond the noise in precon games (the
creature share, 96 games a side: deaths to life 2.85 to 2.79 a game, noise 0.14; own-attack deaths 0.38 to 0.33,
noise 0.16), and games got about 2 turns longer. A narrower fix for every deck, S2a's round held above the danger
line, fixed the board but was not kept either (see "The danger line in the round"). The bridge can now set a board's
profile from a named deck, and `skill_test.py` has the boards, one of them recording the gap that is left.

##### What the profile changes (step 1)

`pilotsNonAggroDeck` is set once a game from the deck (`PlayerControllerAi.setupAutoProfile`, `forge-engine.patch`)
and read in one place: `AiAttackController.notNeededAsBlockers`, where the attack lets its possible blockers go one by
one, strongest first. The aggression level does not read it (it reads the profile's `PLAY_AGGRO`, false on
`Default`), nor do the all-out assault and the look-ahead, except through the creatures this step keeps home.

| | aggro | non-aggro |
|---|---|---|
| a creature stays home when letting it go means one opponent's next attack (with the AI's predicted blocks) would | kill: below 1 life, an unblocked "must be blocked" attacker, lethal poison, a commander's 21 | put it in danger: below a fifth of starting life (8 at 40), or below its life now when that is lower; poison above 7; the same must-be-blocked and commander cases |
| after that creature | no smaller one is tried (upstream's `break`) | the same |
| the life trade | not checked | a creature also stays home when the worst single counter-attack takes more life with it gone than it deals as an attacker (+1 at aggression 5 or more, up to +3 when the library is nearly empty); smaller ones are still tried |
| S2a's round-sum | kept home when the whole round kills without it, smaller ones tried | the same |

`PLAY_AGGRO=true` (only the `Reckless` profile) puts a non-aggro deck on the "kill" line but keeps the trade check.

The rule as it was: "Control" in the deck's name, or `Deck.getAverageCMC() > 3`. That method divides two whole
numbers, so the average is cut: 3.99 is 3, and only decks averaging 4.0 or more counted.

##### Which decks each rule calls non-aggro

Counted with Forge's own card data (a scratch tool on the bridge's classpath: every nonland card's mana value, the
creature cards, `Classifier`'s tags). The seats are those of the precon check's 96 games (seeds 600 to 695).

| rule | precons (of 184) | test decks (of 11) | seats in the precon games (of 384) |
|---|---|---|---|
| (a) today: average cut to a whole number, above 3 | 37 | 0 | 72 |
| (b) the uncut average above 3.0 | 177 | 6: Atraxa 3.64, Kenrith 3.52, Ayli 3.11, Elminster 3.09, Kruphix 3.03, Satya 3.03 | 365 (293 change) |
| (c) fewer than a quarter of the cards creatures (under 25 of 100) | 36, 8 of them also under (a) | 7: Atraxa 7, Elminster 8, Kenrith 17, Ayli 17, Ramirez 18, Phenax 21, Kruphix 24 | 70 (116 change, both ways) |

What the numbers say:

- **Commander decks have high curves.** The precons' average mana value has quartiles 3.41, 3.69 and 3.87 (lowest
  2.40, highest 4.61); cut to a whole number, 142 of 184 are 3 and 36 are 4. A line at 3.0 was set for 60-card decks;
  uncut, it calls 96% of precons non-aggro.
- **The curve says nothing about the plan.** Average mana value and creature count correlate at 0.06 over the
  precons. Today's 37 include Veloci-Ramp-Tor (41 creatures), Plunder the Graves (38), Dance of the Elements (36),
  Symbiotic Swarm and Temur Roar (35): creature decks with a high curve.
- **The tags mark cards, not plans.** 17 precons have an `alt-win` card, almost always one (an Approach of the Second
  Sun, a Revel in Riches), and 13 of those have 25 creatures or more; `poison` is on 4, and Ixhel's toxic creatures
  win by attacking anyway. `Classifier` has no mill tag: one deck has 8 or more cards that mill an opponent (Phenax,
  20), no precon does. Every test deck whose plan is not combat damage (Kenrith's Gates, Elminster's Approach,
  Ramirez's Treasure, Ayli, Phenax, Atraxa's planeswalkers) is already under 25 creatures, so the tags would add only
  creature decks with one stray card. Rule (c) is the creature count alone.
- (c) misreads voltron decks: Arm for Battle (12 creatures) and Aura of Courage (16) attack with one equipped or
  enchanted creature. They keep blockers home more; the big attacker still goes when it deals more than it lets
  through.

The two candidates, both tried:

1. **(b), the uncut average.** The rule as written meant, with the cut taken out. In Commander it turns nearly the whole
   table to defence (95% of seats): the question this item asked.
2. **(c), the creature share.** Reads the plan. About as many seats are non-aggro as today (70 against 72), but 116
   change: the creature decks with high curves go back to aggro, the decks with few creatures become non-aggro. Of
   the test decks the seven that do not win by attacking become non-aggro; Ezuri (32), Ixhel (28), Karlov (28) and
   Satya (27) stay aggro. The quarter would have been a new hand-set number (not in the constants table, since the
   change was not kept): the lower fifth of the precons (the share non-aggro today) and, among the test decks, the
   line between the two kinds.

##### The boards (step 2)

`bridge/skill_test.py` can now give a board's AI the profile of a named deck: `setup` takes `"decks": {"p1": ...}`
(a precon name or a `.dck` path), every other AI's profile is read again from the deck it started with, and
`setupDone` reports the non-aggro seats (`bridge/src/demonstrate/bridge/Main.java`). Kenrith's Maze's End deck (17
creatures, wins by its Gates) stands for a deck that does not win by combat, Ezuri's (32 creatures) for one that does.

| board | what it holds | main | (b) | (c) |
|---|---|---|---|---|
| `danger`, `danger_think` | Kenrith's deck at 12 life with three Hill Giants; the next opponent has three Hill Giants, tapped (they do not block, they attack next), the last nothing | aggro: all three attack, ends at 3 | keeps two home, ends at 9 | keeps two home, ends at 9 |
| `creature_deck` | Ezuri's deck on the same board: a creature deck attacks | all three | all three | all three |
| `safe`, `safe_think` | Kenrith's deck at 30 life against two Grizzly Bears | all three | all three | all three |
| `kenrith_wins` | Kenrith's deck with six Giants, every opponent at 3 | all out | all out | all out |
| S2a's boards | their AI starts on Adaptive Enchantment (3.90, 25 creatures) | pass | `together_narrow` sends 3 of 5 (needs 4), `dead_anyway` sends 0 (non-aggro's danger check keeps everything home even when nothing saves it) | pass |

On main, `danger` and `danger_think` failed for the reason named (all three sent, 3 life left). Since the change was
not kept (below), they now record that behaviour as a known gap: the deck plays as aggro, all three Giants attack,
it ends below 8 life. If they fail one day, the attack on that board has changed.

##### Measured (step 3)

Frozen builds in `build/deck_games/s2b` (`jars-base`: main with the bridge's `decks`; `jars-uncut`: (b);
`jars-plan`: (c)), the precon check's seeds, four random precons a game, all AI, three games at a time, nothing else
running. Main's two halves are a fresh baseline: S2a's change is in it.

**Screen, seeds 600 to 647, 48 games a side** (noise: twice the standard error for 48 games a side, from main against (b); against (c) it is within 0.02, game length 4.6):

| a game, every player | main | (b) uncut | (c) creatures | noise |
|---|---|---|---|---|
| deaths to life | 2.79 | 2.77 | 2.81 | 0.24 |
| own attack tapped the blockers | 0.35 | 0.33 | 0.29 | 0.25 |
| untapped creatures idle | 0.38 | 0.35 | 0.35 | 0.27 |
| attackers sent an own turn | 1.05 | 0.96 | 1.03 | 0.15 |
| players put out on its own turn | 0.74 | 0.74 | 0.73 | 0.02 |
| rounds lived in danger | 0.34 | 0.44 | 0.49 | 0.19 |
| game length in turns | 44.9 | 47.2 | 46.7 | 4.3 |
| look-ahead errors (games) | 0 | 7 (2) | 5 (1) | |

Neither moved beyond the noise. (c) went on: its attack held at main's, its own-attack deaths fell the most, and
it passed every board; (b) took the attack down a little and broke two S2a boards.

**Main against (c), seeds 600 to 695, 96 games a side.** The first measures from `death_stats.py --per-run`
(noise for 96 games); those marked "by game" from `gangup_stats.py`, the difference game by game on the same seed
and four decks, with its noise:

| a game, every player | main | (c) | noise |
|---|---|---|---|
| deaths to life | 2.85 | 2.79 | 0.14 |
| own attack tapped the blockers | 0.38 | 0.33 | 0.16 |
| untapped creatures idle | 0.38 | 0.39 | 0.16 |
| turn of death | 40.7 | 42.8 | 3.2 |
| rounds lived in danger | 0.40 | 0.48 | 0.16 |
| attackers sent an own turn | 1.03 | 0.97 | 0.12 |
| own turns with an attack | 0.37 | 0.36 | 0.03 |
| players put out on its own turn | 0.73 | 0.72 | 0.02 |
| game length in turns, by game | 45.6 | 47.8 | +2.2 against 2.3 |
| first player out, turn, by game | 34.7 | 36.7 | +2.1 against 2.1 |
| seconds a game, by game | 180 | 203 | +22 against 23 |
| AI thinking limits, by game | 0.22 | 0.17 | -0.05 against 0.19 |
| look-ahead errors, by game | 0.05 | 0.11 | +0.06 against 0.11 |
| attacks at the closest to losing (share) | 0.65 | 0.65 | 0.04 |

Combat damage is left out: seed 681 with (c) has Okaun, Eye of Chaos double its power on each coin flip won and hit
for 196609, which is the card, not a fault, and makes the mean meaningless. The look-ahead errors are one null
(`origCard` in a rollout) in one game a side (main g661, (c) g645), the same error the precon check's own baseline
had in g661: older than this change. No game had problems on either side.

**The eleven-deck check**, S1's 24 games (`decks.sh`), once a side; by game, noise for 4 games:

| deck in seat 1 | profile under (c) | game length, main → (c) | seconds | its deaths to life (of 4) |
|---|---|---|---|---|
| Ramirez | non-aggro | 50.8 → 48.5 | 199 → 193 | 4 → 3 |
| Ayli | non-aggro | 49.3 → 50.8 | 215 → 214 | 3 → 2 |
| Kruphix (Mana Pool) | non-aggro | 45.3 → 61.5 (+16, noise 12) | 156 → 359 (noise 163) | 3 → 3 |
| Phenax (Mill) | non-aggro | 39.8 → 49.5 (+10, noise 3.5) | 184 → 236 (noise 34) | 4 → 3 |
| Kenrith | non-aggro | 42.5 → 45.5 | 143 → 181 | 1 → 2 |
| Ezuri | aggro | 40.0 → 41.0 | 137 → 157 (noise 18) | 1 → 2 |

No engine or look-ahead error on either side; one AI thinking limit each. Nothing broke, but the two decks with
the fewest creatures that do not win by combat damage (Kruphix, Phenax) played games 10 to 16 turns longer.

##### Decided (2026-12-11)

**Not kept.** Deaths to life and own-attack and idle-blocker deaths did not fall beyond the noise in the precon
games, so the rule for keeping the change was not met; games got about 2 turns and 22 seconds longer (at the edge
of the noise), and longer still for the test decks it turns non-aggro. Kept on the user's word: the bridge's
`decks` for a board, and the boards, with `danger` recording today's attack. `PlayerControllerAi` is as upstream's
rule was; no patch changed.

Why so little moved: (c) changes 116 of 384 seats, and for those the non-aggro checks rarely decide anything in an
ordinary game. Most deaths to life come from boards that overrun whatever stays home (main's 96 games, every seat:
48 of 274 to three or more creatures, 48 to flyers, 84 with no or one or two creatures in play), and S2a's round-sum
already keeps home what the next round's attacks would kill through, for both profiles.

##### The danger line in the round (tried 2026-12-11, not kept)

The narrower fix for the `danger` board, for every deck whatever its profile. Of the two named above, only one fixes
the board. The life-trade check does not: a Hill Giant deals 3 attacking and its absence costs 3 in the counter-attack,
and the check keeps a creature home only when the cost is larger. Tried: S2a's round-sum keeps a creature home when
releasing it would leave the AI below the danger line after the round (the profile's `AI_IN_DANGER_THRESHOLD` scaled to
starting life, 8 at 40, or its life now when lower, without the profile's dice), when keeping everything home holds
that line; otherwise only staying alive counts, as in S2a. Multiplayer only, like S2a; the assault that kills a player
(`heldBackFromAssault`) unchanged. In `RoundDanger.dangerLine` and `leavesAtLeast` and
`AiAttackController.notNeededAsBlockers`; no new hand-set number. The code is kept uncommitted in
`build/deck_games/s2b/line-code`.

Boards: `danger` and `danger_think` kept two Giants home and ended at 9; Ezuri's deck on the same board did too (the
line does not read the deck); S2a's `together_narrow` (10 life, five Giants, 6 and 6 against it) sent one instead of
four and ended the round at 10 instead of 1. Every other board as before.

Main against the line, seeds 600 to 695, 96 games a side (frozen `jars-line`; main's runs are those above):

| a game, every player | main | line | noise |
|---|---|---|---|
| deaths to life | 2.85 | 2.90 | 0.11 |
| own attack tapped the blockers | 0.38 | 0.35 | 0.17 |
| untapped creatures idle | 0.38 | 0.28 | 0.16 |
| turn of death | 40.7 | 42.5 | 2.8 |
| attackers sent an own turn | 1.03 | 1.03 | 0.12 |
| own turns with an attack | 0.37 | 0.37 | 0.03 |
| players put out on its own turn | 0.73 | 0.72 | 0.02 |
| game length in turns, by game | 45.6 | 47.8 | +2.3 against 2.3 |
| second player out, turn, by game | 41.5 | 43.7 | +2.2 against 2.0 |
| seconds a game, by game | 180 | 202 | +22 against 23 |
| AI thinking limits, by game | 0.22 | 0.69 | +0.47 against 0.82 |
| engine errors, by game | 0.04 | 0.39 | +0.34 against 0.64 |
| attacks at the closest to losing (share) | 0.65 | 0.63 | 0.04 |

The errors are older than the change: game 664's 30 stack overflows (a tap cost's replacement check, no frame of the
attack code) happen on that seed in the precon check's upstream run with no patch; game 633's 38 thinking limits are
in the look-ahead's playouts; game 662's null is the one already in `docs/open-bugs.md`. The look-ahead trimmed an
attack to keep a blocker home 129 times against 96 on main.

The eleven-deck check, by game, 4 games a deck: Ezuri's creature deck sent 0.37 attackers an own turn against 1.62
and put out 1 player against 4 (deaths to life 3 against 1, wins 1 against 2); Ayli's games 49 to 72 turns (+23,
noise 21); the others level. No engine or look-ahead error beyond one each in Kruphix's games; Phenax's games had
three thinking limits (none on main).

Conditions: the machine was not idle as it was for main's overnight runs. macOS's photo analysis (`mediaanalysisd`)
took 50% to 135% of a core in 15 of 33 five-minute samples, from 13:33 to 13:48 and from 14:43 to the end (the last
precon games and the whole deck check); the load was a median 5.5, 8.6 at most. The look-ahead thinks against a
clock, so seconds and thinking limits are the measures it touches most.

Not kept: deaths to life rose a little, and own-attack and idle-blocker deaths did not fall beyond the noise, so the
rule for keeping a change was not met; and the creature deck in the eleven-deck check lost most of its attack. The
second player going out later, beyond the noise against main's overnight run, is within it against a second run of
main (below).

##### A second run of main (2026-12-11)

Every candidate above came out about 2.2 turns longer against the same one run of main, so main was run again on the
same seeds (frozen `jars-main2`, a copy of `jars-base`'s jars, checked equal; results in `build/deck_games/s2b/main2`).
Photo analysis took a core for the first ten minutes (to about 16:45), the machine was quiet after that (load around
5 with the three games). By game on the same seeds, noise for 96 games:

| | main, overnight | main, again | difference | noise |
|---|---|---|---|---|
| game length in turns | 45.6 | 46.4 | +0.8 | 2.0 |
| first player out, turn | 34.7 | 35.5 | +0.8 | 1.7 |
| second player out, turn | 41.5 | 42.0 | +0.5 | 1.9 |
| seconds a game | 180 | 188 | +7 | 17 |
| deaths to life, every player | 2.85 | 2.83 | | 0.12 |
| untapped creatures idle | 0.38 | 0.43 | | 0.17 |
| engine errors | 0.04 | 0.74 | +0.70 | 1.48 |

The same code moved by most of a turn between two runs: the look-ahead thinks against a clock, so games on one seed
part ways (11 of 96 were identical between main and the line). Main's engine errors this time are nearly all game
633's look-ahead timeouts, the same game that gave the line its errors: not the line's doing.

The line against this run of main moves nothing beyond the noise, either way:

| by game, or a game every player | main, again | line | difference | noise |
|---|---|---|---|---|
| game length in turns | 46.4 | 47.8 | +1.5 | 1.9 |
| second player out, turn | 42.0 | 43.7 | +1.6 | 1.8 |
| seconds a game | 188 | 202 | +15 | 18 |
| deaths to life | 2.83 | 2.90 | +0.07 | 0.12 |
| own attack tapped the blockers | 0.39 | 0.35 | -0.04 | 0.17 |
| untapped creatures idle | 0.43 | 0.28 | -0.15 | 0.17 |
| attackers sent an own turn | 0.99 | 1.03 | +0.04 | 0.11 |

The decision stands (deaths did not fall, and the creature deck's lost attack in the deck check is real), but
"games got longer" is no longer a finding for the line, nor, by the same token, for (b) and (c), whose +2.2 against
the overnight run would be about +1.4 against this one.

##### What is left

- **The `danger` board's gap.** A deck that cannot afford the counter-attack still sends everything on that board.
  The danger line in the round fixes it and costs the creature decks their attack; anything narrower would have to
  tell the two apart (the line only for a deck whose attack does not win, or only when the AI is the round's likely
  target, S3's TableRead). Not tried.
- **Every candidate against the same baseline came out about 2.2 turns longer** ((b) +2.2 on its 48, (c) +2.2, the
  line +2.3 on 96). Answered by a second run of main (above): main itself came out 0.8 turns longer, and the line is
  1.5 longer against it, within the noise. With game length moving most of a turn between runs of the same code, a
  candidate judged on length is better measured against both runs of main, or on more seeds.
- **The cut average** is still upstream's rule: 37 precons non-aggro, by curve, among them creature decks.
- **S2a's cost to the attack** reads the same here: players put out on the AI's own turn 0.73 a game on main.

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

#### S3a. The weakest player draws the attacks in ordinary games

From the precon check (top of this file): with four ordinary precons `TableRead` comes down to its reach term, and
attacks at the player closest to losing rise from 53% to 67% (noise 5), all of it from that term (52% with it off).
The first player out is not out earlier beyond the noise, and games are no shorter; the others are 4 life healthier
when it goes. Whether this is wanted (it is how many players play) or unkind to the player who falls behind, the
human included, is a design choice. To try: a larger constant than 65, the term only when the attack can finish the
player this turn, or by difficulty. Measure with `bridge/gangup_stats.py` on `build/precon_check`'s seeds: share of
attacks at the closest, first player out, the others' life then.

**A dial for now (2026-12-11, on the user's word).** Until this is decided the term's weight is the lobby's
**Pile-on** setting, 0 to 200% of the measured weight (`TableRead.setReachPercent`; the bridge's `start` and `setup`
take `"pileOn"`); 100% is the behaviour measured above, and a game without the setting gets it. On the fixed board of
`table_test.py` (three Serra Angels, a big board at 40 life, a player with a small board out of the Angels' reach):
at 15 life the attack goes at the big board at 0% and at that player at 100%; at 20 life at the big board at 100% and
at that player at 200%. Not measured in games at other values.

### S4. Threats the table doesn't see

**Kept (2026-12-16, Ethan's call): the table now reads these wins. Boards prove it; 60-game sets cannot show it
deciding games.**

`TableRead` read a win only when the card counts permanents or life toward it ("you win the game" at N of a thing).
Alternate wins of other shapes were read as nothing, so the deck was judged by its board only.

**Step 1, the cards.** 29 cards in the 184 bundled precons and the eleven decks have a WinsGame or LosesGame script.

| Card | Where | How the script wins | Before | Now |
|---|---|---|---|---|
| Biovisionary, Felidar Sovereign, Test of Endurance, Hellkite Tyrant, Maze's End, Revel in Riches | | permanents or life counted by the trigger | read | read |
| Simic Ascendancy, Darksteel Reactor, Chance Encounter, Helix Pinnacle | Explorers of the Deep, Peace Offering, Counter Intelligence, Heads I Win Tails You Lose; Ezuri, Kruphix | `Card.Self+counters_GE<n>_<TYPE>` on the card itself (the n may be an SVar) | 0 until it won | counters of n |
| Mechanized Production | Deep Clue Sea, Science!; Ramirez | WinsGame down the trigger's chain, `Count$MostCardName` | not read | largest group of one name, of 8 |
| Gallifrey Stands | Blast from the Past | WinsGame down the chain, `ConditionPresent` | not read | Doctors of 13 |
| Twenty-Toed Toad | Peace Offering | condition on the WinsGame, `Count$Compare` of two counts | not read | counters on it or cards in hand, of 20 |
| Angel of Destiny | Angels precon; Karlov | LosesGame for the players it attacked, life against `YourStartingLife/Plus.15` | not read | life above the start, of 15 |
| Jace, Wielder of Mysteries | Atraxa | replacement effect: a draw from an empty library wins | not read | library below 30, as for a milled player |
| Approach of the Second Sun | Odds and Ends; Elminster | second cast from hand, tracked by a command-zone effect | not read | see the constants table |

Not read, left: Halo Fountain (fifteen tapped creatures untapped as a cost), Triskaidekaphile (exactly thirteen cards
in hand), Luck Bobblehead (dice), Vraska, Golgari Queen's emblem, and Door to Nothingness as a threat (the AI reads it
only for its own use). Cards that make their own controller lose (Lich's Mastery, Nine Lives, Transcendence, Out of
the Tombs) and cards that trigger on a loss (Blood Tyrant, Elbrus, Curse of Vengeance, Share the Spoils) are not wins.

**Step 2, the boards** (`bridge/table_test.py`, `threat_*`). One opponent has the big board, another the card close
to its win; the AI's three Angels must go at the second. Mechanized Production (rules and look-ahead), Simic
Ascendancy at 16, Darksteel Reactor at 17, Twenty-Toed Toad with 17 counters, Angel of Destiny at 52 life, Approach
cast once (rules and look-ahead), and Sanguine Bond's drain aimed at Jace with a five-card library. Each failed on
main because the win read as 0 and the big board drew the attack. A control board with no such card still attacks
the big board.

**Step 3, the change and the games.** The new readings feed the same 0–100 threat as before. The reach term and the
pile-on dial are untouched. The new plans are for reading opponents only: the AI's own tutor, land and clone choices
(`ownPlans`) skip them. Games: six of the eleven decks and nine precons that carry these cards, four seeds each, 60
games a set (`build/deck_games/s4/run.sh`), three baseline sets and two with the change. The baseline is the same
code with the new readings switched off, so both sides log what S4 would have read (`TABLE_TRACE=1`,
`bridge/threat_stats.py`).

| A set of 60 games | Baseline (3 sets) | With S4 (2 sets) |
|---|---|---|
| Games with such a threat at 60 or more | 4, 4, 4 | 3, 3 |
| Attacks with it in sight and a choice: at that player | 4 of 7, 4 of 5, 6 of 11 | 5 of 6, 5 of 7 |
| Wins by the cards S4 reads | 2, 4, 2 | 0, 5 |
| Game length in turns | 46.7, 47.7, 46.6 | 46.9, 47.4 |
| Deaths to life a game | 2.71, 2.55, 2.70 | 2.63, 2.59 |

The first set with the change (the 0 wins) ran with a bug: the Toad's count threw in every reading and cut short
the AI's choice in the games with Peace Offering. It is fixed (the Toad is read without Forge's evaluator, and a count
that throws reads as no progress); the second set has no such error. Gang-up, attacks, resources and health are within
the noise between baseline runs in both.

**Verdict.** The own measure does not move beyond the noise: a threat of this kind comes up in 3 or 4 of 60 games even
with decks picked for it, and attacks alone rarely take a 40-life player out before Approach is cast again or the last
counter lands. Nothing got worse. Kept on the boards.

**What's left.**
- The wins listed above as not read.
- Removal aimed at the win card itself: done on 2026-12-18, see "Removal at the win card" below.
- Counterspells kept for Approach's second cast.
- More games would be needed to see an effect: at 3 or 4 games in 60 with a reading, several hundred.

#### Removal at the win card (2026-12-18)

**Built and kept on the boards; not yet confirmed by Ethan. Two 60-game sets cannot show it: in the one game a
permanent of this kind won, nobody held removal that could touch it.**

`TableRead` told the AI whom to attack, drain and make discard, but not what to destroy. A removal spell took the
biggest creature or the most expensive artifact, and the look-ahead valued an Aura at nothing, so Mechanized
Production with six artifacts of one name was worth 0 to remove.

**The rule.** `TableRead.winCardProgress` is how far along (0–100) the win is that one permanent carries for its
controller: the win conditions written on it, old and S4's, or its controller's library for a card that wins on a
draw from an empty one. From 40, an opponent's card gets 8 points for each point of progress
(`TableRead.removalBonus`: 480 at 60, 800 at 100; Akroma's Memorial scores 260 plus a quarter of its controller's
board) in three places:
- `ComputerUtilCard.evaluateRemovalTargetPriority`, the one score behind destroy, exile, bounce and damage aimed at
  a permanent (`forge-engine.patch` owns that file);
- `GameStateEvaluator.evalCard`, what the look-ahead thinks an opponent's permanent is worth to them;
- a creature of this kind is not dropped from the targets as harmless.
At 60 or more (`TableRead.removeNow`) the spell is also not held back for a better moment (`useRemovalNow`).
Approach of the Second Sun is not a permanent and is not touched by this.

**The boards** (`bridge/table_test.py`, `removal_*`). One opponent has Akroma's Memorial (or a Colossal Dreadmaw),
another the card close to its win: Disenchant against Mechanized Production with six artifacts of one name and
against Simic Ascendancy at 16 counters (rules and look-ahead each), Utter End against Darksteel Reactor at 17
(indestructible, so only exile works), Murder against Angel of Destiny at 52 life (rules and look-ahead). All seven
failed on main: the spell took the Memorial or the Dreadmaw. A control with Simic Ascendancy at 3 counters still
takes the Memorial. All 23 suites pass (four needed a second run without the other suites beside them).

**The games.** The same 60 games as S4's sets (`build/deck_games/s4/run.sh`, jars `s4r`), two sets, against the
five earlier ones; `s4b` is main before this change. `threat_stats.py` now also counts the plays of another player
than the first seat that targeted a card with a win written on it.

| A set of 60 games | Before S4 (3 sets) | S4 (`s4b`) | With this change (2 sets) |
|---|---|---|---|
| Games with such a threat at 60 or more | 4, 4, 4 | 3 | 5, 6 |
| Attacks with it in sight and a choice: at that player | 4 of 7, 4 of 5, 6 of 11 | 5 of 7 | 12 of 16, 10 of 13 |
| Plays of another player that targeted a win card | 1, 3, 1 | 1 | 5, 0 |
| Wins by the cards S4 reads | 2, 4, 2 | 5 | 2, 4 |
| Game length in turns | 45.2, 45.9, 46.6 | 47.4 | 48.3, 46.9 |

The count of plays is loose: it takes a counterspell at the card, a reanimation of it from a graveyard and a
steal with it. Of the 5 in the first set one is removal of a win card in play (Temporal Cleansing at Simic
Ascendancy, T33); the second set has none. Most of the threats at 60 or more are Approach of the Second Sun
(Elminster, 3 of the 5 and 3 of the 6 games), which no removal reaches. Simic Ascendancy won ezuri g101 in both sets,
cast on T35 and won on T43: from T35 on, the three other players never held a card that destroys or exiles an
enchantment (their hands in the `BOARD` lines: Unbreakable Formation, Pact of the Serpent, Taunt from the Rampart,
Call for Aid, creatures and lands). No engine errors, no count that threw.

**Verdict.** The rule fires on the boards and had nothing to fire with in the games: a permanent of this kind near
its win, in front of a player holding removal for its type, did not come up in 120 games. Nothing else moved beyond
the spread between earlier sets. Showing it in games would need a set built for it (decks with artifact and
enchantment removal against these cards) or several hundred games.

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

To address in training (from S1, decided 2026-12-09):

- **S6a. Mana held for instants that save it.** In two baseline runs Aetherize was in hand with the mana to cast it at
  three deaths, and never cast because the mana has to be open on the attacker's turn.

  **Tried and not kept (2026-12-16, Ethan's call): the rule as built never fired in 96 precon games.**

  *Step 1, how large.* `death_stats.py` now splits out the instants (removal, wipes and fogs, no counterspells; an
  Instant or a card with flash) among the deaths with a payable answer, and estimates whether the instant would have
  saved the player (a fog or wipe takes the whole killing attack away, removal its biggest attacker). Per 96 precon
  games, every seat:

  | Run | Deaths to life | Held a payable instant answer | with mana left open (would have lived) | only with mana spent on its own turn (would have lived) |
  |---|---|---|---|---|
  | s2b main2 | 272 | 32 | 7 (4) | 25 (18) |
  | s2b base | 274 | 32 | 9 (7) | 23 (14) |
  | precon check | 270 | 26 | 3 (2) | 23 (13) |

  So at best 13 to 18 deaths per 96 games (0.14 to 0.19 a game) are S6a's: the mana was spent on the player's own
  turn. It is an upper bound: X instants (Magmaquake, Starstorm) count X as 0. Aetherize is the most frequent single
  card (5 or 6 a run); most of the rest is single-target removal (Beast Within, Return to Dust, Generous Gift).

  *The rule tried.* On its own turn the AI did not make a play that would leave less mana open than a held instant
  needs, when that instant stops a whole attack (a fog, or "all attacking creatures": Aetherize, Settle the Wreckage)
  and one opponent's creatures alone would kill it before it untaps (`RoundDanger`, S2a). It sat in `LastWord`,
  because the look-ahead ignores Forge's mana reservations. Three boards in `bridge/skill_test.py` (Aetherize and a
  Hill Giant in hand at 10 life against four Craw Wurms, rules and look-ahead; a control with one Hill Giant across)
  failed before and passed after.

  *The games.* 96 precon games, seeds 600–695, two baseline runs and one with the rule:

  | A game, every seat | Baseline 1 | Baseline 2 | With the rule | Noise between runs |
  |---|---|---|---|---|
  | Deaths where an instant would have saved it | 0.22 | 0.21 | 0.17 | 0.03 |
  | Deaths: held a payable instant answer | 0.31 | 0.25 | 0.32 | 0.04 |
  | Deaths to life | 2.79 | 2.88 | 2.78 | 0.05 |
  | Unused mana a turn | 1.22 | 1.26 | 1.23 | 0.02 |
  | Game length in turns | 46.7 | 46.3 | 46.8 | 0.3 |

  The rule held a play back 0 times in the 96 games, so the third run is another baseline and nothing above is an
  effect. The rule and its boards were taken out; the `death_stats.py` measures stay.

  *What's left.* A wider rule, to be measured the same way:
  - single-target instant removal as the held answer (most of the deaths above), which then needs a say on whether
    removing one attacker is enough;
  - an earlier danger line than "one opponent kills through every blocker": by then the mana is usually gone or the
    death comes from two attackers. S1's "in danger" (a fifth of the starting life) is the candidate;
  - X instants, and the 3 to 9 deaths a run where the mana was open and the instant still wasn't cast.
  The trade to watch is tempo: every held play is a creature not cast.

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
| Weight of that in whom to attack | squared; a player at 65 of 100 counts like the biggest board again | 5, `forge-ai-table`; set on phase 5's boards. Measured in the precon check: +14 points of attacks at the weakest player (S3a) |
| Removal that gives life (Swords) not aimed at | an opponent at 16 life or less (of 40) | 5, `forge-ai-table` |
| Approach of the Second Sun cast once, as a threat (0–100) | 60 while the card is deeper than seventh in its owner's library, 5 more for each card closer to the top (90 on top), 95 once it is back in hand; 0 in the graveyard or exile | S4, `forge-ai-table` |
| A draw-from-an-empty-library win (Jace, Wielder of Mysteries) as a threat | the library below 30, in full, as for a milled player | S4, `forge-ai-table` |
| An opponent's win card as a removal target, and as what the look-ahead thinks it is worth | nothing below 40 of 100 progress, then 8 a point (480 at 60, 800 at 100); at 60 the removal is not held back | S4, `forge-ai-table` (`TableRead`), `forge-engine` (`ComputerUtilCard`) |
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
| The round's attackers (S2a) | every opponent with a turn before the AI's next one, each with every creature that can attack, all at the AI | S2a, `forge-ai-skill`; by reasoning (the worst case), not tuned |
| The round's blocks (S2a) | strongest attacker first; a blocker that survives before the cheapest one; a dead blocker is gone for the later opponents | S2a, `forge-ai-skill`; by reasoning, not tuned |
| A creature is kept home for the round | when the sum would leave the AI below 1 life, and only if keeping every blocker home leaves it at 1 or more | S2a, `forge-engine`; set on the boards of `skill_test.py` (dead_anyway keeps attacking), measured at 96 games a side |
| Angel of Destiny held until | within 15 of the life it needs | 3, `forge-ai-wins` |
| Enchanter's Bane: permanent sacrificed when | the damage would kill or leave 3 life or less | 3, `forge-ai-wins` |
| Forced draws stopped at | 12 cards or fewer in library; Genesis Wave's X stops 4 short | 3, `forge-ai-wins` |
