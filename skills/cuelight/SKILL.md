---
name: cuelight
description: "Drop-in viral video toolkit for X product launches, hackathon demo videos, cold-open UI proofs, 3D hardware drops, soulful brand films, and mascot films and series for Reels, TikTok and Facebook. One native `cue` CLI does it all on the GPU: 2D scenes, path-traced 3D, score and sound design, and QA, locked to one cue sheet. Formerly launch-studio. Use whenever the user drops a project, repo, URL, or screen recording and wants a launch video, hackathon demo, X promo video, mascot or character film, showcase film, or AV-sync audit."
---

# Cuelight

`$LAUNCH_HOME` is the folder this repo is cloned into, usually `~/code/launch`. The `cue` CLI resolves it on its own, and `cue doctor` prints it.

Turn any project repo, live URL, or screen recording into a **finished, frame-locked viral X launch video or hackathon demo** — plus a sourced `post-brief.md` ready for the companion `x-post` skill.

**Core contract (AV-Lock):** Never hardcode timestamps in two places. Every film is driven by one `cues.json` compiled into exact integer frames (`60 fps`, `48 kHz` = `800 samples/frame`). Audio synthesis, per-frame reactive telemetry (`tel.kick/bass/motif`), the scene (`cue.since`, `cue.progress`), and the QA that decodes the finished MP4 all read that single compiled cue sheet.

**Anti-Goodhart rule:** Optimize for a real stranger scrolling X on a phone — muted first, rewarded unmuted. Lead with **big visuals** that land in **one glance**, so the viewer never has to pause, think, or scan their eyes across the frame (`references/type.md`). A stranger must see what the project does and why it matters with sound OFF, and feel every click, cut, and reveal physically lock to the sound when ON.

---

## 0. Pick the format & destination

| Format | Best for | Aspect & Length | Tempo | Reference |
| --- | --- | --- | --- | --- |
| **`x-launch` (default)** | X/Twitter launches, indie drops, shipping announcements, viral project showcases | **4:5 (`1080×1350`)** or **1:1 (`1080×1080`)** · **20–32 s** | tempo from the brand (`sound.md`) | `references/x-launch.md` |
| **`hackathon-demo`** | Online hackathon judging, Devpost/YouTube demos, deep technical proof | **16:9 (`1920×1080`)** · **45–90 s** | tempo from the brand | `references/hackathon.md` |
| **`cold-open`** | Perplexity/v0-style zero-fluff UI proof: switch flips → prompt/action → live output → twist | **4:5** or **16:9** · **24–38 s** | tempo from the brand | `references/x-launch.md` |
| **`soul`** | Anthropic/OpenAI/Apple-style hand-crafted manifesto, paper/ink/pointillism, poetic drop | **1:1 (`1080×1080`)** · **20–28 s** | slow, often 80–100 BPM | `references/soul.md` |
| **`mascot`** | A character's joke or small story for a brand's page, alone or as a series | **9:16 (`1080×1920`)** · **20–30 s** | the action sets it, music fitted last | `references/stage.md`, `mascot.md`, `life.md` |

Frame for the destination from the start: X feed, Reels/TikTok 9:16, YouTube 16:9 or an App Store preview, each with its own safe box and limits (`references/platforms.md`).

Use whole-frame BPMs at 60 fps (80, 90, 100, 112.5, 120, 144, 150), picked from the brand and different from the last films (`cue siblings`).

For a new film, run steps 1–6 straight through to the verified `.mp4` and `post-brief.md`; the owner is asked once, to pick a direction (section 1), unless they already named one. Put every other question into that message: a font that isn't open, one language or two, a voice or none. A film that takes hours to draw, or a series, has a second stop: before the first full-size draw the owner says yes to the look (`references/stage.md`, step 5). Write output into `$LAUNCH_HOME/films/<slug>/` (or an explicit `--out` dir) — never pollute the user's project repo unless asked.

---

## 1. Drop-in project intake

Run the scanner on the user's repo, URL, or recording:

```bash
cue intake /path/to/repo --out $LAUNCH_HOME/films/<slug>
```

This reads `README.md`, `package.json`, git telemetry, palette hexes, and existing screenshots/recordings (ignoring `.env*` and secrets), emitting `brief.json` and sourced `facts.md`.

If the project needs fresh live-app footage, capture deterministic frames or clean VFR-normalized clips per `references/capture.md` (size the window at capture so decisive text stays phone-legible at ≤ 1.5× scale).

