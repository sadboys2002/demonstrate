# Difficulty plan: bracket deck pools, then a stronger Normal tested on them

Written 2026-12-20, revised the same day for deck pools built from real decklists. It starts once experiment 9
(NormalFull vs Hard) has finished. The lab runs from the `ai-lab` worktree (`.worktrees/ai-lab`, `lab/lab.sh`),
three workers; app changes go on `main` and stay local until Ethan has tested them.

## Where we are

One-on-one games in the lab, Default profile, Forge's precons (almost all bracket 2):

| Experiment | Games | Result | 95% range | Seconds per own turn |
|---|---|---|---|---|
| Hard vs Easy | 200 | Hard 62% | 55%–68% | Hard 2.1, Easy 0.2 |
| Hard vs Normal | 399 | Hard 56% | 51%–61% | Hard 2.1, Normal 0.7 |
| Normal vs Easy | 200 | Normal 52% | 46%–59% | Normal 0.7, Easy 0.2 |
| NormalAttack vs Normal | 400 | 49% | 44%–54% | 0.69 against 0.58 |
| NormalFull vs Normal | 400 | NormalFull 59% | 54%–63% | 0.79 against 0.57 |
| NormalFull vs Hard | 400 | NormalFull 50% (201 to 199) | 45%–55% | 1.02 against 1.99 |

- Easy and Normal can't be told apart; Hard is ahead of both.
- NormalFull is today's Normal plus the two features Hard adds, at Normal's search size: the attack search
  (`FLAT_MC_ATTACK`) and broad discovery (`FLAT_MC_BROAD_DISCOVERY`). The attack search alone adds nothing
  (NormalAttack), so the gain comes from broad discovery. NormalFull is level with Hard at about half its
  thinking time: on precons, Hard's larger search buys nothing.
- Four-player games barely show play quality (about 500 games could not separate Easy from Hard), so one on one is
  where the lab measures.
- Ethan's two games on 2026-12-19 (four players): an easy win against Easy (no damage until turn 15), out first
  against Normal. Easy already plays easy, so the plan makes Normal stronger instead of making Easy weaker.

## Why deck pools by bracket

Every lab game so far used precons. By the Game Changer rule, 167 of Forge's 184 precons hold none, 16 hold one and
one holds two: the lab has measured the AI on bracket 2 decks. The decks Ethan plays are stronger:

- `Princess` holds four Game Changers (Consecrated Sphinx, Smothering Tithe, Rhystic Study, Orcish Bowmasters):
  bracket 4.
- `Muad'Dib` holds two (Cyclonic Rift, Seedborn Muse): bracket 3.
- The AI-skill test decks in `~/Library/Application Support/Demonstrate/decks`: nine are marked B3, two B2.

Stronger decks have more interaction, tutors and combo pieces, so the look-ahead may matter more and NormalFull's
gain may grow. Or the deck may decide more on its own and the gain shrink. Every decision below is therefore taken on
decks of the bracket it is for, starting with bracket 3, not on precons.

Tables stay matched by bracket: a deck one bracket up beats a weaker one regardless of who plays it, which would
swamp the difference being measured.

## Steps

### 1. Record experiment 9

When NormalFull vs Hard finishes, write its result into the lab notes and the table above. It is the precon answer
for step 5; step 4 repeats it on bracket 3 decks.

### 2. Bracket deck pools from real decklists

Real decks at each bracket come from the sites players build on. It is only lists of cards:

- **EDHREC** says which commanders are played most (by deck count, and by bracket where it offers that filter) and
  publishes an average deck per commander. It picks most of the commanders a pool holds; an average deck is the
  fallback list for a commander with no good real deck.
- **Ethan's table**: the commanders Ethan plays against (2026-12-20), all of them in Forge's card data:
  Karazikar, the Eye Tyrant; Minn, Wily Illusionist; Xanathar, Guild Kingpin; Volo, Guide to Monsters; Miles Morales;
  Fire Lord Zuko; Avatar Aang; The Wise Mothman; Ezio Auditore da Firenze; Atraxa, Praetors' Voice;
  Pantlaza, Sun-Favored; Tyvar, the Pummeler; Sephiroth, Fabled SOLDIER.
- **Archidekt and Moxfield** hold the actual decklists, with the owner's bracket and how often each deck is viewed or
  liked. For each chosen commander, take the most popular deck at the wanted bracket.

