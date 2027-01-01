# The native engine: scenes in Blood

New films are drawn by Cuelight's own renderer. A film is `cues.json` (every time and every word) plus `scene/scene.blood` (a function that paints any moment). `cue` compiles the scene to a small program and draws it on the GPU: no browser, one process. A 24-second 2D film at 1080×1350 renders in about 10 s and 300 MB, graphics memory included; 3D takes about 1.5 GB, and 5 to 6 GB at 1920×1080, where cleaning the grain needs most of it.

Films with an `assets/scene.js` were made for the browser. `cue render` still renders those with the old engine (`hyperframes-engine.md`); don't convert one unless asked.

## The loop

```bash
cue check  <film>                       # compiles, walks every frame, names each mistake
cue still  <film> win.1+0.4             # one frame
cue sheet  <film> win.1-3f..win.1+0.6/12   # a move, frame by frame, each labelled
cue render <film> --preview             # full size in seconds, 3D rasterized, to .build/preview.mp4: for motion and framing
cue render <film> --draft               # half size, no motion blur, grainy traced 3D, to the same place
cue render <film>
```

A still takes under a second after an edit, so look at every change. Use `sheet` over the start and end of a move to judge motion; a single still can't show it. Read each picture before going on.

A second render draws the frames that changed, plus the unchanged ones after them up to the next key frame (about half a second of film), and takes the rest from the last one. A new sound redraws nothing unless the picture follows the music, a new word only its own stretch; the last line says how many it reused. It compares what is really in a frame (pictures, footage, fonts, shaders, models, settings, the engine) and draws whatever it isn't sure of. `--fresh` draws everything.

A moment is an event id (`win.1`, `win.1+0.4`, `win.1-6f`), a bar and beat (`3:1`), `0`, `2.5s`, `90f` or `end`. `--out` is relative to the film. `<film>` is a folder, or the name of one in `films/`.

`cue check` is the seek test too: a scene can't read a clock, a file or a random number, so every frame is the same however you reach it.

## Find a part before drawing one

```bash
cue parts            # the shelves
cue parts kit        # every ready-made part, one line each
cue parts kit.window kit.Window     # options, defaults and source
```

The kit has moving type and captions, letters on paths, morphs and keyframes, app windows, browsers, phones and tablets, terminals and code editors, chats and notifications, a cursor and a touch, a camera, spotlights and callouts, clocks and calendars, paper and pen, charts, cuts and end cards. The files open with an example. In a terminal script, `Say.At` holds the next step until a second you give, so an answer prints on its cue, and `Say.Prompt` changes the prompt. Parts have no house look: pass colours and faces from the treatment.

## A scene

```blood
/// Opening the kit's namespace lets every part go by its bare name: Blood has no imports.
namespace kit

pub struct Orders { cue: cues.Cue, claim: cues.Event, tap: cues.Event, line: str }

/// Looks up every cue and every word once, so a misspelt id is an error before the first frame.
pub fn orders_setup(move f: film.Film) -> Orders fails { cues.Error } {
    Orders { claim: f.cue.event("claim")?, tap: f.cue.event("tap")?, line: f.words("claim")?, cue: f.cue }
}

const STAGE: draw.Rect = draw.Rect { x: 0.0, y: 0.0, w: 1080.0, h: 1350.0 }

pub fn orders(s: Orders, at: cues.Time, mut c: draw.Canvas) needs { draw.Stage } {
    c.fill(ink(hex(0xF4EFE6)))
    let claim = lay(s.line, rect(90.0, 120.0, 900.0, 260.0), font("system", 112.0, weight: 700.0, tracking: -0.02))
    reveal(mut c, claim, ink(hex(0x1B1613)), s.cue.since(at, s.claim))
    window(mut c, rect(90.0, 460.0, 900.0, 700.0), title: "Orders") { c, r => c.rect(r, ink(WHITE)) }
}
```

