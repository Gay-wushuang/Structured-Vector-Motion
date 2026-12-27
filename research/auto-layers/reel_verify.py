"""Bounded whole-video playback checks. No object-level geometry or semantic ground truth."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2 as cv
import numpy as np
import reel_build
import reel_media
import reel_output
import reel_render as rr


def verify(root: Path, source: Path) -> dict:
    spec = reel_build.read(root)
    reel_output.check_source(source, spec)
    movie = root / "vector.mp4"
    other = reel_media.probe(movie)
    if any(other[k] != spec[k] for k in other if k != "sourceSHA256"):
        raise ValueError("尺寸、时间戳或音频布局不一致")
    if spec["audio"] and reel_output.audio_hash(source) != reel_output.audio_hash(movie):
        raise ValueError("原片和矢量成片音频不匹配")
    errors = []
    flicker = []
    previous = ref_prev = out_prev = None
    originals = reel_media.decode_windows(source, spec)
    renders = reel_media.decode_windows(movie, other)
    for (start, a), (new_start, b) in zip(originals, renders, strict=True):
        if start != new_start:
            raise ValueError("解码窗口错位")
        for i, (ref, out) in enumerate(zip(a, b, strict=True), start):
            exposure = spec["frames"][i]
            scene = rr.load(root, i, exposure["sha256"])
            if (
                len(rr.svg(scene, spec["width"], spec["height"], i, [])) != exposure["svgBytes"]
                or {layer["id"]: len(layer["paths"]) for layer in scene["layers"]}
                != exposure["paints"]
            ):
                raise ValueError(f"第 {i + 1} 帧图层清单不一致")
            e = cv.subtract(out, ref, dtype=cv.CV_16S)
            record = dict(i=i, mae=float(np.abs(e).mean()))
            if previous is not None:
                delta = float(cv.absdiff(previous, e).mean())
                record["changeError"] = delta
                stationary = cv.inRange(cv.absdiff(ref, ref_prev), (0, 0, 0), (3, 3, 3))
                pixels = cv.countNonZero(stationary)
                if pixels > 0:
                    drift = float(np.mean(cv.mean(cv.absdiff(out, out_prev), mask=stationary)[:3]))
                    flicker.append((drift, pixels))
            errors.append(record)
            previous, ref_prev, out_prev = e, ref, out
    if len(errors) != len(spec["frames"]):
        raise ValueError("缺帧")
    diffs = [e["mae"] for e in errors]
    weights = sum(n for _, n in flicker)
    summary = dict(
        project=spec["id"],
        classification=rr.CLASSIFICATION,
        frames=len(errors),
        sourceSHA256=spec["sourceSHA256"],
        vectorSHA256=other["sourceSHA256"],
        audioCopyVerified=bool(spec["audio"]),
        workingCanvas=[spec["width"], spec["height"]],
        meanRGBMAE=float(np.mean(diffs)),
        p95RGBMAE=float(np.percentile(diffs, 95)),
        worst=int(np.argmax(diffs)),
        maxRGBMAE=max(diffs),
        meanChangeError=float(np.mean([e["changeError"] for e in errors[1:]])),
        stableAreaMeanChange=sum(d * n for d, n in flicker) / weights if weights else None,
    )
    return {"summary": summary, "samples": errors}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("project", "video", "output"):
        p.add_argument("--" + key, type=Path, required=True)
    args = p.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    result = verify(args.project, args.video)
    with args.output.open("xb") as f:
        f.write(rr.pack(result))
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
