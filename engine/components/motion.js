/* Launch Studio — Moves timed by distance and weight (pure functions of t, seek-safe)
 * How to choose the numbers: skills/launch-studio/references/motion.md
 */
window.Motion = (() => {
  'use strict';
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

  // Relative weights: a cursor or chip, a card or phone, a laptop or chair, a door or vehicle
  const MASS = { light: 0.4, medium: 1, heavy: 3, massive: 8 };

  // Seconds to move `dist` under the same push: T grows with sqrt(mass * distance).
  // `span` is the frame's short side, in the units of `dist` (px, or scene units for 3D).
  function duration(dist, mass = MASS.medium, span = 1080) {
    return Math.max(0.15, 0.65 * Math.sqrt((mass * Math.abs(dist)) / span));
  }

  // Minimum-jerk curve: speeds up from rest, slows back to rest
  function ease(u) {
    const p = clamp(u, 0, 1);
    return p * p * p * (10 + p * (6 * p - 15));
  }

  // Progress 0..1 of a move that comes to rest exactly at landT (land it on the beat)
  function land(t, landT, dist, mass, span) {
    const T = duration(dist, mass, span);
    return ease((t - landT + T) / T);
  }

  // Progress 0..1 of a move that starts at startT (an answer to a click or a hit)
  function leave(t, startT, dist, mass, span) {
    return ease((t - startT) / duration(dist, mass, span));
  }

  // Spring response 0..1+: bounce 0 settles without overshoot, 0.35 shows one
  function spring(dt, dur, bounce = 0) {
    if (dt <= 0) return 0;
    const w = (2 * Math.PI) / dur;
    const zeta = 1 - bounce;
    if (zeta >= 1) return 1 - (1 + w * dt) * Math.exp(-w * dt);
    const wd = w * Math.sqrt(1 - zeta * zeta);
    return 1 - Math.exp(-zeta * w * dt) * (Math.cos(wd * dt) + ((zeta * w) / wd) * Math.sin(wd * dt));
  }

  // Seconds for a drop of `height` px at `pxPerMeter`
  function fallTime(height, pxPerMeter) {
    return Math.sqrt((2 * height) / (9.81 * pxPerMeter));
  }

  // Px fallen `dt` seconds after release, with bounces that keep `bounce` of the impact speed
  function fall(dt, height, pxPerMeter, bounce = 0) {
    if (dt <= 0) return 0;
    const g = 9.81 * pxPerMeter;
    const T = fallTime(height, pxPerMeter);
    if (dt < T) return 0.5 * g * dt * dt;
    let since = dt - T;
    let v = g * T * bounce;
    while (v > 0.01 * g * T) {
      const air = (2 * v) / g;
      if (since < air) return height - (v * since - 0.5 * g * since * since);
      since -= air;
      v *= bounce;
    }
    return height;
  }

  // Motion blur: averages `samples` draws while the shutter is open (0.5 of a frame = 180 degrees).
  // `draw(ctx, t)` paints the whole opaque picture that moves; draw copy and UI text after this.
  // The shutter opens at t and closes inside the same frame, so a cut never blends two shots.
  let layer = null;
  function blur(ctx, t, draw, { fps = 60, shutter = 0.5, samples = 8 } = {}) {
    const { width, height } = ctx.canvas;
    if (!layer) layer = document.createElement('canvas').getContext('2d', { alpha: false, willReadFrequently: true });
    if (layer.canvas.width !== width || layer.canvas.height !== height) Object.assign(layer.canvas, { width, height });
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.globalCompositeOperation = 'source-over';
    for (let i = 0; i < samples; i++) {
      layer.save();
      draw(layer, t + (i / samples) * (shutter / fps));
      layer.restore();
      ctx.globalAlpha = 1 / (i + 1);
      ctx.drawImage(layer.canvas, 0, 0);
    }
    ctx.restore();
  }

  return { MASS, duration, ease, land, leave, spring, fallTime, fall, blur };
})();