Run `cue siblings <any film dir>` first. It shows what every film in the studio already used: palette, tempo, key, drums, foley, voice, typeface, accents, ground, layout, cut rhythm, cadence, force, camera and end card. This film should differ on most of those axes unless it's the same product (`references/treatment.md`). Its last line, `studio tells`, names house habits the recent films share (serif headlines, period-ended copy, no voice, payoff at 65–80%, ticking counters, a new picture every frame with everything eased, a name and a line on a plain card); break at least one it names.

Before locking anything, find the film's **direction**: how it moves, what its camera may do, what it is made of and what it never does. Write the facts, about 40 seeds and the directions in one session. Then scaffold the film (section 2; its tempo and palette can still change) and let `cue pitch <film>` show six that really differ, the same three seconds side by side; the owner picks one by number (`references/treatment.md`, "Direction"). A character who acts in Blender is pitched with drawn stills instead, and the chosen idea is written into `direction` by hand. The first idea is usually the house style. Then choose the structure archetype, staging grammar and music source that serve that direction.

Then lock the creative choices:
1. **The 0–3 s Hook:** Declare the old painful workflow dead, or cold-open straight on an undeniable anomaly/proof (`"1 seat. 2 confirmed buyers. Both tests passed."`). Never open on `"Introducing X"` or a floating logo.
2. **The Real Proof:** Show the actual product UI, output, terminal, or before/after flip — cover the headline and verify the product shot proves the claim on its own.
3. **The Twist / Exit Line:** One memorable shift or human detail that earns a rewatch, ending on a clean lockup that loops smoothly into frame 0.

Then script the joins, not just the shots (`references/editing.md` §1): open on the chore and the exact control that ends it, let each feature create the need for the next, and name what carries the eye or ear across every act change (a match shape, carried motion, a sound that leads, or a bridge).

If the user names a film whose editing they want, or the brief has no clear rhythm, study a reference first: `cue study ref.mp4` measures its cuts against the beat, its match cuts, its sound leads, and its bridges (`references/editing.md` §7).

---

## 2. Scaffold the film project

```bash
cue new <slug> --bpm <tempo> --style <palette> --size <1080x1350|1080x1080|1920x1080|1080x1920> --seconds <length>
```

`--bpm` and `--style` are required, and the scaffold carries no look and no score: a grey placeholder scene, one act, and an empty `treatment` block in `cues.json`. Take the pitch's answer into `direction` (`cue pitch <slug> --take N`), then fill `treatment` (hook, payoff event, ground, type, layout, shine, texture, key, music source, voice, signature sound and visual, ending; `references/treatment.md`). `cue lint` blocks the render until every field is filled and agrees with the cue sheet.

A film is `cues.json` plus `scene/scene.blood`, a function that paints any moment. **Read `references/native.md` before writing the scene.** It has the loop, a scene to copy, and the traps.

- **2D parts:** `cue parts kit` lists moving type, captions, windows, browsers, phones, terminals, editors, chats, cursor, camera, paper, charts, clocks, cuts and end cards. Look there before drawing something by hand.
- **3D:** `cue parts world` lists objects, materials, lights and lenses. Shots are path traced on the GPU inside the same render, so an app screen can move from flat 2D onto a real device and back. Draw in Blender instead when a shot needs cloth, soft bodies, close grips between characters or a rig that only works there, or when the whole film is one character's story: `references/stage.md`.
- **Mascots:** a rigged character in a `.glb` jumps, waves, dances and pulls faces on the beat, posed by the scene's code. Give him a part with `role`: he looks, walks, jumps and waves with the weight, delays and planted feet animators key by hand. A real dance, from a motion library or a video, goes on it with `cue act`. Read `references/mascot.md`; it also covers 3D words that letters can be knocked out of.

**Films made for the browser** have `assets/scene.js` and no `scene/`. `cue render` and `cue qa` keep working on them; `references/hyperframes-engine.md` and `references/baku-3d.md` cover that engine. Don't start a new film there.

---

## 3. Author `cues.json` (single source of truth)

Read `references/av-lock.md`. Author `cues.json` with musical `"bar:beat"` times (1-indexed, e.g. `"1:1"`, `"3:3"`), acts, 4-stem score sections/chords/bass/melody, and cued visual+audio events.

