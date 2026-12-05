"""Shared helpers: paths, skill script calls, run.json log."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FACTORY = ROOT / "factory"
RUNS = FACTORY / "runs"
FIXTURES = FACTORY / "fixtures"
SKILLS = ROOT / "skills"
GENERATED = ROOT / "app" / "public" / "generated"
SKILL = "ja-pitch-accent"
# concurrent skill subprocesses; each judge loads parselmouth + pydomino, so keep this low on 16 GB machines
WORKERS = int(os.environ.get("AISEI_WORKERS", "2"))

STAGES = [
    ("01", "仕様", "Spec"),
    ("02", "設計", "Design"),
    ("03", "コード生成", "Build"),
    ("04", "テスト", "Test / QA"),
    ("05", "レビュー", "Review"),
    ("06", "デプロイ", "Deploy"),
    ("07", "運用", "Operate"),
    ("08", "保守", "Maintain"),
]


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def read_json(path: Path):
    with Path(path).open(encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, data, indent: int | None = 2) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=indent)
        f.write("\n")
    os.replace(tmp, path)


class SkillCallError(RuntimeError):
    def __init__(self, script: str, out: dict):
        err = out.get("error", {})
        super().__init__(f"{script}: {err.get('code')} {err.get('message', '')}")
        self.code = err.get("code")
        self.out = out


def skill(script: str, inp: dict, skill_name: str = SKILL, check: bool = True) -> dict:
    """Run skills/<skill>/scripts/<script>.py with JSON on stdin (SPEC §2.3)."""
    path = SKILLS / skill_name / "scripts" / f"{script}.py"
    p = subprocess.run([sys.executable, str(path)], input=json.dumps(inp, ensure_ascii=False).encode("utf-8"),
                       capture_output=True, cwd=ROOT)
    try:
        out = json.loads(p.stdout.decode("utf-8"))
    except json.JSONDecodeError:
        out = {"ok": False, "error": {"code": "bad_output", "message": p.stderr.decode("utf-8", "replace")[-500:]}}
    if check and not out.get("ok"):
        raise SkillCallError(script, out)
    return out


class RunLog:
    """Writes runs/<run_id>/run.json (SPEC §5) and mirrors it to runs/latest.json."""

    def __init__(self, learner: str, run_id: str | None = None, meta: dict | None = None):
        self.run_id = run_id or datetime.now().strftime("%Y-%m-%d-%H%M%S")
        self.dir = RUNS / self.run_id
        self.dir.mkdir(parents=True, exist_ok=True)
        self.data = {"run_id": self.run_id, "learner": learner, "started": now(), "status": "running",
                     **(meta or {}),
                     "stages": [{"id": i, "name": n, "label": en, "status": "pending"} for i, n, en in STAGES],
                     "iterations": []}
        self.save()

    def stage(self, sid: str) -> dict:
        return next(s for s in self.data["stages"] if s["id"] == sid)

    def update(self, sid: str, **kw) -> None:
        st = self.stage(sid)
        if kw.get("status") == "running":
            st.pop("ended", None)
            st.setdefault("started", now())
        if kw.get("status") in ("done", "failed", "skipped"):
            kw.setdefault("ended", now())
        st.update(kw)
        self.save()

    def iteration(self, **kw) -> None:
        self.data["iterations"].append({"n": len(self.data["iterations"]) + 1, "at": now(), **kw})
        self.save()

    def finish(self, status: str) -> None:
        self.data["status"] = status
        self.data["ended"] = now()
        self.save()

    def save(self) -> None:
        write_json(self.dir / "run.json", self.data)
        write_json(RUNS / "latest.json", self.data)


def pace(ctx: dict) -> None:
    if ctx.get("pace"):
        time.sleep(ctx["pace"])
