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

Misplays:

1. **With Kruphix alone it almost never banks mana.** Kruphix was on the battlefield from about turn 17-27 in every game,
   yet in 8 of 12 games the deck ended at most two turns with anything floating, mostly a single mana. It does not tap
   out at the end of its turn (or of the turn before) to turn lands into colorless for later, which is the commander's
   whole plan. Forge's end-of-turn banking (`ManaAi.improvesPosition`) is only reached for a few mana abilities.
2. **It dies holding the win.** Game 102: Helix Pinnacle at 74 counters, 229 green floating on its own turn 40 and 239 on
   turn 41. 26 more would have won at its upkeep; it activated Kamahl nine times instead and was killed with 239 unspent.
   Pinnacle is fed only when mana is about to be lost, and under Upwelling it never is.
3. **Small X on curve.** Hydroid Krasis, Steelbane Hydra, Lifeblood Hydra, Genesis Hydra, Walking Ballista, Stroke of
   Genius and Gelatinous Genesis were each cast for X=1 at least once; Pull from Tomorrow three times for X=2. It casts an
   X spell as soon as it can pay for any X rather than waiting a turn with Kruphix out.
4. **It decks itself.** Game 7: Genesis Wave for 18 and its draw engines (Beast Whisperer, Zendikar Resurgent, Guardian
   Project) emptied the library, and it went on casting creatures, each a forced draw.
5. **Blue Sun's Zenith for X = -11** (game 7, turn 61, "draws minus eleven cards"), with Karn's artifact-only mana in the
   pool and Nyxbloom Ancient tripling an Island. The AI's sum for X goes negative; nothing was drawn. A Forge bug.
6. Helix Pinnacle on turn 3-4 fed one or two counters at a time (games 1, 3, 10): harmless but pointless.

1, 2, 3 and 5 need changes in Forge's AI (`forge-ai`), so they are left open here.

## Engine quirks seen (Forge, not fixed)

- While an AI thinks, its pool in the state can dip and come back within a moment (239, 199, 157, 239): its trial payments
  use the real pool. In the app an opponent's count can flicker.
- Auto on a cost the pool and lands cannot finish: Forge takes the part it can ({1} of {1}{G}) off the cost shown while the
  pool still shows the mana. Cancel puts everything back.
