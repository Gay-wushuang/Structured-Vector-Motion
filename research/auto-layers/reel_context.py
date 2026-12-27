"""Collect small frame descriptors before tracing. No images enter the link records."""

from __future__ import annotations

from pathlib import Path

import cv2 as cv
import numpy as np
import reel_regions
import reel_render as rr


def image(source: Path, i: int) -> np.ndarray:
    return np.load(source / f"{i}.npy", mmap_mode="r", allow_pickle=False)


def scan(task) -> tuple:
    import reel_links
    import reel_trace

    source, cache, i = task
    frame = image(source, i)
    letters = reel_trace._title(frame)
    if letters:
        sha = rr.save(cache, i, dict(method="lettering", layers=letters))
        return reel_links.observe(frame, [], letters), [], sha
    regions = reel_regions.detect(frame)
    if regions:
        labels = np.zeros(frame.shape[:2], np.uint8)
        for n, (_, _, mask) in enumerate(regions, 1):
            labels[mask != 0] = n
        ok, data = cv.imencode(".png", labels, [cv.IMWRITE_PNG_COMPRESSION, 1])
        if not ok:
            raise ValueError("候选区域暂存失败")
        with (cache / f"{i}.png").open("xb") as f:
            f.write(data)
    return reel_links.observe(frame, regions), [k for k, _, _ in regions], None


def prepare(source: Path, cache: Path, spec: dict, workers: int) -> list:
    import reel_build
    import reel_links

    (cache / "frames").mkdir(parents=True)
    jobs = [(source, cache, i) for i in range(len(spec["pts"]))]
    print("Measuring object candidates", flush=True)
    observations, ids, letters = zip(
        *reel_build._map(scan, jobs, workers, lambda p: None), strict=True
    )
    links = reel_links.link(list(observations), spec["shots"])
    by_track = {}
    for i, mapping in enumerate(links):
        for key, track in mapping.items():
            by_track.setdefault((key, track), []).append(i)
    plans = []
    for i, linked in enumerate(links):
        neighbors = []
        role = next((k for k in ("runner", "sky", "phone", "fingers", "warm") if k in linked), None)
        if role:
            indices = by_track[role, linked[role]]
            spans = {
                "runner": (2, 7, 14),
                "sky": (1, 4, 9),
                "phone": (3, 10, 19, 27, 40, 65),
                "fingers": (3, 9, 19),
                "warm": (4, 16, 32),
            }
            choices = set()
            for offset in spans[role]:
                for sign in (-1, 1):
                    j = min(indices, key=lambda v: abs(v - i - sign * offset))
                    if j != i and abs(j - i) <= offset * 2 and abs(j - i - sign * offset) <= offset:
                        choices.add(j)
            neighbors = [(j, ids[j]) for j in sorted(choices, key=lambda n: (abs(n - i), n))]
        plans.append((cache, ids[i], letters[i], linked, neighbors))
    print(f"Linked {len(by_track)} candidate sequences", flush=True)
    return plans


def masks(cache: Path, i: int, names: list) -> dict:
    if not names:
        return {}
    labels = cv.imdecode(
        np.frombuffer((cache / f"{i}.png").read_bytes(), np.uint8), cv.IMREAD_GRAYSCALE
    )
    return {k: cv.compare(labels, n, cv.CMP_EQ) for n, k in enumerate(names, 1)}


def draw(
    source: Path, i: int, frame: np.ndarray, palette: np.ndarray, lut: np.ndarray, plan
) -> dict:
    import reel_trace

    cache, names, sha, linked, neighbors = plan
    if sha:
        drawing = rr.load(cache, i, sha)
    else:
        visible = masks(cache, i, names)
        regions = [(k, reel_regions.NAMES[k], v) for k, v in visible.items()]
        nearby = [(j - i, image(source, j), masks(cache, j, ids)) for j, ids in neighbors]
        drawing = reel_trace.paint_frame(frame, palette, lut, regions, nearby)
    for layer in drawing["layers"]:
        if layer["id"] in linked:
            layer["track"] = linked[layer["id"]]
    return drawing
