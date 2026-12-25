#!/usr/bin/env bun
/**
 * Launch Studio — Studio 4-Stem Procedural Audio & Per-Frame Telemetry Engine
 * Reads cues.resolved.json -> renders:
 *   - .build/raw.wav (pre-mastered 48kHz stereo PCM)
 *   - .build/stems/{drums,bass,music,foley}.wav (isolated stems for QA)
 *   - assets/telemetry.json & assets/telemetry.js (per-frame 60fps reactive envelopes)
 */
import { readFileSync, writeFileSync, mkdirSync, existsSync } from 'node:fs';
import { join, resolve, isAbsolute } from 'node:path';
import { spawnSync } from 'node:child_process';

const midiToHz = (m: number) => 440 * Math.pow(2, (m - 69) / 12);

function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

class StereoStem {
  readonly L: Float32Array;
  readonly R: Float32Array;
  readonly N: number;
  readonly SR: number;
  constructor(N: number, SR: number) {
    this.N = N;
    this.SR = SR;
    this.L = new Float32Array(N);
    this.R = new Float32Array(N);
  }
  putSample(startSample: number, durSec: number, fn: (tt: number, i: number) => [number, number]) {
    const len = Math.ceil(durSec * this.SR);
    const i0 = Math.max(0, -startSample);
    const i1 = Math.min(len, this.N - startSample);
    for (let i = i0; i < i1; i++) {
      const [l, r] = fn(i / this.SR, i);
      this.L[startSample + i] += l;
      this.R[startSample + i] += r;
    }
  }
}

const pan2 = (v: number, pan: number): [number, number] => {
  const a = (Math.max(-1, Math.min(1, pan)) + 1) * (Math.PI / 4);
  return [v * Math.cos(a), v * Math.sin(a)];
};

function writeWav(path: string, L: Float32Array, R: Float32Array, SR: number) {
  const N = L.length;
  const buf = Buffer.alloc(44 + N * 4);
  buf.write('RIFF', 0);
  buf.writeUInt32LE(36 + N * 4, 4);
  buf.write('WAVE', 8);
  buf.write('fmt ', 12);
  buf.writeUInt32LE(16, 16);
  buf.writeUInt16LE(1, 20);
  buf.writeUInt16LE(2, 22);
  buf.writeUInt32LE(SR, 24);
  buf.writeUInt32LE(SR * 4, 28);
  buf.writeUInt16LE(4, 32);
  buf.writeUInt16LE(16, 34);
  buf.write('data', 36);
  buf.writeUInt32LE(N * 4, 40);
  for (let i = 0; i < N; i++) {
    const l = Math.max(-1, Math.min(1, L[i]));
    const r = Math.max(-1, Math.min(1, R[i]));
    buf.writeInt16LE(Math.round(l * 32767), 44 + i * 4);
    buf.writeInt16LE(Math.round(r * 32767), 44 + i * 4 + 2);
  }
  writeFileSync(path, buf);
}

// 8-Line Hadamard FDN Reverb — dense studio room without metallic comb ringing
function applyFdnReverb(L: Float32Array, R: Float32Array, SR: number, mix = 0.22, rt60 = 0.72) {
  if (mix <= 0) return;
  const N = L.length;
  const primesMs = [19.3, 25.1, 31.7, 37.9, 43.3, 52.1, 61.9, 73.1];
  const lens = primesMs.map((ms) => Math.max(64, Math.round((ms / 1000) * SR)));
  const bufs = lens.map((l) => new Float32Array(l));
  const idxs = new Int32Array(8);
  const lp = new Float32Array(8);
  const gains = lens.map((l) => Math.pow(10, (-3 * (l / SR)) / rt60));
  const damp = 0.34;
  const invSqrt8 = 1 / Math.sqrt(8);
  const x = new Float32Array(8);
  const y = new Float32Array(8);

  for (let i = 0; i < N; i++) {
    const inL = L[i], inR = R[i];
    for (let k = 0; k < 8; k++) {
      const s = bufs[k][idxs[k]];
      lp[k] += damp * (s - lp[k]);
      x[k] = lp[k] * gains[k];
    }
    // 8x8 Walsh-Hadamard orthogonal mixing
    const a0 = x[0] + x[1], a1 = x[0] - x[1];
    const a2 = x[2] + x[3], a3 = x[2] - x[3];
    const a4 = x[4] + x[5], a5 = x[4] - x[5];
    const a6 = x[6] + x[7], a7 = x[6] - x[7];
    const b0 = a0 + a2, b1 = a1 + a3, b2 = a0 - a2, b3 = a1 - a3;
    const b4 = a4 + a6, b5 = a5 + a7, b6 = a4 - a6, b7 = a5 - a7;
    y[0] = (b0 + b4) * invSqrt8; y[1] = (b1 + b5) * invSqrt8;
    y[2] = (b2 + b6) * invSqrt8; y[3] = (b3 + b7) * invSqrt8;
    y[4] = (b0 - b4) * invSqrt8; y[5] = (b1 - b5) * invSqrt8;
    y[6] = (b2 - b6) * invSqrt8; y[7] = (b3 - b7) * invSqrt8;

    for (let k = 0; k < 8; k++) {
      const feed = (k % 2 === 0 ? inL : inR) * 0.32;
      bufs[k][idxs[k]] = y[k] + feed;
      idxs[k] = (idxs[k] + 1) % lens[k];
    }
    const wetL = (x[0] + x[2] - x[4] + x[6]) * 0.42;
    const wetR = (x[1] - x[3] + x[5] + x[7]) * 0.42;
    L[i] += wetL * mix;
    R[i] += wetR * mix;
  }
}

// Default attack offsets (ms) for pre-roll sounds so audible PEAK lands on exact cue frame
const DEFAULT_ONSET_MS: Record<string, number> = {
  'whoosh.short': 140,
  'whoosh.long': 300,
  'riser': 0, // handled dynamically as full duration lead-in
};

import { PALETTES, paletteFor, TONAL_SFX_HZ, type Palette } from './palettes.ts';
export { PALETTES };

const SR_DECODE = 48000;

/** Decode any audio file to 48 kHz stereo float (ffmpeg), cached per path for the run. */
const decodeCache = new Map<string, { L: Float32Array; R: Float32Array }>();
export function decodeAudio(path: string) {
  const hit = decodeCache.get(path);
  if (hit) return hit;
  if (!existsSync(path)) throw new Error(`audio file not found: ${path}`);
  const r = spawnSync('ffmpeg', ['-v', 'error', '-i', path, '-ac', '2', '-ar', String(SR_DECODE), '-f', 'f32le', '-'], {
    maxBuffer: 1 << 30,
  });
  if (r.status !== 0) throw new Error(`ffmpeg could not decode ${path}: ${r.stderr?.toString().trim()}`);
  const buf = r.stdout as Buffer;
  const all = new Float32Array(buf.buffer, buf.byteOffset, Math.floor(buf.byteLength / 4));
  const n = all.length >> 1;
  const L = new Float32Array(n), R = new Float32Array(n);
  for (let i = 0; i < n; i++) { L[i] = all[2 * i]; R[i] = all[2 * i + 1]; }
  const out = { L, R };
  decodeCache.set(path, out);
  return out;
}

/** First 5 ms window within 20 dB (ratio 0.1) of the file's peak: where a sound's attack really is. */
export function attackSample(L: Float32Array, R: Float32Array, SR: number, ratio = 0.1) {
  let peak = 0;
  for (let i = 0; i < L.length; i++) peak = Math.max(peak, Math.abs(L[i]), Math.abs(R[i]));
  const win = Math.round(0.005 * SR);
  for (let w = 0; w < L.length; w += win) {
    for (let i = w; i < Math.min(L.length, w + win); i++) {
      if (Math.max(Math.abs(L[i]), Math.abs(R[i])) >= peak * ratio) return w;
    }
  }
  return 0;
}

/** `opts.trackFile` swaps in another fitted track and `opts.rawOnly` writes just a raw mix to
 * `opts.rawWav` (no stems, no telemetry): `launch audition` renders each take as it would ship. */
