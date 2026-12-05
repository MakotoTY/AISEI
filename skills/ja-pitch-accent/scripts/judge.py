"""Judge where the pitch falls in a recording of 「〇〇が」.

in:  {"audio":"path.wav","reading":"ハシ","expected_accent":2,"carrier":"ガ","params":null}
out: {"ok":true,"pass":true,"expected_accent":2,"estimated_accent":2,"expected_hl":"LHL","estimated_hl":"LHL",
      "drops_st":[...],"moras":[...],"alignment":"uniform","message_ja":"..."}

F0 from parselmouth (pure-Python fallback). Mora intervals from pydomino phoneme alignment; if pydomino is
missing or fails, morae are split uniformly over the voiced span (SPEC §4.5 step 8, alignment "uniform").
"""
from __future__ import annotations

import contextlib
import math
import os
import statistics
import sys
import struct
import wave
from pathlib import Path

from _common import _SMALL, REPO_ROOT, ROMAJI, fail, load_json, run, split_morae
from display import render_display

FRAME = 0.01


def _f0_track(path: Path, floor: float, ceil: float) -> list[float]:
    try:
        import parselmouth  # type: ignore

        snd = parselmouth.Sound(str(path)).convert_to_mono().resample(16000)
        pitch = snd.to_pitch(time_step=FRAME, pitch_floor=floor, pitch_ceiling=ceil)
        t0 = pitch.xs()[0] if pitch.n_frames else 0.0
        lead = [0.0] * int(round(t0 / FRAME))
        return lead + [float(f) for f in pitch.selected_array["frequency"]]
    except ImportError:
        return _f0_zero_cross(path, floor, ceil)


def _f0_zero_cross(path: Path, floor: float, ceil: float) -> list[float]:
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2:
            fail("bad_audio", "16-bit PCM wav required without parselmouth")
        rate, ch = w.getframerate(), w.getnchannels()
        raw = w.readframes(w.getnframes())
    x = struct.unpack(f"<{len(raw) // 2}h", raw)[::ch]
    hop = int(rate * FRAME)
    win = hop * 4
    out = []
    for s in range(0, max(0, len(x) - win), hop):
        seg = x[s:s + win]
        if max(abs(v) for v in seg) < 800:
            out.append(0.0)
            continue
        zc = sum(1 for a, b in zip(seg, seg[1:]) if a < 0 <= b)
        f = zc * rate / win
        out.append(f if floor <= f <= ceil else 0.0)
    return out


def mora_phonemes(morae: list[str]) -> list[list[str]]:
    """Kana morae -> pydomino phonemes per mora, e.g. ハ -> [h, a], ン -> [N], ッ -> [cl]."""
    out: list[list[str]] = []
    for m in morae:
        if m == "ン":
            out.append(["N"])
        elif m == "ッ":
            out.append(["cl"])
        elif m == "ー":
            out.append([out[-1][-1] if out else "a"])
        else:
            base = ROMAJI.get(m[0])
            if base is None:
                fail("bad_reading", f"no phonemes for {m}")
            if len(m) == 2 and m[1] in _SMALL:
                cons = base[:-1]
                cons += "" if cons in ("sh", "ch", "j") else "y"
                rom = cons + _SMALL[m[1]]
            else:
                rom = base
            cons, vowel = rom[:-1], rom[-1]
            out.append([cons, vowel] if cons else [vowel])
    return out


@contextlib.contextmanager
def _quiet_stdout():
    """pydomino prints to stdout (C level); keep stdout clean for the JSON contract."""
    sys.stdout.flush()
    saved = os.dup(1)
    os.dup2(2, 1)
    try:
        yield
    finally:
        sys.stdout.flush()
        os.dup2(saved, 1)
        os.close(saved)


_ALIGNER = None


def _aligner():
    global _ALIGNER
    if _ALIGNER is None:
        import pydomino  # type: ignore

        with _quiet_stdout():
            _ALIGNER = pydomino.Aligner()
    return _ALIGNER


