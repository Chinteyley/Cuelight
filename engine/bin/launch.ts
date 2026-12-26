#!/usr/bin/env bun
/**
 * Launch Studio CLI (`launch`)
 * Drop a project -> compile frame-locked cues + studio audio + telemetry -> render -> QA -> ship for X.
 *
 * Commands:
 *   launch doctor
 *   launch intake <repo|video> [--out <dir>]
 *   launch new <slug> [--template x-launch|hackathon-demo|soul] [--aspect 4:5|1:1|16:9|9:16] [--out <dir>]
 *   launch cues <dir>
 *   launch audio <dir>
 *   launch lint <dir>
 *   launch render <dir> [--out out.mp4] [--skip-det]
 *   launch qa <dir> [--video out.mp4]
 *   launch ship <dir> [--video out.mp4]
 *   launch study <reference.mp4> [--out <dir>] [--bpm N] [--crop x,y,w,h]
 *   launch baku <dir> <script.js> [--session <name>] [--params <json>] [--timeout <ms>] [--keep-session]
 *   launch palettes | track | voice | voices | gen music | gen sfx   (see usage)
 */
import { copyFileSync, existsSync, mkdirSync, readdirSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join, relative, resolve } from 'node:path';
import { spawnSync } from 'node:child_process';
import { compileProjectCues, voiceSpec, TIME_MODES } from '../cues/compile.ts';
import { announcerOpener, bloomOverLimits, copyHolds, voiceEchoes } from '../cues/realism.ts';
import { synthesizeProjectAudio, decodeAudio, attackSample, PALETTES } from '../audio/synth.ts';
import { paletteFor } from '../audio/palettes.ts';
import { speak, alignmentWords, compose, soundEffect, listVoices, type MusicChunk } from '../audio/eleven.ts';
import { scanProject } from '../intake/scan.ts';

// QA scripts plot with matplotlib; a headless backend keeps them from probing for a GUI on every run
process.env.MPLBACKEND ??= 'Agg';

const ENGINE_DIR = resolve(dirname(realpathSync(import.meta.path)), '..');
const BAKU_DIR = join(ENGINE_DIR, 'baku');
const LAUNCH_HOME = resolve(ENGINE_DIR, '..');
const SCRIPTS_DIR = join(ENGINE_DIR, 'scripts');
const COMPONENTS_DIR = join(ENGINE_DIR, 'components');

function run(cmd: string, args: string[], cwd?: string, inherit = true) {
  const r = spawnSync(cmd, args, {
    cwd,
    stdio: inherit ? 'inherit' : 'pipe',
    encoding: 'utf8',
  });
  return r;
}

function getFlag(args: string[], name: string, fallback?: string): string | undefined {
  const i = args.indexOf(name);
  return i >= 0 && i + 1 < args.length ? args[i + 1] : fallback;
}

function cmdDoctor() {
  const checks: Array<[string, string, string[]]> = [
    ['bun', 'bun', ['--version']],
    ['ffmpeg', 'ffmpeg', ['-version']],
    ['ffprobe', 'ffprobe', ['-version']],
    ['uv', 'uv', ['--version']],
    ['python3', 'python3', ['--version']],
    ['agent-browser', 'agent-browser', ['--version']],
    ['baku (ba)', 'ba', ['--version']], // optional: Blender 3D shots (`launch baku`)
  ];
  let ok = true;
  console.log(`LAUNCH_HOME = ${LAUNCH_HOME}`);
  for (const [label, bin, a] of checks) {
    const r = run(bin, a, undefined, false);
    const first = (r.stdout || r.stderr || '').split('\n')[0].trim();
    if (r.status === 0) console.log(`  [OK]   ${label.padEnd(15)} ${first}`);
    else {
      console.log(`  [MISS] ${label.padEnd(15)} not found`);
      if (['bun', 'ffmpeg', 'ffprobe', 'uv'].includes(label)) ok = false;
    }
  }
  const hf = run('bunx', ['--bun', 'hyperframes', '--version'], undefined, false);
  if (hf.status === 0) console.log(`  [OK]   ${'hyperframes'.padEnd(15)} ${(hf.stdout || '').trim()}`);
  else {
    console.log(`  [WARN] ${'hyperframes'.padEnd(15)} not cached yet (will fetch via bunx)`);
  }
  process.exit(ok ? 0 : 1);
}

function cmdIntake(args: string[]) {
  const src = args[0];
  if (!src) {
    console.error('Usage: launch intake <repo-or-video> [--out <dir>]');
    process.exit(2);
  }
  const defaultSlug = resolve(src).split('/').pop()?.toLowerCase().replace(/[^a-z0-9]+/g, '-') || 'project';
  const out = resolve(getFlag(args, '--out', join(LAUNCH_HOME, 'films', defaultSlug))!);
  const brief = scanProject(src, out);
  console.log(`wrote ${join(out, 'brief.json')} and ${join(out, 'facts.md')} (${brief.facts.length} facts, ${brief.media.length} media)`);
}

function aspectDims(aspect: string): [number, number, string] {
  switch (aspect) {
    case '1:1': return [1080, 1080, 'square'];
    case '4:5': return [1080, 1350, 'square'];
    case '9:16': return [1080, 1920, 'portrait'];
    case '16:9': return [1920, 1080, 'landscape'];
    default: return [1080, 1350, 'square'];
  }
}

