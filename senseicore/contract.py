"""Common stdin/stdout JSON wrapper for skill scripts (SPEC §2.3).

A script only defines ``main(inp: dict) -> dict`` and ends with ``run(main)``:
- one JSON object on stdin, one JSON object on stdout, logs go to stderr
- success: ``{"ok": true, ...}``, exit 0
- failure: ``{"ok": false, "error": {"code", "message"}}``, exit 1
"""
from __future__ import annotations

import json
import sys
from typing import Callable, NoReturn


class SkillError(Exception):
    """Raise from main() to return a structured error."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code
        self.message = message or code


def error(code: str, message: str = "") -> dict:
    return {"ok": False, "error": {"code": code, "message": message or code}}


def call(main_fn: Callable[[dict], dict], inp: dict) -> tuple[dict, int]:
    """Run main_fn in-process and return (output, exit_code) without touching stdio."""
    try:
        out = main_fn(inp)
        if not isinstance(out, dict):
            raise TypeError(f"main() must return a dict, got {type(out).__name__}")
        code = 0 if out.get("ok", False) else 1
    except SkillError as e:
        out, code = error(e.code, e.message), 1
    except Exception as e:  # noqa: BLE001
        out, code = error("internal", f"{type(e).__name__}: {e}"), 1
    return out, code


def run(main_fn: Callable[[dict], dict]) -> NoReturn:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    try:
        raw = sys.stdin.buffer.read().decode("utf-8")
        inp = json.loads(raw) if raw.strip() else {}
        if not isinstance(inp, dict):
            raise SkillError("bad_input", "stdin must be one JSON object")
    except SkillError as e:
        out, code = error(e.code, e.message), 1
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        out, code = error("bad_input", f"invalid JSON on stdin: {e}"), 1
    else:
        out, code = call(main_fn, inp)
    sys.stdout.write(json.dumps(out, ensure_ascii=False))
    sys.stdout.write("\n")
    sys.stdout.flush()
    sys.exit(code)
