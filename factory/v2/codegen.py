"""03 Build (v2), code half: the build agent writes the app code that composes the chosen modules.

The agent gets the design, the module catalog and the scaffold contract, and replies with whole files. Only
src/app.config.ts, src/routes.ts, src/flow.ts and src/screens/*.{vue,ts} are written; everything else in the app
(shell, main.ts, build config) and every skill file stays as the scaffold and skills have it.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from .. import agent
from ..common import FACTORY, ROOT

SCAFFOLD = FACTORY / "scaffold"
APPS = ROOT / "apps"
WRITABLE = re.compile(r"^src/(app\.config\.ts|routes\.ts|flow\.ts|screens/[A-Za-z0-9_-]+\.(vue|ts))$")
FILE_BLOCK = re.compile(r"^=== FILE: (\S+) ===\n(.*?)^=== END ===$", re.S | re.M)

CONTRACT = """Scaffold contract (Vite + Vue 3 + TypeScript, strict):
- The shell (do not write it) is src/main.ts, src/shell/App.vue, src/shell/About.vue, src/shell/types.ts.
  main.ts does: import { routes } from "./routes"; adds the /about route itself; hash history.
  App.vue does: import { config } from "../app.config"; renders a header with config.subtitle and a nav built
  from config.nav (plus About), then <RouterView />.
- You write exactly these files:
  src/app.config.ts  -> import type { AppConfig } from "@shell/types";
                        export const config: AppConfig = { title, subtitle, nav: [{ to, label }] };
  src/routes.ts      -> import type { RouteRecordRaw } from "vue-router";
                        export const routes: RouteRecordRaw[] = [ { path: "/", component: Screen }, ... ];
  src/screens/<Name>.vue  one per screen in the design (<script setup lang="ts">).
  src/flow.ts        optional: shared state between screens (plain Vue reactivity, no new dependencies).
- Import modules only by their "import" path (alias @skills/...). Available packages: vue, vue-router.
- Global CSS classes from the shell: .btn (.secondary), .banner (.error), .jp (Japanese font), .mono.
  CSS variables: --bg --panel --line --ink --muted --accent --accent-soft --accent-ink --pass --fail.
  Use <style scoped> for anything else.
- Content files are served relative to the page: fetch("content/<module>/content.json"). No other network
  access: no absolute URLs, no external services, no storage of recordings."""


def module_docs(design: dict, cat: list[dict]) -> list[dict]:
    used = {m["ref"] for s in design["screens"] for m in s["modules"]}
    return [{k: m.get(k) for k in ("ref", "title", "purpose", "import", "props", "events", "content", "layout")}
            for m in cat if m["ref"] in used]


def content_summary(content: dict) -> dict:
    """What the code may rely on about the built content (pitch module)."""
    return {"groups": content["groups"],
            "words": [{"id": i["id"], "surface": i["surface"], "reading": i["reading"], "type": i["type"]}
                      for i in content["items"]],
            "target": content.get("target")}


def prompt(design: dict, cat: list[dict], content: dict) -> str:
    screens = [{k: s[k] for k in ("name", "route", "nav_label", "purpose", "modules")} for s in design["screens"]]
    return f"""You are the build agent of AISEI, a software factory that composes a language-learning app from skill
modules. Write the app code for this design.

Design: {json.dumps({"title": design["title"], "subtitle": design["subtitle"], "screens": screens}, ensure_ascii=False)}

Modules used (read their props and events; pass only declared props):
{json.dumps(module_docs(design, cat), ensure_ascii=False, indent=1)}

Content already built for this learner (pitch-minimal-pair): {json.dumps(content_summary(content), ensure_ascii=False)}
You may split the minimal-pair groups across screens with the module's "groups" prop (readings in katakana, as
listed above), or show every group by leaving it out. A screen may add a short English intro above a module and
may react to module events (for example, count passes in src/flow.ts and show progress).

{CONTRACT}

Reply with the files only, each as:
=== FILE: src/routes.ts ===
<file content>
=== END ===
"""


def fix_prompt(files: dict[str, str], failures: list[str]) -> str:
    body = "\n".join(f"=== FILE: {p} ===\n{t}\n=== END ===" for p, t in sorted(files.items()))
    return f"""You are the build agent of AISEI. The test stage (04) rejected the app code you wrote.

Failures:
{json.dumps(failures, ensure_ascii=False, indent=1)}

Your current files:
{body}

{CONTRACT}

Fix the failures. Reply with every file you change (whole content), in the same format:
=== FILE: <path> ===
<file content>
=== END ===
"""


def parse(text: str) -> tuple[dict[str, str], list[str]]:
    files, refused = {}, []
    for path, body in FILE_BLOCK.findall(text):
        if WRITABLE.match(path):
            files[path] = body.rstrip() + "\n"
        else:
            refused.append(path)
    return files, refused


def new_app(app_dir: Path) -> None:
    """Fresh copy of the scaffold (generated files and content are written afterwards)."""
    if app_dir.exists():
        shutil.rmtree(app_dir)
    shutil.copytree(SCAFFOLD, app_dir)


def write(app_dir: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        p = app_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")


def generated_files(app_dir: Path) -> dict[str, str]:
    out = {}
    for p in sorted((app_dir / "src").rglob("*")):
        rel = p.relative_to(app_dir).as_posix()
        if p.is_file() and WRITABLE.match(rel):
            out[rel] = p.read_text(encoding="utf-8")
    return out


def build(ctx: dict, app_dir: Path, design: dict, cat: list[dict], content: dict) -> dict:
    res = agent.call("code", prompt(design, cat, content), ctx, as_text=True, timeout=600)
    files, refused = parse(res["response"]["text"])
    write(app_dir, files)
    return {"files": sorted(files), "refused": refused, "source": res["source"]}


def fix(ctx: dict, app_dir: Path, failures: list[str], n: int) -> dict:
    name = f"code_fix_{n}"
    if not agent.available(ctx, name):
        return {"files": [], "refused": [], "source": None}
    res = agent.call(name, fix_prompt(generated_files(app_dir), failures), ctx, as_text=True, timeout=600)
    files, refused = parse(res["response"]["text"])
    write(app_dir, files)
    return {"files": sorted(files), "refused": refused, "source": res["source"]}
