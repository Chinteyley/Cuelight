/**
 * Launch Studio — Headless Baku 3D Stage Kit (Blender 5.3 Psychoscript ESM)
 * Reusable deep module for agent-authored 3D shots locked to cues.resolved.json:
 *   - Scene & AgX setup, with Compositor Bloom off unless a shot asks for it
 *   - Materials with believable roughness that varies slightly across the surface
 *   - Safe VIEW_LAYER Attribute reactive emission (zero EEVEE shader recompiles)
 *   - Sunlit wooden desk + Venetian blind gobo shadows (Kolmi-style physical cold opens)
 *   - Laptop-with-screen prop + exact camera screen-dolly math for seamless physical-to-UI match cuts
 *   - Standard pilot (still + 4-beat contact sheet) vs sequence (MP4) runner
 */
import bpy from 'bpy';
import { Vector } from 'mathutils';

export function loadCues(params) {
  if (!params || !params.cues_path) {
    throw new Error('stage-kit: params.cues_path is required (run via `launch baku <dir> <script.js>`)');
  }
  const cues = JSON.parse(fs.read(params.cues_path));
  const fps = cues.fps || 60;
  const totalFrames = cues.totalFrames;
  const cueFrame = (id) => {
    const ev = cues.events.find((e) => e.id === id);
    if (!ev) throw new Error(`stage-kit: missing cue id "${id}" in cues.resolved.json`);
    return ev.frame + 1; // 0-based cue frame -> 1-based Blender frame
  };
  const actRange = (id) => {
    const act = cues.acts.find((a) => a.id === id);
    if (!act) throw new Error(`stage-kit: missing act id "${id}" in cues.resolved.json`);
    return {
      start: act.fromFrame + 1,
      end: Math.max(act.fromFrame + 1, act.toFrame),
      frames: Math.max(1, act.toFrame - act.fromFrame),
      fromT: act.fromT,
      toT: act.toT,
    };
  };
  return { cues, fps, totalFrames, cueFrame, actRange };
}

export async function initStudioScene({
  width = 1920,
  height = 1080,
  fps = 60,
  frameStart = 1,
  frameEnd = 240,
  engine = 'BLENDER_EEVEE',
  samples = 24,
  raytracing = true,
  worldColor = [0.006, 0.007, 0.010, 1.0],
  worldStrength = 0.25,
  exposure = 0.0,
  bloomThreshold,
  bloomSize,
  bloomStrength,
  // Off by default. Passing any bloom number asks for it; limits are in references/baku-3d.md.
  bloom = bloomThreshold !== undefined || bloomSize !== undefined || bloomStrength !== undefined,
} = {}) {
  await ba.session.reset({ width, height, fps });
  const sc = bpy.context.scene;
  sc.frame_start = frameStart;
  sc.frame_end = frameEnd;
  sc.render.engine = engine;
  if (engine === 'BLENDER_EEVEE') {
    sc.eevee.use_raytracing = raytracing;
    sc.eevee.taa_render_samples = samples;
  } else if (engine === 'CYCLES') {
    sc.cycles.samples = samples;
    sc.cycles.use_denoising = true;
  }
  sc.view_settings.view_transform = 'AgX';
  sc.view_settings.exposure = exposure;

  const world = bpy.data.worlds.new('LaunchStudioWorld');
  world.use_nodes = true;
  const bg = world.node_tree.nodes.get('Background');
  bg.inputs.get('Color').default_value = worldColor;
  bg.inputs.get('Strength').default_value = worldStrength;
  sc.world = world;

  if (bloom) {
    const comp = bpy.data.node_groups.new('LaunchStudioComp', 'CompositorNodeTree');
    comp.interface.new_socket({ name: 'Image', in_out: 'OUTPUT', socket_type: 'NodeSocketColor' });
    const rl = comp.nodes.new('CompositorNodeRLayers');
    const glare = comp.nodes.new('CompositorNodeGlare');
    glare.inputs.get('Type').default_value = 'Bloom';
    glare.inputs.get('Threshold').default_value = bloomThreshold ?? 2.4;
    glare.inputs.get('Size').default_value = bloomSize ?? 0.36;
    const strengthSock = glare.inputs.get('Strength');
    if (strengthSock) strengthSock.default_value = bloomStrength ?? 0.40;
    const out = comp.nodes.new('NodeGroupOutput');
    comp.links.new(rl.outputs.get('Image'), glare.inputs.get('Image'));
    comp.links.new(glare.outputs.get('Image'), out.inputs.get('Image'));
    sc.compositing_node_group = comp;
  }

  return sc;
}

