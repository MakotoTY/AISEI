"""Run the factory: python -m factory.run --learner shin [--no-llm] [--record] [--fault] [--engine auto|synth|URL] [--pace 1.5]

--no-llm replays recorded agent runs (factory/fixtures/llm/); --record saves a live run there.
--fault plants one wrong accent (fallback demo when the live agent makes no mistake).
"""
from __future__ import annotations

import argparse
import os
import traceback
import urllib.request

from . import fix
from .common import RunLog, pace
from .stages import s01_spec, s02_design, s03_build, s04_test, s05_08

VOICEVOX = os.environ.get("VOICEVOX_URL", "http://127.0.0.1:50021")  # app or Docker, any local engine
MAX_FIXES = 3


def engine_version(url: str) -> str | None:
    try:
        with urllib.request.urlopen(f"{url}/version", timeout=1) as r:
            return r.read().decode("utf-8").strip('"\n ')
    except OSError:
        return None


def resolve_engine(engine: str) -> str:
    """auto: local VOICEVOX ENGINE if it answers, else the offline synth stand-in."""
    if engine != "auto":
        return engine
    return VOICEVOX if engine_version(VOICEVOX) else "synth"


def stage(log: RunLog, ctx: dict, sid: str, fn) -> dict:
    log.update(sid, status="running")
    pace(ctx)
    try:
        out = fn(ctx)
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        log.update(sid, status="failed", summary=f"{type(e).__name__}: {e}")
        raise
    status = out.pop("status", "done")
    keep = {k: v for k, v in out.items() if k in ("summary", "artifacts", "metrics", "checks", "url", "log")}
    log.update(sid, status=status, **keep)
    return out


def test_and_fix(log: RunLog, ctx: dict) -> bool:
    for attempt in range(MAX_FIXES + 1):
        log.update("04", status="running", summary="Re-testing" if attempt else "Testing")
        pace(ctx)
        out = s04_test.run(ctx)
        r = out["report"]
        detected = ([p["detail"] for p in r["consistency"]["problems"]] +
                    [f"model audio {m['surface']}: heard {m['estimated']}, Kanjium {m['expected']}"
                     for m in r["model_vs_kanjium"]["mismatches"]])
        failed_checks = [k for k, v in r["checks"].items() if not v]
        log.update("04", status="done" if r["pass"] else "failed", summary=out["summary"],
                   artifacts=out["artifacts"], metrics=out["metrics"], checks=r["checks"])
        if r["pass"]:
            log.iteration(stage="04", result="pass", metrics=out["metrics"], summary=out["summary"])
            return True
        if attempt == MAX_FIXES:
            log.iteration(stage="04", result="fail", metrics=out["metrics"], summary=out["summary"],
                          failed_checks=failed_checks, detected=detected, fix=None)
            return False
        pace(ctx)
        f = fix.run(r, ctx, attempt + 1)
        log.iteration(stage="04", result="fail", metrics=out["metrics"], summary=out["summary"],
                      failed_checks=failed_checks, detected=detected, fix=f["fix"], fix_by=f["by"], reverted=f["reverted"])
        if not f["changed"]:
            return False
    return False


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--learner", default="shin")
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--fault", action="store_true", help="plant one wrong accent (fallback demo)")
    ap.add_argument("--no-fault", action="store_true", help="no-op, kept for older callers")
    ap.add_argument("--record", action="store_true", help="save live agent responses as fixtures")
    ap.add_argument("--engine", default="auto")
    ap.add_argument("--speaker", type=int, default=30)
    ap.add_argument("--pace", type=float, default=0.0, help="seconds to pause per stage (for the demo screen)")
    a = ap.parse_args()

    engine = resolve_engine(a.engine)
    is_vv = engine.startswith("http")
    log = RunLog(a.learner, meta={"engine": f"voicevox {engine_version(engine) or ''}".strip() if is_vv else engine,
                                  "llm": not a.no_llm})
    ctx = {"learner": a.learner, "no_llm": a.no_llm, "engine": engine, "speaker": a.speaker,
           "fault": a.fault and not a.no_fault, "record": a.record, "pace": a.pace, "dir": log.dir, "log": log, "run_id": log.run_id}
    try:
        ctx["spec"] = stage(log, ctx, "01", s01_spec.run)["spec"]
        ctx["plan"] = stage(log, ctx, "02", s02_design.run)["plan"]
        stage(log, ctx, "03", s03_build.run)
        ok = test_and_fix(log, ctx)
        if not ok:
            log.finish("failed")
            raise SystemExit("04 failed after fixes; see test_report.json")
        stage(log, ctx, "05", s05_08.review)
        stage(log, ctx, "06", s05_08.deploy)
        stage(log, ctx, "07", s05_08.operate)
        stage(log, ctx, "08", s05_08.maintain)
        log.finish("done")
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001
        log.finish("failed")
        raise
    print(f"run {log.run_id}: {log.data['status']} -> {log.dir / 'run.json'}")


if __name__ == "__main__":
    main()