**2a. Check the sources.** Done 2026-12-20, from each site's terms page and robots.txt (not a legal opinion):

- **EDHREC** (edhrec.com/terms): the acceptable-use policy bars scripts that "generate automated searches, requests,
  or queries to the Site", and bars copying or downloading parts of the site. No public API is documented.
- **Archidekt** (archidekt.com/terms): the same acceptable-use language; use is limited to personal, noncommercial
  use. No API is documented.
- **Moxfield**: its terms page refused automated reading, so its terms are unknown; robots.txt does not block deck
  pages. No API was found.

So automated fetching is off the table for EDHREC and Archidekt, and Moxfield is unclear until its terms are read in
a browser. What remains: Ethan exports lists by hand (each site's own export button; the importer reads Moxfield's
and Archidekt's formats), or a site gives permission. A folder of exported lists, turned into checked `.dck` files by
`lab/decks.py`, replaces the fetch script in 2b. Originally planned: each site's terms, and what it offers for automated access (a public
API, an export link, the JSON its own pages read). A site that doesn't allow automated fetching is left out; Ethan
can export a few lists from it by hand instead (the importer reads Moxfield's and Archidekt's export formats
already). Bring Ethan what each site allows before fetching anything.

**2b. The fetch script** (`lab/decks.py`, on `ai-lab`): from a bracket and either a number of decks (commanders from
EDHREC) or a list of commanders (Ethan's table), it finds one popular deck per commander at that bracket, and writes each as a `.dck` with its source page and the date in a
comment at the top. It fetches slowly (a request every few seconds), caches every page on disk so nothing is fetched
twice, and sends a generic client name, nothing about Ethan.

**2c. The checks.** Each list goes through the app's importer (`DeckImport`: commander, 100 cards, colour identity,
banned cards, Game Changers), plus checks of the lab's own:

- **Every card is one Forge can play.** A deck with a card Forge can't play is dropped, not patched, so the AI plays
  the deck as built.
- **The bracket fits the Game Changers.** The owner's label is self-reported: a "bracket 2" deck with a Game Changer,
  or a "bracket 3" deck with four or more, is dropped. Extra turns, mass land denial and two-card combos also decide
  a bracket and aren't checked yet, so a few decks may belong a bracket up.
- **A spread of commanders.** Every deck a different commander, the colours spread, no more than a few decks of one
  archetype.

**2d. The pools.** About 30 decks each for brackets 2, 3 and 4, bracket 3 first. Ethan's table plays across
brackets 2 to 4, so each table commander gets a deck at each of the three brackets where a popular one exists, and
each pool holds the table decks at its bracket, and is filled up with EDHREC's most played. The bracket 3 test
decks and `Muad'Dib` join the bracket 3 pool, `Princess` the bracket 4 pool. Every deck is marked by where its
commander came from (table or EDHREC), so results can be read for both: the whole pool, and the table decks alone. They live in the lab's run folder
(`lab/run/decks/b2`, `b3`, `b4`), not in the repository. A list of each pool (commander, source, Game Changers) goes
in the lab notes.

**2e. The lab takes them.**

- Experiments accept deck files as well as precon names. The worker already loads a `.dck` by absolute path
  (`Main.loadDeck`); only `create_experiment` in `lab/server.py` refuses names it doesn't know. Accept existing
  `.dck` files, and show a deck's name without its folder in the dashboard.
- The new-experiment form gets one-click pools: Bracket 2, Bracket 3, Bracket 4, All precons, or a choice of decks.
- The Strength page's deck table already shows each deck's win share; it also shows the deck's bracket and whether
  it is a table deck.

Check: a one-deal experiment on each pool plays, its games name the decks, and a deck file that does not exist is
refused when the experiment is made.

**If fetching is blocked or slow** (it is, see 2a): a stopgap bracket 3 pool of what is here already (the 17 precons with one to
three Game Changers, the nine B3 test decks, `Muad'Dib`: 27 decks) lets step 4 start, and the real pool replaces it
when it is ready. Built 2026-12-20 in `lab/run/decks/b3`; `b2` holds the two B2 test decks and `b4` `Princess`.

### 3. Shake down the bracket 3 pool

