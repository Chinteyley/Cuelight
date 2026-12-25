# Launch Studio

Drop-in viral launch & hackathon video toolkit powered by **HyperFrames** + a **frame-locked single-source-of-truth AV engine**.

## Install & Verify

Needs `bun`, `ffmpeg` and `uv`. `agent-browser` and `ba` (Blender shots) are optional; `launch doctor` reports what is missing.

```bash
gh repo clone Chinteyley/launch-studio ~/code/launch
mkdir -p ~/.agents/skills ~/.claude/skills ~/.local/bin

# link the skills and the CLI to the clone, so a pull updates both
for s in launch-studio x-post; do
  ln -sfn ~/code/launch/skills/$s ~/.agents/skills/$s
  ln -sfn ../../.agents/skills/$s ~/.claude/skills/$s
done
ln -sfn ~/code/launch/engine/bin/launch.ts ~/.local/bin/launch   # must be on PATH

launch doctor
```

Keys stay outside the repo: `ELEVENLABS_API_KEY` (or `~/.config/launch/secrets.env`) for generated music, SFX and voice, and `TINKER_API_KEY` (or `~/.config/tinker/api_key`) for `x-post`.

## Drop-in Workflow

```bash
# 1. Scan any project repo or screen recording -> brief.json + sourced facts.md
launch intake /path/to/your-project --out ~/code/launch/films/my-project

# 2. Scaffold an offline HyperFrames film with Cue/Tel runtime + UIStage + Kinetic + Soul
launch new my-project --template x-launch --aspect 4:5

# 3. Compile cues.json -> cues.resolved.json + studio 4-stem soundtrack.wav + telemetry.js
launch audio ~/code/launch/films/my-project

# 4. Lint (zero hardcoded timestamps + hyperframes check), verify random-order seek determinism, and GPU-render 60fps MP4
launch render ~/code/launch/films/my-project

# 5. Run decoded-MP4 Video QA + AV-Sync transient verification
launch qa ~/code/launch/films/my-project

# 6. Export frame-0 X thumbnail + post-brief.md for x-post
launch ship ~/code/launch/films/my-project

# Study a reference edit: cuts vs beat, match cuts, sound leads, bridges -> studies/<name>/
launch study ref.mp4 [--bpm 120] [--crop 0,0,1,0.5]

# Sound: palettes, fitted/generated music, signature SFX, voiceover (ElevenLabs needs ELEVENLABS_API_KEY)
launch palettes
launch track <dir> song.mp3
launch gen music <dir> --prompt "warm lofi, Rhodes"
launch gen sfx "soft cardboard thud" --out <dir>/assets/sfx/thud.wav
launch voice <dir>
```

`launch qa` also writes editorial reads that never gate: `qa-seams.png` (every join, before | after), `qa-strip-feed.png` (the strip after X's 480×600 re-encode), and `.build/qa-foley-solo.mp4` / `.build/qa-phone.mp4` listening previews. The editing rules they check live in `skills/launch-studio/references/editing.md`.

## Layout

- `skills/launch-studio/` — main drop-in skill + references (`av-lock.md`, `editing.md`, `sound.md`, `type.md`, `x-launch.md`, `hackathon.md`, `soul.md`, `hyperframes-engine.md`, `capture.md`)
- `skills/x-post/` — companion human-voice X post writer
- `engine/` — `bin/launch.ts` CLI, `cues/compile.ts`, `audio/synth.ts` (palettes), `audio/eleven.ts` (ElevenLabs), `intake/scan.ts`, `components/` (`cue-runtime.js`, `ui-stage.js`, `kinetic-type.js`, `soul-canvas.js`), and `scripts/` (`video_qa.py`, `av_sync.py`, `seams.py`, `master_audio.py`)
- `films/`, `studies/` — generated film workspaces and reference studies (local only, ignored by git)
