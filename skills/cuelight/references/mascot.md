# Mascots, moves and words that stand up

Any rigged character in a `.glb` can act in a film: it jumps, waves, dances and pulls faces on the cue sheet's beats, posed by the scene's own code. No clip has to be made elsewhere.

```blood
fn bear() -> Actor { Actor { tall: 2.0, stands: 0.44, room: 1.1, loose: [flap("ear.L", .Left), flap("ear.R", .Right)] } }

// Once, in the setup: all he does in the film, by the second
let hop = bear().leap(land_seconds, high: 0.36)
let act = bear().alive(0.0, 24.0) { t => bear().idle(t).with(bear().looks(t, [glance(1.0, 0.0, 24.0)])).with(hop.pose(t)).show("big_smile", 1.0) }

// On every frame
fn party(s: Shots, at_: cues.Time) -> Scene needs { World, draw.Stage } {
    let q = Scene.new(camera, sky)
    q.model(puppet("assets/bear.glb", s.act.at(s.cue.beat(at_) * 60.0 / s.cue.bpm)), HERE, 0.44)
    q
}
```

This sits in a scene file with `namespace world`; elsewhere every name starts with `world.`. `native.md` has the shot around it.

## Getting the character in

- **From Blender:** `blender -b mascot.blend -P <repo>/studio/tools/rig.py -- assets/mascot.glb`. It applies subdivision to the body and to every shape key, drops constraints and drivers, and prints the bones and shape keys to use. A number after the file's name caps the subdivision. Work on a copy if the file isn't yours.
- **Colours mixed from nodes come out plain.** The script names those materials. Give them a plain colour or bake them to a picture, then compare a still with the owner's own render, part by part: belly, inside of the mouth, cheeks.
- **From Mixamo:** any character converted to `.glb`, with `mixamo(tall)` for the actor.
- **Any other rig:** say the names, `Actor { tall: 1.8, hips: "Pelvis", chest: "Spine2", head: "Head", arms: ("LArm", "RArm"), ... }`. A name that isn't in the file is answered with those that are.
- `tall` is its height in the file's own units, `stands` its height in the film in metres: jumps and ears take their time from it. `room` is how far out a raised arm has to go to clear the head: 0.35 for a person, about 1 for a mascot that is mostly head.
- **Look at the rest pose, a wave and a floss first** (`cue sheet`). Hands sinking into a belly or a head show there; widen `room` or aim the arm yourself.

## Acting

- **Moves:** `idle(t)`, `looks(t, glances)`, `look(right, up)`, `nod`, `shake`, `wave`, `cheer(beat)`, `shrug(k)`, `bow(k)`, `leap(lands, high)`, `spin(t, turns)`, `walk(step)`, `act(t, keys)`, and `dance(beat, step)` with `.Bop`, `.Point`, `.Twist`, `.Floss`, `.Robot`, `.Jacks`. `cue parts world` lists them under `Actor`, and `cue parts world.Actor.dance` shows one in full.
- **They mix.** `a.with(b)` does both, `a.toward(b, k)` goes from one to the other. Change moves over a quarter to half a beat.
- **Time comes from the cue sheet.** `s.cue.beat(at)` runs on in beats, and every hit is on the whole number. A `leap` is given the second it lands.
- **By hand:** `turn("head", x: 12.0)` in degrees, `shift("hips", y: -0.05)`, `aim("upper_arm.L", (1.0, 0.4, 0.2))` points a limb whatever way the file has it, `stand("foot.L")` keeps a foot planted while the hips move, `reach("hand.L", (0.1, 0.3, 0.2))` takes a hand somewhere, `squash(0.85)`, and `show("smile", 1.0)` for a shape key. `show("blink", ...)` moves `blink.L` and `blink.R`.
- **Faces read small.** Hold one for at least a beat, and turn the head to the lens for it.
- **Clips too:** `puppet(path, p, t, clip: "Walk")` plays a clip and puts the pose on top.
- **Many of them:** build the `puppet` once a pose, then place it as often as you like; copies cost little, new poses cost some.

