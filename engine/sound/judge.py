"""Outside ears for picking takes, on the CPU. One JSON line a file:
PQ production quality and CE enjoyment, 1-10, as AudioBox Aesthetics predicts people would rate them;
live, CLAP's likeness to a recording of real players minus its likeness to cheap MIDI (real records measure +0.2 to +0.35);
fits, CLAP's likeness to the words asked for.   judge.py [-w "words"] file[@from-to] ..."""
import json
import logging
import sys
import warnings
from pathlib import Path

import numpy as np
import onnxruntime as ort
import soundfile as sf
import torch
from scipy import signal

warnings.filterwarnings("ignore")
logging.disable(50)
from audiobox_aesthetics.model.aes import AesMultiOutput
from transformers import AutoTokenizer, ClapFeatureExtractor

HERE = Path(__file__).resolve().parent / "files/judge"
LIVE = ["a professional live recording of real musicians playing acoustic instruments in a concert hall",
        "high quality studio recording of an orchestra"]
FAKE = ["cheap MIDI music made with synthesizer presets",
        "low quality artificial keyboard music with fake instruments"]
torch.set_num_threads(4)
AES = AesMultiOutput.from_pretrained(str(HERE / "aes")).eval()
OPT = ort.SessionOptions()
OPT.intra_op_num_threads = 4
HEAR, READ = (ort.InferenceSession(str(HERE / "clap/onnx" / f), OPT)
              for f in ("audio_model.onnx", "text_model_quantized.onnx"))
FEATURES, TOKENS = ClapFeatureExtractor.from_pretrained(HERE / "clap"), AutoTokenizer.from_pretrained(HERE / "clap")


def load(name):
    path, *part = name.split("@")
    x, rate = sf.read(path, dtype="float32", always_2d=True)
    if part:
        a, b = map(float, part[0].split("-"))
        x = x[int(a * rate):int(b * rate)]
    x = x.mean(axis=1)
    if rate != 48000:
        g = np.gcd(rate, 48000)
        x = signal.resample_poly(x, 48000 // g, rate // g)
    # Everything is heard at one level, or the louder one wins.
    return (x * .08 / (np.sqrt((x ** 2).mean()) + 1e-9)).astype("f")


def windows(x, n):
    if len(x) <= n:
        return [np.resize(x, n)]
    return [x[int(a):int(a) + n] for a in np.linspace(0, len(x) - n, int(np.ceil(len(x) / n)))]


def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def words(lines):
    t = TOKENS(lines, padding=True, truncation=True, max_length=77, return_tensors="np")
    return unit(READ.run(None, {i.name: t[i.name].astype("int64") for i in READ.get_inputs()})[0])


def hear(x, asked):
    y = torch.tensor(np.stack(windows(signal.resample_poly(x, 1, 3).astype("f"), 160000)))[:, None]
    with torch.inference_mode():
        p = AES({"wav": y, "mask": torch.ones_like(y, dtype=torch.bool)})
    out = {k: float(p[k].mean() * AES.target_transform[k]["std"] + AES.target_transform[k]["mean"]) for k in ("PQ", "CE")}
    name = HEAR.get_inputs()[0].name
    e = [HEAR.run(None, {name: FEATURES(w, sampling_rate=48000, return_tensors="np")["input_features"].astype("f")})[0][0]
         for w in windows(x, 480000)]
    e = unit(unit(np.stack(e)).mean(axis=0))
    out["live"] = float((words(LIVE) @ e).mean() - (words(FAKE) @ e).mean())
    if asked:
        out["fits"] = float(words([asked])[0] @ e)
    return {k: round(v, 3) for k, v in out.items()}


if __name__ == "__main__":
    args, asked = sys.argv[1:], None
    if args[0] == "-w":
        asked, args = args[1], args[2:]
    for name in args:
        print(json.dumps(dict(file="/".join(Path(name).parts[-2:]), **hear(load(name), asked))), flush=True)
