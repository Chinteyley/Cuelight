# HTML5 Canvas / WebGL Engine

Standalone single-file engine for when you specifically want one self-contained interactive `.html` file with a minimal custom Chrome CDP renderer instead of a multi-file HyperFrames project (`references/hyperframes-engine.md`).

## 1. Deterministic single-file architecture

One `<film>.html` serves two modes:

1. **Interactive mode (default):** plays live in any browser with Play/Pause (`Space`), act jump buttons, a scrubber, audio resync on seek/pause, and optional interactive controls.
2. **Deterministic render mode (`?render=1`):** hides all UI chrome, fixes the canvas backing store at exact target pixels (`1080×1080`, `1080×1350`, `1080×1920`, or `1920×1080`), and exposes an **`async`** frame-indexed hook:

```js
// Name the internal function drawFrame (never renderFrame) so window.renderFrame cannot recurse!
async function drawFrame(frameIdx) {
  const t = frameIdx / FPS;
  // Pure function of frameIdx/t: precomputed trajectories or closed-form math.
  // If compositing extracted UI frames, await img.decode() here before ctx.drawImage().
}

window.assetsReady = (async () => {
  // Explicitly load every FontFace weight + await document.fonts.ready and static images
  await document.fonts.ready;
})();

window.renderFrame = async (frameIdx) => {
  await window.assetsReady;
  await drawFrame(frameIdx);
  return true;
};
window.TOTAL_FRAMES = TOTAL_FRAMES;
```

**Determinism invariants:**
- Never read `Date.now()`, `performance.now()`, or `Math.random()` inside `drawFrame`.
- Never mutate step-by-step physics state inside `drawFrame` (seeking breaks it). Precompute particle/shard arrays or compute pure closed-form trajectories from `t`.
- Create 2D contexts with `canvas.getContext('2d', { alpha: false, willReadFrequently: true })` so Chrome headless Skia stays on deterministic readback and passes the `A → B → A` byte-identical pixel hash check.

**Asset strategy for portable `.html`:** keep relative sibling paths (`./soundtrack.wav`, `./clips/...`) cleanly documented, or inline small SVG/data URIs when a standalone single-file share is requested.

## 2. Portable type, contrast & safety floors (Canvas)

Canvas films use the same floors as `references/type.md`:

| Role | Floor (393 pt phone) | 1080 wide | 1920 wide | Min contrast |
| --- | --- | --- | --- | --- |
| `hero` (hook / climax) | 50 pt | 137 px | 244 px | 3.0 : 1 |
| `claim` (key line / close) | 28 pt | 77 px | 137 px | 3.0 : 1 |
| `copy` (supporting line) | 15 pt | 41 px | 73 px | 4.5 : 1 |
| `ui` (readable labels/values) | 11 pt | 31 px | 54 px | 4.5 : 1 |

- **Hold floor:** keep readable copy on screen for at least `max(0.85 s, 0.33 s × words)`. Cut words rather than shrinking below the floor.
- **Scrims & calm ground:** never set essential copy directly over live high-contrast particles or busy footage without a dark/frosted scrim or plate.
- **Effect & safety ceiling:** at most **3 full-frame flashes per second** (photosensitivity), at most **one signature visual effect per act**, and at most **3 distinct SFX cue kinds** so the mix stays crisp.

## 3. Compositing real UI clips (Canvas Product Proof mode)

Never rely on `video.currentTime = t` + `seeked` during headless capture (VFR and B-frame H.264 drift or return stale frames). Instead:

1. Normalize screen recordings to constant frame rate (or capture deterministically via Playwright clock — see `references/capture.md`).
2. Pre-extract each clip to a lossless frame sequence at the film's exact rate (check source color tags; for untagged BT.709 screen recordings, include `scale=in_color_matrix=bt709:in_range=tv:out_range=full` so UI colors stay exact):
   ```bash
   mkdir -p clips/run && ffmpeg -i run.mp4 -vf "fps=60" clips/run/%05d.png
   ```
3. Inside `async drawFrame(frameIdx)`, map `srcIdx = Math.floor((frameIdx - clipStartFrame)) + 1`, load `clips/run/${String(srcIdx).padStart(5, '0')}.png`, **`await img.decode()`**, and draw it cleanly framed on the canvas.

## 4. Audio: bespoke procedural DSP or direct licensed track

One canonical target for **every** Canvas film:
- **Integrated loudness:** **`-16.0 to -13.0 LUFS`**
- **True peak (decoded MP4):** **`≤ -1.0 dBTP`**
- **Format:** `AAC 48 kHz stereo`, exact duration equal to `TOTAL_FRAMES / FPS` (pad or trim audio explicitly; **never rely on `-shortest`**, which silently truncates the video if audio is short).

