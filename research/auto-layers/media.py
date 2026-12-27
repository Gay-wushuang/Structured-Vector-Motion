"""Bounded local shot decoder. File contents choose a closed demuxer, never the suffix."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import stat
import subprocess
import threading
from fractions import Fraction
from pathlib import Path

import numpy as np

MAX_FILE_BYTES = 512 * 1024**2
MAX_SOURCE_PIXELS = 4096 * 2160
MAX_WORK_PIXELS = 1280 * 720
MAX_FRAMES = 24
_PROBE_SECONDS, _DECODE_SECONDS = 10, 30
_LOG_LIMIT = 256 * 1024
_SHOW = rb"(?m)^\[Parsed_showinfo_\d+ @ [^]\r\n]+\] +"
_CODECS = {
    "h264",
    "hevc",
    "vp8",
    "vp9",
    "av1",
    "mpeg4",
    "mpeg2video",
    "mjpeg",
    "prores",
    "ffv1",
    "rawvideo",
    "png",
    "qtrle",
    "huffyuv",
    "cinepak",
    "msmpeg4v3",
    "dvvideo",
}


def _run(argv: list[str], budget: int, timeout: float) -> tuple[bytearray, bytearray]:
    """Drain both pipes concurrently with exact limits and reap the direct executable."""
    env = os.environ.copy()
    env.pop("FFREPORT", None)
    with subprocess.Popen(
        argv,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        env=env,
    ) as proc:
        output, log = bytearray(), bytearray()
        errors = []

        def drain(pipe, dest, limit):
            try:
                while chunk := pipe.read(min(65536, limit + 1 - len(dest))):
                    if len(dest) + len(chunk) > limit:
                        errors.append("媒体命令输出超过预算")
                        proc.kill()
                        return
                    dest.extend(chunk)
            except OSError:
                errors.append("读取媒体命令输出失败")
                proc.kill()

        threads = [
            threading.Thread(target=drain, args=(proc.stdout, output, budget)),
            threading.Thread(target=drain, args=(proc.stderr, log, _LOG_LIMIT)),
        ]
        for thread in threads:
            thread.start()
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            raise ValueError(f"{argv[0]} 超时") from exc
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            for thread in threads:
                thread.join()
        if errors:
            raise ValueError(errors[0])
        if proc.returncode:
            raise ValueError(f"{argv[0]} 无法读取该视频，请检查编码、分辨率或文件完整性")
        return output, log


def _container(header: bytes) -> str:
    if header[:4] == b"RIFF" and header[8:12] == b"AVI ":
        return "avi"
    if header.startswith(b"\x1aE\xdf\xa3"):
        return "matroska"
    if header[4:8] in {b"ftyp", b"moov", b"mdat", b"free", b"wide", b"skip"}:
        return "mov"
    raise ValueError("仅支持本地 MP4、MOV、WebM 和 AVI 视频文件")


def _identity(path: Path) -> tuple:
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_FILE_BYTES:
        raise ValueError("请选择不超过 512 MiB 的非空本地视频")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _source(path: Path) -> tuple[str, str]:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        demuxer = _container(file.read(12))
        file.seek(0)
        total = 0
        while chunk := file.read(1024**2):
            total += len(chunk)
            if total > MAX_FILE_BYTES:
                raise ValueError("视频文件超过 512 MiB")
            digest.update(chunk)
    return demuxer, digest.hexdigest()


def _dimensions(w: int, h: int) -> tuple[int, int]:
    if min(w, h) < 1 or max(w, h) > 4096 or w * h > MAX_SOURCE_PIXELS:
        raise ValueError("原片边长不得超过 4096，像素数不得超过 4096 × 2160")
    scale = min(1, 1280 / max(w, h), math.sqrt(MAX_WORK_PIXELS / (w * h)))
    return max(1, int(w * scale)), max(1, int(h * scale))


def _rate(stream: dict) -> float:
    for key in ("avg_frame_rate", "r_frame_rate"):
        try:
            value = Fraction(stream[key])
            if value > 0:
                return float(value)
        except (ValueError, KeyError, ZeroDivisionError):
            continue
    raise ValueError("无法判断视频帧率")


def _probe(options: list[str]) -> dict:
    data, _ = _run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "V:0",
            "-show_entries",
            "stream=index,codec_name,width,height,pix_fmt,avg_frame_rate,r_frame_rate,"
            "time_base,start_pts,color_space:stream_tags=rotate:stream_side_data=side_data_type,rotation",
            "-of",
            "json",
            *options,
        ],
        65536,
        _PROBE_SECONDS,
    )
    streams = json.loads(data).get("streams")
    if not streams or len(streams) != 1:
        raise ValueError("未找到可用的视频流")
    stream = streams[0]
    if stream.get("codec_name") not in _CODECS:
        raise ValueError("暂不支持该视频编码")
    if float(stream.get("tags", {}).get("rotate", 0)) or any(
        item.get("side_data_type") == "Display Matrix" or item.get("rotation", 0)
        for item in stream.get("side_data_list", [])
    ):
        raise ValueError("暂不支持带旋转或镜像矩阵的视频，请先导出正向视频")
    return stream


def _ticks(log: bytearray, time_base: Fraction, n: int) -> list[int]:
    # Never derive timestamps from an average FPS or rounded showinfo pts_time.
    bases = re.findall(_SHOW + rb"config in time_base: (\d+/\d+),", log)
    entries = re.findall(_SHOW + rb"n:\s*(\d+)\s+pts:\s*(-?\d+)\s+", log)
    if len(bases) != 1 or Fraction(bases[0].decode()) != time_base:
        raise ValueError("视频时间基不稳定")
    if len(entries) != n or any(int(pair[0]) != i for i, pair in enumerate(entries)):
        raise ValueError("解码帧与时间戳数量不一致")
    ticks = [int(pts) for _, pts in entries]
    if any(ticks[i] <= ticks[i - 1] for i in range(1, n)):
        raise ValueError("视频时间戳未严格递增")
    return ticks


def _decode(path: Path, start: float, count: int) -> tuple[np.ndarray, dict]:
    if str(path).startswith(("//", "\\\\")) or path.is_symlink():
        raise ValueError("仅支持本地普通文件")
    path = path.resolve(strict=True)
    if str(path).startswith(("//", "\\\\")):
        raise ValueError("不支持网络路径")
    identity = _identity(path)
    demuxer, sha = _source(path)
    options = [
        "-max_alloc",
        "67108864",
        "-max_pixels",
        str(MAX_SOURCE_PIXELS),
        "-threads",
        "2",
        "-protocol_whitelist",
        "file",
        "-max_streams",
        "32",
        "-probesize",
        "8388608",
        "-analyzeduration",
        "5000000",
        "-f",
        demuxer,
    ]
    if demuxer == "mov":
        options.extend(["-enable_drefs", "0", "-use_absolute_path", "0"])
    options.extend(["-i", str(path)])
    stream = _probe(options)
    sw, sh = stream["width"], stream["height"]
    w, h = _dimensions(sw, sh)
    tb = Fraction(stream["time_base"])
    if tb <= 0:
        raise ValueError("无法判断时间基")
    # Using a single graph ties the PTS to the actual output frames. Fixed output
    # dimensions plus the per-pipe budget prevent rawvideo over-read.
    filters = [f"trim=end_frame={count}"]
    if (sw, sh) != (w, h):
        filters.append(f"scale={w}:{h}:flags=lanczos")
    filters.extend(["format=bgr24", "showinfo=checksum=0"])
    argv = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-nostats",
        "-xerror",
        "-filter_threads",
        "1",
        "-copyts",
        "-noautorotate",
    ]
    if start:
        argv.extend(["-ss", f"{start:.6f}"])
    argv.extend(
        [
            *options,
            "-an",
            "-sn",
            "-dn",
            "-map",
            f"0:{stream['index']}",
            "-vf",
            ",".join(filters),
            "-frames:v",
            str(count),
            "-fps_mode",
            "passthrough",
            "-threads",
            "1",
            "-f",
            "rawvideo",
            "pipe:1",
        ]
    )
    stride = w * h * 3
    output, log = _run(argv, count * stride, _DECODE_SECONDS)
    n, remainder = divmod(len(output), stride)
    if not n or remainder or n > count:
        raise ValueError("指定时间没有可用的完整视频帧")
    ticks = _ticks(log, tb, n)
    if _identity(path) != identity:
        raise ValueError("处理期间输入视频已变化")
    return np.frombuffer(output, np.uint8).reshape(n, h, w, 3), {
        "width": w,
        "height": h,
        "sourceWidth": sw,
        "sourceHeight": sh,
        "frameCount": n,
        "codec": stream["codec_name"],
        "pixelFormat": stream.get("pix_fmt"),
        "colorSpace": stream.get("color_space"),
        "sha256": sha,
        "time_base": str(tb),
        "ptsTicks": ticks,
        "pts": [float(i * tb) for i in ticks],
        "fps": _rate(stream),
    }


def decode(path: Path, start: float = 0, count: int = 16) -> tuple[np.ndarray, dict]:
    """Decode 1–24 frames from a relative seek time. Return BGR8, absolute presentation times.

    Near EOF the returned stack may be shorter than requested. Empty output is rejected.
    Audio is never decoded into the result. No model, cache or output files are involved.
    """
    if type(count) is not int or not 1 <= count <= MAX_FRAMES:
        raise ValueError("解码帧数须为 1 至 24 的整数")
    if type(start) not in (int, float) or not 0 <= start < 1e9:
        raise ValueError("起点须为有限的非负秒数")
    try:
        return _decode(Path(path), start, count)
    except FileNotFoundError as exc:
        raise ValueError("找不到本地视频或 FFmpeg / FFprobe") from exc
    except (OSError, TypeError, KeyError, ZeroDivisionError, OverflowError, RuntimeError) as exc:
        raise ValueError("无法解码视频或读取视频元数据") from exc
