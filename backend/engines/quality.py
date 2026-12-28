"""Quality Inspector — checks the final video before it is offered for approval."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from ..config import MEDIA_DIR

DUR_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
RES_RE = re.compile(r"Video:.*?(\d{2,5})x(\d{2,5})")
VOL_RE = re.compile(r"mean_volume:\s*(-?[\d.]+) dB")
MAXVOL_RE = re.compile(r"max_volume:\s*(-?[\d.]+) dB")


def _probe(path: Path) -> dict:
    proc = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path)], capture_output=True, text=True)
    err = proc.stderr or ""
    out = {"duration": 0.0, "width": 0, "height": 0, "has_video": "Video:" in err, "has_audio": "Audio:" in err}
    m = DUR_RE.search(err)
    if m:
        h, mi, s = m.groups()
        out["duration"] = int(h) * 3600 + int(mi) * 60 + float(s)
    r = RES_RE.search(err)
    if r:
        out["width"], out["height"] = int(r.group(1)), int(r.group(2))
    return out


def _volume(path: Path) -> tuple[float | None, float | None]:
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    err = proc.stderr or ""
    mv = VOL_RE.search(err)
    mx = MAXVOL_RE.search(err)
    return (float(mv.group(1)) if mv else None, float(mx.group(1)) if mx else None)


def _black_seconds(path: Path, duration: float) -> float:
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(path), "-vf", "blackdetect=d=0.4:pix_th=0.10", "-an", "-f", "null", "-"],
        capture_output=True, text=True, timeout=200,
    )
    total = 0.0
    for m in re.finditer(r"black_start:([\d.]+)\s+black_end:([\d.]+)", proc.stderr or ""):
        total += float(m.group(2)) - float(m.group(1))
    return total


def inspect(reel) -> dict:
    checks: list[dict] = []

    def add(name, status, detail):
        checks.append({"name": name, "status": status, "detail": detail})

    path = Path(reel.video_path or "")
    if not reel.video_path or not path.exists():
        add("File exists", "fail", "No rendered video file found.")
        return {"passed": False, "checks": checks, "score": 0}

    size_mb = path.stat().st_size / (1024 * 1024)
    add("File exists", "pass", f"{path.name} ({size_mb:.1f} MB)")

    p = _probe(path)
    dur = p["duration"]

    add("Duration", "pass" if 5 <= dur <= 90 else "warn",
        f"{dur:.1f} s" + ("" if 5 <= dur <= 90 else " — reels/shorts work best at 15–60 s"))

    if p["width"] == 1080 and p["height"] == 1920:
        add("Aspect 9:16", "pass", f"{p['width']}x{p['height']}")
    elif p["width"] == 1920 and p["height"] == 1080:
        add("Aspect 16:9", "pass", f"{p['width']}x{p['height']}")
    else:
        add("Aspect", "warn", f"{p['width']}x{p['height']} — expected 1080x1920")

    add("Video stream", "pass" if p["has_video"] else "fail", "present" if p["has_video"] else "missing")

    if p["has_audio"]:
        mean_v, max_v = _volume(path)
        if max_v is not None and max_v > -45:
            add("Audio", "pass", f"mean {mean_v} dB, peak {max_v} dB")
        else:
            add("Audio", "warn", "audio track is silent — voiceover may be missing")
    else:
        add("Audio", "warn", "no audio track")

    # black frames
    try:
        blk = _black_seconds(path, dur)
        add("Black frames", "pass" if blk < 1.0 else "warn", f"{blk:.1f} s of near-black frames")
    except Exception as e:  # noqa: BLE001
        add("Black frames", "warn", f"could not check: {e}")

    # captions were burned in by the builder (script present = captions present)
    has_script = bool(json.loads(reel.script_json or "[]"))
    add("Captions", "pass" if has_script else "warn", "burned-in subtitles from script" if has_script else "no script/captions")

    # copyright / music licence
    music = json.loads(reel.music_json or "{}")
    lic = (music.get("license") or "unknown").lower()
    if music.get("embed") and lic in ("copyrighted",):
        add("Music licence", "fail", "embedded track is marked copyrighted — remove it before publishing")
    elif music.get("embed") and lic in ("royalty_free", "cc0", "owned", "platform_licensed"):
        add("Music licence", "pass", f"{music.get('track','track')} ({lic})")
    else:
        add("Music licence", "pass", "no embedded copyrighted music; add platform-licensed audio at upload")

    fails = [c for c in checks if c["status"] == "fail"]
    warns = [c for c in checks if c["status"] == "warn"]
    score = max(0, 100 - len(fails) * 40 - len(warns) * 8)
    return {"passed": len(fails) == 0, "score": score, "checks": checks}
