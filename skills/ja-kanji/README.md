# ja-kanji (v2 skill, in progress)

Kanji knowledge for AISEI v2 (`docs/SPEC-v2.md` §3.2). This folder currently holds the data layer: JLPT-equivalent kanji levels built only from official tables and open data. The app modules, content tools and verifiers come next (`SKILL.md` and `skill.json` are added together with them, so the v1 factory does not pick this skill up yet).

## JLPT-equivalent levels (unofficial estimate)

`data/kanji_levels.csv`: one kanji per row, 2,436 rows (2,136 jōyō + 300 frequent non-jōyō).

| N5 | N4 | N3 | N2 | N1 |
|---:|---:|---:|---:|---:|
| 103 | 181 | 350 | 550 | 1,252 (300 non-jōyō) |

405 kanji carry a secondary level (`level_sub`). The JLPT has published no kanji lists since 2010, so always label these levels "N3-equivalent (unofficial)". The method is in `scripts/levels/README.ja.md` §3 (deterministic; same inputs give the same table). Against a commercial JLPT kanji textbook's level lists (used locally only, not distributed): 80.3% main-level agreement, 89.5% main-or-secondary agreement, 99.4% of its kanji included.

Rebuild (from the repo root, with a Python that has `xml.parsers.expat`, e.g. `.venv/bin/python`):

```sh
python skills/ja-kanji/scripts/levels/refresh.py            # re-fetch EDRDG data, verify pinned tables, rebuild
python skills/ja-kanji/scripts/levels/refresh.py --fixed    # also re-extract the pinned tables (cd scripts/levels && npm install first)
python -m factory.sources                                   # licence-driven freshness check for every skill
```

| File | What it is |
|---|---|
| `sources.json` | The sources, their licences, pinned hashes (fixed tables) and update obligations (living datasets). Read by `factory/sources.py` |
| `data/raw/*.csv` | Tables extracted from 常用漢字表, 音訓の段階別割り振り表, 漢字出現頻度表 Ver.1.3, 表外漢字字体表 (Wikipedia transcription). Byte-identical to the original pipeline's output (SHA-256 pinned) |
| `data/kanji_levels.csv`, `data/build_report.json` | The level table and its build checks |
| `data/sources.lock.json` | When each living source was last fetched, its version and hash |
| `scripts/levels/extract_pdf.cjs`, `extract_hyogai.py` | Headless versions of the original browser-console extractors (same pdf.js 3.11.174, same coordinate rules) |
| `scripts/levels/extract_edrdg.py`, `build_levels.py`, `validate.py` | The original pipeline scripts, unchanged |

Licences: see `data/ATTRIBUTION.md`. The level table includes CC BY-SA 4.0 material (KANJIDIC2, JMdict/JMnedict counts, the Wikipedia table), so it is distributed under CC BY-SA 4.0.
