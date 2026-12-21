"""A-013 negative tests: path admission, missing files and annotation leakage."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

PROTOTYPE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROTOTYPE_DIR))

import manifest_validation as validation  # noqa: E402
import mask_geometry as mg  # noqa: E402


class A013ManifestSecurityTests(unittest.TestCase):
    # ------------------------------------------------------------------
    # Repository path escapes
    # ------------------------------------------------------------------

    def test_repo_parent_traversal_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            manifest = _write_repo_fixture(root)
            manifest["image"]["path"] = "../outside.png"
            report = validation.validate_manifest(
                manifest, root=root, mode="fixture", repo_visibility="public"
            )
            self.assertFalse(report["ok"])
            self.assertIn("PATH_ESCAPE", _codes(report))

    def test_repo_absolute_path_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            root = base / "root"
            root.mkdir()
            outside = base / "outside.png"
            _write_gray_png(outside)
            manifest = _write_repo_fixture(root)
            manifest["image"]["path"] = str(outside.resolve())
            report = validation.validate_manifest(
                manifest, root=root, mode="fixture", repo_visibility="public"
            )
            self.assertFalse(report["ok"])
            self.assertIn("PATH_ESCAPE", _codes(report))

    def test_repo_symlink_escape_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            root = base / "root"
            root.mkdir()
            outside = base / "outside"
            outside.mkdir()
            _write_gray_png(outside / "secret.png")
            manifest = _write_repo_fixture(root)
            _make_directory_link(root / "link", outside)
            manifest["image"]["path"] = "link/secret.png"
            report = validation.validate_manifest(
                manifest, root=root, mode="fixture", repo_visibility="public"
            )
            self.assertFalse(report["ok"])
            self.assertIn("PATH_ESCAPE", _codes(report))

    # ------------------------------------------------------------------
    # External path escapes
    # ------------------------------------------------------------------

    def test_external_parent_traversal_is_rejected_without_external_root(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo, _external, manifest = _write_external_fixture(Path(temporary))
            manifest["image"]["path"] = "external://../escape.png"
            report = validation.validate_manifest(
                manifest,
                root=repo,
                mode="fixture",
                repo_visibility="public",
                external_root=None,
            )
            self.assertFalse(report["ok"])
            self.assertIn("EXTERNAL_PATH_INVALID", _codes(report))

    def test_external_absolute_paths_are_rejected(self) -> None:
        cases = ["external:///absolute/path.png", "external://"]
        if os.name == "nt":
            cases.append("external://C:/Windows/win.ini")
        with tempfile.TemporaryDirectory() as temporary:
            repo, _external, manifest = _write_external_fixture(Path(temporary))
            for value in cases:
                with self.subTest(value=value):
                    manifest["image"]["path"] = value
                    report = validation.validate_manifest(
                        manifest,
                        root=repo,
                        mode="fixture",
                        repo_visibility="public",
                        external_root=None,
                    )
                    self.assertIn("EXTERNAL_PATH_INVALID", _codes(report))

    def test_external_path_requires_scheme(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo, _external, manifest = _write_external_fixture(Path(temporary))
            manifest["image"]["path"] = "image.png"
            report = validation.validate_manifest(
                manifest, root=repo, mode="fixture", repo_visibility="public"
            )
            self.assertIn("EXTERNAL_PATH_REQUIRED", _codes(report))

    def test_repo_storage_rejects_external_scheme(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            manifest = _write_repo_fixture(root)
            manifest["image"]["path"] = "external://image.png"
            report = validation.validate_manifest(
                manifest, root=root, mode="fixture", repo_visibility="public"
            )
            self.assertIn("REPO_PATH_INVALID", _codes(report))

    def test_external_symlink_escape_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            repo, external, manifest = _write_external_fixture(base)
            outside = base / "outside"
            outside.mkdir()
            _write_gray_png(outside / "secret.png")
            _make_directory_link(external / "link", outside)
            manifest["image"]["path"] = "external://link/secret.png"
            report = validation.validate_manifest(
                manifest,
                root=repo,
                mode="fixture",
                repo_visibility="public",
                external_root=external,
            )
            self.assertFalse(report["ok"])
            self.assertIn("PATH_ESCAPE", _codes(report))

    # ------------------------------------------------------------------
    # internal-only leakage
    # ------------------------------------------------------------------

    def test_internal_only_inline_annotations_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo, external, manifest = _write_external_fixture(
                Path(temporary), redistribution="internal-only"
            )
            report = validation.validate_manifest(
                manifest,
                root=repo,
                mode="fixture",
                repo_visibility="public",
                external_root=external,
            )
            self.assertFalse(report["ok"])
            self.assertIn("INTERNAL_ONLY_INLINE_ANNOTATION", _codes(report))

    def test_internal_only_empty_inline_structure_still_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo, external, manifest = _write_external_fixture(
                Path(temporary), redistribution="internal-only"
            )
            manifest["objects"][0]["holes"] = []
            manifest["objects"][0]["layer"] = 0
            report = validation.validate_manifest(
                manifest,
                root=repo,
                mode="fixture",
                repo_visibility="public",
                external_root=external,
            )
            self.assertIn("INTERNAL_ONLY_INLINE_ANNOTATION", _codes(report))

    def test_internal_only_repo_derived_path_is_rejected_when_image_is_external(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo, _external, manifest = _write_external_fixture(
                Path(temporary), redistribution="internal-only", inline=False
            )
            manifest["derived"]["gray8"] = "gray8.png"
            report = validation.validate_repository_policy(manifest, "public")
            self.assertFalse(report["ok"])
            self.assertIn(
                "INTERNAL_ONLY_PUBLIC_REPO", [issue["code"] for issue in report["errors"]]
            )

    def test_internal_only_external_only_structure_free_manifest_is_allowed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            _repo, _external, manifest = _write_external_fixture(
                Path(temporary), redistribution="internal-only", inline=False
            )
            report = validation.validate_repository_policy(manifest, "public")
            self.assertTrue(report["ok"], report["errors"])
            self.assertIn("EXTERNAL_DATA_ONLY", [issue["code"] for issue in report["warnings"]])

    # ------------------------------------------------------------------
    # Missing files
    # ------------------------------------------------------------------

    def test_missing_repo_gray8_is_an_error(self) -> None:
        self._assert_missing_repo_file("gray8.png", "DERIVED_FILE_MISSING")

    def test_missing_repo_binary_mask_is_an_error(self) -> None:
        self._assert_missing_repo_file("binary.png", "DERIVED_FILE_MISSING")

    def test_missing_repo_visible_mask_is_an_error(self) -> None:
        self._assert_missing_repo_file("visible.png", "VISIBLE_FILE_MISSING")

    def _assert_missing_repo_file(self, name: str, code: str) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            manifest = _write_repo_fixture(root)
            (root / name).unlink()
            report = validation.validate_manifest(
                manifest, root=root, mode="fixture", repo_visibility="public"
            )
            self.assertFalse(report["ok"])
            self.assertIn(code, _codes(report))

    def test_missing_external_file_is_an_error_when_root_is_provided(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo, external, manifest = _write_external_fixture(Path(temporary))
            (external / "binary.png").unlink()
            report = validation.validate_manifest(
                manifest,
                root=repo,
                mode="fixture",
                repo_visibility="public",
                external_root=external,
            )
            self.assertFalse(report["ok"])
            self.assertIn("EXTERNAL_FILE_MISSING", _codes(report))

    def test_missing_external_root_is_distinct_from_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo, _external, manifest = _write_external_fixture(Path(temporary))
            report = validation.validate_manifest(
                manifest,
                root=repo,
                mode="fixture",
                repo_visibility="public",
                external_root=None,
            )
            self.assertTrue(report["ok"], report["errors"])
            warning_codes = [issue["code"] for issue in report["warnings"]]
            self.assertIn("EXTERNAL_ROOT_NOT_PROVIDED", warning_codes)
            self.assertNotIn("EXTERNAL_FILE_MISSING", warning_codes)
            self.assertNotIn("EXTERNAL_FILE_MISSING", _codes(report))

    def test_external_directory_reference_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo, external, manifest = _write_external_fixture(Path(temporary))
            (external / "folder").mkdir()
            manifest["image"]["path"] = "external://folder"
            report = validation.validate_manifest(
                manifest,
                root=repo,
                mode="fixture",
                repo_visibility="public",
                external_root=external,
            )
            self.assertIn("EXTERNAL_FILE_MISSING", _codes(report))

    # ------------------------------------------------------------------
    # Positive controls
    # ------------------------------------------------------------------

    def test_legal_external_reference_is_accepted(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo, external, manifest = _write_external_fixture(Path(temporary))
            report = validation.validate_manifest(
                manifest,
                root=repo,
                mode="fixture",
                repo_visibility="public",
                external_root=external,
            )
            self.assertTrue(report["ok"], report["errors"])
            self.assertFalse(report["errors"])

    def test_valid_repo_fixture_is_still_accepted(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "root"
            root.mkdir()
            manifest = _write_repo_fixture(root)
            report = validation.validate_manifest(
                manifest, root=root, mode="fixture", repo_visibility="public"
            )
            self.assertTrue(report["ok"], report["errors"])


def _codes(report: dict[str, Any]) -> list[str]:
    return [issue["code"] for issue in report["errors"]]


def _make_directory_link(link: Path, target: Path) -> None:
    """Create a directory symlink, or a Windows junction when unprivileged.

    Both are reparse points that ``Path.resolve()`` follows, so the containment
    check is exercised the same way.
    """

    try:
        os.symlink(target, link, target_is_directory=True)
        return
    except (OSError, NotImplementedError) as error:
        if os.name != "nt":
            raise unittest.SkipTest(f"directory symlinks are unavailable: {error}") from error
    script = (
        "New-Item -ItemType Junction -Path '"
        + str(link).replace("'", "''")
        + "' -Target '"
        + str(target).replace("'", "''")
        + "' | Out-Null"
    )
    completed = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        raise unittest.SkipTest(
            f"junction creation is unavailable: {completed.stderr.strip() or completed.stdout}"
        )


def _write_gray_png(path: Path) -> None:
    _, np = mg._opencv()
    _write_png(path, np.full((8, 8), 220, dtype=np.uint8))


def _write_png(path: Path, image: Any) -> None:
    cv2, _ = mg._opencv()
    success, encoded = cv2.imencode(".png", image)
    if not success:
        raise AssertionError("failed to encode fixture PNG")
    path.write_bytes(encoded.tobytes())


def _sha_of(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _write_repo_fixture(root: Path) -> dict[str, Any]:
    _, np = mg._opencv()
    gray = np.full((8, 8), 220, dtype=np.uint8)
    gray[2:6, 2:6] = 40
    binary = np.where(gray < 128, 255, 0).astype(np.uint8)
    _write_png(root / "image.png", gray)
    _write_png(root / "gray8.png", gray)
    _write_png(root / "binary.png", binary)
    _write_png(root / "visible.png", binary)
    return _manifest(
        image_path="image.png",
        gray_path="gray8.png",
        binary_path="binary.png",
        visible_path="visible.png",
        image_sha=_sha_of(root / "image.png"),
        gray_sha=_sha_of(root / "gray8.png"),
        binary_sha=_sha_of(root / "binary.png"),
        storage="repo",
    )


def _write_external_fixture(
    base: Path,
    *,
    redistribution: str = "allowed",
    inline: bool = True,
) -> tuple[Path, Path, dict[str, Any]]:
    _, np = mg._opencv()
    repo = base / "repo"
    repo.mkdir()
    external = base / "external"
    external.mkdir()
    gray = np.full((8, 8), 220, dtype=np.uint8)
    gray[2:6, 2:6] = 40
    binary = np.where(gray < 128, 255, 0).astype(np.uint8)
    _write_png(external / "image.png", gray)
    _write_png(external / "gray8.png", gray)
    _write_png(external / "binary.png", binary)
    _write_png(external / "visible.png", binary)
    manifest = _manifest(
        image_path="external://image.png",
        gray_path="external://gray8.png",
        binary_path="external://binary.png",
        visible_path="external://visible.png",
        image_sha=_sha_of(external / "image.png"),
        gray_sha=_sha_of(external / "gray8.png"),
        binary_sha=_sha_of(external / "binary.png"),
        storage="external",
        redistribution=redistribution,
        inline=inline,
    )
    return repo, external, manifest


def _manifest(
    *,
    image_path: str,
    gray_path: str,
    binary_path: str,
    visible_path: str,
    image_sha: str,
    gray_sha: str,
    binary_sha: str,
    storage: str,
    redistribution: str = "allowed",
    inline: bool = True,
) -> dict[str, Any]:
    obj: dict[str, Any] = {
        "id": "obj-1",
        "visible_mask": visible_path,
        "visibility": "full",
        "completion_evidence": "none",
    }
    if inline:
        obj["complete_polygon"] = [[2, 2], [6, 2], [6, 6], [2, 6]]
        obj["holes"] = []
        obj["layer"] = 3
    return {
        "schema": validation.SCHEMA,
        "test_fixture": True,
        "source_kind": "test-fixture",
        "image": {
            "storage": storage,
            "path": image_path,
            "sha256": image_sha,
            "width": 8,
            "height": 8,
            "color_space": "sRGB",
            "bit_depth": 8,
            "exif_orientation": "applied",
        },
        "authorization": {
            "license": "TEST-ONLY",
            "rights_holder": "A-013 test fixture",
            "redistribution": redistribution,
            "evidence": "tests/test_a013.py",
        },
        "derived": {
            "gray8": gray_path,
            "gray8_sha256": gray_sha,
            "threshold": 128,
            "polarity": "dark",
            "binary_mask": binary_path,
            "binary_mask_sha256": binary_sha,
        },
        "objects": [obj],
        "frames": [{"frame_index": 0, "tick": 0}],
    }


if __name__ == "__main__":
    unittest.main()
