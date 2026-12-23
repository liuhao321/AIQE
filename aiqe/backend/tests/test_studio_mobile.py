"""Exercise Android W3C commands against an isolated protocol stub without a physical phone."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from app.modules.studio.engine import execute


def test_android_worker():
    commands = []

    class AppiumStub(BaseHTTPRequestHandler):
        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            commands.append((self.path, data))
            result = None
            if self.path == "/session":
                result = dict(sessionId="demo")
            elif self.path.endswith("/element"):
                result = {"element-6066-11e4-a52e-4f735466cecf": "demo-element"}
            self.answer(result)

        def do_GET(self):
            commands.append((self.path, None))
            self.answer("车辆已保存")

        def do_DELETE(self):
            commands.append((self.path, "delete"))
            self.answer(None)

        def answer(self, value):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(dict(value=value)).encode())

    with ThreadingHTTPServer(("127.0.0.1", 0), AppiumStub) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            plan = dict(
                timeout=3,
                browsers=["-"],
                retries=0,
                rows=[{"name": "Demo"}],
                steps=[
                    dict(action="type", target="carName", value="{{name}}"),
                    dict(action="tap", target="~Save"),
                    dict(action="appText", target="message", value="已保存"),
                ],
            )
            device = dict(url=f"http://127.0.0.1:{server.server_port}", udid="stub-device")
            result = execute(plan, {}, device)
            assert result[0]["passed"], result
            assert commands[0][1]["capabilities"]["alwaysMatch"]["appium:udid"] == "stub-device"
            assert ("/session/demo/element/demo-element/value", {"text": "Demo"}) in commands
            assert ("/session/demo/element", {"using": "accessibility id", "value": "Save"}) in commands
            assert commands[-1] == ("/session/demo", "delete")
        finally:
            server.shutdown()
            thread.join()
