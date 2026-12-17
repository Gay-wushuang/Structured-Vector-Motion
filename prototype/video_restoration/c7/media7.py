"""Deterministic MP4 export and full-decode verification for C7.

Encoding uses the fixed FFmpeg build supplied by ``imageio-ffmpeg`` (or an
explicit executable).  Verification uses PyAV to inspect the container and
fully decode every frame, which avoids a separate ffprobe binary and checks the
actual decoded samples rather than only container metadata.
"""

from __future__ import annotations

import json
import math
import shutil
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path

import numpy as np

from .util import digest_bytes, digest_file


class Media7Error(ValueError):
    def __init__(self, message: str, *, exit_code: int = 6):
        super().__init__(message)
        self.exit_code = exit_code


def resolve_ffmpeg(explicit: str | None = None) -> str:
    if explicit:
        resolved = shutil.which(explicit)
        if resolved is None:
            raise Media7Error(f"ffmpeg executable unavailable: {explicit}")
        return str(Path(resolved).resolve())
    found = shutil.which("ffmpeg")
    if found:
        return str(Path(found).resolve())
    try:
        import imageio_ffmpeg
    except ImportError as error:
        raise Media7Error("ffmpeg is unavailable; install imageio-ffmpeg") from error
    return str(Path(imageio_ffmpeg.get_ffmpeg_exe()).resolve())


