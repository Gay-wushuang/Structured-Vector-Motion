"""A-013.1 review follow-up: visible-mask SHA and completion-note admission."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

PROTOTYPE_DIR = Path(__file__).resolve().parents[1]
TESTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROTOTYPE_DIR))
sys.path.insert(0, str(TESTS_DIR))

import manifest_validation as validation  # noqa: E402
import test_a013 as base  # noqa: E402


class A0131ReviewFollowupTests(unittest.TestCase):
    def test_admission_external_visible_mask_without_sha_is_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo, external, manifest = base._write_external_fixture(Path(temporary))
            report = validation.validate_manifest(
                manifest,
                root=repo,
                mode="admission",
                repo_visibility="public",
                external_root=external,
            )
            self.assertEqual(report["status"], "BLOCKED")
            self.assertFalse(report["verified"])
            self.assertFalse(report["admission_ready"])
            self.assertIn("VISIBLE_MASK_SHA_REQUIRED", base._codes(report))

    def test_external_visible_mask_with_sha_is_verified_in_fixture_mode(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo, external, manifest = base._write_external_fixture(Path(temporary))
            manifest["objects"][0]["visible_mask_sha256"] = base._sha_of(external / "visible.png")
            report = validation.validate_manifest(
                manifest,
                root=repo,
                mode="fixture",
                repo_visibility="public",
                external_root=external,
            )
            self.assertTrue(report["ok"], report["errors"])
            self.assertEqual(report["status"], "VERIFIED")
            self.assertTrue(report["verified"])

    def test_external_visible_mask_sha_mismatch_is_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo, external, manifest = base._write_external_fixture(Path(temporary))
            manifest["objects"][0]["visible_mask_sha256"] = "sha256:" + "0" * 64
            report = validation.validate_manifest(
                manifest,
                root=repo,
                mode="fixture",
                repo_visibility="public",
                external_root=external,
            )
            self.assertEqual(report["status"], "BLOCKED")
            self.assertIn("VISIBLE_SHA_MISMATCH", base._codes(report))

    def test_internal_only_public_completion_note_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            _repo, _external, manifest = base._write_external_fixture(
                Path(temporary), redistribution="internal-only", inline=False
            )
            manifest["objects"][0].update(
                {
                    "visibility": "occluded",
                    "completion_evidence": "manual",
                    "completion_note": "reconstructed far edge from a second view",
                    "annotator": "reviewer-a",
                }
            )
            report = validation.validate_repository_policy(manifest, "public")
            self.assertFalse(report["ok"])
            self.assertIn(
                "INTERNAL_ONLY_INLINE_ANNOTATION",
                [issue["code"] for issue in report["errors"]],
            )

    def test_completion_source_with_manual_evidence_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            manifest = base._write_repo_fixture(root)
            manifest["objects"][0].update(
                {
                    "completion_evidence": "manual",
                    "completion_note": "manual contour",
                    "annotator": "reviewer-a",
                    "completion_source": "image.png",
                }
            )
            report = validation.validate_manifest(
                manifest, root=root, mode="fixture", repo_visibility="public"
            )
            self.assertEqual(report["status"], "BLOCKED")
            self.assertIn("COMPLETION_SOURCE_UNEXPECTED", base._codes(report))

    def test_completion_source_sha_mismatch_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo, external, manifest = base._write_external_fixture(Path(temporary))
            (external / "evidence.json").write_text("{}", encoding="utf-8")
            manifest["objects"][0].update(
                {
                    "completion_evidence": "external",
                    "completion_source": "external://evidence.json",
                    "completion_sha256": "sha256:" + "0" * 64,
                }
            )
            report = validation.validate_manifest(
                manifest,
                root=repo,
                mode="fixture",
                repo_visibility="public",
                external_root=external,
            )
            self.assertEqual(report["status"], "BLOCKED")
            self.assertIn("COMPLETION_SOURCE_SHA_MISMATCH", base._codes(report))

    def test_report_exposes_verified_flag_separately_from_ok(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base_root = Path(temporary)
            repo_root = base_root / "repo"
            repo_root.mkdir()
            repo_manifest = base._write_repo_fixture(repo_root)
            verified = validation.validate_manifest(
                repo_manifest, root=repo_root, mode="fixture", repo_visibility="public"
            )
            self.assertTrue(verified["ok"])
            self.assertTrue(verified["verified"])
            self.assertEqual(verified["status"], "VERIFIED")

            external_base = base_root / "external-case"
            external_base.mkdir()
            ext_repo, _external, ext_manifest = base._write_external_fixture(external_base)
            unverified = validation.validate_manifest(
                ext_manifest,
                root=ext_repo,
                mode="fixture",
                repo_visibility="public",
                external_root=None,
            )
            self.assertTrue(unverified["ok"])
            self.assertFalse(unverified["verified"])
            self.assertEqual(unverified["status"], "UNVERIFIED")

    def test_admission_without_external_root_names_every_external_path(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo, _external, manifest = base._write_external_fixture(Path(temporary))
            report = validation.validate_manifest(
                manifest,
                root=repo,
                mode="admission",
                repo_visibility="public",
                external_root=None,
            )
            self.assertEqual(report["status"], "BLOCKED")
            paths = {
                issue["path"]
                for issue in report["errors"]
                if issue["code"] == "EXTERNAL_ROOT_REQUIRED"
            }
            self.assertEqual(
                paths,
                {
                    "image.path",
                    "derived.gray8",
                    "derived.binary_mask",
                    "objects[0].visible_mask",
                },
            )


if __name__ == "__main__":
    unittest.main()
