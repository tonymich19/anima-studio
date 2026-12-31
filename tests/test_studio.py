"""Project folder, port and server.  python -m unittest discover -s tests"""
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
SKILL = Path(__file__).resolve().parents[1] / "skills" / "anima-studio"
sys.path.insert(0, str(SKILL / "scripts"))
import glb
import inbox
import project
import server


class Temp(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name) / "Été ação project"


class Project(Temp):
    def test_new_project_has_the_dummy_and_the_run(self):
        self.assertTrue(project.create(self.dir))
        for d in ("originals", "characters", "movements", "game", "requests"):
            self.assertTrue((self.dir / d).is_dir(), d)
        s = project.state(self.dir)
        self.assertEqual(s["name"], self.dir.name)
        self.assertEqual([(c["id"], c["name"]) for c in s["characters"]], [("dummy", "Dummy")])
        self.assertEqual(s["movements"], [{"id": "run", "label": "Run", "versions": [{"id": "v001", "files": {"dummy": "movements/run/v001.glb"}}]}])
        self.assertEqual(s["waiting"], [])
        self.assertEqual((self.dir / "characters/dummy/model.glb").read_bytes(), (SKILL / "starter/dummy.glb").read_bytes())

    def test_opening_again_changes_nothing(self):
        project.create(self.dir)
        (self.dir / "characters/dummy/character.json").write_text('{"name": "Mine", "model": "model.glb", "standard": true}', "utf-8")
        shutil.rmtree(self.dir / "movements/run")
        self.assertFalse(project.create(self.dir))
        s = project.state(self.dir)
        self.assertEqual((s["characters"][0]["name"], s["movements"]), ("Mine", []))

    def test_folder_with_other_things_is_refused_and_untouched(self):
        self.dir.mkdir()
        (self.dir / "taxes.txt").write_text("keep")
        with self.assertRaisesRegex(ValueError, "already has files"):
            project.create(self.dir)
        self.assertEqual([p.name for p in self.dir.iterdir()], ["taxes.txt"])

    def test_a_file_or_the_skill_itself_is_refused(self):
        with self.assertRaisesRegex(ValueError, "skill folder"):
            project.create(SKILL / "my-project")
        self.assertFalse((SKILL / "my-project").exists())
        self.dir.parent.joinpath("file").write_text("x")
        with self.assertRaisesRegex(ValueError, "is a file"):
            project.create(self.dir.parent / "file")

    def test_original_waits_until_a_character_uses_it(self):
        project.create(self.dir)
        for n in ("hero.glb", "Búho.GLB", "old.fbx", "notes.txt", "refs/side.glb"):
            (self.dir / "originals" / n).parent.mkdir(exist_ok=True)
            (self.dir / "originals" / n).write_bytes(b"x")
        self.assertEqual(project.state(self.dir)["waiting"], ["Búho.GLB", "hero.glb", "old.fbx", "refs/side.glb"])
        self.character("hero", original="hero.glb")
        self.assertEqual(project.state(self.dir)["waiting"], ["Búho.GLB", "old.fbx", "refs/side.glb"])

    def character(self, id, **more):
        p = self.dir / "characters" / id
        (p / "moves").mkdir(parents=True)
        shutil.copy(SKILL / "starter/dummy.glb", p / "model.glb")
        (p / "character.json").write_text(json.dumps({"name": id.title(), "model": "model.glb", **more}), "utf-8")
        return p

    def test_other_characters_only_get_their_own_copies_of_a_movement(self):
        project.create(self.dir)
        p = self.character("hero")
        shutil.copy(self.dir / "movements/run/v001.glb", self.dir / "movements/run/v002.glb")
        shutil.copy(self.dir / "movements/run/v001.glb", p / "moves/run-v002.glb")
        v = project.state(self.dir)["movements"][0]["versions"]
        v[1]["files"]["hero"] = v[1]["files"]["hero"].split("?")[0]
        self.assertEqual(v, [{"id": "v001", "files": {"dummy": "movements/run/v001.glb"}},
                             {"id": "v002", "files": {"dummy": "movements/run/v002.glb", "hero": "characters/hero/moves/run-v002.glb"}}])

    def test_broken_files_do_not_hide_the_rest(self):
        project.create(self.dir)
        (self.dir / "movements/run/v002.glb").write_bytes((self.dir / "movements/run/v001.glb").read_bytes()[:900])
        (self.dir / "movements/jump").mkdir()
        (self.dir / "movements/jump/v001.glb").write_bytes(b"")
        (self.dir / "characters/bad").mkdir()
        (self.dir / "characters/bad/character.json").write_text("{", "utf-8")
        (self.dir / "characters/worse").mkdir()
        (self.dir / "characters/worse/character.json").write_text("[1]", "utf-8")
        s = project.state(self.dir)
        self.assertEqual([c["id"] for c in s["characters"]], ["dummy"])
        self.assertEqual([(m["id"], [v["id"] for v in m["versions"]]) for m in s["movements"]], [("run", ["v001"])])
        self.assertEqual(sorted(s["broken"]), ["characters/bad/character.json", "characters/worse/character.json", "movements/jump/v001.glb", "movements/run/v002.glb"])

    def test_the_model_must_be_beside_its_character(self):
        project.create(self.dir)
        shutil.copy(SKILL / "starter/dummy.glb", self.dir / "originals/x.glb")
        for i, m in enumerate(("../../originals/x.glb", "..\\..\\originals\\x.glb", str(self.dir / "originals/x.glb"), "//127.0.0.1/share/x.glb", "model.glb:x", "..", "model.txt")):
            self.character(f"c{i}", model=m)
        self.character("fine")
        self.assertEqual([c["id"] for c in project.state(self.dir)["characters"]], ["dummy", "fine"])


    def test_pictures_without_times_cover_the_whole_movement(self):
        import photo
        project.create(self.dir)
        times = photo.spread(self.dir, "run", "v001")
        self.assertEqual((times[0], len(times)), (0, 7))
        self.assertAlmostEqual(times[-1], 40 / 60, places=3)

    def test_pictures_of_poses_show_every_pose_once(self):
        import move
        import photo
        project.create(self.dir)
        arm = lambda x: {"upper": [.3, -1, x], "fore": [.2, -1, .3 + x]}
        recipe = {"name": "Poses", "duration": 3, "keys": [{"t": i / 4, "right_arm": arm(i / 30)} for i in range(13)]}
        made = move.publish(self.dir, recipe, poses=True)
        self.assertEqual(photo.spread(self.dir, made["movement"], made["version"]), [i + .5 for i in range(13)])