`cue new` writes `scene/package.blood` and `scene/scene.blood`. The second keeps `namespace scene` and one line of `main`:

```blood
namespace scene
pub fn main() -> u8 { provide { film.Live } { film.run({ move f => try kit.orders_setup(move f) }, kit.orders) } }
```

- **Units.** The canvas is `width` × `height` from `cues.json`, in pixels. Inside a window or device, content is in points, the size it has on the real one.
- **Time.** `s.cue.since(at, event)` is seconds since a cue, negative before it, and every kit part takes that number as `t`. Don't compare `at` with a number.
- **Direction.** `f.direction` holds the film's own rules: `at(at)`, `land`, `leave`, `lean`, `ink(i)` (`motion.md`, "Move by the film's own force").
- **Copy** lives in `cues.json` under an event's `visual.text`, read with `f.words(id)`; `f.words(id, "handle")` reads another key.
- **Assets** are paths from the film's folder: `draw.Stage.image("assets/shot.png")`, `draw.Stage.footage("assets/demo.mp4", seconds)`. Font files in `assets/fonts` work by family name. A missing font, picture or video stops the render and says which.
- **Sound.** `f.tel` (a `cues.Tel`) has the level of each stem on every frame (`s.tel.kick(at)`); `s.cue.note_at(at)`, `chord_at`, `section` and `energy` read the score.

## Motion blur

The shutter is on by default and only costs time where something moves. Objects and the camera should blur; things people read while they move shouldn't. Pass `crisp(at)` instead of `at` to interface, copy and cursors. `--shutter 0` turns it off.

## Letters, paths and keys

- `reveal` has nine styles: `.Rise`, `.Cut`, `.Slam`, `.Settle`, `.Swell`, `.Focus`, `.Wipe`, `.Decode` and `.Trace`, each with an `order` and a way out (`out:`). For a move of your own, `letters(mut c, l, paint, t, gap: 0.03) { u => Pose { ... } }` poses every letter, word or line: place, turn, scale, blur, colour, weight. Give both `crisp(at)`.
- `draw.text_path` turns copy into a `draw.Path` to stroke, clip to or morph. Emoji have no outline and are left out. `c.stroke(path, 6.0, paint, to: k)` draws a line on, and `path.route().at(d)` is the point and angle at a distance.
- `along` sets copy on any path; `fill: true` closes a ring of it without a seam. `morph(a, b).at(k)` turns one shape or word into another. Give it 0.3 to 0.5 s: letters with very different shapes (G to Q) fold a little halfway.
- `strokes("Cuelight", x, foot, size)?` is a word as single pen lines, in writing order: neon, a rail to run something along, a word that draws itself. `dotted(stroke, 12)` spaces twelve places along one of them. Latin letters, digits and common marks.
- `play(t, [key(at, value, .Spring { bounce: 0.1 }), ...])` is a keyframe track for numbers, points, colours, rectangles and views. `chase_from` lets a goal take over from it.
- A line with Arabic or Hebrew in it finds its own direction; `font(..., direction: .RightToLeft)` sets it. The system face has no bold Khmer, so name one: `font("Khmer MN", 90.0, weight: 700.0)`.
- `studio/kit/examples/letters` shows each of these once.

## 3D

`world.shot` path-traces a small scene and hands back a picture to place like any other:

```blood
let place = world.at(0.0, 0.0, -0.05).yaw(-14.0)
let laptop = world.subject(0.32, 0.22, 0.24, place)          // width, height, depth in metres
let pic = world.shot("desk", at, c.w, c.h) { at =>
    let t = s.cue.since(at, s.open)
    let scene = world.Scene.new(laptop.framed(c.w, c.h, world.Set.Desk.hero()).push(t, 4.0, 0.2).camera())
    scene.set(.Desk, laptop)
    scene.rig(.Daylight, laptop)
    scene.laptop(world.Laptop { screen: .Some(screen), lid: 110.0 }, place)
    scene
}
c.image(pic, rect(0.0, 0.0, c.w, c.h))
```

