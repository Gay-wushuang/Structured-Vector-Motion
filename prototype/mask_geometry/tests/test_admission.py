"""Validate generated fixtures only; no synthetic sample stands in for authorized material."""

import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from PIL import Image

PROTOTYPE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROTOTYPE))
import manifest_validation as validation  # noqa: E402
from manifest_validation import validate_manifest, validate_repository_policy  # noqa: E402


class AdmissionTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name) / "materials"
        self.root.mkdir()
        self.image("source.png", [16, 128, 200, 255])
        self.image("gray.png", [16, 128, 200, 255])
        self.image("mask.png", [255, 255, 0, 0])
        self.manifest = {
            "schema": "svm-a011-real-photo-manifest-0.1",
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

    def test_source_profile_matches_png_and_jpeg(self):
        self.image("gray.png", [64] * 4)
        self.image("mask.png", [255] * 4)
        self.manifest["derived"].update(
            gray8_sha256=self.sha("gray.png"), binary_mask_sha256=self.sha("mask.png")
        )
        for format_name in ("PNG", "JPEG"):
            for mode, pixels, color in (("L", 64, "gray"), ("RGB", (64, 64, 64), "rgb")):
                with self.subTest(format=format_name, mode=mode):
                    Image.new(mode, (2, 2), pixels).save(self.root / "source.png", format_name)
                    self.manifest["image"].update(
                        sha256=self.sha("source.png"), color_space=color, bit_depth=8
                    )
                    result = self.validate()
                    self.assertEqual(result["status"], "VERIFIED", result)
                    other = "rgb" if color == "gray" else "gray"
                    self.manifest["image"]["color_space"] = other
                    self.assert_blocked("IMAGE_FORMAT_MISMATCH")

    def test_source_profile_rejects_false_declarations(self):
        for name, value in (
            ("color_space", "CMYK"),
            ("color_space", []),
            ("bit_depth", 16),
            ("bit_depth", True),
        ):
            with self.subTest(field=name, value=value):
                image = self.manifest["image"]
                original = image[name]
                image[name] = value
                self.assert_blocked("IMAGE_FORMAT")
                image[name] = original

    def test_source_profile_rejects_encoded_16_bit_before_grayscale_conversion(self):
        cv2, np = validation.mg._opencv()
        for shape, color in (((2, 2), "gray"), ((2, 2, 3), "rgb")):
            with self.subTest(color=color):
                ok, encoded = cv2.imencode(".png", np.full(shape, 1024, dtype=np.uint16))
                self.assertTrue(ok)
                self.assertEqual(encoded[24], 16)
                (self.root / "source.png").write_bytes(encoded.tobytes())
                self.manifest["image"].update(sha256=self.sha("source.png"), color_space=color)
                self.assert_blocked("IMAGE_FORMAT_MISMATCH")

    def check_derived_encoding(self, record, field, code):
        # Encode identical black/white pixels at every precision. Each pair of
        # sub-byte samples occupies the high bits of one zero-padded scanline.
        self.image("source.png", [0, 0, 255, 255])
        self.manifest["image"]["sha256"] = self.sha("source.png")
        self.image("gray.png", [0, 0, 255, 255])
        self.manifest["derived"]["gray8_sha256"] = self.sha("gray.png")
        if field == "visible_mask":
            record[field] = "visible.png"
        name = record[field]
        path = self.root / name

        def chunk(tag, data):
            return (
                struct.pack(">I", len(data))
                + tag
                + data
                + struct.pack(">I", zlib.crc32(tag + data))
            )

        for depth, color in ((8, 0), (1, 0), (2, 0), (4, 0), (16, 0), (8, 2)):
            with self.subTest(field=field, depth=depth, color=color):
                header = struct.pack(">IIBBBBB", 2, 2, depth, color, 0, 0, 0)
                bits = 2 * depth * (3 if color == 2 else 1)
                width = (bits + 7) // 8
                white = ((2**bits - 1) << (8 * width - bits)).to_bytes(width, "big")
                rows = [bytes(width), white]
                if field != "gray8":
                    rows.reverse()
                scanlines = b"".join(b"\x00" + row for row in rows)
                path.write_bytes(
                    b"\x89PNG\r\n\x1a\n"
                    + chunk(b"IHDR", header)
                    + chunk(b"IDAT", zlib.compress(scanlines))
                    + chunk(b"IEND", b"")
                )
                record[field + "_sha256"] = self.sha(name)
                with Image.open(path) as png:
                    png.load()
                result = self.validate()
                if (depth, color) == (8, 0):
                    self.assertEqual(result["status"], "VERIFIED", result)
                else:
                    self.assertEqual(result["status"], "BLOCKED", result)
                    self.assertIn(code, [issue["code"] for issue in result["errors"]])
                    self.assertFalse(any("SHA" in issue["code"] for issue in result["errors"]))

    def test_gray8_encoded_png_profile(self):
        self.check_derived_encoding(self.manifest["derived"], "gray8", "DERIVED_UNREADABLE")

    def test_binary_mask_encoded_png_profile(self):
        self.check_derived_encoding(self.manifest["derived"], "binary_mask", "BINARY_UNREADABLE")

    def test_visible_mask_encoded_png_profile(self):
        self.check_derived_encoding(
            self.manifest["objects"][0], "visible_mask", "VISIBLE_UNREADABLE"
        )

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

    def test_malformed_enum_values_are_structured_rejections(self):
        cases = [
            (
                "authorization.redistribution",
                lambda manifest: manifest["authorization"].update({"redistribution": []}),
                "REDISTRIBUTION_INVALID",
            ),
            (
                "image.storage",
                lambda manifest: manifest["image"].update({"storage": []}),
                "IMAGE_STORAGE_INVALID",
            ),
            (
                "derived.polarity",
                lambda manifest: manifest["derived"].update({"polarity": []}),
                "POLARITY_INVALID",
            ),
            (
                "objects[0].visibility",
                lambda manifest: manifest["objects"][0].update({"visibility": []}),
                "VISIBILITY_INVALID",
            ),
            (
                "test_fixture",
                lambda manifest: manifest.update({"test_fixture": "false"}),
                "TEST_FIXTURE_FLAG_INVALID",
            ),
        ]
        for field, mutate, expected_code in cases:
            with self.subTest(field=field):
                manifest = json.loads(json.dumps(self.manifest))
                mutate(manifest)
                result = validate_manifest(manifest, root=self.root, mode="fixture")
                self.assertEqual(result["status"], "BLOCKED")
                self.assertIn(expected_code, {item["code"] for item in result["errors"]})

        manifest = json.loads(json.dumps(self.manifest))
        invalid_mode = validate_manifest(manifest, root=self.root, mode=[])
        self.assertEqual(invalid_mode["status"], "BLOCKED")
        self.assertIn("INVALID_MODE", {item["code"] for item in invalid_mode["errors"]})

        invalid_visibility = validate_manifest(manifest, root=self.root, repo_visibility=[])
        self.assertEqual(invalid_visibility["status"], "BLOCKED")
        self.assertIn(
            "REPO_VISIBILITY_INVALID",
            {item["code"] for item in invalid_visibility["errors"]},
        )

        policy = validate_repository_policy(
            {"authorization": {"redistribution": []}},
            repo_visibility="public",
        )
        self.assertFalse(policy["ok"])
        self.assertIn("REDISTRIBUTION_INVALID", {item["code"] for item in policy["errors"]})

    def test_cli_rejects_duplicate_json_keys(self):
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
        path.write_text(
            '{"source_kind":"test-fixture","source_kind":"real-photo"}',
            encoding="utf-8",
        )
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["errors"][0]["code"], "MANIFEST_INVALID")

    def test_cli_rejects_nonstandard_json_numbers(self):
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
        path.write_text('{"source_kind":NaN}', encoding="utf-8")
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["errors"][0]["code"], "MANIFEST_INVALID")

    def assert_blocked(self, code):
        report = self.validate()
        self.assertEqual(report["status"], "BLOCKED", report)
        self.assertFalse(report["admission_ready"])
        self.assertIn(code, [issue["code"] for issue in report["errors"]])

    def test_nonobject_api(self):
        for value in (None, [], "text", 123):
            with self.subTest(value=value):
                self.assertEqual(validate_manifest(value, root=self.root)["status"], "BLOCKED")
                self.assertFalse(validate_repository_policy(value)["ok"])

    def test_completion_evidence_type(self):
        for value in ([], {}):
            self.manifest["objects"][0]["completion_evidence"] = value
            self.assert_blocked("EVIDENCE_INVALID")

    def test_schema_and_unknown_fields(self):
        self.manifest.pop("schema")
        self.assert_blocked("INVALID_SCHEMA")
        self.manifest["schema"] = "future"
        self.assert_blocked("INVALID_SCHEMA")
        self.manifest["schema"] = validation.SCHEMA
        for block in (self.manifest, self.manifest["objects"][0], self.manifest["derived"]):
            block["future"] = True
            self.assert_blocked("UNKNOWN_FIELD")
            del block["future"]

    def test_visible_dimensions(self):
        obj = self.manifest["objects"][0]
        for size in ((1, 2), (3, 3)):
            Image.new("L", size, 255).save(self.root / "visible.png")
            obj.update(visible_mask="visible.png", visible_mask_sha256=self.sha("visible.png"))
            self.assert_blocked("VISIBLE_DIMENSIONS")

    def test_visible_digest_binds_bytes(self):
        obj = self.manifest["objects"][0]
        obj.update(visible_mask="mask.png", visible_mask_sha256=self.sha("mask.png"))
        self.assertEqual(self.validate()["status"], "VERIFIED")
        obj["visible_mask_sha256"] = self.sha("gray.png")
        self.assert_blocked("VISIBLE_SHA_MISMATCH")
        del obj["visible_mask_sha256"]
        self.assert_blocked("VISIBLE_MASK_SHA_REQUIRED")

    def test_visible_mask_must_belong_to_its_own_object(self):
        obj = self.manifest["objects"][0]
        obj.update(visible_mask="mask.png", visible_mask_sha256=self.sha("mask.png"))
        second = dict(obj, id="fixture-2", complete_polygon=[[0, 1], [2, 1], [2, 2], [0, 2]])
        self.manifest["objects"].append(second)
        report = self.validate()
        self.assertEqual(report["status"], "BLOCKED", report)
        self.assertFalse(report["admission_ready"])
        self.assertEqual(
            [(issue["code"], issue["path"]) for issue in report["errors"]],
            [("VISIBLE_OUTSIDE_OBJECT", "objects[1].visible_mask")],
        )

    def test_visible_mask_uses_pixel_centers_and_excludes_holes_and_boundaries(self):
        obj = self.manifest["objects"][0]
        self.image("visible.png", [0, 255, 0, 0])
        obj.update(
            visible_mask="visible.png",
            visible_mask_sha256=self.sha("visible.png"),
            visibility="occluded",
            completion_evidence="manual",
            completion_note="generated fixture",
            annotator="fixture",
            complete_polygon=[[0, 0], [2, 0], [2, 2], [0, 2]],
        )
        obj["holes"] = [[[0.25, 0.25], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75]]]
        result = self.validate()
        self.assertEqual(result["status"], "VERIFIED", result)
        self.assertFalse(result["admission_ready"])

        for hole in (
            [[1.25, 0.25], [1.75, 0.25], [1.75, 0.75], [1.25, 0.75]],
            [[1.5, 0.25], [1.75, 0.25], [1.75, 0.75], [1.5, 0.75]],
        ):
            with self.subTest(hole=hole):
                obj["holes"] = [hole]
                self.assert_blocked("VISIBLE_OUTSIDE_OBJECT")
        del obj["holes"]
        obj["complete_polygon"] = [[0, 0], [1.5, 0], [1.5, 2], [0, 2]]
        self.assert_blocked("VISIBLE_OUTSIDE_OBJECT")

    def test_visible_mask_still_requires_global_foreground(self):
        obj = self.manifest["objects"][0]
        obj["complete_polygon"] = [[0, 0], [2, 0], [2, 2], [0, 2]]
        self.image("visible.png", [0, 0, 255, 0])
        obj.update(visible_mask="visible.png", visible_mask_sha256=self.sha("visible.png"))
        self.assert_blocked("VISIBLE_NOT_SUBSET")

    def test_invalid_rings(self):
        obj = self.manifest["objects"][0]
        for value in (float("inf"), float("nan"), 2**53 + 1, 10**400):
            obj["complete_polygon"] = [[0, 0], [value, 0], [0, 1]]
            self.assert_blocked("ANNOTATION_GEOMETRY")
        obj["complete_polygon"] = [[0, 0], [2, 2], [0, 2], [2, 0]]
        self.assert_blocked("ANNOTATION_GEOMETRY")
        obj["complete_polygon"] = [[0, 0], [2, 0], [2, 2], [0, 2]]
        hole = [[0.2, 0.2], [1, 0.2], [1, 1], [0.2, 1]]
        for dx in (0.4, 0.8):
            obj["holes"] = [hole, [[x + dx, y] for x, y in hole]]
            self.assert_blocked("ANNOTATION_GEOMETRY")

    def test_declared_paths(self):
        for value in ("../file", "folder/file:stream", "NUL.png", "dir/COM1.txt"):
            self.manifest["image"]["path"] = value
            self.assert_blocked("PATH_ESCAPE")

    def pin_root(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        pinned = validation._pin_root(self.root, stack)
        self.assertIsNotNone(pinned)
        return pinned

    def replace_root(self):
        # Move each leaf back unchanged. A file-only identity check would still pass.
        old = self.root.with_name("original")
        before = self.root.stat()
        source = (self.root / "source.png").stat()
        self.root.rename(old)
        self.root.mkdir()
        for leaf in old.iterdir():
            leaf.rename(self.root / leaf.name)
        self.assertEqual(before.st_dev, self.root.stat().st_dev)
        self.assertNotEqual(before.st_ino, self.root.stat().st_ino)
        self.assertTrue(os.path.samestat(source, (self.root / "source.png").stat()))

    def test_root_replaced_after_resolution_before_read(self):
        read = validation._read_checked_bytes

        def swap(path, *args):
            if path.name == "source.png":
                self.replace_root()
            return read(path, *args)

        with (
            patch.object(validation, "_read_checked_bytes", side_effect=swap),
            patch.object(
                validation, "_read_bytes", side_effect=AssertionError("root changed before read")
            ),
        ):
            self.assert_blocked("PATH_ESCAPE")

    def test_root_replaced_after_read_before_decode(self):
        read = validation._read_bytes

        def swap(path, *args, **kwargs):
            data = read(path, *args, **kwargs)
            self.assertIsNotNone(data)
            self.replace_root()
            return data

        with (
            patch.object(validation, "_read_bytes", side_effect=swap),
            patch.object(
                validation,
                "_decode_gray_bytes",
                side_effect=AssertionError("root changed after read"),
            ),
        ):
            self.assert_blocked("PATH_ESCAPE")

    def test_root_replaced_between_image_and_derivatives(self):
        image = validation._validate_image

        def swap(*args):
            decoded = image(*args)
            self.assertIsNotNone(decoded)
            self.replace_root()
            return decoded

        with patch.object(validation, "_validate_image", side_effect=swap):
            self.assert_blocked("ROOT_CHANGED")

    def test_external_root_replaced_before_visible_mask(self):
        repo = self.root.with_name("repo")
        repo.mkdir()
        image = self.manifest["image"]
        image.update(storage="external", path="external://source.png")
        self.manifest["derived"].update(
            gray8="external://gray.png", binary_mask="external://mask.png"
        )
        self.manifest["objects"][0].update(
            visible_mask="external://mask.png", visible_mask_sha256=self.sha("mask.png")
        )

        def validate():
            return validate_manifest(
                self.manifest, root=repo, external_root=self.root, mode="fixture"
            )

        self.assertEqual(validate()["status"], "VERIFIED")
        derived = validation._validate_derived

        def swap(*args):
            mask = derived(*args)
            self.assertIsNotNone(mask)
            self.replace_root()
            return mask

        with patch.object(validation, "_validate_derived", side_effect=swap):
            result = validate()
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("ROOT_CHANGED", [issue["code"] for issue in result["errors"]])

    def test_simulated_volume_change_with_same_directory_id(self):
        # Only the volume component of the native identity query is simulated.
        query = validation._directory_identity
        resolve = validation._resolve_inside

        def changed_volume(handle):
            volume, directory = query(handle)
            return volume ^ 1, directory

        def changed_at_resolution(*args):
            with patch.object(validation, "_directory_identity", side_effect=changed_volume):
                return resolve(*args)

        with patch.object(validation, "_resolve_inside", side_effect=changed_at_resolution):
            self.assert_blocked("ROOT_CHANGED")

    def test_unavailable_root_identity_fails_closed(self):
        with patch.object(validation, "_directory_identity", side_effect=OSError("unavailable")):
            self.assert_blocked("ROOT_INVALID")

    def test_external_root_separation(self):
        nested = self.root / "nested"
        nested.mkdir()
        for other in (self.root, nested, self.root.parent):
            report = validate_manifest(
                self.manifest, root=self.root, external_root=other, mode="fixture"
            )
            self.assertIn("EXTERNAL_ROOT_INVALID", [e["code"] for e in report["errors"]])

    def test_link_component_rejected(self):
        with tempfile.TemporaryDirectory() as outside:
            inside = self.root / "inside"
            inside.mkdir()
            for target in (inside, Path(outside)):
                with self.subTest(target=target):
                    self.assert_link_rejected(target)
        self.assertEqual(self.validate()["status"], "VERIFIED")

    def assert_link_rejected(self, target):
        (target / "image.png").write_bytes((self.root / "source.png").read_bytes())
        link = self.root / f"alias-{target.name}"
        if os.name == "nt":
            subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "New-Item -ItemType Junction -Path $env:A19_LINK "
                    "-Target $env:A19_TARGET -ErrorAction Stop | Out-Null",
                ],
                check=True,
                env=os.environ | {"A19_LINK": str(link), "A19_TARGET": str(target)},
            )
        else:
            link.symlink_to(target, target_is_directory=True)
        relative = f"{link.name}/image.png"
        checked = validation._resolve_inside(self.pin_root(), relative, "PATH_ESCAPE")
        self.assertEqual(checked.message, "linked or ambiguous path")
        self.manifest["image"]["path"] = relative
        self.assert_blocked("PATH_ESCAPE")
        self.manifest["image"]["path"] = "source.png"

    @unittest.skipUnless(os.name == "nt", "requires Windows short paths")
    def test_windows_cli_accepts_long_and_short_local_paths(self):
        import ctypes
        from ctypes import wintypes

        long_root = self.root / "fixture material directory"
        long_root.mkdir()
        for name in ("source.png", "gray.png", "mask.png"):
            (long_root / name).write_bytes((self.root / name).read_bytes())
        long_manifest = self.root / "photo admission manifest.json"
        long_manifest.write_text(json.dumps(self.manifest), encoding="utf-8")
        short_name = ctypes.WinDLL("kernel32", use_last_error=True).GetShortPathNameW
        short_name.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
        short_name.restype = wintypes.DWORD

        def alias(path):
            buffer = ctypes.create_unicode_buffer(32768)
            length = short_name(str(path), buffer, len(buffer))
            if not 0 < length < len(buffer):
                self.skipTest("Windows volume did not provide a short path")
            result = Path(buffer.value)
            if result.name == path.name:
                self.skipTest("Windows volume did not create an 8.3 alias")
            self.assertTrue(result.samefile(path))
            return result

        manifests = (long_manifest, alias(long_manifest))
        roots = (long_root, alias(long_root))
        for payload, code, state in (
            (json.dumps(self.manifest), 0, "VERIFIED"),
            ("{", 1, "BLOCKED"),
        ):
            long_manifest.write_text(payload, encoding="utf-8")
            for manifest in manifests:
                for root in roots:
                    with self.subTest(code=code, manifest=manifest.name, root=root.name):
                        result = subprocess.run(
                            [
                                sys.executable,
                                str(PROTOTYPE / "manifest_validation.py"),
                                str(manifest),
                                "--root",
                                str(root),
                                "--mode",
                                "fixture",
                            ],
                            capture_output=True,
                            text=True,
                            check=False,
                        )
                        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                        self.assertTrue(result.stdout, result.stderr)
                        report = json.loads(result.stdout)
                        self.assertEqual(report["status"], state, report)
                        self.assertFalse(report["admission_ready"])
                        if code:
                            self.assertEqual(report["errors"][0]["code"], "MANIFEST_INVALID")

    @unittest.skipUnless(os.name == "nt", "requires Windows final-handle validation")
    def test_windows_rejects_a_different_opened_target_before_reading(self):
        path = self.root / "source.png"
        other = self.root / "gray.png"
        expected = path.lstat()
        self.assertIsNotNone(validation._read_bytes(path, expected))
        actual_open = os.open
        with (
            patch.object(os, "open", side_effect=lambda _, flags: actual_open(other, flags)),
            patch.object(
                validation, "_windows_handle_matches", wraps=validation._windows_handle_matches
            ) as handle_check,
            patch.object(os, "fdopen", side_effect=AssertionError("must reject before reading")),
        ):
            self.assertIsNone(validation._read_bytes(path, expected))
        handle_check.assert_called_once()

    def test_file_identity_changed_since_resolution(self):
        path = self.root / "source.png"
        checked = validation._resolve_inside(self.pin_root(), path.name, "PATH_ESCAPE")
        self.assertEqual(checked.status, "resolved", checked)
        self.assertIsNotNone(checked.info)
        self.assertEqual(validation._read_bytes(path, checked.info), path.read_bytes())
        replacement = self.root / "copy.png"
        replacement.write_bytes(path.read_bytes())
        replacement.replace(path)
        self.assertIsNone(validation._read_bytes(path, checked.info))

    def test_resource_limits_before_decode_or_read(self):
        path = self.root / "large"
        with path.open("wb") as f:
            f.truncate(16 * 1024 * 1024 + 1)
        with patch.object(os, "open", side_effect=AssertionError("must reject before open")):
            self.assertIsNone(validation._read_bytes(path))
        Image.new("L", (2000, 2001)).save(self.root / "source.png")
        self.manifest["image"]["sha256"] = self.sha("source.png")
        self.assert_blocked("IMAGE_UNREADABLE")

    def test_corrupt_or_nonregular_source(self):
        self.manifest["image"]["path"] = "directory"
        (self.root / "directory").mkdir()
        self.assert_blocked("IMAGE_MISSING_FILE")
        (self.root / "source.png").write_bytes(b"damaged")
        self.manifest["image"].update(path="source.png", sha256=self.sha("source.png"))
        self.assert_blocked("IMAGE_UNREADABLE")

    def test_admission_requires_review_before_material_io(self):
        with patch.object(validation, "_read_bytes", side_effect=AssertionError("unexpected read")):
            result = validate_manifest(self.manifest, root=self.root)
            self.assertIn("AUTHORIZATION_NOT_REVIEWED", [e["code"] for e in result["errors"]])
            self.assertFalse(result["admission_ready"])
            self.manifest["authorization"]["redistribution"] = "denied"
            self.assert_blocked("REDISTRIBUTION_DENIED")

    def test_cli_invalid_encoding_and_infinity(self):
        path = self.root / "invalid.json"
        for data in (bytes([255]), b'{"value":Infinity}', b'{"value":-Infinity}'):
            path.write_bytes(data)
            proc = subprocess.run(
                [sys.executable, str(PROTOTYPE / "manifest_validation.py"), str(path)],
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertEqual(json.loads(proc.stdout)["errors"][0]["code"], "MANIFEST_INVALID")
