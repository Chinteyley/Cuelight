# Sound

The score is generated from `cues.json` by `cue audio`, so the sound, the picture, and QA all read one timeline (`av-lock.md`). This file covers choosing a sound world, writing the score, cues and signature sounds, music tracks, voiceover, and the mix.

## Why films used to sound alike, and the fix

Until Dec 2026 every film rendered through one kit and four instruments at 120 BPM. `score.style` was written into every cue sheet but never read, and new films copied the same minor-key voicings from the last one. Treat these as the defaults to break:

1. **Pick a palette per film** (`score.style`). It sets the kit, the default instruments, the swing, the room, and the tape.
2. **Pick the tempo from the brand,** not 120 by habit.
3. **Pick a key and mode from the mood,** and write fresh voicings.
4. **Give the product one signature sound** (a generated or recorded file) instead of another `impact.boom`.
5. **Decide text versus voice** on purpose (see Voiceover).

Write the choice into the treatment's `Audio` line (`treatment.md`).

## Palettes (`score.style`)

`cue palettes` lists them. A palette only fills in what a note doesn't name: give a chord an `instrument` and that wins.

| Style | Kit and groove | Pad / lead / bass | Room | For |
| --- | --- | --- | --- | --- |
| `live-band` | **Recorded.** Drum kit, hand percussion, claps; ghost notes, fills, builds | piano, strings, brass / piano, glockenspiel, marimba / picked bass | a real hall, close | Launch films and fast motion graphics |
| `live-playful` | **Recorded.** Brushes, finger snaps, congas, light swing | pizzicato, bassoon / marimba, clarinet / upright bass | a real hall | A mascot, a character, anything with a wink |
| `tech-kinetic` (default) | Punchy kick, snare, straight hats | soft saw pad / FM bell / filtered saw | medium | Dev tools, terminals, AI agents |
| `lofi-warm` | Soft kick, brushed snare, heavy swing | Rhodes / felt piano / sub | small, tape wow, hiss | Personal tools, journaling, cozy consumer apps |
| `glass-minimal` | Barely-there kick, rim clicks, sparse | soft pad / glass FM bell / sub | large, clean | Design tools, finance, calm "it just works" products |
| `cinematic` | Boom kick, toms, shaker | strings / felt piano / sub | huge | Big reveals, hardware, manifestos |
| `pop-bright` | Tight kick, claps, light swing | supersaw stabs / pluck / 808 | short | Consumer launches, social apps, playful brands |
| `organic` | Soft kick, rim, shaker, swing | Rhodes / marimba / plucked bass | warm | Food, health, outdoors, community |
| `synthwave` | Big kick, gated snare | analog pad / supersaw lead / saw bass | large, wide | Games, retro, creative tools |
| `soul-paper` | Heartbeat kick, brush, shaker | strings / felt piano / sub | large, light tape | The `soul` format: hand-made manifestos |

### Recorded instruments

The two `live-` palettes play recordings of real players, several per note and loudness, in one measured room. Fetch them once with `cue instruments` (620 MB; all free for commercial films without credit, listed in `SOURCES.txt` beside them). A film that needs them and doesn't have them says so.

- The arranger, `energy` and `dynamics` work as in any palette. `energy` decides who plays: about 0.3 is snaps, a few piano notes and pizzicato, 0.6 brings the kit, 0.8 and up the whole band. For a build and a drop, put a quiet act right before the payoff.
- `sections[].drums` takes the seven patterns, not a synth kit name.
- A note may name a recorded instrument: `piano`, `marimba`, `vibraphone` (soft mallets), `vibraphone-hard`, `kalimba`, `glock`, `violins`, `violins-spic` (short), `violins-pizz`, `violas`, `violas-pizz`, `cellos`, `cellos-spic`, `horn`, `trombone-stab`, `trumpet-stab`, `clarinet`, `clarinet-sus`, `bassoon`, `bass`, `upright`.
- **A melody of your own** on one of those is played as a solo over the band. A note's `gain` is how hard it is struck (0.24 is an even mezzo-forte), so vary it to phrase. Fast repeats never use the same stroke twice. `marimba` is at home from F2 to C7, `vibraphone` from A3 to E6, `kalimba` from F3 to about C6, `glock` from C5 up; outside that they are stretched. A note's `durBeats` holds the pedal on a vibraphone; the others ring.
- The studio's effect names play recordings here too, no two alike, and get louder as the band does. The master keeps the dynamics.

