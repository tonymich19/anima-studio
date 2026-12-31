"""Makes a movement from a recipe: a JSON file that says where the body is at some instants. The tool does everything in between.

    python move.py RECIPE.json --project FOLDER [--id jump] [--poses]

Writes movements/jump/vNNN.glb (always a new version) with the recipe beside it, and puts it on every character of the project.
--poses: only the poses of the recipe, one second each, to be looked at before the movement.

    {"name": "Jump", "duration": 1.6, "loop": false, "speed": 0, "mirror": false, "breath": 1,
     "air": [[0.5, 0.9]], "events": [{"name": "land", "time": 0.9}],
     "keys": [{"t": 0, "hips": {"move": [0, 0, 0]}, "arms": {"upper": [0.2, -1, 0]}}, {"t": 0.3, "hips": {"move": [0, -0.25, 0]}}]}

Each field has a life of its own: it goes from one key that mentions it to the next one that does, and before the first and after the
last it holds. What no key mentions stays as in a person standing. Metres, degrees, seconds.

    root   move [left, up, forward], turn         the whole character travels (a game reads it as travel)
    hips   move [left, up, forward], bend, lean, turn      bend: forward; lean, turn: to the character's left
    chest  bend, lean, turn                       on top of the hips
    head   bend, lean, turn, free                 0 looks ahead whatever the body does; free 1: goes with the chest
    arms   upper, fore, palm                      directions [out, up, forward] seen from the chest; palm: where it faces
    wrists bend, side                             to the palm; to the thumb
    fingers curl                                  0 open, 1 fist; one number, or [thumb, index, middle, ring, little]
    feet   at [out, forward], up, heel, turn, knee    on the floor: standing is [0.12, 0]. The same "at" in two keys, with up 0, is a planted
                                                  foot: it does not move at all. heel: raised, or toes raised when negative; turn, knee: out

arms, wrists, fingers and feet mean both sides; left_arm, right_foot and so on, one of them, and win over both.
loop: the end meets the beginning by itself; do not repeat the first key. speed: metres per second the body advances in a loop, with the feet
still in floor places. mirror: give the first half only; the second is the same with the sides changed. air: from and to, nothing touches the
floor: gravity makes the height of the hips, and up counts from the body that rises."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

import glb
import project as projects
from character import slug
from skeleton import FINGERS, RATE, SEGMENTS, SIDES, Skeleton, between, quaternion, steady, turn, two_bones, unit
from transfer import give, write

G = 9.81
STAND = {"root": {"move": [0, 0, 0], "turn": 0}, "hips": {"move": [0, -.012, 0], "bend": 0, "lean": 0, "turn": 0}, "chest": {"bend": 0, "lean": 0, "turn": 0},
         "head": {"bend": 0, "lean": 0, "turn": 0, "free": 0}, "arm": {"upper": [.2, -1, -.05], "fore": [.13, -1, .28], "palm": None}, "wrist": {"bend": 6, "side": 0},
         "fingers": {"curl": [.3, .22, .28, .34, .4]}, "foot": {"at": [.12, 0], "up": 0, "heel": 0, "turn": 6, "knee": 4}}
SIDED = {"arm": "arms", "wrist": "wrists", "fingers": "fingers", "foot": "feet"}
TOP = ("name", "duration", "loop", "speed", "mirror", "breath", "air", "events", "keys", "note")
FLIP = {("move", 0), ("lean", None), ("turn", None)}             # what changes sign with the sides, in the middle of the body


# ---------- reading ----------
def _number(v, where, low=-1e3, high=1e3):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not low <= v <= high:
        raise ValueError(f"{where}: a number from {low:g} to {high:g} was expected.")
    return float(v)


def _value(field, v, where):
    if field == "curl":
        if not isinstance(v, list):
            c = _number(v, where, 0, 1)
            return [min(c + x * (1 - c), 1) for x in (.06, 0, .05, .1, .15)]
        if len(v) != 5:
            raise ValueError(f"{where}: five numbers were expected.")
        return [_number(x, where, 0, 1) for x in v]
    n = {"move": 3, "upper": 3, "fore": 3, "palm": 3, "at": 2}.get(field)
    if not n:
        return [_number(v, where)]
    if not isinstance(v, list) or len(v) != n:
        raise ValueError(f"{where}: {n} numbers were expected.")
    v = [_number(x, where) for x in v]
    if field in ("upper", "fore", "palm"):
        if np.linalg.norm(v) < 1e-3:
            raise ValueError(f"{where}: a direction cannot be zero.")
        v = unit(np.array(v)).tolist()
    return v


def read(r):
    """Checks the recipe -> {name, duration, ..., channels: {(part, field): [(time, value)]}}"""
    if not isinstance(r, dict) or not isinstance(r.get("keys"), list) or not 0 < len(r["keys"]) <= 500:
        raise ValueError("The recipe needs a list of keys.")
    if bad := [k for k in r if k not in TOP]:
        raise ValueError(f"{bad[0]} is not part of a recipe. These are: {', '.join(TOP)}.")
    if not isinstance(r.get("name"), str) or not r["name"].strip():
        raise ValueError("The recipe needs a name.")
    out = {"name": r["name"].strip()[:60], "duration": _number(r.get("duration"), "duration", .1, 60), "loop": r.get("loop") is True, "mirror": r.get("mirror") is True,
           "speed": _number(r.get("speed", 0), "speed", -20, 20), "breath": _number(r.get("breath", 1), "breath", 0, 3), "note": str(r.get("note", ""))[:300], "warnings": []}
    # Whole frames: the end of a loop falls exactly on one
    if bad := [k for k in ("air", "events") if not isinstance(r.get(k, []), list)]:
        raise ValueError(f"{bad[0]} has to be a list.")
    end = out["duration"] = max(round(out["duration"] * RATE), 1) / RATE
    if (out["speed"] or out["mirror"]) and not out["loop"]:
        raise ValueError("speed and mirror are only for loops. To travel once, use root.")
    out["air"] = [[_number(x, "air", 0, end) for x in a] if isinstance(a, list) and len(a) == 2 else _number(None, "air: from and to") for a in r.get("air", [])]
    if any(b - a < .05 or b - a > 2 for a, b in out["air"]) or any(y[0] < x[1] for x, y in zip(out["air"], out["air"][1:])):
        raise ValueError("air: each one is [from, to], between 0.05 and 2 seconds long, in order.")
    out["events"] = [{"name": str(e["name"])[:60], "time": _number(e.get("time"), "events", 0, end)} for e in r.get("events", []) if isinstance(e, dict) and "name" in e]
    names = {**{k: [(k,)] for k in ("root", "hips", "chest", "head")}, **{both: [(k, s) for s in SIDES] for k, both in SIDED.items()},
             **{f"{s.lower()}_{k}": [(k, s)] for k in SIDED for s in SIDES}}
    found = {}
    for n, key in enumerate(r["keys"]):
        if not isinstance(key, dict) or "t" not in key:
            raise ValueError(f"key {n + 1} has no t.")
        t = _number(key["t"], f"key {n + 1}, t", 0, end)
        for part in sorted((k for k in key if k not in ("t", "name")), key=lambda k: "_" in k):          # one side comes after both
            if part not in names:
                raise ValueError(f"key at {t:g} s: {part} is not a part. These are: {', '.join(names)}.")
            fields = STAND[names[part][0][0]]
            if not isinstance(key[part], dict):
                raise ValueError(f"key at {t:g} s: {part} takes {', '.join(fields)}.")
            for f, v in key[part].items():
                if f not in fields:
                    raise ValueError(f"key at {t:g} s: {part} has no {f}. It takes {', '.join(fields)}.")
                for who in names[part]:
                    found.setdefault((*who, f), {})[t] = _value(f, v, f"key at {t:g} s, {part} {f}")
    if out["loop"]:
        for c, v in found.items():
            if end in v:
                step = [0, out["speed"] * end] if c[-1] == "at" else 0
                if 0 in v and np.abs(np.array(v[end]) - v[0] - step).max() > 1e-3:
                    out["warnings"].append(f"{' '.join(c)}: the key at the end is different from the one at the beginning. In a loop the beginning counts.")
                last = v.pop(end)
                v.setdefault(0., (np.array(last) - step).tolist())
    if out["mirror"]:
        half, other = end / 2, dict(zip(SIDES, SIDES[::-1]))
        if any(t >= half for v in found.values() for t in v):
            raise ValueError("With mirror, the keys belong to the first half only.")
        whole = {c: dict(v) for c, v in found.items()}
        for c, v in found.items():
            for t, x in v.items():
                x = list(x)
                if len(c) == 3:
                    if c[-1] == "at":
                        x[1] += out["speed"] * half
                    whole.setdefault((c[0], other[c[1]], c[2]), {})[t + half] = x
                else:
                    for i in range(len(x)):
                        x[i] *= -1 if (c[-1], i if len(x) > 1 else None) in FLIP else 1
                    whole[c][t + half] = x
        found = whole
    out["channels"] = {c: sorted(v.items()) for c, v in found.items()}
    out["times"] = sorted({t for v in found.values() for t in v})
    return out


# ---------- between the keys ----------
def curve(ts, ys, slopes=None):
    """Smooth, without going past the keys: equal values stay equal. slopes: {index: speed to have there}."""
    x, y = np.asarray(ts, float), np.asarray(ys, float)
    if len(x) == 1:
        return lambda t: np.repeat(y, len(t), 0)
    h = np.diff(x)[:, None]
    d, m = np.diff(y, axis=0) / h, np.zeros_like(y)
    a, b = 2 * h[1:] + h[:-1], h[1:] + 2 * h[:-1]
    same = d[1:] * d[:-1] > 0
    m[1:-1] = np.where(same, (a + b) / np.where(same, a / np.where(same, d[:-1], 1) + b / np.where(same, d[1:], 1), 1), 0)
    for i, v in (slopes or {}).items():
        m[i] = v

    def at(t):
        t = np.clip(t, x[0], x[-1])
        i = np.clip(np.searchsorted(x, t, "right") - 1, 0, len(x) - 2)
        u = ((t - x[i]) / h[i, 0])[:, None]
        return (1 + 2 * u) * (1 - u) ** 2 * y[i] + u * (1 - u) ** 2 * h[i] * m[i] + u * u * (3 - 2 * u) * y[i + 1] + u * u * (u - 1) * h[i] * m[i + 1]
    return at


class _Values:
    """Every field at every frame."""

    def __init__(self, r, t):
        self.r, self.t, self.end = r, t, r["duration"]

    def keys(self, *c):
        k = self.r["channels"].get(c)
        if not k:
            return [(0., np.atleast_1d(np.array(STAND[c[0]][c[-1]], float)))]
        k = [(t, np.array(v)) for t, v in k]
        if self.r["loop"]:                               # the lap before and the one after: the seam is a place like any other
            step = np.array([0, self.r["speed"] * self.end]) if c[-1] == "at" else 0
            k = [(t + n * self.end, v + n * step) for n in (-1, 0, 1) for t, v in k]
        return k

    def __call__(self, *c, late=0., soft=True):
        t = self.t
        if late:                                         # what hangs from the body arrives a little after it
            t = t - late * (1 if self.r["loop"] else np.clip((self.end - t) / .2, 0, 1))
        k = self.keys(*c)
        v = curve(*zip(*k))(t)
        return self.soften(v) if soft and len(k) > 1 else v

    def soften(self, v, n=3):
        """Takes away the little jerk at each key."""
        if len(v) < 2 * n + 2:
            return v
        bell = np.hanning(2 * n + 3)[1:-1]
        p = np.concatenate([v[-n - 1:-1], v, v[1:n + 1]]) if self.r["loop"] else np.pad(v, ((n, n), (0, 0)), "edge")
        return np.lib.stride_tricks.sliding_window_view(p, 2 * n + 1, axis=0) @ (bell / bell.sum())

    def wave(self, seconds, shift=0.):
        """Slow life of its own; in a loop, always a whole number of times."""
        n = max(round(self.end / seconds), 1) / self.end if self.r["loop"] else 1 / seconds
        return np.sin(2 * np.pi * (self.t * n + shift))


# ---------- the body ----------
X, Y, Z = np.eye(3)


def _angles(bend, lean, turn_):
    return turn(Y, turn_[:, 0]) @ turn(-Z, lean[:, 0]) @ turn(X, bend[:, 0])


def _apply(R, v):
    return np.einsum("fij,...j->fi", R, v) if np.ndim(v) == 1 else np.einsum("fij,fj->fi", R, v)


def _frame(along, across):
    u = unit(along)
    v = unit(across - (across * u).sum(-1, keepdims=True) * u)
    return np.stack([u, v, np.cross(u, v)], -1)


def _angle(a, b, axis):
    """Signed degrees from a to b around the axis."""
    a, b = (v - (v * axis).sum(-1, keepdims=True) * axis for v in (a, b))
    return np.degrees(np.arctan2((np.cross(a, b) * axis).sum(-1), (a * b).sum(-1)))


def _ramp(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


class Body:
    """The standard skeleton following the values. R: turn of each bone in the world; P: place of each joint."""

    def __init__(self, r, t):
        g, data = glb.load(projects.SKILL / "starter" / "run.glb")
        self.S = S = Skeleton(g, data)
        self.rest = {S.names[i]: m[0, :3, 3] for i, m in S.world().items()}
        self.up = {S.names[c]: S.names[p] for c, p in S.parent.items()}
        self.r, self.t, self.v, self.F = r, t, _Values(r, t), len(t)
        self.R, self.P, self.warnings = {}, {}, list(r["warnings"])
        self.trunk()
        for s in SIDES:
            self.leg(s)
            self.arm(s)

    def put(self, bone, R):
        p = self.up[bone]
        self.R[bone], self.P[bone] = R, self.P[p] + _apply(self.R[p], self.rest[bone] - self.rest[p])

    def warn(self, amount, limit, text):
        """One warning for the worst instant."""
        i = int(np.argmax(amount))
        if amount[i] > limit:
            self.warnings.append(f"{self.t[i]:.2f} s: " + text.format(amount[i] * 100))

    # ---------- hips, spine and head ----------
    def height(self):
        """Up and down of the hips; in the air, gravity decides."""
        y = [(t, v[1]) for t, v in self.v.keys("hips", "move")]
        plain = curve([t for t, _ in y], [[v] for _, v in y])
        laps = [-1, 0, 1] if self.r["loop"] else [0]
        air = [(a + n * self.v.end, b + n * self.v.end) for n in laps for a, b in self.r["air"]]
        inside = lambda t: any(a + 1e-6 < t < b - 1e-6 for a, b in air)
        if any(inside(t) for t, _ in self.r["channels"].get(("hips", "move"), [])):
            self.warnings.append("The height of the hips given in the air was not used: gravity decides it there.")
        ends = {x: float(plain(np.array([x]))[0, 0]) for f in air for x in f}
        y = sorted({**{t: v for t, v in y if not inside(t)}, **ends}.items())
        slopes, fly = {}, np.zeros(self.F)
        for a, b in air:
            i = next(n for n, (t, _) in enumerate(y) if t == a)
            whole = (ends[b] - ends[a]) / (b - a)
            slopes[i], slopes[i + 1] = whole + G * (b - a) / 2, whole - G * (b - a) / 2
            fly += np.where((self.t > a) & (self.t < b), G / 2 * (self.t - a) * (b - self.t), 0)
        self.fly = fly
        h = curve([t for t, _ in y], [[v] for _, v in y], slopes)(self.t)[:, 0]
        for a, b in air:
            now = (self.t >= a) & (self.t <= b)
            h = np.where(now, ends[a] + (ends[b] - ends[a]) * (self.t - a) / (b - a) + fly, h)
        return h

    def trunk(self):
        v, breath = self.v, self.r["breath"]
        lung = v.wave(3.4)[:, None] * breath * (0 if self.r["loop"] and self.v.end < 1.5 else 1)
        move, spin = v("root", "move"), v("root", "turn")
        self.R["Root"], self.P["Root"] = turn(Y, spin[:, 0]), self.rest["Root"] + move
        way = v("hips", "move")
        way[:, 1] = self.height() + .0015 * lung[:, 0]
        self.R["Hips"] = self.R["Root"] @ _angles(*(v("hips", f) for f in ("bend", "lean", "turn")))
        self.P["Hips"] = self.P["Root"] + _apply(self.R["Root"], self.rest["Hips"] - self.rest["Root"] + way)
        a = [v("chest", f, late=.02) for f in ("bend", "lean", "turn")]
        for bone, part, air in (("Spine", .3, 0), ("Chest", .35, -.5), ("UpperChest", .35, -.6)):
            self.put(bone, self.R[self.up[bone]] @ _angles(a[0] * part + lung * air, a[1] * part, a[2] * part))
        # The head keeps looking ahead, unless it is told to go with the chest
        chest, free = self.R["UpperChest"], np.clip(v("head", "free"), 0, 1)
        own = _angles(*(v("head", f, late=.03) for f in ("bend", "lean", "turn")))
        ahead = np.swapaxes(self.R["Root"], 1, 2) @ chest
        self.put("Neck", chest @ _part(np.swapaxes(chest, 1, 2) @ self.R["Root"] @ _part(ahead, free) @ own, np.full((self.F, 1), .45)))
        self.put("Head", self.R["Root"] @ _part(ahead, free) @ own @ turn(X, .25 * lung[:, 0]))
        self.lung = lung

    # ---------- legs ----------
    def leg(self, s):
        v, sign, rest = self.v, 1 if s == "Left" else -1, self.rest
        hip, knee, ankle, ball = (rest[s + n] for n in ("UpperLeg", "LowerLeg", "Foot", "Toes"))
        # Places on the floor are not softened: a planted foot is planted
        f = {n: v("foot", s, n, soft=False) for n in ("at", "up", "heel", "turn", "knee")}
        up, heel = f["up"][:, 0], f["heel"][:, 0]
        aside = turn(Y, sign * f["turn"][:, 0])
        R = aside @ turn(X, heel)
        floor = np.stack([sign * f["at"][:, 0], up + self.fly, f["at"][:, 1] - self.r["speed"] * self.t + ankle[2]], -1)
        back = np.array([0, 0, ankle[2] - .055])          # end of the heel
        pivot = np.where(heel[:, None] > 0, [0, ball[1], ball[2]], back) - [0, 0, ankle[2]]
        sole = np.array([0, ankle[1], 0])
        place = floor + _apply(aside, pivot) + _apply(R, sole - pivot)
        # On the floor the toes stay flat under a raised heel; in the air they relax
        lifted = _ramp((up + self.fly) / .08)
        toes = aside @ turn(X, np.where(heel > 0, heel * lifted * .75, heel))
        low = np.min([(place + _apply(R, back - [0, ankle[1], ankle[2]]))[:, 1], (place + _apply(R, ball - ankle) + _apply(toes, np.array([0, -ball[1], .11])))[:, 1]], 0)
        self.warn(-low, .005, f"the {s.lower()} foot was {{:.0f}} cm inside the floor and was raised.")
        place[:, 1] += np.maximum(-low, 0)
        self.put(s + "UpperLeg", self.R["Hips"])
        a = self.P[s + "UpperLeg"]
        l1, l2 = np.linalg.norm(knee - hip), np.linalg.norm(ankle - knee)
        front = _apply(aside @ turn(Y, sign * f["knee"][:, 0]), Z)
        front = unit(front + .5 * _apply(self.R["Hips"], Z))
        far = np.linalg.norm(place - a, axis=1) - (l1 + l2)
        self.warn(far, .004, f"the {s.lower()} leg is {{:.1f}} cm too short to reach the place of the foot. Lower the hips, bring the foot nearer or raise the heel.")
        k, e = two_bones(a, a + unit(place - a) * l1 * .5 + front * l1, place, l1, l2, front)
        for bone, one, two, was in (("UpperLeg", a, k, knee - hip), ("LowerLeg", k, e, ankle - knee)):
            side = np.cross(np.broadcast_to(front, one.shape), two - one)
            r0 = _frame(was, np.array([1., 0, 0]) if np.cross(Z, was)[0] > 0 else np.array([-1., 0, 0]))
            self.put(s + bone, _frame(two - one, side) @ r0.T)
        self.put(s + "Foot", R)
        self.put(s + "Toes", toes)
        still = (up[1:] < 1e-4) & (up[:-1] < 1e-4) & (self.fly[1:] == 0)
        slide = np.linalg.norm(np.diff(f["at"], axis=0), axis=1) * still
        if slide.max() > 1e-4:
            self.warnings.append(f"{self.t[int(slide.argmax())]:.2f} s: the {s.lower()} foot slides on the floor. Raise it (up) while it changes place.")

    # ---------- arms ----------
    def arm(self, s):
        v, sign, rest = self.v, 1 if s == "Left" else -1, self.rest
        flip, chest = np.array([sign, 1, 1]), self.R["UpperChest"]
        o, c, h = (rest[s + n] for n in ("UpperArm", "LowerArm", "Hand"))
        u, f = (unit(v("arm", s, n, late=d)) * flip for n, d in (("upper", .015), ("fore", .035)))
        # The shoulder goes with an arm that rises or reaches forward
        raised = 24 * _ramp((u[:, 1] + .55) / 1.55) + .7 * self.lung[:, 0]
        self.put(s + "Shoulder", chest @ turn(Z, sign * raised) @ turn(-Y, sign * 9 * np.clip(u[:, 2], 0, 1)))
        U = between(c - o, u)
        # The elbow is a hinge: the upper arm turns to bend it to the right side, the more it is bent
        a = _angle(_apply(U, h - c), f, u)
        bent = np.degrees(np.arccos(np.clip((u * f).sum(1), -1, 1)))
        U = turn(u, a * .8 * _ramp((bent - 8) / 50) * _ramp((180 - abs(a)) / 60)) @ U
        L = between(_apply(U, h - c), f) @ U
        hand0 = unit(rest[s + "MiddleProximal"] - h)
        palm0 = sign * unit(np.cross(hand0, rest[s + "IndexProximal"] - rest[s + "LittleProximal"]))
        if ("arm", s, "palm") in self.r["channels"]:
            p = unit(v("arm", s, "palm", late=.045)) * flip
            clear = np.linalg.norm(np.cross(p, f), axis=1)
            self.warn(.25 - clear, .1, f"the {s.lower()} palm cannot face along its own forearm. Choose another direction for palm.")
            w = np.degrees(np.unwrap(np.radians(_angle(_apply(L, palm0), p, f))))
            w -= 360 * np.round(np.median(w) / 360)
            if abs(w).max() > 125:
                self.warnings.append(f"{self.t[int(abs(w).argmax())]:.2f} s: the {s.lower()} forearm turns {abs(w).max():.0f} degrees, more than a person can. Change palm.")
            H = turn(f, w) @ L
            L = turn(f, .65 * w) @ L                     # most of the turn goes along the forearm
        else:
            H = L
        across = unit(np.cross(hand0, palm0))            # turning around it takes the fingers to the palm
        life = v.wave(2.9, .15 if sign > 0 else .6) * 1.6 * min(self.r["breath"], 1)
        H = H @ turn(across, v("wrist", s, "bend", late=.05)[:, 0] + life) @ turn(-palm0 * sign, v("wrist", s, "side", late=.05)[:, 0])
        for bone, m in (("UpperArm", U), ("LowerArm", L), ("Hand", H)):
            self.put(s + bone, chest @ m)
        for n, finger in enumerate(FINGERS):
            curl = v("fingers", s, "curl", late=.05 + .012 * n)[:, n] + .035 * v.wave(2.3 + .5 * n, .21 * n + (0 if sign > 0 else .37)) * min(self.r["breath"], 1)
            m = self.R[s + "Hand"]
            for part, most in zip(SEGMENTS, (34, 42, 48) if finger == "Thumb" else (76, 96, 58)):
                axis = across
                if finger == "Thumb":
                    axis = unit(np.array([.55, .55, .63]) if part == "Proximal" else np.array([.64, -.71, -.3])) * [1, sign, sign]
                m = m @ turn(axis, np.maximum(curl, 0) * most)
                self.put(s + finger + part, m)

    # ---------- the result ----------
    def tracks(self):
        S, at, out = self.S, {n: i for i, n in enumerate(self.S.names)}, {}
        for bone, R in self.R.items():
            p = self.up.get(bone)
            out[at[bone], "rotation"] = steady(quaternion(np.swapaxes(self.R[p], 1, 2) @ R if p in self.R else R))
        for bone in ("Root", "Hips"):
            p = self.up.get(bone)
            v = self.P[bone] if p not in self.R else _apply(np.swapaxes(self.R[p], 1, 2), self.P[bone] - self.P[p])
            out[at[bone], "translation"] = v
        return out

    def check(self):
        """What the eye would complain about."""
        for s in SIDES:
            hand = self.P[s + "MiddleProximal"]
            for name, a, b, r in (("body", self.P["Hips"], self.P["Neck"], .105), ("left thigh", self.P["LeftUpperLeg"], self.P["LeftLowerLeg"], .07),
                                  ("right thigh", self.P["RightUpperLeg"], self.P["RightLowerLeg"], .07)):
                u = np.clip(((hand - a) * (b - a)).sum(1) / ((b - a) ** 2).sum(1), 0, 1)[:, None]
                self.warn(r - np.linalg.norm(hand - a - u * (b - a), axis=1), .01, f"the {s.lower()} hand goes {{:.0f}} cm inside the {name}.")
        for bone, limit, name in (("Head", 90, "head"), ("LeftHand", 260, "left hand"), ("RightHand", 260, "right hand")):
            if self.F > 4:
                a = np.linalg.norm(np.diff(self.P[bone], 2, axis=0), axis=1) * RATE ** 2
                i = int(a.argmax())
                if a[i] > limit:
                    self.warnings.append(f"{self.t[i + 1]:.2f} s: the {name} jerks. Give it more time, or a key in between.")
        for c, k in self.r["channels"].items():
            if c[-1] in ("upper", "fore", "palm"):
                for (t0, a), (t1, b) in zip(k, k[1:]):
                    if np.dot(a, b) < -.5:
                        self.warnings.append(f"{t0:.2f} to {t1:.2f} s: {c[1].lower()} arm, {c[-1]} turns too much between two keys. Say which way it goes with a key in between.")
        return self.warnings


def _part(R, share):
    """A part of a turn; share (frames, 1)."""
    q = quaternion(R)
    q = q * np.where(q[:, 3:] < 0, -1, 1)
    a = 2 * np.degrees(np.arctan2(np.linalg.norm(q[:, :3], axis=1), q[:, 3]))
    axis = np.where(np.linalg.norm(q[:, :3], axis=1, keepdims=True) > 1e-9, q[:, :3], X)
    return turn(axis, a * share[:, 0])


def build(recipe, poses=False):
    """-> (skeleton, tracks, extras, warnings)"""
    r = read(recipe)
    if poses:
        r["breath"] = 0
        t = np.array(r["times"])
    else:
        t = np.arange(round(r["duration"] * RATE) + 1) / RATE
    b = Body(r, t)
    tracks, warnings = b.tracks(), b.warnings if poses else b.check()
    root = b.P["Root"][-1] - b.P["Root"][0]
    x = {"loop": r["loop"], "speed": r["speed"], "travel": [round(float(v), 4) for v in root], "events": r["events"]}
    if r["note"]:
        x["note"] = r["note"]
    if poses:
        held = np.repeat(np.arange(len(t)), RATE)
        tracks = {k: v[held] for k, v in tracks.items()}
        x.update(poses=True, loop=False, speed=0, events=[{"name": f"{v:g} s", "time": i} for i, v in enumerate(t)], note="Poses only, one second each")
    return b.S, tracks, x, warnings


def publish(project, recipe, id_=None, poses=False):
    project = Path(project)
    if not (project / "project.json").is_file():
        raise ValueError(f"{project} is not a studio project.")
    S, tracks, extras, warnings = build(recipe, poses)
    name = recipe["name"].strip()[:60]
    id_ = id_ or slug(name)
    if not projects.ID.fullmatch(id_):
        raise ValueError("Use only small letters, numbers and - in --id.")
    folder = project / "movements" / id_
    folder.mkdir(parents=True, exist_ok=True)
    n = max((int(f.stem[1:]) for f in folder.iterdir() if projects.VERSION.fullmatch(f.stem)), default=0) + 1
    if n > 999:
        raise ValueError(f"{id_} already has 999 versions. Use another --id.")
    version = f"v{n:03}"
    with (folder / f"{version}.json").open("x", encoding="utf-8") as f:      # takes the number: nothing is ever written over
        json.dump(recipe, f, ensure_ascii=False, indent=1)
    write((S.g, S.data), tracks, name, extras, folder / f"{version}.glb")
    on = []
    for c in sorted((project / "characters").glob("*/")):
        try:
            if projects.character(c).get("standard") is not True:
                give(project, id_, version, c.name)
            on.append(c.name)
        except (OSError, ValueError) as e:
            warnings.append(f"{c.name}: {e}")
    return {"movement": id_, "version": version, "seconds": round((len(next(iter(tracks.values()))) - 1) / RATE, 3), "characters": on, "warnings": warnings}


def main():
    p = argparse.ArgumentParser(description="Makes a movement from a recipe")
    p.add_argument("recipe")
    p.add_argument("--project", required=True)
    p.add_argument("--id", help="folder of the movement; from the name when left out")
    p.add_argument("--poses", action="store_true", help="only the poses, one second each")
    a = p.parse_args()
    try:
        print(json.dumps(publish(a.project, json.loads(Path(a.recipe).read_text("utf-8")), a.id, a.poses), indent=1))
    except (OSError, ValueError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
