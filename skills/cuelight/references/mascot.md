# Mascots, moves and words that stand up

The code here is for the studio's own renderer. For a film acted in Blender, `stage.md` has the way of working. "Bend him first" and "Hands, arms and pulling" hold there for everybody, "A part to play" and "Not stiff" only for a soft actor.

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
- **Bend him first** (`cue sheet`; in Blender a shot file `stage/_bend.py` and `cue stage <film> _bend sheet`, the underscore keeps it out of the film): stride, crouch, sit, lean, both arms up, looking up, head turned 60 degrees, a wave, a floss, each from the front, the side and behind. Look at hem, shoulder, collar and far eye, and for hands sinking into belly or head (widen `room` or aim the arm yourself). Repair the shared body, never one film: a patch in a film fights the later repair.
- **Stiff toy or soft actor?** If the owner hasn't said, step through two films they love: how many frames a move takes, how long the pose then stands still, whether anything trails after it. Choose one. A soft actor follows everything below: no part parked, the face changing after each beat. A stiff toy with one fixed face works the other way: head and body as one piece, a pose in 2 to 4 frames at 24 a second, then a real hold with nothing trailing. He skips "A part to play" and "Not stiff".

## Acting

- **Moves:** `idle(t)`, `looks(t, glances)`, `look(right, up)`, `nod`, `shake`, `wave`, `cheer(beat)`, `shrug(k)`, `bow(k)`, `leap(lands, high)`, `spin(t, turns)`, `walk(step)`, `act(t, keys)`, and `dance(beat, step)` with `.Bop`, `.Point`, `.Twist`, `.Floss`, `.Robot`, `.Jacks`. `cue parts world` lists them under `Actor`, and `cue parts world.Actor.dance` shows one in full.
- **They mix.** `a.with(b)` does both, `a.toward(b, k)` goes from one to the other. Change moves over a quarter to half a beat.
- **Time comes from the cue sheet.** `s.cue.beat(at)` runs on in beats, and every hit is on the whole number. A `leap` is given the second it lands.
- **By hand:** `turn("head", x: 12.0)` in degrees, `shift("hips", y: -0.05)`, `aim("upper_arm.L", (1.0, 0.4, 0.2))` points a limb whatever way the file has it, `stand("foot.L")` keeps a foot planted while the hips move, `reach("hand.L", (0.1, 0.3, 0.2))` takes a hand somewhere, `squash(0.85)`, and `show("smile", 1.0)` for a shape key. `show("blink", ...)` moves `blink.L` and `blink.R`.
- **Faces read small.** Hold one for at least a beat, and turn the head to the lens for it.
- **Clips too:** `puppet(path, p, t, clip: "Walk")` plays a clip and puts the pose on top.
- **Many of them:** build the `puppet` once a pose, then place it as often as you like; copies cost little, new poses cost some.

## A part to play

For a character people like, start here. `role` is a performance keyed the way animators key one. You say what he does and when; the body leads and the hands come last, a foot that stands stays where it is, the weight is over it, eyes go before the head, a jump is wound up and lands in his knees, and no joint goes farther than a body like his does.

```blood
fn bear() -> Actor { Actor { tall: 2.0, stands: 0.44, room: 1.1, dart: 3.0, spine: "spine", neck: "neck", sleeves: ("reach.L", "reach.R"), loose: [flap("ear.L", .Left), flap("ear.R", .Right)] } }

fn acting() -> Alive needs { World } {                                    // once, in the setup; seconds, metres, degrees
    let a = bear()
    let r = a.role(x: -0.25)
    r.look(0.35, 48.0)                                    // he sees it: eyes, blink, head, chest
    r.walk(1.0, 2.2, x: -0.06, yaw: 24.0, steps: 4)       // and goes there
    r.look(2.95, -26.0, tip: 7.0)                         // a look at us
    r.move_(3.45, 3.75, Pose.new().show("big_smile", 0.8), ease: .Soft)
    r.move_(4.02, 4.36, a.arms_back(), ease: .Soft)
    r.jump(4.5, 5.0, x: 0.23, y: 0.098, high: 0.24)       // up on a thing 98 mm high
    r.move_(4.40, 4.62, a.arms_up())
    r.wave(8.7, times: 3.0)
    r.play("assets/bear.glb", 0.0, 11.0)
}
// On every frame: q.model(puppet("assets/bear.glb", s.show.at(t)), HERE, 0.44)
```

