"""Loopback workbench for short video observations. No changes to an open user project."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import secrets
import tempfile
import threading
import webbrowser
from collections import OrderedDict
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import cv2 as cv
from candidate import Review, controls, read
from foreground import WEIGHT
from media import MAX_FILE_BYTES
from pipeline import packed

from svm.editor_server import EDITOR_REQUEST_HEADER, EDITOR_REQUEST_VALUE, MotionEditorHandler
from svm.studio import Studio, StudioHandler

ROOT = Path(__file__).resolve().parent
ASSETS = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}


def open_studio(document):
    """Use a fresh session on its own ephemeral loopback port for each handoff."""

    class Handler(StudioHandler):
        session_lock = threading.Lock()
        studio = Studio()

    Handler.studio.action(dict(action="open", revision=Handler.studio.head, document=document))
    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    return http


class Workbench:
    def __init__(self, examples):
        self.examples = examples
        self.jobs = OrderedDict()
        self.studios = {}

    def analyze(self, path, start, count, model):
        result, images = read(path, start, count, model)
        key = secrets.token_hex(20)
        self.jobs[key] = Review(result)
        if len(self.jobs) > 8:
            self.jobs.popitem(last=False)
        return dict(**result, images=images, key=key)

    def action(self, route, payload):
        if not isinstance(payload, dict):
            raise ValueError("请求必须是对象。")
        if route == "/example":
            i = payload.get("index")
            if type(i) is not int or not 0 <= i < len(self.examples):
                raise ValueError("样本不可用")
            path, start, count, _ = self.examples[i]
            return self.analyze(path, start, count, payload.get("model") is not False)
        key = payload.get("key")
        if not isinstance(key, str) or key not in self.jobs:
            raise ValueError("候选已过期，请重新分析。")
        job = self.jobs[key]
        if route == "/preview":
            return job.preview(payload.get("edits"), include_motion=payload.get("motion", False))
        if route == "/accept":
            receipt = job.accept(payload.get("ticket"))
            receipt["document"] = packed(receipt["document"]).decode()
            return receipt
        if route == "/studio":
            result = job.accepted
            if not result or result["digest"] != payload.get("digest"):
                raise ValueError("请先接受当前预览。")
            handle = (key, result["revision"])
            if handle not in self.studios:
                if len(self.studios) >= 6:
                    raise ValueError("已开 6 个独立会话，请下载文件后用 Studio 打开。")
                self.studios[handle] = open_studio(result["document"])
            return dict(url=f"http://127.0.0.1:{self.studios[handle].server_port}/")
        raise ValueError("请求无效。")


def create_server(port=4197, examples=()):
    jobs = Workbench(examples)
    busy = threading.Lock()

    class Handler(MotionEditorHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(45)

        def do_GET(self):  # noqa: N802
            if not self._trusted_host():
                return
            if self.path == "/config":
                self._json(dict(examples=[r[3] for r in examples], model=WEIGHT.is_file()))
                return
            if self.path not in ASSETS:
                self.send_error(404)
                return
            name, mime = ASSETS[self.path]
            body = (ROOT / "web" / name).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime + ";charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; script-src 'self'; "
                "style-src 'self' 'unsafe-inline'; img-src data: blob:; media-src blob:; "
                "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def do_HEAD(self):  # noqa: N802
            self.send_error(405)

        def _source(self, parsed, length):
            if self.headers.get(EDITOR_REQUEST_HEADER) != EDITOR_REQUEST_VALUE or (
                self.headers.get("Origin") not in (None, "http://" + self.headers["Host"])
                or self.headers.get_content_type() != "application/octet-stream"
            ):
                raise PermissionError
            if not 0 < length <= MAX_FILE_BYTES:
                raise ValueError("请选择小于 512 MiB 的视频")
            opts = parse_qs(parsed.query)
            start = float(opts.get("start", ["0"])[0])
            count = int(opts.get("count", ["16"])[0])
            with tempfile.TemporaryDirectory(prefix="svm-candidate-") as directory:
                path = Path(directory, "clip.bin")
                with path.open("xb") as stream:
                    while length:
                        chunk = self.rfile.read(min(length, 1024 * 1024))
                        if not chunk:
                            raise ValueError("视频传输不完整")
                        stream.write(chunk)
                        length -= len(chunk)
                return jobs.analyze(path, start, count, opts.get("model") != ["0"])

        def do_POST(self):  # noqa: N802
            if not self._trusted_host():
                return
            if not busy.acquire(blocking=False):
                self._json({"error": "正在分析另一段视频，请稍后重试。"}, 409)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                parsed = urlsplit(self.path)
                if parsed.path == "/analyze":
                    reply = self._source(parsed, length)
                else:
                    if not self._trusted_mutation_request():
                        return
                    if not 0 < length < 100_000:
                        raise ValueError("参数大小超限。")
                    reply = jobs.action(parsed.path, json.loads(self.rfile.read(length)))
            except PermissionError:
                self._json({"error": "来源验证失败。"}, 403)
                return
            except (ValueError, TypeError, OverflowError, KeyError) as exc:
                self._json({"error": str(exc)[:220]}, 400)
                return
            except Exception:
                self._json({"error": "处理失败，未更改已有工程。请检查模型与解码环境。"}, 500)
                raise
            finally:
                busy.release()
            self._json(reply)

    http = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    return http


def export(args):
    if not args.output:
        raise ValueError("需要 --output 指定新的目录。")
    out = Path(args.output).resolve()
    if out.exists():
        raise FileExistsError(out)
    result, images = read(Path(args.video), args.start, args.count, not args.cv_only)
    review = Review(result)
    changes = controls(result["scene"])
    preview = review.preview(changes, include_motion=args.motion)
    payload = {
        "candidate.json": packed(result),
        "preview.svg": preview["svg"].encode(),
        "evidence.json": packed({**result["evidence"], "edits": changes, "useMotion": args.motion}),
    }
    if preview["animation"]:
        payload["motion.svg"] = preview["animation"].encode()

    payload["reference.png"] = base64.b64decode(images[0].split(",", 1)[1])
    revision = None
    if args.accept:
        if args.accept != preview["digest"]:
            raise ValueError("候选摘要不一致，拒绝接受。")
        reply = review.accept(preview["ticket"])
        payload["project.svm.json"] = packed(reply["document"])
        revision = reply["revision"]
    report = dict(
        classification=result["evidence"]["classification"],
        base=preview["base"],
        useMotion=args.motion,
        digest=preview["digest"],
        revision=revision,
        hashes={k: hashlib.sha256(v).hexdigest() for k, v in payload.items()},
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as stage:
        folder = Path(stage, "complete")
        folder.mkdir()
        for key, value in payload.items():
            (folder / key).write_bytes(value)
        (folder / "report.json").write_bytes(packed(report))
        if out.exists():
            raise FileExistsError(out)
        folder.rename(out)
    print(json.dumps(report, indent=2))


def main():
    cv.setNumThreads(1)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video")
    parser.add_argument("--output")
    parser.add_argument("--start", type=float, default=0)
    parser.add_argument("--count", type=int, default=16)
    parser.add_argument(
        "--accept", help="exact digest of a previously reviewed standalone proposal"
    )
    parser.add_argument(
        "--motion", action="store_true", help="include measured poses in the Studio proposal"
    )
    parser.add_argument("--cv-only", action="store_true")
    parser.add_argument("--port", type=int, default=4197)
    parser.add_argument("--open", action="store_true")
    parser.add_argument(
        "--example", action="append", nargs=4, metavar=("PATH", "SECONDS", "COUNT", "LABEL")
    )
    args = parser.parse_args()
    if args.video:
        return export(args)
    if args.output or args.accept or args.cv_only or args.motion:
        parser.error("需要 --video")
    examples = [
        (Path(path).resolve(), float(start), int(n), title)
        for path, start, n, title in args.example or []
    ]
    if not examples:
        demo = ROOT.parents[1] / "demo" / "002-style-rhythm" / "demo.mp4"
        if demo.is_file():
            examples.append((demo, 0.65, 16, "双人图形"))
    http = create_server(args.port, examples)
    url = f"http://127.0.0.1:{http.server_port}/"
    print(url, flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        http.serve_forever()
    finally:
        http.server_close()


if __name__ == "__main__":
    main()
