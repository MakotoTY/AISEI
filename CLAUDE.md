# AISEI

Built at c0mpiled-15 (2026-12-05). The hackathon is over; `SPEC.md` describes the submitted v1. The direction from here is `docs/SPEC-v2.md` (a factory that composes apps from skills: Factory / Skills / App layers). This file holds the working agreements for implementation.

## Project

AISEI (AI + Sensei, pronounced the same as "I say") is a Software Factory that builds teacher apps for learners. The star we show the judges is the factory (stages 01–08), not the app. "Software Factory" here means: a spec drives agents that build the product, and a harness (not human review) decides whether it ships (SPEC §0). The app is a fixed base template; the factory only swaps out `items.json`, the model audio, and the settings. Diagnosis is not a required entry point of the factory; it is one of today's example applications, and it is performed by the produced app. Today's implementation example is Japanese (Tokyo-style) pitch accent. We do not claim support for all languages. We position other languages as something the design lets us add later as skills.

## Repository layout and ownership

The GitHub repository is https://github.com/MakotoTY/AISEI (`main`). The layout below is v1 (SPEC §1); v2's target layout is in `docs/SPEC-v2.md` §1. The front end is Vue 3 + Vite.

```
<repo>/
├── README.md  SPEC.md  CLAUDE.md  pyproject.toml  .gitattributes
├── .claude/skills/ja-pitch-accent -> ../../skills/ja-pitch-accent
├── skills/ja-pitch-accent/   # SKILL.md, scripts/, data/
├── senseicore/               # audio, f0, align, voicevox, radar, contract
├── factory/                  # run.py, stages/, runs/<run_id>/
├── server/main.py            # FastAPI
└── app/                      # base template + public/generated/
```

During the hackathon Yudai (GitHub: silloi) owned `factory/` and `skills/`, and Shin (GitHub: MakotoTY, the repository owner) owned `senseicore/`, `server/` and `app/`. Since 2026-12-06 Yudai develops alone, and every folder may be changed. The shared contracts below still describe v1; change them deliberately (v2 replaces several of them).

Data sources: each skill declares its sources in `skills/<skill>/sources.json`. `python -m factory.sources` reports overdue updates (the EDRDG licence requires KANJIDIC2/JMdict to be refreshed regularly) and broken pins. XML ingests need a Python with `pyexpat` (`.venv/bin/python`; Homebrew 3.14/3.15 on this Mac lacks it).

## Shared contracts (use the shapes from SPEC as-is)

`items.json` (`app/public/generated/items.json`) is an array of Items. Stage 03 writes it. Agree first before adding extra fields.

Item (§4.0):

```json
{"id": "hashi-2", "surface": "橋", "reading": "ハシ", "accent": 2, "moras": ["ハ","シ"], "type": "尾高"}
```

`judge` result (§4.5):

```json
{"ok": true, "pass": true,
 "expected_accent": 2, "estimated_accent": 2,
 "expected_hl": "LHL", "estimated_hl": "LHL",
 "drops_st": [-4.1, 6.3],
 "moras": [{"kana":"ハ","start":0.21,"end":0.33,"f0_hz":148.0,"st":-2.1}],
 "alignment": "pydomino",
 "message_ja": "下がり目は 2 拍目の後ろ（お手本どおり）"}
```

When it cannot judge: `{"ok": true, "pass": false, "estimated_accent": null, "reason": "unvoiced", "message_ja": "…"}`

Radar (§4.6, the output of `diagnose`; the input to 01):

```json
{"ok": true, "skill": "ja-pitch-accent",
 "axes": [{"id":"pitch.heiban","label":"平板","score":0.9,"n":10},
          {"id":"pitch.atamadaka","label":"頭高","score":0.8,"n":10},
          {"id":"pitch.nakadaka","label":"中高","score":0.5,"n":6},
          {"id":"pitch.odaka","label":"尾高","score":0.3,"n":6}],
 "weakest": {"id":"pitch.odaka", "confusions":[{"expected":2,"estimated":0,"count":4}]}}
```

`run.json` (§5, `factory/runs/<run_id>/`; read by the `/factory` screen):

```json
{"run_id":"2026-12-05-1830","learner":"shin","stages":[
  {"id":"01","name":"仕様","status":"done","started":"…","ended":"…","summary":"最弱: 尾高 0.3","artifacts":["spec.json"]},
  {"id":"04","name":"テスト","status":"failed","summary":"負例の見分け 7/10","artifacts":["test_report.json"]},
  {"id":"05","name":"レビュー","status":"display_only"}],
 "iterations":[{"n":1,"stage":"04","result":"fail","fix":"drop_threshold_st 5.0→2.0"},{"n":2,"stage":"04","result":"pass"}]}
```

`status` is one of `pending` / `running` / `done` / `failed` / `skipped` / `display_only`.

API (§7.2, `server/main.py`):

- `GET /api/health`
- `GET /api/items` → same content as `items.json`
- `POST /api/judge` (multipart: `item_id`, `audio`) → the §4.5 JSON. Do not store the recording; delete the temporary file. Do not send it anywhere external
- `POST /api/attempts` (if time allows), `GET /api/radar` (if time allows)
- `GET /api/factory/run` → the latest `run.json`
- `POST /api/factory/start` (if time allows)
- Serve `app/dist` as static files

