# Draft mode: plan

The last idea in IDEAS.md: a booster draft instead of Commander. You and seven AI drafters open packs, pick a card
each and pass the rest on. You build a 40-card deck from your picks, then play 1v1 matches at 20 life.

All six phases are done. The open questions at the end were settled with the recommended answers: three Swiss rounds,
best-of-one, AI-against-AI matches decided by deck ratings, and every set plus the cubes.

## What Forge already does

Forge has a complete booster draft. The bridge can drive it without Forge's own screens, and **no Forge change
should be needed**:

- **The draft.** `BoosterDraft.createDraft(type, block, ["SET", "SET", "SET"])` builds a pod of 8 (you plus seven
  AI drafters) from a set's real booster contents, three packs each. `nextChoice()` gives the pack in front of you,
  `setChoice(card)` takes your pick and lets the AI pick from theirs, and the packs pass left, right, left. The step
  that asks "which set?" goes through Forge's own dialogs, so the bridge skips it and passes the set directly.
- **AI drafters.** `LimitedPlayerAI` picks using pick-order rankings for 195 sets (`res/draft/rankings`), and Forge's
  card ratings for sets without rankings. Each AI also settles into its colors as it goes.
- **AI decks.** After the draft, `LimitedPlayerAI.buildDeck` (Forge's `BoosterDeckBuilder`) makes a 40-card deck with
  lands from each AI's picks.
- **Sets and cubes.** Blocks and sets with boosters are listed in `res/blockdata`. Forge also ships 97 cubes in
  `res/cube`, with pick rankings for them.
- **Matches.** A draft game is `GameType.Draft`: 1v1, 20 life, the 40-card minimum. Forge's own gauntlet
  (`LimitedMatch`) has you play AI opponents one round after another.
- **Commander draft.** Forge also recognizes Commander Legends-style drafts (CMR, CLB). There, the AI drafters pick
  for a commander deck (`CommanderLimitedPlayerAI`), and the games are Commander. That's a possible extra, see the
  questions.

## What is missing

All of it is in the bridge and the app:

- **Bridge:** messages to list the sets, start a draft, send each pack, take a pick, build the AI decks, check and
  save your deck, and start a 1v1 match with two draft decks. The bridge's game start is Commander only today.
  `BridgeGui.sideboard` answers "no sideboarding", which is fine for best-of-one games.
- **App:** four new screens (choose a set, pick cards, build the deck, the tournament), plus a few adjustments so the
  game screen fits one opponent and 20 life.

## The plan, in phases

Each phase ends in something that works and is tested, and gets its own commit.

### Phase 1: the draft in the bridge (done)
Done as planned, with these differences:
- The answers are `draftPack`, `draftDone` and `draftError`; a pick names the card by its place in the pack.
  `draftDone` gives each AI drafter's name, colors, deck, sideboard and Forge's draft value of the deck.
- 192 sets and 96 cubes can be drafted. Each set is drafted on its own; block drafts that mix sets (Innistrad,
  Innistrad, Dark Ascension and so on) are left out for now, and so are Conspiracy (its cards ask questions in Forge's
  own dialogs) and Commander Legends-style sets (the Commander draft, a later feature).
- The AI drafters get names from Forge's name list.
- The whole draft, 45 picks and seven AI decks, takes about two seconds.

The plan as written:
- New messages: `draftSets` (the sets and cubes you can draft, newest first), `draftStart` (a set or cube, plus an
  optional seed), `draftPick` (a card), and the answers `draftPack` and `draftDone`. `draftPack` carries the pack,
  pick and pack numbers, and your picks so far; `draftDone` carries your pool and the AI decks.
- A draft can be seeded like a game: the same seed, the same packs and the same AI picks.
- The finished draft is saved to Forge's draft folder (`engine/user/decks/draft`, outside git) so it survives a
  restart.
- Test: `bridge/draft_test.py` drafts a whole set and checks it: 3 packs of the right size, 45 picks, 8 pools, and 7
  AI decks of 40 cards that are legal. The same seed gives the same draft.

### Phase 2: choosing a set and picking in the app (done)
Done as planned, with these differences:
- Card pictures are of the printing being drafted (Scryfall by set and collector number), falling back to the
  card's name when Scryfall doesn't know the printing.
- The pack is laid out as large as the window allows with every card in view; it scrolls only when cards would be
  narrower than 140 points.
- Click to choose, click again or press Return to take. There's no double-click: it would hold up every single click.
- After the last pick, until phase 3: a summary of the pool and the AI drafters' colors, and Back to the Lobby.
- Test hooks `DEMONSTRATE_DRAFT`, `_SEED`, `_CHOICE`, `_PICKS`, `_DUMP`; `draft_test.py app` uses them.

The plan as written:
- In the lobby: a choice between Commander and Draft. Draft opens a set chooser with the newest sets first, a search
  box, and cubes in their own group.
- The pick screen:
  - The pack's cards as scans from Scryfall, large enough to read. Click to select, click again or press Return to
    pick. A card's rules text is readable on hover, as in the hand.
  - A header such as "Pack 1, pick 3".
  - Your picks so far along the side, grouped by color, with a mana curve.
  - Optional later: a pick timer, off by default.
- Test: the app drafts a set through a script hook, and the test checks the pool afterwards.

### Phase 3: building the deck (done)
Done as planned, with these differences:
- The builder opens on Forge's suggestion, so there's a deck to start from. Forge's sealed deck builder picks the
  two best colors of the pool by its rankings. **Clear** empties it; **Suggest a Deck** asks again.
- The deck is shown in columns by mana value (lands last) as stacks of overlapping cards. The sideboard is a grid
  below, with color filters. Drafted basic lands are left out of both: basics are added by count, in the draft's land
  set.
- Bridge: `draftSuggest` and `draftSave`. The deck is checked by `DeckFormat.Limited` and saved into the draft's
  `human.dck`, the rest of the pool as its sideboard. A save names cards by set and collector number, falling back
  to the name.
- The color counts and the curve live in the side pane, with the basic land steppers.

The plan as written:
- Your picks as cards. Click to move a card between deck and sideboard.
- A basic land adder (+/- for each basic land type).
- A live count against the 40-card minimum, the mana curve, and color counts.
- **Suggest a deck:** Forge's deck builder makes one from your picks as a starting point.
- Saving checks the deck with Forge's own rules (40 cards at least).
- Test: an auto-built deck and a hand-built one both save. A 39-card deck is refused.

### Phase 4: one match (done)
Done as planned, with these differences:
- The bridge's `start` takes `"draft": {"name", "opponent"}`: my deck as saved in the draft against the AI drafter
  in that seat, `GameType.Draft` (1v1, 20 life). A draft whose deck was never saved, or breaks the 40-card minimum,
  is refused with a sentence for the player.
- The game screen needed no changes for one opponent: the opponent's panel takes the whole top half, and the
  commander parts (command zone, commander damage) stay empty. Playmats show no commander art.
- Play sits in the deck builder's side pane with the drafter to play against. "Back to the deck" (game over, the
  Game menu) returns to the deck builder; the deck is kept by the engine, not the view, so the game doesn't lose it.
