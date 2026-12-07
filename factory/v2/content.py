"""Pack tested v1 content (app/public/generated) into a module content folder of a v2 app."""
from __future__ import annotations

import shutil
from pathlib import Path

from ..common import GENERATED, read_json, write_json

PITCH = "ja-pitch-accent/pitch-minimal-pair"


def pack_pitch(app_dir: Path, src: Path = GENERATED) -> Path:
    """Write public/content/pitch-minimal-pair/{content.json,audio/} from the tested 03/04 output."""
    dst = Path(app_dir) / "public" / "content" / "pitch-minimal-pair"
    if dst.exists():
        shutil.rmtree(dst)
    (dst / "audio").mkdir(parents=True)
    items = read_json(src / "items.json")
    display = read_json(src / "display.json")
    settings = read_json(src / "settings.json")
    out_display = {}
    for it in items:
        d = display[it["id"]]
        wav = src / "audio" / Path(d["audio"]).name
        shutil.copy2(wav, dst / "audio" / wav.name)
        out_display[it["id"]] = {"bracket": d["bracket"], "hl": d["hl"], "audio": f"audio/{wav.name}"}
    content = {
        "module": PITCH,
        "items": items,
        "display": out_display,
        "groups": settings["groups"],
        "tips": settings.get("tips", {}),
        "carrier": settings.get("carrier", "ガ"),
        "credits": settings.get("credits", []),
    }
    if settings.get("target"):
        content["target"] = {"label": settings["target"]["label"], "score": settings["target"]["score"]}
    write_json(dst / "content.json", content)
    return dst / "content.json"
