"""Synthetic regression for the independent vector exposure workflow."""

from __future__ import annotations

import gzip
import importlib.util
import json
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import numpy as np
import reel
import reel_build
import reel_media
import reel_output
import reel_palette
import reel_render as rr
import reel_trace


def spec():
    return dict(
        id="example",
        width=128,
        height=96,
        pts=[0, 0.1, 0.2],
        frames=[dict(paints={"ink": 1}) for _ in range(3)],
    )


def edit(**kwargs):
    return (
        dict(id="ink", start=1, end=2, visible=True, x=9, y=-3, opacity=0.7, color="#cc0000")
        | kwargs
    )


def envelope(*ops):
    return dict(project="example", schema=rr.EDIT_SCHEMA, edits=list(ops))


def frame():
    return {"layers": [dict(id="ink", paths=[dict(d="M0 0L35 0L35 30Z", color="#104388")])]}


class ExposureTests(unittest.TestCase):
    def test_discrete_scopes_and_last_edit_wins(self):
        a = edit()
        b = edit(start=2, x=0, color=None, colors={"0": "#009966"})
        validated = rr.validate(envelope(a, b), spec())

        def path(i):
            root = ET.fromstring(rr.svg(frame(), 128, 96, i, validated))
            self.assertEqual([e.tag.split("}")[-1] for e in root.iter()], ["svg", "g", "path"])
            return root[0].attrib["transform"], root[0][0].attrib["fill"]

        self.assertEqual(path(0), ("translate(0 0)", "#104388"))
        self.assertEqual(path(1), ("translate(9 -3)", "#cc0000"))
        self.assertEqual(path(2), ("translate(0 -3)", "#009966"))

    def test_invalid_edits_are_rejected(self):
        for op in [
            edit(end=3),
            edit(start=-1),
            edit(id="unknown"),
            edit(y=-97),
            edit(opacity=float("nan")),
            edit(x=True),
            edit(colors={"0": "#112244"}),
            edit(start=2, colors={"1": "#eeeeee"}),
            edit(color="url(#x)"),
            edit(extra=""),
        ]:
            with self.subTest(op=op), self.assertRaises(ValueError):
                rr.validate(envelope(op), spec())
        with self.assertRaises(ValueError):
            rr.validate(envelope(edit()) | {"project": "stale"}, spec())

    def test_no_external_markup_or_duplicate_keys(self):
        data = frame()
        data["layers"][0]["paths"][0]["d"] = 'M0 0"/><image href="bad"/>Z'
        with self.assertRaises(ValueError):
            rr.svg(data, 128, 96, 0, [])
        with self.assertRaises(ValueError):
            rr.svg(dict(layers=frame()["layers"] * 2), 128, 96, 0, [])

    def test_corrupt_frame_cannot_render(self):
        with tempfile.TemporaryDirectory() as name:
            p = Path(name)
            (p / "frames").mkdir()
            sha = rr.save(p, 0, frame())
            self.assertEqual(rr.load(p, 0, sha), frame())
            (p / "frames/0.json.gz").write_bytes(gzip.compress(b"{}"))
            with self.assertRaises(ValueError):
                rr.load(p, 0, sha)

    def test_cuts_cover_all_frames_even_for_a_single_flash(self):
        images = np.zeros((12, 54, 96, 3), np.uint8)
        images[5:8] = 255
        cuts = reel_media.boundaries(images)
        self.assertEqual(
            cuts, [{"start": 0, "end": 4}, {"start": 5, "end": 7}, {"start": 8, "end": 11}]
        )

    def test_distinct_frames_share_a_palette_and_preserve_time_order(self):
        with tempfile.TemporaryDirectory() as name:
            p = Path(name)
            samples = []
            for i in range(4):
                im = np.zeros((96, 128, 3), np.uint8)
                im[10:50, 10 + i * 9 : 50 + i * 9] = (230, 150, 33)
                np.save(p / f"{i}.npy", im)
                samples.append(im)
            pal, lut = reel_palette.fit(p, dict(start=0, end=3))
            results = [reel_trace.trace(f, pal, lut) for f in samples]
            self.assertEqual(len(set(rr.pack(r) for r in results)), 4)
            self.assertEqual(len({r["layers"][-1]["paths"][0]["color"] for r in results}), 1)
            self.assertEqual(reel_trace.trace(samples[0], pal, lut), results[0])


@unittest.skipUnless(
    importlib.util.find_spec("pymupdf") and shutil.which("ffmpeg") and shutil.which("ffprobe"),
    "reel requires optional offline media tools",
)
class EndToEndReel(unittest.TestCase):
    def test_multiwindow_build_edit_and_replay_without_revision(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name).resolve()
            source = folder / "in.mp4"
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-nostdin",
                    "-n",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=size=192x128:rate=25:duration=1.04",
                    "-f",
                    "lavfi",
                    "-i",
                    "anullsrc=r=48000:d=1.04",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:v",
                    "libx264",
                    "-c:a",
                    "aac",
                    "-video_track_timescale",
                    "90000",
                    str(source),
                ],
                check=True,
                timeout=30,
            )
            original = source.read_bytes()
            root = folder / "reel"
            reel.build(source, root, 1, "测试")
            data = reel_build.read(root)
            self.assertEqual(len(data["frames"]), 26)
            self.assertEqual(data["ptsTicks"], list(range(0, 26 * 3600, 3600)))
            self.assertIsNone(data["revision"])
            self.assertEqual(
                reel_output.audio_hash(root / "vector.mp4"), reel_output.audio_hash(source)
            )
            with zipfile.ZipFile(root / "svg.zip") as z:
                self.assertEqual(len(z.namelist()), 27)
                for file in z.namelist():
                    if file.endswith(".svg"):
                        xml = ET.fromstring(z.read(file))
                        self.assertTrue(
                            all(
                                e.tag.rsplit("}", 1)[-1] in {"svg", "g", "path"} for e in xml.iter()
                            )
                        )
            with self.assertRaises(FileExistsError):
                reel.build(source, root, 1, "不能覆盖")
            exporter = reel.edit_export(root, source, data, 1)
            record = envelope(edit(id="plate", start=5, end=9, color="#ff00ff", x=0, y=0))
            record["project"] = data["id"]
            file = folder / "edited.mp4"
            exporter(record, file, lambda _: None)
            self.assertEqual(reel_media.probe(file)["ptsTicks"], data["ptsTicks"])
            self.assertNotEqual(file.read_bytes(), (root / "vector.mp4").read_bytes())
            with self.assertRaises(FileExistsError):
                exporter(record, file, lambda _: None)
            self.assertEqual(original, source.read_bytes())
            self.assertIsNone(json.loads((root / "report.json").read_bytes())["revision"])
