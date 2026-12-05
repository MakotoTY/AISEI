import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

SCRIPT = textwrap.dedent("""
    import sys
    sys.path.insert(0, {root!r})
    from senseicore.contract import SkillError, run

    def main(inp):
        if inp.get("mode") == "fail":
            raise SkillError("not_supported")
        if inp.get("mode") == "crash":
            raise ValueError("boom")
        return {{"ok": True, "echo": inp.get("text")}}

    run(main)
""")


@pytest.fixture
def script(tmp_path):
    p = tmp_path / "s.py"
    p.write_text(SCRIPT.format(root=str(ROOT)), encoding="utf-8")
    return p


def call(script, stdin: bytes):
    r = subprocess.run([sys.executable, str(script)], input=stdin, capture_output=True)
    return json.loads(r.stdout.decode("utf-8")), r.returncode


def test_success_roundtrips_japanese(script):
    out, code = call(script, json.dumps({"text": "橋"}, ensure_ascii=False).encode("utf-8"))
    assert (out, code) == ({"ok": True, "echo": "橋"}, 0)


def test_skill_error(script):
    out, code = call(script, b'{"mode":"fail"}')
    assert code == 1 and out["ok"] is False and out["error"]["code"] == "not_supported"


def test_unexpected_exception_is_internal(script):
    out, code = call(script, b'{"mode":"crash"}')
    assert code == 1 and out["error"]["code"] == "internal" and "boom" in out["error"]["message"]


def test_bad_json(script):
    out, code = call(script, b"{not json")
    assert code == 1 and out["error"]["code"] == "bad_input"


def test_empty_stdin_is_empty_object(script):
    out, code = call(script, b"")
    assert (out, code) == ({"ok": True, "echo": None}, 0)