Two films for the **same** product may share a palette when they're a series. Two films for different products should not, unless the brands really share a world.

## Tempo

Use a tempo with a whole number of frames per beat at 60 fps (`3600 / BPM`):

| BPM | Frames/beat | Feel |
| --- | --- | --- |
| 80 | 45 | Slow, intimate, voice-led |
| 90 | 40 | Hip-hop / lofi pocket |
| 100 | 36 | Measured, editorial, soul |
| 112.5 | 32 | Confident mid-tempo SaaS |
| 120 | 30 | Default kinetic launch |
| 144 | 25 | Fast cuts, energetic consumer |
| 150 | 24 | Teasers and 6–15 s loops |

Slower tempos give type more time to read. Faster tempos suit films with few words.

## Writing the score

All in `score` (`av-lock.md` §2):

- **`sections[].drums`:** `none`, `heartbeat`, `half`, `groove`, `drive`, `four` (four on the floor), or `broken` (syncopated kick, sixteenth hats). The palette voices them, so `groove` in `organic` is a swung rim-and-shaker beat and in `pop-bright` a clap beat.
- **`chords[]`:** `instrument` is one of `pad`, `dark-pad`, `analog-pad`, `ep`, `felt-piano`, `strings`, `supersaw`, or omitted to use the palette's.
- **`bassline[]`:** `instrument` is one of `saw`, `sub`, `808`, `pluck`, or omitted.
- **`melody[]`:** `instrument` is one of `bell`, `pluck`, `ep`, `felt-piano`, `marimba`, `glass`, `strings`, `supersaw`, or omitted.
- **Dynamics:** `score.dynamics` spans shape the whole score: a breath before the payoff (`gainDb: -9`, `lowpassHz: 900` for one beat), or a lift on the peak (`gainDb: +2`). Foley and voice stay untouched, so the product's own sound carries the breath.
- **Tuned cues:** `"audio": { "sfx": "confirm.chime", "tune": "root" }` moves a tonal cue onto the chord under it. Use `third` or `fifth` for a brighter or more open landing. A `pitch` on the cue moves it on from there.
- **Room:** `reverbMix` overrides the palette's room. `sidechainDb` sets how hard music pumps under the kick. `voiceDuckDb` sets how far music drops under a voice line (default 8).

**Harmony.** Choose the key and mode from the brand's mood, then voice the chords yourself. Don't copy the last film's MIDI numbers.

| Mood | Mode / progression | Example (MIDI) |
| --- | --- | --- |
| Optimistic, consumer | Major I–V–vi–IV | C `[48,55,60,64]` G `[43,55,59,62]` Am `[45,57,60,64]` F `[41,53,57,60]` |
| Bright, wonder | Lydian (raised 4th), add9 | Cadd9 `[48,55,62,64]` D/C `[48,54,57,62]` |
| Calm, precise | Sus2 / sus4, few changes | Dsus2 `[50,57,62,64]` Asus4 `[45,52,57,62]` |
| Tension → relief | Minor i–VI–III–VII, resolve to major on the payoff | Am `[45,57,60,64]` F `[41,57,60,65]` C `[48,55,60,64]` G `[43,55,59,62]` |
| Dark, cinematic | Minor with a held low drone | Dm drone `[38,50,57]` under moving upper notes |

A lead line is a motif: 3–5 notes, repeated and varied. Land its highest note on the peak.

## Arc

