# Soul Cinema Mode (Hand-Made Tactile Craft, AV-Locked v2)

Use this mode when the brief calls for the warmth and humanity of an Anthropic, OpenAI (Studio Dumbar), or Apple film: paper, dip-pen ink, pointillist murmurations, and signified kinetic type.

## The Four Laws

1. **One real material.** Pick the single texture this story is made of and use only its tool: paper someone writes on (`sheet`), ink someone draws (`pen`), or film someone shot (grain, as a shader). Everything else in the frame stays clean. Declare it as `treatment.texture` (`treatment.md`, "Shine and texture"). A pool of light is a light, not a texture: use it only where the scene has a lamp, window or flame.
2. **One Cue Sheet, zero drift.** Author every stroke, morph, shatter, and word entrance in `cues.json` on an exact integer-frame tempo (`100 BPM = 36 f/beat` or `120 BPM = 30 f/beat`). Never hardcode timestamps in the scene.
3. **A real dynamic arc with a deliberate breath.** Build from close-mic'd touch → heartbeat → invention motif → **~1 s near-silence & bare paper breath** → audio-reactive drop → ember loop back into frame 0.
4. **Audio-reactive & seek-independent.** Every part is a function of time, so drive a flock's size, ink swell, or the scene's own light directly from `tel.kick(at)`, `tel.bass(at)`, and `tel.motif(at)`. Keep typography crisp and grounded.

## The tools (`launch parts kit`)
- **Paper:** `sheet` (torn or cut, with grain), `tape`, `sticker`, `stamp`.
- **Ink:** `pen` draws through points as if by hand, `loop_around` circles a thing, `pen_arrow` and `pen_tick` point and check.
- **Dots:** `dots_over` scatters, `dots_in` fills letters or a logo, and `flock` flies one picture into the next.
- **Words:** `lay` and `reveal`, letter by letter where a word is being written.
