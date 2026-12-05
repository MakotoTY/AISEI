"""03 Build: plan.json -> app/public/generated/{items.json, display.json, settings.json, audio/*.wav}. No LLM."""
from __future__ import annotations

import shutil
from concurrent.futures import ThreadPoolExecutor

from ..common import WORKERS, GENERATED, now, skill, write_json

ITEM_KEYS = ("id", "surface", "reading", "accent", "moras", "type")  # Item contract (SPEC §4.0)
SPEAKER_CREDIT = {3: "VOICEVOX:ずんだもん", 1: "VOICEVOX:ずんだもん", 2: "VOICEVOX:四国めたん"}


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


def plant_fault(items: list[dict], target: str) -> dict | None:
    """Demo only: write one wrong accent (the learner's own confusion: target pattern -> heiban)."""
    for it in items:
        if it["type"] == target and it["accent"] != 0:
            fault = {"item_id": it["id"], "surface": it["surface"], "kanjium": it["accent"], "written": 0}
            it["accent"], it["type"] = 0, "平板"
            return fault
    return None


def run(ctx: dict) -> dict:
    plan = ctx["plan"]
    items = [dict(it) for it in plan["items"]]
    fault = plant_fault(items, ctx["spec"]["target"]["label"]) if ctx.get("fault") else None
    if (GENERATED / "audio").exists():
        shutil.rmtree(GENERATED / "audio")
    with ThreadPoolExecutor(WORKERS) as ex:
        built = list(ex.map(lambda it: build_item(it, plan["carrier"], ctx), items))
    write_items(items, {i["id"]: d for i, (_, d) in zip(items, built)})
    credit = SPEAKER_CREDIT.get(ctx["speaker"], "VOICEVOX")
    write_json(GENERATED / "settings.json", {
        "learner": ctx["learner"], "run_id": ctx["run_id"], "generated": now(), "carrier": plan["carrier"],
        "target": ctx["spec"]["target"], "groups": plan["groups"], "speaker": ctx["speaker"],
        "engine": built[0][1]["engine"] if built else None,
        "credits": [credit, "Kanjium (CC BY-SA 4.0) by Uros O. https://github.com/mifunetoshiro/kanjium"]})
    if fault:
        ctx["log"].data["demo_fault"] = fault
        ctx["log"].save()
    engine = built[0][1]["engine"] if built else "-"
    return {"summary": f"items.json ({len(items)} words) + {len(items)} model wavs ({engine})",
            "artifacts": ["app/public/generated/items.json", "app/public/generated/display.json",
                          "app/public/generated/settings.json", "app/public/generated/audio/"]}


def write_items(items: list[dict], display: dict) -> None:
    write_json(GENERATED / "items.json", [{k: it[k] for k in ITEM_KEYS} for it in items])
    write_json(GENERATED / "display.json", display)
