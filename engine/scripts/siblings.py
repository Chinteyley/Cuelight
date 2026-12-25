# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy", "pillow", "fonttools", "brotli"]
# ///
"""Sibling check: how much a film shares with every other film in the studio.

Usage:
  uv run siblings.py <film-dir> [--films <films-root>] [--json out.json]

Two films for different products should differ on most axes. This fingerprints a film from its
cue sheet, its scene code and (when rendered) its decoded frames, then compares it with each
sibling. Films of the same product (same `product` in cues.json, or the same slug without a
trailing -vN) are listed but never flagged: a series may share a world on purpose.

Axes (each one is either shared or different):
  palette   score.style                       tempo     |ΔBPM| < 6
  key       tonic + mode from chords/bass     drums     drum patterns (Jaccard ≥ .6)
  foley     built-in sfx kinds (Jaccard ≥ .5) voice     voiceover yes/no + music source
  type      primary typeface                  accents   saturated hue buckets (Jaccard ≥ .5)
  ground    rendered ground: light/mid/dark + hue
  layout    where the picture's detail sits (4x5 edge map, cosine ≥ .93)
  rhythm    hard cuts per minute within 30% (needs .build/seams.json from `launch qa`)
"""
import argparse
import colorsys
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

KRUMHANSL_MAJ = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
KRUMHANSL_MIN = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
NOTES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
GENERIC_FONTS = {"-apple-system", "blinkmacsystemfont", "system-ui", "sans-serif", "serif", "monospace",
                 "ui-monospace", "ui-sans-serif", "helvetica", "arial", "segoe ui", "inherit"}


def product_of(cues: dict, film: Path) -> str:
    # A version (-v2) or a production round (-r2) of one product is a series, not a sibling
    return re.sub(r"-(v|r)\d+$", "", cues.get("product") or cues.get("slug") or film.name)


def estimate_key(score: dict):
    hist = np.zeros(12)
    for c in score.get("chords", []):
        for m in c.get("midi", []):
            hist[m % 12] += 1.0
    for b in score.get("bassline", []):
        hist[b["midi"] % 12] += 1.5 * b.get("durBeats", 1)
    for m in score.get("melody", []):
        hist[m["midi"] % 12] += 0.5 * m.get("durBeats", 1)
    if hist.sum() == 0:
        return None
    best = None
    for tonic in range(12):
        for mode, prof in (("major", KRUMHANSL_MAJ), ("minor", KRUMHANSL_MIN)):
            r = float(np.corrcoef(hist, np.roll(prof, tonic))[0, 1])
            if best is None or r > best[0]:
                best = (r, f"{NOTES[tonic]} {mode}")
    return best[1]


def code_text(film: Path) -> str:
    parts = []
    for pat in ("assets/scene*.js", "compositions/*.html", "index.html"):
        for f in film.glob(pat):
            try:
                parts.append(f.read_text(errors="ignore"))
            except OSError:
                pass
    return "\n".join(parts)


def fonts_in(code: str):
    found = []
    for m in re.finditer(r"font-family\s*:\s*([^;\"'}]+)", code):
        found += [x.strip().strip("'\"") for x in m.group(1).split(",")]
    for m in re.finditer(r"\d{3}\s+(?:italic\s+)?\$?\{?[\w.]*\}?\d*px\s+([^`'\"]+)[`'\"]", code):
        found += [x.strip().strip("'\"") for x in m.group(1).split(",")]
    for m in re.finditer(r"px\s+([A-Za-z][\w \-]*?)['\"`]", code):
        found.append(m.group(1).strip())
    counts = {}
    for f in found:
        k = f.lower()
        if not k or k in GENERIC_FONTS or "${" in f:
            continue
        counts[f] = counts.get(f, 0) + 1
    return sorted(counts, key=counts.get, reverse=True)


