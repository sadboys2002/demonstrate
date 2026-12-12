# Lifegain deck: test notes (2026-12-07)

`Karlov Lifegain [B3]`: Karlov of the Ghost Council, white-black, no Game Changers, no combo in the list (checked on
Commander Spellbook; Sanguine Bond, Vito and Marauding Blight-Priest are in, Exquisite Blood and Bloodthirsty Conqueror
are not). Nine Soul Warden effects, Ajani's Pridemate and eleven more "whenever you gain life" payoffs, Felidar
Sovereign, Test of Endurance and Angel of Destiny to finish. Every card was looked up on Scryfall on the day.

It played 10 all-AI games (seeds 100–109, seat 1) and 2 games with the app's human passing in seat 1 and the deck in
seat 2 (seeds 200–201), against random precons. Results and logs: `build/deck_games/lifegain/`. No game stalled, no
look-ahead errors, nothing unanswered.

| Games | Wins | By Felidar Sovereign | Losses |
|---|---|---|---|
| 12 | 7 (5 of 10 AI, 2 of 2 pass) | 1 (g105: cast at 79 life on table turn 30, won at the upkeep of turn 32) | 4 to life, 1 to an opponent's Simic Ascendancy |

Final life in the wins: 49 to 84.

## What was wrong in the app, and what changed

Measured on one board: three Soul Wardens and an Ajani's Pridemate out, six creature tokens enter (18 Soul Warden
triggers, then 18 Pridemate triggers). `bridge/lifegain_test.py` holds these as checks; pictures are in
`build/shots/lifegain/`.

| | Before | After |
|---|---|---|
| Order questions | 1 dialog with 18 rows that read the same | none |
| Presses of OK to resolve | 36 (one per trigger) | 1 ("Resolve all") |
| Total clicks for the turn after paying | 38 | 2 (pass priority, Resolve all) |
| Time to resolve | as fast as you click | under a second |
| Stack panel | 18 rows, the prompt pushed down | one row, "Soul Warden ×18" |
| Log lines for the turn | about 90 | 23, ending "(the same 4 lines 15 more times)" and "Life: You 40 > 58" |

- **Order of triggers.** Forge asks for an order whenever simultaneous triggers have different triggering objects,
  even if they say the same thing. The bridge now answers by itself when every ability in the question has the same
  text, comes from cards of the same name and has no target. When they do differ (Soul Warden and Suture Priest,
  Karlov and Pridemate) the dialog gathers the ones that read the same into one row with a count (two rows instead of
  18), says that confirming is enough if the order makes no difference, and has "Don't ask again for these abilities"
  (Forge then reuses the order for the same set for the rest of the game).
- **Resolve all.** A button beside OK whenever more than one thing is on the stack and I have priority (also in the
  … menu). It is Forge's own "yield until the stack is empty": an opponent's spell or an attack stops it, and so does
  any question for me. With six or more on the stack Forge's 0.4 s pause per item is skipped.
