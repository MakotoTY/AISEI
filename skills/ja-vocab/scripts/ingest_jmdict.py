#!/usr/bin/env python3
"""JMdict (EDRDG, multilingual) -> skills/ja-vocab/data/jmdict.jsonl: entries with a priority tag (ke_pri / re_pri).

Same conversion as yasashii-refs scripts/ingest_jmdict.py. CC BY-SA 4.0; the EDRDG licence requires regular
updates, so this is the skill's `refresh` (see ../sources.json, `python -m factory.sources`).
POS and other tags stay as entity names (n, v5r, uk); their descriptions are in jmdict.meta.json `tags`.

Usage (repo root, a Python with pyexpat such as .venv/bin/python): python skills/ja-vocab/scripts/ingest_jmdict.py [--refresh]
"""

from __future__ import annotations

import gzip
import io
import re
import sys
import xml.etree.ElementTree as ET

from _data import cached, opener, write_dataset

DATASET = "jmdict"
URL = "https://www.edrdg.org/pub/Nihongo/JMdict.gz"
PAGE = "https://www.edrdg.org/wiki/index.php/JMdict-EDICT_Dictionary_Project"
LICENCE = "https://www.edrdg.org/edrdg/licence.html"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
# 訳の言語（JMdict の ISO 639-2 → BCP 47）。ここに無い言語は、元の3文字のまま入れる
GLOSS_LANGS = {
    "eng": "en", "dut": "nl", "fre": "fr", "ger": "de", "hun": "hu",
    "rus": "ru", "slv": "sl", "spa": "es", "swe": "sv",
}
# JMdict が「よく使う語」（EDICT の (P)）とする印
COMMON_PRI = {"news1", "ichi1", "spec1", "spec2", "gai1"}
EXPECTED_SELECTED = (20_000, 40_000)  # 取り出す語の数の、ありうる範囲（外れたら止める）


def entities(raw: bytes) -> dict[str, str]:
    """DTD の <!ENTITY 名前 "説明"> を集める"""
    head = raw[: raw.find(b"]>") + 2]
    return {
        m.group(1).decode(): m.group(2).decode("utf-8")
        for m in re.finditer(rb'<!ENTITY\s+([\w.-]+)\s+"([^"]*)"\s*>', head)
    }


def texts(parent: ET.Element, path: str) -> list[str]:
    return [t for t in ((e.text or "").strip() for e in parent.iterfind(path)) if t]


def put(rec: dict, key: str, value) -> None:
    """空でない値だけ入れる"""
    if value:
        rec[key] = value


