"""Run the v2 line: python -m factory.v2.run --learner shin [--no-llm] [--record] [--fault] [--code-fault] [--pace 1.5]

01 spec -> 02 design (architect agent picks modules, lays out screens) -> 03 build (content as in v1, then the build
agent writes the app code into apps/<app_id>/ from factory/scaffold) -> 04 test (build gate, wiring, privacy,
content contracts, domain verifiers) with a fix loop over code and content -> 05 review -> 06 deploy.
Recordings of agent replies go to factory/fixtures/llm/v2/ (--record) and replay with --no-llm.
--fault plants a wrong accent in the content, --code-fault a type error in the code (fallback demo).
"""
from __future__ import annotations

import argparse
import re
import traceback

from .. import fix
from ..common import RunLog, SKILLS, pace, read_json, write_json
from ..run import engine_version, resolve_engine, stage
from ..stages import s01_spec, s02_design, s03_build, s04_test
from . import codegen, codetest, design as v2design
from .content import pack_pitch

MAX_FIXES = 3


def manifest(ctx: dict, app_dir, design: dict, cat: list[dict]) -> dict:
    """public/content/app.json: modules and credits (from skill.json and the content's voice credits)."""
    refs = sorted({m["ref"] for s in design["screens"] for m in s["modules"]})
    credits = []
    content = read_json(app_dir / "public" / "content" / "pitch-minimal-pair" / "content.json")
    credits += [{"name": c, "text": "model voice"} for c in content["credits"] if c.startswith("VOICEVOX")]
    for skill in sorted({r.split("/")[0] for r in refs}):
        credits += read_json(SKILLS / skill / "skill.json").get("credits", [])
    m = {"app_id": ctx["app_id"], "run_id": ctx["run_id"], "modules": refs, "credits": credits}
    write_json(app_dir / "public" / "content" / "app.json", m)
    return m


def s02(ctx: dict) -> dict:
    plan = s02_design.run(ctx)
    ctx["plan"] = plan["plan"]
    d = v2design.run(ctx)
    ctx["design"] = d["design"]
    return {**d, "summary": f"{d['summary']}; content plan: {plan['summary']}",
            "artifacts": plan["artifacts"] + d["artifacts"]}


def plant_code_fault(app_dir) -> dict | None:
    """--code-fault only: pass a string to a boolean prop of the first module tag (a type error)."""
    for rel, text in codegen.generated_files(app_dir).items():
        m = re.search(r"""<MinimalPairTrainer(?:\s+[^\s=>/]+(?:\s*=\s*(?:"[^"]*"|'[^']*'))?)*\s*/?>""", text) if rel.startswith("src/screens/") else None
        if m:
            tag = re.sub(r'\s+(?::|v-bind:)?(?:show-target|showTarget)(?:="[^"]*")?', "", m.group(0))
            tag = tag.replace("<MinimalPairTrainer", '<MinimalPairTrainer show-target="no"', 1)
            (app_dir / rel).write_text(text[:m.start()] + tag + text[m.end():], encoding="utf-8", newline="\n")
            return {"file": rel, "written": 'show-target="no"'}
    return None


def s03(ctx: dict) -> dict:
    content = s03_build.run(ctx)
    app_dir = ctx["app_dir"]
    codegen.new_app(app_dir)
    pack_pitch(app_dir)
    cat = v2design.catalog()
    manifest(ctx, app_dir, ctx["design"], cat)
    packed = read_json(app_dir / "public" / "content" / "pitch-minimal-pair" / "content.json")
    code = codegen.build(ctx, app_dir, ctx["design"], cat, packed)
    if ctx.get("code_fault"):
        f = plant_code_fault(app_dir)
        if f:
            ctx["log"].data["demo_code_fault"] = f
            ctx["log"].save()
    write_json(ctx["dir"] / "build.json", {"code": code, "content": content["summary"]})
    return {"summary": f"code: {len(code['files'])} files by build agent ({code['source']})"
                       + (f", refused {code['refused']}" if code["refused"] else "") + f"; content: {content['summary']}",
            "artifacts": ["build.json", *content["artifacts"], *[f"apps/{ctx['app_id']}/{f}" for f in code["files"]]]}


