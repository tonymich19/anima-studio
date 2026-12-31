"""Models from other places, made from the dummy: other bone names, sizes, resting poses and axes."""
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
SKILL = Path(__file__).resolve().parents[1] / "skills" / "anima-studio"
sys.path.insert(0, str(SKILL / "scripts"))
import glb
from skeleton import SIDES, Skeleton, between, matrix, quaternion, turn

DUMMY, RUN = SKILL / "starter/dummy.glb", SKILL / "starter/run.glb"
PARTS = {"UpperLeg": "UpLeg", "LowerLeg": "Leg", "Toes": "ToeBase", "UpperArm": "Arm", "LowerArm": "ForeArm"}


def _finger(name, make):
    for f in ("Thumb", "Index", "Middle", "Ring", "Little"):
        for k, s in enumerate(("Proximal", "Intermediate", "Distal"), 1):
            if name.endswith(f + s):
                return make(name[:-len(f + s)], f, k)


def colons(n):
    side = next((s for s in SIDES if n.startswith(s)), "")
    return "rig:" + (_finger(n, lambda s, f, k: f"{s}Hand{'Pinky' if f == 'Little' else f}{k}") or {"Chest": "Spine1", "UpperChest": "Spine2"}.get(n) or side + PARTS.get(n[len(side):], n[len(side):]))


def lower(n):
    side = next((s for s in SIDES if n.startswith(s)), "")
    end = {"Left": "_l", "Right": "_r", "": ""}[side]
    names = {"Hips": "pelvis", "Spine": "spine_01", "Chest": "spine_02", "UpperChest": "spine_03", "Neck": "neck_01", "Shoulder": "clavicle", "UpperLeg": "thigh", "LowerLeg": "calf", "Toes": "ball"}
    return _finger(n, lambda s, f, k: f"{'pinky' if f == 'Little' else f.lower()}_0{k}{end}") or names.get(n[len(side):], n[len(side):].lower()) + end


def spaces(n):
    side = next((s for s in SIDES if n.startswith(s)), "")
    names = {"Hips": "Pelvis", "Chest": "Spine1", "UpperChest": "Spine2", "Shoulder": "Clavicle", "UpperLeg": "Thigh", "LowerLeg": "Calf", "Toes": "Toe0", "LowerArm": "Forearm"}
    fingers = ("Thumb", "Index", "Middle", "Ring", "Little")
    return "Bip001 " + (_finger(n, lambda s, f, k: f"{s[0]} Finger{fingers.index(f)}{'' if k == 1 else k - 1}") or (side[:1] + " " if side else "") + names.get(n[len(side):], n[len(side):]))


def make(path, rename=lambda n: n, leg=1., tpose=False, spin=False, facing=0, scale=1., posed=False, matrices=False, drop=()):
    g, data = glb.load(DUMMY)
    S = Skeleton(g, data)
    W = {i: m[0] for i, m in S.world().items()}
    at = {S.names[i]: m[:3, 3] for i, m in W.items()}
    D = {n: np.eye(4) for n in S.names}
    if tpose:
        for s, x in zip(SIDES, (1, -1)):
            o = at[s + "UpperArm"]
            R = np.eye(4)
            R[:3, :3] = between(at[s + "Hand"] - o, np.array([x, 0, 0]))
            R[:3, 3] = o - R[:3, :3] @ o
            for n in S.names:
                if n.startswith(s) and not any(k in n for k in ("Leg", "Foot", "Toes", "Shoulder")):
                    D[n] = R
    hip = at["LeftUpperLeg"][1]
    warp = lambda p: np.stack([p[..., 0], np.where(p[..., 1] < hip, p[..., 1] * leg, p[..., 1] + hip * (leg - 1)), p[..., 2]], -1)
    rng = np.random.default_rng(3)
    new = {}
    for i in S.order:
        n = S.names[i]
        new[i] = np.eye(4)
        new[i][:3, 3] = warp((D[n] @ W[i])[:3, 3])
        if spin and n in at and n not in ("Dummy", "Body"):
            new[i][:3, :3] = turn(rng.normal(size=3), rng.uniform(0, 180))
    B = glb.Writer(g, data)
    joints = g["skins"][0]["joints"]
    kept = [j for j in joints if not drop or not S.names[j].endswith(drop)]
    for m in g["meshes"]:
        a = m["primitives"][0]["attributes"]
        v, J, w = (glb.read(g, data, a[k]) for k in ("POSITION", "JOINTS_0", "WEIGHTS_0"))
        T = np.array([D[S.names[j]] for j in joints])
        v = sum(w[:, k, None] * np.einsum("nij,nj->ni", T[J[:, k]], np.c_[v, np.ones(len(v))])[:, :3] for k in range(4))
        a["POSITION"] = B.add(warp(v).astype("<f4"), bounds=True)
        if drop:                                     # the weight of a missing bone goes to its parent
            up = []
            for j in joints:
                while S.names[j].endswith(drop):
                    j = S.parent[j]
                up.append(kept.index(j))
            a["JOINTS_0"] = B.add(np.array(up)[J].astype("<u2"))
    g["skins"][0]["joints"] = joints = kept
    g["skins"][0]["inverseBindMatrices"] = B.add(np.array([np.linalg.inv(new[j]).T.reshape(-1) for j in joints]).astype("<f4"))
    if posed:
        R = Skeleton(*glb.load(RUN))
        P = {R.names[i]: m[10] for i, m in R.world(R.tracks(R.g["animations"][0])).items()}
        rest, new = new, {}
        for i in S.order:
            if i not in S.parent:
                new[i] = rest[i]
                continue
            p = S.parent[i]
            new[i] = new[p] @ np.linalg.inv(rest[p]) @ rest[i]
            if S.names[i] in P:
                new[i][:3, :3] = P[S.names[i]][:3, :3] @ rest[i][:3, :3]
    for i, n in enumerate(g["nodes"]):
        m = np.linalg.inv(new[S.parent[i]]) @ new[i] if i in S.parent else new[i]
        for k in ("translation", "rotation", "scale"):
            n.pop(k, None)
        if matrices:
            n["matrix"] = m.T.reshape(-1).tolist()
        else:
            n.update(translation=m[:3, 3].tolist(), rotation=quaternion(m[:3, :3]).tolist())
        n["name"] = rename(n["name"])
    if drop:
        gone = {i for i in range(len(S.names)) if S.names[i].endswith(drop)}
        for n in g["nodes"]:
            if "children" in n:
                n["children"] = [c for c in n["children"] if c not in gone]
                if not n["children"]:
                    del n["children"]
    if facing or scale != 1:
        g["nodes"].append({"name": "Armature", "children": g["scenes"][0]["nodes"], "rotation": quaternion(turn(np.array([0., 1, 0]), facing)).tolist(), "scale": [scale] * 3})
        g["scenes"][0]["nodes"] = [len(g["nodes"]) - 1]
    return B.save(g, path)
