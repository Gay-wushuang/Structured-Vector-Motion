"""Publish shot-local visual tracks, protected contacts and deformation previews."""

from __future__ import annotations

import argparse
import collections
import hashlib
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2 as cv
import ink_motion as ink
import inspect_video as iv
import numpy as np
import part_follow
import reel_build as rb
import reel_media
import reel_output as ro
import reel_render as rr
import run_tracks

TEMPLATE = Path(__file__).with_name("track_review.html")
MOVIES = iv.MOVIES


def _overlay(src, tracks, events, i):
    out = src.copy()
    occupied = []
    for t in tracks:
        obs = t["observations"][i]
        if obs is None:
            continue
        line = part_follow.project(np.array(obs["motion"]), np.array(t["outline"]))
        color = (240, 222, 116)
        cv.polylines(out, [np.rint(line).astype("i")], True, color, 1, cv.LINE_AA)
        x, y = np.rint(line.mean(0)).astype(int)
        if len(occupied) >= 14 or any(abs(x - u) < 58 and abs(y - v) < 28 for u, v in occupied):
            continue
        occupied.append((x, y))
        cv.rectangle(out, (x - 19, y - 11), (x + 19, y + 9), (31, 26, 22), -1)
        cv.putText(out, t["id"], (x - 15, y + 5), 0, 0.47, color, 1, cv.LINE_AA)
    # Mark only directly observed local events. An unmatched gap never
    # causes an extrapolated path or artificial held frame.
    for e in events:
        if i < e["start"] or i > e["end"]:
            continue
        box = e["box"]
        for t, x, y in e.get("path", []):
            if t == i:
                w, h = box[2:]
                box = x - w // 2, y - h // 2, w, h
                break
        else:
            if e["frame"] != i:
                continue
        x, y, w, h = box
        cv.rectangle(out, (x, y), (x + w - 1, y + h - 1), (23, 16, 20), 4, cv.LINE_AA)
        cv.rectangle(out, (x, y), (x + w - 1, y + h - 1), iv.COLORS[e["action"]], 2, cv.LINE_AA)
    return out


def _outputs(base, frames, out, i, lo, hi, q, tracks, events):
    source, result = frames[i], out[i]
    overlay = _overlay(source, tracks, events, i)
    delta = cv.absdiff(result, source)
    changed = np.any(delta != 0, axis=2)
    # Apply the optional presentation filters separately, protecting all
    # structural edits from temporal averaging.
    balanced = result
    if lo < i < hi:
        level = float(np.percentile(q[max(lo, i - 4) : min(i + 5, hi + 1)], 88))
        calm = ink.temporal(frames[i - 1], source, frames[i + 1])
        calm[changed] = result[changed]
        balanced, _ = ink.balance(calm, level)
    for name, image in zip(
        MOVIES, (source, overlay, result, cv.convertScaleAbs(delta, alpha=6), balanced), strict=True
    ):
        rb._png(base / name, i, image)
    yy, xx = np.where(changed)
    # A sparse patch replays the exact edits without codec changes.
    if len(yy):
        path = base / "final" / "patches" / f"{i:04}.npz"
        np.savez_compressed(
            path,
            xy=np.column_stack((xx, yy)).astype(np.uint16),
            before=source[changed],
            after=result[changed],
        )
    proof = iv._evidence(source, result, [e for e in events if e["frame"] == i])
    return dict(frame=i, pixels=len(yy), preEncodeSHA256=hashlib.sha256(result).hexdigest()), proof


def _analyze(frames, shots, workers, *, memory=False):
    if memory:
        from memory_scan import process
    else:
        process = run_tracks.process
    transformed = []
    all_tracks = []
    all_events = []
    for k, shot in enumerate(shots, 1):
        start, end = shot["start"], shot["end"]
        if start != len(transformed):
            raise ValueError("镜头时间表不连续")
        out, tracks, events = process(frames[start : end + 1], workers)
        transformed.extend(out)
        prefix = f"S{k}." if len(shots) > 1 else ""
        for t in tracks:
            t["id"] = prefix + t["id"]
            t["shot"] = k
            if t.get("memory"):
                info = t["memory"]
                info["anchors"] = [i + start for i in info["anchors"]]
                info["early"] += start
                info["late"] += start
            for key in ["observations", "boxes"]:
                t[key] = [None] * start + t[key] + [None] * (len(frames) - 1 - end)
        for e in events:
            if e["track"]:
                e["track"] = prefix + e["track"]
            for key in ["start", "end", "frame"]:
                e[key] += start
            e["donors"] = [n + start for n in e["donors"]]
            for row in e.get("path", []):
                row[0] += start
        all_events.extend(events)
        all_tracks.extend(tracks)
    if len(transformed) != len(frames):
        raise ValueError("输出时间表不完整")
    return transformed, all_tracks, all_events


