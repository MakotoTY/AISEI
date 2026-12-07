"""Runtime service of the pitch-minimal-pair module: POST judge (multipart item_id + WAV audio).

Mounted by server/apps.py under /api/m/ja-pitch-accent/pitch-minimal-pair. The recording is written to a
temp dir only for scoring, deleted right after, and never sent to any external host.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import JSONResponse

ROOT = Path(__file__).resolve().parents[4]
JUDGE = ROOT / "skills" / "ja-pitch-accent" / "scripts" / "judge.py"
CONTENT = Path("content") / "pitch-minimal-pair" / "content.json"
TIMEOUT_S = 60
MAX_AUDIO_BYTES = 10 * 1024 * 1024


def _err(status: int, code: str, message: str = "") -> JSONResponse:
    return JSONResponse({"ok": False, "error": {"code": code, "message": message or code}}, status_code=status)


def _judge_once(wav: Path, item: dict, carrier: str, params: dict | None) -> tuple[dict, int]:
    inp = {"audio": str(wav), "reading": item["reading"], "expected_accent": item["accent"],
           "carrier": carrier, "params": params}
    r = subprocess.run([sys.executable, str(JUDGE)], input=json.dumps(inp, ensure_ascii=False).encode("utf-8"),
                       capture_output=True, cwd=ROOT, env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                       timeout=TIMEOUT_S)
    try:
        return json.loads(r.stdout.decode("utf-8")), r.returncode
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {"ok": False, "error": {"code": "judge_crashed",
                                       "message": r.stderr.decode("utf-8", "replace")[-500:]}}, 1


def router(app_dir: Path) -> APIRouter:
    content_path = Path(app_dir) / "public" / CONTENT
    api = APIRouter()

    @api.post("/judge")
    async def judge(item_id: str = Form(...), audio: UploadFile = File(...)):
        content = json.loads(content_path.read_text(encoding="utf-8"))
        item = next((it for it in content["items"] if it["id"] == item_id), None)
        if item is None:
            return _err(404, "unknown_item", item_id)
        data = await audio.read(MAX_AUDIO_BYTES + 1)
        if not data:
            return _err(400, "empty_audio")
        if len(data) > MAX_AUDIO_BYTES:
            return _err(413, "audio_too_large")
        if not (data[:4] == b"RIFF" and data[8:12] == b"WAVE"):
            return _err(415, "bad_audio", "send 16 kHz mono WAV")
        with tempfile.TemporaryDirectory(prefix="aisei-") as td:  # deleted on exit, even on error
            wav = Path(td) / "rec.wav"
            wav.write_bytes(data)
            del data
            try:
                out, code = _judge_once(wav, item, content.get("carrier", "ガ"), None)
                if out.get("error", {}).get("code") == "judge_crashed":  # pydomino native crash: uniform split
                    out, code = _judge_once(wav, item, content.get("carrier", "ガ"), {"no_align": True})
            except subprocess.TimeoutExpired:
                return _err(504, "judge_timeout")
        return JSONResponse(out, status_code=200 if code == 0 else 500)

    return api
