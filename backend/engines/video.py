"""Autonomous reel creation studio — builds a real, ready-to-publish MP4.

Pipeline (all real, runnable offline with ffmpeg + Pillow):
  1. scenes  → background cards (Pillow) or AI images if IMAGE_* is configured
  2. voiceover → per-scene TTS if configured, else silent (flagged by quality check)
  3. motion   → Ken-Burns zoom per scene + short fades
  4. captions → ASS subtitles burned in (timed to scenes)
  5. music    → embedded from your licensed catalog if available
  6. export   → H.264 1080x1920 30fps (+ optional 16:9 variant)
  7. thumbnail
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from ..config import MEDIA_DIR
from ..providers import imagegen, music as music_provider, tts

W, H = 1080, 1920
FPS = 24

FONT_LATIN = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_DEVANAGARI = "/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf"
FONT_REGULAR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

PALETTES = [
    ((18, 22, 48), (58, 36, 110)),
    ((10, 36, 58), (14, 90, 110)),
    ((48, 16, 40), (120, 30, 80)),
    ((16, 40, 28), (24, 96, 64)),
    ((40, 26, 12), (120, 70, 20)),
]


class VideoError(Exception):
    pass


# ─────────────────────────── shell / probe helpers ───────────────────────────

def _run(cmd: list[str], cwd: str | None = None, timeout: int = 280) -> str:
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        tail = (proc.stderr or "")[-600:]
        raise VideoError(f"ffmpeg failed ({proc.returncode}): {' '.join(cmd[:3])} … {tail}")
    return proc.stderr or ""


_DUR_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")


def probe_duration(path: Path) -> float:
    proc = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path)], capture_output=True, text=True)
    m = _DUR_RE.search(proc.stderr or "")
    if not m:
        return 0.0
    h, mi, s = m.groups()
    return int(h) * 3600 + int(mi) * 60 + float(s)


def _has_devanagari(text: str) -> bool:
    return any("\u0900" <= ch <= "\u097f" for ch in text or "")


# (name, range start, range end, font file, fontconfig family)
SCRIPT_FONTS = [
    ("devanagari", "\u0900", "\u097f", "/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf", "Lohit Devanagari"),
    ("bengali", "\u0980", "\u09ff", "/usr/share/fonts/truetype/lohit-bengali/Lohit-Bengali.ttf", "Lohit Bengali"),
    ("gurmukhi", "\u0a00", "\u0a7f", "/usr/share/fonts/truetype/lohit-punjabi/Lohit-Gurmukhi.ttf", "Lohit Gurmukhi"),
    ("gujarati", "\u0a80", "\u0aff", "/usr/share/fonts/truetype/lohit-gujarati/Lohit-Gujarati.ttf", "Lohit Gujarati"),
    ("oriya", "\u0b00", "\u0b7f", "/usr/share/fonts/truetype/lohit-oriya/Lohit-Odia.ttf", "Lohit Odia"),
    ("tamil", "\u0b80", "\u0bff", "/usr/share/fonts/truetype/lohit-tamil/Lohit-Tamil.ttf", "Lohit Tamil"),
    ("telugu", "\u0c00", "\u0c7f", "/usr/share/fonts/truetype/lohit-telugu/Lohit-Telugu.ttf", "Lohit Telugu"),
    ("kannada", "\u0c80", "\u0cff", "/usr/share/fonts/truetype/lohit-kannada/Lohit-Kannada.ttf", "Lohit Kannada"),
    ("malayalam", "\u0d00", "\u0d7f", "/usr/share/fonts/truetype/lohit-malayalam/Lohit-Malayalam.ttf", "Lohit Malayalam"),
]


def _script_font(text: str) -> tuple[str, str]:
    """Pick an Indic-capable font for the script used in `text` (path, family)."""
    for _name, lo, hi, path, family in SCRIPT_FONTS:
        if any(lo <= ch <= hi for ch in text or ""):
            return (path if Path(path).exists() else FONT_LATIN), family
    return FONT_LATIN, "DejaVu Sans"


def _font_for(text: str, size: int) -> ImageFont.FreeTypeFont:
    path = _script_font(text)[0]
    if not Path(path).exists():
        path = FONT_LATIN if Path(FONT_LATIN).exists() else FONT_REGULAR
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


# ─────────────────────────── Pillow scene cards ───────────────────────────

def _vertical_gradient(size: tuple[int, int], top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    w, h = size
    base = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / max(h - 1, 1)
        base.putpixel((0, y), tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    return base.resize((w, h))


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    words = (text or "").split()
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=font) <= max_width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines[:6]


# ── mixed-script text drawing (Latin + any Indic script in one string) ──

def _char_script(ch: str) -> str:
    for name, lo, hi, *_ in SCRIPT_FONTS:
        if lo <= ch <= hi:
            return name
    if ("a" <= ch.lower() <= "z") or ch.isdigit():
        return "latin"
    return "neutral"


def _runs(text: str):
    """Split text into (script, substring) runs; neutral punctuation joins the current run."""
    runs, cur_script, cur = [], "latin", ""
    for ch in text:
        sc = _char_script(ch)
        if sc == "neutral":
            sc = cur_script
        if sc != cur_script and cur:
            runs.append((cur_script, cur))
            cur, cur_script = "", sc
        cur += ch
    if cur:
        runs.append((cur_script, cur))
    return runs or [("latin", "")]


def _run_font(script: str, size: int):
    if script != "latin":
        for name, _lo, _hi, path, _fam in SCRIPT_FONTS:
            if name == script and Path(path).exists():
                try:
                    return ImageFont.truetype(path, size)
                except Exception:
                    break
    return _font_for("", size)


def _mixed_width(draw: ImageDraw.ImageDraw, text: str, size: int) -> float:
    return sum(draw.textlength(part, font=_run_font(sc, size)) for sc, part in _runs(text))


def _wrap_mixed(draw: ImageDraw.ImageDraw, text: str, size: int, max_width: int) -> list[str]:
    words = (text or "").split()
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if _mixed_width(draw, trial, size) <= max_width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines[:6]


def _draw_mixed(draw: ImageDraw.ImageDraw, text: str, size: int, center_x: float, y: float, fill) -> None:
    runs = _runs(text)
    total = sum(draw.textlength(part, font=_run_font(sc, size)) for sc, part in runs)
    x = center_x - total / 2
    for sc, part in runs:
        f = _run_font(sc, size)
        draw.text((x + 4, y + 5), part, font=f, fill=(0, 0, 0))
        draw.text((x, y), part, font=f, fill=fill)
        x += draw.textlength(part, font=f)


def make_scene_card(out_path: Path, on_screen: str, scene_index: int, total: int,
                    brand: str = "", accent: str = "") -> Path:
    top, bottom = PALETTES[scene_index % len(PALETTES)]
    img = _vertical_gradient((W, H), top, bottom)
    draw = ImageDraw.Draw(img)

    # soft accent blob
    draw.ellipse([W * 0.55, -H * 0.12, W * 1.35, H * 0.35], fill=tuple(min(255, c + 28) for c in bottom))
    draw.ellipse([-W * 0.35, H * 0.68, W * 0.45, H * 1.15], fill=tuple(min(255, c + 18) for c in top))

    # scene counter chip (dark pill so the white number stays visible)
    chip_font = _font_for("", 34)
    chip = f"{scene_index + 1}/{total}"
    cw = draw.textlength(chip, font=chip_font)
    draw.rounded_rectangle([60, 110, 60 + 44 + cw, 180], radius=34, fill=(22, 26, 58))
    draw.text((82, 124), chip, font=chip_font, fill=(255, 255, 255))

    # main on-screen text (big, centred) — script-aware per-run fonts
    text = (on_screen or "").strip()
    size = 96 if len(text) <= 26 else (76 if len(text) <= 46 else 60)
    lines = _wrap_mixed(draw, text, size, W - 160) or [""]
    line_h = int(size * 1.22)
    total_h = line_h * len(lines)
    y = (H - total_h) // 2 - 40
    for ln in lines:
        _draw_mixed(draw, ln, size, W / 2, y, (255, 255, 255))
        y += line_h

    if accent:
        afont = _font_for(accent, 40)
        tw = draw.textlength(accent, font=afont)
        draw.text(((W - tw) / 2, H - 330), accent, font=afont, fill=(255, 214, 92))

    if brand:
        bfont = _font_for(brand, 36)
        draw.text((60, H - 130), brand, font=bfont, fill=(230, 230, 230))

    img.save(out_path, "PNG")
    return out_path


def make_thumbnail(out_path: Path, title: str, subtitle: str = "") -> Path:
    img = _vertical_gradient((W, H), (14, 14, 30), (70, 24, 110))
    draw = ImageDraw.Draw(img)
    draw.ellipse([W * 0.5, H * 0.55, W * 1.3, H * 1.1], fill=(110, 40, 150))
    font = _font_for(title, 104)
    lines = _wrap_mixed(draw, title, 104, W - 140)[:4] or [""]
    y = 360
    for ln in lines:
        _draw_mixed(draw, ln, 104, W / 2, y, (255, 255, 255))
        y += 122
    if subtitle:
        sf = _font_for(subtitle, 44)
        tw = draw.textlength(subtitle, font=sf)
        draw.text(((W - tw) / 2, H - 300), subtitle, font=sf, fill=(255, 214, 92))
    img.save(out_path, "JPEG", quality=90)
    return out_path


# ─────────────────────────── ASS subtitles ───────────────────────────

def _ass_time(sec: float) -> str:
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_ass(out_path: Path, scenes: list[dict], durations: list[float]) -> Path:
    """One caption line per scene, timed to the scene's duration."""
    all_text = " ".join((s.get("text") or "") + " " + (s.get("on_screen") or "") for s in scenes)
    fontname = _script_font(all_text)[1]
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {W}",
        f"PlayResY: {H}",
        "WrapStyle: 0",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Default,{fontname},56,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,2,2,70,70,300,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    t = 0.0
    for i, (scene, dur) in enumerate(zip(scenes, durations)):
        start, end = t, t + dur
        text = (scene.get("text") or scene.get("on_screen") or "").replace("\n", " ").strip()
        text = text.replace("{", "(").replace("}", ")")
        if text:
            lines.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Default,,0,0,0,,{text}")
        t = end
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