**Start from a subject, a set, a rig and a move**, as above, and change them only when the picture asks for it. All four take their sizes from the subject, a box you give in metres, so the same lines light and frame a ring or a sofa.

- **Rigs** (`scene.rig(.Product, subject, finish: .Dark, side: 1.0)`): `.Product` is one big soft light with a dark side. `.Reveal` draws only the edges. `.Daylight` is a tall window, `.Table` a soft light overhead for things seen from above, `.Evening` a low sun, `.Night` a room lit by the screen in it. Say `finish` when the subject is pale, dark, metal or glass; each is lit differently. For glass, also pass the camera's `turn`, so the lit wall is behind it. A rig is a whole lighting plan: use one, and add no `studio_lights`.
- **Sets** (`scene.set(.Gallery, subject)`): `.Sweep` is seamless paper, `.Desk` a desk with a few things on it, `.Stage` a dark floor in thin haze (`haze: 5.0` shows the lamp's beam), `.Gallery` a plinth before a wall with an arch. Each has framings that suit it: `.hero()`, `.wide()` and `.detail()`. `props: false` empties it, `color:` repaints it. Call `set` before `rig`.
- **Framing** (`subject.framed(c.w, c.h, turn: 20.0, above: 8.0, fill: 0.5, x: -0.2)`) finds the distance for the film's shape and keeps the whole subject inside, also during the moves. It picks a lens and an f-stop for the size; `lens:` and `fstop:` override them. `x` and `y` leave room for copy. The focus is on the subject's middle, which leaves small text off that plane soft, such as a laptop's screen in a wide shot: put it there with `.sharp_on(place.point(q.0, q.1, q.2))`, where `q` is `laptop.on_screen(x, y)`, and look at the still at full size.
- **Moves** chain onto a framing, and each ends on it: `push`, `pull`, `slide`, `orbit`, `crane`, `rack` (focus from another point), `handheld`. They take seconds since a cue and how many seconds to go, start and stop like a dolly, and stand still afterwards. Start one before the last has stopped and its speed carries over. Give a move 3 to 6 s; under 2 s a camera has no weight. Open the film on a camera that is already rolling (`push(t + 1.5, 5.0, 0.3)`): one that starts from rest leaves the first half second frozen, and `cue qa` warns about it.
- **Across a cut**, `detail.carry(t, 2.0) { t => wide_take(cut + t) }` goes on at the speed the last shot had and lets it die out. For a push into a screen, or between two cameras set by hand: `a.glide(b, t, 3.0)`.
- **Exposure**: the rigs are set for a subject of middling colour. For one nearly black or white, `scene.expose(subject, color: hex(0x151515))` goes last. To judge a still, draw `world.zones(mut c, pic, r)` over it: green and pink are where the hero belongs, blue is nearly black, yellow nearly white, red burnt out. Take it out again.
- `studio/world/examples/sets` shows every rig, move and set once.

The rest of the parts, for building your own:

- Sizes are metres. There are laptops, phones, keycaps, coins, boxes, a mug, a desk lamp, a desk, light through a window, extruded letters and logos, `.glb` models with their animation, and solids to build your own; `cue parts world` lists them with materials and lights.
- `world.screen("app", w, h) { mut c => ... }` draws the picture for a display. `Camera.project`, `Laptop.on_screen` and `Phone.on_screen` say where a 2D label goes.
- To go into a screen, ease `wide.toward(laptop.close_up(place, w, h), k)` from 0 to 1. `Phone.close_up` does the same for a phone. Start the display's drawing with `world.as_stage(mut c, w, h)`, so the same function draws the screen and the 2D scene after it (the `inside` shot).
- For an object over a flat ground, set `s.behind = .Clear` and add `s.shadow_floor()`.
- The function that calls it needs `draw.Stage, world.World`.
- A 3D frame takes 0.3 to 1.4 s at 1080×1350, so a 3-second shot at 60 fps takes one to four minutes; fine detail all over the picture costs most. `--preview` rasterizes instead: a 5-second 1080p shot in about 5 s where the final takes nearly three minutes. Work in it until the motion and framing are right; `still` and `sheet` take it too. It has no motion blur and everything is in focus, and soft metal, wax, soap films and what shows inside glass are only close, so judge those, and anything you deliver, from a final `still`. `--draft` is traced, at half size and grainy. Hold the shot still where you can: an unchanged world isn't traced again.
- A shot takes 32 samples a pixel. Give one that holds still or sits in low light 128 to 256 (`world.shot("desk", at, c.w, c.h, samples: 128) { ... }`): grain shows most when nothing moves.
- Motion blur follows the film's `--shutter`; `Shot.shutter` overrides it for one shot.
- **A lens**: `optics: .Clean`, `.Vintage` or `.Anamorphic` on the shot (`world.shot("desk", at, c.w, c.h, optics: .Clean)`) adds the glow, soft corners and colour edges of real glass, from the light itself, so only what is truly bright glows. Anamorphic also draws a faint line through lamps and makes out-of-focus discs oval. `optics_by` weakens it. Off by default; it never touches 2D over the shot.
- Light and roughness follow the same rules as in Blender: `baku-3d.md` §3.
- Weak spots: thin rims fray a little, glass throws no focused light, and there are no people but the ones a `.glb` brings.
- `studio/world/examples/shots` is one film with seven shots to copy from, an event each, and `examples/looks` is seven more for the parts below.
- **Your own material**: `Material { shader: .Some(world.shader("scene/glaze.metal", t)) }` runs `void surface(thread Look &s, Spot p)`, and `float bump(Spot p)` for relief. `cue check` names a mistake by the file's own line.
- **Air**: `s.fog = .Some(world.Fog { density: 0.3 })`, with `clouds` and `drift` for mist, and `s.spot(...)` for a beam in it. **Surroundings**: `Sky { around: .Some(world.STUDIO) }`, `WINDOW`, `DUSK`, or `world.environment("assets/room.hdr")`; they light the scene and show only with `s.behind = .Sky`.
- **Light through things**: `skin()`, `wax()`, `marble()` and `milk()`, or `deep` in metres on any closed shape. `film` (nanometres) is a soap film's colours, `prism` splits light in glass. All are quiet by default; keep them so.
- **Models that move**: `s.model(world.moving("assets/fox.glb", s.cue.since(at, s.go), clip: "Walk"), place, 0.4)` plays a clip from a `.glb`: moving parts, bones and shape keys, with motion blur. It loops, from the clip's first key to its last; `once: true` stops on the last pose. Leave `clip` out for the first one; a wrong name is answered with the names there are, and `model.clips` has their lengths. The size you give is the model's at rest, so it doesn't pump. For a walk across the picture, take a clip that walks on the spot and move the place with it, at the speed its feet go. Where a clip jumps (stepped keys, or a loop whose ends don't meet), the one frame it jumps in shows a smear.
- **Characters you pose yourself**, with no clip, and words that stand in the scene letter by letter: `mascot.md`.
- **A ball on the beat**: `world.hops([world.landing(seconds, (x, y, z)), ...])` lands exactly there and then, and gravity does the rest: a long wait is a high leap, a quick run stays low. Build the landings from `s.cue.notes()` and the tune is the path. `run.place(t, r)` puts the ball there, `run.since(i, t)` lights or shakes what it hit, `run.ripple(x, z, t)` lifts the ground around, and `run.calm(t)` is where to point a camera so that it follows without bouncing. Onto something soft, `hops(marks, give: 0.1)` sinks in and is thrown out again (`fall` is how long it drops before the first).
- **Jelly**: `let word = world.stand("BOOP", face, tall: 0.34, deep: 0.17, edge: 0.06)`, then once in `setup` `world.jelly(word, seconds) { t => [world.mover(.Ball { r }, run.place(t, r))] }`, and on every frame `for i in 0..boop.len() { q.add(boop.at(i, t), world.gummy(color)) }`. For a word or logo that something lands on, squashes and leaves wobbling; `word.top(i)` is where to land. `wobble` is sways a second (3 is a big dessert, 9 firm rubber), `rings` how long they last. `world.jelly_of(shape, place, seconds, held: false) { _ => [] }` drops any closed shape on the floor. The trap: letters don't feel each other, so leave a `gap` for what gets squeezed out.
- **Foil balloons**: `world.inflate(word, seconds) { i, t => fullness }` fills each letter of a `world.stand(...)` from 0 (flat) to 1 (taut), with puckers along the seams; draw it with `world.foil(color)`. For a word that comes alive on a beat: end each fill on its cue and take 0.3 to 0.5 s over it, since the snap at the end is what reads. The trap: foil only shows what is around it, so in an empty or dark room it is dark. Hang big softboxes and give the sky a bright `horizon`. Heavy, round faces fill best.
- **Cloth**: `world.cover(over, seconds, world.Cloth { wide: 0.6, deep: 0.6, turn: 30.0 }) { t => .None or .Some((x, y, z)) }` lays a sheet over a product and pulls it off: from the first `.Some` a hand holds its middle (or the spot at `by`) and moves it that far from where it lay. Draw `sheet.at(0, t)` with `world.satin(color)`. For a reveal: start slowly, go up first and then back, and leave some 0.6 s from the pull to the beat. The trap: `over` is a rough stand-in for the product, made of `world.mover` boxes, balls and discs that stand still; whatever sticks out of it will poke through the cloth.
- All three work out the motion the first time, 8 to 35 seconds for a word on all cores and some 25 for a cloth, and keep it in the film's `.build/soft`. Changing the word, its size, the fill, the pull or what it touches starts over; light, colour and camera don't. Run `cue check` first, so that a render doesn't wait for it.
- `world.gummy(color, 0.1)` is clear jelly: `color` is what is left of white light that far in, in metres. Light it from behind and give the shot `bounces: 8`, or it goes dark in the middle.
- **Crowds**: `s.crowd(shape, material, 20000) { i => world.One { place, tint } }` costs about what a desk scene does. **Changing shapes**: `.fine(step)`, then `.twist`, `.bend`, `.ripple`, `.flag` or `.toward(other, k)`, all with motion blur. `toward` needs both shapes to have the same triangles.
- **A flat drawing that is a real thing**: `let table = world.flat(c.w, c.h, 0.30, place: HERE.pitch(-90.0))` is the canvas as a plane 30 cm wide. Build the drawing's parts on it (`table.slab(r, radius, thick)` at `table.on(r, thick)`, with `table.piece("face", r) { ... }` as their picture), and start the camera with `table.toward(rest, hero, k)`, `k` from 0 to 1. `rest` is where the hero camera stands at one moment, the same on every frame: it settles whether the picture turns left or right. Pass `hero` twice if it never moves. For an app, a card or a logo that becomes an object. Fade the 2D drawing out over the first 0.25 s, so the light seems to come on. The camera starts some 18 m up: no fog, and nothing above the plane. Objects through a device's screen don't need it: see `close_up`.
- **A mess that is a word from one spot**: `let seen = world.sight(spot, marks)`, once, then `s.crowd(ball(0.014), plastic(), seen.len()) { i => One { place: seen.place(i, t) } }`. `letters("HERE", face).tall(0.4).dots(0.03)` gives the marks for a word or a logo. For a reveal that is gone if you stand anywhere else. Bring the camera round with `spot.round(55.0 * k, -20.0 * k)`, `k` from 1 to 0. It reads only within half a degree: once there, zoom with the lens and move nothing for 1.5 to 3 s, and keep `fstop` at 0.
- **The world stops, the camera doesn't**: `let then = kit.frozen(t, stop, hold: 1.6)` is the world's clock. Move the splash, the toast or the dice by `then`, and the camera by `t`: 60 to 90 degrees round while it hangs. For the one instant worth walking round. The clock runs `kit.time_lost()` ahead until the stop, so what comes before it plays that much sooner than you wrote it; what comes after lands on its beat. What hangs in the air is what would be happening as the clock starts again.
- **One thing, many bodies**: `let run = world.guises([land1, land2, land3])`, once, then build inside `s.group(run.body(t)) { ... }`: the body's sizes with `run.now(t, [a, b, c, d])`, what each guise adds with `.size(run.grown(2, i, t))`. It hops, turns once and lands on the beat as the next thing. For a product with many uses. The change happens at the top of the hop, where the turn hides it, so keep the camera nearly still, and put every part's origin inside the body: a part is never quite gone.
- **Worlds inside worlds, no cut**: `let trip = world.dive([Door { at, size: 0.11, opening: world.arch(3.0, 4.4) }, ...], round: true)?`, once, then `trip.paint("trip", mut c, at, { q => q.sec(s.cue.fps) / trip.time(1.1) }) { i, camera, q => ... }` with a scene for each `i`. For a tour of places or features, and for a film that loops. A rate of 0.3 to 0.6 is a cruise and 1 to 1.6 a rush; nothing on the way can be read at either. Check `trip.misses()` in the setup: it names the door the camera would hit. Turn a door by `yaw` and the path into the next world swings with it, so 5 to 10 degrees at most. A frame is two or three 3D shots.
- Low light, fog and wax cost up to half as much again. Open Image Denoise cleans the grain when Blender is installed, and `cue` names the denoiser it used. Set `LAUNCH_DENOISER=own` when two Macs must draw the same pixels.
- **Simulated smoke and steam** come from Bloodshot, if you have it. Put a Bloodshot film in `bloodshot/steam.blood` and draw `world.bloodshot("steam", s.cue.since(at, s.go))`. `cue` makes the clip when the shot changes and keeps it: half size until the first full `render`. A path-traced shot is cut out when it has a `ground` parameter, as in `studio/world/examples/steam`. Without Bloodshot, `cue` says what to run. Expect 2 to 5 seconds for each full-size frame.

