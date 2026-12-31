"""Serves the screen and the project, only to this computer."""
import hashlib
import json
import os
import re
import socket
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import inbox
import project as projects

APP = Path(__file__).resolve().parents[1] / "app"
# Said here because Windows may call .js plain text, and then the page does not load
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".glb": "model/gltf-binary", ".png": "image/png", ".json": "application/json; charset=utf-8"}
PROJECT_TYPES = {".glb", ".png", ".json"}            # nothing a browser would run: a project may have come from someone else
OPEN = ("characters", "movements", "game")          # folders of the project the page may read
REQUEST_MAX = 16 * 1024
PHOTO_MAX = 16 << 20
VIEWS = ("front", "side", "back", "top", "left", "right", "feet")


class Refused(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


def identity(folder):
    return hashlib.sha256(os.path.normcase(str(Path(folder).resolve())).encode("utf-8", "surrogatepass")).hexdigest()


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version = "anima-studio", ""
    timeout = 30

    def log_message(self, *a):
        pass

    def answer(self, code, body, kind=TYPES[".json"], **more):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8", "replace")
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in more.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        self.wfile.write(body)

    def handle_with(self, do):
        try:
            homes = {f"{h}:{self.server.server_address[1]}" for h in ("127.0.0.1", "localhost")}
            if self.headers.get("Host") not in homes:
                raise Refused(403, "not from this computer")
            if self.command == "POST" and self.headers.get("Origin") not in {"http://" + h for h in homes}:
                self.throw_away(REQUEST_MAX)
                raise Refused(403, "not from this page")
            do(self.path.split("?")[0].split("#")[0])
        except Refused as e:
            self.answer(e.code, {"error": str(e)})
        except ConnectionError:
            pass
        except Exception as e:
            print("ERROR", self.command, self.path, repr(e), file=sys.stderr, flush=True)
            self.answer(500, {"error": "the studio failed"})

    def do_GET(self):
        self.handle_with(self.get)

    def do_POST(self):
        self.handle_with(self.post)

    def size(self):
        try:
            return max(int(self.headers.get("Content-Length", "")), 0)
        except ValueError:
            raise Refused(400, "no size") from None

    def throw_away(self, most):
        """Closing with unread data can drop the connection before the answer arrives."""
        left = min(int(self.headers.get("Content-Length") or 0), most)
        while left > 0 and (got := self.rfile.read(min(left, 1 << 16))):
            left -= len(got)

    def get(self, path):
        home = self.server.project
        if path == "/api/studio":
            return self.answer(200, {"studio": 1, "project": identity(home)})
        if path == "/api/state":
            return self.answer(200, {**projects.state(home), "requests": inbox.all_requests(home), "program": self.program(), "photo": next((j for j in list(self.server.photos.values()) if not j["done"]), None), "project": identity(home)[:16]})
        if m := re.fullmatch(r"/api/photo/(\d{1,9})", path):
            job = self.server.photos.get(int(m[1]))
            if not job:
                raise Refused(404, "not found")
            return self.answer(200, {k: job.get(k) for k in ("done", "error")})
        parts = urllib.parse.unquote(path).split("/")[1:]
        if parts == [""]:
            parts = ["index.html"]
        base, kinds, more = APP, TYPES, {}
        if parts[0] == "project":
            if len(parts) < 3 or parts[1] not in OPEN:
                raise Refused(404, "not found")
            base, parts, kinds = home / parts[1], parts[2:], PROJECT_TYPES
            more = {"Content_Security_Policy": "sandbox; default-src 'none'"}
        if any(p in ("", ".", "..") or re.search(r'[\\:\x00-\x1f]', p) for p in parts):
            raise Refused(404, "not found")
        file = base.joinpath(*parts)
        if file.suffix.lower() not in kinds or not file.is_file() or base.resolve() not in file.resolve().parents:
            raise Refused(404, "not found")
        self.answer(200, file.read_bytes(), TYPES[file.suffix.lower()], **more)

    def program(self):
        """Changes when the screen changes, so that an open page knows it is old."""
        return "-".join(str(f.stat().st_mtime_ns) for f in sorted(APP.glob("*.*")))

    def post(self, path):
        if path == "/api/stop":
            self.throw_away(REQUEST_MAX)
            self.answer(200, {"stopped": True})
            return threading.Thread(target=self.server.shutdown).start()
        if m := re.fullmatch(r"/api/photo/(\d{1,9})", path):
            return self.photo(int(m[1]))
        if path not in ("/api/requests", "/api/photo"):
            self.throw_away(REQUEST_MAX)
            raise Refused(404, "not found")
        n = self.size()
        if n > REQUEST_MAX:
            self.throw_away(1 << 22)
            raise Refused(413, "too big")
        data = self.rfile.read(n)
        if len(data) != n:
            raise Refused(400, "cut short")
        if path == "/api/photo":
            return self.answer(200, {"id": self.ask_photo(data)})
        try:
            self.answer(200, {"id": inbox.add(self.server.project, json.loads(data))})
        except ValueError as e:
            raise Refused(400, str(e)) from None


    def ask_photo(self, data):
        """The open page takes the picture: here it only waits in line."""
        try:
            d = json.loads(data)
            ok = all(isinstance(d[k], str) and projects.ID.fullmatch(d[k]) for k in ("character", "movement")) and projects.VERSION.fullmatch(d["version"]) \
                and 0 < len(d["views"]) <= 7 and all(v in VIEWS for v in d["views"]) and 0 < len(d["times"]) <= 12 and all(type(t) in (int, float) and 0 <= t < 1e4 for t in d["times"])
        except (ValueError, KeyError, TypeError, RecursionError):
            ok = False
        if not ok:
            raise Refused(400, "bad picture order")
        with self.server.turn:
            i = len(self.server.photos) + 1
            self.server.photos[i] = {"id": i, **{k: d[k] for k in ("character", "movement", "version", "views", "times")}, "done": None, "error": None}
        return i

    def photo(self, i):
        n, job = self.size(), self.server.photos.get(i)
        if n > PHOTO_MAX or not job or job["done"]:
            self.throw_away(1 << 22)
            raise Refused(413 if n > PHOTO_MAX else 404, "not expected")
        data = self.rfile.read(n)
        if self.headers.get("Content-Type", "").startswith("text/plain"):
            job["error"], job["done"] = data.decode("utf-8", "replace")[:300], "failed"
        elif data[:3] == b"\xff\xd8\xff":
            folder = self.server.project / "requests" / "photos"
            folder.mkdir(parents=True, exist_ok=True)
            k = max((int(f.stem) for f in folder.glob("*.jpg") if f.stem.isdigit()), default=0) + 1
            (folder / f"{k:04}.jpg").write_bytes(data)
            job["done"] = str(folder / f"{k:04}.jpg")
        else:
            raise Refused(400, "not a picture")
        self.answer(200, {"ok": True})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows, reusing the address would let two programs answer on the same port
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def someone_there(port):
    with socket.socket() as s:
        s.settimeout(.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def open_on(folder, port):
    """A server ready on this port. OSError when the port is taken."""
    if port and someone_there(port):                # a program listening on every address does not always block ours
        raise OSError(f"port {port} is in use")
    s = Server(("127.0.0.1", port), Handler)
    s.project, s.photos, s.turn = Path(folder).resolve(), {}, threading.Lock()
    return s
