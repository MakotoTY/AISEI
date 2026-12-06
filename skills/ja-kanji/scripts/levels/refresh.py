#!/usr/bin/env python3
"""Rebuild skills/ja-kanji/data/kanji_levels.csv from its sources (see ../../sources.json).

Default: re-download the living sources (KANJIDIC2, JMdict, JMnedict; the EDRDG licence requires
regular updates), verify the fixed raw tables against their pinned hashes, rebuild the levels,
and write data/sources.lock.json (fetch date, version, hash per source).
--fixed also re-extracts the fixed tables from the official PDFs / pinned Wikipedia revision
(needs Node + `npm install` in this folder) and fails if any hash changed.
--offline reuses the cache instead of downloading.

Usage (repo root): python3 skills/ja-kanji/scripts/levels/refresh.py [--fixed] [--offline]
"""
from __future__ import annotations

import argparse
import datetime
import gzip
import hashlib
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent.parent
ROOT = SKILL.parent.parent
CACHE = SKILL / ".cache"
DATA = SKILL / "data"
USER_AGENT = "aisei-data-refresh/0.1 (+https://github.com/MakotoTY/AISEI)"


def sha256_no_bom(path: Path) -> str:
    b = path.read_bytes()
    return hashlib.sha256(b[3:] if b.startswith(b"\xef\xbb\xbf") else b).hexdigest()


def download(url: str, dest: Path, offline: bool) -> Path:
    if offline and dest.exists():
        return dest
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=300) as r:
        dest.write_bytes(r.read())
    return dest


def edrdg_version(path: Path) -> str | None:
    with gzip.open(path, "rb") as f:
        head = f.read(400_000).decode("utf-8", "replace")
    m = (re.search(r"<date_of_creation>([\d-]+)</date_of_creation>", head)
         or re.search(r"<!-- \w+ created: ([\d-]+) -->", head))
    return m.group(1) if m else None


def run(cmd: list[str]) -> None:
    print("$", " ".join(cmd), file=sys.stderr)
    subprocess.run(cmd, check=True, cwd=ROOT)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixed", action="store_true", help="re-extract the fixed tables and check their hashes")
    ap.add_argument("--offline", action="store_true", help="use cached downloads")
    a = ap.parse_args()
    manifest = json.loads((SKILL / "sources.json").read_text(encoding="utf-8"))
    CACHE.mkdir(exist_ok=True)
    today = datetime.date.today().isoformat()
    lock: dict = {"generated": today, "sources": {}}
    ok = True

    for s in manifest["sources"]:
        if s["kind"] != "fixed":
            continue
        raw = ROOT / s["raw"]
        if a.fixed:
            kind, table = s["extract"].split(":")
            src = download(s["file"], CACHE / f"{s['id']}.{'pdf' if kind == 'pdf' else 'html'}", a.offline)
            if kind == "pdf":
                run(["node", str(HERE / "extract_pdf.cjs"), table, str(src), str(raw)])
            else:
                run([sys.executable, str(HERE / "extract_hyogai.py"), str(src), str(raw)])
        digest = sha256_no_bom(raw)
        same = digest == s["sha256_no_bom"]
        ok &= same
        print(f"{s['id']}: {'hash OK' if same else 'HASH CHANGED ' + digest}", file=sys.stderr)
        lock["sources"][s["id"]] = {"kind": "fixed", "sha256_no_bom": digest, "matches_pin": same}

    living = {}
    for s in manifest["sources"]:
        if s["kind"] != "living":
            continue
        path = download(s["file"], CACHE / Path(s["file"]).name, a.offline)
        living[s["id"]] = path
        lock["sources"][s["id"]] = {"kind": "living", "fetched": today if not a.offline else None,
                                    "version": edrdg_version(path),
                                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        print(f"{s['id']}: version {lock['sources'][s['id']]['version']}", file=sys.stderr)
    if a.offline:  # keep previous fetch dates when nothing was downloaded
        prev = DATA / "sources.lock.json"
        if prev.exists():
            old = json.loads(prev.read_text(encoding="utf-8"))["sources"]
            for sid, rec in lock["sources"].items():
                if rec.get("kind") == "living":
                    rec["fetched"] = old.get(sid, {}).get("fetched")

    work = CACHE / "work"
    run([sys.executable, str(HERE / "extract_edrdg.py"), "--kanjidic", str(living["kanjidic2"]),
         "--jmdict", str(living["jmdict"]), "--jmnedict", str(living["jmnedict"]), "--out", str(work)])
    build = subprocess.run([sys.executable, str(HERE / "build_levels.py"), "--raw", str(DATA / "raw"),
                            "--work", str(work), "--out", str(DATA)], cwd=ROOT)
    ok &= build.returncode == 0
    report = json.loads((DATA / "build_report.json").read_text(encoding="utf-8"))
    lock["build_ok"] = build.returncode == 0
    lock["levels"] = report.get("levels")
    lock["with_sub"] = report.get("with_sub")
    with open(DATA / "sources.lock.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(lock, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("refresh:", "OK" if ok else "FAILED", file=sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
