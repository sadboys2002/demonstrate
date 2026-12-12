# Design tool: plan

The goal is a design tool for fine-tuning how Demonstrate looks and feels: its colors, type sizes, corners, spacing and
motion. A change made in the tool should show up in the running app without a rebuild.

Status: **decided: Penpot, self-hosted under OrbStack, run by you** (2026-12-12). No app code has changed yet.
Phase 0 starts once you say Penpot is running. The open questions that remain are at the end.

## Recommendation: Penpot, self-hosted under OrbStack

**Decision (2026-12-12):** you host Penpot yourself under OrbStack, alongside Forgejo. You have no Figma or Sketch
account, so nothing argues for switching tools. Your setup is in `~/lab/penpot`, next to Forgejo's
`~/lab/compose.yaml`: Penpot 2.20.0 in a compose project of its own, also named `penpot`. Its address moves from
`penpot.orb.local` to **`https://penpot.lab.orb.local`**, to match `forgejo.lab.orb.local`. The steps that are left
are under [Setting up Penpot](#setting-up-penpot) below.

Penpot is the right choice, as you suggested. Run it in OrbStack next to Forgejo.

No design tool turns a canvas into SwiftUI. Figma's MCP server and the others write web code (React, Tailwind,
HTML). For a native app, only two things can really move from a design tool into the app:

1. **Design tokens**: named values such as colors, sizes, radii, opacity and numbers. The app reads them at run time.
2. **Reference pictures**: screenshots of the real app on boards, so you can mark them up, mock changes over them
   and compare.

So the useful question is which tool handles tokens best and lets Claude read and write them. Penpot wins on both:

- **Native tokens, close to the W3C format.** Penpot's tokens follow the Design Tokens Community Group format, which
  became a stable spec in October 2025. JSON import and export are built in. Penpot has the token types this app
  needs: color, opacity, border radius, sizing, spacing, dimension, number, font family, size and weight, letter
  spacing, typography (a composite), and shadow (a composite). Spacing, radius and type sizes are exactly where this
  app's values are scattered.
- **A script can read the tokens.** Since Penpot 2.20 (this month), the API returns a file's tokens. A small script
  can pull them and write the app's token file, with no clicking through an export dialog.
- **Claude can read and change the designs.** Penpot has an official MCP server, now in the main Penpot repository.
  It drives Penpot through the Plugin API, which can read and change tokens since 2.14. So Claude can do things like
  "make the panels a touch warmer" in Penpot itself, not only in a JSON file.
- **No account limits, and the data stays here.** It's free and open source, with no seat or plan rules. It runs
  on your Mac next to Forgejo.

Caveats: Penpot runs in the browser, not as a Mac app. Its MCP server only works while the Penpot MCP plugin is open
in a Penpot tab, because the plugin is the bridge. The token export's exact JSON shape needs checking in Phase 0.

### The alternatives

| | Penpot (self-hosted) | Figma | Sketch |
|---|---|---|---|
| Tokens out to the app | Native tokens in the W3C format; JSON export; API read (2.20) | Variables. The Variables REST API is Enterprise-only, so other plans export by hand or with a plugin | Color variables, text styles and layer styles, exported as Style Dictionary JSON or CSS, with a live link. **No spacing, radius or number tokens** |
| Claude reads designs | Official MCP server | Dev Mode MCP server (desktop or remote) | Built-in local MCP server (`run_code` has the whole SketchAPI) |
| Claude writes designs | Yes, through the Plugin API | Write to canvas: remote server only, Full seat (Dev seats: drafts only), free in beta and later charged by use | Yes, `run_code` |
| What its code output targets | n/a | React and Tailwind; SwiftUI only as a rough translation | Web-leaning |
| Cost and account | Free; an account on your own instance | A paid Full seat for real write access; an account at figma.com | A subscription; a Sketch account |
| Runs | In the browser, served from OrbStack | Desktop app or browser, in the cloud | Native Mac app, files stored locally |

- **Figma** has the best editor and the most polished MCP server. But its code generation, its main draw, targets
  the web and is wasted on SwiftUI. Writing to the canvas needs a paid Full seat. Getting variables out
  automatically needs Enterprise. It's the better choice only if you already pay for a Figma seat and prefer its
  editor.
