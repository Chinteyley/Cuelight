# Security

Report a problem privately with GitHub's [Report a vulnerability](https://github.com/Chinteyley/Cuelight/security/advisories/new) form, not a public issue. Fixes land on `main`, the only supported version.

## What Cuelight can do on your Mac

- **A film is a program.** `cue still`, `cue sheet` and `cue render` compile and run the Blood code in its `scene/`, so read a stranger's film before you render it.
- **Native code.** `studio/draw` and `studio/world` have Objective-C and Metal in their `host/` folders, for the GPU, fonts and video. Blood's permissions don't limit it.
- **Other programs.** `cue` starts `blood`, `ffmpeg`, `curl`, `rsync`, `git`, `tar`, `swiftc`, `bun` and others with your user's access.
- **Hashes.** SHA-256 from Blood's unaudited `std.crypto` names cached files and checks that downloaded instruments are the ones that were measured. It protects no secrets.
