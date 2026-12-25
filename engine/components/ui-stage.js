/* Launch Studio — Screen-Studio-Grade UI Stage, Closed-Form Spring Camera & Synthetic Cursor
 * Every function is 100% deterministic & seek-safe (pure function of t).
 */
window.UIStage = (() => {
  'use strict';
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const lerp = (a, b, u) => a + (b - a) * u;

  // Analytical damped harmonic spring step response in [0..1] (pure function of dt >= 0)
  function springStep(dt, { omega = 13.5, zeta = 0.82 } = {}) {
    if (dt <= 0) return 0;
    if (dt > 2.0) return 1;
    if (zeta >= 1) {
      const e = Math.exp(-omega * dt);
      return 1 - e * (1 + omega * dt);
    }
    const wd = omega * Math.sqrt(1 - zeta * zeta);
    const e = Math.exp(-zeta * omega * dt);
    return 1 - e * (Math.cos(wd * dt) + (zeta / Math.sqrt(1 - zeta * zeta)) * Math.sin(wd * dt));
  }

  // Evaluate camera { cx, cy, zoom } across ordered stops:
  // [{ t, cx, cy, zoom, cut?: boolean, omega?: number, zeta?: number }]
  // Coordinates (cx, cy) are normalized [0..1] inside the UI image.
  function evalCamera(t, stops) {
    if (!stops || stops.length === 0) return { cx: 0.5, cy: 0.5, zoom: 1 };
    let cur = { cx: stops[0].cx, cy: stops[0].cy, zoom: stops[0].zoom };
    for (let i = 1; i < stops.length; i++) {
      const s = stops[i];
      if (t < s.t) break;
      if (s.cut) {
        cur = { cx: s.cx, cy: s.cy, zoom: s.zoom };
      } else {
        const u = springStep(t - s.t, { omega: s.omega ?? 12.5, zeta: s.zeta ?? 0.86 });
        cur = {
          cx: lerp(cur.cx, s.cx, u),
          cy: lerp(cur.cy, s.cy, u),
          zoom: lerp(cur.zoom, s.zoom, u),
        };
      }
    }
    return cur;
  }

  function roundRectPath(ctx, x, y, w, h, r) {
    const rr = Math.min(r, w * 0.5, h * 0.5);
    ctx.beginPath();
    ctx.moveTo(x + rr, y);
    ctx.arcTo(x + w, y, x + w, y + h, rr);
    ctx.arcTo(x + w, y + h, x, y + h, rr);
    ctx.arcTo(x, y + h, x, y, rr);
    ctx.arcTo(x, y, x + w, y, rr);
    ctx.closePath();
  }

  // Draw a real product screenshot or video frame inside a crisp macOS stage window
  // with camera zoom/pan + optional spotlight highlight box in normalized image coords [0..1].
  function drawStageWindow(ctx, media, frameRect, opts = {}) {
    const {
      cam = { cx: 0.5, cy: 0.5, zoom: 1 },
      radius = 22,
      chromeHeight = 38,
      title = '',
      theme = 'dark',
      shadow = true,
      borderColor = 'rgba(255,255,255,0.14)',
      glowColor = null,
      glowAlpha = 0,
      spotlight = null, // { x, y, w, h, dim: 0.45, border: '#F43F5E', alpha: 1 } in normalized image coords
      alpha = 1,
      tiltY = 0,
      scale = 1,
    } = opts;

    const { x, y, w, h } = frameRect;
    const cx = x + w / 2;
    const cy = y + h / 2;

    ctx.save();
    ctx.globalAlpha = clamp(alpha, 0, 1);
    ctx.translate(cx, cy + tiltY);
    ctx.scale(scale, scale);
    ctx.translate(-cx, -cy);

    // Optional ambient accent aura behind the window
    if (glowColor && glowAlpha > 0.005) {
      const g = ctx.createRadialGradient(cx, cy, Math.min(w, h) * 0.15, cx, cy, Math.max(w, h) * 0.72);
      g.addColorStop(0, `rgba(${glowColor},${glowAlpha})`);
      g.addColorStop(1, `rgba(${glowColor},0)`);
      ctx.fillStyle = g;
      ctx.fillRect(x - w * 0.35, y - h * 0.35, w * 1.7, h * 1.7);
    }

    // Grounded contact + studio shadow
    if (shadow) {
      ctx.save();
      ctx.shadowColor = 'rgba(0,0,0,0.62)';
      ctx.shadowBlur = 54;
      ctx.shadowOffsetY = 24;
      roundRectPath(ctx, x, y, w, h, radius);
      ctx.fillStyle = theme === 'dark' ? '#0B0D12' : '#FFFFFF';
      ctx.fill();
      ctx.restore();
    }

    // Clip to window frame
    ctx.save();
    roundRectPath(ctx, x, y, w, h, radius);
    ctx.clip();

    // Window chrome header
    if (chromeHeight > 0) {
      ctx.fillStyle = theme === 'dark' ? '#12151D' : '#F3F4F6';
      ctx.fillRect(x, y, w, chromeHeight);
      const dots = ['#FF5F56', '#FFBD2E', '#27C93F'];
      for (let i = 0; i < 3; i++) {
        ctx.fillStyle = dots[i];
        ctx.beginPath();
        ctx.arc(x + 20 + i * 18, y + chromeHeight * 0.5, 5.5, 0, Math.PI * 2);
        ctx.fill();
      }
      if (title) {
        ctx.fillStyle = theme === 'dark' ? 'rgba(226,232,240,0.62)' : 'rgba(30,41,59,0.65)';
        ctx.font = '500 14px "JetBrainsMonoNL Nerd Font Mono", ui-monospace, monospace';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(title, x + w * 0.5, y + chromeHeight * 0.5 + 0.5);
      }
      ctx.fillStyle = theme === 'dark' ? 'rgba(255,255,255,0.08)' : 'rgba(15,23,42,0.08)';
      ctx.fillRect(x, y + chromeHeight - 1, w, 1);
    }

    // Content viewport
    const vx = x;
    const vy = y + chromeHeight;
    const vw = w;
    const vh = h - chromeHeight;
    ctx.save();
    ctx.beginPath();
    ctx.rect(vx, vy, vw, vh);
    ctx.clip();

    const mw = media.naturalWidth || media.videoWidth || media.width;
    const mh = media.naturalHeight || media.videoHeight || media.height;
    // Cover-fit base scale, then apply camera zoom centered on normalized (cam.cx, cam.cy)
    const baseScale = Math.max(vw / mw, vh / mh);
    const drawW = mw * baseScale * cam.zoom;
    const drawH = mh * baseScale * cam.zoom;
    let dx = vx + vw * 0.5 - cam.cx * drawW;
    let dy = vy + vh * 0.5 - cam.cy * drawH;
    // Clamp edges so window never reveals empty bars
    dx = Math.min(vx, Math.max(vx + vw - drawW, dx));
    dy = Math.min(vy, Math.max(vy + vh - drawH, dy));

    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(media, dx, dy, drawW, drawH);

    // Optional spotlight focus callout in image coordinates
    if (spotlight && (spotlight.alpha ?? 1) > 0.01) {
      const sa = clamp(spotlight.alpha ?? 1, 0, 1);
      const sx = dx + spotlight.x * drawW;
      const sy = dy + spotlight.y * drawH;
      const sw = spotlight.w * drawW;
      const sh = spotlight.h * drawH;
      if ((spotlight.dim ?? 0) > 0) {
        ctx.save();
        ctx.beginPath();
        ctx.rect(vx, vy, vw, vh);
        ctx.roundRect(sx, sy, sw, sh, spotlight.radius ?? 14);
        ctx.fillStyle = `rgba(4,6,10,${(spotlight.dim ?? 0.48) * sa})`;
        ctx.fill('evenodd');
        ctx.restore();
      }
      if (spotlight.border) {
        ctx.save();
        ctx.globalAlpha = sa;
        roundRectPath(ctx, sx, sy, sw, sh, spotlight.radius ?? 14);
        ctx.strokeStyle = spotlight.border;
        ctx.lineWidth = spotlight.lineWidth ?? 3;
        ctx.stroke();
        ctx.restore();
      }
    }

    ctx.restore(); // viewport clip
    ctx.restore(); // window clip

    // Specular rim border
    roundRectPath(ctx, x + 0.5, y + 0.5, w - 1, h - 1, radius);
    ctx.strokeStyle = borderColor;
    ctx.lineWidth = 1.5;
    ctx.stroke();

    ctx.restore();
    // Return transform helper so cursor can map normalized image coords -> exact canvas coords!
    return {
      toCanvas(nx, ny) {
        const mw2 = media.naturalWidth || media.videoWidth || media.width;
        const mh2 = media.naturalHeight || media.videoHeight || media.height;
        const bs = Math.max(w / mw2, (h - chromeHeight) / mh2);
        const dw = mw2 * bs * cam.zoom;
        const dh = mh2 * bs * cam.zoom;
        let ddx = x + w * 0.5 - cam.cx * dw;
        let ddy = y + chromeHeight + (h - chromeHeight) * 0.5 - cam.cy * dh;
        ddx = Math.min(x, Math.max(x + w - dw, ddx));
        ddy = Math.min(y + chromeHeight, Math.max(y + h - dh, ddy));
        return [ddx + nx * dw, ddy + ny * dh];
      },
    };
  }

  // Smooth cursor position along timed waypoints [{ t, x, y }]
  function evalCursor(t, waypoints) {
    if (!waypoints || waypoints.length === 0) return { x: 0, y: 0, visible: false };
    if (t <= waypoints[0].t) return { x: waypoints[0].x, y: waypoints[0].y, visible: true };
    const last = waypoints[waypoints.length - 1];
    if (t >= last.t) return { x: last.x, y: last.y, visible: true };
    for (let i = 0; i < waypoints.length - 1; i++) {
      const a = waypoints[i], b = waypoints[i + 1];
      if (t >= a.t && t <= b.t) {
        const raw = clamp((t - a.t) / Math.max(1e-6, b.t - a.t), 0, 1);
        const u = raw < 0.5 ? 4 * raw * raw * raw : 1 - Math.pow(-2 * raw + 2, 3) / 2;
        // Gentle organic arc so cursor glides like a real hand instead of robotic straight line
        const arc = Math.sin(Math.PI * u) * (b.arc ?? -14);
        return { x: lerp(a.x, b.x, u), y: lerp(a.y, b.y, u) + arc, visible: true };
      }
    }
    return { x: last.x, y: last.y, visible: true };
  }

  // Draw crisp macOS pointer + click ripple driven by clickDt (>= 0 when click just fired)
  function drawCursor(ctx, x, y, { scale = 1, clickDt = -1, rippleColor = '#38BDF8', alpha = 1 } = {}) {
    if (alpha <= 0.01) return;
    ctx.save();
    ctx.globalAlpha = clamp(alpha, 0, 1);

    // Expanding click ripple
    if (clickDt >= 0 && clickDt < 0.42) {
      const p = clickDt / 0.42;
      const r = 8 + p * 44;
      ctx.save();
      ctx.strokeStyle = rippleColor;
      ctx.globalAlpha = (1 - p) * 0.85 * alpha;
      ctx.lineWidth = 3 * (1 - p * 0.5);
      ctx.beginPath();
      ctx.arc(x, y, r, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }

    const press = clickDt >= 0 && clickDt < 0.14 ? 1 - 0.16 * Math.sin((clickDt / 0.14) * Math.PI) : 1;
    ctx.translate(x, y);
    ctx.scale(scale * press, scale * press);
    ctx.shadowColor = 'rgba(0,0,0,0.45)';
    ctx.shadowBlur = 10;
    ctx.shadowOffsetY = 4;

    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.lineTo(0, 28);
    ctx.lineTo(7.2, 21.5);
    ctx.lineTo(12.2, 31.5);
    ctx.lineTo(16.4, 29.5);
    ctx.lineTo(11.3, 19.8);
    ctx.lineTo(20.5, 19.5);
    ctx.closePath();
    ctx.fillStyle = '#0F172A';
    ctx.fill();
    ctx.shadowColor = 'transparent';
    ctx.shadowBlur = 0;
    ctx.shadowOffsetX = 0;
    ctx.shadowOffsetY = 0;
    ctx.lineWidth = 2.4;
    ctx.strokeStyle = '#FFFFFF';
    ctx.lineJoin = 'round';
    ctx.stroke();
    ctx.restore();
  }

  function drawKeyChip(ctx, label, x, y, { alpha = 1, accent = '#38BDF8', scale = 1 } = {}) {
    if (alpha <= 0.01) return;
    ctx.save();
    ctx.globalAlpha = clamp(alpha, 0, 1);
    ctx.translate(x, y);
    ctx.scale(scale, scale);
    ctx.font = '600 22px "JetBrainsMonoNL Nerd Font Mono", ui-monospace, monospace';
    const tw = ctx.measureText(label).width;
    const pw = tw + 34, ph = 46;
    roundRectPath(ctx, -pw / 2, -ph / 2, pw, ph, 12);
    ctx.fillStyle = 'rgba(15, 20, 30, 0.92)';
    ctx.fill();
    ctx.strokeStyle = accent;
    ctx.lineWidth = 1.8;
    ctx.stroke();
    ctx.fillStyle = '#F8FAFC';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(label, 0, 1);
    ctx.restore();
  }

  return { springStep, evalCamera, roundRectPath, drawStageWindow, evalCursor, drawCursor, drawKeyChip };
})();
