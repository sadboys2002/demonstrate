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

## Done (all commits local, none pushed)

| Phase | What | Commit |
|---|---|---|
| 0 | Spike: MCP reads and writes the file, the token API works, token binding works, with one catch (below) | plan docs |
| 1 | `Tokens.swift`: 31 color tokens from `app/Resources/demonstrate.tokens.json`, reloaded live (twice a second) | b181316 |
| 4 (colors) | `design/tokens-pull.sh [--watch]`, `tokens-keep.sh`, `tokens-push.sh`, `tokens-normalize.py` | 8cae856 |
| 2 | `Metric` in Tokens.swift: 441 roles in 530 calls (type sizes, spacing, radii, sizes, line widths, motion) across the game views; `design/tokens-scan.py` keeps the token file in step | 51ee0f5 |
| 3 | `design/snap-screens.py` (20 screens), `screens-upload.py` (Penpot "Reference" page), `component-sheet.js` (Penpot "Components" page, every shape bound to tokens); pushes now re-bind bound shapes | 679536d |

- **The token file** holds 522 tokens: 31 colors, 441 roles and 50 scale steps. Type sizes, spacing and radii point at
  a primitive, e.g. `font.help` = `{scale.font.11}`. Penpot's "Demonstrate" set matches the repo file byte for byte.
- **The installed app** in `~/Applications/Demonstrate.app` is version 51ee0f5 (Phase 2), so it reads color and size
  tokens. Phase 3 changed no app code.
- **Checked each time:** snapshot comparisons showed no visible change. A live override changed the running app and
  reverted to the exact picture.

## How tuning works

1. Run `design/tokens-pull.sh --watch`. It writes `~/Library/Application Support/Demonstrate/tokens.json`, which every
   copy of the app watches (test runs ignore it).
2. Change tokens in Penpot's Tokens panel. The app and the Components page follow within about 2 seconds.
3. To keep the result: `design/tokens-keep.sh`, then commit `app/Resources/demonstrate.tokens.json`.
4. To undo: `design/tokens-push.sh` puts Penpot back to the repo's values.
5. After changing `Metric` calls in code: run `design/tokens-scan.py --write`, then `design/tokens-push.sh`.
6. To refresh the reference screens: `swift build -c release` in `app/`, then `design/snap-screens.py` (about 6 min),
   then `design/screens-upload.py`.
7. To redraw the sheet: `design/penpot-mcp.py code design/component-sheet.js`.

## Gotchas learned

- `get-file-tokens` needs the parameter `file-id`; `fileId` gets a 400.
- Penpot's tokens are 343 characters, but the interactive `security -w` prompt cuts input at 128. Save the token from
  the clipboard with `-w "$(pbpaste)"`.
- **Plugin API:** a token value changed through the plugin doesn't redraw bound shapes, and applying a token a shape
  already has **removes** it. Bindings also land a moment later, so a re-bind is apply, pause, apply, pause. The push
  does this.
- Penpot refuses an alias whose target doesn't exist yet, so the push adds targets first.
- `createText("")` returns null, and the default font has no weight 500.
- `tools/` is gitignored (it's the local JDK and Maven), so the scripts live in `design/`.
- `make_app.sh` doesn't update `~/Applications/Demonstrate.app`. Quit it, move it to the Trash, then
  `ditto build/Demonstrate.app ~/Applications/Demonstrate.app`.

## Still open

- **Lobby and draft sizes: done (58d25c4).** `DemonstrateApp.swift` and `Draft.swift` read tokens; 650 roles, 726
  tokens in the repo and in Penpot. The sheet has lobby and draft sections, and the Reference page was retaken.
  `TokenNotice` shows on screen when an override is in use or a token file has a problem.
- **Slow plugin runs:** the push and the sheet redraw can pass the client's 120-second limit and still finish in
  Penpot. Wait, then confirm with a pull.
- **Review leftovers: all fixed.** The app and the scan read Penpot arithmetic, snapshots wait for the card pool,
  and the pull checks the certificate.
- **Open question 3, type scale: settled.** 10 steps (8, 9, 10, 11, 12, 13, 15, 18, 22, 30) in place of 22; 37
  `font.*` roles re-pointed, the code's fallbacks synced. The repo file and Penpot both hold 509 tokens. The installed
  app in `~/Applications` is version 29d3550, with everything up to the tuning panel.
- **Added in 23542db:** `tokens-keep.sh` stops if it would drop tokens (`--force`), `tokens-push.sh --dry-run`,
  `tokens-scan.py --sync-code`; the sparkle and drop steps are `size.*` tokens now.
- **Open question 5, the tuning panel: built.** Design > Tuning Panel (Option-Command-T) or `DEMONSTRATE_TUNE=1`.
  It writes the same override file as the pull, as a whole document, so keep and push work on it. Don't run it with
  `tokens-pull.sh --watch`. Its sliders, color wells and menus haven't been tried by hand yet.
- Not tokenized, on purpose: opacities, dash patterns, rotation angles, sparkle and drop math, and AI emote pacing.

## House rules for this checkout

- Several chats share `/Volumes/ExDev/demonstrate`. Stay on `main` and never switch branches, stash or reset. Don't
  touch the ai-lab worktree.
- Commit only your own files, by path. End each message with
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Never push:** nothing goes up until the user has tested it.
- Don't edit `Draft.swift`, `Engine.swift` or `DemonstrateApp.swift` while the draft session is working on them.
- Don't sign up for or install anything that needs an account without asking.

## Prompt for the new chat

> Continue the Demonstrate design-tool work. Read `docs/design-tool-handover.md` first, then `docs/design-tool-plan.md`.
> Phases 0–3 and the color part of Phase 4 are done and committed locally. Penpot runs at penpot.lab.orb.local. The
> local Penpot MCP server is `npx -y @penpot/mcp@2.20.0`; check it's running, and ask me to connect the plugin if
> `design/penpot-mcp.py list` or a push fails. Follow the house rules in the handover: stay on main, commit only your
> files, never push.
> Next: [pick one: (a) propose a tighter type scale of about 9 steps by re-pointing font.* roles in Penpot, so I can
> review it on the Components page and in the app; (b) build the Phase 5 in-app tuning panel; (c) tokenize the lobby
> and draft screens if the draft session is finished].