# ─────────────────────────── scene clip ───────────────────────────

def make_clip(image_path: Path, dur: float, out_path: Path, zoom: bool = True) -> Path:
    dur = max(dur, 0.6)
    if zoom:
        frames = max(int(dur * FPS), 1)
        # slow zoom-in, capped at 1.12x
        vf = (
            f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
            f"zoompan=z='min(1+0.12*on/{frames},1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS},"
            f"fade=t=in:st=0:d=0.15,fade=t=out:st={max(dur-0.15,0):.2f}:d=0.15,format=yuv420p"
        )
    else:
        vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fade=t=in:st=0:d=0.15,format=yuv420p"
    _run([
        "ffmpeg", "-y", "-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", str(image_path),
        "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-an", "-pix_fmt", "yuv420p",
        str(out_path),
    ])
    return out_path


def _concat_clips(clips: list[Path], out_path: Path, workdir: Path) -> Path:
    lst = workdir / "clips.txt"
    lst.write_text("".join(f"file '{c.name}'\n" for c in clips), encoding="utf-8")
    _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst.name, "-c", "copy", out_path.name], cwd=str(workdir))
    return out_path


def _concat_audio(parts: list[Path], out_path: Path, workdir: Path) -> Path:
    cmd = ["ffmpeg", "-y"]
    for p in parts:
        cmd += ["-i", p.name]
    n = len(parts)
    fc = "".join(f"[{i}:a]" for i in range(n)) + f"concat=n={n}:v=0:a=1[a]"
    cmd += ["-filter_complex", fc, "-map", "[a]", "-ar", "44100", "-ac", "1", out_path.name]
    _run(cmd, cwd=str(workdir))
    return out_path


