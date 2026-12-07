# AISEI Spec v2 (proposal): a factory that composes teacher apps from skills

Status: proposal, 2026-12-06. It replaces `SPEC.md` (the hackathon spec) once P0 lands. The hackathon is over; development is now single-owner (Yudai), so the v1 folder ownership split no longer applies.

## 0. What changes, in one paragraph

In v1 the app was a fixed template. The factory only swapped its content (`items.json`, model audio, settings), and the star of the run was stage 04 judging pitch-accent audio. The factory therefore looked like a speech-analysis pipeline, and its agents wrote data, never code. In v2 the factory builds **software**. A spec says what one learner needs. An architect agent picks **app modules** from a catalog of skills (pitch accent, kanji, vocabulary, ...) and designs the screens and the flow. A build agent **writes the app code** that composes those modules and requests their content. A deterministic harness, made of each skill's verifiers plus holdout scenarios, decides whether it ships. Speech analysis moves to where it belongs: it is a runtime capability of one app module, which the factory also uses as a test oracle.

### Three layers

| Layer | What it is | Who writes it | Examples |
|---|---|---|---|
| **Factory** | The line that turns a spec into a running app: 01 spec → 02 design → 03 build → 04 test → fix loop → 05 review → 06 deploy → 07 operate → 08 maintain → 09 diagnose → 01 | Humans (once) | `factory/` |
| **Skills** (knowledge + parts) | One folder per language × domain: rules for agents, licensed data, **app modules** (UI + runtime), content tools, **verifiers**, diagnosis axes | Domain experts (the teacher) | `skills/ja-pitch-accent`, `skills/ja-kanji`, `skills/ja-vocab` |
| **App** (product) | What one learner uses: a thin shell plus the modules the factory chose, wired by generated code | The factory (build agent + deterministic assembly) | `apps/<app_id>/` |

The language-global / language-specific split from the planning memo still holds. It applies inside the skill layer (`skills/_global/*` vs. `skills/ja-*`) and inside the app runtime (`senseicore/`, which is language-independent). It is no longer confused with the factory/app split.

### Software Factory properties v2 must satisfy

| Property | v1 | v2 target |
|---|---|---|
| A spec drives the run | Radar → "weakest accent type" only | Learner profile + goals (Can-do) + diagnosis → `spec.json` that decides features, not just content |
| Agents write the product | Agents proposed words and accent numbers | Agents write app code (routes, screens, glue, config) and propose content |
| Parts are selected and combined | One skill; selection in 02 was cosmetic | 02 picks modules from several skills; 03 composes them; skills enrich each other's modules |
| A harness, not human review, decides | Yes: deterministic stage 04 | Kept and widened: build checks, content verifiers per skill, holdout E2E scenarios, license/privacy checks |
| Converges without humans | Fix loop over content | Fix loop over code **and** content; verifiers and skills are read-only to the agent |
| One line, many products | One app shape | Different learners get structurally different apps from the same line |

---

## 1. Repository layout (target)

```
<repo>/
├── SPEC.md  CLAUDE.md  README.md
├── skills/
│   ├── _global/                 # language-independent skill parts
│   │   ├── srs/                 # spaced-repetition scheduler module
│   │   ├── quiz/                # multiple-choice / cloze quiz engine module
│   │   └── levels/              # Reference Framework (A1–C2) <-> JLPT-equivalent mapping notes
│   ├── ja-pitch-accent/         # existing skill, restructured (§3.1)
│   ├── ja-kanji/                # new (§3.2)
│   └── ja-vocab/                # new (§3.3)
├── senseicore/                  # runtime libraries shared by modules (audio, f0, align, voicevox, radar, contract)
├── factory/
│   ├── run.py  registry.py  agent.py  fix.py
│   ├── stages/s01_spec.py … s09_diagnose.py
│   ├── scaffold/                # the app shell the build agent starts from (§5)
│   ├── scenarios/               # holdout scenario generator + runner (§4, stage 04)
│   └── runs/<run_id>/           # run.json, spec.json, design.json, build log, test_report.json
├── apps/<app_id>/               # generated apps (one per learner/spec); git-ignored except fixtures
└── server/                      # shared runtime host: mounts only the modules an app declares
```

`app/` (v1) becomes the first fixture of `apps/`: the pitch-only app, rebuilt by the v2 line from the v1 spec.

