"""Local delivery of path-only SVG exposures, vector renders and their comparison."""

from __future__ import annotations

import collections
import zipfile
from fractions import Fraction
from pathlib import Path

import media
import numpy as np
import reel_media
import reel_render as rr


def check_source(source: Path, spec: dict) -> None:
    observed = reel_media.probe(source)
    if any(spec[k] != v for k, v in observed.items()):
        raise ValueError("工程与本地原片不一致")


def _encode(inputs, mapping, width, height, spec, dest, filtering):
    if dest.exists():
        raise FileExistsError(dest)
    timescale = Fraction(spec["timeBase"]).denominator
    media._run(
        [
            "ffmpeg",
            "-nostdin",
            "-n",
            "-loglevel",
            "error",
            "-xerror",
            "-filter_threads",
            "2",
            "-filter_complex_threads",
            "2",
            *inputs,
            *filtering,
            *mapping,
            "-c:v",
            "libx264",
            "-crf",
            "13",
            "-preset",
            "veryfast",
            "-threads",
            "6",
            "-pix_fmt",
            "yuv420p",
            "-colorspace",
            "bt709",
            "-fps_mode",
            "passthrough",
            "-video_track_timescale",
            str(timescale),
            "-c:a",
            "copy",
            "-map_metadata",
            "-1",
            "-map_chapters",
            "-1",
            "-movflags",
            "+faststart",
            "-fs",
            str(media.MAX_FILE_BYTES),
            "-f",
            "mp4",
            str(dest),
        ],
        4096,
        600,
    )
    actual = reel_media.probe(dest)
    if (
        (actual["sourceWidth"], actual["sourceHeight"]) != (width, height)
        or actual["ptsTicks"] != spec["ptsTicks"]
        or actual["timeBase"] != spec["timeBase"]
        or actual["audio"] != spec["audio"]
    ):
        raise ValueError("输出未保留帧时间映射、尺寸或音频流")
    return actual["sourceSHA256"]


def movie(sequence: Path, source: Path, spec: dict, dest: Path):
    """Video stream 0 comes exclusively from PNGs rasterized from the stored SVG paths."""
    check_source(source, spec)
    inputs = [
        "-framerate",
        spec["rate"],
        "-threads",
        "3",
        "-f",
        "image2",
        "-start_number",
        "0",
        "-i",
        str(sequence / "%d.png"),
    ]
    mapping = ["-map", "0:v:0"]
    if spec["audio"]:
        inputs += reel_media.options(source)
        mapping += ["-map", "1:a:0"]
    return _encode(
        inputs,
        mapping,
        spec["sourceWidth"],
        spec["sourceHeight"],
        spec,
        dest,
        ["-vf", "scale=iw:ih:out_color_matrix=bt709,format=yuv420p"],
    )


def compare(vector: Path, source: Path, spec: dict, dest: Path):
    sw, sh = spec["sourceWidth"], spec["sourceHeight"]
    w, h = sw // 4 * 2, sh // 4 * 2
    filt = (
        f"[0:v:0]scale={w}:{h}:flags=lanczos:out_color_matrix=bt709,format=yuv420p[a];"
        f"[1:v:0]scale={w}:{h}:flags=lanczos:out_color_matrix=bt709,format=yuv420p[b];"
        "[a][b]hstack=inputs=2[v]"
    )
    return _encode(
        reel_media.options(source) + reel_media.options(vector),
        ["-map", "[v]", "-map", "0:a:0?"],
        2 * w,
        h,
        spec,
        dest,
        ["-filter_complex", filt],
    )


def archive(root: Path, spec: dict) -> None:
    """Verify the content-addressed source of each frame before including it."""
    with zipfile.ZipFile(
        root / "svg.zip", "x", compression=zipfile.ZIP_DEFLATED, compresslevel=2
    ) as target:
        target.writestr(
            "timing.json",
            rr.pack(
                {
                    k: spec[k]
                    for k in [
                        "schema",
                        "classification",
                        "id",
                        "width",
                        "height",
                        "rate",
                        "timeBase",
                        "ptsTicks",
                        "shots",
                    ]
                }
            ),
        )
        for i, f in enumerate(spec["frames"]):
            frame = rr.load(root, i, f["sha256"])
            xml = rr.svg(frame, spec["width"], spec["height"], i, [])
            if len(xml) != f["svgBytes"]:
                raise ValueError("导出路径内容不符")
            target.writestr(f"svg/{i:04d}.svg", xml)
    with zipfile.ZipFile(root / "project.zip", "x") as out:
        for name in ("reel.json", "vector.mp4", "comparison.mp4", "report.json"):
            out.write(root / name, name)
        for i in range(len(spec["pts"])):
            name = f"frames/{i}.json.gz"
            out.write(root / name, name)
        out.write(Path(__file__).with_name("REEL.md"), "REEL.md")
        if "garment" in spec:
            out.write(root / "shirt.json", "shirt.json")
    for name in ("project.zip", "svg.zip"):
        with zipfile.ZipFile(root / name) as z:
            if z.testzip() is not None:
                raise ValueError("压缩包校验失败")


def audio_hash(path: Path) -> str:
    data, _ = media._run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            *reel_media.options(path),
            "-map",
            "0:a:0",
            "-c",
            "copy",
            "-f",
            "hash",
            "-hash",
            "sha256",
            "pipe:1",
        ],
        128,
        45,
    )
    return data.decode().strip()


def publish_files(root: Path, rasters: Path, source: Path, spec: dict) -> None:
    vector = root / "vector.mp4"
    print("Encoding vector replay", flush=True)
    vector_hash = movie(rasters, source, spec, vector)
    print("Encoding comparison", flush=True)
    comparison = root / "comparison.mp4"
    compare_hash = compare(vector, source, spec, comparison)
    audio = None
    if spec["audio"]:
        audio = audio_hash(source)
        if not (audio_hash(vector) == audio_hash(comparison) == audio):
            raise ValueError("音频包摘要不一致")
    counts = collections.Counter()
    methods = collections.Counter()
    for item in spec["frames"]:
        counts.update(item["paints"].keys())
        methods.update([item["method"]])
    mae = [item["mae"] for item in spec["frames"]]
    stats = dict(
        classification=rr.CLASSIFICATION,
        revision=None,
        project=spec["id"],
        sourceSHA256=spec["sourceSHA256"],
        vectorSHA256=vector_hash,
        comparisonSHA256=compare_hash,
        copiedAudioPacketHash=audio,
        frames=len(mae),
        shots=len(spec["shots"]),
        methods=dict(methods),
        candidateTracks=len({t for f in spec["frames"] for t in f.get("tracks", {}).values()}),
        completionPixels={
            k: sum(f.get("completion", {}).get(k, 0) for f in spec["frames"])
            for k in ("observed", "estimated")
        },
        layerExposureCounts=dict(counts),
        referenceCanvas=[spec["width"], spec["height"]],
        movieSize=[spec["sourceWidth"], spec["sourceHeight"]],
        meanPreEncodeMAE=float(np.mean(mae)),
        p95PreEncodeMAE=float(np.percentile(mae, 95)),
        maxPreEncodeMAE=max(mae),
        worstFrame=int(np.argmax(mae)),
        layerCountRange=[
            min(len(f["paints"]) for f in spec["frames"]),
            max(len(f["paints"]) for f in spec["frames"]),
        ],
        totalPaints=sum(sum(f["paints"].values()) for f in spec["frames"]),
    )
    (root / "report.json").write_bytes(rr.pack(stats))
    print("Checking per-frame paths and writing archives", flush=True)
    archive(root, spec)
    print(stats, flush=True)