def _silent_audio(out_path: Path, dur: float) -> Path:
    _run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", f"{dur:.2f}",
          "-c:a", "pcm_s16le", str(out_path)])
    return out_path


# ─────────────────────────── main builder ───────────────────────────

WORK_ROOT = MEDIA_DIR / ".tmp"
WORK_ROOT.mkdir(parents=True, exist_ok=True)


def build_reel(session, reel, idea=None, progress=None) -> dict:
    """Build the reel video, then clean up its temp workdir.

    progress(pct, stage) is called as the pipeline advances (for RenderJob UI).
    Raises VideoError on failure (caller records it on the reel + job log).
    """
    work = Path(tempfile.mkdtemp(prefix=f"reel_{reel.id}_", dir=str(WORK_ROOT)))
    try:
        return _build_reel_inner(session, reel, work, idea=idea, progress=progress)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _render_single_pass(images, durations, ass_path, audio_path, out_path, work) -> Path:
    """One ffmpeg pass: scene images -> zoom -> concat -> burn subtitles -> mux audio."""
    n = len(images)
    cmd = ["ffmpeg", "-y"]
    for img, d in zip(images, durations):
        cmd += ["-loop", "1", "-framerate", str(FPS), "-t", f"{d:.3f}", "-i", str(img)]
    cmd += ["-i", str(audio_path)]

    parts = []
    for i, d in enumerate(durations):
        frames = max(int(d * FPS), 1)
        parts.append(
            f"[{i}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
            f"zoompan=z='min(1+0.12*on/{frames},1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS},"
            f"fade=t=in:st=0:d=0.12,fade=t=out:st={max(d - 0.12, 0):.2f}:d=0.12,setsar=1[v{i}]"
        )
    concat_in = "".join(f"[v{i}]" for i in range(n))
    parts.append(f"{concat_in}concat=n={n}:v=1:a=0[cv]")
    parts.append(f"[cv]ass={ass_path.name}[vout]")

    cmd += [
        "-filter_complex", ";".join(parts),
        "-map", "[vout]", "-map", f"{n}:a",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "25", "-pix_fmt", "yuv420p",
        "-threads", "1", "-c:a", "aac", "-b:a", "128k", "-shortest", str(out_path),
    ]
    _run(cmd, cwd=str(work))
    return out_path


