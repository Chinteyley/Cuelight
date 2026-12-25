/* Launch Studio — Cue & Audio-Telemetry Runtime (pure functions of t)
 * Load after assets/cues.js and assets/telemetry.js.
 * Exposes window.Cue and window.Tel so scenes NEVER hardcode timestamps.
 */
(() => {
  'use strict';
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

  function getData() {
    if (!window.CUES_DATA) throw new Error('window.CUES_DATA missing — load assets/cues.js first');
    return window.CUES_DATA;
  }

  function ev(id) {
    const d = getData();
    const e = d.events[id];
    if (!e) throw new Error(`Unknown cue id: "${id}"`);
    return e;
  }

  const frameOf = (t) => Math.round(t * getData().fps + 1e-6);

  function actObj(id) {
    const d = getData();
    const a = d.acts[id];
    if (!a) throw new Error(`Unknown act id: "${id}"`);
    return a;
  }

  window.Cue = {
    get fps() { return getData().fps; },
    get bpm() { return getData().bpm; },
    get beatSec() { return getData().beatSec; },
    get duration() { return getData().durationSec; },
    get totalFrames() { return getData().totalFrames; },

    get(id) { return ev(id); },
    t(id) { return ev(id).t; },
    frame(id) { return ev(id).frame; },
    dur(id) { return ev(id).durSec; },
    endT(id) { return ev(id).endT; },

    since(t, id) { return t - ev(id).t; },
    reached(t, id) { return t >= ev(id).t - 1e-6; },
    active(t, id) {
      const e = ev(id);
      return t >= e.t - 1e-6 && t <= e.endT + 1e-6;
    },
    progress(t, id, fallbackDur) {
      const e = ev(id);
      const d = e.durSec > 0 ? e.durSec : (fallbackDur ?? 0.5);
      return clamp((t - e.t) / Math.max(1e-6, d), 0, 1);
    },
    env(t, id, { attack = 0.015, decay = 0.25 } = {}) {
      const dt = t - ev(id).t;
      if (dt < 0) return 0;
      const a = attack <= 0 ? 1 : clamp(dt / attack, 0, 1);
      return a * Math.exp(-Math.max(0, dt - attack) / Math.max(1e-4, decay));
    },

    act(id) { return actObj(id); },
    inAct(t, id, padBefore = 0, padAfter = 0) {
      const a = actObj(id);
      return t >= a.fromT - padBefore - 1e-6 && t < a.toT + padAfter;
    },
    actProgress(t, id) {
      const a = actObj(id);
      return clamp((t - a.fromT) / Math.max(1e-6, a.durSec), 0, 1);
    },

    // Voiceover word timings on the film clock (`launch voice`): [{ w, t, endT }]
    words(id) { return ev(id).words || []; },
    // Index of the word being spoken at t (-1 before the line, last index after it)
    wordAt(t, id) {
      const ws = ev(id).words || [];
      let k = -1;
      for (let i = 0; i < ws.length; i++) if (t >= ws[i].t - 1e-6) k = i;
      return k;
    },

    // Beat phase from the exact tempo (60/bpm), nudged so a frame that sits on a beat reads 0, not 0.9999
    beatPhase(t) {
      const d = getData();
      const b = ((t - (d.offsetSec || 0)) * d.bpm) / 60 + 1e-7;
      return b - Math.floor(b);
    },
    beatPulse(t, decay = 0.16) {
      const dt = (this.beatPhase(t) * 60) / getData().bpm;
      return Math.exp(-dt / Math.max(1e-4, decay));
    },

    // ---- the score, so picture can follow the music ----
    // Melody (or 'bassline') note sounding at t: { t, dur, midi, since } or null
    // Score lookups compare whole frames (the compiler's grid), never rounded seconds
    noteAt(t, part = 'melody') {
      const notes = (getData().score || {})[part] || [];
      const f = frameOf(t);
      let hit = null;
      for (const n of notes) if (f >= n.frame && f < n.frame + n.durFrames) hit = n;
      return hit ? { ...hit, since: t - hit.t } : null;
    },
    // Every note of a part: [{ t, dur, midi }] — lay out objects by pitch, light them as they sound
    notes(part = 'melody') { return ((getData().score || {})[part] || []).slice(); },
    // Chord sounding at t: { fromT, toT, midi, index, since } or null (a chord change is a scene cue)
    chordAt(t) {
      const cs = (getData().score || {}).chords || [];
      const f = frameOf(t);
      for (let i = 0; i < cs.length; i++) if (f >= cs[i].fromFrame && f < cs[i].toFrame) return { ...cs[i], index: i, since: t - cs[i].fromT };
      return null;
    },
    // ---- a fitted track: what it really does ----
    // Its strongest onsets [{ t, strength }] — hang cuts and hits on these
    accents() { return (((getData().score || {}).trackFeel || {}).accents || []).slice(); },
    // The latest accent at or before t: { t, strength, since } or null
    accentAt(t) {
      let hit = null;
      for (const a of this.accents()) if (t >= a.t - 1e-6) hit = a;
      return hit ? { ...hit, since: t - hit.t } : null;
    },
    // Drum section at t: { fromT, toT, drums, gain, index, since } or null. With a fitted track,
    // the track's own section turns: { fromT, index, since, db }
    section(t) {
      const feel = (getData().score || {}).trackFeel;
      if (feel && feel.turns) {
        const ts = [{ t: 0, db: 0 }, ...feel.turns];
        let k = 0;
        for (let i = 0; i < ts.length; i++) if (t >= ts[i].t - 1e-6) k = i;
        return { fromT: ts[k].t, toT: ts[k + 1] ? ts[k + 1].t : Infinity, index: k, db: ts[k].db, since: t - ts[k].t };
      }
      const ss = (getData().score || {}).sections || [];
      const f = frameOf(t);
      for (let i = 0; i < ss.length; i++) if (f >= ss[i].fromFrame && f < ss[i].toFrame) return { ...ss[i], index: i, since: t - ss[i].fromT };
      return null;
    },
    // The current act's energy (0..1), eased over 0.25 s across act changes: drive camera speed,
    // cut rate, density, light — the same number the score is arranged to
    energy(t) {
      const acts = getData().actList || [];
      let cur = 0.5, prev = 0.5, since = 1;
      for (let i = 0; i < acts.length; i++) {
        if (t >= acts[i].fromT - 1e-6) { prev = i ? acts[i - 1].energy : acts[i].energy; cur = acts[i].energy; since = t - acts[i].fromT; }
      }
      const k = clamp(since / 0.25, 0, 1);
      return prev + (cur - prev) * (k * k * (3 - 2 * k));
    },
  };

  function sampleTel(t, key) {
    const td = window.TEL_DATA;
    if (!td || !td[key]) return 0;
    const arr = td[key];
    const f = clamp(Math.round(t * td.fps), 0, arr.length - 1);
    return arr[f] || 0;
  }

  window.Tel = {
    at(t, key) { return sampleTel(t, key); },
    kick(t) { return sampleTel(t, 'kick'); },
    snare(t) { return sampleTel(t, 'snare'); },
    bass(t) { return sampleTel(t, 'bass'); },
    motif(t) { return sampleTel(t, 'motif'); },
    foley(t) { return sampleTel(t, 'foley'); },
    rms(t) { return sampleTel(t, 'rms'); },
    voice(t) { return sampleTel(t, 'voice'); },
  };
})();