Before the pool decides anything: Hard against Hard, one on one, 200 games on the bracket 3 pool. Every deck plays
several games, and the deck table shows decks the AI can't pilot (far below 50% whoever plays them, games that time
out, engine errors). Such decks are noted and dropped from the pool, since a deck the AI can't play measures nothing
about difficulty. About an hour.

**Result (experiment 11, 2026-12-20, stopgap pool):** 200 games, all decided, no timeouts or engine errors; 20 turns
and 47 seconds a game, about three times as long as a precon game. 200 games are only 6 to 26 per deck, so a
deck's share is rough. Lowest: Ramirez Treasure won 0 of 6, Ezuri Simic Ascendancy 0 of 8 (both alternate-win test
decks), then Abzan Armor, Ayli and Arcane Maelstrom at 12–14%. Highest: Ixhel Poison 90% of 20, Planeswalker Party
88% of 16. Nothing dropped yet: before step 4, another 200 shakedown games (or the first step 4 games themselves) give
each deck enough games to judge; a deck still near 0% then goes.

### 4. The difficulties on bracket 3 decks

One on one, 400 games each, the bracket 3 pool:

| Experiment | What it answers |
|---|---|
| NormalFull vs Normal | Does the stronger Normal hold on stronger decks? |
| Normal vs Easy | Are Easy and Normal still alike on stronger decks? |
| NormalFull vs Hard | Is NormalFull still level with Hard (experiment 9) on stronger decks? |

Each result is read twice: over the whole pool, and over the games where both decks are table decks (a small sample,
so a direction rather than a verdict).

An hour to an hour and a half each with three workers, longer if bracket 3 games run longer than precon games.

Decision rule: NormalFull becomes the app's Normal if it beats Normal on bracket 3 decks (the low end of its 95% range
above 50%) and stays under about one second per own turn. If it beats Normal only on precons, bring the numbers back
to Ethan before changing the app.

### 5. NormalFull becomes the app's Normal (`main`)

- The bridge's difficulty `normal` (`Main.java`, where the difficulty becomes look-ahead settings) keeps the profile
  look-ahead and adds the attack search and broad discovery for each AI.
- The attack search already has a per-player switch (`AiController.setFlatMonteCarloAttackOverride`); broad
  discovery has none. Add `setFlatMonteCarloBroadDiscoveryOverride` beside it, read where `FLAT_MC_BROAD_DISCOVERY`
  is read today. `AiController.java` belongs to `patches/forge-ai-lookahead.patch`: regenerate that patch and verify
  the patches (each applies alone, together they equal the `vendor/forge` diff, no file in two).
- Lab check: run the bridge's new Normal through the difficulty path against the lab's NormalFull, one on one, 100
  games on the bracket 3 pool. It should come out even.
- Board suites: the full set, one or two at a time.
- `README.md` (the difficulty paragraph) and the comment in `Main.java` say what Normal now is and why.
- Rebuild the app, reinstall it in `~/Applications`, and Ethan plays Normal against Easy again.

### 6. Hard, from experiment 9 and step 4

- **Hard clearly ahead of NormalFull on bracket 3 decks:** the three levels are in order. Nothing to do.
- **Even:** Hard's larger search buys almost nothing over Normal's, so Hard would be the new Normal, only slower.
  Then, on the bracket 3 pool:
  1. A search-size sweep: lab profiles with larger sizes than desktop maximum (candidates, rollouts, decision and
     turn budgets), against NormalFull, one on one. If no size beats NormalFull, search size is spent.
  2. Hard's edge then has to come from better decisions: the open items in `docs/ai-skill-todo.md`, measured one on
     one, where a change shows in a couple of hours instead of overnight sets that can't show it.
  Until then Hard stays as it is: never weaker than Normal.

### 7. Easy

Unchanged. The resource handicap (Easy opponents at lower life) is not needed once Normal pulls away from Easy;
revisit only if Ethan's games say Easy is still too hard.

### 8. Other brackets and a full table

- Brackets 2 and 4: NormalFull vs Normal, 400 games each, once their pools are shaken down like step 3. Bracket 2 says
  whether the real bracket 2 decks agree with the precons; bracket 4 is where `Princess` plays.
- One four-player ladder experiment (Easy, new Normal, Hard, Hard) on the bracket 3 pool, 400 games, to see nothing
  got worse at a full table. It won't separate the levels finely; it guards against a surprise.