- **Sketch** is the closest runner-up. It's a native Mac app with a local MCP server that has full read and write
  access. Its token export covers colors and text styles only. Most of the tuning this app needs is sizes, radii,
  spacing and motion, and Sketch would leave all of that in hand-written JSON.
- **Code-first canvases** such as Paper and Pencil keep designs as HTML or as files in the repository. They're
  built to produce web code, so they bring little to a SwiftUI app.

## What the app has today

`Theme` in `CardViews.swift` holds 9 base colors plus the card-frame and mana colors. Everything else is literal values
in the views:

- **Type:** 202 `.system(size:)` calls across 11 files, 33 of them in `Draft.swift`. They use 23 different literal
  sizes from 7 to 34 points, and 13 more calls compute a size. Most common: 11 (36 uses), 12 (35), 9 and 13 (21 each),
  10.5 (18) and 10 (17).
- **Corner radii:** 55 calls with 10 different literal values from 2 to 16. 6 is the most used, with 17.
- **Colors outside Theme:** `Color(red:…)` in `Animations.swift` (toxic, gold, glow), `CardViews.swift` (tan, frames)
  and `Draft.swift`. Many `.opacity(…)` washes.
- **Motion:** about 12 springs and easings, each tuned on its own. `Emotes.duration` is 3.2 seconds.
- **Sizes:** the inspector card is 250 points wide. The card aspect ratio, `Draft`'s grid spacing and many `.frame`
  and `.padding` values are scattered through the views.

Game rule thresholds such as `lethal` and `warnAt` aren't design values. They stay in code.

## How it works when done

```
 Penpot (tokens + boards)  ──pull script / Claude via MCP──▶  tokens.json  ──file watch──▶  running app redraws
        ▲                                                          │
        └──────── reference boards ◀── snap-screens script ◀── app test hooks (DEMONSTRATE_SNAPSHOT, SCRIPT)
```

- **One token file**, `app/Resources/demonstrate.tokens.json`, in the W3C format and tracked in git, is the source of
  truth for what ships. `make_app.sh` copies it into the app bundle.
- **An override** at `~/Library/Application Support/Demonstrate/tokens.json`, or the path in
  `DEMONSTRATE_TOKENS=<path>`, is what the running app watches while you tune. When you like the result, it's copied
  back to the repo file and committed.
- **The app reloads live.** A new `Tokens.swift` holds an `@Observable` token store. The members of `Theme` become
  computed properties that read from it. With the Observation framework (macOS 14, already our minimum), any view
  that reads a token during `body` redraws when that token changes. Call sites stay `Theme.ink`. Open sheets,
  scroll positions and the game keep their state, because nothing forces a rebuild from the root. A file watcher
  reloads the file about 100 ms after it changes, and copes with editors that replace the file. If the JSON is bad,
  the app keeps the last good values and shows a short notice.
- **Two levels of tokens.** *Primitives* are a palette and a scale: `color.green.500`, `font.size.11`, `radius.6`.
  *Roles* say where a value is used: `color.state.actionable`, `font.card-name`, `radius.panel`. The W3C format
  supports aliases, such as `"$value": "{font.size.11}"`. Views use roles only. Tuning then means changing a
  primitive, which moves everything that uses it, or pointing one role at a different primitive.
- **The parser reads Penpot's format** (settled in Phase 0): one group per token set plus `$metadata`, nested
  groups, and string values such as `"#RRGGBB"`, `"#RRGGBBAA"`, `"11"` and `"{alias}"`. It accepts an optional
  `px` suffix on numbers, in case a value is typed by hand.
- **Motion tokens are a small custom group.** W3C has `duration` and `cubicBezier`, but nothing for springs, and
  Penpot has neither. So springs are `number` tokens, `motion.spring.snappy.response` and `….damping`, which Penpot
  can store and edit.

## Phases

### Phase 0: Spike, no app code (done, 2026-12-12)
- [x] Claude Code reaches Penpot's MCP server and can read and change the open file.
- [x] A first token set built from today's `Theme` values is in Penpot, along with samples of the other types.
- [x] One app screenshot is on a board on a "Reference" page.
- [x] The 2.20 token API (`get-file-tokens`) returns the whole token set as one JSON document.
- [x] Editing a token in Penpot's own token panel updates the shapes bound to it, through aliases too.

