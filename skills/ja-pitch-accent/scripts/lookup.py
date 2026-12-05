"""Look up ground-truth accents (Kanjium) and minimal pairs.

modes:
  {"mode":"entry","surface":"橋"}                      -> entries
  {"mode":"entry","surface":"橋","reading":"ハシ"}
  {"mode":"minimal_pairs","seed":true}                  -> hand-picked groups (verified against Kanjium)
  {"mode":"minimal_pairs","auto":true,"max":30}         -> auto-extracted candidates (needs human review)
  {"mode":"verify_seed"}                                -> check pairs_seed.json against Kanjium
"""
from __future__ import annotations

import re
from collections import defaultdict

from _common import accent_type, entries, fail, kanjium, load_json, run, split_morae, item_id

_KANJI_RE = re.compile(r"^[一-鿿々]{1,2}$")


def _item(surface: str, reading: str, accent: int) -> dict:
    morae = split_morae(reading)
    return {"id": item_id(reading, accent), "surface": surface, "reading": reading, "accent": accent,
            "moras": morae, "type": accent_type(accent, len(morae))}


def verify_seed() -> list[dict]:
    """Return list of mismatches between pairs_seed.json and Kanjium (empty = OK)."""
    problems = []
    for g in load_json("pairs_seed.json"):
        for it in g["items"]:
            found = entries(surface=it["surface"], reading=g["reading"])
            accents = [e["accent"] for e in found]
            if [it["accent"]] not in accents:
                problems.append({"reading": g["reading"], "surface": it["surface"],
                                 "seed": it["accent"], "kanjium": accents})
    return problems


def seed_groups() -> list[dict]:
    problems = verify_seed()
    if problems:
        fail("seed_mismatch", f"pairs_seed.json disagrees with Kanjium: {problems}")
    return [{"reading": g["reading"],
             "items": [_item(it["surface"], g["reading"], it["accent"]) for it in g["items"]]}
            for g in load_json("pairs_seed.json")]


def auto_groups(max_n: int) -> list[dict]:
    by_reading: dict[str, dict[int, str]] = defaultdict(dict)
    for r in kanjium():
        if r["pos_tagged"] or len(r["accent"]) != 1 or not _KANJI_RE.match(r["surface"]):
            continue
        try:
            n = len(split_morae(r["reading"]))
        except Exception:  # noqa: BLE001
            continue
        if not 2 <= n <= 4:
            continue
        by_reading[r["reading"]].setdefault(r["accent"][0], r["surface"])
    groups = [{"reading": rd, "items": [_item(s, rd, a) for a, s in sorted(accs.items())]}
              for rd, accs in by_reading.items() if len(accs) >= 2]
    groups.sort(key=lambda g: (-len(g["items"]), g["reading"]))
    return groups[:max_n]


def main(inp: dict) -> dict:
    mode = inp.get("mode", "entry")
    if mode == "entry":
        if not inp.get("surface") and not inp.get("reading"):
            fail("bad_input", "surface or reading is required")
        found = entries(surface=inp.get("surface"), reading=inp.get("reading"))
        return {"ok": True, "entries": found}
    if mode == "minimal_pairs":
        if inp.get("auto"):
            return {"ok": True, "groups": auto_groups(int(inp.get("max", 30))), "source": "auto"}
        return {"ok": True, "groups": seed_groups(), "source": "seed"}
    if mode == "verify_seed":
        problems = verify_seed()
        return {"ok": True, "valid": not problems, "problems": problems}
    fail("not_supported", f"unknown mode: {mode}")


if __name__ == "__main__":
    run(main)
