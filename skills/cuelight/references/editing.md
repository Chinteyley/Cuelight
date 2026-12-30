# Editing: cuts, carries, and sound across the join

A film can have great shots and still feel like slides. The usual cause is that nothing carries the eye or the ear from one shot into the next. This file covers the joins: when to cut, what holds attention across a cut, and what the sound does there. Each rule has a test you can run (`cue qa` → `qa-seams.png` and the `SEAMS` table) or a cue field that implements it.

## 1. Script the joins before the shots

- **Open on the chore, then the control.** The first shot shows a task the buyer wants gone. The next shows the exact control that removes it: a switch, a command, a click. Name the control in the treatment.
- **Each feature sets up the next.** Feature 1 leaves a problem that feature 2 solves. A tour of unrelated features has no joins to carry. Write the chain as one causal sentence (`storyboard.md`).
- **Compress repeated steps.** Skip steps the viewer can infer, and keep the same object in view while the angle changes. Show the click, then the result. When the wait in between is cut, show that time passed (`motion.md`, `timeMode: "skip"`).
- **Bring an earlier shot back wider.** Reuse a hook shot later with the camera pulled back so the new context reads (the callback). Same subject, new information.

## 2. When to cut

- **Cut early so the action lands on the beat.** Put the cut a few frames before the downbeat so the impact *after* the cut hits the beat. Use two events: a visual `cut` with `"nudgeFrames": -4` (range −2 to −8 at 60 fps), and the impact (visual + sfx) on the beat with no nudge. In the measured reference below, about half the cuts landed 0–130 ms before the beat and only 3% landed exactly on it.
- **Keep the pace steady, then break it once.** A regular cut rhythm earns one break: the twist or the punchline lands off the pattern, or after a held breath (`x-launch.md`, "protect a 0.5–1.0 s breath").
- **Cut every pause, then restore one.** Remove all dead air first. Put back only the pause that changes what the next line means.
- **Slow down when words need reading.** Typography sets the cut rate, not the music. `cue lint` warns when a line in `visual.text` gets less time than the reading floor in `type.md` (the longest of 0.83 s, 0.33 s per word, and 1 s per 20 characters).
- **Hold the big figure.** Only when a number IS the story: round 1 films all reached for a ticking counter or clock by reflex, and a blind judge called it a template tell. Then start a counter just before the milestone, climb into it, then hold the final number dead still for at least 1 s (`count_to` and `counter` from the kit). The hold is the payoff. Light and glow may breathe around it; the digits do not move.
- **Lock the line, swap one word.** A repeated sentence frame with one changing word ("in *my market*" → "in *fitness*") reads instantly. Hold the shared prefix and baseline, and change only the ending, over 4–8 frames.
- **A three-second stretch with only a cursor, a slow reveal, or a camera drift** needs another cut, a visible consequence, or a shorter stay. If the camera is the only thing moving, lock it.

## 3. Carry the eye across the cut

Name what stays put or keeps moving on both sides of every join. The `SEAMS` table measures it.

| Carry | How | Seam tag that confirms it |
| --- | --- | --- |
| **Match cut** | Put the main shape (circle, card, cursor, product outline) at the same position and size on both sides. | `match` (focal mass shifts < 8% of the diagonal) |
| **Same object, new state** | For a before/after, line up the outline so it reads as the same object repaired or changed. Keep the material, change the shape. | `match` |
| **Carried motion** | Match direction and speed across the cut, then decelerate into the title. Never cut from fast motion into a dead still frame unless the stop is the point (stop the motion on the hit). | `carried-motion` (pan speed within 60%, same direction) |
| **Cut through the gesture** | Cut mid-gesture (a swipe, a turn, a press) and finish the same gesture in the new location. | `carried-motion` or `match` |
| **Follow the cursor** | Across app or tab switches, the cursor keeps its screen position and path. | `match` |
| **Sound leads the look** | Start a sound before the picture moves (a whoosh before the pan, a voice or click before its face or window appears) so the eye is already looking there. | `sound-leads` (onset 2+ frames before the cut) |

Other focus tools:
- **One color for focus.** Mute the neighboring colors so one accent pulls the eye. Change that accent's position on the cut only when you want the eye to move.
- **Flash transitions** peak at about 85% white, so the picture shows faintly through and the light reads as real. A 100% white frame is a blank cut.
- **Compare every designed transition with a clean hard cut.** If the transition is more noticeable than the result it introduces, use the hard cut.

## 4. Sound across the cut

