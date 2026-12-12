# Poison, mill and Maze's End decks: test notes (2026-12-08)

Three decks, built at bracket 3 with no Game Changers, every card looked up on Scryfall on the day:

| Deck | Commander | How it wins | Known combos (Commander Spellbook) |
|---|---|---|---|
| `Ixhel Poison [B3]` | Ixhel, Scion of Atraxa (WBG) | ten poison counters: 23 infect and toxic creatures with the commander, 11 proliferate cards | none |
| `Phenax Mill [B3]` | Phenax, God of Deception (UB) | empty libraries: high-toughness bodies, mill engines and spells | three-card only (Phenax + Consuming Aberration or Sewer Nemesis + a big mill spell); Bruvac was left out because he makes four two-card ones |
| `Kenrith Maze's End [B3]` | Kenrith, the Returned King (WUBRG) | Maze's End with 24 Gates; Door to Nothingness as the second way | Maze's End + Reshape the Earth (twelve mana) |

Each played 8 all-AI games (seeds 300–307, seat 1) and 2 games with the app's human passing in seat 1 and the deck in
seat 2 (seeds 400–401), against random precons. Results and logs: `build/deck_games/poison`, `mill`, `mazesend`.
No game stalled on a question. One mill game (g305) hit the runner's 40-minute limit on table turn 25: an opponent's
Sliver precon made token copies of Taunting Sliver and the AI ran into its own thinking limit on every trigger
(78 timeouts, about 40 s each). Tabled for triage; it is not the mill deck's doing.

| Deck | Games finished | Wins | By its theme | Opponents put out by the theme |
|---|---|---|---|---|
| Poison | 10 | 3 (2 of 8 AI, 1 of 2 pass) | all 3 put at least one player out by poison | 7 players by ten poison counters, in 5 games |
| Mill | 9 | 5 (3 of 7 AI, 2 of 2 pass) | all 5 emptied at least one library; g307 all three | 8 players by an empty library, in 6 games |
| Maze's End | 10 | 5 (5 of 8 AI, 0 of 2 pass) | 3 by Maze's End, 1 with Door to Nothingness on the last-but-one opponent | — |

## What was wrong in the app, and what changed

Checked on fixed boards through the bridge (`bridge/losses_test.py`, 40 checks) and in the app
(pictures in `build/shots/losses/`; `before-1-…` is the name bar as it was).

| | Before | After |
|---|---|---|
| Poison in a name bar | "7 Poison" in small red text, the same at 1 and at 9 | a chip, "☠ 3 poison"; from seven on filled in and counted against ten, "☠ 8/10 poison", the way commander damage is from 15 |
| Library count | grey "3", the same as "30" | yellow from ten cards, red from three, with a warning icon |
| Empty library | grey "0" | a line of its own, "NO LIBRARY · out at next draw" |
| `poison` tag | the deck's proliferate cards had none | in a deck that gives poison, its proliferate cards carry the tag (46 cards in the Ixhel deck; the Atraxa planeswalker deck is unchanged) |

Checked and found right, nothing changed:
- Infect damage to a creature is a -1/-1 counter and no damage ("1 -1/-1" on the tile, 3/3 shown as 2/2); to a player it
  is poison and no life. Toxic gives both. The log says "(As -1/-1 Counters)" and "(as poison counters)".
- Proliferate asks with a prompt that offers only the players who have counters; I can choose opponents and leave
  myself out.
- The tenth counter puts the player out at once: "OUT · poison" in the name bar, "… got ten poison counters."
- An empty library does not lose by itself. The player goes out at their own next draw ("OUT · empty library",
  "You had to draw from an empty library." on the knocked-out screen), and the others play on.
- Maze's End: the game-over screen says "… won the game with Maze's End." and, for each other player, "… lost because
  Maze's End won the game for …"; the name bars say "OUT · Maze's End won".
- Door to Nothingness: the knocked-out screen says "You lost the game to Door to Nothingness.", the name bar
  "OUT · Door to Nothingness", and the game goes on for the other three. Used by me it asks for the target, the ten
  mana (Auto pays it) and the sacrifice, in that order.

Not changed, for later: the knocked-out screen names the card but not whose it was ("Estrid's Door to Nothingness"
would need the controller from the bridge); after a board setup the turn strip says "Turn 1" until the next turn starts.

## How the AI plays the decks

From the game logs, counted unless marked. "T30" is the table turn. Everything in this section is Forge's AI;
nothing here was changed.

### Poison

**Plays the theme**
- Stays on one opponent once their poison is high (g300 T45 and T47 all-in on the player at 3, then 8).
- Proliferate resolved 11 times; 9 added a counter to every poisoned opponent, never to itself. Two kills were finished
  by proliferate (g300 T49 Contagion Clasp at 9; g304 T56 Infectious Inquiry, then Drown in Ichor, at 8).
- Ixhel's exiled cards are played: 16 spells and 2 lands in 6 games. Skithiryx attacks with haste the turn it arrives;
  Inkmoth Nexus was animated for the lethal swing (g303 T43).

**Misplays**
- Leaves poison lethal on the table: Mite tokens, which cannot block, stayed home with an opponent at 7 poison and two
  or three blockers (g307 T25 and T29, six then seven Mites; also g304 T40, g303 T38 and T41). The kill came 8 turns later.
