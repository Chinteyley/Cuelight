---
name: launch-studio
description: "Drop-in viral video toolkit for X product launches, hackathon demo videos, cold-open UI proofs, 3D hardware drops, and soulful brand films. Built on HyperFrames + a frame-locked single-source-of-truth cue & studio audio engine (`launch` CLI). Use whenever the user drops a project, repo, URL, or screen recording and wants a launch video, hackathon demo, X promo video, showcase film, or AV-sync audit."
---

# Launch Studio

`$LAUNCH_HOME` is the folder this repo is cloned into, usually `~/code/launch`. The `launch` CLI resolves it on its own, and `launch doctor` prints it.

Turn any project repo, live URL, or screen recording into a **finished, frame-locked viral X launch video or hackathon demo** — plus a sourced `post-brief.md` ready for the companion `x-post` skill.

**Core contract (AV-Lock):** Never hardcode timestamps in two places. Every film is driven by one `cues.json` compiled into exact integer frames (`60 fps`, `48 kHz` = `800 samples/frame`). Audio synthesis, per-frame reactive telemetry (`Tel.kick/bass/motif`), HyperFrames visuals (`Cue.t/since/env`), and decoded-MP4 `av_sync.py` QA all read that single compiled cue sheet.

**Anti-Goodhart rule:** Optimize for a real stranger scrolling X on a phone — muted first, rewarded unmuted. A stranger must understand what the project does and why it matters with sound OFF, and feel every click, cut, and reveal physically lock to the sound when ON.

---

## 0. Pick the format & destination

| Format | Best for | Aspect & Length | Tempo | Reference |
| --- | --- | --- | --- | --- |
| **`x-launch` (default)** | X/Twitter launches, indie drops, shipping announcements, viral project showcases | **4:5 (`1080×1350`)** or **1:1 (`1080×1080`)** · **20–32 s** | tempo from the brand (`sound.md`) | `references/x-launch.md` |
| **`hackathon-demo`** | Online hackathon judging, Devpost/YouTube demos, deep technical proof | **16:9 (`1920×1080`)** · **45–90 s** | tempo from the brand | `references/hackathon.md` |
| **`cold-open`** | Perplexity/v0-style zero-fluff UI proof: switch flips → prompt/action → live output → twist | **4:5** or **16:9** · **24–38 s** | tempo from the brand | `references/x-launch.md` |
| **`soul`** | Anthropic/OpenAI/Apple-style hand-crafted manifesto, paper/ink/pointillism, poetic drop | **1:1 (`1080×1080`)** · **20–28 s** | slow, often 80–100 BPM | `references/soul.md` |

Frame for the destination from the start: X feed, Reels/TikTok 9:16, YouTube 16:9 or an App Store preview, each with its own safe box and limits (`references/platforms.md`).

Use whole-frame BPMs at 60 fps (80, 90, 100, 112.5, 120, 144, 150), picked from the brand and different from the last films (`launch siblings`).

For a new film, run steps 1–6 straight through to the verified `.mp4` and `post-brief.md` without pausing for approval. Write output into `$LAUNCH_HOME/films/<slug>/` (or an explicit `--out` dir) — never pollute the user's project repo unless asked.

---

## 1. Drop-in project intake

Run the scanner on the user's repo, URL, or recording:

```bash
launch intake /path/to/repo --out $LAUNCH_HOME/films/<slug>
```

This reads `README.md`, `package.json`, git telemetry, palette hexes, and existing screenshots/recordings (ignoring `.env*` and secrets), emitting `brief.json` and sourced `facts.md`.

If the project needs fresh live-app footage, capture deterministic frames or clean VFR-normalized clips per `references/capture.md` (size the window at capture so decisive text stays phone-legible at ≤ 1.5× scale).

Run `launch siblings <any film dir>` first. It shows what every film in the studio already used: palette, tempo, key, drums, foley, voice, typeface, accents, ground, layout and cut rhythm. This film should differ on most of those axes unless it's the same product (`references/treatment.md`). Its last line, `studio tells`, names house habits the recent films share (serif headlines, period-ended copy, no voice, payoff at 65–80%, ticking counters); break at least one it names.

