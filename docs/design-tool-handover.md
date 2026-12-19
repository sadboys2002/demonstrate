# Design tool: where it stands (2026-12-12)

A handover for a new chat. The full plan, with findings and test results, is in `docs/design-tool-plan.md`.

## The setup

- **Penpot 2.20.0, self-hosted** under OrbStack at https://penpot.lab.orb.local. Its compose project is in
  `~/lab/penpot`, next to Forgejo. The design file is "demonstrate", id `a2940bc6-1b97-802d-8009-160a22243be9`.
- **Access token:** in the macOS Keychain, under service `penpot-demonstrate`. The pull script reads it from there.
- **Local Penpot MCP server:** `npx -y @penpot/mcp@2.20.0`, at http://localhost:4401/mcp. It is registered in Claude
  Code for this project as `penpot`, and it ran in the Terminal panel tab "penpot mcp". Pushes, the screen upload and
  the component sheet need it running, and they need the Penpot MCP plugin connected in the open file: in Penpot,
  Plugins, load `http://localhost:4400/manifest.json`, then Connect. The plugin sometimes drops; reconnect it. The
  pull doesn't need the MCP server.
- **`design/penpot-mcp.py`** is a small client for that server: `list`, `call <tool> '<json>'`, and
  `code <file.js | ->` to run Plugin API JavaScript. A session can use it even if the `penpot` tools aren't loaded.

## Done (pushed up to dd5856c on 2026-12-12; anything later is local)

