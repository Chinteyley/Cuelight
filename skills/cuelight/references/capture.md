# Capturing the product

The product's own run is the film's evidence (`storyboard.md` Branch B), and a brand or mascot film that shows a screen shows the real one too, however good an invented card looks. Capture it so it reads at the film's size, plays at the film's rate, and shows every word it needs.

## Size it at the capture

- Record a narrow window or the app zoomed, shaped to the film's aspect, so the decisive text needs at most 1.5× to reach its floor (`type.md`: a recording's capitals at 0.7 × the `ui` px, 37.7 px at 1920 wide, 21.2 px at 1080). Never scale a full desktop window into an inset.
- A whole page does not fit a 4:5 or 9:16 frame at that floor. Show it twice from the same run: a wide shot for where things are, carrying nothing the idea depends on, then the camera pushed in on the decisive value. Both views play one file, so its `Recorded:` line measures the value on the close view.

## Play it at the film's rate

A screen recording is usually variable frame rate (`ffprobe` shows `avg_frame_rate` under `r_frame_rate`), so its states drift from the times you read in a player. Re-encode it first at a rate that divides the film's 60 fps:

```bash
mkdir -p clips && ffmpeg -i run.mov -vf "fps=30,scale=trunc(iw/2)*2:trunc(ih/2)*2" -c:v libx264 -crf 12 -pix_fmt yuv420p clips/run.mp4   # a capture under 60 fps
```

Use `fps=60` only for a capture recorded at a steady 60. The `scale` rounds an odd crop to even sides, which `yuv420p` needs. A 40 fps capture forced to 60 repeats frames 1-2-1-2, which reads as dropped frames. Play it with `draw.Stage.footage("clips/run.mp4", s.cue.since(at, s.run))`, so it starts on its cue.

## A deterministic capture of a web page

For a page you drive (a replay of a logged run, the product's demo mode), step the page's clock and take one screenshot per film frame instead of screen-recording it. Install the clock before the page loads and pause it before stepping, or its timers keep running between screenshots (round 10):

```js
await page.clock.install({ time: new Date('2026-01-01T09:00:00') });
await page.goto(url);
await page.clock.pauseAt(new Date('2026-01-01T09:00:05'));
for (let i = 0; i < seconds * 60; i++) {
  await page.screenshot({ path: `work/cap/f${String(i).padStart(5, '0')}.png`, clip });
  await page.clock.runFor(1000 / 60);
}
```

```bash
mkdir -p clips && ffmpeg -framerate 60 -i work/cap/f%05d.png -vf "scale=trunc(iw/2)*2:trunc(ih/2)*2" -c:v libx264 -crf 12 -pix_fmt yuv420p clips/run.mp4
```

The clock drives `Date`, timers and `requestAnimationFrame`. CSS animations and transitions, and responses arriving over the network, keep real time, so a live run is screen-recorded and re-encoded as above.

## An app you have the code of

Work on a copy of the branch that is live. Run it on a simulator against a small fake server with a made-up customer, never against real accounts, and hide what a stranger shouldn't see. Photograph the screen and use the same one in every film of the series. Leave out what the app can't do on the day the film goes out. Inside a Blender shot it goes on with `stage.md`, "A screen inside the shot".

## Check its edges

No automated check reads text inside a capture, so it can't see a word that the capture's edge, a crop, or a mask cuts. Take a `cue still` at the capture's first and last held frames and read along every edge: no line may clip or wrap mid-word or mid-number. Then check the decisive value's size against `type.md`'s capture floor on the same stills.
