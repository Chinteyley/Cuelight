# AV-Lock Contract (`cues.json` → sound, scene and `cue qa`)

Audio and video drift apart whenever timestamps live in two files or visuals ignore musical energy. Cuelight eliminates both classes of bug structurally.

## 1. Exact frame-sample grid

At **60 fps** and **48,000 Hz**, **1 frame = exactly 800 audio samples**.
Use integer-frame tempos whenever possible:

| Tempo | Beat length | Frames / beat | Best for |
| --- | --- | --- | --- |
| **120 BPM** | `0.500 s` | **30 f** | X launches, DevTools/AI demos, kinetic cuts |
| **100 BPM** | `0.600 s` | **36 f** | Soul manifestos, editorial storytelling, measured demos |
| **112.5 BPM** | `0.533 s` | **32 f** | Sleek mid-tempo SaaS & hardware reveals |
| **150 BPM** | `0.400 s` | **24 f** | High-energy teasers & 6–15 s loops |

## 2. `cues.json` schema

Every timestamp is written once as `"bar:beat"` (1-indexed, e.g. `"1:1"` = 0.0 s, `"5:1"` = bar 5 beat 1), `{ "beat": N }`, `{ "frame": F }`, or `{ "sec": S }`. An event's optional `"nudgeFrames"` (whole frames, applied after `snap`) moves it off the grid on purpose: `-4` cuts in early so the action after the cut lands on the beat (`editing.md` §2). Put each on-screen copy line in `visual.text` so `cue lint` can check its reading time.

```json
{
  "title": "Project Name",
  "fps": 60,
  "sampleRate": 48000,
  "bpm": 120,
  "beatsPerBar": 4,
  "durationSec": 24,
  "seed": 42,
  "masterTargetLufs": -13.5,
  "acts": [
    { "id": "hook", "from": "1:1", "to": "3:1", "label": "Hook", "energy": 0.9, "timeMode": "fast", "timeCue": "3x label, top right" }
  ],
  "score": {
    "style": "tech-kinetic",
    "reverbMix": 0.2,
    "sidechainDb": 4.5,
    "sections": [
      { "from": "1:1", "to": "3:1", "drums": "half" },
      { "from": "5:1", "to": "11:1", "drums": "drive" }
    ],
    "chords": [
      { "from": "1:1", "to": "5:1", "midi": [48, 55, 60, 63], "instrument": "dark-pad", "gain": 0.14 }
    ],
    "bassline": [
      { "at": "5:1", "midi": 36, "durBeats": 2, "gain": 0.44 }
    ],
    "melody": [
      { "at": "5:1", "midi": 72, "durBeats": 1, "instrument": "pluck", "gain": 0.24, "pan": -0.2 }
    ]
  },
  "events": [
    {
      "id": "click.apply",
      "at": "7:1",
      "durBeats": 1,
      "visual": { "kind": "click", "note": "Cursor clicks Apply Atomic Fix", "text": "Fixed in one click." },
      "audio": { "sfx": "ui.click", "gain": 0.85, "pan": 0.15 },
      "sync": { "toleranceFrames": 1 }
    }
  ]
}
```

`acts[].timeMode` is `real`, `fast`, `slow` or `skip`, and `timeCue` names what the viewer sees that says so (`motion.md`). Both reach `cues.resolved.json`, and a scene reads them from `f.sheet.acts`.

### Built-in studio SFX (`audio.sfx`)
- **UI & DevTools:** `key.mech`, `key.burst` (`count`, `stepFrames`), `ui.click`, `ui.switch`, `ui.pop`, `alert.error`, `confirm.chime`
- **Transitions & Impacts:** `whoosh.short` *(auto pre-roll so peak hits cue frame)*, `whoosh.long`, `riser` *(leads cleanly into cue frame)*, `sub.drop`, `impact.boom`
- **Soul & Tactile:** `pencil.touch`, `pencil.stroke`, `flint`, `wood.creak`, `bulb.hum`, `glass.shatter`, `ember.ping`
- **Recorded** *(run `cue instruments` once; any palette)*: `snap`, `clap`, `stomp`, `tick`, `card`, `coins`, `latch`, `thud`, `slap`, `swish`, `whoosh`, `swell` *(leads into its frame)*, `chimes`, `boing`, `bounce`

### Audio files and voice (`audio.file`, `audio.voice`)
- `"audio": { "file": "assets/sfx/scrape.wav", "gain": 0.8, "pan": 0.2, "align": "attack" }` places a recorded or generated sound (`cue gen sfx`) so its attack lands on the frame. `"align": "peak"` lands the main hit of a build-up sound, `"hitSec"` names the moment in the file, and `"align": "start"` starts the file on the frame. `"bus": "voice"` puts it on the voice stem.
- `"audio": { "voice": "Line to speak." }` is a voiceover line. Run `cue voice <dir>` to generate it (top-level `"voice": { voiceId, model, stability, similarity, style, speed, seed }` sets the defaults). The line's speech starts on the frame, and the resolved event gains `voiceFile`, `voiceDurSec`, and `words: [{ w, t, endT }]`.

