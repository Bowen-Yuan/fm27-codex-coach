"""Integration tests. A separate MCP build uses a disposable loopback fixture, never port 5120."""

from contextlib import ExitStack
import http.server
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

import coach_bridge as bridge
from coach_actions import Actions, identity


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, data):
        payload = bridge.encode(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        state = self.server.state
        values = {
            "status": dict(club="Test", gameDate="2030-01-01", isSaveLoaded=True, isGameRunning=True),
            "tactics": dict(
                slots=[dict(slot=1, isActive=True)], active=dict(mentalityKey=state["mentality"], lineup=[])
            ),
            "training": dict(players=[dict(playerId=1, intensity=dict(id=state["intensity"]))], weeks=[]),
            "matches/live": dict(
                clock=state["clock"],
                opponent="Rivals",
                players=[dict(playerId=state["player"])],
                bench=[dict(playerId=4)],
                tactic=dict(mentality="Balanced"),
            ),
        }
        self.respond(values[self.path.removeprefix("/api/v1/")])

    def do_POST(self):
        if self.headers.get("Transfer-Encoding") == "chunked":
            buf = bytearray()
            while (size := int(self.rfile.readline(), 16)) > 0:
                buf.extend(self.rfile.read(size))
                self.rfile.read(2)
            self.rfile.readline()
            body = json.loads(buf)
        else:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        action, query = self.path.split("?")
        state = self.server.state
        commit = query == "apply=true"
        if commit:
            state["writes"].append(action)
        status = ("Failed" if state["fail"] else "Done") if commit else "Planned"
        if action == "/api/v1/matches/live/changes":
            assert body["substitutions"] == [{"playerOff": 3, "playerOn": 4}]
            data = dict(
                opponent="Rivals",
                clock=state["clock"],
                steps=[
                    dict(action="Substitution", status=status, subject="Rivals", to="Sam", **{"from": "Joe"})
                ],
            )
            if commit:
                state["player"] = 4
        elif action == "/api/v1/training":
            assert body["players"][0]["intensity"] == 0
            change = {"from": {"id": 1, "name": "Normal"}, "to": {"id": 0, "name": "Half"}}
            if commit:
                state["intensity"] = 0
                change["done"] = True
            data = dict(players=[dict(playerId=1, name="Jo", intensity=change)], sessions=[])
        else:
            assert action == "/api/v1/tactics" and body["slot"] == 1
            data = dict(
                slot=1,
                steps=[
                    dict(
                        action="Mentality",
                        status=status,
                        to=body["mentality"],
                        **{"from": state["mentality"]},
                    )
                ],
            )
            if commit and not state["fail"]:
                state["mentality"] = body["mentality"]
        self.respond(dict(data, applied=commit))


class TestCoach(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        stack.callback(cls.server.server_close)
        port = cls.server.server_port
        assert port not in (5120, 5121)
        (bridge.ROOT / "logs").mkdir(exist_ok=True)
        path = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=bridge.ROOT / "logs")))
        src = bridge.ROOT / "FootballManagerMCP/src/McpServer"
        shutil.copytree(src, path / "server", ignore=shutil.ignore_patterns("bin", "obj"))
        program = path / "server/Program.cs"
        code = program.read_text("utf8")
        if code.count("http://localhost:5120") != 1:
            raise RuntimeError("Unexpected server URL. Tests aborted.")
        program.write_text(code.replace("http://localhost:5120", f"http://127.0.0.1:{port}"), "utf8")
        subprocess.run(
            [
                bridge.DOTNET,
                "publish",
                path / "server",
                "-o",
                path / "out",
                "-p:NuGetAudit=false",
                "--verbosity",
                "quiet",
            ],
            check=True,
            env=bridge.ENV,
            timeout=120,
        )
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        stack.callback(cls.server.shutdown)
        stack.enter_context(patch.object(bridge, "MCP", path / "out"))
        stack.enter_context(patch.object(bridge, "start_api", lambda: None))
        stack.enter_context(
            patch(
                "coach_actions.local_json",
                lambda url: bridge.local_json(f"http://127.0.0.1:{port}/api/v1/matches/live"),
            )
        )
        cls.mock_save = stack.enter_context(patch("coach_actions.session", return_value="Demo"))
        cls.game = bridge.Game()

        def stop():
            cls.game.close()
            if cls.game.pipe:
                cls.game.pipe.p.wait(5)

        stack.callback(stop)
        cls.game.connect()

    def setUp(self):
        self.mock_save.return_value = "Demo"
        self.server.state = dict(
            mentality="Defensive", clock="60:00", player=3, intensity=1, writes=[], fail=False
        )
        self.a = Actions(self.game)
        self.ctx = identity(self.game)

    def prep(self, kind="set_tactic"):
        args = {
            "set_tactic": dict(slot=1, mentality="Balanced"),
            "set_training": dict(players=[dict(playerId=1, intensity=0)]),
            "change_match": dict(substitutions=[dict(playerOff=3, playerOn=4)]),
        }[kind]
        self.a.dispatch("preview_" + kind, args, True, self.ctx)
        self.assertEqual(self.server.state["writes"], [])
        self.assertIsNotNone(self.a.pending)
        return self.a.pending

    def test_model_boundary(self):
        for allow in [True, False]:
            specs = self.game.specs(allow)
            self.assertEqual(len(specs), 33 if allow else 30)
            for spec in specs:
                self.assertNotIn("apply", spec["inputSchema"].get("properties", {}))
                self.assertNotIn("includeHidden", spec["inputSchema"].get("properties", {}))
        for tool, args, allow in [
            ("set_tactic", {}, True),
            ("preview_set_tactic", {"apply": True}, True),
            ("continue_game", {}, True),
            ("preview_set_training", {}, False),
            ("get_squad", {"includeHidden": True}, False),
        ]:
            with self.assertRaises(ValueError):
                self.a.dispatch(tool, args, allow, self.ctx)
        self.assertEqual(self.server.state["writes"], [])

    def test_tactic_once(self):
        p = self.prep()
        self.assertIn("平衡", p.summary())
        self.assertIn("已回读", self.a.execute(p, None))
        with self.assertRaises(ValueError):
            self.a.execute(p, None)
        self.assertEqual(len(self.server.state["writes"]), 1)

    def test_training(self):
        self.assertIn("已回读", self.a.execute(self.prep("set_training"), None))
        self.assertEqual(self.server.state["intensity"], 0)

    def test_match(self):
        asked = []

        def yes(text):
            asked.append(text)
            return True

        self.assertIn("已回读", self.a.execute(self.prep("change_match"), yes))
        self.assertIn("Rivals", asked[0])
        self.assertEqual(self.server.state["player"], 4)

    def test_match_reject(self):
        self.a.execute(self.prep("change_match"), lambda msg: False)
        self.assertEqual(self.server.state["writes"], [])

    def test_match_moved(self):
        plan = self.prep("change_match")
        self.server.state["clock"] = "60:10"
        with self.assertRaises(ValueError):
            self.a.execute(plan, lambda msg: True)
        self.assertEqual(self.server.state["writes"], [])

    def test_match_moved_during_confirmation(self):
        def late_yes(_):
            self.server.state["clock"] = "60:11"
            return True

        self.assertIn("未执行", self.a.execute(self.prep("change_match"), late_yes))
        self.assertEqual(self.server.state["writes"], [])

    def test_wrong_save(self):
        p = self.prep()
        self.mock_save.return_value = "different save"
        with self.assertRaises(ValueError):
            self.a.execute(p, None)
        self.assertEqual(self.server.state["writes"], [])

    def test_expiry(self):
        p = self.prep()
        with patch("coach_actions.time.monotonic", return_value=p.expires + 1):
            with self.assertRaises(ValueError):
                self.a.execute(p, None)
        self.assertEqual(self.server.state["writes"], [])

    def test_failure(self):
        p = self.prep()
        self.server.state["fail"] = True
        self.assertIn("未完成", self.a.execute(p, None))
        self.assertEqual(len(self.server.state["writes"]), 1)

    def test_window_confirm_and_history(self):
        # Exercise both modal confirmations against the isolated MCP fixture.
        import os

        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        import coach_ui as ui
        from PyQt5.QtTest import QTest

        app = ui.app_init()
        with tempfile.TemporaryDirectory() as folder, patch.object(ui, "DATA", Path(folder)), patch.object(
            ui.Window, "refresh", lambda w: None
        ):
            window = ui.Window()
            window.context = self.ctx
            window.load_history()
            window.mode(True)
            window.actions = self.a
            self.prep("change_match")
            replies = []

            def respond():
                modal = app.activeModalWidget()
                if isinstance(modal, ui.Review):
                    replies.append(modal.body.toPlainText())
                    modal.accept()

            timer = ui.QTimer()
            timer.timeout.connect(respond)
            timer.start(50)
            try:
                window.review()
                for _ in range(120):
                    QTest.qWait(50)
                    if not window.busy:
                        break
                self.assertEqual(len(replies), 2)
                self.assertEqual(self.server.state["player"], 4)
                self.assertFalse(window.busy)
                window.reset()
                window.load_history()
                self.assertIn("已回读", window.history[-1][1])
                self.assertIsNone(window.actions.pending)
            finally:
                timer.stop()
                window.close()


if __name__ == "__main__":
    unittest.main()
