# Motion

A viewer judges motion against real life: how far it went, how heavy it looked, how long that took. When those disagree, the shot looks fake and the viewer can't tell how much time passed.

## Tell the viewer how time runs

Every act in `cues.json` declares `timeMode`. Any mode but `real` also needs `timeCue`, the thing on screen that tells the viewer.

| `timeMode` | Use it when | `timeCue` examples |
| --- | --- | --- |
| `real` | The speed is the proof, or nothing is being timed | (none) |
| `fast` | The steps matter but the wait doesn't | A "3x" label for the whole stretch, a clock running fast, a progress bar that visibly runs |
| `slow` | A detail is too quick to see | A "slowed down" label, water or dust hanging in the air |
| `skip` | Nothing happens in between | A clock that jumps 2:14 → 2:31, daylight that has moved, "12 min later", a cup now empty |

- The cue is visible muted, at phone size, while the time change happens. Camera speed and music are not cues.
- Never speed up a product recording without a label. An unlabeled fast result reads as a false claim.
- One mode per act. When time changes partway, split the act there.
- A scene reads both fields from its act in `f.sheet.acts` (`time_mode`, `time_cue`).

`cue lint` fails a new film with an act that has no `timeMode`, or no `timeCue` when the mode isn't `real`.

## Duration comes from distance and weight

Never pick a duration by habit. The kit works it out: the same push takes longer to move something farther or heavier.

| Weight | Things | 200 px | Full width (1080 px) |
| --- | --- | --- | --- |
| `.Light` | Cursor, chip, icon, paper | 0.18 s | 0.41 s |
| `.Medium` | Card, phone, panel | 0.28 s | 0.65 s |
| `.Heavy` | Laptop, chair, full-screen window | 0.48 s | 1.13 s |
| `.Massive` | Door, vehicle, building, the camera itself | 0.79 s | 1.84 s |

```blood
// Comes to rest on the beat: the move starts early by its own duration
let p = land(s.cue.since(at, s.card), 620.0)
let y = 1350.0 - 620.0 * p
// Answers a click: starts on the cue
let q = leave(s.cue.since(at, s.open), 900.0, weight: .Heavy)
```

- `land` and `leave` start from rest and return to rest, so a heavier thing visibly takes longer to start and to stop. Set `span` to the frame's short side when it isn't 1080, or to scene units for 3D. `s.film.direction.land` and `leave` know the frame's size themselves.
- If a move doesn't fit before its beat, shorten the distance or start earlier. Don't make a heavy thing light.
- `spring(t, distance, bounce: 0.1)` is for things that are springy: a popover, a button, a rubber toy. `bounce` 0 to 0.15 for UI, up to 0.35 for one playful accent. Metal, glass, doors and cameras never overshoot.

## Move by the film's own force

When `cues.json` has a `direction`, move things through it instead of the free `land`, `leave` and `spring`, or the film goes back to everyone's ease-out:

```blood
let at = s.film.direction.at(at)                                   // the picture that is held now; do this first
let t = s.cue.since(at, s.drop)
let x = 900.0 * s.film.direction.land(t, 900.0, weight: .Heavy)    // there on the cue, the way this film arrives
c.turn(s.film.direction.lean(t, 900.0))                            // the tilt of something that hangs
```

| `force` | What it does | Belongs to |
| --- | --- | --- |
| `ease` | A steady hand | Interfaces, and films that declare nothing |
| `pose` | Wind-up, stretch, past it, rest: one pose a picture. Wants `hold` 4 to 6 | Puppets, cut paper |
| `clockwork` | `strokes` jerks a beat, each ending on the music | Machines, lifts, counters |
| `swing` | Hangs `length` metres under a moving hand; the length sets its time | Signs, lamps, keys, shadows on sticks |
| `roll` | A ball let go on a `slope` | Anything only gravity moves |
| `slide` | Shoved once, then friction (`grip`) | Paper, cards, glasses on a bar |
| `step` | There, and in the next picture elsewhere | Print, slides, stamps |

- Everything that arrives still arrives on its cue. `travel(distance)` says how long before it to start the cause.
- Don't add blur to held pictures: `at()` already gives a crisp time when `hold` is over 1.
- With `hold` over 1, set the sound on the event, not on the picture: the hold restarts at every event.
- `during(at)` is the same with the film's `break` in it, and `nudge(at)` the little shift of a camera moved by hand between pictures.

## Falling things