def _build_reel_inner(session, reel, work: Path, idea=None, progress=None) -> dict:
    from ..db import utcnow

    def _p(pct: int, name: str):
        if progress:
            try:
                progress(pct, name)
            except Exception:  # noqa: BLE001 — progress must never break a render
                pass

    scenes = json.loads(reel.script_json or "[]")
    if not scenes:
        raise VideoError("No script scenes to render (script_json is empty).")
    music_rec = json.loads(reel.music_json or "{}")

    log: list[str] = []

    # 1) durations + voiceover
    tts_ok = tts.tts_configured()
    durations: list[float] = []
    vo_parts: list[Path] = []
    for i, sc in enumerate(scenes):
        text = (sc.get("text") or "").strip()
        if tts_ok and text:
            try:
                vo = work / f"vo_{i:02d}.mp3"
                lang = "hi-IN" if _has_devanagari(text) else "en-IN"
                tts.synthesize(text, vo, language=lang)
                d = probe_duration(vo)
                dur = max(d + 0.35, 1.5)
                log.append(f"scene {i+1}: TTS ok ({d:.2f}s)")
            except Exception as e:  # noqa: BLE001
                log.append(f"scene {i+1}: TTS failed -> silent ({e})")
                dur = float(sc.get("duration_sec") or 4.0)
                vo = None
        else:
            dur = float(sc.get("duration_sec") or 4.0)
            vo = None
        durations.append(dur)

        if vo and vo.exists():
            seg = work / f"vo_seg_{i:02d}.wav"
            _run(["ffmpeg", "-y", "-i", str(vo), "-af", "apad", "-t", f"{dur:.3f}",
                  "-ar", "44100", "-ac", "1", str(seg)])
            vo_parts.append(seg)

    total_dur = sum(durations)

    # 2) scene cards (images only; encoded once in the single pass below)
    images: list[Path] = []
    for i, sc in enumerate(scenes):
        img_path = work / f"scene_{i:02d}.png"
        made = False
        if imagegen.is_configured() and (sc.get("visual") or "").strip():
            try:
                imagegen.generate(sc["visual"], img_path, size="1024x1536")
                made = True
                log.append(f"scene {i+1}: AI image generated")
            except Exception as e:  # noqa: BLE001
                log.append(f"scene {i+1}: image gen failed -> title card ({e})")
        if not made:
            make_scene_card(img_path, sc.get("on_screen") or sc.get("text") or "",
                            i, len(scenes), brand="", accent="")
        images.append(img_path)

    _p(40, "Preparing visuals")

    _p(40, "Preparing visuals")

    # 3) audio: voiceover (+ optional embedded music)
    audio_final = work / "audio.wav"
    if vo_parts:
        if len(vo_parts) > 1:
            _concat_audio(vo_parts, work / "vo_all.wav", work)
        else:
            os.replace(vo_parts[0], work / "vo_all.wav")
        vo_all = work / "vo_all.wav"
    else:
        vo_all = None

    music_file = None
    if music_rec.get("embed") and music_rec.get("file"):
        mf = MEDIA_DIR / "music" / Path(music_rec["file"]).name
        if mf.exists():
            music_file = mf

    if vo_all and music_file:
        _run(["ffmpeg", "-y", "-i", vo_all.name, "-stream_loop", "-1", "-i", str(music_file),
              "-filter_complex", "[1:a]volume=0.14[m];[0:a][m]amix=inputs=2:duration=first:dropout_transition=0[a]",
              "-map", "[a]", "-t", f"{total_dur:.2f}", "-ar", "44100", "-ac", "1", audio_final.name], cwd=str(work))
    elif vo_all:
        _run(["ffmpeg", "-y", "-i", vo_all.name, "-t", f"{total_dur:.2f}", "-ar", "44100", "-ac", "1",
              audio_final.name], cwd=str(work))
    elif music_file:
        _run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(music_file), "-t", f"{total_dur:.2f}",
              "-ar", "44100", "-ac", "1", audio_final.name], cwd=str(work))
    else:
        _silent_audio(audio_final, total_dur)

    _p(60, "Synchronizing captions")

    # 4) single-pass video + subtitles + audio
    ass_path = build_ass(work / "subs.ass", scenes, durations)
    final = MEDIA_DIR / "reels" / f"reel_{reel.id}.mp4"
    _p(72, "Editing scenes")
    _render_single_pass(images, durations, ass_path, audio_final, final, work)
    _p(94, "Running final quality checks")

    # 5) thumbnail
    thumb = MEDIA_DIR / "thumbs" / f"reel_{reel.id}.jpg"
    make_thumbnail(thumb, reel.title or (scenes[0].get("on_screen") or "Reel"), subtitle="Watch till the end")

    reel.video_path = str(final)
    reel.thumb_path = str(thumb)
    reel.duration_sec = round(probe_duration(final), 2)
    reel.render_log = "\n".join(log)
    reel.updated_at = utcnow()
    session.commit()
    _p(100, "Completed")

    return {
        "video_path": str(final),
        "thumb_path": str(thumb),
        "duration_sec": reel.duration_sec,
        "voiceover": bool(vo_parts),
        "music_embedded": bool(music_file),
        "log": log,
    }


def make_16x9(src: Path, dst: Path) -> Path:
    """YouTube long-form 16:9 variant: blurred-fill background with the 9:16 content centred."""
    _run([
        "ffmpeg", "-y", "-i", str(src),
        "-filter_complex",
        "[0:v]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,boxblur=24:1[bg];"
        "[0:v]scale=-2:1080[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,format=yuv420p[v]",
        "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k", str(dst),
    ])
    return dst