---

## 2. Skill contract v2

v1 fixed six script names (`lookup / display / perturb / render / judge / diagnose`). That shape only fits pronunciation; a vocabulary skill would answer `not_supported` to half of them. v2 keeps the stdin/stdout JSON convention (`senseicore/contract.py`, `{"ok": true, ...}` / `{"ok": false, "error": {...}}`), but splits what a skill offers into four kinds of parts, declared in a manifest.

```
skills/<lang>-<domain>/
├── SKILL.md            # rules and judgment criteria, for agents (frontmatter as in v1)
├── skill.json          # manifest: modules, content types, verifiers, axes, licenses (read by registry)
├── sources.json        # data sources, pins, update obligations (read by factory/sources.py, §2.2)
├── data/               # licensed data + ATTRIBUTION.md + refresh scripts
├── scripts/            # content tools: lookup.py, select.py, diagnose.py (+ skill-specific ones)
├── modules/<module>/   # app parts: component(s) + optional runtime endpoint + content schema
├── verify/             # verifiers (deterministic, no LLM) + stock scenarios
└── tests/
```

### 2.1 `skill.json`

```json
{
  "name": "ja-kanji",
  "contract": "aisei-skill/v2",
  "layer": "specific",
  "language": "ja",
  "axes": [
    {"id": "kanji.level", "label": "Kanji reach (JLPT-equivalent, unofficial)"},
    {"id": "kanji.on",    "label": "On readings"},
    {"id": "kanji.kun",   "label": "Kun readings"},
    {"id": "kanji.meaning","label": "Meaning recall"}
  ],
  "content_types": {
    "kanji_card": "modules/kanji-card/content.schema.json",
    "kanji_reading_q": "modules/kanji-reading-quiz/content.schema.json"
  },
  "modules": [
    {"id": "kanji-card", "component": "modules/kanji-card/KanjiCard.vue",
     "consumes": "kanji_card", "needs": [], "provides_axes": ["kanji.meaning"]},
    {"id": "kanji-reading-quiz", "component": "modules/kanji-reading-quiz/ReadingQuiz.vue",
     "consumes": "kanji_reading_q", "needs": [], "uses_modules": ["_global/quiz"],
     "provides_axes": ["kanji.on", "kanji.kun"]}
  ],
  "enrichers": [
    {"id": "kanji-breakdown", "input": "word", "output": "kanji_card[]",
     "script": "scripts/breakdown.py"}
  ],
  "verifiers": [
    {"id": "reading-is-joyo", "applies_to": "kanji_reading_q", "script": "verify/reading_is_joyo.py"},
    {"id": "distractors-wrong", "applies_to": "kanji_reading_q", "script": "verify/distractors.py"},
    {"id": "level-bound", "applies_to": ["kanji_card", "kanji_reading_q"], "script": "verify/level_bound.py"}
  ],
  "licenses": ["CC-BY-SA-4.0 (KANJIDIC2, EDRDG)", "告示 (常用漢字表, 学年別漢字配当表)", "PDL-1.0 (音訓割り振り表, 漢字出現頻度表)"]
}
```

- **Module**: an app part. It has a UI component, a content schema it consumes, and optionally a runtime endpoint (`modules/<id>/service.py`, mounted by `server/` under `/api/m/<skill>/<module>/…`). `needs` lists runtime requirements (`mic`, `server`, `tts`) that design (02) must satisfy.
- **Content tools** (`scripts/`): `lookup` (ground truth), `select` (choose items for a target and level), `diagnose` (attempt log → axes). Skill-specific tools stay allowed (`render`, `perturb` for pitch).
- **Enricher**: lets one skill decorate another skill's content. A vocabulary card can show the kanji breakdown (`ja-kanji`) and the accent notation and model audio (`ja-pitch-accent`). This is how parts **combine**, not just sit side by side.
- **Verifier**: `python verify/<id>.py < {"items": [...], "spec": {...}} > {"ok": true, "pass": bool, "failures": [...]}`. No LLM inside. Each failure carries an `item_id` and a `reason` written for the build agent, but **not** the correct answer.

### 2.2 Data sources and their upkeep (shared by every skill)

Language data comes in two kinds, and both need care that has nothing to do with any one language:

