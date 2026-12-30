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

## Only what changed, on every Mac you have

```
farm <scene.py> <out folder> <frames> --draft    360 wide, in <out>/draft: judge the movement here first
farm <scene.py> <out folder> <frames>            900 wide, 4 samples, in <out>
```

`<frames>` is like `0-342/2,372-515`. `--with <file or folder>` sends something else the scene reads, `--here` stays on this Mac, `--fresh` forgets what was drawn, `--whole` draws every final in full (without it small movements can stand still for a few frames), `--size` and `--samples` change the final.

The script is any Blender scene that takes `<out folder> <width> <samples> <frames>` and loops like this:

```python
import os, sys, bpy
sys.path.insert(0, os.path.join(os.getcwd(), "engine/stage"))   # a farm starts in the repo's folder on every Mac
import frames                        # engine/stage/frames.py
folder, width, samples, spec = sys.argv[sys.argv.index("--") + 1:]
prefs = bpy.context.preferences.addons["cycles"].preferences     # Blender starts with factory settings: without this Cycles draws on the CPU
prefs.compute_device_type = "METAL"; prefs.get_devices()
...                                  # scene, its size from width, cycles.device = "GPU", cycles.samples = int(samples)
for f in frames.asked(spec):
    ...                              # pose the scene for f, frame_set included
    frames.draw(scene, folder, f)
```

- Each frame gets a mark made from everything it shows. The same mark as last time means it isn't drawn again.
- A final compares the new draft with the draft of a finished frame, and draws only the part that differs. The rest comes from the finished one, with the light adjusted. If a flat surface seems to jump where one run of frames ends, use `--samples 8`.
- Other Macs are lines in `~/.config/launch/farm`: `<ssh host> <folder this repo is in there>`. They need Blender, and `ssh <host>` has to work without a password. One that is off or hangs only costs time. If one stops halfway, run it again.
- The parts come in nine sizes. The first time a Mac meets one, its denoiser compiles for 2 to 30 s, so the first final on a new Mac is slow.
- A final that doesn't fit its draft is drawn again, because Blender can leave things out when memory runs short.
- Geometry nodes, cloth, soft bodies, fluid, particles, dynamic paint, multires and strips in the sequencer always count as changed.
- The frames come in any order, two Blenders share them. So set everything a frame shows each time: what is left from another frame gives another picture and another mark.
- Up to two Blenders draw on each Mac, the second only while enough memory is free. While someone else waits in `bl`, this Mac's farm gives one of them up after 90 s and queues again for it, and its last one after 5 minutes. So a still gets in between.
- Cycles takes half of the memory it thinks is free, so `bl` holds it to `CYCLES_CONCURRENT_STATES_MAX=2097152`, and two renders fit side by side. Set that yourself for another limit.
- The Blenders that drew the draft go on with the finals, so a scene is built once per Blender, with the final's width and samples. Only a file edited in between makes `farm` start new ones.
- Measure shapes before the loop. In it, `frames.asked` has most modifiers turned off outside the render, so an evaluated mesh, a ray cast or `dimensions` gives the bare shape. Armatures stay on, and everything on a thing with geometry nodes or a simulation. If a script has to measure in the loop, it turns `show_viewport` on again for the modifiers it needs, as that is not part of a mark.

`cue-stage` doesn't use it yet.

## Modules

| module | what it owns |
|---|---|
| `stage/core.py` | clock, scene, order of finishing |
| `stage/draw.py`, `run.py`, `cue-stage`, `bl` | commands, frames, movies, the queue |
| `farm`, `farm.py`, `frames.py` | drawing only what changed, on every Mac |
| `stage/actor.py` | a character: controls, keys, spacing, contacts, lip and eye |
| `stage/moves.py`, `library/` | performances: acting beats, gaits, mocap put on our rigs |
| `stage/flesh.py` | what follows by itself: overlap, jiggle, squash, cloth, hair |
| `stage/look.py` | light, materials, worlds, compositing, render settings |
| `stage/lens.py` | cameras and cuts |
| `stage/fx.py` | particles, smoke, water, breaking, crowds |
| `stage/letters.py` | 3D type and motion graphics |
| `stage/eye.py` | measures motion: arcs, spacing, sliding feet, clipping, dead limbs |

Order for `st.later`: contacts 10, performance fixes 20, cloth and jiggle 30, effects 40, look 50.
