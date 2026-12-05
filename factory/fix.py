"""Fix step after a failed 04.

- Generated data (items.json, model wavs): items whose accent disagrees with Kanjium are rewritten from
  lookup and re-rendered. This is how the planted demo fault gets fixed.
- Source: only skills/ja-pitch-accent/data/judge_params.json may change; any other source diff is reverted.
"""
from __future__ import annotations

from pathlib import Path

from .common import GENERATED, ROOT, SKILLS, read_json, skill
from .stages.s03_build import build_item, write_items

ALLOWED = SKILLS / "ja-pitch-accent" / "data" / "judge_params.json"
WATCH = ("skills", "factory", "senseicore", "server")


def snapshot() -> dict[Path, bytes]:
    snap = {}
    for top in WATCH:
        for p in (ROOT / top).rglob("*"):
            if p.is_file() and "runs" not in p.parts and "__pycache__" not in p.parts:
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
        it["accent"], it["type"] = truth["accent"][0], truth["type"]
        _, display[it["id"]] = build_item(it, carrier, ctx)
        notes.append(f"{it['surface']} ({it['id']}): accent {old}→{it['accent']} from Kanjium, re-rendered audio")
    write_items(items, display)
    return notes


def drop_drifting(report: dict) -> list[str]:
    """Data matches Kanjium but the model audio does not: drop the word (SPEC §5 allows this),
    and drop partners left without a minimal pair."""
    bad = {m["item_id"] for m in report["model_vs_kanjium"]["mismatches"]}
    if not bad:
        return []
    items = read_json(GENERATED / "items.json")
    display = read_json(GENERATED / "display.json")
    keep = [it for it in items if it["id"] not in bad]
    lonely = {it["id"] for it in keep
              if not any(o["reading"] == it["reading"] and o["accent"] != it["accent"] for o in keep)}
    notes = [f"dropped {it['surface']} ({it['id']}): VOICEVOX audio drifts from Kanjium" for it in items
             if it["id"] in bad]
    notes += [f"dropped {it['surface']} ({it['id']}): no minimal-pair partner left" for it in keep
              if it["id"] in lonely]
    keep = [it for it in keep if it["id"] not in lonely]
    write_items(keep, {it["id"]: display[it["id"]] for it in keep if it["id"] in display})
    return notes


def run(report: dict, ctx: dict) -> dict:
    before = snapshot()
    notes = fix_generated(report, ctx)
    if not notes:
        notes = drop_drifting(report)
    # threshold tuning (judge_params.json) would go here; nothing else in source may change
    reverted = revert_outside_allowed(before)
    return {"fix": "; ".join(notes) or "no automatic fix found", "changed": bool(notes), "reverted": reverted}
