# Gameplay plan: cards that move, a better hand, and quality of life

Written 2026-12-20. Step 1's quick wins (Q1 to Q9) were built 2026-12-20 and 21 and wait for Ethan's testing; the
rest is a plan only. App changes go on `main` and stay local until Ethan has
tested them. Sizes are S (one sitting), M (a few), L (a week of sittings); they are guesses.

## Where the table is today

Read from the code on 2026-12-20 (`GameView.swift`, `CardViews.swift`, `Animations.swift`, `AskView.swift`,
`BridgeGui.java`).

- **Nothing travels.** The bridge sends a whole `state` snapshot 20 ms after the last change and the app redraws it.
  A card drawn, cast, killed or bounced is in one place in one frame and in another in the next. The five animations
  there are (life, poison, Saga chapter, flip, meld) are worked out from the difference between two snapshots and
  play on top of a card or a name bar; none of them moves a card.
- **AI turns go by at engine speed.** Three opponents act between my turns, and what they did is in the log and in
  where the cards ended up. Nothing shows a spell being cast, whom it targets or what hit me.
- **The hand** is a row of 118 × 86 tiles that scrolls sideways, in the order the engine sends them. The card under
  the pointer is shown whole above the hand. A click plays a lit card. No sorting, no keys, no drag, no mark on a
  card just drawn.
- **Reading a card on the table takes a click,** and the same click plays, taps or chooses the card when it is lit.
  So a lit card cannot be read without using it, except by right-click → Show in side pane.
- **Targets and combat are words.** The stack is rows of text with "→ names"; combat is a list in the side pane, a
  badge and a pill on each tile. No arrows, no attackers stepping forward.
- **Every permanent is its own tile.** Twelve Forests are twelve tiles and thirty Saproling tokens are thirty; the
  board scrolls when they do not fit.
- **Keys:** Return is OK, Escape is Cancel, ⌘E passes the turn. That is all.
- **Dialogs** (`AskOverlay`) cover the board they ask about and list cards as rows of text.
- **What is already good and stays:** colors by meaning (green playable, gold selectable, blue chosen, red danger),
  the stops editor, "Resolve all", "Always yes", auto-pass, the name bars' warnings, three card styles, every size
  and time a design token, a test hook for everything.

## Rules for all of it

1. **Motion explains, it never makes me wait.** Each animation answers one of: what moved, from where to where,
   whose it was, what it hit. A click or a key ends whatever is playing. Nothing blocks input.
2. **The engine stays the truth.** The app never guesses a game result. It only decides how to show the step from
   one snapshot to the next.
3. **One speed setting,** Settings > Motion: Off, Fast, Normal. Off is today's table exactly. macOS "Reduce motion"
   counts as Off for travel and keeps the fades.
4. **Every time and distance is a `Metric` token,** so it can be tuned while the app runs, and every animation is
   written to `Animations.history`, so a test can check it without looking at pixels.
5. **All three card styles.** Nothing may depend on the art or the scan being there.

## Step 1: quick wins that need no new machinery

Each is S and can be tested the day it is built. In the order I would do them.

