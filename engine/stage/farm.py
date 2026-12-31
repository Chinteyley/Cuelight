"""Draws a scene's frames on every Mac you have, and only the ones, and the parts of them, that changed.

It works in two rounds. Every frame is posed, and the ones that look different from last time are drawn small: that is
the draft. Then the drafts show where each frame differs from one that is already finished, and only that part is
drawn at full quality and laid over it.

The scene script takes `<out folder> <width> <samples> <frames>` and loops with `frames.asked` and `frames.draw`.
Other Macs are lines in ~/.config/launch/farm: `<ssh host> <folder this repo is in there>`.
"""
import argparse, json, math, os, pathlib, shlex, shutil, signal, statistics, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from fnmatch import fnmatch

import numpy as np
from PIL import Image
from scipy.ndimage import binary_dilation, gaussian_filter, label

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[1]
MACS = pathlib.Path.home() / ".config/launch/farm"
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "-o", "ServerAliveInterval=5", "-o", "ControlMaster=auto", "-o", "ControlPersist=60",
       "-o", "ControlPath=/tmp/farm-%C"]  # One connection for everything, so each step doesn't knock again.
SMALL = 360, 4  # A draft's width and samples: enough to judge movement on a phone.

# What things cost, where a whole frame is 1. Measured on an M6: 1.4 s whole, 0.55 s for a quarter of the picture.
PART, AREA, MOVE = 0.15, 0.85, 0.3
# The parts come in these widths and heights only. The denoiser compiles itself again for every new size, which takes
# the Mac 2 to 12 s and now and then hangs for minutes. Moving a part of a known size costs nothing.
WIDE, HIGH = (0.4, 0.7, 1), (0.3, 0.6, 1)
REACH = 20  # How many frames away a finished one can be and still help.
QUEUE = pathlib.Path("/tmp/cuelight-blender-turns")  # Where `bl` keeps who is waiting, as <since>.<caller>.<pid>.
TURN = 90, 300  # Seconds one of our two Blenders, or our only one, keeps its slot while someone else waits.
SKIP = "__pycache__", "*.mp4", "*.mov", "*.wav", "*.mp3"  # What no scene is made from.
NOTES = "*.md", "*.sh"  # What people edit while a farm runs. Another Mac still gets them, a scene may read its words from one.
NUMBER = "[0-9]" * 4
MADE = "draft", "raw", "seen", "farm.json", "farm.new", "changed.txt", f"{NUMBER}*.png", f".{NUMBER}*.png"  # What a farm puts next to its farm.json.
JOINED = " joined"  # In the book, behind the mark of a final that wasn't drawn whole.
# Blender keeps a picture it has read, and the mark has the date of the file. So a draft can show the old one under the new one's mark.
PICTURES = ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".exr", ".hdr"


class Mac:
    def __init__(self, host="", home=""):
        self.host, self.home, self.name = host, home, host or "this Mac"

    def command(self, script, folder, size, samples):
        words = [str(HERE.relative_to(REPO) / "bl"), "--quiet", "--python-exit-code", "1", "-P", rel(script), "--",
                 str(folder.relative_to(REPO)), str(size), str(samples), "farm"]
        if not self.host:
            return words
        return [*SSH, self.host, f"cd {shlex.quote(self.home)} && exec /bin/zsh -lc {shlex.quote('exec ' + shlex.join(words))}"]

    def send(self, things, out):
        """Code and models go over, never the pictures being made or the sound."""
        skip = [f"--exclude={x}" for x in SKIP]
        folders = sorted({rel(d if d.is_dir() else d.parent) for d in things})
        subprocess.run([*SSH, self.host, "mkdir -p " + shlex.join(f"{self.home}/{d}" for d in folders)], check=True, stdin=subprocess.DEVNULL)
        def one(d):
            # The rounds of another farm stay here, because it may have newer ones over there. Its finals go, a scene may show one.
            own = [f"--exclude=/{folder.relative_to(d) / x}" for folder, _, made in walk(d, out) for x in made if "*" not in x]
            subprocess.run(["rsync", "-a", "-e", shlex.join(SSH), *skip, *own, f"{d}/" if d.is_dir() else str(d),
                            f"{self.host}:{self.home}/{rel(d)}{'/' if d.is_dir() else ''}"], check=True, stdin=subprocess.DEVNULL)
        with ThreadPoolExecutor() as pool:
            list(pool.map(one, things))

    def fetch(self, folder, done):
        if self.host and done:
            names = "".join(f"{f:04d}.png\n" for f in done)
            subprocess.run(["rsync", "-a", "-e", shlex.join(SSH), "--files-from=-", f"{self.host}:{self.home}/{rel(folder)}/",
                            f"{folder}/"], input=names.encode(), check=True)


