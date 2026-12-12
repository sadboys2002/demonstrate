# Design tool: plan

The goal is a design tool for fine-tuning how Demonstrate looks and feels: its colors, type sizes, corners, spacing and
motion. A change made in the tool should show up in the running app without a rebuild.

Status: **for review.** No app code has changed yet. The open questions are at the end.

## Recommendation: Penpot, self-hosted under OrbStack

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
- **The parser is lenient.** It reads both the stable 2025.10 shapes (color as `{colorSpace, components}`,
  dimension as `{value, unit}`) and the older string shapes (`"#5DC785"`, `"12px"`), whichever Penpot's export
  turns out to use.
- **Motion tokens are a small custom group.** W3C has `duration` and `cubicBezier`, but nothing for springs, and
  Penpot has neither. So springs are `number` tokens, `motion.spring.snappy.response` and `….damping`, which Penpot
  can store and edit.

## Phases

### Phase 0: Spike, no app code (about an hour, with you)
- Add Penpot to OrbStack with Penpot's official docker compose file: frontend, backend, exporter, Postgres and
  Valkey. Turn on password login and access tokens, and turn off email verification. Plain http on `*.orb.local`
  also needs `disable-secure-session-cookies`.
- **You** create your account on the local instance, plus an access token for the pull script.
- Connect Claude Code to Penpot's MCP server and open the MCP plugin in a Penpot tab.
- Import a first token set built from today's `Theme` values. Export it again and check the round trip, so we know
  the exact JSON shape before writing the parser.
- Also check the 2.20 token API endpoint and what it returns.

### Phase 1: Token file and live reload, colors only (no visible change)
- Add `Tokens.swift` (store, parser, watcher) and `demonstrate.tokens.json` with every current color as both a
  primitive and a role. This includes the frame, mana and animation colors.
- `Theme` reads from the store. Values stay identical.
- Check: capture a snapshot before and after with `DEMONSTRATE_SNAPSHOT` and compare them pixel for pixel. Then edit
  the override file by hand while a game runs and watch it redraw.
- `make_app.sh` copies the token file into the bundle.

### Phase 2: Move the scattered values into tokens (no visible change)
- Do it file by file: the type roles, radii, spacing, key sizes and motion. Every role first points at a primitive
  with its **current** value, so the look doesn't change. Merging 23 sizes into a scale of about 9 is a design
  decision, made later in Penpot by pointing roles at different primitives.
- Order: `CardViews` → `GameView` → `AskView` → `DeckImportViews` → `Animations`, `Emotes`, `KeywordIcons`,
  `Playmats`, `Planechase` → `DemonstrateApp` and `Draft` last. Those two belong to the draft session for now, so
  they wait until its work has landed.
- Check: a snapshot comparison after each file. Things drawn outside `body` (the cached `NSImage`s in `Planechase`
  and `KeywordIcons`) get told explicitly when tokens change.

### Phase 3: Reference boards and a component sheet in Penpot
- Add `tools/snap-screens.sh`, which runs the app with the existing hooks (`DEMONSTRATE_AUTOSTART`, `_SCRIPT`,
  `_SNAPSHOT`, `_MY_DECKS_SHEET`, `_IMPORT`) and writes one 2x PNG per screen to `build/screens/`. Screens:
  - the lobby
  - My decks
  - deck import
  - a game at main phase, during combat, and with the stack in use
  - each kind of question (choose, distribute, order, confirm, input), using the script's `{"ask": …}` samples
  - the inspector
  - emotes and animations
  - Planechase
  - the draft screens, once they land

  It reuses the script steps that already exist. The app's behavior doesn't change.
- Claude uploads the PNGs to a "Reference" page in Penpot with the MCP server, one board per screen with its name
  and date. Running it again replaces the boards.
- Claude also builds a small **component sheet** in Penpot with every shape bound to tokens: a card tile in each of
  its states, the badges, a panel, the prompt bar and buttons, the mana pips and a question dialog. Then a token
  change shows in Penpot as well as in the app.

