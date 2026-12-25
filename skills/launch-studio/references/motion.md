# Motion

Motion communicates weight, energy, and intent. Avoid flat linear glides and dead static fades — match the physics to the brand's character.

## Motion characters & curves

Choose one primary character for the film:

| Character | Feel & physics | Best for |
| --- | --- | --- |
| **Kinetic / Expressive** | Crisp `easeOutBack` spring overshoot (`s = 1.2–1.65`) on hero arrivals, `easeOutExpo` snaps, damped impact shake (`exp(-dt * 11)`), dynamic trails, lighting sweeps | Brand launches, viral social films, creative tools |
| **Playful** | Gravity bounces (`bounce 0.30–0.40` on landing objects or popups), punchy scale pops | Consumer apps, games, humorous hooks |
| **Precise** | Critically damped springs (`bounce = 0`, `SNAP 0.35s`, `MOVE 0.50s`, `GLIDE 0.80s`), one `LIFT` (`0.45s, bounce 0.35`) on the climax | Developer tools, financial dashboards, clinical SaaS |
| **Weighted / Luxury** | Slow `GLIDE` (`1.2–1.4 s`, `bounce = 0`), sweeping specular highlights, unhurried log-space pushes | Hardware, luxury, editorial |
| **Mechanical** | Deliberate stepped cadence (advance every `3–6` frames at 60 fps, counted from move start — never quantized from a spring) | Terminals, split-flaps, clocks, telemetry |

### Core easing helpers (HTML5 Canvas / JS)

```js
const easeOutCubic = (t) => 1 - Math.pow(1 - clamp(t, 0, 1), 3);
const easeInCubic  = (t) => Math.pow(clamp(t, 0, 1), 3);
const easeOutExpo  = (t) => (t >= 1 ? 1 : 1 - Math.pow(2, -10 * clamp(t, 0, 1)));
const easeOutBack  = (t, s = 1.5) => {
  const u = clamp(t, 0, 1) - 1;
  return 1 + (s + 1) * u * u * u + s * u * u;
};
```

### Core spring tokens (closed form, seek-safe)

A spring is a pure function of time since its cue, so seeking straight to any frame gives the same pose (no per-frame integration state):

```js
// duration ≈ settle time, bounce 0 = critically damped, 0.35 = one visible overshoot
function spring(dt, duration = 0.5, bounce = 0) {
  if (dt <= 0) return 0;
  const w = (2 * Math.PI) / duration;
  const zeta = 1 - bounce;
  if (zeta >= 1) return 1 - (1 + w * dt) * Math.exp(-w * dt);
  const wd = w * Math.sqrt(1 - zeta * zeta);
  return 1 - Math.exp(-zeta * w * dt) * (Math.cos(wd * dt) + (zeta * w / wd) * Math.sin(wd * dt));
}
const SNAP  = (dt) => spring(dt, 0.35, 0);
const MOVE  = (dt) => spring(dt, 0.50, 0);
const GLIDE = (dt) => spring(dt, 0.80, 0);
const LIFT  = (dt) => spring(dt, 0.45, 0.35);
// usage: const p = MOVE(Cue.since(t, 'card.in'));
```

`Kinetic.springPop(dt, omega, zeta)` and `UIStage.evalCamera` use the same closed form.

## Layering, handoffs & seams

- **Stagger properties:** opacity completes quickly (`0.15–0.25 s`) while position, scale, and specular light carry momentum (`0.35–0.55 s`).
- **Beat accents + natural timing:** land major impacts and hero locks on musical downbeats while keeping natural UI clicks, anticipation, and comedic beats organic.
- **Clean handoffs:** clear old copy before placing new copy in the same region so lines never smear through each other.
- **Tight seams:** leave at most `4–6` frames of bare ground at 60 fps between adjacent beats unless an intentional pause/silence is the dramatic beat. What carries the eye across a cut (match shape, carried motion, a sound that leads) is in `editing.md` §3, and `qa-seams.png` shows every join.

## Screen-recording camera budget (anti-dizziness)

Aggressive camera zooms over screen recordings make viewers dizzy (`1× → 5×` in 0.4 s). Whenever animating a camera over captured UI footage:

1. **Size it at capture, not with the camera.** Record a smaller window (`1280×720` at 2–3× DPR) or zoom the app itself so decisive text needs at most `~1.5×` camera zoom to read on a phone.
2. **Zoom caps:** at most **`2.0×`** while the camera moves; at most **`3.0×`** for a static close-up reached by a clean cut and held steady. Never animate past `3.0×`.
3. **Cut for big scale jumps:** any wide-to-close change larger than `1.5×` is a **hard cut on a beat**, not a whip-zoom across UI text.
4. **Log-space zoom interpolation:** interpolate scale in log space (`a * Math.pow(b / a, p)`) around the shared anchor point so the frame never swims.
5. **Held camera, changing UI:** hold the camera steady (`≥ 1.0 s` on a click's result, `1.5–2.5 s` on a payoff; `70%+` of frames held camera / `< 3%/s` drift) while the **UI itself** stays active with real clicks, streaming text, and updating state. Keeping the UI alive also keeps `av_sync.py` from flagging a loud score over a near-static picture.
6. **Diagnostic audit:** run `uv run $LAUNCH_HOME/engine/scripts/motion_audit.py <out.mp4>` on screen-recording demos (target `< 2%` of frames above `12 px/frame` 60 fps-equivalent, `> 70%` held camera). Do not use optical-flow caps to reject intentional Canvas particle or transition scenes.
