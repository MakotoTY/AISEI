"""Fix step after a failed 04.

- With the build agent: QA failures go back to the agent, which may call lookup.py and returns a corrected
  proposal; 03's assembly re-runs on it.
- Without it (or if it fails): items whose accent disagrees with Kanjium are rewritten from lookup and
  re-rendered, or words whose audio drifts are dropped.
- Source: only skills/ja-pitch-accent/data/judge_params.json may change; any other source diff is reverted.
"""
from __future__ import annotations

from pathlib import Path

from . import agent
from .common import FIXTURES, GENERATED, ROOT, SKILLS, read_json, skill
from .stages.s03_build import assemble, build_item, items_from_proposal, write_items

ALLOWED = SKILLS / "ja-pitch-accent" / "data" / "judge_params.json"
RECORDINGS = FIXTURES / "llm"  # agent recordings are data, not source
WATCH = ("skills", "factory", "senseicore", "server")


def snapshot() -> dict[Path, bytes]:
    snap = {}
    for top in WATCH:
        for p in (ROOT / top).rglob("*"):
            if (p.is_file() and "runs" not in p.parts and "__pycache__" not in p.parts
                    and not p.is_relative_to(RECORDINGS)):
                snap[p] = p.read_bytes()
    return snap


def revert_outside_allowed(before: dict[Path, bytes]) -> list[str]:
    reverted = []
    after = snapshot()
    for p, data in before.items():
        if p != ALLOWED and after.get(p) != data:
            p.write_bytes(data)
            reverted.append(str(p.relative_to(ROOT)))
    for p in after:
        if p not in before and p != ALLOWED:
            p.unlink()
            reverted.append(str(p.relative_to(ROOT)))
    return reverted


def fix_generated(report: dict, ctx: dict) -> list[str]:
    """Rewrite wrong items from Kanjium and re-render their audio."""
    bad = {p["item_id"]: p for p in report["consistency"]["problems"] if p["check"] == "accent_matches_kanjium"}
    for m in report["model_vs_kanjium"]["mismatches"]:
        bad.setdefault(m["item_id"], m)
    if not bad:
        return []
    items = read_json(GENERATED / "items.json")
    display = read_json(GENERATED / "display.json")
    carrier = ctx["plan"]["carrier"]
    notes = []
    for it in items:
        if it["id"] not in bad:
            continue
        e = skill("lookup", {"mode": "entry", "surface": it["surface"], "reading": it["reading"]})["entries"]
        truth = next(x for x in e if len(x["accent"]) == 1)
        old = it["accent"]
        if old == truth["accent"][0]:
            continue  # data already right: the audio drifts (drop_drifting handles it)
        it["accent"], it["type"] = truth["accent"][0], truth["type"]
        _, display[it["id"]] = build_item(it, carrier, ctx)
        notes.append(f"{it['surface']} ({it['id']}): accent {old}→{it['accent']} from Kanjium, re-rendered audio")
    if notes:
        write_items(items, display)
    return notes


def drop_drifting(report: dict) -> list[str]:
    """Data matches Kanjium but the model audio does not: drop the word (SPEC §5 allows this),
    and drop partners left without a minimal pair."""
    bad = {m["item_id"] for m in report["model_vs_kanjium"]["mismatches"]}
    bad |= {p["item_id"] for p in report["consistency"]["problems"] if p["check"] == "in_kanjium"}
    if not bad:
        return []
    items = read_json(GENERATED / "items.json")
    display = read_json(GENERATED / "display.json")
    keep = [it for it in items if it["id"] not in bad]
    lonely = {it["id"] for it in keep
              if not any(o["reading"] == it["reading"] and o["accent"] != it["accent"] for o in keep)}
    notes = [f"dropped {it['surface']} ({it['id']}): not verifiable against Kanjium or its audio" for it in items
             if it["id"] in bad]
    notes += [f"dropped {it['surface']} ({it['id']}): no minimal-pair partner left" for it in keep
              if it["id"] in lonely]
    keep = [it for it in keep if it["id"] not in lonely]
    write_items(keep, {it["id"]: display[it["id"]] for it in keep if it["id"] in display})
    return notes


def fix_by_agent(report: dict, ctx: dict, n: int) -> list[str]:
    name = f"s03_fix_{n}"
    if not ctx.get("proposal") or not agent.available(ctx, name):
        return []
    items = read_json(GENERATED / "items.json")
    failures = agent.failures_for_agent(report, items)
    try:
        res = agent.call(name, agent.fix_prompt(ctx["proposal"], failures), ctx, tools=agent.FIX_TOOLS)
    except agent.AgentUnavailable:
        return []
    new_items, _ = items_from_proposal(res["response"], ctx["plan"]["carrier"])
    if not new_items:
        return []
    old = {(it["surface"], it["reading"]): it["accent"] for it in items}
    new = {(it["surface"], it["reading"]): it["accent"] for it in new_items}
    notes = [f"agent: {s} {old[(s, r)]}→{a}" for (s, r), a in new.items() if (s, r) in old and old[(s, r)] != a]
    notes += [f"agent: dropped {s}" for (s, r) in old if (s, r) not in new]
    notes += [f"agent: added {s} ({a})" for (s, r), a in new.items() if (s, r) not in old]
    ctx["proposal"] = res["response"]
    agent.save_proposal(ctx, res["response"], f"_fix{n}")
    assemble(new_items, ctx, res["response"].get("tips"))
    return notes or ["agent: no change"]


def run(report: dict, ctx: dict, n: int = 1) -> dict:
    before = snapshot()
    notes = fix_by_agent(report, ctx, n)
    by = "agent" if notes else "rule"
    if not notes:
        notes = fix_generated(report, ctx)
    if not notes:
        notes = drop_drifting(report)
    # threshold tuning (judge_params.json) would go here; nothing else in source may change
    reverted = revert_outside_allowed(before)
    changed = bool(notes) and notes != ["agent: no change"]
    return {"fix": "; ".join(notes) or "no automatic fix found", "by": by, "changed": changed, "reverted": reverted}
