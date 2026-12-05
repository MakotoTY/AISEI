"""LLM calls via `claude -p`. With --no-llm (or on any failure) fixed outputs from fixtures/llm/ are used."""
from __future__ import annotations

import json
import re
import shutil
import subprocess

from .common import FIXTURES, ROOT, read_json


def fixture(name: str) -> dict:
    return read_json(FIXTURES / "llm" / f"{name}.json")


def ask_json(name: str, prompt: str, no_llm: bool, timeout: int = 120) -> tuple[dict, str]:
    """Return (json, source) where source is "llm" or "fixture"."""
    if no_llm or not shutil.which("claude"):
        return fixture(name), "fixture"
    try:
        p = subprocess.run(["claude", "-p", prompt + "\n\nReply with one JSON object only."],
                           capture_output=True, timeout=timeout, cwd=ROOT)
        text = p.stdout.decode("utf-8", "replace")
        m = re.search(r"\{.*\}", text, re.S)
        if p.returncode == 0 and m:
            return json.loads(m.group(0)), "llm"
    except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError):
        pass
    return fixture(name), "fixture"
