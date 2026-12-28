"""Clip encoding helpers: frame sequences -> H.264 MP4 via ffmpeg/ffprobe.

Pure Python (no bpy) so the command construction, duration/fps math and
ffprobe validation are unit-testable. Blender is only required by the caller
that renders the frames (``render_clip.py`` / ``render_360.py``).
"""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

DEFAULT_FPS = 24
DEFAULT_CODEC = "libx264"
DEFAULT_CRF = 18
DEFAULT_PRESET = "medium"
DEFAULT_PIX_FMT = "yuv420p"


class ClipError(RuntimeError):
    """Raised when ffmpeg/ffprobe are unavailable or encoding/validation fails."""

    def __init__(self, message: str, returncode: int | None = None, stderr: str | None = None) -> None:
        super().__init__(message)
        self.returncode = returncode
        self.stderr = stderr


@dataclass
class ClipSpec:
    name: str = "clip"
    frames: int = 48
    fps: float = DEFAULT_FPS
    motion: str = "turntable"
    angle: str = "three_quarter"
    resolution: tuple[int, int] = (1280, 720)
    samples: int | None = None
    codec: str = DEFAULT_CODEC
    crf: int = DEFAULT_CRF
    preset: str = DEFAULT_PRESET
    seed: int = 0
    extra: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.frames = int(self.frames)
        self.fps = float(self.fps)
        if self.frames < 1:
            raise ClipError(f"frames must be >= 1, got {self.frames}")
        if not 1 <= self.fps <= 120:
            raise ClipError(f"fps must be 1..120, got {self.fps}")
        if self.motion not in ("turntable", "orbit", "push_in", "static"):
            raise ClipError(f"unknown motion {self.motion!r}; expected turntable|orbit|push_in|static")
        if self.codec not in ("libx264", "libx265"):
            raise ClipError(f"unsupported codec {self.codec!r}")

    @property
    def duration(self) -> float:
        return duration_seconds(self.frames, self.fps)

    @property
    def output_name(self) -> str:
        fps_text = f"{int(self.fps)}" if float(self.fps).is_integer() else f"{self.fps:g}"
        return f"{self.name}-{self.frames}f-{fps_text}fps.mp4"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "frames": self.frames,
            "fps": self.fps,
            "duration_seconds": round(self.duration, 4),
            "motion": self.motion,
            "angle": self.angle,
            "resolution": list(self.resolution),
            "samples": self.samples,
            "codec": self.codec,
            "crf": self.crf,
            "preset": self.preset,
            "seed": self.seed,
            "extra": dict(self.extra),
        }


def duration_seconds(frames: int, fps: float) -> float:
    """Exact duration of ``frames`` frames at ``fps`` (frames / fps)."""
    frames = int(frames)
    fps = float(fps)
    if frames < 0:
        raise ValueError(f"frames must be >= 0, got {frames}")
    if fps <= 0:
        raise ValueError(f"fps must be > 0, got {fps}")
    return frames / fps


def frame_count_for_duration(duration: float, fps: float) -> int:
    """Number of frames needed to cover ``duration`` seconds at ``fps``."""
    if duration < 0:
        raise ValueError(f"duration must be >= 0, got {duration}")
    if fps <= 0:
        raise ValueError(f"fps must be > 0, got {fps}")
    return max(1, int(round(float(duration) * float(fps))))


def frame_range(frames: int, start: int = 1) -> list[int]:
    """1-based frame index list used for the rendered PNG sequence."""
    frames = int(frames)
    if frames < 1:
        raise ValueError(f"frames must be >= 1, got {frames}")
    return list(range(int(start), int(start) + frames))


def frame_filename(index: int, start_number: int = 1) -> str:
    return f"frame_{int(index):04d}.png"


def frame_pattern_pattern(frames_dir: str | Path) -> str:
    """ffmpeg image-sequence input pattern (printf style)."""
    return str(Path(frames_dir) / "frame_%04d.png")


