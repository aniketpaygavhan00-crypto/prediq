import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ml  # noqa: E402
import store  # noqa: E402
from app import app  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def _fake_upstash():
    """Minimal stand-in for the Upstash REST API: POST a JSON command array, get {"result": ...}."""
    data, seen = {}, []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            cmd = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((cmd[0], self.headers.get("Authorization")))
            if cmd[0] == "SET":
                data[cmd[1]] = cmd[2]; out = {"result": "OK"}
            else:
                out = {"result": data.get(cmd[1])}
            body = json.dumps(out).encode()
            self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, data, seen


def test_results_round_trip_through_redis(monkeypatch=None):
    import os
    srv, data, seen = _fake_upstash()
    os.environ["KV_REST_API_URL"] = f"http://127.0.0.1:{srv.server_port}"
    os.environ["KV_REST_API_TOKEN"] = "secret-token"
    try:
        assert store.using_redis()
        c = app.test_client()
        r = c.post("/analyze", data={"sheet": (open(SAMPLES / "sample_class_data.xlsx", "rb"), "a.xlsx")},
                   content_type="multipart/form-data")
        assert r.status_code == 302
        assert len(data) == 1 and next(iter(data)).startswith("sa:")
        base = r.headers["Location"]
        for suffix in ("", "/student/101", "/all.pdf", "/report.xlsx"):
            assert c.get(base + suffix).status_code == 200
        assert all(auth == "Bearer secret-token" for _, auth in seen)
    finally:
        srv.shutdown()
        os.environ.pop("KV_REST_API_URL"); os.environ.pop("KV_REST_API_TOKEN")


def test_model_still_works_when_disk_is_read_only():
    import tempfile
    ml._model, ml._tried = None, False
    original = ml.MODEL_PATH
    ml.MODEL_PATH = Path(tempfile.gettempdir()) / "no_such_dir_xyz" / "sub" / "m.joblib"
    ml.MODEL_PATH.parent.parent.mkdir(exist_ok=True)
    try:
        ml.MODEL_PATH.parent.parent.chmod(0o500)  # read-only; may be ignored when running as root
        assert ml.predict([[90, 90, 90, 90]]) is not None
    finally:
        ml.MODEL_PATH.parent.parent.chmod(0o700)
        ml.MODEL_PATH, ml._model, ml._tried = original, None, False
