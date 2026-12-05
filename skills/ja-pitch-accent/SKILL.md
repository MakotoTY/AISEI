---
name: ja-pitch-accent
description: Rules and scoring criteria for Japanese (Tokyo-style) pitch accent. Use when working with a word's accent-nucleus number, [ ] notation, building minimal pairs, generating model audio, or judging the accent of a learner's recording.
metadata:
  language: ja
  domain: pitch-accent
  layer: specific
  contract: aisei-skill/v1
---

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
- Never recall accent numbers from memory. Always look them up with `scripts/lookup.py` (Kanjium).
- Heiban and odaka sound the same on the bare word. Attach a particle (「が」) and distinguish them by whether the particle falls. When having learners say a word, always have them say it as 「〇〇が」.

## Notation (shown to the learner)
- `]` = fall (the mora right before it is the last high one), `[` = rise.
- Rule: put `[` after the 1st mora (omit it when the nucleus is 1). When the nucleus n ≥ 1, put `]` after the n-th mora. Write it in the form with the particle attached.
- Example: `{"reading":"ハシ","accent":2}` → `ハ[シ]ガ` (output of `display.py`).
- Internally it is kept as kana + number. `[ ]`, H/L (`HLL`), and VOICEVOX's `'` notation are all generated mechanically from this number (`display.py`). Humans do not write `'`.

## How judgment works
- The only thing examined is the position of the fall in F0 (voice pitch). Vowel quality (formants) is not examined.
- The rise is not used for scoring, because it can be unclear when the 1st mora is a heavy syllable. Pass/fail is decided by whether the fall is in the right place.
- Judgment is a match of "is the fall after the n-th mora (0 = no fall)". No partial credit or graded scoring.
- Differences in speakers' voice pitch are absorbed by measuring relative to the median of the whole utterance (in semitones).
- Thresholds live in `data/judge_params.json` (the only file the factory's fix loop may change).
- Words not in the dictionary return "unknown". Do not guess an accent.

## Scripts used
All scripts read one JSON object on stdin and write one JSON object on stdout (`{"ok": true, ...}` or `{"ok": false, "error": {...}}`). Run from the repository root: `python skills/ja-pitch-accent/scripts/<name>.py < in.json`.

| script | Role |
|---|---|
| `lookup` | Kanjium entries (`mode: entry`), minimal pairs (`mode: minimal_pairs`, `seed` or `auto`), `verify_seed` |
| `display` | `[ ]` notation, H/L, VOICEVOX `'` notation |
| `perturb` | Wrong-accent variants for negative tests (minimal-pair partners first) |
| `render` | Model audio via VOICEVOX ENGINE (`engine: "synth"` gives a pitch-tone stand-in for tests) |
| `judge` | Estimate the accent of a recording and compare it with the expected one |
| `diagnose` | Per-pattern accuracy (radar axes) from attempt results |

In stage 04 testing, factory code calls them directly. No LLM is in that loop.

## Limitations
Word-level, Tokyo-style only. Assumes utterances with the particle 「が」 attached. Words with multiple accents in Kanjium (such as `0,2`) are not used in minimal pairs. When the recording environment is poor (noise, F0 cannot be extracted), it cannot judge and returns `unvoiced`.

## Data and credits
`data/accents.txt` is Kanjium's raw accent data, unmodified, under CC BY-SA 4.0 (`data/LICENSE-kanjium.txt`, `data/ATTRIBUTION.md`).
