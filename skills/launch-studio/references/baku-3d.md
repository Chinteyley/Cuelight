# Baku 3D Engine (Headless Blender 5.3 + Psychoscript)

Use **Baku** (`ba` CLI + `launch baku`) whenever a launch video needs true raytraced or EEVEE Metal 3D hardware, sculpted glass/titanium surfaces, depth-of-field, floor reflections, or studio-lit product shots that go beyond browser WebGL/Three.js.

## 0. Built-in Reusable Stage Kit (`stage-kit.js`)

`launch baku` automatically adds `$LAUNCH_HOME/engine/baku` to `--module_paths`, so any Psychoscript can import reusable studio primitives directly:

```js
import {
  loadCues, initStudioScene, keyProp, keyVec, addBevel,
  makeMaterial, makeReactiveGlowMat, makeWoodMaterial,
  addAreaLight, addWindowBlindsGobo, buildSunlitDeskStage,
  buildLaptopWithScreen, buildCameraRig, runBakuMode,
} from 'stage-kit.js';
```

- **Physical-to-UI Match Cut:** `buildSunlitDeskStage()` + `addWindowBlindsGobo()` + `buildLaptopWithScreen({ screenImagePath })` builds a warm sunlit desk with Venetian blind shadows and an aluminum laptop whose active screen plane exposes `laptop.dollyEndLocation(lens)` — dolly the camera to that exact coordinate on the last frame of Act 1 so the cut to HyperFrames' live 2D UI is seamless.
- **Standard Pilot/Sequence Loop:** `await runBakuMode(mode, { dir, blendPath, pilotFrame, sheetFrames, frameStart, frameEnd, fps, outMp4 })` enforces pilot inspection (`pilot.png` + `pilot-sheet.png`) before full sequence encoding.

## 1. Frame-Lock Contract (`cues.resolved.json` -> Blender)

Never hardcode frame numbers inside Psychoscript. Run scripts through `launch baku`:

```bash
launch baku $LAUNCH_HOME/films/<slug> baku/hero.js --params '{"mode":"pilot"}'
launch baku $LAUNCH_HOME/films/<slug> baku/hero.js --params '{"mode":"sequence"}'
```

`launch baku` recompiles `cues.json`, passes `--root <filmDir>` and `params.cues_path` (`<filmDir>/cues.resolved.json`) into Psychoscript, and automatically runs `session.shutdown` when done (pass `--keep-session` only while iterating in a live session).

Inside Psychoscript, convert 0-based cue frames into 1-based Blender frames:

```js
const cues = JSON.parse(fs.read(params.cues_path));
const cueFrame = (id) => cues.events.find((e) => e.id === id).frame + 1;
```

## 2. Fast Render Rules on Apple Silicon (Metal)

- **EEVEE Raytraced Metal (`BLENDER_EEVEE` + `sc.eevee.use_raytracing = true`):**
  - Renders `1080×1080` @ 24–32 samples with AgX + Compositor Bloom + DOF in ~0.35–0.70 s/frame once Metal shaders are cached.
  - **First-ever install note:** the very first EEVEE render after installing Baku compiles Metal shader caches once; subsequent sessions render at full speed.
- **Zero-recompile animated shaders:** never keyframe a `Principled BSDF` emission socket or Value node directly in EEVEE (it forces 30–60 s shader recompiles). Create a float scene property (`sc['core_glow'] = 0.5`), keyframe `sc.keyframe_insert('["core_glow"]', { frame })`, and read it via `ShaderNodeAttribute` with `attribute_type = 'VIEW_LAYER'`.
- **Cycles Metal (`CYCLES`, `device: 'GPU'`):** best for ultra-crisp glass/caustic hero stills (`render.frame`, ~2–8 s per `1080×1080` frame).
- **Pilot before sequence:** always render 1 hero still (`render.frame`) + 4-beat contact sheet (`render.contact_sheet`) and inspect with `Read` before running `render.sequence` over 240–480 frames.
- **Restrained Blender 5.3 Bloom:** use `C.scene.compositing_node_group` with `CompositorNodeGlare` (`Type = 'Bloom'`, `Threshold >= 2.2`, `Size <= 0.4`, `Strength <= 0.5`) so dark obsidian backgrounds stay true black (`min_luma < 0.01`).

## 3. Compositing Baku Renders into HyperFrames

Two clean patterns:

1. **Full-frame 60 fps 3D sequence (`<video class="clip">`):**
   - Output `encode_mp4: "${params.dir}/assets/baku-hero.mp4"` from `ba.render.sequence` at the exact `cues.fps` and `1..cues.totalFrames`.
   - Mount `<video id="baku3d" class="clip" src="assets/baku-hero.mp4" data-start="0" data-duration="<dur>" muted style="z-index: 0"></video>` behind `#stage` (`z-index: 1`, canvas initialized with `{ alpha: true }` and `ctx.clearRect(0, 0, W, H)`).
   - Keep central 60% of the frame clear for the 3D hero; anchor Launch Studio kinetic headlines and proof pills in the clean top/bottom safe zones.
2. **Transparent 3D hero stills (`film_transparent: true`):**
   - Render `PNG` with `film_transparent: true` and draw directly onto the 2D canvas or mount as an animated `<img>` element inside a HyperFrames sub-composition.

## 4. GPU Session Hygiene

Idle Baku sessions hold GPU memory. `launch baku` shuts down its session automatically at exit; when calling `ba` directly, always finish with `ba --session <name> session.shutdown` and confirm with `ba daemon list`.