- **Opening:** the first 2 s are heard. A cue, a bed, or the music reaches within 3 LU of the film's level on the hook, so a muted-then-unmuted viewer hears something right away.
- **Peak:** the product at its most capable lands on the loudest bars, on a downbeat. Lift into it with a section change (for example `groove` → `drive`), a chord change, or a held breath before it (`editing.md` §4: pull the music back before the reveal).
- **Declare it:** `treatment.payoffShape` is `lift`, `release` or `hold`, and `cue qa` checks the score stems (not the whole mix) for that shape on the payoff.
- **Release:** a film whose payoff is relief (calm, sleep, a burden lifted) can drop out of its loudest bars onto the peak instead. Put a cue on that downbeat so the moment is still heard.
- **Lockup:** the closing lockup lands on the final downbeat. The picture holds through the ring-out: at most 4 s, with the name at rest for at least 2 s. A fade only starts after the last beat, never over a beat.

## Cues and signature sounds

- **Few kinds, each with one job.** Use at most about four cue kinds per film (a touch, a send, an arrival, the signature), chosen from the product's world. Stacking three hits on every beat reads as noise. Run the solo-effects test on `.build/qa-foley-solo.mp4` (`editing.md` §4).
- **Timing:** the cue's attack lands on its visual frame or up to 2 frames after. Viewers notice early sound from about 45 ms and tolerate late sound up to about 125 ms. A whoosh or riser that leads its move is marked `"sync": { "lead": true }`. A sound that deliberately leads a cut is its own event (`editing.md` §3).
- **Built-in foley** (`audio.sfx`) is listed in `av-lock.md` §2. It's fast and deterministic, and it's the same in every film, so use it for UI furniture. The recorded ones there need `cue instruments`.
- **Signature sound:** the one sound people associate with the product. Generate it once and use it on the key moments:

  ```bash
  cue gen sfx "heavy couch scraping across a wooden doorframe, then a soft thud" --out assets/sfx/scrape.wav --dur 1.4
  ```

  Then reference it from an event: `"audio": { "file": "assets/sfx/scrape.wav", "gain": 0.8 }`. The file's attack (the first 5 ms within 20 dB of its peak) is placed on the frame. Other placements:
  - `"align": "peak"` lands the main hit of a sound that builds into it (a scrape ending in a thud, a swell into a slam).
  - `"hitSec": 1.12` names the moment in the file exactly.
  - `"align": "start"` starts the file itself on the frame.

  - **Beds** (rain, room tone, an engine hum): `"loop": true` fills the event's duration with crossfaded seams, and `"gainKeys": [[0, -30], [1.5, -6], [6, -6], [7, -40]]` (seconds from the cue, dB) makes it swell, breathe or fade, so ambience follows the story without a hand-made script.

  Generated sounds often swell in rather than strike, so prompt hits as "sharp" or "sudden", and check the placement on `av-report.png`. A recorded product sound (a real click, a real chime) works the same way and beats any synthesis.

## Music: synthesized, fitted, or generated

| Option | How | Pick it when |
| --- | --- | --- |
| **Generated track** (default) | `cue gen music <dir> --takes 3` | Most launch films. Real produced music, composed one section per act at the film's key and tempo, with on-screen directions per section. The owner preferred it over the synth for the street-food film (Dec 2026 audition), and the automatic pick matched theirs. |
| **Synthesized score** | `score.style` (+ `score.arrange: true` to compose from the acts) | Drafts, offline work, and hit-dense edits where every musical hit is composed to a frame: the owner kept the synth for the search film, whose score was built around its cuts. |
| **Fitted track** | `cue track <dir> song.mp3` | You have a licensed track that fits the brand. |

Pick by ear when you can: `cue audition <dir>` (after a render) writes the same picture and foley under the current score and under every generated take. Give those to the owner or to a model that listens. Without ears, `gen music` keeps the take whose sections turn hardest where the acts change, and that matched the owner's pick in the audition.

