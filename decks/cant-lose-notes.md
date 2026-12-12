# Can't-lose deck: test notes (2026-12-07)

`Ayli Cant Lose [B3]`: white-black, Ayli, Eternal Pilgrim. Ten cards that say "you can't lose" or "you don't lose for
0 life" (Platinum Angel, Herald of Eternal Dawn, Gideon of the Trials, The Book of Exalted Deeds, Angel's Grace,
Everybody Lives!, Lich's Mastery, Phyrexian Unlife, Transcendence, Soul Echo), six that soften a loss without the
words (Worship, Sustaining Spirit, Angel of Grace, Serra the Benevolent, Exquisite Archangel, The Golden Throne), and
Abyssal Persecutor from the other direction, with Ayli, Viscera Seer and High Market to sacrifice it. No Game Changers.
Bracket 3 rather than 2 because Transcendence beside any blanket "can't lose" card is a two-card draw of the game
(Commander Spellbook lists six such pairs in the list).

It played 10 all-AI games (seeds 100–109, deck in seat 1) and 2 games with the app's human passing in seat 1 and the
deck in seat 2 (seeds 200–201), against random precons. Results, game logs and engine logs: `build/deck_games/cantlose/`.

| Result for the deck | Games |
|---|---|
| Won as the last player left | 2 (109; 200 at 85 life) |
| Lost to life | 4 (100, 101, 103, 106) |
| Lost to 21 commander damage | 2 (102, 107) |
| Lost to its own Lich's Mastery | 2 (104 at 22 life, 201 at 22 life) |
| Draw | 1 (105: Transcendence beside its own Herald of Eternal Dawn) |
| Not finished | 1 (108: two other decks' cards looped, see below) |

It was at 0 or less life and still playing in four games: for two table turns behind Soul Echo (100, down to -22),
one combat behind Platinum Angel (101), four turns behind Herald of Eternal Dawn (105) and five behind Gideon's
emblem (106, where the emblem also stopped Lich's Mastery's "you lose the game" when the Mastery was exiled).

## How the AI plays these cards

Seen in the games, and on fixed boards with the real AI (two runs each).

**Gets right**
- Removal goes to the card that keeps a player in. With me at -5 behind Platinum Angel and a Shivan Dragon beside it,
  Swords to Plowshares or Murder took the Angel both times; Disenchant took Phyrexian Unlife both times. In the games
  Acidic Slime took The Golden Throne, Despark took Serra, and attackers were sent at Gideon or Serra 14 times.
- It does not attack a player it cannot knock out: three 5/5s stayed home against me at -5 behind an untapped Platinum
  Angel, and went at another player who was at 6 life when there was one. In game 106 five creatures did go at Ayli at
  -7, but a sixth went at Gideon in the same combat, which is how to do it.
- At -5 behind its own Platinum Angel it does not block with the Angel when the attackers would kill it (fixed board).
- Abyssal Persecutor is cast and attacks (fixed board both times; game 201, turn 30).

**Misplays**
- Lich's Mastery: when it loses life it picks Lich's Mastery itself as one of the permanents to exile, and loses the
  game on the spot. Game 104: 8 life lost at 22 life, the Mastery went first, with lands and tokens to spare. Game 201
  the same. Two of twelve games.
- Transcendence is cast with a blanket "can't lose" card already out (game 105 beside Herald of Eternal Dawn; fixed
  board beside Platinum Angel, both runs). Forge's hint only says "not above 5 life". Once damage has pushed it past
  20 life the trigger loops and the game is a draw for the whole table: game 105 ended that way on turn 52.
- Abyssal Persecutor is never sacrificed. With all three opponents at 0 or less and Viscera Seer beside it, the AI
  kept attacking for two rounds (one opponent went to -17) and did not win. Ayli's own sacrifice ability was not
  used on it either. In game 201 the Persecutor was simply in play until the deck lost.
- It blocks with the card that keeps it alive when the block looks even: game 101, Platinum Angel (4/4) blocked a 4/4
  at 3 life, died, and only The Golden Throne saved the game that turn.
- Angel's Grace was never cast in twelve games; in game 100 it was discarded to hand size at 1 life, one turn before
  the attack that took the deck to -22.
- It does not defend a planeswalker that carries its emblem: game 106, no blocker for the one creature aimed at Gideon.
- Not this deck: in game 108 Bright-Palm, Soul Awakener's Enduring Scalelord and a second "whenever counters are put"
  card answered each other's optional trigger for good. The AI says yes every time, and Forge's repeat guard only
  counts mandatory triggers, so the game ran 10,000 repeats until it was stopped by hand.

The misplays are in Forge's AI, not in the app or the bridge.

## What was fixed while testing

- The app had nothing to show for a player at 0 or less life who was still in. The bridge now lists, per player, the
  cards that keep them in or keep them from winning (`shields`), and the name bar names them.
- Forge writes "You can't lose the game..." to the log at every state check while such a player is at 0 or less: 198
  lines in two turns of game 100. It is now said once, and again only after a turn in which it did not come up.
- The Transcendence loop needed 50 presses of OK from the human before Forge called the draw, with two log lines each.
  The bridge passes from the fourth repeat and says why; the log shows three repeats and a count.
- The game-over screen said " wins" over four "OUT" lines for a draw. It says "A draw", once.
- `deck_games.py` reported a drawn all-AI game as four players "still in the game" at 40 life (Forge had already
  started the match's next game). It now keeps to the game that ended and prints "draw".
- "Players can't lose the game or win the game this turn" (Everybody Lives!) carries all four tags, not two.
