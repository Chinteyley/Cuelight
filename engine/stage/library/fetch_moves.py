"""uv run --no-project --with scipy python -I library/fetch_moves.py

Bake just the world-space joints at 30 Hz. Films need neither an importer nor SciPy.
"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess

import numpy as np
from scipy.spatial.transform import Rotation

FILES = Path(__file__).parent / "files/moves"
UAL = ("https://raw.githubusercontent.com/DivXPro/dreamhorse-stage-assets/"
       "1db406766e0aaa603ef7b319d14d6c7d5b18349e/sources/cc0-animation-library/"
       "quaternius-universal-animation-library")
CMU = ("https://raw.githubusercontent.com/una-dinosauria/cmu-mocap/"
       "09a07f54f3bbb58797325f009282d0b2048a2871/data/013/13_17.bvh")
# Stage is Z-up, looking down -Y. Both source formats look down +Z.
BASIS = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]])
JOINTS = {"pelvis": "Hips", "spine_03": "Spine1", "Head": "Head"}
for side, prefix in (("l", "Left"), ("r", "Right")):
    for bone, name in (("upperarm", "Arm"), ("hand", "Hand"), ("thigh", "UpLeg"), ("foot", "Foot")):
        JOINTS[f"{bone}_{side}"] = prefix + name


def fetch(file, url, checksum):
    path = FILES / file
    data = path.read_bytes() if path.exists() else subprocess.check_output(["curl", "-fsSL", "--retry", "2", url])
    if sha256(data).hexdigest() != checksum:
        raise ValueError(f"Unexpected data in {file}")
    path.write_bytes(data)
    return data


def save(name, world, names, start=1):
    tracks = {}
    for joint, source in names.items():
        xyz, rot = world[source]
        tracks[joint] = xyz @ BASIS.T
        if joint in ("pelvis", "spine_03", "Head"):
            tracks[joint + "_rot"] = BASIS @ rot @ rot[0].T @ BASIS.T
    np.savez(FILES / (name + ".npz"), **{k: v[start:].astype("f") for k, v in tracks.items()})
    print(name, len(xyz[start:]))


def glb(data):
    length = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20:20 + length])

    def read(index):
        a = doc["accessors"][index]
        width = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[a["type"]]
        if "bufferView" not in a:
            return np.zeros((a["count"], width))
        view = doc["bufferViews"][a["bufferView"]]
        offset = 28 + length + view.get("byteOffset", 0) + a.get("byteOffset", 0)
        return np.frombuffer(data, "<f", a["count"] * width, offset).reshape(-1, width)

    nodes = doc["nodes"]
    parents = {child: i for i, node in enumerate(nodes) for child in node.get("children", [])}
    for clip in doc["animations"]:
        if clip["name"] == "A_TPose":
            continue
        channels = {(c["target"]["node"], c["target"]["path"]): clip["samplers"][c["sampler"]]
                    for c in clip["channels"]}
        end = max(read(s["input"])[-1, 0] for s in clip["samplers"])
        times = np.arange(round(end * 30) + 1) / 30

        def track(index, prop, default):
            rest = nodes[index].get(prop, default)
            if (index, prop) not in channels:
                return np.tile(rest, (len(times) + 1, 1))
            s = channels[index, prop]
            t, values = read(s["input"]).ravel(), read(s["output"])
            if prop == "rotation":
                # Adjacent keys must occupy the same quaternion hemisphere.
                signs = np.sign((values[1:] * values[:-1]).sum(axis=1))
                values = values * np.r_[1, np.cumprod(np.where(signs < 0, -1, 1))][:, None]
            return np.vstack([rest, np.stack([np.interp(times, t, v) for v in values.T], axis=1)])

        world = {}

        def resolve(i):
            key = nodes[i]["name"]
            if key not in world:
                xyz = track(i, "translation", [0, 0, 0])
                rot = Rotation.from_quat(track(i, "rotation", [0, 0, 0, 1])).as_matrix()
                if i in parents:
                    pos, basis = resolve(parents[i])
                    xyz, rot = pos + (basis @ xyz[..., None])[..., 0], basis @ rot
                world[key] = xyz, rot
            return world[key]

        for i, node in enumerate(nodes):
            if node["name"] in JOINTS:
                resolve(i)
        save(clip["name"], world, {k: k for k in JOINTS})


def boxing(data):
    # Hahne's conversion includes a calibration pose before the 120 Hz capture.
    hierarchy, frames = data.decode().split("MOTION")
    rows = np.loadtxt(frames.strip().splitlines()[2:])
    rows = np.vstack([rows[0], rows[1::4]])
    stack, world = [], {}
    channel = 3
    for line in hierarchy.splitlines():
        parts = line.split()
        if not parts:
            continue
        match parts[0]:
            case "ROOT" | "JOINT" | "End":
                stack.append(parts[1])
            case "OFFSET":
                offset = np.array(parts[1:], dtype=float)
            case "CHANNELS":
                rot = Rotation.from_euler("ZYX", rows[:, channel:channel+3], degrees=True).as_matrix()
                channel += 3
                xyz = rows[:, :3]
                if len(stack) > 1:
                    pos, basis = world[stack[-2]]
                    xyz, rot = pos + basis @ offset, basis @ rot
                world[stack[-1]] = xyz, rot
            case "}":
                stack.pop()
    save("CMU_13_17", world, JOINTS)


if __name__ == "__main__":
    FILES.mkdir(parents=True, exist_ok=True)
    glb(fetch("ual1.glb", UAL + ".glb", "4c748767741a3e495d89667b9a218b690ba9810b9517a12e960780e3ca72c4e9"))
    glb(fetch("ual2.glb", UAL + "-2-standard.glb", "8cee20ab1bc55130092447e810e26df22dd2803eccc54f52137a7d54d7ab88a8"))
    boxing(fetch("13_17.bvh", CMU, "5eba9811c5031d661f013e7269233c21878a9b70be0a1a4bed49baaec0161634"))