def _pydomino_windows(path: Path, morae: list[str]) -> list[tuple[float, float, float, float]] | None:
    """Per mora: (mora_start, mora_end, vowel_start, vowel_end) in seconds, or None if unavailable."""
    try:
        import numpy as np  # type: ignore
        import parselmouth  # type: ignore
        import pydomino  # type: ignore
    except ImportError:
        return None
    phs = mora_phonemes(morae)
    flat = [p for m in phs for p in m]
    try:
        y = parselmouth.Sound(str(path)).convert_to_mono().resample(16000).values[0].astype(np.float32)
        with _quiet_stdout():
            seg = _aligner().align(y, " ".join(["pau", *flat, "pau"]), 3)
    except Exception:  # noqa: BLE001
        return None
    seg = [s for s in seg if s[2] != "pau"]
    if [s[2] for s in seg] != flat:
        return None
    out, i = [], 0
    for m in phs:
        part = seg[i:i + len(m)]
        i += len(m)
        out.append((part[0][0], part[-1][1], part[-1][0], part[-1][1]))
    return out


def _st(f: float, ref: float) -> float:
    return 12 * math.log2(f / ref)


def judge(audio: Path, reading: str, expected: int, carrier: str = "ガ", params: dict | None = None) -> dict:
    p = {**load_json("judge_params.json"), **(params or {})}
    word = split_morae(reading)
    allm = word + (split_morae(carrier) if carrier else [])
    n, N = len(word), len(allm)
    exp_d = render_display(reading, expected, carrier)

    f0 = _f0_track(audio, p["pitch_floor_hz"], p["pitch_ceiling_hz"])
    voiced = [i for i, f in enumerate(f0) if f > 0]
    unvoiced = {"ok": True, "pass": False, "expected_accent": expected, "estimated_accent": None,
                "expected_hl": exp_d["hl"], "reason": "unvoiced",
                "message_ja": "声の高さが取れませんでした。もう少し大きな声で、静かな場所で言ってみてください。"}
    if len(voiced) < N * 3:
        return unvoiced
    ref = statistics.median(f0[i] for i in voiced)
    core = p["core_window_ratio"]
    wins = None if p.get("no_align") else _pydomino_windows(audio, allm)
    alignment = "pydomino" if wins else "uniform"
    if not wins:
        a, b = voiced[0] * FRAME, (voiced[-1] + 1) * FRAME
        seg = (b - a) / N
        wins = [(a + k * seg, a + (k + 1) * seg) * 2 for k in range(N)]
    moras, sts = [], []
    for kana, (s, e, vs, ve) in zip(allm, wins):
        mid = vs + (ve - vs) * p.get("core_window_center", 0.5)
        half = (ve - vs) * core / 2
        lo, hi = max(vs, mid - half), min(ve, mid + half)
        cs, ce = int(lo / FRAME), int(math.ceil(hi / FRAME))
        vals = [f0[i] for i in range(cs, min(max(ce, cs + 1), len(f0))) if f0[i] > 0]
        hz = statistics.median(vals) if vals else None
        st = round(_st(hz, ref), 2) if hz else None
        sts.append(st)
        moras.append({"kana": kana, "start": round(s, 3), "end": round(e, 3),
                      "f0_hz": round(hz, 1) if hz else None, "st": st})
    if sum(1 for v in sts if v is not None) / N < p["min_voiced_moras_ratio"]:
        return unvoiced
    filled = list(sts)
    for i in range(N):  # fill gaps from neighbours
        if filled[i] is None:
            filled[i] = next((filled[j] for j in [*range(i - 1, -1, -1), *range(i + 1, N)] if sts[j] is not None))
    drops = [round(filled[k] - filled[k + 1], 2) for k in range(min(n, N - 1))]
    best = max(range(len(drops)), key=lambda k: drops[k]) if drops else 0
    est = best + 1 if drops and drops[best] >= p["drop_threshold_st"] else 0
    est_d = render_display(reading, est, carrier)
    ok = est == expected
    where = lambda x: "下がり目なし（平板）" if x == 0 else f"下がり目は {x} 拍目の後ろ"  # noqa: E731
    msg = f"{where(est)}（お手本どおり）" if ok else f"{where(est)}。お手本は{where(expected)}です"
    return {"ok": True, "pass": ok, "expected_accent": expected, "estimated_accent": est,
            "expected_hl": exp_d["hl"], "estimated_hl": est_d["hl"], "drops_st": drops, "moras": moras,
            "alignment": alignment, "message_ja": msg}


def main(inp: dict) -> dict:
    for k in ("audio", "reading", "expected_accent"):
        if k not in inp:
            fail("bad_input", f"{k} is required")
    audio = Path(inp["audio"])
    if not audio.is_absolute():
        audio = REPO_ROOT / audio
    if not audio.exists():
        fail("not_found", str(inp["audio"]))
    return judge(audio, inp["reading"], int(inp["expected_accent"]), inp.get("carrier", "ガ"), inp.get("params"))


if __name__ == "__main__":
    run(main)
