"""Non-destructive research preview for the supplied single illustrated shot."""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path

import cv2 as cv
import ink_contact
import ink_motion as ink
import media
import numpy as np
import reel
import reel_build as rb
import reel_media
import reel_output as ro
import reel_render as rr
import sample_binding


def validate(guides: dict, spec: dict) -> None:
    sample_binding.require_source("ink", spec["sourceSHA256"])
    if (
        guides.get("schema") != "svm-ink-guides/1"
        or guides.get("referenceFrame") != 0
        or spec["sourceSHA256"] != guides.get("sourceSHA256")
        or len(spec["pts"]) != 145
        or (spec["width"], spec["height"]) != (1280, 720)
    ):
        raise ValueError("此研究预设只适用于已核对的插画样片")
    regions = guides.get("surfaces", [])
    if len(regions) > 8:
        raise ValueError("过多刚性区域")
    seen = set()
    for area in regions:
        key = area["id"]
        if (
            not isinstance(key, str)
            or not key.isascii()
            or not key.isalpha()
            or key in seen
            or not 0 <= area["strength"] <= 1
            or not 3 <= len(area["polygon"]) <= 64
            or not all(
                type(x) is type(y) is int and 0 <= x < 1280 and 0 <= y < 720
                for x, y in area["polygon"]
            )
        ):
            raise ValueError("检查区域编号、轮廓和强度")
        seen.add(key)


def _frame(folder, i):
    return np.load(folder / f"{i}.npy", allow_pickle=False, mmap_mode="r")


def _prepare(first: np.ndarray, surfaces: list[dict]) -> list:
    plans = []
    for area in surfaces:
        poly = np.int32(area["polygon"])
        x, y, w, h = cv.boundingRect(poly)
        roi = np.s_[max(0, y - 36) : y + h + 36, max(0, x - 36) : x + w + 36]
        mask = np.zeros(first.shape[:2], np.uint8)
        cv.fillPoly(mask, [poly], 255)
        mask = mask[roi]
        ref = first[roi]
        gray = ink.gray(ref)
        points = cv.goodFeaturesToTrack(gray, 250, 0.003, 7, mask=mask)
        feather = cv.GaussianBlur(mask, (0, 0), 5)
        plans.append((area, roi, ref, gray, points, feather))
    return plans


def _tracking(task):
    folder, i, guides = task
    first = _frame(folder, 0)
    current = _frame(folder, i)
    results = {}
    for area, roi, _, gray, points, _ in _prepare(first, guides):
        move, obs = ink.observe(gray, ink.gray(current[roi]), points)
        obs["matrix"] = move.tolist() if move is not None else None
        obs["origin"] = [roi[1].start, roi[0].start]
        results[area["id"]] = obs
    return dict(index=i, quality=ink.sharpness(current), surfaces=results)


def _smooth(items: list[dict]) -> None:
    # A symmetric three-frame trajectory kernel never bridges rejected fits.
    for i, it in enumerate(items):
        for key, obs in it["surfaces"].items():
            mats = [item["surfaces"][key]["matrix"] for item in items[max(0, i - 1) : i + 2]]
            motion = obs["matrix"]
            if len(mats) == 3 and None not in mats:
                motion = np.average(mats, axis=0, weights=[1, 2, 1]).tolist()
            obs["motion"] = motion
            # A brief recovery between two failed observations must not pop.
            # Fade *out* on weak support without authoring a missing transform.
            coverage = obs.get("accepted", 0) / max(1, obs.get("points", 0))
            trust = float(np.clip((coverage - 0.34) / 0.20, 0, 1))
            for near in range(max(0, i - 4), min(len(items), i + 5)):
                if items[near]["surfaces"][key]["matrix"] is None:
                    trust = min(trust, max(0, abs(near - i) - 1) / 4)
            obs["trust"] = round(trust, 5)


def _render(task):
    folder, base, item, guides, last, target = task
    i = item["index"]
    frame = _frame(folder, i)
    calm = (
        ink.temporal(_frame(folder, i - 1), frame, _frame(folder, i + 1)) if 0 < i < last else frame
    )
    rb._png(base / "control", i, frame)
    rb._png(base / "temporal", i, calm)
    candidate = calm.copy()
    for area, roi, ref, _, _, mask in _prepare(_frame(folder, 0), guides):
        obs = item["surfaces"][area["id"]]
        if obs["motion"] is None or not i or not area["strength"] or not obs["trust"]:
            continue
        fitted, weight = ink.restore(
            ref, calm[roi], mask, np.float64(obs["motion"]), area["strength"] * obs["trust"]
        )
        part = candidate[roi]
        part[weight > 0] = fitted[weight > 0]
        obs["support"] = int(cv.countNonZero(weight))
    tuned, gain = ink.balance(candidate, target) if i else (candidate, 0.0)
    rb._png(base / "candidate", i, tuned)
    alt, item["contact"] = ink_contact.separate(ink.gray(_frame(folder, 0)), ink.gray(frame), tuned)
    rb._png(base / "separate", i, alt)
    item.update(
        temporalSharpness=ink.sharpness(calm),
        candidateSharpness=ink.sharpness(tuned),
        gain=gain,
        temporalMAE=float(cv.absdiff(frame, calm).mean()),
        candidateMAE=float(cv.absdiff(frame, tuned).mean()),
    )
    return item


