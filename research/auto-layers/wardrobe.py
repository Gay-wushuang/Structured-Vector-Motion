"""Attach a reversible, source-bound garment adjustment to an existing reel.

This is an authored shot association for one clip. All masks are visible-only
and traced from decoded exposures. There is no identity promotion or inpainting.
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path

import cv2 as cv
import media
import numpy as np
import reel_build
import reel_media
import reel_output
import reel_render as rr
import reel_trace
import sample_binding
import wardrobe_near
import wardrobe_sky
import wardrobe_stadium

TRACK = "t9001"
SWATCH = "#10C7BC"


def check_profile(spec: dict) -> None:
    sample_binding.require_source("wardrobe", spec["sourceSHA256"])
    if (
        (spec["width"], spec["height"]) != (1280, 720)
        or len(spec["frames"]) != 1171
        or "garment" in spec
        or any(
            "shirt" in f["paints"] or TRACK in f.get("tracks", {}).values() for f in spec["frames"]
        )
    ):
        raise ValueError("上衣样片标记仅适用于指定原片及未附加上衣的工程")


def visible(frame: np.ndarray, i: int) -> np.ndarray:
    if frame.shape != (720, 1280, 3) or frame.dtype != np.uint8:
        raise ValueError("上衣分析需要 1280 × 720 BGR8 画面")
    if 392 <= i <= 643:
        return wardrobe_stadium.mask(frame, i)
    if 645 <= i <= 780:
        return wardrobe_sky.mask(frame, i)
    return wardrobe_near.mask(frame, i)


def _light(i: int, gray: int) -> int:
    # Retain the moving light across the close-up. Reflect the flash envelope
    # on the wide shots, where even white fabric must take the chosen hue.
    if i <= 390:
        return int(np.interp(gray, (100, 138, 160, 210, 255), (172, 217, 244, 357, 428)))
    stops = (
        (394, 478),
        (395, 443),
        (396, 343),
        (401, 278),
        (417, 246),
        (519, 246),
        (520, 327),
        (530, 436),
        (532, 347),
        (536, 257),
        (624, 257),
        (630, 295),
        (634, 474),
        (645, 485),
        (649, 428),
        (654, 315),
        (658, 255),
    )
    t, light = zip(*stops, strict=True)
    return round(np.interp(i, t, light))


def layer(frame: np.ndarray, i: int) -> dict | None:
    region = visible(frame, i)
    x, y, w, h = cv.boundingRect(region)
    if not w:
        return None
    # Quantize only broad shading. Small silhouettes use a single fill to
    # avoid painting compression noise as animated texture.
    colors = []
    field = np.zeros(region.shape, np.uint8)
    crop = frame[y : y + h, x : x + w]
    inside = region[y : y + h, x : x + w] > 0
    gray = cv.medianBlur(cv.cvtColor(crop, cv.COLOR_BGR2GRAY), 5)
    zones = (
        np.searchsorted([130, 146, 162, 178, 194, 210], gray) if i <= 390 else np.zeros_like(gray)
    )
    for k in np.unique(zones[inside]):
        area = (zones == k) & inside
        field[y : y + h, x : x + w][area] = len(colors)
        colors.append(np.median(crop[area], axis=0).astype(np.uint8))
    layers = reel_trace._paint(field, np.array(colors), region, "shirt", "跑者上衣")
    if not layers:
        return None
    cloth = layers[0]
    cloth.update(track=TRACK, effect="fabric")
    for path in cloth["paths"]:
        r, g, b = bytes.fromhex(path["color"][1:])
        path["light"] = _light(i, (299 * r + 587 * g + 114 * b + 500) // 1000)
    return cloth


def swatch(spec: dict, color: str) -> dict:
    hits = [i for i, f in enumerate(spec["frames"]) if f.get("tracks", {}).get("shirt") == TRACK]
    if len(hits) < 2:
        raise ValueError("未建立有效上衣轨迹")
    edit = dict(
        id="shirt",
        track=TRACK,
        start=hits[0],
        end=hits[-1],
        x=0,
        y=0,
        visible=True,
        opacity=1,
        color=None,
        tint=color,
    )
    record = dict(schema=rr.EDIT_SCHEMA, project=spec["id"], edits=[edit])
    rr.validate(record, spec)
    return record


def _attach(project: Path, video: Path, root: Path, spec: dict) -> None:
    (root / "frames").mkdir(parents=True)
    parent = spec.pop("id")
    for start, frames in reel_media.decode_windows(video, spec):
        print(f"Shirt matte {start + 1}–{start + len(frames)}", flush=True)
        for i, frame in enumerate(frames, start):
            info = spec["frames"][i]
            drawing = rr.load(project, i, info["sha256"])
            addition = layer(frame, i)
            if addition:
                before = rr.svg(drawing, spec["width"], spec["height"], i, [])
                drawing["layers"].append(addition)
                if rr.svg(drawing, spec["width"], spec["height"], i, []) != before:
                    raise ValueError("未编辑的调整层改变了基础画面")
                info["paints"]["shirt"] = len(addition["paths"])
                info.setdefault("tracks", {})["shirt"] = TRACK
            info["sha256"] = rr.save(root, i, drawing)
    spec.update(
        title="跑者上衣",
        garment=dict(
            id="shirt",
            track=TRACK,
            profile="power-visible-fabric/1",
            parent=parent,
            association="authored-shot-guides",
            reprise=[980, 1059],
            swatch=SWATCH,
        ),
    )
    spec["id"] = rr.digest(rr.pack(spec))
    (root / "reel.json").write_bytes(rr.pack(spec))


def build(project: Path, video: Path, target: Path) -> None:
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    spec = reel_build.read(project)
    check_profile(spec)
    reel_output.check_source(video, spec)
    report = json.loads((project / "report.json").read_bytes())
    if report["project"] != spec["id"]:
        raise ValueError("基础预览报告与工程不匹配")
    target.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".fabric-") as name:
        root = Path(name) / "draft"
        _attach(project, video, root, spec)
        # No adjustment is active until a color is applied. Reuse only the
        # verified original previews. The colored movie is a separate export.
        for key in ("vector", "comparison"):
            filename = key + ".mp4"
            path = root / filename
            shutil.copyfile(project / filename, path)
            if media._source(path)[1] != report[key + "SHA256"]:
                raise ValueError("基础预览摘要不一致")
        info = spec["frames"]
        report.update(
            project=spec["id"],
            garment=spec["garment"],
            candidateTracks=len({t for f in info for t in f.get("tracks", {}).values()}),
            layerCountRange=[
                min(len(f["paints"]) for f in info),
                max(len(f["paints"]) for f in info),
            ],
            totalPaints=sum(sum(f["paints"].values()) for f in info),
        )
        report["layerExposureCounts"]["shirt"] = sum("shirt" in f["paints"] for f in info)
        (root / "report.json").write_bytes(rr.pack(report))
        (root / "shirt.json").write_bytes(rr.pack(swatch(spec, SWATCH)))
        reel_output.archive(root, spec)
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
        root.rename(target)
    print(spec["id"], report["layerExposureCounts"]["shirt"], flush=True)


if __name__ == "__main__":
    cv.setNumThreads(1)
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("project", "video", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    build(args.project, args.video, args.output)