Recording format: SPEC converts to WAV on the server with ffmpeg. If Shin's environment has no ffmpeg, the front end sends WAV from the start (to be decided; without ffmpeg, sending WAV directly is fine).

## Common settings

The following are placeholders. Update this section once they are decided.

- Python version: 3.12 (`.python-version`; `uv venv --python 3.12 .venv`). SPEC says `>=3.11`; `pydomino-prebuilt` supports 3.11–3.14
- VOICEVOX `speaker` ID: 30 (No.7 アナウンス, credit 「VOICEVOX:No.7」; non-commercial use with that credit). Factory default; override with `--speaker`
- Server port: **TBD** (SPEC proposal: `8000`; example launch `uvicorn server.main:app --port 8000`)
- Branching: **TBD** (proposal: each person works on their own branch, small commits, merge into `main` often. `feat/factory-pipeline` already exists but its contents are still the same as `main`)

VOICEVOX ENGINE runs at `http://localhost:50021` (override with `VOICEVOX_URL`). The Windows / Mac app version is fine; on Mac the bundled engine also runs headless: `/Applications/VOICEVOX.app/Contents/Resources/vv-engine/run --cpu_num_threads 2`. Docker is not needed. Without an engine the factory falls back to synth tones.

## Cross-platform (Mac / Windows)

- Always open and write text with `encoding="utf-8"` (Python's default on Windows is not UTF-8).
- Use `pathlib` for paths. Do not hard-code `/` or `\`.
- Add `.gitattributes` and normalize line endings to LF:

```
* text=auto eol=lf
```

- Do not put OS-specific shell commands in scripts.
- The existing `README.md` is UTF-16 LE + CRLF. Convert it to UTF-8 / LF when adding the credits.

## Skill conventions

`skills/<name>/` is `SKILL.md` + `scripts/` + `data/`. Script names are fixed: `lookup` / `display` / `perturb` / `render` / `judge` / `diagnose`.

Input/output (§2.3):

- Invocation: from the repository root, `python skills/<skill>/scripts/<name>.py < in.json > out.json`
- One JSON object on stdin, one JSON object on stdout, logs to stderr
- Success: `{"ok": true, ...}`, exit code 0
- Failure: `{"ok": false, "error": {"code": "...", "message": "..."}}`, exit code 1
- Unsupported: `{"ok": false, "error": {"code": "not_supported"}}`
- The common wrapper is `run(main_fn)` in `senseicore/contract.py`. Each script only writes `def main(inp: dict) -> dict`
- Never write accent numbers from your own knowledge into code or data. Always use the result of `lookup.py` (Kanjium). The factory's build agent may propose numbers, but only as untested proposals that stage 04 checks

Claude Code reads the skill through the `.claude/skills/ja-pitch-accent` symlink. **To verify:** symlinks on Windows may require Developer Mode. If they cannot be used, copy the folder instead (fallback).

## QA

Stage 04 tests run as deterministic code. Never let an LLM decide that "there is no problem". Required for the demo: the build agent (03) proposes the practice content, 04 catches a real mistake it made (an accent number that disagrees with Kanjium or with the acoustics), the agent fixes it, and the re-test goes green. Record a real run into `factory/fixtures/llm/` so `--no-llm` replays it. `--fault` (plant one wrong accent, marked `demo_fault`) is the fallback if a live run makes no mistake.

In the fix loop, the only source file that may be touched is `skills/ja-pitch-accent/data/judge_params.json` (the factory reverts any other source diff). Generated data (`proposal.json`, `app/public/generated/`) is outside this restriction.

Memory: each judge process loads parselmouth + pydomino. The factory runs 2 at a time (`AISEI_WORKERS`); more than that next to VOICEVOX crashed a 16 GB Mac.

## Priorities

1. Stage 04 works (including detect → fix → re-test)
2. The `/factory` screen
3. End-to-end run of 01–06
4. Recording and scoring in the app
5. Everything else

To avoid waiting on each other:

- Yudai: stub `judge` with a fixed result and get factory stages 01–06 running first. Swap in the real one when it is ready
- Shin: do not wait for factory output; build the screens with a hand-written sample `items.json`

## Credits (must be in the README and About; never delete them or overwrite them away)

- Kanjium (CC BY-SA 4.0): "The pitch accent notation, verb particle data, phonetics, homonyms and other additions or modifications to EDICT, KANJIDIC or KRADFILE were provided by Uros O. through his free database." + a link to https://github.com/mifunetoshiro/kanjium and the license name. Most of the underlying data comes from EDRDG (EDICT / KANJIDIC / KRADFILE). The EDRDG attribution wording is to be verified (https://www.edrdg.org/edrdg/licence.html).
- VOICEVOX: credit each character used, e.g. 「VOICEVOX:No.7」 (「VOICEVOX:キャラクター名」 is required by the terms). Show it in the README, About, and the demo video too.
- pydomino (MIT), parselmouth / Praat, FastAPI, and the front-end framework are listed in the README.
- State in About that learner recordings are not stored and not sent anywhere external.

## Notes for agents

- Do not add meta notes (such as "only write facts that were researched and verified") to documents or the README.
- Do not break the skill scripts' input/output conventions.
- Do not write code that sends learner recordings to an external network.
- Judge-facing screens and docs are in English; learner-facing Japanese content stays in Japanese. Keep code comments short.
- When in doubt, prefer what works. Leave the if-time-allows features for later.
