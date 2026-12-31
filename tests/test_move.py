"""A recipe becomes a movement: planted feet, gravity, loops, warnings and versions."""
import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

import models
import character
import game
import glb
import move
import project
from recipes import HOP, WALK
from skeleton import Skeleton
from transfer import newest

SCRIPTS = Path(move.__file__).parent


def places(file):
    S = Skeleton(*glb.load(file))
    a = S.g["animations"][0]
    return {S.names[i]: m for i, m in S.world(S.tracks(a)).items()}, a


class Recipe(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp()) / "p"
        self.addCleanup(shutil.rmtree, self.dir.parent, True)
        project.create(self.dir)

    def make(self, recipe, **k):
        r = move.publish(self.dir, recipe, **k)
        return (r, *places(self.dir / f"movements/{r['movement']}/{r['version']}.glb"))

    def test_a_planted_foot_does_not_move_and_gravity_rules_the_air(self):
        r, W, a = self.make(HOP)
        self.assertEqual(r["warnings"], [])
        toes, hips = W["LeftToes"][:, :3, 3], W["Hips"][:, 1, 3]
        self.assertLess(np.abs(toes[:24] - toes[0]).max(), 1e-4)
        self.assertLess(np.abs(toes[43:] - toes[0]).max(), 1e-4)
        self.assertGreater(toes[33, 1] - toes[0, 1], .1)
        fall = np.diff(hips, 2)[25:40] * 3600
        self.assertLess(np.abs(fall + 9.81).max(), .4)
        self.assertLess(abs(hips[25] - hips[24] - hips[24] + hips[23]) * 60, .9)          # no jump of speed at take-off
        self.assertEqual(a["extras"]["events"], [{"name": "land", "time": .7}])

    def test_both_sides_are_a_mirror(self):
        _, W, _ = self.make({**HOP, "breath": 0})
        for bone in ("Hand", "Foot", "LowerLeg", "LowerArm", "IndexDistal", "ThumbDistal"):
            self.assertLess(np.abs(W["Left" + bone][:, :3, 3] * [-1, 1, 1] - W["Right" + bone][:, :3, 3]).max(), 2e-3, bone)

    def test_a_loop_has_no_seam_and_the_floor_carries_the_foot(self):
        r, W, a = self.make(WALK)
        self.assertEqual(r["warnings"], [])
        self.assertEqual((a["extras"]["loop"], a["extras"]["speed"]), (True, 1.3))
        for bone, m in W.items():
            p = m[:, :3, 3]
            self.assertLess(np.abs(p[0] - p[-1]).max(), 1e-3, bone)
            seam, usual = np.abs(p[1] - p[0] - p[-1] + p[-2]).max(), np.abs(np.diff(p, 2, axis=0)).max()
            self.assertLess(seam, max(1.5 * usual, 1e-3), bone)
        toes = W["LeftToes"][:, :3, 3] + np.arange(61)[:, None] / 60 * [0, 0, 1.3]
        self.assertLess(np.abs(toes[7:35] - toes[10]).max(), 1e-4)
        half = W["RightFoot"][30:, :3, 3] * [-1, 1, 1] - W["LeftFoot"][:31, :3, 3]
        self.assertLess(np.abs(half).max(), 2e-3)

    def test_what_looks_wrong_is_said(self):
        def said(change):
            r = copy.deepcopy(HOP)
            change(r)
            return " ".join(move.build(r)[3])
        self.assertIn("too short to reach", said(lambda r: r["keys"][1]["hips"].update(move=[0, .1, 0])))
        self.assertIn("slides on the floor", said(lambda r: r["keys"][7]["feet"].update(at=[.12, .3])))
        self.assertIn("inside the body", said(lambda r: r["keys"][0].update(arms={"upper": [.2, -1, .1], "fore": [-1.6, -.1, .3]})))
        self.assertIn("in the air was not used", said(lambda r: r["keys"][3].update(hips={"move": [0, .3, 0]})))
        self.assertIn("already turned", said(lambda r: r["keys"][2]["arms"].update(palm=[-1, 0, 0])))
        self.assertIn("jerks", said(lambda r: r["keys"].append({"t": .28, "hips": {"bend": -60}})))

    def test_every_run_is_a_new_version_on_every_character(self):
        models.make(self.dir / "originals/tall.glb", models.colons, leg=1.3)
        character.add(self.dir, self.dir / "originals/tall.glb")
        first = move.publish(self.dir, HOP, poses=True)
        before = (self.dir / "movements/hop/v001.glb").read_bytes()
        second = move.publish(self.dir, HOP)
        self.assertEqual((first["version"], second["version"], second["characters"]), ("v001", "v002", ["dummy", "tall"]))
        self.assertEqual((self.dir / "movements/hop/v001.glb").read_bytes(), before)
        self.assertEqual(json.loads((self.dir / "movements/hop/v002.json").read_text("utf-8")), HOP)
        hop = next(m for m in project.state(self.dir)["movements"] if m["id"] == "hop")
        self.assertEqual([sorted(v["files"]) for v in hop["versions"]], [["dummy", "tall"]] * 2)
        poses, a = places(self.dir / "movements/hop/v001.glb")
        self.assertEqual(len(poses["Hips"]), 8 * 60)
        self.assertLess(np.abs(poses["Hips"][60:119] - poses["Hips"][60]).max(), 1e-6)

    def test_poses_never_take_the_place_of_the_movement(self):
        move.publish(self.dir, HOP, poses=True)
        self.assertEqual(newest(self.dir), {"run": "v001"})
        move.publish(self.dir, HOP)
        move.publish(self.dir, HOP, poses=True)
        self.assertEqual(newest(self.dir), {"hop": "v002", "run": "v001"})
        self.assertEqual(newest(self.dir, True)["hop"], "v003")
        self.assertEqual(game.build(self.dir, "dummy")["movements"], ["Hop", "Run"])

    def test_mistakes_are_explained(self):
        for change, text in (({"keys": []}, "list of keys"), ({"duration": "long"}, "duration"), ({"keys": [{"t": 0, "tail": {}}]}, "tail is not a part"),
                             ({"keys": [{"t": 0, "hips": {"up": 1}}]}, "hips has no up"), ({"keys": [{"t": 9, "hips": {"bend": 1}}]}, "from 0 to"), ({"speed": 2}, "only for loops"),
                             ({"keys": [{"t": 0, "arms": {"upper": [0, 0, 0]}}]}, "direction"), ({"air": [[.5, .1]]}, "air"), ({"air": 3}, "air"), ({"events": 3}, "events"), ({"size": 2}, "not part of a recipe")):
            with self.subTest(change), self.assertRaisesRegex(ValueError, text):
                move.build({**HOP, **change})
        with self.assertRaisesRegex(ValueError, "small letters"):
            move.publish(self.dir, HOP, id_="../x")
        f = self.dir / "bad.json"
        f.write_text("{", "utf-8")
        r = subprocess.run([sys.executable, "-B", SCRIPTS / "move.py", f, "--project", self.dir], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("Traceback", r.stderr)
