"""Serve the /factory screen without the app: python -m factory.serve [--port 8100]

GET  /, /factory            -> factory/ui/index.html
GET  /api/factory/run       -> factory/runs/latest.json
GET  /runs/<run_id>/<file>  -> run artifacts (json)
GET  /generated/<path>      -> app/public/generated
POST /api/factory/start     -> launch `python -m factory.run` in the background
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import subprocess
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .common import FACTORY, GENERATED, ROOT, RUNS

UI = FACTORY / "ui"
_proc: subprocess.Popen | None = None


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *a):  # quiet
        pass

    def _file(self, path: Path) -> None:
        try:
            path = path.resolve()
            if not path.is_file() or not path.is_relative_to(ROOT):
                raise FileNotFoundError
            data = path.read_bytes()
        except (FileNotFoundError, ValueError):
            self.send_error(404)
            return
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype == "application/json":
            ctype += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _json(self, obj, code: int = 200) -> None:
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):  # noqa: N802
        p = urlparse(self.path).path
        if p in ("/", "/factory", "/factory/"):
            return self._file(UI / "index.html")
        if p == "/api/factory/run":
            return self._file(RUNS / "latest.json")
        if p.startswith("/runs/"):
            return self._file(RUNS / p[len("/runs/"):])
        if p.startswith("/generated/"):
            return self._file(GENERATED / p[len("/generated/"):])
        if p.startswith("/ui/"):
            return self._file(UI / p[len("/ui/"):])
        self.send_error(404)

    def do_POST(self):  # noqa: N802
        global _proc
        u = urlparse(self.path)
        if u.path != "/api/factory/start":
            return self.send_error(404)
        if _proc and _proc.poll() is None:
            return self._json({"ok": False, "error": {"code": "busy"}}, 409)
        q = parse_qs(u.query)
        cmd = [sys.executable, "-m", "factory.run", "--learner", q.get("learner", ["shin"])[0],
               "--pace", q.get("pace", ["1.2"])[0]]
        if q.get("llm", ["0"])[0] != "1":
            cmd.append("--no-llm")
        if q.get("fault", ["1"])[0] == "0":
            cmd.append("--no-fault")
        _proc = subprocess.Popen(cmd, cwd=ROOT)
        return self._json({"ok": True, "cmd": " ".join(cmd[1:])})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8100)
    a = ap.parse_args()
    print(f"factory screen: http://localhost:{a.port}/factory")
    ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