**Level and mood:** the owner's verdict on synth scores was "sounds like a loop, cheap, wrong mood or level". Write a `treatment.musicBrief` from the product's world, keep music under the foley (generated tracks are mixed at gain 0.8 by default), and let `score.dynamics` and `audio.hit` make it turn with the story.

**Arranger:** `"score": { "style": "...", "arrange": true }` composes every empty part from the cue sheet:
- Act energy picks the groove.
- Every act change gets a chord change, with a drum fill into it.
- The motif climbs act by act and peaks on the payoff over a dominant-to-tonic cadence.
- A breath opens before a `lift` payoff, and the score drops onto a `release`.
- The closing act sits on the tonic and rings out.

Pass `{ "arrange": { "key": "...", "progression": ["i","VI","III","VII"], "motif": [0,2,4,3], "bassGain": 0.26 } }` to steer it. Raise `bassGain` for a heavier low end; the whole master gets quieter for it. `audio.hit` adds a composed response on any event: a chord `stab`, a lead `accent`, or a `drop` (the whole score stops for the beat before it). Stabs and accents land on the foley stem, so they still sound over a fitted track; with no chord under the event they voice the tonic triad of `score.key` / `treatment.key` (no key at all is a compile error).

`cue track` measures the file's tempo and first downbeat (`track_map.py`). It stretches the file up to ±8% to the cue sheet's BPM, trims it so the first downbeat is frame 0, writes `assets/music/track.wav`, and sets `score.track`. A track further than 8% away is refused, with the nearest whole-frame BPM to switch to. Remove the score's sections and chords unless you want them layered on top. `tel.kick` and `tel.motif` then read the track's low band and upper mids, so the scene still reacts to it.

An ambient bed with no beat (rain, drone, soundscape) has no grid to fit: `cue track <dir> bed.wav --free` places it unstretched from its first sound (`gen music` falls back to this automatically), and the film's cues follow the picture instead of a pulse.

A generated track keeps its sections on the acts: `cue gen music` trims only its leading silence (`--trim onset`), never jumps to a detected bar 1. `cue track` clears the synthesized score's sections, chords, bass and melody unless you pass `--layer`, and a fitted track skips the palette's tape and room (it is already mixed).

`cue gen music` builds an ElevenLabs composition plan with one section per act (acts under 3 s merge into the next). Each section is sized to its act and carries the act's energy, the BPM, and "instrumental". The plan then goes through `cue track`. It costs about $0.15 per minute of music (Dec 2026). ElevenLabs' Music Terms (Oct 9 2026) allow commercial online use on paid plans, which covers X, but not film, TV, or radio. Try a couple of seeds (`--seed`) and keep the one whose sections actually change where the acts do.

## Voiceover

Most X launches stay **text-first**: the feed autoplays muted, and fast type reads faster than speech. Choose voice when it carries something text can't:

| Use voice | Stay text-only |
| --- | --- |
| Hackathon and demo cuts over ~40 s, where judges listen | 20–30 s X launches with fewer than about 12 words of copy |
| Founder or human-story films, where tone is the point | Fast kinetic proof, where the UI does the talking |
| Voice, audio, or AI-assistant products: the voice *is* the product | Films whose rhythm comes from cuts and foley |
| Explaining a mechanism needs more than ~15 words | Mascot and joke films, and anything that reads fine muted |

### What a line says

A line adds what the picture can't show: a motive, a consequence, a feeling, or a fact off screen. Four rules:

1. **Someone with a stake says it.** A user, a parent, the shop owner, the product as a character. Name them in `treatment.voice` with what they want.
2. **Never describe the picture.** If a viewer with the sound off already knows it, cut the line.
3. **Never announce** the video, the product or its category: no "Introducing", "Meet", "Say hello to", "Welcome to" or "In this video". The product is implied by what the speaker does with it.
4. **Never read the on-screen copy.** Captions of the line are fine; a headline with the same words is not.