export function keyProp(sc, name, pairs) {
  // Initialize as non-integer float so Blender never creates an INT ID property
  sc[name] = 0.5;
  for (const [frame, val] of pairs) {
    sc[name] = val;
    sc.keyframe_insert(`["${name}"]`, { frame });
  }
}

export function keyVec(ob, prop, pairs) {
  for (const [frame, val] of pairs) {
    ob[prop] = val;
    ob.keyframe_insert(prop, { frame });
  }
}

export function addBevel(ob, width = 0.02, segments = 3) {
  const m = ob.modifiers.new('Bevel', 'BEVEL');
  m.width = width;
  m.segments = segments;
  ob.data.shade_smooth();
  return ob;
}

// Stable 32-bit hash (FNV-1a), so a material's variation is the same on every run
function hashName(text) {
  let h = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 0x01000193);
  return h >>> 0;
}

/**
 * Drive Roughness with broad soft noise: roughness * (1 ± variation), about three patches across the
 * object. Generated coordinates follow the object's bounding box, so it works at any scale and stays put
 * when the object moves.
 */
function varyRoughness(nt, bsdf, roughness, variation, seed) {
  const texCoord = nt.nodes.new('ShaderNodeTexCoord');
  const mapping = nt.nodes.new('ShaderNodeMapping');
  mapping.inputs.get('Location').default_value = [seed % 97, (seed >>> 8) % 89, (seed >>> 16) % 83];
  nt.links.new(texCoord.outputs.get('Generated'), mapping.inputs.get('Vector'));

  const noise = nt.nodes.new('ShaderNodeTexNoise');
  noise.inputs.get('Scale').default_value = 3.0;
  noise.inputs.get('Detail').default_value = 2.0;
  noise.inputs.get('Roughness').default_value = 0.5;
  nt.links.new(mapping.outputs.get('Vector'), noise.inputs.get('Vector'));

  const swing = roughness * variation;
  const math = nt.nodes.new('ShaderNodeMath');
  math.operation = 'MULTIPLY_ADD';
  math.use_clamp = true;
  nt.links.new(noise.outputs.get('Fac'), math.inputs[0]);
  math.inputs[1].default_value = swing * 2;
  math.inputs[2].default_value = roughness - swing;
  nt.links.new(math.outputs.get('Value'), bsdf.inputs.get('Roughness'));
}

/**
 * `variation` is the share of `roughness` it may drift by across the surface (0 = one flat value).
 * `seed` picks the pattern and defaults to one derived from the name.
 */
export function makeMaterial(name, {
  color = [0.5, 0.5, 0.5, 1.0],
  metallic = 0.0,
  roughness = 0.5,
  variation = 0.15,
  seed = hashName(name),
  coat = 0.0,
  coatRoughness = 0.25,
  emissionColor = null,
  emissionStrength = 0.0,
} = {}) {
  const mat = bpy.data.materials.new(name);
  mat.use_nodes = true;
  const bsdf = mat.node_tree.nodes.get('Principled BSDF');
  bsdf.inputs.get('Base Color').default_value = color;
  bsdf.inputs.get('Metallic').default_value = metallic;
  bsdf.inputs.get('Roughness').default_value = roughness;
  if (variation > 0 && roughness > 0) varyRoughness(mat.node_tree, bsdf, roughness, variation, seed);
  if (coat > 0) {
    bsdf.inputs.get('Coat Weight').default_value = coat;
    bsdf.inputs.get('Coat Roughness').default_value = coatRoughness;
  }
  if (emissionColor) {
    bsdf.inputs.get('Emission Color').default_value = emissionColor;
    bsdf.inputs.get('Emission Strength').default_value = emissionStrength;
  }
  return mat;
}

