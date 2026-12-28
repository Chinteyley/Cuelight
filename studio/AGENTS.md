# studio

Cuelight's native engine, written in Blood. It turns `cues.json` plus a scene function into a finished film without a browser.

## Packages

| Package | Job |
| --- | --- |
| `cues` | Compiles `cues.json` to the resolved sheet, arranges the score, answers `Cue.*` questions |
| `audio` | Synthesizes stems, places files and voice, masters, writes telemetry |
| `draw` | The canvas scenes draw on, motion blur, Metal host, video encoding |
| `world` | 3D scenes, path traced on the GPU |
| `film` | The program around one film: reads its cue sheet, then draws a still, a sheet or the whole thing |
| `kit` | Ready-made parts: moving type, app windows, cursor, camera, paper, charts, captions |
| `qa` | Reads the finished MP4 and checks it |
| `cli` | The `cue` command |

`cue` (the file next to this one) builds `cli` when its sources changed and runs it. A film lives in its own folder with a `scene/` package; `cue` copies the engine and that package into one build tree and compiles them together. `cue parts` prints the engine's public parts from their doc comments, so write those for someone who has never seen the source.

The workspace is the whole repo: `workspace.blood` and `package.lock` are at its root and also cover `examples/lines/scene`. Blood allows the compiler version only there, not in a package.

## Rules

- **Pure core.** Library code takes data and returns data. Only `main`s and tests provide `std.sys.Host`. A scene function may need only `draw.Stage` (measure text, open a picture or a video) and `world.World` (3D), so clocks, files and randomness don't compile. Never add `needs` to work around that.
- **One timeline.** Time is integer frames from the resolved cue sheet. Seconds are derived, never stored twice.
- **Parity before replacement.** A port replaces its TypeScript or Python original only when it matches it on the real films in `../films`. Say which films were compared and what differed.
- **Films are read-only.** Never write inside `../films`. Copy what you need to a scratch folder.
- Reuse Blood's packages (`audio`, `motion`, `timeline`, `noise`, `materials`, `image`, `svg`, `color`, `math`) before writing your own.
- No network from Blood. Its TLS is unaudited, so anything with a key goes through `curl`.

## Working here

```sh
export PATH="$HOME/.blood/bin:$PATH"
blood test cues              # inner loop, one package
blood check && blood lint    # once at the end; `test` alone misses some errors that `check` finds
./cue parts kit.window    # what a scene author sees
```

`blood guide language|ownership|effects|traps|std` answers syntax questions; the language is new, so look it up instead of guessing. Package sources and docs: `blood map --docs 'audio.*'`.

Traps met here:

- A method that generic code or another package calls has to be `pub`, or the error points somewhere else.
- A parameter named like a namespace (`draw`, `film`, `world`) hides the namespace inside that function.
- Labelled arguments fill only a final options struct, and fail on some `mut` methods; pass the struct by position there.
- Only a `main` or a test may `provide` a layer that reaches C, so a package with a native half offers a `Live` bundle and lets the film's `main` provide it.

When several agents work at once, stay in your own package and build through `tools/private.sh <package> check <package>`. It copies what you need into `/tmp/studio-<package>`, so another agent's half-finished edit can't block you, and `lab/` there is a place for scratch programs. `FRESH=1` picks up the latest `cues` and `draw`.
