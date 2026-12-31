"""The final file: one GLB with the character and the chosen movements, ready for a game.

    python game.py --project FOLDER --character hero [--moves run:v001 wave:v002] [--name hero] [--replace]

Without --moves, the newest version of each movement goes in. The movements the model already had stay too.
Each animation carries, in extras: loop, speed (metres per second that the ground moves), travel, events [{name, time}]."""
import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np

import glb
import project as projects
from skeleton import steady, unit
from transfer import newest


def _copy(g, B, where, source):
    """One animation of another file into this one, bones by name. Turns take half the space, and what does not move takes one value."""
    s, data = source
    a = s["animations"][0]
    done, samplers, channels = {}, [], []

    def times(i):
        if i not in done:
            done[i] = B.add(np.asarray(glb.read(s, data, i), "<f4"), bounds=True)
        return done[i]
    one = B.add(np.zeros((1, 1), "<f4"), bounds=True)
    for c in a["channels"]:
        x, path, name = a["samplers"][c["sampler"]], c["target"]["path"], s["nodes"][c["target"]["node"]]["name"]
        if name not in where:
            continue
        v = np.asarray(glb.read(s, data, x["output"]), float)
        node = g["nodes"][where[name]]
        still = np.abs(v - v[0]).max() < 1e-6
        if still and path != "rotation" and np.abs(v[0] - node.get(path, [0, 0, 0] if path == "translation" else [1, 1, 1])).max() < 1e-6:
            continue
        v = v[:1] if still else v
        out = B.add(np.round(steady(unit(v)) * 32767).astype("<i2"), normalized=True) if path == "rotation" else B.add(v.astype("<f4"))
        samplers.append({"input": one if still else times(x["input"]), "output": out, "interpolation": "LINEAR"})
        channels.append({"sampler": len(samplers) - 1, "target": {"node": where[name], "path": path}})
    taken = {x.get("name") for x in g.get("animations", [])}
    name = a.get("name") or "Movement"
    while name in taken:
        name += " new"
    g.setdefault("animations", []).append({"name": name, "channels": channels, "samplers": samplers, "extras": a.get("extras", {})})
    return name


def build(project, character, moves=None, name=None, replace=False):
    project = Path(project)
    if not projects.ID.fullmatch(name or character):
        raise ValueError("Use only small letters, numbers and - in the name of the file.")
    out = project / "game" / f"{name or character}.glb"
    if out.exists() and not replace:
        raise ValueError(f"{out.name} already exists. Use another --name, or --replace.")
    try:
        c = next(c for c in projects.state(project)["characters"] if c["id"] == character)
        about = json.loads((project / "characters" / character / "character.json").read_text("utf-8"))
    except StopIteration:
        raise ValueError(f"There is no character {character}.") from None
    files = {(m["id"], v["id"]): v["files"].get(character) for m in projects.state(project)["movements"] for v in m["versions"]}
    if not moves:
        moves = [(m, v) for m, v in newest(project).items() if files.get((m, v))]
    g, data = glb.load(project / "characters" / character / about["model"])
    B, where, names = glb.Writer(g, data), {n["name"]: i for i, n in enumerate(g["nodes"]) if "name" in n}, []
    for m, v in moves:
        f = files.get((m, v))
        if not f:
            raise ValueError(f"{m} {v} is not on {c['name']} yet. Put it there first, with transfer.py.")
        names.append(_copy(g, B, where, glb.load(project / f.split("?")[0])))
    B.save(g, out)
    return {"file": str(out), "movements": names, "all_animations": [a.get("name", "") for a in g["animations"]], "megabytes": round(out.stat().st_size / 1e6, 2)}


def main():
    p = argparse.ArgumentParser(description="Makes the final file")
    p.add_argument("--project", required=True)
    p.add_argument("--character", required=True)
    p.add_argument("--moves", nargs="*", metavar="movement:vNNN")
    p.add_argument("--name")
    p.add_argument("--replace", action="store_true")
    a = p.parse_args()
    try:
        if bad := [m for m in a.moves or [] if not re.fullmatch(r"[a-z0-9-]+:v\d{3}", m)]:
            raise ValueError(f"{bad[0]}: write it as run:v001.")
        print(json.dumps(build(a.project, a.character, [tuple(m.split(":")) for m in a.moves or []], a.name, a.replace)))
    except (OSError, ValueError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
