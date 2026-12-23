from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from tools.acceptance import fixtures, pngio
from tools.acceptance.util import (
    AcceptanceError,
    canonical_bytes,
    check_split_disjointness,
    production_view,
    read_json,
    sha256_file,
    validate_manifest,
)


class AcceptanceFixtureTest(unittest.TestCase):
    def test_manifest_hashes_and_production_view(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for split in ("dev", "validation"):
                manifest_path = fixtures.build_dataset("A", split, root)
                manifest = read_json(manifest_path)
                dataset_root = manifest_path.parent
                self.assertEqual(manifest["split"], split)
                for case in manifest["cases"]:
                    for entry in (*case["inputs"], *case["truth"]):
                        path = dataset_root / entry["path"]
                        self.assertTrue(path.is_file(), entry["path"])
                        self.assertEqual(sha256_file(path), entry["file_sha256"])
                        if entry.get("pixel_sha256"):
                            self.assertEqual(pngio.pixel_sha256_file(path), entry["pixel_sha256"])
                view = production_view(manifest)
                serialized = json.dumps(view)
                self.assertNotIn('"truth"', serialized)
                self.assertNotIn('"expect"', serialized)
                self.assertNotIn('"seed"', serialized)
                self.assertNotIn('"metric_ids"', serialized)
                for case in view["cases"]:
                    self.assertEqual(set(case), {"case_id", "config", "inputs"})

    def test_split_disjointness_passes_then_rejects_duplicate_content(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            dev = read_json(fixtures.build_dataset("A", "dev", root))
            validation = read_json(fixtures.build_dataset("A", "validation", root))
            check_split_disjointness([dev, validation])
            tampered = copy.deepcopy(validation)
            tampered["cases"][0]["inputs"][0]["file_sha256"] = dev["cases"][0]["inputs"][0][
                "file_sha256"
            ]
            with self.assertRaises(AcceptanceError):
                check_split_disjointness([dev, tampered])

    def test_build_is_byte_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            first_manifest = read_json(fixtures.build_dataset("A", "dev", Path(first)))
            second_manifest = read_json(fixtures.build_dataset("A", "dev", Path(second)))
            self.assertEqual(canonical_bytes(first_manifest), canonical_bytes(second_manifest))

    def test_holdout_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with self.assertRaises(AcceptanceError):
                fixtures.build_dataset("A", "holdout", root)
            dev = read_json(fixtures.build_dataset("A", "dev", root))
            holdout = copy.deepcopy(dev)
            holdout["split"] = "holdout"
            with self.assertRaises(AcceptanceError):
                validate_manifest(holdout)

    def test_b_fixture_declares_no_shared_observation_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            dev = read_json(fixtures.build_dataset("B", "dev", root))
            validation = read_json(fixtures.build_dataset("B", "validation", root))
            check_split_disjointness([dev, validation])
            for manifest in (dev, validation):
                for case in manifest["cases"]:
                    kinds = {entry["role"] for entry in case["inputs"]}
                    if case["config"]["producer"] == "layered-raster-correspondence":
                        self.assertEqual(kinds, {"raster-frame", "visibility-probe"})
                        continue
                    self.assertIn("base-document", kinds)
                    self.assertIn("observation", kinds)


if __name__ == "__main__":
    unittest.main()
