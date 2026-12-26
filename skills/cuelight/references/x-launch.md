# Viral X Launch Video Playbook (2026 Empirical Craft)

Grounded in 2026 analyses of 1,075–3,498 real startup and indie launch videos on X (FORKOFF, Launch Archive, ShipScenes).

## 1. A common 4-beat structure (20–32 s · 4:5 or 1:1 · tempo from the brand)

This is one proven shape (`structure: arc`), not the only one. Round 1 films all followed it, with the payoff at 70–76% of the runtime, and a blind judge read that as one studio's template. Pick the archetype from the story (`treatment.md`, "Structure archetypes"): a cold open on the payoff, a countdown, one take, a before/after flip, a loop, call and response, or real time.

| Beat | Window | Job | What wins on X |
| --- | --- | --- | --- |
| **1. Kill-Shot / Anomaly Hook** | `0–3 s` | Stop the scroll muted | Declare the old way dead, OR show an undeniable contradiction (`"1 seat. 2 confirmed buyers. Both tests passed."`). Frame 0 IS the X thumbnail — never open black or on a logo. **Something the viewer can see has changed because of the product by 1 s**; a sentence that types itself in over a still picture is not that. |
| **2. Friction / Setup** | `3–7 s` | Ground the pain in 1–2 cuts | Show the broken state, slow terminal, or green tests lying before the tool steps in. |
| **3. Kinetic Live Proof** | `7–20 s` | Prove the product works, at real speed or visibly sped up (`motion.md`, "Tell the viewer how time runs") | Real product UI in the kit's windows and devices with anticipatory spring camera zooms (`≤ 2.0×`), synthetic cursor clicks synced to `ui.click` / `key.burst`, one clear before → after flip, and one memorable twist/detail. |
| **4. Clean Lockup + Loop** | `20–24 s` | Leave one repeatable line + URL | Brand name, single 5–8 word tagline, repo/site URL, subtle proof badge. Bring the name in during the last result, not on a card after it, and keep the loudest hit for the result. Hold ≥ 2 s while light/pulse stays alive; echo frame 0 for a clean X autoplay loop. |

## 2. Silent-First, Foley-Rewarded

- **Muted test:** Cover the audio and watch `qa-strip.png`. A stranger must immediately read what broke, what the product did, and what changed.
- **Unmuted reward:** Master around **`-13.5 LUFS`** (`≤ -1.0 dBTP`) so phone speakers punch cleanly. Pair every click, switch, violation, and verified fix with one dry tactile sound (`ui.click`, `ui.switch`, `alert.error`, `confirm.chime`). Protect a 0.5–1.0 s breath right before the climax flip!
- **Voice is a choice, not a default either way:** many top X developer launches (Perplexity Computer, Notion 3.0, Vercel v0) run on crisp typography, real UI and tactile foley. Narration wins when the film is a story, a demo that needs explaining at speed, or a product people talk to; a voice also frees the picture from carrying every word on screen. Whichever you pick, it shouldn't be because the last film did; voiced films always carry burned-in captions (`sound.md`, "Voiceover").

## 3. Phone-Scale Legibility (4:5 `1080×1350`)

- Headlines: `64–108 px` bold, high contrast (near-white on the film's own dark ground, or near-black on its own light ground, at the contrast `type.md` requires; the ground comes from the treatment, not from this file).
- **Never cram a dense multi-column 16:9 desktop screenshot into a vertical 4:5 or 9:16 crop.** Zooming into a wide 3-column dashboard leaves sliced neighbor columns and unreadable 8 px text. For vertical X feeds, either capture the live app in a narrow single-column viewport matched to the film's aspect, OR build clean, vector-sharp, animated UI surfaces (focused code editor + satellite card, live animated graph/cards, macro button/diff close-ups — Stageshow craft) using the product's authentic tokens and real data.
- **Vary the stage composition every act.** Never repeat the same top-pill + headline + rectangle box + bottom-pill layout across consecutive acts.
- Keep copy inside the central safe box (`x: 72–1008`, `y: 90–1240`) so X's bottom scrub bar and top chrome never cover key text.
