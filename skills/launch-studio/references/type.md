# Type

Every film is read on a phone first, usually muted. Type carries the story when the sound is off, so each line has to be large enough, high-contrast enough, and on screen long enough to read at 393 px wide.

## Sizes are set for a phone

A phone shows the frame about 393 pt wide. One point is `canvas width ÷ 393` px: 2.75 px at 1080 wide and 4.9 px at 1920 wide. Each floor applies **after** the camera's scale, so a line that is pushed out by a `UIStage` zoom-out has to stay above it.

| Role | What | Floor | 1080 wide | 1920 wide | Min contrast |
| --- | --- | --- | --- | --- | --- |
| `hero` | The stake in the hook, and what lands on the peak | 50 pt | 137 px | 244 px | 3 : 1 |
| `claim` | A claim, a step of the story, the closing line | 28 pt | 77 px | 137 px | 3 : 1 |
| `copy` | Every other line (the default) | 15 pt | 41 px | 73 px | 4.5 : 1 |
| `ui` | Product UI the viewer must read: names, numbers, links | 11 pt | 31 px | 54 px | 4.5 : 1 |

- **Any text that carries an idea is copy,** whatever draws it: a canvas line, an HTML element in a composition, a card label, or a field in captured UI. Text the viewer doesn't need to read (ghosted lists, UI texture) can go smaller. Name its size constant `GHOST_*` in `scene.js` so a reviewer knows it's meant to be smaller.
- **Text inside a capture** (screen recordings and screenshots) is measured by hand. Use `hyperframes snapshot` at the shot's first and last held frames, and check that the decisive value's capitals stand at least 0.7 × the `ui` px (21.2 px at 1080 wide, 37.7 px at 1920). Size it at capture (`capture.md`), not with a camera push past 1.5×.
- **A hero is at rest by 1.0 s.** A hero need not be type: an object, a numeral, or the product can take the role when it spans 60% of the frame's width.
- **A line that won't fit at its floor has too many words.** Cut words or push the camera in. Never shrink it.
- **Contrast is measured on the rendered frame,** not on swatches. A gradient, footage, particles, or `Tel.*` light pools that pass behind the type can drop it below the floor. Check the dimmest frame of every hold on a snapshot. If it's close, add a plate, a scrim, or a text shadow (`0 2px 24px rgba(0,0,0,.55)` on dark grounds), or change the ink.
- **Copy stays crisp.** `Tel.kick` may punch light, glow, and scale on the *ground*. Headline type does not shake, blur, or pulse in size while it is being read.
- **Safe box (4:5):** keep copy inside `x 72–1008`, `y 90–1240`, so X's top chrome and bottom scrub bar never cover it (`x-launch.md`).

## Declare every line in `cues.json`

Put the line on the event that brings it on screen:

```json
{ "id": "claim.fit", "at": "9:1", "durBeats": 4, "visual": { "kind": "type", "text": "Fits with 2 mm to spare." } }
```

`launch lint` warns when a line's hold (the time until the next `visual.text` event, or `visual.holdBeats` when the line leaves earlier) is shorter than the hold floor below. `durBeats` is the entrance, not the hold. Keeping the words in data also lets you swap a price or a translation without touching the drawing code (`editing.md` §5). Read the text in the scene from `Cue.get(id).visual.text` instead of retyping it.

## Hold floor

After its entrance settles (`motion.md`), a line stays readable for at least the longest of:

- 0.83 s
- 0.33 s per word
- 1 s per 20 characters

That is the floor. Aim for about 3 words per second plus 1 s. When the music doesn't give a line enough time, cut words; don't stretch the hold past the beat that needed to move.

Between its rest and its exit, a line keeps one opacity and the same outlines. It may ride a slow camera move, but nothing faster than about 6% of the frame width per second.

## Choosing the face

The brand's own family comes first, from its site's CSS. Without one, the treatment's type voice picks the face: a neo-grotesk reads neutral and exact, a humanist sans warm, a geometric sans friendly, a serif editorial, a mono technical, a condensed display loud, a rounded face soft. A product in two languages takes a family that sets both scripts (for example Kantumruy Pro or Noto Sans Khmer beside Latin).

- Put the font files in `assets/fonts/` (static `.woff2` or `.ttf`, one file per weight) and load them with `@font-face` in the composition. Keep the OFL license beside them. Never load fonts from a CDN at render time.
- Await fonts before the first draw. The starter `init()` already does `await document.fonts.ready`. For canvas text, also force-load each face you use (`await document.fonts.load('700 96px "Brand"')`), because canvas never triggers a font load and silently falls back to a system face.
- Check the hook snapshot for fallback glyphs (a serif `g`, or wrong digit shapes). A fallback means the face didn't load.

## Weight, leading, tracking

- **Weight:** one weight for copy (500 where the family has it) and one heavier weight for emphasis. Leave weights under 400 out; they break up at phone size after X's re-encode (`qa-strip-feed.png`).
- **Leading:** canvas has no line height, so step `y` yourself: 1.15–1.2 × size for titles, 1.25 for body, 1.3 for captions. HTML compositions set `line-height` the same way.
- **Tracking:** tighten large titles by at most 0.015 em, and open small labels slightly. Canvas takes `ctx.letterSpacing = '-1.2px'` (Chrome) and HTML takes `letter-spacing`, both in px, so multiply the em value by the size.
- **Numbers that change** (counters, prices, timers) use tabular figures, so the width never jitters. In HTML use `font-variant-numeric: tabular-nums`. On canvas, use a mono face, or draw each digit in a fixed-width slot. Pair with `Kinetic.counterValue` to climb and hold.

## Drawing text in HyperFrames

- **Canvas (`scene.js`):** `Kinetic.slam`, `Kinetic.pill`, and `Soul.drawWord` handle entrances. For your own lines, measure with `ctx.measureText(text).width`, wrap by words yourself, and set `textBaseline = 'middle'` or `'alphabetic'` deliberately, so the measured box and the drawn ink agree.
- **HTML in a composition:** real CSS layout, wrapping, and `font-feature-settings`. Animate it with GSAP on the composition timeline, from `Cue.t(id)` values read at build time. Text that animates on its own is its own element.
- **Captions for voiceover** are copy: same floors, same contrast, and a plate when they sit over footage. Drive them from the voice line's word timings (`sound.md`, "Voiceover").
