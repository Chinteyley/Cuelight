# Treatment

The treatment locks the film's hook, brand world, and signature craft before writing code. Every choice should feel unmistakably built for *this* product and its audience.

## Start from real brand material

Collect concrete facts from the product and audience before picking colors or layouts:

- **Brand identity:** exact primary/accent hex colors, logo geometry, font family, and dark/light personality.
- **Real UI or objects:** the product's actual screens, hardware, materials, symbols, or everyday context.
- **Audience & feed context:** what viewers in this feed already scroll past without noticing, so your first second cuts through.
- **Destination:** X/LinkedIn/IG (`1:1` or `4:5`), Reels/TikTok/Shorts (`9:16`), or YouTube/web hero (`16:9`).

## Three creative decisions

### 1. The Hook (0–3 s)
Pick one crisp opening mechanism that stops a thumb immediately:
- **Visual spectacle / macro reveal:** a bold sculptural object or mechanical motion alive on frame 0.
- **Relatable tension or comedy:** a sharp everyday annoyance or friction that the product resolves.
- **Bold live proof:** a real metric, broken state, or live action on screen demanding a payoff.
- **Curiosity / perceptual twist:** a visual puzzle, pattern, or provocative claim resolved seconds later.

### 2. The Brand World
Choose ground, palette (~3 brand colors + neutrals), typography, and camera grammar that authentically serve **this** brand:
- Dark mode needs strong contrast (white or near-white primary text, crisp brand accents, never muddy gray on gray).
- Match type voice to brand character (geometric/neo-grotesk for modern software, serif for editorial, mono for developer telemetry, condensed display for punchy promos).
- **Brand fit outranks artificial novelty.** Never force a dark-mode developer or fintech brand onto beige parchment or pastel pink solely to differ from an unrelated prior film.

### 3. The Signature Craft
Give the film **one product-motivated centerpiece** viewers remember and share — invented from what *this* product actually does:
- **Physical mechanism:** a real kinetic metaphor drawn from the product (e.g., mechanical lens shutter, braided audio waveform, folding blueprint, precision hardware assembly).
- **Sculptural 3D:** perspective-projected, dynamically lit 3D hardware, materials, or emblems.
- **Custom shader / optical surface:** anodized metal, glass refraction, halftone print development, or volumetric light.
- **Interactive / rewatch hook:** a perceptual trick, micro-detail, or seamless loop that rewards rewatching.
- **Signature sound:** a real product switch, acoustic chime, or rhythmic motif woven into the mix.
- **Hand-made soul (Anthropic/OpenAI/Apple-style):** warm paper or dip-pen ink, pointillist dust morphing between shapes, signified kinetic type, and tactile foley — via the Soul Cinema Toolkit (`references/soul.md`) for manifesto and emotional brand films.

## Sibling check (every film, before you choose)

Run `launch siblings <any film dir>` first. It lists what every film in the studio used: palette, tempo, key, drum feel, foley kit, voice, typeface, accent hues, rendered ground, layout and cut rhythm. Two films for **different** products should differ on most of those axes, and `launch qa` flags a film that shares more than half of them with another product's film (`TOO CLOSE`). Films of the same product (`product` in `cues.json`) are a series and may share a world on purpose.

Diverge through the product, never by dealing random choices: a near-black dev-tool ground is fine for a dev tool, but then its type, layout, opening move, tempo and sound have to come from *this* product, not from the last film. The most common repeat is the "dark ground, brand pill top-left, headline over a UI card, mono labels, mint accent" tableau. If the siblings already show it, pick a different composition.

## Write it down

Declare every choice in `cues.json` → `treatment` (`launch new` writes the empty block, and `launch lint` fails the render until each field is filled and agrees with the cue sheet):