- **fixed**: a dated, official table (a cabinet notice, a ministry PDF, a pinned wiki revision). It should never change silently.
- **living**: a dataset that keeps changing (JMdict, KANJIDIC2, CC-CEDICT, Wiktionary dumps, …). Some licences oblige users to keep it current; the EDRDG licence requires software using its files to update them regularly.

Each skill declares its sources in `skills/<skill>/sources.json` (implemented: `ja-kanji`, `ja-pitch-accent`):

```json
{"skill": "ja-kanji",
 "refresh": "python3 skills/ja-kanji/scripts/levels/refresh.py",
 "outputs": ["skills/ja-kanji/data/kanji_levels.csv"],
 "sources": [
   {"id": "joyo_2010", "kind": "fixed", "raw": "skills/ja-kanji/data/raw/joyo_2010.csv",
    "sha256_no_bom": "9698…", "license": "告示 (not copyrighted)", "attribution": "…"},
   {"id": "kanjidic2", "kind": "living", "file": "https://www.edrdg.org/kanjidic/kanjidic2.xml.gz",
    "license": "CC-BY-SA-4.0", "update_obligation": {"by": "EDRDG licence", "max_age_days": 30}}]}
```

- The skill's `refresh` command re-fetches its living sources, re-checks the pinned hashes of its fixed tables, rebuilds its outputs, and writes `data/sources.lock.json` (fetch date, version, hash per source).
- `python -m factory.sources` (implemented) reports every source of every skill: `ok`, `overdue` (an obligation's `max_age_days` passed), `never` (never fetched), or `pin_broken` (a fixed table changed). It exits non-zero when any of them needs attention, so it can run from cron or CI. `--refresh` runs the refresh of each skill that is due.
- Stage 08 (§4) builds on it: after a refresh, every app built with that skill goes back through stage 04, so a dictionary update that invalidates shipped content is caught by the same harness that shipped it.
- Obligations are declared per source, never assumed per language. A Chinese skill on CC-CEDICT, or an English one on Wiktionary data, uses the same manifest. `attribution` and `license` from the manifests also feed the credits page that 03 generates.

### 2.3 Rules carried over from v1

- Never write domain facts (accent numbers, readings, levels, glosses) from model memory into data. Agents may propose them; verifiers check them against `lookup`.
- Verifiers, skill data and skill modules are read-only to the factory's agents. A run that changes them is reverted (as v1 did for everything except `judge_params.json`).
- Learner recordings are never stored by the factory nor sent externally.

---

## 3. The first three skills

### 3.1 `ja-pitch-accent` (existing, restructured)

| Part | Content |
|---|---|
| Data | Kanjium accents (CC BY-SA 4.0), `pairs_seed.json`, `judge_params.json` |
| Modules | `pitch-minimal-pair` (listen / record / score; needs `mic`, `server`, `tts`), `pitch-notation` (display-only `[ ]` / H-L notation) |
| Runtime | `judge` (pydomino + parselmouth) mounted as `/api/m/ja-pitch-accent/pitch-minimal-pair/judge` |
| Enricher | `accent-for-word`: word → accent notation + verified model audio (used by `ja-vocab` cards) |
| Verifiers | `accent-matches-kanjium`, `minimal-pair-valid`, `judge-discriminates` (v1 stage 04: positive/negative VOICEVOX audio), `model-audio-agrees` |
| Axes | `pitch.heiban / atamadaka / nakadaka / odaka` (v1 radar) |

All v1 stage-04 logic moves here, into `verify/`. The factory stops knowing anything about audio.

### 3.2 `ja-kanji` (new)

Data, chosen from the catalog in [silloi/yasashii-refs](https://github.com/silloi/yasashii-refs) (a read-only reference for AISEI). Each skill keeps its own copy under `skills/<skill>/data/`, rebuilt by its own scripts and declared in its `sources.json`:

| Source | Use | License / handling |
|---|---|---|
| KANJIDIC2 (`kanjidic2.jsonl`, 3,125 chars with grade / old JLPT level / frequency) | Readings, meanings (en/es/fr/pt), stroke count, **ko and vi readings** (bridge for Korean and Vietnamese learners) | CC BY-SA 4.0, EDRDG attribution; **must be refreshed regularly** (EDRDG licence) |
| 常用漢字表 (`joyo-kanji-hyo.jsonl`, 2,136 chars, 4,388 on/kun readings + examples) | Ground truth for "is this an official reading of this kanji" | 告示, not copyrighted |
| 学年別漢字配当表 (`gakunen-kanji.jsonl`) | School grade | 告示 / PDL 1.0 |
| 音訓の段階別割り振り表 (平成29年) | Which reading is taught at which school stage | PDL 1.0. **Done**: `skills/ja-kanji/data/raw/mext_onkun_2017.csv` |
| 漢字出現頻度表 順位対照表 Ver.1.3 | Book / news / web frequency ranks | PDL 1.0. **Done**: `skills/ja-kanji/data/raw/bunka_freq_v1_3.csv` |
| JLPT-equivalent kanji levels (procedure in yasashii-refs `docs/jlpt-kanji-levels.md`) | Level bound for content; always labelled "N3-equivalent (unofficial)" | CC BY-SA 4.0 (derived). **Done**: pipeline ported to `skills/ja-kanji/scripts/levels/`, output `data/kanji_levels.csv` (N5 103 / N4 181 / N3 350 / N2 550 / N1 1,252 incl. 300 non-jōyō; 405 with a secondary level). The pinned input tables reproduce byte-for-byte, and the build reproduces the documented validation (80.3% main-level / 89.5% main-or-secondary agreement with a commercial textbook list, used locally only) |

Modules:
- `kanji-card`: the kanji, its meaning in the learner's language, readings with the learner's L1 bridge (e.g. Sino-Vietnamese reading for Vietnamese speakers), and 2–3 example words (via `ja-vocab` enricher).
- `kanji-reading-quiz`: given a word in context, choose the reading. Built on `_global/quiz`.
- `kanji-in-words`: one kanji, several words that contain it with different readings (on vs. kun).

Verifiers (all deterministic):
- `reading-is-joyo`: the target reading is listed for that kanji in 常用漢字表 (or the word's reading is in JMdict, for compound-specific readings).
- `distractors-wrong`: no distractor is also a valid reading of the word (checked against JMdict readings of that headword).
- `level-bound`: every kanji shown without furigana is at or below the spec's level bound (JLPT-equivalent estimate).
- `examples-exist`: every example word exists in JMdict with the stated reading.
- `l1-bridge-correct`: ko/vi readings shown match KANJIDIC2.

Axes: `kanji.level`, `kanji.on`, `kanji.kun`, `kanji.meaning`.

### 3.3 `ja-vocab` (new)

| Source | Use | License / handling |
|---|---|---|
| JMdict | Headwords, readings, POS, glosses, notes, xrefs, antonyms, loanword sources, priority tags (`news1`, `ichi1`, `spec1`, `nfXX`) as a frequency proxy | CC BY-SA 4.0, EDRDG attribution; regular refresh (living source, §2.2). **Done**: `skills/ja-vocab/scripts/ingest_jmdict.py` → `skills/ja-vocab/data/jmdict.jsonl`, the 30,198 entries with a priority tag (22,678 "common"), all 9 gloss languages |
| JMdict "Extra" (now called "regular") in [yomidevs/jmdict-yomitan](https://github.com/yomidevs/jmdict-yomitan) | Not needed as a source | Checked: a Yomitan-format rendering of the same JMdict XML, built daily (introduced by stephenmk), dictionaries CC BY-SA 4.0, code MIT. The extra information it shows (notes, xrefs, antonyms, source languages, other forms) is already in the XML we ingest. Jitendex (stephenmk) adds Tatoeba examples; a candidate later for example sentences |
| JMnedict | Exclude name-only readings and words | CC BY-SA 4.0 |
| 「生活Can do」一覧 (`seikatsu-cando.jsonl`, 785 statements, A1–B2) | **Spec source**: what the learner wants to do in life (hospital, work, disaster). Maps goals → situations → vocabulary | PDL 1.0 (+ JF Can-do attribution) |
| Domain term lists: 法令用語対訳 (JLT), 気象庁 多言語辞書, 厚労省 雇用管理用語集, 医療 多言語説明資料, やさしい日本語書き換え例 | Situation vocabulary with official translations and plain-Japanese rewrites | PDL 1.0 (each `*.meta.json` has the attribution) |
| 日本語教育語彙表 | Not used as data (research/education only, no redistribution). Reference only | outreach |

JMdict gloss coverage among the ingested entries: en 30,198 (all), de 29,064, ru 24,662, nl 20,970, hu 18,635, es 17,907, fr 13,097, sl 8,145, sv 5,892. **There are no Vietnamese, Chinese, Korean, Indonesian, Tagalog, Nepali or Thai glosses at all**, and some non-English glosses are poor (the Hungarian glosses of 日本 are "japán lakk" etc.). Meanings for those learners therefore come from the multilingual official term lists (MHLW medical documents: vi, zh-Hans, ko, th, tl, ne, id, …; MHLW employment terms and JMA weather terms: 14 languages incl. vi), and for kanji from KANJIDIC2's ko/vi readings. When none covers a word for the learner's language, `gloss-matches` drops it rather than letting an agent translate it.

There is no open per-word level list. The word level is therefore **derived**: the highest JLPT-equivalent level of its kanji (`ja-kanji`) combined with the JMdict priority tags. The `level-bound` verifier states this rule explicitly instead of pretending to have an official level.

Modules:
- `word-card` (flashcard): word, reading, gloss in the learner's language. Enriched by `ja-kanji` (breakdown) and `ja-pitch-accent` (notation + model audio).
- `cloze`: sentence with a blank; uses Can-do situation examples. Built on `_global/quiz`.
- `plain-rewrite`: official term ↔ plain-Japanese rewrite (from the rewrite list), for life-information goals.

Verifiers:
- `in-jmdict`: headword + reading exist in JMdict as a common word (not JMnedict-only).
- `gloss-matches`: the shown gloss is one of that entry's glosses in the target language. If the target language has no JMdict gloss, a domain term list is used, or the item is dropped.
- `level-bound`: see above. Over-level kanji must carry furigana.
- `cando-coverage`: every Can-do goal in the spec has at least N words from its situation.
- `cloze-unique`: exactly one option fits the blank (no other option is a JMdict synonym with the same POS).

Axes: per Can-do domain (`vocab.health`, `vocab.work`, …) and `vocab.level`.

### 3.4 Global parts

- `_global/srs`: scheduler module (no language knowledge). Every content module can be scheduled.
- `_global/quiz`: quiz engine (MCQ, cloze, typed answer). Used by `kanji-reading-quiz` and `cloze`.
- `_global/levels`: mapping notes between the Reference Framework for Japanese Language Education (A1–C2, which the Can-do list uses) and the JLPT-equivalent estimates. 01 uses it to turn "A2, wants to see a doctor" into level bounds for every skill.

---

## 4. Factory stages v2

`python -m factory.run --spec specs/<learner>.json [--no-llm] [--record] [--fault]`. `run.json` keeps the v1 shape (stages, iterations), so the `/factory` screen still works.

Until it replaces the v1 line, P0 runs as `python -m factory.v2.run --learner shin [--no-llm] [--record] [--fault] [--code-fault]` (`factory/v2/`). The learner's device comes from `factory/fixtures/<learner>/profile.json`. Agent replies are recorded under `factory/fixtures/llm/v2/`. `--code-fault` plants a type error in the generated code as the fallback demo for the code half of the fix loop, like `--fault` does for content.

| Stage | Input → output | Who decides |
|---|---|---|
| **01 Spec** | Learner profile (L1, UI language, device, mic yes/no), goals (Can-do ids or free text), latest radar from any skill's `diagnose` (optional) → `spec.json`: goals, level bounds per skill, target axes, constraints, **acceptance criteria** | LLM drafts; schema + "every goal maps to a Can-do id or an axis" check |
| **02 Design** | `spec.json` + skill catalog (`skill.json` of every skill) → `design.json`: screens, which module on which screen, flow (e.g. "daily: 5 kanji → words using them → say each word"), content requests per module, enrichers to apply, required capabilities, license obligations | Architect agent drafts; deterministic checks: modules exist, `needs` satisfiable (no `mic` module when the learner has no mic), content types match, every target axis has a module, credits list complete |
| **03 Build** | `design.json` + scaffold → `apps/<app_id>/` | (a) **Code**: the build agent writes routes, screen components composing the modules, the flow/state glue, settings. It can only write inside `apps/<app_id>/`. (b) **Content**: for each content request, `select.py` of the owning skill proposes candidates, and the agent may adjust or add items (its own proposals are allowed and get verified). (c) Deterministic assembly: enrichers, TTS, `content/*.json`, credits page from license obligations |
| **04 Test** | the built app → `test_report.json` | Deterministic only, in four layers (below) |
| Fix loop | failures → build agent → re-run 04 (max 3) | The agent edits app code and content; verifiers, skills and scaffold are read-only (diffs reverted and logged) |
| **05 Review** | deterministic: credits text present for every license, VOICEVOX credit, no external `fetch` of recordings, accessibility lint. An LLM review may comment but **cannot block or pass** | Code |
| **06 Deploy** | `vite build` → `server/` serves `apps/<app_id>/dist` and mounts only declared module endpoints | Code |
| **07 Operate** | attempts → `apps/<app_id>/data/attempts.jsonl` (local only) | App |
| **08 Maintain** | `python -m factory.sources` (§2.2) finds overdue living sources or broken pins → the skill's `refresh` → **re-run 04 on every app** built with that skill (and on skill code updates); failing apps go through the fix loop | Code + agent |
| **09 Diagnose** | each module's attempts → that skill's `diagnose` → radar → next 01 | Code |

### Stage 04 in detail

1. **Build gate**: `vue-tsc --noEmit` and `vite build` pass; every module in `design.json` is actually rendered on some route.
2. **Content contracts**: every content file validates against its module's `content.schema.json`.
3. **Domain verifiers**: every verifier whose `applies_to` matches runs on the content (pitch: Kanjium + acoustic; kanji: 常用漢字表 / level / distractors; vocab: JMdict / gloss / Can-do coverage). Thresholds come from `spec.json` acceptance criteria.
4. **Holdout scenarios** (StrongDM style): a separate scenario agent writes Playwright scenarios from `spec.json` **only** (it never sees the design or code), e.g. "the learner completes today's flow; every word shown in the kanji step reappears in the vocabulary step; recording a correct model audio scores as pass". The build agent never sees these scripts, only their failure messages. Skills also ship stock scenarios per module (`verify/scenarios/*.spec.ts`).

What made v1's demo work is kept: the build agent makes real mistakes (a wrong reading, a distractor that is also correct, an accent number, an over-level kanji), 04 catches them with ground truth, the agent fixes them, and the re-test goes green. v2 adds a code-level failure class (a module not wired, a broken flow) caught by layers 1 and 4.

---

## 5. App layer

- **Scaffold** (`factory/scaffold/`, hand-written, small): Vite + Vue 3 + TypeScript, router, design tokens, learner settings (UI language, furigana on/off), local attempt log, a credits page generated from license obligations, and the module loader (`import` from `skills/*/modules/*` via an alias).
- **Generated** by 03: `src/routes.ts`, `src/screens/*.vue` (composition of modules), `src/flow.ts` (session flow and state between modules), `content/*.json`, `app.json` (which modules and endpoints are enabled).
- **Server**: one FastAPI host. It reads `apps/<app_id>/app.json` and mounts only those module services. Without a `mic` module, no audio endpoint exists at all.

As built for P0:

| Part | Where | Notes |
|---|---|---|
| Toolchain | `package.json` at the repo root | One `node_modules/` for every generated app and every skill module (Vue, vue-router, Vite, vue-tsc). `npm install` once. |
| Scaffold | `factory/scaffold/` | `index.html`, `vite.config.ts` (aliases `@skills` → `skills/`, `@shell` → `src/shell/`; `dedupe` keeps one Vue), `src/main.ts`, `src/shell/{App,About}.vue`, `src/shell/types.ts`. |
| Written by the build agent | `src/app.config.ts`, `src/routes.ts`, `src/flow.ts`, `src/screens/*.{vue,ts}` | Any other path in its reply is refused, so the shell, the build config and the skills stay as they are. |
| Written by the factory | `public/content/<module>/content.json` (+ audio), `public/content/app.json` | `app.json` lists the modules and the credits (voice credits from the content, the rest from each skill's `skill.json` `credits`). The shell's About page renders it. |
| Server | `server/apps.py` | `AISEI_APP=<app_id> uvicorn server.apps:app`; without it, `apps/latest.json` names the app. Mounts `skills/<skill>/<module>/service.py` routers under `/api/m/<skill>/<module>` and serves `apps/<app_id>/dist`. |

Example of two different products from the same line:

| Learner | Spec | Resulting app |
|---|---|---|
| A: Vietnamese L1, A2, no mic at work, goal "see a doctor" (Can-do: 医療機関で治療を受ける) | kanji ≤ N4-eq, vocab from medical Can-do + MHLW medical terms | Kanji cards with Sino-Vietnamese bridge → word cards for the clinic (受付, 保険証, 症状…) with kanji breakdown and plain rewrites → cloze with clinic sentences. No pitch module (no mic). |
| B: English L1, B1, pitch radar weak on 尾高 | pitch target odaka, vocab ≤ N3-eq | v1's minimal-pair trainer, plus word cards for the practiced words with pitch notation and model audio. |

---

## 6. Migration from v1

| v1 | v2 |
|---|---|
| `factory/stages/s04_test.py` (pitch-specific) | `skills/ja-pitch-accent/verify/*` + generic `s04_test.py` that runs verifiers by manifest |
| `factory/agent.py` (pitch prompts) | generic agent runner; prompts built from `SKILL.md` + `design.json`; record/replay kept |
| `factory/fix.py` (revert all but `judge_params.json`) | revert everything outside `apps/<app_id>/` |
| `app/` (fixed template) | `factory/scaffold/` + modules extracted into `skills/ja-pitch-accent/modules/` |
| `server/main.py` (fixed routes) | module mounting by `app.json` |
| `registry.py` (frontmatter only) | reads `skill.json` |
| `/factory` screen | unchanged contract (`run.json`); adds the design graph (modules per screen) |

## 7. Phases

| Phase | Done when |
|---|---|
| P0 Contract | `skill.json` v2 + pitch skill restructured; v2 line rebuilds the v1 app **by generating its code** from scaffold + pitch modules; stage 04 green |
| P1 Kanji | `ja-kanji` modules and verifiers on top of the data already in place (levels done; add KANJIDIC2 readings/meanings and 常用漢字表 readings to `skills/ja-kanji/data/`); a kanji-only app built from a spec, with one real agent mistake caught and fixed |
| P2 Vocab + composition | `ja-vocab` modules and verifiers on JMdict (`skills/ja-vocab/data/`), Can-do → spec in 01; learner A's app (§5) built end to end with enrichers across all three skills |
| P3 Harness depth | holdout scenario agent + Playwright runner; 08 refresh (source check done) re-tests all apps |

Done so far (2026-12-06): `skills/ja-kanji` level data and pipeline, `skills/ja-vocab` JMdict data, `sources.json` for all three skills, `factory/sources.py`.

P0 status (2026-12-06): the code-generation half works end to end on the pitch skill.

- `skills/ja-pitch-accent/skill.json` and its `pitch-minimal-pair` module (component, `service.py`, content schema).
- The scaffold, the shared toolchain, and `server/apps.py`.
- `factory/v2/` (design, codegen, code tests, a run with a fix loop over code and content).

In live runs, the architect agent designed a two-screen app ("Drill" for 尾高 vs 平板 pairs, "Review" for the rest). The build agent wrote the routes, the screens and a small progress store, and they type-checked on the first try. Stage 04 caught a real content mistake (畑, which has more than one accent in Kanjium); the agent replaced it and the re-test went green. With `--code-fault`, 04 caught the planted type error and the build agent fixed the screen.

Still open for P0:

- Content still goes through v1's `app/public/generated/` before it is packed into the app.
- Verifiers still live in `factory/stages/s04_test.py`, not in `skills/*/verify/`.
- `factory.run` is still the v1 line.

## 8. Open questions

- How much code freedom for the build agent: compose provided modules only, or also write new small components (e.g. a custom summary screen)? Proposal: both, but new components cannot import network APIs, and must pass layers 1 and 4.
- Learner UI language: generated per L1, or Japanese + glosses only.
- `skills/ja-vocab/data/jmdict.jsonl` is 23.7 MB, and each monthly refresh adds a new version to git history. If that grows too much: common entries only (~19 MB), English senses only (~10 MB), non-English glosses in a separate file, or keep it out of git and rebuild it on setup.
- Python: Homebrew's Python 3.14/3.15 on this Mac fails to load `pyexpat`, so XML ingests need `.venv/bin/python` (3.12) or 3.13.
