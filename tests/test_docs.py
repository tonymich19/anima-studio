"""What the instructions show has to work as written."""
import functools
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

import models                                    # puts the scripts on the path
import move

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "anima-studio"
TEXTS = [*SKILL.glob("*.md"), *SKILL.glob("references/*.md"), *ROOT.glob("*.md"), *ROOT.glob("docs/*.md")]


@functools.cache
def help_of(script, do):
    return subprocess.run([sys.executable, "-B", SKILL / "scripts" / script, *([do] if do else []), "--help"], capture_output=True, text=True).stdout


class Docs(unittest.TestCase):
    def test_every_recipe_is_clean(self):
        found = re.findall(r"```json\n(.*?)```", (SKILL / "references/recipes.md").read_text("utf-8"), re.S)
        self.assertGreater(len(found), 2)
        for b in found:
            r = json.loads(b)
            with self.subTest(r["name"]):
                self.assertEqual(move.build(r)[3] + move.build(r, poses=True)[3], [])

    def test_every_field_is_explained(self):
        text = (SKILL / "references/recipes.md").read_text("utf-8")
        for name in (*move.TOP, *(f for v in move.STAND.values() for f in v), *move.SIDED.values(), "root", "hips", "chest", "head"):
            self.assertIn(f"`{name}`", text)

    def test_links_and_commands_exist(self):
        for p in TEXTS:
            t = p.read_text("utf-8")
            for link in re.findall(r"\]\((?!https?:|#)([^)#]+)", t):
                self.assertTrue((p.parent / link).exists(), f"{p.name}: {link}")
            for script, rest in re.findall(r"scripts/(\w+\.py)([^\n`]*)", t):
                self.assertTrue((SKILL / "scripts" / script).exists(), script)
                do = re.match(r"\s+(check|start|stop|inspect|add|list|wait|mark)\b", rest)
                for flag in re.findall(r"--[a-z]+", rest):
                    self.assertIn(flag, help_of(script, do and do[1]), f"{p.name}: {script}")

    def test_the_skill_can_be_found(self):
        text = (SKILL / "SKILL.md").read_text("utf-8")
        head = re.match(r"---\nname: (.+)\ndescription: (.+)\nlicense: GPL-3.0-or-later\n---\n", text)
        self.assertEqual(head[1], SKILL.name)
        self.assertLessEqual(len(head[2]), 1024)
        self.assertLess(len(text.splitlines()), 500)

    def test_the_license_goes_with_the_skill(self):
        self.assertEqual((ROOT / "LICENSE").read_bytes(), (SKILL / "LICENSE").read_bytes())