export function makeReactiveGlowMat(name, {
  glowProp = 'core_glow',
  mixProp = null,
  colA = [0.20, 0.72, 1.0, 1.0],
  colB = [0.06, 0.92, 0.55, 1.0],
  mul = 1.0,
  roughness = 0.4,
} = {}) {
  const mat = bpy.data.materials.new(name);
  mat.use_nodes = true;
  const nt = mat.node_tree;
  const bsdf = nt.nodes.get('Principled BSDF');
  bsdf.inputs.get('Base Color').default_value = [0.015, 0.02, 0.03, 1.0];
  bsdf.inputs.get('Roughness').default_value = roughness;

  const atGlow = nt.nodes.new('ShaderNodeAttribute');
  atGlow.attribute_type = 'VIEW_LAYER';
  atGlow.attribute_name = glowProp;

  const math = nt.nodes.new('ShaderNodeMath');
  math.operation = 'MULTIPLY';
  nt.links.new(atGlow.outputs.get('Fac'), math.inputs[0]);
  math.inputs[1].default_value = mul;
  nt.links.new(math.outputs.get('Value'), bsdf.inputs.get('Emission Strength'));

  if (mixProp) {
    const atMix = nt.nodes.new('ShaderNodeAttribute');
    atMix.attribute_type = 'VIEW_LAYER';
    atMix.attribute_name = mixProp;
    const mix = nt.nodes.new('ShaderNodeMix');
    mix.data_type = 'RGBA';
    mix.inputs.get('A').default_value = colA;
    mix.inputs.get('B').default_value = colB;
    nt.links.new(atMix.outputs.get('Fac'), mix.inputs.get('Factor'));
    nt.links.new(mix.outputs.get('Result'), bsdf.inputs.get('Emission Color'));
  } else {
    bsdf.inputs.get('Emission Color').default_value = colA;
  }
  return mat;
}

export function makeWoodMaterial(name = 'WarmWalnut') {
  const mat = bpy.data.materials.new(name);
  mat.use_nodes = true;
  const nt = mat.node_tree;
  const bsdf = nt.nodes.get('Principled BSDF');

  const texCoord = nt.nodes.new('ShaderNodeTexCoord');
  const mapping = nt.nodes.new('ShaderNodeMapping');
  mapping.inputs.get('Scale').default_value = [1.8, 14.0, 2.0];
  nt.links.new(texCoord.outputs.get('Object'), mapping.inputs.get('Vector'));

  const noise = nt.nodes.new('ShaderNodeTexNoise');
  noise.inputs.get('Scale').default_value = 4.2;
  noise.inputs.get('Detail').default_value = 8.0;
  noise.inputs.get('Roughness').default_value = 0.62;
  noise.inputs.get('Distortion').default_value = 0.7;
  nt.links.new(mapping.outputs.get('Vector'), noise.inputs.get('Vector'));

  const mix = nt.nodes.new('ShaderNodeMix');
  mix.data_type = 'RGBA';
  mix.inputs.get('A').default_value = [0.065, 0.036, 0.018, 1.0];
  mix.inputs.get('B').default_value = [0.165, 0.095, 0.048, 1.0];
  nt.links.new(noise.outputs.get('Fac'), mix.inputs.get('Factor'));
  nt.links.new(mix.outputs.get('Result'), bsdf.inputs.get('Base Color'));

  bsdf.inputs.get('Roughness').default_value = 0.42;
  bsdf.inputs.get('Coat Weight').default_value = 0.14;
  bsdf.inputs.get('Coat Roughness').default_value = 0.28;

  const bump = nt.nodes.new('ShaderNodeBump');
  bump.inputs.get('Strength').default_value = 0.08;
  bump.inputs.get('Distance').default_value = 0.008;
  nt.links.new(noise.outputs.get('Fac'), bump.inputs.get('Height'));
  nt.links.new(bump.outputs.get('Normal'), bsdf.inputs.get('Normal'));
  return mat;
}