def font_files(film: Path):
    """Typeface families from the font files a film ships (assets/**/*.woff2|ttf|otf)."""
    drop = {"latin", "ext", "wght", "normal", "italic", "regular", "variable", "vf", "subset"}
    fams = set()
    for f in film.glob("assets/**/*"):
        if f.suffix.lower() in (".woff2", ".woff", ".ttf", ".otf") and "node_modules" not in f.parts:
            toks = [t for t in re.split(r"[-_ ]+", f.stem.lower()) if t not in drop and not t.isdigit()]
            if toks:
                fams.add(" ".join(toks))
    return sorted(fams)


# Families whose files carry no class metadata (common on Google Fonts builds)
SLAB_NAMES = ("rokkitt", "arvo", "bitter", "aleo", "crete", "museo", "kameron", "podkova", "glegoo", "sanchez", "noticia", "domine", "copse", "patua", "enriqueta", "solway", "rockwell", "clarendon", "courier")
SCRIPT_NAMES = ("reenie", "caveat", "kalam", "homemade", "shadows-into", "indie-flower", "permanent-marker", "gochi", "patrick-hand", "nanum-pen", "rock-salt", "dancing-script", "pacifico")
SERIF_NAMES = ("fraunces", "playfair", "instrument-serif", "dm-serif", "garamond", "newsreader", "lora", "merriweather", "libre-baskerville", "baskerville", "caslon", "spectral", "crimson", "cormorant", "source-serif", "ibm-plex-serif", "young-serif", "gloock", "bodoni", "didot", "literata", "besley", "eb-garamond", "pt-serif", "noto-serif", "tiempos", "georgia")


def type_classes(film: Path):
    """Typeface classes from the shipped font files (OS/2 PANOSE + fixed pitch): serif, slab, sans, mono, script."""
    try:
        from fontTools.ttLib import TTFont
    except ImportError:
        return []
    out = set()
    for f in film.glob("assets/**/*"):
        if f.suffix.lower() not in (".woff2", ".woff", ".ttf", ".otf") or "node_modules" in f.parts:
            continue
        try:
            t = TTFont(str(f), lazy=True)
            if t["post"].isFixedPitch:
                out.add("mono")
                continue
            os2 = t["OS/2"]
            pan = os2.panose
            ibm = os2.sFamilyClass >> 8  # IBM class: 1-5,7 serif families, 8 sans, 10 script
            if ibm in (1, 2, 3, 4, 7):
                out.add("serif")
            elif ibm == 5:
                out.add("slab")
            elif ibm == 8:
                out.add("sans")
            elif ibm == 10 or pan.bFamilyType == 3:
                out.add("script")
            elif pan.bFamilyType == 2 and 2 <= pan.bSerifStyle <= 10:  # PANOSE when the IBM class is unset
                out.add("slab" if pan.bSerifStyle in (6, 7, 8, 9, 10) else "serif")
            elif pan.bFamilyType == 2 and pan.bSerifStyle >= 11:
                out.add("sans")
            else:
                # Most Google Fonts leave both IBM class and PANOSE unset: fall back to the name
                name = f.stem.lower()
                out.add("mono" if "mono" in name else "script" if any(k in name for k in SCRIPT_NAMES) else "slab" if "slab" in name or any(k in name for k in SLAB_NAMES)
                        else "serif" if ("serif" in name and "sans" not in name) or any(k in name for k in SERIF_NAMES) else "sans")
        except Exception:
            continue
    return sorted(out)


def hue_buckets_from_hex(code: str):
    buckets = {}
    for h in re.findall(r"#([0-9a-fA-F]{6})\b", code):
        r, g, b = (int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))
        hh, s, v = colorsys.rgb_to_hsv(r, g, b)
        if s >= 0.35 and v >= 0.3:
            k = int(hh * 12) % 12
            buckets[k] = buckets.get(k, 0) + 1
    total = sum(buckets.values()) or 1
    return sorted(k for k, n in buckets.items() if n / total >= 0.08)


