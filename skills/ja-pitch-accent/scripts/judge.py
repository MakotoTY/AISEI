"""Judge where the pitch falls in a recording of 「〇〇が」.

in:  {"audio":"path.wav","reading":"ハシ","expected_accent":2,"carrier":"ガ","params":null}
out: {"ok":true,"pass":true,"expected_accent":2,"estimated_accent":2,"expected_hl":"LHL","estimated_hl":"LHL",
      "drops_st":[...],"moras":[...],"alignment":"uniform","message_ja":"..."}

Interim version: F0 from parselmouth (pure-Python fallback), morae split uniformly over the voiced span
(SPEC §4.5 step 8). The pydomino path from senseicore replaces the uniform split when it lands.
"""
from __future__ import annotations

import math
import statistics
import struct
import wave
from pathlib import Path

from _common import REPO_ROOT, fail, load_json, run, split_morae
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
    a, b = voiced[0], voiced[-1] + 1
    seg = (b - a) / N
    ref = statistics.median(f0[i] for i in voiced)
    core = p["core_window_ratio"]
    moras, sts = [], []
    for k, kana in enumerate(allm):
        s, e = a + k * seg, a + (k + 1) * seg
        cs, ce = int(s + seg * (1 - core) / 2), int(math.ceil(e - seg * (1 - core) / 2))
        vals = [f0[i] for i in range(cs, min(ce, len(f0))) if f0[i] > 0]
        hz = statistics.median(vals) if vals else None
        st = round(_st(hz, ref), 2) if hz else None
        sts.append(st)
        moras.append({"kana": kana, "start": round(s * FRAME, 3), "end": round(e * FRAME, 3),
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
            "alignment": "uniform", "message_ja": msg}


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