export function addAreaLight(name, {
  location = [-3, -3, 4],
  aimAt = [0, 0, 0.8],
  energy = 300,
  color = [1.0, 0.98, 0.96],
  sizeX = 2.5,
  sizeY = 2.0,
} = {}) {
  const ld = bpy.data.lights.new(name, 'AREA');
  ld.shape = 'RECTANGLE';
  ld.size = sizeX;
  ld.size_y = sizeY;
  ld.energy = energy;
  ld.color = color;
  const lo = bpy.data.objects.new(name, ld);
  bpy.context.scene.collection.objects.link(lo);
  lo.location = location;
  lo.rotation_euler = Vector(aimAt).sub(Vector(location)).to_track_quat('-Z', 'Y').to_euler();
  return lo;
}

// Golden-hour sunlight raking through slatted Venetian blinds onto a desk & wall
export function addWindowBlindsGobo({
  lightLoc = [-4.2, -2.6, 3.2],
  aimAt = [0.2, 1.5, 0.9],
  energy = 6.5,
  color = [1.0, 0.80, 0.52],
  slatCount = 15,
} = {}) {
  const ld = bpy.data.lights.new('GoldenSun', 'SUN');
  ld.energy = energy;
  ld.color = color;
  ld.angle = 0.026; // crisp ~1.5-deg solar disc for unmistakable Venetian blind stripes
  const sun = bpy.data.objects.new('GoldenSun', ld);
  bpy.context.scene.collection.objects.link(sun);
  sun.location = lightLoc;
  const dir = Vector(aimAt).sub(Vector(lightLoc)).normalized();
  sun.rotation_euler = dir.to_track_quat('-Z', 'Y').to_euler();

  const blockerMat = makeMaterial('BlindsGoboMat', {
    color: [0.02, 0.02, 0.02, 1.0],
    roughness: 0.9,
  });

  // Place slatted frame off-camera left so parallel solar rays rake crisp diagonal bars across wall & desk
  const frameCenter = Vector(aimAt).sub(dir.mul(2.8));
  const rig = bpy.data.objects.new('VenetianBlindsRig', null);
  bpy.context.scene.collection.objects.link(rig);
  rig.location = [frameCenter[0], frameCenter[1], frameCenter[2]];
  rig.rotation_euler = dir.to_track_quat('-Z', 'Y').to_euler();

  const spacing = 0.15;
  for (let i = 0; i < slatCount; i++) {
    const yOff = (i - (slatCount - 1) / 2) * spacing;
    bpy.ops.mesh.primitive_cube_add({ size: 1.0, location: [0, 0, 0] });
    const slat = bpy.context.active_object;
    slat.name = `BlindSlat_${i}`;
    slat.parent = rig;
    slat.location = [0, yOff, 0];
    slat.scale = [6.5, 0.068, 0.015];
    slat.rotation_euler = [0.25, 0, 0.22];
    slat.data.materials.append(blockerMat);
  }
  return { sun, rig };
}

