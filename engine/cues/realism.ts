/**
 * Launch Studio — realism checks for `launch lint`: a voice that repeats the screen or announces
 * itself (references/sound.md, "What a line says"), and bloom past its limits (references/baku-3d.md).
 */
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import type { compileCueSheet } from './compile.ts';

type Resolved = ReturnType<typeof compileCueSheet>;

const SMALL = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split(' ');
const TENS = ['twenty', 'thirty', 'forty', 'fifty', 'sixty', 'seventy', 'eighty', 'ninety'];
const SCALES: Record<string, number> = { thousand: 1e3, million: 1e6, billion: 1e9 };
const GLUE = new Set(['a', 'an', 'the', 'and', 'is', 'are']);

/** "one hundred and twenty" -> "120", so a spoken number matches the figure on screen. */
function joinNumbers(words: string[]): string[] {
  const out: string[] = [];
  let total = 0;
  let cur = 0;
  let last: 'none' | 'small' | 'tens' | 'scale' = 'none';
  const flush = () => {
    if (last !== 'none') out.push(String(total + cur));
    total = cur = 0;
    last = 'none';
  };
  words.forEach((w, i) => {
    const small = /^\d+$/.test(w) ? Number(w) : SMALL.indexOf(w);
    const tens = TENS.indexOf(w);
    if ((w === 'hundred' || SCALES[w]) && last === 'none' && words[i - 1] === 'a') {
      cur = 1; // "a hundred"
      last = 'small';
    }
    if (small >= 0) {
      if (!(last === 'scale' || (last === 'tens' && small > 0 && small < 10))) flush();
      cur += small;
      last = 'small';
    } else if (tens >= 0) {
      if (last !== 'scale') flush();
      cur += (tens + 2) * 10;
      last = 'tens';
    } else if (w === 'hundred' && last !== 'none' && cur > 0 && cur < 100) {
      cur *= 100;
      last = 'scale';
    } else if (SCALES[w] && last !== 'none') {
      total += cur * SCALES[w];
      cur = 0;
      last = 'scale';
    } else if (w === 'and' && last === 'scale' && (SMALL.includes(words[i + 1]) || TENS.includes(words[i + 1]))) {
      // "one hundred and twenty": still one number
    } else {
      flush();
      out.push(w);
    }
  });
  flush();
  return out;
}