def rel(path):
    return str(pathlib.Path(path).resolve().relative_to(REPO))


def walk(thing, out):
    """Every folder in here with its files, and what in it was made by this farm or another. Nothing, if it is a file."""
    for folder, inside, names in os.walk(thing):
        folder = pathlib.Path(folder)
        made = MADE if "farm.json" in names else ()
        if folder == thing != out and out.is_relative_to(thing):
            made = *made, out.relative_to(thing).parts[0]
        inside[:] = [d for d in inside if d not in (*SKIP, *made)]
        yield folder, names, made


def files(things, named, out):
    """What the scene is made from, with dates. A Blender that starts later reads whatever is there by then."""
    paths, found = [d for d in named if not d.is_dir()], {}
    for thing in (*things, *named):
        for folder, names, made in walk(thing, out):
            if folder in named and folder != out:  # Even another farm's pictures, if they were asked for.
                made = ()
            paths += [folder / n for n in names if not any(fnmatch(n, x) for x in (*SKIP, *NOTES, *made))]
    for p in paths:
        try:
            found[p] = p.stat().st_mtime_ns
        except FileNotFoundError:  # Replaced just now, or a link to nowhere.
            pass
    return found


def machines(here):
    macs = [Mac(), Mac()]  # Two Blenders each: one leaves the GPU idle while it gets the next frame ready.
    for line in MACS.read_text().splitlines() if MACS.exists() and not here else ():
        if line.strip() and not line.startswith("#"):
            mac, twin = (Mac(*line.split(None, 1)) for _ in range(2))
            if subprocess.run([*SSH, mac.host, "true"], stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
                print(f"{mac.name} doesn't answer, going on without it")
            else:
                macs += mac, twin
    return macs


def close_pool(pool):
    """Ends the Blenders kept from the last round, which gives their turns in `bl` back."""
    for p, _, _ in pool.values():
        try:
            p.stdin.close()
        except OSError:
            pass
    for p, _, _ in pool.values():
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):  # Gone, or just going.
                pass
    pool.clear()


def chunk(fs, n_macs):
    """Contiguous runs sized to stay inside shots while still balancing across all Macs."""
    if not fs:
        return []
    step = max(1, min(64, math.ceil(len(fs) / (n_macs * 2))))
    return [(None, fs[i:i + step]) for i in range(0, len(fs), step)]