| # | What | Why |
|---|---|---|
| Q1 | **Read by hovering.** Rest the pointer on any card, anywhere, for about a third of a second and it shows large beside it (the hand's preview, for the whole table). Moving on dismisses it at once. Holding Space shows it without the wait. | Reading must never cost a click that might play the card. The delay is what keeps it from flickering as the pointer crosses the table. |
| Q2 | **Keys.** Space = OK / pass. Z = undo. ⇧Return = pass until end of turn. A = attack with everything. ←/→ walk the hand, Return plays the card walked to. 1–9 pick a row in a dialog. ? shows the list. The key is printed small on its button. | Long Commander games are mostly passing priority. |
| Q3 | **Piles.** Permanents that are the same in every way that shows (name, tapped, counters, attachments, sickness, combat) sit as one pile with "×12". A click uses the top one; hovering fans the pile out. Tapped and untapped are separate piles. | Lands and tokens are most of a late board. The stack panel already does this for triggers. |
| Q4 | **Look under a dialog.** Hold Option, or press and hold the dialog's title, and the dialog fades so the board shows. Card choices in a dialog are drawn as cards with the hover preview, not as rows of names. | "Choose a creature to sacrifice" asked on top of the creatures. |
| Q5 | **Who is thinking.** A quiet pulse on the name bar of the player the game is waiting for, and after three seconds the words "thinking…". | A pause without a reason looks like a hang. Hard takes two seconds a turn and more. |
| Q6 | **What happened since my turn.** When priority comes back to me after the opponents' turns, a short strip above the hand lists what changed: "Kadena cast 3 spells · you took 7 · your Sol Ring was destroyed". Click a part to scroll the log there. Gone at my first action. | The log has it all, in the order it happened, which is not the order I care about. |
| Q7 | **The log, readable.** Card names in it show the card on hover; a line between turns; a mark for whose line it is; a switch for "only what touches me". | It is the only record of the AI's turns. |
| Q8 | **Zone lists.** Graveyard and exile open newest first with a line between turns, and the count in the name bar blinks once when a card arrives. A search dialog (library, tutor) gets a filter field and sorts by type, then cost. | Finding one card in 60. |
| Q9 | **Your move, in the background.** When the game waits for me and the window is not in front: a badge on the Dock icon. | AI turns are a good time to look elsewhere. |

**Built 2026-12-21, not yet tested by Ethan.** What differs from the table above:
- Q1: the key that shows a card at once is Shift, not Space (Space is OK in Q2). Not in the graveyard and exile
  popovers, which are too small for a whole card; a click there still shows the card in the side pane.
- Q2: number keys pick a row in a list of choices; a yes/no question keeps Return and Escape only.
- Q3: a pile does not fan out. Its cards are the same by definition, so there is nothing more to see in it.
- Q4: cards in a dialog stay rows (tile and words); the hover preview works on them. Hold Option, or press the eye.
- Q6: the parts of the strip are not links into the log.
- Q8: no line between turns in a zone list (the state does not say when a card arrived). A list of more than ten
  cards to pick from is sorted by kind, cost and name, and has a filter field.
- Settings has a switch for Q1 (Cards) and for Q3 (Table). Script steps for tests: `key`, `hover`, `piles`.
- Seen while testing, not caused by this: on a scripted board, Undo after tapping one land put the game back to
  before the board was set (turn 1, empty table). Not tried in a real game.

## Step 2: the machinery for cards that move (L)

Four parts. This is where the risk is, so it is built and tested on one case (drawing a card) before anything else
uses it.

**2a. What moved** (`TableDiff`, pure, tested like `Animations.events`). From two snapshots: for every card id, the
zone and controller before and after. That gives draw, play, cast, resolve, die, exile, bounce, discard, mill, a token
made, control changed. Two gaps, both known:
- Libraries and opponents' hands are not sent, only their counts. A card "from nowhere" into my hand while my library
  count fell by one is a draw; an opponent's hand count falling while a new item sits on the stack is their cast.
- One snapshot can hold several changes at once (the 20 ms gather), and their order is lost.

**2b. Events from the bridge.** `BridgeGui` already listens to Forge's zone-change, cast and resolve events for its
own book-keeping. Each `state` gets an `events` list: what happened since the last one, in order (card moved from
zone to zone, damage dealt by this to that, attack declared, counter put, token made, library shuffled, die rolled).
The app uses the events when they are there and the difference when they are not. Damage needs this: which creature
hit which cannot be worked out from two boards. Moves do not need it to begin with, so 2a ships first.

**2c. Where everything is.** Every tile reports its frame under its card id, and every name bar reports the places
of its hand, library, graveyard and exile counts; the stack panel reports its rows. One layer over the whole table
(the "flight layer") draws a copy of the card travelling from the old place to the new one while the real tile fades
in under it at the end. Not `matchedGeometryEffect`: the cards cross scroll views, panels and popovers, which clip
and re-parent, and a flight layer does not care.

**2d. Pacing.** Snapshots arrive in bursts on AI turns. A queue between `Engine.state` and the views lets each one
show for a beat (Normal about 0.3 s for a thing worth seeing, nothing for the rest; Fast a third of that; Off none).
Three rules keep it honest:
- The table accepts clicks only when it shows the latest snapshot, because the lit cards belong to that one.
- When the engine is waiting for me, the queue drains at four times the speed, at most one second behind.
- More than about eight snapshots waiting: skip to the last. A board wipe of forty tokens is one event, not forty.

**Checks before building on it:** a card keeps its id from library to hand to stack to battlefield to graveyard (the
meld code assumes it; one scripted game proves it); frame reporting from 150 tiles does not slow the table (measure
with a token deck); the `{"animations": ...}` script step writes flights too; `design/snap-motion.py` gets a clip for
each.

## Step 3: cards move (M, on step 2)

In the order of what it explains.

1. **An opponent casts.** The card leaves their hand count, lands on the stack and is shown large for a beat with its
   controller's name, then shrinks into the stack. The single change that makes AI turns followable.
2. **Draw.** From my library count into the hand, turning face up. The opening seven are dealt; a mulligan goes back.
   The card just drawn keeps a small glint until my next action.
3. **Play and cast, mine.** Hand to battlefield for a land; hand to stack, then stack to battlefield or graveyard.
4. **Leaving the battlefield.** To the owner's graveyard count (a red fade), to exile (a white one), back to a hand,
   into a library. A board wipe goes as one wave.
5. **Tokens** pop in beside their maker. **Neighbours slide** when a row gains or loses a card instead of jumping.
6. **Tap and untap** ease instead of switching; the untap step runs as a sweep across my board.
7. **Numbers.** Power, toughness, loyalty and counters tick to the new value with a green or red pulse. With the
   base values from the bridge, a raised number stays green and a lowered one red, as long as it is.
8. **The turn.** A short banner on the change of turn ("Your turn" in the accent, the opponent's name otherwise),
   and the turn strip's marker slides.
9. **Out of the game, and winning it.** The panel of a player who is out drains of color with the reason; the last
   blow is held for a beat before the summary.

## Step 4: the hand (M, parts need step 2)

- **It never scrolls.** Cards overlap as much as they must to fit the width; the one under the pointer rises and its
  neighbours part. Ten cards and thirty both fit.
- **Card-shaped, in the Illustrated and Card scans styles.** The hand shows real cards, their lower part below the
  window's edge; the hovered one rises to full, readable size where it is, which replaces today's separate preview.
  Text only keeps tiles. (Decision 1.)
- **Order:** as drawn (today), or lands first then by cost, or by type. Remembered. New cards slide into place.
- **What I can do with it, at a glance.** Playable cards sit a little higher as well as being green. A cost I cannot
  pay shows the missing symbols in red on the card.
- **Drag to play.** Drag a card up out of the hand and let go: the same as a click. Drag it onto a creature or a
  player: play it with that target, when the engine then asks for a target and that one is legal. Let go over the
  hand: nothing happens. Click stays.
- **The card being cast** waits above the hand while I pay, with what is left of its cost, in place of the copy in
  the side pane. Cancel puts it back.
- **Everything castable in one place.** The commander (with its tax), flashback and other graveyard or exile cards
  the prompt lights sit in a tray at the hand's left end, which replaces the "GRAVEYARD & EXILE" strip.
- **Hand size.** At cleanup with too many: "discard 2" on the hand itself, and the picks rise.

## Step 5: targets and combat you can see (M, on step 2)

- **Arrows** on the flight layer: attacker to defender, blocker to attacker, spell or ability to its targets, aura or
  equipment to its host. Shown for the top of the stack and for combat while it is declared; for anything else on
  hovering it. Red for attacks, blue for blocks, gold for targets.
- **Attackers step forward** towards the table's middle, blockers in front of what they block.
- **The stack as cards,** top one largest, with its controller's color on the edge; same-ability groups keep "×18".
  Hovering one shows its arrows.
- **Damage** (needs 2b): the attacker bumps, a number floats off what was hit, my life shows what took it.
- **Before I confirm blocks:** "you take 7 → 33" by my life total as the blocks stand, the way a planeswalker under
  attack already shows it, and a mark on each creature that would die by plain power, toughness, deathtouch and first
  strike. It is a forecast and says so: tricks and prevention are not in it.
- **Attack by dragging:** drag an attacker onto an opponent's panel or a planeswalker to aim it there; drag a box
  round several.

## Step 6: the rest of the quality-of-life list

Each stands alone. Marked **(look)** where I have not yet confirmed Forge offers what it needs.

- **Full control.** A switch that stops at every priority, for the turn or until switched off; and "pass until my
  next turn" beside "pass until end of turn". Both still stop when something targets me or mine.
- **Yield to this.** On a stack item of an opponent's that keeps coming: "always pass on this one" for the rest of
  the game. **(look:** Forge has auto-yields and the bridge already receives `applyYieldUpdate`.)
- **Show the payment before it is made.** When Auto would pay, the lands it would tap are outlined; OK taps them.
  **(look:** whether Forge will give the plan without carrying it out.)
- **The other face.** A double-faced card's side-pane view gets a turn-over button; a card that makes tokens shows
  the token.
- **Keyword help.** Hovering a keyword in the side pane gives its reminder text.
- **One opponent, large.** Press 1, 2 or 3 (or click a panel's corner) and that opponent's board takes the top row.
- **Tiles shrink before the board scrolls,** down to a floor, then piles (Q3), then scrolling.
- **Sound.** A handful of short cues: my turn, priority to me, a spell cast, damage, a player out; one volume, one
  mute. (Decision 3.)

## Order

Step 1 first: no risk, every item is felt at once, and Q1 and Q3 change the table more than any animation will.
Then step 2 on the draw alone, then 3.1 (opponents' casts), then the rest of 3, then 4, then 5. Step 6 items fit
in between whenever one is wanted.

## Testing

- `TableDiff`, the pacing queue and the pile grouping are pure functions with checks of their own, as
  `Animations.events` has.
- Each animation: a scripted board through `DEMONSTRATE_SCRIPT`, the `animations` dump checked, a clip from
  `design/snap-motion.py` to look at.
- The bridge's `events` list: `bridge/play_test.py` scenarios assert the list for a cast, a death, a combat.
- Ethan plays from `~/Applications/Demonstrate.app`, which `make_app.sh` does not update: the copy has to be replaced
  before a test session.

## Decisions for Ethan

1. **Card-shaped hand** (step 4), or keep today's tiles and only stop the scrolling? Recommended: card-shaped.
2. **May the table slow the opponents' turns to show them?** At Normal about a third of a second per thing worth
   seeing, with Fast and Off beside it. Recommended: yes, Normal by default.
3. **Sound:** in or out? Recommended: in, as the last item, with sounds made for the app (no borrowed ones).
4. **Reading by hover** (Q1): after a short rest of the pointer, or only while a key is held? Recommended: both, the
   rest as the default.
