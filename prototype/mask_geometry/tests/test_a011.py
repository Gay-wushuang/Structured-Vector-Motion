"""Regression tests for the A-011 native-contour experiments."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

PROTOTYPE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROTOTYPE_DIR))

import experiments_a011 as exp  # noqa: E402


class A011Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.metrics = exp.run_all(include_performance=False)

    def test_native_512_area_bounds_and_vertices(self) -> None:
        comparison = self.metrics["comparison_512"]
        native = comparison["native"]
        python_set = comparison["python_set"]
        self.assertEqual(native["foreground_pixels"], 258064)
        self.assertEqual(native["polygon_area"], 257049.0)
        self.assertAlmostEqual(native["area_error"], -0.0039331328662657325)
        self.assertEqual(native["vertex_count"], 4)
        self.assertFalse(native["bounds_match"])
        self.assertEqual(native["bounds"][2:], [509.0, 509.0])
        self.assertEqual(native["pixel_bounds"][2:], [510, 510])

        self.assertEqual(python_set["polygon_area"], 258064.0)
        self.assertEqual(python_set["area_error"], 0.0)
        self.assertEqual(python_set["vertex_count"], 4)
        self.assertTrue(python_set["bounds_match"])
        self.assertEqual(comparison["area_delta"], 1015.0)
        self.assertEqual(comparison["bounds_delta"], [0.0, 0.0, 1.0, 1.0])

    def test_native_hierarchy_keeps_holes_and_depth(self) -> None:
        hierarchy = self.metrics["hierarchy"]
        native = hierarchy["native"]
        self.assertEqual(native["contour_count"], 9)
        self.assertEqual(native["exterior_count"], 4)
        self.assertEqual(native["hole_count"], 5)
        self.assertEqual(native["polygon_count"], 4)
        self.assertEqual(native["hole_counts"], [3, 1, 1, 0])
        self.assertEqual(native["max_depth"], 6)
        self.assertEqual(native["hierarchy_levels"], 4)
        self.assertEqual(native["skipped_polygons"], 0)
        self.assertLess(native["area_error"], -0.2)
        self.assertGreater(native["area_error"], -0.5)
        self.assertFalse(native["bounds_match"])
        self.assertEqual(hierarchy["python_set"]["polygon_area"], 956.0)
        self.assertEqual(hierarchy["python_set"]["area_error"], 0.0)

    def test_native_adhesion_is_one_polygon(self) -> None:
        adhesion = self.metrics["adhesion"]
        native = adhesion["native"]
        self.assertEqual(adhesion["annotated_objects"], 2)
        self.assertEqual(native["polygon_count"], 1)
        self.assertEqual(adhesion["object_count_error"], 1)
        self.assertLess(native["area_error"], -0.4)
        self.assertFalse(native["bounds_match"])
        self.assertEqual(adhesion["python_set"]["polygon_area"], 19.0)

    def test_native_border_and_thin_fail_closed(self) -> None:
        border = self.metrics["border"]
        self.assertEqual(border["native"]["bounds"][0], 0.0)
        self.assertEqual(border["strict_status"], "BORDER_TOUCHING_COMPONENT")
        self.assertLess(border["native"]["area_error"], -0.4)
        self.assertEqual(border["python_set"]["polygon_area"], 16.0)
        thin = self.metrics["thin"]
        self.assertEqual(thin["native_status"], "NATIVE_DEGENERATE_CONTOUR")
        self.assertEqual(thin["python_set"]["polygon_count"], 1)
        self.assertEqual(thin["python_set"]["polygon_area"], 6.0)

    def test_native_scene_skips_one_pixel_noise(self) -> None:
        scene = self.metrics["scene"]
        native = scene["native"]
        python_set = scene["python_set"]
        self.assertEqual(native["polygon_count"], 4)
        self.assertEqual(native["skipped_polygons"], 1)
        self.assertEqual(native["exterior_count"], 5)
        self.assertEqual(python_set["polygon_count"], 5)
        self.assertLess(native["area_error"], 0.0)
        self.assertGreater(native["area_error"], -0.02)
        self.assertGreater(scene["vertex_delta"], 0)

    def test_native_4096_is_fast_and_python_set_guarded(self) -> None:
        mask = exp.solid_square(4096)
        native = exp.native_metrics(mask, repeats=3)
        self.assertEqual(native["foreground_pixels"], 16744464)
        self.assertEqual(native["polygon_count"], 1)
        self.assertEqual(native["vertex_count"], 4)
        self.assertAlmostEqual(native["area_error"], -0.0004886988320438326)
        self.assertGreater(native["seconds"], 0.0)
        self.assertFalse(native["bounds_match"])
        with self.assertRaises(exp.A011ResourceLimit):
            exp.python_set_geometry(mask, max_foreground=5_000_000)

    def test_python_set_resource_guard_small_mask(self) -> None:
        mask = exp.solid_square(32)
        with self.assertRaises(exp.A011ResourceLimit):
            exp.python_set_geometry(mask, max_foreground=0)

    def test_real_photo_intake_spec_exists(self) -> None:
        path = PROTOTYPE_DIR / "data" / "a011" / "REAL_PHOTO_INTAKE.md"
        text = path.read_text(encoding="utf-8")
        for phrase in (
            "source_kind",
            "real-photo",
            "license",
            "sha256",
            "visible_mask",
            "complete_polygon",
            "layer",
            "不得标记为真实照片",
        ):
            self.assertIn(phrase, text)

    def test_a010_scene_is_not_marked_real_photo(self) -> None:
        path = PROTOTYPE_DIR / "data" / "a010" / "annotations.json"
        annotations = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(annotations["image"]["source_kind"], "naturalistic-synthetic")
        self.assertNotEqual(annotations["image"]["source_kind"], "real-photo")

    def test_no_document_or_entity_semantics(self) -> None:
        self.assertNotIn("entities", self.metrics)
        self.assertNotIn("render_stack", self.metrics)
        self.assertNotIn("document_id", self.metrics)
        geometry = self.metrics["comparison_512"]["native"]
        self.assertEqual(geometry["polygon_count"], 1)
        self.assertNotIn("object_id", geometry)


if __name__ == "__main__":
    unittest.main()