## Later, not in this plan

The same pools could give the app opponents by bracket: the lobby choosing "bracket 3 opponents" instead of precons.
An idea for `IDEAS.md`.

## Decided (Ethan, 2026-12-20)

- **Decklists:** Ethan exports them by hand into `~/Documents/Demonstrate decklists/b2`, `b3`, `b4`, starting with
  the bracket 3 decks of his table commanders; `lab/decks.py` (on `ai-lab`) checks them and adds them to the pools.
- **When the lab runs:** overnight or while Ethan is away, three workers, and it shuts itself down when the queued
  experiments finish.
- **Step 4 on the stopgap pool now**; when real decks arrive, only NormalFull vs Normal is repeated on them. Step 4's
  games also settle whether Ramirez and Ezuri stay in the pool.
- **Hard:** if NormalFull is level with Hard on bracket 3 decks too, NormalFull becomes the app's Normal first, and
  Hard's own edge is looked for after.

Step 4 ran 2026-12-20 23:15 to 2026-12-21 01:28 (experiments 12–14, 400 games each on the stopgap bracket 3 pool),
and the lab shut itself down after.

## Step 4 results (bracket 3, stopgap pool)

| Experiment | Games | Result | 95% range | Seconds per own turn |
|---|---|---|---|---|
| NormalFull vs Normal | 399 (1 timeout) | NormalFull 54% (215) | 49%–59% | 0.86 against 0.64 |
| Normal vs Easy | 399 (1 draw) | **Normal 56% (225)** | 51%–61% | 0.58 against 0.20 |
| NormalFull vs Hard | 400 | NormalFull 48.5% (194) | 44%–53% | 0.98 against 2.09 |

- **On bracket 3 decks Normal already beats Easy**, unlike on precons (52%, not distinguishable). The look-ahead
  counts for more when the decks hold more to get right.
- **NormalFull's gain over Normal shrinks** from 59% on precons to 54%, and its range just reaches 50%: by the decision
  rule it does not yet qualify. About 630 games at this rate would settle it.
- **NormalFull is still level with Hard**, at under half Hard's thinking time.
- Ramirez Treasure (42 of 90) and Ezuri Simic Ascendancy (48 of 114) came back from the shakedown's zeros: both
  stay. The weakest deck over all 1,400 bracket 3 games is Arcane Maelstrom (22 of 98, 22%): kept, it plays without
  errors and is just weak.

**Next, set on 2026-12-21:** 400 more NormalFull vs Normal games on the bracket 3 pool, to settle whether NormalFull
should become Normal. Played 2026-12-24, below.

## Overnight run, 2026-12-24 (bracket 3, stopgap pool)

Experiments 17 to 22, 02:00 to 10:00, three workers, the same engine build as step 4.

| Experiment | Games | Result | 95% range | Seconds per own turn |
|---|---|---|---|---|
| NormalFull vs Normal, second 400 | 399 (1 timeout) | NormalFull 55% (219) | 50%–60% | 0.90 against 0.66 |
| **NormalFull vs Normal, both sets** | 798 | **NormalFull 54% (434)** | 51%–58% | |
| NormalFull vs Easy | 400 | **NormalFull 62% (248)** | 57%–67% | 0.83 against 0.27 |
| Hard vs Easy | 400 | **Hard 66% (262)** | 61%–70% | 2.04 against 0.30 |
| Hard2x vs NormalFull | 400 | Hard2x 55% (219) | 49.9%–60% | 2.98 against 1.03 |
| Hard4x vs NormalFull | 400 | Hard4x 51% (205) | 46%–56% | 3.10 against 1.11 |

- **NormalFull qualifies** by step 4's rule: the low end over both sets is above 50%, and it takes about 0.9 s a turn
  (1.1 when the one stuck game of the set is counted). Ethan said to make it Normal on 2026-12-24.
- **More search has not been shown to help Hard** (step 6.1). Hard2x and Hard4x are lab profiles run at desktop
  maximum with larger limits, but Forge caps the candidates and samples, and the 5 s AI timeout holds a decision to
  2.5 s, so they used only about 1.5 times Hard's time, not 2 and 4 times. Hard2x's lead is not settled and Hard4x's
  longer search did no better. Hard's edge is more likely to come from better decisions (step 6.2).
