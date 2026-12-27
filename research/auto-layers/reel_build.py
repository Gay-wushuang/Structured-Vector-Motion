"""Isolated CPU workers; every published exposure must have a vector source."""

from __future__ import annotations

import collections
import json
import time
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import cv2 as cv
import numpy as np
import reel_context
import reel_render as rr


def _init():
    cv.setNumThreads(1)


@lru_cache(maxsize=2)
def _palette(folder, shot):
    with np.load(folder / f"colors{shot}.npz", allow_pickle=False) as colors:
        return colors["palette"], colors["lut"]


def _png(folder: Path, i: int, image: np.ndarray) -> None:
    ok, blob = cv.imencode(".png", image, [cv.IMWRITE_PNG_COMPRESSION, 1])
    if not ok:
        raise ValueError("不能写入渲染帧")
    with (folder / f"{i}.png").open("xb") as f:
        f.write(blob)


def _trace(task):
    src, dest, rasters, i, k, sw, sh, plan = task
    frame = np.load(src / f"{i}.npy", allow_pickle=False)
    h, w = frame.shape[:2]
    drawing = reel_context.draw(src, i, frame, *_palette(src, k), plan)
    sha = rr.save(dest, i, drawing)
    # Read from the persisted paths so the movie is a replay of the editable project.
    raw = rr.load(dest, i, sha)
    xml = rr.svg(raw, w, h, i, [])
    out = rr.raster(xml, w, h, sw, sh)
    _png(rasters, i, out)
    scaled = cv.resize(out, (w, h), interpolation=cv.INTER_AREA)
    error = float(cv.absdiff(scaled, frame).mean())
    if not raw["layers"]:
        raise ValueError("缺少图层")
    return dict(
        sha256=sha,
        method=drawing["method"],
        tracks={layer["id"]: layer["track"] for layer in raw["layers"] if "track" in layer},
        **({"completion": drawing["completion"]} if "completion" in drawing else {}),
        paints={layer["id"]: len(layer["paths"]) for layer in raw["layers"]},
        svgBytes=len(xml),
        mae=round(error, 6),
    )


def _map(fn, tasks, workers, progress):
    n = len(tasks)
    with ProcessPoolExecutor(max_workers=workers, initializer=_init) as pool:
        results = []
        jobs = collections.deque()
        for t in tasks:
            jobs.append(pool.submit(fn, t))
            if len(jobs) >= workers * 3:
                results.append(jobs.popleft().result(timeout=180))
                progress(len(results) / n)
        while jobs:
            results.append(jobs.popleft().result(timeout=180))
            progress(len(results) / n)
    return results


def generate(spec, source, root, rasters, workers=6):
    (root / "frames").mkdir(parents=True)
    rasters.mkdir()
    plans = reel_context.prepare(source, root.parent / "observations", spec, workers)
    tasks = [
        (source, root, rasters, i, k, spec["sourceWidth"], spec["sourceHeight"], plans[i])
        for k, s in enumerate(spec["shots"])
        for i in range(s["start"], s["end"] + 1)
    ]
    if [t[3] for t in tasks] != list(range(len(spec["pts"]))):
        raise ValueError("片段不连续")
    start = time.monotonic()

    def status(p):
        n = round(p * len(tasks))
        if n % 25 == 0 or n == len(tasks):
            print(f"{n}/{len(tasks)}  {time.monotonic() - start:.1f} s", flush=True)

    items = _map(_trace, tasks, workers, status)
    data = {
        **spec,
        "schema": rr.SCHEMA,
        "classification": rr.CLASSIFICATION,
        "frames": items,
        "title": spec.get("title", "矢量序列"),
        "revision": None,
    }
    data["id"] = rr.digest(rr.pack(data))
    (root / "reel.json").write_bytes(rr.pack(data))
    return data


def _render(task):
    root, folder, i, info, w, h, sw, sh, edits = task
    drawing = rr.load(root, i, info["sha256"])
    membership = {k["id"]: k["track"] for k in drawing["layers"] if "track" in k}
    if membership != info.get("tracks", {}):
        raise ValueError("帧轨迹与工程索引不一致")
    xml = rr.svg(drawing, w, h, i, edits)
    _png(folder, i, rr.raster(xml, w, h, sw, sh))


def render(data, root, folder, edits, workers, progress):
    folder.mkdir()
    tasks = [
        (
            root,
            folder,
            i,
            f,
            data["width"],
            data["height"],
            data["sourceWidth"],
            data["sourceHeight"],
            [e for e in edits if e["start"] <= i <= e["end"]],
        )
        for i, f in enumerate(data["frames"])
    ]
    _map(_render, tasks, workers, progress)


def read(root: Path) -> dict:
    p = root / "reel.json"
    if p.stat().st_size > 8 * 1024**2:
        raise ValueError("工程清单超过限制")
    spec = json.loads(p.read_bytes())
    key = spec.pop("id")
    if (
        spec.get("schema") != rr.SCHEMA
        or spec.get("classification") != rr.CLASSIFICATION
        or spec.get("revision") is not None
        or key != rr.digest(rr.pack(spec))
        or len(spec["frames"]) != len(spec["pts"])
    ):
        raise ValueError("工程清单不一致")
    spec["id"] = key
    tracks = {}
    for info in spec["frames"]:
        for layer, track in info.get("tracks", {}).items():
            if (
                type(track) is not str
                or not rr.valid_track(track)
                or layer not in info["paints"]
                or tracks.setdefault(track, layer) != layer
            ):
                raise ValueError("轨迹与图层索引不符")
    return spec