export function buildSunlitDeskStage({
  wallY = 1.65,
  withProps = true,
} = {}) {
  const mWood = makeWoodMaterial('DeskWalnut');
  const mWall = makeMaterial('WarmPlasterWall', {
    color: [0.26, 0.23, 0.19, 1.0],
    roughness: 0.86,
  });

  bpy.ops.mesh.primitive_cube_add({ size: 1.0, location: [0, 0.2, -0.06] });
  const desk = bpy.context.active_object;
  desk.name = 'DeskSurface';
  desk.scale = [10.0, 4.2, 0.12];
  desk.data.materials.append(mWood);

  bpy.ops.mesh.primitive_plane_add({ size: 14.0, location: [0, wallY, 2.4] });
  const wall = bpy.context.active_object;
  wall.name = 'StudioBackWall';
  wall.rotation_euler = [Math.PI * 0.5, 0, 0];
  wall.data.materials.append(mWall);

  const props = [];
  if (withProps) {
    const mCeramic = makeMaterial('StonewareMug', {
      color: [0.58, 0.54, 0.48, 1.0],
      roughness: 0.48,
    });
    bpy.ops.mesh.primitive_cylinder_add({ vertices: 48, radius: 0.13, depth: 0.30, location: [1.38, 0.22, 0.15] });
    const mug = bpy.context.active_object;
    mug.name = 'CeramicMug';
    mug.data.materials.append(mCeramic);
    addBevel(mug, 0.012, 2);
    props.push(mug);

    const mNotebook = makeMaterial('LinenNotebook', {
      color: [0.68, 0.63, 0.55, 1.0],
      roughness: 0.78,
    });
    bpy.ops.mesh.primitive_cube_add({ size: 1.0, location: [1.46, -0.35, 0.032] });
    const nb = bpy.context.active_object;
    nb.name = 'DeskNotebook';
    nb.scale = [0.62, 0.86, 0.064];
    nb.rotation_euler = [0, 0, 0.08];
    nb.data.materials.append(mNotebook);
    addBevel(nb, 0.008, 2);
    props.push(nb);
  }

  return { desk, wall, props };
}

/**
 * Builds a precision aluminum laptop centered at X=0, sitting on Z=0, facing -Y (towards camera).
 * Returns exact screen geometry & camera dolly-end math so a camera push-in lands pixel-exact
 * on the 16:9 UI screen for a zero-jolt physical-to-UI match cut.
 */
