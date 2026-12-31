"""A model from outside gets ready, and moves like the original, whatever its names, size, resting pose or axes."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import models
from models import DUMMY, RUN, SKILL
import bones
import character
import glb
import project
import transfer
from skeleton import ARM, LEG, SIDES, Skeleton, skinned, unit

FINGERS = tuple(f + s for f in ("Thumb", "Index", "Middle", "Ring", "Little") for s in ("Proximal", "Intermediate", "Distal"))
KINDS = {
    "colons, T pose": dict(rename=models.colons, tpose=True),
    "lower case, long legs, turned bones": dict(rename=models.lower, leg=1.3, spin=True),
    "spaces, backwards, centimetres": dict(rename=models.spaces, facing=180, scale=100, spin=True, tpose=True),
    "lying axes": dict(rename=models.colons, facing=90, matrices=True, spin=True),
    "saved in the middle of a pose": dict(rename=models.lower, posed=True, spin=True, leg=.7),
    "no fingers, one chest, no toes": dict(rename=models.lower, drop=(*FINGERS, "UpperChest", "Chest", "Shoulder", "Toes")),
}


def moving(file, names, motion=None):
    """{standard bone: (frames, 4, 4)}, and the pieces of skin near the feet, for a model with a movement on it."""
    g, data = glb.load(file)
    S = Skeleton(g, data)
    where = {n: i for i, n in enumerate(S.names)}
    if motion is None:
        return S, {b: S.world()[where[n]] for b, n in names.items()}, None
    M = Skeleton(*glb.load(motion))
    tracks = {(where[M.names[i]], c): v for (i, c), v in M.tracks(M.g["animations"][0]).items() if M.names[i] in where}
    W = S.world(tracks)
    return S, {b: W[where[n]] for b, n in names.items()}, W


class Names(unittest.TestCase):
    def guess(self, rename):
        with tempfile.TemporaryDirectory() as d:
            S = Skeleton(*glb.load(models.make(Path(d) / "x.glb", rename)))
        return S, bones.guess(S)

    def test_usual_names_are_understood(self):
        for rename in (models.colons, models.lower, models.spaces, lambda n: n):
            S, (who, doubt) = self.guess(rename)
            R = Skeleton(*glb.load(DUMMY))
            self.assertEqual({b: S.names[i] for b, i in who.items() if b != "Root"}, {n: rename(n) for n in R.names if n not in ("Root", "Dummy", "Body")})
            self.assertEqual((doubt, bones.check(S, who)), ([], []))

    def test_other_words(self):
        for name, bone in {"J_Bip_L_UpperArm": ("Left", "upperarm"), "DEF-upper_arm.L": ("Left", "upperarm"), "thigh.R": ("Right", "thigh"), "RightToeBase": ("Right", "toe"), "J_Bip_C_Hips": (None, "hips"),
                           "Bip001 R Finger01": ("Right", "finger"), "LeftUpLeg": ("Left", "upleg"), "mixamorig:RightForeArm": ("Right", "forearm")}.items():
            self.assertEqual(bones._read(name)[:2], bone, name)
        for name in ("upperarm_twist_01_l", "ik_hand_l", "HeadTop_End", "J_Sec_Hair1_01", "ORG-hand.L", "LeftHandThumb_end"):
            self.assertTrue(bones.IGNORE.search(name), name)
        self.assertFalse(bones.IGNORE.search("Bip001 Spine"))

    def test_unknown_names_are_not_guessed(self):
        S, (who, _) = self.guess(lambda n: "osso " + hashlib.md5(n.encode()).hexdigest()[:5].translate(str.maketrans("0123456789", "ghijkmnopq")))
        self.assertIn("LeftUpperLeg", bones.check(S, who))


class Outside(unittest.TestCase):
    """One preparation and one transfer for each kind of model, looked at from many sides."""

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.dir = Path(tmp.name) / "p"
        project.create(cls.dir)
        cls.made = {}
        for i, (kind, how) in enumerate(KINDS.items()):
            f = models.make(cls.dir / "originals" / f"m{i}.glb", **how)
            before = f.read_bytes()
            report = character.add(cls.dir, f, name=f"Model {i}")
            cls.made[kind] = f, before, report, cls.dir / "characters" / report["character"]
        cls.names = {n: n for n in Skeleton(*glb.load(RUN)).names if n != "Skeleton"}
        cls.S, cls.first, cls.W = moving(DUMMY, cls.names, RUN)

    def test_the_original_is_never_touched(self):
        for kind, (f, before, report, folder) in self.made.items():
            with self.subTest(kind):
                self.assertEqual(f.read_bytes(), before)
                self.assertEqual(report["missing"], [])
                self.assertEqual(json.loads((folder / "character.json").read_text("utf-8"))["original"], f.name)
        self.assertEqual(project.state(self.dir)["waiting"], [])

    def test_the_copy_faces_front_in_metres_on_the_floor(self):
        for kind, (_, _, report, folder) in self.made.items():
            with self.subTest(kind):
                S, rest, _ = moving(folder / "model.glb", report["bones"])
                at = lambda b: rest[b][0, :3, 3]
                self.assertGreater(at("LeftUpperLeg")[0] - at("RightUpperLeg")[0], .1)
                self.assertLess(abs(at("LeftUpperLeg")[2] - at("RightUpperLeg")[2]), .002)
                v = np.concatenate([p for p, _ in skinned(S.g, S.data, {i: m[0] for i, m in S.world().items()})])
                self.assertAlmostEqual(v[:, 1].min(), 0, delta=.006)
                leg = KINDS[kind].get("leg", 1)
                self.assertAlmostEqual(v[:, 1].max(), 1.708 + .925 * (leg - 1), delta=.01)
                self.assertAlmostEqual(report["height"], v[:, 1].max(), delta=.01)
                self.assertFalse(report["standard"])

    def test_every_limb_points_where_the_original_points(self):
        for kind, (_, _, report, folder) in self.made.items():
            with self.subTest(kind):
                names = report["bones"]
                _, now, _ = moving(folder / "model.glb", names, folder / "moves/run-v001.glb")
                pairs = [(s + a, s + b) for s in SIDES for limb in (LEG, ARM) for a, b in zip(limb, limb[1:])]
                pairs += [(s + f + a, s + f + b) for s in SIDES for f in ("Thumb", "Index", "Middle", "Ring", "Little") for a, b in (("Proximal", "Intermediate"), ("Intermediate", "Distal"))]
                # Longer legs on hips of the same width open a little more; a foot without toes lifts the whole leg
                for a, b in pairs:
                    if a in names and b in names:
                        u, v = (unit(w[b][:, :3, 3] - w[a][:, :3, 3]) for w in (self.first, now))
                        worst = np.degrees(np.arccos(np.clip((u * v).sum(1), -1, 1))).max()
                        self.assertLess(worst, 20 if "LeftToes" not in names and "Leg" in a else 12 if "leg" in KINDS[kind] and "Leg" in a else 2, f"{a} to {b}")

    def test_the_palm_looks_the_same_way(self):
        palm = lambda w, s: unit(np.cross(w[s + "MiddleProximal"][:, :3, 3] - w[s + "Hand"][:, :3, 3], w[s + "IndexProximal"][:, :3, 3] - w[s + "LittleProximal"][:, :3, 3]))
        for kind, (_, _, report, folder) in self.made.items():
            with self.subTest(kind):
                if "LeftIndexProximal" not in report["bones"]:
                    continue
                _, now, _ = moving(folder / "model.glb", report["bones"], folder / "moves/run-v001.glb")
                for s in SIDES:
                    self.assertGreater((palm(self.first, s) * palm(now, s)).sum(1).min(), np.cos(np.radians(3)))

    def test_a_hand_without_fingers_still_shows_the_palm(self):
        _, _, report, folder = self.made["no fingers, one chest, no toes"]
        S, _, W = moving(folder / "model.glb", report["bones"], folder / "moves/run-v001.glb")
        hand = S.names.index(report["bones"]["LeftHand"])
        for f in (0, 13, 27):
            now = transfer._thin(S, {i: m[f] for i, m in W.items()}, hand, W[hand][f, :3, 3] - W[S.parent[hand]][f, :3, 3])
            w = {n: self.first["Left" + n][f, :3, 3] for n in ("Hand", "MiddleProximal", "IndexProximal", "LittleProximal")}
            palm = unit(np.cross(w["MiddleProximal"] - w["Hand"], w["IndexProximal"] - w["LittleProximal"]))
            self.assertGreater(abs(now @ palm), np.cos(np.radians(25)))

    def foot(self, S, W, names, speed):
        """Lowest point of the skin of the feet, and how much the part on the floor slides, in metres per second."""
        i = {n: k for k, n in enumerate(S.names)}
        only = [i[names[s + b]] for s in SIDES for b in ("Foot", "Toes") if s + b in names]
        P = np.array([np.concatenate([p for p, _ in skinned(S.g, S.data, {k: m[f] for k, m in W.items()}, only)]) for f in range(0, 41)])
        down = (P[1:, :, 1] < .008) & (P[:-1, :, 1] < .008)
        v = (P[1:] - P[:-1]) * 60 + [0, 0, speed]
        slide = np.linalg.norm(v[..., [0, 2]], axis=-1)
        return P[..., 1].min(), np.array([np.median(s[d]) for s, d in zip(slide, down) if d.sum() > 5])

    def test_feet_stay_on_the_floor_and_do_not_slide(self):
        low0, slide0 = self.foot(self.S, self.W, self.names, 4)
        for kind, (_, _, report, folder) in self.made.items():
            with self.subTest(kind):
                S, _, W = moving(folder / "model.glb", report["bones"], folder / "moves/run-v001.glb")
                x = glb.read_json(folder / "moves/run-v001.glb")["animations"][0]
                leg = KINDS[kind].get("leg", 1)
                self.assertAlmostEqual(x["extras"]["speed"], 4 * leg, delta=.12 if "Toes" in report["missing"] else .06)
                low, slide = self.foot(S, W, report["bones"], x["extras"]["speed"])
                self.assertGreater(low, low0 - (.03 if "LeftToes" not in report["bones"] else .008))
                self.assertLess(np.median(slide), np.median(slide0) * leg + (.35 if "LeftToes" not in report["bones"] else .12))

    def test_the_loop_closes(self):
        for kind, (_, _, _, folder) in self.made.items():
            with self.subTest(kind):
                M = Skeleton(*glb.load(folder / "moves/run-v001.glb"))
                for v in M.tracks(M.g["animations"][0]).values():
                    self.assertLess(min(np.abs(v[0] - v[-1]).max(), np.abs(v[0] + v[-1]).max()), 2e-3)

    def test_the_movement_file_has_no_model(self):
        for kind, (_, _, _, folder) in self.made.items():
            with self.subTest(kind):
                g = glb.read_json(folder / "moves/run-v001.glb")
                self.assertFalse({"meshes", "materials", "skins", "images"} & set(g))
                self.assertLess((folder / "moves/run-v001.glb").stat().st_size, 200_000)


class Same(unittest.TestCase):
    def test_the_run_on_the_dummy_itself_is_the_run(self):
        g, data = glb.load(DUMMY)
        S = Skeleton(g, data)
        tracks, k = transfer.transfer(glb.load(RUN), (g, data), {n: n for n in S.names})
        R = Skeleton(*glb.load(RUN))
        A, B = R.world(R.tracks(R.g["animations"][0])), S.world(tracks)
        self.assertAlmostEqual(k, 1)
        for i, n in enumerate(R.names):
            if n != "Skeleton":
                self.assertLess(np.abs(A[i] - B[S.names.index(n)]).max(), 1e-4, n)


class Command(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name) / "p"
        project.create(self.dir)

    def run_it(self, *args, script="character.py"):
        r = subprocess.run([sys.executable, "-B", str(SKILL / "scripts" / script), *map(str, args), "--project", str(self.dir)], capture_output=True, text=True)
        self.assertNotIn("Traceback", r.stderr)
        return r

    def test_names_that_nobody_knows_are_asked_and_then_told(self):
        odd = lambda n: "".join(chr(ord("a") + b % 26) for b in hashlib.md5(n.encode()).digest()[:9])
        models.make(self.dir / "originals/Herói.glb", odd)
        r = self.run_it("add", "originals/Herói.glb")
        self.assertEqual(r.returncode, 1)
        self.assertIn("--bones", r.stderr)
        self.assertIn("LeftUpperLeg", json.loads(r.stdout)["missing"])
        self.assertFalse((self.dir / "characters/heroi").exists())
        (self.dir / "names.json").write_text(json.dumps({n: odd(n) for n in Skeleton(*glb.load(RUN)).names if n != "Skeleton"}), "utf-8")
        r = self.run_it("add", "originals/Herói.glb", "--bones", self.dir / "names.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        c = next(c for c in project.state(self.dir)["characters"] if c["id"] == "heroi")
        self.assertEqual(c["name"], "Herói")
        self.assertIn("heroi", project.state(self.dir)["movements"][0]["versions"][0]["files"])

    def test_inspect_does_nothing(self):
        models.make(self.dir / "originals/a.glb", models.lower)
        self.assertEqual(json.loads(self.run_it("inspect", "originals/a.glb").stdout)["missing"], [])
        self.assertEqual([p.name for p in (self.dir / "characters").iterdir()], ["dummy"])

    def test_a_character_is_not_replaced_by_accident(self):
        models.make(self.dir / "originals/a.glb", models.lower)
        self.assertEqual(self.run_it("add", "originals/a.glb").returncode, 0)
        self.assertIn("already", self.run_it("add", "originals/a.glb").stderr)
        self.assertEqual(self.run_it("add", "originals/a.glb", "--replace").returncode, 0)

    def test_the_dummy_skeleton_is_recognised_by_shape_and_not_by_name(self):
        same = models.make(self.dir / "originals/same.glb")
        self.assertTrue(json.loads(self.run_it("add", same).stdout)["standard"])
        other = models.make(self.dir / "originals/other.glb", leg=1.1)
        self.assertFalse(json.loads(self.run_it("add", other).stdout)["standard"])
        self.assertIn("standard skeleton", self.run_it("--movement", "run", "--character", "same", script="transfer.py").stderr)

    def test_a_project_from_someone_else_reads_nothing_outside(self):
        models.make(self.dir / "originals/a.glb", models.lower)
        self.run_it("add", "originals/a.glb")
        f = self.dir / "characters/a/character.json"
        f.write_text(json.dumps({**json.loads(f.read_text("utf-8")), "model": "../../originals/a.glb"}), "utf-8")
        self.assertIn("beside", self.run_it("--movement", "run", "--character", "a", script="transfer.py").stderr)
        self.assertIn("Bad name", self.run_it("--movement", "run", "--character", "../a", script="transfer.py").stderr)

    def test_what_cannot_be_used_is_explained(self):
        g, data = glb.load(DUMMY)
        o = self.dir / "originals"
        for n in g["nodes"]:
            n.pop("skin", None)
        del g["skins"]
        glb.Writer(g, data).save(g, o / "statue.glb")
        g["extensionsRequired"] = ["KHR_draco_mesh_compression"]
        glb.Writer(g, data).save(g, o / "tight.glb")
        (o / "hero.fbx").write_bytes(b"x")
        for f, says in (("statue.glb", "no bones"), ("tight.glb", "Draco"), ("hero.fbx", "export it as glTF Binary"), ("nothing.glb", "No such file")):
            self.assertIn(says, self.run_it("add", o / f).stderr)


if __name__ == "__main__":
    unittest.main()
