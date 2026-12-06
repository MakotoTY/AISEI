#!/usr/bin/env python3
"""表外漢字字体表 (Wikipedia transcription, pinned revision) -> hyogai_2000.csv.

Headless port of extract/04_hyogai_2000.js: takes the first `table.wikitable`, reads each cell's
visible text (like innerText: hidden spans dropped, <br> as newline) and keeps the same 7 columns.
The Bunka-cho PDF has 227 glyphs in a private font, hence Wikipedia (CC BY-SA 4.0).

Usage: python3 extract_hyogai.py <page.html> <out.csv>
"""
from __future__ import annotations

import sys
from html.parser import HTMLParser

NESTED = ("span", "sup", "style", "script", "a", "small", "b", "i", "div")


class Table(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.depth = 0
        self.found = self.done = False
        self.rows: list[list[str]] = []
        self.cell: list[str] | None = None
        self.hidden: list[bool] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if self.done:
            return
        if tag == "table" and not self.found and "wikitable" in (a.get("class") or ""):
            self.found, self.depth = True, 1
            return
        if not self.found:
            return
        if tag == "table":
            self.depth += 1
        if tag == "tr" and self.depth == 1:
            self.rows.append([])
        if tag in ("td", "th") and self.depth == 1:
            self.cell, self.hidden = [], []
        if tag == "br" and self.cell is not None and not any(self.hidden):
            self.cell.append("\n")
        if tag in NESTED:
            style = (a.get("style") or "").replace(" ", "")
            self.hidden.append(tag in ("style", "script") or "display:none" in style or "visibility:hidden" in style)

    def handle_endtag(self, tag):
        if not self.found or self.done:
            return
        if tag in NESTED and self.hidden:
            self.hidden.pop()
        if tag == "table":
            self.depth -= 1
            self.done = self.depth == 0
        if tag in ("td", "th") and self.depth == 1 and self.cell is not None:
            self.rows[-1].append("".join(self.cell).strip())
            self.cell = None

    def handle_data(self, data):
        if self.found and not self.done and self.cell is not None and not any(self.hidden):
            self.cell.append(data)


def q(v: str) -> str:
    return '"' + v.replace('"', '""') + '"' if any(c in v for c in '",\r\n') else v


def main() -> int:
    src, dst = sys.argv[1], sys.argv[2]
    t = Table()
    t.feed(open(src, encoding="utf-8").read())
    # columns: # / 音訓 / 部首 / 印標1 / 印標2 / 簡慣 / 常用 / 許容 / デザイン差 / 備考
    out = [["No.", "音訓", "印刷標準字体1", "印刷標準字体2", "簡易慣用字体", "2010年改定", "許容字体"]]
    out += [[r[0], r[1], r[3], r[4], r[5], r[6], r[7]] for r in t.rows[1:]]
    with open(dst, "w", encoding="utf-8", newline="") as f:
        f.write("﻿" + "\r\n".join(",".join(q(v) for v in r) for r in out) + "\r\n")
    moved = sum(1 for r in out[1:] if r[5].startswith("2010"))
    ok = len(out) - 1 == 1022 and moved == 154
    print(f"hyogai_2000: rows {len(out) - 1} (expected 1022), moved to joyo 2010 {moved} (expected 154) "
          f"{'OK' if ok else 'NG'}", file=sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