- **"You may" triggers.** Soul's Attendant and Suture Priest ask each time. The Yes/No prompt now has "Always yes"
  (Forge's own per-ability setting, for this game); "Ask about optional abilities again" in the … menu undoes it.
  Six tokens with Suture Priest: 6 presses of Yes before, 1 press after.
- **Life totals.** 100 and 250 always fitted. At 1,000 my own name bar (210 points wide) lost the hand, library,
  graveyard and exile counts: the number took their room. Four digits are now drawn smaller and five smaller again,
  and the counts no longer shrink. Opponent panels were fine up to 99,999.
- **Log.** Repeats were only folded when exactly the same two lines came back; Forge's lines carry the id of the
  creature that entered, and life lines came in between. They are now compared as shown, up to eight different lines
  per run, life changes inside a run are folded into one line, and the count is written when the stack empties
  instead of at the next unrelated line.

Checked and found right, nothing changed:
- Lifelink: combat damage and the life gain happen together; Pridemate's and Sanguine Bond's triggers go on the stack
  afterwards and resolve once each (Nighthawk hits for 2: 38 / 42, then a counter and 2 more loss).
- Felidar Sovereign at 40 and Test of Endurance at 50 win at my upkeep; the game-over screen says "You won the game
  with Felidar Sovereign" and each opponent "lost because Felidar Sovereign won the game for you". At 39 nothing happens.

## How the AI plays the deck

From the twelve game logs. "T30" is the table turn.

**Plays the synergies**
- Soul Warden effects are cast on its first turns when it has them, and "may gain 1 life" was taken 107 times of 107.
- Flashback is used every time (Lingering Souls 3 of 3, Battle Screech 4 of 4), Lunarch Veteran's disturb twice.
- Karlov's exile was activated 43 times in 10 games, often on an opponent's turn, mostly on real threats (Blazing
  Archon, Avatar of Woe, Kalonian Hydra, commanders). A big Karlov attacks: 36, 32, 25, 22 and 20 damage in five games.
- Vault of the Archangel, Speaker of the Heavens and Heliod's lifelink are used. Board wipes were cast when they cost
  it little (Wrath of God for 6 creatures to 0; Austere Command modes that spared its own board).
- Felidar Sovereign won g105.

**Misplays**
- The win cards are cast as ordinary creatures. Felidar Sovereign went out below 40 life in 4 of 5 games (39, 35, 34,
  39) and was removed before it saw an upkeep at 40. Angel of Destiny was cast at 13 and 33 life, Test of Endurance at 30.
- Karlov's counters are spent the moment there are six, so Karlov is usually a 4/4. In g101 T24 a 22/22 Karlov (lethal
  commander damage) exiled three creatures instead of attacking. Some targets were small utility creatures.
- Sequencing: Soul Warden cast after the other creatures of the turn (g108 T49, g201 T64); Archangel of Thune and
  Elspeth after combat with the mana open before it, in a turn where the triggers would have made the attack lethal
  (g100 T57).
- Skullclamp never goes on a token (0 of 17 equips); it paid to re-equip the same Felidar Sovereign three times in a turn.
- Well of Lost Dreams was paid on 14 of 77 triggers, for X of 1–2. Dawn of Hope's draw on about 10 of 26.
- Secure the Wastes for X=1 and X=2. Unbreakable Formation only as a main-phase pump.
- Drain (Vito, Sanguine Bond) stays on one opponent until they are dead rather than the one closest to dying.
- g104: took 5 from Enchanter's Bane three upkeeps running rather than sacrifice Sanguine Bond; the third was lethal.
- Swords to Plowshares on a creature whose controller was about to be attacked for lethal gave them the 5 life they
  survived on (g100 T57).

**Not the AI**
- g106 was stuck on two lands for six turns; g104 and g107 never drew a lifegain source; g109 was at 59 life when a
  burn spell cleared its board and 17 attackers followed.

All of the misplays are in Forge's AI.

## After `patches/forge-ai-lifegain.patch`

Two of them are patched (the README's patch table has the rules):
- a "win at N life" card stays in hand until the life is there; a creature only while the life is within 10 of it;
- +1/+1 counters are not paid from a creature while more of its own counter triggers are on the stack, or when it can
  kill an opponent with one hit and could not afterwards.

The twelve games were played again with the same seeds (`build/deck_games/lifegain-patched/`). They diverge from the
first changed decision, so the rows are a check that the misplays are gone, not a measure of strength.

| | Before | After |
|---|---|---|
| Felidar Sovereign cast at 30–39 life | 4 (39, 35, 34, 39) | 0 |
| Felidar Sovereign casts, life at the time | 39, 79, 35, 34, 39 | 46, 41; and 9, 12, 18 as a body |
| Test of Endurance cast below 50 | 1 (at 30) | 0 (never cast) |
| Karlov's exile activated | 43 times | 35 times |
| Wins | 7 of 12 (1 by Felidar Sovereign) | 9 of 12 (none by a win card) |

Felidar Sovereign cast at 46 (g105) and 41 (g201) did not win either: it was dealt with before the upkeep both times.
On a fixed board the AI holds it at 39, casts it at 40 and at 25, holds Test of Endurance at 49, and a 22/22 Karlov
facing a player at 20 life keeps its counters and attacks for 22 (`bridge/lifegain_test.py`, `ai_win_cards` and
`ai_karlov`).

Still open: everything else in the list above (Skullclamp on tokens, Well of Lost Dreams, sequencing of Soul Wardens,
drain targets, Angel of Destiny cast far below the 55 life it needs), and Karlov below lethal size still spends at six.
