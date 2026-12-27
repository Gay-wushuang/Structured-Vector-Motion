"""Local read-only reel assets and a bounded, explicit MP4 export action."""

from __future__ import annotations

import json
import math
import os
import re
import secrets
import stat
import tempfile
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WEB = Path(__file__).resolve().parent / "reel_web"
MAX_EDITS_BYTES = 1024**2
MAX_JOBS = 16
Exporter = Callable[[dict, Path, Callable[[float], None]], None]


def _range(value: str, size: int) -> tuple[int, int]:
    """Inclusive endpoints. Multiple or malformed ranges are not supported."""
    match = re.fullmatch(r"bytes=([0-9]{0,20})-([0-9]{0,20})", value, re.I)
    if not match or size == 0:
        raise ValueError
    left, right = match.groups()
    if left:
        start = int(left)
        end = min(size - 1, int(right)) if right else size - 1
    elif right:
        start, end = max(0, size - int(right)), size - 1
    else:
        raise ValueError
    if start > end:
        raise ValueError
    return start, end


def _plain_file(file: Path):
    """Reject non-files and redirected children, including Windows junctions."""
    info = file.lstat()
    if not stat.S_ISREG(info.st_mode) or file.resolve(strict=True) != file:
        raise FileNotFoundError
    return info


class _Exports:
    def __init__(self, root: Path, exporter: Exporter):
        self.folder = root.with_name(root.name + "-exports")
        self.exporter = exporter
        self.jobs: dict[str, dict] = {}
        self.lock = threading.Lock()

    def submit(self, record: dict) -> tuple[int, dict]:
        with self.lock:
            if any(j["state"] == "running" for j in self.jobs.values()):
                return 409, {"error": "正在导出另一项任务。"}
            if len(self.jobs) >= MAX_JOBS:
                return 429, {"error": "本次会话已达到导出上限。"}
            token = secrets.token_hex(16)
            if token in self.jobs:
                return 503, {"error": "无法分配导出任务。"}
            self.jobs[token] = {"state": "running", "progress": 0.0}
            try:
                # Finish a started export cleanly on ordinary server shutdown.
                threading.Thread(target=self._run, args=(token, record), daemon=False).start()
            except RuntimeError:
                del self.jobs[token]
                return 503, {"error": "无法启动导出。"}
            return 202, {"job": token}

    def status(self, token: str) -> dict:
        with self.lock:
            return self.jobs.get(token, {}).copy()

    def _run(self, token: str, record: dict) -> None:
        def progress(value: float) -> None:
            if not math.isfinite(value):
                return
            with self.lock:
                job = self.jobs[token]
                if job["state"] == "running":
                    job["progress"] = min(0.999, max(job["progress"], float(value)))

        filename = token + ".mp4"
        try:
            self.folder.mkdir(exist_ok=True)
            if self.folder.resolve(strict=True) != self.folder:
                raise ValueError
            target = self.folder / filename
            with tempfile.TemporaryDirectory(dir=self.folder, prefix=".stage-") as directory:
                output = Path(directory) / filename
                self.exporter(record, output, progress)
                if _plain_file(output).st_size <= 0:
                    raise ValueError
                # Atomic publication with no replacement, even if a file already exists.
                target.hardlink_to(output)
            result = {"state": "done", "progress": 1.0, "url": "/exports/" + filename}
        except Exception:
            # Never return local paths, media tool stderr or an incomplete file.
            result = {
                "state": "error",
                "progress": 0.0,
                "error": "导出失败，请检查编辑参数及编码环境。",
            }
        with self.lock:
            self.jobs[token] = result


def _finite(value: str):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError
    return number


