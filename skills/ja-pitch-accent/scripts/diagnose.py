"""Radar axes (accuracy per accent pattern) from attempt results.

in:  {"attempts":[{"item_id":"hashi-2","reading":"ハシ","expected":2,"estimated":1,"pass":false}, ...]}
out: {"ok":true,"skill":"ja-pitch-accent","axes":[...],"weakest":{"id":"pitch.odaka","confusions":[...]}}
"""
from __future__ import annotations

from collections import Counter

from _common import TYPE_IDS, accent_type, fail, run, split_morae

ORDER = ["平板", "頭高", "中高", "尾高"]


def main(inp: dict) -> dict:
    attempts = inp.get("attempts")
    if not isinstance(attempts, list) or not attempts:
        fail("bad_input", "attempts (non-empty list) is required")
    stats = {t: [0, 0] for t in ORDER}  # ok, n
    confusions: dict[str, Counter] = {t: Counter() for t in ORDER}
    for a in attempts:
        n = len(split_morae(a["reading"]))
        t = accent_type(int(a["expected"]), n)
        stats[t][1] += 1
        if a.get("pass"):
            stats[t][0] += 1
        else:
            confusions[t][(int(a["expected"]), a.get("estimated"))] += 1
    axes = [{"id": f"pitch.{TYPE_IDS[t]}", "label": t,
             "score": round(ok / n, 2) if n else None, "n": n} for t, (ok, n) in stats.items()]
    scored = [x for x in axes if x["n"]]
    weakest = min(scored, key=lambda x: (x["score"], -x["n"]))
    label = weakest["label"]
    return {"ok": True, "skill": "ja-pitch-accent", "axes": axes,
            "weakest": {"id": weakest["id"],
                        "confusions": [{"expected": e, "estimated": s, "count": c}
                                       for (e, s), c in confusions[label].most_common()]}}


if __name__ == "__main__":
    run(main)