### Phase 4: Sync
- `tools/tokens-pull.sh` reads the file's tokens with the Penpot API and your access token. It converts them if
  needed and writes the override file, and the running app redraws. Add `--watch` to poll every couple of seconds
  while you tune.
- `tools/tokens-push.sh` goes the other way, from the repo file to Penpot, for changes made in code.
- `tools/tokens-keep.sh` copies the override into `app/Resources` so it's ready to commit.
- The day-to-day loop: change a token in Penpot, or ask Claude to; the app updates in about a second. Compare it
  with the board, then keep it or throw it away.

### Phase 5 (optional): A tuning panel inside the app
Some of the feel only makes sense live: springs, hover states, emote timing. A debug window behind a menu item or
`DEMONSTRATE_TUNE=1` could list the tokens with sliders and color wells, and write the same override file. Penpot
stays the place for boards and lasting decisions.

## Open questions for you

1. **Self-hosted or Penpot's cloud?** I recommend self-hosting in OrbStack. Is it OK for you to create an account on
   that local instance? I won't create it for you.
2. **Where in OrbStack?** Its own compose project (for example `penpot.orb.local`), or next to Forgejo in the `lab`
   project as `penpot.lab.orb.local`? Penpot needs about 1.5–2 GB of memory while it runs.
3. **Which side wins?** I suggest the repo's token file is what ships, and Penpot is where you edit. If both
   changed, the pull script shows the difference instead of overwriting.
4. **Should your installed copy take overrides?** I suggest the app in ~/Applications always watches
   `Application Support/Demonstrate/tokens.json` if that file exists, so you can tune the copy you actually play.
   The other choice is development builds only, through `DEMONSTRATE_TOKENS`.
5. **Merge the type sizes now or later?** Phase 2 keeps every current size as it is. Should Claude propose a scale
   of about 9 sizes in Penpot afterwards, or do you want to work that out yourself?
6. **Motion as tokens?** Springs and durations as `number` tokens, so they're tunable in Penpot and the panel, or
   leave motion in code?
7. **Phase 5:** do you want the in-app tuning panel?
8. **Figma or Sketch?** If you already pay for Figma or Sketch, say so. That would change the recommendation.

## Sources

- [Penpot: Design tokens user guide](https://help.penpot.app/user-guide/design-tokens/)
- [Penpot: Design tokens with Penpot](https://penpot.app/blog/design-tokens-with-penpot/)
- [Penpot 2.20 release notes (token API, MCP)](https://penpot.app/dev-diaries)
- [AlternativeTo: Penpot 2.20 arrives with AI workflows](https://alternativeto.net/news/2026/12/penpot-2-20-arrives-with-ai-workflows-webgl-performance-boost-and-smarter-design-tokens/)
- [Penpot 2.14 release notes (tokens in the Plugins API)](https://penpot.app/release-notes/2-14-come-together)
- [Penpot MCP server](https://penpot.app/ai/mcp-server) and the [community forum post](https://community.penpot.app/t/penpot-mcp-server-showcase-ask-for-help/10040)
- [Smashing Magazine: Penpot is experimenting with MCP servers](https://smashingmagazine.com/2026/01/penpot-experimenting-mcp-servers-ai-powered-design-workflows/)
- [W3C Design Tokens Format Module 2025.10](https://www.w3.org/community/reports/design-tokens/CG-FINAL-format-20251028/)
- [Figma MCP server](https://developers.figma.com/docs/figma-mcp-server/), [write to canvas](https://developers.figma.com/docs/figma-mcp-server/write-to-canvas), [plans and permissions](https://developers.figma.com/docs/figma-mcp-server/plans-access-and-permissions)
- [Sketch MCP server](https://sketch.com/docs/mcp-server), [Sketch design token export](https://sketch.com/updates/design-tokens)