class WithServer(Temp):
    def setUp(self):
        super().setUp()
        project.create(self.dir)
        self.s = server.open_on(self.dir, 0)
        self.port = self.s.server_address[1]
        t = threading.Thread(target=self.s.serve_forever, kwargs={"poll_interval": .02})
        t.start()
        self.addCleanup(t.join)
        self.addCleanup(self.s.server_close)
        self.addCleanup(self.s.shutdown)

    def ask(self, method, path, body=None, **head):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        head = {"Host": f"127.0.0.1:{self.port}", **({"Origin": f"http://127.0.0.1:{self.port}"} if method == "POST" else {}), **head}
        c.request(method, path, body, {k: v for k, v in head.items() if v is not None})
        r = c.getresponse()
        data = r.read()
        c.close()
        return r, data


class Server(WithServer):
    def test_only_this_computer(self):
        self.assertEqual(self.s.server_address[0], "127.0.0.1")

    def test_page_and_project_files(self):
        r, d = self.ask("GET", "/")
        self.assertEqual(r.status, 200)
        self.assertIn(b"<!doctype html>", d.lower())
        for path, kind in (("/main.js", "text/javascript"), ("/vendor/build/three.module.js?x=1", "text/javascript"),
                           ("/project/movements/run/v001.glb", "model/gltf-binary"), ("/project/characters/dummy/model.glb", "model/gltf-binary")):
            r, d = self.ask("GET", path)
            self.assertEqual((r.status, r.getheader("Cache-Control")), (200, "no-store"), path)
            self.assertIn(kind, r.getheader("Content-Type"))

    def test_names_with_accents(self):
        p = self.dir / "characters" / "dummy" / "modelo ção.glb"
        p.write_bytes(b"abc")
        self.assertEqual(self.ask("GET", "/project/characters/dummy/modelo%20%C3%A7%C3%A3o.glb")[1], b"abc")

    def test_project_files_never_run_as_a_page(self):
        for n in ("page.html", "code.js", "look.css", "fake.svg"):
            (self.dir / "characters/dummy" / n).write_text("<script>1</script>")
            self.assertEqual(self.ask("GET", f"/project/characters/dummy/{n}")[0].status, 404, n)
        r, _ = self.ask("GET", "/project/characters/dummy/model.glb")
        self.assertIn("sandbox", r.getheader("Content-Security-Policy"))

    def test_never_leaves_the_folders(self):
        (self.dir.parent / "secret.json").write_text("secret")
        (self.dir / "notes.json").write_text("secret")
        for path in ("/project/../secret.json", "/project/%2e%2e/secret.json", "/project/characters/../../secret.json", "/project/characters/..%5c..%5csecret.json",
                     "/../scripts/server.py", "/project/characters//C:/Windows/win.ini", "/project/characters/a%00b", "/project", "/project/notes.json",
                     "/project/requests/requests.jsonl", "/project/originals/x.glb", "/SKILL.md"):
            r, d = self.ask("GET", path)
            self.assertEqual(r.status, 404, path)
            self.assertNotIn(b"secret", d)

    def test_other_sites_are_refused(self):
        for h in ("example.com", f"example.com:{self.port}", f"127.0.0.1:{self.port + 1}"):
            self.assertEqual(self.ask("GET", "/api/state", Host=h)[0].status, 403, h)
        for o in ("http://example.com", "null", None, f"https://127.0.0.1:{self.port}"):
            self.assertEqual(self.ask("POST", "/api/requests", b'{"text": "a"}', Origin=o)[0].status, 403, o)
        self.assertEqual(json.loads(self.ask("GET", "/api/state")[1])["requests"], [])

    def test_pictures_are_ordered_and_taken_by_the_page(self):
        order = {"character": "dummy", "movement": "run", "version": "v001", "views": ["front", "feet"], "times": [0, .2]}
        for bad in ({"version": "../v1"}, {"views": ["inside"]}, {"times": []}, {"times": ["a"]}, {"character": "../x"}, {"views": 3}):
            self.assertEqual(self.ask("POST", "/api/photo", json.dumps({**order, **bad}).encode())[0].status, 400, bad)
        r, d = self.ask("POST", "/api/photo", json.dumps(order).encode())
        i = json.loads(d)["id"]
        self.assertEqual(json.loads(self.ask("GET", "/api/state")[1])["photo"]["views"], ["front", "feet"])
        self.assertEqual(self.ask("POST", f"/api/photo/{i}", b"<html>")[0].status, 400)
        self.assertEqual(self.ask("POST", f"/api/photo/{i + 1}", b"\xff\xd8\xff")[0].status, 404)
        self.assertEqual(self.ask("POST", f"/api/photo/{i}", b"\xff\xd8\xffpicture")[0].status, 200)
        done = json.loads(self.ask("GET", f"/api/photo/{i}")[1])["done"]
        self.assertEqual(Path(done), (self.dir / "requests/photos/0001.jpg").resolve())
        self.assertEqual(Path(done).read_bytes(), b"\xff\xd8\xffpicture")
        self.assertEqual(self.ask("POST", f"/api/photo/{i}", b"\xff\xd8\xffagain")[0].status, 404)
        self.assertIsNone(json.loads(self.ask("GET", "/api/state")[1])["photo"])
        i = json.loads(self.ask("POST", "/api/photo", json.dumps(order).encode())[1])["id"]
        self.ask("POST", f"/api/photo/{i}", b"There is no such movement.", **{"Content-Type": "text/plain"})
        self.assertEqual(json.loads(self.ask("GET", f"/api/photo/{i}")[1]), {"done": "failed", "error": "There is no such movement."})

    def test_the_page_learns_that_the_studio_changed(self):
        a = json.loads(self.ask("GET", "/api/state")[1])
        self.assertEqual(a, json.loads(self.ask("GET", "/api/state")[1]))
        self.assertTrue(a["program"])