- **Four players** (Easy, NormalFull, Hard, Hard), stopped by the clock at 185 of 400 games, 181 decided: Easy won 18%,
  NormalFull 30%, the two Hard seats 26% each. Nothing says NormalFull is worse at a full table; too few games to rank
  the levels. Two timeouts, and one game (5935) ended in a Forge error at declare attackers: "Card.getController()"
  on a null card: A17 in `docs/open-bugs.md`, since fixed.

## Step 5 done, 2026-12-24

NormalFull's features are the app's Normal (`BridgeGui.setLookAhead`, with the per-player switch
`setFlatMonteCarloBroadDiscoveryOverride` in `forge-ai-lookahead.patch`). All 15 board suites pass. Lab check
(experiment 23, 100 games): the app's Normal 51, the NormalFull profile 49, no errors, 0.85 s a turn against 0.84.
Installed in `~/Applications`. Next: Ethan plays Normal against Easy again, then step 6.2 (Hard).

## The lab in the cloud, 2026-12-24

Agreed with Ethan on 2026-12-24: long strength runs and crash hunts go to GitHub Actions, so they need neither the Mac
nor a night (how: "The lab in the cloud" in `README.md`).

**Fair thinking time first.** The look-ahead stops on the clock, so a slower machine plays a weaker AI. Normal against
Hard, one on one, bracket 3 pool, 40 games on the same deals at each time scale:

| Where | Time scale | Samples an own turn, Normal | Hard | Samples a turn, both |
|---|---|---|---|---|
| The Mac, experiments 11 and 14 | 1 | about 22 | 29.7 | 25.8 |
| GitHub | 1 | 17.9 | 21.5 | 19.7 |
| GitHub | 1.5 | 21.1 | 25.7 | 23.4 |
| GitHub | 2 | 25.2 | 31.7 | 28.5 |
| GitHub | 3 | 27.5 | 35.2 | 31.4 |

So cloud runs use a time scale of **1.75**. (The Mac's Normal is worked out from the other two numbers: it was not
recorded per player.) Cloud and Mac results are not added up.

**First runs at 1.75, 2026-12-24** (440 games, no errors, timeouts or look-ahead errors):

| Experiment | Games | Result | 95% range | Samples a turn |
|---|---|---|---|---|
| Hard vs Easy, one on one, GitHub | 400 | Hard 59% (236) | 54%–64% | 15.1 |
| The same on the Mac (experiment 19) | 400 | Hard 66% (262) | 61%–70% | 15.6 |
| Easy, Normal, Hard, Hard, four players, random decks | 40 | Easy 12, Normal 10, the two Hards 16 | | 13.4 |

- **GitHub matches the Mac.** 59% against 66% looked like a gap, but the deals differed. Experiment 19's own deals
  played again on GitHub (380 games, all but those with `Muad'Dib`): Hard won 249, on the Mac 247. 358 of the 380
  games had the same winner; the difference is 0.5 points, 95% range -1.9 to +2.9. So the 1.75 stands, and cloud
  results can decide things. They are still rated apart, and compared on the same deals.
- **Compare on the same deals.** Which deals are drawn moved Hard's share by 6 points; playing the same deals again
  moved it by half a point. A change to the AI is therefore best judged against its old self on the same deals
  (`"deals"` in a request, or the same seed, shards and pool), game by game.
- **Two of the 40 four-player games ended in a draw** (shard 2 and shard 4, fourth game). The Mac's one four-player
  draw was "IntentionalDraw", what Forge calls a loop nobody ends; these two are probably the same, not confirmed. One
  replay of each seed ended normally. The cloud runs now print the end of the log of every game without a winner.

**Crash hunt, 200 four-player games, 2026-12-25** (Easy, Normal, Hard, Hard; random decks from the whole pool; 48
turns and 192 s a game, 14.8 samples a turn): 198 finished, none in an error or a draw, and two reached the
20-minute limit.

- One was a real endless loop: Ondu Spiritdancer copying itself. Fixed, A18 in `open-bugs.md`.
- The other (seed 2076478585) was a long game, not a stuck one: turn 47, three players left, new plays being made up
  to the cutoff, and the time spread over the players' turns.
