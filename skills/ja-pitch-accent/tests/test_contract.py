"""Script I/O conventions (SPEC §2.3) and known values (SPEC §3, §4.2). Run: python -m pytest skills/ja-pitch-accent/tests"""
import json
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
SYNTH = {"no_align": True, "core_window_center": 0.5}  # pure tones: uniform split, centred window


def call(name, inp):
    p = subprocess.run([sys.executable, str(SCRIPTS / f"{name}.py")], input=json.dumps(inp).encode(),
                       capture_output=True)
    out = json.loads(p.stdout)
    assert p.returncode == (0 if out["ok"] else 1)
    return out


def test_seed_matches_kanjium():
    assert call("lookup", {"mode": "verify_seed"})["valid"]


def test_display_examples():
    want = {("アメ", 1): "ア]メガ", ("アメ", 0): "ア[メガ", ("ハシ", 1): "ハ]シガ", ("ハシ", 2): "ハ[シ]ガ", ("ハシ", 0): "ハ[シガ"}
    for (r, a), b in want.items():
        assert call("display", {"reading": r, "accent": a})["bracket"] == b
    assert call("display", {"reading": "ハシ", "accent": 2})["hl"] == "LHL"
    assert call("display", {"reading": "アメ", "accent": 0})["aquestalk"] == "アメガ'"


def test_errors_follow_contract():
    out = call("lookup", {"mode": "nope"})
    assert out["ok"] is False and out["error"]["code"] == "not_supported"
    assert call("display", {})["error"]["code"] == "bad_input"


def test_synth_render_and_judge(tmp_path):
    for a in (0, 1, 2):
        wav = tmp_path / f"h{a}.wav"
        call("render", {"reading": "ハシ", "accent": a, "engine": "synth", "out": str(wav)})
        assert call("judge", {"audio": str(wav), "reading": "ハシ", "expected_accent": a, "params": SYNTH})["pass"]
        other = (a + 1) % 3
        assert not call("judge", {"audio": str(wav), "reading": "ハシ", "expected_accent": other,
                                 "params": SYNTH})["pass"]
