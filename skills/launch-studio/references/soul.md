# Soul Cinema Mode (Hand-Made Tactile Craft, AV-Locked v2)

Use the `soul` template when the brief calls for the warmth and humanity of an Anthropic, OpenAI (Studio Dumbar), or Apple film: textured hand-made paper, living film grain, dip-pen ink, pointillist murmurations, and signified kinetic type.

## The Four Laws

1. **Hand-made, not rendered.** Textured paper (`Soul.makePaper`), living film grain (`Soul.makeGrain`), warm chiaroscuro light pool (`Soul.lightPool`), dip-pen wobble (`Soul.inkStroke`), and curved-arc pointillist morphs (`Soul.DotField`).
2. **One Cue Sheet, zero drift.** Author every stroke, morph, shatter, and word entrance in `cues.json` on an exact integer-frame tempo (`100 BPM = 36 f/beat` or `120 BPM = 30 f/beat`). Never hardcode timestamps in `scene.js` or audio scripts.
3. **A real dynamic arc with a deliberate breath.** Build from close-mic'd touch → heartbeat → invention motif → **~1 s near-silence & bare paper breath** → audio-reactive drop → ember loop back into frame 0.
4. **Audio-reactive & seek-independent.** Use `Soul.DotField.renderMorph(...)` (pure function of `t` — zero mutable seek history) and drive light-pool warmth, dot-field scale punches, and ink-ray swell directly from `Tel.kick(t)`, `Tel.bass(t)`, and `Tel.motif(t)`. Keep typography crisp and grounded.

## Key API (`assets/soul-canvas.js`)
- `Soul.makePaper(W, H, opts)` / `Soul.makeGrain({ seed, tiles })`
- `Soul.lightPool(ctx, x, y, r, opts)` / `Soul.vignette(ctx, W, H, opts)` / `Soul.iris(ctx, W, H, cx, cy, r)`
- `Soul.inkStroke(ctx, pts, { progress, width, color, seed, amp })` / `Soul.arcPts(cx, cy, r, a0, a1)`
- `Soul.sampleShape(drawFn, { step, scale })`
- `field.renderMorph(ctx, t, { fromTargets, toTargets, fromFill, toFill, progress, swirl, scale, color, alpha })`
- `Soul.drawWord(ctx, word, cx, cy, { size, weight, color, mode: 'ink'|'weight'|'breathe'|'shatter'|'tremble', t, seed, alpha, italic })`
