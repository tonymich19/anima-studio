"""Prepares the person's model for the studio. The original is only read: everything happens in a copy.

    python character.py inspect originals/hero.glb --project FOLDER            says what it would do, and does nothing
    python character.py add originals/hero.glb --project FOLDER [--name Hero] [--bones names.json] [--scale 0.01] [--replace]

names.json says which bone is which when the names are not understood: {"Hips": "quadril", "LeftUpperLeg": "coxa.E"}
In the copy the character faces +Z, is in metres and stands on the floor. Then it receives the newest version of each movement."""
import argparse
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

import numpy as np

import bones
import glb
import project as projects
import transfer
from skeleton import LEG, SIDES, Skeleton, quaternion, skinned, unit

STANDARD = projects.SKILL / "starter" / "run.glb"


def _own_names(g):
    """Every node gets its own name: movements find the bones by name."""
    seen = set()
    for i, n in enumerate(g["nodes"]):
        name = base = n.get("name") or f"node {i}"
        k = 2
        while name in seen:
            name, k = f"{base} {k}", k + 1
        seen.add(name)
        n["name"] = name


def _bind_pose(g, data, skel):
    """A model can be saved in the middle of a pose. The skin remembers the pose where it was tied: go back to it."""
    W = {i: m[0] for i, m in skel.world().items()}
    want = {}
    for s in g["skins"]:
        if "inverseBindMatrices" not in s:
            continue
        B = np.linalg.inv(glb.read(g, data, s["inverseBindMatrices"]).reshape(-1, 4, 4).swapaxes(1, 2).astype(float))
        X = [W[j] @ np.linalg.inv(b) for j, b in zip(s["joints"], B)]
        spread = np.ptp(np.array([b[:3, 3] for b in B]), axis=0).max()
        # When every bone agrees on the same change, the model is already in that pose, perhaps moved or resized as a whole
        if max(np.abs((x @ b - X[0] @ b)[:3, 3]).max() for x, b in zip(X, B)) < .02 * spread * np.linalg.norm(X[0][:3, 0]) and \
           max(np.abs(x[:3, :3] - X[0][:3, :3]).max() for x in X) < .04 * np.linalg.norm(X[0][:3, 0]):
            continue
        size = np.median([np.linalg.norm(x[:3, 0]) for x in X])
        for j, b in zip(s["joints"], B):
            want.setdefault(j, np.diag([size, size, size, 1]) @ b)
    if not want:
        return False
    M = {}
    for i in skel.order:
        up = M[skel.parent[i]] if i in skel.parent else np.eye(4)
        M[i] = want.get(i, up @ np.linalg.inv(W[skel.parent[i]] if i in skel.parent else np.eye(4)) @ W[i])
        if i in want:
            m = np.linalg.inv(up) @ M[i]
            size = np.linalg.norm(m[:3, :3], axis=0)
            g["nodes"][i].update(translation=m[:3, 3].tolist(), rotation=quaternion(m[:3, :3] / size).tolist(), scale=size.tolist())
    return True


def _is_standard(skel):
    S = Skeleton(*glb.load(STANDARD))
    where = {n: i for i, n in enumerate(skel.names)}
    if any(n not in where for n in S.names if n != "Skeleton"):
        return False
    A, B = S.world(), skel.world()
    up = lambda s, i: s.names[s.parent[i]] if i in s.parent else None
    return all(np.abs(A[i] - B[where[n]]).max() < 5e-4 and (n == "Root" or up(S, i) == up(skel, where[n])) for i, n in enumerate(S.names) if n != "Skeleton")


