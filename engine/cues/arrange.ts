/**
 * Launch Studio — the arranger: writes the score FROM the picture's structure.
 *
 * "Music pasted on" happens when the score is a loop written beside the edit. The arranger
 * composes from the cue sheet instead: each act's energy picks the groove, every act change gets
 * a chord change and a drum fill into it, a motif develops act to act and peaks on the payoff,
 * the chord before the payoff is the dominant so the payoff resolves, a breath opens before it,
 * and the lockup lands on the tonic and rings out. Deterministic from `seed`.
 *
 * It fills only what the author left empty: authored sections, chords, bassline or melody win.
 * Opt in with `"score": { "arrange": true }` (or an object of options).
 */

type Spec = string | number | { bar?: number; beat?: number; frame?: number; sec?: number };

export interface ArrangeOptions {
  key?: string; // "F# minor", "Eb major", "D dorian", "C lydian"; default from treatment.key
  progression?: string[]; // roman numerals, e.g. ["i", "VI", "III", "VII"]
  motif?: number[]; // scale degrees (0-based, may exceed 7) for the lead motif
  density?: number; // 0..1, how busy the lead is (default from energy)
  fills?: boolean; // drum fill into each act change (default true)
  register?: number; // lead octave offset (default 0)
}

const NOTE: Record<string, number> = { C: 0, 'C#': 1, Db: 1, D: 2, 'D#': 3, Eb: 3, E: 4, F: 5, 'F#': 6, Gb: 6, G: 7, 'G#': 8, Ab: 8, A: 9, 'A#': 10, Bb: 10, B: 11 };
const MODES: Record<string, number[]> = {
  major: [0, 2, 4, 5, 7, 9, 11],
  minor: [0, 2, 3, 5, 7, 8, 10],
  dorian: [0, 2, 3, 5, 7, 9, 10],
  lydian: [0, 2, 4, 6, 7, 9, 11],
  mixolydian: [0, 2, 4, 5, 7, 9, 10],
};
// Progressions per mode; the arranger forces the dominant before the payoff and the tonic on it
const PROGRESSIONS: Record<string, string[][]> = {
  major: [['I', 'V', 'vi', 'IV'], ['I', 'IV', 'vi', 'V'], ['vi', 'IV', 'I', 'V'], ['I', 'iii', 'IV', 'V']],
  minor: [['i', 'VI', 'III', 'VII'], ['i', 'iv', 'VI', 'V'], ['i', 'VII', 'VI', 'VII'], ['i', 'III', 'VII', 'iv']],
  dorian: [['i', 'IV', 'i', 'IV'], ['i', 'ii', 'IV', 'i']],
  lydian: [['I', 'II', 'I', 'II'], ['I', 'II', 'vii', 'I']],
  mixolydian: [['I', 'VII', 'IV', 'I'], ['I', 'v', 'IV', 'I']],
};
const ROMAN = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII'];

