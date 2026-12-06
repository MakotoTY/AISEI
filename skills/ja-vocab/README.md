# ja-vocab (v2 skill, in progress)

Vocabulary knowledge for AISEI v2 (`docs/SPEC-v2.md` §3.3). For now this folder holds the data layer: JMdict entries that have a priority tag. Modules, content tools and verifiers come next.

`data/jmdict.jsonl`: 30,198 entries (of 219,410), 22,678 of them "common" (news1 / ichi1 / spec1 / spec2 / gai1). One entry per line:

```json
{"source":"jmdict","version":"2026-12-06","id":1582710,"common":true,
 "kanji":[{"text":"日本","pri":["news2","nf25","spec1"]}],
 "kana":[{"text":"にほん","pri":["news2","nf25","spec1"]},{"text":"にっぽん","pri":["spec1"]}],
 "senses":[{"pos":["n"],"gloss":{"en":["Japan"]}},{"gloss":{"fr":["Japon"]}}]}
```

- Tags stay as JMdict entity names (`n`, `v5r`, `uk`); `data/jmdict.meta.json` `tags` maps them to descriptions.
- Gloss languages: en (all entries), de, ru, nl, hu, es, fr, sl, sv. There are no Vietnamese, Chinese, Korean, Indonesian, Tagalog, Nepali or Thai glosses; those learners need the multilingual official term lists (SPEC-v2 §3.3).
- Non-English glosses sit in their own senses without POS and do not line up with the English sense numbers.

Rebuild (the EDRDG licence requires regular updates; `python -m factory.sources` reports when it is due):

```sh
.venv/bin/python skills/ja-vocab/scripts/ingest_jmdict.py --refresh
```

The conversion is the same as `scripts/ingest_jmdict.py` in silloi/yasashii-refs. Licence: CC BY-SA 4.0, see `data/ATTRIBUTION.md`.
