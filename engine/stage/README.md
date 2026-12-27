# The stage: Blender, driven by the cue sheet

Characters, simulation and 3D shots are made in Blender 5.3, headless, from Python. Cuelight keeps the clock, the type, the screens, the cut and the sound, and places the finished clip as footage. Nothing here reimplements what Blender does well.

```
cue-stage <film> <shot> still 3.2 vault+0.1     full frames at those times
cue-stage <film> <shot> sheet [n | from to n]   contact sheet
cue-stage <film> <shot> play [--from --to]      quick look at the motion, .build/stage/<shot>/play.mp4
cue-stage <film> <shot> render                  assets/stage/<shot>.mov (ProRes 4444), resumes
cue-stage demos <shot> ...                      the same for demos/<shot>.py, no film needed
```

`<shot>` can be `a,b,c` or `all`; `curves` in place of `sheet` lists faults in the motion without rendering. `ALPHA = True` in a shot keeps it transparent.

A shot is `<film>/stage/<shot>.py`: `FROM`, `TO` (cue or seconds), optionally `FPS` (24), `SIZE`, `SAMPLES`, and `def shot(st)`. Time is always the film's seconds or a cue (`"tap.1+0.2"`, `"b12"` is beat 12). `st.frame(t)` is the Blender frame, `st.later(work, order)` runs baking after the shot is described.

## Modules

| module | what it owns |
|---|---|
| `stage/core.py` | clock, scene, order of finishing |
| `stage/draw.py`, `run.py`, `cue-stage`, `bl` | commands, frames, movies, the queue |
| `stage/actor.py` | a character: controls, keys, spacing, contacts, lip and eye |
| `stage/moves.py`, `library/` | performances: acting beats, gaits, mocap put on our rigs |
| `stage/flesh.py` | what follows by itself: overlap, jiggle, squash, cloth, hair |
| `stage/look.py` | light, materials, worlds, compositing, render settings |
| `stage/lens.py` | cameras and cuts |
| `stage/fx.py` | particles, smoke, water, breaking, crowds |
| `stage/letters.py` | 3D type and motion graphics |
| `stage/eye.py` | measures motion: arcs, spacing, sliding feet, clipping, dead limbs |

Order for `st.later`: contacts 10, performance fixes 20, cloth and jiggle 30, effects 40, look 50.