### Score (`score.*`)
- `score.style`: the sound palette (`cue palettes`; `sound.md`).
- `score.track`: a music file fitted to the grid by `cue track` or `cue gen music` (`{ file, gain, startSec, fadeOutSec }`).
- `score.mix`: a finished WAV, mixed and mastered elsewhere, that is the whole soundtrack as it is. The sheet's sounds then only drive the scene.
- `score.voiceDuckDb`: music ducking under voice, in dB (default 8).
- `score.dynamics`: `[{ from, to, gainDb, lowpassHz? }]` breaths and lifts on the whole score. Foley and voice are untouched, and edges ramp over 60 ms.
- `audio.tune`: `"root" | "third" | "fifth"` retunes a tonal built-in cue (`confirm.chime`, `ember.ping`, `ui.pop`, `impact.boom`, `sub.drop`) onto the chord under it.
- Swing: a palette with swing moves every musically written off-beat (`"4:2.5"`) to its swung position for drums, notes and cues alike. Frame- and seconds-timed events only move when they have a `snap`, which puts them on that grid.
- Instruments: chords take `pad`, `dark-pad`, `ep`, `felt-piano`, `strings`, `supersaw`. Bass takes `saw`, `sub`, `808`, `pluck`. Melody takes `bell`, `pluck`, `ep`, `felt-piano`, `marimba`, `glass`, `strings`, `supersaw`. When omitted, the palette chooses.

### Drum patterns (`score.sections[].drums`)
`none` · `heartbeat` · `half` · `groove` · `drive` · `four` · `broken`. The palette voices them (kit, backbeat, swing).

## 3. What a scene can ask

`f.cue` and `f.tel` arrive in the scene's setup (`native.md`). `at` is the moment being drawn; look events and acts up once with `cue.event(id)?` and `cue.act(id)?`.

- `cue.since(at, e)`: seconds since the cue, negative before it. `cue.progress(at, e)`: 0 to 1 over its length. `cue.env(at, e)`: a fast hit that dies away.
- `cue.t(e)`, `cue.dur(e)`, `cue.end_t(e)`: seconds on the film clock.
- `cue.in_act(at, a)`, `cue.act_progress(at, a)`, `cue.beat_phase(at)`, `cue.beat_pulse(at)`.
- `cue.words(e)`, `cue.word_at(at, e)`: when each spoken word is said. The kit's `captions` and `voice_times` use them.
- `cue.note_at(at)`, `cue.notes()`, `cue.chord_at(at)`, `cue.section(at)`, `cue.accent_at(at)`, `cue.energy(at)`: the score itself, so staging can follow pitch, harmony, sections and act energy.
- `tel.kick(at)`, `snare`, `bass`, `motif`, `foley`, `voice`, `rms`: how loud each stem is on this frame, 0 to 1. Drive light, scale punches, waveforms or rays with them; keep main copy crisp and unshaken.

## 4. Automated verification

- A scene can't read a clock, a file or a random number, so every frame is the same however it is reached. `cue check <dir>` walks them all.
- `cue qa <dir>` decodes the MP4, reporting per-cue `AUD Δ` and `VIS Δ` in frames, flagging orphan off-grid transients and low-motion acts under loud audio, and plotting `av-report.png`.
- A small visual hit (a tick, a badge, one ticket) is judged inside its own region when the event has `"visual": { "bbox": [x, y, w, h] }` (fractions of the frame, or film pixels), so it isn't measured against the film's biggest frame change.
- A cut has to land on its frame. An event with `"visual": { "kind": "move" }` starts from rest there and may be fastest up to 18 frames later.
- `whoosh.*` and `riser` build up to their cue, so QA judges when they are loudest, not when they start. `"sync": { "lead": true }` asks for the same on any other sound.
- A film made to play round and round says `"loop": true`, next to `durationSec`. Then `cue qa` gates its join too: from the last frame to the first the picture may change 1.5 times as much as in the frames around it, things move on the same way as fast, over the join too, and the sound neither steps nor drops out more than on the film's own beats. End one frame short of the start: when both are the same picture, it is shown twice. The soundtrack of such a film doesn't fade out, but what still rings at the end is cut there, so finish on a whole bar with nothing long in the air.
- `cue qa <dir>` also reads the seams, which never gate. For every hard cut and declared act change, it reports the beat offset, the focal-mass shift (match cut), carried motion, a sound lead, and whether the audio bridges the join, in `qa-seams.png`. `cue lint` warns about any `visual.text` line held for less than its reading floor.