function cmdNew(args: string[]) {
  const slug = args[0];
  if (!slug) {
    console.error('Usage: launch new <slug> [--template x-launch|hackathon-demo|soul] [--aspect 4:5|1:1|16:9|9:16] [--style <palette>] [--out <dir>]');
    process.exit(2);
  }
  const template = getFlag(args, '--template', 'x-launch')!;
  const aspect = getFlag(args, '--aspect', template === 'hackathon-demo' ? '16:9' : template === 'soul' ? '1:1' : '4:5')!;
  const outDir = resolve(getFlag(args, '--out', join(LAUNCH_HOME, 'films', slug))!);
  const [W, H, resName] = aspectDims(aspect);
  const bpmFlag = getFlag(args, '--bpm');
  const style = getFlag(args, '--style');
  if (!bpmFlag || !style) {
    console.error(`launch new needs --bpm and --style, chosen for this product (references/sound.md):
  --bpm    80 · 90 · 100 · 112.5 · 120 · 144 · 150 (whole frames per beat at 60 fps)
  --style  ${Object.keys(PALETTES).join(' · ')}
Run \`launch siblings <any film dir>\` first to see what recent films already used.`);
    process.exit(2);
  }
  const bpm = Number(bpmFlag);
  paletteFor(style);
  // Claimed choices: films in progress (scaffolded seconds ago in a parallel run) count too
  const product = slug.replace(/-(v|r)\d+$/, '');
  const filmsRoot = join(LAUNCH_HOME, 'films');
  if (existsSync(filmsRoot)) {
    for (const d of readdirSync(filmsRoot)) {
      const cp = join(filmsRoot, d, 'cues.json');
      if (!existsSync(cp) || d === slug) continue;
      try {
        const o = JSON.parse(readFileSync(cp, 'utf8'));
        const op = String(o.product ?? o.slug ?? d).replace(/-(v|r)\d+$/, '');
        if (op !== product && (o.score?.style ?? 'tech-kinetic') === style && Math.abs((o.bpm ?? 0) - bpm) < 6) {
          console.warn(`CLAIM WARN: ${d} (another product) already uses ${style} at ${o.bpm} BPM — choose a palette and tempo from THIS product (launch siblings)`);
        }
      } catch {}
    }
  }

  mkdirSync(outDir, { recursive: true });
  const init = run('bunx', ['--bun', 'hyperframes', 'init', outDir, '--example', 'blank', '--skip-skills', '--non-interactive', '--resolution', resName]);
  if (init.status !== 0) process.exit(init.status ?? 1);

  // HyperFrames' scaffold notes send agents to its own skills (GSAP timelines, /media-use audio),
  // which contradict the cue-driven, synth-owned pipeline here. One pointer replaces both.
  const agentNote = '# Launch Studio film\n\nBuilt with the `launch-studio` skill and the `launch` CLI. Read that skill\'s SKILL.md before editing: scenes are pure functions of time driven by `cues.json` (Cue.* / Tel.*), and sound comes from `launch audio`, never from placed media.\n';
  for (const f of ['CLAUDE.md', 'AGENTS.md']) writeFileSync(join(outDir, f), agentNote);

  mkdirSync(join(outDir, 'assets', 'vendor'), { recursive: true });
  mkdirSync(join(outDir, 'compositions'), { recursive: true });

  // Vendor gsap locally (zero CDN)
  const add = run('bun', ['add', 'gsap'], outDir);
  if (add.status !== 0) process.exit(add.status ?? 1);
  copyFileSync(join(outDir, 'node_modules', 'gsap', 'dist', 'gsap.min.js'), join(outDir, 'assets', 'vendor', 'gsap.min.js'));

  // Copy core Launch Studio runtime components
  for (const comp of ['cue-runtime.js', 'motion.js', 'ui-stage.js', 'kinetic-type.js', 'soul-canvas.js']) {
    copyFileSync(join(COMPONENTS_DIR, comp), join(outDir, 'assets', comp));
  }

  // Write starter index.html, compositions/stage.html, cues.json, assets/scene.js.
  // The scaffold carries no look and no score: every creative choice is the film's own, declared
  // in `treatment` (lint blocks the render until it is filled in and agrees with the cue sheet).
  const dur = template === 'hackathon-demo' ? 48 : 24;
  const totalBars = Math.ceil((dur * bpm) / 60 / 4);
  const endBar = totalBars + 1;
  const starterCues = {
    title: slug,
    slug,
    product: slug.replace(/-(v|r)\d+$/, ''),
    schema: 3,
    fps: 60,
    sampleRate: 48000,
    bpm,
    beatsPerBar: 4,
    durationSec: dur,
    seed: 7,
    masterTargetLufs: -13.5,
    treatment: {
      product: '',
      audience: '',
      structure: '',
      hook: '',
      payoff: '',
      payoffShape: 'lift',
      ground: '',
      type: '',
      layout: '',
      shine: '',
      texture: '',
      palette: style,
      key: '',
      musicSource: '',
      musicBrief: '',
      voice: '',
      signatureSound: '',
      signatureVisual: '',
      ending: '',
    },
    acts: [{ id: 'film', from: '1:1', to: `${endBar}:1`, label: 'Film', energy: 0.5, timeMode: '', timeCue: '' }],
    score: { style, sections: [], chords: [], bassline: [], melody: [] },
    events: [{ id: 'open', at: '1:1', visual: { kind: 'placeholder' } }],
  };
  writeFileSync(join(outDir, 'cues.json'), JSON.stringify(starterCues, null, 2) + '\n');

  const indexHtml = `<!doctype html>
<html lang="en" data-resolution="${resName}">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=${W}, height=${H}" />
    <title>${slug}</title>
    <script src="assets/vendor/gsap.min.js"></script>
    <style>
      * { margin: 0; padding: 0; box-sizing: border-box; }
      html, body { width: ${W}px; height: ${H}px; overflow: hidden; background: #000; }
      #root { position: relative; width: ${W}px; height: ${H}px; overflow: hidden; }
      .clip { position: absolute; inset: 0; pointer-events: none; }
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="${dur}" data-width="${W}" data-height="${H}" data-fps="60">
      <div id="stage" class="clip" data-composition-id="stage" data-composition-src="compositions/stage.html" data-start="0" data-duration="${dur}" data-track-index="0" data-track-kind="graphics" style="z-index: 1"></div>
      <audio id="bgm" class="clip" src="assets/soundtrack.wav" data-start="0" data-duration="${dur}" data-volume="1" data-track-index="1"></audio>
    </div>
    <script>
      (() => {
        const rootTl = gsap.timeline({ paused: true });
        rootTl.set('#root', { opacity: 1 }, 0);
        rootTl.set('#root', { opacity: 1 }, ${dur});
        window.__timelines = window.__timelines || {};
        window.__timelines['main'] = rootTl;
        rootTl.seek(0);
      })();
    </script>
  </body>
</html>
`;
  writeFileSync(join(outDir, 'index.html'), indexHtml);

  const stageHtml = `<template>
  <style>
    #stageCanvas { position: absolute; inset: 0; width: ${W}px; height: ${H}px; display: block; }
  </style>
  <div id="root" data-composition-id="stage" data-start="0" data-duration="${dur}" data-width="${W}" data-height="${H}">
    <canvas id="stageCanvas" width="${W}" height="${H}"></canvas>
  </div>
  <script src="assets/cues.js"></script>
  <script src="assets/telemetry.js"></script>
  <script src="assets/cue-runtime.js"></script>
  <script src="assets/motion.js"></script>
  <script src="assets/ui-stage.js"></script>
  <script src="assets/kinetic-type.js"></script>
  <script src="assets/soul-canvas.js"></script>
  <script src="assets/scene.js"></script>
</template>
`;
  writeFileSync(join(outDir, 'compositions', 'stage.html'), stageHtml);

  const starterScene = `/* Driven only by window.Cue and window.Tel — never hardcode timestamps.
 * This placeholder has no look on purpose: the ground, type, layout and motion come from the
 * film's treatment (cues.json \`treatment\`), not from the scaffold. Replace all of it. */
(() => {
  'use strict';
  const W = ${W}, H = ${H};
  function draw(ctx, t) {
    ctx.fillStyle = '#808080';
    ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = '#000000';
    ctx.font = '400 40px monospace';
    ctx.textAlign = 'center';
    ctx.fillText('${slug}: write assets/scene.js from the treatment', W / 2, H / 2);
  }
  async function init() {
    const canvas = document.getElementById('stageCanvas');
    const ctx = canvas.getContext('2d', { alpha: false, willReadFrequently: true });
    await document.fonts.ready;
    draw(ctx, 0);
    window.addEventListener('hf-seek', (e) => draw(ctx, e.detail.time));
  }
  window.__hf = window.__hf || {};
  window.__hf.buildReady = window.__hf.buildReady || {};
  window.__hf.buildReady.stage = init();
})();
`;
  writeFileSync(join(outDir, 'assets', 'scene.js'), starterScene);

  // Compile initial cues & audio so the scaffold is immediately renderable
  compileProjectCues(outDir);
  cmdAudio([outDir]);
  console.log(`\nscaffolded ${outDir} (${template}, ${W}x${H}, ${dur}s @ ${bpm} BPM, ${style})\nNext: fill cues.json \`treatment\` (lint blocks the render until it is complete), then write the score and scene.`);
}

function syncHtmlDurations(dir: string, dur: number, fps: number) {
  const idx = join(dir, 'index.html');
  if (existsSync(idx)) {
    let s = readFileSync(idx, 'utf8');
    // Only film-length elements (compositions and the soundtrack); a <video> clip keeps its own length
    const filmLength = (tag: string) => /data-composition-id=|id="bgm"/.test(tag);
    s = s.replace(/<[^>]*data-duration="[0-9.]+"[^>]*>/g, (tag) => (filmLength(tag) ? tag.replace(/data-duration="[0-9.]+"/, `data-duration="${dur}"`) : tag));
    s = s.replace(/data-fps="\d+"/g, `data-fps="${fps}"`);
    s = s.replace(/(rootTl\.set\('#root',\s*\{\s*opacity:\s*1\s*\},\s*)[0-9.]+(\);)/g, `$1${dur}$2`);
    writeFileSync(idx, s);
  }
  const stg = join(dir, 'compositions', 'stage.html');
  if (existsSync(stg)) {
    let s = readFileSync(stg, 'utf8');
    s = s.replace(/<[^>]*data-composition-id=[^>]*>/g, (tag) => tag.replace(/data-duration="[0-9.]+"/, `data-duration="${dur}"`));
    writeFileSync(stg, s);
  }
}

function cmdCues(args: string[]) {
  const dir = resolve(args[0] || '.');
  const { resolved } = compileProjectCues(dir);
  syncHtmlDurations(dir, resolved.durationSec, resolved.fps);
  console.log(`cues OK: ${resolved.events.length} events, ${resolved.acts.length} acts (${resolved.durationSec}s @ ${resolved.fps}fps, ${resolved.bpm} BPM)`);
}

function cmdAudio(args: string[]) {
  const dir = resolve(args[0] || '.');
  const { resolved } = compileProjectCues(dir);
  syncHtmlDurations(dir, resolved.durationSec, resolved.fps);
  const syn = synthesizeProjectAudio(dir);
  const outWav = join(dir, 'assets', 'soundtrack.wav');
  const m = run('python3', [
    join(SCRIPTS_DIR, 'master_audio.py'),
    syn.rawWav,
    outWav,
    String(syn.durationSec),
    '--lufs',
    String(syn.targetLufs),
  ]);
  if (m.status !== 0) process.exit(m.status ?? 1);
}

