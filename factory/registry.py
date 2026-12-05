"""Skill list from the frontmatter of skills/*/SKILL.md (no YAML dependency)."""
from __future__ import annotations

from .common import SKILLS


def _frontmatter(text: str) -> dict:
    if not text.startswith("---"):
        return {}
    body = text.split("---", 2)[1]
    out: dict = {}
    parent = None
    for line in body.splitlines():
        if not line.strip():
            continue
        key, _, val = line.strip().partition(":")
        val = val.strip()
        if line.startswith((" ", "\t")) and parent is not None:
            out[parent][key] = val
        elif val:
            out[key], parent = val, None
        else:
            out[key], parent = {}, key
    return out


def skills() -> list[dict]:
    found = []
    for md in sorted(SKILLS.glob("*/SKILL.md")):
        fm = _frontmatter(md.read_text(encoding="utf-8"))
        if fm.get("name") != md.parent.name:
            continue
        scripts = sorted(p.stem for p in (md.parent / "scripts").glob("*.py") if not p.stem.startswith("_"))
        found.append({**fm, "path": str(md.parent.relative_to(SKILLS.parent)), "scripts": scripts})
    return found
