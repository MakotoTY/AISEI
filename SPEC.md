# AISEI Implementation Spec (c0mpiled-15)

AISEI (AI + Sensei, pronounced the same as "I say"). The concept name is "AI Sensei Factory": a Software Factory that builds "a teacher made just for you" from the learner's data.
This document is the implementation spec handed directly to Claude Code. It is also shared with Shin. Written 2026-12-05; submission at 20:30 JST (90-second demo video + GitHub URL). Planning memo: https://docs.google.com/document/d/1GRt28gtpavnyiq16WCQD9XyKBYuEJE9ZWmS14CdErM4/edit

---

## 0. In a nutshell

The factory takes a spec describing "what the learner needs" and builds a teacher app for that person. Diagnosis is not a required entry point of the factory; it is one example application. Today's demo takes up pitch accent: the produced app diagnoses the learner's recordings and outputs a radar chart, that result becomes the spec, and the factory generates (or updates) a pronunciation trainer (web app) dedicated to the learner's weak point. Today's implementation example is Japanese (Tokyo-style accent), and we do not claim support for all languages. Other languages fit the Global / Specific structure and can be added later as skills. Before publishing, the factory tests not "whether the code runs" but "whether the pronunciation judgment is correct", using model audio (VOICEVOX) and speech analysis (pydomino + parselmouth). The judgment knowledge is plugged in as an Agent Skill (`skills/ja-pitch-accent/`).

Mapping to the theme (Luma): "Build a Software Factory with AI agents" = `factory/`; "A product aligned with YC RFS" = the generated AISEI app (an AI teacher, owning your own data, with domain expertise; it runs fully local, so it also fits "Own Your Own Intelligence" and "AI for Air-Gapped Environments").

### What "Software Factory" means here

The hackathon theme: "Build an AI agent-powered Software Factory ... automate or reinvent one or more stages of the software development lifecycle." The working definition we follow is StrongDM's (Feb 2026): "non-interactive development where specs + scenarios drive agents that write code, run harnesses, and converge without human review." Humans stop building the product and instead build and watch the system that builds it.

How AISEI maps to it:

| Software Factory | AISEI |
|---|---|
| Spec drives the run | The learner's diagnosis (radar) becomes `spec.json` (01); no human in the loop from 01 to 06 |
| Agents write the product | 03: a Claude agent proposes the learner's practice content (minimal pairs, accent numbers, tips); deterministic code assembles it into the app with model audio |
| Scenarios / holdout instead of human review | 04: the Kanjium dictionary and acoustic judging of VOICEVOX audio. The agent never sees them, and no LLM decides pass/fail |
| Converge without human review | Fix loop: the agent gets `test_report.json`, uses the skill's `lookup` to correct itself, and 04 re-runs until green (at most 3 times) |
| Humans build the system | The Japanese teacher (Yudai) writes the skill (`SKILL.md`, `judge_params.json`), not individual apps |

Why this domain suits a factory: pitch-accent errors cannot be reviewed by an ordinary developer (or by an LLM; LLMs often get accent numbers wrong). So the teacher's ear is encoded in the harness, and human review is replaced by verification.

### Mapping to the diagram (two-layer knowledge structure)

| Diagram | Implementation |
|---|---|
| The valley (03–05 pass through the domain-knowledge layer) | Stage 04 testing judges with the Skill's scripts |
| Language-specific layer (Japanese) | `skills/ja-pitch-accent/` (Tokyo-style accent rules, Kanjium, `[ ]` notation, scoring criteria) |
| Language-global layer | `senseicore/` (language-independent processing: F0 extraction, phoneme alignment, radar chart, the mora-segmentation framework, etc.) |
| The loop: diagnostic radar chart → 01 → … → 08 → 09 diagnosis → 01 | In today's example application, the app's diagnostic radar becomes the input to 01; after 08 the app re-diagnoses (09) and returns to 01. 01 writes requirements from that result (or from another spec). Re-diagnosis is on the app side (only a simple version today) |
| The teacher's experience, intuition, and judgment | The judgment criteria written in `SKILL.md` + the thresholds in `judge_params.json`. Written / corrected by Yudai (a Japanese-language teacher) |

---

## 1. Overall architecture and repository layout

```
<repo>/                         # the GitHub repository Shin created
├── README.md                   # for submission. Overview, setup steps, credits (§8)
├── SPEC.md                     # this document
├── CLAUDE.md                   # short notes for Claude Code (transcribes the "don'ts" of §9)
├── pyproject.toml              # uv / Python >=3.11. editable install of senseicore
├── .claude/skills/
│   └── ja-pitch-accent -> ../../skills/ja-pitch-accent   # symlink (to verify: §10)
├── skills/                     # language-specific layer. 1 folder = 1 skill (§2)
│   ├── _template/              # scaffold for new skills (SKILL.md and empty script implementations)
│   └── ja-pitch-accent/
│       ├── SKILL.md
│       ├── scripts/{lookup,display,diagnose,perturb,render,judge}.py
│       ├── data/
│       │   ├── accents.txt             # Kanjium raw data (unmodified)
│       │   ├── LICENSE-kanjium.txt     # CC BY-SA 4.0
│       │   ├── ATTRIBUTION.md          # required attribution wording (§8)
│       │   ├── pairs_seed.json         # hand-picked minimal pairs (§4.1)
│       │   ├── diagnostic_set.json     # word list for the app's diagnosis screen (today's example application; becomes the input to 01 in §5)
│       │   └── judge_params.json       # judgment thresholds (the only file the fix agent may touch)
│       └── tests/test_contract.py      # checks the scripts' I/O follows the conventions
├── senseicore/                 # language-global layer (Python package)
│   ├── contract.py             # common JSON stdin/stdout wrapper
│   ├── audio.py                # wav loading (16kHz mono)
│   ├── f0.py                   # F0 with parselmouth
│   ├── align.py                # phoneme alignment with pydomino (+ fallback)
│   ├── mora.py                 # kana → mora segmentation, mora → phonemes (for Japanese; other languages get separate modules)
│   ├── voicevox.py             # HTTP client for VOICEVOX ENGINE
│   └── radar.py                # builds the radar chart JSON
├── factory/                    # the software factory itself (§5)
│   ├── run.py                  # `python -m factory.run --learner shin` runs 01→06 in order
│   ├── registry.py             # reads the frontmatter of skills/*/SKILL.md to build the skill list
│   ├── llm.py                  # Claude calls (top of §5). --no-llm switches to fixed outputs
│   ├── stages/s01_spec.py … s08_maintain.py
│   ├── fixtures/               # samples of Shin's diagnostic recordings, and fixed outputs for --no-llm
│   └── runs/<run_id>/          # run.json (stage log), spec.json, plan.json, test_report.json
├── server/main.py              # FastAPI (§7.2)
└── app/                        # the generated app (Vue 3 + TypeScript + Vite)
    ├── template/               # fixed base (built by hand)
    ├── public/generated/       # output of 03: items.json, audio/*.wav
    └── src/…                   # §7
```