#### What Phase 0 found

- **Versions.** Penpot is 2.20.0. The local MCP server is `@penpot/mcp@2.20.0`, chosen to match. npm's `stable`
  tag still points at 2.15.4. The plugin connects from `https://penpot.lab.orb.local` with no extra settings.
- **MCP tools.** The server offers five:
  - `execute_code`: runs JavaScript against Penpot's Plugin API in the open file.
  - `high_level_overview` and `penpot_api_info`: documentation.
  - `export_shape`: saves a shape as a PNG or SVG file.
  - `import_image`: puts a local picture on the canvas as an image-filled rectangle.

  A Claude session started after the server was registered gets these as tools. This session started earlier, so
  it reached the same server with plain JSON-RPC over HTTP.
- **Token storage.** Penpot keeps every value as a string. Colors are `"#RRGGBB"` or `"#RRGGBBAA"`; for example,
  `panelEdge`, which is white at 8%, is `"#FFFFFF14"`. Sizes and numbers have no unit: `"11"`, `"0.3"`. Aliases
  look like `"{color.base.panel}"`, and Penpot resolves them.
- **Token types.** The Plugin API offers 17: color, dimension, spacing, sizing, borderRadius, borderWidth, opacity,
  number, rotation, fontSizes, fontWeights, fontFamilies, letterSpacing, textCase, textDecoration, typography and
  shadow. There's no duration type, so springs and timings are `number` tokens, as planned.
- **Binding shapes to tokens.** `applyToken` binds a fill or a radius, and the shape takes the token's value.
  **The catch:** when a token's value changes through the Plugin API, shapes already bound to it don't update.
  Turning the set off and on doesn't help either; unbinding and binding again does. Changes made in Penpot's own token
  panel **do** update bound shapes, including through an alias: you changed `color.base.panel` to red, and the
  rectangle bound to `color.role.panel-fill` turned red. So only Claude's changes through MCP need a "bind again"
  pass over the component sheet (Phase 3), done by a small helper.
- **Reference boards.** `import_image` with a file path works. The existing snapshot
  `build/planechase_test/before.png` is 1280×828, which is 1x, so Phase 3 should capture at 2x.
- **The token API works.** Request
  `GET https://penpot.lab.orb.local/api/main/methods/get-file-tokens?file-id=<file id>` with the header
  `Authorization: Token <access token>` and `Accept: application/json`. The parameter has to be spelled `file-id`;
  `fileId` gets a 400. The response is in **Tokens Studio's flavor** of the W3C format, not the strict 2025.10 one.
  - At the top level there's one entry per token set (here `"Demonstrate"`), plus `$themes` and `$metadata`.
    `$metadata` holds `tokenSetOrder`, `activeSets` and `activeThemes`.
  - Inside a set, the dotted name becomes nested groups: `color.base.table` is `color → base → table`.
  - Each token is `{"$value": "#121A1C", "$type": "color", "$description": "…"}`. Values are the same strings the
    plugin shows, aliases included.
  - `$type` uses Penpot's own type names (`fontSizes`, `borderRadius`, `spacing`, `sizing`, `number`, `opacity`,
    `dimension`) rather than the W3C ones.

  **So the app's token file can be exactly this document.** The pull script saves the response unchanged. The app
  merges the active sets in `tokenSetOrder` order (later sets win), walks the groups and resolves aliases. It
  doesn't need to read the 2025.10 object shapes.
- **Keeping the access token.** It's in the macOS Keychain under the service name `penpot-demonstrate`, and
  scripts read it with `security find-generic-password -a "$USER" -s penpot-demonstrate -w`. To save it, use
  `-w "$(pbpaste)"` with the token copied to the clipboard. The interactive `-w` prompt stops reading at 128
  characters, and these tokens are 343.
- **What's in the file now.** The `demonstrate` file has a token set "Demonstrate" with 37 tokens: the 27 colors
  from `Theme`, `Animations` and `CardViews`, plus 10 samples of other types and aliases. Page 1 has a test board,
  "Phase 0 token test", and the "Reference" page has one game screenshot.
