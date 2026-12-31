"""Puts a movement made on the standard skeleton on another character, of any size and with any bone names.

    python transfer.py --project FOLDER --movement run --version v001 --character hero

Each bone turns as much as the original turned; the path grows or shrinks with the leg; feet always, and hands only near the floor,
go to the exact point. Writes characters/hero/moves/run-v001.glb, with skeleton and animation only. The model is only read."""
import argparse
import sys
from pathlib import Path

import numpy as np

import glb
import project as projects
from skeleton import ARM, FINGERS, LEG, NEEDED, RATE, SEGMENTS, SIDES, Skeleton, between, matrix, quaternion, skinned, smooth, steady, turn, two_bones, unit

# The bone each one points at. Its resting direction is corrected, because every character rests with the arm at its own angle
POINTS = {**{s + a: s + b for s in SIDES for a, b in (*zip(LEG, LEG[1:]), *zip(ARM, ARM[1:]), ("Hand", "MiddleProximal"))},
          **{s + f + a: s + f + b for s in SIDES for f in FINGERS for a, b in zip(SEGMENTS, SEGMENTS[1:])}}
FOLLOWS = {**{s + "Hand": s + "LowerArm" for s in SIDES}, **{s + f + "Distal": s + f + "Intermediate" for s in SIDES for f in FINGERS}}


def _around(x, n, choose):
    """The largest or smallest value of each frame and its n neighbours."""
    return choose(np.lib.stride_tricks.sliding_window_view(np.pad(x, ((n, n), (0, 0)), "edge"), 2 * n + 1, axis=0), axis=-1)


def _soften(x, n):
    bell = np.hanning(2 * n + 3)[1:-1]
    return np.lib.stride_tricks.sliding_window_view(np.pad(x, ((n, n), (0, 0)), "edge"), 2 * n + 1, axis=0) @ (bell / bell.sum())


def _frame(along, across):
    u = unit(along)
    v = unit(across - (across @ u) * u)
    return np.stack([u, v, np.cross(u, v)], 1)


def _twist(m, axis):
    """Degrees that a turn has around an axis."""
    q = quaternion(m)
    return (2 * np.degrees(np.arctan2(q[:3] @ axis, q[3])) + 180) % 360 - 180


def _length(p, side, bones):
    return sum(np.linalg.norm(p(side + a) - p(side + b)) for a, b in zip(bones, bones[1:]))


def _thin(T, Z, hand, along):
    """Direction across which the skin of a hand is clearly thinner; None when it is round or has no skin."""
    p = np.concatenate([np.zeros((0, 3))] + [x[0] for x in skinned(T.g, T.data, Z, [hand])])
    if len(p) < 8:
        return None
    u = unit(along)
    p = np.unique(p.round(6), axis=0)
    p = p - p.mean(0)
    size, ways = np.linalg.eigh((p - (p @ u)[:, None] * u).T @ (p - (p @ u)[:, None] * u))
    return ways[:, 1] if size[1] < .6 * size[2] else None          # the first one is the length of the hand, taken away above


def _sole(T, Z, who, s):
    """The outermost points of the skin of a foot, each one fixed to its bone: enough to know where the shoe touches."""
    bones = [who[s + b] for b in ("Foot", "Toes") if s + b in who]
    pieces = [x for x in skinned(T.g, T.data, Z, bones) if len(x[0])]
    if not pieces:
        return []
    p, main = (np.concatenate(x) for x in zip(*pieces))
    out = []
    for b in bones:
        q = p[main == b]
        if len(q):
            ways = unit(np.random.default_rng(0).normal(size=(200, 3)))
            q = q[np.unique((q @ ways.T).argmax(0))]
            out.append((b, (np.c_[q, np.ones(len(q))] @ np.linalg.inv(Z[b]).T)[:, :3]))
    return out


