"""Local, fully automatic inspection of short illustrated clips. Research outputs only."""

from __future__ import annotations

import argparse
import base64
import collections
import hashlib
import shutil
import tempfile
from pathlib import Path

import auto_anomaly as scan
import cv2 as cv
import ink_motion as ink
import media
import numpy as np
import reel_build as rb
import reel_media
import reel_output as ro
import reel_render as rr

MOVIES = ("control", "detection", "candidate", "changes", "balanced")
COLORS = {"repair": (143, 240, 90), "review": (69, 191, 255), "keep": (255, 182, 105)}
TEMPLATE = Path(__file__).with_name("inspect_review.html")


def _near(first, other):
    a, b, w, h = first["box"]
    x, y, u, v = other["box"]
    return abs(a + w / 2 - x - u / 2) < max(24, (w + u) / 2) and abs(b + h / 2 - y - v / 2) < max(
        24, (h + v) / 2
    )


def highlights(records: list[dict]) -> list[dict]:
    """Keep all edits. Bound duplicate markers for review without dropping raw logs."""
    picked = [e for e in records if e["action"] == "repair"]
    by_strength = sorted(records, key=lambda v: -v["score"])
    for action, kind, cap in [
        ("review", "bridge", 4),
        ("review", "gap", 2),
        ("review", "warp", 1),
        ("review", "artifact", 1),
        ("keep", "occlusion", 2),
        ("keep", None, 1),
    ]:
        n = 0
        for e in by_strength:
            if e["action"] != action or (kind and e["kind"] != kind):
                continue
            if kind is None and e["kind"] == "occlusion":
                continue
            if not any(_near(e, v) for v in picked):
                picked.append(e)
                n += 1
                if n >= cap:
                    break
    return picked


def _mark(image, items):
    out = image.copy()
    for event in items[::-1]:
        x, y, w, h = event["box"]
        p, q = (x, y), (x + w - 1, y + h - 1)
        cv.rectangle(out, p, q, (19, 16, 17), 4, cv.LINE_AA)
        cv.rectangle(out, p, q, COLORS[event["action"]], 2, cv.LINE_AA)
    return out


def _evidence(source, edited, items):
    # Embed original pixel pairs and magnified absolute difference for paused review.
    samples = []
    for e in items:
        if not e["pixels"]:
            continue
        x, y, w, h = e["box"]
        rect = np.s_[y : y + h, x : x + w]
        a, b = source[rect], edited[rect]
        delta = cv.convertScaleAbs(cv.absdiff(a, b), alpha=6)
        ok, buf = cv.imencode(".png", np.hstack([a, b, delta]))
        if not ok:
            raise ValueError("不能保存局部预览")
        samples.append(
            dict(frame=e["frame"], box=e["box"], png=base64.b64encode(buf).decode("ascii"))
        )
    return samples


def _read(folder: Path, i: int) -> np.ndarray:
    return np.load(folder / f"{i}.npy", mmap_mode="r", allow_pickle=False)


def _inspect(task):
    folder, base, i, lo, hi, level = task
    originals = {t: _read(folder, t) for t in range(max(lo, i - 8), min(hi, i + 8) + 1)}
    source = originals[i]
    result, records = scan.inspect_frame(originals, i)
    selected = highlights(records)
    overlay = _mark(source, selected)
    delta = cv.absdiff(result, source)
    changed = np.any(delta != 0, axis=2)
    if int(changed.sum()) != sum(e["pixels"] for e in selected):
        raise ValueError("改动与记录不一致")
    # A separate convenience version. No global filtering in the structural candidate.
    balanced = source
    if lo < i < hi:
        calm = ink.temporal(originals[i - 1], source, originals[i + 1])
        calm[changed] = result[changed]
        balanced, _ = ink.balance(calm, level)
    for name, frame in zip(
        MOVIES, (source, overlay, result, cv.convertScaleAbs(delta, alpha=6), balanced), strict=True
    ):
        rb._png(base / name, i, frame)
    yy, xx = np.where(changed)
    trace = dict(
        frame=i,
        records=records,
        selected=selected,
        pixels=len(yy),
        positions=np.column_stack((xx, yy)).tolist(),
        beforeBGR=source[changed].tolist(),
        afterBGR=result[changed].tolist(),
        preEncodeSHA256=hashlib.sha256(result).hexdigest(),
        boundaryOnly=min(i - lo, hi - i) < 3,
    )
    return trace, _evidence(source, result, selected)