function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function parseKey(key: string | undefined) {
  // Accepts "F# minor", "F♯ minor", "D-flat major", "Db", "warm F major, add9 voicings"; throws when
  // there is no key in it, rather than quietly writing the film in C major
  const norm = (key ?? '').replace(/♯/g, '#').replace(/♭/g, 'b').replace(/[- ]?flat\b/gi, 'b').replace(/[- ]?sharp\b/gi, '#');
  const m = norm.match(/(?:^|[^A-Za-z])([A-G](?:#|b)?)(?![a-z])\s*(major|minor|dorian|lydian|mixolydian|maj|min|m(?![a-z]))?/);
  if (!m) throw new Error(`score.arrange: can't read a key from "${key ?? ''}" — set treatment.key like "F# minor" or arrange.key`);
  const tonic = NOTE[m[1][0] + (m[1][1] ?? '')] ?? 0;
  const raw = (m[2] ?? 'major').toLowerCase();
  const mode = raw === 'min' || raw === 'm' ? 'minor' : raw === 'maj' ? 'major' : raw;
  return { tonic, mode: MODES[mode] ? mode : 'major' };
}

/** A roman numeral → chord pitch classes (triad + 7th/9th colour) in the key's scale. */
function chordOf(numeral: string, tonic: number, scale: number[]) {
  const deg = ROMAN.indexOf(numeral.replace(/[^ivIV]/g, '').toUpperCase());
  const d = deg < 0 ? 0 : deg;
  const at = (k: number) => tonic + scale[(d + k) % 7] + 12 * Math.floor((d + k) / 7);
  const tones = [at(0), at(2), at(4), at(6)]; // root, third, fifth, seventh
  // An upper-case numeral is a major chord: a minor key's V borrows the raised leading tone, so
  // the dominant really pulls into the tonic
  const third = (((tones[1] - tones[0]) % 12) + 12) % 12;
  if (numeral === numeral.toUpperCase() && third === 3) tones[1] += 1;
  return { degree: d, tones };
}

/** Voice a chord near the previous one (smallest total movement), within MIDI 50..69. */
function voice(tones: number[], prev: number[] | null, rich: boolean) {
  const pcs = (rich ? tones : tones.slice(0, 3)).map((t) => ((t % 12) + 12) % 12);
  const candidates: number[][] = [];
  for (let base = 50; base <= 60; base++) {
    const v = pcs.map((pc) => { let n = base + ((pc - base) % 12 + 12) % 12; return n; }).sort((a, b) => a - b);
    if (v[v.length - 1] <= 69) candidates.push(v);
  }
  if (!prev) return candidates[Math.floor(candidates.length / 2)];
  let best = candidates[0], bestCost = Infinity;
  for (const c of candidates) {
    const cost = c.reduce((s, n, i) => s + Math.abs(n - (prev[i] ?? prev[prev.length - 1])), 0);
    if (cost < bestCost) { bestCost = cost; best = c; }
  }
  return best;
}

function groove(energy: number, style: string) {
  const fourish = style === 'pop-bright' || style === 'synthwave';
  const brokenish = style === 'organic' || style === 'lofi-warm';
  if (energy < 0.3) return 'none';
  if (energy < 0.45) return 'heartbeat';
  if (energy < 0.62) return 'half';
  if (energy < 0.8) return brokenish ? 'broken' : 'groove';
  return fourish ? 'four' : brokenish ? 'broken' : 'drive';
}

interface Act { id: string; from: Spec; to: Spec; energy?: number }

/**
 * Fill the empty parts of `raw.score` from acts, energy, the payoff and the key. Works in beats
 * (`{ beat: n }` time specs), so it is exact on the compiler's grid.
 */
export function arrangeScore(raw: any, totalBeats: number, beatOf: (s: Spec) => number) {
  const score = raw.score ?? (raw.score = {});
  const opts: ArrangeOptions = typeof score.arrange === 'object' ? score.arrange : {};
  const acts: Act[] = raw.acts?.length ? raw.acts : [{ id: 'film', from: '1:1', to: { beat: totalBeats } }];
  const bpb = raw.beatsPerBar ?? 4;
  const rnd = mulberry32(((raw.seed ?? 7) * 2654435761) >>> 0);
  const { tonic: tonicPc, mode } = parseKey(opts.key ?? raw.treatment?.key);
  const scale = MODES[mode];
  const tonic = 48 + tonicPc; // C3-based register
  const style = score.style ?? 'tech-kinetic';
  const payoff = (raw.events ?? []).find((e: any) => e.id === raw.treatment?.payoff);
  const payoffBeat = payoff ? beatOf(payoff.at) + (payoff.nudgeFrames ? 0 : 0) : null;
  const shape = raw.treatment?.payoffShape ?? 'lift';
  const n = acts.length;
  // Same rule as compile.ts: acts that never shape energy (all unset or 0.5) get the launch shape,
  // so the arranged drums and Cue.energy agree
  const unshaped = n > 1 && acts.every((a) => a.energy === undefined || a.energy === 0.5);
  const energyOf = (i: number) => (!unshaped && acts[i].energy !== undefined ? acts[i].energy! : i === n - 1 ? 0.35 : i === n - 2 ? 0.95 : 0.5 + 0.35 * (i / Math.max(1, n - 2)));
  const progression = opts.progression ?? PROGRESSIONS[mode][Math.floor(rnd() * PROGRESSIONS[mode].length)];
  const added: string[] = [];

  // ---- chords: change on every act start, and every 1–2 bars inside (faster when energy is high)
  if (!(score.chords ?? []).length) {
    const chords: any[] = [];
    let prev: number[] | null = null, step = 0;
    const push = (from: number, to: number, numeral: string) => {
      if (to - from < 1) return;
      const c = chordOf(numeral, tonic, scale);
      const v = voice(c.tones, prev, style !== 'pop-bright');
      prev = v;
      chords.push({ from: { beat: from }, to: { beat: to }, midi: v, gain: 0.21, _degree: c.degree, _root: c.tones[0], _numeral: numeral });
    };
    acts.forEach((a, i) => {
      const a0 = beatOf(a.from), a1 = Math.min(totalBeats, beatOf(a.to));
      const barsPerChord = energyOf(i) >= 0.75 ? 1 : 2;
      const span = bpb * barsPerChord;
      for (let b = a0; b < a1; b += span) {
        const to = Math.min(a1, b + span);
        let numeral = progression[step++ % progression.length];
        // An act change must change the harmony: skip ahead if this would repeat the chord before it
        if (b === a0 && chords.length && numeral === chords[chords.length - 1]._numeral) numeral = progression[step++ % progression.length];
        // Cadence: the chord sounding into the payoff is the dominant; the payoff (and the
        // closing act) sits on the tonic
        if (payoffBeat !== null && to === payoffBeat) numeral = mode === 'minor' ? 'V' : 'V';
        if (payoffBeat !== null && b === payoffBeat) numeral = shape === 'release' ? (mode === 'minor' ? 'VI' : 'IV') : mode === 'minor' || mode === 'dorian' ? 'i' : 'I';
        if (i === n - 1) numeral = mode === 'minor' || mode === 'dorian' ? 'i' : 'I';
        push(b, to, numeral);
      }
    });
    // A payoff that falls inside a chord splits it so the resolution lands exactly on the payoff
    if (payoffBeat !== null) {
      const k = chords.findIndex((c) => c.from.beat < payoffBeat && c.to.beat > payoffBeat);
      if (k >= 0) {
        const c = chords[k];
        const dom = chordOf('V', tonic, scale);
        const ton = chordOf(shape === 'release' ? (mode === 'minor' ? 'VI' : 'IV') : mode === 'minor' || mode === 'dorian' ? 'i' : 'I', tonic, scale);
        const before = { ...c, to: { beat: payoffBeat }, midi: voice(dom.tones, chords[k - 1]?.midi ?? null, true), _root: dom.tones[0] };
        const after = { ...c, from: { beat: payoffBeat }, midi: voice(ton.tones, before.midi, true), _root: ton.tones[0] };
        chords.splice(k, 1, before, after);
      }
    }
    score.chords = chords.map(({ _degree, _numeral, ...c }) => c);
    added.push('chords');
  }

  // ---- drums: each act's energy picks the groove; the closing act drops out to ring
  if (!(score.sections ?? []).length) {
    score.sections = acts.map((a, i) => ({
      from: a.from,
      to: a.to,
      drums: i === n - 1 ? 'none' : groove(energyOf(i), style),
      // Drums a step under the synth's default so the harmony carries the phone band (kick lows don't play there)
      gain: 0.7 + 0.25 * energyOf(i),
      // A fill drives into the next act — except into a payoff that breathes first (silence is the lead-in)
      fill: opts.fills !== false && i < n - 1 && groove(energyOf(i), style) !== 'none' && energyOf(i + 1) >= energyOf(i) - 0.05 &&
        !(payoffBeat !== null && shape === 'lift' && beatOf(acts[i + 1].from) === payoffBeat),
    }));
    added.push('sections');
  }

  // ---- bass: the chord roots, busier with energy
  const chordList: any[] = score.chords;
  if (!(score.bassline ?? []).length && chordList.length) {
    const bass: any[] = [];
    for (const c of chordList) {
      const b0 = beatOf(c.from), b1 = beatOf(c.to);
      const root = c._root !== undefined ? 36 + (((c._root % 12) + 12) % 12) : Math.min(...c.midi) - 12;
      const r = root > 47 ? root - 12 : root;
      const actIdx = acts.findIndex((a) => b0 >= beatOf(a.from) && b0 < beatOf(a.to));
      const e = energyOf(Math.max(0, actIdx));
      const stepB = e >= 0.75 ? 1 : 2;
      // 0.26, not the synth's 0.42 default: phone speakers drop the sub, so a hotter bass only buys a
      // phone-balance warning and a quieter master
      if (e < 0.3) { bass.push({ at: { beat: b0 }, midi: r, durBeats: b1 - b0, gain: 0.26 }); continue; }
      for (let b = b0; b < b1; b += stepB) bass.push({ at: { beat: b }, midi: (b - b0) % 4 === 3 && e >= 0.75 ? r + 7 : r, durBeats: Math.min(stepB, b1 - b) * 0.9, gain: 0.26 });
    }
    score.bassline = bass;
    added.push('bassline');
  }

  // ---- lead: a 4-note motif from the scale, stated, varied per act, highest note on the payoff
  if (!(score.melody ?? []).length) {
    const motif = opts.motif ?? (() => {
      const m = [0];
      for (let k = 0; k < 3; k++) m.push(m[m.length - 1] + [1, 2, -1, 2, 4, -2][Math.floor(rnd() * 6)]);
      return m;
    })();
    const rhythm = [[0, 1, 1.5, 2], [0, 0.5, 1, 2], [0, 1, 2, 2.5]][Math.floor(rnd() * 3)];
    const degreeToMidi = (deg: number) => tonic + 24 + 12 * (opts.register ?? 0) + scale[((deg % 7) + 7) % 7] + 12 * Math.floor(deg / 7);
    const mel: any[] = [];
    acts.forEach((a, i) => {
      const e = energyOf(i), a0 = beatOf(a.from), a1 = Math.min(totalBeats, beatOf(a.to));
      if (i === n - 1) { // closing act: one long tonic, the motif's home
        mel.push({ at: { beat: a0 }, midi: degreeToMidi(0), durBeats: Math.max(1, a1 - a0) * 0.9 });
        return;
      }
      if (e < 0.3) return; // sparse acts leave room (the product's own sound carries)
      const lift = i === n - 2 ? 2 : Math.round(i / 2); // the motif climbs act by act
      const every = (opts.density ?? e) >= 0.7 ? bpb : bpb * 2;
      for (let b = a0; b + 2 <= a1; b += every) {
        const variant = Math.floor((b - a0) / every) % 2 ? [0, 0, 1, -1] : [0, 0, 0, 0];
        motif.forEach((deg, k) => {
          const at = b + rhythm[k];
          if (at >= a1) return;
          mel.push({ at: { beat: at }, midi: degreeToMidi(deg + lift + variant[k]), durBeats: k === motif.length - 1 ? 1.5 : 0.5 });
        });
      }
    });
    let kept = mel;
    if (payoffBeat !== null && shape !== 'release') {
      // The peak note: the motif's highest point, held, exactly on the payoff — and the highest note
      // in the film (it replaces whatever the motif put on that beat)
      const top = Math.max(degreeToMidi(Math.max(...motif) + 4), ...mel.map((m) => m.midi + 1));
      kept = mel.filter((m) => m.at.beat !== payoffBeat);
      kept.push({ at: { beat: payoffBeat }, midi: top, durBeats: 2, gain: 0.3 });
    }
    score.melody = kept.filter((m, k, arr) => arr.findIndex((o) => o.at.beat === m.at.beat) === k);
    added.push('melody');
  }

  // ---- breath before a lift payoff; a drop onto a release payoff
  if (payoffBeat !== null && !(score.dynamics ?? []).length) {
    score.dynamics = shape === 'release'
      ? [{ from: { beat: payoffBeat }, to: { beat: Math.min(totalBeats, payoffBeat + bpb * 2) }, gainDb: -10, lowpassHz: 1200 }]
      : shape === 'lift'
        ? payoffBeat >= 1 ? [{ from: { beat: payoffBeat - 1 }, to: { beat: payoffBeat }, gainDb: -10, lowpassHz: 900 }] : []
        : [];
    if (score.dynamics.length) added.push('dynamics');
  }

  // Keep each chord's true root (the arranger voices inversions): `audio.tune` and the bass read it
  for (const c of score.chords) if (c._root !== undefined) { c.root = c._root; delete c._root; }
  return added;
}
