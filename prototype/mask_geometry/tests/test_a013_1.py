"""A-013.1 fail-closed admission, TOCTOU, status and completion-source tests."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

PROTOTYPE_DIR = Path(__file__).resolve().parents[1]
TESTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROTOTYPE_DIR))
sys.path.insert(0, str(TESTS_DIR))

import manifest_validation as validation  # noqa: E402
import mask_geometry as mg  # noqa: E402
import test_a013 as base  # noqa: E402


class A0131FailClosedTests(unittest.TestCase):
    def test_admission_without_external_root_is_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo, _external, manifest = base._write_external_fixture(Path(temporary))
            report = validation.validate_manifest(
                manifest,
                root=repo,
                mode="admission",
                repo_visibility="public",
                external_root=None,
            )
            self.assertFalse(report["ok"])
            self.assertEqual(report["status"], "BLOCKED")
            self.assertFalse(report["admission_ready"])
            self.assertIn("EXTERNAL_ROOT_REQUIRED", base._codes(report))
            self.assertTrue(report["unverified_reasons"])

    def test_fixture_without_external_root_is_unverified_but_not_broken(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo, _external, manifest = base._write_external_fixture(Path(temporary))
            report = validation.validate_manifest(
                manifest,
                root=repo,
                mode="fixture",
                repo_visibility="public",
                external_root=None,
            )
            self.assertTrue(report["ok"])
            self.assertEqual(report["status"], "UNVERIFIED")
            self.assertTrue(report["unverified_reasons"])
            self.assertIn(
                "EXTERNAL_ROOT_NOT_PROVIDED",
                [issue["code"] for issue in report["warnings"]],
            )

    def test_cli_exit_codes_reflect_status(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base_root = Path(temporary)
            repo = base_root / "repo"
            repo.mkdir()
            repo_manifest = base._write_repo_fixture(repo)
            repo_path = base_root / "repo.json"
            repo_path.write_text(json.dumps(repo_manifest), encoding="utf-8")
            self.assertEqual(_run_cli(repo_path, repo, mode="fixture"), 0)

            ext_base = base_root / "external-case"
            ext_base.mkdir()
            ext_repo, _external, ext_manifest = base._write_external_fixture(ext_base)
            ext_path = base_root / "external.json"
            ext_path.write_text(json.dumps(ext_manifest), encoding="utf-8")
            self.assertEqual(_run_cli(ext_path, ext_repo, mode="fixture"), 2)

            broken = json.loads(repo_path.read_text(encoding="utf-8"))
            broken["images"] = broken.pop("image")
            broken_path = base_root / "broken.json"
            broken_path.write_text(json.dumps(broken), encoding="utf-8")
            self.assertEqual(_run_cli(broken_path, repo, mode="fixture"), 1)

    def test_toctou_each_file_read_once(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            manifest = base._write_repo_fixture(root)
            counts: dict[str, int] = {}
            original = validation._read_bytes

            def counting(path: Path) -> bytes | None:
                counts[path.name] = counts.get(path.name, 0) + 1
                return original(path)

            with mock.patch.object(validation, "_read_bytes", side_effect=counting):
                report = validation.validate_manifest(
                    manifest, root=root, mode="fixture", repo_visibility="public"
                )
            self.assertTrue(report["ok"], report["errors"])
            for name in ("image.png", "gray8.png", "binary.png", "visible.png"):
                self.assertEqual(counts.get(name), 1, name)

    def test_hash_and_decode_use_the_same_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            manifest = base._write_repo_fixture(root)
            _, np = mg._opencv()
            swapped = _png_bytes(np.full((4, 4), 40, dtype=np.uint8))
            original = validation._read_bytes

            def fake(path: Path) -> bytes | None:
                if path.name == "image.png":
                    return swapped
                return original(path)

            with mock.patch.object(validation, "_read_bytes", side_effect=fake):
                report = validation.validate_manifest(
                    manifest, root=root, mode="fixture", repo_visibility="public"
                )
            codes = base._codes(report)
            self.assertIn("IMAGE_SHA_MISMATCH", codes)
            self.assertIn("IMAGE_DIMENSION_MISMATCH", codes)
            self.assertEqual(report["status"], "BLOCKED")

    def test_windows_drive_unc_and_extended_paths_are_rejected(self) -> None:
        bad = [
            "C:/Windows/win.ini",
            "C:\\Windows\\win.ini",
            "C:relative",
            "\\\\server\\share\\x",
            "//server/share/x",
            "\\\\?\\C:\\x",
            "\\\\.\\pipe\\x",
            "/absolute/path",
            "\\rooted",
        ]
        for value in bad:
            with self.subTest(value=value):
                self.assertIsNotNone(validation._unsafe_relative_path(value))
        for value in ("sub/file.png", "..hidden/file.png", "Cfile/file.png"):
            with self.subTest(value=value):
                self.assertIsNone(validation._unsafe_relative_path(value))

    def test_directory_link_escape_is_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base_root = Path(temporary)
            root = base_root / "root"
            root.mkdir()
            outside = base_root / "outside"
            outside.mkdir()
            base._write_gray_png(outside / "secret.png")
            manifest = base._write_repo_fixture(root)
            base._make_directory_link(root / "link", outside)
            manifest["image"]["path"] = "link/secret.png"
            report = validation.validate_manifest(
                manifest, root=root, mode="fixture", repo_visibility="public"
            )
            self.assertEqual(report["status"], "BLOCKED")
            self.assertIn("PATH_ESCAPE", base._codes(report))

    def test_internal_only_repo_completion_source_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base_root = Path(temporary)
            repo, external, manifest = base._write_external_fixture(
                base_root, redistribution="internal-only", inline=False
            )
            evidence = repo / "evidence.json"
            evidence.write_text("{}", encoding="utf-8")
            manifest["objects"][0].update(
                {
                    "completion_evidence": "external",
                    "completion_source": "evidence.json",
                    "completion_sha256": base._sha_of(evidence),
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
            codes = base._codes(report)
            self.assertIn("INTERNAL_ONLY_COMPLETION_SOURCE", codes)
            self.assertIn("INTERNAL_ONLY_PUBLIC_REPO", codes)

    def test_external_completion_source_without_root_is_blocked_in_admission(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo, external, manifest = base._write_external_fixture(Path(temporary))
            evidence = external / "evidence.json"
            evidence.write_text("{}", encoding="utf-8")
            manifest["objects"][0].update(
                {
                    "completion_evidence": "external",
                    "completion_source": "external://evidence.json",
                    "completion_sha256": base._sha_of(evidence),
                }
            )
            report = validation.validate_manifest(
                manifest,
                root=repo,
                mode="admission",
                repo_visibility="public",
                external_root=None,
            )
            self.assertEqual(report["status"], "BLOCKED")
            self.assertIn("EXTERNAL_ROOT_REQUIRED", base._codes(report))

    def test_external_completion_source_is_verified(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo, external, manifest = base._write_external_fixture(Path(temporary))
            evidence = external / "evidence.json"
            evidence.write_text("{}", encoding="utf-8")
            manifest["objects"][0].update(
                {
                    "completion_evidence": "external",
                    "completion_source": "external://evidence.json",
                    "completion_sha256": base._sha_of(evidence),
                }
            )
            report = validation.validate_manifest(
                manifest,
                root=repo,
                mode="fixture",
                repo_visibility="public",
                external_root=external,
            )
            self.assertTrue(report["ok"], report["errors"])
            self.assertEqual(report["status"], "VERIFIED")

    def test_non_path_completion_source_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo, external, manifest = base._write_external_fixture(Path(temporary))
            manifest["objects"][0].update(
                {
                    "completion_evidence": "external",
                    "completion_source": "evidence-identifier-001",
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
            self.assertIn("COMPLETION_SOURCE_PATH_REQUIRED", base._codes(report))


def _run_cli(manifest_path: Path, root: Path, *, mode: str) -> int:
    completed = subprocess.run(
        [
            sys.executable,
            str(PROTOTYPE_DIR / "manifest_validation.py"),
            str(manifest_path),
            "--root",
            str(root),
            "--mode",
            mode,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.returncode


def _png_bytes(image: Any) -> bytes:
    cv2, _ = mg._opencv()
    success, encoded = cv2.imencode(".png", image)
    if not success:
        raise AssertionError("failed to encode PNG")
    return encoded.tobytes()


if __name__ == "__main__":
    unittest.main()
