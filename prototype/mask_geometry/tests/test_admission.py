"""Validate generated fixtures only; no synthetic sample stands in for authorized material."""

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

PROTOTYPE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROTOTYPE))
from manifest_validation import validate_manifest  # noqa: E402


class AdmissionTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.image("source.png", [16, 128, 200, 255])
        self.image("gray.png", [16, 128, 200, 255])
        self.image("mask.png", [255, 255, 0, 0])
        self.manifest = {
            "source_kind": "test-fixture",
            "test_fixture": True,
            "authorization": {
                "license": "fixture",
                "rights_holder": "fixture",
                "evidence": "generated",
                "redistribution": "allowed",
            },
            "image": {
                "storage": "repo",
                "path": "source.png",
                "sha256": self.sha("source.png"),
                "width": 2,
                "height": 2,
                "color_space": "gray",
                "bit_depth": 8,
            },
            "derived": {
                "threshold": 128,
                "polarity": "dark",
                "gray8": "gray.png",
                "gray8_sha256": self.sha("gray.png"),
                "binary_mask": "mask.png",
                "binary_mask_sha256": self.sha("mask.png"),
            },
            "objects": [
                {
                    "id": "fixture-1",
                    "visibility": "full",
                    "layer": 0,
                    "completion_evidence": "none",
                    "complete_polygon": [[0, 0], [2, 0], [2, 1], [0, 1]],
                }
            ],
        }

    def sha(self, name):
        return "sha256:" + hashlib.sha256((self.root / name).read_bytes()).hexdigest()

    def image(self, name, pixels):
        image = Image.new("L", (2, 2))
        image.putdata(pixels)
        image.save(self.root / name)

    def validate(self):
        return validate_manifest(self.manifest, root=self.root, mode="fixture")

    def test_fixture_chain_and_threshold_boundary(self):
        result = self.validate()
        self.assertEqual(result["status"], "VERIFIED", result["errors"])
        self.assertFalse(result["admission_ready"])
        self.assertEqual(result["human_authorization"], "not_applicable")
        result = validate_manifest(self.manifest, root=self.root)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["admission_ready"])
        self.assertEqual(result["human_authorization"], "not_checked")

    def test_light_polarity(self):
        self.manifest["derived"]["polarity"] = "light"
        self.image("mask.png", [0, 0, 255, 255])
        self.manifest["derived"]["binary_mask_sha256"] = self.sha("mask.png")
        self.assertEqual(self.validate()["status"], "VERIFIED")

    def test_gray_pixels_must_agree_with_declared_source(self):
        self.image("gray.png", [15, 128, 200, 255])
        self.manifest["derived"]["gray8_sha256"] = self.sha("gray.png")
        result = self.validate()
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("GRAY_DERIVATION", {entry["code"] for entry in result["errors"]})

    def test_mask_pixels_must_agree_with_declared_threshold(self):
        self.manifest["derived"]["threshold"] = 16
        result = self.validate()
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("MASK_DERIVATION", {entry["code"] for entry in result["errors"]})

    def test_degenerate_annotation_rejected(self):
        self.manifest["objects"][0]["complete_polygon"] = [[0, 0], [1, 1], [2, 2]]
        self.assertIn("ANNOTATION_GEOMETRY", {entry["code"] for entry in self.validate()["errors"]})

    def test_hole_outside_contour_rejected(self):
        self.manifest["objects"][0]["holes"] = [[[0.5, 1.2], [1.5, 1.2], [1, 1.7]]]
        self.assertIn("ANNOTATION_GEOMETRY", {entry["code"] for entry in self.validate()["errors"]})

    def test_cli_reports_fixture_and_invalid_input_as_json(self):
        path = self.root / "manifest.json"
        command = [
            sys.executable,
            str(PROTOTYPE / "manifest_validation.py"),
            str(path),
            "--root",
            str(self.root),
            "--mode",
            "fixture",
        ]
        path.write_text(json.dumps(self.manifest), encoding="utf-8")
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "VERIFIED")
        path.write_text("not json", encoding="utf-8")
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout)["errors"][0]["code"], "MANIFEST_INVALID")