## Layers, masks, shaders

- `c.group() { mut c => ... }` keeps moves, fades and clips inside it. `c.save()` and `c.restore()` do the same by hand.
- `c.layer(draw.Layer { opacity: 0.4, blur: 12.0 }) { mut c => ... }` treats overlapping things as one picture. Use it to fade a card with its contents.
- `c.clip(r, radius)` and `c.clip_path(path)` cut to a shape. For the shape of a word, draw the picture in a layer, then the word with `c.blend(.Keep)`. It keeps only what lies under the word, in the whole layer.
- `c.backdrop(r, radius, blur)` is frosted glass. `c.surface(w, h) { ... }` draws a separate sheet and returns it as a picture, to tilt or to put on a 3D screen.
- Looks, bends and particles are ready parts: `kit.effects` (lens blurs, glass, liquid, prints, screens, grades, mesh gradients, dissolves), `kit.warps` (corner pin, mesh warp, flag, fold, page curl) and `kit.particles` (`spray`, `scatter`, `gather`, `reform`). Most wrap a closure and treat what it draws as one picture. `studio/kit/examples/harbour` shows each once. One per scene, with a reason, is plenty.
- `kit.finish` changes what a film is made of, so one film wears one, all through: `plates` prints everything in two inks on paper (give it a held `at`), `lantern` is a lamp behind a cloth whose shadows grow and soften near the flame, `scan` is a copier's light that keeps each strip at the moment it passed, and `rail` moves a camera one way at a time at one speed. With `world.section` and `Scene.room`, `rail` slides past a house cut open.
- `whip_to`, `zoom_through`, `dissolve_to`, `melt_to`, `glass_wipe` and `turn_page` in `kit.cuts` are over at 0, with the next scene whole and at rest. To start on a cue, pass `t - over`.
- `draw.Stage.program(source, "name")` with `c.shade(...)` runs a Metal shader of your own over a rectangle, and `c.effect(...)` runs it over anything drawn. It takes several pictures, 32 numbers and any amount of `data:`, and has noise, shapes and colour in `fx::`; `cue parts draw.Canvas.effect` and the top of `studio/draw/shade.blood` list them. Keep it a pure function of what it is given, time included (`t:`). `cue check` names a mistake by the scene's file and line.