- Wins: Easy 46 (23%, range 18%–30%), Normal 59 (30%, 24%–37%), each Hard seat 23% (93 of 396, 20%–28%); an even share is 25%.
  **At a table of four the levels are not measurably apart**, though one on one Hard beats Easy 59% to 66% of the time.

**Three kinds of testing:** the suites after each push that can change them; four-player games on random decks to find
crashes, stuck games and engine errors; and strength experiments when there is a question, by the rules above.

**Next:** step 6.2 (better decisions for Hard, begun below), step 8 (brackets 2 and 4, once their decklists are exported), then
one-on-one games with drafted decks, which nothing measures yet.

## Step 6.2: how Hard weighs its look-ahead, 2026-12-25

More search did not help Hard (step 6.1). Hard also only raises the amount of search: how it judges what it finds still
uses Normal's settings, which nobody had measured. So each of six lab profiles changes one of those settings and plays
today's Hard, one on one, bracket 3 pool, on GitHub at 1.75: the same 100 deals for all six, each deal twice with the
seats swapped.

| Profile | What it changes | Won of 200 | Deals won twice / lost twice | 95% range, by deal |
|---|---|---|---|---|
| HardSpend | no points for holding up instants (`HOLD_MANA_WEIGHT` 0, not 100) | 53.5% | 8 / 1 | 51%–56% |
| HardFirm | leaves the fixed rules' first choice only for a large gain (`HEURISTIC_BONUS` 160, not 80) | 53.5% | 16 / 9 | 49%–58% |
| HardNoRisk | no penalty for a dangerous counter-attack (`RISK_WEIGHT` 0, not 100) | 51% | 6 / 4 | 48%–54% |
| HardFuture | judges mostly by the position after the opponent's turn (`OPPONENT_LOOKAHEAD` 80, not 50) | 49% | 8 / 10 | 45%–53% |
| HardFree | leaves the fixed rules' first choice for a smaller gain (`HEURISTIC_BONUS` 30) | 47.5% | 5 / 10 | 44%–51% |
| HardCards | card advantage, answers and threats count double (`STRATEGIC_WEIGHT` 200) | 47% | 10 / 16 | 42%–52% |

- In 75 to 91 of the 100 deals the same deck won both games, whoever played it. Only the other deals say anything about the
  players, so the range is worked out by deal.
- **Nothing is decided by this.** The best of six tries looks good by luck alone; it only picks what to test again.
- Tested again: HardSpend, HardFirm and both together, 800 games each on fresh deals (seed 63). One becomes Hard only if
  the low end of its range there is above 50% and a four-player run shows nothing worse.

**The second test: none of them helps.** 2,400 games, one timeout (Ayli's "can't lose" lock against Elminster, turn 61:
slow, not a loop), no errors:

| Profile | Won | Deals won twice / lost twice, of 400 | 95% range, by deal |
|---|---|---|---|
| HardFirm | 49% (392 of 800) | 41 / 49 | 47%–51% |
| HardSpend | 49% (389 of 799) | 21 / 32 | 47%–50% |
| HardFirm and HardSpend | 48% (385 of 800) | 34 / 49 | 46%–50% |

- The 53.5% of the first test was luck. **Hard's settings stay as they are**, and no four-player run was needed.
- Neither more search (6.1) nor another weighing of what it finds makes Hard stronger. What is left is single bad plays: the
  replay of experiment 19 holds eight deals that Easy won with both decks, and those games are where to look for them.
- Testing on fresh deals after a first screen is worth its hours: two "winners" would have gone into the app.

**What the lost games show.** Three of the eight matchups were read closely, and the opening games of three more. In most the deck and the draws decide. In one Hard
threw a win away: with Faceless Menace against Vampiric Bloodlust (seed 488757188) it kept its creatures home from turn
19 on, with the opponent at 15, 8 and then 2 life, and lost; Easy, with the same cards, attacked with everything and
won on turn 17. The look-ahead's score explains it: a point of life is worth 2 and a small creature about 150, so six
damage never pays for a creature until it kills.

**Which parts of Hard's look-ahead earn their keep** (seed 64, 400 games each against the whole Hard):

