"""Full-reel research profile. Independently verify every decode window against source PTS."""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path

import cv2 as cv
import media
import numpy as np

MAX_FRAMES = 2400


def options(path: Path) -> list[str]:
    if str(path).startswith(("//", "\\\\")) or path.is_symlink():
        raise ValueError("仅支持本地普通文件")
    media._identity(path)
    if media._source(path)[0] != "mov":
        raise ValueError("逐帧工程暂仅支持 H.264 MP4。")
    return [
        "-max_alloc",
        "67108864",
        "-max_pixels",
        str(media.MAX_SOURCE_PIXELS),
        "-threads",
        "2",
        "-protocol_whitelist",
        "file",
        "-max_streams",
        "8",
        "-f",
        "mov",
        "-enable_drefs",
        "0",
        "-use_absolute_path",
        "0",
        "-i",
        str(path.resolve()),
    ]


def probe(path: Path) -> dict:
    args = options(path)
    stream = media._probe(args)
    if stream["codec_name"] != "h264":
        raise ValueError("逐帧工程需要 H.264 视频")
    raw, _ = media._run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "V:0",
            "-show_entries",
            "frame=pts,duration",
            "-of",
            "json",
            *args,
        ],
        512 * 1024,
        90,
    )
    data = json.loads(raw)["frames"]
    if not 2 <= len(data) <= MAX_FRAMES:
        raise ValueError(f"需要 2–{MAX_FRAMES} 帧")
    ticks = [int(x["pts"]) for x in data]
    step = ticks[1] - ticks[0]
    if (
        ticks[0]
        or step <= 0
        or any(
            t != i * step or int(f.get("duration", step)) != step
            for i, (t, f) in enumerate(zip(ticks, data, strict=True))
        )
    ):
        raise ValueError("逐帧工程要求从时间零开始、恒定帧率且时间戳连续")
    tb = Fraction(stream["time_base"])
    fps = 1 / (tb * step)
    if not 1 <= fps <= 60:
        raise ValueError("仅支持 1 至 60 fps")
    raw, _ = media._run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=index,codec_type,codec_name,start_time,duration",
            "-of",
            "json",
            *args,
        ],
        32768,
        10,
    )
    streams = json.loads(raw)["streams"]
    audio = [s for s in streams if s["codec_type"] == "audio"]
    if len([s for s in streams if s["codec_type"] == "video"]) != 1 or len(audio) > 1:
        raise ValueError("仅支持一个视频流和至多一个音频流")
    length = float(len(data) / fps)
    if audio and (
        audio[0]["codec_name"] != "aac"
        or float(audio[0].get("start_time", 0)) != 0
        or abs(float(audio[0].get("duration", 0)) - length) > 0.1
    ):
        raise ValueError("音频必须为从零开始、与视频同步的单条 AAC")
    sw, sh = stream["width"], stream["height"]
    w, h = media._dimensions(sw, sh)
    if min(w, h) < 64 or max(sw, sh) > 1920 or (sw | sh) % 2:
        raise ValueError("需要偶数边长、长边不超过1920且工作画布短边至少64的视频。")
    return dict(
        sourceWidth=sw,
        sourceHeight=sh,
        width=w,
        height=h,
        sourceSHA256=media._source(path)[1],
        audio=bool(audio),
        timeBase=str(tb),
        fps=float(fps),
        rate=str(fps),
        duration=length,
        ptsTicks=ticks,
        pts=[float(t * tb) for t in ticks],
    )


def decode_windows(path: Path, spec: dict):
    ticks = spec["ptsTicks"]
    for start in range(0, len(ticks), media.MAX_FRAMES):
        want = ticks[start : start + media.MAX_FRAMES]
        frames, metadata = media.decode(path, max(0, spec["pts"][start] - 0.000002), len(want))
        if (
            metadata["ptsTicks"] != want
            or metadata["time_base"] != spec["timeBase"]
            or metadata["sha256"] != spec["sourceSHA256"]
            or frames.shape != (len(want), spec["height"], spec["width"], 3)
        ):
            raise ValueError(f"批次 {start} 的内容、尺寸或 PTS 发生变化。")
        yield start, frames


def boundaries(thumbs: np.ndarray) -> list[dict]:
    """Conservative visual cuts, including wipes. No inter-shot correspondence."""
    d = np.abs(np.diff(thumbs.astype(np.int16), axis=0)).mean(3)
    mean = d.mean((1, 2))
    large = (d > 30).mean((1, 2))
    points = [0]
    for i, (a, b) in enumerate(zip(mean, large, strict=True)):
        neighbours = mean[max(0, i - 5) : i + 6]
        if (a > 36 and b > 0.43) or (a > 18 and b > 0.23 and a > 4 * np.median(neighbours) + 5):
            if i + 1 - points[-1] > 2 or not points[-1]:
                points.append(i + 1)
    # Gradual wipes can have no single-frame jump. Use the largest change of
    # colour population across a short interval, away from already detected cuts.
    hist = np.stack(
        [cv.calcHist([t], [0, 1, 2], None, [8] * 3, [0, 256] * 3).ravel() for t in thumbs]
    )
    hist /= thumbs.shape[1] * thumbs.shape[2]
    radius = 10
    if len(hist) > 2 * radius:
        change = np.abs(hist[2 * radius :] - hist[: -2 * radius]).sum(1) * 0.5
        for k in np.argsort(-change, kind="stable"):
            if change[k] < 0.66:
                break
            idx = int(k) + radius
            if min(abs(v - idx) for v in points) > 18 and len(hist) - idx > 12:
                points.append(idx)
    points.sort()
    points.append(len(thumbs))
    return [dict(start=a, end=b - 1) for a, b in zip(points[:-1], points[1:], strict=True)]


def extract(path: Path, spec: dict, scratch: Path) -> list[dict]:
    scratch.mkdir()
    thumbs = []
    for start, stack in decode_windows(path, spec):
        for i, frame in enumerate(stack, start):
            thumbs.append(cv.resize(frame, (96, 54), interpolation=cv.INTER_AREA))
            np.save(scratch / f"{i}.npy", frame, allow_pickle=False)
    return boundaries(np.stack(thumbs))
