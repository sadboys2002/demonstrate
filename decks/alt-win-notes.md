# Alternate-win decks: test notes (2026-12-07)

Three bracket-3 decks that win through a "you win the game" card. Each played 8 all-AI games (seeds 100–107, deck in
seat 1) and 2 games with the app's human passing in seat 1 and the deck in seat 2 (seeds 200–201), against random
precons. Results, game logs and engine logs: `build/deck_games/altwin-<deck>/`. Turn numbers are the deck's own turns.

| Deck | Alt-win games | Average turn of the win | Other wins | Win cards cast |
|---|---|---|---|---|
| Elminster Second Sun [B3] | 5 of 10 (3 of 8 AI, 2 of 2 pass) | own turn 15.6 (table turn 57) | 0 | Approach in 6 games, twice in 5 |
| Ramirez Treasure [B3] | 0 of 10 | – | 1 (last player left) | Revel in Riches in 3 games, Mechanized Production in 4 |
| Ezuri Simic Ascendancy [B3] | 0 of 10 | – | 2 (last player left) | Biovisionary in 4 games, Simic Ascendancy in none |

## How the AI plays the win cards

Seen in the games and on fixed boards (one AI given the cards, the others idle).

**Plays toward the win**
- Approach of the Second Sun: every tutor fetches it, it is cast as soon as there is mana for it, and after the first
  cast the next tutor fetches it again. The second cast came 1–3 turns after the first.
- Revel in Riches with ten Treasures on the table is left alone until the upkeep and wins.
- Biovisionary: Quasiduplicate, Cackling Counterpart, Clone and a kicked Rite of Replication all copy it once it is out.
- Simic Ascendancy: cast on sight, and its ability is activated with all spare mana every turn.

**Misplays**
- Treasures are mana to the AI. With Revel in Riches out it kept sacrificing them for spells: in one game Revel made
  nine Treasures over eight table turns and six were spent; in another it spent four in the turn it cast Revel. It
  never held ten in a real game.
- Mechanized Production goes on the wrong artifact: Thought Vessel, Arcane Signet (twice), Idol of Oblivion, Reckoner
  Bankbuster, Treasure Map, and Ichor Wellspring on a board with four Treasures. On a Treasure it would need four
  upkeeps there; on a lone artifact it needs seven.
- Tutors are cast as soon as they can be: Mystical Tutor on turn 2 followed by Ponder in the same turn (the card on
  top is drawn or shuffled away five turns before it can be cast), Solve the Equation on turns 3–6 for a seven-mana
  spell.
- The control deck does not defend itself while it waits: all five Elminster losses were to life, four of them
  before Approach was cast once.
- Without Biovisionary on the table the clones go on whatever is biggest (an opponent's commander, a Beast token), so
  few are left when Biovisionary arrives; the one game that reached a Biovisionary and a Quasiduplicate copy of it lost
  them three table turns later.

**Not the AI**
- Simic Ascendancy never showed up in Ezuri's ten games. Worldly Tutor, Chord of Calling and Green Sun's Zenith were
  followed by Biovisionary within two turns in all four games it was cast, so the AI does look for it.
- Ramirez and Ezuri were usually dead by their own turn 8–14, before a ten-Treasure or four-copy board was in reach.

The misplays are in Forge's AI, not in the app or the bridge.
