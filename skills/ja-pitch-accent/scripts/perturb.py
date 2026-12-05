"""Make wrong-accent variants for negative tests. Minimal-pair partners first.

in:  {"reading":"ハシ","accent":2,"max":2}
out: {"ok":true,"variants":[{"accent":1,"reason":"minimal_pair:箸"},{"accent":0,"reason":"minimal_pair:端"}]}
"""
from __future__ import annotations

from _common import fail, load_json, run, split_morae, hira_to_kata


def main(inp: dict) -> dict:
    if "reading" not in inp or "accent" not in inp:
        fail("bad_input", "reading and accent are required")
    reading, accent = hira_to_kata(inp["reading"]), int(inp["accent"])
    max_n = int(inp.get("max", 2))
    n = len(split_morae(reading))

    variants: list[dict] = []
    seen = {accent}
    for g in load_json("pairs_seed.json"):
        if g["reading"] != reading:
            continue
        for it in g["items"]:
            if it["accent"] not in seen:
                seen.add(it["accent"])
                variants.append({"accent": it["accent"], "reason": f"minimal_pair:{it['surface']}"})
    # then shift the nucleus by one mora, then anything else
    for cand in [accent + 1, accent - 1, *range(0, n + 1)]:
        if 0 <= cand <= n and cand not in seen:
            seen.add(cand)
            variants.append({"accent": cand, "reason": "shift" if abs(cand - accent) == 1 else "other"})
    return {"ok": True, "variants": variants[:max_n]}


if __name__ == "__main__":
    run(main)
