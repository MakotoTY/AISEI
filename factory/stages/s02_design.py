"""02 Design: pick skills and minimal-pair groups -> plan.json. LLM picks are checked against Kanjium."""
from __future__ import annotations

from .. import registry
from ..common import skill, write_json
from ..llm import ask_json

MAX_GROUPS = 5


def run(ctx: dict) -> dict:
    spec = ctx["spec"]
    target = spec["target"]["label"]
    skills = registry.skills()
    groups = skill("lookup", {"mode": "minimal_pairs", "seed": True})["groups"]
    by_reading = {g["reading"]: g for g in groups}

    prompt = (f"Skills: {[{'name': s['name'], 'description': s['description']} for s in skills]}. "
              f"Weakest pattern: {target}. Candidate minimal-pair readings: {list(by_reading)}. "
              f"Pick up to {MAX_GROUPS} readings (key 'readings', katakana) that train the weakest pattern, "
              "plus key 'rationale' (English, one sentence).")
    pick, how = ask_json("s02_plan", prompt, ctx["no_llm"])

    chosen, rejected = [], []
    for r in pick.get("readings", []):
        if r in by_reading and r not in chosen:
            chosen.append(r)
        else:
            rejected.append(r)
    for g in groups:  # top up deterministically: target pattern first
        if len(chosen) >= MAX_GROUPS:
            break
        if g["reading"] not in chosen and any(it["type"] == target for it in g["items"]):
            chosen.append(g["reading"])

    items, dropped = [], []
    for r in chosen[:MAX_GROUPS]:
        for it in by_reading[r]["items"]:
            found = skill("lookup", {"mode": "entry", "surface": it["surface"], "reading": r})["entries"]
            if [it["accent"]] in [e["accent"] for e in found]:  # guard: must match Kanjium
                items.append(it)
            else:
                dropped.append(it["surface"])
    plan = {"skills": [s["name"] for s in skills], "groups": chosen[:MAX_GROUPS], "items": items,
            "carrier": "ガ", "speaker": ctx["speaker"], "rationale": pick.get("rationale", ""),
            "rejected_by_guard": rejected + dropped, "written_by": how}
    write_json(ctx["dir"] / "plan.json", plan)
    n_t = sum(1 for it in items if it["type"] == target)
    return {"summary": f"{len(items)} words in {len(plan['groups'])} pairs, {n_t} {target}; skill {plan['skills'][0]}",
            "artifacts": ["plan.json"], "plan": plan}
