"""Opens Anima Studio.

    python studio.py check                                    is this computer ready? which port is free?
    python studio.py start --project FOLDER [--port 8420]     creates the project if needed, prints one JSON line, keeps running
    python studio.py stop --project FOLDER

Only this computer can open it. If the port is taken, the next free one is used.
"""
import argparse
import http.client
import json
import os
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
import inbox
import project
import server

PORT = 8420


def ask(port, method, path, body=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        c.request(method, path, body, headers={"Origin": f"http://127.0.0.1:{port}"})
        return json.loads(c.getresponse().read())
    except (OSError, ValueError, http.client.HTTPException):
        return None
    finally:
        c.close()


def running(folder):
    """The port where this project is already open, or None."""
    try:
        port = json.loads((folder / ".studio.json").read_text("utf-8"))["port"]
    except (OSError, ValueError, LookupError, TypeError):
        return None
    who = ask(port, "GET", "/api/studio") if isinstance(port, int) and server.someone_there(port) else None
    return port if isinstance(who, dict) and who.get("project") == server.identity(folder) else None


def _open(folder, port):
    for p in (*range(port, min(port + 20, 65536)), 0):
        try:
            return server.open_on(folder, p)
        except OSError:
            continue
    raise ValueError("No free port was found.")


def _say(**d):
    print(json.dumps(d), flush=True)


def start(folder, port):
    folder = Path(folder).resolve()
    new = project.create(folder)
    # If the folder came from someone else, so did these: the person confirms them before anyone acts on them
    old = sum(r["status"] != "done" for r in inbox.all_requests(folder))
    if there := running(folder):
        return _say(url=f"http://127.0.0.1:{there}/", port=there, asked_port=port, project=str(folder), created=new, already_running=True, requests_already_there=old)
    s = _open(folder, port)
    note, port_used = folder / ".studio.json", s.server_address[1]
    note.write_text(json.dumps({"port": port_used}), "utf-8")
    _say(url=f"http://127.0.0.1:{port_used}/", port=port_used, asked_port=port, project=str(folder), created=new, already_running=False, requests_already_there=old)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        s.server_close()
        note.unlink(missing_ok=True)


def stop(folder):
    """Returns only when it is really over, so that starting again right away is safe."""
    port = running(folder)
    if not port or not ask(port, "POST", "/api/stop"):
        return False
    end = time.monotonic() + 10
    while (folder / ".studio.json").exists():
        if time.monotonic() > end:
            raise ValueError("The studio is taking too long to stop.")
        time.sleep(.05)
    return True


def check():
    try:
        import numpy
        numpy = numpy.__version__
    except ImportError:
        numpy = None
    port = next((p for p in range(PORT, PORT + 20) if not server.someone_there(p)), None)
    _say(python=sys.version.split()[0], python_ok=sys.version_info >= (3, 10), numpy=numpy, free_port=port, suggested_project=str(Path.home() / "Documents" / "my-animations"), system=os.name)


def main():
    p = argparse.ArgumentParser(description="Anima Studio")
    sub = p.add_subparsers(dest="do", required=True)
    sub.add_parser("check")
    for n in ("start", "stop"):
        s = sub.add_parser(n)
        s.add_argument("--project", required=True)
        if n == "start":
            s.add_argument("--port", type=int, default=PORT, choices=range(1024, 65536), metavar="1024-65535")
    a = p.parse_args()
    try:
        if a.do == "check":
            check()
        elif a.do == "start":
            start(a.project, a.port)
        else:
            print("stopped" if stop(Path(a.project).resolve()) else "not running")
    except (ValueError, OSError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