- **The source.** The colors were read from the current Swift code with a small script and turned into hex values;
  in the code they are `Color(red:green:blue:)`. They aren't committed yet. Phase 1 writes the token file into the
  repo.

## Setting up Penpot

You do these steps. Claude doesn't create accounts or change files outside the repo.

**What's already done in `~/lab/penpot`:** `compose.yaml` follows Penpot's official file
(`https://raw.githubusercontent.com/penpot/penpot/main/docker/images/docker-compose.yaml`) and pins 2.20.0. The
secret key and database password are your own, in `.env`, and telemetry is off. Today OrbStack serves it over HTTPS at
`penpot.orb.local` (frontend port 8080) and `mail.penpot.orb.local` (Mailpit). HTTPS is on in OrbStack, so the
clipboard works and session cookies can stay secure.

Penpot stays a separate compose project in its own folder, even though it sits beside Forgejo. Moving its eight
services into the `lab` project would put them in `lab`'s compose file and give them new volume names, which gains
nothing. Only the address changes, to match Forgejo's.

0. **Rename it to `penpot.lab.orb.local`.** Change two lines in `~/lab/penpot/compose.yaml`:
   - in `x-uri`: `PENPOT_PUBLIC_URI: https://penpot.lab.orb.local`
   - on `penpot-frontend`: `dev.orbstack.domains=penpot.lab.orb.local`
   - optionally, on `penpot-mailpit`: `dev.orbstack.domains=mail.penpot.lab.orb.local`

   There's no account yet, so nothing depends on the old address.
1. **Add one flag.** In `x-flags`, add `enable-access-tokens` to `PENPOT_FLAGS`. The token pull script in Phase 4
   needs it, and adding it now saves a restart later. `enable-mcp` is already there. The line becomes:
   `PENPOT_FLAGS: enable-login-with-password enable-registration disable-email-verification enable-smtp enable-mcp enable-access-tokens`
2. **Start it:** `cd ~/lab/penpot && docker compose up -d`. The file names the project `penpot`, so no `-p` is
   needed. Give the backend about 30 seconds, then open `https://penpot.lab.orb.local`.
3. **Memory:** Penpot publishes no minimum for one user. Expect roughly 1.5–2.5 GB across the eight containers. The
   backend JVM and the exporter's headless browser use the most, and Valkey is capped at 128 MB. OrbStack's limit
   here is 8 GB, which leaves room for Forgejo and the rest. `docker stats --no-stream` shows the real figure once
   it's running.
4. **Account:** sign up in the web page; registration is on and email verification is off. Then create an access
   token under Your account → Access tokens, for the Phase 4 pull script, and keep it somewhere private. It doesn't
   go in the repo. Alternatively:
   `docker exec -ti penpot-penpot-backend-1 python3 manage.py create-profile --skip-tutorial --skip-walkthrough`.
   That command needs the `enable-prepl-server` flag, which this setup leaves off.
5. **MCP: use the local server.** Penpot offers two MCP setups. The *remote* one runs in the `penpot-mcp`
   container at `https://penpot.lab.orb.local/mcp/stream`, with a key from Your account → Integrations → MCP Server.
   The *local* one runs on the Mac and can read local files. That's what Phase 3 needs to put the app's
   screenshots on boards, so use local:
   - In a terminal, run `npx -y @penpot/mcp@stable` and leave it running. It needs Node 20 or later; this Mac has
     26. It serves the MCP endpoint at `http://localhost:4401/mcp`, the plugin's WebSocket on port 4402, and the
     plugin itself at `http://localhost:4400/manifest.json`.
   - In Penpot, open a design file (make one called "Demonstrate"). Open the Plugins menu, choose Load from URL,
     and enter `http://localhost:4400/manifest.json`. Open the plugin and click **Connect to MCP server**. Keep its
     window open: closing it drops the connection.
   - Chrome and other Chromium browsers (version 142 and later) ask before a page at `penpot.lab.orb.local` may reach
     `localhost`. Allow it.
   - Register the server with Claude Code once, from the repo folder:
     `claude mcp add --transport http penpot http://localhost:4401/mcp`. A Claude session started before this
     command may need restarting to see the Penpot tools.
