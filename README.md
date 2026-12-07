# AISEI

**AI + Sensei** (pronounced like "I say"): a Software Factory that builds a personal pronunciation teacher for one learner, and tests it with domain knowledge before it ships.

Built at c0mpiled-15: SanFransokyo #3 (Tokyo, 2026-12-05). Today's example is Japanese (Tokyo-style) pitch accent.

## The problem

橋 (bridge) and 箸 (chopsticks) are both read *hashi*; only the pitch tells them apart. Pitch accent is taught one-on-one by a teacher's ear, and it is hard to check automatically: an ordinary code review can't tell a wrong accent from a right one, and LLMs often misremember accent numbers.

So the factory doesn't trust the agent that writes the lesson. A deterministic harness (a pitch-accent dictionary plus acoustic analysis of every audio clip) decides what ships.

## How it works

The learner's diagnosis is the spec. No human is in the loop from 01 to 06.

| Stage | What happens | Implementation |
|---|---|---|
| 01 Spec | The learner's diagnosis (a radar of 4 accent patterns) becomes `spec.json`; the weakest pattern is the target | `factory/stages/s01_spec.py` |
| 02 Design | Minimal pairs that train that pattern (e.g. 橋 / 端 / 箸) | `s02_design.py`, `skills/ja-pitch-accent/data/pairs_seed.json` |
| 03 Build | A Claude agent proposes the lesson (words, accent numbers, tips); code assembles `items.json` and renders model audio with VOICEVOX | `s03_build.py`, `factory/agent.py` |
| 04 Test | Deterministic QA, no LLM decides pass/fail (see below) | `s04_test.py` |
| Fix loop | Failures go back to the agent, which may call the skill's `lookup` to correct itself; a rule-based fixer drops clips that can't be verified. 04 re-runs, at most 3 times | `factory/fix.py` |
| 05–08 | Credit checks, deploy, operate, maintain; re-diagnosis (09) feeds a new radar back into 01 | `s05_08.py` |

### Stage 04: the harness

For every word in the generated lesson:

1. **Right pitch is marked right**: the model audio, judged with the word's correct accent, must pass.
2. **Wrong pitch is caught**: audio rendered with other accents (`perturb`) must fail.
3. **Model audio matches the dictionary**: the accent heard in the real VOICEVOX clip must equal the Kanjium value.
4. **Accent numbers match the dictionary**: every accent in `items.json` must match Kanjium.

Judging (`skills/ja-pitch-accent/scripts/judge.py`) aligns morae with pydomino, measures F0 with Praat (parselmouth), and finds where the pitch falls. The thresholds live in `skills/ja-pitch-accent/data/judge_params.json`, the only source file the fix loop may touch; the factory reverts any other source diff.

In the recorded run, 04 caught two real mistakes: the agent picked 畑 (no single accent in Kanjium), and the model clip for 舌 dropped after mora 1 where Kanjium says mora 2. The agent replaced 畑, the rule fixer dropped 舌 and its pair, and the third test passed at 100%. The `/factory` screen shows each round.

### Global and language-specific layers

- `senseicore/`: the language-independent layer. Today it holds the shared JSON contract for skill scripts (`contract.py`); F0 extraction, alignment and the VOICEVOX client still live in the skill's `judge.py` and `render.py`, and are meant to move here.
- `skills/ja-pitch-accent/`: everything specific to Japanese pitch accent, packaged as an Agent Skill (`SKILL.md` + `scripts/` + `data/`). A Japanese teacher maintains this skill instead of individual apps.

Another language or domain is a new skill with the same six scripts: `lookup`, `display`, `perturb`, `render`, `judge`, `diagnose`. Each reads one JSON object on stdin and writes one on stdout.

## YC Request for Startups

- **The $15-an-Hour Expert**: the factory takes over a pronunciation teacher's diagnosis, lesson building and drilling.
- **Own Your Intelligence / AI for the Air-Gapped Economy**: the generated app runs locally. Learner recordings are judged on the learner's machine, never stored and never sent to an external service.

## Run it