Principles:
- The base (`app/template`, `server/`, `senseicore/`) is built by hand. What the factory (03) writes each run is the learner-specific product: `app/public/generated/` (content proposed by the agent, then verified) and the settings.
- The runtime is Python (`uv`) + Node. VOICEVOX ENGINE is a separate process (§4.4).
- LLM calls use `claude-agent-sdk` (confirmed on PyPI, v0.2.190, provides `query()` and `ClaudeAgentOptions`) or a `claude -p` subprocess. Contain this in `factory/llm.py` so either works. Requires an API key or a Claude Code login (to verify). With `--no-llm`, every stage must pass using the fixed outputs in `factory/fixtures/` (insurance for demo day). For 03 and the fix loop these fixtures are recordings of a real agent run (including its real mistakes), not hand-written answers.

---

## 2. Common skill conventions

### 2.1 Folder layout (same for every skill)

```
skills/<lang>-<domain>/        # e.g. ja-pitch-accent, ja-grammar, ja-kanji, en-stress
├── SKILL.md                   # frontmatter + body (read by the LLM)
├── scripts/                   # fixed names, fixed I/O (called directly by factory code)
│   ├── lookup.py   display.py   diagnose.py   perturb.py   render.py   judge.py
├── data/                      # dictionaries, parameters, licenses
└── tests/
```

### 2.2 SKILL.md frontmatter

Follows Claude Code's skill format (the Agent Skills standard). `name` must match the folder name.

```markdown
---
name: ja-pitch-accent
description: Rules and scoring criteria for Japanese (Tokyo-style) pitch accent. Use when working with a word's accent-nucleus number, [ ] notation, building minimal pairs, generating model audio, or judging the accent of a learner's recording.
metadata:
  language: ja
  domain: pitch-accent
  layer: specific
  contract: aisei-skill/v1
---
```

- Put "what it can do" and "when to use it" in `description` (the cues the LLM uses to choose).
- The custom keys in `metadata` are read by `factory/registry.py`. How the standard treats them is to be verified, but registry parses the frontmatter itself, so it works even if they are not loaded.
- Aim for a body of 500 lines or less. Put detailed tables in `data/`.

### 2.3 Common script I/O

- Invocation: `python skills/<skill>/scripts/<name>.py < in.json > out.json` (working directory is the repository root).
- Input is one JSON object on stdin. Output is one JSON object on stdout. Logs go to stderr.
- Success: `{"ok": true, ...}`, exit code 0.
- Failure: `{"ok": false, "error": {"code": "...", "message": "..."}}`, exit code 1.
- An unsupported function (e.g. `render` for grammar) returns `{"ok": false, "error": {"code": "not_supported"}}`.
- Common wrapper: `run(main_fn)` in `senseicore/contract.py` handles the above. Each script only writes `def main(inp: dict) -> dict`.
- What the six mean:

| script | Role | Called by |
|---|---|---|
| `lookup` | Look up ground-truth data (dictionary, minimal pairs) | 02, 03, 04, LLM |
| `display` | Notation shown to the learner (`[ ]`, H/L, VOICEVOX notation) | 03, app |
| `diagnose` | Produce a score from recordings/records (one axis of the radar chart) | The app (01 uses its result), 08/09 |
| `perturb` | Produce specs for deliberately wrong examples | 04 |
| `render` | Produce model audio (positive and negative examples) | 03, 04 |
| `judge` | Score a learner's recording | 04, app |

### 2.4 How LLMs and scripts coexist

- LLMs (writing the spec as prose in 01, design in 02, the fix agent) read `SKILL.md` and use its knowledge. Whether to use a skill is up to the LLM.
- We want stage 04 testing to run the same procedure every time, so factory code calls the scripts directly. No LLM in the loop.
- Published data never takes an accent number from an LLM's memory. LLM output is treated as an untrusted proposal: 04 checks every number against Kanjium (`lookup.py`) and against the acoustics, and the fix loop has the agent correct itself with `lookup.py`. Only numbers that pass 04 ship. Accent numbers appearing in LLM-written prose are checked in 05 (if time allows).

### 2.5 Future extensions (added with the same conventions; not implemented today, and we do not claim they are supported)

| Skill | lookup | judge | Notes |
|---|---|---|---|
| `ja-grammar` | Rule table of grammar points | Judged by LLM + scoring criteria | `perturb` produces sentences misusing は/が |
| `ja-kanji` | Kanji readings and radicals | Reading match | Check the dictionary's separate license |
| `en-stress` | English stress dictionary | Judged by F0, intensity, and duration | Reuse `senseicore`'s f0 / align as-is (alignment needs a separate English phoneme set) |

A new skill: copy `skills/_template/` → write `SKILL.md` → implement the scripts → `factory/registry.py` picks it up automatically. Make it require no code changes on the factory side.

---

## 3. Draft body of `ja-pitch-accent/SKILL.md`

Put the following after the frontmatter (§2.2) of `skills/ja-pitch-accent/SKILL.md`.

