"""Self-contained edge diagnostics tests. No repository media required."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

import cv2 as cv
import numpy as np
from compare_edges import compare


def sample(folder, reference, shapes, pts=100, width=96):
    folder.mkdir()
    source = dict(
        width=96, height=64, sha256="b" * 64, pts=[pts / 1000], ptsTicks=[pts], time_base="1/1000"
    )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="64" '
        f'viewBox="0 0 {width} 64">{shapes}</svg>'
    )
    files = {
        "evidence.json": json.dumps(dict(source=source, reference=0)).encode(),
        "reference.png": cv.imencode(".png", reference)[1].tobytes(),
        "preview.svg": svg.encode(),
    }
    for key, content in files.items():
        (folder / key).write_bytes(content)
    hashes = {key: hashlib.sha256(data).hexdigest() for key, data in files.items()}
    (folder / "report.json").write_text(json.dumps(dict(hashes=hashes)), encoding="utf8")
    return folder


@unittest.skipUnless(importlib.util.find_spec("pymupdf"), "Optional PyMuPDF unavailable")
class EdgeChecks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.ref = np.full((64, 96), 255, np.uint8)
        self.ref[:, 25:28] = 0
        self.line = '<rect x="25" width="3" height="64" fill="black"/>'
        self.before = sample(self.root / "old", self.ref, self.line)

    def test_self_control_and_no_edges(self):
        data = compare(self.before, self.before)
        self.assertEqual(data["before"]["f1"], 1)
        self.assertGreater(data["referenceThinPairs"], 0)
        self.assertEqual(data["before"]["thinPairRecall"], 1)
        self.assertTrue(all(v in (0, None) for v in data["afterMinusBefore"].values()))
        blank = compare(self.before, self.before, [60, 0, 25, 64])
        self.assertIsNone(blank["after"]["f1"])
        self.assertIsNone(blank["after"]["straightDispersion"])
        json.dumps(blank, allow_nan=False)

    def test_offset_and_lost_strokes(self):
        shifted = sample(self.root / "offset", self.ref, self.line.replace("25", "29"))
        score = compare(self.before, shifted)["after"]
        self.assertGreater(score["symmetricMeanDistancePx"], 1)
        self.assertEqual(score["thinPairRecall"], 0)
        low = sample(self.root / "low", self.ref, self.line.replace("black", "#b0b0b0"))
        score = compare(self.before, low)["after"]
        self.assertEqual(score["thinPairRecall"], 0)
        self.assertEqual(score["straightCoverage"], 0)
        self.assertIsNone(score["straightDispersion"])

    def test_sawtooth_within_f1_tolerance_still_registers_roughness(self):
        path = "".join(
            f'<rect x="{25 + (y // 4) % 2}" y="{y}" width="3" height="4" fill="black"/>'
            for y in range(0, 64, 4)
        )
        jagged = sample(self.root / "jagged", self.ref, path)
        scores = compare(self.before, jagged)
        self.assertEqual(scores["after"]["f1"], 1)
        self.assertGreater(scores["afterMinusBefore"]["straightDispersion"], 0.05)

    def test_mismatches_and_out_of_bounds(self):
        for other in (
            sample(self.root / "wrong-time", self.ref, self.line, pts=200),
            sample(self.root / "wrong-png", 255 - self.ref, self.line),
            sample(self.root / "wrong-size", self.ref, self.line, width=95),
        ):
            with self.assertRaises(ValueError):
                compare(self.before, other)
        with self.assertRaises(ValueError):
            compare(self.before, self.before, [80, 5, 20, 20])
        (self.before / "preview.svg").write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            compare(self.before, self.before)


if __name__ == "__main__":
    unittest.main()
