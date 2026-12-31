"""Pictures of a movement, for an AI that cannot see the screen. The studio page has to be open in a browser: it is the page that takes them.

    python photo.py --project FOLDER --character hero --movement run [--version v001] [--times 0 0.2 0.4] [--views front side left right feet]

Prints the path of one picture with every view (rows) at every time (columns).
Views: front, side, back, top, left (hand), right (hand), feet. Look at the hands and the feet from near before showing anything."""
import argparse
import json
import sys
import time
from pathlib import Path

import server
import studio
from transfer import newest


def take(project, character, movement, version, times, views, patience=90):
    port = studio.running(Path(project).resolve())
    if not port:
        raise ValueError("The studio is off. Start it first.")
    r = studio.ask(port, "POST", "/api/photo", json.dumps({"character": character, "movement": movement, "version": version, "times": times, "views": views}))
    if not r or "id" not in r:
        raise ValueError((r or {}).get("error", "The studio did not answer."))
    end = time.monotonic() + patience
    while time.monotonic() < end:
        x = studio.ask(port, "GET", f"/api/photo/{r['id']}") or {}
        if x.get("error"):
            raise ValueError(x["error"])
        if x.get("done"):
            return x["done"]
        time.sleep(.25)
    raise ValueError(f"No page took the picture. Open http://127.0.0.1:{port}/ in a browser, bring that tab to the front and try again: a hidden tab almost stops.")


def main():
    p = argparse.ArgumentParser(description="Pictures of a movement")
    p.add_argument("--project", required=True)
    p.add_argument("--character", required=True)
    p.add_argument("--movement", required=True)
    p.add_argument("--version", help="the newest when left out")
    p.add_argument("--times", type=float, nargs="+", default=[0, .2, .4])
    p.add_argument("--views", nargs="+", choices=server.VIEWS, default=["front", "side"])
    a = p.parse_args()
    try:
        print(take(a.project, a.character, a.movement, a.version or newest(a.project, True)[a.movement], a.times, a.views))
    except KeyError:
        sys.exit(f"There is no movement {a.movement}.")
    except (OSError, ValueError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