`````markdown
# Japanese (Tokyo-style) pitch accent

## Scope
- Covers only word-level accent in Tokyo-style (standard) Japanese. Kyoto-Osaka style (Kansai) will be added later as a separate tier. Not handled today.
- Accent changes within sentences, compounds, or phrases are not handled.

## Morae
- A mora is the length of one kana. 「きゃ」 is 1 mora; 「っ」, 「ん」, and 「ー」 are each 1 mora.
- Examples: あめ = 2 morae, がっこう = 4 morae (が・っ・こ・う), とうきょう = 4 morae.

## Rules
1. The 1st and 2nd morae differ in pitch (except in 1-mora words).
2. Once the pitch falls, it does not rise again within the same word.
3. The high part of a word is a single contiguous stretch.

## Accent-nucleus number
- Number n = "the pitch falls right after the n-th mora". 0 = no fall.
- Pattern names: 0 = heiban (平板), 1 = atamadaka (頭高), 2 or more but before the word's last mora = nakadaka (中高), n = the word's mora count = odaka (尾高).
- Examples: あめ(雨) = 1 (`ア]メ`), あめ(飴) = 0, はし(箸) = 1, はし(橋) = 2 (odaka), はし(端) = 0, かき(柿) = 0, かき(牡蠣) = 1. (Kanjium values)
- Heiban and odaka sound the same on the bare word. Attach a particle (「が」) and distinguish them by whether the particle falls. When having learners say a word, always have them say it as 「〇〇が」.

## Notation (shown to the learner)
- `]` = fall (the mora right before it is the last high one), `[` = rise.
- Rule: put `[` after the 1st mora (omit it when the nucleus is 1). When the nucleus n ≥ 1, put `]` after the n-th mora. Write it in the form with the particle attached.
- Examples (with the particle 「ガ」): 雨 = `ア]メガ`, 飴 = `ア[メガ`, 箸 = `ハ]シガ`, 橋 = `ハ[シ]ガ`, 端 = `ハ[シガ`.
- Internally it is kept as kana + number (`アメ, 1`). `[ ]`, H/L (`HLL`), and VOICEVOX's `'` notation are all generated mechanically from this number (`display.py`). Humans do not write `'`.

## How judgment works
- The only thing examined is the position of the fall in F0 (voice pitch). Vowel quality (formants) is not examined.
- The rise is not used for scoring, because it can be unclear when the 1st mora is a heavy syllable. Pass/fail is decided by whether the fall is in the right place.
- Judgment is a match of "is the fall after the n-th mora (0 = no fall)". No partial credit or graded scoring.
- Differences in speakers' voice pitch are absorbed by measuring relative to the median of the whole utterance (in semitones).
- Words not in the dictionary return "unknown". The LLM does not guess and answer an accent.

## Scripts used
The six in `scripts/` (I/O in the repo's SPEC.md §4). In stage 04 testing, factory code calls them directly.

## Limitations
Word-level, Tokyo-style only. Assumes utterances with the particle 「が」 attached. Words with multiple accents (words with several values in Kanjium, such as `0,2`) are not used in minimal pairs. When the recording environment is poor (noise, F0 cannot be extracted), it cannot judge and returns `unvoiced`.
`````

---

## 4. Script I/O and implementation approach (`ja-pitch-accent`)

Common rules are in §2.3. Below are the individual scripts in `skills/ja-pitch-accent/scripts/`.

### 4.0 Data format and common types

- Word `Item`: `{"id": "hashi-2", "surface": "橋", "reading": "ハシ", "accent": 2, "moras": ["ハ","シ"], "type": "尾高"}`
- `reading` is in katakana (Kanjium uses hiragana, so convert). `accent` is an integer from 0 to the mora count.
- Mora segmentation (`senseicore/mora.py`): split into morae with the regex `[ァ-ヴ][ァィゥェォャュョ]?|ッ|ン|ー`. 「ー」, 「ッ」, and 「ン」 are 1 mora each. Unknown sequences are an error.

### 4.1 `lookup.py` and Kanjium

**Kanjium (verified facts)**
- Repository: https://github.com/mifunetoshiro/kanjium . The raw accent data is `data/source_files/raw/accents.txt`. Fetched and checked locally (124,137 lines, about 3.2 MB, matching the README's "124,137 words").
- Format: UTF-8, tab-separated, 3 columns: `surface<TAB>reading (hiragana)<TAB>accent`. Examples: `雨	あめ	1`, `飴	あめ	0`, `柿	かき	0`, `牡蠣	かき	1`.
- Accent is a number (position of the accent nucleus, 0 = heiban). Words with several are comma-separated (e.g. `１	ひと	0,2`, `台	うてな	0,1`). About 17,200 lines contain a comma.
- Exceptions are mixed in: with part of speech (`２つ	ふたつ	(副)0,(名)3`), lines with an empty reading (`かさかさ		(副)1,(形動)0`). The parser extracts numbers with `(?:\((.*?)\))?(\d+)` and skips lines with an empty reading.
- Some lines have full-width digits or symbols in the surface (`１０月`, etc.).

**License (verified)**
- From the README: the contents of the package are under Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0). Free to use and modify, commercially or non-commercially. LICENSE.txt is included.
- Attribution is required. The wording the README asks for (shown on the app's About screen, etc.): "The pitch accent notation, verb particle data, phonetics, homonyms and other additions or modifications to EDICT, KANJIDIC or KRADFILE were provided by Uros O. through his free database."
- Most of the underlying data comes from EDRDG (EDICT / KANJIDIC / KRADFILE). The README says it is used in accordance with the EDRDG license. To be safe, also write the EDRDG attribution in `ATTRIBUTION.md` (to verify: the required wording. https://www.edrdg.org/edrdg/licence.html).
- ShareAlike (SA): bundle the Kanjium-derived files in `data/` unmodified, still under CC BY-SA 4.0, and add `data/LICENSE-kanjium.txt`. Describe this in the README separately from the code license. How to treat derivative works (`pairs_seed.json`, etc.) is to be verified (to be safe, treat them as CC BY-SA 4.0).

**Input/output**

```jsonc
// look up a word
{"mode": "entry", "surface": "橋"}
// → {"ok": true, "entries": [
//      {"surface":"橋","reading":"キョウ","accent":[1], ...},
//      {"surface":"橋","reading":"ハシ","accent":[2],"moras":["ハ","シ"],"type":"尾高"}]}

// minimal pairs (hand-picked seed)
{"mode": "minimal_pairs", "seed": true}
// → {"ok": true, "groups": [
//      {"reading":"ハシ","items":[{"surface":"箸","accent":1},{"surface":"橋","accent":2},{"surface":"端","accent":0}]}, ...]}

// minimal pairs (auto-extracted; candidates; a human must always check them)
{"mode": "minimal_pairs", "auto": true, "max": 30}
```

**Auto-extraction of minimal pairs (implementation approach)**
1. Read `accents.txt` and keep only lines whose surface is 1–2 kanji and whose reading is 2–4 hiragana. Drop numbers with part-of-speech tags.
2. Exclude lines with multiple accents (`0,2`, etc.).
3. Group by reading; groups containing two or more distinct accent numbers become minimal-pair candidates.
4. Narrow by frequency (optional): `data/source_files/raw/wikipedia_freq.txt` in the same repository (line format `word<TAB>count`, with a `#source:` comment line at the top). Keep only surfaces near the top of the frequency list.
5. Note: counting with loose conditions (no frequency filter) as a check gave about 4,900 candidate readings. Output as-is, rare words get mixed in, so today's questions use `pairs_seed.json` (below), and auto-extraction is there to show that "it can be extended to other words".

**Today's seed (values verified in Kanjium)**

| Reading | Words (accent) |
|---|---|
| あめ | 雨(1), 飴(0) |
| はし | 箸(1), 橋(2), 端(0) |
| かき | 柿(0), 牡蠣(1) |
| はな | 鼻(0), 花(2), 端(1) |
| かみ | 神(1), 紙(2) (髪 is also 2, same as 紙, so it is excluded) |
| あき | 秋(1), 空き(0) |
| いま | 今(1), 居間(2) |
| さけ | 酒(0), 鮭(1) |

`pairs_seed.json` is the table above as an array of `{"reading":"ハシ","items":[{"surface":"箸","accent":1}, …]}`. At startup it is checked against `accents.txt`, and any mismatch is an error (this is the first test in `test_contract.py`).
Note: the dictionary values are the common Tokyo-style accents, but some words vary by speaker or dictionary (秋, 空き, etc. need checking; Yudai, as a Japanese-language teacher, may drop them by ear).

### 4.2 `display.py`

```jsonc
// in
{"reading": "ハシ", "accent": 2, "carrier": "ガ"}
// out
{"ok": true,
 "bracket": "ハ[シ]ガ",          // shown to the learner
 "hl": "LHL",                    // high/low per mora (H/L)
 "hl_by_mora": [{"kana":"ハ","h":false},{"kana":"シ","h":true},{"kana":"ガ","h":false}],
 "aquestalk": "ハシ'ガ",         // for VOICEVOX. Humans do not write this
 "type": "尾高"}
```

Rules (word mora count n, total with the 1-mora particle N = n + 1, nucleus a):
- H/L: the 1st mora is H when a == 1, otherwise L. From the 2nd mora on: if a == 0, all H; if a ≥ 1, H up to the a-th mora and L after it.
  - Examples: 雨(1)+ガ = `HLL`, 飴(0)+ガ = `LHH`, 橋(2)+ガ = `LHL`, 箸(1)+ガ = `HLL`.
- `bracket`: if the nucleus is not 1, put `[` after the 1st mora. If the nucleus a ≥ 1, put `]` after the a-th mora.
- `aquestalk`: if a ≥ 1, put `'` after the a-th mora. If a == 0, put `'` after the last mora of the whole (the particle) (VOICEVOX needs exactly one `'` per accent phrase, positioned after the 1st mora or later; see 4.4 below).
  - Examples: 雨 = `ア'メガ`, 飴 = `アメガ'`, 橋 = `ハシ'ガ`.
- 1-mora words (e.g. 「ひ」): a=1 gives `ヒ]ガ`, a=0 gives `ヒ[ガ`.
- An apostrophe notation for English speakers (`a'me`) may be added as a display option (if time allows).

### 4.3 `perturb.py`

```jsonc
// in
{"reading": "ハシ", "accent": 2, "max": 2}
// out: "wrong candidates" other than the correct one. Minimal-pair partners take priority
{"ok": true, "variants": [{"accent": 1, "reason": "minimal_pair:箸"}, {"accent": 0, "reason": "minimal_pair:端"}]}
```

- Candidates are values in `0..mora count` other than the correct one. Minimal-pair partners (same reading, different accent) come first; if there are not enough, add the nucleus shifted by one mora.
- The output is only the list of `accent` values to pass to VOICEVOX. It does not produce audio (`render.py` does).

### 4.4 `render.py` and VOICEVOX ENGINE

**VOICEVOX ENGINE (verified facts, from the README and the engine source)**
- Launch (Docker): `docker pull voicevox/voicevox_engine:cpu-latest`, `docker run --rm -p '127.0.0.1:50021:50021' voicevox/voicevox_engine:cpu-latest`. API docs at http://127.0.0.1:50021/docs once running. The README says the engine is also available at the same URL while the editor is running (just launching the VOICEVOX app instead of Docker is fine). To verify: whether `cpu-latest` runs on an Apple Silicon Mac (possibly under emulation). If not, use the VOICEVOX app.
- The Linux environment used for research had no Docker, so the engine has not been tested on real hardware. The following is the spec as confirmed from the README and the engine source (`tts_pipeline/model.py`, `kana_converter.py`).
- AquesTalk-style notation rules: all kana in katakana. Accent phrases are separated by `/` or `、` (only `、` inserts silence). `_` before a kana devoices it. Accent position is `'`, and every accent phrase needs one. A full-width `？` at the end of a phrase makes a question.
- Source validation: `'` at the start of a phrase is an error ("an accent cannot be placed at the start of a phrase"), two in one phrase is an error, none is an error. `AccentPhrase.accent` is an integer with `ge=1` (1 or more) and at most the mora count. So heiban is expressed as "accent = the phrase's last mora".
- Note: when `accent` is the last mora, reading the word alone makes heiban and odaka sound the same. So include the particle 「ガ」 in the same accent phrase when reading it (`アメガ'` vs `ア'メガ`).
- Procedure (same flow as the README sample):
  1. `POST /audio_query?speaker={id}` (text can be anything, e.g. the reading in kana) → query JSON (includes `accent_phrases`)
  2. `POST /accent_phrases?speaker={id}&is_kana=true` (text = e.g. `ハシ'ガ`) → array of accent phrases
  3. Replace the `accent_phrases` from 1 with the result of 2
  4. `POST /synthesis?speaker={id}` (body = query JSON) → wav (binary)
- `speaker` is the style ID. Check it with `GET /speakers`. To verify: the ID of the character we use (the README example is `speaker=1`).
- Each mora's `consonant` / `vowel` is in the `/accent_phrases` response. Write a test that checks the "mora → phoneme" table in `senseicore/mora.py` against this response (the consistency test in 4.6).
- License: audio follows the terms of use of the chosen character. Characters such as Zundamon and Shikoku Metan require the credit 「VOICEVOX:キャラクター名」, written somewhere findable such as the app's introduction screen (checked at https://zunko.jp/con_ongen_kiyaku.html). The ENGINE's own license (shown as "Other" on GitHub) is not an issue today since we only use it over HTTP, but verify it if we redistribute.

**Input/output**

```jsonc
// in
{"reading": "ハシ", "accent": 2, "carrier": "ガ", "speaker": 30,
 "out": "app/public/generated/audio/hashi-2.wav", "engine": "http://127.0.0.1:50021"}
// out
{"ok": true, "path": "app/public/generated/audio/hashi-2.wav", "aquestalk": "ハシ'ガ",
 "phonemes": ["pau","h","a","sh","i","g","a","pau"], "sample_rate": 24000}
```

- When `engine` is unreachable: `{"ok": false, "error": {"code": "engine_unreachable"}}`. The factory then falls back to `engine: "synth"` (one pitch tone per mora; offline tests only) and records it in `run.json`.
- `pitch` (default `"template"`): VOICEVOX's natural prosody barely marks the dictionary accent (measured on 0.26.2: the odaka fall onto the particle is about 1 semitone and the peak lands one mora late; only 5 of 18 clips judged correctly). So `render.py` sets each mora's pitch from the H/L pattern (±0.1 ln Hz around the phrase mean), a clear teacher-style contour. `"natural"` keeps VOICEVOX's own prosody.
- The engine can be the VOICEVOX app, its bundled headless engine (`VOICEVOX.app/Contents/Resources/vv-engine/run --cpu_num_threads 2`), or Docker; the factory only needs `VOICEVOX_URL` (default `http://127.0.0.1:50021`). Docker is not required.
- Audio for all words is produced once in 03 and placed in `app/public/generated/audio/`. VOICEVOX is not needed at app runtime (it can still play back even if the engine fails on demo day).
- The output sample rate is VOICEVOX's default (presumably 24kHz; to verify). `audio.py` converts to 16kHz.

### 4.5 `judge.py` (pydomino + parselmouth)

**pydomino (verified facts)**
- Repository: https://github.com/DwangoMediaVillage/pydomino (Dwango, MIT license). Phoneme alignment for Japanese speech. No GPU needed. Installing the original requires CMake and submodules and is heavy (`git clone --recursive` → `pip install ./`).
- Alternative (recommended): `pip install pydomino-prebuilt` (PyPI, a derived package; repository https://github.com/tsukumijima/pydomino-prebuilt ). Wheels for Windows / macOS (x64, arm64) / Linux, supports Python 3.11–3.14 (per the package description), bundles the ONNX model, and `import pydomino` works the same as the original.
- In the research Linux environment (Python 3.13), `pip install pydomino-prebuilt` succeeded and `Aligner().align()` ran on dummy audio. macOS arm64 is untested (to verify). Accuracy on real speech is also untested (to verify).
- API:
  ```python
  import pydomino
  aligner = pydomino.Aligner()                      # prebuilt bundles the model, so no argument (the original needs the onnx path)
  # y: float32, 16kHz, mono, values in -1..1
  result = aligner.align(y, "pau h a sh i g a pau", 3)   # → [(start sec, end sec, phoneme), ...]
  ```
  The phoneme sequence is space-separated, and `pau` is required at the start and end. The third argument is the minimum number of frames assigned to each phoneme (1 frame = 10 ms; 3 means 30 ms or more). Available phonemes: `pau ry r my m ny n j z by b dy d gy g ky k ch ts sh s hy h v f py p t y w N a i u e o I U cl` (`I` `U` are devoiced vowels, `cl` is a geminate stop).
- Note: blogs and others report `RuntimeError: Transition from X to Y is not defined` for undefined phoneme transitions. Always wrap in try/except and switch to the fallback (below) on failure.

**parselmouth (verified facts)**
- `pip install praat-parselmouth` (0.4.7 confirmed to install in the research Linux environment). Lets you use Praat from Python.
- Loading and converting audio: `sound = parselmouth.Sound(path).convert_to_mono().resample(16000)`, waveform `sound.values[0].astype(np.float32)` (confirmed that this procedure produces valid pydomino input). librosa is not needed.
- F0: `pitch = sound.to_pitch(time_step=0.01, pitch_floor=75, pitch_ceiling=600)`, `pitch.selected_array['frequency']` (0 for unvoiced frames). Confirmed that a synthetic test tone (200Hz → 120Hz) yields the expected values.

**Input/output**

```jsonc
// in
{"audio": "path/to/learner.wav",          // need not be 16kHz. audio.py converts it
 "reading": "ハシ", "expected_accent": 2, "carrier": "ガ",
 "params": null}                           // null means data/judge_params.json
// out
{"ok": true, "pass": true,
 "expected_accent": 2, "estimated_accent": 2,
 "expected_hl": "LHL", "estimated_hl": "LHL",
 "drops_st": [-4.1, 6.3],                   // fall (semitones) between mora k and k+1, k=1..n. 2 values for a 2-mora word (the 2nd is mora 2 → particle)
 "moras": [{"kana":"ハ","start":0.21,"end":0.33,"f0_hz":148.0,"st":-2.1}, ...],
 "alignment": "pydomino",                   // "uniform" on failure
 "message_ja": "下がり目は 2 拍目の後ろ（お手本どおり）"}
// when it cannot judge
{"ok": true, "pass": false, "estimated_accent": null, "reason": "unvoiced", "message_ja": "声の高さが取れませんでした。もう少し大きな声で…"}
```

**Algorithm (uses `senseicore`'s f0 / align)**
1. Convert the audio to 16kHz mono (`audio.py`).
2. Morae → phoneme sequence (`mora.py`, word + particle) → wrap in `pau` and pass to pydomino to get per-phoneme intervals. A mora's interval is the sum of its consonant + vowel. 「ー」 inserts the previous vowel once more. 「ン」 is `N`, 「ッ」 is `cl`.
3. Extract F0 and, for each mora, take the median of voiced frames near the center of the vowel interval (the middle 60% of the interval). If there are no voiced frames, that mora is missing.
4. Convert to semitones relative to the median F0 of the whole utterance (`12 * log2(f0 / reference)`).
5. Fall `drop(k) = st[k] - st[k+1]` (k = 1..n, where n is the word's mora count). Missing morae are filled from the neighboring mora.
6. Estimated accent = the k with the largest `drop(k)`. But if the maximum is below the threshold (`drop_threshold_st`), it is 0 (heiban).
7. `pass = (estimated == expected)`. The rise is not examined.
8. If pydomino raises an exception, divide the span from the start to the end of the F0 voiced region evenly by the number of morae (including the particle) to get mora intervals (`alignment: "uniform"`). Coarse, but it works. Can also be switched with the `--no-align` option.

**`data/judge_params.json` (the only file the fix agent may modify)**
```json
{"drop_threshold_st": 2.0, "pitch_floor_hz": 75, "pitch_ceiling_hz": 600,
 "core_window_ratio": 0.6, "min_voiced_moras_ratio": 0.7}
```
Measured values (VOICEVOX template-pitch audio, 42 clips, 39 correct): `drop_threshold_st` 2.0, `core_window_ratio` 0.6, plus `core_window_center` 0.65 (where in the vowel F0 is measured; later than the centre catches the fall after the nucleus). Known misses: vowel-initial atamadaka (今, 命) and センセイ 3. `no_align: true` forces the uniform split (used for synth tones). The demo must show the "04 fails once and gets fixed" flow. Deliberately mix one accent number or model audio that does not match Kanjium into the generated output (`items.json` or model audio), and show the deterministic test detecting it, the fix, and the re-test passing. Merely having an LLM decide "there is no problem" is not acceptable.

**Converting microphone recordings**: the browser's MediaRecorder often returns webm (opus). Convert on the server with `ffmpeg -i in.webm -ar 16000 -ac 1 out.wav` (the research Linux environment had ffmpeg; on Mac, `brew install ffmpeg`; to verify). If ffmpeg is unavailable, encode to WAV in the front end before sending.

### 4.6 `diagnose.py`

```jsonc
// in: attempt results for the diagnostic words (from the app or fixtures)
{"attempts": [{"item_id":"hashi-2","expected":2,"estimated":1,"pass":false}, …]}
// out: score per radar-chart axis (0–1)
{"ok": true, "skill": "ja-pitch-accent",
 "axes": [{"id":"pitch.heiban","label":"平板","score":0.9,"n":10},
          {"id":"pitch.atamadaka","label":"頭高","score":0.8,"n":10},
          {"id":"pitch.nakadaka","label":"中高","score":0.5,"n":6},
          {"id":"pitch.odaka","label":"尾高","score":0.3,"n":6}],
 "weakest": {"id":"pitch.odaka", "confusions":[{"expected":2,"estimated":0,"count":4}]}}
```

- Each axis is the accuracy rate per pattern (heiban, atamadaka, nakadaka, odaka). Patterns of words with few morae are skewed, so `n` is returned too.
- The diagnostic words are in `data/diagnostic_set.json` (about 12 words, balanced across patterns, e.g. 3 each of heiban, atamadaka, nakadaka, odaka).
- The app performs the diagnosis. In today's example application, the app runs `judge.py` on the recordings Shin reads aloud on the diagnosis screen (or wav files placed in `factory/fixtures/shin/` without using the screen) and builds the radar. The factory's 01 receives that result as the input to the spec. Automatically picking words out of conversation recordings (speech recognition) is not done today (below even the if-time-allows tier). On this point we are narrower than the planning memo's "diagnosis from conversation".

### 4.7 Tests (`tests/test_contract.py`)

- Every script returns `{"ok": ...}` per the conventions.
- The values in `pairs_seed.json` match `accents.txt`.
- The output of `display` matches the examples in §3 (雨, 飴, 橋, 箸, 端).
- `mora.py`'s mora → phoneme mapping matches the `consonant`/`vowel` in VOICEVOX's `/accent_phrases` response (only when the engine is running; skipped otherwise).

---

## 5. Factory stages (SDLC 01–08)

Run: `python -m factory.run --learner shin [--no-llm] [--from 03]`. Each stage is a function in `factory/stages/sNN_*.py` and writes its state to `runs/<run_id>/run.json` (read by the screen in §7.3).

```jsonc
// run.json
{"run_id":"2026-12-05-1830","learner":"shin","stages":[
  {"id":"01","name":"仕様","status":"done","started":"…","ended":"…","summary":"最弱: 尾高 0.3","artifacts":["spec.json"]},
  {"id":"04","name":"テスト","status":"failed","summary":"負例の見分け 7/10", "artifacts":["test_report.json"]},
  {"id":"05","name":"レビュー","status":"display_only"}],
 "iterations":[{"n":1,"stage":"04","result":"fail","fix":"drop_threshold_st 5.0→2.0"},{"n":2,"stage":"04","result":"pass"}]}
```
`status` is one of `pending / running / done / failed / skipped / display_only`.

| Stage | Today | Implementation |
|---|---|---|
| 01 Spec / requirements | **Doing today** | ① Receive a spec of "what the learner needs". In today's example application, the input is the diagnosis result (radar JSON, each skill's `diagnose` output) produced by the produced app (the first time, the base template's diagnosis screen is fine). ② Pick the weakest axis, and the LLM writes `spec.json` (target pattern, policy for the minimal pairs used in practice, pass criteria). Default pass criteria are in the table under "Stage 04 testing / QA details" below. Without an LLM (`--no-llm`), a fixed template. |
| 02 Design | **Doing today** | The LLM (planning) reads the list of `SKILL.md` descriptions and chooses which skills to use, and writes `plan.json`: target pattern from `spec.json`, number of pairs, `carrier`, `speaker`, engine. |
| 03 Code generation | **Doing today (agent)** | ① The build agent (Claude) gets `spec.json`, `plan.json` and `SKILL.md`, but not the dictionary or the tests, and proposes `proposal.json`: minimal-pair groups for the weak pattern, each word with `surface`, `reading`, `accent`, and a short learner tip (Japanese). ② Deterministic assembly: `display.py` → `render.py` (VOICEVOX audio from the agent's accent) → `app/public/generated/items.json`, `display.json`, `settings.json`, `audio/*.wav`. A wrong accent from the agent therefore becomes wrong data and wrong model audio, which is what 04 must catch. |
| 04 Testing / QA | **Doing today (this is the selling point)** | See below. |
| Fix → re-test | **Doing today (required for the demo)** | If 04 fails, the failing cases from `test_report.json` go back to the build agent, which may now call the skill's `lookup.py` and must return a corrected `proposal.json`; 03's assembly and 04 re-run. It may also drop a word (SPEC allows dropping words whose model audio drifts). In source, the only file it may touch is `skills/ja-pitch-accent/data/judge_params.json` (the factory reverts any other source diff). At most 3 times. Record each in `iterations` (`detected`, `fix`, `reverted`). Without an LLM, a deterministic fixer (rewrite from Kanjium, re-render, or drop) stands in. |
| 05 Review / security | **Display only** (minimal real checks if time allows) | Shown as a stage on the screen. If time allows, 3 deterministic checks: the `ATTRIBUTION.md` wording appears on `app/`'s credits screen / the VOICEVOX credit string is present / there is no network call sending recordings externally (no fetch to external URLs in the code). |
| 06 Deploy | **Doing today** | `npm run build` (`app/`) → FastAPI serves `app/dist` (`uvicorn server.main:app --port 8000`). Write the URL to `run.json`. If public exposure is needed, use Cloudflare Tunnel or similar (to verify; even without publishing, the demo works on a device on the same network or on the PC screen). A static-only host (GitHub Pages, etc.) cannot run the scoring API, so it is not an option. |
| 07 Operations / monitoring | **Display only** (recording if time allows) | The app saves attempt results to `server/data/attempts/<learner>.jsonl` (kept on the learner's side, not sent out). Shown as a stage on the screen. |
| 08 Maintenance / migration / 09 Diagnosis | **Display only** (if time allows: re-diagnosis) | Shown on the screen. If time allows, the app re-runs `diagnose.py` from `attempts.jsonl` to update the radar and feeds the result back to the factory's 01. "When a skill is updated, re-run 04 on every app" is explanation only. |

### Stage 04 testing / QA details

Target: every word in `plan.json` (about 10–15 words). All call `skills/ja-pitch-accent/scripts/` directly (no LLM).

1. Positive examples: for each word `(reading, accent)`, `render.py` → `judge.py` (`expected_accent = accent`). Expect `pass == true`.
2. Negative examples: for each word, up to 2 other accents from `perturb.py` → `render.py` → `judge.py` (`expected_accent` stays the correct one). Expect `pass == false` (distinguished).
3. Model-audio drift detection: run `judge.py` on the actual model wav produced in 03 and check that `estimated_accent` matches the Kanjium value. Words that do not match go into `mismatches` (VOICEVOX's reading drifts from the dictionary, or the judge's thresholds are off).
4. Schema / consistency check of the generated output: every word in `items.json` exists in Kanjium, its accent number matches the dictionary, it has a minimal-pair partner with the same reading and a different accent, and no required field is missing. A single failure fails the check.

Required for the demo: show detection → fix → re-test going green on the `/factory` screen. The failure should be a real one made by the build agent (an accent number recalled wrongly), captured in `factory/fixtures/llm/` for `--no-llm` replays. If a live agent run happens to make no mistake, `--fault` plants one wrong accent instead (marked as `demo_fault` in `run.json`, and said so in the video).

Example pass criteria (written in `spec.json`; tune depending on the environment, to verify):

| Metric | Criterion |
|---|---|
| Positive-example pass rate | 90% or more |
| Negative-example rejection rate (distinguishing) | 90% or more |
| Model audio vs. Kanjium agreement | 100% (dropping mismatched words from the questions is also acceptable) |
| Number of `judge` results that were `unvoiced`/exceptions | 0 |

Example `test_report.json`:
```json
{"pass": false, "positive": {"n": 12, "ok": 11}, "negative": {"n": 22, "rejected": 17},
 "model_vs_kanjium": {"n": 12, "match": 11, "mismatches": [{"item_id":"hashi-0","expected":0,"estimated":2}]},
 "errors": [], "failed_cases": [{"kind":"negative","item_id":"kaki-0","variant":1,"estimated":0}]}
```

---

## 6. Work order (dependencies)

1. `senseicore` and `lookup` / `display` / `render` / `judge` in `skills/ja-pitch-accent/scripts/` (the foundation of 04).
2. Run 04 on its own (`python -m factory.stages.s04_test`). Get this working first, above all else.
3. The 01 → 03 → 06 flow and the `/factory` screen (each stage's inputs, artifacts, and test results must be visible; required for the demo).
4. 02 and the fix loop, connecting the LLM. The "04 fails once and gets fixed" setup for the demo.
5. App screens, and the 05/07/08 displays.

---

## 7. The generated app: accent minimal-pair trainer (AISEI)

For Shin. A static web app + FastAPI (for scoring). The front end is Vue or React (whichever Shin is more comfortable with; scaffold with `npm create vue@latest` or `npm create vite@latest`). Oxlint and Vitest are optional (today, working comes first).

### 7.1 Screens

- Practice screen (`/`): minimal-pair cards (`雨 / 飴`, `箸 / 橋 / 端`, `柿 / 牡蠣` …).
  1. Selecting a word shows the `bracket` notation (`ハ[シ]ガ`) and the waveform / pitch curve of that word's model audio.
  2. A play button for the model audio (`generated/audio/*.wav`).
  3. A record button (`getUserMedia` + `MediaRecorder`). The learner says 「〇〇が」.
  4. Scoring: `POST /api/judge` → result (pass/fail, `message_ja`, the detected accent and the expected one).
  5. Pitch curve: overlay the model's and the learner's F0 (per-mora `st`; SVG or `<canvas>`).
  6. "Listening quiz": play one model at random and choose which word it is (optional; if time allows).
- Diagnosis screen (`/diagnose`): in today's example application, the learner is diagnosed here. Record the diagnostic words in order → `diagnose` → radar chart (SVG polygon). This result becomes the input to the factory's 01. The four axes heiban, atamadaka, nakadaka, odaka are measured. Grammar, vocabulary, kanji, etc. are shown faintly as "not registered (adding skills adds axes)" (mapping to the diagram's 6 axes).
- Factory screen (`/factory`): required for the demo. Lists 01–08 in order and shows what each stage received and produced (artifacts, test results). Reads `run.json` every few seconds and shows `status` (running, done, failed, display only). The 04 metrics and `iterations` (fail → fix → re-test) are visible. This screen, not the app, is the star we show the judges.
- About this app (About): credits (§8).

### 7.2 Server (`server/main.py`, FastAPI)

- `GET /api/health`
- `GET /api/items` → same content as `app/public/generated/items.json`
- `POST /api/judge` (multipart: `item_id`, `audio`) → convert to wav with `ffmpeg` → call the same function as `judge.py` → JSON (the §4.5 output). Do not store the recording file; delete the temporary file (do not send it externally).
- `POST /api/attempts` (if time allows), `GET /api/radar` (if time allows, `diagnose.py`)
- `GET /api/factory/run` → the latest `run.json`
- `POST /api/factory/start` (if time allows) → launch the factory as a subprocess
- Serve `app/dist` as static files
- Dependencies: `fastapi`, `uvicorn`, `python-multipart`, `numpy`, `praat-parselmouth`, `pydomino-prebuilt` (`requests` or `httpx`)

### 7.3 Front-end structure

```
app/src/
├── main.ts   App.vue   router.ts
├── views/{Practice,Diagnose,Factory,About}.vue
├── components/{ItemCard,RecorderButton,PitchCurve,RadarChart,StageTimeline}.vue
├── api.ts          # fetch wrapper and types (items, judge result, run.json)
└── types.ts        # Item, JudgeResult, RunLog … (same shapes as the JSON in §4, §5)
```

---

## 8. Credits and licenses (must be in the README and on the About screen)

- Kanjium (CC BY-SA 4.0): "The pitch accent notation, verb particle data, phonetics, homonyms and other additions or modifications to EDICT, KANJIDIC or KRADFILE were provided by Uros O. through his free database." + a link to https://github.com/mifunetoshiro/kanjium and the license name. EDRDG attribution (wording to verify).
- VOICEVOX: credit each character used, e.g. 「VOICEVOX:No.7」 (required by the character's terms). Show it on the app's credits screen, in the README, and in the demo video too.
- pydomino (MIT), parselmouth / Praat, FastAPI, Vue, etc. are listed in the README.
- Learner recordings: state in About that they are not stored on the server and not sent externally.

---

## 9. Notes for Claude Code (transcribed into `CLAUDE.md`)

- Never write accent numbers from your own knowledge into code or data. Ship only numbers verified by `lookup.py`. The factory's build agent may propose numbers, but only as untested proposals that 04 checks.
- Do not break the §2.3 conventions for the I/O of `skills/*/scripts/`.
- In the fix loop, only `judge_params.json` may be touched.
- Do not write code that sends recordings to an external network.
- Judge-facing screens and docs are in English; learner-facing Japanese content (screens, messages) stays in Japanese. Keep code comments short.
- When in doubt, prefer what works. Leave the if-time-allows features for later.

---

## 10. Proposed division of work and time allocation (draft)

### Division of work (rough proposal)
| Owner | Proposal |
|---|---|
| Yudai (Claude Code) | `factory/`, `skills/` SKILL.md and conventions, `app/` screens, overall integration, tuning `judge_params.json` (with a Japanese-language teacher's ear) |
| Shin | `senseicore/` (audio / f0 / align / voicevox) and implementing and measuring `judge.py`, launching VOICEVOX and checking the audio, the diagnostic recordings (Shin's voice), `server/main.py` |
| Both | Measuring 04 and deciding thresholds, the demo video flow, README and credits |

The front-end base can be Vue or React (whichever Shin is more comfortable with). Start with `npm create vue@latest` or `npm create vite@latest` (React).

### Rough time allocation (JST, currently around 17:15)
| Time | What to do |
|---|---|
| until 17:40 | Clone the repository, `uv` environment, confirm VOICEVOX launches, confirm `pydomino-prebuilt` / `parselmouth` install (whether they work on Mac arm64) |
| until 18:30 | Everything runs once: `lookup` `display` `render` `judge` work, 04 runs, `factory.run` passes 01→06 (fixed LLM outputs are fine) |
| until 19:30 | Fixes: threshold tuning, connect the LLM (01/02/fix), app screens and `/factory`, credits, README |
| 19:30–20:10 | Shoot and edit the demo video (90 seconds). As insurance, confirm it passes with `--no-llm` |
| 20:10–20:30 | Submit: check the GitHub URL, README, submit the video (submission method to verify). 20:30 is the deadline |

Priorities: 04 works (including detect → fix → re-test) > the `/factory` screen > end-to-end 01–03 and 06 > recording-to-scoring in the app > everything else.

---

## 11. Verified facts / to verify

### Verified facts
- Kanjium `accents.txt`: format (tab-separated, 3 columns, 124,137 lines, with exceptions such as part-of-speech tags and empty readings), and values such as 雨1/飴0/箸1/橋2/端0 checked in the actual file. License is CC BY-SA 4.0; attribution wording is in the README.
- VOICEVOX ENGINE: the README's API flow and Docker launch commands, the AquesTalk-style notation rules, `AccentPhrase.accent` being at least 1 and at most the mora count, `'` at the start of a phrase being an error, and one `'` being required per phrase (confirmed in the engine source).
- pydomino: the original is MIT and requires CMake to install. `pydomino-prebuilt` (PyPI) bundles wheels and the model for Linux/Windows/macOS. Installation and API behavior confirmed in the research Linux environment (Python 3.13) with dummy audio.
- parselmouth: 0.4.7 installs, and wav loading → 16kHz mono → pydomino input, plus F0 extraction, work (with a synthetic tone).
- Voice character terms of use: the credit 「VOICEVOX:キャラクター名」 is required.
- Claude Code: project skills live at `.claude/skills/<name>/SKILL.md`. Symlinks to skill folders work (official docs; confirmed on macOS: Claude Code lists `ja-pitch-accent`). `claude-agent-sdk` is on PyPI.
- VOICEVOX 0.26.3 app on an Apple Silicon Mac: the bundled engine (0.26.2) runs headless on port 50021; speaker 30 = No.7 アナウンス (credit 「VOICEVOX:No.7」; chosen over ずんだもん as a plainer adult voice); output is 24 kHz. Running it next to many parallel judge processes exhausted memory on a 16 GB Mac, so the factory runs 2 skill processes at a time (`AISEI_WORKERS`).
- `pydomino-prebuilt` + `praat-parselmouth` work on macOS arm64 (Python 3.12). pydomino prints its model path to stdout, so `judge.py` redirects it to keep the JSON contract.

### To verify
1. Judging accuracy on human recordings (thresholds were measured on VOICEVOX audio only). Judgments may vary with voice quality and microphone.
2. VOICEVOX on Windows (Shin's environment).
3. pydomino alignment accuracy on real learner speech.
4. The attribution wording required for EDRDG-derived data, and how CC BY-SA applies to derivative files.
5. How SKILL.md's custom `metadata` keys are handled, and whether the `.claude/skills` symlink is read (possible per the docs).
6. Authentication for `claude-agent-sdk` / `claude -p` (API key or login), and the SDK setting to load project skills.
7. Whether Shin's environment has ffmpeg (if not, convert to WAV in the front end).
8. Variation in dictionary values (秋, 空き, etc.). Yudai, as a Japanese-language teacher, decides the question words by ear.
9. How to expose publicly (Tunnel, etc.), and how to submit to the hackathon (where the form is).
