# Difficulty plan: a stronger Normal, checked on bracket 3 decks

Written 2026-12-20, to start once experiment 9 (NormalFull vs Hard) has finished. The lab runs from the `ai-lab`
worktree (`.worktrees/ai-lab`, `lab/lab.sh`), three workers; app changes go on `main` and stay local until tested.

## Where we are

One-on-one games in the lab, Default profile, Forge's precons (almost all bracket 2):

| Experiment | Games | Result | 95% range | Seconds per own turn |
|---|---|---|---|---|
| Hard vs Easy | 200 | Hard 62% | 55%–68% | Hard 2.1, Easy 0.2 |
| Hard vs Normal | 399 | Hard 56% | 51%–61% | Hard 2.1, Normal 0.7 |
| Normal vs Easy | 200 | Normal 52% | 46%–59% | Normal 0.7, Easy 0.2 |
| NormalAttack vs Normal | 400 | 49% | 44%–54% | 0.69 against 0.58 |
| NormalFull vs Normal | 400 | NormalFull 59% | 54%–63% | 0.79 against 0.57 |
| NormalFull vs Hard | 400 (running) | 49% after 194 | 43%–57% | 0.90 against 2.04 |

- Easy and Normal can't be told apart; Hard is ahead of both.
- NormalFull is today's Normal plus the two features Hard adds, at Normal's search size: the attack search
  (`FLAT_MC_ATTACK`) and broad discovery (`FLAT_MC_BROAD_DISCOVERY`). The attack search alone adds nothing
  (NormalAttack), so the gain comes from broad discovery.
- Four-player games barely show play quality (about 500 games could not separate Easy from Hard), so one on one is
  where the lab measures.
- Ethan's two games on 2026-12-19 (four players): an easy win against Easy (no damage until turn 15), out first
  against Normal. Easy already plays easy, so the plan makes Normal stronger instead of making Easy weaker.

## Why brackets now

Every lab game so far used precons. By the Game Changer rule, 167 of Forge's 184 precons hold none, 16 hold one and
one holds two, so the lab has measured the AI on bracket 2 decks. The decks Ethan plays are stronger:

- `Princess` holds four Game Changers (Consecrated Sphinx, Smothering Tithe, Rhystic Study, Orcish Bowmasters), which
  makes it bracket 4.
- `Muad'Dib` holds two (Cyclonic Rift, Seedborn Muse), bracket 3.
- The AI-skill test decks in `~/Library/Application Support/Demonstrate/decks`: nine are marked B3, two B2.

Stronger decks have more interaction, tutors and combo pieces, so the look-ahead may matter more, and NormalFull's
gain may grow. Or the deck may decide more on its own and the gain shrink. Before NormalFull becomes the app's Normal,
it should hold on the decks that matter.

Tables stay matched by bracket: a deck one bracket up beats a weaker one regardless of who plays it, which would
swamp the difference being measured.

## Steps

### 1. Record experiment 9

When NormalFull vs Hard finishes, write its result into the lab notes and the table above. It decides step 5.

### 2. Bracket deck pools, built from real decklists

Precons are almost all bracket 2, and labelling them by Game Changer count is rough. Real decks at each bracket
come from the sites players build on; it is only lists of cards:

- **EDHREC** says which commanders are played most (by deck count, and by bracket where it offers that filter) and
  publishes an average deck per commander. That picks *which* commanders a pool should hold, and the average deck is
  a fallback list for a commander.
- **Archidekt and Moxfield** hold the actual decklists, with the owner's bracket and how often each deck is viewed or
  liked. For each chosen commander, take a popular deck at the wanted bracket.

How the lists are gathered:

- Check each site's terms and what it offers for automated access first (a public API, an export link, the JSON its
  own pages read). Where a site does not allow automated fetching, leave it out; Ethan can export a few lists by
  hand instead, and the importer reads Moxfield's and Archidekt's export formats already.
- Fetch slowly (a request every few seconds), cache every page on disk so nothing is fetched twice, and send a generic
  client name, nothing about Ethan.
- A small script in the lab (`lab/decks.py`) does it: from a list of commanders and a bracket, it fetches one deck per
  commander and writes it as a `.dck` with its source page and date in a comment at the top.

Each list goes through the app's importer (`DeckImport`: commander, 100 cards, colour identity, banned cards, Game
Changers), plus two checks of the lab's own:

- **Every card must be one Forge can play.** A deck with a card Forge can't play is dropped, not patched, so the AI
  plays the deck as built.
