# Pacing

Feed viewers decide in **0.5 seconds** whether to stay or scroll. Strong launch films feel brisk without feeling frantic because they alternate **tension and release**.

## Feed-first runtime targets

| Mode | Target runtime | Why |
| --- | --- | --- |
| **Brand / Launch / Viral** (X, IG, LinkedIn) | **18–32 s** | High completion rate, easy rewatches, zero padding |
| **Product Proof / Demo** | **22–38 s** | Room for a real run + decisive payoff without dragging |
| **Deep walkthrough** (only when explicitly requested) | **40–60 s** | Pass `--long` to `video_qa.py`; every extra 10 s must earn a genuinely new scene |

Avoid 50–60 s cuts built from slowly swapping static cards. If a scene adds no new visual or emotional information, tighten it.

## Rhythm by mode

### Brand / Launch rhythm (tension → release)
```
HOOK (3–5 s)       → Immediate thumb-stop (spectacle, contrast, comedy, or curiosity)
SHIFT (3–5 s)      → High-energy transition into the brand's visual world
SHOWCASE (6–10 s)  → 2–3 crisp hero moments with distinct visual framing
PEAK / TWIST (4–6s)→ Climax, perceptual payoff, or punchline callback
RESOLVE (2.5–4 s)  → Iconic brand lockup + clean audio decay
```

### Product Proof rhythm (story → action → evidence)
```
STAKE (2–4 s)      → Real problem or live question framed clearly at phone size
ACTION (8–16 s)    → Real captured product run advancing step by step (held camera, active UI)
PAYOFF (3–5 s)     → Decisive product result held legibly on the real surface
CLOSE (2.5–4 s)    → Crisp product line + mark
```

## Five pacing rules that hold across both modes

1. **Move by 0.5 s.** Frame 0 is composed and legible, and visible motion or narrative tension starts immediately.
2. **Transform the stage, not just the heading.** A real pattern break shifts space, scale, material, or lighting — not slapping a flat solid color flood behind a static card.
3. **Keep the climax alive.** Hold climax copy steady for **2–3 s** while its focal subject (3D lighting sweep, subtle motion, ambient particles, or live UI state) keeps breathing.
4. **Cut dead holds.** On UI demos, hold `1.0–1.5 s` after a decisive result settles, then move on. Trim or synthesize audio to fit the film rather than stretching dead holds to fill a stock track's bars.
5. **Short, confident close (2.5–4.0 s).** Resolve cleanly on the final musical phrase so loops feel natural.

## Continuous vs Montage

| Format | Shape | Best for |
| --- | --- | --- |
| **Montage / Multi-Act** | Distinct visual acts joined by beat-timed cuts, match cuts, or physical transitions | Brand launches, viral social films, multi-feature showcases |
| **Continuous Camera** | One smooth camera gliding over a UI or 3D stage (with 1–2 optional impact cuts) | Clean SaaS UI walkthroughs (Linear / Vercel style) |

## Matching a reference film

Extract cut rhythm and loudness from a user-supplied reference without copying its brand look:

```bash
ffmpeg -i ref.mp4 -an -vf "select='gt(scene,0.3)',metadata=print:file=-" -f null - 2>/dev/null | grep -o 'pts_time:[0-9.]*'
ffmpeg -i ref.mp4 -vn -af ebur128=peak=true -f null - 2>&1 | tail -12
```
