# Mascots, moves and words that stand up

Any rigged character in a `.glb` can act in a film: it jumps, waves, dances and pulls faces on the cue sheet's beats, posed by the scene's own code. No clip has to be made elsewhere.

```blood
fn bear() -> Actor { Actor { tall: 2.0, room: 1.1 } }

fn party(s: Shots, at_: cues.Time) -> Scene needs { World, draw.Stage } {
    let beat = s.cue.beat(at_)
    let q = Scene.new(camera, sky)
    let p = bear().dance(beat, .Floss).with(bear().look(20.0, 0.0)).show("big_smile", 1.0).show("blink", blinks(beat * 0.5))
    q.model(puppet("assets/bear.glb", p), HERE, 0.44)
    q
}
```

This sits in a scene file with `namespace world`; elsewhere every name starts with `world.`. `native.md` has the shot around it.

## Getting the character in

- **From Blender:** `blender -b mascot.blend -P <repo>/studio/tools/rig.py -- assets/mascot.glb`. It applies subdivision to the body and to every shape key, drops constraints and drivers, and prints the bones and shape keys to use. A number after the file's name caps the subdivision. Work on a copy if the file isn't yours.
- **Colours mixed from nodes come out plain.** The script names those materials. Give them a plain colour or bake them to a picture, then compare a still with the owner's own render, part by part: belly, inside of the mouth, cheeks.
- **From Mixamo:** any character converted to `.glb`, with `mixamo(tall)` for the actor.
- **Any other rig:** say the names, `Actor { tall: 1.8, hips: "Pelvis", chest: "Spine2", head: "Head", arms: ("LArm", "RArm"), ... }`. A name that isn't in the file is answered with those that are.
- `tall` is its height in the file's own units. `room` is how far out a raised arm has to go to clear the head: 0.35 for a person, about 1 for a mascot that is mostly head.
- **Look at the rest pose, a wave and a floss first** (`cue sheet`). Hands sinking into a belly or a head show there; widen `room` or aim the arm yourself.

## Acting

- **Moves:** `idle(t)`, `look(right, up)`, `nod`, `shake`, `wave`, `cheer(beat)`, `shrug(k)`, `bow(k)`, `jump(u, high)`, `walk(step)`, and `dance(beat, step)` with `.Bop`, `.Point`, `.Twist`, `.Floss`, `.Robot`, `.Jacks`. `cue parts world` lists them under `Actor`, and `cue parts world.Actor.dance` shows one in full.
- **They mix.** `a.with(b)` does both, `a.toward(b, k)` goes from one to the other. Change moves over a quarter to half a beat.
- **Time comes from the cue sheet.** `s.cue.beat(at)` runs on in beats, and every hit is on the whole number. A `jump` lands at `u = 0.75`, so put that on the beat: `u = (beat - landing) / beats_long + 0.75`.
- **By hand:** `turn("head", x: 12.0)` in degrees, `shift("hips", y: -0.05)`, `aim("upper_arm.L", (1.0, 0.4, 0.2))` points a limb whatever way the file has it, `stand("foot.L")` keeps a foot planted while the hips move, `reach("hand.L", (0.1, 0.3, 0.2))` takes a hand somewhere, `squash(0.85)`, and `show("smile", 1.0)` for a shape key. `show("blink", ...)` moves `blink.L` and `blink.R`.
- **What makes it alive:** `blinks(t)`; eyes and head before the body; ears, tails and hoods a few frames late (take the value at `t - 0.05`); a squash on landing; stillness before a gag. Never leave it at rest: `idle` goes under everything.
- **Faces read small.** Hold one for at least a beat, and turn the head to the lens for it.
- **Clips too:** `puppet(path, p, t, clip: "Walk")` plays a clip and puts the pose on top.
- **Many of them:** build the `puppet` once a pose, then place it as often as you like; copies cost little, new poses cost some.

## Words as things

`q.word("JUMP", face, material, tall: 0.3) { g => One { place: at(0.0, hop(g.i), 0.0) } }` stands a word on the floor, letter by letter, with the face's own spacing. Letters that belong together stay one piece: a Khmer stack, joined Arabic, a letter and its accent. `g` has the letter's number, its place and width, so letters can be jumped on, knocked over, or arrive one a beat. `wide(text, face)` tells how wide it is, to fit the frame. Give it a rounded heavy face; thin strokes get lost.

## Making it a film people send on

- One joke that a still explains. The character gets orders, and does them a little wrong.
- The beat is the edit: one order an act, the hit on the bar, silence before the biggest one.
- Text the viewer needs stays 2D over the shot. The 3D word is a prop.
- Put the product's own name or screen in the character's world by the last third, not on a card only.
