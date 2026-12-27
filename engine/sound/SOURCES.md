# Sound

One command takes a film's resolved cue sheet and returns its music, its sound design and a finished master.
Everything runs on this Mac: no account, no API, no paid call. It needs an Apple silicon Mac with `uv`, FFmpeg,
CMake, Git and the command-line build tools, 6 GB for weights and effects, and 7 GiB free after that.

```sh
./install          # the music generator, its weights and the judges; every file is checked
uv run --no-project --with numpy --with scipy --with soundfile python -I fetch.py    # 459 effects
../../studio/cue instruments    # only if the studio's recorded instruments are missing
```

## Render

```sh
./sound /path/to/cues.resolved.json /tmp/score
./sound ../../films/button-r1/cues.resolved.json /tmp/button \
  --design examples/button.json --video ../../films/button-r1/out.mp4
./sound examples/trailer.json /tmp/trailer --design examples/trailer-design.json
```

**As a film's own soundtrack:** put the design file in the film as `score.json`. `cue audio` and `cue render` then use this
master instead of the synthesized score (the scene still moves to the synthesized one's telemetry). Not with voice lines yet.

Use an empty output folder outside the film. Running it again plays only what changed in the prompt, the seed or the
length; effects and levels change without new music. `--takes 6` gives more performances to choose from.

- `master.wav`: 48 kHz, 24 bit, at the sheet's `masterTargetLufs` (-14 without one), true peak at or below -1.5 dBTP. `picture.mp4` with `--video`.
- `notes.wav`, `drums.wav`, `effects.wav`, `room.wav`: stems before the master; they add up to the mix. Notes and drums are
  the sustained and the percussive part of one performance, not separate players. `score.wav` is the two together.
- `takes/takes.json`: every performance and its marks. `layers.json`: every effect, its source and its sample position.

### How the music follows the film

A **movement** is a run of acts that share one performance. A new one begins after a rest, or where the energy leaps by
0.35. Energy at or below 0.12 is silence. Later movements play the first one's tune again in their own dress. Each take is
put on the film's beat, begins on a downbeat, and is moved once, on a beat, so that its own last chord falls on the event
`end`. If no take closes by itself, a recorded chord does it. An `audio.hit` of `stab` or `accent` strikes recorded brass
or piano on the cue, and `drop` leaves the beat before it empty.

The prompt comes from `treatment.musicBrief` and the energies. A design file says it better:

```json
{"score": [{"from": "find", "prompt": "Sneaky cartoon tiptoe music in F major. Solo bassoon and pizzicato strings ..."},
           {"from": "boom", "prompt": "Explosive joyful big band swing in F major ...", "theme": true, "faith": 0.35}]}
```

`theme` plays the first tune again and `faith` says how closely. `"takes": 8` asks for more (9 at most), `"use": 2` overrules the marks.
Name real players and a room, and end with "live recording, instrumental". Say the key.

### How a take is picked

Two outside models listen to every cut on the CPU (`judge.py`). AudioBox Aesthetics predicts how people would rate
production quality (PQ) and enjoyment (CE), 1 to 10. CLAP says how much nearer it is to a recording of real players than
to cheap MIDI (`live`). Key, pulse, whistling cymbals and the fit to the acts' energy are measured in `score.py`.
Real records measured PQ 7.2 to 8.0, CE 6.7 to 7.8 and `live` +0.21 to +0.35. The marks choose between takes. They don't
know what is funny, moving or worn out: a person still has to listen.

### Sound design

`events` in the design replaces a cue's effects with layers:

```json
{"events": {"press": [{"kind": "heavy soft landing", "gain": 0.7, "pitch": 0.8, "length": 0.31}],
            "leap": [{"kind": "whoosh", "speed": [0.02, 0.1, 0.5, 1, 0.6, 0.3], "length": 0.4, "gain": 0.36}]},
 "room": {"surface": "room tone lobby", "gain": 0.011}, "room_in_silence": 0.7, "silence": [[5.45, "boom"]]}
```

- `impact`: metal transient, soft body, generated sub, boom tail and debris. `step`: a different recording and pitch each
  time, with cloth; `surface` picks the floor. `riser`: ends on the cue. `whoosh`: `speed` is the moving object's real speed,
  equally spaced over `length`; it bends pitch and loudness, and its fastest point falls on the cue.
- `bell`: a recorded glockenspiel on the note `key` (MIDI number), so it can agree with the music.
- Any other `kind` is a search. The recording's measured peak is put on the cue, to the sample.
- `length` in seconds, `pitch` as playback rate, `gain` as peak, `decay` in seconds, `pan` from -1 to 1.
- `room` lies under the whole film. `silence` empties every bus between two times or events; `room_in_silence` leaves the place.

```python
from effects import find
row = find("heavy soft landing", length=0.4)    # refuses with the list of tags when nothing matches
```

## Compare

```sh
uv run --no-project --with numpy --with scipy --with soundfile --with pillow \
  python -I compare.py /tmp/button --original ../../films/button-r1/out.mp4
```

The old one first, the new one second, matched in loudness by gain alone: `AB.wav`, and `AB.mp4` with a picture. `phone.wav` is
what a small mono speaker plays. `comparison.png` shows both spectrograms at one level.

## Play a composition again

```sh
uv run --no-project --with numpy --with scipy --with soundfile python -I examples/soon.py ../../films/soon-r1 /tmp/soon
```

For music that is well written but sounds artificial. Each act of the finished stems is played again in three ways, from
close to free (`cover-nofsq`; plain `cover` loses the tune), put back on the written beat and rests, and judged with
the original drums beside the written recording, which stays when nothing beats it. New and old are only mixed where the
new take's notes agree with the written ones (r of 0.8 or more). `acts.json` has the correlation of the
twelve note strengths between written and new, eighth of a second by eighth, without time warping. It can't hear octaves.
Prompts and act times for this one film are at the top of the file; `examples/soon-design.json` has its effects.

## Rights

- **Music**: [ACE-Step 1.5](https://huggingface.co/ACE-Step/Ace-Step1.5), MIT. The model card: "You can strictly use the
  generated music for **commercial purposes**." That is leave to use the model, not a promise that a tune is original.
  Weights from the [GGUF conversion](https://huggingface.co/Serveurperso/ACE-Step-1.5-GGUF) (MIT), run by
  [acestep.cpp](https://github.com/ServeurpersoCom/acestep.cpp) (MIT) on Metal. Pinned in `install`. A lock shared with the
  other renderers on this Mac keeps one generation in memory at a time.
- **Stable Audio 3** was excluded on 27 December 2026. The [small music checkpoint](https://huggingface.co/stabilityai/stable-audio-3-small-music)
  requires a login and acceptance of the licence and Gemma terms. The public [Community License](https://stability.ai/community-license-agreement)
  describes free access for “people or organizations generating annual revenue of less than US $1,000,000 (or local currency equivalent).”
  The checkpoint's own `LICENSE.md` also requires authentication. No weights were downloaded or run.
- **Judges**: [AudioBox Aesthetics](https://huggingface.co/facebook/audiobox-aesthetics), CC BY 4.0 weights, and
  [CLAP](https://huggingface.co/Xenova/clap-htsat-unfused), a conversion of LAION's Apache 2.0 model. Neither puts anything into the sound.
- **Effects** (`sources.tsv` names each file; none are in Git):
  - 247 from [Kenney](https://kenney.nl/support), CC0.
  - 205 from the [Sonniss #GameAudioGDC](https://sonniss.com/gdc-bundle-license/) bundles of 2015 and 2017 to 2023, under licence 2.0 of
    27 August 2026: "personal and commercial projects without attribution to the original creator", synchronized with "games, films,
    television & interactive projects". Never hand on the files, not in a repository, a template or a download either; never train on them.
    They come one by one from the [gamesounds.xyz](https://gamesounds.xyz/) mirror, which Sonniss doesn't run.
    For a client who asks for papers, download the same bundle from Sonniss.
  - 7 from Wikimedia Commons, CC0 or public domain: applause, cheers, typing, a cash register.
- **Recorded chords**: the studio's own instruments, through `cue instruments`.