def convert(raw: bytes) -> tuple[list[dict], dict]:
    xml = gzip.decompress(raw)
    m = re.search(rb"<!-- JMdict created: (\d{4}-\d{2}-\d{2}) -->", xml)
    if not m:
        raise RuntimeError("「JMdict created: YYYY-MM-DD」の注記が無い（版が分からない）")
    version = m.group(1).decode()
    tags = entities(xml)
    if len(tags) < 100 or "n" not in tags or "uk" not in tags:
        raise RuntimeError(f"DTD の実体（品詞などの印）が読めない: {len(tags)} 個")
    # 実体の参照（&n;）を名前（n）に置き換えてから読む。DTD は除く（展開させないため）
    start, end = xml.find(b"<!DOCTYPE"), xml.find(b"]>") + 2
    body = xml[:start] + xml[end:]
    names = {n.encode() for n in tags}
    body = re.sub(rb"&([\w.-]+);", lambda x: x.group(1) if x.group(1) in names else x.group(0), body)

    records: list[dict] = []
    total = 0
    used_tags: set[str] = set()
    other_langs: dict[str, int] = {}
    for _, el in ET.iterparse(io.BytesIO(body), events=("end",)):
        if el.tag != "entry":
            continue
        total += 1
        pri = [p for k in el.iterfind("k_ele") for p in texts(k, "ke_pri")]
        pri += [p for r in el.iterfind("r_ele") for p in texts(r, "re_pri")]
        if not pri:
            el.clear()
            continue
        rec: dict = {
            "source": DATASET, "version": version, "id": int(el.findtext("ent_seq")),
            "common": any(p in COMMON_PRI for p in pri),
        }
        kanji = []
        for k in el.iterfind("k_ele"):
            item = {"text": k.findtext("keb")}
            put(item, "pri", texts(k, "ke_pri"))
            put(item, "info", texts(k, "ke_inf"))
            used_tags.update(item.get("info", []))
            kanji.append(item)
        put(rec, "kanji", kanji)
        kana = []
        for r in el.iterfind("r_ele"):
            item = {"text": r.findtext("reb")}
            put(item, "pri", texts(r, "re_pri"))
            put(item, "info", texts(r, "re_inf"))
            put(item, "restr", texts(r, "re_restr"))
            if r.find("re_nokanji") is not None:
                item["nokanji"] = True
            used_tags.update(item.get("info", []))
            kana.append(item)
        rec["kana"] = kana
        senses = []
        for s in el.iterfind("sense"):
            sense: dict = {}
            for key in ("pos", "misc", "field", "dial"):
                put(sense, key, texts(s, key))
                used_tags.update(sense.get(key, []))
            put(sense, "info", texts(s, "s_inf"))
            put(sense, "xref", texts(s, "xref"))
            put(sense, "ant", texts(s, "ant"))
            lsource = []
            for ls in s.iterfind("lsource"):
                item = {"lang": ls.get(XML_LANG, "eng")}  # 元の言語は JMdict の ISO 639-2 のまま
                put(item, "text", (ls.text or "").strip())
                if ls.get("ls_wasei") == "y":
                    item["wasei"] = True
                if ls.get("ls_type") == "part":
                    item["partial"] = True
                lsource.append(item)
            put(sense, "lsource", lsource)
            put(sense, "stagk", texts(s, "stagk"))
            put(sense, "stagr", texts(s, "stagr"))
            gloss: dict[str, list[str]] = {}
            for g in s.iterfind("gloss"):
                text = (g.text or "").strip()
                if not text:
                    continue
                code = g.get(XML_LANG, "eng")
                if code not in GLOSS_LANGS:
                    other_langs[code] = other_langs.get(code, 0) + 1
                gloss.setdefault(GLOSS_LANGS.get(code, code), []).append(text)
            put(sense, "gloss", gloss)
            if sense:
                senses.append(sense)
        rec["senses"] = senses
        records.append(rec)
        el.clear()

    lo, hi = EXPECTED_SELECTED
    if not lo <= len(records) <= hi:
        raise RuntimeError(f"取り出した語の数が {lo:,}〜{hi:,} の外: {len(records):,}")
    nihon = [r for r in records if any(k["text"] == "日本" for k in r.get("kanji", []))]
    if not any(r["common"] and any(k["text"] == "にほん" for k in r["kana"]) for r in nihon):
        raise RuntimeError("「日本（にほん）」がよく使う語として入っていない")
    if not all(r["senses"] and any("gloss" in s for s in r["senses"]) for r in records):
        raise RuntimeError("訳の無い語がある")
    unknown = used_tags - set(tags)
    if unknown:
        raise RuntimeError(f"DTD に無い印がある: {sorted(unknown)}")
    coverage: dict[str, int] = {}
    for r in records:
        for lang in {lang for s in r["senses"] for lang in s.get("gloss", {})}:
            coverage[lang] = coverage.get(lang, 0) + 1
    if coverage.get("en") != len(records):
        raise RuntimeError(f"英語の訳の無い語がある: {len(records) - coverage.get('en', 0)}")
    return records, {
        "version": version, "entries": total, "tags": tags, "coverage": coverage, "other_langs": other_langs,
    }


def main() -> int:
    raw = cached("JMdict.gz", lambda: opener().open(URL, timeout=300).read())
    records, info = convert(raw)
    order = list(GLOSS_LANGS.values()) + sorted(set(info["coverage"]) - set(GLOSS_LANGS.values()))
    coverage = {lang: info["coverage"][lang] for lang in order if lang in info["coverage"]}
    common = sum(1 for r in records if r["common"])
    write_dataset(DATASET, records, {
        "source": DATASET,
        "name": "JMdict",
        "version": info["version"],
        "url": PAGE,
        "xml": URL,
        "selection": (
            f"JMdict の {info['entries']:,} 語のうち、頻度の印（ke_pri・re_pri）が1つでもある語。"
            f"common は news1・ichi1・spec1・spec2・gai1 のどれかがある語（{common:,} 語）"
        ),
        "languages": list(coverage),
        "gloss_coverage": coverage,
        "tags": dict(sorted(info["tags"].items())),
        "license": "CC-BY-SA-4.0",
        "license_url": LICENCE,
        "attribution": (
            f"出典：JMdict（Electronic Dictionary Research and Development Group、{PAGE}）を加工して作成。"
            "This publication has included material from the JMdict (EDICT, etc.) dictionary files in accordance "
            "with the licence provisions of the Electronic Dictionaries Research Group. See https://www.edrdg.org/"
        ),
        "update": "EDRDG のライセンスは、データを使うアプリやサーバーに定期的な更新（ウェブの辞書なら月1回以上）を求めている。"
                  "使う前に python skills/ja-vocab/scripts/ingest_jmdict.py --refresh で取り直す（python -m factory.sources で期限を確認）",
    }, raw)
    print(f"{DATASET}: {len(records):,} 語（全 {info['entries']:,} 語のうち。common {common:,} 語）", file=sys.stderr)
    print("訳の言語（その言語の訳が1つでもある語の数）: "
          + "、".join(f"{lang} {n:,}" for lang, n in coverage.items()), file=sys.stderr)
    if info["other_langs"]:
        print(f"対応表に無い訳の言語（元の3文字のまま）: {info['other_langs']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
