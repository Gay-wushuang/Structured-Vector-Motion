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


# FFmpeg enum values for limited range, BT.709 matrix and primaries, sRGB transfer.
_EXPECTED_COLOR = {"color_range": 1, "colorspace": 1, "color_primaries": 1, "color_trc": 13}


def _check_color(path: Path, source: object) -> None:
    for field, expected in _EXPECTED_COLOR.items():
        actual = getattr(source, field, None)
        if actual != expected:
            raise Media7Error(
                f"{path.name}: expected {field}={expected}, got {actual}", exit_code=7
            )


def _check_quality(path: Path, error: np.ndarray, *, comparison: bool) -> dict:
    # Both halves must independently meet the per-PTS quality limits.
    planes: tuple[tuple[str, np.ndarray], ...] = (("full", error),)
    if comparison:
        left, right = np.split(error, 2, axis=2)
        planes = (("left", left), ("right", right))
    quality = {}
    for label, plane in planes:
        mae = plane.mean(axis=(1, 2, 3))
        mse = np.square(plane, dtype=np.float64).mean(axis=(1, 2, 3))
        for index, (absolute, squared) in enumerate(zip(mae, mse, strict=True)):
            if absolute > 2.0 or squared > 255.0**2 / 10**4:
                raise Media7Error(
                    f"{path.name}: {label} frame {index} violates MAE <= 2 DN or PSNR >= 40 dB",
                    exit_code=7,
                )
        maximum = float(mse.max())
        quality[label] = {
            "max_frame_mae_dn": float(mae.max()),
            "min_frame_psnr_db": 10 * math.log10(255**2 / maximum) if maximum else None,
            "lossless_frames": np.flatnonzero(mse == 0).tolist(),
        }
    return quality


def _verify_video(path: Path, expected: np.ndarray, *, fps: int, comparison: bool = False) -> dict:
    try:
        import av
    except ImportError as error:
        raise Media7Error("PyAV is required for full-decode verification") from error
    try:
        container = av.open(str(path))
    except av.error.FFmpegError as error:
        raise Media7Error(
            f"{path.name}: cannot open video for decoding: {error}", exit_code=7
        ) from error
    with container:
        if len(container.streams) != 1:
            raise Media7Error(f"{path.name}: expected exactly one stream", exit_code=7)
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
            or codec.width != expected_width
            or codec.height != expected_height
        ):
            raise Media7Error(
                f"{path.name}: unexpected stream {codec.name}/{codec.pix_fmt} "
                f"{codec.width}x{codec.height}",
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
        if (
            stream.duration is None
            or stream.time_base is None
            or (
                abs(stream.duration * stream.time_base - Fraction(len(expected), fps))
                > Fraction(1, 100)
            )
        ):
            raise Media7Error(f"{path.name}: stream duration mismatch", exit_code=7)
        _check_color(path, codec)
        color = {
            "color_range": str(codec.color_range),
            "colorspace": str(codec.colorspace),
            "color_primaries": str(codec.color_primaries),
            "color_trc": str(codec.color_trc),
        }
        frames: list[np.ndarray] = []
        pts: list[int] = []
        times: list[float] = []
        try:
            for frame in container.decode(stream):
                _check_color(path, frame)
                if (
                    frame.pts is None
                    or frame.time_base is None
                    or (frame.pts * frame.time_base != Fraction(len(frames), fps))
                ):
                    raise Media7Error(
                        f"{path.name}: decoded presentation time mismatch", exit_code=7
                    )
                frames.append(
                    frame.to_ndarray(
                        format="rgb24",
                        src_colorspace="ITU709",
                        src_color_range="MPEG",
                        dst_color_range="JPEG",
                    )
                )
                pts.append(frame.pts)
                times.append(float(frame.pts * frame.time_base))
        except av.error.FFmpegError as error:
            raise Media7Error(f"{path.name}: full decode failed: {error}", exit_code=7) from error
        metadata = {
            "codec": codec.name,
            "pix_fmt": codec.pix_fmt,
            "width": codec.width,
            "height": codec.height,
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
    quality = _check_quality(path, error, comparison=comparison)
    expected_pts = list(range(expected.shape[0]))
    if pts != expected_pts:
        raise Media7Error(
            f"{path.name}: decoded PTS do not match frame indices 0..{expected.shape[0] - 1}",
            exit_code=7,
        )
    return {
        **metadata,
        "quality": quality,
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
        "scale=in_range=full:out_range=tv:out_color_matrix=bt709:flags=bicubic+accurate_rnd,"
        "setparams=range=limited:color_primaries=bt709:color_trc=iec61966-2-1:colorspace=bt709"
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
        "iec61966-2-1",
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
            verification = _verify_video(
                staging / name, expected, fps=fps, comparison=len(source_directories) == 2
            )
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