Falls follow gravity at a scale you state once per shot, taken from an object of known size: a phone is 0.15 m tall, so drawn 600 px tall it gives 4000 px per meter.

```blood
// phone, 0.15 m = 600 px; bounce is the share of speed kept each time
let y = y0 + fall(s.cue.since(at, s.drop), 900.0, per_meter: 4000.0, bounce: 0.3)
```

`fall_time(900.0, per_meter: 4000.0)` is when it lands: put the sound's cue there.

A close-up falls fast in pixels. To show it slower, multiply `t` by the rate and set the act to `slow`; never lower gravity.

## Nothing appears without a cause

Everything that enters was sent by something the viewer can see: a hand, a click, a door opening, an object it was behind, the edge of the frame, or a cut. No fading or scaling in from nothing in the middle of a shot. Copy is the exception: it may simply appear, on its cue.

Give each move the cause first and the result after it: press, then the panel answers 2–4 frames later.

## Motion blur

Real cameras smear what moves. Without blur, fast movement at 60 fps strobes.

- **Use it** on objects, camera moves and footage-like scenes that travel more than about 1% of the frame width per frame. The default is a 180 degree shutter: open for half of each frame.
- **A character at 24 fps** takes less: about 0.4 of a frame for walks, 0.05 to 0.15 for turns, hits, flying props and faces. Set it by the fastest thing on the face, not by the head's turn: with a walk's blur, a blink disappears. The last still frame before a move has to be sharp: in Blender `scene.render.motion_blur_position` says whether the blur starts at the frame, is centred on it or ends there.
- **Don't use it** on UI text, cursors over UI, held copy, logos, or anything the viewer reads while it moves.
- It is on by default and samples only what moves, as finely as it needs. Pass `crisp(at)` instead of `at` to whatever must stay sharp. In 3D, `Shot.shutter` is the same setting.

## Pick one character

| Character | How it moves | Best for |
| --- | --- | --- |
| **Kinetic** | Light weights, short distances, cuts instead of long travel | Social films, creative tools |
| **Playful** | Real falls and bounces, one springy accent | Consumer apps, games |
| **Precise** | `land` and `leave` only, no overshoot | Developer tools, finance |
| **Weighted** | Heavy masses, few moves, long holds | Hardware, luxury, editorial |
| **Mechanical** | Steps that advance every 3–6 frames, counted from the move's start | Terminals, split-flaps, clocks |

The character changes which weights and distances you choose, never the physics.

## Layering, handoffs & seams

- **Stagger properties:** opacity completes quickly (0.15–0.25 s) while position and scale take the full move.
- **Beat accents:** land impacts and hero locks on downbeats with `land`; keep clicks and comic timing natural.
- **Clean handoffs:** clear old copy before placing new copy in the same region so lines never smear through each other.
- **Tight seams:** leave at most 4–6 frames of bare ground at 60 fps between adjacent beats unless the pause is the beat. What carries the eye across a cut is in `editing.md` §3.

## Screen-recording camera budget (anti-dizziness)

Aggressive camera zooms over screen recordings make viewers dizzy (`1× → 5×` in 0.4 s). Whenever animating a camera over captured UI footage:

1. **Size it at capture, not with the camera.** Record a smaller window (`1280×720` at 2–3× DPR) or zoom the app itself so decisive text needs at most `~1.5×` camera zoom to read on a phone.
2. **Zoom caps:** at most **`2.0×`** while the camera moves; at most **`3.0×`** for a static close-up reached by a clean cut and held steady. Never animate past `3.0×`.
3. **Cut for big scale jumps:** any wide-to-close change larger than `1.5×` is a **hard cut on a beat**, not a whip-zoom across UI text.
4. **Log-space zoom interpolation:** the kit's `camera` does this; by hand, interpolate scale in log space (`a * Math.pow(b / a, p)`) around the shared anchor point so the frame never swims.
5. **Held camera, changing UI:** hold the camera steady (`≥ 1.0 s` on a click's result, `1.5–2.5 s` on a payoff; `70%+` of frames held camera / `< 3%/s` drift) while the **UI itself** stays active with real clicks, streaming text, and updating state. Keeping the UI alive also keeps `cue qa` from flagging a loud score over a near-static picture.
6. **Diagnostic audit:** run `cue qa motion <out.mp4>` on screen-recording demos (target `< 2%` of frames above `12 px/frame` 60 fps-equivalent, `> 70%` held camera). Do not use optical-flow caps to reject intentional Canvas particle or transition scenes.