export function buildLaptopWithScreen({
  screenWidth = 1.60,
  screenHeight = 0.90, // 16:9 exact ratio
  screenImagePath = null,
  screenFillColor = [0.96, 0.95, 0.92, 1.0],
  screenEmission = 1.0,
} = {}) {
  const root = bpy.data.objects.new('LaptopRoot', null);
  bpy.context.scene.collection.objects.link(root);

  // Bead-blasted aluminium: a broad soft sheen, no mirror streaks
  const mAlum = makeMaterial('SpaceSilverAlum', {
    color: [0.62, 0.64, 0.68, 1.0],
    metallic: 0.94,
    roughness: 0.42,
  });
  const mBezel = makeMaterial('ScreenBezelBlack', {
    color: [0.015, 0.016, 0.020, 1.0],
    metallic: 0.15,
    roughness: 0.3,
    coat: 0.2,
  });
  const mKey = makeMaterial('KeyboardDark', {
    color: [0.03, 0.032, 0.038, 1.0],
    roughness: 0.45,
  });

  const bezelPadX = 0.045;
  const bezelPadTop = 0.050;
  const bezelPadBot = 0.065;
  const lidW = screenWidth + bezelPadX * 2;
  const lidH = screenHeight + bezelPadTop + bezelPadBot;
  const hingeY = 0.48;
  const hingeZ = 0.048;

  // Base chassis sitting cleanly on desk Z=0
  bpy.ops.mesh.primitive_cube_add({ size: 1.0, location: [0, -0.06, 0.026] });
  const base = bpy.context.active_object;
  base.name = 'LaptopBase';
  base.parent = root;
  base.scale = [lidW, 1.12, 0.052];
  base.data.materials.append(mAlum);
  addBevel(base, 0.012, 3);

  // Recessed keyboard well + crisp keycap rows
  const mKeyCap = makeMaterial('KeyCapMat', { color: [0.045, 0.048, 0.055, 1.0], roughness: 0.36 });
  bpy.ops.mesh.primitive_cube_add({ size: 1.0, location: [0, 0.04, 0.051] });
  const kb = bpy.context.active_object;
  kb.name = 'KeyboardDeck';
  kb.parent = root;
  kb.scale = [lidW * 0.84, 0.56, 0.004];
  kb.data.materials.append(mKey);

  const kbW = lidW * 0.81;
  const rows = 5;
  const cols = 13;
  const keyW = (kbW / cols) * 0.84;
  const keyD = (0.50 / rows) * 0.78;
  for (let r = 0; r < rows; r++) {
    const ky = 0.04 + (r - (rows - 1) / 2) * (0.50 / rows);
    for (let c = 0; c < cols; c++) {
      // Wide spacebar in front row center
      if (r === 0 && c >= 4 && c <= 8) {
        if (c !== 6) continue;
        bpy.ops.mesh.primitive_cube_add({ size: 1.0, location: [0, ky, 0.056] });
        const sb = bpy.context.active_object;
        sb.name = 'Key_Space';
        sb.parent = root;
        sb.scale = [(kbW / cols) * 4.8, keyD, 0.007];
        sb.data.materials.append(mKeyCap);
        continue;
      }
      const kx = (c - (cols - 1) / 2) * (kbW / cols);
      bpy.ops.mesh.primitive_cube_add({ size: 1.0, location: [kx, ky, 0.056] });
      const k = bpy.context.active_object;
      k.name = `Key_${r}_${c}`;
      k.parent = root;
      k.scale = [keyW, keyD, 0.007];
      k.data.materials.append(mKeyCap);
    }
  }

  // Trackpad recess
  bpy.ops.mesh.primitive_cube_add({ size: 1.0, location: [0, -0.40, 0.053] });
  const tp = bpy.context.active_object;
  tp.name = 'Trackpad';
  tp.parent = root;
  tp.scale = [lidW * 0.34, 0.24, 0.004];
  tp.data.materials.append(makeMaterial('TrackpadAlum', {
    color: [0.54, 0.56, 0.60, 1.0],
    metallic: 0.90,
    roughness: 0.38,
  }));

  // Vertical display lid (vertical at 90 deg makes camera dolly-to-screen mathematically distortion-free!)
  const lidCenterZ = hingeZ + lidH * 0.5;
  bpy.ops.mesh.primitive_cube_add({ size: 1.0, location: [0, hingeY + 0.014, lidCenterZ] });
  const lid = bpy.context.active_object;
  lid.name = 'LaptopLid';
  lid.parent = root;
  lid.scale = [lidW, 0.028, lidH];
  lid.data.materials.append(mAlum);
  addBevel(lid, 0.010, 3);

  // Black glass front bezel
  bpy.ops.mesh.primitive_plane_add({ size: 1.0, location: [0, hingeY - 0.001, lidCenterZ] });
  const bezel = bpy.context.active_object;
  bezel.name = 'LaptopBezel';
  bezel.parent = root;
  bezel.rotation_euler = [Math.PI * 0.5, 0, 0];
  bezel.scale = [lidW - 0.014, lidH - 0.014, 1.0];
  bezel.data.materials.append(mBezel);

  // Exact 16:9 active screen plane facing -Y
  const screenCenterZ = hingeZ + bezelPadBot + screenHeight * 0.5;
  const screenY = hingeY - 0.003;
  bpy.ops.mesh.primitive_plane_add({ size: 1.0, location: [0, screenY, screenCenterZ] });
  const screen = bpy.context.active_object;
  screen.name = 'LaptopScreen';
  screen.parent = root;
  screen.rotation_euler = [Math.PI * 0.5, 0, 0];
  screen.scale = [screenWidth, screenHeight, 1.0];

  const mScreen = bpy.data.materials.new('LaptopScreenMat');
  mScreen.use_nodes = true;
  const nt = mScreen.node_tree;
  const bsdf = nt.nodes.get('Principled BSDF');
  bsdf.inputs.get('Base Color').default_value = [0.0, 0.0, 0.0, 1.0];
  bsdf.inputs.get('Roughness').default_value = 0.22;
  bsdf.inputs.get('Specular IOR Level').default_value = 0.04;
  bsdf.inputs.get('Emission Strength').default_value = screenEmission;

  if (screenImagePath) {
    const img = bpy.data.images.load(screenImagePath);
    const tex = nt.nodes.new('ShaderNodeTexImage');
    tex.image = img;
    nt.links.new(tex.outputs.get('Color'), bsdf.inputs.get('Emission Color'));
  } else {
    bsdf.inputs.get('Emission Color').default_value = screenFillColor;
  }
  screen.data.materials.append(mScreen);

  const screenCenter = [0, screenY, screenCenterZ];

  // Exact camera distance along -Y where screenWidth fills 100% of the horizontal sensor (sensor_width = 36mm)
  const dollyEndLocation = (lensMm = 50, overshoot = 0.992) => {
    const dist = (screenWidth * lensMm) / 36.0 * overshoot;
    return [0, screenY - dist, screenCenterZ];
  };

  return { root, screen, screenCenter, screenWidth, screenHeight, dollyEndLocation };
}