def transfer(source, target, names):
    """source, target: (JSON, binary part). names: {standard bone: bone of the target}. -> ({(node, path): values}, scale)"""
    S, T = Skeleton(*source), Skeleton(*target)
    tracks = S.tracks(S.g["animations"][0])
    where = {n: i for i, n in enumerate(T.names)}
    who = {o: where[n] for o, n in names.items() if n in where and o in S.names}
    if missing := [o for o in NEEDED if o not in who]:
        raise ValueError(f"These bones were not found in the character: {', '.join(missing)}.")
    W0 = {S.names[i]: m[0] for i, m in S.world().items()}
    W = {S.names[i]: m for i, m in S.world(tracks).items()}
    Z = {i: m[0] for i, m in T.world().items()}
    R0 = {i: m[:3, :3] / np.linalg.norm(m[:3, :3], axis=0) for i, m in Z.items()}
    s0, t0 = (lambda o: W0[o][:3, 3]), (lambda o: Z[who[o]][:3, 3])
    leg = lambda p: np.mean([_length(p, s, LEG) for s in SIDES])
    k, F = leg(t0) / leg(s0), len(W["Hips"])
    fix = {}
    for o in S.names:                                    # parents come first
        if o in who:
            p = POINTS.get(o)
            fix[o] = between(t0(p) - t0(o), s0(p) - s0(o)) if p in who else fix.get(FOLLOWS.get(o), np.eye(3))
    # Where the palm looks also differs between resting poses: down in one, to the body in another
    for s in SIDES:
        hand, fore, ends = s + "Hand", s + "LowerArm", [s + f + "Proximal" for f in ("Middle", "Index", "Little")]
        frame = lambda p: _frame(p(ends[0]) - p(hand), p(ends[1]) - p(ends[2]))
        if all(o in who for o in ends):
            fix[hand] = frame(s0) @ frame(t0).T
        else:                                            # no fingers: a hand is thinner from the back to the palm
            thin = _thin(T, Z, who[hand], t0(hand) - t0(fore))
            if thin is None:
                continue
            axis, palm, thin = unit(s0(hand) - s0(fore)), frame(s0)[:, 2], fix[fore] @ thin
            palm, thin = (unit(v - (v @ axis) * axis) for v in (palm, thin))
            thin = thin * (np.sign(thin @ palm) or 1)
            fix[hand] = between(thin, palm) @ fix[fore]
        for f in FINGERS:
            for a, b in zip(SEGMENTS, (*SEGMENTS[1:], None)):
                a, b = s + f + a, s + f + b if b else None
                if b in who and a in who:
                    last = between(fix[hand] @ (t0(b) - t0(a)), s0(b) - s0(a)) @ fix[hand]
                fix[a] = last if a in who else None
        # Most of that turn happens along the forearm: a wrist alone would twist like cloth
        axis = unit(s0(hand) - s0(fore))
        fix[fore] = turn(axis, .65 * _twist(fix[hand] @ fix[fore].T, axis)) @ fix[fore]
    top = "UpperChest" if "UpperChest" in W and "UpperChest" not in who else "Chest"          # a single chest bone takes the turn of the whole chest
    turned = {o: W[f][:, :3, :3] @ W0[f][:3, :3].T for o in who for f in [top if o == "Chest" else o]}
    R = {o: turned[o] @ fix[o] @ R0[who[o]] for o in who}
    path = lambda o: t0(o) + k * (W[o][:, :3, 3] - s0(o))        # where the point should be, in the size of the character

    # A bone that slides a little in the original slides the same, in the size of the character
    slides = {}
    for (i, c), v in tracks.items():
        o, p = S.names[i], S.names[S.parent[i]] if i in S.parent else None
        if c == "translation" and o in who and p in who and o not in ("Root", "Hips") and T.parent.get(who[o]) == who[p] and np.abs(v - S.place[i]).max() > 1e-5:
            slides[who[o]] = k * (v - S.place[i]) @ W0[p][:3, :3].T @ fix[p] @ R0[who[p]] / np.linalg.norm(Z[who[p]][:3, 0])

    owner, out, M, G = {i: o for o, i in who.items()}, {}, {}, {}

    def put(i, turn_=None, place=None):
        """Place and turn of a bone in the world -> its own, relative to the parent."""
        p = T.parent.get(i)
        PM, PR = (M[p], G[p]) if p is not None else (np.broadcast_to(np.eye(4), (F, 4, 4)), np.broadcast_to(np.eye(3), (F, 3, 3)))
        l = np.broadcast_to(T.place[i] + slides.get(i, 0), (F, 3)) if place is None else np.einsum("fij,fj->fi", np.linalg.inv(PM), np.c_[place, np.ones(F)])[:, :3]
        r = np.broadcast_to(matrix(T.quat[i]), (F, 3, 3)) if turn_ is None else np.swapaxes(PR, 1, 2) @ turn_
        m = np.zeros((F, 4, 4))
        m[:, :3, :3], m[:, :3, 3], m[:, 3, 3] = r * T.size[i], l, 1
        M[i], G[i] = PM @ m, PR @ r
        if turn_ is not None:
            out[i, "rotation"] = r
        if place is not None or i in slides:
            out[i, "translation"] = l

    lift = np.zeros((F, 3))

    def build():
        for i in T.order:
            o = owner.get(i)
            put(i, R.get(o), path(o) if o == "Root" else path(o) + lift if o == "Hips" else None)

    build()
    support = {s: smooth((.30 - W[s + "Hand"][:, 1, 3]) / .18)[:, None] for s in SIDES}                      # hand near the floor
    floor = {s: smooth((.16 - W[s + ("Toes" if s + "Toes" in who else "Foot")][:, 1, 3]) / .10)[:, None] for s in SIDES}
    wide = {s: _around(support[s], 8, np.max) for s in SIDES}        # starts before the hand arrives, or the body would jerk
    hands, floor = ({s: _soften(_around(x[s], 5, np.max), 5) for s in x} for x in (support, floor))

    def foot(s):
        """Where the ankle should be. What stays firm is the ball of the foot; a foot in the air goes with the body."""
        z, t = s + "Foot", s + "Toes"
        x = path(t) - np.einsum("fij,j->fi", turned[z], t0(t) - t0(z)) if t in who else path(z)
        return x + lift * (1 - floor[s])

    def hand(s):
        x = path(s + "Hand")
        x[:, 1] = k * W[s + "Hand"][:, 1, 3]
        return x

    # A hand on the floor carries the body: an arm longer or shorter than the original raises or lowers the hips, as far as the standing leg allows
    for s in SIDES:
        if support[s].max() > .5:
            v = W[s + "UpperArm"][:, :3, 3] - W[s + "Hand"][:, :3, 3]
            v = _soften(v * (support[s] + 1e-6), 24) / _soften(support[s] + 1e-6, 24)
            lift = lift + _soften(wide[s], 16) * (_length(t0, s, ARM) / _length(s0, s, ARM) - k) * v
    if np.abs(lift).max() > 1e-5:
        whole, fits = lift, np.zeros(F)

        def stretch():
            """How much each leg, and each supporting arm, would have to stretch (1 = all)."""
            at = lambda o: M[who[o]][:, :3, 3]
            return np.array([np.linalg.norm(at(s + "UpperLeg") + lift - foot(s), axis=1) / _length(t0, s, LEG) for s in SIDES]
                            + [np.where(support[s][:, 0] > .99, np.linalg.norm(at(s + "UpperArm") + lift - hand(s), axis=1) / _length(t0, s, ARM), 0) for s in SIDES])
        lift = whole * 0
        before = stretch()
        for u in np.linspace(0, 1, 41)[1:]:
            lift = whole * u
            fits = np.where((stretch() <= np.maximum(before + 1e-9, .985)).all(0), u, fits)
        lift = whole * _soften(_around(fits[:, None], 8, np.min), 8)
        build()
    def reach(limb):
        again = False
        for s in SIDES:
            x, y, z = (s + n for n in limb)
            p = {o: M[who[o]][:, :3, 3] for o in (x, y, z)}
            goal, weight = (foot(s) + rise[s] * [0, 1, 0], 1) if limb is LEG else (hand(s), hands[s])
            goal = p[z] + (goal - p[z]) * weight
            if np.abs(goal - p[z]).max() < 1e-6:
                continue
            l1, l2 = (np.linalg.norm(p[b] - p[a], axis=1, keepdims=True) for a, b in ((x, y), (y, z)))
            j, f = two_bones(p[x], p[y], goal, l1, l2, turned[x] @ np.array([0, 0, 1. if limb is LEG else -1.]))
            moved = smooth(np.linalg.norm(goal - p[z], axis=1, keepdims=True) / .002)      # what is already in place stays as it is
            j, f = p[y] + (j - p[y]) * moved, p[z] + (f - p[z]) * moved
            R[x] = between(p[y] - p[x], j - p[x]) @ R[x]
            R[y] = between(p[z] - p[y], f - j) @ R[y]
            again = True
        if again:
            build()

    # Legs and arms to the exact point: first the sums with everything in place, then the chain again.
    # The feet come twice: a shoe of another shape, or a foot without toes, would go into the floor, and rises just what is missing
    rise = {s: np.zeros((F, 1)) for s in SIDES}
    reach(LEG)
    for s in SIDES:
        low = [(np.einsum("fij,nj->fni", M[b][:, :3, :3], q) + M[b][:, None, :3, 3])[..., 1].min(1) for b, q in _sole(T, Z, who, s)]
        if low:
            rise[s] = np.maximum(-np.min(low, axis=0) - .002 * k, 0)[:, None]
    reach(LEG)
    reach(ARM)
    return {key: steady(quaternion(v)) if key[1] == "rotation" else v for key, v in out.items()}, k


