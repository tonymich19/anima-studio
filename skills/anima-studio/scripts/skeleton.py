"""Bones of a GLB: resting pose, places and turns. World axes: Y up, front +Z, the character's left +X."""
import numpy as np

import glb

SIDES = ("Left", "Right")
FINGERS = ("Thumb", "Index", "Middle", "Ring", "Little")
SEGMENTS = ("Proximal", "Intermediate", "Distal")
ARM, LEG = ("UpperArm", "LowerArm", "Hand"), ("UpperLeg", "LowerLeg", "Foot")
NEEDED = ("Hips", *(s + n for s in SIDES for n in (*LEG, *ARM)))
RATE = 60


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def matrix(q):
    """Quaternions x, y, z, w -> 3x3."""
    x, y, z, w = np.moveaxis(unit(np.asarray(q, float)), -1, 0)
    return np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), 2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
                     2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1).reshape(*x.shape, 3, 3)


def quaternion(m):
    """3x3 -> x, y, z, w, always by the steadiest of the four ways."""
    m = np.asarray(m, float)
    d = np.stack([m[..., 0, 0], m[..., 1, 1], m[..., 2, 2]], -1)
    q, t = np.empty((*m.shape[:-2], 4, 4)), d.sum(-1)
    for i in range(3):
        j, k = (i + 1) % 3, (i + 2) % 3
        q[..., i, i] = 1 + 2 * d[..., i] - t
        q[..., i, j] = m[..., i, j] + m[..., j, i]
        q[..., i, k] = m[..., i, k] + m[..., k, i]
        q[..., i, 3] = q[..., 3, i] = m[..., k, j] - m[..., j, k]
    q[..., 3, 3] = 1 + t
    best = np.concatenate([d, t[..., None]], -1).argmax(-1)
    return unit(np.take_along_axis(q, best[..., None, None], -2)[..., 0, :])


def steady(q):
    """Same turns, without the change of sign that would make the player go the long way round."""
    return q * np.cumprod(np.r_[1, np.where((q[1:] * q[:-1]).sum(1) < 0, -1, 1)])[:, None]


def turn(axis, degrees):
    x, y, z = np.moveaxis(unit(np.asarray(axis, float)), -1, 0)
    o, a = np.zeros_like(x), np.radians(np.asarray(degrees, float))[..., None, None]
    k = np.stack([o, -z, y, z, o, -x, -y, x, o], -1).reshape(*x.shape, 3, 3)
    return np.eye(3) + np.sin(a) * k + (1 - np.cos(a)) * k @ k


def between(a, b):
    """Smallest turn that takes the directions a to b."""
    a, b = np.broadcast_arrays(unit(np.asarray(a, float)), unit(np.asarray(b, float)))
    v, c = np.cross(a, b), (a * b).sum(-1)
    k = np.zeros((*c.shape, 3, 3))
    k[..., 0, 1], k[..., 0, 2], k[..., 1, 2] = -v[..., 2], v[..., 1], -v[..., 0]
    k = k - np.swapaxes(k, -1, -2)
    return np.eye(3) + k + k @ k / np.maximum(1 + c, 1e-6)[..., None, None]


def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def two_bones(a, middle, target, l1, l2, front):
    """Two bones from a to the target, bending to the side where the middle already is -> (middle, end).
    A straight limb does not say where to bend: then it is front that counts, or the knee would jump sideways."""
    d = target - a
    n = np.linalg.norm(d, axis=1, keepdims=True)
    c = np.clip(n, abs(l1 - l2) + 1e-5, (l1 + l2) * .9995)
    u = d / np.maximum(n, 1e-9)
    side = middle - a
    side, front = (v - (v * u).sum(1, keepdims=True) * u for v in (side, front))
    side = unit(side + unit(front) * (l1 + l2) * .12 * smooth(1 - np.linalg.norm(side, axis=1, keepdims=True) / (l1 + l2) / .15))
    x = (l1 * l1 - l2 * l2 + c * c) / (2 * c)
    return a + u * x + side * np.sqrt(np.maximum(l1 * l1 - x * x, 0)), a + u * c