Choose the sound world before writing notes (`references/sound.md`), so this film doesn't sound like the last one:
- **Palette:** `score.style` (`cue palettes`).
- **Tempo:** chosen from the brand (a whole number of frames per beat).
- **Harmony:** a key and mode from the mood, with fresh voicings.
- **Signature sound:** one generated or recorded sound for the product: `cue gen sfx "..." --out assets/sfx/x.wav`, then `audio.file`.
- **Music source:** produced music by default: `cue gen music <dir> --takes 3`, composed per act with on-screen directions. Keep the synthesized score (with `score.arrange: true`) for drafts and hit-dense edits, or fit a licensed file with `cue track`. Without a key or a paid call: a `score.json` in the film has a band performed on this Mac, several takes, the best one picked by measurement and cut to the acts (`engine/sound/SOURCES.md`). After the render, `cue audition <dir>` lays each candidate under the same picture so the owner can choose.
- **Voice:** text-only by default for X launches. Add voice when it carries what text can't (demo cuts over ~40 s, founder stories, voice products): `audio.voice` lines, then `cue voice`, with captions from `cue.words`. Each line says what the picture can't (`references/sound.md`, "What a line says"). The ElevenLabs commands need `ELEVENLABS_API_KEY`.

Make the music and the picture one score:
- **Payoff:** set `treatment.payoff` to the peak's event id. Breathe into it with `score.dynamics` (for example `{ "from": "8:3", "to": "9:1", "gainDb": -9, "lowpassHz": 900 }`), so the score dips and the product's own sound carries. QA then checks for the lift or breath and the visual arrival.
- **Tonal cues:** add `"tune": "root" | "third" | "fifth"` so a chime or ping lands on the chord under it.
- **Time:** set `timeMode` per act (`real`, `fast`, `slow`, `skip`), and `timeCue` for what tells the viewer when it isn't real (`references/motion.md`).
- **Energy:** set `energy` per act, and read it back in the scene with `cue.energy(at)` for camera speed, density and cut rate.

Two fields come from the editing rules (`references/editing.md`):
- `"nudgeFrames": -4` on a visual `cut` event lands it a few frames before its beat, so the action after the cut (a separate event with no nudge) hits the beat.
- `"visual": { "text": "..." }` on every event that puts a line of copy on screen. `cue lint` then warns when a line gets less than its reading time.

Compile and synthesize the mastered studio soundtrack + per-frame telemetry **before** animating:

```bash
cue audio $LAUNCH_HOME/films/<slug>
```

This builds `cues.resolved.json`, `.build/stems/{drums,bass,music,foley,voice}.wav`, mastered `assets/soundtrack.wav` (`-13.5 LUFS` default for X, `-2.5 dBTP` WAV ceiling, exact sample-locked duration), and `assets/telemetry.json`.

Check the mix before you render anything: `cue qa-audio <dir>` muxes the mastered soundtrack (AAC, like the final MP4) over a blank picture and runs the audio checks: cue timing and masking, payoff lift or breath, and phone balance. Iterate on the sound there, and render once.

---

## 4. Direct the scene

Write `scene/scene.blood` (`references/native.md`, `references/type.md`):
- **Big visuals, one glance:** let one large visual carry the idea at one focal spot so the viewer's eye stays put; set only essential words at hero or claim scale (`references/type.md`, "One glance"). Keep detailed specs, code, logs, and footnotes in the post text or README, never packed into small text on screen.
- **No timestamps in the scene.** Every move starts from an event: `s.cue.since(at, s.tap)`. A time that isn't in `cues.json` is a time the sound doesn't know about.
- **Play the score, don't just pulse to it:** give each melody note or chord change a visible job: `cue.note_at(at)` places, lights or moves an element by pitch, and `cue.chord_at(at)` changes light or composition on chord changes. `tel.*` levels are for texture; the score structure is for staging.
- **Physical audio-visual lock:** let `tel.kick(at)` subtly move the ground or the object that makes the sound, not the lights (keep headline typography crisp and steady), and trigger every cut, click ripple, zoom stop, shatter, and badge pop from its event.
- **Carry every join:** keep the focal shape in place across a cut, match motion direction and speed, or let a sound lead the look (`references/editing.md` §3). Keep copy and numbers in `visual.text`, never baked into captured footage.

Look at every change. A still takes about a second:

```bash
cue check <film>
cue still <film> win.1+0.4
cue sheet <film> win.1-3f..win.1+0.6/12
```

Open each picture with `Read` and fix framing, legibility, or crop faults before a full render. Judge motion from a sheet over the move, not from one still.

### The detail pass (never skip it)

When the big moves work, stop and make the film feel made by somebody: `references/life.md`. Ten laws with a yes or no test for each shot (touch before effect, the thing answers, the face after the hit, eyes before body, marks that stay), less sound before the biggest hits, a surprise after the name, then a third of it taken out again. `engine/life/meter <film.mp4>` finds dead stretches and draws `posters.png`, the frames either side of every cut. Finish with the review in the same file (`engine/life/review` makes the pictures): four fresh reviewers kept apart, then one director who kills, fixes or keeps each shot.

---

## 5. Render and check

Other films may be rendering on this machine at the same time. Stop only your own processes, by PID; never `pkill -f` or anything else that matches by name.