| Field | What it holds |
| --- | --- |
| `product`, `audience` | Who it's for, in one line each |
| `structure` | The film's shape, one of the archetypes below. `launch siblings` compares it, and also where the payoff falls (as a share of the film) |
| `hook` | The opening move in the first 0–3 s (not "headline slam") |
| `payoff`, `payoffShape` | The **event id** of the peak, and how the score meets it: `lift` (rises or breathes into it, the default), `release` (drops 3 dB+ out of the build onto it, for relief and calm), or `hold` (the score holds, and the picture does the work). QA checks the score stems for that shape and the picture for an arrival |
| `ground`, `type`, `layout` | The world: ground (hex), typeface, and the composition grammar (not "headline over card" by default) |
| `shine` | The one shiny surface in the film and why it shines, or `none` ("Shine and texture" below) |
| `texture` | The one texture and the real material it belongs to, or `none` |
| `palette`, `key` | `score.style` and the key/mode (`sound.md`) |
| `musicSource` | Starts with `synth`, `track` (licensed, `launch track`) or `generated` (`launch gen music`) |
| `musicBrief` | Optional: genre, instruments, mood, references for generated music (otherwise the palette's brief) |
| `voice` | `none` (text-only), or the voice and why |
| `signatureSound`, `signatureVisual` | The one sound and the one image people remember, both from the product |
| `ending` | How it lands and loops |

### Shine and texture

Viewers read all-over gloss as plastic and all-over grit as a filter. Both are choices you make once per film, in the treatment.

- **Shine:** at most one hero surface may be shiny (`"shine": "the M Coin, because it is polished gold"`). Everything else is matte or satin. How to light and shade it is in `baku-3d.md` §3.
- **Texture:** at most one source, tied to a real material in the story (`"texture": "the paper of her old journal"`). If the story has no such material, write `none`.
- **Wear goes where hands and edges touch:** corners, keycaps, a door handle, a page's thumb edge. Never spread evenly over the frame.
- **No full-frame grain, dust or scratches on UI.** Product screens stay exactly as captured.

### Structure archetypes

Pick the shape from the product's story, and differ from the siblings. Round 1 of the Dec 2026 hill climb showed every film defaulting to the same arc, with the payoff at 70–76% of the runtime and a playful coda:

| Archetype | Shape | Payoff sits |
| --- | --- | --- |
| `arc` | Hook → friction → proof → payoff → lockup (the classic) | 65–80% |
| `cold-open` | Open ON the payoff, then show how it happened | 0–10%, restated at the end |
| `countdown` | N items or steps, each one a hit, the last one the twist | the last item |
| `one-take` | A single continuous camera move or UI session, no cuts | wherever the move resolves |
| `before-after` | One frame split or flipped: the old way, then the new | the flip, often at 40–55% |
| `loop` | It ends exactly where it starts, with something changed | the seam |
| `call-response` | Line and answer alternate (voice/text, problem/fix) | the last answer |
| `real-time` | A clock on screen and the film is that clock | the deadline |

### Staging and copy grammars

The structure says *when* things happen; the staging grammar says what the frame looks like and how words sit in it. One implicit grammar (editorial serif headline, a period at the end, one centered object, a counter, a cute coda) made a whole round read as one studio. Pick one deliberately:

| Grammar | Frame | Words |
| --- | --- | --- |
| `raw-proof` | Full-bleed real UI or footage, edge to edge, no card | A small corner chyron in mono; no hero headline at all |
| `split` | The frame divided: before/after, two users, input/output | Labels only, no sentences, no periods |
| `voice-led` | The picture follows the speaker: cuts on phrases, macro on what's named | Captions are the copy (`captions`); on-screen type is rare |
| `poster` | Pure typography as the image: scale, crop, motion of letters | The words ARE the shot, set big; no prop, no UI card |
| `object` | One product object or gesture in macro, lit like a product shot | One short line per act, never over the object |
| `diagram` | Lines, nodes and arrows drawn on beat, the system made visible | Annotations attached to the drawing, not floating titles |

Write the grammar into `layout` in the treatment. A grammar the last two films used is worn; the copy rules (periods or not, sentence or fragment, case) follow the grammar, not the house habit.

Mirror it in prose when you brief someone:

```markdown
## Treatment
- **Mode & Engine:** <Brand / Launch | Product Proof> (<2D | 2D and 3D | captured footage>) · <W×H> · 60 fps · <~Ns>
- **Hook:** <what stops the scroll in 0–3 s>
- **Brand World:** <ground, exact hex palette, type voice, mood>
- **Signature Craft:** <the product-motivated visual/sonic centerpiece>
- **Audio:** <BPM, `score.style` palette or a fitted track, key and mode, signature sound, voiceover or text-only (`sound.md`)>
```