| Phase | What | Commit |
|---|---|---|
| 0 | Spike: MCP reads and writes the file, the token API works, token binding works, with one catch (below) | plan docs |
| 1 | `Tokens.swift`: color tokens from `app/Resources/demonstrate.tokens.json`, reloaded live (twice a second) | b181316 |
| 4 | `design/tokens-pull.sh [--watch]`, `tokens-keep.sh`, `tokens-push.sh`, `tokens-normalize.py` | 8cae856 |
| 2 | `Metric` in Tokens.swift: type sizes, spacing, radii, sizes, line widths and motion as roles across the game views; `design/tokens-scan.py` keeps the token file in step | 51ee0f5 |
| 3 | `design/snap-screens.py` (20 screens), `screens-upload.py` (Penpot "Reference" page), `component-sheet.js` (Penpot "Components" page, shapes bound to tokens); pushes re-bind bound shapes | 679536d |
| Review | `tokens-keep.sh` stops if it would drop tokens (`--force`); `tokens-push.sh --dry-run`; `tokens-scan.py --sync-code`; the sparkle and drop steps are `size.*` tokens | 23542db |
| Type scale | 10 steps (8, 9, 10, 11, 12, 13, 15, 18, 22, 30) in place of 22; the code's fallbacks synced | cfefa4a |
| 2, the rest | The lobby, overlays and draft screens (`DemonstrateApp.swift`, `Draft.swift`) read tokens; rarity colors are tokens; `TokenNotice` shows on screen when an override is in use or a token file has a problem; the sheet has lobby and draft sections | 58d25c4 |
| Review | The app and the scan read Penpot arithmetic (`{scale.font.11} * 1.5`); a snapshot waits for the card pool; the pull checks the certificate | 02aa9ae, 718704c |
| 5 | The tuning panel (`TuningPanel.swift`): Design > Tuning Panel (Option-Command-T) or `DEMONSTRATE_TUNE=1` | 29d3550 |
| Menu | The main menu (`MainMenu.swift`) in place of the lobby: Play, Stats, Manage, Settings in a right-hand pane, with `menu.*` tokens; the sheet's lobby section redrawn as the menu pane; nine menu screens in `snap-screens.py` | 7d1580f |
| Restyle | The clean modern look from the design critique: `Style.swift` (accent color, button hierarchy, the app's own pop-up, segmented, switch, stepper and field, surfaces with depth), the menu, Commander setup, Settings and the game's side column rebuilt on it; text floor of 11; `design/brand-guide.py` writes `docs/brand-guide.html` | 88c19e7 |
| Restyle, the rest | Commander art on the seat rows (the engine sends each precon's commanders), the turn strip in five parts, larger zone counts, the draft panes as cards, the whole pop-up clickable (found by clicking it), `DEMONSTRATE_SEATS`, a Controls section on the component sheet | ca41666 |
| Pop-ups clicked | Every pop-up opened and a choice made by hand in a test copy (seat decks, both playmat menus, practice opponent, import commander and second commander, a question's value list); the chosen item had two ticks, now one; `{"ask": "pick"}` shows a sample question with a value list | 4afcdab |
| One palette | Every color a step of one neutral family or of six hues; a warning orange; `Theme.wash` and `Theme.shade` in place of 89 ad-hoc white and black opacities; no system colors; three aliases (Saga chapter, meld, card-back trim); a violet card back; test runs open at 1280 × 800 so reference pictures match across displays | dd5856c |

- **The token file** holds 874 tokens: 50 colors, 774 roles and 50 scale steps. Type sizes, spacing and radii point at
  a primitive, e.g. `font.help` = `{scale.font.11}`. Penpot's "Demonstrate" set matched the repo file byte for byte
  at the last pull (2026-12-12).
- **The installed app** in `~/Applications/Demonstrate.app` is version dd5856c, with everything up to the single palette
  (Stats and the new look included). The copy it replaced is in the Trash.
- **Penpot's Mockups page** is the user's: a blank 1280 × 800 board ("Screen name") and a board of notes. No script
  clears it. The user draws new screens there for Claude to build; read a board with the MCP tools (its shapes, the
  tokens they are bound to, and an exported picture) and build the SwiftUI view from it with `Theme` and `Metric`.
- **Penpot's Reference page** was retaken at dd5856c (2026-12-12): 27 screens, nine of them the main menu's pages.
  The Components page was redrawn at dd5856c, with a Controls section.
- **Checked each time:** snapshot comparisons, a live override that changed the running app and reverted exactly, and
  a pull that matched the repo after each push.

## How tuning works

In Penpot:
1. Run `design/tokens-pull.sh --watch`. It writes `~/Library/Application Support/Demonstrate/tokens.json`, which every
   copy of the app watches (test runs ignore it). The app shows "Design override: tokens.json" in its corner.
2. Change tokens in Penpot's Tokens panel. The app and the Components page follow within about 2 seconds.

In the app:
1. Open Design > Tuning Panel. Change a token with its color well, step menu, slider or field. It writes the same
   override file, as a whole token document, and the app redraws at once.
2. Don't run the watch at the same time: it writes the same file and would undo the panel's changes.

Either way:
- To keep the result: `design/tokens-keep.sh`, then `design/tokens-scan.py --sync-code`, then commit the token file
  and the Swift files the sync touched. After keeping the panel's changes, `design/tokens-push.sh` sends them to
  Penpot.
- To undo: Reset All in the panel or delete the override file; `design/tokens-push.sh` puts Penpot back to the
  repo's values (`--dry-run` shows what it would change first).
- After changing `Metric` calls in code: run `design/tokens-scan.py --write`, then `design/tokens-push.sh`.
- To refresh the reference screens: `swift build -c release` in `app/`, then `design/snap-screens.py` (about 9 min),
  then `design/screens-upload.py`.
- To redraw the sheet: `design/penpot-mcp.py code design/component-sheet.js`.

## Gotchas learned

- `get-file-tokens` needs the parameter `file-id`; `fileId` gets a 400.
- Penpot's tokens are 343 characters, but the interactive `security -w` prompt cuts input at 128. Save the token from
  the clipboard with `-w "$(pbpaste)"`.
- **Plugin API:** a token value changed through the plugin doesn't redraw bound shapes, and applying a token a shape
  already has **removes** it. Bindings also land a moment later, so a re-bind is apply, pause, apply, pause. The push
  does this.
- **Slow plugin runs:** with 726 tokens the push and the sheet redraw can pass the MCP client's 120-second limit. The
  client reports a timeout, but Penpot carries on and finishes. Wait before the next plugin call (it queues behind
  the running one and times out too), then confirm with a pull that Penpot matches the repo.
- Penpot refuses an alias whose target doesn't exist yet, so the push adds targets first.
- `createText("")` returns null, and the default font has no weight 500.
- A bound fill is solid: a shape that should be a wash of a token color can't be bound to it.
- `export_shape` only works for shapes on the page that is open in Penpot.
- `tools/` is gitignored (it's the local JDK and Maven), so the scripts live in `design/`.
- `make_app.sh` doesn't update `~/Applications/Demonstrate.app`. Quit it, move it to the Trash, then
  `ditto build/Demonstrate.app ~/Applications/Demonstrate.app`.
- A test run (any `DEMONSTRATE_` test hook) reads no override file unless `DEMONSTRATE_TOKENS=<file>` is set, hides
  `TokenNotice` unless `DEMONSTRATE_TOKEN_NOTICE=1`, and the tuning panel can't write without `DEMONSTRATE_TOKENS`.
  `DEMONSTRATE_TUNE_SET="name=value;name=value"` makes changes the panel's way, and a snapshot also writes
  `<name>.tuning.png` when the panel is open.

## The palette is shared with the suite (2026-12-13)

demonstrate is one app of a suite; proxyforge wears the same look. The colors both use (`color.base.*`,
`color.wash.*`, `color.shade.*`) are stated once, in `/Volumes/ExDev/dev-ui/suite.tokens.json`, its own small
repository. The three groups in `app/Resources/demonstrate.tokens.json` are this app's copy.

- **Don't change those three groups here.** Change the palette in `dev-ui`, then run
  `python3 /Volumes/ExDev/dev-ui/suite-sync.py --all`, which writes it into every app's token file (values and
  types only; the descriptions here stay), then `python3 design/brand-guide.py` and a push to Penpot.
- `python3 /Volumes/ExDev/dev-ui/suite-sync.py --check` changes nothing and lists any difference.
- A color tuned in Penpot or the tuning panel that belongs to those groups goes into `dev-ui` first, or the
  next sync puts the old value back.
- Everything else in the token file (mana, frames, rarities, effects, sizes, spacing, type) is this app's own.

## Still open

- **The tuning panel hasn't been operated by hand.** Its sliders, color wells, step menus and the Design menu item
  were checked only through snapshots and `DEMONSTRATE_TUNE_SET`. The user is trying it in the installed app.
- **Seen on 2026-12-13, looked right:** the tournament screens (round 1, over), the game-over, out-of-the-game and
  engine-error overlays, and the import sheet's warnings are now pictures of `design/snap-screens.py` (33 in all,
  about fifteen minutes). `design/snap-motion.py` records the animations a still can't show (life lost and gained,
  poison, a Saga's chapter, a card turning over, a meld, the planar die's two glows) as `build/motion/<name>.gif`,
  with the app's new script steps `{"frames": ...}` and `{"roll": ...}`. A board for a script is always given whole
  (`board(...)` in snap-screens): Forge crashes on one without the turn and the active player.
- **Meld animation fixed:** it was skipped whenever the engine sent the state with the two halves
  in exile before the melded card; `Animations.events` now also reads a meld from exile.
- **The tournament screens fill the window (2026-12-13, local):** the rounds stand side by side as match cards, and
  "Your deck" (colors, curve, the cards) takes the rest. Its eleven new roles went to Penpot on 2026-12-13.
- **Check which Penpot file the plugin is in before any push or upload.** On 2026-12-13 it was connected in the
  `proxyforge` file, not this app's: `screens-upload.py` replaced proxyforge's Reference page (32 shapes) with this
  app's 33 screens, and `tokens-push.sh` left an inactive `Demonstrate` set of 328 tokens there before it failed.
  The stray set was removed the same day. This app's own Penpot file got the 33 screens and the new tokens later that day (the
  two tournament boards are labelled d2880a8 but show the layout of 1611c92).
  `penpot-mcp.py code` now refuses any file but this app's (by file id, the one `tokens-pull.sh` reads), which
  covers the push, the upload and the component sheet; `PENPOT_FILE_ID=any` turns the check off. With several files connected at once the
  client sends every call to the session on this app's file, picked by id. proxyforge's Reference page was put
  back the same day with proxyforge's own upload. A script that
  throws in Penpot now also ends the client with exit 1 (it used to exit 0).
