# Storyboard

Plan the film in **3–5 distinct visual acts** before writing animation code. Match the narrative shape to your chosen mode (`SKILL.md`, Step 0).

## Branch A: Brand / Launch / Viral Narrative

Built to stop a stranger's thumb, trigger emotion or delight, and make the brand unforgettable (**18–32 s**):

1. **Act I — The Hook (3–5 s):** Grab attention immediately through spectacle, relatable friction, comedy, or curiosity. A dry `"Category: X. Benefit: Y."` banner on frame 0 is unnecessary when a sharp visual or story hook holds attention better.
2. **Act II — The World Shift (3–5 s):** Move decisively into the brand's own visual universe through a product-motivated transition (macro dive, lighting shift, material transformation, or match cut).
3. **Act III — The Hero Showcase (6–10 s):** Deliver 2–3 brisk, distinctly framed hero moments showing what makes this brand or product extraordinary.
4. **Act IV — The Climax / Rewatch Hook (4–6 s):** Land the emotional payoff, visual surprise, or interactive twist that rewards rewatching and sharing.
5. **Act V — The Brand Close (2.5–4.0 s):** Clean, unmistakable brand lockup + one sharp line that resolves cleanly into the loop.

### Stories without words

A character film is watched muted, so one picture has to hold three things: what he wants, what stops him, and him failing. Put the camera where the goal and the obstacle are both visible; the staging that did this scored clear 8 of 10 where two others got 5 to 7.

Then show ten stills to somebody who knows nothing and ask: **"Why doesn't he just...?"** Close every easy way out they name, or change the obstacle. Do this on drawings or rough stills, before any set is built.

## Branch B: Product Proof / Demo Narrative

Built for developer tools, SaaS launches, and hackathon demos where real product output is the proof (**22–38 s**):

- **Causal story:** one sentence (`<who> wants <stake>, until <product acts>, then <steps>, so <payoff>`), never a disconnected feature tour.
- **Real captured evidence:** show the product's actual documented UI or CLI from **one real run** (`references/capture.md`), sized at capture so decisive values read cleanly at 393 px phone width.
- **Visible cause and effect:** show the action and its result arriving on the same surface — cover the headline on the peak frame and confirm the UI itself still proves the claim.
- **Early clarity:** within 3–5 s, a cold viewer understands what the product is and what's at stake.
- **Tight payoff:** hold the decisive proof legibly for 2–3 s, followed by at most one crisp claim and a short close (`≤ 4 s`).

## Universal anti-slide rules (both branches)

- **Big visuals, one glance (`type.md`):** every act communicates through one large visual at one focal spot so the viewer never has to think or move their eye around the frame. Keep on-screen copy to at most one short phrase (2–6 words) or one big figure per beat — never walls of code, terminal logs, kicker pills, subtitle sentences, or multi-stat footers.
- **One focal subject per act** with real visual craft (depth, light, motion, 3D geometry, or crisp cropped UI) — never a repeating template of "big number left + dark card right + flat color flood".
- **Shift framing and space** between acts so the film feels directed, not like slides in a deck.
- **Earn every second:** cut any beat that repeats information already read.

## Act table format (example: hardware synth launch)

```markdown
| Time | Beats | Act | Visual & Craft | Copy | Audio Cue |
| --- | --- | --- | --- | --- | --- |
| 0.00–3.80 | 0–8 | I. Tactile Hook | Macro 3D aluminum encoder clicking into focus under a large soft window light | "Touch sound." | Crisp mechanical click + warm analog sub swell |
| 3.80–8.55 | 8–18 | II. Signal Alive | Pull-out revealing live glowing OLED waveform reacting to knob twist | "Zero menus." | Filtered arpeggio opening on downbeat |
| 8.55–16.15 | 18–34 | III. Sculpted Craft | 3 fast macro angles: brushed chassis, velocity pads, USB-C pocket size | "Pocket studio." | Tight groove + percussive hits |
| 16.15–20.90 | 34–44 | IV. Climax | Full-bleed live beat drop lighting up every LED key in real time | "Play anywhere." | Full chord bloom + harmonic chime |
| 20.90–24.00 | 44–50 | V. Close | Clean silhouette + bold wordmark on matte charcoal | "KINETIC-1" | Clean reverb tail to silence |
```

Each row becomes `cues.json`: the `Time` column becomes `acts[].from/to` in `bar:beat`, each `Audio Cue` becomes an event with `audio`, and each `Copy` line becomes that event's `visual.text`. Add a `Carry` note per act change (match shape, carried motion, sound leads, or bridge; `editing.md` §3).
