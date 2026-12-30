# Character films in Blender

For a character that acts in Blender through `engine/stage`. Commands, the frame loop and what counts as changed are in `engine/stage/README.md`. What he should do is in `mascot.md` (its code is for the other renderer), the review in `life.md`.

- **`cue stage`** when Blender makes a few shots. Put `SIZE = (1080, 1920)` into every shot file, or it is drawn at 1080x1350. It knows the cue times and poses him with `st.actor`: the controls, and how your own rig gets in (`file=`, `mapping=`; no character comes with the repo), are at the top of `engine/stage/stage/actor.py`.
- **`engine/stage/farm`** when he is on screen nearly all the time and frames will be drawn again often. It takes any Blender script that loops over frames, so posing and light are that script's own. It stands at the top of the film's folder: every `.py` in `stage/` counts as a `cue stage` shot. The farm only works on files inside this repo.

Either way start with `cue new`, and write the times only in `cues.json` (`{ "sec": 7.5 }` will do). A farm script reads them from `cues.resolved.json`, made with `cue cues <film>`, where frames count 60 a second: `round(event["frame"] * 24 / 60)` is the drawing.

## Order of work

A fault found after the full draw costs another one. Leave a step only when its line is true.

1. **Story.** Ten stills, drawings are enough, and a stranger retells them (`storyboard.md`, "Stories without words").
2. **Body.** He has been bent through the standard list and every pose of those stills (`mascot.md`, "Bend him first"), and the shared body is repaired.
3. **Timing.** Drafts from `farm --draft` (360 px wide), or from the script itself at 180 to 270 when even that is slow, joined to a video over a plain beat or a draft score. The pauses are where the joke is (`life.md`, "Buy the pauses").
4. **Moments that don't read.** The four reviewers of `life.md` see that draft. What they misread is drawn again in variants, as single frames out of one open Blender: a loop over settings, one sheet. Starting Blender for each costs more than drawing. The words, their language and a voice or none are settled here too, because each of them moves cues. When the last cue has moved, the timing is locked, and the final music and effects are made, once.
5. **The look is locked.** The owner has said yes to finished-looking stills of the words, the typeface, every product screen and the last picture. Write their exact words at the top of `NOTES.md` in the film's folder. Each of them changed late costs a full draw.
6. **Pause.** Every 12th frame at finished size (`farm <scene.py> <out> 0-719/12`), `engine/life/pause` on that folder, and every fault on the list repaired or accepted by the owner (`life.md`, "Pause on it").
7. **One full draw.** The scene's folder is left alone until the farm is done. Work on the next thing in a copy.
8. **Lay in the product screens,** below. Copy the drawn frames to `final/` first: the farm goes on building on its own folder.
9. **Join,** and pause on the finished film again.

For a later repair, work in a copy of the film's folder (`cp -Rp`: new file dates make every frame with a font or picture count as changed). When fresh judges prefer it to the old film, copy the film and its drawn frames to `before/`, bring only the changed files back, draw only the frames they touch, and compare with `engine/life/changed`.

## From pictures to a film

The farm leaves numbered pictures, 900 wide unless you give `--size`. For a phone that is enough: enlarged to 1080, no viewer mentioned it.

- **Every word is a thing in the set and the sound is mixed:** join them as they are, at 24 frames a second, without `scene.blood`, `cue render` and `cue qa`, which want 60. Check size, frames, length, loudness (-14 LUFS) and peak (-1 dBTP or lower) yourself, then `cue ship <film> --force` for the thumbnail and `post-brief.md`.

```bash
ffmpeg -framerate 24 -i final/%04d.png -i mix.wav -vf "scale=1080:1920:flags=lanczos,format=yuv420p,setsar=1,setparams=color_primaries=bt709:color_trc=bt709" \
  -c:v libx264 -preset slow -crf 17 -color_primaries bt709 -color_trc bt709 -colorspace bt709 -color_range tv -c:a aac -b:a 256k -ar 48000 -movflags +faststart -shortest out.mp4
```

- **Words, cuts or sound come from the studio:** make a clip of them, show it full frame with `draw.Stage.footage` in the film's scene, and go on with `cue render` and `cue qa`. The film runs at 60 then, and each drawing stays for two or three frames. Without the long `-vf` every colour shifts.

```bash
ffmpeg -framerate 24 -i final/%04d.png -vf "scale=1080:1920:flags=lanczos:out_color_matrix=bt709:out_range=tv,format=yuv444p10le,setsar=1,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv" \
  -c:v prores_ks -profile:v 4444 assets/film.mov
```

## Light

How to light him and how shiny each surface is: `baku-3d.md` §3.

- **Light changes only at a cut or over several frames.** A lamp or a shadow rule switched on one frame makes the ground jump, even when the lamp is inside something closed, because its light came through the walls. Dim it to just above zero instead. Another sample count for a few frames makes the background shimmer.
- **Where the picture stands still, copy the finished frame.** The difference to the frame before is then zero, and no grain crawls.

## A screen inside the shot

The render's colour transform shifts a product screen: app white came out as 243 of 255, and the brand's colour was off. While drawing, a flat sheet stands in for its light and reflections. Afterwards lay the exact picture into the glass. For a phone that moves, the scene writes the screen's four corners for each frame (`bpy_extras.object_utils.world_to_camera_view`, whose y counts from the bottom) and draws what covers it, a finger or an ear, as a mask. Do both in a run of their own through `engine/stage/bl`, not in the farm: several Blenders share its frames, and only the pictures come back from another Mac. For one that stands still, a frame with the screen dark and one with it lit show where the glass is, rounded corners included. Keep the frames without the picture apart, and compare a few dots with the original.

## Looked at and left out (Dec 2026)

- **`smear` in place of FFmpeg** (v0.1.0, tested on two films): saves a second or two per job, and pictures it makes smaller come out 2 of 255 too bright. Its invented frames (`--fps`, Apple's frame converter), so that only every second one is drawn: slow moments pass, fast ones get double edges, and the frames beside a cut are wrong.
- **Tambora**, a faster renderer for Blender (v0.1.0): not tried, it doesn't run on a Mac.