| On screen | Before | After | What it adds |
| --- | --- | --- | --- |
| Coins fall into a phone | "Coins that come back." | "That's Friday's coffee paid for." | Consequence |
| The app opens | "Introducing Corner." | "Mum stopped asking me to stop by the shop." | Motive |
| An order is marked ready | "Your order's ready." | "I'm still in my slippers." | Feeling |
| A missed call on a phone | "She missed a call from Dad." | "Dad called. I let it ring." | A choice only she knows about |

Read the script without the picture: it should sound like a person talking about their life, not a list of features. Then watch muted: if the voice added nothing, make the film text-only.

`cue lint` warns when a line opens like an announcer, and when at least 80% of its words are already on screen while it plays ("eight" matches "8"). It skips the line's own caption (`visual.kind: "caption"`, or `visual.text` on the voice event itself) and one-word lines.

### Producing it

**One line first.** Play it over the draft for the owner before making the rest.

**Always burn in captions when there's voice.** Most viewers start muted, and the captions are copy (`type.md`).

**Authoring.**

```json
"voice": { "voiceId": "JBFqnCBsd6RMkjVDRZzb", "model": "eleven_v4", "stability": 0.45 },
"events": [
  { "id": "vo.hook", "at": "1:3", "audio": { "voice": "[curious] Your couch is seventy-five centimeters wide." }, "visual": { "kind": "caption" } }
]
```

- `cue voice <dir>` generates one take per line (ElevenLabs `eleven_v4`, character timestamps). Takes are cached in `assets/voice/` by text, voice, and settings, so only changed lines are regenerated. `eleven_v4` ignores `speed` (the compiler rejects it); pace a line with punctuation and line breaks, or switch `voice.model` to `eleven_multilingual_v2`. Each take records where speech starts in the file, and the line is placed so speech starts on its frame. It needs `ELEVENLABS_API_KEY` (env, or `~/.config/launch/secrets.env`).
- **Captions:** the kit's `captions` sets them from the word timings; `cue.words(e)` and `cue.word_at(at, e)` give those for your own. `tel.voice(at)` is the voice's envelope.
- **Event length:** a voice event's `durFrames` defaults to the take's length. Lint warns when a line runs into the next one, and when a line has no current take.
- **Ducking:** music and bass duck by `voiceDuckDb` under speech, and drums duck partly.
- **Writing for the ear:**
  - Lines of 12 words or fewer, about 2.5 words per second.
  - Spell numbers the way they're said ("seventy-five centimeters").
  - Put one idea per line, and cut where you'd breathe.
  - Audio tags like `[excited]`, `[whispers]`, or `[laughs]` are spoken as direction, not as words, and they're stripped from captions. Use one per film at most.
- **Voice choice:** `cue voices --search warm` lists voices. Pick by the brand's voice: calm and low for finance, bright for consumer, and the founder's own cloned voice only with their consent.
- **Cost:** about $0.08 per 1,000 characters, so a 30 s script costs cents.

## Levels

- `cue audio` masters to `masterTargetLufs` (default −13.5 LUFS) with a −2.5 dBTP WAV ceiling, and `cue qa` holds the encoded MP4 to −16 to −13 LUFS and ≤ −1.0 dBTP.
- A cue stacked on the peak's kick can push the true peak over after the AAC encode. Trim that cue 1–2 dB rather than moving it off the beat.
- Voice should sit clearly over the music. If `qa-phone.mp4` makes words hard to follow, raise `voiceDuckDb` (10–12) before raising the voice.

## Ears

`cue qa` writes `.build/qa-foley-solo.mp4` (effects only) and `.build/qa-phone.mp4` (mono, 280 Hz–6.4 kHz, roughly a phone speaker). When a model that takes audio is reachable, ask it about taste, never timing:
- Does the palette suit the product and its audience?
- Does the ending land or cut off?
- Does the mix build to the peak?
- Does any cue grate?
- Is every voice word clear on the phone preview?

Write its answers in the film notes. Timing is `cue qa`'s job.