## Grade, HDR and master files

- `c.look(at, draw.PRINT) { mut c => ... }` grades all that is drawn inside: a whole film, or one shot. `PRINT`, `GOLDEN` and `OVERCAST` leave white, black and strong brand colours alone. Mix your own from `draw.Look { exposure, warmth, green, lift, gamma, gain, contrast, saturation, dark_saturation, light_saturation, darks, lights, lut, by, grain }`: `draw.Look { warmth: 0.05, ..draw.PRINT }`. `cue parts draw.Look` says what each does.
- A LUT from another tool: `lut: .Some(draw.Stage.lut("assets/film.cube"))`, 3D `.cube` files for Rec.709 pictures. It changes white and brand colours if its maker did, so look at them.
- `grain: 0.015` is film grain that moves. It is off unless asked for, and makes files bigger. Post the film without it if the site compresses hard.
- One grade and one lens for the whole film. If you can name the effect in a still, halve it.
- `cue render <film>` is H.264, 8 bits, for posting. Masters go to `master.mov` (`master.mp4` for HEVC), so the posting file stays: `--codec hevc` (10 bits), `--codec prores-hq` (4:2:2, 10 bits), `--codec prores` (4444, 12 bits, `--alpha` keeps transparency). Dark gradients have no steps in them.
- `--hdr hlg` or `--hdr pq` with a master codec keeps the light above white in 3D shots, up to 1000 nits. White paper, text and interface stay at ordinary white, 203 nits. HLG also plays on ordinary screens; PQ is what HDR10 delivery asks for. Nothing in a scene changes. The `kit.effects` that repaint a picture stop at white, so keep a lamp that should glow out of them.
- `--scale 2` draws everything again at twice the size (2160x2700), type, sheets and 3D included; it isn't enlarged. It takes about four times as long. Photos and footage need the pixels themselves.

## Blood in a scene

- Full paths everywhere outside the current namespace; no `use`, no aliases.
- Numbers are `f64`: write `90.0`, not `90`. Convert with `.to_f64()`. A list of bare numbers may need `[1.0f64, 2.0]`.
- Don't name a parameter `draw`, `film`, `world`, `kit` or `cues`: it hides the namespace.
- Options go last, by name: `reveal(mut c, l, paint, t, by: .Letter, gap: 0.03)`. Labels fill only that last options struct; earlier parameters are positional.
- A function that draws takes `mut c: draw.Canvas` and, if it sets type or opens a picture, `needs { draw.Stage }`. Pass the canvas on as `mut c`.
- `$` in a string starts a value, so a price is `"$$42"`.
- `x?` passes an error up; `x ?? 0.0` replaces a missing one.
- A closure can't be stored in a struct or a variable if it uses something around it; pass it straight into the call.
- A slice is borrowed: `x[a..b].clone()` to keep it. A tuple of bare numbers or an empty list needs its type written: `let p: (f64, f64) = (0.0, 1.0)`.
- The compiler's message names the line and usually the fix. `blood guide language` and `blood guide traps` cover the rest.
