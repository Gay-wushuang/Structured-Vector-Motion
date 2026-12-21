"""Regression tests for A-012 binary validation, edge cases, RSS, and manifests."""

from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROTOTYPE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROTOTYPE_DIR))

import experiments_a011 as exp11  # noqa: E402
import experiments_a012 as exp12  # noqa: E402
import manifest_validation as validation  # noqa: E402
import mask_geometry as mg  # noqa: E402


class A012Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.metrics = exp12.run_all()

    def test_non_binary_masks_rejected_by_both_producers(self) -> None:
        for values, expected in self.metrics["non_binary"].items():
            with self.subTest(values=values):
                self.assertEqual(expected["native"], "NON_BINARY_MASK")
                self.assertEqual(expected["python_set"], "NON_BINARY_MASK")

    def test_diagonal_contact_differs_between_producers(self) -> None:
        diagonal = self.metrics["diagonal"]
        self.assertEqual(diagonal["native"]["status"], "accepted")
        self.assertEqual(diagonal["native"]["polygons"], 1)
        self.assertEqual(diagonal["python_set"], "NON_MANIFOLD_BOUNDARY")

    def test_one_pixel_noise_is_skipped_by_native(self) -> None:
        noise = self.metrics["one_pixel"]
        self.assertEqual(noise["native"]["polygon_count"], 1)
        self.assertEqual(noise["native"]["skipped_polygons"], 1)
        self.assertLess(noise["native"]["area_error"], -0.5)
        self.assertEqual(noise["python_set"]["polygon_count"], 2)
        self.assertEqual(noise["python_set"]["component_count"], 2)
        self.assertEqual(noise["python_set"]["area_error"], 0.0)

    def test_thin_line_fails_native_but_not_pixel_edge(self) -> None:
        thin = self.metrics["thin"]
        self.assertEqual(thin["native"], "NATIVE_DEGENERATE_CONTOUR")
        self.assertEqual(thin["python_set"]["polygon_count"], 1)
        self.assertEqual(thin["python_set"]["polygon_area"], 6.0)

    def test_complex_holes_preserved_by_both(self) -> None:
        complex_holes = self.metrics["complex_holes"]
        self.assertEqual(complex_holes["native"]["polygons"], 4)
        self.assertEqual(complex_holes["native"]["hole_counts"], [3, 1, 1, 0])
        self.assertEqual(complex_holes["native"]["levels"], 4)
        self.assertLess(complex_holes["native"]["area_error"], -0.2)
        self.assertEqual(complex_holes["python_set"]["polygons"], 4)
        self.assertEqual(complex_holes["python_set"]["hole_counts"], [3, 1, 1, 0])
        self.assertEqual(complex_holes["python_set"]["area_error"], 0.0)

    def test_high_noise_producers(self) -> None:
        high_noise = self.metrics["high_noise"]
        self.assertEqual(high_noise["native"]["contours"], 1710)
        self.assertEqual(high_noise["native"]["polygons"], 5)
        self.assertEqual(high_noise["native"]["skipped"], 1705)
        self.assertLess(high_noise["native"]["area_error"], -0.99)
        self.assertEqual(high_noise["python_set"]["status"], "NON_MANIFOLD_BOUNDARY")

    def test_rss_measurement_is_not_zero(self) -> None:
        mask = exp11.solid_square(512)
        measured = exp12.measure_with_rss(
            lambda mask=mask: exp11.native_geometry(mask), interval=0.001
        )
        self.assertGreater(measured["peak_rss"], 0)
        self.assertGreaterEqual(measured["peak_rss"], measured["baseline_rss"])
        self.assertGreater(measured["tracemalloc_peak"], 0)
        self.assertGreater(measured["seconds"], 0.0)

    def test_valid_fixture_manifest_is_accepted(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = _write_valid_fixture(root)
            report = validation.validate_manifest(
                manifest, root=root, mode="fixture", repo_visibility="public"
            )
            self.assertTrue(report["ok"], report["errors"])
            self.assertFalse(report["errors"])

    def test_internal_only_public_repo_is_rejected(self) -> None:
        manifest = {
            "image": {"storage": "repo", "path": "photo.png"},
            "derived": {"gray8": "gray.png", "binary_mask": "mask.png"},
            "objects": [{"visible_mask": "visible.png"}],
            "authorization": {"redistribution": "internal-only"},
        }
        report = validation.validate_repository_policy(manifest, "public")
        self.assertFalse(report["ok"])
        self.assertIn("INTERNAL_ONLY_PUBLIC_REPO", [issue["code"] for issue in report["errors"]])

    def test_internal_only_external_storage_is_allowed_with_warning(self) -> None:
        manifest = {
            "image": {"storage": "external", "path": "external://photo.png"},
            "derived": {
                "gray8": "external://gray.png",
                "binary_mask": "external://mask.png",
            },
            "objects": [{"visible_mask": "external://visible.png"}],
            "authorization": {"redistribution": "internal-only"},
        }
        report = validation.validate_repository_policy(manifest, "public")
        self.assertTrue(report["ok"], report["errors"])
        self.assertIn("EXTERNAL_DATA_ONLY", [issue["code"] for issue in report["warnings"]])

    def test_occluded_object_requires_completion_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = _write_valid_fixture(root)
            manifest["objects"][0]["visibility"] = "occluded"
            manifest["objects"][0]["completion_evidence"] = "none"
            report = validation.validate_manifest(
                manifest, root=root, mode="fixture", repo_visibility="public"
            )
            self.assertFalse(report["ok"])
            self.assertIn(
                "COMPLETION_EVIDENCE_REQUIRED",
                [issue["code"] for issue in report["errors"]],
            )

    def test_synthetic_and_fake_real_fixtures_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = _write_valid_fixture(root)
            synthetic = copy.deepcopy(manifest)
            synthetic["source_kind"] = "naturalistic-synthetic"
            report = validation.validate_manifest(
                synthetic, root=root, mode="fixture", repo_visibility="public"
            )
            self.assertIn("SYNTHETIC_NOT_REAL", [issue["code"] for issue in report["errors"]])
            fake_real = copy.deepcopy(manifest)
            fake_real["source_kind"] = "real-photo"
            report = validation.validate_manifest(
                fake_real, root=root, mode="fixture", repo_visibility="public"
            )
            self.assertIn("FAKE_REAL_FIXTURE", [issue["code"] for issue in report["errors"]])

    def test_manifest_cli_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = _write_valid_fixture(root)
            path = root / "manifest.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            valid = subprocess.run(
                [
                    sys.executable,
                    str(PROTOTYPE_DIR / "manifest_validation.py"),
                    str(path),
                    "--root",
                    str(root),
                    "--mode",
                    "fixture",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(valid.returncode, 0, valid.stdout + valid.stderr)
            manifest["images"] = manifest.pop("image")
            path.write_text(json.dumps(manifest), encoding="utf-8")
            invalid = subprocess.run(
                [
                    sys.executable,
                    str(PROTOTYPE_DIR / "manifest_validation.py"),
                    str(path),
                    "--root",
                    str(root),
                    "--mode",
                    "fixture",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(invalid.returncode, 1, invalid.stdout + invalid.stderr)


def _write_valid_fixture(root: Path) -> dict[str, object]:
    cv2, np = mg._opencv()
    gray = np.full((8, 8), 220, dtype=np.uint8)
    gray[2:6, 2:6] = 40
    binary = np.where(gray < 128, 255, 0).astype(np.uint8)
    _write_png(root / "image.png", gray)
    _write_png(root / "gray8.png", gray)
    _write_png(root / "binary.png", binary)
    _write_png(root / "visible.png", binary)
    image_sha = _sha_of(root / "image.png")
    gray_sha = _sha_of(root / "gray8.png")
    binary_sha = _sha_of(root / "binary.png")
    return {
        "schema": validation.SCHEMA,
        "test_fixture": True,
        "source_kind": "test-fixture",
        "image": {
            "storage": "repo",
            "path": "image.png",
            "sha256": image_sha,
            "width": 8,
            "height": 8,
            "color_space": "sRGB",
            "bit_depth": 8,
            "exif_orientation": "applied",
        },
        "authorization": {
            "license": "TEST-ONLY",
            "rights_holder": "A-012 test fixture",
            "redistribution": "allowed",
            "evidence": "tests/test_a012.py",
        },
        "derived": {
            "gray8": "gray8.png",
            "gray8_sha256": gray_sha,
            "threshold": 128,
            "polarity": "dark",
            "binary_mask": "binary.png",
            "binary_mask_sha256": binary_sha,
        },
        "objects": [
            {
                "id": "obj-1",
                "visible_mask": "visible.png",
                "complete_polygon": [[2, 2], [6, 2], [6, 6], [2, 6]],
                "holes": [],
                "visibility": "full",
                "layer": 3,
                "completion_evidence": "none",
            }
        ],
        "frames": [{"frame_index": 0, "tick": 0}],
    }


def _write_png(path: Path, image: object) -> None:
    cv2, _ = mg._opencv()
    success, encoded = cv2.imencode(".png", image)
    if not success:
        raise AssertionError("failed to encode fixture PNG")
    path.write_bytes(encoded.tobytes())


def _sha_of(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    unittest.main()