- **Write the story first, one thought at a time:** sees it, goes there, reads it, looks at us, does it, nothing happens, it happens. Each thought gets a look before the body does anything, and a hold after it. Half a second of him standing still and looking at the lens is the funniest thing he can do.
- **Keep him the shape he is.** Poses drawn from long thin limbs, or a body squashed by half, were tried and look like another creature. Squash is 5 to 8%, a raised arm gets up to 1.4 times as long while it moves past the head (a held one keeps its length, see below), and the snap comes from timing: a quarter of a second to wind up, a tenth to go, a third to settle.
- **`move_` takes parts there and leaves them.** `ease` is `.Quick` for most, `.Soft` for a thought, `.Past` for a gesture, `.Heavy` for weight. Poses to go to: `arms_down`, `arms_up`, `arms_back`, `arms_out`, `hand_up(side)`, `arm_to(side, upper, lower)`, and any `Pose` of yours. Faces are moves too.
- **No part is ever parked.** Both arms hang from the shoulders and swing when the body moves, so give the body something to do: `lean(at, k, bow:)` puts his weight on one foot and belongs under every thinking look that lasts longer than half a second (a deadpan stop gets nothing: `life.md`, law 7), and a small shrug beats standing with both arms down. `wave` moves all of him.
- **On the beat:** `r.strut(first, every, x:, z:, yaw:, steps:)` puts a foot down at `first` and every `every` seconds after it: chest out, a bounce, arms swinging. The last step closes, so for strides of 0.115 m go `0.115 * (steps - 1)` far. `r.turn(from, to, yaw:, steps:)` turns him round on the spot, eyes and head first; it goes through the numbers, 68 to -68 by the lens, 68 to 292 by his back. `r.contacts()` lists every second a foot comes down, for the sound. For both, give `role` the width his feet really are apart, `stance: 0.107` for the bear, or he steps beside himself when he is turned.
- **Something in his hands:** `let bag = r.hold(from, to, size: (wide, high, deep), up:, tilt:)` has both paws on its sides from one second to the other, against his belly, whatever he does. `q.add(shape, paint, show.held(t, bag))` draws it there, for one drawn at `HERE` and as tall as `stands`; its middle is the thing's own zero. It comes from somewhere else with `counter.toward(show.held(t, bag), k)`, `k` 1 at `from`. `side: .Left` is one paw, `over: 0.16` snaps it up, and `r.one_hand(bag, at, .Left)` tucks it away so that the other can wave. Bring it from the front: from behind it goes through him.
- **A crowd:** `r.follow(from, to) { t => (x, z) }` looks after what passes, eyes, head, chest, and lets go behind his back. `r.wait(from, to, seed: 3)` stands about, `r.tap(.Right, first, every: 0.5, times: 4)` taps a foot, `r.doze(from, wakes)` falls asleep on his feet and starts up. Give each one another `seed` and begin each `follow` a little after the last.
- **Something throws him:** `jump(..., load: 0.0)` hits his knees as he leaves. A thing he stands on that sinks or shakes moves his place by as much: `at(0.0, -down, 0.0)`.
- **A half to a whole second in the air** reads better on a small body than real gravity, which is over in a third.
- **How late a thing answers says how heavy it is** (frames at 24 a second): a light one on the frame after the touch, a heavy one 2 or 3 frames after his body has gone into it, things near it later still.
- **Look at every fourth frame, big enough to see his eyes,** and ask at each: where does he look, which foot has him, what is he thinking. Then the walk and each landing at every second frame.

## Hands, arms and pulling

What gets sent back most. Each rule has a picture to check it with.

- **Every prop has a carrier.** Write which part of whose body holds it, from its first moving frame to its release, and count hands in the script: every verb needs a free one. A phone that rises by itself breaks the shot, and so does a hand the story says he doesn't have.
- **A hand that doesn't reach moves everything else first:** turn or step the body, bring the prop nearer, move the camera. The arm's length comes last. A held arm visibly longer than in the shots around it reads as a hose.
- **The same body on both sides of the cut.** Put the last still before the shot, the shot, and the first still after it in one row, his body at one height. Sleeve end, cuff, bare forearm, thickness and hand must match. *Can somebody fresh point to the repaired picture? Then the repair isn't finished.*
- **A grip has two sides:** thumb on the near side, palm behind, one skin, the prop between them. Build it in the prop's own space so that both move together. Test it in a tight crop, and once more with the prop hidden.
- **Something that is put away leaves in the hand that holds it:** it lies down in the palm, slides behind it and goes out of the picture with it, clear of chin and belly. Draw that exit frame by frame.
- **A pull starts before the load moves.** He gathers low, throws his body 30 to 50 degrees away from it, and the load answers 2 or 3 frames later (at 24 a second). Each effort leans further than the last. Feet stay planted until a step or a visible slip. When it comes loose, he stumbles and catches himself with one step. Body and load starting together scored 4 of 10, this 8.
- **Two whole eyes, or clearly one.** In every held pose the far eye has face colour all round it or is fully hidden; a sliver looks like a broken face. Turn the head less.
- **A clean outline.** Shrink the still to 100 px: nothing of his own colour touches him (a red mitten on a red screen is gone), and nothing grows out of his head.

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
- The beat is the edit: the hit on the bar, the music softer and further away before the biggest one (`life.md`, "Quiet"). After two orders of the same length, the third is interrupted by what the second did: three demonstrations in a row are a list, not a joke.
- In a crowd the viewer looks for the one they know. Keep it apart by place, colour or by being the one who does it wrong.
- Text the viewer needs stays 2D over the shot. The 3D word is a prop.
- Put the product's own name or screen in the character's world by the last third, not on a card only.
