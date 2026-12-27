"""Build, replay and edit a local, frame-indexed vector research project."""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
import time
import webbrowser
from pathlib import Path

import cv2 as cv
import reel_build
import reel_media
import reel_output
import reel_palette
import reel_render
import reel_server


def _reserve(spec: dict, folder: Path, *, building: bool) -> None:
    raw = spec["sourceWidth"] * spec["sourceHeight"] * 3
    if building:
        raw += spec["width"] * spec["height"] * 3 + 2_000_000
    if shutil.disk_usage(folder).free < raw * len(spec["pts"]) + 768 * 1024**2:
        raise ValueError("可用磁盘不足以暂存整段画面，请更换输出位置。")


def build(video: Path, target: Path, workers: int, title: str) -> None:
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    spec = reel_media.probe(video)
    target.parent.mkdir(parents=True, exist_ok=True)
    _reserve(spec, target.parent, building=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".reel-") as name:
        base = Path(name)
        source, root, rasters = base / "input", base / "draft", base / "png"
        print(f"Decoding {len(spec['pts'])} frames and checking timestamps", flush=True)
        spec["shots"] = reel_media.extract(video, spec, source)
        spec["title"] = title
        reel_palette.prepare(source, spec["shots"])
        result = reel_build.generate(spec, source, root, rasters, workers)
        reel_output.publish_files(root, rasters, video, result)
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
        root.rename(target)


def edit_export(root: Path, video: Path, spec: dict, workers: int):
    def export(record: dict, output: Path, progress) -> None:
        edits = reel_render.validate(record, spec)
        if output.exists() or output.is_symlink():
            raise FileExistsError(output)
        reel_output.check_source(video, spec)
        output.parent.mkdir(parents=True, exist_ok=True)
        _reserve(spec, output.parent, building=False)
        with tempfile.TemporaryDirectory(dir=output.parent, prefix=".export-") as name:
            stage = Path(name)
            movie = stage / "render.mp4"
            reel_build.render(
                spec, root, stage / "png", edits, workers, lambda p: progress(0.9 * p)
            )
            reel_output.movie(stage / "png", video, spec, movie)
            output.hardlink_to(movie)
        progress(1)

    return export


def web_export(
    root: Path, video: Path, spec: dict, vector: reel_server.Exporter
) -> reel_server.Exporter:
    """Keep the source compositor opt-in and outside the path-only render API."""

    def dispatch(request: dict, output: Path, progress) -> None:
        if "composite" not in request:
            vector(request, output, progress)
            return
        if (
            set(request) != {"composite"}
            or spec.get("garment", {}).get("profile") != "power-visible-fabric/1"
        ):
            raise ValueError("该工程不支持上衣原片合成")
        import wardrobe_source

        record = request["composite"]
        reel_render.validate(record, spec)
        wardrobe_source.export(root, video, record, output, progress)

    return dispatch


def main() -> None:
    cv.setNumThreads(1)
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--video", type=Path)
    inputs.add_argument("--pick", action="store_true", help="Choose a local video on the desktop")
    parser.add_argument("--project", type=Path, help="Open an existing, unpacked research project")
    parser.add_argument("--output", type=Path, help="Create a new project directory")
    parser.add_argument("--title", default="逐帧矢量工程")
    parser.add_argument("--workers", type=int, default=5, choices=range(1, 9))
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--edits", type=Path)
    parser.add_argument("--movie", type=Path)
    args = parser.parse_args()
    if (args.project and args.output) or bool(args.edits) != bool(args.movie):
        parser.error("--output 与 --project 互斥，--movie 与 --edits 必须配对使用")
    if args.pick:
        from tkinter import Tk, filedialog

        window = Tk()
        window.withdraw()
        try:
            name = filedialog.askopenfilename(
                title="SVM · 导入视频", filetypes=[("H.264 MP4", "*.mp4")]
            )
        finally:
            window.destroy()
        if not name:
            return
        args.video = Path(name)
    video = args.video.absolute()
    if args.project:
        root = args.project.resolve(strict=True)
    else:
        root = (
            args.output or Path("build", "vector-reels", time.strftime("%Y%m%d-%H%M%S"))
        ).absolute()
        build(video, root, args.workers, args.title[:90])
    data = reel_build.read(root)
    print(root, flush=True)
    if args.edits or args.serve or args.open:
        reel_output.check_source(video, data)
        export = edit_export(root, video, data, args.workers)
        if args.edits:
            if args.edits.stat().st_size > 1024**2:
                raise ValueError("编辑文件超过 1 MiB")
            export(json.loads(args.edits.read_bytes()), args.movie.absolute(), lambda _: None)
        if args.serve or args.open:
            server = reel_server.create_server(
                args.port, root, video, web_export(root, video, data, export)
            )
            url = f"http://127.0.0.1:{server.server_port}/"
            if data.get("garment", {}).get("profile") == "power-visible-fabric/1":
                url += "?frame=211&layer=shirt"
            print(url, flush=True)
            if args.open:
                webbrowser.open(url)
            try:
                server.serve_forever()
            finally:
                server.server_close()


if __name__ == "__main__":
    main()
