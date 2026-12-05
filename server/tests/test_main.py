import json
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server import main

WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 24  # header is enough for the fake judge

FAKE_JUDGE = """
import json, sys
from pathlib import Path
inp = json.loads(sys.stdin.buffer.read().decode("utf-8"))
Path(sys.argv[0]).with_name("seen.json").write_text(json.dumps(inp), encoding="utf-8")
ok = inp["expected_accent"] == 2
print(json.dumps({"ok": True, "pass": ok, "expected_accent": inp["expected_accent"], "estimated_accent": 2}))
"""


@pytest.fixture
def client():
    return TestClient(main.app)


@pytest.fixture
def fake_judge(tmp_path, monkeypatch):
    p = tmp_path / "judge.py"
    p.write_text(FAKE_JUDGE, encoding="utf-8")
    monkeypatch.setattr(main, "JUDGE", p)
    return p


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["ok"] is True


def test_items_match_item_contract(client):
    items = client.get("/api/items").json()
    assert items
    for it in items:
        assert set(it) == {"id", "surface", "reading", "accent", "moras", "type"}


def test_judge_passes_item_to_skill_and_deletes_recording(client, fake_judge):
    before = set(Path(tempfile.gettempdir()).glob("aisei-*"))
    r = client.post("/api/judge", data={"item_id": "hashi-2"}, files={"audio": ("a.wav", WAV, "audio/wav")})
    assert r.status_code == 200
    assert r.json()["pass"] is True
    seen = json.loads(fake_judge.with_name("seen.json").read_text(encoding="utf-8"))
    assert (seen["reading"], seen["expected_accent"]) == ("ハシ", 2)
    assert not Path(seen["audio"]).exists()
    assert set(Path(tempfile.gettempdir()).glob("aisei-*")) == before


CRASHY_JUDGE = """
import json, os, sys
inp = json.loads(sys.stdin.buffer.read().decode("utf-8"))
if not (inp.get("params") or {}).get("no_align"):
    os._exit(139)  # like the native pydomino crash: no JSON on stdout
print(json.dumps({"ok": True, "pass": True, "estimated_accent": 2, "alignment": "uniform"}))
"""


def test_judge_retries_uniform_when_aligner_crashes(client, tmp_path, monkeypatch):
    p = tmp_path / "judge.py"
    p.write_text(CRASHY_JUDGE, encoding="utf-8")
    monkeypatch.setattr(main, "JUDGE", p)
    r = client.post("/api/judge", data={"item_id": "hashi-2"}, files={"audio": ("a.wav", WAV, "audio/wav")})
    assert r.status_code == 200 and r.json()["alignment"] == "uniform"


def test_judge_unknown_item(client, fake_judge):
    r = client.post("/api/judge", data={"item_id": "nope-9"}, files={"audio": ("a.wav", WAV, "audio/wav")})
    assert r.status_code == 404 and r.json()["error"]["code"] == "unknown_item"


def test_judge_rejects_non_wav_without_ffmpeg(client, fake_judge, monkeypatch):
    monkeypatch.setattr(main.shutil, "which", lambda _: None)
    r = client.post("/api/judge", data={"item_id": "hashi-2"}, files={"audio": ("a.webm", b"\x1aE\xdf\xa3xx", "audio/webm")})
    assert r.status_code == 415 and r.json()["error"]["code"] == "bad_audio"


def test_judge_unavailable_without_skill(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "JUDGE", tmp_path / "missing.py")
    r = client.post("/api/judge", data={"item_id": "hashi-2"}, files={"audio": ("a.wav", WAV, "audio/wav")})
    assert r.status_code == 503


def test_factory_run_missing(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "RUNS", tmp_path)
    assert client.get("/api/factory/run").status_code == 404


def test_factory_run_and_artifacts(client, monkeypatch, tmp_path):
    (tmp_path / "r1").mkdir()
    (tmp_path / "latest.json").write_text('{"run_id":"r1","stages":[]}', encoding="utf-8")
    (tmp_path / "r1" / "spec.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(main, "RUNS", tmp_path)
    assert client.get("/api/factory/run").json()["run_id"] == "r1"
    assert client.get("/runs/r1/spec.json").status_code == 200
    assert client.get("/runs/../pyproject.toml").status_code == 404
