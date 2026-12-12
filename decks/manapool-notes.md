# Mana that doesn't empty: test notes

Deck: `Kruphix Mana Pool [B3].dck` (Kruphix, God of Horizons). Bracket 3: one Game Changer (Seedborn Muse), no two-card
infinite combo in the list (Staff of Domination was left out: it goes infinite with Karametra's Acolyte), no extra turns,
no tutors but Finale of Devastation. Every card checked on Scryfall on 2026-12-07; about $330.

Tagged `mana-doesnt-empty`: Kruphix, God of Horizons, Horizon Stone, Upwelling, Omnath, Locus of Mana, Shizuko, Caller of
Autumn, Sakiko, Mother of Summer, Karn, Legacy Reforged, Tanuki Transplanter. Helix Pinnacle is tagged `alt-win`.

## Games (2026-12-07, results in build/deck_games/manapool)

- 10 all-AI games, Kruphix in seat 1, seeds 1-10: all ended, 36 to 69 turns. Kruphix won 1 (game 6), lost 8 to life, and
  lost 1 by drawing from an empty library (game 7).
- 2 human-passes games, Kruphix in seat 2, seeds 101-102: both ended; Kruphix won one.
- No look-ahead errors, no stalls, no unanswered questions. Other engine errors: "the AI left out a creature that had to
  attack" (repaired by the existing patch) and one `NumberFormatException: For input string: "ChosenPlayerUID"` from
  another deck's card.

## What the AI does with carried-over mana

It does use it when it has it:

- Under Upwelling it taps its lands at the end of the turn before its own, untaps, and has both. In the fixed-board test
  it carried {R}{R}, tapped two Mountains at my end step and cast Hill Giant on its turn. In game 102 it carried 67, then
  184, then 239 green across turns with Upwelling, Omnath and Sakiko out.
- It pays for spells from the pool first, and it puts leftover mana into Helix Pinnacle (74 counters at once in game 102).

Misplays in the first run, and what became of them (`patches/forge-ai-manapool.patch`):

1. **It dies holding the win. Fixed.** Game 102: Helix Pinnacle at 74 counters, 229 green floating on its own turn 40 and
   239 on turn 41. 26 more would have won at its upkeep; it was killed with 239 unspent. Cause: Forge refuses a
   "put counters on this card" ability with a chance of 10% per counter already there, so from the tenth counter on it
   never activates. The rule is off while the card waits for a number of those counters, and X is capped at what is
   missing (X stops at 99, which also left it one short from zero). On a fixed board it now adds exactly 26 and wins.
2. **Small X from leftover mana. Fixed for the case where the mana would stay.** Hydroid Krasis, Steelbane Hydra,
   Lifeblood Hydra, Genesis Hydra, Walking Ballista, Stroke of Genius and Gelatinous Genesis were each cast for X=1 at
   least once, as late as turn 30-59. With six or more lands and Kruphix or Upwelling out, an X spell that would get
   X of 2 or less now waits. Such casts after Kruphix or Upwelling was cast: 13 in the first run, 3 in the second (not looked into).
3. **Blue Sun's Zenith for X = -11. Fixed.** Game 7, turn 61: nineteen cards in hand with Kruphix gone, and the AI took
   "room left in hand" as X. Such a spell is no longer cast. No negative X in the second run.
4. **It decks itself. Open.** Game 7: Genesis Wave for 18 and its draw engines (Beast Whisperer, Zendikar Resurgent,
   Guardian Project) emptied the library, and it went on casting creatures, each a forced draw.
5. Helix Pinnacle on turn 3-4 fed one or two counters at a time. **Open, and more visible now:** with the 10% rule gone the
   AI drips leftover mana into Pinnacle on other players' turns (26 to 46 counters in three games of the second run)
   instead of banking it with Kruphix for one big turn.

What I first took for a misplay and is not: "with Kruphix it never banks mana". On a fixed board it taps every unused
land at the end step before its own turn and has both next turn (6 lands: 6 colorless at its upkeep, Hydroid Krasis for
X=10). The logs showed little floating mana because it spends what it has each turn.

## Second run, with the patch (build/deck_games/manapool2, same seeds)

- 10 all-AI games: all ended, 33 to 69 turns; Kruphix won 1 (game 9) and lost 9 to life. 2 human-passes games: both
  ended, Kruphix lost both. No look-ahead errors, stalls or unanswered questions.
- Three wins of 24 over both runs: twelve games do not show the patch changing how often the deck wins. It was not won
  by Helix Pinnacle in either run.
- X spells cast: 48 with 21 at X of 2 or less before, 35 with 10 after.

## Engine quirks seen (Forge, not fixed)

- While an AI thinks, its pool in the state can dip and come back within a moment (239, 199, 157, 239): its trial payments
  use the real pool. In the app an opponent's count can flicker.
- Auto on a cost the pool and lands cannot finish: Forge takes the part it can ({1} of {1}{G}) off the cost shown while the
  pool still shows the mana. Cancel puts everything back.
