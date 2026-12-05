"""03 Build: the build agent proposes practice content; deterministic assembly turns it into
app/public/generated/{items.json, display.json, settings.json, audio/*.wav}.

Without an agent (no claude, no recording) the Kanjium-verified pairs from 02 are used instead.
"""
from __future__ import annotations

import shutil
import sys
from concurrent.futures import ThreadPoolExecutor

from .. import agent
from ..common import GENERATED, SKILLS, SKILL, WORKERS, SkillCallError, now, skill, write_json

sys.path.insert(0, str(SKILLS / SKILL / "scripts"))
from _common import hira_to_kata, item_id  # noqa: E402

ITEM_KEYS = ("id", "surface", "reading", "accent", "moras", "type")  # Item contract (SPEC §4.0)
SPEAKER_CREDIT = {29: "VOICEVOX:No.7", 30: "VOICEVOX:No.7", 31: "VOICEVOX:No.7",
                  1: "VOICEVOX:ずんだもん", 3: "VOICEVOX:ずんだもん", 2: "VOICEVOX:四国めたん"}


def render_item(it: dict, carrier: str, ctx: dict) -> dict:
    out = f"app/public/generated/audio/{it['id']}.wav"
    return skill("render", {"reading": it["reading"], "accent": it["accent"], "carrier": carrier,
                            "speaker": ctx["speaker"], "engine": ctx["engine"], "out": out})


def build_item(it: dict, carrier: str, ctx: dict) -> tuple[dict, dict]:
    d = skill("display", {"reading": it["reading"], "accent": it["accent"], "carrier": carrier})
    r = render_item(it, carrier, ctx)
    return ({k: it[k] for k in ITEM_KEYS},
            {"bracket": d["bracket"], "hl": d["hl"], "audio": f"generated/audio/{it['id']}.wav",
             "engine": r["engine"]})


def items_from_proposal(proposal: dict, carrier: str) -> tuple[list[dict], list[str]]:
    """Agent proposal -> Item list. Accents are taken as proposed (04 decides if they are right)."""
    items, skipped = [], []
    for g in proposal.get("groups", []):
        reading = hira_to_kata(str(g.get("reading", "")))
        for w in g.get("items", []):
            try:
                acc = int(w["accent"])
                d = skill("display", {"reading": reading, "accent": acc, "carrier": carrier})
            except (KeyError, ValueError, TypeError, SkillCallError) as e:
                skipped.append(f"{w.get('surface')}: {e}")
                continue
            moras = [m["kana"] for m in d["hl_by_mora"]][: -len(carrier)] if carrier else \
                [m["kana"] for m in d["hl_by_mora"]]
            items.append({"id": item_id(reading, acc), "surface": w.get("surface", ""), "reading": reading,
                          "accent": acc, "moras": moras, "type": d["type"]})
    return items, skipped


def plant_fault(items: list[dict], target: str) -> dict | None:
    """--fault only: write one wrong accent (the learner's own confusion: target pattern -> heiban)."""
    for it in items:
        if it["type"] == target and it["accent"] != 0:
            fault = {"item_id": it["id"], "surface": it["surface"], "correct": it["accent"], "written": 0}
            it["accent"], it["type"] = 0, "平板"
            return fault
    return None


def assemble(items: list[dict], ctx: dict, tips: dict | None = None) -> dict:
    plan = ctx["plan"]
    if (GENERATED / "audio").exists():
        shutil.rmtree(GENERATED / "audio")
    with ThreadPoolExecutor(WORKERS) as ex:
        built = list(ex.map(lambda it: build_item(it, plan["carrier"], ctx), items))
    write_items(items, {i["id"]: d for i, (_, d) in zip(items, built)})
    credit = SPEAKER_CREDIT.get(ctx["speaker"], "VOICEVOX")
    engine = built[0][1]["engine"] if built else None
    write_json(GENERATED / "settings.json", {
        "learner": ctx["learner"], "run_id": ctx["run_id"], "generated": now(), "carrier": plan["carrier"],
        "target": ctx["spec"]["target"], "groups": sorted({it["reading"] for it in items}, key=str),
        "speaker": ctx["speaker"], "engine": engine, "tips": tips or {},
        "credits": [credit, "Kanjium (CC BY-SA 4.0) by Uros O. https://github.com/mifunetoshiro/kanjium"]})
    return {"engine": engine}


def run(ctx: dict) -> dict:
    plan, spec = ctx["plan"], ctx["spec"]
    by = "rule"
    if agent.available(ctx, "s03_build"):
        skill_md = (SKILLS / SKILL / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[-1]
        res = agent.call("s03_build", agent.build_prompt(spec, plan, skill_md), ctx)
        proposal = res["response"]
        agent.save_proposal(ctx, proposal, "")
        items, skipped = items_from_proposal(proposal, plan["carrier"])
        ctx["proposal"], by = proposal, f"agent ({res['source']})"
    else:
        items, skipped = [dict(it) for it in plan["items"]], []
        ctx["proposal"] = {"groups": [{"reading": r, "items": [{"surface": it["surface"], "accent": it["accent"]}
                                                                for it in plan["items"] if it["reading"] == r]}
                                      for r in plan["groups"]]}
    fault = plant_fault(items, spec["target"]["label"]) if ctx.get("fault") else None
    out = assemble(items, ctx, ctx["proposal"].get("tips"))
    if fault:
        ctx["log"].data["demo_fault"] = fault
    ctx["log"].data["build_by"] = by
    ctx["log"].save()
    n_groups = len({it["reading"] for it in items})
    arts = ["proposal.json"] if by.startswith("agent") else []
    return {"summary": f"{by}: {len(items)} words in {n_groups} groups + model wavs ({out['engine']})"
                       + (f"; skipped {len(skipped)}" if skipped else ""),
            "artifacts": arts + ["app/public/generated/items.json", "app/public/generated/display.json",
                                 "app/public/generated/settings.json", "app/public/generated/audio/"]}


def write_items(items: list[dict], display: dict) -> None:
    write_json(GENERATED / "items.json", [{k: it[k] for k in ITEM_KEYS} for it in items])
    write_json(GENERATED / "display.json", display)