export function buildCameraRig({
  name = 'HeroCam',
  lens = 50,
  targetLocation = [0, 0, 0.8],
  location = [0, -4.0, 1.2],
  dof = false,
  focusObject = null,
  fstop = 4.0,
} = {}) {
  const target = bpy.data.objects.new(`${name}Target`, null);
  bpy.context.scene.collection.objects.link(target);
  target.location = targetLocation;

  const camData = bpy.data.cameras.new(name);
  camData.lens = lens;
  camData.sensor_width = 36;
  camData.sensor_fit = 'HORIZONTAL';
  if (dof) {
    camData.dof.use_dof = true;
    if (focusObject) camData.dof.focus_object = focusObject;
    camData.dof.aperture_fstop = fstop;
  }
  const camObj = bpy.data.objects.new(name, camData);
  bpy.context.scene.collection.objects.link(camObj);
  camObj.location = location;
  bpy.context.scene.camera = camObj;

  const tr = camObj.constraints.new('TRACK_TO');
  tr.target = target;
  tr.track_axis = 'TRACK_NEGATIVE_Z';
  tr.up_axis = 'UP_Y';

  return { camObj, camData, target };
}

export async function runBakuMode(mode, {
  dir,
  blendPath,
  pilotFrame = 1,
  sheetFrames = [1, 30, 60, 90],
  frameStart = 1,
  frameEnd = 120,
  fps = 60,
  outMp4 = `${dir}/assets/baku-clip.mp4`,
  framesDir = `${dir}/.build/baku-frames`,
  pilotPath = `${dir}/baku/pilot.png`,
  sheetPath = `${dir}/baku/pilot-sheet.png`,
  tileWidth = 640,
  tileHeight = 360,
  chunkSize = 20,
} = {}) {
  await ba.session.save({ path: blendPath });

  if (mode === 'pilot') {
    const still = await ba.render.frame({ frame: pilotFrame, path: pilotPath, preset: 'scene' });
    const sheet = await ba.render.contact_sheet({
      path: sheetPath,
      frames: sheetFrames,
      tile_width: tileWidth,
      tile_height: tileHeight,
      gutter: 8,
    });
    return {
      mode,
      blendPath,
      still: { path: still.path, render_ms: still.render_ms, stats: still.stats },
      sheet: { path: sheet.path, tiles: sheet.tiles?.length ?? sheetFrames.length },
    };
  }

  if (mode === 'sequence') {
    const seq = await ba.render.sequence({
      out_dir: framesDir,
      frame_start: frameStart,
      frame_end: frameEnd,
      fps,
      chunk_size: chunkSize,
      encode_mp4: outMp4,
    });
    return { mode, blendPath, outMp4, frames: seq.frames_rendered, elapsed_ms: seq.elapsed_ms };
  }

  throw new Error(`stage-kit: unknown mode "${mode}" (expected "pilot" or "sequence")`);
}
