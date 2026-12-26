# Demonstrate

Commander, one human against three AI opponents, as a native macOS app; and booster draft, with a three-round
tournament against seven AI drafters (see "Booster draft").
The rules, the full card pool and the AI come from [Forge](https://github.com/Card-Forge/forge),
which runs as a hidden child process; everything you see is SwiftUI.

## Run

```bash
./run.sh
```

The app opens on its **main menu**: the game's name on the left, and on the right a pane with **Play**, **Stats**,
**Manage** and **Settings**. A row opens its page in the same pane; **Back**, at the pane's top left (or Escape), goes
up again. The engine takes 10–15 seconds to load the card pool, and the rows that need it wait for that.

- **Play:** **Commander Quickplay** starts a game at once with a random precon in every seat, at the difficulty and
  pile-on last set (Hard opponents get one of the strongest precons, see "Difficulty"). **Draft Quickplay** starts a booster draft of a random set, among those Forge has pick rankings
  for. **Commander** and **Draft** open a page to set the game up first.
- **Stats:** games played and won, by mode, by the AI's difficulty, by your Commander decks and by the AI's
  commanders, how your losses came, and the latest games (see "Stats").
- **Manage:** **Decks** (import, rename, re-import and delete your Commander decks), **Cubes** (import and delete
  draft sets of your own) and **Playmats** (add, use and delete pictures of your own).
- **Settings:** card style, card pictures, the playmat and its strength, animations, emotes and keyword icons. The
  same settings are under Demonstrate > Settings (⌘,).

After a game the menu is on the page the game was started from.

### Stats

Every game is written down once, when it ends, or when you leave a game you are already out of. A game that never
got that far (the app quit, the engine restarted) isn't counted. The record says the mode, the difficulty, the turn
it ended on, how it went for you and, for each player, the commander, the deck where the app knows its name, and
why they were out. It is a JSON file, `~/Library/Application Support/Demonstrate/stats.json` (`Stats.swift`). **Clear
Stats…** moves it to the Trash. A run with a test hook keeps its record in memory only; `DEMONSTRATE_STATS=<file>`
reads and writes that file instead.

### The game's summary

When a game is over, or when you are out of it, the screen that says so also sums the game up for your deck
(`GameSummary.swift`):

- **Tiles:** your turns, your final life, mana spent, spells cast, cards never played.
- **Life over the game:** every player's life at the end of each turn; the heavy line is yours.
- **Mana spent on your turns, against your lands:** one bar a turn, then the spells by kind (creatures, instants,
  sorceries, artifacts, enchantments, planeswalkers) with the mana that went into each kind.
- **Commander:** how often you cast it and the commander damage it dealt to each opponent; the commander damage you took.
- **In hand and never played:** cards that were in your hand and never reached the stack or the battlefield.
- **Damage you took:** by opponent, and the cards that dealt most of it.
- **Biggest swings:** the largest changes of any player's life within one turn.

Every game's summary is saved once, as `~/Library/Application Support/Demonstrate/summaries/<date and time> <deck>.json`
with a page of the same name beside it (`.html`: the table, a life chart, the mana and spells turn by turn, the
cards never played with the turn they came to hand, the damage in both directions). **Open the full summary** and
**Show in Finder** under the summary go there. The JSON is what a later report across games would read; nothing
adds games up yet.

How it counts. A spell is an item of yours on the stack that is not an ability; its mana is the card's cost, plus
commander tax, plus X where the game log says what X was. Mana paid into abilities is not counted, and a cost
reduced or paid another way still counts in full. Lands are those in play at the end of each of your turns. Damage
is read from the game log's damage lines, so life lost to anything that is not damage shows in the life chart and
not under Damage.

### Reporting a problem

**Report a problem…** saves the game you are in as a folder a chat can work from. It is in the … menu beside the
prompt's buttons, in the Game menu (⇧⌘R), and on the screens that end a game: Game over, You are out of the game,
and The game engine hit an error. It asks what happened, then writes
`~/Library/Application Support/Demonstrate/reports/<date and time>/` and shows it in the Finder:

| File | What it is |
|---|---|
| `report.json` | the game's seed, the four decks, the difficulty and pile-on, the app's version (its commit), the turn, phase and prompt, the start message as it was sent, and your note |
| `note.txt` | your note |
| `game.log` | the whole game log, in the format of `bridge/deck_games.py`'s logs, with its `TABLE`, `BOARD` and `POOL` lines |
| `state.json` | the last state the app got from the engine |
| `bridge.log` | the engine's log (`engine/bridge.log`) |
| `window.png` | the window as it was when you pressed the button |
| `decks/` | a copy of each deck, `<seat> <name>.dck`, seat 0 yours |

Nothing is written anywhere else, and nothing is sent anywhere. It works the same from the standalone app. Every
game the app starts has a seed of its own for this, drawn when it starts (`GameJournal.swift`).

#### Replaying a report

```bash
python3 -I -u bridge/report_replay.py latest            # or a report's folder
python3 -I -u bridge/report_replay.py latest --info     # only what the report says
python3 -I -u bridge/report_replay.py latest --board    # its last board, for the "setup" hook
```

- **A seeded replay.** The script sends the report's own start message (seed, difficulty, pile-on, Planechase) with
  the decks read from the report's copies, plays the human seat by passing, stops after the report's turn
  (`--turns N` for another), and leaves `replay.log` and `replay.stderr` in `build/report_replay/<report>/`. The deal
  is the game's: the script checks the opening hand against the report's and says so. From the player's first play
  on it is the same deal and another game, and an AI decision cut short by its thinking limit can also part the
  two. To follow the reported game further, play the player's moves from `game.log` through the bridge as the tests
  do (`combat_test.Bridge`), starting from the report's `start`.
- **A fixed board.** `--board` prints the last state as a `setup` message (the hook the board tests use, see "Test
  hooks"): life, battlefield with tapped permanents and counters, the hands the report could see, graveyards, exile
  and commanders, the turn and whose it is, with the report's seed and pile-on. What it cannot carry over (tokens,
  attachments, the stack, the libraries) is listed on stderr. Send it to a game that has started and is waiting
  for the player, as `bridge/report_test.py board` does, and add what was left out by hand.

**Play > Commander** picks a deck for you and for each opponent.
Each menu has three groups: **My decks** (decks you imported), **Test decks** (the edge-case decks in `decks/`)
and **Precons** (Forge's bundled Commander precons). Any deck can go in any seat, an AI's included.

Two settings under the seats apply to all three opponents and are remembered between launches:

- **Difficulty** sets how far the opponents look ahead. **Easy** plays by Forge's rules of thumb alone, **Normal**
  tries out its main options (the look-ahead sized by Forge's Default profile, plus the search over attacks and the
  broad search for abilities to use that Hard has), **Hard** tries out the most lines, your next turn included
  (Forge's desktop maximum, what every game had before the picker). In one-on-one AI games on bracket 3 decks, Normal
  won 62% against Easy and Hard 66%; Normal and Hard came out level with each other, Normal at under half the time a
  turn (`docs/difficulty-plan.md`). Forge's own profiles (Default, Hard, Hardest) made no measurable difference, so
  the picker does not use them.
  On Hard, opponents left on "Random precon" draw from the strongest quarter of the precons (46 of 184,
  `bridge/data/strong-precons.txt`, rated by `lab/precon_strength.py` from the lab's one-on-one games): the deck decides
  more games than any setting of the AI. Decks you pick stay as picked, and your own random deck comes from all of them.
- **Pile-on** sets how strongly attacks lean toward the player closest to losing, you included, from Off to Double
  (100% is standard). It weighs `TableRead`'s reach term (`docs/ai-skill-todo.md`, S3a). In ordinary precon games
  the standard sends about two attacks in three at the player closest to losing, against about half with it off.

### A standalone app

```bash
./make_app.sh
```

builds `build/Demonstrate.app` (about 550 MB, a minute and a half): the app with its own Java runtime, the bridge,
Forge's jars and card data (without Adventure mode and the music) and the test decks. It runs from anywhere, so it can
go in `/Applications`, and needs neither this folder nor `./run.sh`. Everything it writes (Forge's preferences and
card cache, decks you import, the engine's log, your reports and game summaries) goes to `~/Library/Application Support/Demonstrate`; the first build
on a Mac copies the decks already imported with `./run.sh` there. Its settings (lobby seats, difficulty, pile-on,
stops) are its own, apart from `./run.sh`'s. It is signed for this Mac only (ad hoc); another Mac would need it
signed with a developer ID and notarized. It is a copy: rebuild it after changing the app, the bridge or Forge.

### Importing a deck

**Import Deck…** under Manage > Decks takes a decklist pasted in, opened from a file or dropped on the text box. It reads plain
text (`1 Sol Ring`, `1x Sol Ring`), Moxfield and Archidekt exports, MTGO and Arena lists and Forge `.dck` files. Set
codes, collector numbers, foil and etched markers (`*F*`, `*E*`, `(F)`) and Archidekt's categories and tags are
allowed. Split cards and double-faced cards can be written with `//` or a single `/`, or by either face's name. Each card line goes
through Forge's own parser (`DeckRecognizer`); a printing Forge does not have (a new set code) falls back to the card
by its name.

The commander comes from the list when the list says: a `Commander` heading (Arena, Moxfield),
`[Commander{top}]` (Archidekt), `*CMDR*`, `CM:`, MTGO's sideboard, or a block of one or two commanders after a blank
line. Otherwise you pick it from the cards in the deck that can lead it, plus a second one when the pair is allowed:
Partner, "Partner with", Friends forever, a Background, or Doctor's companion. A companion goes under a `Companion`
heading or in the sideboard. Other sideboard and maybeboard cards are left out.

The checks update as you type:

- **Errors** (no saving): names Forge does not know, with close names to click (new cards Forge does not have yet are
  the usual reason), and no commander.
- **Warnings** (the deck saves; unfinished decks are fine to test):
  - a count other than 100 with the commander;
  - more than one copy of a card, except basic lands and "any number" cards;
  - cards outside the commander's color identity;
  - cards banned in Commander (`res/formats/Casual/Commander.txt`);
  - the Game Changers (`res/lists/gamechangers.txt`). Both lists are as of Forge's build of Dec 6 2026.
- **Information:** the card tags the lobby shows (see "Card tags"), the cards Forge marks as ones its AI can't play
  well (`AI:RemoveDeck`, which only matters when an AI plays the deck), the companion, and anything left out or skipped.

Saved decks are `.dck` files in `engine/user/decks/commander/`, Forge's own folder for Commander decks. It is
git-ignored and no rebuild touches it, so the decks outlive both. They are listed under Play > Commander at once; no restart
is needed. Saving under a name that is taken replaces that deck, and the sheet first shows the cards added and removed.

**My Decks…** shows each imported deck's list and checks. From there you can rename a deck, re-import it (paste the
new version; the name is kept), show it in Finder, or delete it. Deleting moves the file to the Trash.

## Layout

| Path | What it is |
|---|---|
| `app/` | The SwiftUI app (Swift package, `swift build`). |
| `bridge/` | ~1,400 lines of Java that run Forge headless and speak JSON lines on stdin/stdout. `bridge/build.sh` compiles it. |
| `bridge/full_game.py` | Plays one whole game with random precons and a human who only passes; used to look for AI look-ahead failures in the engine log. |
| `bridge/deck_games.py` | Plays N whole games with chosen decks, all AI or with a human who only passes, and reports how each one ended. See "Testing decks". |
| `decks/` | The edge-case test decks, as Forge `.dck` files. The lobby lists them under "Test decks". |
| `engine/user/decks/commander/` | Decks imported in the lobby ("My decks"); not in git. |
| `bridge/report_replay.py` | Plays the game of a report again on its seed, or prints its last board. See "Replaying a report". |
| `bridge/smoke.py` | Plays a whole game through the bridge with a scripted player. `SMOKE_PLAY=1` makes it cast spells. |
| `engine/` | Forge's working folder: `res` links to Forge's card data; preferences, cache and `bridge.log` live here. |
| `vendor/forge/` | Forge source checkout (GPL-3). |
| `tools/` | Project-local JDK 17, Maven and Maven repository. Nothing is installed system-wide. |
| `lab/` | The AI lab: plays AI-only games to measure and compare AI strength (see "AI lab"). |

## How the pieces talk

Forge separates its engine from its front ends behind two interfaces. The bridge implements both:

- `HeadlessGui` stands in for the platform layer (`IGuiBase`).
- `BridgeGui` is the per-match GUI (`IGuiGame`). It sends the app a `state` snapshot (the board
  as the human may see it, plus the current prompt and which cards are clickable) and `ask`
  messages for blocking questions (choose, confirm, order, distribute damage).

The app answers with `ok`, `cancel`, `card`, `player`, `stack`, `mana` and `answer` messages.
The protocol is documented at the top of `bridge/src/demonstrate/bridge/Main.java`.

Booster draft (`Draft.java`, see `docs/draft-mode-plan.md`) has its own messages, documented at the top
of that file: `draftSets` lists the 192 sets Forge has boosters for and its 96 cubes, `draftStart` opens the packs
(seeded or not), `draftPick` takes a card, and the bridge answers with the next `draftPack` or, after the last pick,
`draftDone` with your pool and the seven AI drafters' 40-card decks; `draftSuggest` and `draftSave` build and save your
deck, and `start` with `"draft": {"name", "opponent"}` plays it against an AI drafter, one on one. `draftList` and
`draftOpen` list the saved drafts and open one again. The tournament (`Tournament.java`) answers `draftTournament`
with `draftStandings`, which it also sends by itself when a tournament game (`"draft": {"name", "tournament": true}`)
ends. Forge does the drafting, the AI's picks and its decks; the finished draft is saved as Forge saves one, in
`engine/user/decks/draft/`, with the tournament beside it in that draft's `demonstrate.json`.

## Setting up a fresh clone

`tools/`, `vendor/` and all build output are not in the repository. To recreate them:

1. Unpack a JDK 17 (Temurin) to `tools/jdk` and Maven 3.9 to `tools/maven`.
2. Clone Forge into `vendor/forge` (`https://github.com/Card-Forge/forge`); this project was built against commit
   `71f1d26221218f88270a59de611bb846335119cb`.
3. Apply this project's Forge patches, from `vendor/forge`: `git apply ../../patches/*.patch`
   (see "Forge patches").
4. Build Forge with the command under "Rebuilding Forge".
5. Write the classpath the bridge compiles against, from `vendor/forge`:
   `mvn -Dmaven.repo.local=../../tools/m2 -pl forge-gui -am org.apache.maven.plugins:maven-dependency-plugin:3.8.1:build-classpath -Dmdep.includeScope=runtime -Dmdep.outputFile=../../bridge/build/forge.classpath`
   (same `JAVA_HOME` and `mvn` as the build command).
6. `./run.sh`

## Forge patches

`vendor/forge` is upstream Forge at the commit above plus the patches in `patches/`:

| Patch | Why |
|---|---|
| `forge-ai-lookahead.patch` | The AI copies the game before each look-ahead. The copy threw, and the look-ahead was lost for as long as the situation lasted (often the rest of the game), on: a commander melded into another permanent (Bruna into Brisela); an effect card that had left the command zone (the monarch after it changed hands); a card that remembers an earlier object of a card that has since moved; a card left behind by a player who is out of the game. The copy now skips what it cannot find. A simulated turn also stops instead of throwing when something on the stack will not resolve. A spell cast without paying its mana cost (from exile with Prosper, Tome-Bound) was missing from the copied stack, so a counterspell aimed at it could not be simulated; it is now rebuilt on the copy. Outside the look-ahead: a "you may" trigger that copies its own card (Ondu Spiritdancer while everything is an enchantment) looped for ever, because each token's trigger is a new one to the count of `forge-engine.patch`; triggers are now also counted by their text, along the chain in which each sets off the next (`MagicStack.java`, A18); in the copy of the game, rad counters made a Radiation effect with no original, which threw and lost the look-ahead (A20); an ability that costs "remove counters of any kind" (Moxite Refinery) threw a NullPointerException in the AI's cost check, which threw away everything the AI was considering for that priority; the AI now leaves such abilities alone. The same loss of a whole priority happened when the AI judged an ability that turns a creature face down (the Cybermen of Death in Heaven): the nameless face-down copy was looked up in the card database, which threw ArrayIndexOutOfBoundsException; a card with no name now simply has no printed card. A card that remembers a player who has since lost (seen as "Couldn't map You") failed the copy the same way; such a player is skipped. In the attack declaration: when the AI's attack left out a creature that has to attack (goaded, Thantis the Warweaver) or sent it at the wrong player, Forge replaced the whole attack by the forced attackers alone. It now adds the forced attackers to the attack the AI chose and only falls back to them alone when the two cannot go together; the engine log says "AI Attack declaration repaired" for the first and "invalid" for the second, and `deck_games.py` counts them apart. The cause of most repairs was the look-ahead itself: of the attacks it compares, only the one from the fixed rules kept to goad and "attacks each combat"; the fix is in `forge-engine.patch`, and a repair made in a copy of the game now says so. A token copy of a card whose keyword names one of the card's own abilities (Sewer Nemesis, "as this enters, choose a player") could not be built in the copy, and every look-ahead was lost while the token was in play; such a token now starts empty and is filled from the original. The stack counts a "you may" trigger that comes back with nothing else happening in between (see `forge-engine.patch`). The three places where the rules of `forge-ai-wins.patch` are asked are in `AiController.java`, so they are here: the play that wins on the spot is taken before anything else is weighed, and a play that throws the game away is refused both by the fixed rules and as a candidate of the look-ahead. For `forge-ai-defence.patch`, also in `AiController.java`: the look-ahead no longer adds a spell that protects all the AI's permanents until end of turn (Heroic Intervention) when the fixed rules see nothing to answer; an attack that kills a player is declared as the fixed rules built it, not thinned by the rollouts; and the play that keeps the AI alive (`SpecialCardAi.Survival`) is asked for right after the play that wins. Phase 8: a spell cast another way than from its card's own text (from exile with Stolen Strategy, with flashback) was left off the copied stack, and a response aimed at it failed the whole look-ahead with "Couldn't map"; the copy now takes the card's own spell of the same effect. The copy gets the damage sources of the turn (see `forge-ai-cards.patch`). The land drop is a land whose own ability wins the game before any other (Maze's End, back in hand after each activation, stayed there while a Swamp was played). After it comes a land that win counts and is not in play under that name yet (`TableRead.landDropForWin`: a Gate with a new name before a basic). After the attack is built, `AiAttackController.meetPlayerRequirements` is asked (see `forge-engine.patch`), and a repaired declaration says in the engine log which stage left the creature out when `ATTACK_TRACE` is set. |
| `forge-engine.patch` | Engine bugs from `docs/open-bugs.md` (A1 to A6, A17, A19), in files no other patch owns; `bridge/engine_test.py` has a fixed board for each. Two "you may" triggers that set each other off (two Enduring Scalelords, one of them a token copy) went round for ever, because the AI said yes every time and Forge's repeat guard only counts mandatory triggers: the AI now says no once the same trigger has come back more than ten times in a row (about ten), so the loop is used and then ends (no draw; for a human, "Always yes" is held back after ten repeats and the question is asked again, in the bridge). Guardian Archon's "protection from the chosen player" reached the AI's pump check with its placeholder for the player still in it and threw a NumberFormatException in every block check, which cost the AI that decision: the AI fills the player in as the effect would, and an unfilled placeholder matches nobody instead of throwing. The look-ahead's attack sets (no attack, everything, one fewer, one more) ignored creatures that have to attack, and when the rollouts preferred one of those the declaration was illegal and had to be repaired, 30 to 140 times a game: a set may now break no more attack requirements than the fixed rules' attack does, and forced attackers are never the ones taken out. The fixed rules had a gap of their own: they only look at creatures that can attack the one defender they chose, so a creature that had to attack somebody else was left out; those are now sent where their requirement points. (What is left, in the look-ahead's copies of the game, are declarations cut short by a rollout's time limit, which is what the repair is for.) Mind Grind was cast for X = 0 although its cost says X can't be 0: a play that arrives with an X below the minimum of its cost is sized again from the mana there is, or not made. A board of Slivers ran the AI into its time limit at every priority (78 times in one turn, about 40 s each), for two reasons. With Hatchery Sliver in play ("each Sliver spell you cast has replicate"), listing what the AI can cast ran two full recalculations of all static abilities for every spell in hand, several times per priority: that is now skipped when the static only adds a keyword that is no way of casting a spell (replicate, cascade, convoke, ...). And on every state check the ability layer tested each pair of static abilities for dependency by applying one and looking at the other: two abilities that only hand out abilities to cards picked by type and controller ("Sliver creatures you control have flying") cannot depend on each other and are no longer tested. For `forge-ai-wins.patch`, in the two files this patch owns: the attack code worked out "can I kill a player with this attack" for one opponent only, the one it had picked beforehand by the size of their board, so Tyrranax Rex went at a player with no poison while another stood at 8, and six Mites that can't block stayed home beside a player at 7: when that opponent can't be killed the others are now looked at, the one closest to going first. An attack that kills sent every creature at that one player (22 at a player who needed three more counters): what the kill does not need, less one creature as a margin, now goes at another opponent it kills as well; with no second kill nothing changes. A sacrifice the AI pays as a cost takes Abyssal Persecutor first while an opponent is at 0 or less, and never a Treasure kept for Revel in Riches. "Deals damage to its controller unless that player sacrifices it" (Enchanter's Bane) is answered with the sacrifice when the damage would kill or leave three life or less. For `forge-ai-defence.patch`, in `AiAttackController.java`: an attack that kills one opponent used to send everything; when the other opponents' attacks before the AI's next turn would then kill it or leave it in serious danger, what the kill does not need stays home, weakest attackers first, until it is safe. And while a planeswalker's emblem is all that keeps the AI in the game, only creatures that can attack and still block (vigilance) leave home. Phase 8, A13: with a Havengul Lich in play and another in a graveyard, "can I cast a card with this" asked the graveyard Lich's ability, which asked the same question back, until the stack overflowed; `targetPlayableSpellCard` no longer asks abilities of cards that are not in play, and never the same card twice at once. A4, the last real repairs: a creature that has to attack one named player (an encore token) was sent at the defender chosen for the rest of the attack, and "each opponent must attack with at least one creature" (Seeker of Slaanesh) is a requirement on the player that the attack code never read, so the AI declared nothing and the repair sent everything; the token goes where its requirement points, and one creature, the one that loses least, meets the player's requirement. `PlayerControllerAi.playWithRollback` asks `LastWord` (see `forge-ai-cards.patch`). `PlayAi.getPlayableCards`: a "cast a card" ability that names the cards (`Valid`) but no zone, such as The Face of Boe's "a spell with suspend from your hand", left the AI's list of cards null, and every look at the ability threw; it takes the hand, as the effect does (`remaining_test.py face_of_boe`). |
| `forge-ai-altwin.patch` | Two AI misplays with "you win the game" cards, seen in the test games of `decks/alt-win-notes.md`. The AI spent Treasures as mana while it controlled Revel in Riches, so it never held ten: it now keeps as many Treasures as such a card asks for (any beyond that may be spent), and every Treasure while a win-the-game Aura sits on one. It put Mechanized Production on a lone mana rock: the card's attach logic is now `MostCopies`, the artifact it already has the most copies of (a Treasure among four needs four upkeeps, a lone artifact seven). For `forge-ai-wins.patch`, in the files this patch owns: Treasures are also kept for a Revel in Riches that is still in hand, once there are seven of them and the lands can pay for it (before that they are the mana that gets it cast); Maze's End is not tapped for mana while its other ability would win; and "exile a permanent you control or a card from your hand or graveyard" (Lich's Mastery) takes the graveyard first and never a permanent that loses the game by leaving. For `forge-ai-defence.patch`, in `ComputerUtilMana.java`: the mana sources set aside for a lifegain ability (see there) pay for nothing else, with or without the look-ahead. Phase 8, in `AttachAi.java`: an equipment that draws when its creature dies and takes away toughness (Skullclamp) goes on the AI's cheapest creature token it kills, before any other target, while the library has six cards or more; Forge left out every creature the equipment would kill, so it never did. |
| `forge-ai-manapool.patch` | Three AI misplays with mana that carries over, seen in the test games of `decks/manapool-notes.md`. An ability that puts counters on its own card was refused with a chance of 10% per counter already there, so from the tenth counter on never: the AI stopped feeding Helix Pinnacle and died with 239 mana floating and 74 of the 100 counters. The rule no longer applies while the card itself waits for a number of those counters ("if there are 100 or more tower counters"), and X is no more than what is missing (X stops at 99, which had left it one short with mana over). A draw-X spell aimed at a hand already above its maximum size worked X out as the room left in hand, a negative number (Blue Sun's Zenith for X = -11): it is no longer cast then. An X spell that would be cast for X of 2 or less, by a player with six or more lands whose unspent mana is not lost (Kruphix, Upwelling), waits for a later turn. Phase 8: "you get {E}" (Aether Refinery's {T} ability) names a player, the counter rule looked for a card, found none and refused, so the fixed rules never activated it; counters for the AI itself are now taken. "You may draw" is declined when it would leave less than one card for the next draw step. |
| `forge-ai-lifegain.patch` | Two AI misplays with a lifegain deck, seen in the test games of `decks/lifegain-notes.md`. "At the beginning of your upkeep, if you have 40 or more life, you win the game" was cast like any other card: Felidar Sovereign at 39, 35, 34 and 39 life, and removed each time before an upkeep at 40. Such a card now stays in hand until the life is there; a creature only while the life is within 10 of it (further down it is cast for its body). Karlov of the Ghost Council spent its +1/+1 counters the moment it had six (a 22/22 Karlov exiled three creatures and did not attack): +1/+1 counters are no longer paid from a creature while more of its own counter triggers are on the stack, or when it can kill an opponent with one hit (their life, or 21 commander damage) and could not afterwards; that holds until it has attacked this turn, and gives way when the AI's own life is in danger from an attack. The two lines that keep the look-ahead from adding these plays back are in `AiController.java`, so they are in `forge-ai-lookahead.patch`. Angel of Destiny ("if you have at least 15 life more than your starting life total, each player this attacked loses the game") was cast at 13 and 33 life, where it only gives life to whoever the AI's creatures hit: it now waits until the life is within 15 of that number (40 in Commander). |
| `forge-ai-wins.patch` | AI misplays that lose a won game or throw the AI out, group C1 of `docs/open-bugs.md`; `bridge/wins_test.py` has a fixed board for each. The rules are in `SpecialCardAi.java` (`SureWin`, `WinGuard`, `MazesEnd`); where a rule had to be asked in a file another patch owns, that patch has the line. **Lich's Mastery**: the AI chose the Mastery itself for its "exile a permanent or a card" trigger and lost on the spot. **Transcendence** was cast beside a card that says "you can't lose the game", which ends in a trigger that never stops and a draw for the table: it now stays in hand then. **Maze's End**: Forge's rule only approved the end step before the AI's turn and never counted Gates, and the AI tapped Maze's End for mana; with nine differently named Gates out and a tenth name in the library the activation is now made the moment the AI has priority and can pay, before any other play, and Maze's End is no mana source meanwhile. **Abyssal Persecutor** ("your opponents can't lose the game") was never sacrificed: with an opponent at 0 or less life, or at ten poison, the cheapest ability or spell that can sacrifice it is played at once. **A library its own triggers would empty**: with twelve cards or fewer left, a spell is not cast when the draws it forces (its own, and those of triggers like Beast Whisperer and Guardian Project) are at least the cards left; a card that wins from an empty library (Laboratory Maniac) switches this off. Genesis Wave's X stops four cards short of the library. **Door to Nothingness** was aimed at the opponent with the most life and at nobody else: it now takes, of the opponents it can target and who can lose, the one with the most on the table. **Revel in Riches** in hand with ten Treasures out is cast before the lands go to anything else. Not changed: Angel's Grace (cast on a fixed board in both modes; see `docs/open-bugs.md`). For `forge-ai-defence.patch`, also in `SpecialCardAi.java` (`Survival`): at a fifth of the starting life or less (8 in Commander), in its own main phase, an ability of a permanent in play that costs only mana and gives the AI three or more life is activated before anything else is cast (Kenrith, the Returned King: 0 of 127 activations in the test games); with such a permanent still in hand it is cast when the mana covers both, and the lands for the ability are kept apart while it is paid for. Phase 8: Maze's End counts as winning with ten Gate names out whether or not a Gate is left in the library (after Reshape the Earth there was none, and the rule let go); with a spell in hand that brings the missing names from the library (Reshape the Earth) and other lands for that spell and the three mana of the activation, Maze's End is kept out of the mana, the end-step activation that would return it to hand is skipped, and the spell is cast first. "You can't lose" beside a loss at a life total is refused in both orders (Platinum Angel or Gideon's emblem with Transcendence already out), and a card is not cast outside the life total its script's `AICastPreference` names. A draw spell aimed at the AI itself counts as a forced draw once its target is chosen. |
| `forge-ai-defence.patch` | The AI doesn't defend itself, group C2 of `docs/open-bugs.md`; `bridge/defence_test.py` has a fixed board for each. In `AiBlockController.java` and `ComputerUtilCombat.java`, files no other patch owns. **Blocks.** Forge's blocker asks "is my life in danger" and only then trades or chump blocks; the answer came from a threshold of 4 life written for 20-life games, and from the one combat in front of it. The threshold now scales with the starting life (8 in Commander), and so does the price of a trade (the AI traded creatures only below about half of 20 life; at 40 it never did). With more opponents still to attack before the AI untaps, the blocker adds the worst single attack of those players, past the blockers it would have left, to the damage of this combat: it chump blocks now when this attack and that one together would kill it, and it takes a creature back out of a block it dies in when keeping it as a blocker for the next player is worth more. This last part only runs in the real combat of an AI player, not in the blocks other code predicts. **The card that keeps it in the game.** A permanent that says "you can't lose the game" (Platinum Angel) made the life check say "no danger", so the blocker treated it like any 4/4 and traded it away: it now only blocks where it survives, and never as a trade, a chump or one of a gang. The same for a planeswalker whose emblem is what keeps the AI in (Gideon of the Trials at 0 life or less): attackers aimed at that planeswalker are blocked first, chump blocks included, and (in `forge-engine.patch`) the blockers stay home on the AI's own turn. `AiCardMemory.java` has the new memory set for the lands kept for a lifegain ability (`forge-ai-wins.patch`). The parts in files other patches own are described there: the attack that leaves the AI dead on the way back, Kenrith's lifegain, Heroic Intervention cast with nothing to answer. Not changed: the two game positions that did not reproduce on a fixed board (see `docs/open-bugs.md`). |
| `forge-ai-table.patch` | The AI reads the table wrong, group C3 of `docs/open-bugs.md`; `bridge/table_test.py` has a fixed board for each. The new `TableRead.java` is the one place that says how the table stands, every number from 0 to 100: how close a player is to losing (life lost of the starting life, poison counters of ten, library cards missing below thirty, commander damage of 21; the furthest along counts), and how close to winning by a card, read from the card's own script (a trigger or ability that ends in "you win the game" and the number it waits for: differently named Gates for Maze's End, creatures named Biovisionary, Treasures for Revel in Riches, life for Felidar Sovereign). A deck that poisons or mills is as close to winning as its victims are to losing. The choices that depend on it ask there. **Whom to attack** (`AiAttackController.java`, in `forge-engine.patch`): the AI picked the opponent with the biggest board, with a bonus below 20 life; now two things are added on the scale of the biggest board at the table: how close the opponent is to winning (a player at 7 poison attacks the infect deck, one with eight cards left the mill deck, anybody the player with eight Gates), and how close this attack can bring them to losing (life, the AI's own commander's damage, poison if the AI has creatures that give it; halved when they have a blocker for every attacker, because since the defence patch a player low on life is predicted to chump block). A creature that gives poison is not sent at a planeswalker. **Whom to drain** (`LifeLoseAi.java`): "target opponent loses life" went at the first opponent in seat order; it goes at the one it puts out, otherwise the one closest to going. **Whom to mill** (`MillAi.java`): "any number of target players" took one player, now every opponent; a mill of one player takes the smallest library. **Removal that gives life** (`ChangeZoneAi.java`, in `forge-ai-altwin.patch`): Swords to Plowshares is not aimed at a creature of an opponent at 16 life or less, unless that creature is attacking the AI while its life is in danger. **What a clone copies** (`CloneAi.java`, `CopyPermanentAi.java`): the card whose copies win the game, before whatever is biggest; and a clone stays in hand while that card is in hand and not in play yet (asked in `PermanentAi.java`, in `forge-ai-lifegain.patch`). **What a tutor fetches** (`ChangeZoneAi.java`): a search of its own library takes the card that wins by counting permanents when it is neither in play nor in hand (Maze's End, by any tutor that finds a land), otherwise a permanent it counts that the AI does not have yet (a Gate with a new name, also when Maze's End is back in hand). Phase 8: `TableRead.feedsTheDying` is the same Swords to Plowshares rule asked with the targets chosen, for `LastWord` (the look-ahead had aimed it at a creature of a player at 10 life). Since S4 a removal spell goes at an opponent's card that is close to its own win before the biggest thing in play, and the look-ahead values such a card the same way (`TableRead.removalBonus`, asked from `ComputerUtilCard.java` in `forge-engine.patch` and from `GameStateEvaluator.java`). |
| `forge-ai-resources.patch` | The AI spends what it has badly, group C4 of `docs/open-bugs.md` and C2.6; `bridge/resources_test.py` has a fixed board for each. The rules are in the new `Resources.java`; where one had to be asked in a file another patch owns, that patch has the line. **Board wipes** (`DestroyAllAi.java`): a wipe of the whole table was judged against the first opponent in seat order alone, so with no creature there it stayed in hand whatever the other two had; every opponent's board counts now, and a wipe is due when the creatures against the AI could take half its life in one round and are worth more than twice its own. A wipe that is due is cast before anything else in the main phase (the look-ahead used to prefer card draw and mana rocks). **Commander tax**: a planeswalker commander is not cast again while one opponent's creatures, less one for each blocker the AI has, can take all the loyalty it would have after its first ability (Elminster was recast four times in one game and killed each time). **Kicker**: a spell is not cast without its kicker when the mana of a whole turn pays for the kicker and only this turn's other spells took it; with the mana there, the kicked spell is cast first (Maddening Cacophony for eight cards instead of half of each library). **X**: an X spell whose X is its size or count (not removal or a counterspell) waits when X is under three or under half of what a whole turn's mana gives, unless the AI's life is in danger or its hand is over the limit (Secure the Wastes for one and two Warriors). **Tutors**: an instant or sorcery that searches the AI's library for a nonland card waits until the lands are within two of what the card it will take costs, within one when the card goes on top of the library (Mystical Tutor on turn 2 for a seven-mana sorcery); Forge's AI takes the most expensive card, or the deck's win card, so the cost is known beforehand. **Energy**: "you may pay one or more {E}" for a token of that size (Aether Refinery) pays all but what the triggers of the AI's other permanents will ask for, and an optional trigger of its own turn that costs only energy is paid when the energy is there (one of two Voltstorm Angels was paid, with the look-ahead). **Before combat** (`TokenAi.java`, and `ComputerUtil.java` in `forge-engine.patch`): an anthem, a permanent whose trigger grows the AI's creatures, and any creature, planeswalker or token maker while such a trigger is on the table, come before the attack when the AI has a creature to attack with (Elspeth's Soldiers beside Soul Warden and Archangel of Thune). **Order** (`ComputerUtilAbility.java`): a creature with a trigger for other creatures entering is cast before them when the mana covers both (Soul Warden). **Phenax** (`AiAttackController.java`, in `forge-engine.patch`): in a deck that mills, a creature whose own "{T}: mill" takes more cards than its attack takes life stays home. **Counterspells**: at a table of more than two, a counterspell from hand is not spent on a spell of mana value two or less that is not aimed at the AI or its permanents. **Whom an effect goes at**, left over from group C3: damage at a player, "target player discards" and Door to Nothingness asked Forge for the opponent with the least or the most life; they ask `TableRead` now (the player the damage puts out or the one closest to going, the fullest hand, and before all of them a player about to win by a card). Phase 8: the small-X rule also covers an X spell aimed at players only whose X is cards (Stroke of Genius); damage and life loss still take the X their target asks for. |
| `forge-ai-cards.patch` | Phase 8 of `docs/open-bugs.md`, in files no other patch owns; `bridge/remaining_test.py` has a fixed board for each. The new `LastWord.java` is asked once more just before a play of the AI's goes on the stack in the real game, with its targets chosen (the call is in `PlayerControllerAi.java`, in `forge-engine.patch`): a play can get there by more ways than the two that weigh it (a shortcut that takes a play first, a candidate the look-ahead aims itself, a plan made earlier in the turn), and each misplay that came back in the full replay had come one of those ways. It refuses a loss-at-a-life-total card beside "you can't lose the game" in either order (Transcendence and Platinum Angel, Gideon's emblem), a card outside the life total its own script names (Transcendence at 16), removal that gives life to a player close to going out, a draw that takes the last card of its own library, an X spell for a small X, a clone cast while the card it should copy for the win is still in hand, and three equipment moves: onto the creature that already wears it, off a creature the move sacrifices (Grafted Exoskeleton), and onto a creature card of its own that it kills (Skullclamp on Plague Stinger). A refused play is not tried again that turn. **Heroic Intervention** (`PumpAllAi.java`): Forge's "save a blocker" rule cast it in a combat that killed the AI whatever happened to the blocker. **Engine errors**: a spell with no API on the stack (a face-down creature spell) threw a NullPointerException when the AI weighed copying it (`CopySpellAbilityAi.java`, A14); a creature mutated onto a token has no printed card, which the card view asked for (`CardView.java`); the copy of the game shared its damage records with the game but not the cards they name, and "damaged by this turn" threw in a rollout (`Game.java`, `GameEntity.java`); a look-ahead play aimed at an ability on the stack, which the copy does not carry, is skipped instead of failing the whole look-ahead (`GameSimulator.java`). |
| `forge-ai-skill.patch` | How well the AI plays, the items of `docs/ai-skill-todo.md` (not bugs), in files no other patch owns; `bridge/skill_test.py` has a fixed board for each. The new `AttackDice.java` (S2a): whom the AI attacks when several opponents are about equally dangerous, whether a predicted blocker trades and which seeds the look-ahead's rollouts get were all drawn from the game's one random stream, where the number of draws before depends on timing, so the same board on the same game seed attacked differently from run to run and no board could show a wrong attack. While the AI declares its attack in the real game the thread's stream is now replaced by one seeded from the game's seed, the turn, the combat and the player: one board on one seed always rolls the same, and other seeds, turns and players roll differently. The call is in `AiController.declareAttackers` (`forge-ai-lookahead.patch`); the bridge passes the seed of its `start` command and of a board `setup`. The new `RoundDanger.java` (S2a): the attacks of every opponent with a turn before the AI untaps, added up against the blockers the AI would keep home. `AiAttackController` (`forge-engine.patch`) asks it where creatures are released from blocking duty, in the all-out assault and for the extra-combat attacker, and `AiController` (`forge-ai-lookahead.patch`) takes a creature kept home out of the look-ahead's attack. `AiProps.FLAT_MC_DAMAGE_WEIGHT` and `FLAT_MC_LIFE_WEIGHT` (`StrategicEvaluator.lifeTerm`) let the look-ahead value lost life above the two points of Forge's board score, more as a player gets closer to 0; both are 0, so off, unless a lab profile sets them (step 6.2 of `docs/difficulty-plan.md`). |

After changing Forge's source, save the change from `vendor/forge` with `git diff -- <the files of that patch> > ../../patches/<name>.patch`: each patch holds its own files, so that `git apply` can take them one after another.

## Rebuilding Forge

```bash
cd vendor/forge && JAVA_HOME=../../tools/jdk/Contents/Home ../../tools/maven/bin/mvn -q -Dmaven.repo.local=../../tools/m2 -pl forge-gui -am -DskipTests install
```

Then run `bridge/build.sh`.

## AI lab

```bash
lab/lab.sh
```

then open http://127.0.0.1:8765. The lab plays Commander games with only Forge AIs at the table, four players or
one on one, and shows how strong each AI configuration is, so a change to the AI can be judged by results instead of
by feel.

- **An AI** is a profile (Forge's `res/ai/*.ai` or a variant in `lab/profiles/`), a search mode and an engine build.
  Search modes: *desktop max* is what the app does on a Mac (every profile raised to Forge's largest look-ahead),
  *profile search* uses the look-ahead sizes written in the profile, *no look-ahead* is Forge's plain rule-of-thumb AI.
  The engine build is a fingerprint of the forge-ai, forge-game and forge-core classes: after rebuilding Forge the
  lab sees a new build, and running workers restart onto it by themselves. Name builds in the dashboard header.
- **Experiments** are played in deals: four random precons, four games, the lineup moved one seat each game, so
  every AI plays every deck. A *challenge* puts one candidate against three copies of a field AI; the verdict says
  whether it wins more than the 25% an equal AI would. Telling 25% from 30% takes a few hundred games.
- **One on one** is an experiment with two seats: each deal is two random precons and two games, the decks swapped.
  At a table of four the deal decides most games; with one opponent, how well an AI plays should count for more.
  The verdict compares the first AI's share with 50%. The Strength page shows four-player or one-on-one results
  (the switch under the tiles); each kind of table has its own ratings, since strength in one says little about
  the other.
- **Deck pools by bracket:** `lab/run/decks/b2`, `b3` and `b4` hold `.dck` files, and `lab/run/decks/sources.json`
  says where each came from (`table`, `edhrec`, `precon`, `test`, `own`). The new-experiment form chooses a pool with
  one click; an experiment may name any `.dck` file by absolute path besides precon names. A pool deck's bracket is
  its folder; a precon's is worked out from its Game Changers alone (none: 2, one to three: 3), marked "≈" on the
  Strength page's deck table because it is only approximate.
- **Decklists exported by hand** become pool decks with `lab/decks.py`: lists saved in
  `~/Documents/Demonstrate decklists/b2`, `b3` and `b4` go through the app's importer; a list with an error, a warning
  other than Game Changers, or more Game Changers than its bracket allows is refused, never patched. EDHREC's and
  Archidekt's terms bar scripted fetching, so nothing fetches.
- **Ratings** are a Plackett-Luce fit (multiplayer Elo, winner only) over every finished game, in points relative to
  the app's AI (Default profile, desktop max, newest build). "Table win" turns that into the share of games it would
  win against three copies of that AI.
- **Profiles:** the Profiles tab makes a variant from a base profile and a few changed settings (with the comment
  for each setting from `Default.ai`). Variants are files in `lab/profiles/`; editing one makes a new AI in the
  ratings, past results stay with the old version.
- **Workers** are Forge processes (`demonstrate.bridge.SimWorker`) playing one game each, about 2.5 GB and one core
  apiece; set how many in the dashboard. A game at desktop max takes one to three minutes.
- Results are in `lab/run/lab.db` (SQLite), game logs in `lab/run/logs/`, worker logs in `lab/run/workers/`.
  `lab/run/` is not in the repository.

### The lab in the cloud

The lab and the test suites that need no Mac app also run on GitHub's machines (GitHub Actions, free because the
repository is public; so are the logs and results).

- **Experiments** (`.github/workflows/lab.yml`): write them in `lab/cloud/request.json` and push. The format is at the
  top of `lab/cloud/run.py`. The games are split over machines that play one game each at a time (GitHub
  allows 20 at once; about five ran together on 2026-12-24), and the report is on the run's page. The `b3` pool there is the stopgap pool less `Muad'Dib`, rebuilt from this repository.
- **Thinking time:** the look-ahead is limited by the clock, so on a slow or busy machine the AI looks at fewer
  samples and plays weaker. Results name the samples an own turn beside the seconds, and `timeScale` multiplies the
  look-ahead's time limits; 1.75 gives GitHub's machines the Mac's samples a turn (`docs/difficulty-plan.md`). Results from different machines or time scales are not added up.
- **Test suites** (`.github/workflows/suites.yml`): after each push that changes the bridge, the patches or the test
  decks, `lab/cloud/suites.sh` runs all but the parts that drive the app.
- **The Mac app** (`.github/workflows/app.yml`): after each push that changes `app/`, a Mac at GitHub builds it and checks how
  random decks are picked (`app/Tests/random_decks`). It doesn't start the app.
- `lab/cloud/setup.sh` builds everything on a fresh Linux machine, in about two minutes.

## The look

Clean and modern on dark: one accent color, calm surfaces lit from above, the system typeface at a wide range of
sizes, and the card art left to carry the color. `Style.swift` holds what every screen shares:

- **Colors by meaning.** The accent (`Theme.accent`, `Theme.accentInk`) is the app's own: the one main button of a
  screen, a chosen segment, a switch that is on, whose turn it is. Green, gold, blue and red keep their meanings in a
  game (playable, selectable, chosen, danger) and are not used for decoration.
- **One palette.** Every color is a step of one neutral family or of six hues (red, orange, gold, green, blue,
  violet): states, effects, rarities, frames and mana of one hue share it. Orange (`Theme.warning`) is a note that
  doesn't block. Lighter and darker fills are `Theme.wash(.faint | .soft | .medium | .strong | .bright)` and
  `Theme.shade(.soft | .medium | .strong | .heavy)`, never a white or black at an opacity of its own, and no system
  color (`.orange`, `.secondary`) is used. Three colors are aliases: the Saga chapter of selectable, meld of the accent
  ink, the card back's trim of rare.
- **Buttons.** Every button gets `DemoButtonStyle` from the window (`demonstrateStyle()`); the main action of a screen
  or dialog adds `.buttonStyle(.primary)`. A sheet or popover needs `demonstrateStyle()` of its own.
- **Controls** in place of the stock macOS ones: `PopUp` (wraps a `Picker`), `Segmented`, `SwitchToggleStyle` and
  `DemoToggleStyle` (a tick box), `StepControl`, `DemoFieldStyle`.
- **Surfaces.** `TableBackground`, and `.surface(.row | .panel | .floating, radius:)` for the three levels of depth;
  `GroupCard`, `SettingRow` and `SideCard` build the settings pages and the game's side column from them.
- **Text** a player has to read is never under 11 points outside the card tiles.
- **The turn strip** shows the turn's five parts (Beginning, Main 1, Combat, Main 2, End); the part the turn is in
  opens up to show its steps.
- **Seats** on the Commander page show the chosen deck's commander art (`SeatArt`). The engine's `ready` message
  carries each precon's commanders for it, read from the `[Commander]` section of the deck files.

`docs/brand-guide.html` shows all of it (wordmark, colors and their meanings, type sizes, radii, controls, voice).
It is built from the token file: `python3 design/brand-guide.py` after the tokens change.

## Card styles

Settings (in the main menu, or ⌘,) and the Game menu choose how cards are drawn: **Illustrated** (the default: name, art crop,
mana cost, power/toughness), **Card scans** (the printed card at 63:88) or **Text only**. Pictures come from Scryfall,
looked up a board at a time and cached in `engine/cache/demonstrate-images`; tokens and face-down cards are always
drawn. A new style is a case in `TileStyle` and a face in `CardTile` (`app/Sources/Demonstrate/CardViews.swift`).
`DEMONSTRATE_TILES=art|scan|text` picks a style for one run.

Permanents carry **keyword icons** (flying, trample, deathtouch, hexproof, protection from a color...) in every
style, and the side pane lists them in words. They are Forge's own: the bridge sends each battlefield card's icons
as Forge's card views pick them (`StateWriter.abilityIcons`, from `FSkinProp.iconsFromCardState`: double strike
hides first strike, protection from two colors is one icon), with each icon's place in
`res/skins/default/sprite_ability.png`, and the app cuts them out of that picture (`KeywordIcons.swift`). Hover an
icon for its name; past six on a tile (four on a scan) the rest is a "+n". Settings can turn them off.

## Playmats

Each player's side of the table lies on a **playmat**, chosen in Settings: your commander's art (the
default), one of fifteen pictures Forge ships in `res/skins/default` (villages, landscapes, a throne room, slate...),
the art of any card by name, or a picture of your own, which is copied into
`~/Library/Application Support/Demonstrate/playmats` so it stays when the original moves. The opponents get their
commander's art, one of Forge's mats each (the same commander keeps the same mat, never the one you picked), or none.
Card art comes from Scryfall like the card pictures, so it needs "Show card pictures" on. Settings also sets how much
of the mat shows through (Subtle, Normal, Vivid); the top of each panel stays dark so life totals read. The code is
`Playmats.swift`; the panels draw the mat in `PanelBox`.

## Emotes

The **Emote** button at the bottom of your panel opens a palette of twelve emoji; the one you pick shows in a
bubble by your name for about three seconds. The opponents emote too, reacting to what happens: a big hit (a fifth
of their life and at least 6), a big life gain, poison piling up, a board wipe (the ones who lost creatures are
upset, the others impressed), their commander dying, being knocked out, knocking someone out, winning. One of them
may answer yours (a wave with a wave). Each opponent waits a while between its own, and only one emotes at a time.
Settings sets how often (Normal, Fewer, Off). It all happens in the app, from the change between two game states
(`Emotes.reactions` in `Emotes.swift`); the engine knows nothing of emotes.

## Animations

Short animations mark what happens at the table: life gained (a green "+5" by the total, a ring and sparkles) or
lost (a red "−3"), poison counters (the header washes green and drops fall), a Saga's next chapter (its numeral in
gold over the card), a permanent turning to another face (transformed, turned face up, become a copy: the tile turns
over), and two cards melding (rings of light and both names on the new card). Like emotes they come from the change
between two game states (`Animations.events` in `Animations.swift`): a meld is a permanent with a new name while one
of its controller's permanents vanished from every zone, or a new card where two did. Settings can turn them off.

## Planechase

The **Variant** row of Play > Commander turns on Planechase for the next game (CR 901): each player brings a planar deck of ten
different planar cards drawn at random, at most two of them phenomena (`Planechase.planarDeck` in the bridge, drawn
with the game's dice so a seeded game gets the same decks). Forge runs the rest: the plane face up sits with
whoever's turn it is, its chaos ability, planeswalking, phenomena, and the AI rolling its own die. The side pane shows
the plane (Scryfall's scan, turned to read; click it to read it in the inspector), the cards left in your planar deck,
the planar die with the latest roll (Forge's chaos and planeswalker symbols) and **Roll the planar die**, which costs
{X} for the X-th roll this turn and is lit in your main phase with an empty stack. The plane and Forge's "Planar Dice"
effect are left out of the command zones. The state carries `planechase` (`StateWriter.planechase`): the planes face
up, my die, the rolls this turn and each planar deck's size; the rolls themselves arrive as notices.

## Booster draft

**Play > Draft** lists what can be drafted: the sets Forge has boosters for, newest first, and
its cubes and yours, with a search box (name, set code or year). **Start draft** opens three packs for you and seven AI
drafters. The pick screen lays the pack out as large as the window allows with every card in view (Scryfall's scan
of the printing being drafted, or its text). Click a card to choose it, click it again or press Return to take it.
The side pane shows the card under the pointer, your picks by color, a color count and the mana curve of your
spells. After the last pick the draft is saved and the deck builder opens on a deck Forge suggests from your pool
(its sealed deck builder: the two best colors by its rankings, 40 cards). The deck is laid out in columns by mana
value with the rest of the pool below as the sideboard; a click moves a card between them, and basic lands are added
by count. **Save Deck** (⌘S) checks it by Forge's limited rules (40 cards at least) and saves it into the draft.
Once the deck is saved, **Start** in the side pane begins the tournament: three Swiss rounds against the AI
drafters, one game each, at 20 life by Forge's draft rules and at the lobby's difficulty. The first round pairs you
across the table; later rounds pair players with the same record who haven't met. The tournament screen shows the
standings (three points a win, ties broken by the opponents' results), every result so far and your next opponent
with their colors; **Play Round N** starts your game, on the usual game screen with one opponent. The AI's own
matches are decided at once, by a coin flip weighted by Forge's ratings of the two decks. After the game, **Back to
the tournament** shows the new standings; a game left before its end doesn't count and is played again. **Edit
Deck** goes back to the deck builder between rounds. At the end the screen shows your place and record.
**Play** beside the tournament starts a practice game against any drafter, which doesn't count.
Every draft is kept: **Your Drafts** on that page lists them with how far their tournaments got, and **Open**
brings one back, into its tournament if one is going on or over, else into the deck builder with the deck as saved.
A tournament left halfway carries on from there, after a restart too.

**Cubes of your own** come in under Manage > Cubes: **Import Cube…** reads a list with a card a line, with or without
a count (CubeCobra's plain text export, or a Forge `.dck`). A cube needs at least 360 cards, enough for eight drafters
to open three packs of fifteen. Names Forge doesn't know are left out and listed. The cube is kept as a text file in
`engine/user/demonstrate-cubes/` and drafts as a singleton cube, the AI picking by Forge's CubeCobra rankings.
Deleting one moves its file to the Trash; drafts made from it stay saved.

## Test hooks

`DEMONSTRATE_AUTOSTART=1`, `DEMONSTRATE_AUTOPILOT=<turn>` and `DEMONSTRATE_SNAPSHOT=<png>` make the app
start a game, play itself to a turn and save a picture of its window (see `DebugPilot`).
`DEMONSTRATE_DECK="Atraxa Superfriends [B2]"` puts a deck from `decks/` or My decks in your seat of that game.
`DEMONSTRATE_SEED=<n>` is the seed of every game of the run (without it each game draws its own).
`DEMONSTRATE_REPORTS=<folder>` keeps `reports/` and `summaries/` in that folder; a run with any other hook and
without this one writes its reports to a temporary folder and keeps its summaries in memory, never in yours.
`DEMONSTRATE_DIFFICULTY=easy|normal|hard` sets the opponents of the AUTOSTART game. The script step `autoplay` takes
`"then": [steps]`, run once the game is over and before the app quits; `dump` names the summary's file. The script step `{"report": "what happened"}` saves a
report with that note (`"sheet": true` only opens the sheet), and `dump` then names its folder and the game's seed.
`DEMONSTRATE_IMPORT=<file>` opens the import sheet with that list, over Manage > Decks; `DEMONSTRATE_IMPORT_SAVE=1` saves it
once it checks without errors, `=2` then starts a game with it. `DEMONSTRATE_MY_DECKS_SHEET=1` opens Manage > Decks on the first deck.
`DEMONSTRATE_MENU=<page>` opens the main menu on a page (`play`, `commander`, `draft`, `stats`, `manage`, `decks`,
`cubes`, `playmats`, `settings`); `quick-commander` and `quick-draft` press that Quickplay row.
`DEMONSTRATE_SEATS=<a|b|c|d>` chooses the decks on the Commander page (precon names or paths, you first).
`DEMONSTRATE_MY_CUBES=<folder>` keeps imported cubes in another folder.
`DEMONSTRATE_LOBBY_DUMP=<json>` writes the lobby's deck groups, the import check, the save and the game's first state
there. `DEMONSTRATE_MY_DECKS=<folder>` keeps imported decks in another folder (the bridge reads it; the tests use
their own). `DEMONSTRATE_CLASSPATH=<file>` runs a bridge built elsewhere. With a sheet open, `DEMONSTRATE_SNAPSHOT`
also writes the sheet next to the window picture (`x.sheet.png`). `DEMONSTRATE_PLAYMAT=<mat>` sets your playmat for a
run (`commander`, `forge:adv_bg_forest.jpg`, `card:Llanowar Elves`, `file:/path.png`, or empty for none) and
`DEMONSTRATE_PLAYMAT_OPPONENTS=commander|forge|none` the opponents'. `DEMONSTRATE_EMOTES=always|normal|fewer|off` sets
how often the opponents emote; `always` reacts to every trigger at once, for tests. Script steps `{"emote": "👋"}` and
`{"emotes": "/path.json"}` show one of mine and write the game's emotes so far; `{"animations": "/path.json"}` writes
the animations played so far. `DEMONSTRATE_PLANECHASE=1` makes the AUTOSTART game one of Planechase; the script's
`dump` then also writes the plane, the rolls and the latest roll. `DEMONSTRATE_DRAFT=chooser` opens the menu on
Play > Draft; `DEMONSTRATE_DRAFT=set:DOM` (or `cube:<file>`) starts that draft, seeded by `DEMONSTRATE_DRAFT_SEED`,
with `DEMONSTRATE_DRAFT_PICKS=<n>|all` taking the first card of each pack, `DEMONSTRATE_DRAFT_SAVE=1` saving the
suggested deck, `DEMONSTRATE_DRAFT_PLAY=<seat>` then playing it against that drafter,
`DEMONSTRATE_DRAFT_TOURNAMENT=start|play|all` starting the tournament after the save (`play` also plays round 1,
`all` plays every round, conceding each game), `DEMONSTRATE_DRAFT=open:<name>|open:latest` opening a saved draft,
`DEMONSTRATE_DRAFT_TAB=saved` showing Your Drafts, and `DEMONSTRATE_DRAFT_DUMP=<json>` writing the screen, the pack,
the picks, the finished draft, the suggestion, the save, the tournament and the saved drafts. The script step
`{"back": true}` leaves a game as its Back button does.
A run with any of these hooks keeps its settings (lobby seats, difficulty, pile-on, stops, card style) in a domain
of its own, `local.demonstrate.test`, emptied at launch: a test never changes the player's settings and never starts
from them. `DEMONSTRATE_SETTINGS=<name>` picks a settings domain by hand and keeps what is in it (to show the lobby
with given choices, written there with `defaults write <name> lobby.human ...`).

## Combat and prompts

- **Attacking:** on your declare-attackers step, pick who to aim at (the chips above OK, or click an opponent's
  name bar, or a planeswalker), then click creatures. Click an attacker again, or right-click → Remove from combat,
  to take it back. Cancel is "Alpha Strike" until something attacks, then "Call Back".
  While you aim, every opponent's planeswalker has a dashed edge and a chip of its own under "AIM ATTACKERS AT" (name and
  loyalty); the one you aimed at turns red ("⚔ your target").
- **Planeswalkers:** loyalty is the number in the shield at the bottom right of the tile, in every card style. Clicking
  your planeswalker lists its abilities with the cost as a badge (green +, red −); one you cannot use is greyed out and
  says why ("Needs 7 loyalty, has 4", "Already used an ability this turn", "Only in your main phase, with an empty
  stack"). A planeswalker under attack, yours or anyone's, has a red edge and "⚔ ×4 · 7 dmg": the attackers and the
  damage that is unblocked as the blocks stand. When it is yours, the block prompt says what that leaves it with.
- **Proliferate:** click the permanents and players with a yellow edge; chosen ones turn blue (a player's bar says
  CHOSEN). Nothing is chosen for you. The second button selects everything of yours (permanents, not your own poison),
  then everything, then clears.
- **Blocking:** click an attacker, then the creatures that block it. Several blockers on one attacker is fine.
- **Damage:** Forge follows the current rules, so there is no blocker-ordering step. When damage can be split
  (several blockers, trample) a dialog asks for the split and enforces lethal-before-trample.
- **Can't lose, can't win:** a card that keeps a player in the game is named in their name bar ("Can't lose · Platinum
  Angel", "No loss at 0 life · Phyrexian Unlife", "Damage stops at 1 · Worship", "One rescue · Exquisite Archangel").
  Once it is the only thing keeping them in (0 or less life, ten poison, 21 commander damage) the line is filled in,
  "KEPT IN BY Platinum Angel", and the life total turns blue. "Can't win · ..." is the yellow line. Hover for the sentence.
  A trigger that returns every time it resolves (Transcendence at 20 life beside Platinum Angel) is passed for you from
  the fourth repeat; Forge ends that game as a draw after 50.
- **Poison and empty libraries:** poison counters are a chip in the name bar ("☠ 3 poison"); from seven on it is filled in
  and counts against ten ("☠ 8/10 poison"), the way commander damage does from 15 ("⚔ 17/21"). The library count turns
  yellow at ten cards and red at three, and a player with none gets a line of their own, "NO LIBRARY · out at next
  draw": an empty library does not lose by itself, the next draw does. With Jace, Wielder of Mysteries or Laboratory
  Maniac out the line is green instead, "NO LIBRARY · next draw wins". Infect damage to a creature arrives as -1/-1
  counters ("1 -1/-1" on the tile, the smaller power and toughness beside it), never as damage. Hover for the sentence.
- **Floating mana:** every player's unspent mana is in their name bar ("MANA", a symbol and a count per type), yours
  also above the prompt buttons, where clicking a symbol pays with it. Auto spends floating mana before it taps anything.
  When what floats and what can still be tapped does not cover a cost ({1}{G} with four colorless), Auto is off and a
  line under the prompt says so; the cost and the pool stay as they are, and paying by hand or Cancel still work. An
  opponent's count holds still while its AI thinks: the bridge sends the pool as it stood the last time somebody got
  priority, a spell was cast or resolved, or a step began, not Forge's trial payments in between.
  When a card keeps mana from emptying, the line below says what the end of the step will do and names the card:
  "stays · Upwelling", "becomes colorless · Kruphix, God of Horizons", "green stays, the rest becomes colorless"
  (Omnath beside Kruphix), "3 of it stay this turn" (Shizuko, Karn, Tanuki Transplanter). With an empty pool the rule is
  still there in grey ("Mana stays · Upwelling"). Hover for the sentence.
- **Many triggers at once:** triggers that say the same thing, from cards of the same name and without targets (three
  Soul Wardens, six creatures entering) go on the stack without an order question. When the triggers differ, the
  order dialog shows the ones that read the same as one row with a count; "Don't ask again for these abilities" keeps
  the order for the rest of the game. With more than one thing on the stack, "Resolve all" beside OK passes priority
  until the stack is empty; an opponent's spell, an attack or any question stops it. The stack panel shows neighbours
  that read the same as one row ("Soul Warden ×18"), and the log folds the repeats ("the same 4 lines 15 more times").
  On a "you may" trigger, "Always yes" beside Yes and No answers it for the rest of the game ("Ask about optional
  abilities again" in the … menu takes that back). When such a trigger has come back more than ten times in a row,
  each one set off by the one before (two Enduring Scalelords), the question is asked again with "This has repeated
  10 times." under it and stays a question until the stack is empty; after that "Always yes" answers again.
- **Stops:** the Stops button on the turn strip chooses the steps where the game waits for you.
  "Pass until end of turn" is in the … menu next to the prompt buttons. **Skip when I have nothing to play** (on by
  default, off in a run with a test hook) passes priority for you, at a stop or with something on the stack, when
  nothing you could play or activate is lit: Forge's own "auto-pass if no actions", the scan behind the highlights.
  Mana abilities do not count. Declaring attackers and blockers is asked only when you have a creature that can.
- **Reading cards:** rest the pointer on any card for a moment and the whole card shows beside it, with its power,
  toughness, counters and damage as they are now; in your hand it shows at once, above the hand, and with Shift held
  it shows at once anywhere (`CardPreview.swift`; Settings > Cards turns it off). A click shows a card in the side pane;
  a lit card is played, tapped or chosen by the same click. "Show in side pane" on a card's right-click menu shows it
  without using it.
- **Keys** (`GameKeys.swift`): Return or Space is OK, Escape is Cancel, Shift-Return passes until the end of the turn,
  Z undoes, A attacks with everything while you declare attackers, the left and right arrows walk your hand (Return
  plays the card, Escape lets go), 1 to 9 pick a row in a list of choices, and ? lists them.
- **Piles** (`Piles.swift`): permanents that are the same in every way that shows (name, tapped, counters, combat, how
  the prompt lights them, nothing attached) are one pile with a count, "×12". A click uses the top one. Settings >
  Table turns it off.
- **Dialogs:** hold Option, or press the eye in the dialog's corner, and it fades so the table shows; with Option held
  the pointer reaches the cards under it. A list of more than ten cards (a library search) is sorted by kind, cost
  and name and has a filter field.
- **Between your turns** (`Recap.swift`): when the turn comes back to you, a strip above your hand says what changed
  since your turn ended (what each opponent cast and put on the table, life totals, what you lost); it goes at your
  first action. An opponent the game is waiting for has a pulsing dot, and "thinking…" after three seconds. With
  the app in the background, the Dock icon gets a mark and bounces once when the game waits for you.
- **The log** sets each turn off with a rule, marks the lines about you, and shows a card the table knows when the
  pointer rests on a line that names it; "Everything / About me" above it filters. Graveyard and exile lists are
  newest first, and their count lights up when a card arrives.

## Tests

- `python3 -I -u bridge/combat_test.py` plays a human attack and a human block through the bridge on fixed boards.
- `python3 -I -u bridge/play_test.py` covers the rest of the human actions the same way: a board swapped in by the
  setup hook showing its turn number and playable cards at once, stack text that says "You get" where Forge writes
  "You gets" (the bridge corrects the verb after the local player's name "You"), targeted spells, cancel,
  X costs, countering a spell on the stack, commander casting and tax, activated abilities, equip, undo, scry,
  modal spells, discard to hand size, pass-until-end-of-turn, planeswalkers (abilities, being attacked), vehicles,
  responding on an opponent's turn, library search, auras, tokens, flashback, sacrifice costs, the legend rule,
  conceding, a second game, dying to combat damage, commander damage (21 from one commander, 20 + 1 from two,
  damage outside combat, a commander someone else controls, partners), the reason each player is out, and mulligans.
  Pass scenario names to run only some. The board cannot be replaced once a player is out, so a scenario that
  eliminates someone starts a new game when it is done.
- `python3 -I -u bridge/energy_test.py` checks energy ({E}) the same way: the counts for me and an opponent, "you get
  {E}{E}" triggers, energy as an activation cost and its refusal with too little, "pay any amount of {E}", Aether Hub
  while paying for a spell, and Satya's "sacrifice unless you pay" at the end step.
- `python3 -I -u bridge/altwin_test.py` checks "you win the game" cards the same way: Approach of the Second Sun cast
  twice by me (the first goes seventh from the top, the second wins; a cast from the graveyard does not), a win while
  other spells are on the stack and one in the middle of combat (Laboratory Maniac), an opponent winning at their upkeep
  or at my end step (Revel in Riches with ten Treasures and not with nine, Mechanized Production, Simic Ascendancy,
  Biovisionary) with every other player marked as lost to that card, and a card that knocks only me out (Phage the
  Untouchable) while the game goes on.
- `python3 -I -u bridge/lifegain_test.py` checks a lifegain turn the same way: six creatures entering beside three
  Soul Wardens and an Ajani's Pridemate (no order question, one "resolve all", 36 triggers, a short log), two different
  lifegain triggers ordered once and remembered, "Always yes" on Suture Priest, "Always yes" on two Enduring
  Scalelords that set each other off (asked again after ten repeats, No ends it), lifelink damage before the triggers it
  causes, the Felidar Sovereign and Test of Endurance wins at my upkeep, and the AI holding those two cards and
  Karlov's counters (`forge-ai-lifegain.patch`).
- `python3 -I -u bridge/cantlose_test.py` checks "you can't lose" and "you can't win" cards the same way: a player at 0 or
  less life kept in by Platinum Angel (me, and an opponent with ten poison counters), with the card named in the state
  (`shields`); the loss with its real reason the moment the card leaves; 21 commander damage and a tenth poison counter
  against Platinum Angel; an alternate win stopped by it (an opponent's Revel in Riches, my own Thassa's Oracle);
  Phyrexian Unlife turning damage into poison; Angel's Grace running out; Worship; Exquisite Archangel; Lich's Mastery;
  Abyssal Persecutor keeping three opponents at 0 in until it is sacrificed; and Transcendence beside Platinum Angel,
  a loop that ends in a draw after four presses of OK.
- `python3 -I -u bridge/losses_test.py` checks the rarer ways out the same way: infect (-1/-1 counters on a creature and
  no damage, poison and no life loss), toxic, proliferate offering only the players who have counters, the tenth poison
  counter; an empty library (an opponent and me: in until the next draw, then out for decking, the others playing on);
  Maze's End winning with the tenth Gate for me and for an AI, every other player marked as lost to it; and Door to
  Nothingness used by me on an opponent and by an AI on me, with the card named, whose card it was
  (`lossSourceController`; the app says "You lost the game to Estrid, the Masked's Door to Nothingness") and the game
  going on. It also checks the log line the bridge adds for cards that go from a library to a graveyard unannounced
  (Mind Grind's "reveal until X lands": "Mind Grind: Estrid, the Masked put 3 cards from library into graveyard: Opt,
  Shock, Forest."), and that an ordinary mill is still said once.
- `python3 -I -u bridge/manapool_test.py` checks floating mana the same way: every player's pool in the state, colorless
  included; the pool emptying with the step; Upwelling keeping all four players' mana from step to step and into the next
  turn; Kruphix and Horizon Stone turning it colorless (and the log saying so once); Omnath keeping green only, alone and
  beside Kruphix; mana that stays until end of turn; what the state says of each (`manaStays`); Auto paying from the pool
  before it taps a land; clicking a symbol in the pool; Auto off with its reason (`autoWhy` in the prompt) for a cost that
  cannot be finished, and a press that arrives anyway changing nothing; undo and Cancel putting floating mana back; an AI
  casting a spell with mana it carried into its turn; an AI's 60 floating mana only ever going down while it tries
  payments out; and, for `forge-ai-manapool.patch`, an AI holding an X spell
  with Kruphix out, feeding Helix Pinnacle past ten counters and winning with it.
- `python3 -I -u bridge/engine_test.py` has a fixed board for each engine bug in `docs/open-bugs.md` (A1 to A6, A17) and
  `forge-engine.patch`: two Enduring Scalelords setting each other off, Guardian Archon in a block check, a token copy
  of Sewer Nemesis in the look-ahead, forced attackers, a board of Slivers, and Mind Grind's X.
- `python3 -I -u bridge/wins_test.py` has a fixed board for each AI misplay of group C1 in `docs/open-bugs.md`
  (`forge-ai-wins.patch`), with an AI opponent taking its turn while I pass: Lich's Mastery through eight life lost,
  Transcendence beside Platinum Angel, Maze's End with the tenth Gate in the library and a hand to spend the mana on,
  Abyssal Persecutor with opponents at 0, poison kills on a player the attack code was not looking at and on two players
  at once, a two-card library beside Beast Whisperer and Guardian Project, Genesis Wave's X, Angel's Grace under a
  lethal attack, Enchanter's Bane at 5 and at 40 life, Treasures beside Revel in Riches, Angel of Destiny at 13 and
  45 life, Door to Nothingness with Leyline of Sanctity in the way. Most boards run twice, on Forge's fixed rules and
  with the look-ahead of a real game. About nine minutes.
- `python3 -I -u bridge/defence_test.py` has a fixed board for each AI misplay of group C2 in `docs/open-bugs.md`
  (`forge-ai-defence.patch`). In the blocking boards I attack an opponent and only its blocks are looked at: a lethal
  trampler, a trade at 40 life, an attack for half its life, poison, and two boards where two more players attack
  before it untaps (chump now, or keep the blocker for the bigger attacker). In the others an AI opponent takes its
  turn: what it leaves home beside a kill and without one, Gideon of the Trials' emblem at -7 life, Platinum Angel as
  a blocker at 3 life, Kenrith's lifegain at 5 life with a hand to spend the mana on, Heroic Intervention with and
  without something to answer. Several boards run twice, on Forge's fixed rules and with the look-ahead. About ten
  minutes. `python3 bridge/block_stats.py DIR...` counts, for the games `deck_games.py` left in a folder, the
  attackers a seat faced and blocked, the combat damage it took and the life it lost.
- `python3 -I -u bridge/table_test.py` has a fixed board for each AI misplay of group C3 in `docs/open-bugs.md`
  (`forge-ai-table.patch`), with an AI opponent taking its turn against three opponents while I pass: whom its three
  Serra Angels attack when one opponent has the big board and another has infect creatures (with the AI at 7 poison),
  a mill engine (with eight cards left in the AI's library) or Maze's End and eight Gates; the same themes with
  nothing to show yet; its own Plague Stingers beside a player at six poison; planeswalkers in front of poison
  creatures; Sanguine Bond and Vito with one opponent low; Court of Cunning; Swords to Plowshares with the best
  creature's controller at 40 and at 5 life; Clone with Biovisionary in play, in hand and nowhere; Expedition Map and
  Open the Gates in a deck with and without Maze's End; the lobby's pile-on dial at 0, 100 and 200% (a board's
  `setup` takes `"pileOn"`, a board without it is at 100); and S4's `threat_*` boards, where the other opponent is
  close to a win the table used not to read (Mechanized Production, Simic Ascendancy, Darksteel Reactor, Twenty-Toed
  Toad, Angel of Destiny, Jace, Wielder of Mysteries with a five-card library, Approach of the Second Sun cast once),
  and its `removal_*` boards, where a Disenchant, Utter End or Murder has the choice between the most expensive thing
  at the table and such a card close to its win.
  Several boards run twice, on Forge's fixed rules and with the
  look-ahead. About fifteen minutes. `python3 bridge/table_stats.py [--theme poison|mill|gates] DIR...` counts, for
  the games `deck_games.py` left in a folder, how many attacks went at the opponent closest to losing and how many of
  the other players' attacks went at the deck in seat 1 by how far its theme had come; it reads the `TABLE` lines
  `deck_games.py` now writes to each game log (every player's life, poison, library, Gates and commander damage,
  whenever one of them changes). `python3 bridge/gangup_stats.py BEFORE_DIR NOW_DIR` compares two such folders on
  the seeds both have, game by game: attacks at the player closest to losing, how many players attack one player
  between its turns, when players go out, wipes, counterspells, tutors and commander casts, errors and time, each
  with the noise of the difference (the precon check in `docs/ai-skill-todo.md`). `python3 bridge/threat_stats.py
  DIR...` reads the lines games played with `TABLE_TRACE=1` write to `gSEED.stderr` (what an attacker read of a
  player's win by a card, with and without S4's readings) and counts the attacks made with such a threat in sight and
  how many went at that player; it also counts the plays of another player than the first seat that targeted a card
  with a win written on it.
- `python3 -I -u bridge/resources_test.py` has a fixed board for each AI misplay of group C4 in `docs/open-bugs.md`
  and for C2.6 (`forge-ai-resources.patch`), with an AI opponent taking its turn against three opponents while I pass:
  Wrath of God with the creatures on the second and third opponent's side, and with two on each; Elminster in the
  command zone with and without tax in front of three Craw Wurms; Maddening Cacophony beside cheaper spells; Secure
  the Wastes with three and with seven lands; Mystical Tutor and Solve the Equation for a seven-mana sorcery; Aether
  Refinery beside two Voltstorm Angels; Elspeth beside Soul Warden and Archangel of Thune with a kill in reach; Soul
  Warden and two Bears; Phenax with nobody blocking; Negate against a two-mana and a five-mana spell; the cards the
  first games never showed being cast, each with something to do; Lava Axe, Mind Rot and Door to Nothingness with a
  player two Gates from winning at the table. Most boards run twice, on Forge's fixed rules and with the look-ahead.
  About twenty minutes. `python3 bridge/resource_stats.py [--cards A;B] [--count LABEL=REGEX] DIR...` counts, for the
  games `deck_games.py` left in a folder, the X of every X spell a seat cast, its commander casts, the turns on which
  named cards were cast and the log lines that match an expression.
- `python3 -I -u bridge/remaining_test.py` has a fixed board for each bug left after the full replay ("Phase 8" in
  `docs/open-bugs.md`), with an AI opponent taking its turn against three opponents while I pass, or blocking my
  attack: Transcendence above the life its script allows, and beside Platinum Angel with Gideon of the Trials in the
  same hand; Platinum Angel and Gideon's emblem with Transcendence already out; Reshape the Earth with eight Gates
  and Maze's End out (the win on the same turn, and on the next when the spell takes every land); Heroic
  Intervention with a blocker that dies beside a hit that kills anyway, and where it saves the blocker; Swords to
  Plowshares with a player at 10 life at the table; Skullclamp (a token first, not twice on one creature, not on
  Plague Stinger) and Grafted Exoskeleton staying where it is; Mind Grind and Stroke of Genius for X = 2; a draw
  ability and a draw spell with three cards left; Aether Refinery on the fixed rules; then the engine errors: two
  Havengul Liches (A13), a face-down spell beside Strionic Resonator (A14), Angel of Indemnity's encore tokens and
  Seeker of Slaanesh's "each opponent must attack" declared without a repair (A4). Most boards run twice, on Forge's
  fixed rules and with the look-ahead. About fifteen minutes.
- `python3 -I -u bridge/skill_test.py` has a fixed board for each item of `docs/ai-skill-todo.md` that changed the
  AI (S2a so far): an AI opponent takes its turn and then has to live through the other two opponents' turns while
  I pass. Every board is set with a seed, so its attack is the same every time: the same seed three times and
  eight other seeds; a single opponent's kill on the board (Eshki's Scourge of the Throne, from a game); 6 and 6
  against 10 life with three and with five Hill Giants; Anowon at 8 life with seven creatures (from a game); and
  the attacks that must go on: one that wins the game, one that takes the dangerous player out, one whose
  creatures are not needed at home, one against boards that cannot kill, and one where nothing kept home would
  save it. Several boards run twice, on Forge's fixed rules and with the look-ahead. About ten minutes.
- `python3 -I -u bridge/import_test.py` checks deck import through the bridge. It reads sample lists in each format:
  - a Moxfield export (a partner pair after a blank line, foil and etched markers, a set code Forge lacks);
  - Arena with a companion and an "any number" card;
  - Archidekt with a Background, categories and a maybeboard card;
  - plain text with Friends forever;
  - MTGO with the Doctor and Doctor's companion in the sideboard;
  - an MDFC by its full name and by its back face, and a split card with one slash, where you pick the commander;
  - a list with every error and warning;
  - 99 and 101 cards.

  For each it checks what was recognized and the errors and warnings, saves it unless it has errors, and starts a
  game with it in your seat (one also in an AI seat). Then it replaces, views, renames and deletes a deck. Last it
  drives the built app (`app` alone runs only this part): the import sheet's check of a list with errors, a
  Moxfield list saved, listed under My decks and played, and the My decks sheet after a restart. Decks go to
  `build/import_test/`, never to your own folder.
- `python3 -I -u bridge/report_test.py` checks Report a problem: `app` drives the built app into a seeded game, takes a
  picture of the report sheet, saves a report and checks the folder has every part and that nothing went to your own
  reports; `replay` plays that report again with `report_replay.py` and checks the opening hand is the same; `board`
  sets the report's last board up in a game through `setup`. Everything goes to `build/report_test/`. About two minutes.
- `python3 -I -u bridge/summary_test.py` checks the game's summary: `lost` has the app play a whole seeded game (the
  script's autoplay in your seat, which never attacks and so loses), takes a picture of Game over with the summary,
  and counts the summary's turn, result, spells, commander casts, lands, final life and damage again from the game
  log of a report of the same game; `won` ends a game with one spell on a fixed board and checks the summary says so.
  Both check the saved JSON and page, that the sums add up, and that nothing went to your own folders. Everything goes
  to `build/summary_test/`. About ten minutes, a minute for `won` alone.
- `python3 -I -u bridge/emote_test.py` drives the built app on fixed boards with the opponents reacting to every
  trigger: my wave answered by one opponent, a 20-life hit, and Wrath of God over two opponents' creatures (upset)
  beside one with none (impressed). Pictures go to `build/emote_test/`. About two minutes.
- `python3 -I -u bridge/animation_test.py` drives the built app on fixed boards and checks the animations played:
  life gained and lost, poison, a Saga set at chapter II and History of Benalia cast (chapter I), Hanweir Battlements
  melding with Hanweir Garrison, and Concealing Curtains transforming. Pictures, taken while the animations play,
  go to `build/animation_test/`. About four minutes.
- `python3 -I -u bridge/planechase_test.py` starts seeded games with Planechase through the bridge: one plane face up
  with whoever's turn it is, ten-card planar decks, my die offered for free in my main phase, a roll reported and the
  next one costing {1}, the same seed drawing the same plane, a plain game without any of it. `app` then runs the
  app with `DEMONSTRATE_PLANECHASE=1` and rolls from the plane panel. About four minutes.
- `python3 -I -u bridge/draft_test.py` drafts through the bridge: the list of sets and cubes, a seeded Dominaria
  draft to the end (three packs of 15, the pack a card smaller each pick, the pool, seven AI decks of 40 in at most
  three colors, the draft saved and removed again), the same seed drafting the same, Forge's suggested deck saved
  and read back from the draft's file (and a 39-card deck, an undrafted card, a card too many times refused), a
  cube, and the refusals. `app` then runs the app three times: the lobby's draft list, the pick screen four picks
  in, and a draft to the end into the deck builder, saving the suggestion; then Play, concede and back to the deck;
  a whole tournament to its end screen; Your Drafts in the lobby; and the draft opened again.
  `game` plays a draft game through the bridge (and refuses one whose deck was never saved). `tournament` plays
  the three rounds through the bridge (one game conceded, one played out by an AI in your seat, one won by an
  attack, the engine restarted in between) and checks the pairings, the results, the standings, the saved drafts list and reopening.
  Pictures go to `build/draft_test/`. About five minutes, a minute without `app`.
- After moving the project folder, replace the old path in `bridge/build/forge.classpath`, then run `bridge/build.sh`.
- `DEMONSTRATE_SCRIPT=<file>` makes the app run a list of steps (board setup, clicks, sample dialogs, screenshots);
  the step format is documented in `app/Sources/Demonstrate/DemonstrateApp.swift`.
- The bridge's `{"t":"setup","lines":[...]}` command replaces the board from Forge's game-state format
  (players `p0`..`p3`, `p0` is you). It clears every zone, so give each player a library. `"seed": N` beside the
  lines sets the seed of the board's dice, the AI's attack dice and all others, so the board plays the same way
  whatever was played before it (`skill_test.py`, the Kenrith boards of `defence_test.py`). The engine has one
  random stream for all its threads (`Main.GameDice`): `start` with a seed and a board with a seed set it, a game
  without a seed draws from SecureRandom. The turn number and the
  playable highlights are those of the new board straight away (`play_test.py setup_state`).

## Testing decks

To test a deck of your own, import it in the lobby (see "Importing a deck"); it is ready to play at once, in your
seat or an AI's. The edge-case test decks live in `decks/` instead (`[metadata]` with `Name=`, `[Commander]`, `[Main]`,
one `1 Card Name` per line; a set code is optional). A file put there shows up under "Test decks" the next time the
app starts. Either kind shows its tags below the deck rows when it is in your seat.

```bash
python3 -I -u bridge/deck_games.py -n 4 --jobs 2 "Atraxa Superfriends [B2]"
```

plays four games with that deck in the first seat and random precons in the others. Up to four decks can be named (a file
in `decks/`, a path, a precon's name, or `random`). An imported deck is played by its path,
e.g. `"engine/user/decks/commander/Thrasios & Tymna.dck"`. `--mode ai` (the default) seats four AIs; `--mode pass` puts the app's
human in the first seat, played by a script that only passes, which is the path the app itself uses. `--seed` picks the
random precons and the shuffles' starting point. For each game it prints:

- the winner and the turn count;
- how each player went out, in Forge's terms: life, poison, commander damage, empty library, conceded, a card's effect
  (with the card), or an opponent's card winning the game (with the card);
- the AI look-ahead errors in that game's engine log ("rollout failed", "Couldn't map"), and any other exception there;
- anything nobody could answer: a stalled prompt, an engine crash or error, a question asked in a game with no human.

The game log (`gN.log`) also has a `POOL` line whenever somebody's floating mana changes or is carried into another
step, e.g. `T37 POOL: END_OF_TURN: Kruphix, God of Horizons {G}x67`. While an AI is thinking the numbers can dip and come
back: it tries payments against its real pool.

In `--mode pass` the first seat never plays a card, so put the deck you want to watch in the second seat
(`--mode pass random "Ramirez Treasure [B3]"`).

It ends with the tags of every deck at the table. Each game's result (`gN.json`), game log and engine log are kept in
`build/deck_games/` (`--out`).

### Card tags

`Classifier.java` in the bridge tags cards from Forge's card scripts: `alt-win`, `self-loss`, `cant-lose`,
`opponents-cant-win`, `cant-win`, `opponents-cant-lose`, `poison`, `energy`, `mana-doesnt-empty`, `infinite-combo`.
`poison` is infect, toxic, poisonous or "poison counter" in the text; in a deck that has such a card, its proliferate
cards carry the tag too (Contagion Clasp in a poison deck, not in a planeswalker deck).
The engine sends the tags of the test decks with `ready` (`ours`), and of imported decks (`mine`, and again with every `myDecks`), and answers `{"t":"classify","decks":[...]}` for any deck.
`infinite-combo` marks cards whose whole two-card combo is in the deck; the list is `bridge/data/combos.txt`, taken from
Commander Spellbook by `python3 -I bridge/fetch_combos.py` (run it again to refresh).