def split_matrices(g):
    """Nodes saved with a ready matrix get place, turn and size, which is what can be animated."""
    for n in g["nodes"]:
        if "matrix" in n:
            m = np.array(n.pop("matrix"), float).reshape(4, 4).T
            size = np.linalg.norm(m[:3, :3], axis=0)
            if np.linalg.det(m[:3, :3]) < 0:
                size[0] *= -1
            n.update(translation=m[:3, 3].tolist(), rotation=quaternion(m[:3, :3] / size).tolist(), scale=size.tolist())


class Skeleton:
    def __init__(self, g, data):
        split_matrices(g)
        self.g, self.data, nodes = g, data, g["nodes"]
        self.names = [n.get("name", str(i)) for i, n in enumerate(nodes)]
        self.parent = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
        self.place, self.quat, self.size = (np.array([n.get(k, d) for n in nodes], float).reshape(-1, len(d))
                                            for k, d in (("translation", [0, 0, 0]), ("rotation", [0, 0, 0, 1]), ("scale", [1, 1, 1])))
        self.order, line = [], [i for i in range(len(nodes)) if i not in self.parent]
        while line:                                      # parents first
            i = line.pop()
            self.order.append(i)
            line += nodes[i].get("children", [])

    def tracks(self, animation):
        """An animation at 60 per second -> {(node, path): values}"""
        times = [glb.read(self.g, self.data, s["input"])[:, 0] for s in animation["samplers"]]
        t = np.arange(round(max(float(x[-1]) for x in times) * RATE) + 1) / RATE
        out = {}
        for c in animation["channels"]:
            s, x = animation["samplers"][c["sampler"]], times[c["sampler"]]
            v = np.asarray(glb.read(self.g, self.data, s["output"]), float)
            if len(x) > 1:
                v = np.stack([np.interp(t, x, k) for k in v.T], -1)
            out[c["target"]["node"], c["target"]["path"]] = np.broadcast_to(v, (len(t), v.shape[1]))
        return out

    def world(self, tracks=()):
        """{node: (frames, 4, 4)}; without tracks, the resting pose."""
        t, out = dict(tracks), {}
        frames = len(next(iter(t.values()))) if t else 1
        for i in self.order:
            m = np.zeros((frames, 4, 4))
            m[:, :3, :3] = matrix(t.get((i, "rotation"), self.quat[i])) * np.asarray(t.get((i, "scale"), self.size[i][None]))[:, None]
            m[:, :3, 3], m[:, 3, 3] = t.get((i, "translation"), self.place[i]), 1
            out[i] = out[self.parent[i]] @ m if i in self.parent else m
        return out

    def above(self, i):
        """The parents of a node, nearest first."""
        while i in self.parent:
            i = self.parent[i]
            yield i


def skinned(g, data, W, only=None):
    """[(points in the world (n, 3), node that moves each one the most)] for each piece with skin."""
    out = []
    for n in g["nodes"]:
        if "mesh" not in n or "skin" not in n:
            continue
        s = g["skins"][n["skin"]]
        joints = np.array(s["joints"])
        inverse = glb.read(g, data, s["inverseBindMatrices"]).reshape(-1, 4, 4).swapaxes(1, 2) if "inverseBindMatrices" in s else np.tile(np.eye(4), (len(joints), 1, 1))
        D = np.array([W[j] for j in joints]) @ inverse
        for p in g["meshes"][n["mesh"]]["primitives"]:
            a = p["attributes"]
            if "JOINTS_0" not in a:
                continue
            v, J, w = (np.asarray(glb.read(g, data, a[k]), float if k != "JOINTS_0" else int) for k in ("POSITION", "JOINTS_0", "WEIGHTS_0"))
            main = joints[J[np.arange(len(J)), w.argmax(1)]]
            if only is not None:
                keep = np.isin(main, list(only))
                v, J, w, main = v[keep], J[keep], w[keep], main[keep]
            w = w / np.maximum(w.sum(1, keepdims=True), 1e-9)
            h = np.c_[v, np.ones(len(v))]
            out.append((sum(w[:, k, None] * np.einsum("nij,nj->ni", D[J[:, k]], h)[:, :3] for k in range(4)), main))
    return out
