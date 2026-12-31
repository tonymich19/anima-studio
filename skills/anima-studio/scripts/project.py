"""The person's project folder: create it and say what is in it. It never replaces a file that is already there.

    originals/                     models as they arrived; never changed
    characters/ID/                 character.json, model.glb, moves/MOVEMENT-vNNN.glb
    movements/ID/vNNN.glb          skeleton and animation only; a published version is never overwritten
    game/                          final files
    requests/                      what the person asked on the screen
"""
import json
import re
import shutil
import urllib.parse
from pathlib import Path

import glb

SKILL = Path(__file__).resolve().parents[1]
FOLDERS = ("originals", "characters", "movements", "game", "requests")
ID = re.compile(r"[a-z0-9-]{1,60}")
VERSION = re.compile(r"v\d{3}")
MODELS = {".glb", ".gltf", ".fbx", ".obj", ".blend", ".dae", ".vrm"}
CLUTTER = {".ds_store", "thumbs.db", "desktop.ini"}


def _write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", "utf-8")


def create(folder):
    """Make the folder a project. True if it is new, False if it already was one."""
    folder = Path(folder).resolve()
    if folder == SKILL or SKILL in folder.parents:
        raise ValueError("The project cannot be inside the skill folder. Choose another place, such as Documents.")
    if folder.exists() and not folder.is_dir():
        raise ValueError(f"{folder} is a file. Choose a folder.")
    new = not (folder / "project.json").exists()
    if new and folder.exists() and any(p.name.lower() not in CLUTTER for p in folder.iterdir()):
        raise ValueError(f"{folder} already has files and is not a studio project. Choose a new folder, for example {folder / 'animation'}.")
    for d in FOLDERS:
        (folder / d).mkdir(parents=True, exist_ok=True)
    if new:
        dummy, run = folder / "characters" / "dummy", folder / "movements" / "run"
        dummy.mkdir()
        run.mkdir()
        shutil.copyfile(SKILL / "starter" / "dummy.glb", dummy / "model.glb")
        _write(dummy / "character.json", {"name": "Dummy", "model": "model.glb", "standard": True})
        shutil.copyfile(SKILL / "starter" / "run.glb", run / "v001.glb")
        _write(folder / "project.json", {"studio": 1, "name": folder.name})       # last: a half-made folder is not a project
    return new


def _character(path):
    c = json.loads((path / "character.json").read_text("utf-8"))
    if not isinstance(c, dict) or not isinstance(c.get("name"), str) or not isinstance(c.get("model"), str):
        raise ValueError("name or model is missing")
    # A plain name, checked before touching the disk: a project may have come from someone else
    if not re.fullmatch(r"[^\\/:*?\"<>|\x00-\x1f]+\.glb", c["model"], re.I) or path.resolve() not in (path / c["model"]).resolve().parents:
        raise ValueError("the model must be a GLB beside character.json")
    glb.read_json(path / c["model"])
    return c


def state(folder):
    """Characters, movements, originals still waiting for a character, and files that could not be read."""
    folder = Path(folder)
    characters, movements, used, broken = [], [], set(), []
    standard = []
    for p in sorted((folder / "characters").glob("*/")):
        try:
            if not ID.fullmatch(p.name):
                raise ValueError("folder name")
            c = _character(p)
        except (OSError, ValueError):
            broken.append(f"characters/{p.name}/character.json")
            continue
        model = p / c["model"]
        characters.append({"id": p.name, "name": c["name"], "model": f"characters/{p.name}/{urllib.parse.quote(c['model'])}?{model.stat().st_mtime_ns}", "bones": c.get("bones") or {}})
        if c.get("standard") is True:
            standard.append(p.name)
        if isinstance(c.get("original"), str):
            used.add(c["original"])
    for p in sorted((folder / "movements").glob("*/")):
        versions, label = [], p.name
        for f in sorted(p.glob("*.glb")):
            where = f"movements/{p.name}/{f.name}"
            try:
                if not ID.fullmatch(p.name) or not VERSION.fullmatch(f.stem):
                    raise ValueError("name")
                label = glb.read_json(f)["animations"][0].get("name") or p.name
            except (OSError, ValueError, LookupError, TypeError, AttributeError):
                broken.append(where)
                continue
            files = {c: where for c in standard}
            for c in characters:
                own = f"characters/{c['id']}/moves/{p.name}-{f.stem}.glb"
                if c["id"] not in files and (folder / own).is_file():
                    # This one can be made again, when the bones are corrected: the page must not keep the old one
                    files[c["id"]] = f"{own}?{(folder / own).stat().st_mtime_ns}"
            versions.append({"id": f.stem, "files": files})
        if versions:
            movements.append({"id": p.name, "label": label, "versions": versions})
    root = folder / "originals"
    waiting = sorted(n for f in root.rglob("*") if f.suffix.lower() in MODELS and f.is_file() and (n := f.relative_to(root).as_posix()) not in used)
    name = folder.name
    try:
        name = json.loads((folder / "project.json").read_text("utf-8")).get("name") or name
    except (OSError, ValueError, AttributeError):
        pass
    return {"name": name, "characters": characters, "movements": movements, "waiting": waiting, "broken": broken}