def write(target, tracks, name, extras, path):
    """Skeleton and animation only; the model stays in its own file."""
    g, B = target[0], glb.Writer()
    F = len(next(iter(tracks.values())))
    times, channels, samplers = B.add((np.arange(F) / RATE).astype("<f4"), bounds=True), [], []
    for (i, c), v in tracks.items():
        samplers.append({"input": times, "output": B.add(v.astype("<f4")), "interpolation": "LINEAR"})
        channels.append({"sampler": len(samplers) - 1, "target": {"node": i, "path": c}})
    nodes = [{k: n[k] for k in ("name", "children", "translation", "rotation", "scale") if k in n} for n in g["nodes"]]
    return B.save({"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": g["scenes"][g.get("scene", 0)]["nodes"]}], "nodes": nodes,
                   "animations": [{"name": name, "channels": channels, "samplers": samplers, "extras": extras}]}, path)


def give(project, movement, version, character):
    """One version of a movement for one character. -> the file written"""
    project = Path(project)
    if not projects.ID.fullmatch(character) or not projects.ID.fullmatch(movement) or not projects.VERSION.fullmatch(version):
        raise ValueError("Bad name of character, movement or version.")
    folder = project / "characters" / character
    about = projects.character(folder)
    if about.get("standard") is True:
        raise ValueError(f"{about['name']} has the standard skeleton: it already plays every movement as it is.")
    source, target = glb.load(project / "movements" / movement / f"{version}.glb"), glb.load(folder / about["model"])
    tracks, k = transfer(source, target, about.get("bones") or {})
    a = source[0]["animations"][0]
    x = dict(a.get("extras", {}))
    # A longer leg covers more ground with the same step: with the old speed the feet would slide
    x["speed"], x["travel"] = round(x.get("speed", 0) * k, 4), [round(v * k, 4) for v in x.get("travel", [0, 0, 0])]
    return write(target, tracks, a["name"], x, folder / "moves" / f"{movement}-{version}.glb")


def newest(project, poses=False):
    """{movement: newest version}. A version with only the poses is not a movement: it counts just when asked for."""
    out = {}
    for p in sorted((Path(project) / "movements").glob("*/")):
        for f in sorted(p.glob("v[0-9][0-9][0-9].glb"), reverse=True):
            if poses or glb.read_json(f)["animations"][0].get("extras", {}).get("poses") is not True:
                out[p.name] = f.stem
                break
    return out


def main():
    p = argparse.ArgumentParser(description="Puts a movement on a character")
    p.add_argument("--project", required=True)
    p.add_argument("--movement", required=True)
    p.add_argument("--version", help="the newest when left out")
    p.add_argument("--character", required=True)
    a = p.parse_args()
    try:
        print(give(a.project, a.movement, a.version or newest(a.project, True)[a.movement], a.character))
    except KeyError:
        sys.exit(f"There is no movement {a.movement}.")
    except (OSError, ValueError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