def _run(arguments: list[str], cwd: Path, *, verify: bool = False) -> bytes:
    try:
        process = subprocess.run(
            arguments,
            cwd=cwd,
            capture_output=True,
            timeout=180,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Media7Error(str(error), exit_code=7 if verify else 6) from error
    if process.returncode:
        raise Media7Error(
            f"{Path(arguments[0]).name} exit {process.returncode}: "
            f"{process.stderr.decode(errors='replace').strip()}",
            exit_code=7 if verify else 6,
        )
    return process.stdout


def _tool_version(ffmpeg: str, cwd: Path) -> str:
    output = _run([ffmpeg, "-version"], cwd, verify=True)
    return output.decode(errors="replace").splitlines()[0]


def _verify_video(path: Path, expected: np.ndarray, *, fps: int) -> dict:
    try:
        import av
    except ImportError as error:
        raise Media7Error("PyAV is required for full-decode verification") from error
    with av.open(str(path)) as container:
        if container.streams.audio:
            raise Media7Error(f"{path.name}: audio streams are not allowed", exit_code=7)
        streams = container.streams.video
        if len(streams) != 1:
            raise Media7Error(f"{path.name}: expected one video stream", exit_code=7)
        stream = streams[0]
        codec = stream.codec_context
        expected_width = expected.shape[2]
        expected_height = expected.shape[1]
        if (
            codec.name != "h264"
            or codec.pix_fmt != "yuv420p"
            or stream.width != expected_width
            or stream.height != expected_height
        ):
            raise Media7Error(
                f"{path.name}: unexpected stream {codec.name}/{codec.pix_fmt} "
                f"{stream.width}x{stream.height}",
                exit_code=7,
            )
        average_rate = stream.average_rate
        if average_rate is None or Fraction(average_rate) != Fraction(fps, 1):
            raise Media7Error(f"{path.name}: expected {fps}/1 fps, got {average_rate}", exit_code=7)
        if stream.frames not in (0, expected.shape[0]):
            raise Media7Error(
                f"{path.name}: container reports {stream.frames} frames, "
                f"expected {expected.shape[0]}",
                exit_code=7,
            )
        color = {
            "color_range": str(codec.color_range),
            "colorspace": str(codec.colorspace),
            "color_primaries": str(codec.color_primaries),
            "color_trc": str(codec.color_trc),
        }
        frames: list[np.ndarray] = []
        pts: list[int | None] = []
        times: list[float] = []
        for frame in container.decode(stream):
            frames.append(frame.to_ndarray(format="rgb24"))
            pts.append(frame.pts)
            times.append(float(frame.time) if frame.time is not None else float("nan"))
        metadata = {
            "codec": codec.name,
            "pix_fmt": codec.pix_fmt,
            "width": stream.width,
            "height": stream.height,
            "fps": {"numerator": fps, "denominator": 1},
            "nb_frames": int(stream.frames) if stream.frames else len(frames),
            "color": color,
        }
    if len(frames) != expected.shape[0]:
        raise Media7Error(
            f"{path.name}: decoded {len(frames)} frames, expected {expected.shape[0]}",
            exit_code=7,
        )
    decoded = np.stack(frames)
    if decoded.shape != expected.shape:
        raise Media7Error(
            f"{path.name}: decoded shape {decoded.shape} != {expected.shape}", exit_code=7
        )
    error = np.abs(decoded.astype(np.int16) - expected.astype(np.int16))
    per_frame = error.mean(axis=(1, 2, 3))
    mse = float(np.mean(error.astype(np.float64) ** 2))
    if float(per_frame.max()) > 8.0:
        raise Media7Error(
            f"{path.name}: decoded frame exceeds RGB MAE tolerance (8 DN)",
            exit_code=7,
        )
    expected_times = [index / fps for index in range(expected.shape[0])]
    if any(
        abs(actual - wanted) > 1e-6 for actual, wanted in zip(times, expected_times, strict=True)
    ):
        raise Media7Error(
            f"{path.name}: decoded presentation times do not match {fps}/1 fps",
            exit_code=7,
        )
    return {
        **metadata,
        "decoded_frames": len(frames),
        "decoded_pts": pts,
        "decoded_times_seconds": [round(value, 9) for value in times],
        "decoded_pixel_sha256": digest_bytes(decoded.tobytes()),
        "decoded_rgb_mae_dn": float(error.mean()),
        "decoded_max_frame_rgb_mae_dn": float(per_frame.max()),
        "psnr_db": None if mse == 0 else 10.0 * math.log10(255.0 * 255.0 / mse),
    }


def export_media(
    output: Path,
    original: np.ndarray,
    repaired: np.ndarray,
    *,
    ffmpeg: str | None = None,
    fps: int = 12,
) -> dict:
    """Encode, fully decode, and seal before/after/comparison videos."""

    executable = resolve_ffmpeg(ffmpeg)
    version = _tool_version(executable, output)
    convert = (
        "scale=in_range=full:out_range=tv:out_color_matrix=bt709,"
        "setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709"
    )
    profile = [
        "-an",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "medium",
        "-crf",
        "16",
        "-g",
        str(fps),
        "-keyint_min",
        str(fps),
        "-sc_threshold",
        "0",
        "-threads",
        "1",
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-color_range",
        "tv",
        "-video_track_timescale",
        str(fps),
        "-movflags",
        "+faststart+write_colr",
    ]
    sources = (
        ("before.mp4", ("frames-original",), original),
        ("after.mp4", ("frames-repaired",), repaired),
        (
            "comparison.mp4",
            ("frames-original", "frames-repaired"),
            np.concatenate((original, repaired), axis=2),
        ),
    )
    media: dict[str, dict] = {}
    with tempfile.TemporaryDirectory(prefix="c7-media-", dir=output) as directory:
        staging = Path(directory)
        for name, source_directories, expected in sources:
            relative = f"{staging.name}/{name}"
            arguments = [executable, "-v", "error", "-xerror", "-nostdin"]
            for source in source_directories:
                arguments += [
                    "-framerate",
                    str(fps),
                    "-start_number",
                    "0",
                    "-i",
                    f"{source}/%06d.png",
                ]
            if len(source_directories) == 2:
                arguments += [
                    "-filter_complex",
                    f"[0:v][1:v]hstack=inputs=2,{convert}[v]",
                    "-map",
                    "[v]",
                ]
            else:
                arguments += ["-vf", convert]
            arguments += [*profile, relative]
            _run(arguments, output)
            verification = _verify_video(staging / name, expected, fps=fps)
            sanitized = [name if item == relative else item for item in arguments[1:-1]]
            media[name] = {
                "file": name,
                "sha256": digest_file(staging / name),
                "encode_argv": ["ffmpeg", *sanitized, name],
                "verification": verification,
            }
        published: list[str] = []
        try:
            for name in media:
                (staging / name).replace(output / name)
                published.append(name)
        except OSError as error:
            for name in published:
                (output / name).unlink(missing_ok=True)
            raise Media7Error(str(error)) from error
    return {
        "status": "VERIFIED",
        "tools": {"ffmpeg": version, "verifier": "PyAV full-decode"},
        "fps": {"numerator": fps, "denominator": 1},
        "files": media,
        "comparison_layout": "left-before-right-after",
    }


def write_export_manifest(path: Path, content: dict) -> None:
    from .util import write_json

    write_json(path, content)
    # Re-read once so a corrupt published manifest fails before the run closes.
    try:
        json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise Media7Error(f"video export manifest is unreadable: {error}") from error
