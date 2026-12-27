"""Deterministic low-cost media tests. All fixtures are local and ephemeral."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

import media
import numpy as np


class MediaSafety(unittest.TestCase):
    def test_invalid_parameters_and_dimensions(self):
        for args in (
            {"count": 0},
            {"count": 25},
            {"count": True},
            {"start": -1},
            {"start": float("nan")},
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                media.decode(Path("unused"), **args)
        for dims in ((9000, 128), (4096, 4096), (0, 0)):
            with self.subTest(dims=dims), self.assertRaises(ValueError):
                media._dimensions(*dims)
        for size in ((160, 120), (720, 1280), (1280, 720)):
            self.assertEqual(media._dimensions(*size), size)
        self.assertEqual(media._dimensions(2160, 3840), (720, 1280))
        self.assertEqual(media._dimensions(1200, 1200), (960, 960))

    def test_rejects_playlists_and_empty_files_without_opening_any_locator(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.mp4"
            for data in (b"", b"#EXTM3U\n#EXTINF:4\nother.ts\n", b"file 'target.mp4'\n"):
                path.write_bytes(data)
                with self.assertRaises(ValueError):
                    media.decode(path)

    def test_both_pipes_and_timeout_are_bounded(self):
        python = [sys.executable, "-B", "-c"]
        for pipe in ("stdout", "stderr"):
            cmd = [*python, f"import sys;sys.{pipe}.buffer.write(b'x'*400000)"]
            with self.subTest(pipe=pipe), self.assertRaisesRegex(ValueError, "预算"):
                media._run(cmd, 100, 5)
        with self.assertRaisesRegex(ValueError, "超时"):
            media._run([*python, "import time;time.sleep(5)"], 100, 0.2)

    def test_rejects_unpaired_or_bad_pts(self):
        base = b"[Parsed_showinfo_2 @ 000ff] config in time_base: 1/90000, frame_rate: 30/1\n"
        rows = b"[Parsed_showinfo_2 @ 000ff] n: 0 pts:42 pts_time:0\n"
        for data in (
            rows,
            base + rows,
            base + rows * 2,
            base + rows + rows.replace(b"n: 0", b"n: 1"),
        ):
            with self.assertRaises(ValueError):
                media._ticks(bytearray(data), Fraction(1, 90000), 2)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg not installed")
class MediaDecode(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def make(self, extension, codec, size="160x96", n=6, extra=()):
        path = self.root / ("clip." + extension)
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"testsrc2=size={size}:rate=10",
                "-frames:v",
                str(n),
                "-threads",
                "1",
                "-c:v",
                codec,
                *extra,
                str(path),
            ],
            check=True,
            timeout=15,
        )
        return path

    def test_four_containers_and_untyped_uploads(self):
        for ext, codec in (("mp4", "mpeg4"), ("avi", "ffv1"), ("mov", "mpeg4"), ("webm", "libvpx")):
            with self.subTest(ext=ext):
                path = self.make(ext, codec)
                if ext == "mp4":
                    path = path.rename(self.root / "no-extension")
                if ext == "webm":
                    path = path.rename(self.root / "upload.bin")
                frames, meta = media.decode(path, start=0.2, count=8)
                self.assertEqual(frames.shape, (4, 96, 160, 3))
                self.assertEqual(frames.dtype, np.uint8)
                self.assertTrue(frames.flags.c_contiguous)
                self.assertGreater(np.mean(frames[..., 0] != frames[..., 2]), 0.4)
                self.assertEqual(meta["pts"], [0.2, 0.3, 0.4, 0.5])
                self.assertEqual(meta["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
                self.assertEqual(meta["fps"], 10)
                self.assertEqual(meta["frameCount"], 4)
                self.assertEqual(
                    meta["pts"], [float(p * Fraction(meta["time_base"])) for p in meta["ptsTicks"]]
                )

    def test_partial_seek_matches_direct_decode_and_rejects_eof(self):
        path = self.make("mp4", "mpeg4")
        full, meta = media.decode(path)
        cut, info = media.decode(path, 0.15, 3)
        np.testing.assert_array_equal(cut, full[2:5])
        self.assertEqual(info["ptsTicks"], meta["ptsTicks"][2:5])
        with self.assertRaises(ValueError):
            media.decode(path, 10)

    def test_downscale_and_reject_display_rotation(self):
        path = self.make("mp4", "mpeg4", size="1920x1080", n=2)
        frames, meta = media.decode(path)
        self.assertEqual(frames.shape, (2, 720, 1280, 3))
        self.assertEqual((meta["sourceWidth"], meta["sourceHeight"]), (1920, 1080))
        target = self.root / "rotated.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-display_rotation:v:0",
                "90",
                "-i",
                str(path),
                "-c",
                "copy",
                str(target),
            ],
            check=True,
            timeout=15,
        )
        with self.assertRaisesRegex(ValueError, "旋转"):
            media.decode(target)

    def test_temporal_gaps_are_not_filled(self):
        path = self.make(
            "avi", "ffv1", extra=("-vf", r"setpts=PTS+gte(N\,2)*3", "-fps_mode", "passthrough")
        )
        frames, meta = media.decode(path)
        self.assertEqual(len(frames), 6)
        self.assertEqual(meta["pts"], [0, 0.1, 0.5, 0.6, 0.7, 0.8])


if __name__ == "__main__":
    unittest.main()
