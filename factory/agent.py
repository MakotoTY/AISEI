"""Build agent (Claude via `claude -p`) for 03 and the fix loop.

The agent proposes practice content from its own knowledge; it never sees Kanjium or the tests.
In the fix loop it may call the skill's lookup.py (and nothing else).
--record saves each real response to fixtures/llm/<name>.json; --no-llm replays them.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess

from .common import FIXTURES, ROOT, now, read_json, write_json

LOOKUP = "skills/ja-pitch-accent/scripts/lookup.py"
FIX_TOOLS = ["--tools", "Bash", "--allowedTools", f"Bash(python3 {LOOKUP}:*)", "Bash(printf:*)"]


class AgentUnavailable(RuntimeError):
    pass


def _key(ctx: dict, name: str) -> str:
    return ctx.get("fixture_prefix", "") + name  # e.g. "v2/" keeps the v2 line's recordings apart


def _fixture(name: str):
    p = FIXTURES / "llm" / f"{name}.json"
    return read_json(p) if p.exists() else None


def available(ctx: dict, name: str) -> bool:
    return (not ctx["no_llm"] and bool(shutil.which("claude"))) or _fixture(_key(ctx, name)) is not None


def call(name: str, prompt: str, ctx: dict, tools: list[str] | None = None, timeout: int = 300,
         as_text: bool = False) -> dict:
    """Return {"response": <json>, "source": "llm"|"recording", ...}. as_text=True: response is {"text": <reply>}."""
    name = _key(ctx, name)
    if ctx["no_llm"] or not shutil.which("claude"):
        rec = _fixture(name)
        if rec is None:
            raise AgentUnavailable(name)
        return {**rec, "source": "recording"}
    # prompt first: --tools / --allowedTools take a variable number of values
    cmd = ["claude", "-p", prompt, "--no-session-persistence", "--output-format", "json",
           *(tools if tools is not None else ["--tools", ""])]
    p = subprocess.run(cmd, capture_output=True, timeout=timeout, cwd=ROOT)
    try:
        envelope = json.loads(p.stdout.decode("utf-8"))
        text = envelope.get("result", "")
        if envelope.get("is_error") or p.returncode != 0 or not text.strip():
            raise ValueError(text[:300] or f"exit {p.returncode}")
        if as_text:
            response = {"text": text}
        else:
            m = re.search(r"\{.*\}", text, re.S)
            response = json.loads(m.group(0))
    except (ValueError, AttributeError, json.JSONDecodeError) as e:
        rec = _fixture(name)
        if rec is None:
            raise AgentUnavailable(f"{name}: {e}") from e
        return {**rec, "source": "recording (live call failed)"}
    out = {"name": name, "recorded": now(), "prompt": prompt, "response": response,
           "cost_usd": envelope.get("total_cost_usd"), "turns": envelope.get("num_turns")}
    if ctx.get("record"):
        write_json(FIXTURES / "llm" / f"{name}.json", out)
    return {**out, "source": "llm"}


def build_prompt(spec: dict, plan: dict, skill_md: str) -> str:
    return f"""You are the build agent of AISEI, a software factory that builds a pitch-accent trainer for one learner.

Skill notes (Japanese Tokyo-style pitch accent):
{skill_md}

The dictionary tool (lookup.py) is NOT available in this step. Propose from your own knowledge; a separate QA
stage will verify every number against a dictionary and against audio, so do not hedge.

Learner spec: {json.dumps({k: spec[k] for k in ("target", "confusions", "practice_policy")}, ensure_ascii=False)}

Propose {plan.get("n_groups", 5)} minimal-pair groups (same reading, different accent) of common words that train the
weakest pattern ({spec["target"]["label"]}). Each group has 2-3 words with single-kanji or two-kanji surfaces and
2-3 mora readings. For each word give the Tokyo accent nucleus number (0 = heiban).
Also give one short learner tip in Japanese per group (no accent numbers in tips).

Reply with one JSON object only:
{{"groups":[{{"reading":"ハシ","items":[{{"surface":"橋","accent":2}}]}}],"tips":{{"ハシ":"..."}}}}"""


def fix_prompt(proposal: dict, failures: list[dict]) -> str:
    return f"""You are the build agent of AISEI. The QA stage (04) rejected some of your proposed practice words.

Your proposal: {json.dumps(proposal, ensure_ascii=False)}

Failures found by QA: {json.dumps(failures, ensure_ascii=False)}

You may now check words in the dictionary with the skill's lookup script, for example:
printf '%s' '{{"mode":"entry","surface":"橋","reading":"ハシ"}}' | python3 {LOOKUP}
It returns entries with "accent" lists. Use only that tool. Fix the failing words (correct the accent, or replace
or drop the word; every group must keep at least two words with different accents).

Reply with the full corrected proposal as one JSON object only, same shape as before."""


def failures_for_agent(report: dict, items: list[dict]) -> list[dict]:
    """What QA tells the agent: which word failed which check (not the dictionary answer)."""
    by_id = {it["id"]: it for it in items}
    msg = {"accent_matches_kanjium": "accent disagrees with the dictionary",
           "in_kanjium": "not in the dictionary with a single accent",
           "minimal_pair": "no partner with a different accent in its group",
           "unique_id": "duplicate reading and accent",
           "fields": "missing fields", "moras": "reading does not split into morae"}
    out = []
    for p in report["consistency"]["problems"]:
        it = by_id.get(p["item_id"], {})
        out.append({"surface": it.get("surface"), "reading": it.get("reading"),
                    "proposed_accent": it.get("accent"), "problem": msg.get(p["check"], p["check"])})
    for m in report["model_vs_kanjium"]["mismatches"]:
        it = by_id.get(m["item_id"], {})
        out.append({"surface": it.get("surface"), "reading": it.get("reading"), "proposed_accent": it.get("accent"),
                    "problem": f"model audio was heard as accent {m['estimated']}"})
    return out


def save_proposal(ctx: dict, proposal: dict, tag: str) -> None:
    write_json(ctx["dir"] / f"proposal{tag}.json", proposal)