class Round:
    """Runs of frames that share one part of the picture. Each Mac works through a run, then takes the next.

    `start` is the folder, width and samples every Blender is started with, whatever this round draws. They are the
    final's, so that its size and quality are what the scene script makes of them, and a draft is a smaller one of it.
    With `keep`, Blenders that are free at the end wait in `pool` for the next round. As long as `untouched()`, they show
    the scene of the draft, so no frame's mark is read a second time."""
    stopped = False  # Someone wants farm to end. Only looked at between frames, so that nothing breaks off while it is written down.

    def __init__(self, macs, script, start, folder, size, samples, runs, marks, pool, keep=False, untouched=lambda: False):
        self.lock, self.runs, self.marks = threading.Lock(), [[box, list(fs)] for box, fs in runs], marks
        self.now, self.drawn, self.same, self.errors = {}, {}, {}, {}
        self.crew, self.awake = {}, set()
        self.busy, self.took, self.twice = {}, [], set()
        self.lent, self.shut, self.lost = 0, False, set()
        self.script, self.start, self.want, self.macs, self.folder = script, start, (folder, size, samples), macs, folder
        self.pool, self.keep, self.untouched, self.sure = pool, keep, untouched, untouched()
        self.total = sum(len(fs) for _, fs in runs)

    def go(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        began, crew = time.time(), [threading.Thread(target=self.work, args=(m,), daemon=True) for m in self.macs]
        try:
            for t in crew:
                t.start()
            while any(t.is_alive() for t in crew):
                time.sleep(0.05)
                if self.over() or Round.stopped:
                    break  # A Blender still waiting for its turn in `bl` isn't needed any more.
        finally:
            with self.lock:
                self.shut = True
            keep, ended = self.keep and not Round.stopped and self.over(), set()
            for mac, p in list(self.crew.items()):
                if keep and p in self.awake and mac not in self.busy:
                    continue
                ended.add(p)
                try:
                    p.stdin.close()
                except OSError:  # It is gone, and the last words to it never left.
                    pass
                if p.poll() is None and (p not in self.awake or mac in self.busy):  # Waiting for its turn, or on a frame someone else made.
                    try:
                        os.killpg(p.pid, signal.SIGKILL if p in self.awake else signal.SIGTERM)
                    except (ProcessLookupError, PermissionError):  # Gone, or just going.
                        pass
            if keep:
                until = time.time() + 5
                for t in crew:
                    t.join(max(0, until - time.time()))
                with self.lock:
                    for mac in [m for m, (p, _, _) in self.pool.items() if p in ended]:
                        del self.pool[mac]
            self.lost = {f for f, (_, who) in self.drawn.items() if who.host}
            try:
                for mac in self.macs:
                    theirs = {f for f in self.lost if self.drawn[f][1] is mac}
                    try:
                        mac.fetch(self.folder, theirs)
                        self.lost -= theirs
                    except subprocess.CalledProcessError as e:
                        self.errors[mac] = f"its frames didn't come over, rsync ended with {e.returncode}"
            finally:
                for f in self.lost:
                    del self.drawn[f]
        left = self.total - len(self.drawn) - len(self.same)
        for mac, why in self.errors.items():
            print(f"{mac.name} stopped:\n{why}", file=sys.stderr)
        if left:
            sys.exit("stopped" if Round.stopped else f"{left} frames were not drawn")
        names = [who.name for _, who in self.drawn.values()]
        share = ", ".join(f"{n} {names.count(n)}" for n in dict.fromkeys(m.name for m in self.macs))
        print(f"  {len(self.drawn)} drawn ({share}), {len(self.same)} unchanged, {time.time() - began:.0f} s", flush=True)

    def over(self):
        return len(self.drawn) + len(self.same) == self.total

    def made(self, f):
        return f in self.drawn or f in self.same

    def next(self, mac):
        with self.lock:
            run = self.now.get(mac)
            if not run or not run[1]:
                if self.runs:
                    run = self.runs.pop(0)
                else:  # Nothing left to start, so take the far half of the longest run still going.
                    most = max(self.now.values(), key=lambda r: len(r[1]), default=None)
                    if not most or len(most[1]) < 2:
                        run = most if most and most[1] else None
                    else:
                        cut = (len(most[1]) + 1) // 2
                        run = [most[0], most[1][cut:]]
                        del most[1][cut:]
                if not run:
                    return self.late(mac)
                self.now[mac] = run
            return run[1].pop(0), run[0]

    def late(self, mac):
        """A frame that takes far longer than the others. A GPU can hang for minutes, so another Mac draws it too, if one is there."""
        limit = max(10, 6 * statistics.median(self.took or [10]))
        for m, (f, box, since) in self.busy.items():
            others = any(o.host != m.host and p in self.awake for o, p in self.crew.items())
            if (m.host != mac.host or not others) and f not in self.twice and time.time() - since > limit:
                self.twice.add(f)
                return f, box

    def lend(self, p, since):
        """Whether this Blender should make way for someone else. Not both at once. Our own other one may be
        next in line and get the slot, but then its turn ends too."""
        waiting, now = {t.name.split(".")[1] for t in QUEUE.glob("*.*.*")}, time.time()
        with self.lock:
            alone = not any(o is not p and o in self.awake for m, o in self.crew.items() if not m.host)
            if not waiting - {str(o.pid) for o in self.crew.values()} or now < since + TURN[alone] or now < self.lent + 20:
                return False
            self.lent = now
            return True

    def work(self, mac):
        while self.turn(mac):
            pass

    def turn(self, mac):
        """One Blender, from its place in the queue to its end. True if it made way for someone, so another has to go on."""
        with self.lock:
            if self.shut or self.over():
                return False
            p, draws, since = self.pool.pop(mac, (None, self.start, None))
            waits = p and p.poll() is None
            if waits:
                self.awake.add(p)
            else:
                draws, since = self.start, None
                p = subprocess.Popen(mac.command(self.script, *self.start), cwd=REPO, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, bufsize=1, start_new_session=True)
            self.crew[mac] = p
        doing, tail = None, []

        def give():
            """The next frame for this Blender, or its place in the pool. False if there is no frame left."""
            nonlocal doing, draws
            while not (doing := self.next(mac)) and not self.over() and not self.shut:
                time.sleep(0.1)  # Another Blender may stop, and its frames come back.
            if not doing:
                if self.keep:
                    with self.lock:
                        self.pool[mac] = p, draws, since
                return False
            f, box = doing
            with self.lock:
                self.busy[mac] = f, box, time.time()
            words = f"{f} {'.' if self.sure else self.marks.get(f, '-')} {' '.join(f'{v:.5f}' for v in box or ())}\n"
            if draws != self.want:
                folder, size, samples = draws = self.want
                words = f"SET {size} {samples} {rel(folder)}\n{words}"
            p.stdin.write(words)
            return True

        if waits:
            try:
                if not give():
                    return False
            except OSError:  # It died between the rounds. Its silence ends the loop below, and the frame goes back.
                pass
        for line in p.stdout:
            word = line.split()
            if word[:1] != ["FARM"]:
                tail = [*tail, line][-25:] if word else tail
                continue
            if word[1] == "ready":
                self.awake.add(p)
                since = since or time.time()
                if not mac.host and self.lend(p, since):
                    p.stdin.close()
                    for _ in p.stdout:  # Until it is gone.
                        pass
                    with self.lock:
                        self.awake.discard(p)
                        left = self.now.pop(mac, None)
                        self.runs[:0] = [left] if left and left[1] else []
                    return True
                try:
                    if not give():
                        return False
                except OSError:  # It died while it had nothing to do.
                    break
            else:
                if word[3] == "." and self.sure and not self.untouched():
                    self.sure = False
                if word[3] == "." and not self.sure:
                    word[3] = "?"  # Nobody knows whether this frame still showed the scene of its draft.
                with self.lock:
                    f = int(word[2])
                    self.took.append(time.time() - self.busy.pop(mac)[2])
                    if not self.made(f) and not self.shut:
                        if word[1] == "same":
                            self.same[f] = word[3]
                        else:
                            self.drawn[f] = word[3], mac
                doing = None
        if self.over() or self.shut:
            return
        self.errors[mac] = "".join(tail)
        with self.lock:  # Its frames go back, for the others.
            self.awake.discard(p)
            self.busy.pop(mac, None)
            left = self.now.pop(mac, None)
            self.runs += [run for run in ([doing[1], [doing[0]]] if doing and not self.made(doing[0]) else None, left) if run and run[1]]


def load(path):
    return np.asarray(Image.open(path).convert("RGB"), np.float32)


def tiled(a):
    """The average colour of every 6 pixel tile."""
    h, w = (n // 6 for n in a.shape[:2])
    return a[:h * 6, :w * 6].reshape(h, 6, w, 6, 3).mean((1, 3))


def gentle(a, b, hole):
    """How much brighter each spot got from b to a, read around the hole and carried across it."""
    keep = (~hole).astype(np.float32) + 1e-4
    near = lambda t: np.stack([gaussian_filter((t[..., c] + 6) * keep, 2.5) for c in range(3)], -1)
    return near(a) / near(b)


def changed(a, b):
    """The part of a small picture, given as tiles, that has to be drawn again, as x0 y0 x1 y1, or None.

    Someone walking past also shades the whole room a little. That much `lay` takes from the draft, so only what is
    left over counts. Loose tiles don't, because the denoiser never leaves a busy shelf quite the same."""
    part = patches(np.abs(a - b).max(-1), 10)
    for _ in range(2):
        light = gentle(a, b, binary_dilation(part))
        part = part | patches(np.abs(a - (b + 6) * light + 6).max(-1), 4) | patches(np.abs(light - 1).max(-1), 0.25)
    ys, xs = np.nonzero(part.any(1))[0], np.nonzero(part.any(0))[0]
    if not len(ys):
        return None
    h, w = part.shape
    return tuple(int(v) for v in (max(0, xs[0] - 2), max(0, ys[0] - 2), min(w, xs[-1] + 3), min(h, ys[-1] + 3)))


def patches(amount, level):
    """Tiles over the level that hold together, or a few that stand far out."""
    spots, n = label(amount > level, np.ones((3, 3)))
    if not n:
        return spots > 0
    size = np.bincount(spots.ravel())
    peak = np.zeros(n + 1)
    np.maximum.at(peak, spots.ravel(), amount.ravel())
    keep = (size >= 24) | ((size >= 3) & (peak > level * 5))
    keep[0] = False
    return keep[spots]


def around(a, b):
    return b if not a else a if not b else (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def snap(box, high, wide):
    """The smallest of the fixed sizes that holds the box, with it in the middle, or as near as the edges allow."""
    def side(lo, hi, n, sizes):
        size = next(s for s in (round(n * share) for share in sizes) if s > hi - lo or s == n)
        lo = min(max(0, (lo + hi - size) // 2), n - size)
        return lo, lo + size
    (x0, x1), (y0, y1) = side(box[0], box[2], wide, WIDE), side(box[1], box[3], high, HIGH)
    return x0, y0, x1, y1


def plan(todo, now, then):
    """The cheapest way to make the frames: whole, or in runs that share one box and lie on finished ones.

    `now` is how each frame looks, `then` how the finished ones look, both in tiles. A run lies on frames finished
    before, or on one new whole frame near its middle. Returns the whole frames and the runs as box, {frame: base}, new.
    A finished frame that others lie on can be drawn whole in the same go, so only `new` says which of the two is meant."""
    high, wide = next(iter(now.values())).shape[:2]
    def part(box, count):
        if not box:
            return 0
        x0, y0, x1, y1 = snap(box, high, wide)
        return count * (PART + AREA * (x1 - x0) * (y1 - y0) / (high * wide))

    done = sorted(then)

    def match(f):
        found = []
        for k in ([f] if f in then else []) + sorted(done, key=lambda k: abs(k - f))[:2]:
            box = changed(now[f], then[k])
            found.append((part(box, 1), k, box))
            if not box:
                break
        return min(found, key=lambda c: c[0])[1:] if found else None

    pool = ThreadPoolExecutor()
    old = dict(zip(todo, pool.map(match, todo)))
    free = {f: old[f][0] for f in todo if old[f] and not old[f][1]}
    todo = [f for f in todo if f not in free]
    n = len(todo)
    best, how = [0.0] + [math.inf] * n, [None] * (n + 1)
    pairs = [(i, m) for m in range(0, n, 4) for i in range(max(0, m - REACH), min(n, m + REACH + 1)) if i != m]
    between = dict(zip(pairs, pool.map(lambda p: changed(now[todo[p[0]]], now[todo[p[1]]]), pairs)))
    lying = {}
    for m in range(0, n, 4):
        boxes = {i: between[i, m] for i in range(max(0, m - REACH), min(n, m + REACH + 1)) if i != m}
        for i in range(max(0, m - REACH), m + 1):
            box = None
            for k in range(i, m):
                box = around(box, boxes[k])
            for j in range(m + 1, min(n, m + REACH + 1) + 1):
                if j - 1 > m:
                    box = around(box, boxes[j - 1])
                cost = 1 + (MOVE + part(box, j - i - 1) if box else 0)
                if j - i > 1 and cost < lying.get((i, j), (math.inf,))[0]:
                    lying[i, j] = cost, m, box
    ends = {}
    for (i, j), way in lying.items():
        ends.setdefault(j, []).append((i, way))
    for j in range(1, n + 1):
        ways = [(best[j - 1] + 1, (j - 1, None, None))]
        box = None
        for i in range(j - 1, max(-1, j - 1 - 2 * REACH), -1):
            if not old[todo[i]]:
                break
            box = around(box, old[todo[i]][1])
            ways.append((best[i] + (MOVE + part(box, j - i) if box else 0), (i, "old", box)))
        ways += [(best[i] + cost, (i, m, box)) for i, (cost, m, box) in ends.get(j, ())]
        best[j], how[j] = min(ways, key=lambda w: w[0])
    snug = lambda box: box and snap(box, high, wide)
    whole, runs, j = [], [], n
    while j:
        i, base, box = how[j]
        if base is None:
            whole.append(todo[i])
        elif base == "old":
            runs.append((snug(box), {f: old[f][0] for f in todo[i:j]}, False))
        else:
            whole.append(todo[base])
            runs.append((snug(box), {f: todo[base] for f in todo[i:j] if f != todo[base]}, True))
        j = i
    return sorted(whole), runs[::-1] + ([(None, free, False)] if free else []), best[n]


def lay(top, under, box, now, then):
    """Puts the drawn part over a finished frame with a soft edge, and the drift of the light on the rest."""
    h, w = under.shape[:2]
    a, b = tiled(now), tiled(then)
    hole = np.zeros(a.shape[:2], bool)
    if box:
        hole[box[1]:box[3], box[0]:box[2]] = True
    light = gentle(a, b, hole)
    wide = lambda c: np.asarray(Image.fromarray(light[..., c].astype(np.float32)).resize((w, h), Image.BICUBIC))
    out = (under + 6) * np.stack([wide(c) for c in range(3)], -1) - 6
    if box:
        x0, y0, x1, y1 = pixels(box, now, w, h)
        soft = max(1, w // 90)
        ramp = lambda n, lo, hi: np.minimum(1 if not lo else (np.arange(n) + 1) / soft, 1 if not hi else (n - np.arange(n)) / soft).clip(0, 1)
        a = np.outer(ramp(y1 - y0, y0 > 0, y1 < h), ramp(x1 - x0, x0 > 0, x1 < w))[..., None]
        out[y0:y1, x0:x1] = out[y0:y1, x0:x1] * (1 - a) + top[y0:y1, x0:x1] * a
    return out.round().clip(0, 255)


def pixels(box, small, w, h):
    """The box in a full picture, a pixel inside what was drawn, but right up to the picture's own edges."""
    x0, y0, x1, y1 = share(box, small)
    return (math.ceil(x0 * w) + 1 if x0 else 0, math.ceil(y0 * h) + 1 if y0 else 0,
            math.floor(x1 * w) - 1 if x1 < 1 else w, math.floor(y1 * h) - 1 if y1 < 1 else h)


def share(box, small):
    """The box in tiles as fractions of the picture. At the far edges it slides out over the pixels no tile covers."""
    def side(lo, hi, n):
        slide = n % 6 if lo and hi == n // 6 else 0
        return (lo * 6 + slide) / n, 1 if hi == n // 6 else hi * 6 / n
    (x0, x1), (y0, y1) = side(box[0], box[2], small.shape[1]), side(box[1], box[3], small.shape[0])
    return x0, y0, x1, y1


def main():
    p = argparse.ArgumentParser(prog="farm")
    p.add_argument("scene", type=pathlib.Path)
    p.add_argument("out", type=pathlib.Path)
    p.add_argument("frames")
    p.add_argument("--draft", action="store_true", help="stop after the small frames, in <out>/draft")
    p.add_argument("--size", type=int, default=900)
    p.add_argument("--samples", type=int, default=4)
    p.add_argument("--whole", action="store_true", help="draw every final whole. Joined ones hold small movements still for a few frames")
    p.add_argument("--with", dest="also", action="append", default=[], type=pathlib.Path, help="another file or folder the scene reads")
    p.add_argument("--here", action="store_true", help="only this Mac")
    p.add_argument("--fresh", action="store_true", help="forget what was drawn before")
    a = p.parse_args()
    script, out = a.scene.resolve(), a.out.resolve()
    drafts, raw, seen = out / "draft", out / "raw", out / "seen"
    out.mkdir(parents=True, exist_ok=True)
    book = out / "farm.json"
    known = json.loads(book.read_text()) if book.exists() and not a.fresh else {"draft": {}, "final": {}}
    save = lambda: (book.with_suffix(".new").write_text(json.dumps(known)), os.replace(book.with_suffix(".new"), book))
    todo = sorted({f for part in a.frames.split(",") for f in span(part)})
    began = time.time()

    signal.signal(signal.SIGTERM, lambda *_: setattr(Round, "stopped", True))
    save()  # Now, so that a farm beside this one knows the folder for ours.
    macs, things, named = machines(a.here), [HERE, script.parent], [d.resolve() for d in a.also]
    dates = lambda: files(things, named, out)
    before = dates()
    with ThreadPoolExecutor() as pool:
        far = {m.host: m for m in macs if m.host}
        list(pool.map(lambda m: m.send([*things, *named], out), far.values()))

    marks = {f: known["draft"][str(f)] for f in todo if str(f) in known["draft"] and (drafts / f"{f:04d}.png").exists()}
    print(f"draft: {len(todo)} frames", flush=True)
    workers = {}
    try:
        start = raw, a.size, a.samples
        small = Round(macs, script, start, drafts, *SMALL, chunk(todo, len(macs)), marks, workers, keep=not a.draft)
        try:
            small.go()
        finally:
            swapped = any(p.suffix.lower() in PICTURES for p in edited(before, dates()))
            known["draft"].update({str(f): "-" if swapped else m for f, (m, _) in small.drawn.items() if (drafts / f"{f:04d}.png").exists()})
            for f in small.lost:  # The old draft may lie there, or already the new one.
                known["draft"].pop(str(f), None)
            save()
        if a.draft:
            print(f"{drafts} in {time.time() - began:.0f} s")
            again(before, dates())
            return

        kind = f"{a.size}x{a.samples}"
        want = {f: f"{kind} {known['draft'][str(f)]}" for f in todo}
        fresh = {int(f) for f, m in known["final"].items() if m.startswith(kind + " ") and (out / f"{int(f):04d}.png").exists()
                 and (seen / f"{int(f):04d}.png").exists()}
        there = {f: m if a.whole else m.removesuffix(JOINED) for f, m in known["final"].items()}
        dirty = [f for f in todo if f not in fresh or there[str(f)] != want[f] or known["draft"][str(f)] == "-"]
        if not dirty:
            print(f"nothing changed, {time.time() - began:.0f} s")
            again(before, dates())
            return
        if edited(before, dates()):
            close_pool(workers)  # They have read the old files.
        seen.mkdir(exist_ok=True)
        look = lambda d, fs: dict(zip(fs, pool.map(lambda f: tiled(load(d / f"{f:04d}.png")), fs)))
        dirty_set = set(dirty)
        need_seen = [f for f in sorted(fresh) if (f not in dirty_set or len(dirty) == 1) and any(abs(f - k) < 4 for k in dirty)] if a.whole else sorted(fresh)
        with ThreadPoolExecutor() as pool:
            now, then = look(drafts, dirty), look(seen, need_seen)
        whole, runs, cost = (dirty, [], len(dirty)) if a.whole else plan(dirty, now, then)
        small = load(drafts / f"{dirty[0]:04d}.png")
        def border(box):  # Blender counts from the bottom and cuts off fractions, and one pixel more is another size.
            x0, y0, x1, y1 = share(box, small)
            return [min(1, v + 1e-4) if v else 0 for v in (x0, 1 - y1, x1, 1 - y0)]
        parts = [(border(box), list(fs)) for box, fs, _ in runs if box]
        print(f"final: {len(whole)} whole, {sum(len(fs) for _, fs in parts)} in part, "
              f"{sum(len(fs) for box, fs, _ in runs if not box)} with only the light moved, the work of {cost:.0f}", flush=True)
        draw = lambda runs: Round(macs, script, start, *start, runs, {}, workers, untouched=lambda: dates() == before)
        big = draw(chunk(whole, len(macs)) + sorted(parts, key=lambda r: (r[0][2] - r[0][0], r[0][3] - r[0][1], -len(r[1]))))
        boxes = {f: None for f in whole} | {f: box for box, fs, _ in runs if box for f in fs}
        check = lambda fs: odd({f: boxes[f] for f in fs}, now, raw, {f: (out, then[f]) for f in then})
        bad = None
        try:
            big.go()
            bad = check(boxes)
            if bad:
                print(f"{len(bad)} came out unlike their draft, drawing them again: {bad}", flush=True)
                close_pool(workers)  # A Blender that has read the scene anew, not the one that got it wrong.
                more = draw([(boxes[f] and border(boxes[f]), [f]) for f in bad])
                try:
                    more.go()
                finally:
                    big.drawn |= more.drawn
                    bad = [f for f in bad if f not in more.drawn]
        finally:
            close_pool(workers)
            done = {f for f in big.drawn if (raw / f"{f:04d}.png").exists()}
            if bad is None:  # Stopped before anyone looked at them, and one alone has nothing to be compared with.
                bad = check(done) if len(done) > 1 else done
            done -= set(bad)
            made = finish(out, seen, raw, drafts, whole, runs, done)
            after = dates()
            late = {f for f, (m, _) in big.drawn.items() if after != before and m not in (".", known["draft"][str(f)])}  # Not the scene of their draft.
            late |= {f for _, fs, _ in runs for f, base in fs.items() if base in late}
            known["final"].update({str(f): "" if f in late else want[f] + JOINED * (f not in whole) for f in made})
            save()
    finally:
        close_pool(workers)
    (out / "changed.txt").write_text(",".join(map(str, dirty)))
    print(f"{out} in {time.time() - began:.0f} s")
    again(before, after)


def edited(before, after):
    return {p for p in before.keys() | after.keys() if before.get(p) != after.get(p)}


def again(before, after):
    if new := sorted({p.name for p in edited(before, after)}):
        print(f"edited while this ran, so some frames may show the old scene: {', '.join(new[:5])}{' and more' * (len(new) > 5)}. Run this again")


def odd(boxes, now, raw, finished):
    """Frames Blender got wrong. Short of memory, it can leave out half a shelf and say nothing.

    A final is never quite its draft, but the frames around it differ from theirs in the same places."""
    def gap(f, folder, small, box):
        im = Image.open(folder / f"{f:04d}.png").convert("RGB")
        h, w = small.shape[:2]
        im = im.resize((w * 6, round(im.height * w * 6 / im.width)), Image.BOX)
        out = tiled(np.asarray(im, np.float32)) - small
        if box:  # A tile in from the border, where the part was cut.
            x0, y0, x1, y1 = box
            keep = np.zeros((h, w), bool)
            keep[y0 + (y0 > 0):y1 - (y1 < h), x0 + (x0 > 0):x1 - (x1 < w)] = True
            out[~keep] = np.nan
        return out

    def alone(f):
        near = [k for k in sorted(gaps, key=lambda k: abs(k[0] - f)) if k != (f, 1)][:5]
        apart = [np.nan_to_num(np.abs(gaps[f, 1] - gaps[k]).max(-1), nan=np.inf) for k in near]
        least = np.minimum.reduce(apart) if apart else np.zeros(1)
        return least[np.isfinite(least)].max(initial=0) > 70
    with ThreadPoolExecutor() as pool:
        jobs = {(f, 1): (f, raw, now[f], box) for f, box in boxes.items()} | {(f, 0): (f, folder, small, None) for f, (folder, small) in finished.items()
                if any(abs(f - k) < 4 for k in boxes)}
        gaps = dict(zip(jobs, pool.map(lambda j: gap(*j), jobs.values())))
        return [f for f, bad in zip(boxes, pool.map(alone, boxes)) if bad]


def finish(out, seen, raw, drafts, whole, runs, done):
    """Puts the frames together. Returns the ones it could: drawn, and with what they lie on there too."""
    def one(job):
        f, base, box, new = job
        name = f"{f:04d}.png"
        if base is None:
            shutil.copy(raw / name, out / f".{name}")
            shutil.copy(drafts / name, seen / f".{name}")
            return
        now, then = load(drafts / name), load((drafts if new else seen) / f"{base:04d}.png")
        if not box and base == f and abs(gentle(tiled(now), tiled(then), np.zeros((now.shape[0] // 6, now.shape[1] // 6), bool)) - 1).max() < 0.02:
            return  # The scene changed somewhere this frame doesn't show, so the finished one stays.
        under = load((raw if new else out) / f"{base:04d}.png")
        for top, below, folder in ((load(raw / name) if box else None, under, out), (now, then, seen)):
            Image.fromarray(lay(top, below, box, now, then).astype("u1")).save(folder / f".{name}", compress_level=1)

    fresh = {f for f in whole if f in done}
    jobs = [(f, None, None, True) for f in fresh] + [
        (f, base, box, new) for box, fs, new in runs for f, base in fs.items() if (f in done or not box) and (not new or base in fresh)]
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(one, jobs))
    # A frame can be what others lie on and be replaced in the same go, so nothing moves until all are made.
    for f, *_ in jobs:
        for d in (out, seen):
            if (d / f".{f:04d}.png").exists():
                os.replace(d / f".{f:04d}.png", d / f"{f:04d}.png")
    return [f for f, *_ in jobs]


def span(part):
    part, _, step = part.partition("/")
    a, _, b = part.partition("-")
    return range(int(a), int(b or a) + 1, int(step or 1))


main()