## Rubber: poses a small body can't make

The ready-made moves are quiet, and a recorded dance stays inside a stubby body: round, with its arms at its sides, he looks nearly the same on every frame. For a film that has to be sent on, draw the poses yourself, as big as this:

```blood
fn lunge(s: f64) -> Pose {                                  // s is 1 to the right, -1 to the left
    Pose.new().stand("foot.L", x: 0.6).stand("foot.R", x: -0.6).shift("hips", x: 0.4 * s, y: 0.2).rubbery(3.0)
        .turn("chest", z: -24.0 * s).turn("head", z: 20.0 * s)
        .aim("upper_arm.L", (1.0, 0.85, 0.15)).stretch("upper_arm.L", 2.3).stretch("forearm.L", 2.3)
}
let act = bear().alive(0.0, 10.0, quick: 2.6) { t => bear().pop(t, [key_pose(0.0, flat), key_pose(0.5, lunge(1.0)), key_pose(1.0, lunge(-1.0))]) }
```

- **`rubbery` lets legs and arms grow to where they `stand` or `reach`**, so the hips can go a fifth of his height up or to the side with both feet down. `stretch` makes one bone longer. Hands and feet keep their size; `grow("hand.L", ...)` makes the one that matters bigger.
- **`pop` snaps:** a draw back, four frames, past it, and a ring. `act` is for a character that thinks. `ring: 0.2` wobbles on, 0.7 stops dead. Without `quick: 2.6` in `alive` the springs make it soft again.
- **Look at one frame a beat, small, side by side.** Two that have the same outline are one pose: change the second. Squash to 0.4 on a landing, 1.1 and long legs on the way up, a diagonal from foot to hand for the rest.
- **Something for the lens.** `reach` a hand to just in front of the camera with a 24 mm lens and it fills the frame; `turn("hand.L", x: -80.0)` shows the palm. Keep it beside the face, unless it is there to cover the picture.
- **The camera is a quarter to a third as far as feels safe, low, at 22 to 26 mm**, and tilts against the lunge. The room answers: balls on the floor that jump when he lands say how heavy he is.
- **Then the in-betweens:** a sheet of every second frame round each hit. That is where a hand goes through a face, a ball covers the lens, or nothing overshoots.

## A real dance

A recorded performance has the weight and the small delays nobody poses by hand. One command makes it a file, one line in the setup puts it on the character:

```bash
cue act dance.bvh --from 4.5 --to 9.9 -o assets/kicks.act   # a motion library's clip
cue act dance.mov --from 2 --to 8 -o assets/dance.act       # somebody dancing in a video
```

```blood
let steps = bear().play(act("assets/kicks.act"), "assets/bear.glb", 6.0, bpm: f.cue.bpm, big: 1.3)
let show = bear().alive(6.0, 10.0) { t => steps.pose(t).with(bear().looks(t, [glance(6.9, 10.0, -8.0)])).show("big_smile", 1.0) }
```