function cmdLint(args: string[]) {
  const dir = resolve(args[0] || '.');
  let fails = 0;

  // Enforce zero hardcoded time comparisons in assets/scene*.js
  const assetsDir = join(dir, 'assets');
  if (existsSync(assetsDir)) {
    for (const f of readdirSync(assetsDir)) {
      if (!/^scene.*\.js$/.test(f)) continue;
      const src = readFileSync(join(assetsDir, f), 'utf8');
      const lines = src.split('\n');
      lines.forEach((line, idx) => {
        if (/^\s*\/\//.test(line)) return;
        // Flag `t >= 2.5`, `t < 16.0`, `t - 12.2` style hardcoded film timestamps
        if (/\bt\s*(?:>=|<=|>|<)\s*\d+(?:\.\d+)?/.test(line) && !/\bt\s*(?:>=|<=|>|<)\s*0\b/.test(line)) {
          console.error(`LINT FAIL ${f}:${idx + 1}: hardcoded timestamp comparison -> ${line.trim()}`);
          fails++;
        }
      });
    }
  }

  // Reading time for declared copy (`visual.text`): warn, never fail — the fix is fewer words.
  // Floor from references/type.md: max(0.83 s, 0.33 s/word, 1 s per 20 chars).
  const { resolved } = compileProjectCues(dir);
  for (const { event, line, hold } of copyHolds(resolved)) {
    const words = line.split(/\s+/).length;
    const floor = Math.max(0.83, words * 0.33, line.length / 20);
    if (hold + 1e-6 < floor) {
      console.warn(`LINT WARN reading "${event.id}": "${line}" holds ${hold.toFixed(2)}s, needs ${floor.toFixed(2)}s — cut words or give it more beats`);
    }
  }

  // Treatment: every creative choice is declared, and agrees with what the cue sheet actually does.
  const rawSheet = JSON.parse(readFileSync(join(dir, 'cues.json'), 'utf8'));
  // Schema 3 films must declare shine, texture and how each act treats time; older films only get a warning
  const declaresRealism = (rawSheet.schema ?? 1) >= 3;
  const tr = rawSheet.treatment;
  if (!tr) {
    if ((rawSheet.schema ?? 1) >= 2) { console.error('LINT FAIL treatment: this film was scaffolded with a treatment block and it is gone — restore it'); fails++; }
    else console.warn('LINT WARN treatment: cues.json has no `treatment` block (films made before Dec 2026) — new films must declare one');
  } else {
    const required = ['product', 'audience', 'structure', 'hook', 'payoff', 'ground', 'type', 'layout', 'palette', 'key', 'musicSource', 'voice', 'signatureSound', 'signatureVisual', 'ending'];
    if (declaresRealism) required.push('shine', 'texture');
    for (const k of required) {
      if (typeof tr[k] !== 'string' || !tr[k].trim() || /^(todo|tbd|\?)$/i.test(tr[k].trim())) {
        console.error(`LINT FAIL treatment.${k} is empty — decide it for this product (treatment.md)`);
        fails++;
      }
    }
    const style = rawSheet.score?.style ?? 'tech-kinetic';
    if (tr.palette && tr.palette !== style) { console.error(`LINT FAIL treatment.palette "${tr.palette}" but score.style is "${style}"`); fails++; }
    if (tr.payoff && !resolved.events.some((e: any) => e.id === tr.payoff)) { console.error(`LINT FAIL treatment.payoff "${tr.payoff}" is not an event id`); fails++; }
    const hasVoice = resolved.events.some((e: any) => e.audio?.voice || e.audio?.bus === 'voice');
    const silent = /^(none|no|text)\b/i.test(tr.voice ?? '');
    if (silent && hasVoice) { console.error('LINT FAIL treatment.voice says none, but events have audio.voice'); fails++; }
    if (tr.voice && !silent && !hasVoice) { console.error('LINT FAIL treatment.voice declares a voice, but no event has audio.voice (write "none" for text-only)'); fails++; }
    const hasTrack = Boolean(rawSheet.score?.track);
    const src = String(tr.musicSource ?? '').trim().toLowerCase().split(/[\s:,(—-]/)[0];
    if (tr.musicSource && !['synth', 'track', 'generated'].includes(src)) { console.error(`LINT FAIL treatment.musicSource must start with synth, track or generated (got "${tr.musicSource}")`); fails++; }
    if ((src === 'track' || src === 'generated') && !hasTrack) { console.error('LINT FAIL treatment.musicSource names a track, but score.track is not set (`launch track` / `launch gen music`)'); fails++; }
    if (src === 'synth' && hasTrack) { console.error('LINT FAIL treatment.musicSource says synth, but score.track is set'); fails++; }
    if (tr.payoffShape && !['lift', 'release', 'hold'].includes(tr.payoffShape)) { console.error('LINT FAIL treatment.payoffShape must be lift, release or hold'); fails++; }
    if (src === 'generated' && !String(tr.musicBrief ?? '').trim()) { console.error('LINT FAIL treatment.musicBrief is empty — generated music needs a brief from this product (genre, instruments, mood); the palette fallback becomes a house sound'); fails++; }
    const ARCH = ['arc', 'cold-open', 'countdown', 'one-take', 'before-after', 'loop', 'call-response', 'real-time'];
    const st = String(tr.structure ?? '').trim().toLowerCase().split(/[\s:,(—]/)[0];
    if (tr.structure && !ARCH.includes(st)) { console.error(`LINT FAIL treatment.structure must start with one of ${ARCH.join(', ')} (got "${tr.structure}")`); fails++; }
  }

  // Time: each act says how it treats time, and anything but real time names what tells the viewer.
  const timeIssue = (msg: string) => {
    if (declaresRealism) { console.error(`LINT FAIL ${msg}`); fails++; }
    else console.warn(`LINT WARN ${msg}`);
  };
  for (const a of resolved.acts) {
    if (!a.timeMode) {
      if (declaresRealism) timeIssue(`act "${a.id}" has no timeMode — set ${TIME_MODES.join(', ')} (motion.md, "Tell the viewer how time runs")`);
    } else if (!TIME_MODES.includes(a.timeMode)) {
      timeIssue(`act "${a.id}" timeMode "${a.timeMode}" must be ${TIME_MODES.join(', ')}`);
    } else if (a.timeMode !== 'real' && !a.timeCue?.trim()) {
      timeIssue(`act "${a.id}" runs ${a.timeMode} with no timeCue — name what the viewer sees that says so (a "3x" label, a clock that jumps, a progress bar that runs)`);
    }
  }
  if (!declaresRealism) {
    const missing = [
      ...['shine', 'texture'].filter((k) => !tr?.[k]).map((k) => `treatment.${k}`),
      ...(resolved.acts.some((a) => !a.timeMode) ? ['acts[].timeMode'] : []),
    ];
    if (missing.length) console.warn(`LINT WARN undeclared: ${missing.join(', ')} — new films must declare these (treatment.md, motion.md)`);
  }

  for (const b of bloomOverLimits(dir)) {
    console.warn(`LINT WARN bloom ${b.file}:${b.line}: ${b.issues.join(', ')} — this much haze reads as plastic (baku-3d.md)`);
  }

  if (resolved.acts.length > 1 && resolved.acts.every((a: any) => a.energySource === 'shaped')) {
    console.warn('LINT WARN energy: no act sets `energy`, so every such film gets the same default arc (mid → build → peak → settle) — set it from this story');
  }
  // Music that ignores the edit: an act change with no musical change near it (section, chord,
  // dynamics, or a composed hit within 2 beats) — the score just carries on past the cut
  const fpb = (60 / resolved.bpm) * resolved.fps;
  const musicMoves = [
    ...resolved.score.sections.map((x: any) => x.fromFrame),
    ...resolved.score.chords.map((x: any) => x.fromFrame),
    ...resolved.score.dynamics.flatMap((x: any) => [x.fromFrame, x.toFrame]),
    ...resolved.events.filter((e: any) => e.audio?.hit).map((e: any) => e.frame),
  ];
  if (!rawSheet.score?.track) {
    for (const a of resolved.acts.slice(1)) {
      if (!musicMoves.some((f: number) => Math.abs(f - a.fromFrame) <= 2 * fpb)) {
        console.warn(`LINT WARN music ignores the edit: act "${a.id}" starts at ${a.fromT.toFixed(2)}s with no section, chord or dynamics change near it — let the score turn with the story (score.arrange does this)`);
      }
    }
  }
  if ((rawSheet.score?.mute ?? []).length && !rawSheet.score?.track) {
    console.warn(`LINT WARN score.mute (${rawSheet.score.mute.join(', ')}) is set but there is no score.track — the score is silent; remove score.mute`);
  }
  if (rawSheet.score?.track && resolved.events.some((e: any) => e.audio?.tune)) {
    if (!resolved.score.chords.length) console.warn('LINT WARN audio.tune on a track film with no chords: tuned cues stay at their own pitch — add guide chords that match the track (they stay muted)');
  }

  // Voice lines: every line needs a current take, and lines must not talk over each other.
  const voiced = resolved.events.filter((e: any) => e.audio?.voice);
  voiced.forEach((e: any, i: number) => {
    if (e.voiceStale) console.warn(`LINT WARN voice "${e.id}": no take for the current text/voice — run \`launch voice ${dir}\``);
    const next = voiced[i + 1];
    if (next && !e.voiceStale && e.t + e.voiceDurSec > next.t + 1e-6) {
      console.warn(`LINT WARN voice "${e.id}" runs ${(e.t + e.voiceDurSec - next.t).toFixed(2)}s into "${next.id}" — move "${next.id}" later or cut words`);
    }
    if (!e.voiceStale && e.t + e.voiceDurSec > resolved.durationSec + 1e-6) {
      console.warn(`LINT WARN voice "${e.id}" is cut off by the film's end (${(e.t + e.voiceDurSec - resolved.durationSec).toFixed(2)}s over) — start it earlier or lengthen the film`);
    }
    if (!e.voiceStale && !(e.words ?? []).length) {
      console.warn(`LINT WARN voice "${e.id}" has no word timings (no alignment came back) — captions for it will be empty`);
    }
    const opener = announcerOpener(e.audio.voice);
    if (opener) console.warn(`LINT WARN voice announcer "${e.id}" opens with "${opener}": "${e.audio.voice}" — let someone with a stake speak instead (sound.md, "What a line says")`);
  });
  for (const v of voiceEchoes(resolved)) {
    console.warn(`LINT WARN voice echo "${v.id}": "${v.line}" is already on screen (${v.shownBy.join(', ')}) — say what the picture can't, or go text-only (sound.md, "What a line says")`);
  }

  const hc = run('bunx', ['--bun', 'hyperframes', 'check'], dir);
  if (hc.status !== 0) fails++;

  if (fails > 0) {
    console.error(`lint failed (${fails} issue(s))`);
    process.exit(1);
  }
  console.log('lint PASSED (cues valid, zero hardcoded scene timestamps, hyperframes check clean)');
}

function cmdRender(args: string[]) {
  const dir = resolve(args[0] || '.');
  const outName = getFlag(args, '--out', 'out.mp4')!;
  const skipDet = args.includes('--skip-det');
  const outPath = resolve(dir, outName);

  cmdAudio([dir]);
  cmdLint([dir]);

  if (!skipDet) {
    // Random-order seek determinism check: jump 15 -> 3 -> 15 and 6 -> 0 -> 6!
    const resolved = JSON.parse(readFileSync(join(dir, 'cues.resolved.json'), 'utf8'));
    const tA = Math.min(6, resolved.durationSec * 0.25).toFixed(2);
    const tB = Math.min(15, resolved.durationSec * 0.65).toFixed(2);
    const detDir = join(dir, '.build', 'det-check');
    rmSync(detDir, { recursive: true, force: true });
    mkdirSync(detDir, { recursive: true });
    const sn = run('bunx', ['--bun', 'hyperframes', 'snapshot', '--at', `${tB},${tA},${tB}`, '--no-end', '-o', detDir], dir);
    if (sn.status !== 0) process.exit(sn.status ?? 1);
    const pngs = readdirSync(detDir).filter((f) => f.endsWith('.png')).sort().map((f) => join(detDir, f));
    if (pngs.length !== 3) {
      console.error(`DETERMINISM FAIL: expected 3 PNG snapshots, got ${pngs.length}`);
      process.exit(1);
    }
    const sh = run('shasum', ['-a', '256', ...pngs], dir, false);
    const hashes = (sh.stdout || '').trim().split('\n').filter(Boolean).map((l) => l.split(/\s+/)[0]);
    if (hashes.length !== 3 || hashes[0] !== hashes[2]) {
      console.error(`DETERMINISM FAIL: random-order seek at t=${tB}s produced mismatch (${hashes[0]} vs ${hashes[2]})`);
      process.exit(1);
    }
    console.log(`determinism PASSED (random-order seek ${tB}s -> ${tA}s -> ${tB}s hash=${hashes[0].slice(0, 12)}...)`);
  }

  const r = run('bunx', ['--bun', 'hyperframes', 'render', '--fps', '60', '--quality', 'high', '--browser-gpu', '-o', outPath], dir, false);
  process.stdout.write(r.stdout ?? '');
  process.stderr.write(r.stderr ?? '');
  if (r.status !== 0) process.exit(r.status ?? 1);
  // Fast capture falls back to screenshots silently (same frames, 2-3x slower): say so, once
  if (/screenshot capture/i.test(`${r.stdout}${r.stderr}`)) {
    console.log('render note: HyperFrames fell back to screenshot capture (frames are identical, the render is just slower). Usually a composition feature fast capture cannot read; not an error.');
  }
  console.log(`rendered -> ${outPath}`);
}

// Run a Baku (headless Blender) Psychoscript frame-locked to the film's cues: stage-kit.js on the
// module path, cues.resolved.json in params (references/baku-3d.md)
function cmdBaku(args: string[]) {
  const dir = resolve(args[0] || '.');
  const scriptArg = args[1];
  if (!scriptArg) {
    console.error('Usage: launch baku <dir> <script.js> [--session <name>] [--params <json>] [--timeout <ms>] [--keep-session]');
    process.exit(2);
  }
  const scriptPath = resolve(dir, scriptArg);
  if (!existsSync(scriptPath)) {
    console.error(`baku script not found: ${scriptPath}`);
    process.exit(2);
  }
  const baCheck = run('ba', ['--version'], undefined, false);
  if (baCheck.status !== 0) {
    console.error('Baku (`ba`) is not installed. Install with: curl -fsSL https://anoma.ly/release/baku/cli/stable/install | sh');
    process.exit(1);
  }

  // Keep cues.resolved.json fresh when the target dir is a Launch Studio film
  const cuesJson = join(dir, 'cues.json');
  const cuesResolved = join(dir, 'cues.resolved.json');
  if (existsSync(cuesJson)) {
    compileProjectCues(dir);
  }

  const slug = dir.split('/').pop()?.toLowerCase().replace(/[^a-z0-9_-]+/g, '-') || 'film';
  const session = getFlag(args, '--session', `launch-${slug}`)!;
  const timeoutMs = getFlag(args, '--timeout', '600000')!;
  const keepSession = args.includes('--keep-session');
  const userParamsRaw = getFlag(args, '--params', '{}')!;
  let userParams: Record<string, unknown>;
  try {
    userParams = JSON.parse(userParamsRaw);
  } catch (e) {
    console.error(`Invalid --params JSON: ${String(e)}`);
    process.exit(2);
  }

  const mergedParams = {
    dir,
    cues_path: existsSync(cuesResolved) ? cuesResolved : null,
    stage_kit_dir: BAKU_DIR,
    ...userParams,
  };

  const baArgs = [
    '--session', session,
    'script',
    '--timeout_ms', timeoutMs,
    '--root', dir,
    '--module_paths', JSON.stringify([dir, BAKU_DIR]),
    '--params', JSON.stringify(mergedParams),
    scriptPath,
  ];
  const r = run('ba', baArgs, dir, true);

  if (!keepSession) {
    run('ba', ['--session', session, 'session.shutdown'], dir, false);
  }
  if (r.status !== 0) process.exit(r.status ?? 1);
}

function cmdQa(args: string[]) {
  const dir = resolve(args[0] || '.');
  const resolved = JSON.parse(readFileSync(join(dir, 'cues.resolved.json'), 'utf8'));
  const mp4 = resolve(dir, getFlag(args, '--video', 'out.mp4')!);

  // Read target dimensions from index.html
  const html = readFileSync(join(dir, 'index.html'), 'utf8');
  const wm = html.match(/data-width="(\d+)"/);
  const hm = html.match(/data-height="(\d+)"/);
  const W = wm ? wm[1] : '1080';
  const H = hm ? hm[1] : '1080';

  const vqa = run('uv', [
    'run', join(SCRIPTS_DIR, 'video_qa.py'), mp4,
    '--fps', String(resolved.fps),
    '--width', W,
    '--height', H,
    '--frames', String(resolved.totalFrames),
    '--strip', join(dir, 'qa-strip.png'),
  ]);

  const av = run('uv', [
    'run', join(SCRIPTS_DIR, 'av_sync.py'), mp4, join(dir, 'cues.resolved.json'),
    '--report', join(dir, 'av-report.png'),
  ]);

  // Editorial reads (informational, never gating): seams across every cut + listening previews.
  run('uv', [
    'run', join(SCRIPTS_DIR, 'seams.py'), mp4,
    '--cues', join(dir, 'cues.resolved.json'),
    '--sheet', join(dir, 'qa-seams.png'),
    '--json', join(dir, '.build', 'seams.json'),
    '--stems', join(dir, '.build', 'stems'),
  ]);
  writeListeningPreviews(dir, mp4);
  run('uv', ['run', '-q', join(SCRIPTS_DIR, 'siblings.py'), dir, '--films', join(LAUNCH_HOME, 'films'), '--video', mp4, '--json', join(dir, '.build', 'siblings.json')]);

  if (vqa.status !== 0 || av.status !== 0) process.exit(1);
  const sha = (run('shasum', ['-a', '256', mp4], dir, false).stdout || '').trim().split(/\s+/)[0];
  mkdirSync(join(dir, '.build'), { recursive: true });
  writeFileSync(join(dir, '.build', 'qa-status.json'), JSON.stringify({ mp4, sha256: sha, videoQa: true, avSync: true, verifiedAt: new Date().toISOString() }, null, 2) + '\n');
  console.log(`QA PASSED -> ${join(dir, 'qa-strip-hook.png')}, ${join(dir, 'qa-strip.png')}, ${join(dir, 'qa-strip-feed.png')}, ${join(dir, 'qa-seams.png')}, ${join(dir, 'av-report.png')}`);
}

// Two listens for a model that takes audio: effects alone over the picture (the solo-effects test)
// and the mix band-limited to what a phone speaker plays (mono, 280 Hz–6.4 kHz).
function writeListeningPreviews(dir: string, mp4: string) {
  const out = join(dir, '.build');
  mkdirSync(out, { recursive: true });
  const foley = join(out, 'stems', 'foley.wav');
  if (existsSync(foley)) {
    run('ffmpeg', ['-y', '-v', 'error', '-i', mp4, '-i', foley, '-map', '0:v', '-map', '1:a',
      '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-shortest', join(out, 'qa-foley-solo.mp4')]);
  }
  run('ffmpeg', ['-y', '-v', 'error', '-i', mp4, '-c:v', 'copy',
    '-af', 'pan=mono|c0=0.5*c0+0.5*c1,highpass=f=280,lowpass=f=6400', '-c:a', 'aac', '-b:a', '128k',
    join(out, 'qa-phone.mp4')]);
  console.log(`listening previews -> ${join(out, 'qa-foley-solo.mp4')}, ${join(out, 'qa-phone.mp4')}`);
}

// Generate (or reuse) one ElevenLabs take per `audio.voice` line, keyed by text + voice + settings.
async function cmdVoice(args: string[]) {
  const dir = resolve(args[0] || '.');
  const force = args.includes('--force');
  const raw = JSON.parse(readFileSync(join(dir, 'cues.json'), 'utf8'));
  const voiceDir = join(dir, 'assets', 'voice');
  mkdirSync(voiceDir, { recursive: true });
  const manPath = join(voiceDir, 'manifest.json');
  const manifest: Record<string, any> = existsSync(manPath) ? JSON.parse(readFileSync(manPath, 'utf8')) : {};
  const lines = (raw.events ?? []).filter((e: any) => e.audio?.voice);
  if (!lines.length) {
    console.log('no audio.voice lines in cues.json');
    return;
  }
  for (const e of lines) {
    const spec = voiceSpec(raw, e);
    const prev = manifest[e.id];
    if (!force && prev?.key === spec.key && existsSync(join(dir, prev.file))) {
      console.log(`voice ${e.id}: cached (${prev.durSec.toFixed(2)}s)`);
      continue;
    }
    const { audio, format, alignment } = await speak(spec.text, spec.voiceId, spec.settings);
    const tmp = join(voiceDir, `.${e.id}.${format.startsWith('mp3') ? 'mp3' : 'wav'}`);
    writeFileSync(tmp, audio);
    const file = join('assets', 'voice', `${String(e.id).replace(/[^a-zA-Z0-9._-]+/g, '_')}-${spec.key.slice(0, 8)}.wav`);
    // Every take at one speech loudness, so lines and voices sit the same against the music
    const conv = run('ffmpeg', ['-y', '-v', 'error', '-i', tmp, '-af', 'loudnorm=I=-18:TP=-2:LRA=7', '-ar', '48000', '-ac', '2', '-c:a', 'pcm_s16le', join(dir, file)], undefined, false);
    rmSync(tmp, { force: true });
    if (conv.status !== 0) throw new Error(`ffmpeg failed on voice ${e.id}: ${conv.stderr}`);
    if (prev?.file && prev.file !== file) rmSync(join(dir, prev.file), { force: true });
    const { L, R } = decodeAudio(join(dir, file));
    const leadSec = attackSample(L, R, 48000, 0.03) / 48000; // speech onset, about -30 dB under its peak
    manifest[e.id] = {
      key: spec.key, file, text: spec.text, voiceId: spec.voiceId, model: spec.settings.model,
      durSec: Number((L.length / 48000).toFixed(4)), leadSec: Number(leadSec.toFixed(4)),
      words: alignmentWords(alignment),
    };
    writeFileSync(manPath, JSON.stringify(manifest, null, 2) + '\n');
    console.log(`voice ${e.id}: ${manifest[e.id].durSec.toFixed(2)}s, ${manifest[e.id].words.length} words (${format})`);
  }
  // Drop takes whose line is gone
  for (const id of Object.keys(manifest)) {
    if (!lines.some((e: any) => e.id === id)) {
      rmSync(join(dir, manifest[id].file), { force: true });
      delete manifest[id];
    }
  }
  writeFileSync(manPath, JSON.stringify(manifest, null, 2) + '\n');
  compileProjectCues(dir);
}

async function cmdVoices(args: string[]) {
  const voices = await listVoices(getFlag(args, '--search'));
  for (const v of voices) {
    const labels = v.labels ? Object.values(v.labels).join(', ') : '';
    console.log(`${v.voice_id}  ${v.name.padEnd(22)} ${v.category.padEnd(12)} ${labels}`);
  }
}

// Fit a music file to the film's grid: measure its tempo and first bar, stretch it (≤ 8%) to the
// cue sheet's BPM, trim so its first downbeat is film frame 0, and set it as `score.track`.
function cmdTrack(args: string[], opts: { trim?: 'bar1' | 'onset' } = {}) {
  const dir = resolve(args[0] || '.');
  const src = args[1] && resolve(args[1]);
  if (!src || !existsSync(src)) {
    console.error('Usage: launch track <dir> <music-file> [--gain 0.9] [--trim bar1|onset] [--layer] [--free]');
    process.exit(2);
  }
  const cuesPath = join(dir, 'cues.json');
  const raw = JSON.parse(readFileSync(cuesPath, 'utf8'));
  const map = run('uv', ['run', '-q', join(SCRIPTS_DIR, 'track_map.py'), src, '--json'], undefined, false);
  let m: any;
  if (map.status !== 0) {
    // Beatless (ambient, drone, soundscape) audio has no grid to fit: place it as-is from its
    // first sound, unstretched. The film's cues then follow the picture, not a pulse.
    if (!opts.trim && !args.includes('--free')) {
      console.error(`${map.stderr.trim()}\nThis track has no beat grid to fit. For an ambient bed, run again with --free (placed from its first sound, unstretched).`);
      process.exit(1);
    }
    console.warn('TRACK WARN: no beat grid found (ambient or free-time) — placing it unstretched from its first sound; time cues to the picture');
    m = { bpm: raw.bpm, bar1: null, bar1_agree: null, free: true };
  } else {
    m = JSON.parse(map.stdout.trim().split('\n').pop()!);
  }
  const target = raw.bpm as number;
  const measured = [m.bpm, m.bpm * 2, m.bpm / 2].reduce((a: number, b: number) => (Math.abs(target / b - 1) < Math.abs(target / a - 1) ? b : a));
  const ratio = m.free ? 1 : target / measured;
  if (Math.abs(ratio - 1) > 0.08) {
    const grid = [72, 75, 80, 90, 100, 112.5, 120, 144, 150];
    const near = grid.reduce((a, b) => (Math.abs(b - m.bpm) < Math.abs(a - m.bpm) ? b : a));
    console.error(`TRACK REJECTED: it reads ${m.bpm} BPM, too far from the cue sheet's ${target}. Set "bpm": ${near} (whole frames per beat) and re-time, or regenerate the music at ${target} BPM.`);
    process.exit(1);
  }
  // A generated track is composed from t=0 at the film's tempo with sections sized to the acts:
  // trim only its leading silence so the sections stay on their acts. A found track starts on bar 1.
  const trimMode = opts.trim ?? (getFlag(args, '--trim') as 'bar1' | 'onset' | undefined) ?? 'bar1';
  let bar1 = m.bar1 ?? m.grid?.phase ?? 0;
  let padSec = 0;
  if (m.free) {
    const { L: sL, R: sR } = decodeAudio(src);
    bar1 = Math.min(0.15, attackSample(sL, sR, 48000, 0.03) / 48000);
  } else if (trimMode === 'onset') {
    // A generated track's sections are sized to the acts from t=0, so don't jump to bar 1: move it
    // by under half a beat so its measured beats land on the film's grid (trim, or pad with silence)
    const beatSrc = 60 / m.bpm;
    const x = (((m.grid?.phase ?? 0) % beatSrc) + beatSrc) % beatSrc;
    if (x <= beatSrc / 2) bar1 = x;
    else { bar1 = 0; padSec = beatSrc - x; }
  }
  if (trimMode === 'bar1' && m.bar1_agree !== null && m.bar1_agree !== undefined && m.bar1_agree < 0.8) {
    console.warn(`TRACK WARN: only ${(m.bar1_agree * 100).toFixed(0)}% of downbeats agree on bar 1 (${bar1}s) — check the first bar by ear; a wrong guess shifts every section by a beat or more`);
  }
  mkdirSync(join(dir, 'assets', 'music'), { recursive: true });
  const outRel = join('assets', 'music', 'track.wav');
  // Decode first, then trim sample-exactly (input-side -ss on an MP3 lands on a frame boundary),
  // and only time-stretch when there is something to correct
  const af = [`atrim=start=${bar1}`, 'asetpts=N/SR/TB', ...(padSec > 0 ? [`adelay=${Math.round(padSec * 1000)}:all=1`] : []), ...(Math.abs(ratio - 1) > 1e-4 ? [`atempo=${ratio.toFixed(6)}`] : [])].join(',');
  const f = run('ffmpeg', ['-y', '-v', 'error', '-i', src, '-af', af,
    '-ar', '48000', '-ac', '2', '-c:a', 'pcm_s16le', join(dir, outRel)], undefined, false);
  if (f.status !== 0) {
    console.error(f.stderr);
    process.exit(1);
  }
  const fittedSec = decodeAudio(join(dir, outRel)).L.length / 48000;
  // Re-measure the fitted file: its beats must now sit on the film's frame grid
  const chk = m.free ? { status: 1, stdout: '' } : run('uv', ['run', '-q', join(SCRIPTS_DIR, 'track_map.py'), join(dir, outRel), '--json'], undefined, false);
  if (chk.status === 0) {
    const f2 = JSON.parse(chk.stdout.trim().split('\n').pop()!);
    const beat = 60 / target;
    const phase = ((f2.grid?.phase ?? 0) % beat + beat) % beat;
    const errMs = Math.min(phase, beat - phase) * 1000;
    console.log(`fit check: ${f2.bpm} BPM, beats ${errMs.toFixed(0)} ms off the grid${errMs > 25 ? ' — TRACK WARN: more than a frame and a half; re-check bar 1' : ''}`);
  }
  const filmSec = raw.durationSec ?? (raw.durationFrames ?? 0) / (raw.fps ?? 60);
  raw.score = raw.score ?? {};
  // The track replaces the synthesized score unless --layer keeps it playing on top
  if (!args.includes('--layer')) {
    // Muted, not deleted: sections and chords still give scenes Cue.section/chordAt (and the
    // structure stays readable); they just stop sounding under the track
    raw.score.mute = ['sections', 'chords', 'bassline', 'melody'];
    console.log('muted the synthesized score under the track (still readable by Cue.*; --layer keeps it sounding)');
  } else {
    delete raw.score.mute;
  }
  raw.score.track = {
    file: outRel,
    gain: Number(getFlag(args, '--gain', String(raw.score.track?.gain ?? 0.9))),
    startSec: 0,
    fadeOutSec: raw.score.track?.fadeOutSec ?? 0.6,
    source: src.startsWith(dir) ? relative(dir, src) : src,
    measuredBpm: measured,
    stretch: Number(ratio.toFixed(5)),
  };
  writeFileSync(cuesPath, JSON.stringify(raw, null, 2) + '\n');
  // What the track really does (beats, accents, section turns), so the picture follows what's heard
  run('uv', ['run', '-q', join(SCRIPTS_DIR, 'track_feel.py'), join(dir, outRel), join(dir, 'assets', 'music', 'track-feel.json'), '--duration', String(filmSec)]);
  console.log(`track fitted -> ${outRel}: ${measured.toFixed(2)} -> ${target} BPM (x${ratio.toFixed(4)}), first bar at ${bar1}s of the source, ${fittedSec.toFixed(1)}s long`);
  if (fittedSec < filmSec - 0.05) console.warn(`TRACK WARN: ${fittedSec.toFixed(1)}s of music for a ${filmSec}s film — the end will be silent`);
  if (m.ending) console.log(`ending: ${m.ending}`);

}

// Compose an instrumental for this film (ElevenLabs music, one plan chunk per act), then fit it.
// What each palette sounds like as produced music: the default brief for `gen music`
const GENRE: Record<string, string> = {
  'tech-kinetic': 'modern electronic, crisp tight drums, clean synth arpeggios, confident and precise',
  'lofi-warm': 'lofi hip-hop, dusty swung drums, Rhodes piano, warm tape, intimate',
  'glass-minimal': 'minimal ambient electronica, glassy mallets, soft pulses, spacious and calm',
  'cinematic': 'cinematic hybrid orchestral, strings, felt piano, big low percussion, emotional build',
  'pop-bright': 'upbeat indie pop, claps, bright plucked synths, punchy bass, feel-good',
  'organic': 'warm acoustic world-pop, marimba, hand percussion, nylon guitar, sunny',
  'synthwave': '80s synthwave, analog pads, gated snare, driving bass, retro neon',
  'soul-paper': 'intimate solo piano and soft strings, hand-made, tender, quiet',
};

// Compose produced music for this film from its structure (ElevenLabs music, one plan chunk per
// act, each with on-screen directions), make N takes, keep the one whose sections turn where the
// acts do, and fit it to the grid. The other takes stay in assets/music/ to audition.
async function cmdGenMusic(args: string[]) {
  const dir = resolve(args[0] || '.');
  const { resolved } = compileProjectCues(dir);
  const tr = resolved.treatment ?? {};
  const style = resolved.score.style ?? 'tech-kinetic';
  const brief = getFlag(args, '--prompt') || String(tr.musicBrief ?? '').trim() || GENRE[style] || GENRE['tech-kinetic'];
  const seed0 = Number(getFlag(args, '--seed', String(resolved.seed ?? 7)));
  const takes = Math.max(1, Math.min(4, Number(getFlag(args, '--takes', '2'))));
  const bpm = resolved.bpm;
  const key = tr.key ? `in ${tr.key}` : '';
  const payoff = resolved.events.find((e: any) => e.id === tr.payoff);
  const energyWord = (e: number) => (e >= 0.8 ? 'full energy, driving' : e >= 0.55 ? 'building, steady pulse' : 'sparse, low energy');
  // Acts become chunks; acts under 3 s merge into the next (the API minimum)
  const spans = resolved.acts.length
    ? resolved.acts.map((a: any) => ({ label: a.label, fromT: a.fromT, ms: Math.round(a.durSec * 1000), energy: a.energy }))
    : [{ label: 'Main', fromT: 0, ms: Math.round(resolved.durationSec * 1000), energy: 0.7 }];
  const merged: typeof spans = [];
  for (const sp of spans) {
    const last = merged[merged.length - 1];
    if (last && last.ms < 3000) { last.ms += sp.ms; last.energy = Math.max(last.energy, sp.energy); last.label += ` / ${sp.label}`; }
    else merged.push({ ...sp });
  }
  if (merged.length > 1 && merged[merged.length - 1].ms < 3000) merged[merged.length - 2].ms += merged.pop()!.ms;
  merged[merged.length - 1].ms += 1500; // ring-out room; `launch track` trims to the film
  // On-screen directions per section, so the music turns with the story instead of looping
  const direction = (i: number) => {
    const sp = merged[i], next = merged[i + 1], last = i === merged.length - 1;
    const parts: string[] = [];
    if (i === 0) parts.push('starts immediately on the first beat, no fade-in, states the main motif');
    const shape = tr.payoffShape ?? 'lift';
    const arrival = shape === 'release' ? 'drops away on the very first beat: the build lets go into soft, sparse, quiet relief'
      : shape === 'hold' ? 'holds steady through the first beat, no new energy, the picture carries the moment'
      : 'big arrival on the very first beat, the main theme at full strength';
    if (payoff && Math.abs(payoff.t - sp.fromT) < 0.05) parts.push(arrival);
    else if (payoff && payoff.t > sp.fromT && payoff.t < sp.fromT + sp.ms / 1000) parts.push(shape === 'release' ? `lets go into quiet relief ${(payoff.t - sp.fromT).toFixed(1)} seconds into this section` : shape === 'hold' ? '' : `a big hit ${(payoff.t - sp.fromT).toFixed(1)} seconds into this section`);
    if (next && payoff && Math.abs(payoff.t - next.fromT) < 0.05) parts.push(shape === 'release' ? 'builds to its fullest at the very end, so the next section can let go' : shape === 'hold' ? 'settles into a steady level' : 'builds, then pulls back to near silence on the last beat, holding the breath before the drop');
    else if (next && next.energy > sp.energy + 0.1) parts.push('builds steadily into the next section');
    else if (next && next.energy < sp.energy - 0.2) parts.push('eases off at the end');
    if (last) parts.push('resolves to the home chord, one warm final chord that rings out, no fade');
    return parts.filter(Boolean).join('; ');
  };
  const chunks: MusicChunk[] = merged.map((sp, i) => ({
    text: `[${sp.label}]\n{${direction(i)}}`,
    duration_ms: Math.min(120000, Math.max(3000, sp.ms)),
    positive_styles: [brief, `${bpm} BPM`, key, 'instrumental', 'great production quality', 'develops, never loops', energyWord(sp.energy)].filter(Boolean),
    negative_styles: ['vocals', 'lyrics', 'spoken word', 'repetitive loop', 'stock corporate music'],
  }));
  console.log(`composing ${takes} take(s): ${chunks.length} sections (${chunks.map((c) => `${c.text.split('\n')[0]} ${(c.duration_ms / 1000).toFixed(1)}s`).join(', ')}) at ${bpm} BPM ${key}\n  brief: ${brief}`);
  mkdirSync(join(dir, 'assets', 'music'), { recursive: true });

  // Score each take: does its loudness turn at the act changes (vs anywhere else)?
  const boundaries = merged.slice(1).map((sp) => sp.fromT);
  const turnScore = (file: string) => {
    const { L, R } = decodeAudio(file);
    const win = 4800; // 100 ms
    const db: number[] = [];
    for (let i = 0; i + win <= L.length; i += win) {
      let s2 = 0;
      for (let j = i; j < i + win; j++) s2 += 0.5 * (L[j] * L[j] + R[j] * R[j]);
      db.push(10 * Math.log10(s2 / win + 1e-12));
    }
    // Near-silence isn't a turn: floor everything 30 dB under the take's peak, and don't measure
    // across a silent intro (a 3 s lead-in once read as a giant "turn" into the first act)
    const floor = Math.max(...db) - 30;
    for (let k = 0; k < db.length; k++) db[k] = Math.max(db[k], floor);
    const start = Math.max(0, db.findIndex((v) => v > floor + 6));
    const turn = (t: number) => {
      const k = Math.round(t * 10);
      if (k - 6 < start) return 0;
      const before = db.slice(Math.max(0, k - 6), k), after = db.slice(k, k + 6);
      if (!before.length || !after.length) return 0;
      return after.reduce((a, b) => a + b, 0) / after.length - before.reduce((a, b) => a + b, 0) / before.length;
    };
    const all = db.map((_, k) => Math.abs(turn(k / 10))).filter((x) => x > 0).sort((a, b) => a - b);
    const median = all[Math.floor(all.length / 2)] ?? 0;
    // Signed: a turn counts only in the direction the story goes (energy up → louder, down → softer)
    const signed = boundaries.map((t, i) => {
      const dir = Math.sign(merged[i + 1].energy - merged[i].energy) || 0;
      return dir === 0 ? Math.abs(turn(t)) * 0.5 : dir * turn(t);
    });
    const atActs = signed.length ? signed.reduce((a, b) => a + b, 0) / signed.length : 0;
    // The payoff itself must go the treatment's way: a lift can't sag, a release can't swell
    const shape = tr.payoffShape ?? 'lift';
    const payoffTurn = payoff && shape !== 'hold' ? turn(payoff.t) * (shape === 'release' ? -1 : 1) : 0;
    const wrongWay = signed.filter((x) => x < -1.0).length + (payoffTurn < -1.0 ? 1 : 0);
    // A silent intro is a take that doesn't start on the first beat, as directed
    const lateStart = start > 3;
    return { atActs, median, score: atActs - median, wrongWay: wrongWay + (lateStart ? 1 : 0) };
  };
  const results: Array<{ file: string; seed: number; score: number; atActs: number; median: number; wrongWay: number }> = [];
  for (let k = 0; k < takes; k++) {
    const seed = seed0 + k;
    // Cached by the whole plan (brief, sections, timings, directions) + seed: change any of it, get a new take
    const planKey = new Bun.CryptoHasher('sha256').update(JSON.stringify({ chunks, seed })).digest('hex').slice(0, 8);
    const out = join(dir, 'assets', 'music', `gen-${seed}-${planKey}.mp3`);
    if (!existsSync(out) || args.includes('--fresh')) writeFileSync(out, await compose(chunks, seed));
    const sc = turnScore(out);
    results.push({ file: out, seed, ...sc });
    console.log(`  take seed ${seed}: turns ${sc.atActs.toFixed(1)} dB the story's way at act changes vs ${sc.median.toFixed(1)} dB typical${sc.wrongWay ? `, ${sc.wrongWay} turn(s) the wrong way` : ''} -> ${out}`);
  }
  // The score is a reject filter, not taste: drop takes that turn against the story, keep the best
  // of the rest, and say plainly that a listen should make the final call
  const ok = results.filter((r) => r.wrongWay === 0);
  const pool = ok.length ? ok : results;
  const best = pool.reduce((a, b) => (b.score > a.score ? b : a));
  console.log(`keeping seed ${best.seed}${ok.length < results.length ? ` (${results.length - ok.length} take(s) rejected for turning against the story)` : ''}. The pick is mechanical: after the render, \`launch audition ${dir}\` and let the owner (or a model that listens) choose.`);
  cmdTrack([dir, best.file, ...(args.includes('--layer') ? ['--layer'] : []), '--gain', getFlag(args, '--gain', '0.8')!], { trim: 'onset' });
  // Stretching to the grid moves the composed section changes; say how far from their acts
  const fitted = JSON.parse(readFileSync(join(dir, 'cues.json'), 'utf8')).score?.track;
  if (fitted?.stretch && Math.abs(fitted.stretch - 1) > 1e-4) {
    let at = 0, worst = 0;
    for (const c of chunks.slice(0, -1)) {
      at += c.duration_ms / 1000;
      worst = Math.max(worst, Math.abs(at / fitted.stretch - at));
    }
    const frames = Math.round(worst * resolved.fps);
    console.log(`section drift after stretch: up to ${frames} frames from their acts${frames > 4 ? ' — MUSIC WARN: try another --seed for a take nearer the BPM' : ''}`);
  }
}

async function cmdGenSfx(args: string[]) {
  const text = args[0];
  const out = getFlag(args, '--out');
  if (!text || !out) {
    console.error('Usage: launch gen sfx "<what it sounds like>" --out <file.wav> [--dur 1.2] [--influence 0.5] [--loop]');
    process.exit(2);
  }
  const dur = getFlag(args, '--dur');
  const { audio, format } = await soundEffect(text, {
    durationSec: dur ? Number(dur) : undefined,
    influence: Number(getFlag(args, '--influence', '0.5')),
    loop: args.includes('--loop'),
  });
  const outPath = resolve(out);
  mkdirSync(dirname(outPath), { recursive: true });
  const tmp = `${outPath}.${format.startsWith('mp3') ? 'mp3' : 'src.wav'}`;
  writeFileSync(tmp, audio);
  // Trim the generator's lead-in silence (keep 5 ms) and peak-normalize to -3 dBFS, so every
  // generated sound starts on its attack at a predictable level
  const trim = 'silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.005';
  const peak = run('ffmpeg', ['-i', tmp, '-af', `${trim},volumedetect`, '-f', 'null', '-'], undefined, false);
  const maxDb = Number((peak.stderr.match(/max_volume:\s*(-?[\d.]+) dB/) ?? [])[1] ?? 0);
  const c = run('ffmpeg', ['-y', '-v', 'error', '-i', tmp, '-af', `${trim},volume=${(-3 - maxDb).toFixed(2)}dB`,
    '-ar', '48000', '-ac', '2', '-c:a', 'pcm_s16le', outPath], undefined, false);
  rmSync(tmp, { force: true });
  if (c.status !== 0) {
    console.error(c.stderr);
    process.exit(1);
  }
  console.log(`sfx -> ${outPath} (use it as an event's "audio": { "file": "${out}" })`);
}

// Measure how someone else's edit carries the eye and ear across cuts, so its choices can be
// written down as rules (references/editing.md, "Study a reference").
function cmdStudy(args: string[]) {
  const video = args[0];
  if (!video || !existsSync(video)) {
    console.error('Usage: launch study <reference.mp4> [--out <dir>] [--bpm N] [--crop x,y,w,h]');
    process.exit(2);
  }
  const name = resolve(video).split('/').pop()!.replace(/\.[^.]+$/, '').toLowerCase().replace(/[^a-z0-9]+/g, '-');
  const out = resolve(getFlag(args, '--out', join(LAUNCH_HOME, 'studies', name))!);
  mkdirSync(out, { recursive: true });
  const extra: string[] = [];
  for (const f of ['--bpm', '--crop']) {
    const v = getFlag(args, f);
    if (v) extra.push(f, v);
  }
  const r = run('uv', ['run', join(SCRIPTS_DIR, 'seams.py'), resolve(video),
    '--sheet', join(out, 'seams.png'), '--json', join(out, 'seams.json'), ...extra]);
  if (r.status !== 0) process.exit(r.status ?? 1);
  run('ffmpeg', ['-y', '-v', 'error', '-i', resolve(video), '-vf', 'fps=1,scale=240:-2,tile=8x8:padding=4:color=0x0b0b0f',
    '-frames:v', '1', join(out, 'contact.png')]);
  console.log(`study -> ${out} (seams.png, seams.json, contact.png)`);
}

function cmdShip(args: string[]) {
  const dir = resolve(args[0] || '.');
  const mp4 = resolve(dir, getFlag(args, '--video', 'out.mp4')!);
  const force = args.includes('--force');
  const qaFile = join(dir, '.build', 'qa-status.json');
  if (!force) {
    if (!existsSync(qaFile)) {
      console.error('SHIP BLOCKED: run `launch qa` on this video before shipping (or pass --force).');
      process.exit(1);
    }
    const qa = JSON.parse(readFileSync(qaFile, 'utf8'));
    const curSha = (run('shasum', ['-a', '256', mp4], dir, false).stdout || '').trim().split(/\s+/)[0];
    if (!qa.videoQa || !qa.avSync || qa.sha256 !== curSha) {
      console.error('SHIP BLOCKED: out.mp4 changed since last passing `launch qa`. Re-run `launch qa` first.');
      process.exit(1);
    }
  }
  const thumb = join(dir, 'thumb.jpg');
  const resolved = JSON.parse(readFileSync(join(dir, 'cues.resolved.json'), 'utf8'));

  // Extract frame 0 as X feed poster thumbnail
  const th = run('ffmpeg', ['-y', '-v', 'error', '-i', mp4, '-frames:v', '1', '-q:v', '2', thumb]);
  if (th.status !== 0) process.exit(th.status ?? 1);

  const factsPath = join(dir, 'facts.md');
  const factsText = existsSync(factsPath) ? readFileSync(factsPath, 'utf8') : '';
  const postBrief = [
    `# X Launch Post Brief — ${resolved.title}`,
    '',
    '## Attachments',
    `- Video: \`${mp4}\` (${resolved.durationSec}s, ${resolved.fps}fps, ${resolved.bpm} BPM)`,
    `- Thumbnail (Frame 0): \`${thumb}\``,
    `- QA Strips: \`${join(dir, 'qa-strip-hook.png')}\`, \`${join(dir, 'qa-strip.png')}\``,
    `- AV-Sync Report: \`${join(dir, 'av-report.png')}\``,
    '',
    '## Next Step (pair with `x-post` skill)',
    `Pass the sourced facts below into \`x-post\` (\`uv run ${join(LAUNCH_HOME, 'skills/x-post/scripts/write.py')} "<spark>" -n 5\`) to draft the human-voice launch post. Never auto-publish.`,
    '',
    factsText || '*(Run `launch intake <repo> --out <dir>` to populate sourced facts.)*',
  ].join('\n');

  const outBrief = join(dir, 'post-brief.md');
  writeFileSync(outBrief, postBrief);
  console.log(`shipped bundle ->\n  mp4:   ${mp4}\n  thumb: ${thumb}\n  brief: ${outBrief}`);
}

const [sub, ...rest] = process.argv.slice(2);
switch (sub) {
  case 'doctor': cmdDoctor(); break;
  case 'intake': cmdIntake(rest); break;
  case 'new': cmdNew(rest); break;
  case 'cues': cmdCues(rest); break;
  case 'audio': cmdAudio(rest); break;
  case 'lint': cmdLint(rest); break;
  case 'render': cmdRender(rest); break;
  case 'qa': cmdQa(rest); break;
  case 'ship': cmdShip(rest); break;
  case 'study': cmdStudy(rest); break;
  case 'baku': cmdBaku(rest); break;
  case 'qa-audio': {
    // Pre-render audio check: the mastered soundtrack, AAC-encoded like the MP4, over a blank
    // picture, through av_sync's audio checks. Iterate on the mix here, render once.
    const d = resolve(rest[0] || '.');
    cmdAudio([d]);
    const r0 = JSON.parse(readFileSync(join(d, 'cues.resolved.json'), 'utf8'));
    const pre = join(d, '.build', 'audio-check.mp4');
    const mk = run('ffmpeg', ['-y', '-v', 'error', '-f', 'lavfi', '-i', `color=c=black:s=320x400:r=${r0.fps}:d=${r0.durationSec}`,
      '-i', join(d, 'assets', 'soundtrack.wav'), '-c:v', 'libx264', '-preset', 'ultrafast', '-c:a', 'aac', '-b:a', '256k', '-shortest', pre]);
    if (mk.status !== 0) process.exit(1);
    const r = run('uv', ['run', join(SCRIPTS_DIR, 'av_sync.py'), pre, join(d, 'cues.resolved.json'), '--audio-only', '--report', join(d, '.build', 'audio-check.png')]);
    process.exit(r.status ?? 1);
  }
  case 'audition': {
    // The same picture under the current score and under every generated take, each rendered as it
    // would ship: fitted to the grid, through the film's own mix (foley, voice, dynamics, ducking)
    // and the same master. For the owner or a model that listens.
    const d = resolve(rest[0] || '.');
    const mp4 = join(d, 'out.mp4');
    if (!existsSync(mp4)) { console.error('audition needs a render: run `launch render` first'); process.exit(1); }
    const outDir = join(d, '.build', 'audition');
    mkdirSync(outDir, { recursive: true });
    const r0 = JSON.parse(readFileSync(join(d, 'cues.resolved.json'), 'utf8'));
    copyFileSync(mp4, join(outDir, '0-current.mp4'));
    const takes = existsSync(join(d, 'assets', 'music')) ? readdirSync(join(d, 'assets', 'music')).filter((f) => /^gen-.*\.mp3$/.test(f)).sort() : [];
    for (const [k, t] of takes.entries()) {
      const src = join(d, 'assets', 'music', t), fitted = join(outDir, `_fit.wav`), raw = join(outDir, '_raw.wav'), mastered = join(outDir, '_master.wav');
      const mp = run('uv', ['run', '-q', join(SCRIPTS_DIR, 'track_map.py'), src, '--json'], undefined, false);
      const meas = mp.status === 0 ? JSON.parse(mp.stdout.trim().split('\n').pop()!).bpm : r0.bpm;
      const m2 = [meas, meas * 2, meas / 2].reduce((a: number, b: number) => (Math.abs(r0.bpm / b - 1) < Math.abs(r0.bpm / a - 1) ? b : a));
      const ratio = Math.abs(r0.bpm / m2 - 1) <= 0.08 ? r0.bpm / m2 : 1;
      run('ffmpeg', ['-y', '-v', 'error', '-i', src, '-af', `silenceremove=start_periods=1:start_threshold=-50dB${Math.abs(ratio - 1) > 1e-4 ? `,atempo=${ratio.toFixed(6)}` : ''}`, '-ar', '48000', '-ac', '2', fitted]);
      synthesizeProjectAudio(d, { trackFile: fitted, rawOnly: true, rawWav: raw });
      run('python3', [join(SCRIPTS_DIR, 'master_audio.py'), raw, mastered, String(r0.durationSec), '--lufs', String(r0.masterTargetLufs ?? -13.5)], undefined, false);
      run('ffmpeg', ['-y', '-v', 'error', '-i', mp4, '-i', mastered, '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k', '-shortest', join(outDir, `${k + 1}-${t.replace('.mp3', '')}.mp4`)]);
    }
    for (const f of ['_fit.wav', '_raw.wav', '_master.wav']) rmSync(join(outDir, f), { force: true });
    console.log(`audition -> ${outDir}: 0-current.mp4${takes.map((t, k) => `, ${k + 1}-${t.replace('.mp3', '')}.mp4`).join('')}`);
    break;
  }
  case 'track': cmdTrack(rest); break;
  case 'siblings': {
    const d = resolve(rest[0] || '.');
    const r = run('uv', ['run', '-q', join(SCRIPTS_DIR, 'siblings.py'), d, '--films', getFlag(rest, '--films', join(LAUNCH_HOME, 'films'))!]);
    process.exit(r.status ?? 1);
  }
  case 'voice': await cmdVoice(rest); break;
  case 'voices': await cmdVoices(rest); break;
  case 'gen':
    if (rest[0] === 'music') await cmdGenMusic(rest.slice(1));
    else if (rest[0] === 'sfx') await cmdGenSfx(rest.slice(1));
    else { console.error('Usage: launch gen music <dir> [--prompt ...] [--seed N] | launch gen sfx "<prompt>" --out <file>'); process.exit(2); }
    break;
  case 'palettes': console.log(Object.keys(PALETTES).join('\n')); break;
  default:
    console.log(`Launch Studio CLI (${LAUNCH_HOME})
Usage:
  launch doctor
  launch intake <repo|video> [--out <dir>]
  launch new <slug> [--template x-launch|hackathon-demo|soul] [--aspect 4:5|1:1|16:9|9:16] [--style <palette>] [--out <dir>]
  launch cues <dir>
  launch audio <dir>
  launch lint <dir>
  launch render <dir> [--out out.mp4] [--skip-det]
  launch qa <dir> [--video out.mp4]
  launch ship <dir> [--video out.mp4]
  launch study <reference.mp4> [--out <dir>] [--bpm N] [--crop x,y,w,h]
  launch baku <dir> <script.js> [--session <name>] [--params <json>] [--timeout <ms>] [--keep-session]
  launch siblings <dir>                   # what this film shares with every other film (look, sound, rhythm)
  launch audition <dir>                   # the render under its current score and under every generated take
  launch qa-audio <dir>                   # check the mix's cue timing, masking, payoff and phone balance before rendering
  launch palettes                         # score.style sound palettes
  launch track <dir> <music-file>         # fit a recorded/generated track to the grid -> score.track
  launch voice <dir> [--force]            # ElevenLabs takes for every audio.voice line
  launch voices [--search <name>]
  launch gen music <dir> [--takes 2] [--prompt "..."] [--seed N] [--fresh]
  launch gen sfx "<prompt>" --out <file.wav> [--dur S] [--loop]`);
    process.exit(sub ? 2 : 0);
}