def _publish(video, base, dest, spec, shots, results, tracks, events, *, memory=False):
    frames = [t for t, _ in results]
    paired = [e for _, items in results for e in items]
    summary = dict(
        editedFrames=sum(bool(t["pixels"]) for t in frames),
        editedPixels=sum(t["pixels"] for t in frames),
        byKind=dict(collections.Counter(e["kind"] + "." + e["action"] for e in events)),
        tracks=len(tracks),
        scanned=len(frames),
    )
    if summary["editedPixels"] != sum(e["pixels"] for e in events):
        raise ValueError("修补像素与区间不一致")
    print(summary, flush=True)
    movies = {}
    for k in MOVIES:
        print("Encoding", k, flush=True)
        movies[k] = ro.movie(base / k, video, spec, dest / (k + ".mp4"))
    movies["comparison"] = ro.compare(dest / "candidate.mp4", video, spec, dest / "comparison.mp4")
    movies["sync"] = iv._sync(dest, spec)
    digest = ro.audio_hash(video) if spec["audio"] else None
    if digest and any(ro.audio_hash(dest / (k + ".mp4")) != digest for k in movies):
        raise ValueError("音频包有变化")
    ro.check_source(video, spec)
    keys = ("id", "points", "boxes", "memory") if memory else ("id", "points", "boxes")
    view = dict(
        width=spec["width"],
        height=spec["height"],
        fps=spec["fps"],
        frames=len(frames),
        events=events,
        tracks=[{k: v[k] for k in keys} for v in tracks],
        pairs=paired,
    )
    (dest / "tracks.js").write_bytes(b"window.TRACKS=" + rr.pack(view) + b";\n")
    shutil.copyfile(
        TEMPLATE.with_name("memory_review.html") if memory else TEMPLATE, dest / "index.html"
    )
    log = dict(
        classification=rr.CLASSIFICATION,
        revision=None,
        source=spec,
        shots=shots,
        schema="svm-part-inspection/1",
        guidance=None,
        renderer="structure-memory/1" if memory else "part-follow/1",
        tracks=tracks,
        events=events,
        opencv=cv.__version__,
        numpy=np.__version__,
        audioPacketHash=digest,
        summary=summary,
        movies=movies,
        frames=frames,
    )
    (dest / "experiment.json").write_bytes(rr.pack(log))


def build(video: Path, output: Path, workers: int = 5, *, memory: bool = False) -> None:
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    spec = reel_media.probe(video)
    w, h = spec["width"], spec["height"]
    n = len(spec["pts"])
    if (
        not 7 <= n <= 240
        or min(w, h) < 96
        or (w, h) != (spec["sourceWidth"], spec["sourceHeight"])
        or not 1 <= workers <= 8
        or not spec["timeBase"].startswith("1/")
    ):
        raise ValueError("需要 7–240 帧，原尺寸长边不超过 1280，短边至少 96。")
    output.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(output.parent).free < 28 * n * w * h + 2 * 1024**3:
        raise ValueError("临时空间不足")
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".tracks-") as tmp:
        base = Path(tmp)
        dest = base / "final"
        dest.mkdir()
        for key in MOVIES:
            (base / key).mkdir()
        folder = base / "decoded"
        shots = reel_media.extract(video, spec, folder)
        (dest / "patches").mkdir()
        # Avoid mapping staging files. Even a failed worker's traceback can
        # hold a view open and prevent Windows from cleaning the directory.
        frames = [np.load(folder / f"{i}.npy", allow_pickle=False) for i in range(n)]
        print("Tracking", len(frames), "frames", flush=True)
        out, tracks, events = _analyze(frames, shots, workers, memory=memory)
        q = [ink.sharpness(f) for f in frames]
        spans = [
            (shot["start"], shot["end"])
            for shot in shots
            for i in range(shot["start"], shot["end"] + 1)
        ]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(
                pool.map(
                    lambda i: _outputs(base, frames, out, i, *spans[i], q, tracks, events), range(n)
                )
            )
        _publish(video, base, dest, spec, shots, results, tracks, events, memory=memory)
        if output.exists() or output.is_symlink():
            raise FileExistsError(output)
        dest.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=5)
    parser.add_argument(
        "--memory", action="store_true", help="自动建立分镜结构参考，检查连续多帧的缺失、短接和扭曲"
    )
    args = parser.parse_args()
    cv.setNumThreads(1)
    build(args.video, args.output, args.workers, memory=args.memory)