**Option A — Procedural stereo DSP synth (`synth-audio.mjs`):**
1. Synthesize a 48 kHz 16-bit stereo raw mix locked to the film's exact BPM (`Float32Array` L/R buffers, layered SFX on exact frame timestamps, light stereo reverb, smooth `0.35 s` tail fade).
2. **Master in the right order:** measure raw integrated loudness with `ffmpeg -i raw.wav -vn -af ebur128=peak=true -f null -`, apply gain to hit **`-14.5 LUFS`**, then run a soft-clipper/limiter with a **`-3.0 dBTP` WAV ceiling** (AAC encoding adds `0.9–1.7 dB` of true-peak overshoot, so `-3.0 dBTP` keeps the decoded AAC reliably `≤ -1.0 dBTP` — or use FFmpeg two-pass `loudnorm=I=-14.5:TP=-3.0:LRA=9`). Always verify the final decoded MP4 with `video_qa.py`.

**Option B — Direct licensed or generated track:**
1. Pick a track that fits the brand's actual vibe, rings out cleanly at the end, and puts its loudest section under your climax (avoid generic corporate stock beds).
2. Trim/edit on bar lines to exact `TOTAL_FRAMES / FPS`, keep SFX to `≤ 3` cue kinds landing `0–2` frames after visual hits, and master to `-14.5 LUFS` / `-3.0 dBTP` WAV ceiling before muxing.

## 5. Headless Chrome CDP → FFmpeg render pipeline

**Mandatory Chrome CDP safeguards:**
- **Serve over local HTTP (`http://127.0.0.1:<port>`):** start a localhost-only static server (e.g., `Bun.serve` on `127.0.0.1` or `python3 -m http.server --bind 127.0.0.1`) for the film folder instead of opening via `file://`. Under `file://`, Chrome treats local `clips/run/%05d.png` images as cross-origin, tainting 2D canvases (`canvas.toDataURL` throws) and failing WebGL `texImage2D` with `SecurityError`.
- Pass a **dedicated temporary `--user-data-dir`** (Chrome 136+ ignores `--remote-debugging-port` on the default user profile).
- Set exact viewport via CDP `Emulation.setDeviceMetricsOverride({ width, height, deviceScaleFactor: 1, mobile: false })` — do not trust `--window-size` alone.
- For **WebGL** canvases, create the context with `{ preserveDrawingBuffer: true }` and launch Chrome with `--use-angle=swiftshader --enable-unsafe-swiftshader` when software rendering is needed (otherwise WebGL captures black).
- **Frame extraction to `ffmpeg`:** evaluate `window.renderFrame(f)` with **`awaitPromise: true`**, fail fast on `evalRes.exceptionDetails`, assert canvas backing-store dimensions match target `width × height`, capture each PNG via `canvas.toDataURL('image/png').slice(22)` (base64-decoded to a Buffer) or CDP `Page.captureScreenshot({ format: 'png', clip: { x: 0, y: 0, width, height, scale: 1 } })`, write to `ffmpeg.stdin` with backpressure handling (`drain`), and assert `ffmpeg` exits 0.

**Color-accurate BT.709 FFmpeg encode (required):**
Piped RGB PNGs default to untagged BT.601 in `swscale`, which shifts saturated brand hues on modern players. Convert the matrix explicitly to limited-range BT.709 (without tone-curve transfer remapping, which shifts mid-greys and brand oranges) and tag all four fields:

```bash
ffmpeg -y \
  -f image2pipe -vcodec png -framerate 60 -i pipe:0 \
  -i soundtrack.wav \
  -vf "scale=in_range=full:out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv" \
  -c:v libx264 -profile:v high -level 4.2 -crf 15 -preset medium \
  -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv \
  -c:a aac -b:a 256k -ar 48000 -ac 2 \
  -movflags +faststart \
  out.mp4
```

*(For flat vector/2D motion graphics, you may add `-tune animation`. For noise-heavy perceptual/optical illusions intended for X, also test a social-bitrate re-encode with `-b:v 6M -maxrate 6M -bufsize 12M` and inspect its decoded frames so compression does not break the effect.)*

## 6. Reference example (inspiration only — do not clone)

One proven Canvas film (*MoonPay Zero-Slop Alchemy*, 28 s, 1080×1080, 60 fps) combined a comedic retro UI opening, 200-shard rigid-body destruction, perspective-projected 3D coins, a grid-locked pause-to-vanish optical illusion, and procedural 128 BPM stereo audio. **Do not inherit its shatter, retro-bank gag, or 3D-sphere structure** unless the product's own story genuinely calls for it — invent a fresh product-specific visual mechanism for every film.

## 7. Verification

Run:

```bash
uv run $S/scripts/video_qa.py out.mp4 --fps 60 --width 1080 --height 1080 --frames 1680
```

Require `0 FAIL` (and explicitly justify any `WARN`), visually inspect both decoded strips (`*-hook.png` and `qa-strip.png`) plus full-res frames from every act, run the cold-viewer check (`SKILL.md`, Step 5), and verify the interactive `.html` in a real browser.
