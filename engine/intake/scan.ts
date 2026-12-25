#!/usr/bin/env bun
/**
 * Launch Studio — Drop-In Project Intake Scanner
 * Scans a local repository (or recording) and emits:
 *   - brief.json (name, tagline, stack, git stats, screenshots/clips, brand hex colors, key claims)
 *   - facts.md   (sourced claims ready for both storyboard and x-post skill)
 * Never reads .env*, private keys, or credentials.
 */
import { existsSync, mkdirSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { basename, extname, join, relative, resolve } from 'node:path';
import { spawnSync } from 'node:child_process';

const SKIP_DIRS = new Set(['node_modules', '.git', '.next', 'dist', 'build', 'target', '__pycache__', '.turbo', '.venv']);
const MEDIA_EXTS = new Set(['.png', '.jpg', '.jpeg', '.webp', '.mp4', '.mov', '.webm']);

function walkMedia(root: string, maxDepth = 4): string[] {
  const out: string[] = [];
  function walk(dir: string, depth: number) {
    if (depth > maxDepth) return;
    let entries: string[];
    try { entries = readdirSync(dir); } catch { return; }
    for (const name of entries) {
      if (name.startsWith('.') || SKIP_DIRS.has(name)) continue;
      const full = join(dir, name);
      let st;
      try { st = statSync(full); } catch { continue; }
      if (st.isDirectory()) walk(full, depth + 1);
      else if (MEDIA_EXTS.has(extname(name).toLowerCase()) && st.size > 4096) {
        out.push(full);
      }
    }
  }
  walk(root, 0);
  return out.sort();
}

function extractHexColors(text: string): string[] {
  const matches = text.match(/#[0-9a-fA-F]{6}\b/g) ?? [];
  const counts = new Map<string, number>();
  for (const m of matches) {
    const up = m.toUpperCase();
    counts.set(up, (counts.get(up) ?? 0) + 1);
  }
  return [...counts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 10).map(([c]) => c);
}

function runCmd(cmd: string, args: string[], cwd: string): string {
  const r = spawnSync(cmd, args, { cwd, encoding: 'utf8' });
  return r.status === 0 ? (r.stdout || '').trim() : '';
}

export function scanProject(inputPath: string, outDir: string) {
  const src = resolve(inputPath);
  const dest = resolve(outDir);
  mkdirSync(dest, { recursive: true });

  const st = statSync(src);
  if (!st.isDirectory()) {
    // Single recording file intake
    const brief = {
      kind: 'recording',
      name: basename(src, extname(src)),
      source: src,
      media: [src],
      colors: [],
      facts: [{ claim: `Source recording: ${basename(src)}`, source: src }],
    };
    writeFileSync(join(dest, 'brief.json'), JSON.stringify(brief, null, 2) + '\n');
    writeFileSync(join(dest, 'facts.md'), `# Facts — ${brief.name}\n\n- Source recording: \`${src}\`\n`);
    return brief;
  }

  let pkg: Record<string, any> = {};
  const pkgPath = join(src, 'package.json');
  if (existsSync(pkgPath)) {
    try { pkg = JSON.parse(readFileSync(pkgPath, 'utf8')); } catch {}
  }

  const readmePath = ['README.md', 'readme.md'].map((f) => join(src, f)).find((p) => existsSync(p));
  const readme = readmePath ? readFileSync(readmePath, 'utf8') : '';
  const readmeLines = readme.split('\n');
  const titleLine = readmeLines.find((l) => /^#\s+/.test(l))?.replace(/^#\s+/, '').trim();
  const taglineLine = readmeLines
    .find((l) => /^\*\*[^*]+\*\*/.test(l.trim()) && l.trim().length < 140)
    ?.replace(/\*\*/g, '')
    .trim();

  // Extract concrete metric/claim lines from README (numbers, timings, ratios)
  const metricLines = readmeLines
    .map((l) => l.trim())
    .filter((l) => l.length > 15 && l.length < 180 && !l.startsWith('![') && !l.startsWith('```') && !l.startsWith('#') && !/[┌┐└┘│─▼┬┴┼]/.test(l) && /\d/.test(l) && (/ms|s\b|%|\/3|\$|x\b|pass|green|fork|pause|views|commits/i.test(l)))
    .map((l) => l.replace(/\*\*/g, '').replace(/^[-*|>\s]+/, '').replace(/\s*\|\s*/g, ' — ').replace(/\s*—\s*$/, ''))
    .slice(0, 40);
  // Results tables carry the film's evidence: keep every table whole, in order
  const tables: string[][] = [];
  let curTable: string[] = [];
  for (const l of readmeLines) {
    if (/^\s*\|.*\|\s*$/.test(l)) curTable.push(l.trim());
    else if (curTable.length) { tables.push(curTable); curTable = []; }
  }
  if (curTable.length) tables.push(curTable);
  // Raw data the README summarizes (results files are often where the hook is)
  const dataFiles: string[] = [];
  (function walk(d: string, depth: number) {
    if (depth > 3) return;
    for (const e of readdirSync(d, { withFileTypes: true })) {
      if (e.name.startsWith('.') || e.name === 'node_modules') continue;
      const p = join(d, e.name);
      if (e.isDirectory()) walk(p, depth + 1);
      else if (/\.(json|csv|tsv|jsonl)$/i.test(e.name) && !/package(-lock)?\.json|tsconfig|bun\.lock/i.test(e.name)) dataFiles.push(relative(src, p));
    }
  })(src, 0);

  // Extract git telemetry (commits, remote URL, build span)
  const commitCount = Number(runCmd('git', ['rev-list', '--count', 'HEAD'], src) || '0');
  const remoteUrl = runCmd('git', ['remote', 'get-url', 'origin'], src)
    .replace(/^git@github\.com:/, 'https://github.com/')
    .replace(/^(https?:\/\/)[^/@]+@/, '$1')
    .replace(/\.git$/, '');
  const allDates = runCmd('git', ['log', '--format=%ct'], src).split('\n').filter(Boolean);
  const lastDate = allDates[0] ?? '';
  const firstDate = allDates[allDates.length - 1] ?? '';
  const buildMins = firstDate && lastDate ? Math.max(0, Math.round((Number(lastDate) - Number(firstDate)) / 60)) : null;
  const buildHours = buildMins !== null && buildMins >= 60 ? Math.round(buildMins / 60) : null;

  // Discover brand hex colors from CSS / TSX / existing storyboard
  let styleBlob = readme;
  for (const rel of ['src/app/globals.css', 'app/globals.css', 'src/index.css', 'video-studio/STORYBOARD.md']) {
    const p = join(src, rel);
    if (existsSync(p)) styleBlob += '\n' + readFileSync(p, 'utf8').slice(0, 12000);
  }
  const colors = extractHexColors(styleBlob);

  const media = walkMedia(src).map((full) => ({
    path: full,
    rel: relative(src, full),
    kind: ['.mp4', '.mov', '.webm'].includes(extname(full).toLowerCase()) ? 'video' : 'image',
  }));

  const deps = Object.keys({ ...(pkg.dependencies ?? {}), ...(pkg.devDependencies ?? {}) }).slice(0, 20);
  const name = titleLine || pkg.name || basename(src);

  const facts: Array<{ claim: string; source: string }> = [];
  if (taglineLine) facts.push({ claim: taglineLine, source: 'README.md' });
  if (remoteUrl) facts.push({ claim: `Repository: ${remoteUrl}`, source: 'git remote' });
  if (commitCount > 0) {
    const spanStr = buildHours
      ? ` across ~${buildHours}h`
      : buildMins !== null && buildMins > 0
        ? ` across ~${buildMins} min`
        : '';
    facts.push({
      claim: `${commitCount} commits${spanStr}`,
      source: 'git log',
    });
  }
  for (const ml of metricLines) facts.push({ claim: ml.replace(/^[-*|>\s]+/, ''), source: 'README.md' });

  const brief = {
    kind: 'repo',
    name,
    slug: name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, ''),
    tagline: taglineLine || pkg.description || '',
    repoPath: src,
    repoUrl: remoteUrl,
    commitCount,
    buildHours,
    stack: deps,
    colors,
    media,
    facts,
  };

  writeFileSync(join(dest, 'brief.json'), JSON.stringify(brief, null, 2) + '\n');

  const md = [
    `# Facts — ${name}`,
    '',
    `Speaker: user ("i built" / "we built")`,
    '',
    '## Facts',
    ...facts.map((f) => `- ${f.claim} *(Source: ${f.source})*`),
    '',
    '## Discovered Media',
    ...(media.length ? media.map((m) => `- \`${m.rel}\` (${m.kind}) — \`${m.path}\``) : ['- *(none discovered; capture live app with Playwright / agent-browser)*']),
    '',
    '## Palette Hints',
    colors.length ? colors.map((c) => `\`${c}\``).join(' · ') : '*(none extracted)*',
    '',
    ...(tables.length ? ['## Tables from README.md (verbatim)', '', ...tables.flatMap((t) => [...t, ''])] : []),
    ...(dataFiles.length ? ['## Raw data files (read these: the hook is often in the raw results)', ...dataFiles.slice(0, 30).map((f) => `- \`${join(src, f)}\``), ''] : []),
    readme ? `Full README copied to \`${join(dest, 'work', 'README.source.md')}\` — read it whole; the facts above are an index, not the story.` : '',
    '',
  ].join('\n');
  writeFileSync(join(dest, 'facts.md'), md);
  if (readme) {
    mkdirSync(join(dest, 'work'), { recursive: true });
    writeFileSync(join(dest, 'work', 'README.source.md'), readme);
  }

  return brief;
}

if (import.meta.main) {
  const [src, out] = process.argv.slice(2);
  if (!src) {
    console.error('Usage: bun scan.ts <repo-or-video-path> [out-dir]');
    process.exit(2);
  }
  const res = scanProject(src, out || '.');
  console.log(`intake complete: ${res.name} | ${res.facts.length} facts | ${res.media.length} media files | ${res.colors.length} palette hints`);
}