- Test hooks: `DEMONSTRATE_DRAFT_PLAY=<seat>`, and a `{"back": true}` script step.

The plan as written:
- The bridge starts a 1v1 `GameType.Draft` game with your deck against one AI deck. The difficulty setting applies as
  in Commander.
- The game screen with one opponent: one wide opponent panel, 20 life, and no command zone or commander bits.
  Playmats fall back to Forge's mats, since there's no commander art. Emotes and animations work as they do now.
- Test: a draft match plays to the end through the bridge, and the app takes a picture of one in progress.

### Phase 5: the tournament (done)
Done as planned, with these differences:
- The tournament lives in the bridge (`Tournament.java`), kept in `demonstrate.json` beside Forge's files in the
  draft's folder: the pairings, the results and a seed for the AI's matches. Swiss pairing: round 1 across the table,
  then by points without rematches (backtracking when needed), a bye for an odd player out. Places by points, then
  opponents' match-win percentage.
- AI-against-AI: a coin flip in which decks rated a and b (Forge's `LimitedDeckEvaluator`, higher is better) win
  a²:b², drawn from the tournament's seed, so a result never changes once made.
- My game's result is recorded by the bridge when the game ends (the winner's name against my opponent's), not
  reported by the app. Leaving a game before its end (quitMatch) records nothing: the match is played again.
- **"Saved under My decks" became "Your Drafts".** My decks holds Commander decks for the 4-player lobby, where a
  40-card deck can't be played. Instead every draft stays in Forge's draft folder and the lobby's Booster Draft side
  has a **Your Drafts** list (with each tournament's progress); opening one goes back to its tournament, or to the
  deck builder with the deck as saved, for more practice games.
- The deck builder keeps a practice **Play** against any drafter beside the tournament; practice games don't count.
- Test hooks: `DEMONSTRATE_DRAFT_TOURNAMENT=start|play|all`, `DEMONSTRATE_DRAFT=open:<name>|open:latest`,
  `DEMONSTRATE_DRAFT_TAB=saved`.

The plan as written:
- Three rounds against the AI drafters, with a standings screen between rounds that shows the table, your record,
  your next opponent, and their colors.
- **AI-against-AI matches are decided quickly.** Playing them out would take minutes each, so the plan is a weighted
  coin flip based on Forge's deck rating (`LimitedDeckEvaluator`). That's an open question below.
- A tournament can be left and resumed after a restart.
- At the end: your final place and record, and the deck saved under My decks so you can replay it.
- Test: a scripted tournament reaches the end screen with the right number of rounds and results.

### Phase 6: finish (done)
README and IDEAS.md updated (draft mode is under Done there, with the "later" items below kept as ideas). All 22
test suites ran one after another: 21 passed as they were; `draft_test` had one check that read life totals a few
plays into a game (the AI had gained 3 life by then) and now allows for that, exactly 20 being checked through the
bridge. The tournament test now also wins a round (an attack at an opponent left at 1 life), so a win is recorded
in a test too.

- README and IDEAS.md, and a complete run of all the test suites.

### Later, not in this plan
- **Best-of-three with sideboarding between games:** the bridge would need a sideboarding dialog.
- **Commander draft:** CMR or CLB packs, a commander deck from your picks, and the 4-player Commander game the app
  already has. A good fit for this app, and a separate feature.
- **Sealed:** open six packs and build. Forge supports it, and the deck builder from phase 3 is reused.

## Size

The largest feature so far: roughly as much as deck import, three or four times over. Most of the work is the app's
new screens; the bridge part is smaller because Forge does the drafting.

## Open questions

1. **Tournament format:** three Swiss rounds, as at a real draft (you play someone with the same record each round,
   three matches in total)? Or a single-elimination bracket (out on your first loss)? Or a round robin (seven
   matches)? Recommended: three Swiss rounds.
2. **Games per match:** best-of-one first, with best-of-three and sideboarding later? Recommended: best-of-one first.
3. **AI-against-AI matches:** decided by a weighted coin flip from deck ratings (instant), or actually played out in
   the background (real results, but slow, and it ties up the engine)? Recommended: the coin flip.
4. **What you can draft:** every set with boosters plus the cubes, or a short curated list of sets that draft well?
   Recommended: everything, newest first.
