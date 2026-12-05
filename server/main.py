"""AISEI app server (SPEC §7.2).

Run from the repo root:  uvicorn server.main:app --port 8000

Learner recordings are written to a temp file only for scoring, deleted right
after, and never sent to any external host.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[1]
GENERATED = ROOT / "app" / "public" / "generated"
SAMPLE_ITEMS = ROOT / "app" / "sample" / "items.json"
DIST = ROOT / "app" / "dist"
RUNS = ROOT / "factory" / "runs"
FACTORY_UI = ROOT / "factory" / "ui" / "index.html"
SKILL = os.environ.get("AISEI_SKILL", "ja-pitch-accent")
JUDGE = ROOT / "skills" / SKILL / "scripts" / "judge.py"
JUDGE_TIMEOUT_S = 60
MAX_AUDIO_BYTES = 10 * 1024 * 1024

app = FastAPI(title="AISEI", version="0.1.0")
_factory_proc: subprocess.Popen | None = None


def _err(status: int, code: str, message: str = "") -> JSONResponse:
    return JSONResponse({"ok": False, "error": {"code": code, "message": message or code}}, status_code=status)


def _read_json(path: Path):
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def _items_path() -> Path:
    gen = GENERATED / "items.json"
    return gen if gen.is_file() else SAMPLE_ITEMS


def load_items() -> list[dict]:
    return _read_json(_items_path())


def _safe_file(base: Path, rel: str) -> Path:
    """Resolve rel under base; 404 on traversal or missing file."""
    path = (base / rel).resolve()
    if not path.is_relative_to(base.resolve()) or not path.is_file():
        raise HTTPException(404)
    return path


# ---- API ----

@app.get("/api/health")
def health() -> dict:
    return {
        "ok": True,
        "items_source": _items_path().relative_to(ROOT).as_posix(),
        "judge_available": JUDGE.is_file(),
        "ffmpeg": shutil.which("ffmpeg") is not None,
    }


@app.get("/api/items")
def items():
    return load_items()


def _is_wav(head: bytes) -> bool:
    return head[:4] == b"RIFF" and head[8:12] == b"WAVE"


def _to_wav(src: Path, tmpdir: Path) -> Path:
    """Return a WAV path for src; converts with ffmpeg when it is not already WAV."""
    with src.open("rb") as f:
        if _is_wav(f.read(12)):
            return src
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise HTTPException(415, "send WAV audio (ffmpeg is not installed on the server)")
    dst = tmpdir / "audio16k.wav"
    r = subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(src), "-ar", "16000", "-ac", "1", str(dst)],
                       capture_output=True, timeout=JUDGE_TIMEOUT_S)
    if r.returncode != 0:
        raise HTTPException(400, "could not decode audio")
    return dst


def run_judge(wav: Path, item: dict) -> tuple[dict, int]:
    """judge.py with pydomino alignment; if it crashes natively (pydomino segfaults on some
    Windows builds), retry with the uniform mora split from SPEC §4.5 step 8."""
    out, code = _run_judge_once(wav, item, None)
    if out.get("error", {}).get("code") == "judge_crashed":
        out, code = _run_judge_once(wav, item, {"no_align": True})
    return out, code


def _run_judge_once(wav: Path, item: dict, params: dict | None) -> tuple[dict, int]:
    """Call the skill's judge.py with the §2.3 stdin/stdout contract."""
    inp = {"audio": str(wav), "reading": item["reading"], "expected_accent": item["accent"], "carrier": "ガ",
           "params": params}
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, str(JUDGE)], input=json.dumps(inp, ensure_ascii=False).encode("utf-8"),
                       capture_output=True, cwd=ROOT, env=env, timeout=JUDGE_TIMEOUT_S)
    try:
        return json.loads(r.stdout.decode("utf-8")), r.returncode
    except (UnicodeDecodeError, json.JSONDecodeError):
        tail = r.stderr.decode("utf-8", "replace")[-500:]
        return {"ok": False, "error": {"code": "judge_crashed", "message": tail}}, 1


@app.post("/api/judge")
async def judge(item_id: str = Form(...), audio: UploadFile = File(...)):
    item = next((it for it in load_items() if it["id"] == item_id), None)
    if item is None:
        return _err(404, "unknown_item", item_id)
    if not JUDGE.is_file():
        return _err(503, "judge_unavailable", f"skills/{SKILL}/scripts/judge.py not found")
    data = await audio.read(MAX_AUDIO_BYTES + 1)
    if not data:
        return _err(400, "empty_audio")
    if len(data) > MAX_AUDIO_BYTES:
        return _err(413, "audio_too_large")
    with tempfile.TemporaryDirectory(prefix="aisei-") as td:  # deleted on exit, even on error
        tmpdir = Path(td)
        src = tmpdir / "upload.bin"
        src.write_bytes(data)
        del data
        try:
            wav = _to_wav(src, tmpdir)
            out, code = run_judge(wav, item)
        except HTTPException as e:
            return _err(e.status_code, "bad_audio", str(e.detail))
        except subprocess.TimeoutExpired:
            return _err(504, "judge_timeout")
    return JSONResponse(out, status_code=200 if code == 0 else 500)


@app.get("/api/factory/run")
def factory_run():
    latest = RUNS / "latest.json"
    if not latest.is_file():
        return _err(404, "no_run", "factory has not run yet")
    return FileResponse(latest, media_type="application/json", headers={"Cache-Control": "no-store"})


@app.post("/api/factory/start")
def factory_start(learner: str = "shin", pace: str = "1.2", llm: str = "0", fault: str = "1"):
    global _factory_proc
    if _factory_proc and _factory_proc.poll() is None:
        return _err(409, "busy")
    if not (ROOT / "factory" / "run.py").is_file():
        return _err(503, "factory_unavailable")
    cmd = [sys.executable, "-m", "factory.run", "--learner", learner, "--pace", pace]
    if llm != "1":
        cmd.append("--no-llm")
    if fault == "0":
        cmd.append("--no-fault")
    _factory_proc = subprocess.Popen(cmd, cwd=ROOT)
    return {"ok": True, "cmd": " ".join(cmd[1:])}


# ---- files for the /factory screen (factory/ui/index.html, owned by the factory side) ----

@app.get("/runs/{rel:path}")
def run_artifact(rel: str):
    return FileResponse(_safe_file(RUNS, rel), headers={"Cache-Control": "no-store"})


@app.get("/generated/{rel:path}")
def generated(rel: str):
    return FileResponse(_safe_file(GENERATED, rel), headers={"Cache-Control": "no-store"})


@app.get("/factory")
def factory_screen():
    if not FACTORY_UI.is_file():
        raise HTTPException(404, "factory/ui/index.html not found")
    return FileResponse(FACTORY_UI, headers={"Cache-Control": "no-store"})


# ---- built front end (must be mounted last) ----
if DIST.is_dir():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="app")