| Hard without | Won | Deals won twice / lost twice, of 200 | 95% range, by deal |
|---|---|---|---|
| reading its deck's plan | 52% | 21 / 12 | 49%–55% |
| thinking on other players' turns | 51% | 18 / 14 | 48%–54% |
| the strategic points (cards, answers, threats) | 51% | 23 / 19 | 48%–54% |
| replies by the opponent in the playouts | 50% | 12 / 11 | 48%–53% |
| choosing its land | 49.5% | 22 / 24 | 46%–53% |
| the attack search | 48% | 9 / 18 | 45%–50% |

No part is shown to matter by itself. The attack search is the only one that looks useful, and it is not settled. One
draw (Farewell exiled the cards that kept both players alive at 0 life: legal) and one timeout (Ayli's lock again).

**What a life is worth** (seed 65, 400 games each): lost life counts 5 points at first, rising to 15 for the last.

| Profile | Won | Deals won twice / lost twice, of 200 | 95% range, by deal |
|---|---|---|---|
| HardLife100: both sides' life | 52.5% | 13 / 3 | 50.6%–54.4% |
| HardLife250: the same, two and a half times | 52% | 18 / 11 | 49%–54% |
| HardHit100: the opponents' life only | 50% | 9 / 8 | 48%–52% |
| HardHit250: the same, two and a half times | 48% | 7 / 15 | 46%–50% |

Valuing damage alone does nothing or hurts, so timid attacks were not the whole story; valuing both sides' life leads. It is
the best of four tries, so it had to repeat itself on fresh deals (seed 66):

| Profile | Won | Deals won twice / lost twice | 95% range, by deal |
|---|---|---|---|
| HardLife100 | 51% (812 of 1,599) | 50 / 38 of 799 | 49.6%–51.9% |
| HardNoPlan | 48% (383 of 797) | 32 / 47 of 398 | 46%–50% |

**Neither qualifies.** If HardLife100 is better at all, it is by about one game in a hundred, which nobody would notice. No
four-player run was needed. Three timeouts were one real endless loop (A19 in `open-bugs.md`, fixed); one draw was
Transcendence's.

**Where step 6.2 stands, after 10,000 games:** more search, other weights, leaving parts out and valuing life all leave Hard where it is.
The deck decides most games: with Hard on both sides the same deck won both games of 89% of the deals, and in Hard against Easy
still 61% (115 of 190). So what the opponents play matters more than how they play it, and stronger decks for Hard are the
larger lever ("Later" above).

### Step 6.3: stronger decks for Hard

Ethan chose this on 2026-12-25. On Hard, an opponent left on a random precon now draws from the strongest quarter of the
precons (46 of 184); decks picked by hand, the player's own random deck, Easy and Normal are as before.

- **The rating** (`lab/precon_strength.py`, `bridge/data/strong-precons.txt`): Bradley-Terry over the 1,999 one-on-one precon
  games in the Mac's lab.db. Rated on half of the deals, the top quarter won 67% of the others against the rest.
- **At four players**, in 693 older games that had no part in the rating (476 of them with both kinds at the table), a
  top-quarter deck won 35% a seat and any other deck 20%.
- **What the player will notice** (seed 67): 400 tables with a random precon in the followed seat and three top-quarter
  decks against it, and the same 400 seats, decks and seeds against three random precons. Hard plays every seat, so this
  measures the decks alone.

| The opponents' decks | The followed deck won | 95% range |
|---|---|---|
| three random precons (as before) | 27% (108 of 395) | 23%–32% |
| three of the strongest quarter | 22% (86 of 396) | 18%–26% |

On the 391 tables that finished both ways the difference is 6 points (range 1 to 12): the player wins about one game in five
where it was a little over one in four. A real step, but not a big one. A player whose own deck is not in the top quarter won 17% where it
was 22%; one with a top-quarter deck 34% where it was 42%. Nine games ran into the 25-minute limit, all still moving on.

- **What the games turned up:** the look-ahead failed at tables with Mutant Menace (A20 in `open-bugs.md`, fixed). These 800
  games were played before the fix; leaving those tables out gives 21% against the strong decks.
- **Decks that are strong one on one are not all strong at four.** Calling All Angels won 52% of its 27 seats, Fae Dominion 12%
  of 34. Rated on the one-on-one and the four-player games together (about 1,460 of those), the top quarter wins 1.9 times as
  often a seat as the rest on games left out of the rating, against 1.7 times for today's list, and the best 24 decks twice as
  often. A shorter list is a little harder and shows the same decks more often. Not done.