- **The component sheet's sizing helper** (`value()` in `component-sheet.js`) reads plain values and whole-value
  aliases only, so a token given as arithmetic would size the sheet's fixed-position shapes wrongly. No token uses
  arithmetic today.
- **Pushed once, on the user's say-so:** on 2026-12-12 the user had all 45 local commits on `main` pushed to the
  Forgejo remote, up to 627d09d (this work and the other chats' draft mode, Planechase, playmats, emotes, animations
  and keyword icons). That was a one-time go-ahead: commits after 627d09d wait for the user's testing again.
  The user then had 5fb9fab (this file) and dd5856c (the single palette) pushed the same day, each on request.
- Not tokenized, on purpose: opacities, dash patterns, rotation angles, sparkle and drop math, AI emote pacing, the
  window's minimum size, and the draft card face's sizes that scale with the card's width.

## House rules for this checkout

- Several chats share `/Volumes/ExDev/demonstrate`. Stay on `main` and never switch branches, stash or reset. Don't
  touch the ai-lab worktree.
- Commit only your own files, by path. End each message with the co-author line your own session gives you.
- **Never push** unless the user says so in that chat: nothing goes up until the user has tested it. The push of
  2026-12-12 covered the commits up to 627d09d only; 5fb9fab and dd5856c went up later that day, each asked for.
- Check `git status` before editing `Draft.swift`, `Engine.swift` or `DemonstrateApp.swift`: another chat may have
  them open.
- Don't sign up for or install anything that needs an account without asking.

## Prompt for the new chat

> Continue the Demonstrate design-tool work. Read `docs/design-tool-handover.md` first, then `docs/design-tool-plan.md`.
> Every phase of the plan is done and pushed (up to dd5856c): tokens for the whole app, the Penpot sync, the reference
> screens and component sheet, the 10-step type scale, the in-app tuning panel and the restyle. Penpot runs at
> penpot.lab.orb.local. The local Penpot MCP server is `npx -y @penpot/mcp@2.20.0`; check it's running, and ask me to
> connect the plugin if `design/penpot-mcp.py list` or a push fails. Follow the house rules in the handover: stay on
> main, commit only your files, never push.
> Next: [say what you found when trying the tuning panel and the new sizes, or what you want tuned].
