"""Fetch/cache/write helpers for ja-vocab data (same interface as yasashii-refs scripts/common.py).

write_dataset also records the fetch in data/sources.lock.json, read by `python -m factory.sources`.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
CACHE = SKILL / ".cache"
DATA = SKILL / "data"
USER_AGENT = "aisei-data-refresh/0.1 (+https://github.com/MakotoTY/AISEI)"

_fetched: set[str] = set()


def opener() -> urllib.request.OpenerDirector:
    op = urllib.request.build_opener()
    op.addheaders = [("User-Agent", USER_AGENT)]
    return op


def cached(name: str, fetch) -> bytes:
    """Use .cache/<name> if present; download with fetch() when missing or with --refresh."""
    CACHE.mkdir(exist_ok=True)
    path = CACHE / name
    if path.exists() and "--refresh" not in sys.argv:
        return path.read_bytes()
    data = fetch()
    path.write_bytes(data)
    _fetched.add(name)
    return data


def _write_json(path: Path, obj) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def write_dataset(dataset_id: str, records: list[dict], meta: dict, source_bytes: bytes) -> None:
    DATA.mkdir(exist_ok=True)
    with open(DATA / f"{dataset_id}.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n")
    today = datetime.date.today().isoformat()
    digest = hashlib.sha256(source_bytes).hexdigest()
    _write_json(DATA / f"{dataset_id}.meta.json",
                {**meta, "records": len(records), "source_sha256": digest, "generated": today})
    lock_p = DATA / "sources.lock.json"
    lock = json.loads(lock_p.read_text(encoding="utf-8")) if lock_p.exists() else {"sources": {}}
    prev = lock["sources"].get(dataset_id, {})
    lock["generated"] = today
    lock["sources"][dataset_id] = {
        "kind": "living",
        "fetched": today if _fetched or not prev.get("fetched") else prev["fetched"],
        "version": meta.get("version"),
        "sha256": digest,
    }
    _write_json(lock_p, lock)
