"""A-013.1 review follow-up: visible-mask SHA and completion-note admission."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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


class A0131Review003ClosureTests(unittest.TestCase):
    def test_admission_with_mounted_files_is_verified(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo, external, manifest = base._write_external_fixture(Path(temporary))
            _make_admission(manifest, external, "external")
            report = validation.validate_manifest(
                manifest,
                root=repo,
                mode="admission",
                repo_visibility="public",
                external_root=external,
            )
            self.assertTrue(report["ok"], report["errors"])
            self.assertEqual(report["status"], "VERIFIED")
            self.assertTrue(report["verified"])
            self.assertTrue(report["admission_ready"])

    def test_admission_with_missing_external_file_is_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo, external, manifest = base._write_external_fixture(Path(temporary))
            _make_admission(manifest, external, "external")
            (external / "gray8.png").unlink()
            report = validation.validate_manifest(
                manifest,
                root=repo,
                mode="admission",
                repo_visibility="public",
                external_root=external,
            )
            self.assertEqual(report["status"], "BLOCKED")
            self.assertFalse(report["admission_ready"])
            self.assertIn("EXTERNAL_FILE_MISSING", base._codes(report))

    def test_admission_cli_blocks_without_root_and_accepts_mounted_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base_root = Path(temporary)
            repo, external, manifest = base._write_external_fixture(base_root)
            _make_admission(manifest, external, "external")
            manifest_path = base_root / "admission.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            self.assertEqual(_run_cli(manifest_path, repo, mode="admission"), 1)
            self.assertEqual(
                _run_cli(manifest_path, repo, mode="admission", external_root=external),
                0,
            )
            (external / "binary.png").unlink()
            self.assertEqual(
                _run_cli(manifest_path, repo, mode="admission", external_root=external),
                1,
            )

    def test_admission_repo_visible_mask_without_sha_is_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            manifest = base._write_repo_fixture(root)
            _make_admission(manifest, root, "repo")
            manifest["objects"][0].pop("visible_mask_sha256")
            report = validation.validate_manifest(
                manifest, root=root, mode="admission", repo_visibility="public"
            )
            self.assertEqual(report["status"], "BLOCKED")
            self.assertIn("VISIBLE_MASK_SHA_REQUIRED", base._codes(report))

    def test_admission_repo_visible_mask_with_sha_is_verified(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            manifest = base._write_repo_fixture(root)
            _make_admission(manifest, root, "repo")
            report = validation.validate_manifest(
                manifest, root=root, mode="admission", repo_visibility="public"
            )
            self.assertTrue(report["ok"], report["errors"])
            self.assertEqual(report["status"], "VERIFIED")
            self.assertTrue(report["admission_ready"])

    def test_admission_repo_visible_mask_sha_mismatch_is_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            manifest = base._write_repo_fixture(root)
            _make_admission(manifest, root, "repo")
            manifest["objects"][0]["visible_mask_sha256"] = "sha256:" + "0" * 64
            report = validation.validate_manifest(
                manifest, root=root, mode="admission", repo_visibility="public"
            )
            self.assertEqual(report["status"], "BLOCKED")
            self.assertIn("VISIBLE_SHA_MISMATCH", base._codes(report))

    def test_path_replaced_with_outside_link_after_resolution_is_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base_root = Path(temporary)
            root = base_root / "root"
            root.mkdir()
            sub = root / "sub"
            sub.mkdir()
            manifest = base._write_repo_fixture(sub)
            manifest["image"]["path"] = f"sub/{manifest['image']['path']}"
            for key in ("gray8", "binary_mask"):
                manifest["derived"][key] = f"sub/{manifest['derived'][key]}"
            manifest["objects"][0]["visible_mask"] = f"sub/{manifest['objects'][0]['visible_mask']}"
            outside = base_root / "outside"
            outside.mkdir()
            for name in ("image.png", "gray8.png", "binary.png", "visible.png"):
                base._write_gray_png(outside / name)

            original = validation._read_bytes
            replaced = False

            def replacing(path: Path) -> bytes | None:
                nonlocal replaced
                if not replaced and path.name == "image.png":
                    replaced = True
                    (root / "sub").rename(root / "sub-original")
                    base._make_directory_link(root / "sub", outside)
                return original(path)

            with mock.patch.object(validation, "_read_bytes", side_effect=replacing):
                report = validation.validate_manifest(
                    manifest, root=root, mode="fixture", repo_visibility="public"
                )
            self.assertEqual(report["status"], "BLOCKED")
            self.assertIn("PATH_ESCAPE", base._codes(report))

    def test_non_string_visible_mask_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            manifest = base._write_repo_fixture(root)
            manifest["objects"][0]["visible_mask"] = {"inline": "mask"}
            report = validation.validate_manifest(
                manifest, root=root, mode="fixture", repo_visibility="public"
            )
            self.assertEqual(report["status"], "BLOCKED")
            self.assertIn("VISIBLE_MASK_INVALID", base._codes(report))

    def test_internal_only_public_non_string_visible_mask_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            _repo, _external, manifest = base._write_external_fixture(
                Path(temporary), redistribution="internal-only", inline=False
            )
            manifest["objects"][0]["visible_mask"] = {"inline": "mask"}
            report = validation.validate_repository_policy(manifest, "public")
            self.assertFalse(report["ok"])
            self.assertIn(
                "INTERNAL_ONLY_INLINE_ANNOTATION",
                [issue["code"] for issue in report["errors"]],
            )

    def test_non_string_completion_note_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            manifest = base._write_repo_fixture(root)
            manifest["objects"][0]["completion_note"] = {"inline": "note"}
            report = validation.validate_manifest(
                manifest, root=root, mode="fixture", repo_visibility="public"
            )
            self.assertEqual(report["status"], "BLOCKED")
            self.assertIn("COMPLETION_NOTE_INVALID", base._codes(report))

    def test_internal_only_public_manual_completion_source_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            _repo, _external, manifest = base._write_external_fixture(
                Path(temporary), redistribution="internal-only", inline=False
            )
            manifest["objects"][0].update(
                {
                    "visibility": "occluded",
                    "completion_evidence": "manual",
                    "completion_note": "manual contour",
                    "annotator": "reviewer-a",
                    "completion_source": "evidence.json",
                }
            )
            report = validation.validate_repository_policy(manifest, "public")
            self.assertFalse(report["ok"])
            self.assertIn(
                "INTERNAL_ONLY_INLINE_ANNOTATION",
                [issue["code"] for issue in report["errors"]],
            )

    def test_policy_rejects_denied_authorization(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            _repo, _external, manifest = base._write_external_fixture(
                Path(temporary), redistribution="denied", inline=False
            )
            report = validation.validate_repository_policy(manifest, "public")
            self.assertFalse(report["ok"])
            self.assertIn("REDISTRIBUTION_DENIED", [issue["code"] for issue in report["errors"]])

    def test_policy_rejects_unknown_redistribution(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            _repo, _external, manifest = base._write_external_fixture(
                Path(temporary), redistribution="unknown", inline=False
            )
            report = validation.validate_repository_policy(manifest, "public")
            self.assertFalse(report["ok"])
            self.assertIn("REDISTRIBUTION_INVALID", [issue["code"] for issue in report["errors"]])

    def test_windows_lexical_path_rules_are_host_independent(self) -> None:
        for value in ("C:", "C:relative", "//?/C:/x", "\\\\server\\share", "\\rooted"):
            with self.subTest(value=value):
                self.assertIsNotNone(validation._unsafe_relative_path(value))
        for value in ("sub/file.png", "Cfile/file.png", "..hidden/file.png"):
            with self.subTest(value=value):
                self.assertIsNone(validation._unsafe_relative_path(value))

    def test_policy_rejects_missing_authorization(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            manifest = base._write_repo_fixture(root)
            manifest.pop("authorization")
            report = validation.validate_repository_policy(manifest, "public")
            self.assertFalse(report["ok"])
            self.assertIn("AUTHORIZATION_MISSING", [issue["code"] for issue in report["errors"]])

    def test_non_string_completion_source_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            manifest = base._write_repo_fixture(root)
            manifest["objects"][0].update(
                {
                    "completion_evidence": "external",
                    "completion_source": {"inline": "source"},
                    "completion_sha256": "sha256:" + "0" * 64,
                }
            )
            report = validation.validate_manifest(
                manifest, root=root, mode="fixture", repo_visibility="public"
            )
            self.assertEqual(report["status"], "BLOCKED")
            self.assertIn("COMPLETION_SOURCE_INVALID", base._codes(report))

    def test_allowed_repo_completion_source_is_verified(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            manifest = base._write_repo_fixture(root)
            evidence = root / "evidence.json"
            evidence.write_text("{}", encoding="utf-8")
            manifest["objects"][0].update(
                {
                    "completion_evidence": "external",
                    "completion_source": "evidence.json",
                    "completion_sha256": base._sha_of(evidence),
                }
            )
            report = validation.validate_manifest(
                manifest, root=root, mode="fixture", repo_visibility="public"
            )
            self.assertTrue(report["ok"], report["errors"])
            self.assertEqual(report["status"], "VERIFIED")


def _make_admission(manifest: dict[str, object], file_root: Path, storage: str) -> None:
    manifest["test_fixture"] = False
    manifest["source_kind"] = "real-photo"
    obj = manifest["objects"][0]  # type: ignore[index]
    visible = obj["visible_mask"]
    if storage == "external":
        visible_path = file_root / str(visible)[len("external://") :]
    else:
        visible_path = file_root / str(visible)
    obj["visible_mask_sha256"] = base._sha_of(visible_path)


def _run_cli(
    manifest_path: Path, root: Path, *, mode: str, external_root: Path | None = None
) -> int:
    command = [
        sys.executable,
        str(PROTOTYPE_DIR / "manifest_validation.py"),
        str(manifest_path),
        "--root",
        str(root),
        "--mode",
        mode,
    ]
    if external_root is not None:
        command.extend(["--external-root", str(external_root)])
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    return completed.returncode


if __name__ == "__main__":
    unittest.main()
