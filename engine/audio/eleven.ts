/**
 * Launch Studio — ElevenLabs client (voiceover, music, sound effects).
 *
 * Why ElevenLabs (Dec 2026): one REST API covers all three jobs, TTS returns character-level
 * alignment in a single JSON response (captions + frame-exact placement), every endpoint can
 * return 48 kHz, and music accepts a composition plan with per-section durations (acts).
 * Docs: elevenlabs.io/docs/api-reference — text-to-speech/convert-with-timestamps, music/compose,
 * text-to-sound-effects/convert.
 *
 * Key: $ELEVENLABS_API_KEY, else ELEVENLABS_API_KEY=... in ~/.config/launch/secrets.env.
 */
import { existsSync, readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

const BASE = 'https://api.elevenlabs.io';
export const SECRETS_FILE = join(homedir(), '.config', 'launch', 'secrets.env');

export function apiKey(): string {
  const env = process.env.ELEVENLABS_API_KEY?.trim();
  if (env) return env;
  if (existsSync(SECRETS_FILE)) {
    const line = readFileSync(SECRETS_FILE, 'utf8').split('\n').find((l) => l.startsWith('ELEVENLABS_API_KEY='));
    const v = line?.slice('ELEVENLABS_API_KEY='.length).trim().replace(/^["']|["']$/g, '');
    if (v) return v;
  }
  throw new Error(`No ElevenLabs key: set ELEVENLABS_API_KEY or add ELEVENLABS_API_KEY=... to ${SECRETS_FILE}`);
}

class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message);
  }
}

async function call(method: 'GET' | 'POST', path: string, query: Record<string, string>, body?: unknown, attempt = 0): Promise<Response> {
  const url = new URL(path, BASE);
  for (const [k, v] of Object.entries(query)) url.searchParams.set(k, v);
  const res = await fetch(url, {
    method,
    headers: { 'xi-api-key': apiKey(), ...(body ? { 'Content-Type': 'application/json' } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  // Throttled or over the plan's concurrency (parallel films): wait and retry, up to 4 times
  if ((res.status === 429 || res.status === 503) && attempt < 4) {
    await new Promise((r) => setTimeout(r, 1500 * 2 ** attempt + Math.floor(Math.random() * 500)));
    return call(method, path, query, body, attempt + 1);
  }
  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new ApiError(res.status, `ElevenLabs ${method} ${path} -> ${res.status}: ${text.slice(0, 400)}`);
  }
  return res;
}

/** POST with a 48 kHz format first; on a plan/tier refusal (4xx) retry with a format every tier gets. */
async function postAudio(path: string, preferred: string, fallback: string, body: unknown) {
  try {
    return { res: await call('POST', path, { output_format: preferred }, body), format: preferred };
  } catch (e) {
    // Only a refused output format (plan tier) is worth a retry; bad input or throttling is not
    if (e instanceof ApiError && [400, 403, 422].includes(e.status) && /output_format|format|tier|subscription|plan/i.test(e.message)) {
      return { res: await call('POST', path, { output_format: fallback }, body), format: fallback };
    }
    throw e;
  }
}

export interface Alignment {
  characters: string[];
  character_start_times_seconds: number[];
  character_end_times_seconds: number[];
}

export interface VoiceSettings {
  model: string;
  stability: number;
  similarity: number;
  style: number;
  speed: number;
  seed: number;
}

/** TTS with character timestamps. Returns the encoded audio bytes, their format and the alignment. */
export async function speak(text: string, voiceId: string, s: VoiceSettings) {
  const { res, format } = await postAudio(`/v1/text-to-speech/${voiceId}/with-timestamps`, 'wav_48000', 'mp3_44100_128', {
    text,
    model_id: s.model,
    seed: s.seed,
    voice_settings: {
      stability: s.stability,
      similarity_boost: s.similarity,
      style: s.style,
      use_speaker_boost: true,
      speed: s.speed,
    },
  });
  const json = (await res.json()) as { audio_base64: string; alignment: Alignment | null; normalized_alignment: Alignment | null };
  return { audio: Buffer.from(json.audio_base64, 'base64'), format, alignment: json.alignment ?? json.normalized_alignment };
}

/** Group alignment characters into spoken words, dropping [audio tags]. Times are file seconds. */
export function alignmentWords(a: Alignment | null) {
  const words: Array<{ w: string; start: number; end: number }> = [];
  if (!a) return words;
  let cur = '', start = 0, end = 0, inTag = false;
  const flush = () => {
    const w = cur.trim();
    if (w) words.push({ w, start: Number(start.toFixed(4)), end: Number(end.toFixed(4)) });
    cur = '';
  };
  a.characters.forEach((ch, i) => {
    if (ch === '[') { flush(); inTag = true; return; }
    if (inTag) { if (ch === ']') inTag = false; return; }
    if (/\s/.test(ch)) { flush(); return; }
    if (!cur) start = a.character_start_times_seconds[i];
    cur += ch;
    end = a.character_end_times_seconds[i];
  });
  flush();
  return words;
}

export interface MusicChunk {
  text: string;
  duration_ms: number;
  positive_styles: string[];
  negative_styles?: string[];
}

/** Music from a composition plan (music_v2_5 enforces each chunk's duration). Returns mp3 bytes. */
export async function compose(chunks: MusicChunk[], seed: number) {
  const res = await call('POST', '/v1/music', { output_format: 'mp3_48000_192' }, {
    model_id: 'music_v2_5',
    seed,
    composition_plan: { chunks },
  });
  return Buffer.from(await res.arrayBuffer());
}

/** One sound effect (eleven_text_to_sound_v3). Returns audio bytes and their format. */
export async function soundEffect(text: string, opts: { durationSec?: number; influence?: number; loop?: boolean }) {
  const { res, format } = await postAudio('/v1/sound-generation', 'wav_48000', 'mp3_44100_128', {
    text,
    model_id: 'eleven_text_to_sound_v3',
    duration_seconds: opts.durationSec ?? null,
    prompt_influence: opts.influence ?? 0.5,
    loop: opts.loop ?? false,
  });
  return { audio: Buffer.from(await res.arrayBuffer()), format };
}

export async function listVoices(search?: string) {
  const q: Record<string, string> = { page_size: '100' };
  if (search) q.search = search;
  const res = await call('GET', '/v2/voices', q);
  const json = (await res.json()) as { voices: Array<{ voice_id: string; name: string; category: string; labels?: Record<string, string> }> };
  return json.voices;
}
