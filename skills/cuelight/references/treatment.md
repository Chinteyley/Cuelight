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

## Direction: what the film is made by

A film's colour and concept can be new while its hand stays the same: a new picture 60 times a second, one easing curve, hard cuts, the name and a line at the end. That hand is what people recognise. So before a scene is written, choose how this film moves, what its camera may do and what it never does, and hold to it.

### Find six, then let the owner point

Asked for ideas one at a time, everyone gives the likeliest ones. Write them all in one sitting, each with how likely it is, and choose by distance:

1. **Facts.** 8 to 12 things that are true of this product and not of its rivals, as someone who uses it would say them: what is touched, where, how long it takes, what it sounds like, what is awkward. No adjectives.
2. **Seeds.** About 40, in **one** session, each `fact × field × limit`. The field is one that makes things and isn't film or design: signal flags, shoemaking, stage crews, tide tables, museum labels. The limit is hard and can be checked: one lamp, five pictures a second, nothing leaves the table. After each, write the chance (0 to 1) that another agent with the same facts would come up with it. Drop what is over 0.10. When three in a row share a field, change fields.
3. **Directions.** Take the 8 to 10 that fit best and write each out whole (the table below). A direction no fact asks for is a costume: `because` names the fact.
4. **A character who acts in Blender** is pitched with stills instead, the ten of each idea side by side (`storyboard.md`, "Stories without words"), and a series once for all its films. For everything else **`cue pitch <film>`** makes `pitch/pitch.json` and a scene the first time. Put the facts, seeds and directions there. It codes each direction on 12 axes (space, camera, cadence, force and material weigh double), takes the six farthest from each other and from the last five films, and refuses a pair under 0.55 or one that shares both camera and force.
5. **Draw the same three seconds six ways**, the product's own moment, with the same events. Each cell gets its own function and its own layout, not a recoloured one. Look with `--at <event>` until each could be a different studio's work, then render.
6. **Show the owner `pitch/grid.mp4`.** Each cell is framed and heard once. They answer "4, with 2's sound"; `cue pitch <film> --take 4 --sound 2` writes that into `cues.json`. The numbers are those of the last grid drawn. It changes `direction`, the `style` of the score (and `treatment.palette` with it) and the sounds of events both share. An event's sound is replaced whole, so a `gain` you set by hand there goes too: take first, then balance. It prints each sound it replaced and what had no place, and leaves spoken lines alone. It refuses, changing nothing, when the film would fail lint or couldn't make its sound: first give the film the event the `break` names, and copy a cell's own sound files from `pitch/assets/` to `assets/`. Leave those files alone between drawing and taking: it reads them as they are now, not as they were heard.

`fit` (0 to 1) on a cell is how well it serves the product. It breaks ties; it doesn't outvote distance. Skip the pitch only when the owner already named a direction, or for another film in a series.

### Write it once, in `direction`

```json
"direction": {
  "name": "Stamp Room", "because": "every parcel is handled by four people", "from": "postal sorting offices", "limit": "two inks, nothing in between",
  "chance": 0.04, "hold": 5, "force": "step", "metres": 0.4,
  "space": "one sorting table from above", "camera": "locked", "light": { "side": -40, "kelvin": 4000, "sources": 1 },
  "materials": ["kraft paper"], "inks": ["#1D3A8A", "#C8452F"], "type": "rubber stamps", "words": "stamped verbs",
  "cuts": ["cut"], "sound": ["stamp thud", "paper"], "humour": "none",
  "never": ["dissolve", "glass", "spring"], "frameTell": "two inks on kraft", "secondTell": "every change is a thump",
  "break": { "event": "win", "rule": "hold", "to": 1 }
}
```

| Field | What it holds |
| --- | --- |
| `hold` | Frames each picture stays: 1 new every frame, 2 drawn animation, 5 puppets, 12 slides. The count starts again on every event, so a hit is never late |
| `force` | What moves things: `ease`, `pose`, `clockwork`, `swing`, `roll`, `slide`, `step` (`motion.md`). With numbers: `{ "law": "swing", "length": 0.6 }` |
| `metres` | How wide the frame's short side is in the story's world, so falling and swinging take the right time |
| `camera` | Starts with `locked`, `nudge` or `rail` when QA should measure it; any other words are for people |
| `inks` | Every colour the film may show. QA expects 85% of the picture in them or where two overlap |
| `never` | Kit calls, sounds, or plain words. Lint finds the first two in the scene and the sheet |
| `break` | The one rule the payoff breaks, once. A film in fives that turns smooth for one second needs no other effect |
| `frameTell`, `secondTell` | How to know this film from one frame, and from one second |

