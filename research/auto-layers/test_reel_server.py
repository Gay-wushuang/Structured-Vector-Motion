"""Loopback HTTP integration tests with tiny fixtures and an injected renderer."""

import gzip
import http.client
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import reel_server

HEADERS = {"Content-Type": "application/json; charset=utf-8", "X-SVM-Editor-Request": "1"}


class ReelServerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        root = base / "reel"
        (root / "frames").mkdir(parents=True)
        self.root = root
        source = base / "private.mp4"
        source.write_bytes(b"0123456789")
        for filename in ("reel.json", "vector.mp4", "comparison.mp4", "project.zip", "private.txt"):
            (root / filename).write_bytes(filename.encode())
        (root / "frames/0.json.gz").write_bytes(gzip.compress(b'{"frame":0}'))
        web = base / "web"
        web.mkdir()
        for name in ("index.html", "app.js", "style.css"):
            (web / name).write_bytes(name.encode())
        self.wait = threading.Event()
        self.started = threading.Event()
        self.outputs = []

        def export(record, output, progress):
            self.outputs.append((record, output))
            with output.open("xb") as f:
                f.write(b"first")
            progress(0.5)
            progress(0.3)
            progress(float("nan"))
            self.started.set()
            if not self.wait.wait(5) or record.get("fail"):
                raise RuntimeError("private path")
            output.write_bytes(b"complete")
            progress(1.0)

        with patch.object(reel_server, "WEB", web):
            self.http = reel_server.create_server(0, root, source, export)
        self.addCleanup(self.http.server_close)
        thread = threading.Thread(target=self.http.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.http.shutdown)
        self.addCleanup(self.wait.set)

    def request(self, route, code=200, *, method="GET", headers=None, body=None):
        client = http.client.HTTPConnection("127.0.0.1", self.http.server_port, timeout=5)
        try:
            client.request(method, route, body=body, headers=headers or {})
            res = client.getresponse()
            payload = res.read()
            self.assertEqual(res.status, code, payload)
            if code >= 400:
                self.assertIn("error", json.loads(payload))
            return res.headers, payload
        finally:
            client.close()

    def submit(self, body=b"{}", code=202, headers=None):
        _, data = self.request(
            "/export",
            code,
            method="POST",
            headers=HEADERS if headers is None else headers,
            body=body,
        )
        return json.loads(data).get("job")

    def status(self, job, final=False):
        limit = time.monotonic() + 4
        while True:
            state = json.loads(self.request("/jobs/" + job)[1])
            if not final or state["state"] != "running":
                return state
            if time.monotonic() > limit:
                self.fail("export did not finish")
            time.sleep(0.01)

    def test_fixed_files_head_and_frame_compression(self):
        self.assertEqual(self.http.server_address[0], "127.0.0.1")
        headers, body = self.request("/")
        self.assertEqual(body, b"index.html")
        self.assertIn("style-src 'self' 'unsafe-inline'", headers["Content-Security-Policy"])
        self.assertIn("media-src 'self';", headers["Content-Security-Policy"])
        self.assertIn("script-src 'self';", headers["Content-Security-Policy"])
        self.assertEqual(headers["Cross-Origin-Resource-Policy"], "same-origin")
        for file in (
            "app.js",
            "style.css",
            "vector.mp4",
            "comparison.mp4",
            "reel.json",
            "project.zip",
        ):
            self.assertEqual(self.request("/" + file)[1], file.encode())
        headers, body = self.request("/frames/0.json?cache=1")
        self.assertEqual(headers["Content-Encoding"], "gzip")
        self.assertEqual(json.loads(gzip.decompress(body)), {"frame": 0})
        headers, body = self.request("/source.mp4", method="HEAD")
        self.assertEqual((headers["Content-Length"], body), ("10", b""))

    def test_range_requests_and_rejections(self):
        for spec, slice_, expected in (
            ("1-4", "1-4", b"1234"),
            ("6-", "6-9", b"6789"),
            ("-3", "7-9", b"789"),
            ("8-90", "8-9", b"89"),
        ):
            headers, body = self.request("/source.mp4", 206, headers={"Range": "bytes=" + spec})
            self.assertEqual(headers["Content-Range"], "bytes " + slice_ + "/10")
            self.assertEqual(body, expected)
        for spec in ("10-", "-0", "-", "7-3", "0-1,4-5", "junk"):
            headers, _ = self.request("/source.mp4", 416, headers={"Range": "bytes=" + spec})
            self.assertEqual(headers["Content-Range"], "bytes */10")

    def test_routes_are_allowlisted_and_host_is_exact(self):
        for route in (
            "/private.txt",
            "/frames/../private.txt",
            "/frames/%2e%2e/0.json",
            "/frames/00.json",
            "/frames/0.json.gz",
            "/frames/1.json",
            "/jobs/no",
            "/exports/" + "0" * 32 + ".mp4",
            "/reel.json/..",
            "/../private.mp4",
        ):
            self.request(route, 404)
        self.request("/source.mp4", 501, method="PUT")
        self.request("/source.mp4", 403, headers={"Host": "localhost"})
        self.request("/source.mp4", 403, headers={"Origin": "https://other.example"})

    def test_post_requires_authorized_bounded_json(self):
        self.submit(headers={}, code=403)
        self.submit(headers={**HEADERS, "Origin": "https://other.example"}, code=403)
        self.submit(headers={**HEADERS, "Content-Type": "text/plain"}, code=415)
        self.submit(
            headers={**HEADERS, "Content-Length": str(reel_server.MAX_EDITS_BYTES + 1)}, code=413
        )
        for invalid in (
            b"[]",
            b'{"outputPath":"private.mp4"}',
            b'{"value":NaN}',
            b'{"value":1e900}',
            b"{",
            b"\xff",
        ):
            self.submit(body=invalid, code=400)
        self.assertFalse(self.outputs)

    def test_exclusive_export_and_publish(self):
        token = self.submit(b'{"edits":[1]}')
        self.assertTrue(self.started.wait(2))
        self.assertEqual(self.status(token), {"state": "running", "progress": 0.5})
        self.submit(code=409)
        self.request("/exports/" + token + ".mp4", 404)
        self.wait.set()
        result = self.status(token, True)
        self.assertEqual(result["state"], "done")
        self.assertEqual(result["progress"], 1)
        self.assertEqual(self.request(result["url"])[1], b"complete")
        self.assertEqual(self.request(result["url"], 206, headers={"Range": "bytes=1-2"})[1], b"om")
        self.assertEqual(self.outputs[0][0], {"edits": [1]})
        second = self.submit()
        self.assertNotEqual(token, second)
        self.assertEqual(self.status(second, True)["state"], "done")
        self.assertNotEqual(self.outputs[0][1], self.outputs[1][1])
        self.assertEqual(self.request(result["url"])[1], b"complete")

    def test_existing_result_remains_private_and_intact(self):
        self.wait.set()
        token = "5" * 32
        target = self.root.parent / "reel-exports" / (token + ".mp4")
        target.parent.mkdir()
        target.write_bytes(b"earlier")
        with patch.object(reel_server.secrets, "token_hex", return_value=token):
            self.assertEqual(self.submit(), token)
        self.assertEqual(self.status(token, True)["state"], "error")
        self.assertEqual(target.read_bytes(), b"earlier")
        self.request("/exports/" + token + ".mp4", 404)

    def test_failed_export_cleans_staging_and_never_exposes_result(self):
        self.wait.set()
        token = self.submit(b'{"fail":true}')
        state = self.status(token, True)
        self.assertEqual(state["state"], "error")
        self.assertNotIn("private", state["error"])
        self.assertNotIn("url", state)
        self.request("/exports/" + token + ".mp4", 404)
        self.assertFalse(self.outputs[0][1].exists())
        self.assertEqual(list((self.root.parent / "reel-exports").iterdir()), [])
        with patch.object(reel_server, "MAX_JOBS", 1):
            self.submit(code=429)
        self.assertEqual(self.status(self.submit(), True)["state"], "done")


if __name__ == "__main__":
    unittest.main()
