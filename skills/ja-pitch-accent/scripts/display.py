"""Learner-facing notation derived mechanically from (reading, accent).

in:  {"reading":"ハシ","accent":2,"carrier":"ガ"}
out: {"ok":true,"bracket":"ハ[シ]ガ","hl":"LHL","hl_by_mora":[...],"aquestalk":"ハシ'ガ","type":"尾高"}
"""
from __future__ import annotations

from _common import accent_type, fail, run, split_morae


def render_display(reading: str, accent: int, carrier: str = "ガ") -> dict:
    word = split_morae(reading)
    n = len(word)
    if not 0 <= accent <= n:
        fail("bad_accent", f"accent {accent} out of range 0..{n}")
    tail = split_morae(carrier) if carrier else []
    allm = word + tail

    def high(i: int) -> bool:  # i is 1-based
        if i == 1:
            return accent == 1
        return accent == 0 or i <= accent

    hl = [high(i) for i in range(1, len(allm) + 1)]

    bracket = ""
    for i, m in enumerate(allm, start=1):
        bracket += m
        if i == 1 and accent != 1 and len(allm) > 1:
            bracket += "["
        if accent >= 1 and i == accent:
            bracket += "]"

    aq_pos = accent if accent >= 1 else len(allm)
    aquestalk = "".join(m + ("'" if i == aq_pos else "") for i, m in enumerate(allm, start=1))

    return {"bracket": bracket, "hl": "".join("H" if h else "L" for h in hl),
            "hl_by_mora": [{"kana": m, "h": h} for m, h in zip(allm, hl)],
            "aquestalk": aquestalk, "type": accent_type(accent, n)}


def main(inp: dict) -> dict:
    if "reading" not in inp or "accent" not in inp:
        fail("bad_input", "reading and accent are required")
    return {"ok": True, **render_display(inp["reading"], int(inp["accent"]), inp.get("carrier", "ガ"))}


if __name__ == "__main__":
    run(main)
