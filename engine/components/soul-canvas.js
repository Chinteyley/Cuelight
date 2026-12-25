/* Launch Studio — Soul Cinema Toolkit (v2: 100% seek-independent pure functions of t)
 * Warm hand-made paper, living film grain, dip-pen ink, pure-function pointillist DotField,
 * and signified kinetic typography. Zero Math.random, zero seek-history state.
 * Load before your scene script: window.Soul
 */
window.Soul = (() => {
  'use strict';

  function mulberry32(seed) {
    let a = seed >>> 0;
    return () => {
      a |= 0; a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function hash2(seed, x, y) {
    let h = (seed ^ 0x9e3779b9) >>> 0;
    h = Math.imul(h ^ (x | 0), 0x85ebca6b);
    h = Math.imul(h ^ (y | 0), 0xc2b2ae35);
    h ^= h >>> 13; h = Math.imul(h, 0x27d4eb2f); h ^= h >>> 15;
    return (h >>> 0) / 4294967296;
  }

  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const lerp = (a, b, t) => a + (b - a) * t;
  const easeInOut = (t) => { const u = clamp(t, 0, 1); return u < 0.5 ? 2 * u * u : 1 - Math.pow(-2 * u + 2, 2) / 2; };
  const easeOut = (t) => 1 - Math.pow(1 - clamp(t, 0, 1), 3);
  const easeOutBack = (t) => { const u = clamp(t, 0, 1); const c = 1.70158; return 1 + (c + 1) * Math.pow(u - 1, 3) + c * Math.pow(u - 1, 2); };

  function makeGrain({ size = 256, tiles = 8, seed = 11 } = {}) {
    const canvases = [];
    for (let i = 0; i < tiles; i++) {
      const c = document.createElement('canvas');
      c.width = size; c.height = size;
      const g = c.getContext('2d');
      const img = g.createImageData(size, size);
      const rnd = mulberry32(seed * 7919 + i * 131);
      for (let p = 0; p < img.data.length; p += 4) {
        const v = 116 + rnd() * 24;
        img.data[p] = img.data[p + 1] = img.data[p + 2] = v;
        img.data[p + 3] = 255;
      }
      g.putImageData(img, 0, 0);
      canvases.push(c);
    }
    return {
      apply(ctx, w, h, frame, amount = 0.05) {
        const tile = canvases[((Math.round(frame) % tiles) + tiles) % tiles];
        ctx.save();
        ctx.globalCompositeOperation = 'overlay';
        ctx.globalAlpha = amount;
        ctx.fillStyle = ctx.createPattern(tile, 'repeat');
        ctx.fillRect(0, 0, w, h);
        ctx.restore();
      },
    };
  }

  function makePaper(w, h, { base = '#F5F1E8', seed = 3, fiberCount = 1100, blotch = 0.05 } = {}) {
    const c = document.createElement('canvas');
    c.width = w; c.height = h;
    const g = c.getContext('2d');
    g.fillStyle = base;
    g.fillRect(0, 0, w, h);
    const rnd = mulberry32(seed);
    for (let i = 0; i < 9; i++) {
      const x = rnd() * w, y = rnd() * h, r = (0.25 + rnd() * 0.4) * Math.max(w, h);
      const grad = g.createRadialGradient(x, y, 0, x, y, r);
      grad.addColorStop(0, rnd() > 0.5 ? `rgba(60,48,36,${blotch})` : `rgba(255,255,255,${blotch * 0.9})`);
      grad.addColorStop(1, 'rgba(0,0,0,0)');
      g.fillStyle = grad;
      g.fillRect(0, 0, w, h);
    }
    g.lineWidth = 1;
    for (let i = 0; i < fiberCount; i++) {
      const x = rnd() * w, y = rnd() * h;
      const len = 3 + rnd() * 14, a = rnd() * Math.PI * 2;
      g.strokeStyle = rnd() > 0.5 ? `rgba(96,80,60,${0.03 + rnd() * 0.05})` : `rgba(255,255,255,${0.04 + rnd() * 0.05})`;
      g.beginPath();
      g.moveTo(x, y);
      g.quadraticCurveTo(
        x + Math.cos(a) * len * 0.5, y + Math.sin(a) * len * 0.5 + (rnd() - 0.5) * 3,
        x + Math.cos(a) * len, y + Math.sin(a) * len
      );
      g.stroke();
    }
    return c;
  }

  function vignette(ctx, w, h, { strength = 0.3, inner = 0.62, tone = '26,20,14' } = {}) {
    const r = Math.hypot(w, h) * 0.5;
    const g = ctx.createRadialGradient(w / 2, h / 2, r * inner, w / 2, h / 2, r);
    g.addColorStop(0, `rgba(${tone},0)`);
    g.addColorStop(1, `rgba(${tone},${strength})`);
    ctx.save();
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, w, h);
    ctx.restore();
  }

  function lightPool(ctx, x, y, r, { color = '255,214,150', strength = 0.5 } = {}) {
    const g = ctx.createRadialGradient(x, y, 0, x, y, r);
    g.addColorStop(0, `rgba(${color},${strength})`);
    g.addColorStop(0.55, `rgba(${color},${strength * 0.35})`);
    g.addColorStop(1, `rgba(${color},0)`);
    ctx.save();
    ctx.globalCompositeOperation = 'screen';
    ctx.fillStyle = g;
    ctx.fillRect(x - r, y - r, r * 2, r * 2);
    ctx.restore();
  }

  function iris(ctx, w, h, cx, cy, r, { color = '#141210' } = {}) {
    if (r >= Math.hypot(w, h)) return;
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, w, h);
    ctx.arc(cx, cy, Math.max(0, r), 0, Math.PI * 2, true);
    ctx.fillStyle = color;
    ctx.fill('evenodd');
    ctx.restore();
  }

  function wobble(pts, seed, amp = 2.4, freq = 0.045) {
    return pts.map(([x, y], i) => {
      const n1 = hash2(seed, i, 0) - 0.5;
      const n2 = hash2(seed, i, 1) - 0.5;
      const n3 = hash2(seed, i + 61, 2) - 0.5;
      const n4 = hash2(seed, i + 61, 3) - 0.5;
      const s = Math.sin(i * freq * Math.PI * 2);
      const c = Math.cos(i * freq * Math.PI * 2);
      return [x + (n1 * 2 + s * n3 * 3) * amp, y + (n2 * 2 + c * n4 * 3) * amp];
    });
  }

  function inkStroke(ctx, pts, { progress = 1, width = 3, color = '#1A1815', seed = 1, amp = 2.4, taper = true } = {}) {
    const w = wobble(pts, seed, amp);
    const total = w.length - 1;
    if (total < 1) return;
    const upto = clamp(progress, 0, 1) * total;
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    for (let i = 0; i < Math.ceil(upto); i++) {
      const local = clamp(upto - i, 0, 1);
      if (local <= 0) break;
      const press = taper ? (0.55 + 0.9 * Math.sin((i / total) * Math.PI)) : 1;
      ctx.lineWidth = width * press * (0.85 + hash2(seed, i, 9) * 0.4);
      ctx.beginPath();
      ctx.moveTo(w[i][0], w[i][1]);
      const nx = w[Math.min(i + 1, total)];
      ctx.lineTo(lerp(w[i][0], nx[0], local), lerp(w[i][1], nx[1], local));
      ctx.stroke();
    }
    ctx.restore();
  }

  function arcPts(cx, cy, r, a0, a1, n = 48) {
    const pts = [];
    for (let i = 0; i <= n; i++) {
      const a = a0 + (a1 - a0) * (i / n);
      pts.push([cx + Math.cos(a) * r, cy + Math.sin(a) * r]);
    }
    return pts;
  }

  function sampleShape(draw, { w = 540, h = 540, step = 6, scale = 1, ox = 0, oy = 0 } = {}) {
    const c = document.createElement('canvas');
    c.width = w; c.height = h;
    const g = c.getContext('2d', { willReadFrequently: true });
    draw(g, w, h);
    const img = g.getImageData(0, 0, w, h).data;
    const pts = [];
    for (let y = 0; y < h; y += step) {
      for (let x = 0; x < w; x += step) {
        if (img[(y * w + x) * 4 + 3] > 120) pts.push({ x: ox + x * scale, y: oy + y * scale });
      }
    }
    return pts;
  }

  /* Pure-function DotField: ZERO mutable seek history!
   * Jumping directly to any frame t produces byte-identical pixel output regardless of seek order.
   */
  class DotField {
    constructor({ count = 2200, seed = 5, w = 1080, h = 1080 }) {
      const rnd = mulberry32(seed);
      this.w = w; this.h = h;
      this.dots = [];
      for (let i = 0; i < count; i++) {
        this.dots.push({
          hx: rnd() * w, hy: rnd() * h,
          ph: rnd() * Math.PI * 2,
          sp: 0.35 + rnd() * 0.9,
          amp: 6 + rnd() * 22,
          r: 1.1 + rnd() * 2.4,
          tone: rnd(),
          keep: hash2(97, i, 4),
          jitter: (hash2(17, i, 0) - 0.5) * 2,
          jx: (hash2(31, i, 1) - 0.5) * 5,
          jy: (hash2(31, i, 2) - 0.5) * 5,
          swirlAng: (hash2(23, i, 3) - 0.5) * 2.4,
        });
      }
    }

    _dust(i, t, swirl) {
      const d = this.dots[i];
      const dx = d.hx + Math.sin(t * d.sp + d.ph) * d.amp + Math.sin(t * 0.23 + d.ph * 2.1) * d.amp * 0.6;
      const dy = d.hy + Math.cos(t * d.sp * 0.83 + d.ph * 1.7) * d.amp;
      if (!swirl) return [dx, dy];
      const ang = swirl * d.swirlAng;
      const cxs = dx - this.w / 2, cys = dy - this.h / 2;
      const ca = Math.cos(ang), sa = Math.sin(ang);
      return [this.w / 2 + cxs * ca - cys * sa, this.h / 2 + cxs * sa + cys * ca];
    }

    _targetPos(i, t, targets, fill, swirl) {
      const d = this.dots[i];
      if (!targets || !targets.length || d.keep >= fill) return this._dust(i, t, swirl);
      const tgt = targets[i % targets.length];
      return [
        tgt.x + d.jx + Math.sin(t * 1.3 + d.ph) * 1.8,
        tgt.y + d.jy + Math.cos(t * 1.1 + d.ph * 1.3) * 1.8,
      ];
    }

    // Pure-function morph between two deterministic targets (or null = ambient dust)
    renderMorph(ctx, t, {
      fromTargets = null,
      toTargets = null,
      fromFill = 1,
      toFill = 1,
      progress = 1,
      swirl = 0,
      color = '#1A1815',
      alpha = 1,
      sizeMul = 1,
      scale = 1,
      cx = this.w / 2,
      cy = this.h / 2,
    } = {}) {
      if (alpha <= 0.005) return;
      ctx.save();
      ctx.fillStyle = color;
      const bowSin = Math.sin(clamp(progress, 0, 1) * Math.PI);
      for (let i = 0; i < this.dots.length; i++) {
        const d = this.dots[i];
        const a = this._targetPos(i, t, fromTargets, fromFill, swirl);
        const b = this._targetPos(i, t, toTargets, toFill, 0);
        const px = b[0] - a[0], py = b[1] - a[1];
        const len = Math.hypot(px, py) || 1;
        const bow = bowSin * (18 + d.tone * 44) * d.jitter;
        let x = lerp(a[0], b[0], progress) + (-py / len) * bow;
        let y = lerp(a[1], b[1], progress) + (px / len) * bow;
        if (scale !== 1) {
          x = cx + (x - cx) * scale;
          y = cy + (y - cy) * scale;
        }
        const breathe = 0.78 + 0.22 * Math.sin(t * d.sp * 2 + d.ph);
        ctx.globalAlpha = alpha * (0.35 + d.tone * 0.65);
        ctx.beginPath();
        ctx.arc(x, y, d.r * sizeMul * breathe, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }
  }

  function drawWord(ctx, word, cx, cy, {
    font = 'Georgia', size = 96, weight = 500, color = '#1A1815', mode = 'ink',
    t = 0, seed = 2, alpha = 1, tracking = 0, italic = false,
  } = {}) {
    const rnd = mulberry32(seed);
    const jit = [...word].map(() => ({
      dx: (rnd() - 0.5) * 2,
      dy: (rnd() - 0.5) * 2,
      rot: (rnd() - 0.5) * 2,
      ph: rnd() * Math.PI * 2,
    }));
    ctx.save();
    ctx.font = `${italic ? 'italic ' : ''}${weight} ${size}px ${font}`;
    ctx.textBaseline = 'middle';
    ctx.fillStyle = color;
    ctx.globalAlpha = alpha;
    const widths = [...word].map((ch) => ctx.measureText(ch).width);
    const total = widths.reduce((a, b) => a + b, 0) + tracking * (word.length - 1);
    let x = cx - total / 2;
    for (let i = 0; i < word.length; i++) {
      const j = jit[i];
      let dx = j.dx, dy = j.dy, rot = j.rot * 0.012, sc = 1, a = alpha;
      if (mode === 'ink') {
        dy += Math.sin(t * 1.1 + j.ph) * 1.6;
        rot += Math.sin(t * 0.8 + j.ph * 1.3) * 0.014;
      } else if (mode === 'tremble') {
        dx += Math.sin(t * 31 + j.ph) * 1.5;
        dy += Math.cos(t * 37 + j.ph) * 1.5;
      } else if (mode === 'breathe') {
        sc = 1 + Math.sin(t * 1.4 + j.ph * 0.2) * 0.012;
        dy += Math.sin(t * 1.4 + j.ph) * 2.2;
      } else if (mode === 'weight') {
        const dropT = clamp((t - i * 0.032) * 5.2, 0, 1);
        dy -= (1 - easeOut(dropT)) * size * 0.35;
        a = alpha * dropT;
      } else if (mode === 'shatter') {
        const p = clamp(t, 0, 1);
        const ang = j.ph;
        dx += Math.cos(ang) * p * (70 + j.dx * 45);
        dy += Math.sin(ang) * p * (70 + j.dy * 45) + p * p * 110;
        rot += p * j.rot * 6.5;
        sc = 1 - p * 0.16;
        a = alpha * (1 - p);
      }
      ctx.save();
      ctx.globalAlpha = a;
      ctx.translate(x + widths[i] / 2 + dx, cy + dy);
      ctx.rotate(rot);
      ctx.scale(sc, sc);
      ctx.fillText(word[i], -widths[i] / 2, 0);
      ctx.restore();
      x += widths[i] + tracking;
    }
    ctx.restore();
    return total;
  }

  return {
    mulberry32, hash2, clamp, lerp, easeInOut, easeOut, easeOutBack,
    makeGrain, makePaper, vignette, lightPool, iris,
    wobble, inkStroke, arcPts, sampleShape, DotField, drawWord,
  };
})();