### Phase 1: Token file and live reload, colors only (done, 2026-12-12)
- `app/Resources/demonstrate.tokens.json` holds the 31 colors, in Penpot's format: one set, "Demonstrate".
  - `color.base.*`: the 9 colors of `Theme`.
  - `color.frame.*`: W, U, B, R, G, multi, land and colorless.
  - `color.mana.*`: W, U, B, R, G and C.
  - `color.effect.*`: lifeGain, lifeLoss, poison, chapter and meld (from `Animations.swift`).
  - `color.cardBack.*`: top, bottom and trim (from `CardBack`).

  Each token has a description saying where it's used. The four rarity colors in `Draft.swift` stay in code for
  now, because that file belongs to the draft work.
- `Tokens.swift` is an `@Observable` store.
  - It reads the app's file, then `~/Library/Application Support/Demonstrate/tokens.json` (left out of test runs),
    then `DEMONSTRATE_TOKENS=<path>`. Later files win token by token, so an override can hold just the tokens it
    changes.
  - It follows `$metadata`'s set order and active sets, resolves aliases, and reads `#RGB`, `#RRGGBB`, `#RRGGBBAA`,
    `rgb()` and `rgba()`.
  - It checks the files every 0.5 seconds. A file that doesn't parse keeps the last good values, and the problem
    goes to the log (`problem` holds it too). On-screen notices wait until `DemonstrateApp.swift` is free to edit.
- `Theme`'s members, the animation colors and the card back are now computed properties that read a token, with
  today's value written in as the fallback. The call sites didn't change. `DemonstrateApp.swift` and `Engine.swift`
  didn't change either: the store starts the first time a color is read.