def parse_rate(value: str | None) -> float:
    """Parse an ffprobe rational frame rate like ``'24000/1001'`` to float."""
    if value is None:
        return 0.0
    text = str(value).strip()
    if not text or text in ("0/0", "N/A"):
        return 0.0
    if "/" in text:
        num_s, den_s = text.split("/", 1)
        try:
            num, den = float(num_s), float(den_s)
        except ValueError:
            return 0.0
        return num / den if den else 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def require_ffmpeg() -> str:
    path = shutil.which("ffmpeg")
    if not path:
        raise ClipError("ffmpeg not found on PATH; install ffmpeg (apt: ffmpeg, brew: ffmpeg) to encode clips")
    return path


def require_ffprobe() -> str:
    path = shutil.which("ffprobe")
    if not path:
        raise ClipError("ffprobe not found on PATH; install ffmpeg (it ships ffprobe) to validate clips")
    return path


def ffmpeg_command(
    frame_pattern: str | Path,
    fps: float,
    output: str | Path,
    *,
    codec: str = DEFAULT_CODEC,
    crf: int = DEFAULT_CRF,
    preset: str = DEFAULT_PRESET,
    pix_fmt: str = DEFAULT_PIX_FMT,
    start_number: int = 1,
    ffmpeg_bin: str = "ffmpeg",
    audio_input: str | Path | None = None,
    loop_still: bool = False,
    still_duration: float | None = None,
) -> list[str]:
    """Build the ffmpeg argv that encodes a numbered PNG sequence to MP4."""
    fps = float(fps)
    if fps <= 0:
        raise ValueError(f"fps must be > 0, got {fps}")
    cmd: list[str] = [ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error", "-nostdin"]
    if loop_still:
        # Single image treated as a hold for ``still_duration`` seconds.
        cmd += ["-loop", "1", "-framerate", str(fps), "-i", str(frame_pattern)]
        if still_duration is not None:
            cmd += ["-t", f"{float(still_duration):g}"]
    else:
        cmd += ["-framerate", str(fps), "-start_number", str(int(start_number)), "-i", str(frame_pattern)]
    if audio_input is not None:
        cmd += ["-i", str(audio_input)]
    cmd += [
        "-c:v",
        codec,
        "-preset",
        preset,
        "-crf",
        str(int(crf)),
        "-pix_fmt",
        pix_fmt,
        "-movflags",
        "+faststart",
    ]
    if audio_input is not None:
        cmd += ["-c:a", "aac", "-b:a", "160k", "-shortest"]
    else:
        cmd += ["-an"]
    # libx264 + yuv420p requires even dimensions; pad by one pixel if needed.
    cmd += ["-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2"]
    cmd.append(str(output))
    return cmd


def ffprobe_command(video: str | Path, *, ffprobe_bin: str = "ffprobe") -> list[str]:
    return [
        ffprobe_bin,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=codec_name,width,height,r_frame_rate,avg_frame_rate,nb_frames,duration,pix_fmt:format=duration,size,format_name",
        "-of",
        "json",
        str(video),
    ]


def probe_video(video: str | Path, *, ffprobe_bin: str | None = None, timeout: int = 30) -> dict[str, Any]:
    """Run ffprobe and return a normalised video metadata dict."""
    probe_bin = ffprobe_bin or require_ffprobe()
    path = Path(video)
    if not path.is_file():
        raise ClipError(f"video not found: {path}")
    cmd = ffprobe_command(path, ffprobe_bin=probe_bin)
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    if proc.returncode != 0:
        raise ClipError(f"ffprobe failed for {path}: {proc.stderr.strip()}", returncode=proc.returncode, stderr=proc.stderr)
    try:
        data = json.loads(proc.stdout or "{}")
    except ValueError as exc:
        raise ClipError(f"ffprobe returned invalid JSON for {path}: {exc}") from exc
    streams = data.get("streams") or []
    stream = streams[0] if streams else {}
    fmt = data.get("format") or {}
    if not stream:
        raise ClipError(f"no video stream in {path}")
    r_fps = parse_rate(stream.get("r_frame_rate"))
    avg_fps = parse_rate(stream.get("avg_frame_rate"))
    fps = avg_fps or r_fps
    duration = _to_float(stream.get("duration"))
    if not duration:
        duration = _to_float(fmt.get("duration"))
    nb_frames = _to_int(stream.get("nb_frames"))
    if nb_frames is None and duration and fps:
        nb_frames = int(round(duration * fps))
    width = _to_int(stream.get("width")) or 0
    height = _to_int(stream.get("height")) or 0
    if fps <= 0 or width <= 0 or height <= 0:
        raise ClipError(f"invalid video stream metadata in {path}: {stream!r}")
    return {
        "path": str(path),
        "codec": stream.get("codec_name"),
        "pix_fmt": stream.get("pix_fmt"),
        "width": width,
        "height": height,
        "fps": round(fps, 4),
        "duration": round(duration or 0.0, 4),
        "frames": nb_frames,
        "size_bytes": path.stat().st_size,
        "format": fmt.get("format_name"),
        "ok": bool(width > 0 and height > 0 and fps > 0 and (duration or 0) > 0),
    }


def _to_float(value: Any) -> float | None:
    try:
        if value in (None, "", "N/A"):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_int(value: Any) -> int | None:
    try:
        if value in (None, "", "N/A"):
            return None
        return int(float(value))
    except (TypeError, ValueError):
        return None


def encode_video(
    frame_pattern: str | Path,
    fps: float,
    output: str | Path,
    *,
    codec: str = DEFAULT_CODEC,
    crf: int = DEFAULT_CRF,
    preset: str = DEFAULT_PRESET,
    pix_fmt: str = DEFAULT_PIX_FMT,
    start_number: int = 1,
    timeout: int = 600,
    ffmpeg_bin: str | None = None,
) -> dict[str, Any]:
    """Encode a numbered PNG sequence with ffmpeg and validate it with ffprobe."""
    binary = ffmpeg_bin or require_ffmpeg()
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    cmd = ffmpeg_command(frame_pattern, fps, out, codec=codec, crf=crf, preset=preset, pix_fmt=pix_fmt, start_number=start_number, ffmpeg_bin=binary)
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    if proc.returncode != 0:
        raise ClipError(f"ffmpeg failed ({proc.returncode}): {proc.stderr.strip()}", returncode=proc.returncode, stderr=proc.stderr)
    if not out.is_file() or out.stat().st_size == 0:
        raise ClipError(f"ffmpeg produced no output at {out}")
    probe = probe_video(out)
    if not probe.get("ok"):
        raise ClipError(f"encoded video failed ffprobe validation: {probe}")
    return probe


def concat_command(
    inputs: Sequence[str | Path],
    output: str | Path,
    *,
    fps: float = DEFAULT_FPS,
    codec: str = DEFAULT_CODEC,
    crf: int = DEFAULT_CRF,
    preset: str = DEFAULT_PRESET,
    ffmpeg_bin: str = "ffmpeg",
) -> list[str]:
    """Build an ffmpeg argv that concatenates still images or clips sequentially.

    Each input may be a still image (held for 1/fps) or an encoded MP4/WebM clip.
    Stills and videos are normalised to the first input's size/fps/pixel format.
    """
    items = [str(Path(p)) for p in inputs]
    if not items:
        raise ValueError("concat requires at least one input")
    return [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        items[0],
        "-c:v",
        codec,
        "-preset",
        preset,
        "-crf",
        str(int(crf)),
        "-pix_fmt",
        DEFAULT_PIX_FMT,
        "-r",
        str(fps),
        "-movflags",
        "+faststart",
        str(Path(output)),
    ]


def write_sidecar(path: str | Path, payload: dict[str, Any]) -> Path:
    sidecar = Path(path).with_suffix(".json")
    sidecar.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return sidecar