`cue lint` and `cue qa` hold the film to it. They warn; only a direction that contradicts itself stops a render. A film without the block is checked as before.

The example is there for its shape. Don't use it, and don't reuse a direction the studio has shipped.

## Sibling check (every film, before you choose)

Run `cue siblings <any film dir>` first. It lists what every film in the studio used: palette, tempo, key, drum feel, foley kit, voice, typeface, accent hues, rendered ground, layout, cut rhythm, and how it moves: cadence, force, camera, light side and whether it ends on a card. Two films for **different** products should differ on most of those axes, and `cue qa` flags a film that shares more than half of them with another product's film (`TOO CLOSE`). Films with the same `product` at the top of `cues.json` (not the one inside `treatment`) are a series and may share a world on purpose. `cue new` fills it from the film's name, so set it by hand in each film of a series.

**Inside a series,** the hero with what he always carries, the light, the lettering, the brand's colours and the product's screen repeat. A joke, obstacle, prop, place, camera idea or ending may appear twice, never three times. Keep a table before drawing, one row per film, published ones included: joke, obstacle, prop, place, camera idea, ending. Two films that share more than two columns are one film told twice: change the later one.

Diverge through the product, never by dealing random choices: a near-black dev-tool ground is fine for a dev tool, but then its type, layout, opening move, tempo and sound have to come from *this* product, not from the last film. The most common repeat is the "dark ground, brand pill top-left, headline over a UI card, mono labels, mint accent" tableau. If the siblings already show it, pick a different composition.

## Write it down

Declare every choice in `cues.json` → `treatment` (`cue new` writes the empty block, and `cue lint` fails the render until each field is filled and agrees with the cue sheet):

| Field | What it holds |
| --- | --- |
| `product`, `audience` | Who it's for, in one line each |
| `structure` | The film's shape, one of the archetypes below. `cue siblings` compares it, and also where the payoff falls (as a share of the film) |
| `hook` | The opening move in the first 0–3 s (not "headline slam") |
| `payoff`, `payoffShape` | The **event id** of the peak, and how the score meets it: `lift` (rises or breathes into it, the default), `release` (drops 3 dB+ out of the build onto it, for relief and calm), or `hold` (the score holds, and the picture does the work). QA checks the score stems for that shape and the picture for an arrival |
| `ground`, `type`, `layout` | The world: ground (hex), typeface, and the composition grammar (not "headline over card" by default) |
| `shine` | The one shiny surface in the film and why it shines, or `none` ("Shine and texture" below) |
| `texture` | The one texture and the real material it belongs to, or `none` |
| `palette`, `key` | `score.style` and the key/mode (`sound.md`) |
| `musicSource` | Starts with `synth`, `track` (licensed, `cue track`) or `generated` (`cue gen music`) |
| `musicBrief` | Optional: genre, instruments, mood, references for generated music (otherwise the palette's brief) |
| `voice` | `none` (text-only), or the voice and why |
| `signatureSound`, `signatureVisual` | The one sound and the one image people remember, both from the product |
| `ending` | How it lands and loops |

### Shine and texture

Viewers read all-over gloss as plastic and all-over grit as a filter. Both are choices you make once per film, in the treatment.

- **Shine:** at most one hero surface may be shiny (`"shine": "the coin, because it is polished gold"`). Everything else is matte or satin. How to light and shade it is in `baku-3d.md` §3.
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
| `raw-proof` | Full-bleed real UI or footage, edge to edge, cropped huge, no card | At most one large label at claim scale; no small corner chyron or text walls (`type.md`) |
| `split` | The frame divided: before/after, two users, input/output | Big 1–2 word labels only, no sentences, no periods |
| `voice-led` | The picture follows the speaker: cuts on phrases, macro on what's named | Captions are the copy (`captions`); on-screen type is rare |
| `poster` | Pure typography as the image: scale, crop, motion of letters | The words ARE the shot, set huge; no prop, no UI card |
| `object` | One product object or gesture in macro, lit like a product shot | One short line per act, never over the object |
| `diagram` | Big shapes, beams, and motion making the system visible at a glance | Visual motion carries the story; at most 1–2 huge labels, never tiny text inside every node (`type.md`) |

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