Before locking anything, write **three different stories** for this product, one line each, each with a different structure archetype, staging grammar and music source (`references/treatment.md`). Pick the one that fits the product best among those that avoid the worn tells. The first idea is usually the house style.

Then lock the creative choices:
1. **The 0–3 s Hook:** Declare the old painful workflow dead, or cold-open straight on an undeniable anomaly/proof (`"1 seat. 2 confirmed buyers. Both tests passed."`). Never open on `"Introducing X"` or a floating logo.
2. **The Real Proof:** Show the actual product UI, output, terminal, or before/after flip — cover the headline and verify the product shot proves the claim on its own.
3. **The Twist / Exit Line:** One memorable shift or human detail that earns a rewatch, ending on a clean lockup that loops smoothly into frame 0.

Then script the joins, not just the shots (`references/editing.md` §1): open on the chore and the exact control that ends it, let each feature create the need for the next, and name what carries the eye or ear across every act change (a match shape, carried motion, a sound that leads, or a bridge).

If the user names a film whose editing they want, or the brief has no clear rhythm, study a reference first: `launch study ref.mp4` measures its cuts against the beat, its match cuts, its sound leads, and its bridges (`references/editing.md` §7).

---

## 2. Scaffold the film project

```bash
launch new <slug> --template <x-launch|hackathon-demo|soul> --aspect <4:5|1:1|16:9|9:16> --bpm <tempo> --style <palette> --out $LAUNCH_HOME/films/<slug>
```

`--bpm` and `--style` are required, and the scaffold carries no look and no score: a grey placeholder scene, one act, and an empty `treatment` block in `cues.json`. Fill `treatment` first (hook, payoff event, ground, type, layout, key, music source, voice, signature sound and visual, ending; `references/treatment.md`). `launch lint` blocks the render until every field is filled and agrees with the cue sheet.

This scaffolds an offline zero-CDN HyperFrames project with vendored `gsap.min.js` plus Launch Studio's pure-function runtime components in `assets/`:
- `cue-runtime.js`:
  - `window.Cue`: `t`, `since`, `progress`, `env`, `inAct`, `beatPulse`.
  - The score, so the picture can play it: `noteAt(t)`, `notes()`, `chordAt(t)`, `section(t)`, `energy(t)`.
  - Voice word timings: `words(id)`, `wordAt(t, id)`.
  - `window.Tel`: `kick`, `snare`, `bass`, `motif`, `foley`, `voice`, `rms`.
- `ui-stage.js` — Screen-Studio-grade closed-form spring camera (`evalCamera`), macOS window chrome + spotlight callout (`drawStageWindow`), Catmull-Rom synthetic cursor with click ripples (`evalCursor`, `drawCursor`), and `drawKeyChip`
- `kinetic-type.js` — `Kinetic.slam`, `Kinetic.shatterText` (kill-shot strike + shards), `Kinetic.pill`, `Kinetic.counterValue` (climb into a milestone, then hold the figure still), `Kinetic.captions` (voiceover captions from word timings)
- `soul-canvas.js` — pure-function seek-independent `DotField.renderMorph`, paper, grain, ink strokes, signified `drawWord`

For 3D PBR hardware/spatial scenes, vendor `three-bundle.min.js` per `references/hyperframes-engine.md`. For raytraced studio product shots (glass, metal, reflections, depth of field) or a physical-to-UI match cut, render the shot in headless Blender with `launch baku <dir> baku/hero.js` (`references/baku-3d.md`); it needs the `ba` CLI and Blender, so check `launch doctor` first.

---

## 3. Author `cues.json` (single source of truth)

Read `references/av-lock.md`. Author `cues.json` with musical `"bar:beat"` times (1-indexed, e.g. `"1:1"`, `"3:3"`), acts, 4-stem score sections/chords/bass/melody, and cued visual+audio events.

