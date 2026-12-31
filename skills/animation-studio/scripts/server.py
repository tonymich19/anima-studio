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


class Refused(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


def identity(folder):
    return hashlib.sha256(os.path.normcase(str(Path(folder).resolve())).encode("utf-8", "surrogatepass")).hexdigest()


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version = "animation-studio", ""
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
            return self.answer(200, {**projects.state(home), "requests": inbox.all_requests(home), "program": self.program(), "project": identity(home)[:16]})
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
        if path != "/api/requests":
            self.throw_away(REQUEST_MAX)
            raise Refused(404, "not found")
        n = self.size()
        if n > REQUEST_MAX:
            self.throw_away(1 << 22)
            raise Refused(413, "too big")
        data = self.rfile.read(n)
        if len(data) != n:
            raise Refused(400, "cut short")
        try:
            self.answer(200, {"id": inbox.add(self.server.project, json.loads(data))})
        except ValueError as e:
            raise Refused(400, str(e)) from None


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
    s.project = Path(folder).resolve()
    return s
