# Launch Studio

Drop-in viral launch & hackathon video toolkit for agents. One native program draws 2D and path-traced 3D, composes and masters the sound, renders, and checks the finished film, all from one cue sheet. It is written in [Blood](https://github.com/anomalyco/blood) and draws on the GPU: no browser and no Blender.

## Install & Verify

Needs an Apple Silicon Mac, Blood 0.0.23, `ffmpeg` and `uv`. `bun`, `hyperframes` and `ba` are only for films made with the older browser engine; `agent-browser` captures live pages. `launch doctor` reports what is missing.

```bash
# Blood: https://github.com/anomalyco/blood#install
curl -fsSLO https://github.com/anomalyco/blood/raw/HEAD/tools/install/install.sh && sh install.sh

gh repo clone Chinteyley/launch-studio ~/code/launch
mkdir -p ~/.agents/skills ~/.claude/skills ~/.local/bin

# link the skills and the CLI to the clone, so a pull updates both
for s in launch-studio x-post; do
  ln -sfn ~/code/launch/skills/$s ~/.agents/skills/$s
  ln -sfn ../../.agents/skills/$s ~/.claude/skills/$s
done
ln -sfn ~/code/launch/studio/launch ~/.local/bin/launch   # must be on PATH; builds itself on first use

launch doctor
```

Keys stay outside the repo: `ELEVENLABS_API_KEY` (or `~/.config/launch/secrets.env`) for generated music, SFX and voice, and `TINKER_API_KEY` (or `~/.config/tinker/api_key`) for `x-post`.

## Drop-in Workflow

```bash
# 1. Scan any project repo or screen recording -> brief.json + sourced facts.md
launch intake /path/to/your-project --out ~/code/launch/films/my-project

# 2. Scaffold a film: cues.json + scene/scene.blood
launch new my-project --bpm 112.5 --style organic --size 1080x1350

# 3. Compile cues.json -> cues.resolved.json + soundtrack.wav + telemetry
launch audio ~/code/launch/films/my-project

# 4. Look while you draw (about a second each), then render 60fps with motion blur
launch parts kit
launch still ~/code/launch/films/my-project win.1+0.4
launch sheet ~/code/launch/films/my-project win.1..win.1+0.6/12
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

- `skills/launch-studio/` — main drop-in skill + references (`av-lock.md`, `editing.md`, `sound.md`, `type.md`, `x-launch.md`, `hackathon.md`, `soul.md`, `native.md`, `capture.md`)
- `skills/x-post/` — companion human-voice X post writer
- `studio/` — the engine: `cues`, `audio`, `draw` (2D canvas and video), `world` (3D), `kit` (ready-made parts), `film`, `qa`, `cli`; rules for working on it are in `studio/AGENTS.md`
- `engine/` — the older browser engine, kept for films that have `assets/scene.js`, and the Python scripts both use
- `films/`, `studies/` — generated film workspaces and reference studies (local only, ignored by git)
