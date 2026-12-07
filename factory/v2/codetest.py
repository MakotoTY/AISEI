"""04 Test (v2), code and content-contract layers. Deterministic only.

1. Build gate: vue-tsc --noEmit, vite build.
   Wiring: every screen of the design exists, is routed, and renders its modules with declared props only.
   Privacy: generated code reaches no network but its own content and module endpoints.
2. Content contracts: each module's content file validates against its content.schema.json, and readings the
   code names exist in the content.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from ..common import ROOT, SKILLS, read_json
from . import schema
from .codegen import generated_files

BIN = ROOT / "node_modules" / ".bin"
SKIP_ATTRS = {"class", "style", "key", "ref", "id"}
NETWORK = re.compile(r"https?://|sendBeacon|WebSocket|XMLHttpRequest|EventSource")
KATAKANA_LIT = re.compile(r"""["'`]([ァ-ヶー]{2,})["'`]""")


def _run(cmd: list[str], cwd: Path, timeout: int = 300) -> tuple[int, str]:
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=timeout)
    return p.returncode, (p.stdout + p.stderr).decode("utf-8", "replace")


def build_gate(app_dir: Path) -> tuple[dict, list[str]]:
    code, out = _run([str(BIN / "vue-tsc"), "--noEmit", "-p", "."], app_dir)
    if code != 0:
        errs = [ln.strip() for ln in out.splitlines() if "error TS" in ln][:12] or [out.strip()[-800:]]
        return {"type check": False, "vite build": False}, [f"vue-tsc: {e}" for e in errs]
    code, out = _run([str(BIN / "vite"), "build", "--emptyOutDir"], app_dir)
    if code != 0:
        tail = [ln for ln in out.splitlines() if ln.strip()][-8:]
        return {"type check": True, "vite build": False}, ["vite build: " + " | ".join(tail)]
    return {"type check": True, "vite build": True}, []


def _camel(attr: str) -> str:
    return re.sub(r"-([a-z])", lambda m: m.group(1).upper(), attr)


def tag_props(source: str, ident: str) -> list[list[str]] | None:
    """Prop names bound on each <Ident ...> in the template, or None if the tag is never rendered."""
    tpl = source.split("<template", 1)[1] if "<template" in source else ""
    uses = re.findall(rf"""<{ident}((?:\s+[^\s=>/]+(?:\s*=\s*(?:"[^"]*"|'[^']*'))?)*)\s*/?>""", tpl)
    if not uses:
        return None
    out = []
    for attrs in uses:
        attrs = re.sub(r"\"[^\"]*\"|'[^']*'", '""', attrs)
        names = []
        for a in re.findall(r"(?:^|\s)([:@#]?[A-Za-z][\w:.-]*)(?==|\s|$)", attrs):
            if a.startswith(("@", "#", "v-on:", "v-slot")) or (a.startswith("v-") and not a.startswith("v-bind:")):
                continue
            name = _camel(a.split(":", 1)[-1] if a.startswith(("v-bind:", ":")) else a)
            if name not in SKIP_ATTRS:
                names.append(name)
        out.append(names)
    return out


def wiring(app_dir: Path, design: dict, cat: list[dict]) -> list[str]:
    by_ref = {m["ref"]: m for m in cat}
    files = generated_files(app_dir)
    routes = files.get("src/routes.ts", "")
    errs = []
    if "src/app.config.ts" not in files:
        errs.append("src/app.config.ts is missing")
    for s in design["screens"]:
        rel = f"src/screens/{s['name']}.vue"
        src = files.get(rel)
        if src is None:
            errs.append(f"screen {s['name']}: {rel} is missing")
            continue
        if not re.search(rf"""path:\s*["']{re.escape(s['route'])}["']""", routes):
            errs.append(f"screen {s['name']}: route '{s['route']}' is not in src/routes.ts")
        if not re.search(rf"""from\s+["']\./screens/{s['name']}\.vue["']""", routes):
            errs.append(f"screen {s['name']}: src/routes.ts does not import ./screens/{s['name']}.vue")
        for m in s["modules"]:
            mod = by_ref[m["ref"]]
            imp = re.search(rf"""import\s+(\w+)\s+from\s+["']{re.escape(mod['import'])}["']""", src)
            if not imp:
                errs.append(f"screen {s['name']}: module {m['ref']} is not imported from {mod['import']}")
                continue
            uses = tag_props(src, imp.group(1))
            if uses is None:
                errs.append(f"screen {s['name']}: module {m['ref']} is imported but never rendered")
                continue
            declared = set(mod.get("props", {}))
            for names in uses:
                for n in names:
                    if n not in declared:
                        errs.append(f"screen {s['name']}: {m['ref']} has no prop '{n}' (declared: {sorted(declared)})")
    return errs


def privacy(app_dir: Path) -> list[str]:
    errs = []
    for rel, text in generated_files(app_dir).items():
        for m in NETWORK.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            errs.append(f"{rel}:{line}: network access '{m.group(0)}' is not allowed in generated code")
    return errs


def content_contracts(app_dir: Path, design: dict, cat: list[dict]) -> list[str]:
    by_ref = {m["ref"]: m for m in cat}
    errs = []
    for ref in sorted({m["ref"] for s in design["screens"] for m in s["modules"]}):
        mod = by_ref[ref]
        spec = read_json(SKILLS / mod["skill"] / "skill.json")
        schema_path = SKILLS / mod["skill"] / spec["content_types"][mod["content"]["type"]]
        file = app_dir / "public" / mod["content"]["file"]
        if not file.is_file():
            errs.append(f"{ref}: content file {mod['content']['file']} is missing")
            continue
        errs += [f"{ref}: {e}" for e in schema.validate(read_json(file), read_json(schema_path))[:10]]
    return errs


def readings_exist(app_dir: Path) -> list[str]:
    """Readings named in the code (e.g. a groups prop) must exist in the built content."""
    f = app_dir / "public" / "content" / "pitch-minimal-pair" / "content.json"
    if not f.is_file():
        return []
    groups = set(read_json(f)["groups"])
    errs = []
    for rel, text in generated_files(app_dir).items():
        for r in sorted(set(KATAKANA_LIT.findall(text))):
            if r not in groups:
                errs.append(f"{rel}: reading '{r}' is not a group in the built content {sorted(groups)}")
    return errs


def run(app_dir: Path, design: dict, cat: list[dict]) -> dict:
    checks, failures = build_gate(app_dir)
    w = wiring(app_dir, design, cat)
    p = privacy(app_dir)
    c = content_contracts(app_dir, design, cat)
    r = readings_exist(app_dir)
    checks.update({"modules wired": not w, "no network in code": not p, "content schema": not c,
                   "readings exist": not r})
    failures += w + p + c + r
    return {"pass": not failures, "checks": checks, "failures": failures}
