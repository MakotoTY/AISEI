"""01 Spec: learner diagnosis (radar) -> spec.json."""
from __future__ import annotations

import json

from ..common import FIXTURES, read_json, skill, write_json
from ..llm import ask_json

DEFAULT_CRITERIA = {"positive_pass_rate": 0.9, "negative_reject_rate": 0.9,
                    "model_vs_kanjium_rate": 1.0, "max_errors": 0}


def load_radar(learner: str) -> tuple[dict, str]:
    d = FIXTURES / learner
    if (d / "radar.json").exists():
        return read_json(d / "radar.json"), f"fixtures/{learner}/radar.json"
    attempts = read_json(d / "attempts.json")
    return skill("diagnose", {"attempts": attempts["attempts"]}), f"diagnose(fixtures/{learner}/attempts.json)"


def run(ctx: dict) -> dict:
    radar, src = load_radar(ctx["learner"])
    write_json(ctx["dir"] / "radar.json", radar)
    weakest = next(a for a in radar["axes"] if a["id"] == radar["weakest"]["id"])
    prompt = ("You write the spec for a pronunciation trainer. Read skills/ja-pitch-accent/SKILL.md. "
              f"Learner radar: {json.dumps(radar, ensure_ascii=False)}. Write keys 'summary' and "
              "'practice_policy' (English, 1-2 sentences each). Do not write accent numbers.")
    text, how = ask_json("s01_spec", prompt, ctx["no_llm"])
    spec = {"learner": ctx["learner"], "skill": radar.get("skill"), "input": src,
            "target": {"axis": weakest["id"], "label": weakest["label"], "score": weakest["score"]},
            "confusions": radar["weakest"].get("confusions", []),
            "summary": text.get("summary", ""), "practice_policy": text.get("practice_policy", ""),
            "pass_criteria": DEFAULT_CRITERIA, "written_by": how}
    write_json(ctx["dir"] / "spec.json", spec)
    return {"summary": f"Weakest: {weakest['label']} ({weakest['id'].split('.')[-1]}) {weakest['score']}",
            "artifacts": ["radar.json", "spec.json"], "spec": spec}
