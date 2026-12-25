/**
 * Launch Studio — shared sound tables. Read by the synth (how things sound) and by the cue compiler
 * (where things land: swing moves off-beat cues and notes; `audio.tune` needs each tonal cue's pitch).
 */
/**
 * Sound palettes (`score.style`). A palette picks the kit, the default instruments, the groove's
 * swing, the room and the tape, so two films with the same notes still sound like two products.
 * `tech-kinetic` is the original studio sound and stays bit-identical.
 */
export interface Palette {
  kick: { hi: number; lo: number; sweep: number; decay: number; click: number; sat: number };
  backbeat: 'snare' | 'clap' | 'rim' | 'brush' | 'gated' | 'tom';
  hat: { tone: 'metal' | 'shaker'; decayMul: number; gainMul: number };
  swing: number; // 0..0.5: how late the off-beat lands, as a share of half a beat
  pad: string; // chord instrument when a chord names none
  lead: string; // melody instrument when a note names none
  bass: 'saw' | 'sub' | '808' | 'pluck';
  reverb: { mix: number; rt60: number };
  tape: number; // 0 = clean; >0 adds wow/flutter, a softer top and hiss
  drive: number; // master bus saturation into tanh
}

export const PALETTES: Record<string, Palette> = {
  'tech-kinetic': {
    kick: { hi: 168, lo: 43, sweep: 0.022, decay: 0.095, click: 0.38, sat: 1.9 },
    backbeat: 'snare', hat: { tone: 'metal', decayMul: 1, gainMul: 1 }, swing: 0,
    pad: 'pad', lead: 'bell', bass: 'saw', reverb: { mix: 0.22, rt60: 0.78 }, tape: 0, drive: 1.05,
  },
  'lofi-warm': {
    kick: { hi: 120, lo: 50, sweep: 0.03, decay: 0.12, click: 0.12, sat: 1.4 },
    backbeat: 'brush', hat: { tone: 'metal', decayMul: 1.4, gainMul: 0.75 }, swing: 0.36,
    pad: 'ep', lead: 'felt-piano', bass: 'sub', reverb: { mix: 0.18, rt60: 0.9 }, tape: 0.8, drive: 1.1,
  },
  'glass-minimal': {
    kick: { hi: 110, lo: 48, sweep: 0.02, decay: 0.07, click: 0.05, sat: 1.0 },
    backbeat: 'rim', hat: { tone: 'metal', decayMul: 0.6, gainMul: 0.5 }, swing: 0,
    pad: 'pad', lead: 'glass', bass: 'sub', reverb: { mix: 0.32, rt60: 1.6 }, tape: 0, drive: 1.0,
  },
  'cinematic': {
    kick: { hi: 95, lo: 38, sweep: 0.05, decay: 0.32, click: 0.1, sat: 2.2 },
    backbeat: 'tom', hat: { tone: 'shaker', decayMul: 1.2, gainMul: 0.45 }, swing: 0,
    pad: 'strings', lead: 'felt-piano', bass: 'sub', reverb: { mix: 0.3, rt60: 2.2 }, tape: 0, drive: 1.15,
  },
  'pop-bright': {
    kick: { hi: 190, lo: 52, sweep: 0.018, decay: 0.11, click: 0.45, sat: 2.0 },
    backbeat: 'clap', hat: { tone: 'metal', decayMul: 1, gainMul: 1.1 }, swing: 0.12,
    pad: 'supersaw', lead: 'pluck', bass: '808', reverb: { mix: 0.16, rt60: 0.8 }, tape: 0, drive: 1.12,
  },
  'organic': {
    kick: { hi: 100, lo: 55, sweep: 0.03, decay: 0.08, click: 0.08, sat: 1.2 },
    backbeat: 'rim', hat: { tone: 'shaker', decayMul: 1, gainMul: 0.9 }, swing: 0.24,
    pad: 'ep', lead: 'marimba', bass: 'pluck', reverb: { mix: 0.2, rt60: 1.0 }, tape: 0, drive: 1.0,
  },
  'synthwave': {
    kick: { hi: 160, lo: 45, sweep: 0.025, decay: 0.14, click: 0.3, sat: 1.8 },
    backbeat: 'gated', hat: { tone: 'metal', decayMul: 1, gainMul: 0.9 }, swing: 0,
    pad: 'analog-pad', lead: 'supersaw', bass: 'saw', reverb: { mix: 0.3, rt60: 1.8 }, tape: 0, drive: 1.1,
  },
  'soul-paper': {
    kick: { hi: 85, lo: 44, sweep: 0.04, decay: 0.16, click: 0.04, sat: 1.1 },
    backbeat: 'brush', hat: { tone: 'shaker', decayMul: 1, gainMul: 0.5 }, swing: 0.16,
    pad: 'strings', lead: 'felt-piano', bass: 'sub', reverb: { mix: 0.28, rt60: 1.8 }, tape: 0.35, drive: 1.0,
  },
};


// `soul` predates palettes and always rendered the studio sound; keep it that way
export function paletteFor(style: string | undefined | null): Palette {
  const key = !style || style === 'soul' ? 'tech-kinetic' : style;
  const p = PALETTES[key];
  if (!p) throw new Error(`Unknown score.style "${style}" — use one of: ${Object.keys(PALETTES).join(', ')}`);
  return p;
}

/** The frequency each tonal built-in cue sounds at (pitch 1.0), so `audio.tune` lands it exactly on the chord. */
export const TONAL_SFX_HZ: Record<string, number> = {
  'confirm.chime': 523.25, // C5–G5–C6–D6, root C5
  'ember.ping': 1318.5, // E6
  'ui.pop': 380, // settle frequency
  'impact.boom': 48, // body
  'sub.drop': 36, // body
};
