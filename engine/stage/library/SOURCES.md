## Performances

From engine/stage, run `uv run --no-project --with scipy python -I library/fetch_moves.py`.
The script checks the downloaded files against pinned SHA-256 digests and bakes only
the world-space joints into `files/moves`. A film can list the available names with
`stage.moves.clips()`. The files stay local.

- Quaternius, Universal Animation Library [1](https://quaternius.com/packs/universalanimationlibrary.html)
  and [2](https://quaternius.com/packs/universalanimationlibrary2.html), both Standard editions,
  [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). [GLB mirror](https://github.com/DivXPro/dreamhorse-stage-assets/tree/1db406766e0aaa603ef7b319d14d6c7d5b18349e/sources/cc0-animation-library).
  Each has 42 performances and one calibration pose. The script skips the calibration poses.
- Carnegie Mellon University Graphics Lab Motion Capture Database, subject 13 trial 17,
  boxing. [Bruce Hahne's BVH conversion and terms](https://github.com/una-dinosauria/cmu-mocap/blob/09a07f54f3bbb58797325f009282d0b2048a2871/READMEFIRST.txt).
  Free for research and commercial projects worldwide. The data used in this project
  was obtained from mocap.cs.cmu.edu. The database was created with funding from NSF EIA-0196217.