Choose the sound world before writing notes (`references/sound.md`), so this film doesn't sound like the last one:
- **Palette:** `score.style` (`launch palettes`).
- **Tempo:** chosen from the brand (a whole number of frames per beat).
- **Harmony:** a key and mode from the mood, with fresh voicings.
- **Signature sound:** one generated or recorded sound for the product: `launch gen sfx "..." --out assets/sfx/x.wav`, then `audio.file`.
- **Music source:** produced music by default: `launch gen music <dir> --takes 3`, composed per act with on-screen directions. Keep the synthesized score (with `score.arrange: true`) for drafts and hit-dense edits, or fit a licensed file with `launch track`. After the render, `launch audition <dir>` lays each candidate under the same picture so the owner can choose.
- **Voice:** text-only by default for X launches. Add voice when it carries what text can't (demo cuts over ~40 s, founder stories, voice products): `audio.voice` lines, then `launch voice`, with captions from `Cue.words`. The ElevenLabs commands need `ELEVENLABS_API_KEY`.

Make the music and the picture one score:
- **Payoff:** set `treatment.payoff` to the peak's event id. Breathe into it with `score.dynamics` (for example `{ "from": "8:3", "to": "9:1", "gainDb": -9, "lowpassHz": 900 }`), so the score dips and the product's own sound carries. QA then checks for the lift or breath and the visual arrival.
- **Tonal cues:** add `"tune": "root" | "third" | "fifth"` so a chime or ping lands on the chord under it.
- **Energy:** set `energy` per act, and read it back in the scene with `Cue.energy(t)` for camera speed, density and cut rate.

Two fields come from the editing rules (`references/editing.md`):
- `"nudgeFrames": -4` on a visual `cut` event lands it a few frames before its beat, so the action after the cut (a separate event with no nudge) hits the beat.
- `"visual": { "text": "..." }` on every event that puts a line of copy on screen. `launch lint` then warns when a line gets less than its reading time.

Compile and synthesize the mastered studio soundtrack + per-frame telemetry **before** animating:

```bash
launch audio $LAUNCH_HOME/films/<slug>
```

This builds `cues.resolved.json`, `assets/cues.js`, `.build/stems/{drums,bass,music,foley,voice}.wav`, mastered `assets/soundtrack.wav` (`-13.5 LUFS` default for X, `-2.5 dBTP` WAV ceiling, exact sample-locked duration), and `assets/telemetry.js`.

Check the mix before you render anything: `launch qa-audio <dir>` muxes the mastered soundtrack (AAC, like the final MP4) over a blank picture and runs the audio checks: cue timing and masking, payoff lift or breath, and phone balance. Iterate on the sound there, and render once.

---

## 4. Direct the scene (Cue + Tel driven)

Write `assets/scene.js` (and any `compositions/*.html`) as **100% pure functions of `t`** driven strictly by `Cue.*` and `Tel.*`:
- **No hardcoded timestamps:** `launch lint` rejects `t >= 12.2` style literals in `assets/scene*.js`.
- **No `Math.random` or mutable seek state:** jumping directly `15s -> 3s -> 15s` must produce byte-identical frames.
- **Play the score, don't just pulse to it:** give each melody note or chord change a visible job: `Cue.noteAt(t)` places, lights or moves an element by pitch, and `Cue.chordAt(t).index` changes light or composition on chord changes. `Tel.*` envelopes are for texture; the score structure is for staging.
- **Physical audio-visual lock:** let `Tel.kick(t)` subtly punch light pools, scale, or instrument glow (keep headline typography crisp and steady), and trigger every cut, click ripple, zoom stop, shatter, and badge pop from its exact `Cue.t(id)` / `Cue.since(t, id)`.
- **Carry every join:** keep the focal shape in place across a cut, match motion direction and speed, or let a sound lead the look (`references/editing.md` §3). Keep copy and numbers in data (`visual.text` or a `COPY` object), never baked into captured footage.