```bash
cue render $LAUNCH_HOME/films/<slug>
cue qa $LAUNCH_HOME/films/<slug>
```

`cue render` runs `lint`, remakes the soundtrack if anything it is made from changed, and renders 60 fps H.264 with motion blur in one small process. `--preview` is full size with no blur and rasterized 3D, many times faster than the final, for judging motion, framing and roughly the light; `--draft` is half size and grainy but traced. Both, and a part (`--from`, `--to`), go to `.build/preview.mp4`, never over `out.mp4`.

`cue qa` decodes the finished MP4 once and runs every check on it. Two of them gate, three when `cues.json` says `"loop": true`; the rest are reads.
1. **Video (gates):** constant 60 fps, BT.709 tags, faststart, AAC stereo, `-16 to -13 LUFS`, `≤ -1.0 dBTP`, no A/V drift. It writes 393 px phone strips (`qa-strip-hook.png`, `qa-strip.png`).
2. **AV sync (gates):** checks every declared sound onset and visual change against `cues.resolved.json`, flags stray sounds off the grid and loud score over a dead picture, and draws `av-report.png`.
3. **Loop (gates a film that says it loops):** picture, motion and loudness from the last frame to the first.
4. **Reads (never gating):**
   - `qa-seams.png` and the `SEAMS` table show every hard cut and declared act change as before | after, tagged `early`, `on-beat`, `match`, `carried-motion`, `sound-leads`, `bridged`, or `audio-gap`.
   - `qa-strip-feed.png` shows the strip after X's 480×600 @ 950 kbps re-encode.
   - Two listening previews: `.build/qa-foley-solo.mp4` (effects only) and `.build/qa-phone.mp4` (mono, 280 Hz–6.4 kHz).
   - The **payoff** (does the music lift or breathe into it, does the picture arrive on it), any **score section or act change the picture ignores**, and any act where the **score plays over a still picture**.
   - **Look and voice:** grain laid over the whole frame, and voice lines that repeat what the picture already says.
   - **Siblings:** what this film shares with every other film, flagged `TOO CLOSE` when it shares more than half the axes with another product's film.

`.build/qa.json` holds every finding with its frame and a suggested fix. `cue ship` only takes the exact video and cue sheet that passed, so run QA again after any change.

Then search it as somebody who pauses: `engine/life/pause <film.mp4> <new folder>` lays out a big still every half second, and every page gets its line on a list of what somebody would draw a circle round (`references/life.md`, "Pause on it before the owner does"). A film with a character in it is done when every fault on that list is repaired or accepted by the owner.

Inspect `qa-strip-hook.png`, `qa-strip.png`, `qa-strip-feed.png`, `qa-seams.png`, and `av-report.png` with `Read`.
- **Seams:** fix any join that carries nothing (no `match`, `carried-motion`, `sound-leads`, or `bridged` tag), any unintended `audio-gap`, and any act change whose picture hasn't changed by the after-frame.
- **Feed strip (`qa-strip-feed.png`):** delete or enlarge anything that turns to mush at feed width, and strip any frame with small text, walls of code or logs, or multiple text zones that force the eye to scan (`references/type.md`, "One glance").
- **Listen:** when a model that takes audio is reachable, give it both previews (`references/editing.md` §4).

Then run a **cold-viewer sanity check** with a fresh read-only subagent that has no brief. Show it `qa-strip-hook.png` alone first and have it write down what the product does and why it matters. Only then show it `qa-strip.png`, and confirm a stranger gets the hook and payoff muted. Then give it the film's voice lines (or "none") and ask:
- How much time passed, and how do you know?
- Did your eye have to hunt across the frame or read small text on any shot?
- Does anything look plastic or over-lit?
- Did the voice tell you something you couldn't see?
- Does any surface look computer-perfect, or dirtied on purpose?

Fix what it names: time in `cues.json` and `motion.md`, light and surfaces in `treatment.md` and `baku-3d.md`, voice in `sound.md`. Last, ask it plainly: "Does this feel like a template (editorial serif headline, one centered prop, a ticking counter, a cute coda)? What would you guess the studio's last film looked like?" If it can describe the template, change the staging, not the copy.

---

## 6. Ship & pair with `x-post`

```bash
cue ship $LAUNCH_HOME/films/<slug>
```

Produces:
- `out.mp4` (verified master)
- `thumb.jpg` (frame 0 — the exact X feed poster frame)
- `post-brief.md` (attachments + sourced facts from `facts.md`)

When delivering an X launch video, invoke the `x-post` skill on `post-brief.md` to draft ready-to-paste human-voice launch copy. Never auto-publish.