def process(folder: Path, base: Path, guides: dict, workers: int, n: int) -> list:
    for name in ("control", "temporal", "candidate", "separate"):
        (base / name).mkdir()

    def report(p):
        if round(p * n) % 25 == 0 or p == 1:
            print(f"{round(p * n)}/{n}", flush=True)

    surfaces = guides["surfaces"]
    items = rb._map(_tracking, [(folder, i, surfaces) for i in range(n)], workers, report)
    _smooth(items)
    q = [item["quality"] for item in items]
    tasks = []
    for i, item in enumerate(items):
        # Use the sharp end of the local window, with no assumed frame phase.
        target = float(np.percentile(q[max(0, i - 4) : i + 5], 88))
        tasks.append((folder, base, item, surfaces, n - 1, target))
    return rb._map(_render, tasks, workers, report)


def make_review(root: Path, spec: dict) -> str:
    """Use one synchronized comparison stream so even slow seeking stays aligned."""
    inputs = []
    for name in ("control", "temporal", "candidate", "separate"):
        inputs.extend(reel_media.options(root / (name + ".mp4")))
    out = root / "sync.mp4"
    media._run(
        [
            "ffmpeg",
            "-hide_banner",
            "-v",
            "error",
            "-nostdin",
            "-n",
            *inputs,
            "-filter_complex",
            "[0:v][1:v]hstack[top];[2:v][3:v]hstack[bot];[top][bot]vstack[v]",
            "-map",
            "[v]",
            "-map",
            "0:a",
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
            "12288",
            "-movflags",
            "+faststart",
            "-map_metadata",
            "-1",
            "-fs",
            str(media.MAX_FILE_BYTES),
            str(out),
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
            *reel_media.options(out),
        ],
        65536,
        30,
    )
    probe = json.loads(raw)
    stream = probe["streams"][0]
    if (
        stream["time_base"] != spec["timeBase"]
        or (stream["width"], stream["height"]) != (2560, 1440)
        or [f["pts"] for f in probe["frames"]] != spec["ptsTicks"]
    ):
        raise ValueError("四路对照帧映射不一致")
    shutil.copyfile(Path(__file__).with_name("ink_review.html"), root / "index.html")
    return media._source(out)[1]


def render_video(
    video: Path, base: Path, dest: Path, spec: dict, guides: dict, observations: list
) -> None:
    movies = {}
    for key in ("control", "temporal", "candidate", "separate"):
        movies[key] = ro.movie(base / key, video, spec, dest / (key + ".mp4"))
    movies["comparison"] = ro.compare(dest / "candidate.mp4", video, spec, dest / "comparison.mp4")
    movies["sync"] = make_review(dest, spec)
    audio = ro.audio_hash(video) if spec["audio"] else None
    if audio and any(ro.audio_hash(dest / (key + ".mp4")) != audio for key in movies):
        raise ValueError("音频包发生变化")
    info = dict(
        classification=rr.CLASSIFICATION,
        revision=None,
        source=spec,
        profile=guides,
        renderer="ink-stability/1",
        opencv=cv.__version__,
        numpy=np.__version__,
        audioPacketHash=audio,
        movies=movies,
        frames=observations,
    )
    (dest / "experiment.json").write_bytes(rr.pack(info))


def build(video: Path, output: Path, guides: dict, workers: int) -> None:
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    spec = reel_media.probe(video)
    validate(guides, spec)
    output.parent.mkdir(parents=True, exist_ok=True)
    reel._reserve(spec, output.parent, building=True)
    if shutil.disk_usage(output.parent).free < 3 * 1024**3:
        raise ValueError("请预留 3 GiB 临时空间")
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".ink-") as name:
        base = Path(name)
        dest = base / "final"
        dest.mkdir()
        folder = base / "input"
        shots = reel_media.extract(video, spec, folder)
        if len(shots) != 1:
            raise ValueError("样片切镜检测结果变化，需复审")
        results = process(folder, base, guides, workers, len(spec["pts"]))
        render_video(video, base, dest, spec, guides, results)
        if output.exists() or output.is_symlink():
            raise FileExistsError(output)
        dest.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--guides", type=Path, default=sample_binding.PRIVATE / "ink.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=5, choices=range(1, 9))
    args = parser.parse_args()
    if not args.guides.is_file():
        parser.error("缺少本机引导文件。无需人工预设的检查请使用 track_video.py --memory")
    cv.setNumThreads(1)
    build(args.video, args.output, json.loads(args.guides.read_bytes()), args.workers)
