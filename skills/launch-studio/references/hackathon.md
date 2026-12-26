# Hackathon Demo Video Playbook (45–90 s · 16:9 · Judge-Winning)

Online hackathon judges watch dozens of 2-minute submissions back to back. Half are shaky Looms with dead air. Win by proving a real working system in the first 10 seconds and making the technical depth effortless to see.

## 1. The 5-Beat Judge Cut (48–90 s · 1920×1080 · 120 BPM)

| Beat | Window | Purpose | Visual Proof |
| --- | --- | --- | --- |
| **1. Problem in 1 Scene** | `0–6 s` | Make a tired judge care immediately | Concrete broken outcome or failure state — zero generic intro slides. |
| **2. Live Working Product** | `6–30 s` | Prove it actually runs end-to-end | Real captured UI (footage or crisp multi-state screenshots) with the kit's camera zooming on exact inputs and outputs. Include real latency/metrics from your logs. |
| **3. Under the Hood** | `30–42 s` | Show *why* it's technically impressive | Clean animated architecture flow (e.g. VM pause → parallel forks → storage) + 3–6 decisive lines of real code from the repo (`intake` facts). |
| **4. Before / After Payoff** | `42–52 s` | Show the verified win (or second scenario) | Side-by-side flip or verified metrics (`Before: 1/3 -> After: 3/3 passed`), proving reliability. |
| **5. Lockup & Credits** | `52–60 s` | Leave repo, live URL, and hackathon tag | Project name, 1-line pitch, GitHub URL, sponsor/platform primitives used, and hackathon tag. |

Judges usually watch with sound on, so a 45–90 s demo is where voiceover earns its place. Use short lines (`audio.voice` → `launch voice`) for what judges can't see: why the problem hurts, why a step is hard, what the result changes, keep burned-in captions, and let the music duck under speech (`sound.md`, "What a line says").

## 2. Two Deliverables from One Intake

Always cut a **24 s `4:5` `x-launch` cut** for X virality AND (when submitting to Devpost/YouTube) a **52–90 s `16:9` `hackathon-demo` cut** from the exact same `facts.md` and captured media. Both share `cues.json` conventions and pass `launch qa`.