Check framing fast (~5 s) before rendering:

```bash
launch lint $LAUNCH_HOME/films/<slug>
bunx --bun hyperframes snapshot --at 0,2,6,12,18,22 --no-end -o $LAUNCH_HOME/films/<slug>/snapshots
```

Inspect every snapshot PNG with `Read` and fix framing, legibility, or crop faults before full render.

---

## 5. Render & run dual QA (Video + AV-Sync)

Other films may be rendering on this machine at the same time. Stop only your own processes, by PID; never `pkill -f hyperframes` or anything else that matches by name.

```bash
launch render $LAUNCH_HOME/films/<slug>
launch qa $LAUNCH_HOME/films/<slug>
```

`launch render` recompiles cues/audio, runs `lint`, verifies **random-order seek determinism** (`tB -> tA -> tB` SHA-256 match), and renders 60 fps H.264 High via hardware GPU (`--browser-gpu`).

`launch qa` runs BOTH gates, then the editorial reads:
1. **`video_qa.py`** — enforces CFR 60 fps PTS cadence, BT.709 color tags, `+faststart`, AAC stereo, `-16 to -13 LUFS`, `≤ -1.0 dBTP`, 0 ms A/V start/end drift, and exports 393 px phone strips (`qa-strip-hook.png` + `qa-strip.png`).
2. **`av_sync.py`** — decodes the actual MP4 audio & video frames, checks every declared audio onset and visual motion inflection against `cues.resolved.json`, flags orphan off-grid transients and loud-score-over-dead-picture acts, and plots `av-report.png`.
3. **Editorial reads (never gating):**
   - `seams.py` writes `qa-seams.png` plus a `SEAMS` table. It shows every hard cut and declared act change as before | after, tagged `early`, `on-beat`, `match`, `carried-motion`, `sound-leads`, `bridged`, or `audio-gap`.
   - `qa-strip-feed.png` shows the strip after X's 480×600 @ 950 kbps re-encode.
   - Two listening previews: `.build/qa-foley-solo.mp4` (effects only) and `.build/qa-phone.mp4` (mono, 280 Hz–6.4 kHz).
   - `av_sync.py` also reports the **payoff** (does the music lift or breathe into it, does the picture arrive on it), any **score section or act change the picture ignores**, and any act where the **score plays over a still picture**.
   - `siblings.py` lists what this film shares with every other film and flags `TOO CLOSE` when it shares more than half the axes with another product's film.

Inspect `qa-strip-hook.png`, `qa-strip.png`, `qa-strip-feed.png`, `qa-seams.png`, and `av-report.png` with `Read`.
- **Seams:** fix any join that carries nothing (no `match`, `carried-motion`, `sound-leads`, or `bridged` tag), any unintended `audio-gap`, and any act change whose picture hasn't changed by the after-frame.
- **Feed strip:** fix anything that reads on `qa-strip` but turns to mush on `qa-strip-feed`.
- **Listen:** when a model that takes audio is reachable, give it both previews (`references/editing.md` §4).

Then run a **cold-viewer sanity check** with a fresh read-only subagent that has no brief. Show it `qa-strip-hook.png` alone first and have it write down what the product does and why it matters. Only then show it `qa-strip.png`, and confirm a stranger gets the hook and payoff muted. Last, ask it plainly: "Does this feel like a template (editorial serif headline, one centered prop, a ticking counter, a cute coda)? What would you guess the studio's last film looked like?" If it can describe the template, change the staging, not the copy.

---

## 6. Ship & pair with `x-post`

```bash
launch ship $LAUNCH_HOME/films/<slug>
```

Produces:
- `out.mp4` (verified master)
- `thumb.jpg` (frame 0 — the exact X feed poster frame)
- `post-brief.md` (attachments + sourced facts from `facts.md`)

When delivering an X launch video, invoke the `x-post` skill on `post-brief.md` to draft ready-to-paste human-voice launch copy. Never auto-publish.