def _sync(dest, spec):
    inputs = []
    for name in MOVIES[:4]:
        inputs.extend(reel_media.options(dest / (name + ".mp4")))
    movie = dest / "sync.mp4"
    media._run(
        [
            "ffmpeg",
            "-nostdin",
            "-n",
            "-v",
            "error",
            "-xerror",
            "-filter_complex_threads",
            "2",
            *inputs,
            "-filter_complex",
            "[0:v][1:v]hstack[top];[2:v][3:v]hstack[bottom];[top][bottom]vstack[out]",
            "-map",
            "[out]",
            "-map",
            "0:a:0?",
            "-c:v",
            "libx264",
            "-crf",
            "10",
            "-preset",
            "veryfast",
            "-threads",
            "6",
            "-colorspace",
            "bt709",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "copy",
            "-video_track_timescale",
            spec["timeBase"].split("/")[1],
            "-movflags",
            "+faststart",
            "-map_metadata",
            "-1",
            "-fs",
            str(media.MAX_FILE_BYTES),
            str(movie),
        ],
        4096,
        300,
    )
    raw, _ = media._run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=time_base,width,height:frame=pts",
            "-of",
            "json",
            *reel_media.options(movie),
        ],
        131072,
        45,
    )
    import json

    probe = json.loads(raw)
    stream = probe["streams"][0]
    if (
        stream["time_base"] != spec["timeBase"]
        or (stream["width"], stream["height"]) != (2 * spec["width"], 2 * spec["height"])
        or [v["pts"] for v in probe["frames"]] != spec["ptsTicks"]
    ):
        raise ValueError("同步视频时间表发生变化")
    return media._source(movie)[1]


def _publish(video, base, dest, spec, shots, results):
    frames = [t for t, _ in results]
    selected = [e for t in frames for e in t.pop("selected")]
    paired = [e for _, items in results for e in items]
    accepted = [e for e in selected if e["pixels"]]
    summary = dict(
        editedFrames=sum(bool(t["pixels"]) for t in frames),
        editedPixels=sum(t["pixels"] for t in frames),
        byKind=dict(collections.Counter(e["kind"] for e in accepted)),
        displayCounts=dict(collections.Counter(e["action"] for e in selected)),
        scanned=len(frames),
        rawCandidates=sum(len(t["records"]) for t in frames),
    )
    print(summary, flush=True)
    movies = {}
    for k in MOVIES:
        print("Encoding", k, flush=True)
        movies[k] = ro.movie(base / k, video, spec, dest / (k + ".mp4"))
    movies["comparison"] = ro.compare(dest / "candidate.mp4", video, spec, dest / "comparison.mp4")
    movies["sync"] = _sync(dest, spec)
    digest = ro.audio_hash(video) if spec["audio"] else None
    if digest and any(ro.audio_hash(dest / (k + ".mp4")) != digest for k in movies):
        raise ValueError("音频包有变化")
    ro.check_source(video, spec)
    view = dict(
        width=spec["width"],
        height=spec["height"],
        fps=spec["fps"],
        frames=len(frames),
        events=selected,
        pairs=paired,
    )
    (dest / "events.js").write_bytes(b"window.INSPECT=" + rr.pack(view) + b";\n")
    shutil.copyfile(TEMPLATE, dest / "index.html")
    log = dict(
        classification=rr.CLASSIFICATION,
        revision=None,
        source=spec,
        shots=shots,
        schema="svm-auto-inspection/1",
        guidance=None,
        renderer="auto_anomaly/1",
        radii=scan.RADII,
        opencv=cv.__version__,
        numpy=np.__version__,
        audioPacketHash=digest,
        summary=summary,
        movies=movies,
        frames=frames,
    )
    (dest / "experiment.json").write_bytes(rr.pack(log))


def build(video: Path, output: Path, workers: int = 5) -> None:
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
    if shutil.disk_usage(output.parent).free < 20 * n * w * h + 2 * 1024**3:
        raise ValueError("临时空间不足")
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".inspect-") as tmp:
        base = Path(tmp)
        dest = base / "final"
        dest.mkdir()
        for key in MOVIES:
            (base / key).mkdir()
        folder = base / "decoded"
        shots = reel_media.extract(video, spec, folder)
        q = [ink.sharpness(_read(folder, i)) for i in range(n)]
        tasks = []
        for shot in shots:
            lo, hi = shot["start"], shot["end"]
            for i in range(lo, hi + 1):
                level = float(np.percentile(q[max(lo, i - 4) : min(i + 5, hi + 1)], 88))
                tasks.append((folder, base, i, lo, hi, level))
        if [t[2] for t in tasks] != list(range(n)):
            raise ValueError("镜头时间轴不连续")

        def progress(p):
            if round(p * n) % 25 == 0 or p == 1:
                print(f"{round(p * n)}/{n}", flush=True)

        results = rb._map(_inspect, tasks, workers, progress)
        _publish(video, base, dest, spec, shots, results)
        if output.exists() or output.is_symlink():
            raise FileExistsError(output)
        dest.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=5)
    args = parser.parse_args()
    cv.setNumThreads(1)
    build(args.video, args.output, args.workers)
