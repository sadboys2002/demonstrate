# Demonstrate

Commander, one human against three AI opponents, as a native macOS app.
The rules, the full card pool and the AI come from [Forge](https://github.com/Card-Forge/forge),
which runs as a hidden child process; everything you see is SwiftUI.

## Run

```bash
./run.sh
```

The first screen picks a deck for you and for each opponent from Forge's bundled
Commander precons. The engine takes 10–15 seconds to load the card pool.

## Layout

| Path | What it is |
|---|---|
| `app/` | The SwiftUI app (Swift package, `swift build`). |
| `bridge/` | ~1,400 lines of Java that run Forge headless and speak JSON lines on stdin/stdout. `bridge/build.sh` compiles it. |
| `bridge/full_game.py` | Plays one whole game with random precons and a human who only passes; used to look for AI look-ahead failures in the engine log. |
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
| `forge-ai-lookahead.patch` | The AI copies the game before each look-ahead. The copy threw, and the look-ahead was lost for as long as the situation lasted (often the rest of the game), on: a commander melded into another permanent (Bruna into Brisela); an effect card that had left the command zone (the monarch after it changed hands); a card that remembers an earlier object of a card that has since moved; a card left behind by a player who is out of the game. The copy now skips what it cannot find. A simulated turn also stops instead of throwing when something on the stack will not resolve. |

After changing Forge's source, save the change with `git diff > ../../patches/<name>.patch` from `vendor/forge`.

## Rebuilding Forge

```bash
cd vendor/forge && JAVA_HOME=../../tools/jdk/Contents/Home ../../tools/maven/bin/mvn -q -Dmaven.repo.local=../../tools/m2 -pl forge-gui -am -DskipTests install
```

Then run `bridge/build.sh`.

## AI lab

```bash
lab/lab.sh
```

then open http://127.0.0.1:8765. The lab plays four-player Commander games with only Forge AIs at the table and
shows how strong each AI configuration is, so a change to the AI can be judged by results instead of by feel.

- **An AI** is a profile (Forge's `res/ai/*.ai` or a variant in `lab/profiles/`), a search mode and an engine build.
  Search modes: *desktop max* is what the app does on a Mac (every profile raised to Forge's largest look-ahead),
  *profile search* uses the look-ahead sizes written in the profile, *no look-ahead* is Forge's plain rule-of-thumb AI.
  The engine build is a fingerprint of the forge-ai, forge-game and forge-core classes: after rebuilding Forge the
  lab sees a new build, and running workers restart onto it by themselves. Name builds in the dashboard header.
- **Experiments** are played in deals: four random precons, four games, the lineup moved one seat each game, so
  every AI plays every deck. A *challenge* puts one candidate against three copies of a field AI; the verdict says
  whether it wins more than the 25% an equal AI would. Telling 25% from 30% takes a few hundred games.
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

## Test hooks

`DEMONSTRATE_AUTOSTART=1`, `DEMONSTRATE_AUTOPILOT=<turn>` and `DEMONSTRATE_SNAPSHOT=<png>` make the app
start a game, play itself to a turn and save a picture of its window (see `DebugPilot`).

## Combat and prompts

- **Attacking:** on your declare-attackers step, pick who to aim at (the chips above OK, or click an opponent's
  name bar, or a planeswalker), then click creatures. Click an attacker again, or right-click → Remove from combat,
  to take it back. Cancel is "Alpha Strike" until something attacks, then "Call Back".
- **Blocking:** click an attacker, then the creatures that block it. Several blockers on one attacker is fine.
- **Damage:** Forge follows the current rules, so there is no blocker-ordering step. When damage can be split
  (several blockers, trample) a dialog asks for the split and enforces lethal-before-trample.
- **Stops:** the Stops button on the turn strip chooses the steps where the game waits for you.
  "Pass until end of turn" is in the … menu next to the prompt buttons.

## Tests

- `python3 -I -u bridge/combat_test.py` plays a human attack and a human block through the bridge on fixed boards.
- `python3 -I -u bridge/play_test.py` covers the rest of the human actions the same way: targeted spells, cancel,
  X costs, countering a spell on the stack, commander casting and tax, activated abilities, equip, undo, scry,
  modal spells, discard to hand size, pass-until-end-of-turn, planeswalkers (abilities, being attacked), vehicles,
  responding on an opponent's turn, library search, auras, tokens, flashback, sacrifice costs, the legend rule,
  conceding, a second game, dying to combat damage, and mulligans. Pass scenario names to run only some.
- After moving the project folder, replace the old path in `bridge/build/forge.classpath`, then run `bridge/build.sh`.
- `DEMONSTRATE_SCRIPT=<file>` makes the app run a list of steps (board setup, clicks, sample dialogs, screenshots);
  the step format is documented in `app/Sources/Demonstrate/DemonstrateApp.swift`.
- The bridge's `{"t":"setup","lines":[...]}` command replaces the board from Forge's game-state format
  (players `p0`..`p3`, `p0` is you). It clears every zone, so give each player a library.
