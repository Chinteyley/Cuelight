# HyperFrames Engine (2D HTML/GSAP/Video + 3D Three.js PBR)

Primary engine for **Brand / Launch / Viral** and **Product Proof / Demo** films. Uses the **HyperFrames** CLI (`bunx --bun hyperframes`, v0.10+) to render deterministic 60 fps MP4s from modular HTML/CSS/GSAP/Three.js compositions — with hardware GPU capture, native BT.709 color tagging, `+faststart`, real `<video>`/`<audio>` tracks, built-in `check` + `snapshot` review, and live browser preview.

## 1. Scaffold and zero-CDN local vendor setup

Scaffold offline without modifying global AI skills:

```bash
bunx --bun hyperframes init <dir> --example blank --skip-skills --non-interactive --resolution <square|landscape|portrait>
```

For **4:5 (`1080×1350`)** or custom sizes, init with `square` and update `width`/`height` in `index.html`, `<meta name="viewport">`, CSS, and `data-width`/`data-height` on every composition.

**Always vendor GSAP (and Three.js for 3D films) locally into `assets/vendor/*.min.js`** so renders never depend on a CDN and HyperFrames' StaticGuard skips third-party library internals (`isAuthoredScript` automatically ignores `.min.js` and `vendor/` paths):

```bash
cd <dir> && mkdir -p assets/vendor compositions
bun add gsap three
cp node_modules/gsap/dist/gsap.min.js assets/vendor/gsap.min.js
```

For **3D PBR films**, bundle Three.js + `RoomEnvironment` (procedural studio HDRI reflections) + `RoundedBoxGeometry` (beveled hardware/product edges) in ~15 ms via `bun build`:

```js
// Temporary _three-entry.mjs (delete after bundling)
import * as THREE from 'three';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
window.THREE = THREE;
window.RoomEnvironment = RoomEnvironment;
window.RoundedBoxGeometry = RoundedBoxGeometry;
```

```bash
bun build _three-entry.mjs --target=browser --minify --outfile=assets/vendor/three-bundle.min.js
rm -f _three-entry.mjs
```

## 2. Modular composition contract (passes `hyperframes check` cleanly)

Keep `index.html` as a clean root timeline mounting sub-compositions from `compositions/` plus `<video>` and `<audio>` clips:

1. **Root & hosts:** root `<div id="root" data-composition-id="main" data-start="0" data-duration="<sec>" data-width="W" data-height="H" data-fps="60">`. Every mounted sub-composition host carries `id`, `class="clip"`, `data-composition-id="<id>"`, `data-composition-src="compositions/<file>.html"`, `data-start`, `data-duration`, `data-track-index`, and `data-track-kind="graphics"`.
2. **Sub-composition files (`compositions/*.html`):** wrap `<style>`, `<div id="root" ...>`, and `<script>` inside `<template>`. Style layout padding on a dedicated inner wrapper (e.g. `.act-wrap { position: absolute; inset: 0; padding: 84px 96px; ... }`) rather than `#root` padding so margins stay exact inside the 80% title-safe box.
3. **IIFE scoping:** always wrap every inline `<script>` in `(() => { ... })();` — top-level `const tl` throws `Identifier 'tl' has already been declared` during HyperFrames hydration.
4. **GSAP timeline rules:** create `{ paused: true }`, add all tweens at absolute seconds (`tl.fromTo(...)`), never tween `display`/`visibility`/`autoAlpha` on a `.clip` directly (animate a child element), register `window.__timelines["<id>"] = tl` **after** adding tweens, and call `tl.seek(0)`.
5. **Real product recordings (`<video>`):** place screen recordings on their own timed `<video class="clip" src="assets/demo.mp4" data-start="..." data-duration="..." muted>` (or `data-has-audio="true"` if keeping clip sound). Never call `.play()`/`.pause()` or seek video from JS; pass `--video-frame-format png` at render time for sharp UI text.

## 3. Deterministic 3D PBR WebGL2 contract (`compositions/stage3d.html` + `assets/scene3d.js`)

Use real 3D PBR whenever hardware, packaging, objects, or spatial architecture carry the story:

- **Renderer setup:** `new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' })`, `setPixelRatio(1)`, `outputColorSpace = THREE.SRGBColorSpace`, `toneMapping = THREE.ACESFilmicToneMapping`, `shadowMap.enabled = true`, `shadowMap.type = THREE.PCFShadowMap` *(Three.js 0.187+ removed `PCFSoftShadowMap`)*.
- **Studio lighting & materials:** build procedural studio softbox reflections with `new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture`, light it with one shadow-casting key `DirectionalLight` from the scene's own light source and a subtle `HemisphereLight`, and ground the hero on a matte studio sweep (`receiveShadow = true`) so it casts a real contact shadow. Keep the lights still unless something in the scene moves them. Light, roughness and shine limits are in `baku-3d.md` §3 and apply here too.
- **Zero wall-clock or unseeded randomness:** never use `requestAnimationFrame`, `Date.now()`, or `Math.random()`. Use a seeded `mulberry32` PRNG for procedural brushed-metal / PCB / grain canvas textures, and compute every camera pose, animation curve, and dynamic `CanvasTexture` (e.g. OLED waveforms) purely from `t`.
- **Warm GPU shaders inside `buildReady`:** register `window.__hf.buildReady.scene3d = initScene()` where `initScene()` builds the scene, runs `await renderer.compileAsync(scene, camera)`, renders frame 0, and calls a 1×1 `gl.readPixels` so shader compilation finishes before the first seek.
- **Seek listener:** drive draws solely from `window.addEventListener('hf-seek', (e) => render3D(e.detail.time))`.

## 4. Audio mastering & exact sync

Synthesize a bespoke stereo soundtrack (`synth.mjs`, or the tactile soul engine `bun $S/assets/soul/soul-audio.mjs raw.wav --bpm <bpm> --duration <sec> --seed <n>` from `references/soul.md`) or select a licensed track, then lock loudness and exact frame duration **before** mounting `<audio id="bgm" class="clip" src="assets/soundtrack.wav" data-start="0" data-duration="<sec>" data-volume="1" data-track-index="2"></audio>`:

```bash
python3 $S/scripts/master_audio.py raw.wav assets/soundtrack.wav <exact_duration_sec>
```

This measures the mix, applies one linear gain to the target (default `-13.5 LUFS`), adds a latency-compensated true-peak limiter only when the peaks need it, re-measures, and locks the exact duration with `apad` + `atrim`, keeping the rendered AAC stereo MP4 inside `-16.0 to -13.0 LUFS`, `≤ -1.0 dBTP`, and `sync start=0ms end=0ms`.

## 5. Fast check → snapshot → GPU render → QA loop

1. **Contract & layout gate:**
   ```bash
   bunx --bun hyperframes check
   ```
   Fix every error before snapshotting.
2. **Fast visual framing check (~5 s):**
   ```bash
   bunx --bun hyperframes snapshot --at 0,1.5,5.5,10.5,15.5 --no-end -o snapshots
   ```
   Inspect every PNG with `Read` and fix camera framing, safe-area padding, or overlapping elements before spending time on a full render.
3. **`A → B → A` determinism check:**
   ```bash
   bunx --bun hyperframes snapshot --at 6,0,6 --no-end -o det-check && shasum -a 256 det-check/*.png && rm -rf det-check
   ```
   Confirm both `6s` frames share the exact same SHA-256 hash.
4. **Hardware-GPU 60 fps render (~20–45 s on Apple Silicon):**
   ```bash
   bunx --bun hyperframes render --fps 60 --quality high --browser-gpu -o out.mp4
   ```
   *(Pass `--video-frame-format png` whenever compositing real screen-recorded `<video>` UI clips.)*
5. **Final decoded QA (`0 FAIL, 0 WARN`):**
   ```bash
   python3 $S/scripts/video_qa.py out.mp4 --fps 60 --width <W> --height <H> --frames <N> --strip qa-strip.png
   ```
   Inspect `qa-strip-hook.png` and `qa-strip.png` with `Read`, plus run the cold-viewer sanity check (`SKILL.md`, Step 5).

## 6. Optional cinema raytracing escalation

When a hero product launch truly demands raytraced glass refraction, caustics, or bounced global illumination:
- **In-browser GPU path tracing:** swap the Three.js raster pass to `three-gpu-pathtracer` + `three-mesh-bvh` (preview in raster, export in path mode per HyperFrames `path-tracing` guidelines).
- **Blender (`bpy` + EEVEE Next / Cycles Metal):** render the photoreal 3D beauty pass to a high-bitrate MP4/ProRes clip, drop it onto Track 0 of HyperFrames as a `<video>` clip, and keep GSAP typography, UI overlays, and mastered audio in HyperFrames.
