"""Fixed C-owned mock Motion Hints and conservative hint validation.

The profile in this module is *not* a Domain B public API.  It is a frozen,
self-contained mock sidecar used to prove that C can consume optional motion
evidence without ever deriving repair authorization from it.

A hint may only subtract donor candidates or provide an integer view
translation for donor sampling.  It cannot create, expand, or rewrite the
authorized write domain.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import Path

from .util import digest_bytes, parse_evidence

HINT_PROFILE = "svm-c-mock-motion-hints@0.1"
LINEAGE = "MOCK_DEGRADED_INPUT"
HINT_MODES = ("off", "optional")

Rect = tuple[int, int, int, int]

FORBIDDEN_AUTHORIZATION_KEYS = frozenset(
    {
        "authorization",
        "authorization_id",
        "donor_valid",
        "mask",
        "masks",
        "permit",
        "photometric_roi",
        "protection_domain",
        "repair_mask",
        "repair_roi",
        "roi",
        "roi_xyxy",
        "write_mask",
        "write_permit",
    }
)

_ALLOWED_TOP_LEVEL = frozenset(
    {"profile", "clip_id", "lineage", "source", "camera_motion", "subjects", "global_alignment"}
)
_ALLOWED_SOURCE = frozenset(
    {"width", "height", "frame_count", "ticks_per_second", "frame_ticks", "pixel_format"}
)
_ALLOWED_SUBJECT = frozenset({"subject_id", "frames"})
_ALLOWED_SUBJECT_FRAME = frozenset(
    {"index", "status", "confidence", "bounds_xyxy", "subject_occluded"}
)
_ALLOWED_INTERVAL = frozenset(
    {
        "source_index",
        "target_index",
        "status",
        "confidence",
        "reference",
        "semantics",
        "translation",
    }
)
_ALLOWED_TRANSLATION = frozenset({"dx", "dy"})


class HintStatus(StrEnum):
    ABSENT = "ABSENT"
    USABLE = "USABLE"
    IGNORED_OFF = "IGNORED_OFF"
    REJECTED_LOW_CONFIDENCE = "REJECTED_LOW_CONFIDENCE"
    REJECTED_MISMATCH = "REJECTED_MISMATCH"
    REJECTED_INTEGRITY = "REJECTED_INTEGRITY"
    REJECTED_AUTHORIZATION_FIELD = "REJECTED_AUTHORIZATION_FIELD"
    FORBIDDEN_LINEAGE = "FORBIDDEN_LINEAGE"


_STATUS_PRIORITY = (
    HintStatus.REJECTED_AUTHORIZATION_FIELD,
    HintStatus.REJECTED_INTEGRITY,
    HintStatus.FORBIDDEN_LINEAGE,
    HintStatus.REJECTED_LOW_CONFIDENCE,
    HintStatus.REJECTED_MISMATCH,
)


@dataclass(frozen=True, slots=True)
class MotionHintPlan:
    profile: str
    mode: str
    status: HintStatus
    reason: str | None
    digest: str | None
    clip_id: str | None
    camera_motion: str | None
    subjects: tuple[str, ...]
    excluded_frames: frozenset[int]
    subject_rects: dict[int, tuple[Rect, ...]]
    alignment_steps: dict[tuple[int, int], tuple[int, int]]
    issues: tuple[str, ...]
    source_bytes: bytes | None = field(default=None, repr=False, compare=False)

    @property
    def usable(self) -> bool:
        return self.status is HintStatus.USABLE

    def frame_excluded(self, index: int) -> bool:
        return self.usable and index in self.excluded_frames

    def sample_offset(self, donor_index: int, target_index: int) -> tuple[int, int] | None:
        """Return donor-to-target sampling offset, or ``None`` if unavailable.

        The returned pair means that the donor pixel at ``(x + dx, y + dy)``
        corresponds to the target pixel ``(x, y)``.
        """

        if not self.usable:
            return (0, 0)
        if donor_index == target_index:
            return (0, 0)
        if self.camera_motion == "STATIC":
            return (0, 0)
        if self.camera_motion != "TRANSLATED":
            return None
        dx = dy = 0
        if donor_index < target_index:
            for index in range(donor_index, target_index):
                step = self.alignment_steps.get((index, index + 1))
                if step is None:
                    return None
                dx += step[0]
                dy += step[1]
        else:
            for index in range(target_index, donor_index):
                step = self.alignment_steps.get((index, index + 1))
                if step is None:
                    return None
                dx -= step[0]
                dy -= step[1]
        return dx, dy

    def pixel_in_subject(self, donor_index: int, x: int, y: int) -> bool:
        if not self.usable:
            return False
        for x0, y0, x1, y1 in self.subject_rects.get(donor_index, ()):
            if x0 <= x < x1 and y0 <= y < y1:
                return True
        return False

    def audit(self) -> dict:
        return {
            "profile": self.profile,
            "mode": self.mode,
            "status": self.status.value,
            "reason": self.reason,
            "digest": self.digest,
            "clip_id": self.clip_id,
            "camera_motion": self.camera_motion,
            "subjects": list(self.subjects),
            "excluded_donor_frames": sorted(self.excluded_frames),
            "alignment_intervals": len(self.alignment_steps),
            "used_in_donor_selection": self.usable,
            "fallback": None if self.usable else "STANDALONE",
            "authorization_effect": "NONE",
            "issues": list(self.issues),
        }


def _reject(
    *,
    mode: str,
    status: HintStatus,
    reason: str,
    digest: str | None,
    clip_id: str | None = None,
    camera_motion: str | None = None,
    issues: tuple[str, ...] = (),
) -> MotionHintPlan:
    return MotionHintPlan(
        profile=HINT_PROFILE,
        mode=mode,
        status=status,
        reason=reason,
        digest=digest,
        clip_id=clip_id,
        camera_motion=camera_motion,
        subjects=(),
        excluded_frames=frozenset(),
        subject_rects={},
        alignment_steps={},
        issues=issues,
    )


def _forbidden_key(value: object) -> str | None:
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(key, str) and key in FORBIDDEN_AUTHORIZATION_KEYS:
                return key
            nested = _forbidden_key(item)
            if nested is not None:
                return nested
    elif isinstance(value, list):
        for item in value:
            nested = _forbidden_key(item)
            if nested is not None:
                return nested
    return None


def _unknown_keys(value: dict, allowed: frozenset[str]) -> str | None:
    unknown = sorted(str(key) for key in value if key not in allowed)
    return unknown[0] if unknown else None


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _confidence(value: object) -> float | None:
    """Return a finite confidence in [0, 1], or ``None`` for invalid evidence."""

    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    if not 0 <= value <= 1:
        return None
    return float(value)


def _parse_rect(value: object, *, width: int, height: int) -> Rect | None:
    if not isinstance(value, list) or len(value) != 4 or not all(_is_int(item) for item in value):
        return None
    x0, y0, x1, y1 = value
    if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
        return None
    return x0, y0, x1, y1


def _source_matches(source: dict, manifest: dict) -> bool:
    expected = {
        "width": manifest["width"],
        "height": manifest["height"],
        "frame_count": manifest["frame_count"],
        "ticks_per_second": manifest["ticks_per_second"],
        "frame_ticks": list(manifest["frame_ticks"]),
    }
    for key, value in expected.items():
        actual = source.get(key)
        if actual != value or type(actual) is not type(value):
            return False
    if not all(_is_int(tick) for tick in source["frame_ticks"]):
        return False
    if source.get("pixel_format", "RGB8") != "RGB8":
        return False
    return True


def load_motion_hint(
    path: Path | None,
    *,
    mode: str,
    manifest: dict,
    min_confidence: float,
    max_alignment_px: int,
) -> MotionHintPlan:
    """Load and validate one optional fixed mock hint sidecar."""

    if mode not in HINT_MODES:
        raise ValueError(f"unsupported hint mode: {mode}")
    if mode == "off":
        return MotionHintPlan(
            profile=HINT_PROFILE,
            mode=mode,
            status=HintStatus.IGNORED_OFF,
            reason=None,
            digest=None,
            clip_id=None,
            camera_motion=None,
            subjects=(),
            excluded_frames=frozenset(),
            subject_rects={},
            alignment_steps={},
            issues=(),
        )
    if path is None:
        return _reject(
            mode=mode,
            status=HintStatus.ABSENT,
            reason="no hint sidecar supplied",
            digest=None,
        )
    try:
        data = path.read_bytes()
    except OSError:
        return _reject(
            mode=mode,
            status=HintStatus.REJECTED_INTEGRITY,
            reason="unreadable or invalid JSON hint",
            digest=None,
        )
    plan = _parse_hint(data, mode, manifest, min_confidence, max_alignment_px)
    return replace(plan, source_bytes=data)


def _parse_hint(
    data: bytes, mode: str, manifest: dict, min_confidence: float, max_alignment_px: int
) -> MotionHintPlan:
    digest = digest_bytes(data)
    try:
        payload = parse_evidence(data)
        forbidden = _forbidden_key(payload)
    except (ValueError, RecursionError, OSError):
        return _reject(
            mode=mode,
            status=HintStatus.REJECTED_INTEGRITY,
            reason="unreadable or invalid JSON hint",
            digest=digest,
        )
    if not isinstance(payload, dict):
        return _reject(
            mode=mode,
            status=HintStatus.REJECTED_INTEGRITY,
            reason="hint payload must be an object",
            digest=digest,
        )
    if forbidden is not None:
        return _reject(
            mode=mode,
            status=HintStatus.REJECTED_AUTHORIZATION_FIELD,
            reason=f"hint carries forbidden authorization field: {forbidden}",
            digest=digest,
        )
    if payload.get("profile") != HINT_PROFILE:
        return _reject(
            mode=mode,
            status=HintStatus.REJECTED_INTEGRITY,
            reason="unsupported hint profile",
            digest=digest,
        )
    unknown = _unknown_keys(payload, _ALLOWED_TOP_LEVEL)
    if unknown is not None:
        return _reject(
            mode=mode,
            status=HintStatus.REJECTED_INTEGRITY,
            reason=f"unknown top-level field: {unknown}",
            digest=digest,
        )
    lineage = payload.get("lineage")
    clip_id = payload.get("clip_id") if isinstance(payload.get("clip_id"), str) else None
    if isinstance(lineage, str) and lineage in {
        "CLEAN_REFERENCE",
        "AUTHORED_DOCUMENT",
        "AUTHORED_TRUTH",
    }:
        return _reject(
            mode=mode,
            status=HintStatus.FORBIDDEN_LINEAGE,
            reason=f"forbidden hint lineage: {lineage}",
            digest=digest,
            clip_id=clip_id,
        )
    if lineage != LINEAGE:
        return _reject(
            mode=mode,
            status=HintStatus.REJECTED_INTEGRITY,
            reason="hint lineage must be MOCK_DEGRADED_INPUT",
            digest=digest,
            clip_id=clip_id,
        )
    if clip_id != manifest["clip_id"]:
        return _reject(
            mode=mode,
            status=HintStatus.REJECTED_MISMATCH,
            reason="hint clip_id does not match the input bundle",
            digest=digest,
            clip_id=clip_id,
        )
    source = payload.get("source")
    if not isinstance(source, dict):
        return _reject(
            mode=mode,
            status=HintStatus.REJECTED_INTEGRITY,
            reason="hint source must be an object",
            digest=digest,
            clip_id=clip_id,
        )
    unknown = _unknown_keys(source, _ALLOWED_SOURCE)
    if unknown is not None:
        return _reject(
            mode=mode,
            status=HintStatus.REJECTED_INTEGRITY,
            reason=f"unknown source field: {unknown}",
            digest=digest,
            clip_id=clip_id,
        )
    if not _source_matches(source, manifest):
        return _reject(
            mode=mode,
            status=HintStatus.REJECTED_MISMATCH,
            reason="hint frame mapping does not match the input bundle",
            digest=digest,
            clip_id=clip_id,
        )

    camera_motion = payload.get("camera_motion")
    if not isinstance(camera_motion, str) or camera_motion not in {"STATIC", "TRANSLATED"}:
        return _reject(
            mode=mode,
            status=HintStatus.REJECTED_INTEGRITY,
            reason="camera_motion must be STATIC or TRANSLATED",
            digest=digest,
            clip_id=clip_id,
        )

    issues: list[tuple[HintStatus, str]] = []
    excluded_frames: set[int] = set()
    subject_rects: dict[int, list[Rect]] = {}
    subject_ids: list[str] = []
    frame_count = manifest["frame_count"]
    width = manifest["width"]
    height = manifest["height"]

    subjects = payload.get("subjects")
    if not isinstance(subjects, list) or not subjects:
        issues.append((HintStatus.REJECTED_MISMATCH, "hint must declare at least one subject"))
        subjects = []
    for subject in subjects:
        if not isinstance(subject, dict):
            issues.append((HintStatus.REJECTED_INTEGRITY, "subject must be an object"))
            continue
        unknown = _unknown_keys(subject, _ALLOWED_SUBJECT)
        if unknown is not None:
            issues.append((HintStatus.REJECTED_INTEGRITY, f"unknown subject field: {unknown}"))
            continue
        subject_id = subject.get("subject_id")
        if not isinstance(subject_id, str) or not subject_id:
            issues.append((HintStatus.REJECTED_INTEGRITY, "subject_id must be a string"))
            continue
        if subject_id in subject_ids:
            issues.append((HintStatus.REJECTED_INTEGRITY, f"duplicate subject_id: {subject_id}"))
            continue
        subject_ids.append(subject_id)
        frames = subject.get("frames")
        if not isinstance(frames, list) or len(frames) != frame_count:
            issues.append((HintStatus.REJECTED_MISMATCH, f"{subject_id}: frame list is incomplete"))
            continue
        seen_indices: set[int] = set()
        for frame in frames:
            if not isinstance(frame, dict):
                issues.append((HintStatus.REJECTED_INTEGRITY, "subject frame must be an object"))
                continue
            unknown = _unknown_keys(frame, _ALLOWED_SUBJECT_FRAME)
            if unknown is not None:
                issues.append(
                    (HintStatus.REJECTED_INTEGRITY, f"unknown subject frame field: {unknown}")
                )
                continue
            index = frame.get("index")
            if not _is_int(index) or not 0 <= index < frame_count:
                issues.append((HintStatus.REJECTED_MISMATCH, "subject frame index is invalid"))
                continue
            if index in seen_indices:
                issues.append((HintStatus.REJECTED_MISMATCH, f"duplicate subject frame {index}"))
                continue
            seen_indices.add(index)
            status = frame.get("status")
            confidence = _confidence(frame.get("confidence"))
            if confidence is None:
                issues.append(
                    (
                        HintStatus.REJECTED_INTEGRITY,
                        f"frame {index}: confidence must be a finite number within [0, 1]",
                    )
                )
                continue
            if status != "SUPPORTED":
                issues.append(
                    (HintStatus.REJECTED_LOW_CONFIDENCE, f"frame {index}: status {status}")
                )
                continue
            if confidence < min_confidence:
                issues.append(
                    (
                        HintStatus.REJECTED_LOW_CONFIDENCE,
                        f"frame {index}: confidence {confidence} < {min_confidence}",
                    )
                )
                continue
            rect = _parse_rect(frame.get("bounds_xyxy"), width=width, height=height)
            if rect is None:
                issues.append((HintStatus.REJECTED_MISMATCH, f"frame {index}: invalid bounds"))
                continue
            occluded = frame.get("subject_occluded")
            if not isinstance(occluded, bool):
                issues.append(
                    (HintStatus.REJECTED_INTEGRITY, f"frame {index}: subject_occluded must be bool")
                )
                continue
            if occluded:
                excluded_frames.add(index)
            subject_rects.setdefault(index, []).append(rect)
        if seen_indices != set(range(frame_count)):
            issues.append(
                (HintStatus.REJECTED_MISMATCH, f"{subject_id}: frame indices are incomplete")
            )

    alignment_steps: dict[tuple[int, int], tuple[int, int]] = {}
    intervals = payload.get("global_alignment")
    if not isinstance(intervals, list):
        issues.append((HintStatus.REJECTED_INTEGRITY, "global_alignment must be a list"))
        intervals = []
    seen_pairs: set[tuple[int, int]] = set()
    for interval in intervals:
        if not isinstance(interval, dict):
            issues.append((HintStatus.REJECTED_INTEGRITY, "alignment interval must be an object"))
            continue
        unknown = _unknown_keys(interval, _ALLOWED_INTERVAL)
        if unknown is not None:
            issues.append((HintStatus.REJECTED_INTEGRITY, f"unknown alignment field: {unknown}"))
            continue
        source_index = interval.get("source_index")
        target_index = interval.get("target_index")
        if not _is_int(source_index) or not _is_int(target_index):
            issues.append((HintStatus.REJECTED_MISMATCH, "alignment indices must be integers"))
            continue
        pair = (source_index, target_index)
        if pair in seen_pairs:
            issues.append((HintStatus.REJECTED_MISMATCH, f"duplicate alignment pair {pair}"))
            continue
        seen_pairs.add(pair)
        if not (0 <= source_index < frame_count - 1 and target_index == source_index + 1):
            issues.append(
                (
                    HintStatus.REJECTED_MISMATCH,
                    f"alignment pair {pair} is not in-range and adjacent",
                )
            )
            continue
        status = interval.get("status")
        confidence = _confidence(interval.get("confidence"))
        if confidence is None:
            issues.append(
                (
                    HintStatus.REJECTED_INTEGRITY,
                    f"pair {pair}: confidence must be a finite number within [0, 1]",
                )
            )
            continue
        if status != "SUPPORTED" or confidence < min_confidence:
            issues.append(
                (
                    HintStatus.REJECTED_LOW_CONFIDENCE,
                    f"pair {pair}: status {status}, confidence {confidence}",
                )
            )
            continue
        if (
            interval.get("reference") != "VIEW_SPACE"
            or interval.get("semantics") != "GLOBAL_VIEW_TRANSLATION"
        ):
            issues.append((HintStatus.REJECTED_MISMATCH, f"pair {pair}: unsupported semantics"))
            continue
        translation = interval.get("translation")
        if not isinstance(translation, dict):
            issues.append(
                (HintStatus.REJECTED_INTEGRITY, f"pair {pair}: translation must be object")
            )
            continue
        unknown = _unknown_keys(translation, _ALLOWED_TRANSLATION)
        if unknown is not None:
            issues.append(
                (HintStatus.REJECTED_INTEGRITY, f"pair {pair}: unknown translation field")
            )
            continue
        dx, dy = translation.get("dx"), translation.get("dy")
        if not _is_int(dx) or not _is_int(dy):
            issues.append((HintStatus.REJECTED_MISMATCH, f"pair {pair}: non-integer translation"))
            continue
        if abs(dx) > max_alignment_px or abs(dy) > max_alignment_px:
            issues.append(
                (HintStatus.REJECTED_MISMATCH, f"pair {pair}: translation exceeds policy")
            )
            continue
        if camera_motion == "STATIC" and (dx or dy):
            issues.append(
                (HintStatus.REJECTED_MISMATCH, f"pair {pair}: STATIC hint carries motion")
            )
            continue
        alignment_steps[pair] = (dx, dy)

    if camera_motion == "TRANSLATED":
        required = {(index, index + 1) for index in range(frame_count - 1)}
        if seen_pairs != required:
            issues.append((HintStatus.REJECTED_MISMATCH, "global alignment chain is incomplete"))

    if issues:
        status = next(
            (
                candidate
                for candidate in _STATUS_PRIORITY
                if any(item[0] is candidate for item in issues)
            ),
            HintStatus.REJECTED_INTEGRITY,
        )
        reason = next(item[1] for item in issues if item[0] is status)
        return _reject(
            mode=mode,
            status=status,
            reason=reason,
            digest=digest,
            clip_id=clip_id,
            camera_motion=camera_motion,
            issues=tuple(item[1] for item in issues),
        )

    return MotionHintPlan(
        profile=HINT_PROFILE,
        mode=mode,
        status=HintStatus.USABLE,
        reason=None,
        digest=digest,
        clip_id=clip_id,
        camera_motion=camera_motion,
        subjects=tuple(subject_ids),
        excluded_frames=frozenset(excluded_frames),
        subject_rects={index: tuple(rects) for index, rects in subject_rects.items()},
        alignment_steps=alignment_steps,
        issues=(),
    )