- **The bracket must fit the Game Changers.** The owner's label is self-reported: a "bracket 2" deck with a Game
  Changer, or a "bracket 3" deck with four or more, is dropped. Real brackets also count extra turns, mass land denial
  and two-card combos; those are not checked yet, so pools may hold a few decks that belong a bracket up.

Pools: about 30 decks each for brackets 2, 3 and 4, every deck a different commander, the colours spread. Bracket 3
first (it is what the next experiments need). The bracket 3 test decks and `Muad'Dib` join the bracket 3 pool,
`Princess` the bracket 4 pool. The decks live in the lab's run folder (`lab/run/decks/b2`, `b3`, `b4`), not in the
repository.

In the lab:

- Experiments accept deck files as well as precon names. The worker already loads a `.dck` by absolute path
  (`Main.loadDeck`); only `create_experiment` in `lab/server.py` refuses names it doesn't know. Accept existing
  `.dck` files, and show a deck's name without its folder in the dashboard.
- The new-experiment form gets one-click pools: Bracket 2, Bracket 3, Bracket 4, All precons, or a choice of decks.
- Precons keep a bracket by Game Changer count (none: 2, one to three: 3) so they can join a pool, marked as
  approximate.

Check: a one-deal experiment on each pool plays, its games name the decks, and a deck file that does not exist is
refused when the experiment is made.

Later, the same pools could give the app opponents by bracket (the lobby choosing "bracket 3 opponents" instead of
precons): an idea for `IDEAS.md`, not part of this plan.

### 3. NormalFull on bracket 3 decks

One on one, 400 games each, the bracket 3 pool:

| Experiment | What it answers |
|---|---|
| NormalFull vs Normal | Does the stronger Normal hold on stronger decks? |
| Normal vs Easy | Are Easy and Normal still alike on stronger decks? |

About an hour each with three workers (more if bracket 3 games run longer).

Decision rule: NormalFull becomes the app's Normal if it beats Normal on bracket 3 decks too (the low end of its
95% range above 50%) and stays under about one second per own turn. If it beats Normal only on precons, bring the
numbers back to Ethan before changing the app.

### 4. NormalFull becomes the app's Normal (`main`)

- The bridge's difficulty `normal` (`Main.java`, where the difficulty becomes look-ahead settings) keeps the profile
  look-ahead and adds the attack search and broad discovery for each AI.
- The attack search already has a per-player switch (`AiController.setFlatMonteCarloAttackOverride`); broad
  discovery has none. Add `setFlatMonteCarloBroadDiscoveryOverride` beside it, read where `FLAT_MC_BROAD_DISCOVERY`
  is read today. `AiController.java` belongs to `patches/forge-ai-lookahead.patch`: regenerate that patch and verify
  the patches (each applies alone, together they equal the `vendor/forge` diff, no file in two).
- Lab check: the lab's own "Normal" (search `profile`) is unchanged, so measure the bridge's new Normal by running
  NormalFull's settings through the difficulty path: a short one-on-one set (100 games) of the new Normal against
  NormalFull should come out even.
- Board suites: the full set, one or two at a time.
- `README.md` (the difficulty paragraph) and the comment in `Main.java` say what Normal now is and why.
- Rebuild the app, reinstall it in `~/Applications`, and Ethan plays Normal against Easy again.

### 5. Hard, depending on experiment 9

- **Hard clearly ahead of NormalFull:** the three levels are in order. Nothing to do.
- **Even:** Hard's larger search buys almost nothing over Normal's, so Hard would be the new Normal, only slower.
  Then:
  1. A search-size sweep in the lab: lab profiles with larger sizes than desktop maximum (candidates, rollouts,
     decision and turn budgets), against NormalFull, one on one. If no size beats NormalFull, search size is spent.
  2. Hard's edge then has to come from better decisions: the open items in `docs/ai-skill-todo.md`, now measured one
     on one, where a change shows in a couple of hours instead of overnight sets that can't show it.
  Until then Hard stays as it is: never weaker than Normal.

### 6. Easy

Unchanged. The resource handicap (Easy opponents at lower life) is not needed once Normal pulls away from Easy;
revisit only if Ethan's games say Easy is still too hard.

### 7. A four-player check at the end

One four-player ladder experiment (Easy, new Normal, Hard, Hard), 400 games, to see nothing got worse at a full table.
It won't separate the levels finely; it guards against a surprise.

## Open questions for Ethan

- Once the bracket 4 pool exists: run the difficulty comparisons there too, or is bracket 3 enough for now?
- If NormalFull and Hard come out even, is "Hard = a bit stronger, much slower" acceptable for a while, or should
  Hard's search-size sweep come first?