/** Comparable words: no audio tags, case, punctuation, possessives or glue words; numbers as digits. */
export function comparableWords(text: string): string[] {
  const plain = text
    .toLowerCase()
    .replace(/\[[^\]]*\]/g, ' ')
    .replace(/[’‘]/g, "'")
    .replace(/'s\b/g, '')
    .replace(/'/g, '')
    .replace(/(\d),(?=\d{3})/g, '$1')
    .replace(/\$\s?(\d+(?:\.\d+)?)/g, '$1 dollars')
    .replace(/%/g, ' percent');
  return joinNumbers(plain.match(/\d+(?:\.\d+)?|[\p{L}\p{M}]+/gu) ?? []).filter((w) => !GLUE.has(w));
}

/** Each declared copy line (`visual.text`) with the span it is up: until `holdBeats`, else the next line. */
export function copyHolds(resolved: Resolved) {
  const texts = resolved.events.filter((e) => typeof e.visual?.text === 'string' && e.visual.text.trim());
  return texts.map((e, i) => {
    const nextT = i + 1 < texts.length ? texts[i + 1].t : resolved.durationSec;
    // `durBeats` is usually the entrance, not the hold
    const hold = typeof e.visual!.holdBeats === 'number' ? (e.visual!.holdBeats * 60) / resolved.bpm : nextT - e.t;
    return { event: e, line: e.visual!.text!.trim(), from: e.t, to: e.t + hold, hold };
  });
}

/**
 * Voice lines whose words are (at least 80%) already on screen while they are spoken. A line's own
 * caption doesn't count, and neither does a one-word line (a name, an answer).
 */
export function voiceEchoes(resolved: Resolved) {
  const copy = copyHolds(resolved).filter((c) => c.event.visual!.kind !== 'caption');
  const echoes: Array<{ id: string; line: string; shownBy: string[] }> = [];
  for (const e of resolved.events) {
    const line = e.audio?.voice;
    if (!line) continue;
    const spoken = comparableWords(line);
    if (spoken.length < 2) continue;
    // Without a take yet, about 2.5 words per second
    const end = e.t + ((e as { voiceDurSec?: number }).voiceDurSec ?? line.split(/\s+/).length / 2.5);
    const up = copy
      .filter((c) => c.event.id !== e.id && c.from < end && (c.to > e.t || c.from >= e.t))
      .map((c) => {
        const words = comparableWords(c.line);
        // "Corner Shop" said over "CornerShop", and the reverse: neighbours also match joined up
        return { id: c.event.id, words: new Set([...words, ...words.slice(1).map((w, i) => words[i] + w)]) };
      });
    const hits = (w: string) => up.filter((c) => c.words.has(w)).map((c) => c.id);
    const shownBy = spoken.map((w, i) => [
      ...hits(w),
      ...(i > 0 ? hits(spoken[i - 1] + w) : []),
      ...(i + 1 < spoken.length ? hits(w + spoken[i + 1]) : []),
    ]);
    if (shownBy.filter((ids) => ids.length).length / spoken.length >= 0.8) {
      echoes.push({ id: e.id, line, shownBy: [...new Set(shownBy.flat())] });
    }
  }
  return echoes;
}

/** "Introducing ...", "Meet Hum": the film announcing itself. "Meet me outside" is just someone talking. */
export function announcerOpener(line: string): string | null {
  const m = line
    .replace(/\[[^\]]*\]/g, ' ')
    .trim()
    .match(/^(introducing|meet(?!\s+(?:me|us|you|him|her|them|at|in|up)\b)|say hello to|welcome to|in this video)\b/i);
  return m ? m[1] : null;
}

const BLOOM_LIMITS = {
  threshold: { over: (v: number) => v < 2.2, want: '2.2 or more' },
  size: { over: (v: number) => v > 0.4, want: '0.4 or less' },
  strength: { over: (v: number) => v > 0.5, want: '0.5 or less' },
};

/** Bloom numbers past the limits in a film's baku scripts: stage-kit params, or a raw Glare node's sockets. */
export function bloomOverLimits(filmDir: string) {
  const root = join(filmDir, 'baku');
  if (!existsSync(root)) return [];
  const found: Array<{ file: string; line: number; issues: string[] }> = [];
  const files = (readdirSync(root, { recursive: true }) as string[]).filter((f) => f.endsWith('.js') && !f.includes('node_modules')).sort();
  for (const f of files) {
    const src = readFileSync(join(root, f), 'utf8');
    const glareVars = [...src.matchAll(/(\w+)\s*=\s*[\w.]+\.new\(\s*['"]CompositorNodeGlare['"]/g)].map((m) => m[1]);
    const patterns = [/\bbloom(Threshold|Size|Strength)\s*[:=]\s*(\d*\.?\d+)/g];
    if (glareVars.length) {
      patterns.push(new RegExp(`\\b(?:${glareVars.join('|')})\\.inputs(?:\\.get\\(|\\[)\\s*['"](Threshold|Size|Strength)['"]\\s*[\\])]\\.default_value\\s*=\\s*(\\d*\\.?\\d+)`, 'g'));
    }
    src.split('\n').forEach((text, i) => {
      const code = /^\s*(\/\/|\*|\/\*)/.test(text) ? '' : text.replace(/\s\/\/.*$/, '');
      const issues = patterns.flatMap((p) => [...code.matchAll(p)]).flatMap((m) => {
        const key = m[1].toLowerCase() as keyof typeof BLOOM_LIMITS;
        return BLOOM_LIMITS[key].over(Number(m[2])) ? [`${key} ${m[2]} (keep ${BLOOM_LIMITS[key].want})`] : [];
      });
      if (issues.length) found.push({ file: join('baku', f), line: i + 1, issues });
    });
  }
  return found;
}
