# Lines

A room held up by four lines of code. Delete `room.table()` and everything on it falls. Delete `room.gravity()` and it all floats. 18.5 seconds, one take, every frame drawn by the Blood code in `scene/`.

```bash
cue still examples/lines 3.1s    # the crash, one frame
cue sheet examples/lines 7.5s..13s/12
cue render examples/lines        # examples/lines/out.mp4, 1080x1350 at 60 fps
```

| File | What it holds |
| --- | --- |
| `cues.json` | Every time in the film, on a 120 bpm grid |
| `scene/motion.blood` | What falls, bounces, rolls and floats |
| `scene/things.blood`, `scene/room.blood` | The things on the table, and the room |
| `scene/light.blood`, `scene/camera.blood` | Morning, night, and where we stand |
| `scene/card.blood` | The four lines, the Undo key and the name |
| `assets/mix.wav` | The finished sound |

## Sound

The sound was made outside Blood, then mixed to the film's frames. The music comes from [ACE-Step 1.5](https://huggingface.co/ACE-Step/Ace-Step1.5) running on a Mac. The held note at night is a clarinet and cellos from [VSCO 2 CE](https://github.com/sgossner/VSCO-2-CE) (CC0). Effects are from Sonniss' GameAudioGDC bundles, Kenney's CC0 packs and a CC0 recording of a Model M keyboard; the marble, crackle and lamp hum are synthesized. The Sonniss sounds may be used in a film but not passed on as separate files, so please don't cut them out of the mix.
