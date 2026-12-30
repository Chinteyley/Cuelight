# Platforms

The studio renders one master per film, at 60 fps. Only a film drawn whole in Blender may go out at 24 as it is (`stage.md`, "From pictures to a film"). Each destination crops, trims and covers it differently, so pick the destination in the treatment and frame for it from the start.

| Destination | Master | Safe box for copy | Notes |
| --- | --- | --- | --- |
| **X feed** (default) | 4:5 `1080×1350` or 1:1 | `x 72–1008`, `y 90–1240` (4:5) | Autoplays muted; frame 0 is the poster. Re-encoded down to 480×600 on weak connections (`qa-strip-feed.png`). |
| **Reels / TikTok / Shorts / a Facebook page** | 9:16 `1080×1920` | `x 90–900`, `y 230–1550` | Facebook shows every page video as a reel, in any shape (Meta, June 2025); 9:16 fills the screen. The top bar, the caption and buttons at the bottom, and the right-hand button column cover the rest. Keep the hook and the payoff out of the bottom third. |
| **YouTube / Devpost** (hackathon) | 16:9 `1920×1080` | 5% margin all round | Usually watched with sound: voice earns its place (`hackathon.md`). |
| **App Store preview** | 9:16 master, then a store cut | the centre 886 px of the 1080 frame | Apple takes 886×1920 for iPhone at 30 fps or less, 15–30 s, showing only footage from inside the app (no hands, no device frame, no off-app scenes). Re-check App Store Connect's current spec before submitting; these come from the lull-r1 build (Dec 2026). |

**App Store cut** from the 9:16 master (centre crop, 30 fps, keep the audio):

```bash
ffmpeg -i out.mp4 -vf "crop=886:1920:97:0,fps=30" -c:v libx264 -profile:v high -crf 18 -pix_fmt yuv420p \
  -c:a aac -b:a 256k -ar 48000 -movflags +faststart appstore-preview.mp4
```

Quiet, slow films (sleep, wellness, luxury) can master quieter than X's −13.5 LUFS. `masterTargetLufs: -15` is fine, and `cue qa` accepts down to −16. Mastering keeps the dynamics: when the gain needed would push the peaks over, it limits only the peaks and says so, never levels the whole mix.