- **Solo effects test.** Listen to `.build/qa-foley-solo.mp4`, which plays the picture with the effects stem only. Remove any effect that fights the action or marks nothing on screen. Three layered hits on every beat read as noise, not emphasis.
- **Keep one pulse under uneven cuts.** Cuts can fall unevenly when the score's pulse stays steady. Keep `score.sections` drums continuous across act boundaries unless the drop is the point.
- **Pull the music back before the reveal,** softer and duller over about half a second (`score.dynamics`), where a real product sound can carry the beat by itself: a switch, a key, a confirm chime. Not to nothing: a hard stop is heard as a mistake (`life.md`, "Quiet").
- **Sound bridges.** One unbroken sound (`whoosh.long`, `riser`, a held pad) over two or three angles of the same move joins them into one action. The seam tag is `bridged`. An `audio-gap` (a dip of 12 dB or more on the cut) reads as the film being cut off, so make sure it is a breath you meant.
- **Move the sound with the object.** Pan follows the object's screen position (`audio.pan` from −1 to 1 at the cue's x position).
- **Reverb only on the tail.** The first hit stays dry and sharp. Foley gets a light room that starts about 19 ms after the attack (`synth.ts`, FDN). Don't stack a `whoosh.long` tail over a click's attack.
- **Phone-speaker check.** `.build/qa-phone.mp4` is the mix in mono, limited to 280 Hz–6.4 kHz. A cue you cannot hear there does not exist for most viewers.

## 5. Keep graphics on their own layer

Keep prices, numbers, names, and copy in data (`visual.text`, or constants at the top of the scene), never baked into captured footage or a screenshot. Then swapping a price, translating a line, or cutting a variant means editing text, not re-capturing. Captured UI is evidence; the claim drawn over it is a layer.

## 6. Survive the feed

X re-encodes uploads. A 4:5 upload plays at 320×400 (632 kbps), 480×600 (950 kbps), 720×900 (2.2 Mbps), or 1080×1350 (10.4 Mbps), and a phone on a weak connection starts on a low rung. `qa-strip-feed.png` shows the same tiles as `qa-strip.png` after the 480×600 rung. Grain, hairlines, thin serifs, and small UI text that turn to mush there are gone for that viewer. Keep what stays legible. Texture is a finish, never the carrier of meaning.

## 7. Study a reference

To learn an editor's choices from a film you admire:

```bash
cue study ref.mp4 [--bpm 120] [--crop 0,0,1,0.5]   # → $LAUNCH_HOME/studies/<name>/{seams.png,seams.json,contact.png}
```

`--crop x,y,w,h` (fractions) limits the analysis to the picture when a reference has an overlay or a caption bar. Without `--bpm`, the beat grid is estimated from the audio. Treat the `beat` offsets as relative: a consistent cluster (for example −2 to −4 f) is a real habit, and a uniform spread means the grid estimate is wrong.

Then:
1. Watch once with sound and once muted. Keep two lists: moments you admire and moments that fail.
2. Read `seams.png` cut by cut. For each admired join, ask what breaks if you remove the choice, what pulls you into the next shot (shape, motion, color, or sound leading), and when you would skip it.
3. Write the decisions as rules in this file or in the film's notes, in the same form as above: the choice, the test, and when to skip it. Keep reference frames and audio out of deliverables.

When a model that can watch video with sound is available (`delegate_task` to a multimodal provider), give it the reference and this brief: *go through the film with sound on; for each join, note what breaks if you remove the editor's choice, why it works, when to skip it, and how you'd spot the same problem in another edit.* No gate reads its answer.

### Measured reference (Dec 20 2026)

The thread's own example edit (the gethookd launch, 57.5 s, 30 fps, picture region cropped from its editor overlay), measured by `cue study`:

| Measure | Reference | will-it-pivot-v3 (ours) |
| --- | --- | --- |
| Hard cuts per minute | 31 | 5 (plus 4 soft joins) |
| Median shot | 0.73 s | 7.0 s between hard cuts |
| Cuts landing 1–8 frames (60 fps) before the beat | 47% | 0%: every seam lands exactly on the beat |
| Joins with focal mass held (`match`) | 83% | 33% |
| Joins with audio bridged | 73%, no gaps | 33%, one intended breath gap |
| Joins where a cue sound leads (off the drum grid) | 7% | 0% |

What it changes for us: nudge cuts 4–8 frames early, let a sound lead the biggest act change, and check `qa-seams.png` for any act boundary whose picture doesn't change for over 0.5 s. will-it-pivot-v3's `survey` act was declared at 5.00 s, but its picture still showed the hook frame at 5.50 s.

## Sources

- beegnyc, "teach an AI to edit like a human" thread, Dec 19 2026 (22 tutorial-derived editing choices) and the editor overlay of its example edit (x.com/beegnyc/status/2134363157141582132).
- cinetic 3.0.0 (Leonxlnx/cinetic at 3f7836b), `cinetic-studio/references/launch.md` and `directing.md`: name both sides of every join, compare against a hard cut, lock a camera that is the only actor, the reference-study protocol, and listening to effects alone and on a phone speaker.
