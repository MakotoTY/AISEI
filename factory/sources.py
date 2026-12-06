"""Data-source upkeep shared by every skill (stage 08, maintenance).

Each skill may declare `skills/<skill>/sources.json`:
  sources[].kind  "fixed"  - a pinned table (official notice, dated PDF); checked by hash
                  "living" - a dataset that keeps changing; may carry an update_obligation
                             {"by": "<licence>", "max_age_days": N}
  refresh         command that re-fetches living sources and rebuilds the skill's outputs; it writes
                  skills/<skill>/data/sources.lock.json ({"sources": {id: {"fetched": "YYYY-MM-DD", ...}}})

python -m factory.sources            report every source; exit 1 if an obligation is overdue or a pin broke
python -m factory.sources --refresh  run the refresh command of each skill that is due, then report again
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import shlex
import subprocess
import sys

from .common import ROOT, SKILLS


def _sha(path) -> str:
    b = path.read_bytes()
    return hashlib.sha256(b[3:] if b.startswith(b"\xef\xbb\xbf") else b).hexdigest()


def manifests() -> list[dict]:
    out = []
    for p in sorted(SKILLS.glob("*/sources.json")):
        m = json.loads(p.read_text(encoding="utf-8"))
        lock_p = p.parent / "data" / "sources.lock.json"
        m["_lock"] = json.loads(lock_p.read_text(encoding="utf-8")) if lock_p.exists() else {"sources": {}}
        out.append(m)
    return out


def status(today: datetime.date | None = None) -> list[dict]:
    today = today or datetime.date.today()
    rows = []
    for m in manifests():
        for s in m["sources"]:
            row = {"skill": m["skill"], "id": s["id"], "kind": s["kind"], "license": s.get("license", "")}
            if s["kind"] == "fixed":
                raw = ROOT / s["raw"]
                row["state"] = ("missing" if not raw.exists() else
                                "ok" if _sha(raw) == s["sha256_no_bom"] else "pin_broken")
            else:
                rec = m["_lock"]["sources"].get(s["id"], {})
                fetched = rec.get("fetched")
                row["version"], row["fetched"] = rec.get("version"), fetched
                ob = s.get("update_obligation")
                if not fetched:
                    row["state"] = "never" if ob else "ok"
                elif ob:
                    age = (today - datetime.date.fromisoformat(fetched)).days
                    due = datetime.date.fromisoformat(fetched) + datetime.timedelta(days=ob["max_age_days"])
                    row["due"], row["by"] = due.isoformat(), ob["by"]
                    row["state"] = "overdue" if age > ob["max_age_days"] else "ok"
                else:
                    row["state"] = "ok"
            rows.append(row)
    return rows


def refresh_due(rows: list[dict]) -> list[str]:
    due = {r["skill"] for r in rows if r["state"] in ("overdue", "never")}
    ran = []
    for m in manifests():
        if m["skill"] in due and m.get("refresh"):
            cmd = shlex.split(m["refresh"])
            if cmd[0] in ("python", "python3"):
                cmd[0] = sys.executable
            print("$", " ".join(cmd), file=sys.stderr)
            subprocess.run(cmd, check=True, cwd=ROOT)
            ran.append(m["skill"])
    return ran


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    rows = status()
    if a.refresh:
        ran = refresh_due(rows)
        rows = status()
        # TODO(v2 stage 08): re-run stage 04 for every app built with a refreshed skill
        print(f"refreshed: {', '.join(ran) or 'nothing due'}", file=sys.stderr)
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        for r in rows:
            extra = f" version {r['version']} fetched {r['fetched']} due {r.get('due', '-')}" if r["kind"] == "living" else ""
            print(f"{r['state']:<10} {r['skill']}/{r['id']} ({r['kind']}){extra}")
    bad = [r for r in rows if r["state"] in ("overdue", "never", "pin_broken", "missing")]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
