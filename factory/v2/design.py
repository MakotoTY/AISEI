"""02 Design (v2): the architect agent picks modules from the skill catalog and lays out screens -> design.json.

Deterministic checks decide whether the design is usable: modules exist, their runtime needs are met by the
learner's device, the target axis is covered, routes and props are valid.
"""
from __future__ import annotations

import json
import re

from .. import agent
from ..common import FIXTURES, SKILLS, read_json, write_json

NAME = re.compile(r"^[A-Z][A-Za-z0-9]{1,30}$")
ROUTE = re.compile(r"^/[a-z0-9-]*$")


def catalog() -> list[dict]:
    """Every module of every v2 skill, as the agents see it."""
    out = []
    for path in sorted(SKILLS.glob("*/skill.json")):
        s = read_json(path)
        for m in s.get("modules", []):
            out.append({"ref": f"{s['name']}/{m['id']}", "skill": s["name"], **m})
    return out


def profile(learner: str) -> dict:
    p = FIXTURES / learner / "profile.json"
    return read_json(p) if p.exists() else {"mic": True}


def capabilities(prof: dict) -> set[str]:
    return {"server", "tts"} | ({"mic"} if prof.get("mic") else set())


def prompt(spec: dict, prof: dict, cat: list[dict], errors: list[str] | None = None) -> str:
    mods = [{k: m.get(k) for k in ("ref", "title", "purpose", "props", "events", "needs", "provides_axes", "layout")}
            for m in cat]
    redo = (f"\nYour previous design failed these checks; fix them:\n{json.dumps(errors, ensure_ascii=False)}\n"
            if errors else "")
    return f"""You are the architect agent of AISEI, a software factory that builds a personal language-learning app
for one learner by composing app modules from skills. Design the app: its screens, which module goes on which
screen, and the props each module gets.

Learner spec: {json.dumps({k: spec.get(k) for k in ("target", "summary", "practice_policy")}, ensure_ascii=False)}
Learner profile: {json.dumps(prof, ensure_ascii=False)}
Module catalog: {json.dumps(mods, ensure_ascii=False)}

Rules:
- Use only modules from the catalog. A module whose "needs" the learner's device cannot meet must not be used.
- At least one module must provide the learner's target axis ({spec["target"]["axis"]}).
- 1 to 4 screens. Each screen: "name" (PascalCase, used as the component name), "route" ("/" for the first
  screen, lowercase otherwise; "/about" is reserved), "nav_label" (English, 1-2 words), "purpose" (one sentence),
  "modules": [{{"ref": "<catalog ref>", "props": {{...}}}}]. Only props the module declares.
- Do not put word lists or readings in props here; the build stage picks them once the content exists.
- Learner-facing labels are English; the practice content itself is Japanese.
{redo}
Reply with one JSON object only:
{{"title":"...","subtitle":"...","rationale":"one sentence","screens":[{{"name":"Practice","route":"/","nav_label":"Practice","purpose":"...","modules":[{{"ref":"...","props":{{}}}}]}}]}}"""


def check(design: dict, spec: dict, cat: list[dict], caps: set[str]) -> list[str]:
    errs: list[str] = []
    by_ref = {m["ref"]: m for m in cat}
    for k in ("title", "subtitle"):
        if not isinstance(design.get(k), str) or not design[k].strip():
            errs.append(f"'{k}' must be a non-empty string")
    screens = design.get("screens")
    if not isinstance(screens, list) or not 1 <= len(screens) <= 4:
        return errs + ["'screens' must list 1 to 4 screens"]
    names, routes, axes = set(), set(), set()
    for s in screens:
        n, r = s.get("name", ""), s.get("route", "")
        if not NAME.match(n) or n in names:
            errs.append(f"screen name '{n}' must be unique PascalCase")
        if not ROUTE.match(r) or r in routes or r == "/about":
            errs.append(f"route '{r}' of {n} must be unique, lowercase, start with '/', and not be /about")
        names.add(n)
        routes.add(r)
        if not s.get("nav_label"):
            errs.append(f"screen {n} needs a nav_label")
        for m in s.get("modules", []):
            mod = by_ref.get(m.get("ref"))
            if not mod:
                errs.append(f"screen {n}: module '{m.get('ref')}' is not in the catalog")
                continue
            missing = set(mod.get("needs", [])) - caps
            if missing:
                errs.append(f"screen {n}: {m['ref']} needs {sorted(missing)}, which the learner's device lacks")
            bad = set(m.get("props", {})) - set(mod.get("props", {}))
            if bad:
                errs.append(f"screen {n}: {m['ref']} has no props {sorted(bad)}")
            axes |= set(mod.get("provides_axes", []))
    if "/" not in routes:
        errs.append("one screen must have route '/'")
    if spec["target"]["axis"] not in axes:
        errs.append(f"no module provides the target axis {spec['target']['axis']}")
    return errs


def default_design(spec: dict, cat: list[dict], caps: set[str]) -> dict:
    """Used only when no agent (live or recorded) is available: one screen per usable module."""
    usable = [m for m in cat if set(m.get("needs", [])) <= caps]
    screens = [{"name": "Practice" if i == 0 else f"Module{i}", "route": "/" if i == 0 else f"/m{i}",
                "nav_label": m["title"].split()[0], "purpose": m["purpose"], "modules": [{"ref": m["ref"], "props": {}}]}
               for i, m in enumerate(usable)]
    return {"title": "AISEI", "subtitle": f"{spec['target']['label']} practice", "rationale": "default layout",
            "screens": screens}


def run(ctx: dict) -> dict:
    spec, cat = ctx["spec"], catalog()
    prof = profile(ctx["learner"])
    caps = capabilities(prof)
    design, errors, by = None, None, "default"
    for attempt in (1, 2):
        name = "design" if attempt == 1 else "design_redo"
        if not agent.available(ctx, name):
            break
        try:
            res = agent.call(name, prompt(spec, prof, cat, errors), ctx)
        except agent.AgentUnavailable:
            break
        design, by = res["response"], f"architect agent ({res['source']})"
        errors = check(design, spec, cat, caps)
        if not errors:
            break
    if design is None or errors:
        if errors:
            ctx["log"].iteration(stage="02", result="fail", detected=errors, fix="default layout")
        design, by = default_design(spec, cat, caps), "default layout"
        errors = check(design, spec, cat, caps)
    if errors:
        raise RuntimeError(f"design checks failed: {errors}")
    design["written_by"] = by
    design["capabilities"] = sorted(caps)
    write_json(ctx["dir"] / "design.json", design)
    refs = sorted({m["ref"] for s in design["screens"] for m in s["modules"]})
    return {"summary": f"{len(design['screens'])} screens, modules {', '.join(r.split('/')[1] for r in refs)} ({by})",
            "artifacts": ["design.json"], "design": design,
            "checks": {"modules exist": True, "device can run them": True, "target axis covered": True}}
