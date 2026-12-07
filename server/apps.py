"""Server for an app the v2 factory generated (docs/SPEC-v2.md).

Run from the repo root:  AISEI_APP=<app_id> uvicorn server.apps:app --port 8000
(without AISEI_APP it serves the app named in apps/latest.json)

Serves apps/<app_id>/dist and mounts each module's runtime service at /api/m/<skill>/<module>.
The /factory screen and its run files are served as in server/main.py.
"""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from server.main import factory_run, factory_screen, run_artifact

ROOT = Path(__file__).resolve().parents[1]
APPS = ROOT / "apps"
SKILLS = ROOT / "skills"


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def app_id() -> str:
    if os.environ.get("AISEI_APP"):
        return os.environ["AISEI_APP"]
    latest = APPS / "latest.json"
    if latest.is_file():
        return _read_json(latest)["app_id"]
    raise SystemExit("set AISEI_APP=<app_id> (no apps/latest.json yet)")


def module_spec(ref: str) -> dict:
    """'ja-pitch-accent/pitch-minimal-pair' -> its entry in skills/<skill>/skill.json."""
    skill, mod = ref.split("/", 1)
    spec = _read_json(SKILLS / skill / "skill.json")
    return next(m for m in spec["modules"] if m["id"] == mod)


def load_service(ref: str, app_dir: Path):
    """Import the module's service.py and build its router for this app, or None if it has none."""
    spec = module_spec(ref)
    if not spec.get("service"):
        return None
    path = SKILLS / ref.split("/", 1)[0] / spec["service"]
    loader = importlib.util.spec_from_file_location(f"aisei_service_{ref.replace('/', '_').replace('-', '_')}", path)
    mod = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(mod)
    return mod.router(app_dir)


def create(aid: str) -> FastAPI:
    app_dir = APPS / aid
    manifest = _read_json(app_dir / "public" / "content" / "app.json")
    api = FastAPI(title=f"AISEI app {aid}")

    @api.get("/api/health")
    def health() -> dict:
        return {"ok": True, "app_id": aid, "modules": manifest["modules"], "built": (app_dir / "dist").is_dir()}

    for ref in manifest["modules"]:
        router = load_service(ref, app_dir)
        if router is not None:
            api.include_router(router, prefix=f"/api/m/{ref}")

    api.get("/api/factory/run")(factory_run)
    api.get("/runs/{rel:path}")(run_artifact)
    api.get("/factory")(factory_screen)

    dist = app_dir / "dist"
    if dist.is_dir():
        api.mount("/", StaticFiles(directory=dist, html=True), name="app")
    return api


app = create(app_id())
