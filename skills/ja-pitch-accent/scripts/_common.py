"""Shared helpers for ja-pitch-accent scripts (kana, morae, Kanjium, accent types)."""
from __future__ import annotations

import json
import re
import sys
from functools import lru_cache
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = SKILL_DIR / "data"
REPO_ROOT = SKILL_DIR.parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

try:  # shared wrapper lives in senseicore (owned by app side)
    from senseicore.contract import run  # type: ignore
except ImportError:  # temporary fallback until senseicore/contract.py lands

    class SkillError(Exception):
        def __init__(self, code: str, message: str = ""):
            super().__init__(message or code)
            self.code = code
            self.message = message or code

    def run(main_fn):  # noqa: D401
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        try:
            raw = sys.stdin.buffer.read().decode("utf-8")
            inp = json.loads(raw) if raw.strip() else {}
            out = main_fn(inp)
            code = 0 if out.get("ok", False) else 1
        except SkillError as e:
            out, code = {"ok": False, "error": {"code": e.code, "message": e.message}}, 1
        except Exception as e:  # noqa: BLE001
            out, code = {"ok": False, "error": {"code": "internal", "message": f"{type(e).__name__}: {e}"}}, 1
        sys.stdout.write(json.dumps(out, ensure_ascii=False))
        sys.stdout.write("\n")
        sys.exit(code)
else:  # pragma: no cover
    try:
        from senseicore.contract import SkillError  # type: ignore
    except ImportError:
        class SkillError(Exception):
            def __init__(self, code: str, message: str = ""):
                super().__init__(message or code)
                self.code = code
                self.message = message or code


def fail(code: str, message: str = ""):
    raise SkillError(code, message)


def log(*args) -> None:
    print(*args, file=sys.stderr)


# ---- kana / morae ----
_MORA_RE = re.compile(r"[ァ-ヴ][ァィゥェォャュョ]?|ッ|ン|ー")


def hira_to_kata(s: str) -> str:
    return "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in s)


def split_morae(kana: str) -> list[str]:
    kana = hira_to_kata(kana)
    morae = _MORA_RE.findall(kana)
    if "".join(morae) != kana:
        fail("bad_reading", f"cannot split into morae: {kana}")
    return morae


def accent_type(accent: int, n_morae: int) -> str:
    if accent == 0:
        return "平板"
    if accent == 1:
        return "頭高"
    if accent == n_morae:
        return "尾高"
    return "中高"


TYPE_IDS = {"平板": "heiban", "頭高": "atamadaka", "中高": "nakadaka", "尾高": "odaka"}

# ---- Kanjium ----
ACCENTS_TXT = DATA_DIR / "accents.txt"
_NUM_RE = re.compile(r"(?:\((.*?)\))?(\d+)")


def _parse_accents(field: str) -> tuple[list[int], bool]:
    """Return (accents, has_pos_tag)."""
    nums, tagged = [], False
    for part in field.split(","):
        m = _NUM_RE.fullmatch(part.strip())
        if not m:
            continue
        if m.group(1):
            tagged = True
        nums.append(int(m.group(2)))
    return nums, tagged


@lru_cache(maxsize=1)
def kanjium() -> list[dict]:
    if not ACCENTS_TXT.exists():
        fail("data_missing", f"{ACCENTS_TXT.relative_to(REPO_ROOT)} not found (Kanjium accents.txt)")
    rows = []
    with ACCENTS_TXT.open(encoding="utf-8") as f:
        for line in f:
            cols = line.rstrip("\n").split("\t")
            if len(cols) < 3 or not cols[1]:
                continue
            accents, tagged = _parse_accents(cols[2])
            if not accents:
                continue
            rows.append({"surface": cols[0], "reading": hira_to_kata(cols[1]),
                         "accent": accents, "pos_tagged": tagged})
    return rows


def entries(surface: str | None = None, reading: str | None = None) -> list[dict]:
    reading = hira_to_kata(reading) if reading else None
    out = []
    for r in kanjium():
        if surface is not None and r["surface"] != surface:
            continue
        if reading is not None and r["reading"] != reading:
            continue
        e = dict(r)
        try:
            e["moras"] = split_morae(r["reading"])
        except SkillError:
            continue
        if len(e["accent"]) == 1:
            e["type"] = accent_type(e["accent"][0], len(e["moras"]))
        out.append(e)
    return out


def load_json(name: str):
    with (DATA_DIR / name).open(encoding="utf-8") as f:
        return json.load(f)


ROMAJI = {"ア": "a", "イ": "i", "ウ": "u", "エ": "e", "オ": "o", "カ": "ka", "キ": "ki", "ク": "ku", "ケ": "ke",
          "コ": "ko", "サ": "sa", "シ": "shi", "ス": "su", "セ": "se", "ソ": "so", "タ": "ta", "チ": "chi",
          "ツ": "tsu", "テ": "te", "ト": "to", "ナ": "na", "ニ": "ni", "ヌ": "nu", "ネ": "ne", "ノ": "no",
          "ハ": "ha", "ヒ": "hi", "フ": "fu", "ヘ": "he", "ホ": "ho", "マ": "ma", "ミ": "mi", "ム": "mu",
          "メ": "me", "モ": "mo", "ヤ": "ya", "ユ": "yu", "ヨ": "yo", "ラ": "ra", "リ": "ri", "ル": "ru",
          "レ": "re", "ロ": "ro", "ワ": "wa", "ヲ": "o", "ン": "n", "ガ": "ga", "ギ": "gi", "グ": "gu",
          "ゲ": "ge", "ゴ": "go", "ザ": "za", "ジ": "ji", "ズ": "zu", "ゼ": "ze", "ゾ": "zo", "ダ": "da",
          "デ": "de", "ド": "do", "バ": "ba", "ビ": "bi", "ブ": "bu", "ベ": "be", "ボ": "bo", "パ": "pa",
          "ピ": "pi", "プ": "pu", "ペ": "pe", "ポ": "po"}


_SMALL = {"ャ": "a", "ュ": "u", "ョ": "o", "ァ": "a", "ィ": "i", "ゥ": "u", "ェ": "e", "ォ": "o"}


def item_id(reading: str, accent: int) -> str:
    """Stable id like 'hashi-2'. Falls back to unicode code points for unmapped kana."""
    parts = []
    for m in split_morae(reading):
        if m in ROMAJI:
            parts.append(ROMAJI[m])
        elif m == "ッ":
            parts.append("q")
        elif m == "ー":
            parts.append("-")
        elif len(m) == 2 and m[0] in ROMAJI and m[1] in _SMALL:
            base = ROMAJI[m[0]][:-1]
            glide = "" if base in ("sh", "ch", "j") else "y"
            parts.append(base + glide + _SMALL[m[1]])
        else:
            parts.append(f"u{ord(m[0]):x}")
    return f"{''.join(parts)}-{accent}"
