"""
edit/editor.py — turn a horizontal/any clip into a vertical 9:16 Short.

Pipeline per clip:
  1. reframe to 1080x1920 (blurred-fill background + centered video)
  2. mix background music under the original audio
  3. burn a hook-text overlay for the first few seconds
  4. (optional) auto-transcribe with whisper and burn captions
  5. trim to <= max_seconds

Everything is ffmpeg under the hood, so it's fast and dependency-light.
You feed it clips you are ALLOWED to use (see docs/RIGHTS.md).
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError(
            "ffmpeg not found on PATH. Install it: winget install Gyan.FFmpeg"
        )
    return exe


def _run(args: list[str]) -> None:
    proc = subprocess.run(args, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed:\n{proc.stderr[-2000:]}")


def _has_audio(path: Path) -> bool:
    exe = shutil.which("ffprobe")
    if not exe:
        return True  # assume yes; amix will still work if present
    proc = subprocess.run(
        [exe, "-i", str(path), "-show_streams", "-select_streams", "a",
         "-loglevel", "error", "-of", "csv=p=0"],
        capture_output=True, text=True,
    )
    return bool(proc.stdout.strip())


def _escape_drawtext(text: str) -> str:
    # ffmpeg drawtext needs these escaped
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "’")  # smart quote dodges quoting hell
        .replace("%", "\\%")
    )


def _font_arg(font_path: Optional[str]) -> str:
    """Return a drawtext fontfile= fragment with a Windows-safe escaped path."""
    candidates = [font_path] if font_path else []
    candidates += [
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for c in candidates:
        if c and Path(c).exists():
            esc = c.replace("\\", "/").replace(":", "\\:")
            return f"fontfile='{esc}':"
    return ""  # fall back to ffmpeg's built-in default font


def reframe(src: Path, dst: Path, w: int, h: int, background: str = "blur") -> None:
    if background == "blur":
        vf = (
            f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,"
            f"crop={w}:{h},boxblur=22:4[bg];"
            f"[0:v]scale={w}:{h}:force_original_aspect_ratio=decrease[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1"
        )
    else:  # solid black bars
        vf = (
            f"[0:v]scale={w}:{h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1"
        )
    _run([_ffmpeg(), "-y", "-i", str(src),
          "-filter_complex", vf, "-c:a", "copy", str(dst)])


def add_music(src: Path, dst: Path, music: Path, volume: float) -> None:
    if _has_audio(src):
        fc = (
            f"[1:a]volume={volume},aloop=loop=-1:size=2e9[m];"
            f"[0:a][m]amix=inputs=2:duration=first:dropout_transition=0[a]"
        )
        _run([_ffmpeg(), "-y", "-i", str(src), "-i", str(music),
              "-filter_complex", fc, "-map", "0:v", "-map", "[a]",
              "-c:v", "copy", "-shortest", str(dst)])
    else:
        _run([_ffmpeg(), "-y", "-i", str(src), "-i", str(music),
              "-filter:a", f"volume={volume}", "-map", "0:v", "-map", "1:a",
              "-c:v", "copy", "-shortest", str(dst)])


def add_hook(src: Path, dst: Path, text: str, seconds: float,
             fontsize: int, font_path: Optional[str], h: int) -> None:
    drawtext = (
        f"drawtext={_font_arg(font_path)}"
        f"text='{_escape_drawtext(text)}':"
        f"fontsize={fontsize}:fontcolor=white:borderw=6:bordercolor=black:"
        f"box=1:boxcolor=black@0.35:boxborderw=18:"
        f"x=(w-text_w)/2:y=h*0.14:"
        f"enable='lte(t,{seconds})'"
    )
    _run([_ffmpeg(), "-y", "-i", str(src), "-vf", drawtext,
          "-c:a", "copy", str(dst)])


def burn_captions(src: Path, dst: Path) -> bool:
    """Transcribe with whisper and burn subtitles. Returns False if unavailable."""
    try:
        import whisper  # type: ignore
    except ImportError:
        print("    captions skipped (pip install openai-whisper)")
        return False
    model = whisper.load_model("base")
    result = model.transcribe(str(src))
    srt = src.with_suffix(".srt")
    _write_srt(result["segments"], srt)
    srt_path = str(srt).replace("\\", "/").replace(":", "\\:")
    style = "FontName=Arial,Fontsize=14,Bold=1,Outline=2,Alignment=2,MarginV=80"
    _run([_ffmpeg(), "-y", "-i", str(src),
          "-vf", f"subtitles='{srt_path}':force_style='{style}'",
          "-c:a", "copy", str(dst)])
    return True


def _write_srt(segments, path: Path) -> None:
    def ts(t: float) -> str:
        h = int(t // 3600); m = int((t % 3600) // 60)
        s = int(t % 60); ms = int((t - int(t)) * 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    lines = []
    for i, seg in enumerate(segments, 1):
        lines += [str(i), f"{ts(seg['start'])} --> {ts(seg['end'])}",
                  seg["text"].strip(), ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def make_short(src: Path, out_dir: Path, cfg: dict,
               hook: str = "", music: Optional[Path] = None,
               font_path: Optional[str] = None) -> Path:
    e = cfg.get("edit", {})
    w, h = e.get("resolution", [1080, 1920])
    background = e.get("background", "blur")
    music_volume = float(e.get("music_volume", 0.18))
    hook_seconds = float(e.get("hook_seconds", 3.0))
    fontsize = int(e.get("hook_fontsize", 64))
    captions = bool(e.get("captions", False))
    max_seconds = int(e.get("max_seconds", 60))

    out_dir.mkdir(parents=True, exist_ok=True)
    final = out_dir / f"{src.stem}_short.mp4"

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        cur = tmp / "trim.mp4"
        # trim to max length up front (Shorts <= 60s) + normalize encoding
        _run([_ffmpeg(), "-y", "-i", str(src), "-t", str(max_seconds),
              "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
              "-c:a", "aac", str(cur)])

        step = tmp / "reframe.mp4"; reframe(cur, step, w, h, background); cur = step

        if hook:
            step = tmp / "hook.mp4"
            add_hook(cur, step, hook, hook_seconds, fontsize, font_path, h)
            cur = step

        if captions:
            step = tmp / "cap.mp4"
            if burn_captions(cur, step):
                cur = step

        if music and music.exists():
            step = tmp / "music.mp4"
            add_music(cur, step, music, music_volume); cur = step
        elif music:
            print(f"    music file not found: {music}")

        # final re-encode to clean, upload-friendly mp4
        _run([_ffmpeg(), "-y", "-i", str(cur),
              "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
              "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart",
              str(final)])
    return final


def edit_folder(in_dir: Path, out_dir: Path, cfg: dict,
                hook: str = "", music: Optional[Path] = None) -> list[Path]:
    exts = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
    clips = [p for p in sorted(in_dir.iterdir()) if p.suffix.lower() in exts]
    if not clips:
        print(f"No clips in {in_dir}. Drop rights-cleared footage there first.")
        return []
    made = []
    for c in clips:
        print(f"Editing {c.name} …")
        try:
            out = make_short(c, out_dir, cfg, hook=hook, music=music)
            print(f"  -> {out}")
            made.append(out)
        except Exception as ex:
            print(f"  FAILED: {ex}")
    return made
