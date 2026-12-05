"""05 Review, 06 Deploy, 07 Operate, 08 Maintain."""
from __future__ import annotations

import shutil
import subprocess

from ..common import GENERATED, ROOT, SKILLS, read_json

KANJIUM_WORDING = "provided by Uros O. through his free database"


def review(ctx: dict) -> dict:
    checks = {}
    attr = (SKILLS / "ja-pitch-accent" / "data" / "ATTRIBUTION.md").read_text(encoding="utf-8")
    checks["kanjium_attribution"] = KANJIUM_WORDING in attr
    credits = read_json(GENERATED / "settings.json").get("credits", [])
    checks["voicevox_credit"] = any(c.startswith("VOICEVOX") for c in credits)
    ok = sum(checks.values())
    return {"status": "display_only", "summary": f"credit checks {ok}/{len(checks)}", "checks": checks}


def deploy(ctx: dict) -> dict:
    app = ROOT / "app"
    if not (app / "package.json").exists() or not shutil.which("npm"):
        return {"status": "skipped", "summary": "app/ not built yet; generated content is in app/public/generated"}
    p = subprocess.run("npm run build", cwd=app, shell=True, capture_output=True)
    if p.returncode != 0:
        return {"status": "failed", "summary": "npm run build failed",
                "log": p.stderr.decode("utf-8", "replace")[-800:]}
    return {"status": "done", "summary": "app built; served by FastAPI", "url": "http://localhost:8000/"}


def operate(ctx: dict) -> dict:
    return {"status": "display_only", "summary": "attempts stay on the learner's side (server/data/attempts)"}


def maintain(ctx: dict) -> dict:
    return {"status": "display_only", "summary": "re-diagnose (09) feeds a new radar back into 01"}