def create_server(port: int, root: Path, source: Path, exporter: Exporter) -> ThreadingHTTPServer:
    """Bind only numeric IPv4 loopback. Paths are selected by the launcher."""
    root = Path(root).resolve(strict=True)
    source = Path(source)
    source = source.parent.resolve(strict=True) / source.name
    if not root.is_dir():
        raise ValueError("工程目录不可用。")
    _plain_file(source)
    exports = _Exports(root, exporter)
    routes = {
        "/": (WEB / "index.html", "text/html; charset=utf-8"),
        "/app.js": (WEB / "app.js", "text/javascript; charset=utf-8"),
        "/style.css": (WEB / "style.css", "text/css; charset=utf-8"),
        "/reel.json": (root / "reel.json", "application/json"),
        "/source.mp4": (source, "video/mp4"),
        "/vector.mp4": (root / "vector.mp4", "video/mp4"),
        "/comparison.mp4": (root / "comparison.mp4", "video/mp4"),
        "/project.zip": (root / "project.zip", "application/zip"),
        "/svg.zip": (root / "svg.zip", "application/zip"),
    }

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(30)

        def log_message(self, *args):
            # Keep local job URLs and rejected requests out of logs.
            pass

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: blob:; media-src 'self'; connect-src 'self'; "
                "base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
            )
            super().end_headers()

        def _json(self, data, status=200, *, size=None):
            body = json.dumps(data, allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            if size is not None:
                self.send_header("Content-Range", f"bytes */{size}")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def send_error(self, code, message=None, explain=None):
            # The base implementation returns HTML and may reflect a supplied path.
            self._json({"error": "不支持的请求。"}, code)

        def _trusted(self):
            host = f"127.0.0.1:{self.server.server_port}"
            if self.headers.get_all("Host") != [host] or self.headers.get_all("Origin") not in (
                None,
                ["http://" + host],
            ):
                self._json({"error": "来源验证失败。"}, 403)
                return False
            return True

        def do_POST(self):  # noqa: N802
            if not self._trusted():
                return
            if self.path != "/export":
                self._json({"error": "未找到资源。"}, 404)
                return
            if self.headers.get_all("X-SVM-Editor-Request") != ["1"]:
                self._json({"error": "缺少编辑请求授权。"}, 403)
                return
            if (
                len(self.headers.get_all("Content-Type", [])) != 1
                or self.headers.get_content_type() != "application/json"
            ):
                self._json({"error": "只接受 JSON 编辑记录。"}, 415)
                return
            lengths = self.headers.get_all("Content-Length", [])
            if (
                "Transfer-Encoding" in self.headers
                or len(lengths) != 1
                or not re.fullmatch("[0-9]{1,12}", lengths[0])
            ):
                self._json({"error": "无效的请求长度。"}, 400)
                return
            length = int(lengths[0])
            if length > MAX_EDITS_BYTES:
                self._json({"error": "编辑记录过大。"}, 413)
                return
            try:
                raw = self.rfile.read(length)
                if len(raw) != length:
                    raise ValueError
                record = json.loads(
                    raw.decode("utf-8"), parse_constant=_finite, parse_float=_finite
                )
                if (
                    type(record) is not dict
                    or {"path", "output", "outputPath", "sourcePath", "directory"} & record.keys()
                ):
                    raise ValueError
            except (ValueError, RecursionError, TimeoutError):
                self._json({"error": "无效的 JSON 编辑记录。"}, 400)
                return
            status, response = exports.submit(record)
            self._json(response, status)

        def do_HEAD(self):  # noqa: N802
            self.do_GET()

        def do_GET(self):  # noqa: N802
            if not self._trusted():
                return
            route = self.path.partition("?")[0]
            item = routes.get(route)
            if job := re.fullmatch(r"/jobs/([a-f0-9]{32})", route):
                result = exports.status(job[1])
                if result:
                    self._json(result)
                    return
            if download := re.fullmatch(r"/exports/([a-f0-9]{32})\.mp4", route):
                if exports.status(download[1]).get("url") == route:
                    item = (exports.folder / (download[1] + ".mp4"), "video/mp4")
            if frame := re.fullmatch(r"/frames/(0|[1-9][0-9]{0,8})\.json", route):
                item = (root / "frames" / (frame[1] + ".json.gz"), "application/json")
            if item is not None:
                try:
                    self._send_file(*item)
                    return
                except (ConnectionError, TimeoutError):
                    return
                except (OSError, RuntimeError):
                    pass
            self._json({"error": "未找到资源。"}, 404)

        def _send_file(self, file: Path, mime: str):
            info = _plain_file(file)
            with file.open("rb") as stream:
                if not os.path.samestat(info, os.fstat(stream.fileno())):
                    raise FileNotFoundError
                size = info.st_size
                status = 200
                start, end = 0, size - 1
                seekable = mime in ("video/mp4", "application/zip")
                ranges = self.headers.get_all("Range", [])
                if seekable and ranges:
                    try:
                        start, end = _range(",".join(ranges), size)
                    except ValueError:
                        self._json({"error": "请求范围无效。"}, 416, size=size)
                        return
                    stream.seek(start)
                    status = 206
                remaining = end - start + 1
                self.send_response(status)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(remaining))
                if seekable:
                    self.send_header("Accept-Ranges", "bytes")
                if status == 206:
                    self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                if mime == "application/json" and file.suffix == ".gz":
                    self.send_header("Content-Encoding", "gzip")
                if file.parent == exports.folder or mime == "application/zip":
                    self.send_header("Content-Disposition", f'attachment; filename="{file.name}"')
                self.end_headers()
                if self.command == "HEAD":
                    return
                while remaining:
                    chunk = stream.read(min(remaining, 256 * 1024))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
