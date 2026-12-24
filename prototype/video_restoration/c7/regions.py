"""Repair region and C-owned repair authorization.

The authorization boundary is intentionally narrow: only explicit masks and
versioned configuration can create, expand, or reduce the write domain.  No
motion hint type is accepted here, and there is no code path that derives an
authorized region from motion evidence.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..sequence import load_sequence
from .util import digest_json, frame_names, freeze_mask

MASK_ROLES = ("roi", "stable", "defect", "ghost", "donor_valid", "photometric")
CONSTANT_ROLES = ("roi", "stable", "photometric")
AUTHORIZATION_SOURCE = "EXPLICIT_CONTROLLED_MASKS"
AUTHORIZATION_PROFILE = "svm-c7-repair-authorization@0.1"


class AuthorizationError(ValueError):
    """Raised when an explicit mask bundle is invalid or a write escapes it."""


def _rectangle_from_mask(mask: np.ndarray, label: str) -> tuple[int, int, int, int]:
    if not mask.any():
        raise AuthorizationError(f"{label} must have support")
    rows, columns = np.nonzero(mask)
    y0, y1 = int(rows.min()), int(rows.max()) + 1
    x0, x1 = int(columns.min()), int(columns.max()) + 1
    expected = np.zeros_like(mask)
    expected[y0:y1, x0:x1] = True
    if not np.array_equal(expected, mask):
        raise AuthorizationError(f"{label} must be one half-open rectangle")
    return x0, y0, x1, y1


def _expand_rectangle(
    roi_xyxy: tuple[int, int, int, int],
    feather_px: int,
    width: int,
    height: int,
) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = roi_xyxy
    return (
        max(0, x0 - feather_px),
        max(0, y0 - feather_px),
        min(width, x1 + feather_px),
        min(height, y1 + feather_px),
    )


@dataclass(frozen=True, slots=True)
class RepairRegion:
    """Validated explicit masks for one controlled restoration run."""

    width: int
    height: int
    frame_count: int
    roi_xyxy: tuple[int, int, int, int]
    feather_px: int
    roi: np.ndarray
    stable: np.ndarray
    photometric: np.ndarray
    defect: tuple[np.ndarray, ...]
    ghost: tuple[np.ndarray, ...]
    donor_valid: tuple[np.ndarray, ...]
    mask_digests: dict[str, str]

    @property
    def protection_xyxy(self) -> tuple[int, int, int, int]:
        return _expand_rectangle(self.roi_xyxy, self.feather_px, self.width, self.height)

    @property
    def protection_mask(self) -> np.ndarray:
        x0, y0, x1, y1 = self.protection_xyxy
        mask = np.zeros((self.height, self.width), dtype=bool)
        mask[y0:y1, x0:x1] = True
        return mask

    def repair_mask(self, index: int) -> np.ndarray:
        return self.defect[index] | self.ghost[index]

    def write_mask(self, index: int) -> np.ndarray:
        return self.repair_mask(index) | self.photometric

    def write_masks(self) -> tuple[np.ndarray, ...]:
        return tuple(self.write_mask(index) for index in range(self.frame_count))

    def support(self) -> dict[str, int]:
        defect_pixels = sum(int(np.count_nonzero(item)) for item in self.defect)
        ghost_pixels = sum(int(np.count_nonzero(item)) for item in self.ghost)
        photometric_pixels = int(np.count_nonzero(self.photometric))
        write_masks = self.write_masks()
        write_occurrences = sum(int(np.count_nonzero(mask)) for mask in write_masks)
        write_union = np.zeros((self.height, self.width), dtype=bool)
        for mask in write_masks:
            write_union |= mask
        return {
            "roi_pixels": int(np.count_nonzero(self.roi)),
            "defect_pixels": defect_pixels,
            "ghost_pixels": ghost_pixels,
            "photometric_pixels": photometric_pixels,
            "write_pixel_occurrences": write_occurrences,
            "write_union_pixels": int(np.count_nonzero(write_union)),
        }


def validate_region(
    *,
    width: int,
    height: int,
    frame_count: int,
    roi_xyxy: tuple[int, int, int, int],
    feather_px: int,
    roi: np.ndarray,
    stable: np.ndarray,
    photometric: np.ndarray,
    defect: tuple[np.ndarray, ...],
    ghost: tuple[np.ndarray, ...],
    donor_valid: tuple[np.ndarray, ...],
    mask_digests: dict[str, str],
) -> RepairRegion:
    if width <= 0 or height <= 0 or frame_count <= 0:
        raise AuthorizationError("frame dimensions and count must be positive")
    shape = (height, width)
    if roi.shape != shape or stable.shape != shape or photometric.shape != shape:
        raise AuthorizationError("constant masks must match the frame dimensions")
    if len(defect) != frame_count or len(ghost) != frame_count or len(donor_valid) != frame_count:
        raise AuthorizationError("per-frame masks must match the frame count")
    if not 0 <= feather_px <= 8:
        raise AuthorizationError("feather_px must be within [0, 8]")
    if not (0 <= roi_xyxy[0] < roi_xyxy[2] <= width and 0 <= roi_xyxy[1] < roi_xyxy[3] <= height):
        raise AuthorizationError("repair ROI must be a nonempty rectangle inside the canvas")
    expected_roi = np.zeros(shape, dtype=bool)
    expected_roi[roi_xyxy[1] : roi_xyxy[3], roi_xyxy[0] : roi_xyxy[2]] = True
    if not np.array_equal(roi, expected_roi):
        raise AuthorizationError("repair ROI mask must match the declared half-open rectangle")
    if np.count_nonzero(roi) >= width * height:
        raise AuthorizationError("repair ROI must be smaller than the full frame")
    if not stable.any():
        raise AuthorizationError("the static sample mask must have support")
    if np.any(stable & roi):
        raise AuthorizationError("the static sample must stay outside the repair ROI")
    protection = np.zeros(shape, dtype=bool)
    px0, py0, px1, py1 = _expand_rectangle(roi_xyxy, feather_px, width, height)
    protection[py0:py1, px0:px1] = True
    if np.any(photometric & ~protection):
        raise AuthorizationError("the photometric ROI must stay inside the protection domain")
    # Empty disables photometric writes. A nonempty mask is one explicit
    # half-open rectangle inside the feather-expanded protection domain.
    if photometric.any():
        _rectangle_from_mask(photometric, "photometric ROI")
    for index, (defect_mask, ghost_mask, donor_mask) in enumerate(
        zip(defect, ghost, donor_valid, strict=True)
    ):
        for label, mask in (
            ("defect", defect_mask),
            ("ghost", ghost_mask),
            ("donor_valid", donor_mask),
        ):
            if mask.shape != shape:
                raise AuthorizationError(f"{label}[{index}] must match the frame dimensions")
        if np.any(defect_mask & ~roi):
            raise AuthorizationError(f"defect[{index}] must stay inside the repair ROI")
        if np.any(ghost_mask & ~roi):
            raise AuthorizationError(f"ghost[{index}] must stay inside the repair ROI")
        if np.any(defect_mask & ghost_mask):
            raise AuthorizationError(f"defect[{index}] and ghost[{index}] must be disjoint")
        if np.any(np.logical_and(donor_mask, np.logical_or(defect_mask, ghost_mask))):
            raise AuthorizationError(f"donor_valid[{index}] must exclude defect and ghost pixels")
    if not np.any(defect_mask_union(defect, ghost)):
        raise AuthorizationError("at least one repair pixel is required")
    return RepairRegion(
        width=width,
        height=height,
        frame_count=frame_count,
        roi_xyxy=roi_xyxy,
        feather_px=feather_px,
        roi=freeze_mask(roi),
        stable=freeze_mask(stable),
        photometric=freeze_mask(photometric),
        defect=tuple(freeze_mask(item) for item in defect),
        ghost=tuple(freeze_mask(item) for item in ghost),
        donor_valid=tuple(freeze_mask(item) for item in donor_valid),
        mask_digests=dict(mask_digests),
    )


def defect_mask_union(
    defect: tuple[np.ndarray, ...], ghost: tuple[np.ndarray, ...]
) -> list[np.ndarray]:
    return [defect_mask | ghost_mask for defect_mask, ghost_mask in zip(defect, ghost, strict=True)]


def _verify_mask_manifest(
    manifest: dict,
    records: dict[str, list[dict]],
    *,
    width: int,
    height: int,
    frame_count: int,
    names: tuple[str, ...],
) -> None:
    """Check every declared role, index, file, and pixel digest before authorization."""

    if any(type(manifest.get(key)) is not int for key in ("width", "height", "frame_count")):
        raise AuthorizationError("mask dimensions and frame count must be integers")
    if manifest.get("width") != width or manifest.get("height") != height:
        raise AuthorizationError("mask manifest dimensions do not match the decoded masks")
    if manifest.get("frame_count") != frame_count:
        raise AuthorizationError("mask manifest frame count does not match the decoded masks")
    roles = manifest.get("roles")
    if not isinstance(roles, dict):
        raise AuthorizationError("mask manifest roles must be an object")
    declared_roles = set(roles)
    if declared_roles != set(MASK_ROLES):
        raise AuthorizationError("mask manifest must declare exactly the six mask roles")
    for role in MASK_ROLES:
        entry = roles[role]
        if not isinstance(entry, dict):
            raise AuthorizationError(f"mask manifest role {role} must be an object")
        expected_kind = "constant" if role in CONSTANT_ROLES else "per-frame"
        if entry.get("kind") != expected_kind:
            raise AuthorizationError(f"mask manifest role {role} must be {expected_kind}")
        files = entry.get("files")
        expected_count = 1 if role in CONSTANT_ROLES else frame_count
        if not isinstance(files, list) or len(files) != expected_count:
            raise AuthorizationError(
                f"mask manifest role {role} must declare {expected_count} file record(s)"
            )
        for position, declared in enumerate(files):
            if not isinstance(declared, dict):
                raise AuthorizationError(
                    f"mask manifest role {role} record {position} must be an object"
                )
            expected_index = 0 if role in CONSTANT_ROLES else position
            if type(declared.get("index")) is not int or declared["index"] != expected_index:
                raise AuthorizationError(
                    f"mask manifest role {role} record {position} declares the wrong index"
                )
            if declared.get("file") != names[expected_index]:
                raise AuthorizationError(
                    f"mask manifest role {role} record {position} declares the wrong file"
                )
            actual = records[role][expected_index]
            if declared.get("file_sha256") != actual["sha256"]:
                raise AuthorizationError(
                    f"mask file SHA-256 does not match the manifest: {role}/{names[expected_index]}"
                )
            if declared.get("pixel_sha256") != actual["pixel_sha256"]:
                raise AuthorizationError(
                    "mask pixel SHA-256 does not match the manifest: "
                    f"{role}/{names[expected_index]}"
                )


def load_mask_bundle(
    directory: Path,
    *,
    width: int,
    height: int,
    frame_count: int,
    feather_px: int,
    manifest: dict,
) -> tuple[RepairRegion, dict[str, list[dict]]]:
    """Read the fixed six-role mask bundle without interpreting motion hints."""

    names = frame_names(frame_count)
    arrays: dict[str, tuple[np.ndarray, ...]] = {}
    records: dict[str, list[dict]] = {}
    for role in MASK_ROLES:
        role_directory = directory / role
        if not role_directory.is_dir():
            raise AuthorizationError(f"missing mask role directory: {role}")
        stack, role_records = load_sequence(
            role_directory,
            mask=True,
            width=width,
            height=height,
            names=names,
        )
        arrays[role] = tuple(np.asarray(item, dtype=bool) for item in stack)
        records[role] = role_records
    _verify_mask_manifest(
        manifest,
        records,
        width=width,
        height=height,
        frame_count=frame_count,
        names=names,
    )
    for role in CONSTANT_ROLES:
        # One declaration covers all copies of a constant role, including encoded bytes.
        if any(item["sha256"] != records[role][0]["sha256"] for item in records[role][1:]):
            raise AuthorizationError(f"mask role {role} differs from its declared file SHA-256")
        if any(not np.array_equal(arrays[role][0], item) for item in arrays[role][1:]):
            raise AuthorizationError(f"mask role {role} must be constant across frames")
    roi = arrays["roi"][0]
    roi_xyxy = _rectangle_from_mask(roi, "repair ROI")
    photometric = arrays["photometric"][0]
    mask_digests = {
        role: digest_json(
            {
                "role": role,
                "frame_count": frame_count,
                "width": width,
                "height": height,
                "pixels": [records[role][index]["pixel_sha256"] for index in range(frame_count)],
            }
        )
        for role in MASK_ROLES
    }
    region = validate_region(
        width=width,
        height=height,
        frame_count=frame_count,
        roi_xyxy=roi_xyxy,
        feather_px=feather_px,
        roi=roi,
        stable=arrays["stable"][0],
        photometric=photometric,
        defect=arrays["defect"],
        ghost=arrays["ghost"],
        donor_valid=arrays["donor_valid"],
        mask_digests=mask_digests,
    )
    return region, records


@dataclass(frozen=True, slots=True)
class RepairAuthorization:
    """The only object that can authorize a repair write."""

    authorization_id: str
    region: RepairRegion
    config_digest: str
    source: str = AUTHORIZATION_SOURCE
    profile: str = AUTHORIZATION_PROFILE

    def write_mask(self, index: int) -> np.ndarray:
        return self.region.write_mask(index)

    def authorized_changes(self, before: np.ndarray, after: np.ndarray) -> np.ndarray:
        if before.shape != after.shape or before.ndim != 4:
            raise AuthorizationError("before/after sequences must share (T, H, W, C) shape")
        if before.shape[0] != self.region.frame_count:
            raise AuthorizationError("frame count does not match the authorization")
        changed = np.any(before != after, axis=-1)
        authorized = np.stack([self.write_mask(index) for index in range(before.shape[0])])
        return changed & ~authorized

    def assert_authorized(self, before: np.ndarray, after: np.ndarray) -> None:
        violations = self.authorized_changes(before, after)
        count = int(np.count_nonzero(violations))
        if count:
            raise AuthorizationError(
                f"repair wrote {count} pixels outside the explicit authorization"
            )

    def summary(self) -> dict:
        x0, y0, x1, y1 = self.region.protection_xyxy
        return {
            "profile": self.profile,
            "authorization_id": self.authorization_id,
            "source": self.source,
            "roi_xyxy": list(self.region.roi_xyxy),
            "feather_px": self.region.feather_px,
            "protection_domain_xyxy": [x0, y0, x1, y1],
            "mask_digests": dict(self.region.mask_digests),
            "support": self.region.support(),
            "motion_hint_used_for_authorization": False,
        }


def authorize(region: RepairRegion, *, config_digest: str) -> RepairAuthorization:
    payload = {
        "profile": AUTHORIZATION_PROFILE,
        "source": AUTHORIZATION_SOURCE,
        "width": region.width,
        "height": region.height,
        "frame_count": region.frame_count,
        "roi_xyxy": list(region.roi_xyxy),
        "feather_px": region.feather_px,
        "mask_digests": region.mask_digests,
        "config_digest": config_digest,
    }
    return RepairAuthorization(
        authorization_id=digest_json(payload),
        region=region,
        config_digest=config_digest,
    )