def test_and_fix(log: RunLog, ctx: dict) -> bool:
    app_dir, design, cat = ctx["app_dir"], ctx["design"], v2design.catalog()
    domain = None
    for attempt in range(MAX_FIXES + 1):
        log.update("04", status="running", summary="Re-testing" if attempt else "Testing")
        pace(ctx)
        if domain is None:  # acoustic checks are slow: only after content changed
            domain = s04_test.run(ctx)
        code = codetest.run(app_dir, design, cat)
        r = domain["report"]
        content_fail = ([p["detail"] for p in r["consistency"]["problems"]] +
                        [f"model audio {m['surface']}: heard {m['estimated']}, Kanjium {m['expected']}"
                         for m in r["model_vs_kanjium"]["mismatches"]])
        checks = {**code["checks"], **{f"content: {k}": v for k, v in r["checks"].items()}}
        ok = r["pass"] and code["pass"]
        summary = f"code {sum(code['checks'].values())}/{len(code['checks'])} checks; content: {domain['summary']}"
        report = {"pass": ok, "code": code, "content": r}
        write_json(ctx["dir"] / "test_report.json", report)
        log.update("04", status="done" if ok else "failed", summary=summary, artifacts=["test_report.json"],
                   metrics=domain["metrics"], checks=checks)
        if ok:
            log.iteration(stage="04", result="pass", metrics=domain["metrics"], summary=summary)
            return True
        failed = [k for k, v in checks.items() if not v]
        if attempt == MAX_FIXES:
            log.iteration(stage="04", result="fail", summary=summary, failed_checks=failed,
                          detected=code["failures"] + content_fail, fix=None)
            return False
        pace(ctx)
        notes, by, changed = [], [], False
        if not r["pass"]:
            f = fix.run(r, ctx, attempt + 1)
            notes.append(f"content: {f['fix']}")
            by.append(f["by"])
            if f["changed"]:
                pack_pitch(app_dir)
                manifest(ctx, app_dir, design, cat)
                domain, changed = None, True
        if not code["pass"]:
            c = codegen.fix(ctx, app_dir, code["failures"], attempt + 1)
            notes.append(f"code: rewrote {', '.join(c['files'])}" if c["files"] else "code: no fix available")
            by.append("agent" if c["files"] else "none")
            changed = changed or bool(c["files"])
        log.iteration(stage="04", result="fail", summary=summary, failed_checks=failed,
                      detected=code["failures"] + content_fail, fix="; ".join(notes), fix_by="+".join(by))
        if not changed:
            return False
    return False


def review(ctx: dict) -> dict:
    app_dir = ctx["app_dir"]
    m = read_json(app_dir / "public" / "content" / "app.json")
    names = " ".join(c["name"] for c in m["credits"])
    texts = " ".join(c.get("text", "") for c in m["credits"])
    shell = all((app_dir / p).read_bytes() == (codegen.SCAFFOLD / p).read_bytes()
                for p in ("src/main.ts", "src/shell/App.vue", "src/shell/About.vue", "index.html", "vite.config.ts"))
    checks = {"VOICEVOX credit": "VOICEVOX:" in names,
              "Kanjium attribution": "provided by Uros O. through his free database" in texts,
              "shell untouched (About, privacy note)": shell}
    ok = all(checks.values())
    return {"status": "done" if ok else "failed", "summary": f"credit and shell checks {sum(checks.values())}/{len(checks)}",
            "checks": checks}


def deploy(ctx: dict) -> dict:
    dist = ctx["app_dir"] / "dist"
    if not (dist / "index.html").is_file():
        return {"status": "failed", "summary": "no dist/ (04 builds it)"}
    write_json(codegen.APPS / "latest.json", {"app_id": ctx["app_id"], "run_id": ctx["run_id"]})
    return {"status": "done", "summary": f"apps/{ctx['app_id']}/dist; serve with server.apps",
            "url": "http://localhost:8000/"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--learner", default="shin")
    ap.add_argument("--app-id", default=None)
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--fault", action="store_true", help="plant one wrong accent in the content")
    ap.add_argument("--code-fault", action="store_true", help="plant one type error in the generated code")
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--engine", default="auto")
    ap.add_argument("--speaker", type=int, default=30)
    ap.add_argument("--pace", type=float, default=0.0)
    a = ap.parse_args()

    engine = resolve_engine(a.engine)
    is_vv = engine.startswith("http")
    log = RunLog(a.learner, meta={"engine": f"voicevox {engine_version(engine) or ''}".strip() if is_vv else engine,
                                  "llm": not a.no_llm, "line": "v2"})
    app_id = a.app_id or a.learner
    ctx = {"learner": a.learner, "no_llm": a.no_llm, "engine": engine, "speaker": a.speaker, "fault": a.fault,
           "code_fault": a.code_fault, "record": a.record, "pace": a.pace, "dir": log.dir, "log": log,
           "run_id": log.run_id, "fixture_prefix": "v2/", "app_id": app_id, "app_dir": codegen.APPS / app_id}
    log.data["app_id"] = app_id
    try:
        ctx["spec"] = stage(log, ctx, "01", s01_spec.run)["spec"]
        stage(log, ctx, "02", s02)
        stage(log, ctx, "03", s03)
        if not test_and_fix(log, ctx):
            log.finish("failed")
            raise SystemExit("04 failed after fixes; see test_report.json")
        stage(log, ctx, "05", review)
        stage(log, ctx, "06", deploy)
        log.update("07", status="display_only", summary="attempts stay on this machine")
        log.update("08", status="display_only", summary="python -m factory.sources: refresh living data, re-run 04")
        log.finish("done")
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        log.finish("failed")
        raise
    print(f"run {log.run_id}: {log.data['status']} -> {log.dir / 'run.json'}; app apps/{app_id}")


if __name__ == "__main__":
    main()