def render_axes(mp4: Path):
    """Ground (median frame color) and layout (4x5 edge-density map) from 16 decoded frames."""
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
                            "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(mp4)],
                           capture_output=True, text=True)
    n = int(probe.stdout.strip() or 0)
    if n < 16:
        return None
    w, h = 96, 120
    sel = "+".join(f"eq(n\\,{int(i * (n - 1) / 15)})" for i in range(16))
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp4), "-vf", f"select='{sel}',scale={w}:{h}",
                        "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       capture_output=True)
    raw = np.frombuffer(p.stdout, dtype=np.uint8)
    k = len(raw) // (w * h * 3)
    if k == 0:
        return None
    fr = raw[: k * w * h * 3].reshape(k, h, w, 3).astype(np.float32) / 255
    med = np.median(fr.reshape(-1, 3), axis=0)
    hh, s, v = colorsys.rgb_to_hsv(*med)
    lum = 0.2126 * med[0] + 0.7152 * med[1] + 0.0722 * med[2]
    ground = ("dark" if lum < 0.22 else "light" if lum > 0.6 else "mid", int(hh * 12) % 12 if s > 0.15 else None)
    gray = fr.mean(axis=3)
    gy, gx = np.gradient(gray, axis=(1, 2))
    g = np.hypot(gx, gy).mean(axis=0)
    grid = g[: h // 5 * 5, : w // 4 * 4].reshape(5, h // 5, 4, w // 4).mean(axis=(1, 3)).ravel()
    grid = grid / (np.linalg.norm(grid) + 1e-9)
    # Saturated accents actually on screen
    flat = fr.reshape(-1, 3)
    hsv = np.array([colorsys.rgb_to_hsv(*c) for c in flat[:: max(1, len(flat) // 6000)]])
    sat = hsv[(hsv[:, 1] > 0.4) & (hsv[:, 2] > 0.35)]
    acc = []
    if len(sat):
        counts = np.bincount((sat[:, 0] * 12).astype(int) % 12, minlength=12)
        acc = [int(i) for i in np.nonzero(counts / counts.sum() >= 0.1)[0]]
    return {"ground": ground, "layout": grid.round(4).tolist(), "screenAccents": acc}


def fingerprint(film: Path, video: Path | None = None):
    cues_path = film / "cues.json"
    if not cues_path.exists():
        return None
    cues = json.loads(cues_path.read_text())
    score = cues.get("score", {})
    # The compiled score includes what `score.arrange` composed (sections, chords); the raw sheet
    # leaves those empty. Mute stays the author's.
    res_path = film / "cues.resolved.json"
    if res_path.exists():
        try:
            rs = json.loads(res_path.read_text()).get("score", {})
            score = {**score, **{k: rs[k] for k in ("sections", "chords", "bassline", "melody") if rs.get(k) and not score.get(k)}}
        except (json.JSONDecodeError, OSError):
            pass
    events = cues.get("events", [])
    code = code_text(film)
    fp = {
        "film": film.name,
        "product": product_of(cues, film),
        "palette": score.get("style", "tech-kinetic"),
        "bpm": cues.get("bpm"),
        "key": estimate_key(score),
        "drums": [] if "sections" in score.get("mute", []) else sorted({s.get("drums", "none") for s in score.get("sections", [])} - {"none"}),
        "foley": sorted({e["audio"]["sfx"] for e in events if (e.get("audio") or {}).get("sfx")}),
        "voice": any((e.get("audio") or {}).get("voice") for e in events),
        "track": bool(score.get("track")),
        "fonts": font_files(film) or [f.lower() for f in fonts_in(code)[:3]] or (["system"] if re.search(r"-apple-system|system-ui|BlinkMacSystemFont", code) else []),
        "story": story_words(cues.get("treatment") or {}),
        "typeClass": type_classes(film),
        "structure": str((cues.get("treatment") or {}).get("structure", "")).strip().lower().split(":")[0].split(" — ")[0],
        "payoffAt": payoff_position(cues),
        "accents": hue_buckets_from_hex(code),
        "mtime": cues_path.stat().st_mtime,
    }
    lines = [str((e.get("visual") or {}).get("text", "")).strip() for e in events]
    lines = [t for t in lines if len(t.split()) >= 2]
    fp["periodCopy"] = bool(lines) and sum(t.endswith(".") for t in lines) / len(lines) >= 0.5
    fp["counter"] = "counterValue" in code
    tr = cues.get("treatment") or {}
    # Plan-time look: before any render, the treatment's ground hex stands in for the rendered one
    m = re.search(r"#([0-9a-fA-F]{6})", str(tr.get("ground", "")))
    if m:
        r_, g_, b_ = (int(m.group(1)[i : i + 2], 16) / 255 for i in (0, 2, 4))
        hh, ss, _ = colorsys.rgb_to_hsv(r_, g_, b_)
        lum = 0.2126 * r_ + 0.7152 * g_ + 0.0722 * b_
        fp["ground"] = ("dark" if lum < 0.22 else "light" if lum > 0.6 else "mid", int(hh * 12) % 12 if ss > 0.15 else None)
    if not fp["key"] and tr.get("key"):
        fp["key"] = str(tr["key"]).strip()
    mp4 = video or film / "out.mp4"
    if mp4.exists():
        r = render_axes(mp4)
        if r:
            fp.update(r)
            if r["screenAccents"]:
                fp["accents"] = r["screenAccents"]
    seams = film / ".build" / "seams.json"
    if seams.exists():
        s = json.loads(seams.read_text())
        dur = s["frames"] / s["fps"]
        n_cuts = s.get("cutCount", len([c for c in s["cuts"] if c.get("kind", "cut") == "cut"]))
        fp["cutsPerMin"] = round(n_cuts / dur * 60, 1)
    files = sorted({Path(e["audio"]["file"]).stem for e in events if (e.get("audio") or {}).get("file")})
    fp["foley"] = sorted(set(fp["foley"]) | {f"file:{x}" for x in files})
    return fp


STOP = set("a an the and or of to in on for with by from at as is are be it its this that into over under then than not no".split())


def story_words(tr: dict):
    """Content words of the treatment's hook, layout and ending: the opening move and the shape."""
    text = " ".join(str(tr.get(k, "")) for k in ("hook", "layout", "ending")).lower()
    return sorted({w for w in re.findall(r"[a-z]{4,}", text) if w not in STOP})


def payoff_position(cues: dict):
    """Where the payoff sits, as a share of the film (0..1) — every film peaking at 0:20 of 0:26 is a template."""
    tr = cues.get("treatment") or {}
    ev = next((e for e in cues.get("events", []) if e.get("id") == tr.get("payoff")), None)
    if not ev:
        return None
    at = ev.get("at")
    bpm, bpb = cues.get("bpm") or 120, cues.get("beatsPerBar") or 4
    dur = cues.get("durationSec") or (cues.get("durationFrames", 0) / (cues.get("fps") or 60))
    try:
        if isinstance(at, str) and ":" in at:
            bar, beat = at.split(":")
            t = ((int(bar) - 1) * bpb + float(beat) - 1) * 60 / bpm
        elif isinstance(at, dict) and "frame" in at:
            t = at["frame"] / (cues.get("fps") or 60)
        elif isinstance(at, dict) and "sec" in at:
            t = at["sec"]
        else:
            t = float(str(at).rstrip("s"))
        return round(t / dur, 3) if dur else None
    except (ValueError, TypeError):
        return None


def jacc(a, b):
    a, b = set(a), set(b)
    return 1.0 if not a and not b else len(a & b) / len(a | b)


def compare(a, b):
    """Return {axis: True (shared) | False (different)} for axes both films can answer."""
    out = {}
    out["palette"] = a["palette"] == b["palette"]
    if a["bpm"] and b["bpm"]:
        out["tempo"] = abs(a["bpm"] - b["bpm"]) < 6
    if a["key"] and b["key"]:
        out["key"] = a["key"] == b["key"]
    # Two empty sets say nothing about each other: compare only when one side has something
    if a["drums"] or b["drums"]:
        out["drums"] = jacc(a["drums"], b["drums"]) >= 0.6
    if a["foley"] or b["foley"]:
        out["foley"] = jacc(a["foley"], b["foley"]) >= 0.5
    # "No voice, no track" is the default, not a shared choice: compare only when either made one
    if a["voice"] or b["voice"] or a["track"] or b["track"]:
        out["voice"] = (a["voice"], a["track"]) == (b["voice"], b["track"])
    if a["fonts"] and b["fonts"]:
        out["type"] = jacc(a["fonts"], b["fonts"]) >= 0.5
    if a["accents"] and b["accents"]:
        out["accents"] = jacc(a["accents"], b["accents"]) >= 0.5
    if "ground" in a and "ground" in b:
        ga, gb = a["ground"], b["ground"]
        out["ground"] = ga[0] == gb[0] and (ga[1] is None or gb[1] is None or min(abs(ga[1] - gb[1]), 12 - abs(ga[1] - gb[1])) <= 1)
    if "layout" in a and "layout" in b:
        out["layout"] = float(np.dot(a["layout"], b["layout"])) >= 0.93
    if a.get("typeClass") and b.get("typeClass"):
        out["typeClass"] = jacc(a["typeClass"], b["typeClass"]) >= 0.5
    if a.get("structure") and b.get("structure"):
        out["structure"] = a["structure"] == b["structure"]
    if a.get("payoffAt") is not None and b.get("payoffAt") is not None:
        out["payoffAt"] = abs(a["payoffAt"] - b["payoffAt"]) <= 0.08
    if a.get("story") and b.get("story"):
        out["story"] = jacc(a["story"], b["story"]) >= 0.3
    if "cutsPerMin" in a and "cutsPerMin" in b:
        hi = max(a["cutsPerMin"], b["cutsPerMin"], 1e-6)
        out["rhythm"] = abs(a["cutsPerMin"] - b["cutsPerMin"]) / hi <= 0.3
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("film")
    ap.add_argument("--films", default="", help="Root holding sibling film folders (default: the film's parent)")
    ap.add_argument("--json", default="")
    ap.add_argument("--video", default="", help="The render to fingerprint (default: <film>/out.mp4)")
    ap.add_argument("--max-shared", type=float, default=0.5, help="Flag a different-product sibling sharing more than this share of axes")
    args = ap.parse_args()

    film = Path(args.film).resolve()
    root = Path(args.films).resolve() if args.films else film.parent
    me = fingerprint(film, Path(args.video).resolve() if args.video else None)
    if not me:
        print(f"no cues.json in {film}", file=sys.stderr)
        sys.exit(2)
    print(f"SIBLINGS: {me['film']} (product: {me['product']})")
    print(f"  palette {me['palette']} · {me['bpm']} BPM · key {me['key']} · drums {','.join(me['drums']) or '-'} · "
          f"voice {'yes' if me['voice'] else 'no'} · track {'yes' if me['track'] else 'no'}")
    print(f"  type {', '.join(me['fonts']) or '?'} · accents {me['accents']} · ground {me.get('ground', '?')} · cuts/min {me.get('cutsPerMin', '?')}")
    print("-" * 92)
    print(f"  {'FILM':<26} {'PALETTE':<14} {'BPM':>5} {'KEY':<9} {'VOICE':<5} {'TYPE':<22} {'GROUND':<10} {'CUTS/MIN':<8} {'CLASS':<10} PAYOFF@")
    def row(fp):
        g = fp.get("ground")
        print(f"  {fp['film']:<26} {fp['palette']:<14} {str(fp['bpm']):>5} {str(fp['key'] or '-'):<9} {'yes' if fp['voice'] else 'no':<5} "
              f"{', '.join(fp['fonts'])[:22] or '?':<22} {(g[0] if g else '?'):<10} {str(fp.get('cutsPerMin', '?')):<8} "
              f"{'/'.join(fp.get('typeClass') or []) or '?':<10} {fp.get('payoffAt') if fp.get('payoffAt') is not None else '?'}")
    row(me)
    others = []
    for other in sorted(p for p in root.iterdir() if p.is_dir() and not p.samefile(film)):
        fo = fingerprint(other)
        if fo:
            others.append(fo)
            row(fo)
    print("-" * 92)
    rows, flagged = [], 0
    groups = {"sound": {"palette", "tempo", "key", "drums", "foley", "voice"}, "look": {"type", "typeClass", "accents", "ground", "layout"}, "edit": {"rhythm", "story", "structure", "payoffAt"}}
    for fo in others:
        cmp = compare(me, fo)
        shared = [k for k, v in cmp.items() if v]
        share = len(shared) / max(1, len(cmp))
        same_product = fo["product"] == me["product"]
        # Too close overall, OR in the sound alone, OR in the look alone (so a palette and tempo
        # change can't hide an unchanged picture, and vice versa)
        def gshare(g):
            ax = [k for k in cmp if k in groups[g]]
            return len([k for k in ax if cmp[k]]) / len(ax) if len(ax) >= 3 else 0
        close_in = [g for g in ("sound", "look") if gshare(g) >= 0.75]
        flag = (not same_product) and (share > args.max_shared or bool(close_in))
        flagged += flag
        tag = "series" if same_product else (("TOO CLOSE" + (f" ({'/'.join(close_in)})" if close_in else "")) if flag else "ok")
        by = "  ".join(f"{g} {len([k for k in shared if k in ax])}/{len([k for k in cmp if k in ax])}" for g, ax in groups.items() if any(k in ax for k in cmp))
        print(f"  {fo['film']:<28} {len(shared):>2}/{len(cmp):<2} shared  {tag:<17} [{by}]  {', '.join(shared)}")
        rows.append({"film": fo["film"], "sameProduct": same_product, "shared": shared, "axes": len(cmp), "flag": flag})
    # Studio tells: traits no pairwise average catches. Two films can each be "ok" against each other
    # while every recent film is a serif headline, period-ended copy and a payoff at 70%.
    recent = sorted((fo for fo in others if fo["product"] != me["product"]), key=lambda f: -f["mtime"])[:5]
    tells = {
        "serif/slab headlines": lambda f: bool({"serif", "slab"} & set(f.get("typeClass") or [])),
        "no voice": lambda f: not f["voice"],
        "payoff at 65-80%": lambda f: f.get("payoffAt") is not None and 0.65 <= f["payoffAt"] <= 0.8,
        "period-ended copy": lambda f: f.get("periodCopy"),
        "ticking counter": lambda f: f.get("counter"),
        f"structure '{me['structure']}'": lambda f: bool(me["structure"]) and f["structure"] == me["structure"],
        f"palette {me['palette']}": lambda f: f["palette"] == me["palette"],
    }
    if len(recent) >= 3:
        hits = [(name, sum(bool(t(f)) for f in recent)) for name, t in tells.items() if t(me)]
        worn = [(name, n) for name, n in hits if n >= 3]
        print(f"studio tells vs the last {len(recent)} films: " + (", ".join(f"{name} ({n}/{len(recent)})" for name, n in worn) + " — a house habit; break at least one" if worn else "none worn"))
    print("-" * 92)
    print(f"summary: {flagged} different-product sibling(s) share more than {args.max_shared:.0%} of axes"
          + (" — change the shared axes (sound.md palettes/tempo/key, treatment.md world, editing rhythm)" if flagged else ""))
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps({"me": me, "siblings": rows}, indent=2) + "\n")
    sys.exit(0)


if __name__ == "__main__":
    main()
