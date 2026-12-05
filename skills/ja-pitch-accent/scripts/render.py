"""Model audio for (reading, accent) via VOICEVOX ENGINE.

in:  {"reading":"ハシ","accent":2,"carrier":"ガ","speaker":30,
      "out":"app/public/generated/audio/hashi-2.wav","engine":"http://127.0.0.1:50021"}
out: {"ok":true,"path":"...","aquestalk":"ハシ'ガ","phonemes":[...],"sample_rate":24000,"engine":"voicevox"}

engine "synth" writes a pitch-tone stand-in (one tone per mora, H/L from display) for offline tests.
pitch "template" (default) sets each mora's VOICEVOX pitch from the dictionary H/L pattern (a teacher's
clear contour, ~3.5 semitones); "natural" keeps VOICEVOX's own prosody.
"""
from __future__ import annotations

import json
import math
import struct
import urllib.error
import urllib.parse
import urllib.request
import wave
from pathlib import Path

from _common import REPO_ROOT, fail, run
from display import render_display

PITCH_STEP = 0.1  # ln(Hz) above/below the phrase mean for H/L (~3.5 st apart)
SYNTH_RATE = 16000
SYNTH_HZ = {True: 220.0, False: 165.0}  # H / L, ~5 semitones apart
MORA_SEC = 0.16


def _post(url: str, body: bytes | None = None, ctype: str = "application/json") -> bytes:
    req = urllib.request.Request(url, data=body or b"", method="POST", headers={"Content-Type": ctype})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def apply_template(phrases: list[dict], hl: list[bool]) -> None:
    moras = [m for ph in phrases for m in ph["moras"]]
    voiced = [m["pitch"] for m in moras if m["pitch"] > 0]
    if len(moras) != len(hl) or not voiced:
        return
    mean = sum(voiced) / len(voiced)
    for m, h in zip(moras, hl):
        if m["pitch"] > 0:
            m["pitch"] = mean + (PITCH_STEP if h else -PITCH_STEP)


def voicevox(engine: str, aquestalk: str, kana: str, speaker: int, out: Path, hl: list[bool] | None) -> dict:
    q = lambda **kw: urllib.parse.urlencode(kw)  # noqa: E731
    try:
        query = json.loads(_post(f"{engine}/audio_query?{q(text=kana, speaker=speaker)}"))
        phrases = json.loads(_post(f"{engine}/accent_phrases?{q(text=aquestalk, speaker=speaker, is_kana='true')}"))
        if hl:
            apply_template(phrases, hl)
        query["accent_phrases"] = phrases
        wav = _post(f"{engine}/synthesis?{q(speaker=speaker)}", json.dumps(query).encode("utf-8"))
    except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
        fail("engine_unreachable", f"{engine}: {e}")
    out.write_bytes(wav)
    phonemes = ["pau"]
    for ph in phrases:
        for m in ph["moras"]:
            if m.get("consonant"):
                phonemes.append(m["consonant"])
            phonemes.append(m["vowel"])
    phonemes.append("pau")
    return {"phonemes": phonemes, "sample_rate": int(query.get("outputSamplingRate", 24000))}


def synth(hl: list[bool], out: Path) -> dict:
    frames = bytearray()
    pad = int(0.1 * SYNTH_RATE)
    frames += b"\x00\x00" * pad
    n = int(MORA_SEC * SYNTH_RATE)
    for h in hl:
        f = SYNTH_HZ[h]
        for i in range(n):
            env = min(1.0, i / 160, (n - i) / 160)
            frames += struct.pack("<h", int(12000 * env * math.sin(2 * math.pi * f * i / SYNTH_RATE)))
    frames += b"\x00\x00" * pad
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SYNTH_RATE)
        w.writeframes(bytes(frames))
    return {"phonemes": [], "sample_rate": SYNTH_RATE}


def main(inp: dict) -> dict:
    if "reading" not in inp or "accent" not in inp or "out" not in inp:
        fail("bad_input", "reading, accent and out are required")
    carrier = inp.get("carrier", "ガ")
    d = render_display(inp["reading"], int(inp["accent"]), carrier)
    out = Path(inp["out"])
    if not out.is_absolute():
        out = REPO_ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    engine = inp.get("engine", "http://127.0.0.1:50021")
    if engine == "synth":
        meta, kind = synth([m["h"] for m in d["hl_by_mora"]], out), "synth"
    else:
        kana = "".join(m["kana"] for m in d["hl_by_mora"])
        hl = [m["h"] for m in d["hl_by_mora"]] if inp.get("pitch", "template") == "template" else None
        meta, kind = voicevox(engine.rstrip("/"), d["aquestalk"], kana, int(inp.get("speaker", 30)), out, hl), "voicevox"
        meta["pitch"] = "template" if hl else "natural"
    return {"ok": True, "path": inp["out"], "aquestalk": d["aquestalk"], "engine": kind, **meta}


if __name__ == "__main__":
    run(main)
