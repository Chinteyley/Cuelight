# Baku 3D Engine (Headless Blender 5.3 + Psychoscript)

New films get their 3D from the studio's own path tracer (`native.md`, "3D"): no Blender, one process, and the shot sits in the scene. Use **Baku** (`ba` CLI + `cue baku`) for a browser film, or for what the path tracer can't do: smoke, fluids, or an existing `.blend`. A character that acts in Blender goes through `engine/stage` (`stage.md`). A native film can place a Baku clip with `draw.Stage.footage`.

## 0. Built-in Reusable Stage Kit (`stage-kit.js`)

`cue baku` automatically adds `$LAUNCH_HOME/engine/baku` to `--module_paths`, so any Psychoscript can import reusable studio primitives directly:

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

Never hardcode frame numbers inside Psychoscript. Run scripts through `cue baku`:

```bash
cue baku $LAUNCH_HOME/films/<slug> baku/hero.js --params '{"mode":"pilot"}'
cue baku $LAUNCH_HOME/films/<slug> baku/hero.js --params '{"mode":"sequence"}'
```

`cue baku` recompiles `cues.json`, passes `--root <filmDir>` and `params.cues_path` (`<filmDir>/cues.resolved.json`) into Psychoscript, and automatically runs `session.shutdown` when done (pass `--keep-session` only while iterating in a live session).

Inside Psychoscript, convert 0-based cue frames into 1-based Blender frames:

```js
const cues = JSON.parse(fs.read(params.cues_path));
const cueFrame = (id) => cues.events.find((e) => e.id === id).frame + 1;
```

## 2. Fast Render Rules on Apple Silicon (Metal)

- **EEVEE Raytraced Metal (`BLENDER_EEVEE` + `sc.eevee.use_raytracing = true`):**
  - Renders `1080×1080` @ 24–32 samples with AgX + DOF in ~0.35–0.70 s/frame once Metal shaders are cached.
  - **First-ever install note:** the very first EEVEE render after installing Baku compiles Metal shader caches once; subsequent sessions render at full speed.
- **Zero-recompile animated shaders:** never keyframe a `Principled BSDF` emission socket or Value node directly in EEVEE (it forces 30–60 s shader recompiles). Create a float scene property (`sc['core_glow'] = 0.5`), keyframe `sc.keyframe_insert('["core_glow"]', { frame })`, and read it via `ShaderNodeAttribute` with `attribute_type = 'VIEW_LAYER'`.
- **Cycles Metal (`CYCLES`, `device: 'GPU'`):** best for ultra-crisp glass/caustic hero stills (`render.frame`, ~2–8 s per `1080×1080` frame).
- **Pilot before sequence:** always render 1 hero still (`render.frame`) + 4-beat contact sheet (`render.contact_sheet`) and inspect with `Read` before running `render.sequence` over 240–480 frames.

## 3. Light and surface

The usual reason a render looks like plastic is too much light on too smooth a surface.

In a native film `Scene.rig` follows these rules already (`native.md`, "3D"). They are for lights you place by hand, and for Blender.

- **Light comes from the scene.** Name each light's source: a window, a lamp, a screen, the sky. A light with no source goes.
- **Large and soft first.** Start with one big area light (`addAreaLight`, `sizeX` and `sizeY` at least as wide as the subject). Add a small hard light only when the story has one, such as sun through blinds.
- **One side is dark.** Light from the side and a little behind, never from the camera, and leave the far side 2 to 4 stops down. Filling it in is what makes a shot flat. The wall behind falls off into shade too. A mascot's face is the exception: it gets a soft light of its own, so that both eyes and the outline read at 100 px and a light character stays light.
- **Lights and highlights hold still** unless something visible moves them: the object turns, a door opens, a car passes. No highlight sweeps.
- **Bloom is off.** Turn it on only when the shot has a real glowing source (a neon sign, a flame, a screen in the dark): `initStudioScene({ bloom: true })`. Keep `bloomThreshold >= 2.2`, `bloomSize <= 0.4`, `bloomStrength <= 0.5`; `cue lint` warns with file and line past those.
- **Exposure:** the subject sits a little above middle grey, white things keep their shape, and only lamps burn out. Check a still with `world.zones`.
- **The camera is heavy.** Three to six seconds a move, one move at a time, at rest at both ends or cut while it rolls. A longer lens (85 to 100 mm) for small things, 50 for furniture.
- **Roughness:** only the `treatment.shine` surface goes below 0.3.

| Surface | Roughness |
| --- | --- |
| Polished metal, glass, wet surfaces (the one `shine` surface) | 0.05–0.25 |
| Satin plastic, phone back, lacquer | 0.3–0.45 |
| Bead-blasted aluminium | 0.35–0.5 |
| Glazed ceramic in soft light, painted wood | 0.4–0.6 |
| Paper, plaster, cloth, rubber | 0.7–0.95 |

- **No perfectly even surface.** `makeMaterial` varies roughness by up to 15% of its value in broad patches, the same way on every run. Set `variation: 0` for a surface that really is even (a screen, a matte backdrop), and `seed` for a different pattern. It isn't dirt: for wear, see `treatment.md`, "Shine and texture".

## 4. Compositing Baku Renders into HyperFrames

Two clean patterns:

1. **Full-frame 60 fps 3D sequence (`<video class="clip">`):**
   - Output `encode_mp4: "${params.dir}/assets/baku-hero.mp4"` from `ba.render.sequence` at the exact `cues.fps` and `1..cues.totalFrames`.
   - Mount `<video id="baku3d" class="clip" src="assets/baku-hero.mp4" data-start="0" data-duration="<dur>" muted style="z-index: 0"></video>` behind `#stage` (`z-index: 1`, canvas initialized with `{ alpha: true }` and `ctx.clearRect(0, 0, W, H)`).
   - Keep central 60% of the frame clear for the 3D hero; anchor at most one bold kinetic line in the clean top/bottom safe zone (`type.md`, "One glance").
2. **Transparent 3D hero stills (`film_transparent: true`):**
   - Render `PNG` with `film_transparent: true` and draw directly onto the 2D canvas or mount as an animated `<img>` element inside a HyperFrames sub-composition.

## 5. GPU Session Hygiene

Idle Baku sessions hold GPU memory. `cue baku` shuts down its session automatically at exit; when calling `ba` directly, always finish with `ba --session <name> session.shutdown` and confirm with `ba daemon list`.