export function synthesizeProjectAudio(projectDir: string, opts: { trackFile?: string; rawOnly?: boolean; rawWav?: string } = {}) {
  const dir = resolve(projectDir);
  const resolved = JSON.parse(readFileSync(join(dir, 'cues.resolved.json'), 'utf8'));

  const SR: number = resolved.sampleRate;
  const FPS: number = resolved.fps;
  const SPF: number = resolved.samplesPerFrame;
  const totalFrames: number = resolved.totalFrames;
  const N = totalFrames * SPF;
  const BPM: number = resolved.bpm;
  const BEAT_SEC = 60 / BPM;
  const rnd = mulberry32(resolved.seed ?? 7);
  const P = paletteFor(resolved.score?.style);
  const resolvePath = (f: string) => (isAbsolute(f) ? f : join(dir, f));

  // Precomputed deterministic white/pink noise pool (4 seconds)
  const noisePool = new Float32Array(SR * 4);
  {
    const nr = mulberry32((resolved.seed ?? 7) ^ 0x51a7c3d1);
    for (let i = 0; i < noisePool.length; i++) noisePool[i] = nr() * 2 - 1;
  }

  const drums = new StereoStem(N, SR);
  const kickOnly = new Float32Array(N);
  const snareOnly = new Float32Array(N);
  const bass = new StereoStem(N, SR);
  const music = new StereoStem(N, SR);
  const motifOnly = new Float32Array(N);
  const foley = new StereoStem(N, SR);
  const atmo = new StereoStem(N, SR);
  const voice = new StereoStem(N, SR);
  // A finished track is already mixed and mastered: it skips palette tape, room and kick pumping
  const trackBus = new StereoStem(N, SR);
  // Telemetry-only taps from a recorded track (never mixed, never drive the sidechain)
  const telKickExtra = new Float32Array(N);
  const telMotifExtra = new Float32Array(N);

  // ---------- studio instruments ----------
  function addKick(sample: number, gain = 0.88, punch = 1.0) {
    let phase = 0;
    const K = P.kick;
    drums.putSample(sample, Math.max(0.34, K.decay * 3.4), (tt, i) => {
      const f = K.lo + (K.hi * punch - K.lo) * Math.exp(-tt / K.sweep);
      phase += (2 * Math.PI * f) / SR;
      const body = Math.sin(phase) * Math.exp(-tt / K.decay);
      // Warm harmonic saturation so kick punches through iPhone speakers
      const sat = Math.tanh(body * K.sat) * 0.78;
      // Crisp 4ms beater transient click
      const click =
        (Math.sin(2 * Math.PI * 1950 * tt) * 0.4 + noisePool[(i * 7) % noisePool.length] * 0.6) *
        Math.exp(-tt / 0.0038) *
        K.click *
        punch;
      const v = (sat + click) * gain;
      const idx = sample + i;
      if (idx >= 0 && idx < N) kickOnly[idx] += v;
      return [v, v];
    });
  }

  function addSnare(sample: number, gain = 0.42, brush = false) {
    let lp = 0, hp = 0;
    const dur = brush ? 0.24 : 0.2;
    drums.putSample(sample, dur, (tt, i) => {
      const n = noisePool[(i * 13 + 71) % noisePool.length];
      lp += (brush ? 0.28 : 0.45) * (n - lp);
      hp += 0.08 * (lp - hp);
      const bp = lp - hp;
      const mode1 = Math.sin(2 * Math.PI * 185 * tt) * Math.exp(-tt / 0.042);
      const mode2 = Math.sin(2 * Math.PI * 338 * tt) * Math.exp(-tt / 0.028);
      const body = (mode1 * 0.65 + mode2 * 0.35) * (brush ? 0.35 : 0.75);
      const snapEnv = brush
        ? (tt < 0.015 ? tt / 0.015 : Math.exp(-(tt - 0.015) / 0.085))
        : Math.exp(-tt / 0.068);
      const crack = bp * snapEnv * (brush ? 1.15 : 1.45);
      const v = (body + crack) * gain;
      const idx = sample + i;
      if (idx >= 0 && idx < N) snareOnly[idx] += v;
      return pan2(v, -0.08);
    });
  }

  function addHat(sample: number, gain = 0.16, open = false, pan = 0.28) {
    if (P.hat.tone === 'shaker') return addShaker(sample, gain * P.hat.gainMul, pan);
    gain *= P.hat.gainMul;
    const ratios = [205.3, 304.4, 369.6, 522.7, 540.0, 800.0];
    let hp1 = 0, hp2 = 0;
    const decay = (open ? 0.13 : 0.028) * P.hat.decayMul;
    drums.putSample(sample, decay * 5.5, (tt, i) => {
      let sq = 0;
      for (let k = 0; k < ratios.length; k++) sq += ((ratios[k] * tt) % 1) < 0.5 ? 1 : -1;
      const raw = (sq / 6) * 0.65 + noisePool[(i * 19) % noisePool.length] * 0.35;
      hp1 += 0.38 * (raw - hp1);
      const h1 = raw - hp1;
      hp2 += 0.38 * (h1 - hp2);
      const h2 = h1 - hp2;
      const v = h2 * Math.exp(-tt / decay) * gain;
      return pan2(v, pan);
    });
  }

  // ---------- palette drum voices ----------
  function addShaker(sample: number, gain = 0.16, pan = 0.28) {
    let hp = 0;
    drums.putSample(sample, 0.09, (tt, i) => {
      const n = noisePool[(i * 23 + 5) % noisePool.length];
      hp += 0.6 * (n - hp);
      const env = Math.min(1, tt / 0.008) * Math.exp(-Math.max(0, tt - 0.008) / 0.035);
      return pan2((n - hp) * env * gain * 1.3, pan);
    });
  }

  function addClap(sample: number, gain = 0.42) {
    let lp = 0, hp = 0;
    drums.putSample(sample, 0.26, (tt, i) => {
      const n = noisePool[(i * 29 + 11) % noisePool.length];
      lp += 0.5 * (n - lp);
      hp += 0.12 * (lp - hp);
      const bp = lp - hp;
      // Three hand slaps 10 ms apart, then the room
      const burst = [0, 0.011, 0.022].reduce((a, o) => a + (tt >= o ? Math.exp(-(tt - o) / 0.0045) : 0), 0);
      const env = tt < 0.03 ? burst * 0.6 : Math.exp(-(tt - 0.03) / 0.09);
      const v = bp * env * gain * 2.0;
      const idx = sample + i;
      if (idx >= 0 && idx < N) snareOnly[idx] += v;
      return pan2(v, 0.05);
    });
  }

  function addRim(sample: number, gain = 0.42) {
    drums.putSample(sample, 0.06, (tt, i) => {
      const tone = Math.sin(2 * Math.PI * 1720 * tt) * 0.6 + Math.sin(2 * Math.PI * 820 * tt) * 0.4;
      const v = (tone * Math.exp(-tt / 0.012) + noisePool[(i * 31) % noisePool.length] * Math.exp(-tt / 0.004) * 0.5) * gain;
      const idx = sample + i;
      if (idx >= 0 && idx < N) snareOnly[idx] += v;
      return pan2(v, -0.12);
    });
  }

  function addGated(sample: number, gain = 0.42) {
    // 80s gated snare: body + a dense noise room that stops dead at 240 ms
    let lp = 0;
    drums.putSample(sample, 0.25, (tt, i) => {
      const n = noisePool[(i * 37 + 3) % noisePool.length];
      lp += 0.55 * (n - lp);
      const body = Math.sin(2 * Math.PI * 200 * tt) * Math.exp(-tt / 0.05);
      const gate = tt < 0.23 ? 1 : Math.max(0, 1 - (tt - 0.23) / 0.012);
      const v = (body * 0.7 + lp * (0.55 + 0.45 * Math.exp(-tt / 0.02))) * gate * gain * 1.2;
      const idx = sample + i;
      if (idx >= 0 && idx < N) snareOnly[idx] += v;
      return pan2(v, 0);
    });
  }

  function addTom(sample: number, gain = 0.42) {
    let phase = 0;
    drums.putSample(sample, 0.6, (tt) => {
      const f = 72 + 60 * Math.exp(-tt / 0.06);
      phase += (2 * Math.PI * f) / SR;
      const v = Math.tanh(Math.sin(phase) * Math.exp(-tt / 0.22) * 1.6) * gain * 1.3;
      const idx = sample + Math.floor(tt * SR);
      if (idx >= 0 && idx < N) snareOnly[idx] += v;
      return pan2(v, -0.2);
    });
  }

  // The 2-and-4 hit, voiced by the palette (`snare` keeps each pattern's own brush choice)
  function addBackbeat(sample: number, gain: number, brush: boolean) {
    switch (P.backbeat) {
      case 'snare': return addSnare(sample, gain, brush);
      case 'brush': return addSnare(sample, gain, true);
      case 'clap': return addClap(sample, gain);
      case 'rim': return addRim(sample, gain);
      case 'gated': return addGated(sample, gain);
      case 'tom': return addTom(sample, gain);
    }
  }

  function addBassNote(sample: number, durSec: number, freq: number, gain = 0.42) {
    // TPT SVF low-pass filter on detuned saw + clean mono sub
    let ic1eq = 0, ic2eq = 0;
    const k = 0.9; // resonance damping
    bass.putSample(sample, durSec + 0.04, (tt) => {
      const att = Math.min(1, tt / 0.008);
      const rel = tt > durSec - 0.05 ? Math.max(0, 1 - (tt - (durSec - 0.05)) / 0.09) : 1;
      const sub = Math.sin(2 * Math.PI * freq * tt);
      const saw1 = 2 * ((freq * 0.9985 * tt) % 1) - 1;
      const saw2 = 2 * ((freq * 1.0015 * tt) % 1) - 1;
      const x = (saw1 + saw2) * 0.5;
      const cutHz = 140 + 780 * Math.exp(-tt / 0.11);
      const g = Math.tan((Math.PI * Math.min(cutHz, SR * 0.4)) / SR);
      const a1 = 1 / (1 + g * (g + k));
      const a2 = g * a1;
      const a3 = g * a2;
      const v3 = x - ic2eq;
      const v1 = a1 * ic1eq + a2 * v3;
      const v2 = ic2eq + a2 * ic1eq + a3 * v3;
      ic1eq = 2 * v1 - ic1eq;
      ic2eq = 2 * v2 - ic2eq;
      const out = Math.tanh((sub * 0.72 + v2 * 0.55) * 1.25) * att * rel * gain;
      return [out, out]; // strictly mono below 120 Hz
    });
  }

  function addPadChord(sample: number, durSec: number, midis: number[], gain = 0.15, dark = false) {
    const detunes = [-0.0042, -0.0018, 0.0, 0.0019, 0.0044];
    const freqs = midis.flatMap((m) => detunes.map((d) => midiToHz(m) * (1 + d)));
    let lpL = 0, lpR = 0;
    const alpha = dark ? 0.045 : 0.085;
    music.putSample(sample, durSec + 0.2, (tt) => {
      const a = Math.min(1, tt / Math.min(0.45, durSec * 0.22));
      const rel = tt > durSec - 0.35 ? Math.max(0, 1 - (tt - (durSec - 0.35)) / 0.55) : 1;
      let sumL = 0, sumR = 0;
      for (let k = 0; k < freqs.length; k++) {
        const f = freqs[k];
        const ph = (f * tt) % 1;
        const tri = 4 * Math.abs(ph - 0.5) - 1;
        const saw = 2 * ph - 1;
        const s = tri * 0.65 + saw * 0.35;
        if (k % 2 === 0) sumL += s;
        else sumR += s;
      }
      sumL /= freqs.length * 0.5;
      sumR /= freqs.length * 0.5;
      lpL += alpha * (sumL - lpL);
      lpR += alpha * (sumR - lpR);
      // Mid/Side stereo spread
      const mid = (lpL + lpR) * 0.5;
      const side = (lpL - lpR) * 0.85;
      const env = a * rel * gain * 2.1;
      return [(mid + side) * env, (mid - side) * env];
    });
  }

  function addRhodes(sample: number, durSec: number, freq: number, gain = 0.24, pan = 0) {
    music.putSample(sample, durSec + 0.15, (tt) => {
      const env = Math.min(1, tt / 0.004) * Math.exp(-tt / Math.max(0.25, durSec * 0.55));
      const tine = Math.sin(2 * Math.PI * freq * 3.0 * tt) * Math.exp(-tt / 0.055) * 1.4;
      const mod = Math.sin(2 * Math.PI * freq * 2.0 * tt) * Math.exp(-tt / 0.22) * 1.1 + tine;
      const v = Math.sin(2 * Math.PI * freq * tt + mod) * env * gain;
      const idx = sample + Math.floor(tt * SR);
      if (idx >= 0 && idx < N) motifOnly[idx] += v;
      return pan2(v, pan);
    });
  }

  function addBell(sample: number, durSec: number, freq: number, gain = 0.24, pan = 0) {
    music.putSample(sample, durSec + 0.2, (tt) => {
      const att = Math.min(1, tt / 0.0025);
      const env = att * Math.exp(-tt / Math.max(0.28, durSec * 0.42));
      const mod = Math.sin(2 * Math.PI * freq * 2.005 * tt) * Math.exp(-tt / 0.18) * 2.4;
      const over = Math.sin(2 * Math.PI * freq * 3.01 * tt) * Math.exp(-tt / 0.09) * 0.22;
      const v = (Math.sin(2 * Math.PI * freq * tt + mod) * 0.85 + over) * env * gain;
      const idx = sample + Math.floor(tt * SR);
      if (idx >= 0 && idx < N) motifOnly[idx] += v;
      return pan2(v, pan);
    });
  }

  function addPluck(sample: number, durSec: number, freq: number, gain = 0.28, pan = 0) {
    // Karplus-Strong physical string
    const period = Math.max(8, Math.round(SR / freq));
    const ring = new Float32Array(period);
    const pr = mulberry32((sample ^ Math.round(freq * 100)) >>> 0);
    for (let k = 0; k < period; k++) ring[k] = pr() * 2 - 1;
    let idx = 0;
    const damp = 0.992;
    music.putSample(sample, durSec, (tt, i) => {
      const next = (idx + 1) % period;
      const out = ring[idx];
      ring[idx] = 0.5 * (ring[idx] + ring[next]) * damp;
      idx = next;
      const rel = tt > durSec - 0.08 ? Math.max(0, 1 - (tt - (durSec - 0.08)) / 0.08) : 1;
      const v = out * rel * gain * 0.72;
      const sIdx = sample + i;
      if (sIdx >= 0 && sIdx < N) motifOnly[sIdx] += v;
      return pan2(v, pan);
    });
  }

  // ---------- palette instruments ----------
  function tapMotif(sample: number, i: number, v: number) {
    const idx = sample + i;
    if (idx >= 0 && idx < N) motifOnly[idx] += v;
  }

  function addFeltPiano(sample: number, durSec: number, freq: number, gain = 0.24, pan = 0) {
    // Stiff-string partials (slight inharmonicity), soft felt attack, highs die first
    const B = 0.0004;
    const parts = [1, 2, 3, 4, 5, 6, 7].map((n) => ({
      f: n * freq * Math.sqrt(1 + B * n * n),
      a: 1 / Math.pow(n, 1.5),
      d: Math.max(0.12, (durSec * 0.9 + 0.6) / Math.pow(n, 0.8)),
    }));
    const norm = parts.reduce((a, q) => a + q.a, 0);
    music.putSample(sample, durSec + 0.6, (tt, i) => {
      const att = Math.min(1, tt / 0.006);
      const rel = tt > durSec ? Math.exp(-(tt - durSec) / 0.12) : 1;
      let v = 0;
      for (const q of parts) v += Math.sin(2 * Math.PI * q.f * tt) * q.a * Math.exp(-tt / q.d);
      const thump = Math.sin(2 * Math.PI * freq * 0.5 * tt) * Math.exp(-tt / 0.03) * 0.15;
      const out = ((v / norm) + thump) * att * rel * gain;
      tapMotif(sample, i, out);
      return pan2(out, pan);
    });
  }

  function addMarimba(sample: number, durSec: number, freq: number, gain = 0.26, pan = 0) {
    const modes = [
      { r: 1, a: 1, d: 0.42 },
      { r: 3.93, a: 0.32, d: 0.09 },
      { r: 9.2, a: 0.12, d: 0.025 },
    ];
    music.putSample(sample, Math.min(1.4, durSec + 0.5), (tt, i) => {
      const att = Math.min(1, tt / 0.0015);
      let v = 0;
      for (const m of modes) v += Math.sin(2 * Math.PI * freq * m.r * tt) * m.a * Math.exp(-tt / m.d);
      const click = noisePool[(i * 41) % noisePool.length] * Math.exp(-tt / 0.0015) * 0.2;
      const out = (v * 0.7 + click) * att * gain;
      tapMotif(sample, i, out);
      return pan2(out, pan);
    });
  }

  function addGlass(sample: number, durSec: number, freq: number, gain = 0.22, pan = 0) {
    // Bright FM bell with a long shimmering tail (inharmonic 3.5 ratio)
    music.putSample(sample, durSec + 1.2, (tt, i) => {
      const att = Math.min(1, tt / 0.002);
      const env = att * Math.exp(-tt / Math.max(0.6, durSec * 0.9));
      const mod = Math.sin(2 * Math.PI * freq * 3.5 * tt) * Math.exp(-tt / 0.4) * 1.6;
      const shimmer = Math.sin(2 * Math.PI * freq * 2.002 * tt) * 0.18;
      const out = (Math.sin(2 * Math.PI * freq * tt + mod) * 0.8 + shimmer) * env * gain;
      tapMotif(sample, i, out);
      return pan2(out, pan);
    });
  }

  // Detuned saw ensemble through a one-pole filter. `attack` sets pad vs stab vs lead.
  function addSawVoice(sample: number, durSec: number, freqs: number[], gain: number, opts: {
    detune: number[]; attack: number; release: number; cutoff: number; vibrato?: number; motif?: boolean; pan?: number;
  }) {
    const oscs = freqs.flatMap((f) => opts.detune.map((d, k) => ({ f: f * (1 + d), side: k % 2 === 0 ? -1 : 1, ph: (k * 0.137) % 1, acc: 0 })));
    const alpha = 1 - Math.exp((-2 * Math.PI * opts.cutoff) / SR);
    let lpL = 0, lpR = 0, lp2L = 0, lp2R = 0;
    const norm = 1 / Math.sqrt(oscs.length);
    // PolyBLEP: smooths each saw's reset so high notes don't alias into noise
    const blep = (ph: number, dt: number) =>
      ph < dt ? ((ph /= dt), ph + ph - ph * ph - 1) : ph > 1 - dt ? ((ph = (ph - 1) / dt), ph * ph + ph + ph + 1) : 0;
    music.putSample(sample, durSec + opts.release + 0.05, (tt, i) => {
      const vib = opts.vibrato ? 1 + opts.vibrato * Math.sin(2 * Math.PI * 5.2 * tt) * Math.min(1, tt / 0.6) : 1;
      let l = 0, r = 0;
      for (const o of oscs) {
        const f = o.f * vib;
        // Accumulate phase so vibrato bends pitch instead of drifting it with elapsed time
        o.acc = (o.acc + f / SR) % 1;
        const ph = (o.acc + o.ph) % 1;
        const v = 2 * ph - 1 - blep(ph, f / SR);
        if (o.side < 0) l += v; else r += v;
      }
      lpL += alpha * (l * norm - lpL);
      lpR += alpha * (r * norm - lpR);
      lp2L += alpha * (lpL - lp2L);
      lp2R += alpha * (lpR - lp2R);
      const att = Math.min(1, tt / opts.attack);
      const rel = tt > durSec ? Math.max(0, 1 - (tt - durSec) / opts.release) : 1;
      const env = att * rel * gain;
      const mid = (lp2L + lp2R) * 0.5, side = (lp2L - lp2R) * 0.6;
      const L = (mid + side) * env, R = (mid - side) * env;
      if (opts.motif) tapMotif(sample, i, (L + R) * 0.5);
      return opts.pan ? pan2((L + R) * 0.5, opts.pan) : [L, R];
    });
  }

  const SUPERSAW = [-0.011, -0.006, -0.002, 0, 0.002, 0.006, 0.011];
  const ENSEMBLE = [-0.004, 0, 0.004];

  function addChord(sample: number, durSec: number, midis: number[], gain: number, instrument: string) {
    const freqs = midis.map(midiToHz);
    switch (instrument) {
      case 'ep':
        for (let k = 0; k < midis.length; k++) addRhodes(sample + k * 480, durSec, freqs[k], gain / Math.sqrt(midis.length), (k - 1.5) * 0.2);
        return;
      case 'felt-piano':
        for (let k = 0; k < midis.length; k++) addFeltPiano(sample + k * 240, durSec, freqs[k], gain * 1.3 / Math.sqrt(midis.length), (k - 1.5) * 0.18);
        return;
      case 'strings':
        return addSawVoice(sample, durSec, freqs, gain * 1.1, { detune: ENSEMBLE, attack: Math.min(0.6, durSec * 0.3), release: 0.6, cutoff: 1800, vibrato: 0.0025 });
      case 'supersaw':
        return addSawVoice(sample, durSec, freqs, gain * 0.9, { detune: SUPERSAW, attack: 0.012, release: 0.18, cutoff: 3200 });
      case 'analog-pad':
        // Slow, dark, wide: the held 80s pad (supersaw is the bright pop stab)
        return addSawVoice(sample, durSec, freqs, gain, { detune: [-0.007, -0.002, 0.003, 0.008], attack: Math.min(0.45, durSec * 0.3), release: 0.7, cutoff: 1100, vibrato: 0.0015 });
      case 'dark-pad':
        return addPadChord(sample, durSec, midis, gain, true);
      case 'pad':
        return addPadChord(sample, durSec, midis, gain, false);
      default:
        throw new Error(`Unknown chord instrument "${instrument}" (pad, dark-pad, analog-pad, ep, felt-piano, strings, supersaw)`);
    }
  }

  function addLead(sample: number, durSec: number, midi: number, gain: number, pan: number, instrument: string) {
    const hz = midiToHz(midi);
    switch (instrument) {
      case 'pluck': return addPluck(sample, durSec, hz, gain, pan);
      case 'ep': return addRhodes(sample, durSec, hz, gain, pan);
      case 'bell': return addBell(sample, durSec, hz, gain, pan);
      case 'felt-piano': return addFeltPiano(sample, durSec, hz, gain, pan);
      case 'marimba': return addMarimba(sample, durSec, hz, gain, pan);
      case 'glass': return addGlass(sample, durSec, hz, gain, pan);
      case 'strings': return addSawVoice(sample, durSec, [hz], gain * 0.8, { detune: ENSEMBLE, attack: 0.08, release: 0.25, cutoff: 2600, vibrato: 0.003, motif: true, pan });
      case 'supersaw': return addSawVoice(sample, durSec, [hz], gain * 0.7, { detune: SUPERSAW.slice(1, 6), attack: 0.006, release: 0.12, cutoff: 4200, motif: true, pan });
      default:
        throw new Error(`Unknown melody instrument "${instrument}" (bell, pluck, ep, felt-piano, marimba, glass, strings, supersaw)`);
    }
  }

  function addBass(sample: number, durSec: number, freq: number, gain: number, kind: string) {
    if (kind === 'saw') return addBassNote(sample, durSec, freq, gain);
    if (kind === 'pluck') {
      // Karplus-Strong at bass pitch, darker damping
      const period = Math.max(8, Math.round(SR / freq));
      const ring = new Float32Array(period);
      const pr = mulberry32((sample ^ Math.round(freq * 100)) >>> 0);
      for (let k = 0; k < period; k++) ring[k] = pr() * 2 - 1;
      // A thumb, not a pick: smooth the excitation so the note starts round, without a full-band click
      for (let pass = 0; pass < 4; pass++) {
        let prev = ring[period - 1];
        for (let k = 0; k < period; k++) { const cur = ring[k]; ring[k] = 0.5 * (cur + prev); prev = cur; }
      }
      let idx = 0, plp = 0;
      return bass.putSample(sample, durSec + 0.05, (tt) => {
        const next = (idx + 1) % period;
        const out = ring[idx];
        ring[idx] = 0.5 * (ring[idx] + ring[next]) * 0.996;
        idx = next;
        const sub = Math.sin(2 * Math.PI * freq * tt) * Math.exp(-tt / 0.5) * 0.6;
        const rel = tt > durSec ? Math.max(0, 1 - (tt - durSec) / 0.05) : 1;
        // Round and woody, not fuzzy: a gentle low-pass on the string and almost no drive
        plp += 0.12 * (out - plp);
        const v = Math.tanh((plp * 0.8 + sub) * 0.85) * rel * gain;
        return [v, v];
      });
    }
    if (kind === 'sub' || kind === '808') {
      let phase = 0;
      const is808 = kind === '808';
      return bass.putSample(sample, durSec + (is808 ? 0.25 : 0.06), (tt) => {
        const f = is808 ? freq * (1 + 0.6 * Math.exp(-tt / 0.03)) : freq;
        phase += (2 * Math.PI * f) / SR;
        const att = Math.min(1, tt / (is808 ? 0.002 : 0.015));
        const body = is808 ? Math.exp(-tt / Math.max(0.35, durSec * 0.8)) : (tt > durSec ? Math.max(0, 1 - (tt - durSec) / 0.06) : 1);
        const v = (is808 ? Math.tanh(Math.sin(phase) * 2.2) * 0.8 : Math.sin(phase)) * att * body * gain;
        return [v, v];
      });
    }
    throw new Error(`Unknown bass instrument "${kind}" (saw, sub, 808, pluck)`);
  }

  // ---------- physical-modeled studio foley (sample-0 attack unless pre-roll) ----------
  function addFoley(
    sample: number,
    sfx: string,
    opts: { gain?: number; pan?: number; pitch?: number; durSec?: number; count?: number; stepFrames?: number; onsetMs?: number } = {},
  ) {
    const gain = opts.gain ?? 0.65;
    const pan = opts.pan ?? 0;
    const pitch = opts.pitch ?? 1.0;

    if (sfx === 'key.burst') {
      const count = opts.count ?? 6;
      const step = (opts.stepFrames ?? 4) * SPF;
      for (let k = 0; k < count; k++) {
        const jitter = Math.round((rnd() - 0.5) * SPF * 0.4);
        const pJit = 0.93 + rnd() * 0.14;
        const gJit = 0.85 + rnd() * 0.25;
        addFoley(sample + k * step + jitter, 'key.mech', {
          gain: gain * gJit,
          pan: pan + (rnd() - 0.5) * 0.35,
          pitch: pitch * pJit,
        });
      }
      return;
    }

    if (sfx === 'key.mech') {
      // Cherry MX tactile switch: crisp 2ms tactile leaf snap + 14ms keycap bottom-out thock
      let lp = 0;
      foley.putSample(sample, 0.085, (tt, i) => {
        const n = noisePool[(i * 11 + (sample % 997)) % noisePool.length];
        lp += 0.35 * (n - lp);
        const leaf = (n - lp) * Math.exp(-tt / 0.0026) * 0.9;
        const click = Math.sin(2 * Math.PI * 3650 * pitch * tt) * Math.exp(-tt / 0.0032) * 0.45;
        const bt = tt - 0.011;
        const thock =
          bt >= 0
            ? (Math.sin(2 * Math.PI * 460 * pitch * bt) * 0.7 + lp * 0.6) * Math.exp(-bt / 0.014) * 0.65
            : 0;
        return pan2((leaf + click + thock) * gain, pan);
      });
      return;
    }

    if (sfx === 'ui.click') {
      foley.putSample(sample, 0.055, (tt, i) => {
        const n = noisePool[(i * 7 + 19) % noisePool.length];
        const snap = n * Math.exp(-tt / 0.0022) * 0.7;
        const ping = Math.sin(2 * Math.PI * 2400 * pitch * tt) * Math.exp(-tt / 0.0075) * 0.65;
        const body = Math.sin(2 * Math.PI * 620 * pitch * tt) * Math.exp(-tt / 0.014) * 0.4;
        return pan2((snap + ping + body) * gain, pan);
      });
      return;
    }

    if (sfx === 'ui.switch') {
      // Metallic toggle click (double transient like a precision switch)
      foley.putSample(sample, 0.09, (tt, i) => {
        const n = noisePool[(i * 5 + 31) % noisePool.length];
        const c1 = (Math.sin(2 * Math.PI * 3100 * pitch * tt) * 0.6 + n * 0.6) * Math.exp(-tt / 0.0035);
        const t2 = tt - 0.016;
        const c2 =
          t2 >= 0
            ? (Math.sin(2 * Math.PI * 1450 * pitch * t2) * 0.75 + n * 0.35) * Math.exp(-t2 / 0.014) * 0.85
            : 0;
        return pan2((c1 + c2) * gain, pan);
      });
      return;
    }

    if (sfx === 'ui.pop') {
      foley.putSample(sample, 0.09, (tt) => {
        const f = (380 + 520 * Math.exp(-tt / 0.012)) * pitch;
        const v = Math.sin(2 * Math.PI * f * tt) * Math.exp(-tt / 0.022) * gain;
        return pan2(v, pan);
      });
      return;
    }

    if (sfx === 'whoosh.short' || sfx === 'whoosh.long') {
      const dur = opts.durSec ?? (sfx === 'whoosh.long' ? 0.55 : 0.26);
      const onsetMs = opts.onsetMs ?? dur * 500;
      const start = sample - Math.round((onsetMs / 1000) * SR);
      let lp = 0, hp = 0;
      foley.putSample(start, dur, (tt, i) => {
        const p = Math.min(1, tt / dur);
        const env = Math.pow(Math.sin(Math.PI * p), 1.6);
        const cut = 0.04 + 0.35 * Math.sin(Math.PI * p);
        const n = noisePool[(i * 9 + 53) % noisePool.length];
        lp += cut * (n - lp);
        hp += 0.025 * (lp - hp);
        return pan2((lp - hp) * 2.1 * env * gain, pan + (p - 0.5) * 0.6);
      });
      return;
    }

    if (sfx === 'riser') {
      const dur = opts.durSec ?? 1.0;
      // Lands cleanly right AT `sample` (lead-in before the drop)
      const start = sample - Math.round(dur * SR);
      let lp = 0;
      foley.putSample(start, dur, (tt, i) => {
        const p = Math.min(1, tt / dur);
        const env = Math.pow(p, 2.2) * (tt > dur - 0.015 ? Math.max(0, (dur - tt) / 0.015) : 1);
        const n = noisePool[(i * 17 + 11) % noisePool.length];
        lp += (0.03 + 0.42 * p * p) * (n - lp);
        const tone = Math.sin(2 * Math.PI * (140 + 720 * p * p) * tt) * 0.3;
        return pan2((lp * 1.4 + tone) * env * gain, pan);
      });
      return;
    }

    if (sfx === 'sub.drop' || sfx === 'impact.boom') {
      let phase = 0;
      const dur = sfx === 'sub.drop' ? 0.85 : 0.55;
      foley.putSample(sample, dur, (tt, i) => {
        const f = (sfx === 'sub.drop' ? 36 + 96 * Math.exp(-tt / 0.09) : 48 + 150 * Math.exp(-tt / 0.025)) * pitch;
        phase += (2 * Math.PI * f) / SR;
        const sub = Math.tanh(Math.sin(phase) * 1.8) * Math.exp(-tt / (sfx === 'sub.drop' ? 0.34 : 0.16));
        const crack = noisePool[(i * 3) % noisePool.length] * Math.exp(-tt / 0.018) * 0.52;
        const v = (sub * 0.85 + crack) * gain;
        return [v, v];
      });
      return;
    }

    if (sfx === 'alert.error') {
      // Crisp forensic double-pulse warning (minor second tension + sharp transient)
      foley.putSample(sample, 0.34, (tt, i) => {
        const snap = noisePool[(i * 7) % noisePool.length] * Math.exp(-tt / 0.008) * 0.45;
        const t1 = (Math.sin(2 * Math.PI * 520 * tt) + 0.6 * Math.sin(2 * Math.PI * 554 * tt)) * Math.exp(-tt / 0.09);
        const b = tt - 0.085;
        const t2 = b >= 0 ? (Math.sin(2 * Math.PI * 392 * b) + 0.5 * Math.sin(2 * Math.PI * 415 * b)) * Math.exp(-b / 0.11) : 0;
        return pan2((snap + t1 * 0.55 + t2 * 0.65) * gain, pan);
      });
      return;
    }

    if (sfx === 'confirm.chime') {
      // Emerald verified chord shimmer (bright resonant fifth + ninth)
      const freqs = [523.25, 783.99, 1046.5, 1174.66].map((f) => f * pitch);
      foley.putSample(sample, 0.72, (tt, i) => {
        const click = noisePool[(i * 5) % noisePool.length] * Math.exp(-tt / 0.004) * 0.25;
        let ch = 0;
        for (let k = 0; k < freqs.length; k++) {
          const dt = tt - k * 0.018;
          if (dt >= 0) ch += Math.sin(2 * Math.PI * freqs[k] * dt) * Math.exp(-dt / (0.28 + k * 0.04)) * 0.3;
        }
        return pan2((click + ch) * gain, pan);
      });
      return;
    }

    if (sfx === 'pencil.touch') {
      foley.putSample(sample, 0.11, (tt, i) => {
        const n = noisePool[(i * 7 + 5) % noisePool.length];
        const tap = Math.sin(2 * Math.PI * 1650 * pitch * tt) * Math.exp(-tt / 0.018) * 0.55;
        const gr = n * Math.exp(-tt / 0.009) * 0.75;
        return pan2((tap + gr) * gain, pan);
      });
      return;
    }

    if (sfx === 'pencil.stroke') {
      const dur = opts.durSec ?? 1.2;
      let lp = 0, hp = 0;
      foley.putSample(sample, dur, (tt, i) => {
        const p = Math.min(1, tt / dur);
        // Matches easeOut stroke velocity: crisp touch -> fast sweep -> gentle lift
        const vel = Math.pow(1 - p, 0.65) * Math.min(1, tt / 0.025);
        const grain = 0.68 + 0.32 * Math.sin(2 * Math.PI * (34 + 12 * p) * tt);
        const n = noisePool[(i * 7 + 13) % noisePool.length];
        lp += 0.24 * (n - lp);
        hp += 0.06 * (lp - hp);
        return pan2((lp - hp) * 2.6 * vel * grain * gain, pan + (p - 0.5) * 0.4);
      });
      return;
    }

    if (sfx === 'flint') {
      foley.putSample(sample, 0.22, (tt, i) => {
        const n = noisePool[(i * 3) % noisePool.length];
        const spark = (Math.sin(2 * Math.PI * 3800 * tt) * 0.5 + n * 0.9) * Math.exp(-tt / 0.014);
        const whoosh = n * Math.exp(-Math.max(0, tt - 0.01) / 0.055) * 0.45;
        return pan2((spark + whoosh) * gain, pan);
      });
      return;
    }

    if (sfx === 'wood.creak') {
      const dur = opts.durSec ?? 0.42;
      foley.putSample(sample, dur, (tt, i) => {
        const p = tt / dur;
        const f = 155 + Math.sin(p * Math.PI) * 85;
        const click = noisePool[(i * 11) % noisePool.length] * Math.exp(-tt / 0.006) * 0.55;
        const body = Math.sin(2 * Math.PI * f * tt + 1.8 * Math.sin(2 * Math.PI * 14 * tt)) * Math.sin(Math.PI * p) * 0.55;
        return pan2((click + body) * gain, pan);
      });
      return;
    }

    if (sfx === 'bulb.hum') {
      const dur = opts.durSec ?? 0.52;
      foley.putSample(sample, dur, (tt, i) => {
        const click = noisePool[(i * 5) % noisePool.length] * Math.exp(-tt / 0.005) * 0.65;
        const p = tt / dur;
        const env = Math.min(1, tt / 0.02) * Math.exp(-Math.max(0, tt - 0.06) / 0.22);
        let h = 0;
        for (let k = 1; k <= 4; k++) h += Math.sin(2 * Math.PI * 180 * k * tt) / (k * k);
        return pan2((click + h * env * 0.65) * gain, pan);
      });
      return;
    }

    if (sfx === 'glass.shatter') {
      // Exact sample-0 fracture crack + seeded crystalline shards scattering
      foley.putSample(sample, 0.45, (tt, i) => {
        const n = noisePool[(i * 9 + 7) % noisePool.length];
        const crack = n * Math.exp(-tt / 0.012) * 1.1;
        const ring =
          (Math.sin(2 * Math.PI * 2950 * tt) * 0.5 + Math.sin(2 * Math.PI * 4420 * tt) * 0.4) *
          Math.exp(-tt / 0.065);
        return pan2((crack + ring) * gain, pan);
      });
      for (let k = 0; k < 7; k++) {
        const dt = Math.round((0.025 + k * 0.038 + rnd() * 0.015) * SR);
        const f = 2200 + rnd() * 2400;
        const p = (rnd() - 0.5) * 1.3;
        foley.putSample(sample + dt, 0.14, (tt, i) => {
          const v =
            (Math.sin(2 * Math.PI * f * tt) * 0.65 + noisePool[(i * 5) % noisePool.length] * 0.35) *
            Math.exp(-tt / 0.026) *
            gain *
            0.32;
          return pan2(v, p);
        });
      }
      return;
    }

    if (sfx === 'ember.ping') {
      addBell(sample, 1.0, 1318.5 * pitch, gain * 0.4, pan);
      foley.putSample(sample, 0.12, (tt) => pan2(Math.sin(2 * Math.PI * 1318.5 * pitch * tt) * Math.exp(-tt / 0.03) * gain * 0.35, pan));
      return;
    }

    throw new Error(`Unknown audio.sfx "${sfx}" — check references/av-lock.md for valid SFX names`);
  }

  // ---------- 1. Subtle room tone / atmosphere ----------
  const roomToneGain = resolved.score?.roomTone ?? 0.008;
  if (roomToneGain > 0) {
    let lp = 0;
    atmo.putSample(0, resolved.durationSec, (_tt, i) => {
      const n = noisePool[(i * 17) % noisePool.length];
      lp += 0.022 * (n - lp);
      const v = lp * 3.0 * roomToneGain;
      return [v, v];
    });
  }

  // Parts muted under a fitted track (`score.mute`) stay in the sheet for Cue.* but don't sound
  const muted = new Set<string>(resolved.score?.mute ?? []);
  if (opts.trackFile) for (const k of ['sections', 'chords', 'bassline', 'melody']) muted.add(k); // auditioning a track: it replaces the score

  // ---------- 2. Score sections (drums) ----------
  const beatFrames = BEAT_SEC * FPS;
  const BPB: number = resolved.beatsPerBar ?? 4;
  const offsetFrames = (resolved.offsetSec ?? 0) * FPS;
  // Off-beat position: half a beat, pushed later by the palette's swing
  const offSamples = Math.round((0.5 + P.swing * 0.5) * beatFrames) * SPF;
  // The last sixteenth moves with the swing so it never flams against the swung off-beat
  const lateSixteenth = Math.round((0.75 + P.swing * 0.25) * beatFrames) * SPF;
  for (const sec of muted.has('sections') ? [] : resolved.score?.sections ?? []) {
    const g = sec.gain ?? 1.0;
    if (sec.drums === 'none') continue;
    const startBeat = Math.round((sec.fromFrame - offsetFrames) / beatFrames);
    const endBeat = Math.round((sec.toFrame - offsetFrames) / beatFrames);
    for (let b = startBeat; b < endBeat; b++) {
      const f = Math.round(offsetFrames + b * beatFrames);
      if (f < sec.fromFrame || f >= sec.toFrame) continue;
      const sample = f * SPF;
      const inBar = ((b % BPB) + BPB) % BPB;

      if (sec.drums === 'heartbeat') {
        const ramp = (f - sec.fromFrame) / Math.max(1, sec.toFrame - sec.fromFrame);
        addKick(sample, (0.34 + 0.24 * ramp) * g, 0.72);
      } else if (sec.drums === 'half') {
        if (inBar === 0 || inBar === 2) addKick(sample, 0.76 * g, 0.95);
        addHat(sample + offSamples, 0.13 * g, false, 0.25);
        if (inBar === 2) addBackbeat(sample, 0.3 * g, true);
      } else if (sec.drums === 'groove') {
        addKick(sample, 0.85 * g, 1.0);
        addHat(sample + offSamples, 0.17 * g, false, 0.3);
        if (inBar === 1 || inBar === 3) addBackbeat(sample, 0.36 * g, true);
      } else if (sec.drums === 'drive') {
        addKick(sample, 0.9 * g, 1.12);
        addHat(sample, 0.11 * g, false, -0.25);
        addHat(sample + offSamples, 0.19 * g, inBar === 3, 0.32);
        if (inBar === 1 || inBar === 3) addBackbeat(sample, 0.44 * g, false);
        // Syncopated 16th ghost kick before bar turnaround
        if (inBar === 3) addKick(sample + lateSixteenth, 0.52 * g, 0.85);
      } else if (sec.drums === 'four') {
        // Four on the floor: kick every beat, open off-beat hat, backbeat on 2 and 4
        addKick(sample, 0.88 * g, 1.05);
        addHat(sample + offSamples, 0.2 * g, true, 0.3);
        if (inBar === 1 || inBar === 3) addBackbeat(sample, 0.42 * g, false);
      } else if (sec.drums === 'broken') {
        // Broken beat: kick on 1 and the and-of-2, backbeat on 2 and 4, sixteenth hats
        if (inBar === 0) addKick(sample, 0.86 * g, 1.0);
        if (inBar === 1) addKick(sample + offSamples, 0.7 * g, 0.9);
        if (inBar === 2 && b % 8 >= 4) addKick(sample + offSamples, 0.6 * g, 0.85);
        if (inBar === 1 || inBar === 3) addBackbeat(sample, 0.4 * g, false);
        for (let q = 0; q < 4; q++) {
          const at = q === 2 ? offSamples : q === 3 ? lateSixteenth : Math.round(q * 0.25 * beatFrames) * SPF;
          addHat(sample + at, (q % 2 ? 0.09 : 0.14) * g, false, q % 2 ? 0.35 : -0.2);
        }
      } else {
        throw new Error(`Unknown drums pattern "${sec.drums}" (none, heartbeat, half, groove, drive, four, broken)`);
      }
      // A fill into the next act: four rising backbeat hits across the section's last beat
      if (sec.fill && b === endBeat - 1) {
        for (let q = 0; q < 4; q++) addBackbeat(sample + Math.round(q * 0.25 * beatFrames) * SPF, (0.18 + 0.1 * q) * g, false);
      }
    }
  }

  // ---------- 3. Chords, bassline, melody (palette picks the instrument a note doesn't name) ----------
  for (const ch of muted.has('chords') ? [] : resolved.score?.chords ?? []) {
    addChord(ch.fromFrame * SPF, (ch.toFrame - ch.fromFrame) / FPS, ch.midi, ch.gain ?? 0.15, ch.instrument ?? P.pad);
  }
  for (const b of muted.has('bassline') ? [] : resolved.score?.bassline ?? []) {
    addBass(b.sample, b.durSec, midiToHz(b.midi), b.gain ?? 0.42, b.instrument ?? P.bass);
  }
  for (const m of muted.has('melody') ? [] : resolved.score?.melody ?? []) {
    addLead(m.sample, m.durSec, m.midi, m.gain ?? 0.24, m.pan ?? 0, m.instrument ?? P.lead);
  }

  // ---------- 3b. A recorded or generated music track (`score.track`, fitted by `launch track`) ----------
  const track = opts.trackFile ? { ...(resolved.score?.track ?? { gain: 0.8, startSec: 0, fadeOutSec: 0.6 }), file: opts.trackFile } : resolved.score?.track;
  if (track?.file) {
    const { L: tL, R: tR } = decodeAudio(resolvePath(track.file));
    const from = Math.round((track.startSec ?? 0) * SR);
    const g = track.gain ?? 1.0;
    const fadeN = Math.round((track.fadeOutSec ?? 0.5) * SR);
    let lo1 = 0, lo2 = 0, mid1 = 0, mid2 = 0, envFast = 0, envSlow = 0;
    const fastA = Math.exp(-1 / (0.012 * SR)), slowA = Math.exp(-1 / (0.15 * SR));
    for (let i = 0; i < N; i++) {
      const j = from + i;
      if (j >= tL.length) break;
      const fade = i > N - fadeN ? (N - i) / fadeN : 1;
      const l = tL[j] * g * fade, r = tR[j] * g * fade;
      trackBus.L[i] += l;
      trackBus.R[i] += r;
      // Telemetry taps: low-band onsets read as the track's kick (a rise over its recent level, so a
      // held sub doesn't pin it), the 300 Hz–3 kHz band as its melodic motif
      const m = 0.5 * (l + r);
      lo1 += 0.016 * (m - lo1);
      lo2 += 0.016 * (lo1 - lo2);
      const a = Math.abs(lo2);
      envFast = a > envFast ? a : envFast * fastA;
      envSlow = envFast > envSlow ? envSlow + (envFast - envSlow) * 0.002 : envSlow * slowA;
      telKickExtra[i] = Math.max(0, envFast - envSlow * 1.15) * 4;
      mid1 += 0.039 * (m - mid1); // ~300 Hz high-pass edge
      mid2 += 0.33 * (m - mid1 - mid2); // ~3 kHz low-pass
      telMotifExtra[i] = mid2 * 1.5;
    }
  }

  // ---------- 4. Cued events: built-in foley, audio files, voice lines (frame-locked) ----------
  const DURATIONAL_SFX = new Set(['pencil.stroke', 'riser', 'wood.creak', 'bulb.hum']);
  // Which file sample lands on the cue frame: an explicit `hitSec`, the attack (-20 dB), the main
  // hit of a build-up sound (`peak`: first window within 3 dB of the loudest), or the file start.
  function placeFile(ev: any, path: string, bus: StereoStem, opts: { align: 'attack' | 'peak' | 'start'; gain: number; pan: number; leadSec?: number; durSec?: number; loop?: boolean; gainKeys?: Array<[number, number]> }) {
    const dec = decodeAudio(path);
    let fL = dec.L, fR = dec.R;
    // Where the hit is in the file (the loop below starts with the file itself, so it's the same)
    const lead = opts.leadSec !== undefined ? Math.round(opts.leadSec * SR)
      : opts.align === 'attack' ? attackSample(fL, fR, SR)
      : opts.align === 'peak' ? attackSample(fL, fR, SR, 0.7)
      : 0;
    if (opts.loop && opts.durSec) {
      // A bed (rain, room, engine hum) loops to fill its duration after the hit, 50 ms crossfade per seam
      const want = lead + Math.round(opts.durSec * SR), xf = Math.min(Math.round(0.05 * SR), Math.floor(dec.L.length / 4));
      const step = dec.L.length - xf;
      fL = new Float32Array(want); fR = new Float32Array(want);
      for (let start = 0; start < want; start += step) {
        for (let k = 0; k < dec.L.length && start + k < want; k++) {
          const fin = start > 0 && k < xf ? k / xf : 1;
          const fout = k >= dec.L.length - xf ? (dec.L.length - k) / xf : 1;
          const w = Math.min(fin, start + step < want ? fout : 1);
          fL[start + k] += dec.L[k] * w; fR[start + k] += dec.R[k] * w;
        }
      }
    }
    // `durSec` is how long to keep AFTER the hit, so an aligned hit is never trimmed away
    const len = opts.durSec ? Math.min(fL.length, lead + Math.round(opts.durSec * SR)) : fL.length;
    const fadeN = opts.durSec ? Math.round(0.03 * SR) : 0;
    const gl = opts.gain * Math.min(1, 1 - opts.pan), gr = opts.gain * Math.min(1, 1 + opts.pan);
    const start = ev.sample - lead;
    // `gainKeys`: [[secondsFromCue, dB], ...] interpolated in dB — a bed that breathes, swells, fades
    const keys = (opts.gainKeys ?? []).slice().sort((a, b) => a[0] - b[0]);
    const keyGain = (rel: number) => {
      if (!keys.length) return 1;
      const t = rel / SR;
      if (t <= keys[0][0]) return Math.pow(10, keys[0][1] / 20);
      for (let q = 1; q < keys.length; q++) {
        if (t <= keys[q][0]) {
          const u = (t - keys[q - 1][0]) / Math.max(1e-6, keys[q][0] - keys[q - 1][0]);
          return Math.pow(10, (keys[q - 1][1] + (keys[q][1] - keys[q - 1][1]) * u) / 20);
        }
      }
      return Math.pow(10, keys[keys.length - 1][1] / 20);
    };
    for (let k = 0; k < len; k++) {
      const idx = start + k;
      if (idx < 0) continue;
      if (idx >= N) break;
      const f = (fadeN && k > len - fadeN ? (len - k) / fadeN : 1) * keyGain(k - lead);
      bus.L[idx] += fL[k] * gl * f;
      bus.R[idx] += fR[k] * gr * f;
    }
  }

  for (const ev of resolved.events ?? []) {
    const au = ev.audio;
    if (!au) continue;
    if (au.voice) {
      if (!ev.voiceFile) throw new Error(`Event "${ev.id}" has audio.voice but no generated take — run \`launch voice <dir>\``);
      placeFile(ev, resolvePath(ev.voiceFile), voice, { align: 'start', gain: au.gain ?? 1.0, pan: au.pan ?? 0, leadSec: ev.voiceLeadSec ?? 0 });
      continue;
    }
    // A composed hit plays on the score's own instruments, in the chord under the event, but it is
    // a cue: rendered into the score stems, then moved onto the foley stem (QA times it there, and
    // it still sounds over a fitted track)
    if (au.hit && au.hitMidi && au.hit !== 'drop') {
      const a0 = Math.max(0, ev.sample), a1 = Math.min(N, ev.sample + Math.round(1.6 * SR));
      const keep = [music.L.slice(a0, a1), music.R.slice(a0, a1), drums.L.slice(a0, a1), drums.R.slice(a0, a1)];
      if (au.hit === 'stab') {
        addChord(ev.sample, 0.32, au.hitMidi, (au.hitGain ?? 1) * 0.22, P.pad === 'strings' || P.pad === 'analog-pad' ? 'supersaw' : P.pad);
        addKick(ev.sample, 0.7, 1.0);
      } else if (au.hit === 'accent') {
        addLead(ev.sample, 0.7, Math.max(...au.hitMidi) + 12, (au.hitGain ?? 1) * 0.3, au.pan ?? 0, P.lead);
      }
      const stems = [music.L, music.R, drums.L, drums.R];
      for (let k = 0; k < 4; k++) {
        const dst = k % 2 === 0 ? foley.L : foley.R;
        for (let i = a0; i < a1; i++) { dst[i] += stems[k][i] - keep[k][i - a0]; stems[k][i] = keep[k][i - a0]; }
      }
    }
    if (au.file) {
      placeFile(ev, resolvePath(au.file), au.bus === 'voice' ? voice : foley, {
        align: au.align ?? 'attack', gain: au.gain ?? 0.8, pan: au.pan ?? 0, durSec: au.durSec ?? (au.loop && ev.durSec ? ev.durSec : undefined), leadSec: au.hitSec,
        loop: au.loop, gainKeys: au.gainKeys,
      });
      continue;
    }
    if (!au.sfx) continue;
    const inheritedDur = DURATIONAL_SFX.has(au.sfx) && ev.durSec > 0 ? ev.durSec : undefined;
    // `audio.tune`: move a tonal cue onto the chord sounding under it (nearest way, ≤ 6 semitones)
    let pitch = au.pitch;
    const baseHz = TONAL_SFX_HZ[au.sfx];
    if (typeof au.tunePc === 'number' && baseHz !== undefined) {
      // Exact: the nearest octave of the target pitch class to the cue's own sounding frequency
      const baseMidi = 69 + 12 * Math.log2(baseHz / 440);
      const target = au.tunePc + 12 * Math.ceil((baseMidi - 6 - au.tunePc) / 12); // within ±6 semitones
      pitch = (pitch ?? 1) * Math.pow(2, (target - baseMidi) / 12);
    }
    addFoley(ev.sample, au.sfx, {
      gain: au.gain,
      pan: au.pan,
      pitch,
      durSec: au.durSec ?? inheritedDur,
      count: au.count,
      stepFrames: au.stepFrames,
      onsetMs: au.onsetMs,
    });
  }

  // ---------- 4b. Tape (palette): wow & flutter on the tonal stems, softer top, hiss ----------
  if (P.tape > 0) {
    const depth = P.tape;
    for (const st of [music, bass]) {
      for (const ch of [st.L, st.R]) {
        const src = ch.slice();
        const base = 0.006 * SR;
        let lp = 0;
        for (let i = 0; i < N; i++) {
          const t = i / SR;
          const d = base + depth * SR * (0.0009 * Math.sin(2 * Math.PI * 0.55 * t) + 0.00012 * Math.sin(2 * Math.PI * 6.1 * t));
          const pos = i - d;
          const i0 = Math.floor(pos);
          const fr = pos - i0;
          const v = i0 >= 0 && i0 + 1 < N ? src[i0] * (1 - fr) + src[i0 + 1] * fr : 0;
          lp += (0.55 - 0.25 * depth) * (v - lp);
          ch[i] = lp;
        }
      }
    }
    // Vinyl crackle: sparse 1.5 ms ticks at seeded, irregular times (never a looping pattern)
    const crackle = new Float32Array(N);
    const cr = mulberry32(((resolved.seed ?? 7) ^ 0x9e3779b9) >>> 0);
    for (let at = Math.round(cr() * 0.4 * SR); at < N; at += Math.round((0.08 + cr() * 0.5) * SR)) {
      const amp = (0.3 + cr() * 0.7) * (cr() < 0.5 ? -1 : 1);
      for (let k = 0; k < 72 && at + k < N; k++) crackle[at + k] += amp * Math.exp(-k / 14) * noisePool[(at + k * 5) % noisePool.length];
    }
    let hp = 0;
    atmo.putSample(0, resolved.durationSec, (_tt, i) => {
      const n = noisePool[(i * 11 + 7) % noisePool.length];
      hp += 0.3 * (n - hp);
      const v = ((n - hp) * 0.006 + crackle[i] * 0.03) * depth;
      return [v, v * 0.92];
    });
  }

  // ---------- 4c. Score dynamics (`score.dynamics`): breaths and lifts on the whole score ----------
  // Each span sets the score's gain (dB) and optionally a low-pass on the tonal stems. Both ramps
  // sit INSIDE the span (60 ms in, 60 ms out), so the score is whole again on the span's last
  // frame: a breath that ends on the payoff never dulls the payoff's own attack. Foley and voice
  // stay untouched, so a breath lets the product's own sound carry.
  const RAMP = Math.round(0.06 * SR);
  const spanShape = (i: number, a: number, b: number) => {
    const r = Math.min(RAMP, Math.floor((b - a) / 2));
    return i < a || i >= b ? 0 : Math.min(1, (i - a) / Math.max(1, r), (b - i) / Math.max(1, r));
  };
  function dynamicsGain(): Float32Array | null {
    const spans = resolved.score?.dynamics ?? [];
    if (!spans.length) return null;
    const g = new Float32Array(N).fill(1);
    for (const d of spans) {
      const a = d.fromFrame * SPF, b = Math.min(N, d.toFrame * SPF);
      const target = Math.pow(10, (d.gainDb ?? 0) / 20);
      for (let i = Math.max(0, a); i < b; i++) g[i] *= 1 + (target - 1) * spanShape(i, a, b);
    }
    return g;
  }
  for (const d of resolved.score?.dynamics ?? []) {
    if (!d.lowpassHz) continue;
    const alpha = 1 - Math.exp((-2 * Math.PI * d.lowpassHz) / SR);
    const a = d.fromFrame * SPF, b = Math.min(N, d.toFrame * SPF);
    for (const st of [music, bass, trackBus]) {
      for (const ch of [st.L, st.R]) {
        let lp = ch[Math.max(0, a - 1)];
        for (let i = Math.max(0, a); i < b; i++) {
          lp += alpha * (ch[i] - lp);
          const k = spanShape(i, a, b); // crossfade dry -> filtered -> dry
          ch[i] = ch[i] * (1 - k) + lp * k;
        }
      }
    }
  }

  // ---------- 5. Reverb on music & light room on foley ----------
  applyFdnReverb(music.L, music.R, SR, resolved.score?.reverbMix ?? P.reverb.mix, P.reverb.rt60);
  applyFdnReverb(foley.L, foley.R, SR, 0.08, 0.28);

  // ---------- 6. Sidechain ducking (music ducks under kick + foley transients; everything under voice) ----------
  const scDepth = 1 - Math.pow(10, -(resolved.score?.sidechainDb ?? 4.5) / 20);
  const voiceDuck = 1 - Math.pow(10, -(resolved.score?.voiceDuckDb ?? 8) / 20);
  let kEnv = 0;
  let fEnv = 0;
  let vEnv = 0;
  const kRel = Math.exp(-1 / (0.095 * SR));
  const fRel = Math.exp(-1 / (0.055 * SR));
  const vAtt = Math.exp(-1 / (0.03 * SR));
  const vRel = Math.exp(-1 / (0.28 * SR));

  const voiceLook = Math.round(0.04 * SR);
  const dyn = dynamicsGain();
  if (dyn) {
    // Telemetry hears what the viewer hears: a breath quiets Tel.kick/snare/motif too
    for (let i = 0; i < N; i++) { kickOnly[i] *= dyn[i]; snareOnly[i] *= dyn[i]; motifOnly[i] *= dyn[i]; }
  }

  const mixL = new Float32Array(N);
  const mixR = new Float32Array(N);
  for (let i = 0; i < N; i++) {
    const ka = Math.abs(kickOnly[i]);
    kEnv = ka > kEnv ? ka : kEnv * kRel;
    const fa = Math.max(Math.abs(foley.L[i]), Math.abs(foley.R[i]));
    fEnv = fa > fEnv ? fa : fEnv * fRel;
    // 40 ms lookahead: the music starts dipping just before the first syllable, not after it
    const la = Math.min(N - 1, i + voiceLook);
    const va = Math.min(1, Math.max(Math.abs(voice.L[la]), Math.abs(voice.R[la])) * 4);
    vEnv = va > vEnv ? va + (vEnv - va) * vAtt : vEnv * vRel;
    const underVoice = 1 - Math.min(1, vEnv) * voiceDuck;

    const duckMusic = Math.max(0.38, 1 - Math.min(1, kEnv * 1.4) * scDepth - Math.min(1, fEnv * 0.9) * 0.22) * underVoice;
    const duckBass = Math.max(0.45, 1 - Math.min(1, kEnv * 1.35) * (scDepth * 0.85)) * underVoice;
    const duckDrums = 1 - (1 - underVoice) * 0.6;

    const g = dyn ? dyn[i] : 1;
    const l = (drums.L[i] * duckDrums + bass.L[i] * duckBass + music.L[i] * duckMusic + trackBus.L[i] * underVoice) * g + foley.L[i] + atmo.L[i] + voice.L[i];
    const r = (drums.R[i] * duckDrums + bass.R[i] * duckBass + music.R[i] * duckMusic + trackBus.R[i] * underVoice) * g + foley.R[i] + atmo.R[i] + voice.R[i];

    // Gentle end fade over final 0.22s so loop/tail never clicks
    const fadeSamples = Math.round(0.22 * SR);
    const tail = i > N - fadeSamples ? (N - i) / fadeSamples : 1;
    mixL[i] = Math.tanh(l * P.drive) * tail;
    mixR[i] = Math.tanh(r * P.drive) * tail;
  }

  // ---------- 7. Export exact 60fps per-frame telemetry from isolated stems ----------
  function computeEnv(arrL: Float32Array, arrR: Float32Array | null, decayFrames: number) {
    const raw = new Float32Array(totalFrames);
    let maxV = 1e-6;
    for (let f = 0; f < totalFrames; f++) {
      let sum = 0;
      const base = f * SPF;
      for (let j = 0; j < SPF; j++) {
        const v = arrR ? 0.5 * (Math.abs(arrL[base + j]) + Math.abs(arrR[base + j])) : Math.abs(arrL[base + j]);
        sum += v * v;
      }
      const rms = Math.sqrt(sum / SPF);
      raw[f] = rms;
      if (rms > maxV) maxV = rms;
    }
    const out: number[] = new Array(totalFrames);
    const decay = Math.exp(-1 / Math.max(1, decayFrames));
    let env = 0;
    for (let f = 0; f < totalFrames; f++) {
      const norm = raw[f] / maxV;
      env = norm > env ? norm : env * decay;
      out[f] = Number(Math.min(1, env).toFixed(4));
    }
    return out;
  }

  const telemetry = {
    fps: FPS,
    totalFrames,
    bpm: BPM,
    kick: computeEnv(track?.file ? kickOnly.map((v, i) => v + telKickExtra[i]) : kickOnly, null, 4.5),
    snare: computeEnv(snareOnly, null, 4.0),
    bass: computeEnv(dyn ? bass.L.map((v, i) => v * dyn[i]) : bass.L, dyn ? bass.R.map((v, i) => v * dyn[i]) : bass.R, 6.0),
    motif: computeEnv(track?.file ? motifOnly.map((v, i) => v + telMotifExtra[i]) : motifOnly, null, 7.0),
    voice: computeEnv(voice.L, voice.R, 4.0),
    foley: computeEnv(foley.L, foley.R, 3.5),
    rms: computeEnv(mixL, mixR, 5.0),
  };

  // ---------- 8. Write outputs ----------
  if (opts.rawOnly) {
    writeWav(opts.rawWav!, mixL, mixR, SR);
    return { rawWav: opts.rawWav!, telJson: '', telJs: '', durationSec: resolved.durationSec, targetLufs: resolved.masterTargetLufs ?? -13.5 };
  }
  const buildDir = join(dir, '.build');
  const stemsDir = join(buildDir, 'stems');
  const assetsDir = join(dir, 'assets');
  mkdirSync(stemsDir, { recursive: true });
  mkdirSync(assetsDir, { recursive: true });

  const rawWav = join(buildDir, 'raw.wav');
  writeWav(rawWav, mixL, mixR, SR);
  // Score stems are written as heard: after score.dynamics (QA reads breaths and lifts from them)
  const heard = (ch: Float32Array, extra?: Float32Array) => (dyn || extra ? ch.map((v, i) => (v + (extra ? extra[i] : 0)) * (dyn ? dyn[i] : 1)) : ch);
  writeWav(join(stemsDir, 'drums.wav'), heard(drums.L), heard(drums.R), SR);
  writeWav(join(stemsDir, 'bass.wav'), heard(bass.L), heard(bass.R), SR);
  writeWav(join(stemsDir, 'music.wav'), heard(music.L, track?.file ? trackBus.L : undefined), heard(music.R, track?.file ? trackBus.R : undefined), SR);
  writeWav(join(stemsDir, 'foley.wav'), foley.L, foley.R, SR);
  writeWav(join(stemsDir, 'voice.wav'), voice.L, voice.R, SR);

  const telJson = join(assetsDir, 'telemetry.json');
  const telJs = join(assetsDir, 'telemetry.js');
  writeFileSync(telJson, JSON.stringify(telemetry));
  writeFileSync(
    telJs,
    `/* Auto-generated per-frame audio telemetry from isolated stems. */\nwindow.TEL_DATA = ${JSON.stringify(telemetry)};\n`,
  );

  return { rawWav, telJson, telJs, durationSec: resolved.durationSec, targetLufs: resolved.masterTargetLufs ?? -13.5 };
}

if (import.meta.main) {
  const target = process.argv[2] ?? '.';
  const res = synthesizeProjectAudio(target);
  console.log(`synthesized ${res.rawWav} (${res.durationSec}s) + telemetry -> ${res.telJs}`);
}