def prepare(path, names=None, scale=None):
    """-> (JSON, binary part, report). The report always comes; its `missing` is empty when the model is ready."""
    path = Path(path)
    if path.suffix.lower() not in (".glb", ".vrm"):
        raise ValueError(f"{path.name}: the studio needs a GLB file. Open the model in the program where it was made, or in Blender, and export it as glTF Binary (.glb).")
    g, data = glb.load(path)
    if not g.get("skins"):
        raise ValueError(f"{path.name} has no bones, so it cannot be animated yet. The studio does not add bones: that is done before, in Blender or in an automatic rigging tool.")
    notes = []
    _own_names(g)
    skel = Skeleton(g, data)
    if (skel.size < 0).any():
        raise ValueError(f"{path.name} has mirrored bones (negative scale). Apply the scale before exporting.")
    who, doubt = bones.guess(skel)
    where = {n: i for i, n in enumerate(skel.names)}
    for bone, n in (names or {}).items():
        if n is None:
            who.pop(bone, None)
        elif n not in where:
            raise ValueError(f"The model has no bone called {n}.")
        else:
            who[bone] = where[n]
    missing = bones.check(skel, who)
    used = set(who.values())
    joints = {j for s in g["skins"] for j in s["joints"]}
    report = {"file": path.name, "bones": {b: skel.names[i] for b, i in who.items()}, "missing": missing, "more_than_one": [b for b in doubt if b not in (names or {})],
              "not_used": [skel.names[i] for i in skel.order if i in joints and i not in used], "own_animations": [a.get("name", "") for a in g.get("animations", [])], "notes": notes}
    if missing:
        return g, data, report
    if _bind_pose(g, data, skel):
        notes.append("The file was saved in the middle of a pose; the copy went back to the pose where the skin was tied.")
        skel = Skeleton(g, data)
    W = {i: m[0] for i, m in skel.world().items()}
    at = lambda b: W[who[b]][:3, 3]
    # Which way it faces comes from the body, not from the file
    middle = lambda b: (at("Left" + b) + at("Right" + b)) / 2
    up = unit(middle("UpperArm") - at("Hips"))
    left = sum(unit(at("Left" + b) - at("Right" + b)) for b in ("UpperLeg", "UpperArm"))
    axis = lambda v: np.eye(3)[np.abs(v).argmax()] * np.sign(v[np.abs(v).argmax()])
    if up @ axis(up) > .9:
        up = axis(up)
    left = unit(left - (left @ up) * up)
    if left @ axis(left) > .96:
        left = axis(left)
    turn = np.stack([left, up, np.cross(left, up)])
    if all(s + "Toes" in who for s in SIDES) and (turn @ (middle("Toes") - middle("Foot")))[2] < 0:
        notes.append("The toes point backwards: left and right may be swapped in the bone names. Look at it on the screen before going on.")
    if np.abs(turn - np.eye(3)).max() > .01:
        notes.append("Turned to face the front.")
    leg = np.mean([sum(np.linalg.norm(at(s + a) - at(s + b)) for a, b in zip(LEG, LEG[1:])) for s in SIDES])
    if scale is None:
        scale = next((f for f in (1, .01, .001, 100) if .15 <= leg * f <= 3), 1)
        if not .15 <= leg * scale <= 3:
            notes.append(f"The legs are {leg:.3g} m long. If that is not on purpose, say the right size with --scale.")
    if scale != 1:
        notes.append(f"Brought to metres (scale {scale:g}).")
    M = np.eye(4)
    M[:3, :3] = turn * scale
    points = [p for p, _ in skinned(g, data, W)]
    low = min((p @ M[:3, :3].T)[:, 1].min() for p in points)
    high = max((p @ M[:3, :3].T)[:, 1].max() for p in points)
    feet = M[:3, :3] @ middle("Foot")
    move = np.array([-feet[0] if abs(feet[0]) > .05 else 0, -low if abs(low) > .005 else 0, -feet[2] if abs(feet[2]) > .15 else 0])
    if np.abs(move).max() > 0:
        notes.append("Placed on the floor, in the centre.")
    M[:3, 3] = move
    scene = g.setdefault("scenes", [{"nodes": [i for i in range(len(g["nodes"])) if i not in skel.parent]}])[g.get("scene", 0)]
    if np.abs(M - np.eye(4)).max() > 1e-6:              # one node above everything; nothing inside the model changes
        name = "Placed"
        while name in where:
            name += "_"
        g["nodes"].append({"name": name, "children": scene["nodes"], "translation": move.tolist(), "rotation": quaternion(turn).tolist(), "scale": [scale] * 3})
        scene["nodes"] = [len(g["nodes"]) - 1]
    report.update(height=round(float(high - low), 3), standard=_is_standard(Skeleton(g, data)))
    return g, data, report


def slug(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:60] or "character"


def add(project, original, name=None, names=None, scale=None, replace=False):
    project, original = Path(project), Path(original)
    name = name or original.stem
    folder = project / "characters" / slug(name)
    if (folder / "character.json").exists() and not replace:
        raise ValueError(f"There is already a character called {name}. Use another --name, or --replace to prepare this one again.")
    g, data, report = prepare(original, names, scale)
    if report["missing"]:
        return report
    root = (project / "originals").resolve()
    folder.mkdir(parents=True, exist_ok=True)
    glb.Writer(g, data).save(g, folder / "model.glb")
    about = {"name": name, "model": "model.glb", "standard": report["standard"], "bones": report["bones"], "notes": report["notes"]}
    if root in original.resolve().parents:
        about["original"] = original.resolve().relative_to(root).as_posix()
    part = folder / "character.json.part"
    part.write_text(json.dumps(about, ensure_ascii=False, indent=1) + "\n", "utf-8")
    os.replace(part, folder / "character.json")
    report["character"] = folder.name
    report["movements"] = [] if about["standard"] else [transfer.give(project, m, v, folder.name).name for m, v in transfer.newest(project).items()]
    return report


def main():
    p = argparse.ArgumentParser(description="Prepares a model for the studio")
    sub = p.add_subparsers(dest="do", required=True)
    for n in ("inspect", "add"):
        s = sub.add_parser(n)
        s.add_argument("original")
        s.add_argument("--project", required=True)
        s.add_argument("--bones", help="JSON file with the names that were not understood")
        s.add_argument("--scale", type=float)
        if n == "add":
            s.add_argument("--name")
            s.add_argument("--replace", action="store_true")
    a = p.parse_args()
    file = Path(a.original)
    if not file.exists():
        file = Path(a.project) / a.original
    try:
        names = json.loads(Path(a.bones).read_text("utf-8")) if a.bones else None
        report = prepare(file, names, a.scale)[2] if a.do == "inspect" else add(a.project, file, a.name, names, a.scale, a.replace)
    except (OSError, ValueError) as e:
        sys.exit(str(e))
    print(json.dumps(report, ensure_ascii=True, indent=1))
    if report["missing"]:
        sys.exit("Not ready: say which bones these are with --bones.")


if __name__ == "__main__":
    main()
