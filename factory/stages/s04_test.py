"""04 Test / QA: deterministic checks on the generated app content. No LLM.

1. positive: render(Kanjium accent) -> judge, expect pass
2. negative: perturb -> render(wrong accent) -> judge(expected=Kanjium), expect reject
3. model audio vs Kanjium: judge the wavs written by 03
4. items.json consistency: every word in Kanjium, accent matches, has a minimal-pair partner, fields present

Run alone: python -m factory.stages.s04_test [--engine synth]
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from ..common import WORKERS, GENERATED, SkillCallError, read_json, skill, write_json

REQUIRED = ("id", "surface", "reading", "accent", "moras", "type")


def consistency(items: list[dict]) -> tuple[list[dict], dict]:
    """Check 4. Returns (problems, kanjium accent per item id)."""
    problems, truth = [], {}
    ids = [it.get("id") for it in items]
    for it in items:
        miss = [k for k in REQUIRED if it.get(k) in (None, "", [])]
        if miss:
            problems.append({"item_id": it.get("id"), "check": "fields", "detail": f"missing {miss}"})
            continue
        if ids.count(it["id"]) > 1:
            problems.append({"item_id": it["id"], "check": "unique_id", "detail": "duplicate id"})
        found = skill("lookup", {"mode": "entry", "surface": it["surface"], "reading": it["reading"]})["entries"]
        single = [e["accent"][0] for e in found if len(e["accent"]) == 1]
        if not single:
            problems.append({"item_id": it["id"], "check": "in_kanjium", "surface": it["surface"],
                             "detail": f"{it['surface']} ({it['reading']}): not in Kanjium with a single accent"})
            continue
        truth[it["id"]] = single[0]
        if it["accent"] != single[0]:
            problems.append({"item_id": it["id"], "check": "accent_matches_kanjium", "surface": it["surface"],
                             "expected": single[0], "found": it["accent"],
                             "detail": f"{it['surface']} accent {it['accent']} but Kanjium says {single[0]}"})
        if len(it["moras"]) and "".join(it["moras"]) != it["reading"]:
            problems.append({"item_id": it["id"], "check": "moras", "detail": "moras do not spell reading"})
    for it in items:
        if it["id"] in truth and not any(o["reading"] == it["reading"] and truth.get(o["id"], -1) != truth[it["id"]]
                                         for o in items if o is not it):
            problems.append({"item_id": it["id"], "check": "minimal_pair",
                             "detail": f"{it['surface']}: no partner with another accent"})
    return problems, truth


def run(ctx: dict) -> dict:
    log, tdir = ctx.get("log"), ctx["dir"] / "test_audio"
    tdir.mkdir(parents=True, exist_ok=True)
    crit = (ctx.get("spec") or {}).get("pass_criteria") or {
        "positive_pass_rate": 0.9, "negative_reject_rate": 0.9, "model_vs_kanjium_rate": 1.0, "max_errors": 0}
    items = read_json(GENERATED / "items.json")
    carrier = (ctx.get("plan") or {}).get("carrier", "ガ")

    def progress(msg: str) -> None:
        if log:
            log.update("04", summary=msg)

    progress("Checking items.json against Kanjium")
    problems, truth = consistency(items)

    cases = []  # (kind, item, accent_rendered, wav, expected)
    for it in items:
        if it["id"] not in truth:
            continue
        a = truth[it["id"]]
        cases.append(("model", it, it["accent"], GENERATED / "audio" / f"{it['id']}.wav", a))
        cases.append(("positive", it, a, tdir / f"{it['reading']}-{a}.wav", a))
        for v in skill("perturb", {"reading": it["reading"], "accent": a, "max": 2})["variants"]:
            cases.append(("negative", it, v["accent"], tdir / f"{it['reading']}-{v['accent']}.wav", a))

    def one(case):
        kind, it, acc, wav, expected = case
        try:
            if kind != "model" and not wav.exists():
                skill("render", {"reading": it["reading"], "accent": acc, "carrier": carrier, "out": str(wav),
                                 "speaker": ctx.get("speaker", 30), "engine": ctx["engine"]})
            # synth tones have no phonemes to align, so they use the uniform split
            r = skill("judge", {"audio": str(wav), "reading": it["reading"], "expected_accent": expected,
                                "carrier": carrier, "params": {"no_align": True} if ctx["engine"] == "synth" else None})
            return case, r, None
        except SkillCallError as e:
            return case, None, str(e)

    progress(f"Rendering and judging {len(cases)} clips")
    with ThreadPoolExecutor(WORKERS) as ex:
        results = list(ex.map(one, cases))

    pos = {"n": 0, "ok": 0}
    neg = {"n": 0, "rejected": 0}
    mvk = {"n": 0, "match": 0, "mismatches": []}
    errors, failed = [], []
    for (kind, it, acc, wav, expected), r, err in results:
        if err or r.get("estimated_accent") is None:
            errors.append({"kind": kind, "item_id": it["id"], "error": err or r.get("reason")})
            continue
        est = r["estimated_accent"]
        if kind == "positive":
            pos["n"] += 1
            pos["ok"] += r["pass"]
            if not r["pass"]:
                failed.append({"kind": kind, "item_id": it["id"], "expected": expected, "estimated": est})
        elif kind == "negative":
            neg["n"] += 1
            neg["rejected"] += not r["pass"]
            if r["pass"]:
                failed.append({"kind": kind, "item_id": it["id"], "variant": acc, "estimated": est})
        else:
            mvk["n"] += 1
            if est == expected:
                mvk["match"] += 1
            else:
                mvk["mismatches"].append({"item_id": it["id"], "surface": it["surface"],
                                          "expected": expected, "estimated": est})

    rate = lambda a, b: round(a / b, 3) if b else 0.0  # noqa: E731
    metrics = {"positive_pass_rate": rate(pos["ok"], pos["n"]),
               "negative_reject_rate": rate(neg["rejected"], neg["n"]),
               "model_vs_kanjium_rate": rate(mvk["match"], mvk["n"]),
               "consistency_ok": not problems, "errors": len(errors)}
    checks = {"positive": metrics["positive_pass_rate"] >= crit["positive_pass_rate"],
              "negative": metrics["negative_reject_rate"] >= crit["negative_reject_rate"],
              "model_vs_kanjium": metrics["model_vs_kanjium_rate"] >= crit["model_vs_kanjium_rate"],
              "consistency": not problems,
              "errors": len(errors) <= crit["max_errors"]}
    report = {"pass": all(checks.values()), "checks": checks, "metrics": metrics, "criteria": crit,
              "engine": ctx["engine"], "items": len(items),
              "positive": pos, "negative": neg, "model_vs_kanjium": mvk,
              "consistency": {"n": len(items), "problems": problems},
              "errors": errors, "failed_cases": failed}
    write_json(ctx["dir"] / "test_report.json", report)
    summary = (f"pos {pos['ok']}/{pos['n']} · neg rejected {neg['rejected']}/{neg['n']} · "
               f"model=Kanjium {mvk['match']}/{mvk['n']} · consistency {len(items) - len({p['item_id'] for p in problems})}/{len(items)}")
    return {"summary": summary, "artifacts": ["test_report.json"], "report": report, "metrics": metrics}


def main() -> None:
    import argparse
    import json

    from ..common import RunLog
    from ..run import resolve_engine

    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default="auto")
    ap.add_argument("--speaker", type=int, default=30)
    a = ap.parse_args()
    log = RunLog("test-only", meta={"mode": "s04 only"})
    ctx = {"dir": log.dir, "log": log, "engine": resolve_engine(a.engine), "speaker": a.speaker}
    log.update("04", status="running")
    out = run(ctx)
    log.update("04", status="done" if out["report"]["pass"] else "failed", summary=out["summary"],
               artifacts=out["artifacts"], metrics=out["metrics"])
    log.finish("done" if out["report"]["pass"] else "failed")
    r = out["report"]
    print(json.dumps({k: r[k] for k in ("pass", "checks", "metrics")}, ensure_ascii=False, indent=2))
    for p in r["consistency"]["problems"] + r["model_vs_kanjium"]["mismatches"]:
        print("  !", json.dumps(p, ensure_ascii=False))
    raise SystemExit(0 if r["pass"] else 1)


if __name__ == "__main__":
    main()
