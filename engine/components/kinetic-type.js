/* Launch Studio — Viral Kinetic Typography & Proof Badges (pure functions of t) */
window.Kinetic = (() => {
  'use strict';
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

  function hash(seed, i) {
    let h = (seed ^ Math.imul(i + 1, 0x9e3779b9)) >>> 0;
    h = Math.imul(h ^ (h >>> 16), 0x85ebca6b);
    h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35);
    return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
  }

  function springPop(dt, omega = 18, zeta = 0.72) {
    if (dt <= 0) return 0;
    if (dt > 1.2) return 1;
    const wd = omega * Math.sqrt(1 - zeta * zeta);
    const e = Math.exp(-zeta * omega * dt);
    return 1 - e * (Math.cos(wd * dt) + (zeta / Math.sqrt(1 - zeta * zeta)) * Math.sin(wd * dt));
  }

  // Punchy on-beat headline slam
  function slam(ctx, text, x, y, since, opts = {}) {
    if (since < 0) return;
    const {
      size = 76,
      weight = 800,
      family = '-apple-system, BlinkMacSystemFont, "SF Pro Display", Inter, sans-serif',
      color = '#F8FAFC',
      align = 'center',
      alpha = 1,
      fromScale = 1.22,
      yOffset = 22,
      letterSpacing = 0,
    } = opts;
    const u = springPop(since, 21, 0.76);
    const s = fromScale + (1 - fromScale) * u;
    const dy = yOffset * (1 - clamp(u, 0, 1.15));
    const a = clamp(since / 0.06, 0, 1) * alpha;
    if (a <= 0.01) return;

    ctx.save();
    ctx.globalAlpha = a;
    ctx.translate(x, y + dy);
    ctx.scale(s, s);
    ctx.font = `${weight} ${size}px ${family}`;
    ctx.fillStyle = color;
    ctx.textAlign = align;
    ctx.textBaseline = 'middle';
    if (letterSpacing && 'letterSpacing' in ctx) ctx.letterSpacing = `${letterSpacing}px`;
    ctx.fillText(text, 0, 0);
    ctx.restore();
  }

  // Strike-through + shard shatter on a cue timestamp
  function shatterText(ctx, text, x, y, shatterProgress, opts = {}) {
    const {
      size = 64,
      weight = 700,
      family = '-apple-system, BlinkMacSystemFont, "SF Pro Display", Inter, sans-serif',
      color = '#94A3B8',
      strikeColor = '#F43F5E',
      strikeProgress = 0,
      seed = 42,
      alpha = 1,
    } = opts;
    const p = clamp(shatterProgress, 0, 1);
    const fade = (1 - Math.pow(p, 1.3)) * alpha;
    if (fade <= 0.01) return;

    ctx.save();
    ctx.font = `${weight} ${size}px ${family}`;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    const totalW = ctx.measureText(text).width;
    let cx = x - totalW / 2;

    for (let i = 0; i < text.length; i++) {
      const ch = text[i];
      const cw = ctx.measureText(ch).width;
      const ang = (hash(seed, i * 3) - 0.5) * Math.PI * 1.4 - Math.PI * 0.5;
      const spd = 70 + hash(seed, i * 3 + 1) * 180;
      const rot = (hash(seed, i * 3 + 2) - 0.5) * 3.8 * p;
      const dx = Math.cos(ang) * spd * p;
      const dy = Math.sin(ang) * spd * p + 220 * p * p;

      ctx.save();
      ctx.globalAlpha = fade;
      ctx.translate(cx + cw * 0.5 + dx, y + dy);
      ctx.rotate(rot);
      ctx.fillStyle = color;
      ctx.fillText(ch, -cw * 0.5, 0);
      ctx.restore();
      cx += cw;
    }

    if (strikeProgress > 0 && p < 0.35) {
      const sp = clamp(strikeProgress, 0, 1);
      ctx.save();
      ctx.globalAlpha = (1 - p / 0.35) * alpha;
      ctx.strokeStyle = strikeColor;
      ctx.lineWidth = Math.max(5, size * 0.09);
      ctx.lineCap = 'round';
      ctx.beginPath();
      ctx.moveTo(x - totalW * 0.52, y + 2);
      ctx.lineTo(x - totalW * 0.52 + totalW * 1.04 * sp, y + 2);
      ctx.stroke();
      ctx.restore();
    }
    ctx.restore();
  }

  // High-contrast proof badge pill
  function pill(ctx, text, x, y, opts = {}) {
    const {
      bg = 'rgba(16, 185, 129, 0.16)',
      border = '#10B981',
      color = '#34D399',
      dotColor = null,
      size = 22,
      padX = 22,
      padY = 12,
      alpha = 1,
      scale = 1,
      mono = true,
    } = opts;
    if (alpha <= 0.01) return;
    ctx.save();
    ctx.globalAlpha = clamp(alpha, 0, 1);
    ctx.translate(x, y);
    ctx.scale(scale, scale);
    ctx.font = mono
      ? `600 ${size}px "JetBrainsMonoNL Nerd Font Mono", ui-monospace, monospace`
      : `700 ${size}px -apple-system, BlinkMacSystemFont, "SF Pro Display", Inter, sans-serif`;
    const tw = ctx.measureText(text).width;
    const dotSpace = dotColor ? 18 : 0;
    const w = tw + padX * 2 + dotSpace;
    const h = size + padY * 2;
    const r = h / 2;

    ctx.beginPath();
    ctx.roundRect(-w / 2, -h / 2, w, h, r);
    ctx.fillStyle = bg;
    ctx.fill();
    ctx.strokeStyle = border;
    ctx.lineWidth = 2;
    ctx.stroke();

    if (dotColor) {
      ctx.fillStyle = dotColor;
      ctx.beginPath();
      ctx.arc(-w / 2 + padX + 5, 0, 5.5, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.fillStyle = color;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, -w / 2 + padX + dotSpace, 1);
    ctx.restore();
  }

  // Milestone counter value. `since` is measured from the cue where the final figure LANDS:
  // it climbs over the `dur` seconds before that cue (ease-out, so it slows into the number),
  // then holds the final figure dead still. Draw it with tabular digits so the width never jitters.
  function counterValue(since, from, to, dur = 1.2) {
    if (since >= 0) return to;
    const p = clamp(1 + since / dur, 0, 1);
    return from + (to - from) * (1 - Math.pow(1 - p, 3));
  }

  // Voiceover captions from `launch voice` word timings (Cue.words). Pure function of t: wraps the
  // line to maxWidth, pages it maxLines at a time, lights the spoken words, dims the rest, and sits
  // on a plate so it reads over footage. Burn these in whenever a film has voice.
  function captions(ctx, t, id, opts = {}) {
    const ws = window.Cue.words(id);
    if (!ws.length) return;
    const {
      x = ctx.canvas.width / 2,
      y = ctx.canvas.height * 0.8,
      maxWidth = ctx.canvas.width * 0.84,
      size = 46,
      weight = 700,
      family = '-apple-system, BlinkMacSystemFont, "SF Pro Display", Inter, sans-serif',
      color = '#F8FAFC',
      dim = 'rgba(248,250,252,0.4)',
      highlight = null,
      plate = 'rgba(0,0,0,0.55)',
      padX = 22,
      padY = 12,
      lineHeight = 1.25,
      maxLines = 2,
      hold = 0.35,
    } = opts;
    const first = ws[0].t;
    // The caption hands off: it ends when the next voice line's first word arrives
    const nextStart = (window.CUES_DATA.eventList || [])
      .filter((e) => e.words && e.words.length && e.id !== id && e.words[0].t > first)
      .reduce((m, e) => Math.min(m, e.words[0].t), Infinity);
    const last = Math.min(ws[ws.length - 1].endT + hold, nextStart - 0.12);
    if (t < first - 0.06 || t > last + 0.12) return;
    const alpha = clamp((t - (first - 0.06)) / 0.06, 0, 1) * clamp((last + 0.12 - t) / 0.12, 0, 1);
    ctx.save();
    ctx.font = `${weight} ${size}px ${family}`;
    const space = ctx.measureText(' ').width;
    const lines = [[]];
    let lw = 0;
    ws.forEach((w, i) => {
      const ww = ctx.measureText(w.w).width;
      if (lines[lines.length - 1].length && lw + space + ww > maxWidth) { lines.push([]); lw = 0; }
      lines[lines.length - 1].push({ ...w, i, ww });
      lw += (lw ? space : 0) + ww;
    });
    let k = -1;
    for (let i = 0; i < ws.length; i++) if (t >= ws[i].t - 1e-6) k = i;
    const lineOf = Math.max(0, lines.findIndex((L) => L.some((w) => w.i === Math.max(0, k))));
    const page = lines.slice(Math.floor(lineOf / maxLines) * maxLines, Math.floor(lineOf / maxLines) * maxLines + maxLines);
    const lh = size * lineHeight;
    const widths = page.map((L) => L.reduce((a, w) => a + w.ww, 0) + space * (L.length - 1));
    const boxW = Math.max(...widths) + padX * 2, boxH = lh * page.length + padY * 2 - (lh - size);
    ctx.globalAlpha = alpha;
    if (plate) {
      ctx.fillStyle = plate;
      ctx.beginPath();
      ctx.roundRect(x - boxW / 2, y - boxH / 2, boxW, boxH, Math.min(18, size * 0.4));
      ctx.fill();
    }
    ctx.textBaseline = 'middle';
    ctx.textAlign = 'left';
    page.forEach((L, li) => {
      let cx = x - widths[li] / 2;
      const cy = y - boxH / 2 + padY + size / 2 + li * lh;
      for (const w of L) {
        ctx.fillStyle = w.i === k && highlight ? highlight : w.i <= k ? color : dim;
        ctx.fillText(w.w, cx, cy);
        cx += w.ww + space;
      }
    });
    ctx.restore();
  }

  return { springPop, slam, shatterText, pill, counterValue, captions };
})();