- **It fits the body it gets.** Short legs take short steps, feet stay where they stand and come off the floor where they go, also when the dancer shuffles, hands and kicks go round the head and the belly. `test "nothing goes through him" { assert steps.faults() == "" }` names hands and feet that are inside, any foot that slides on the floor, and one that stands while the dancer holds it up.
- **On the beat:** with a `bpm`, the moments the dancer stops land on the half-beats, by stretching it a little here and there. Begin on a bar. `snap: 0.0` keeps the dancer's own time, which a fall or a slip needs.
- **Bigger than life:** `big` 1.15 unless you say, 1.3 for a cartoon. `snappy` is how much it draws back before a move and swings on after it: 0.3, and rubber near 1.
- **The face is yours.** A recording has none. Give it a mouth, eyes that `looks`, and something on the hits: `steps.hits` has their seconds. `face` (0.6) keeps the head up and to the lens, because dancers watch their feet; nods and turns stay in.
- **`alive` leaves a dance as it was danced** and only swings the ears. A pose that goes `toward` one, or away, is eased over.
- **Choosing clips:** pick by the silhouette. Big arms, knees and stops read on a small round body; hand gestures and close footwork don't. Two to four seconds of the best part, cut on the bar, beat the whole take. Leave out partner turns with an arm over the head: a big head is in the way, and `faults` says so.
- **From a video:** one person, head to feet the whole time, facing a camera that stands still, close clothes, good light. It uses what macOS has built in and needs Apple's command line tools; each second takes about six. It says how much it saw, and writes `dance.check.mp4` with the skeleton drawn on it: watch that first. Fingers and the turn of the head aren't tracked, and depth is a guess, so spins and crossed legs go wrong first. Film people who said yes; a dance somebody made up is theirs.
- **Free to use in a client's film:** the CMU Graphics Lab library (mocap.cs.cmu.edu; the `.bvh` versions) allows commercial work but not selling the motions themselves, also converted, so keep the clips and `.act` files out of anything you publish. Quaternius and Mesh2Motion are CC0. Many research sets are not for commercial work: read the licence first.

## Not stiff

Stiff means that every part starts and stops on the same frame. These undo it:

- **`alive(from, to) { t => pose }` goes round everything.** Chest, head, arms and hands follow the pose on springs, each a little later than the last, and settle; ears given as `loose: [flap(...)]` fold back and flap. Hits stay on their beat, because the springs know what comes. One `alive` for the whole film, with an `if` for each act inside it, joins the acts too. Hips, feet and faces are as you pose them, so ease those yourself.
- **`leap` has real gravity.** A small character's jump is short: 0.36 of 44 cm is up and down in 0.36 seconds. For a longer one jump higher; `gravity: 0.6` floats. It loads for 17 frames before it goes, so leave room before the beat.
- **What it touches moves when it is touched.** `hop.meets(height)` is the second the top of its head gets there. Start the other thing's reaction from that, never from a beat of its own, and pick `high` so that it does get there.
- **Eyes, head, chest, in that order:** `looks(t, [glance(second, right, up), ...])`. It blinks on a big turn. If the far eye sinks into the face, give the actor a smaller `dart` (6 degrees unless you say). When something hits it, the body goes first and the look comes after.
- **Key poses:** `act(t, [key_pose(1.0, crouched), key_pose(2.0, proud)])` draws back, goes, hits each on its second and keeps creeping. Give each at least a third of a second.
- **Left isn't right.** Give one arm another height, one foot another moment.
- **`idle` goes under everything**, except the held breath before a gag. `act.stiff()` names arms that snap, a T-pose and a body gone dead: `test "he is alive" { assert act.stiff() == "" }`.

## Words as things

`q.word("JUMP", face, material, tall: 0.3) { g => One { place: at(0.0, hop(g.i), 0.0) } }` stands a word on the floor, letter by letter, with the face's own spacing. Letters that belong together stay one piece: a Khmer stack, joined Arabic, a letter and its accent. `g` has the letter's number, its place and width, so letters can be jumped on, knocked over, or arrive one a beat. `wide(text, face)` tells how wide it is, to fit the frame. Give it a rounded heavy face; thin strokes get lost.

## Making it a film people send on

- One joke that a still explains. The character gets orders, and does them a little wrong.
- The beat is the edit: the hit on the bar, silence before the biggest one. After two orders of the same length, the third is interrupted by what the second did: three demonstrations in a row are a list, not a joke.
- In a crowd the viewer looks for the one they know. Keep it apart by place, colour or by being the one who does it wrong.
- Text the viewer needs stays 2D over the shot. The 3D word is a prop.
- Put the product's own name or screen in the character's world by the last third, not on a card only.
