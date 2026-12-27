"""Fetch the selected game effects, never the multi-GB archives."""
import fcntl
import hashlib
import json
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

import numpy as np
import soundfile as sf
from scipy import signal

HERE = Path(__file__).resolve().parent
BANK = HERE / "files" / "fx"
RATE = 48000


def fetch(row):
    tags, source = row.split("\t")
    name = hashlib.sha256(source.encode()).hexdigest()[:14]
    path = BANK / (name + ".flac")
    if not path.exists():
        if shutil.disk_usage(BANK).free < 8 * 1024**3:
            raise RuntimeError("Keep 7 GiB free plus working space")
        raw = BANK / (name + ".part")
        url = source if source.startswith("https:") else "https://gamesounds.xyz/" + quote(source)
        subprocess.run(["curl", "--retry", "3", "-fsSL", "-C", "-", "--max-time", "1200", "-A", "sound-tools/1.0",
                        "--max-filesize", "140000000", "-o", raw, url], check=True)
        try:
            sf.info(raw)
        except sf.LibsndfileError:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-f", "wav", "-c:a", "pcm_f32le", raw.with_suffix(".wav")], check=True)
            raw = raw.with_suffix(".wav").replace(raw)
        with sf.SoundFile(raw) as f:
            if f.channels > 2 or f.samplerate > 192000 or f.frames > 100_000_000:
                raise ValueError(source)
            # A section of each field recording suffices for a crossfaded bed.
            x = f.read(30 * f.samplerate, dtype="float32", always_2d=True)
            if f.samplerate != RATE:
                x = signal.resample_poly(x, RATE, f.samplerate, axis=0)
        temp = path.with_suffix(".tmp")
        sf.write(temp, x, RATE, format="FLAC", subtype="PCM_24")
        temp.replace(path)
        raw.unlink()
    x, rate = sf.read(path, dtype="float32", always_2d=True)
    peak = int(np.argmax(np.abs(x).max(axis=1)))
    f, p = signal.welch(x, rate, nperseg=min(4096, len(x)), axis=0)
    p = p.sum(axis=1)
    if not np.isfinite(p).all() or p.sum() == 0:
        raise ValueError(source)
    p /= p.sum()
    return dict(file=path.name, source=source, tags=tags,
                length=round(len(x) / rate, 6), peak=peak,
                weight=round(float(p[f < 240].sum()), 4),
                brightness=round(float(p @ f)))


if __name__ == "__main__":
    BANK.mkdir(parents=True, exist_ok=True)
    with (BANK / "fetch.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with ThreadPoolExecutor(3) as pool:
            entries = list(pool.map(fetch, (HERE / "sources.tsv").read_text().splitlines()))
        temp = BANK / "index.tmp"
        temp.write_text(json.dumps(entries, indent=2))
        temp.replace(BANK / "index.json")
        print(len(entries), "indexed effects")
