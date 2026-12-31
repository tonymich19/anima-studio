"""Makes a project with a model from outside and its final file, for game.test.mjs.  python game_make.py FOLDER"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import models
import character
import game
import project

d = Path(sys.argv[1])
project.create(d)
r = character.add(d, models.make(d / "originals/hero.glb", models.colons, leg=1.2, tpose=True, spin=True, facing=180, scale=100), name="Hero")
print(json.dumps({"bones": r["bones"], "hero": game.build(d, "hero"), "dummy": game.build(d, "dummy", [("run", "v001")])}))