- `make_app.sh` copies the token file into the app bundle.
- **Same look, confirmed.** Before and after snapshots of the same scenes were compared pixel by pixel at 2x: the
  lobby, a fixed board showing every frame color and the hand, and the card inspector. No pixel differs by more than
  2 levels out of 255 except where the game log text differs (the opponents' mulligans are random); the game board
  has 461 scattered pixels that differ by up to 8. The small differences come from storing colors as 8-bit hex.
  The scripts and pictures are in `build/tokens_test/`.
- **Live reload, confirmed.** During a game, an override file setting `color.base.panel` to dark red and
  `color.frame.G` to `{color.base.actionable}` changed the window with no restart: panels red, green frames in the
  actionable green. Deleting the file brought the window back exactly as it was.
- **Not done yet:** your installed copy in ~/Applications won't have any of this until it's rebuilt with
  `make_app.sh` and copied there.

### Phase 2: Move the scattered values into tokens (done for all but the draft files, 2026-12-12)
- **`Metric`** (in `Tokens.swift`) does for sizes what `Theme` does for colors: `Metric.font("help", 11)`,
  `Metric.space(...)`, `Metric.radius(...)`, `Metric.size(...)`, `Metric.border(...)`, `Metric.time(...)` read
  `font.help`, `space.*`, `radius.*`, `size.*`, `border.*` and `motion.*`. The number in the call is what the code had
  before, and the app uses it while the token is missing. They're read inside `body`, so a change redraws live.
- **441 roles, 530 calls** in CardViews, GameView, AskView, DeckImportViews, Animations, Emotes, KeywordIcons,
  Playmats and Planechase: 116 type sizes, 161 spacings, 89 sizes, 25 radii, 17 line widths and 33 motion values
  (durations, delays, springs; this answers open question 4 with "as tokens").
- **Primitives:** type sizes, spacing and radii point at a scale step of the same value: `font.help` is
  `{scale.font.11}`. That gives 50 steps, 23 of them type sizes (from 3 to 34). Tightening the type scale is now a
  matter of re-pointing roles in Penpot (open question 3).
- **`design/tokens-scan.py`** finds every `Metric` call and keeps the token file in step. It checks that a role has one
  value everywhere and that no name is both a token and a group. With `--write` it adds new roles, with a "Used in
  GameView.swift (3)" description so Penpot shows where a token is used, and removes roles that left the code. Run
  it after changing `Metric` calls, then `design/tokens-push.sh`.
- **Checked:** with every fallback put back in place, the code reads exactly as before. Snapshots of 15 screens
  matched: lobby, My Decks, import, the game in all three tile styles, the inspector, all five dialogs, and
  Planechase. The import and deck sheets, the lobby and the dialogs were identical to the pixel. The game screens
  differed only in the log, where mulligans are random, and in 416 antialiasing pixels. Live: an override that
  changes tile size, corner radius, name size and border width, dropped in mid-game, resized the battlefield at
  once. Removing it gave back the first picture exactly.
- **Penpot:** the push now adds a token's alias target before the alias, because Penpot refuses an alias that points
  at nothing. The file holds all 522 tokens, and a pull matches the repo file byte for byte.
- **Not done:** `DemonstrateApp.swift` (the lobby) and `Draft.swift` still have literal sizes. They belong to the
  draft session, so they wait until it is finished. Left as literals on purpose: opacities, dash patterns, rotation
  angles, the sparkle and drop spread math in Animations, and the AI emote pacing, which is behaviour rather than
  motion.
- **Live caveat:** an animation already playing keeps its timing; a change to `motion.*` applies from the next event.

### Phase 3: Reference boards and a component sheet in Penpot (done, 2026-12-12)
- **`design/snap-screens.py [--app <binary>] [name ...]`** runs the app with its test hooks and writes a 2x picture
  of each screen to `build/screens/`, plus `screens.json` listing them with titles. It takes about six minutes for
  20 screens:
  - lobby, My Decks and deck import
  - the game in all three card styles, at main phase on a fixed board
  - the inspector, combat while declaring attackers, a spell on the stack, a life-loss animation and an emote
  - the five kinds of question
  - Planechase
  - the three Booster Draft screens: choosing a set, picking, and the deck builder. A draft run to the end is
    deleted again from Forge's draft folder.
  The app's behaviour doesn't change, and test runs leave your settings alone.
- **`design/screens-upload.py`** puts them on Penpot's **Reference** page, one board per screen, named with its title,
  the app's version and the date, four to a row. It owns that page: each run replaces its boards. Draw over them on a
  page of your own.
- **`design/component-sheet.js`** (run it with `design/penpot-mcp.py code design/component-sheet.js`) draws the
  **Components** page, with every color, size, radius, line width and type size bound to its token. It owns that page
  and redraws it from scratch each time. It holds:
  - every color token
  - card tiles in each state (plain, actionable, selectable, chosen, attacked), with their badges and pills
  - text-only tiles in every frame color
  - mana pips
  - an opponent's seat panel
  - a question dialog
  - the type scale: each of the 23 sizes drawn at its size, with the roles that use it, for open question 3
  It's a token test bench rather than a pixel copy: shapes sit at fixed positions, so a wider tile doesn't push its
  strength box along. The Reference page has the real screens.
- **Edits in Penpot's Tokens panel** show on the sheet at once, and in the app through `design/tokens-pull.sh`.
- **Pushes re-bind.** A token value changed through the plugin doesn't redraw the shapes bound to it, and applying a
  token a shape already has *removes* it, as clicking it in the panel does. Bindings also land a moment after the
  call. So `design/tokens-push.sh` now ends by applying every binding twice, off and then on, with a pause after
  each pass. Checked: a push that widened tiles, rounded the corner scale step and turned the green frame pink
  redrew the sheet that way. Pushing the repo file back gave a picture identical to the start, and all 439
  bindings were still there.
- **Not covered:** the sheet doesn't draw the lobby or draft parts, because those files have no size tokens yet
  (Phase 2's "Not done").

### Phase 4: Sync (colors done, 2026-12-12)
Brought forward ahead of Phases 2 and 3, so colors can be tuned now. The scripts carry over unchanged to sizes and
motion once Phase 2 turns those into tokens.

- **`design/tokens-pull.sh [--watch] [file]`** calls `get-file-tokens` with the access token from the Keychain. It
  writes the result to `~/Library/Application Support/Demonstrate/tokens.json`, the override every copy of the app
  watches (test runs excepted). With `--watch` it pulls every 2 seconds and writes only when something changed. It
  swaps the file in one step, so the app never reads half a file.
- **`design/tokens-keep.sh [--leave] [file]`** copies the override over `app/Resources/demonstrate.tokens.json`,
  ready to commit, and removes the override unless you pass `--leave`.
- **`design/tokens-push.sh [file]`** makes Penpot's sets match a token file exactly: it adds, updates and removes
  tokens, and sets the active sets. It goes through the local MCP server, so the plugin must be connected. The first
  push replaced the Phase 0 set: 8 tokens added, 1 updated (the red test panel back to `#1C2629`) and 14 removed.
  The Phase 0 test board went too. A pull afterwards matched the repo file in every name, value, type and
  description.
- **`design/tokens-normalize.py`** writes token files in one stable shape: keys sorted, hex colors in capitals, two-
  space indents. Penpot sends keys in any order, so without it every keep would reshuffle the whole file. A round
  trip from Penpot through a keep now gives a byte-for-byte copy of the repo file.
- **`design/penpot-mcp.py`** is a small client for the local MCP server (`list`, `call`, `code <file.js | ->`). The
  push uses it, and so can a Claude session that started before the server was registered.
- **Tested end to end** (`build/tokens_test/e2e/`): during a game, with `tokens-pull.sh --watch` running, two
  tokens were changed in Penpot (`color.frame.R` and `color.base.panel`). The pull picked them up within a second,
  and the window showed purple panels and pink-red frames with no restart. Pushing the repo file back restored the
  window exactly; the only difference was an opponent's emote bubble.

**Tuning colors day to day:**
1. Keep the Penpot MCP server running (`npx -y @penpot/mcp@2.20.0`). This is only needed for pushes and for Claude.
2. Run `design/tokens-pull.sh --watch` in a terminal.
3. Play or open the app; a copy built with Phase 1 or later. Change colors in Penpot's Tokens panel, or ask Claude
   to. The app follows within about 2 seconds.
4. Happy with it: stop the watch, run `design/tokens-keep.sh`, and commit `app/Resources/demonstrate.tokens.json`.
   Not happy: `design/tokens-push.sh` puts Penpot back to the repo's values, and the next pull follows.

### After the phases (2026-12-12)
- **Safer sync (23542db):** `tokens-keep.sh` stops if it would drop tokens the repo has (`--force`);
  `tokens-push.sh --dry-run` previews a push; `tokens-scan.py` treats a token that differs from the code's fallback as
  a note, and `--sync-code` rewrites the fallbacks to the token file's values.
- **Type scale (cfefa4a), open question 3:** 10 steps (8, 9, 10, 11, 12, 13, 15, 18, 22, 30) in place of 22.
- **Lobby, overlays and draft screens (58d25c4):** `DemonstrateApp.swift` and `Draft.swift` read tokens like the game
  views: 650 roles, 726 tokens, the rarity colors included. Sizes off the type scale moved onto it. The sheet has
  "Lobby and overlays" and "Booster draft" sections.
- **On-screen notice:** `TokenNotice` shows a small note in the window's corner while an override file is in use or a
  token file has a problem. Test runs hide it; `DEMONSTRATE_TOKEN_NOTICE=1` shows it for a snapshot.
- **Slower plugin runs:** with 726 tokens the push and the sheet redraw can run past the MCP client's 120 seconds.
  Penpot finishes them anyway; wait before the next plugin call, and check with a pull that Penpot matches.

- **Review leftovers, fixed:** the app and the scan read Penpot's arithmetic (`{scale.font.11} * 1.5`, + - * / and
  parentheses); a snapshot waits for the card pool instead of catching the loading screen; `tokens-pull.sh` checks
  the certificate (no `curl -k`).

### Phase 5: A tuning panel inside the app (done, 2026-12-12)
Some of the feel only makes sense live: springs, hover states, emote timing.

- **Opening it:** Design > Tuning Panel (Option-Command-T), or start the app with `DEMONSTRATE_TUNE=1`.
  `DEMONSTRATE_TUNE=<text>` opens it already searching for that text, e.g. `lobby` or `motion.emote`.
- **What it shows** (`TuningPanel.swift`): every token, with a search over names and "Used in" notes, a group filter
  (Colors, Type, Spacing, Radii, Sizes, Lines, Motion, Scales) and "Changed only". A color has a color well. A role
  that points at a scale step has a menu of that scale's steps. Any other number has a slider from nought to three
  times its shipped value. The field beside each takes any value Penpot would, arithmetic and references included.
  The arrow puts one token back; Reset All removes the override file.
- **Where changes go:** at once to the override file the app already watches, `~/Library/Application
  Support/Demonstrate/tokens.json` (or `DEMONSTRATE_TOKENS`), and the app redraws. The file is a whole token
  document, so `design/tokens-keep.sh` keeps it like a pull, and `design/tokens-push.sh` then sends it to Penpot.
  When nothing differs from the shipped values any more, the file is removed.
- **Not together with the watch:** `design/tokens-pull.sh --watch` writes the same file and would undo the panel's
  changes within two seconds.
- **Checked:** four changes made the panel's way (a color, a type role re-pointed, a duration, a width given as
  arithmetic) wrote a document with all 726 tokens and only those four values different, and the lobby redrew with
  them. Pictures of the panel show the three kinds of control and the changed rows marked. The sliders, color wells
  and menus haven't been operated by hand yet, nor the menu item clicked: those are yours to try.
