# Type

Every film is watched on a phone first, usually muted. **Big visuals carry the story; words only name what the picture can't show.** Every frame must land in **one glance**, so the viewer never has to squint, think, or move their eye around the screen.

## One glance

- **Big visuals over walls of text:** show the change, contrast, or mechanism visually (scale, motion, before/after state, 3D or bold geometry) instead of explaining it in sentences. Put commands, specs, benchmarks, and disclaimers in the post text or README, never on the video.
- **One focal spot per frame:** anchor the visual and any words where the viewer is already looking (`life.md`, Law 5). Avoid stacking a top pill + headline + subtitle + side panel + bottom footer that forces the eye to scan across the frame.
- **Hard copy budget:** at most **one short phrase (2–6 words) or one hero figure with a 2–3 word label** per beat, set at `hero` or `claim` scale. Cut kicker pills, explanatory subtitles, bottom footnotes, multi-column stat strips, and tiny labels inside nodes or bars.
- **No readable walls of code, logs, or grids:** do not drop multi-line code editors, scrolling terminal transcripts, dense tables, or grids of labeled cards into a launch or motion-graphics cut. When real product UI or CLI output is the proof, crop to **one huge decisive value or state change**, or turn the mechanism into a big visual instead.
- **Kill small text instead of shrinking it:** if a secondary label needs to drop under the floor below to fit, delete it rather than making it tiny.

## Sizes are set for a phone

A phone shows the frame about 393 pt wide. One point is `canvas width ÷ 393` px: 2.75 px at 1080 wide and 4.9 px at 1920 wide. Each floor applies **after** the camera's scale, so a line that is pushed out by a camera zoom-out has to stay above it. Treat `hero` and `claim` as the default for authored text; reach for `copy` or `ui` only for an unavoidable single label or cropped product value, never for subtitles, pills, or multi-line blocks.

| Role | What | Floor | 1080 wide | 1920 wide | Min contrast |
| --- | --- | --- | --- | --- | --- |
| `hero` | The stake in the hook, and what lands on the peak | 50 pt | 137 px | 244 px | 3 : 1 |
| `claim` | A claim, a step of the story, the closing line | 28 pt | 77 px | 137 px | 3 : 1 |
| `copy` | Unavoidable single supporting label (floor, not default) | 15 pt | 41 px | 73 px | 4.5 : 1 |
| `ui` | Cropped product UI value the viewer must read | 11 pt | 31 px | 54 px | 4.5 : 1 |

- **Every authored string obeys its floor,** whatever draws it: a headline, a badge, a node label, or a bar caption. Delete decorative micro-text instead of setting it tiny; if a product-UI frame needs quiet background structure around one cropped focal value, draw bare placeholder bars or real zoomed UI chrome rather than unreadable words.
- **Text inside a capture** (screen recordings and screenshots) is measured by hand. Take `cue still` at the shot's first and last held frames, and check that the decisive value's capitals stand at least 0.7 × the `ui` px (21.2 px at 1080 wide, 37.7 px at 1920). Size it at capture (`capture.md`), not with a camera push past 1.5×.
- **A hero is at rest by 1.0 s.** A hero need not be type: an object, a numeral, or the product can take the role when it spans 60% of the frame's width.
- **A line that won't fit at its floor has too many words.** Cut words or push the camera in. Never shrink it.
- **Contrast is measured on the rendered frame,** not on swatches. A gradient, footage, particles, or `tel.*` light pools that pass behind the type can drop it below the floor. Check the dimmest frame of every hold on a snapshot. If it's close, add a plate, a scrim, or a text shadow (`0 2px 24px rgba(0,0,0,.55)` on dark grounds), or change the ink.
- **Copy stays crisp.** `tel.kick` may punch light, glow, and scale on the *ground*. Headline type does not shake, blur, or pulse in size while it is being read.
- **Safe box (4:5):** keep copy inside `x 72–1008`, `y 90–1240`, so X's top chrome and bottom scrub bar never cover it (`x-launch.md`).

## Declare every line in `cues.json`

Put the line on the event that brings it on screen:

```json
{ "id": "claim.fit", "at": "9:1", "durBeats": 4, "visual": { "kind": "type", "text": "Fits with 2 mm to spare." } }
```

`cue lint` warns when a line's hold (the time until the next `visual.text` event, or `visual.holdBeats` when the line leaves earlier, or stays up while the next one joins it) is shorter than the hold floor below. `durBeats` is the entrance, not the hold. Keeping the words in data also lets you swap a price or a translation without touching the drawing code (`editing.md` §5). Read the text in the scene with `f.words(id)` instead of retyping it.

## Hold floor

After its entrance settles (`motion.md`), a line stays readable for at least the longest of:

- 0.83 s
- 0.33 s per word
- 1 s per 20 characters

That is the floor. Aim for about 3 words per second plus 1 s. When the music doesn't give a line enough time, cut words; don't stretch the hold past the beat that needed to move.

Between its rest and its exit, a line keeps one opacity and the same outlines. It may ride a slow camera move, but nothing faster than about 6% of the frame width per second.

## Choosing the face

The brand's own family comes first: find the font file in its app or site, name it and its licence in the treatment, and ask the owner when it isn't an open one. It goes on signs, props and 3D letters too, a little heavier than on screen; check from the farthest camera that the holes in `e` and `a` stay open. Without a brand family, the treatment's type voice picks the face: a neo-grotesk reads neutral and exact, a humanist sans warm, a geometric sans friendly, a serif editorial, a mono technical, a condensed display loud, a rounded face soft. For a product in two languages, ask the owner: one in the picture and the other in the post text is the calmer default. For both in the picture, take a family that sets both scripts (Noto has one for nearly every script).

- Put the font files in `assets/fonts/` (`.ttf`, `.otf` or `.woff2`) and use them by family name: `font("Kantumruy Pro", 96.0, weight: 700.0)`. Keep the OFL license beside them.
- Check the hook snapshot for fallback glyphs (a serif `g`, or wrong digit shapes). A missing family stops the render, but a face without the script you set borrows another one silently.

## Weight, leading, tracking

- **Weight:** one weight for copy (500 where the family has it) and one heavier weight for emphasis. Leave weights under 400 out; they break up at phone size after X's re-encode (`qa-strip-feed.png`).
- **Leading:** 1.15–1.2 × size for titles, 1.25 for body, 1.3 for captions.
- **Tracking:** tighten large titles by at most 0.015 em, and open small labels slightly. `tracking` is in ems: `font("system", 112.0, tracking: -0.015)`.
- **Numbers that change** (counters, prices, timers) use tabular figures, so the width never jitters. `counter` and `tabular(face)` do this; pair with `count_to` to climb and hold.

## Drawing text

- **Entrances:** `lay` sets a block inside a rectangle with balanced lines, and `reveal` brings it in by word, letter or line. `highlight`, `underline`, `swap` and `type_on` cover the rest (`cue parts kit`).
- **By hand:** `c.text(...)` draws one line on its baseline and returns its width.
- **Captions for voiceover** are copy: same floors, same contrast, and a plate when they sit over footage. Drive them from the voice line's word timings (`sound.md`, "Voiceover").
