"""Executable admission validator for real-photo manifests (A-012/A-013.1).

This validator is intentionally outside the SVM Core. It does not create
Document state. It enforces authorization, repository-visibility, completion
evidence, and annotation-structure rules before any real photo can be used in
an A-domain experiment.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import re
import stat
import sys
from contextlib import ExitStack, suppress
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from typing import Any, TypeGuard

import mask_geometry as mg
from PIL import Image, UnidentifiedImageError
from shapely import contains_xy
from shapely.errors import GEOSException
from shapely.geometry import Polygon

MAX_INPUT_BYTES = 16 * 1024 * 1024
MAX_IMAGE_PIXELS = 4_000_000
# GEOS represents coordinates as binary64.
MAX_EXACT_COORDINATE = (1 << 53) - 1

SCHEMA = "svm-a011-real-photo-manifest-0.1"
SHA256_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
VISIBILITIES = {"full", "occluded", "cropped", "unknown"}
EVIDENCE_TYPES = {"none", "manual", "external"}
REDISTRIBUTIONS = {"allowed", "internal-only", "denied"}
EXTERNAL_PREFIX = "external://"
INTERNAL_ONLY_INLINE_FIELDS = (
    "complete_polygon",
    "holes",
    "layer",
    "completion_note",
)


# Deployment-owned approval of the complete canonical manifest after rights review.
# This public checkout has no independently substantiated real-photo grant.
REVIEWED_GRANTS: dict[str, str] = {}  # canonical manifest SHA -> reviewed grant file SHA
FIELDS = {
    "manifest": (
        "schema source_kind test_fixture image authorization capture derived objects frames"
    ),
    "authorization": "license rights_holder evidence redistribution",
    "capture": "camera lens scale",
    "image": "storage path sha256 width height color_space bit_depth exif_orientation",
    "derived": "gray8 gray8_sha256 threshold polarity binary_mask binary_mask_sha256",
    "objects": (
        "id visible_mask visible_mask_sha256 visibility complete_polygon holes layer "
        "completion_evidence completion_note annotator completion_source completion_sha256"
    ),
    "frames": "frame_index tick",
}


class _MaterialIntegrityFailure(Exception):
    """Stop the material walk immediately; the structured error is already recorded."""


def _verify_snapshot(
    content: bytes, expected: Any, errors: list[dict[str, str]], code: str, field: str
) -> None:
    if _content_sha(content) != expected:
        _error(errors, code, field, "material bytes do not match the declared digest")
        raise _MaterialIntegrityFailure


def _check_fields(
    manifest: dict[str, Any], errors: list[dict[str, str]], *, require_schema: bool = True
) -> None:
    def check(block: Any, kind: str, path: str) -> None:
        if not isinstance(block, dict):
            _error(errors, "INVALID_RECORD", path, "expected an object")
            return
        if kind == "capture" and any(isinstance(v, (dict, list)) for v in block.values()):
            _error(errors, "INVALID_RECORD", path, "capture fields require scalar values")
        for key in sorted(block.keys() - set(FIELDS[kind].split()), key=str):
            _error(errors, "UNKNOWN_FIELD", f"{path}.{key}", "unrecognized manifest field")

    check(manifest, "manifest", "$")
    if (require_schema or "schema" in manifest) and manifest.get("schema") != SCHEMA:
        _error(errors, "INVALID_SCHEMA", "schema", "unrecognized manifest version")
    for key in ("authorization", "capture", "image", "derived"):
        if key in manifest:
            check(manifest[key], key, key)
    for key in ("objects", "frames"):
        records = manifest.get(key, [])
        if isinstance(records, list):
            for index, record in enumerate(records):
                check(record, key, f"{key}[{index}]")
        else:
            _error(errors, "INVALID_RECORD", key, "expected an array")


@dataclass(frozen=True)
class _TrustedRoot:
    """Directory handle and immutable identity scoped to one manifest validation."""

    original: Path
    canonical: Path
    handle: int
    identity: tuple[int, int]
    info: os.stat_result


@dataclass(frozen=True)
class _PathResolution:
    """Outcome of admitting one declared path.

    ``status`` is one of ``resolved``, ``missing`` (empty field),
    ``external-unverified`` (valid ``external://`` reference but no external
    root) or ``invalid`` (unsafe or inconsistent declaration).
    """

    status: str
    path: Path | None = None
    code: str | None = None
    message: str | None = None
    info: os.stat_result | None = None


def validate_manifest(
    manifest: dict[str, Any],
    *,
    root: Path,
    mode: str = "admission",
    repo_visibility: str = "public",
    external_root: Path | None = None,
) -> dict[str, Any]:
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    unverified: list[dict[str, str]] = []
    if not isinstance(manifest, dict):
        _error(errors, "MANIFEST_INVALID", "manifest", "expected an object")
    else:
        _check_fields(manifest, errors)
        _validate_source(manifest, mode, errors)
        _validate_authorization(manifest, errors)
        _validate_repository_policy(manifest, repo_visibility, errors, warnings)
    if mode == "admission":
        _error(
            errors,
            "AUTHORIZATION_NOT_REVIEWED",
            "authorization",
            "independent approval required before reading material",
        )
    with ExitStack() as stack, suppress(_MaterialIntegrityFailure):
        repo = None
        external = None
        if not errors:
            repo = _pin_root(root, stack)
            if repo is None:
                _error(errors, "ROOT_INVALID", "root", "cannot verify repository directory")
            elif external_root is not None:
                external = _pin_root(external_root, stack)
                if (
                    external is None
                    or not external_root.is_absolute()
                    or external.identity == repo.identity
                    or not _valid_external_root(external.canonical, repo.canonical)
                ):
                    _error(
                        errors,
                        "EXTERNAL_ROOT_INVALID",
                        "external_root",
                        "expected a separate local directory",
                    )
        if repo is not None and not errors:
            image = _validate_image(manifest, repo, external, mode, unverified, errors, warnings)
            binary = _validate_derived(
                manifest, repo, external, image, mode, unverified, errors, warnings
            )
            _validate_objects(
                manifest,
                repo,
                external,
                image,
                binary,
                mode,
                repo_visibility,
                unverified,
                errors,
                warnings,
            )
            _validate_frames(manifest, errors)
            for field, directory in (("root", repo), ("external_root", external)):
                if directory is not None and not _root_matches(directory):
                    _error(
                        errors, "ROOT_CHANGED", field, "directory identity changed or unavailable"
                    )
    if errors:
        status = "BLOCKED"
    elif unverified:
        status = "UNVERIFIED"
    else:
        status = "VERIFIED"
    ok = not errors and (mode != "admission" or status == "VERIFIED")
    return {
        "ok": ok,
        "status": status,
        "verified": status == "VERIFIED",
        # The manifest is self-reported. This process cannot authenticate consent.
        "admission_ready": False,
        "human_authorization": "not_checked" if mode == "admission" else "not_applicable",
        "mode": mode,
        "repo_visibility": repo_visibility,
        "unverified_reasons": unverified,
        "errors": errors,
        "warnings": warnings,
    }


def validate_repository_policy(
    manifest: dict[str, Any], repo_visibility: str = "public"
) -> dict[str, Any]:
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    if not isinstance(manifest, dict):
        _error(errors, "MANIFEST_INVALID", "manifest", "expected an object")
        return {"ok": False, "errors": errors, "warnings": warnings}
    _check_fields(manifest, errors, require_schema=False)
    _validate_policy_authorization(manifest, errors)
    _validate_repository_policy(manifest, repo_visibility, errors, warnings)
    return {"ok": not errors, "errors": errors, "warnings": warnings}


def _validate_source(manifest: dict[str, Any], mode: str, errors: list[dict[str, str]]) -> None:
    if not isinstance(mode, str) or mode not in {"admission", "fixture"}:
        _error(errors, "INVALID_MODE", "mode", f"unknown mode {mode}")
        return
    source_kind = manifest.get("source_kind")
    test_fixture_value = manifest.get("test_fixture", False)
    if "test_fixture" in manifest and type(test_fixture_value) is not bool:
        _error(
            errors,
            "TEST_FIXTURE_FLAG_INVALID",
            "test_fixture",
            "test_fixture must be a boolean when provided",
        )
        test_fixture = False
    else:
        test_fixture = test_fixture_value is True
    if source_kind == "naturalistic-synthetic":
        _error(
            errors, "SYNTHETIC_NOT_REAL", "source_kind", "synthetic data cannot be admitted as real"
        )
        return
    if mode == "admission":
        if source_kind != "real-photo":
            _error(
                errors, "NOT_REAL_PHOTO", "source_kind", "admission requires source_kind=real-photo"
            )
        if test_fixture:
            _error(
                errors,
                "TEST_FIXTURE_NOT_ADMITTED",
                "test_fixture",
                "test fixtures cannot be admitted",
            )
    else:
        if not test_fixture:
            _error(
                errors,
                "FIXTURE_FLAG_REQUIRED",
                "test_fixture",
                "fixture mode requires test_fixture=true",
            )
        if source_kind != "test-fixture":
            _error(
                errors,
                "FAKE_REAL_FIXTURE",
                "source_kind",
                "fixture mode requires source_kind=test-fixture, not real-photo",
            )


def _validate_authorization(manifest: dict[str, Any], errors: list[dict[str, str]]) -> None:
    authorization = manifest.get("authorization")
    if not isinstance(authorization, dict):
        _error(errors, "AUTHORIZATION_MISSING", "authorization", "authorization is required")
        return
    for key in ("license", "rights_holder", "evidence"):
        if not _non_empty(authorization.get(key)):
            _error(errors, "AUTHORIZATION_FIELD", f"authorization.{key}", "value is required")
    redistribution = authorization.get("redistribution")
    if not isinstance(redistribution, str) or redistribution not in REDISTRIBUTIONS:
        _error(
            errors,
            "REDISTRIBUTION_INVALID",
            "authorization.redistribution",
            "must be allowed/internal-only/denied",
        )
    if redistribution == "denied":
        _error(
            errors,
            "REDISTRIBUTION_DENIED",
            "authorization.redistribution",
            "denied data cannot be used",
        )


def _validate_policy_authorization(manifest: dict[str, Any], errors: list[dict[str, str]]) -> None:
    """Reject denied or unknown redistribution at the standalone policy gate.

    The policy entry point is not a full admission validator, so it does not
    require every authorization field. It must still refuse records that are
    explicitly denied or whose redistribution status is unknown.
    """

    authorization = manifest.get("authorization")
    if not isinstance(authorization, dict):
        _error(errors, "AUTHORIZATION_MISSING", "authorization", "authorization is required")
        return
    redistribution = authorization.get("redistribution")
    if not isinstance(redistribution, str) or redistribution not in REDISTRIBUTIONS:
        _error(
            errors,
            "REDISTRIBUTION_INVALID",
            "authorization.redistribution",
            "must be allowed/internal-only/denied",
        )
    elif redistribution == "denied":
        _error(
            errors,
            "REDISTRIBUTION_DENIED",
            "authorization.redistribution",
            "denied data cannot be used",
        )


def _validate_repository_policy(
    manifest: dict[str, Any],
    repo_visibility: str,
    errors: list[dict[str, str]],
    warnings: list[dict[str, str]],
) -> None:
    if not isinstance(repo_visibility, str) or repo_visibility not in {"public", "internal"}:
        _error(errors, "REPO_VISIBILITY_INVALID", "repo_visibility", "must be public or internal")
        return
    authorization = manifest.get("authorization")
    redistribution = (
        authorization.get("redistribution") if isinstance(authorization, dict) else None
    )
    if repo_visibility != "public" or redistribution == "allowed":
        return
    repo_paths = _repository_paths(manifest)
    inline_paths = _inline_annotation_paths(manifest)
    if repo_paths:
        _error(
            errors,
            "INTERNAL_ONLY_PUBLIC_REPO",
            "image.path",
            f"non-allowed data cannot be committed to a public repo: {', '.join(repo_paths)}",
        )
    if inline_paths:
        _error(
            errors,
            "INTERNAL_ONLY_INLINE_ANNOTATION",
            "objects",
            "non-allowed structure or content annotations cannot be inlined in a public repo "
            "manifest: " + ", ".join(inline_paths),
        )
    if not repo_paths and not inline_paths:
        _warning(
            warnings,
            "EXTERNAL_DATA_ONLY",
            "image.path",
            "non-allowed data is external; public repo contains no image/annotation bytes",
        )


def _validate_image(
    manifest: dict[str, Any],
    root: _TrustedRoot,
    external_root: _TrustedRoot | None,
    mode: str,
    unverified: list[dict[str, str]],
    errors: list[dict[str, str]],
    warnings: list[dict[str, str]],
) -> tuple[int, int, Any] | None:
    image = manifest.get("image")
    if not isinstance(image, dict):
        _error(errors, "IMAGE_MISSING", "image", "image block is required")
        return None
    storage = image.get("storage")
    if not isinstance(storage, str) or storage not in {"repo", "external"}:
        _error(errors, "IMAGE_STORAGE_INVALID", "image.storage", "must be repo/external")
    width, height = image.get("width"), image.get("height")
    if not _positive_int(width) or not _positive_int(height):
        _error(errors, "IMAGE_DIMENSIONS", "image", "positive width/height required")
        return None
    color_space, bit_depth = image.get("color_space"), image.get("bit_depth")
    if not isinstance(color_space, str) or color_space not in ("gray", "rgb"):
        _error(errors, "IMAGE_FORMAT", "image.color_space", "expected gray or rgb")
        return None
    if type(bit_depth) is not int or bit_depth != 8:
        _error(errors, "IMAGE_FORMAT", "image.bit_depth", "expected 8 bits per channel")
        return None
    if not _sha(image.get("sha256")):
        _error(errors, "IMAGE_SHA", "image.sha256", "sha256:<64-hex> required")
    resolution = _resolve_path(image.get("path"), root, external_root, storage)
    if resolution.status == "invalid":
        _error(
            errors,
            resolution.code or "IMAGE_PATH",
            "image.path",
            resolution.message or "image path is not allowed",
        )
        return None
    if resolution.status == "missing":
        _error(errors, "IMAGE_PATH", "image.path", "path is required")
        return None
    if resolution.status == "external-unverified":
        _mark_unverified(unverified, "image.path", "external root is not provided")
        if mode == "admission":
            _error(
                errors,
                "EXTERNAL_ROOT_REQUIRED",
                "image.path",
                "admission cannot verify external bytes without --external-root",
            )
        else:
            _warning(
                warnings,
                "EXTERNAL_ROOT_NOT_PROVIDED",
                "image.path",
                "external root is not provided; image bytes cannot be verified",
            )
        return None
    if resolution.path is None:
        _error(errors, "IMAGE_PATH", "image.path", "path could not be resolved")
        return None
    path = resolution.path
    if resolution.info is None or not stat.S_ISREG(resolution.info.st_mode):
        if storage == "external":
            _error(
                errors,
                "EXTERNAL_FILE_MISSING",
                "image.path",
                "external image is missing under the configured external root",
            )
        else:
            _error(errors, "IMAGE_MISSING_FILE", "image.path", "repo image is missing")
        return None
    base = external_root if storage == "external" else root
    if base is None:
        return None
    content = _read_checked_bytes(
        path, base, errors, "image.path", "IMAGE_UNREADABLE", resolution.info
    )
    if content is None:
        return None
    _verify_snapshot(content, image.get("sha256"), errors, "IMAGE_SHA_MISMATCH", "image.sha256")
    try:
        decoded = _decode_gray_bytes(content, source_color_space=color_space)
    except _SourceFormatMismatch as error:
        _error(errors, "IMAGE_FORMAT_MISMATCH", "image", str(error))
        return None
    if decoded is None:
        _error(errors, "IMAGE_UNREADABLE", "image.path", "image could not be decoded")
        return None
    if (decoded.shape[1], decoded.shape[0]) != (width, height):
        _error(errors, "IMAGE_DIMENSION_MISMATCH", "image", "declared dimensions do not match")
    return width, height, decoded


def _validate_derived(
    manifest: dict[str, Any],
    root: _TrustedRoot,
    external_root: _TrustedRoot | None,
    image: tuple[int, int, Any] | None,
    mode: str,
    unverified: list[dict[str, str]],
    errors: list[dict[str, str]],
    warnings: list[dict[str, str]],
) -> Any | None:
    derived = manifest.get("derived")
    if not isinstance(derived, dict):
        _error(errors, "DERIVED_MISSING", "derived", "derived block is required")
        return None
    threshold = derived.get("threshold")
    if type(threshold) is not int or not 0 <= threshold <= 255:
        _error(errors, "THRESHOLD_INVALID", "derived.threshold", "integer in [0,255] required")
    polarity_value = derived.get("polarity")
    if not isinstance(polarity_value, str) or polarity_value not in {"dark", "light"}:
        _error(errors, "POLARITY_INVALID", "derived.polarity", "dark/light required")
    for key in ("gray8", "gray8_sha256", "binary_mask", "binary_mask_sha256"):
        if not _non_empty(derived.get(key)):
            _error(errors, "DERIVED_FIELD", f"derived.{key}", "value is required")
    for key in ("gray8_sha256", "binary_mask_sha256"):
        if not _sha(derived.get(key)):
            _error(errors, "DERIVED_SHA", f"derived.{key}", "sha256:<64-hex> required")
    image_block = manifest.get("image")
    storage = image_block.get("storage") if isinstance(image_block, dict) else "repo"
    base = external_root if storage == "external" else root
    gray_image = None
    gray_resolution = _resolve_path(derived.get("gray8"), root, external_root, storage)
    if gray_resolution.status == "invalid":
        _error(
            errors,
            gray_resolution.code or "DERIVED_PATH",
            "derived.gray8",
            gray_resolution.message or "path is not allowed",
        )
    elif gray_resolution.status == "external-unverified":
        _mark_unverified(unverified, "derived.gray8", "external root is not provided")
        if mode == "admission":
            _error(
                errors,
                "EXTERNAL_ROOT_REQUIRED",
                "derived.gray8",
                "admission cannot verify external bytes without --external-root",
            )
        else:
            _warning(
                warnings,
                "EXTERNAL_ROOT_NOT_PROVIDED",
                "derived.gray8",
                "external root is not provided; bytes cannot be verified",
            )
    elif gray_resolution.status == "resolved" and gray_resolution.path is not None:
        gray_path = gray_resolution.path
        if gray_resolution.info is None or not stat.S_ISREG(gray_resolution.info.st_mode):
            _error(
                errors,
                "EXTERNAL_FILE_MISSING" if storage == "external" else "DERIVED_FILE_MISSING",
                "derived.gray8",
                "declared gray8 file is missing",
            )
        else:
            if base is None:
                return None
            gray_bytes = _read_checked_bytes(
                gray_path, base, errors, "derived.gray8", "DERIVED_UNREADABLE", gray_resolution.info
            )
            if gray_bytes is not None:
                _verify_snapshot(
                    gray_bytes,
                    derived.get("gray8_sha256"),
                    errors,
                    "GRAY_SHA_MISMATCH",
                    "derived.gray8_sha256",
                )
                gray_image = _decode_gray_bytes(gray_bytes, derived=True)
                if gray_image is None:
                    _error(
                        errors,
                        "DERIVED_UNREADABLE",
                        "derived.gray8",
                        "gray8 image could not be decoded",
                    )
                elif image is not None and (gray_image.shape[1], gray_image.shape[0]) != (
                    image[0],
                    image[1],
                ):
                    _error(
                        errors,
                        "GRAY_DIMENSIONS",
                        "derived.gray8",
                        "gray8 dimensions do not match image",
                    )
    binary_resolution = _resolve_path(derived.get("binary_mask"), root, external_root, storage)
    if binary_resolution.status == "invalid":
        _error(
            errors,
            binary_resolution.code or "DERIVED_PATH",
            "derived.binary_mask",
            binary_resolution.message or "path is not allowed",
        )
        return None
    if binary_resolution.status == "external-unverified":
        _mark_unverified(unverified, "derived.binary_mask", "external root is not provided")
        if mode == "admission":
            _error(
                errors,
                "EXTERNAL_ROOT_REQUIRED",
                "derived.binary_mask",
                "admission cannot verify external bytes without --external-root",
            )
        else:
            _warning(
                warnings,
                "EXTERNAL_ROOT_NOT_PROVIDED",
                "derived.binary_mask",
                "external root is not provided; bytes cannot be verified",
            )
        return None
    if binary_resolution.path is None:
        return None
    binary_path = binary_resolution.path
    if binary_resolution.info is None or not stat.S_ISREG(binary_resolution.info.st_mode):
        _error(
            errors,
            "EXTERNAL_FILE_MISSING" if storage == "external" else "DERIVED_FILE_MISSING",
            "derived.binary_mask",
            "declared binary mask file is missing",
        )
        return None
    if base is None:
        return None
    binary_bytes = _read_checked_bytes(
        binary_path,
        base,
        errors,
        "derived.binary_mask",
        "BINARY_UNREADABLE",
        binary_resolution.info,
    )
    if binary_bytes is None:
        return None
    _verify_snapshot(
        binary_bytes,
        derived.get("binary_mask_sha256"),
        errors,
        "BINARY_SHA_MISMATCH",
        "derived.binary_mask_sha256",
    )
    binary = _decode_gray_bytes(binary_bytes, derived=True)
    if binary is None:
        _error(
            errors, "BINARY_UNREADABLE", "derived.binary_mask", "binary mask could not be decoded"
        )
        return None
    if not _is_binary(binary):
        _error(errors, "BINARY_VALUES", "derived.binary_mask", "mask must contain only 0/255")
    if image is not None and (binary.shape[1], binary.shape[0]) != (image[0], image[1]):
        _error(
            errors, "BINARY_DIMENSIONS", "derived.binary_mask", "mask dimensions do not match image"
        )
    _, np = mg._opencv()
    if image is not None and gray_image is not None and not np.array_equal(gray_image, image[2]):
        _error(errors, "GRAY_DERIVATION", "derived.gray8", "does not match decoded original pixels")
    polarity = derived.get("polarity")
    if gray_image is not None and type(threshold) is int and 0 <= threshold <= 255:
        if polarity in ("dark", "light"):
            selected = gray_image <= threshold if polarity == "dark" else gray_image > threshold
            if not np.array_equal(binary == 255, selected):
                _error(
                    errors, "MASK_DERIVATION", "derived.binary_mask", "threshold/polarity mismatch"
                )
    return binary


def _validate_objects(
    manifest: dict[str, Any],
    root: _TrustedRoot,
    external_root: _TrustedRoot | None,
    image: tuple[int, int, Any] | None,
    binary: Any | None,
    mode: str,
    repo_visibility: str,
    unverified: list[dict[str, str]],
    errors: list[dict[str, str]],
    warnings: list[dict[str, str]],
) -> None:
    objects = manifest.get("objects")
    if not isinstance(objects, list) or not objects:
        _error(errors, "OBJECTS_MISSING", "objects", "at least one annotated object is required")
        return
    seen: set[str] = set()
    for index, obj in enumerate(objects):
        base = f"objects[{index}]"
        if not isinstance(obj, dict):
            _error(errors, "OBJECT_INVALID", base, "object must be a mapping")
            continue
        object_id = obj.get("id")
        if not _non_empty(object_id):
            _error(errors, "OBJECT_ID", f"{base}.id", "non-empty id required")
        elif object_id in seen:
            _error(errors, "OBJECT_ID_DUPLICATE", f"{base}.id", "id must be unique")
        else:
            seen.add(str(object_id))
        if "temporal_identity" in obj:
            _error(
                errors,
                "IDENTITY_OVERREACH",
                f"{base}.temporal_identity",
                "frame-local id cannot claim temporal identity",
            )
        polygon = obj.get("complete_polygon")
        if not isinstance(polygon, list) or len(polygon) < 3:
            _error(
                errors,
                "POLYGON_INVALID",
                f"{base}.complete_polygon",
                "at least three points required",
            )
        holes = obj.get("holes", [])
        if not isinstance(holes, list):
            _error(errors, "HOLES_INVALID", f"{base}.holes", "holes must be a list")
        geometry = None
        if isinstance(polygon, list) and len(polygon) >= 3 and isinstance(holes, list):
            geometry = _annotation_polygon(polygon, holes)
            if geometry is None:
                _error(
                    errors,
                    "ANNOTATION_GEOMETRY",
                    f"{base}.complete_polygon",
                    "expected finite simple rings and holes strictly inside the contour",
                )
        visibility = obj.get("visibility")
        if not isinstance(visibility, str) or visibility not in VISIBILITIES:
            _error(
                errors,
                "VISIBILITY_INVALID",
                f"{base}.visibility",
                "full/occluded/cropped/unknown required",
            )
        if type(obj.get("layer")) is not int:
            _error(errors, "LAYER_INVALID", f"{base}.layer", "integer layer required")
        evidence = obj.get("completion_evidence")
        if not isinstance(evidence, str) or evidence not in EVIDENCE_TYPES:
            _error(
                errors,
                "EVIDENCE_INVALID",
                f"{base}.completion_evidence",
                "none/manual/external required",
            )
        if "completion_note" in obj and not isinstance(obj.get("completion_note"), str):
            _error(
                errors,
                "COMPLETION_NOTE_INVALID",
                f"{base}.completion_note",
                "completion_note must be a string",
            )
        if "completion_source" in obj and not isinstance(obj.get("completion_source"), str):
            _error(
                errors,
                "COMPLETION_SOURCE_INVALID",
                f"{base}.completion_source",
                "completion_source must be a string path",
            )
        if evidence != "external" and "completion_source" in obj:
            _error(
                errors,
                "COMPLETION_SOURCE_UNEXPECTED",
                f"{base}.completion_source",
                "completion_source is only valid with completion_evidence=external",
            )
        if visibility != "full" and evidence == "none":
            _error(
                errors,
                "COMPLETION_EVIDENCE_REQUIRED",
                f"{base}.completion_evidence",
                "occluded/cropped objects require explicit manual/external completion evidence",
            )
        if evidence == "manual":
            for key in ("completion_note", "annotator"):
                if not _non_empty(obj.get(key)):
                    _error(
                        errors,
                        "MANUAL_EVIDENCE_FIELD",
                        f"{base}.{key}",
                        "required for manual completion",
                    )
        if evidence == "external":
            if not _non_empty(obj.get("completion_source")):
                _error(errors, "EXTERNAL_EVIDENCE_SOURCE", f"{base}.completion_source", "required")
            if not _sha(obj.get("completion_sha256")):
                _error(
                    errors, "EXTERNAL_EVIDENCE_SHA", f"{base}.completion_sha256", "sha256 required"
                )
            authorization = manifest.get("authorization")
            redistribution = (
                authorization.get("redistribution") if isinstance(authorization, dict) else None
            )
            _validate_completion_source(
                obj,
                base,
                root,
                external_root,
                repo_visibility,
                redistribution,
                mode,
                unverified,
                errors,
                warnings,
            )
        if isinstance(polygon, list) and image is not None:
            valid_points = [
                point
                for point in polygon
                if isinstance(point, (list, tuple))
                and len(point) == 2
                and all(isinstance(value, (int, float)) for value in point)
            ]
            xs = [point[0] for point in valid_points]
            ys = [point[1] for point in valid_points]
            if xs and (min(xs) < 0 or min(ys) < 0 or max(xs) > image[0] or max(ys) > image[1]):
                if evidence == "none":
                    _error(
                        errors,
                        "COMPLETION_EVIDENCE_REQUIRED",
                        f"{base}.completion_evidence",
                        "complete contour extends beyond the image; evidence is required",
                    )
        image_block = manifest.get("image")
        storage = image_block.get("storage", "repo") if isinstance(image_block, dict) else "repo"
        containment_base = external_root if storage == "external" else root
        if "visible_mask" not in obj:
            continue
        if not _non_empty(obj.get("visible_mask")):
            _error(
                errors,
                "VISIBLE_MASK_INVALID",
                f"{base}.visible_mask",
                "visible_mask must be a non-empty string path",
            )
            continue
        if not _sha(obj.get("visible_mask_sha256")):
            code = "VISIBLE_SHA" if "visible_mask_sha256" in obj else "VISIBLE_MASK_SHA_REQUIRED"
            _error(
                errors,
                code,
                f"{base}.visible_mask_sha256",
                "visible mask requires a SHA-256 digest",
            )
            continue
        visible_resolution = _resolve_path(
            obj.get("visible_mask"),
            root,
            external_root,
            storage,
        )
        if visible_resolution.status == "invalid":
            _error(
                errors,
                visible_resolution.code or "VISIBLE_PATH",
                f"{base}.visible_mask",
                visible_resolution.message or "path is not allowed",
            )
            continue
        if visible_resolution.status == "external-unverified":
            _mark_unverified(unverified, f"{base}.visible_mask", "external root is not provided")
            if mode == "admission":
                _error(
                    errors,
                    "EXTERNAL_ROOT_REQUIRED",
                    f"{base}.visible_mask",
                    "admission cannot verify external bytes without --external-root",
                )
            else:
                _warning(
                    warnings,
                    "EXTERNAL_ROOT_NOT_PROVIDED",
                    f"{base}.visible_mask",
                    "external root is not provided; bytes cannot be verified",
                )
            continue
        if visible_resolution.path is None:
            continue
        visible_path = visible_resolution.path
        if visible_resolution.info is None or not stat.S_ISREG(visible_resolution.info.st_mode):
            _error(
                errors,
                "EXTERNAL_FILE_MISSING" if storage == "external" else "VISIBLE_FILE_MISSING",
                f"{base}.visible_mask",
                "declared visible mask file is missing",
            )
            continue
        if containment_base is None:
            continue
        visible_bytes = _read_checked_bytes(
            visible_path,
            containment_base,
            errors,
            f"{base}.visible_mask",
            "VISIBLE_UNREADABLE",
            visible_resolution.info,
        )
        if visible_bytes is None:
            continue
        _verify_snapshot(
            visible_bytes,
            obj.get("visible_mask_sha256"),
            errors,
            "VISIBLE_SHA_MISMATCH",
            f"{base}.visible_mask_sha256",
        )
        visible = _decode_gray_bytes(visible_bytes, derived=True)
        if visible is None:
            _error(
                errors, "VISIBLE_UNREADABLE", f"{base}.visible_mask", "mask could not be decoded"
            )
            continue
        visible_is_binary = _is_binary(visible)
        if not visible_is_binary:
            _error(errors, "VISIBLE_VALUES", f"{base}.visible_mask", "mask must contain only 0/255")
        if image is not None and (visible.shape[1], visible.shape[0]) != (image[0], image[1]):
            _error(
                errors,
                "VISIBLE_DIMENSIONS",
                f"{base}.visible_mask",
                "dimensions do not match image",
            )
        if binary is not None and visible.shape != binary.shape:
            _error(
                errors,
                "VISIBLE_DIMENSIONS",
                f"{base}.visible_mask",
                "dimensions differ from binary mask",
            )
            continue
        if binary is not None and bool(((visible > 0) & (binary == 0)).any()):
            _error(
                errors,
                "VISIBLE_NOT_SUBSET",
                f"{base}.visible_mask",
                "visible mask escapes binary mask",
            )
        if geometry is not None and visible_is_binary and not _visible_in_object(visible, geometry):
            _error(
                errors,
                "VISIBLE_OUTSIDE_OBJECT",
                f"{base}.visible_mask",
                "visible pixel centers must lie strictly inside the object's filled polygon",
            )


def _visible_in_object(visible: Any, geometry: Polygon) -> bool:
    rows, columns = visible.nonzero()
    try:
        return bool(contains_xy(geometry, columns + 0.5, rows + 0.5).all())
    except GEOSException:
        return False


def _annotation_polygon(outer: list[Any], holes: list[Any]) -> Polygon | None:
    def valid_ring(ring: Any) -> bool:
        return (
            isinstance(ring, list)
            and len(ring) >= 3
            and all(
                isinstance(point, (list, tuple))
                and len(point) == 2
                and all(
                    type(value) in (int, float)
                    and abs(value) <= MAX_EXACT_COORDINATE
                    and math.isfinite(value)
                    for value in point
                )
                for point in ring
            )
        )

    try:
        if not valid_ring(outer) or not all(valid_ring(hole) for hole in holes):
            return None
        shell = Polygon(outer)
        if not shell.is_valid or not math.isfinite(shell.area) or shell.area <= 0:
            return None
        for hole in holes:
            inner = Polygon(hole)
            if not inner.is_valid or not shell.contains(inner) or shell.boundary.intersects(inner):
                return None
        polygon = Polygon(outer, holes)
        if (
            polygon.is_valid
            and polygon.boundary.is_simple
            and math.isfinite(polygon.area)
            and polygon.area > 0
        ):
            return polygon
        return None
    except (GEOSException, TypeError, ValueError, OverflowError):
        return None


def _validate_completion_source(
    obj: dict[str, Any],
    base: str,
    root: _TrustedRoot,
    external_root: _TrustedRoot | None,
    repo_visibility: str,
    redistribution: Any,
    mode: str,
    unverified: list[dict[str, str]],
    errors: list[dict[str, str]],
    warnings: list[dict[str, str]],
) -> None:
    source = obj.get("completion_source")
    if not _non_empty(source):
        return
    text = str(source)
    if text.startswith(EXTERNAL_PREFIX):
        resolution = _resolve_path(text, root, external_root, "external")
    elif _looks_like_path(text):
        resolution = _resolve_path(text, root, external_root, "repo")
    else:
        _error(
            errors,
            "COMPLETION_SOURCE_PATH_REQUIRED",
            f"{base}.completion_source",
            "completion_source must be an external:// or repo-relative path",
        )
        return
    if resolution.status == "invalid":
        _error(
            errors,
            resolution.code or "COMPLETION_SOURCE_INVALID",
            f"{base}.completion_source",
            resolution.message or "completion source path is not allowed",
        )
        return
    if resolution.status == "external-unverified":
        _mark_unverified(unverified, f"{base}.completion_source", "external root is not provided")
        if mode == "admission":
            _error(
                errors,
                "EXTERNAL_ROOT_REQUIRED",
                f"{base}.completion_source",
                "admission cannot verify external completion evidence without --external-root",
            )
        else:
            _warning(
                warnings,
                "EXTERNAL_ROOT_NOT_PROVIDED",
                f"{base}.completion_source",
                "external root is not provided; completion evidence cannot be verified",
            )
        return
    if (
        text.startswith(EXTERNAL_PREFIX) is False
        and repo_visibility == "public"
        and redistribution != "allowed"
    ):
        _error(
            errors,
            "INTERNAL_ONLY_COMPLETION_SOURCE",
            f"{base}.completion_source",
            "internal-only completion evidence cannot be committed to a public repo",
        )
        return
    if resolution.path is None:
        return
    path = resolution.path
    if resolution.info is None or not stat.S_ISREG(resolution.info.st_mode):
        _error(
            errors,
            "COMPLETION_SOURCE_MISSING",
            f"{base}.completion_source",
            "declared completion evidence file is missing",
        )
        return
    containment_base = external_root if text.startswith(EXTERNAL_PREFIX) else root
    if containment_base is None:
        return
    content = _read_checked_bytes(
        path,
        containment_base,
        errors,
        f"{base}.completion_source",
        "COMPLETION_SOURCE_UNREADABLE",
        resolution.info,
    )
    if content is None:
        return
    _verify_snapshot(
        content,
        obj.get("completion_sha256"),
        errors,
        "COMPLETION_SOURCE_SHA_MISMATCH",
        f"{base}.completion_sha256",
    )


def _validate_frames(manifest: dict[str, Any], errors: list[dict[str, str]]) -> None:
    frames = manifest.get("frames", [])
    if not isinstance(frames, list):
        _error(errors, "FRAMES_INVALID", "frames", "frames must be a list")
        return
    ticks: set[int] = set()
    for index, frame in enumerate(frames):
        base = f"frames[{index}]"
        if not isinstance(frame, dict):
            _error(errors, "FRAME_INVALID", base, "frame must be a mapping")
            continue
        for key in ("frame_index", "tick"):
            if key in frame and (type(frame[key]) is not int or frame[key] < 0):
                _error(errors, "FRAME_FIELD", f"{base}.{key}", "non-negative integer required")
        tick = frame.get("tick")
        if type(tick) is int:
            if tick in ticks:
                _error(errors, "FRAME_TICK_DUPLICATE", f"{base}.tick", "tick must be unique")
            ticks.add(tick)


def _repository_paths(manifest: dict[str, Any]) -> list[str]:
    """Return every declared path that would live inside the public repository.

    Classification is per field, not per ``storage`` label: an external-labelled
    manifest that names a repo-relative derived or visible mask still leaks that
    file if it is committed.
    """

    paths: list[str] = []
    image = manifest.get("image")
    if isinstance(image, dict):
        _append_repository_path(paths, image.get("path"))
    derived = manifest.get("derived")
    if isinstance(derived, dict):
        for key in ("gray8", "binary_mask"):
            _append_repository_path(paths, derived.get(key))
    objects = manifest.get("objects", [])
    if isinstance(objects, list):
        for obj in objects:
            if isinstance(obj, dict):
                _append_repository_path(paths, obj.get("visible_mask"))
                if obj.get("completion_evidence") == "external":
                    _append_repository_path(paths, obj.get("completion_source"))
    return paths


def _append_repository_path(paths: list[str], value: Any) -> None:
    if _non_empty(value) and not str(value).startswith(EXTERNAL_PREFIX):
        paths.append(str(value))


def _inline_annotation_paths(manifest: dict[str, Any]) -> list[str]:
    """Return structure-bearing annotation fields inlined in the manifest.

    ``complete_polygon``, ``holes`` and ``layer`` can reconstruct object
    structure even when every image and mask path is external.
    """

    paths: list[str] = []
    objects = manifest.get("objects")
    if isinstance(objects, list):
        for index, obj in enumerate(objects):
            if not isinstance(obj, dict):
                continue
            for key in INTERNAL_ONLY_INLINE_FIELDS:
                if key in obj:
                    paths.append(f"objects[{index}].{key}")
            if "visible_mask" in obj and not _non_empty(obj.get("visible_mask")):
                paths.append(f"objects[{index}].visible_mask")
            if "completion_source" in obj and (
                not _non_empty(obj.get("completion_source"))
                or obj.get("completion_evidence") != "external"
            ):
                paths.append(f"objects[{index}].completion_source")
    return paths


def _resolve_path(
    value: Any,
    root: _TrustedRoot,
    external_root: _TrustedRoot | None,
    storage: Any,
) -> _PathResolution:
    if not _non_empty(value):
        return _PathResolution("missing")
    text = str(value)
    if storage == "external":
        if not text.startswith(EXTERNAL_PREFIX):
            return _PathResolution(
                "invalid",
                code="EXTERNAL_PATH_REQUIRED",
                message="external storage requires an external:// path",
            )
        relative = text[len(EXTERNAL_PREFIX) :]
        problem = _unsafe_relative_path(relative)
        if problem is not None:
            return _PathResolution("invalid", code="EXTERNAL_PATH_INVALID", message=problem)
        if external_root is None:
            return _PathResolution("external-unverified")
        return _resolve_inside(external_root, relative, "PATH_ESCAPE")
    if storage == "repo":
        if text.startswith(EXTERNAL_PREFIX):
            return _PathResolution(
                "invalid",
                code="REPO_PATH_INVALID",
                message="repo storage must not use an external:// path",
            )
        problem = _unsafe_relative_path(text)
        if problem is not None:
            return _PathResolution("invalid", code="PATH_ESCAPE", message=problem)
        return _resolve_inside(root, text, "PATH_ESCAPE")
    return _PathResolution(
        "invalid",
        code="PATH_STORAGE_INVALID",
        message="storage must be repo or external",
    )


def _resolve_inside(base: _TrustedRoot, relative: str, escape_code: str) -> _PathResolution:
    try:
        if not _root_matches(base):
            return _PathResolution("invalid", code="ROOT_CHANGED", message="unverified root")
        base_resolved = base.canonical
        candidate = base_resolved / relative
        if _linked_component(candidate):
            return _PathResolution("invalid", code=escape_code, message="linked or ambiguous path")
        if os.name != "nt" and candidate.resolve() != candidate:
            return _PathResolution("invalid", code=escape_code, message="linked or ambiguous path")

    except (OSError, RuntimeError, ValueError) as error:
        return _PathResolution(
            "invalid", code="PATH_INVALID", message=f"path cannot be resolved: {error}"
        )
    try:
        candidate.relative_to(base_resolved)
        try:
            info = candidate.lstat()
        except FileNotFoundError:
            info = None
        if os.name == "nt" and info is not None:
            candidate = _canonical_windows_path(candidate, info)
            if candidate.parts[: len(base_resolved.parts)] != base_resolved.parts:
                raise ValueError("canonical path outside root")
    except (OSError, RuntimeError):
        return _PathResolution("invalid", code="PATH_INVALID", message="cannot inspect path")
    except ValueError:
        return _PathResolution(
            "invalid",
            code=escape_code,
            message="resolved path escapes the configured root",
        )
    return _PathResolution("resolved", path=candidate, info=info)


def _unsafe_relative_path(text: str) -> str | None:
    """Reject absolute, drive-relative, UNC, extended and parent paths."""

    windows = PureWindowsPath(text)
    if windows.drive or windows.root:
        return "expected a relative path"
    for part in text.replace("\\", "/").split("/"):
        if (
            part.partition(".")[0].rstrip(" ").upper() == "CLOCK$"
            or not part
            or part.endswith((" ", "."))
            or any(c in '<>:"|?*' or ord(c) < 32 for c in part)
            or PureWindowsPath(part).is_reserved()
        ):
            return "invalid or reserved Windows path component"
    return None


def _linked_component(path: Path) -> bool:
    for component in (*reversed(path.parents), path):
        try:
            info = component.lstat()
        except FileNotFoundError:
            continue
        if (
            stat.S_ISLNK(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            return True
    return False


def _open_directory(path: Path, stack: ExitStack) -> int:
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        create = kernel.CreateFileW
        create.argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.LPVOID,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.HANDLE,
        ]
        create.restype = wintypes.HANDLE
        close = kernel.CloseHandle
        close.argtypes = [wintypes.HANDLE]
        close.restype = wintypes.BOOL
        # READ_ATTRIBUTES, share read/write/delete, OPEN_EXISTING.
        # BACKUP_SEMANTICS opens a directory; OPEN_REPARSE_POINT avoids following it.
        handle = create(str(path), 0x80, 7, None, 3, 0x02000000 | 0x00200000, None)
        if handle == wintypes.HANDLE(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        stack.callback(close, handle)
        return handle

    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory = os.open(path.anchor, flags)
    stack.callback(os.close, directory)
    for part in path.parts[1:]:
        directory = os.open(part, flags, dir_fd=directory)
        stack.callback(os.close, directory)
    return directory


def _directory_identity(handle: int) -> tuple[int, int]:
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class FileIdInfo(ctypes.Structure):
            _fields_ = [("volume", ctypes.c_uint64), ("file_id", ctypes.c_ubyte * 16)]

        query = ctypes.WinDLL("kernel32", use_last_error=True).GetFileInformationByHandleEx
        query.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
        query.restype = wintypes.BOOL
        info = FileIdInfo()
        if not query(handle, 18, ctypes.byref(info), ctypes.sizeof(info)):  # FileIdInfo
            raise ctypes.WinError(ctypes.get_last_error())
        return info.volume, int.from_bytes(bytes(info.file_id), "little")

    opened = os.fstat(handle)
    return opened.st_dev, opened.st_ino


def _pin_root(path: Path, stack: ExitStack) -> _TrustedRoot | None:
    try:
        path = path.absolute()
        if not _local_path(path) or path == Path(path.anchor) or _linked_component(path):
            return None
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or not info.st_ino:
            return None
        handle = _open_directory(path, stack)
        identity = _directory_identity(handle)
        if not identity[1]:
            return None
        if os.name == "nt":
            canonical = _canonical_windows_path(path, info)
        else:
            if identity != (info.st_dev, info.st_ino):
                return None
            canonical = path.resolve(strict=True)
        root = _TrustedRoot(path, canonical, handle, identity, info)
        return root if _root_matches(root) else None
    except (AttributeError, OSError, RuntimeError, ValueError):
        return None


def _root_matches(root: _TrustedRoot) -> bool:
    """Compare current bindings to the original handle, never to a refreshed baseline."""
    try:
        if _directory_identity(root.handle) != root.identity:
            return False
        if _linked_component(root.original) or not os.path.samestat(
            root.info, root.original.lstat()
        ):
            return False
        if os.name == "nt":
            if _canonical_windows_path(root.original, root.info).parts != root.canonical.parts:
                return False
            # Compare full FILE_ID_INFO values only with other FILE_ID_INFO values.
            with ExitStack() as stack:
                current = _open_directory(root.canonical, stack)
                return _directory_identity(current) == root.identity
        return (
            root.original == root.canonical and root.original.resolve(strict=True) == root.canonical
        )
    except (AttributeError, OSError, RuntimeError, ValueError):
        return False


def _local_path(path: Path) -> bool:
    if os.name == "nt" and (not re.fullmatch(r"[A-Za-z]:", path.drive) or not path.root):
        return False
    return _unsafe_relative_path("/".join(path.parts[1:])) is None


def _valid_external_root(path: Path, root: Path) -> bool:
    try:
        if not path.is_absolute() or any(
            (parent / ".git").exists() for parent in (path, *path.parents)
        ):
            return False
        mounted = path.resolve(strict=True)
        return all(
            not mounted.is_relative_to(repo) and not repo.is_relative_to(mounted)
            for repo in (root.resolve(), Path(__file__).resolve().parents[2])
        )
    except (OSError, RuntimeError, ValueError):
        return False


def _canonical_windows_path(path: Path, expected: os.stat_result) -> Path:
    """Resolve an ordinary local DOS path, retaining the identity across spellings."""
    if not _local_path(path) or _linked_component(path):
        raise ValueError("expected a local non-reparse Windows path")
    canonical = path.resolve(strict=True)
    if (
        not _local_path(canonical)
        or _linked_component(canonical)
        or not expected.st_ino
        or not os.path.samestat(expected, canonical.lstat())
        or not os.path.samestat(expected, path.lstat())
    ):
        raise ValueError("Windows path identity could not be verified")
    return canonical


def _windows_handle_matches(fd: int, expected: Path) -> bool:
    import ctypes
    import msvcrt
    from ctypes import wintypes

    final_name = ctypes.WinDLL("kernel32", use_last_error=True).GetFinalPathNameByHandleW
    final_name.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
    final_name.restype = wintypes.DWORD
    buffer = ctypes.create_unicode_buffer(32768)
    length = final_name(msvcrt.get_osfhandle(fd), buffer, len(buffer), 0)
    prefix = "\\\\?\\"
    return bool(0 < length < len(buffer) and buffer.value == prefix + str(expected))


def _read_bytes(
    path: Path, expected: os.stat_result | None = None, *, root: _TrustedRoot | None = None
) -> bytes | None:
    """Read one immutable snapshot from a file handle.

    The handle is opened once, checked to be a regular file, and read before
    closing. A following stat of the path must identify the same file; this
    rejects a path or link replaced while the handle was open.
    """

    try:
        path = path.absolute()
        if not _local_path(path):
            return None
        before = path.lstat()
        if expected is not None and (
            not os.path.samestat(expected, before)
            or expected.st_mtime_ns != before.st_mtime_ns
            or expected.st_size != before.st_size
        ):
            return None
        if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_INPUT_BYTES:
            return None
        with ExitStack() as stack:
            if _linked_component(path):
                return None
            if os.name == "nt":
                canonical = _canonical_windows_path(path, before)
                descriptor = os.open(path, os.O_RDONLY | os.O_BINARY)
                stack.callback(os.close, descriptor)
                if not _windows_handle_matches(descriptor, canonical):
                    return None
            else:
                flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
                if root is None:  # The CLI manifest is selected separately by the operator.
                    parent = os.open(path.anchor, flags)
                    stack.callback(os.close, parent)
                    parts = path.parts[1:-1]
                else:
                    parent = root.handle
                    parts = path.relative_to(root.canonical).parts[:-1]
                for part in parts:
                    parent = os.open(part, flags, dir_fd=parent)
                    stack.callback(os.close, parent)
                descriptor = os.open(
                    path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent
                )
                stack.callback(os.close, descriptor)
            opened = os.fstat(descriptor)
            if (
                not stat.S_ISREG(opened.st_mode)
                or not os.path.samestat(before, opened)
                or opened.st_size != before.st_size
                or opened.st_mtime_ns != before.st_mtime_ns
            ):
                return None
            if root is not None and not _root_matches(root):
                return None
            with os.fdopen(descriptor, "rb", closefd=False) as handle:
                content = handle.read(opened.st_size + 1)
            current = path.lstat()
            if (
                not os.path.samestat(opened, current)
                or _linked_component(path)
                or len(content) != opened.st_size
                or current.st_size != opened.st_size
                or current.st_mtime_ns != opened.st_mtime_ns
            ):
                return None
            return content
    except (OSError, RuntimeError, ValueError):
        return None


def _read_checked_bytes(
    path: Path,
    base: _TrustedRoot,
    errors: list[dict[str, str]],
    field: str,
    unreadable_code: str,
    expected: os.stat_result,
) -> bytes | None:
    """Read once and re-check that the path still resolves inside ``base``.

    The initial containment check happens before the read. This second check
    catches a path or link component replaced between resolution and read. The
    returned bytes are the only bytes later hashed or decoded.
    """

    if not _path_within(path, base):
        _error(errors, "PATH_ESCAPE", field, "path outside configured root")
        return None
    content = _read_bytes(path, expected, root=base)
    if content is None:
        _error(errors, unreadable_code, field, "bytes could not be read")
        return None
    if not _path_within(path, base):
        _error(
            errors,
            "PATH_ESCAPE",
            field,
            "path changed during validation or escapes the configured root",
        )
        return None
    return content


def _path_within(path: Path, base: _TrustedRoot) -> bool:
    if not _root_matches(base):
        return False
    try:
        if os.name == "nt":
            candidate = _canonical_windows_path(path, path.lstat())
            return candidate.parts[: len(base.canonical.parts)] == base.canonical.parts
        if _linked_component(path):
            return False
        path.resolve(strict=True).relative_to(base.canonical)
    except (OSError, RuntimeError, ValueError):
        return False
    return True


class _SourceFormatMismatch(Exception):
    """Encoded source raster conflicts with the supported declaration."""


def _decode_gray_bytes(
    content: bytes, *, derived: bool = False, source_color_space: str | None = None
) -> Any | None:
    if not content or len(content) > MAX_INPUT_BYTES:
        return None
    # Decoders may expand packed grayscale samples to uint8. Check the
    # encoded PNG profile before either library converts the pixels.
    if derived and (
        len(content) < 33
        or not content.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR")
        or content[24] != 8
        or content[25] != 0
    ):
        return None
    try:
        with Image.open(
            io.BytesIO(content), formats=("PNG",) if derived else ("PNG", "JPEG")
        ) as image:
            size = image.size
            if size[0] * size[1] > MAX_IMAGE_PIXELS or getattr(image, "n_frames", 1) != 1:
                return None
            if derived:
                if image.mode != "L":
                    return None
            else:
                if image.getexif().get(274, 1) != 1:
                    return None
                # PNG IHDR carries the encoded precision; Pillow mode RGB may also
                # represent an RGB16 PNG after conversion. JPEG reports SOF precision.
                if image.format == "PNG":
                    if len(content) < 33 or content[12:16] != b"IHDR":
                        return None
                    bits = content[24]
                    color = {0: "gray", 2: "rgb"}.get(content[25])
                else:
                    bits = getattr(image, "bits", None)
                    color = {"L": "gray", "RGB": "rgb"}.get(image.mode)
                if bits != 8 or color is None or color != source_color_space:
                    raise _SourceFormatMismatch("encoded raster must match declared gray8 or RGB8")
                if image.mode != {"gray": "L", "rgb": "RGB"}[color]:
                    return None
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError):
        return None
    cv2, np = mg._opencv()
    buffer = np.frombuffer(content, dtype=np.uint8)
    flag = cv2.IMREAD_UNCHANGED if derived else cv2.IMREAD_GRAYSCALE | cv2.IMREAD_IGNORE_ORIENTATION
    try:
        decoded = cv2.imdecode(buffer, flag)
    except cv2.error:
        return None
    if decoded is None or decoded.dtype != np.uint8 or decoded.shape != (size[1], size[0]):
        return None
    return decoded


def _looks_like_path(text: str) -> bool:
    return "/" in text or "\\" in text or text.endswith((".json", ".png", ".svg"))


def _mark_unverified(unverified: list[dict[str, str]], path: str, reason: str) -> None:
    unverified.append({"path": path, "reason": reason})


def _is_binary(image: Any) -> bool:
    _, np = mg._opencv()
    return bool(np.all((image == 0) | (image == 255)))


def _content_sha(content: bytes) -> str:
    return "sha256:" + hashlib.sha256(content).hexdigest()


def _sha(value: Any) -> bool:
    return isinstance(value, str) and bool(SHA256_RE.fullmatch(value))


def _non_empty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _positive_int(value: Any) -> TypeGuard[int]:
    return type(value) is int and value > 0


def _error(errors: list[dict[str, str]], code: str, path: str, message: str) -> None:
    errors.append({"code": code, "path": path, "message": message})


def _warning(warnings: list[dict[str, str]], code: str, path: str, message: str) -> None:
    warnings.append({"code": code, "path": path, "message": message})


def _reject_duplicate_json_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject ambiguous JSON objects instead of silently keeping the last duplicate key."""

    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_nonstandard_json_constant(value: str) -> None:
    """Reject NaN/Infinity tokens, which are not valid JSON numbers."""

    raise ValueError(f"non-standard JSON constant: {value}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate an A-012 real-photo manifest")
    parser.add_argument("manifest")
    parser.add_argument("--root", default=".")
    parser.add_argument("--mode", choices=("admission", "fixture"), default="admission")
    parser.add_argument("--repo-visibility", choices=("public", "internal"), default="public")
    parser.add_argument("--external-root", default=None)
    arguments = parser.parse_args(argv)
    content = _read_bytes(Path(arguments.manifest))
    try:
        manifest = (
            json.loads(
                content.decode("utf-8"),
                object_pairs_hook=_reject_duplicate_json_keys,
                parse_constant=_reject_nonstandard_json_constant,
            )
            if content is not None
            else None
        )
    except (ValueError, RecursionError):
        manifest = None
    if not isinstance(manifest, dict):
        print(
            json.dumps(
                {
                    "ok": False,
                    "status": "BLOCKED",
                    "admission_ready": False,
                    "errors": [
                        {
                            "code": "MANIFEST_INVALID",
                            "path": "manifest",
                            "message": "expected a readable JSON object",
                        }
                    ],
                }
            )
        )
        return 1
    result = validate_manifest(
        manifest,
        root=Path(arguments.root),
        mode=arguments.mode,
        repo_visibility=arguments.repo_visibility,
        external_root=Path(arguments.external_root) if arguments.external_root else None,
    )
    print(json.dumps(result, indent=2))
    if result["status"] == "VERIFIED":
        return 0
    if result["status"] == "UNVERIFIED":
        return 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