- Tyrranax Rex (toxic 4, haste) not sent at a player on 8 poison (g304 T52).
- No split attack: 22 attackers at a player who needed 3 more, none at the other (g307 T33); the deck died 4 turns later.
- Hardly blocks: 17 blocks against 79 unblocked attackers; g302 T26 five untapped creatures, none blocked, 11 taken.
- Heroic Intervention cast in the middle of combat with nothing to answer, twice (g302 T26, g305 T22).
- Karn's Bastion never activated; Contagion Clasp's ability once in 11 turns. The mana went elsewhere every turn.
- Attacks planeswalkers with its poison creatures (g307 T17, g303 T35, g304 T28 and T36).
- Grafted Exoskeleton went onto Tyrranax Rex, which already has toxic 4. Skullclamp was used on its own Plague Stinger.

**Opponents** do not treat poison as a threat: their attacks at the deck match an even pick among living players
whatever their own poison count (0 poison: 12 of 35; 1–3: 16 of 34; 4 or more: 5 of 11).

### Mill

**Plays the theme**
- Phenax's tap-to-mill was used 39 times, always in the end step of the player before its own turn, never in its own
  main phase, never on itself and never on a player already out.
- Stays on one library until it is gone, then the next (g307 emptied all three).
- Maddening Cacophony kicked for 44 cards from each opponent (g307 T17); Traumatize at the largest library.

**Misplays**
- Maddening Cacophony unkicked with the mana for the kicker spent on smaller spells the same turn (g306 T18).
- Phenax attacks instead of milling, 6 times; each costs the 7 cards, and in g303 T32 a tapped Phenax was removed.
- Mind Grind cast for X = 0 with seven lands (g302 T32).
- No block at lethal with an untapped 3/7 (g304 T38; the attacker's evasion was not checked). 13 blocks in 79 attacks.
- Court of Cunning aimed at one player each upkeep although it may take any number (g302, 3 triggers).
- Jace, Memory Adept: +1 (mill 1) rather than 0 (mill 10) the turn before he died (g303 T32).
- Counterspells on small spells (Sword of Hours, g303 T49).
- Never cast in 7 games: Rise of the Dark Realms (discarded to Sphinx's Tutelage once), Syr Konrad, Psychic Corrosion,
  Drowned Secrets, Mind Funeral. Nephalia Drownyard sat unused all of g300.

**Opponents** do not react to a shrinking library (25 of 90 attacks at the deck), and graveyard decks are fed:
Szarekh reused five milled cards (g306), Ghired embalmed a milled Angel of Sanctions for the last 3 damage (g301 T25).
Two opponents copied Phenax and milled with him at the right time.

**Engine notes**: Sewer Nemesis's "choose a player" throws in the AI's look-ahead copy (5 rollouts lost in g307).
Mind Grind resolved for X = 0 although its script asks for at least 1. Mills that reveal until a land (Mind Grind,
Consuming Aberration, Mirko Vosk) write no log line per card.

### Maze's End

**Plays the theme**
- All 5 activations fetched a Gate with a new name, and Maze's End was replayed at the first chance.
- Extra land drops were used on 31 of 121 turns. Gates Ablaze killed 6 and 4 creatures and none of its own.
- Door to Nothingness went at the right player in g303 T49 (34 life; the one on 3 life got the attack).

**Misplays**
- **Does not take the win.** On 8 of its own turns it had Maze's End untapped and nine or more differently named
  Gates and did not activate (g302 T29, T33, T37, T41, T45; g300 T60, T63; g306 T36). In 7 of them Maze's End was
  tapped for mana, mostly for Kenrith's abilities; in g302 its life went from 34 to 1 before it won on T49.
  Forge's own rule for the card (`SpecialCardAi.MazesEnd`) only approves the end step before its own turn and never
  looks at the Gate count; on a fixed board that rule does fire (`losses_test.py`, `mazes_end_theirs`), in the
  games it never did, and the 5 real activations came in its main phase.
- Tutors that can find any land fetched Maze's End in 3 of 19 cases while it was not in play (Expedition Map for
  Command Tower, g300 T47). With 13 or more Gates and no Maze's End, g307 used six such tutors for other lands.
- "Basic land or Gate" tutors take a basic: 6 of 6 (Open the Gates, District Guide, Gatecreeper Vine).
- Kenrith's lifegain: 0 of 127 activations (79 counters, 22 draws, 15 reanimations, 11 haste). In g401 T33 at 5 life
  one activation would have survived the drain it died to.
- Kenrith attacks and leaves no blocker the turn before a lethal swing (g304 T35, g400 T29).
- Door to Nothingness is only ever aimed at the opponent Forge rates strongest; if that one cannot be targeted
  (Leyline of Sanctity) it is not used at all (`GameLossAi`; seen on a fixed board, not in the games).
- Never cast in 10 games: Guild Summit, Constant Mists, Counterspell, Life from the Loam, Splendid Reclamation.

**Opponents** do not see Gates as a threat: 16 of 112 attacks went at the deck in the AI games, 5 of 11 at ten or more
Gates. Nothing ever targeted Maze's End; it was lost once, to a Ruination that took every nonbasic land (g301 T15).

## For triage (all in Forge, none touched)

1. Maze's End: the AI does not activate when the activation wins.
2. Poison: creatures that cannot block stay home when their attack is lethal poison.
3. Any-land tutors do not look for the deck's win land; "basic or Gate" tutors take basics.
4. Maddening Cacophony unkicked, Mind Grind for 0.
5. Door to Nothingness has one possible target in the AI's eyes.
6. Kenrith's lifegain is never used.
7. Sewer Nemesis breaks the look-ahead copy.
8. The Sliver token-copy turn that runs the AI into its time limit on every trigger (mill g305).
9. Opponents ignore poison counts, library sizes and Gate counts when choosing whom to attack.