- **Test hooks:** `DEMONSTRATE_TUNE_SET="name=value;name=value"` makes changes as the panel would, and a snapshot
  also writes `<name>.tuning.png` when the panel is open.

## Open questions for you

Settled:
- Penpot is self-hosted under OrbStack, run by you, alongside Forgejo at `penpot.lab.orb.local`. Its compose
  project lives in `~/lab/penpot`.
- You create the Penpot account yourself.
- You have no Figma or Sketch account, so Penpot stays the pick. (This reads your "I don't have an account for
  either" as meaning Figma and Sketch. Say if you meant something else.)

1. **Which side wins?** I suggest the repo's token file is what ships, and Penpot is where you edit. If both
   changed, the pull script shows the difference instead of overwriting.
2. **Should your installed copy take overrides?** I suggest the app in ~/Applications always watches
   `Application Support/Demonstrate/tokens.json` if that file exists, so you can tune the copy you actually play.
   The other choice is development builds only, through `DEMONSTRATE_TOKENS`.
3. **Merge the type sizes now or later?** Phase 2 keeps every current size as it is. Should Claude propose a scale
   of about 9 sizes in Penpot afterwards, or do you want to work that out yourself?
4. **Motion as tokens?** Springs and durations as `number` tokens, so they're tunable in Penpot and the panel, or
   leave motion in code?
5. **Phase 5:** do you want the in-app tuning panel?

## Sources

- [Penpot: Design tokens user guide](https://help.penpot.app/user-guide/design-tokens/)
- [Penpot: Design tokens with Penpot](https://penpot.app/blog/design-tokens-with-penpot/)
- [Penpot 2.20 release notes (token API, MCP)](https://penpot.app/dev-diaries)
- [AlternativeTo: Penpot 2.20 arrives with AI workflows](https://alternativeto.net/news/2026/12/penpot-2-20-arrives-with-ai-workflows-webgl-performance-boost-and-smarter-design-tokens/)
- [Penpot 2.14 release notes (tokens in the Plugins API)](https://penpot.app/release-notes/2-14-come-together)
- [Penpot self-hosting with Docker](https://help.penpot.app/technical-guide/getting-started/docker/), [MCP setup](https://help.penpot.app/mcp/), [MCP README](https://github.com/penpot/penpot/blob/develop/mcp/README.md)
- [Penpot MCP server](https://penpot.app/ai/mcp-server) and the [community forum post](https://community.penpot.app/t/penpot-mcp-server-showcase-ask-for-help/10040)
- [Smashing Magazine: Penpot is experimenting with MCP servers](https://smashingmagazine.com/2026/01/penpot-experimenting-mcp-servers-ai-powered-design-workflows/)
- [W3C Design Tokens Format Module 2025.10](https://www.w3.org/community/reports/design-tokens/CG-FINAL-format-20251028/)
- [Figma MCP server](https://developers.figma.com/docs/figma-mcp-server/), [write to canvas](https://developers.figma.com/docs/figma-mcp-server/write-to-canvas), [plans and permissions](https://developers.figma.com/docs/figma-mcp-server/plans-access-and-permissions)
- [Sketch MCP server](https://sketch.com/docs/mcp-server), [Sketch design token export](https://sketch.com/updates/design-tokens)
