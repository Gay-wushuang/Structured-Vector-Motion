"""Executable A-010 experiments; no accepted Document or persistent store."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

PROTOTYPE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROTOTYPE_DIR))

import experiments_a010 as exp  # noqa: E402
import mask_geometry as mg  # noqa: E402


class A010Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.annotations = exp.load_annotations()
        cls.gray, cls.visible_masks = exp.render_scene(cls.annotations)
        cls.mask = exp.binary_mask(cls.gray)
        cls.metrics = exp.run_all(include_large=False)
        cls.objects = {row["id"]: row for row in cls.metrics["scene"]["objects"]}

    def test_visible_support_is_not_complete_contour(self) -> None:
        leaf_alone = self.objects["leaf-alone"]
        self.assertEqual(leaf_alone["visibility"], "full")
        self.assertAlmostEqual(leaf_alone["visible_fraction_of_complete"], 1.0)
        self.assertFalse(leaf_alone["foreground_overlap_includes_occluders"])

        leaf_left = self.objects["leaf-left"]
        self.assertEqual(leaf_left["visibility"], "occluded")
        self.assertLess(leaf_left["visible_fraction_of_complete"], 0.98)
        self.assertGreater(leaf_left["visible_fraction_of_complete"], 0.90)
        self.assertTrue(leaf_left["foreground_overlap_includes_occluders"])

        leaf_top = self.objects["leaf-top"]
        self.assertLess(leaf_top["visible_fraction_of_complete"], 0.85)
        self.assertTrue(leaf_top["foreground_overlap_includes_occluders"])

        leaf_cropped = self.objects["leaf-cropped"]
        self.assertLess(leaf_cropped["visible_fraction_of_complete"], 0.65)
        self.assertGreater(leaf_cropped["complete_pixels"], leaf_cropped["annotation_pixels"])

        request = exp.make_request(self.mask, self.annotations, seed=(70, 300))
        result = mg.mask_to_geometry(request)
        self.assertEqual(result["checks"]["polygon_area"], result["selection"]["pixel_area"])
        verification = mg.verify_geometry_against_mask(request, result)
        self.assertTrue(verification["verified"])
        self.assertNotIn("entities", result)
        self.assertNotIn("render_stack", result)
        self.assertEqual(result["geometry"]["kind"], "polygon_set")

    def test_multi_object_adhesion_is_accepted_as_one_component(self) -> None:
        fixture = self.metrics["adhesion"]["fixture"]
        self.assertTrue(fixture["accepted"])
        self.assertEqual(fixture["coverage"], 1.0)
        self.assertEqual(fixture["iou"], 1.0)
        self.assertEqual(fixture["object_count_error"], 1)
        self.assertEqual(fixture["left_coverage"], 1.0)
        self.assertEqual(fixture["right_coverage"], 1.0)
        self.assertEqual(fixture["false_acceptance_rate"], 1.0)
        rejected = {row["id"]: row["code"] for row in self.metrics["selection"]["rejected"]}
        for object_id in ("leaf-left", "leaf-right", "leaf-top"):
            self.assertEqual(rejected[object_id], "HOLE_NOT_SUPPORTED")

    def test_multi_hole_deep_nesting(self) -> None:
        nesting = self.metrics["nesting"]
        self.assertEqual(nesting["polygons"], 4)
        self.assertEqual(nesting["hole_counts"], [3, 1, 1, 0])
        self.assertEqual(nesting["levels"], 4)
        self.assertEqual(nesting["polygon_area"], nesting["expected_pixels"])
        self.assertEqual(nesting["coverage"], 1.0)

        fixture = exp.concentric_nesting()
        expected = {
            (3, 3): "HOLE_NOT_SUPPORTED",
            (9, 9): "HOLE_NOT_SUPPORTED",
            (15, 15): "HOLE_NOT_SUPPORTED",
            (20, 20): "NESTED_COMPONENT",
        }
        for seed, code in expected.items():
            with self.subTest(seed=seed):
                request = exp.make_request(fixture["mask"], self.annotations, seed=seed)
                with self.assertRaises(mg.MaskGeometryError) as caught:
                    mg.mask_to_geometry(request)
                self.assertEqual(caught.exception.code, code)

    def test_crop_windows_reject_incomplete_objects(self) -> None:
        acceptance = self.metrics["acceptance"]
        self.assertGreater(acceptance["crop_out_of_profile_cases"], 0)
        self.assertEqual(acceptance["crop_out_of_profile_accepts"], 0)
        self.assertEqual(acceptance["crop_false_acceptance_rate"], 0.0)
        self.assertEqual(acceptance["crop_rejection_rate"], 1.0)

        rows = {row["id"]: row for row in self.metrics["crops"]}
        full = {item["id"]: item["status"] for item in rows["full"]["objects"]}
        self.assertEqual(full["leaf-alone"], "accepted")
        self.assertEqual(full["leaf-cropped"], "BORDER_TOUCHING_COMPONENT")
        bottom = {item["id"]: item["status"] for item in rows["bottom-cut"]["objects"]}
        self.assertEqual(bottom["leaf-alone"], "BORDER_TOUCHING_COMPONENT")
        left = {item["id"]: item["status"] for item in rows["left-cut"]["objects"]}
        self.assertEqual(left["leaf-cropped"], "BORDER_TOUCHING_COMPONENT")

    def test_candidate_reordering_stability_and_digest_limit(self) -> None:
        stability = self.metrics["stability"]
        self.assertTrue(stability["stable"])
        self.assertEqual(stability["candidate_count"], 5)
        self.assertGreater(stability["support_pixels"], 0)

        digest = self.metrics["digest"]
        self.assertTrue(digest["digest_only_ambiguous"])
        self.assertTrue(digest["seed_unique"])
        self.assertEqual(digest["same_digest_count"], 1)

        request = exp.make_request(self.mask, self.annotations, seed=(70, 300))
        first = mg.mask_to_geometry(request)
        second = mg.mask_to_geometry(request)
        self.assertEqual(first["digests"]["geometry_digest"], second["digests"]["geometry_digest"])
        self.assertEqual(first["digests"]["result_digest"], second["digests"]["result_digest"])

    def test_large_mask_resources(self) -> None:
        rows = exp.large_mask_metrics((512, 1024))
        by_size = {row["size"]: row for row in rows}
        for size in (512, 1024):
            with self.subTest(size=size):
                row = by_size[size]
                self.assertEqual(row["polygon_area"], float((size - 4) ** 2))
                self.assertEqual(row["vertex_count"], 4)
                self.assertEqual(row["topology_polygons"], 1)
                self.assertEqual(row["raster_bytes"], size * size)
                self.assertGreater(row["conversion_peak_python_bytes"], 0)
                self.assertGreater(row["topology_peak_python_bytes"], 0)
        self.assertGreater(by_size[1024]["conversion_seconds"], by_size[512]["conversion_seconds"])
        self.assertGreater(
            by_size[1024]["conversion_peak_python_bytes"],
            by_size[512]["conversion_peak_python_bytes"],
        )
        print(json.dumps(rows, indent=2))

    def test_multi_frame_same_source_locator(self) -> None:
        frames = self.metrics["frames"]
        self.assertEqual(frames["frames"], 4)
        self.assertEqual(frames["geometry_digest_count"], 1)
        self.assertEqual(frames["result_digest_count"], 4)
        self.assertEqual(frames["injected"], 40)
        self.assertEqual(frames["detected"], 40)
        self.assertEqual(frames["detection_rate"], 1.0)

    def test_no_document_or_entity_semantics(self) -> None:
        for forbidden in (
            "entities",
            "operations",
            "render_stack",
            "tracks",
            "temporal_identities",
            "document_id",
        ):
            self.assertNotIn(forbidden, self.metrics)
        self.assertNotIn("layer", self.metrics["stability"])


if __name__ == "__main__":
    unittest.main()
