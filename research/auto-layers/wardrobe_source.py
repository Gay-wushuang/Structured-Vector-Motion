"""Separate original-footage composite. Never used by the path-only reel renderer."""

from __future__ import annotations

import argparse
import json
import tempfile
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path

import cv2 as cv
import media
import numpy as np
import reel
import reel_build
import reel_media
import reel_output
import reel_render as rr
import sample_binding
import wardrobe


def _native(video: Path, spec: dict, start: int, count: int) -> np.ndarray:
    """Small full-resolution batches paired by exact PTS with the mask decoder."""
    w, h = spec["sourceWidth"], spec["sourceHeight"]
    if (w, h) != (1920, 1080) or not 1 <= count <= media.MAX_FRAMES:
        raise ValueError("原片合成超出样片预算")
    options = reel_media.options(video)
    seek = max(0, spec["pts"][start] - 0.000002)
    data, log = media._run(
        [
            "ffmpeg",
            "-nostdin",
            "-nostats",
            "-hide_banner",
            "-xerror",
            "-filter_threads",
            "1",
            "-copyts",
            "-noautorotate",
            "-ss",
            f"{seek:.6f}",
            *options,
            "-an",
            "-sn",
            "-dn",
            "-map",
            "0:v:0",
            "-vf",
            f"trim=end_frame={count},format=bgr24,showinfo=checksum=0",
            "-frames:v",
            str(count),
            "-fps_mode",
            "passthrough",
            "-threads",
            "1",
            "-f",
            "rawvideo",
            "pipe:1",
        ],
        w * h * 3 * count,
        45,
    )
    if (
        media._ticks(log, Fraction(spec["timeBase"]), count)
        != spec["ptsTicks"][start : start + count]
    ):
        raise ValueError("原片帧与上衣轨迹时间不匹配")
    return np.frombuffer(data, np.uint8).reshape(count, h, w, 3)


def apply(frame: np.ndarray, matte: np.ndarray, path: dict, i: int, color: str) -> np.ndarray:
    # Use the edited vector outline for coverage, clipped to its observed region.
    # Preserve sub-band detail of the native frame in close-ups.
    h, w = frame.shape[:2]
    layers = [dict(id="coverage", paths=[dict(d=path["d"], color="#000000")])]
    xml = rr.svg(dict(layers=layers), matte.shape[1], matte.shape[0], i, [])
    coverage = 255 - rr.raster(xml, matte.shape[1], matte.shape[0], w, h)[:, :, 0]
    keep = cv.resize(matte, (w, h), interpolation=cv.INTER_NEAREST_EXACT)
    y, x = np.nonzero(coverage & keep)
    if not len(x):
        raise ValueError("上衣矢量与原片没有交集")
    source = frame[y, x]
    if i <= 390:
        gray = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)[y, x]
        table = np.array(
            [
                list(bytes.fromhex(rr.fabric(color, wardrobe._light(i, k))[1:]))[::-1]
                for k in range(256)
            ],
            np.int32,
        )
        target = table[gray]
    else:
        target = np.array(list(bytes.fromhex(rr.fabric(color, path["light"])[1:]))[::-1], np.int32)
    alpha = coverage[y, x, None].astype(np.int32)
    result = frame.copy()
    result[y, x] = ((255 - alpha) * source + alpha * target + 127) // 255
    if cv.countNonZero(cv.inRange(cv.absdiff(frame, result), (0, 0, 0), (0, 0, 0)) | keep) != w * h:
        raise ValueError("上衣遮罩外出现改动")
    return result


def export(
    project: Path,
    video: Path,
    record: dict,
    output: Path,
    progress: Callable[[float], None] | None = None,
) -> None:
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    spec = reel_build.read(project)
    edits = rr.validate(record, spec)
    sample_binding.require_source("wardrobe", spec["sourceSHA256"])
    if (
        spec.get("garment", {}).get("profile") != "power-visible-fabric/1"
        or len(edits) != 1
        or not edits[0].get("tint")
        or record != wardrobe.swatch(spec, edits[0]["tint"])
    ):
        raise ValueError("原片合成只支持一条完整的上衣保光换色记录")
    reel_output.check_source(video, spec)
    output.parent.mkdir(parents=True, exist_ok=True)
    reel._reserve(spec, output.parent, building=False)
    hits = 0
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".composite-") as name:
        folder = Path(name)
        for start, work in reel_media.decode_windows(video, spec):
            native = _native(video, spec, start, len(work))
            for i, (raw, small) in enumerate(zip(native, work, strict=True), start):
                info = spec["frames"][i]
                if info.get("tracks", {}).get("shirt") == wardrobe.TRACK:
                    layers = rr.load(project, i, info["sha256"])["layers"]
                    cloth = layers[-1]
                    if (
                        cloth.get("track") != wardrobe.TRACK
                        or cloth["id"] != "shirt"
                        or cloth.get("effect") != "fabric"
                    ):
                        raise ValueError("上衣图层与索引不一致")
                    raw = apply(
                        raw, wardrobe.visible(small, i), cloth["paths"][0], i, edits[0]["tint"]
                    )
                    hits += 1
                reel_build._png(folder, i, raw)
            if progress:
                progress(0.9 * (start + len(work)) / len(spec["pts"]))
            else:
                print(f"{start + len(work)}/{len(spec['pts'])}", flush=True)
        movie = folder / "composite.mp4"
        digest = reel_output.movie(folder, video, spec, movie)
        if spec["audio"] and reel_output.audio_hash(video) != reel_output.audio_hash(movie):
            raise ValueError("原片合成音频不一致")
        output.hardlink_to(movie)
        if progress:
            progress(1)
            return
        print(
            json.dumps(
                dict(
                    project=spec["id"],
                    sourceComposite=digest,
                    exposures=hits,
                    changedOutsideBeforeEncode=0,
                    frames=len(spec["pts"]),
                )
            )
        )


if __name__ == "__main__":
    cv.setNumThreads(1)
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("project", "video", "edits", "movie"):
        parser.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    if args.edits.stat().st_size > 1024**2:
        raise ValueError("编辑文件超过 1 MiB")
    export(args.project, args.video, json.loads(args.edits.read_bytes()), args.movie)