class Start(Temp):
    def start(self, *more):
        p = subprocess.Popen([sys.executable, "-B", str(SKILL / "scripts/studio.py"), "start", "--project", str(self.dir), *map(str, more)],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={**os.environ, "PYTHONIOENCODING": ""})
        def end():
            p.kill()
            p.communicate()
        self.addCleanup(end)
        line = p.stdout.readline()
        return p, json.loads(line) if line else p.stderr.read()

    def free(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]

    def test_creates_the_project_and_answers(self):
        port = self.free()
        _, d = self.start("--port", port)
        self.assertEqual((d["url"], d["created"], d["already_running"]), (f"http://127.0.0.1:{port}/", True, False))
        self.assertEqual(Path(d["project"]), self.dir.resolve())
        self.assertEqual(d["requests_already_there"], 0)
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.request("GET", "/api/state")
        self.assertEqual(json.loads(c.getresponse().read())["name"], self.dir.name)

    def test_busy_port_moves_to_another(self):
        for address in ("127.0.0.1", "0.0.0.0"):
            with self.subTest(address), socket.socket() as s:
                s.bind((address, 0))
                s.listen()
                busy = s.getsockname()[1]
                _, d = self.start("--port", busy)
                self.assertNotEqual(d["port"], busy)
                self.assertEqual(d["asked_port"], busy)
            self.dir = self.dir.with_name("Another")

    def test_second_start_finds_the_first(self):
        port = self.free()
        _, a = self.start("--port", port)
        p, b = self.start("--port", port)
        self.assertEqual((b["url"], b["already_running"]), (a["url"], True))
        self.assertEqual(p.wait(10), 0)
        p, c = self.start("--port", self.free())            # even when another port is asked
        self.assertEqual((c["url"], c["already_running"]), (a["url"], True))

    def test_says_when_requests_were_already_there(self):
        project.create(self.dir)
        inbox.add(self.dir, {"text": "from whoever had this folder before"})
        self.assertEqual(self.start("--port", self.free())[1]["requests_already_there"], 1)

    def test_two_projects_side_by_side(self):
        port = self.free()
        _, a = self.start("--port", port)
        self.dir = self.dir.with_name("Second")
        _, b = self.start("--port", port)
        self.assertNotEqual(a["port"], b["port"])
        self.assertFalse(b["already_running"])

    def test_stop(self):
        p, _ = self.start("--port", self.free())
        r = subprocess.run([sys.executable, "-B", str(SKILL / "scripts/studio.py"), "stop", "--project", str(self.dir)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.dir / ".studio.json").exists())      # over, not just asked to stop
        self.assertEqual(p.wait(10), 0)
        r = subprocess.run([sys.executable, "-B", str(SKILL / "scripts/studio.py"), "stop", "--project", str(self.dir)], capture_output=True, text=True)
        self.assertIn("not running", r.stdout)

    def test_a_refused_folder_says_why(self):
        self.dir.mkdir()
        (self.dir / "taxes.txt").write_text("keep")
        p, d = self.start("--port", self.free())
        self.assertIn(b"already has files", d)
        self.assertNotIn(b"Traceback", d)
        self.assertEqual(p.wait(10), 1)


class Glb(unittest.TestCase):
    def test_reads_the_text_part(self):
        g = glb.read_json(SKILL / "starter/run.glb")
        self.assertEqual((g["animations"][0]["name"], g["animations"][0]["extras"]["speed"]), ("Run", 4))
        self.assertNotIn("meshes", g)


if __name__ == "__main__":
    unittest.main()
