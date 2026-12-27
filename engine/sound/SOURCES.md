# Sound

Run from `engine/sound` on an Apple silicon Mac with `uv`, FFmpeg, CMake, Git,
curl and the command-line build tools. No account, music API, or server.
The installer checks the four pinned weights. Keep 7 GiB free **after** setup.
Do not run two installers. The two fetches resume interrupted transfers.

```sh
./install
uv run --no-project --with numpy --with scipy --with soundfile python -I fetch.py
../../studio/cue instruments  # only if the studio's recorded instruments are missing
```

## Render

```sh
./sound /path/to/cues.resolved.json /tmp/score
./sound ../../films/button-r1/cues.resolved.json /tmp/button \
  --design examples/button.json --video ../../films/button-r1/out.mp4
./sound examples/trailer.json /tmp/trailer --design examples/trailer-design.json
```

Use an empty output folder outside the film. `--take /tmp/button/request00.wav`
reuses the original performance when changing effects or levels. `master.wav`
is 48 kHz stereo PCM24. `notes.wav`, `drums.wav`, `effects.wav` and `room.wav`
are floating-point pre-master buses; `score.wav` is notes plus drums, not
another bus to sum. Notes and drums are harmonic/percussive estimates, not
isolated players. `--video` copies the video stream and checks the encoded AAC.
`levels.json` reports FFmpeg loudnorm input measurements, `edit.json` the source
pulse and edits, `layers.json` the sample offsets. `start + peak` is the layer
cue sample before bus processing; debris intentionally follows the strike.

The prompt uses `treatment.musicBrief`, key, BPM and act energies. A `brief`
in the optional design overrides the prompt direction. The measured pulse
search is local (±8% around the requested tempo); a weak match leaves the take
unstretched. This is not proof the model played in time or in key. Silence
acts (energy ≤0.12) rest the music. `audio.hit` places `stab` and `accent`
from `hitMidi` and stops the score for a beat before a `drop`. `end` releases
the band onto a recorded tonic chord with its natural decay; supply a major
or minor key. Without `end`, the last beat is the release. Check the result
against the picture before committing to a take.

Design `events` replaces a named event's effects with a list of layers. Use
`impact`, `step` with `surface`, `whoosh` with equally spaced `speed` samples,
`riser` ending at the cue, or a search such as `click switch button`. `length`
is seconds, `pitch` playback rate, `gain` peak amplitude, `decay` exponential
time in seconds and `pan` −1 to 1. Button's `speed` is the distance travelled
per frame by the purple costume centroid around takeoff, normalized to its
maximum. `room` fills the film with a matching field recording. `silence`
pairs are seconds or event IDs and cut all buses. Standalone renders support
local one-shot `audio.file` with start, attack, peak or `hitSec` alignment.
Keep voice, looping beds, telemetry and full native cue semantics in the
studio; this command does not replace `cue audio`.

```python
from effects import find
row = find("heavy soft landing", length=0.4)
```

## Compare

```sh
uv run --no-project --with numpy --with scipy --with soundfile --with pillow \
  python -I compare.py /tmp/button --original ../../films/button-r1/out.mp4
uv run --no-project --with numpy --with scipy --with soundfile \
  python -I examples/soon.py ../../films/soon-r1 /tmp/soon
```

`compare.py` puts A first, B second, matching by gain alone. It writes
`AB.wav`, `AB.mp4` when there is picture, a mono 280 Hz–6.4 kHz `phone.wav`,
and `comparison.png` and `.json`. Plots share a −16 LUFS gain reference and
one dBFS scale; headers are the unadjusted measurements. Band power is
relative to full-band mono. High flatness describes 8–16 kHz spectral
texture on active frames; it cannot decide if a cymbal sounds natural.

The Soon example uses only the isolated tune as guide and timbre reference
for `cover-nofsq`. It keeps the existing harmony, drums and bass, substitutes
recorded applause for the stadium voices, and cuts the music at `wake`.
`--pilot food` runs one act; `--reuse` remixes saved `raw.wav` takes.
`chroma.json` compares active guide frames with the raw and envelope-matched
melodies, not with a mix containing the original backing. It averages
12-bin Pearson correlations in 125 ms windows at 62.5 ms intervals without
time warping. Pitch class cannot detect octave errors or assess tone.

## Rights and provenance

- [ACE-Step 1.5](https://huggingface.co/ACE-Music/Ace-Step1.5), MIT.
  The model card says: “You can strictly use the generated music for
  **commercial purposes**.” [MIT text](https://github.com/ace-step/ACE-Step-1.5/blob/main/LICENSE):
  “to deal in the Software without restriction”. This is permission to use
  the model, not a guarantee of originality or clearance of a supplied guide.
  [GGUF conversion](https://huggingface.co/Serveurperso/ACE-Step-1.5-GGUF/tree/666ac70204440867d8c01ba4b119cc79c95b370a)
  (MIT), 0.6B planner and text encoder, Q8 Turbo DiT, BF16 VAE. The native
  [acestep.cpp](https://github.com/ServeurpersoCom/acestep.cpp/tree/dea01b490beb0a58dfd6d4b8d37bfb8392236176)
  backend is MIT, GGML on Metal, not PyTorch or MLX. The planner exits before
  synthesis and a file lock serializes generations. Keep upstream notices
  when redistributing software. No weights or binaries in Git.
- [Kenney](https://kenney.nl/support), CC0: “You’re free to use them, even
  in commercial projects.” 247 clips from Impact Sounds, UI Audio, RPG Audio,
  Casino Audio and Interface Sounds.
- [Sonniss #GameAudioGDC](https://sonniss.com/gdc-bundle-license/), 174 clips
  from 2017, 2018, 2019, 2020 and 2021–2023. Each bundle's `License.pdf` covers
  “personal and commercial projects without attribution to the original
  creator” and synchronization including “games, films, television & interactive
  projects.” Retain the original rights holders. Do not sell standalone clips,
  claim authorship, train models on them or use them as model inputs. They are
  mixed **after** generation.
- [GameSounds mirror](https://gamesounds.xyz/): `sources.tsv` names the pack,
  contributor and exact relative path for each download. The bank combines
  recorded foley, ambience and designed effects, not 421 unprocessed field
  recordings. Semantic tags come from the sources. The index measures length,
  absolute peak sample, power fraction below 240 Hz and spectral centroid in Hz
  after conversion to 48 kHz FLAC (first 30 s for long files).
- [Splendid Grand](https://github.com/sfzinstruments/SplendidGrandPiano/tree/1c595d827b7fd7f0be3134aaed0f90b3662a09cf),
  public domain AKAI samples via the existing `cue instruments` cache.
  The Soon example uses the film's own stems plus Wikimedia Commons
  “Sound Effects - Applause after a concert.ogg” (CC0) and “Clapping hurray.ogg”
  (public domain), documented in its `assets/sfx/raw/SOURCES.md`.