Requirements: Python 3.11–3.14 ([uv](https://docs.astral.sh/uv/) recommended) and Node.js. Optional: [VOICEVOX](https://voicevox.hiroshiba.jp/) ENGINE at `http://localhost:50021` (set `VOICEVOX_URL` to change it; without an engine the factory falls back to synthetic tones), and the `claude` CLI for live agent runs.

```bash
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -e .
```

Run the factory:

```bash
# Replay of a recorded Claude agent run (fixtures in factory/fixtures/llm/)
python -m factory.run --learner shin --no-llm

# Live agent run via `claude -p` (falls back to the fixtures on failure)
python -m factory.run --learner shin
```

Other options: `--pace <seconds>` slows the stages down for watching, `--fault` plants one wrong accent (marked `demo_fault`), `--speaker <id>` picks the VOICEVOX voice (default 30, No.7). Each run writes `factory/runs/<run_id>/` (`run.json`, `spec.json`, `plan.json`, `proposal.json`, `test_report.json`) and the lesson to `app/public/generated/`.

Watch the factory:

```bash
python -m factory.serve --port 8100
# open http://localhost:8100/?fresh=1&pace=3 and press "Run factory"
```

Use the generated practice app (play the model audio, record yourself, get scored):

```bash
cd app && npm install && npm run build && cd ..
uvicorn server.main:app --port 8000
# app: http://localhost:8000   factory screen: http://localhost:8000/factory
```

### v2 line: the factory writes the app's code (in progress)

The v2 line ([docs/SPEC-v2.md](docs/SPEC-v2.md)) builds software, not only content. An architect agent picks modules from the skills' catalog (`skills/*/skill.json`) and lays out the screens. The build agent then writes the app's routes and screens into `apps/<learner>/`, starting from `factory/scaffold/`. Stage 04 type-checks and builds that code, checks that every designed module is wired with declared props only, checks that the code makes no network calls, and validates the content against each module's schema. It also runs the v1 content checks (Kanjium and the audio). Failures go back to the agent that made them: code failures to the build agent, content failures to the content fix.

```bash
npm install                                   # shared toolchain at the repo root (once)
python -m factory.v2.run --learner shin --no-llm                # replay a recorded run
python -m factory.v2.run --learner shin --no-llm --code-fault   # replay with a planted type error
python -m factory.v2.run --learner shin                         # live agents via `claude -p`
AISEI_APP=shin uvicorn server.apps:app --port 8000              # serve apps/shin and its module endpoints
```

Tests:

```bash
uv pip install -e ".[dev]"
pytest
```

## Repository layout

```
skills/ja-pitch-accent/   SKILL.md, scripts/ (lookup display perturb render judge diagnose), data/
senseicore/               contract.py (shared stdin/stdout JSON wrapper for skill scripts)
factory/                  run.py, stages/, agent.py, fix.py, llm.py, ui/ (/factory screen), fixtures/, runs/
server/main.py            FastAPI: /api/items, /api/judge, /api/factory/run, serves app/dist
app/                      Vue 3 practice app (base template) + public/generated/ (factory output)
skills/*/modules/         v2 app modules (Vue component + optional service.py runtime endpoint + content schema)
factory/v2/, scaffold/    v2 line: design, code generation, code tests; the app shell the agent builds on
server/apps.py            v2 server: serves apps/<app_id>/dist, mounts the app's module endpoints
SPEC.md                   implementation spec (v1); docs/SPEC-v2.md is the v2 proposal
```

## Scope and limits

- Japanese, Tokyo-style, word-level accent only (judged with the particle が attached). Words with more than one accent in Kanjium are not used.
- The judge thresholds were measured on VOICEVOX audio (39 of 42 clips correct); accuracy on human voices and different microphones is not yet measured.
- Stages 05, 07 and 08 are shown on the factory screen but only partly automated.

## Team

- **Yudai** ([@silloi](https://github.com/silloi)): Japanese teacher; factory, skill, `/factory` screen.
- **Shin** ([@MakotoTY](https://github.com/MakotoTY)): Japanese learner; `senseicore`, scoring server, practice app.

## Credits

- **Kanjium** (CC BY-SA 4.0), https://github.com/mifunetoshiro/kanjium: "The pitch accent notation, verb particle data, phonetics, homonyms and other additions or modifications to EDICT, KANJIDIC or KRADFILE were provided by Uros O. through his free database." `skills/ja-pitch-accent/data/accents.txt` is the unmodified Kanjium data; files derived from it in that folder are also CC BY-SA 4.0. See `skills/ja-pitch-accent/data/ATTRIBUTION.md` and `LICENSE-kanjium.txt`.
- **EDRDG**: much of Kanjium's underlying data comes from the EDICT, KANJIDIC and KRADFILE dictionary files, the property of the Electronic Dictionary Research and Development Group, used in conformance with the Group's licence (https://www.edrdg.org/edrdg/licence.html).
- **VOICEVOX:No.7**: model audio is generated with VOICEVOX (https://voicevox.hiroshiba.jp/), character No.7.
- **pydomino** (MIT): phoneme alignment.
- **Praat** / **Parselmouth**: pitch (F0) extraction.
- **FastAPI**, **Uvicorn**: scoring server.
- **Vue**, **Vite**: practice app.
- **Claude** (Anthropic): the build agent in stage 03 and the fix loop.
