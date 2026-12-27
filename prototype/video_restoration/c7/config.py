"""Versioned C7 restoration configuration."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from fractions import Fraction
from pathlib import Path
from typing import Any

from .hints import HINT_MODES
from .util import digest_json, parse_evidence

CONFIG_PROFILE = "svm-c7-restoration-config@0.1"

_ALLOWED_TOP_LEVEL = frozenset({"profile", "repair", "ghost", "defect", "photometric", "hints"})
_ALLOWED_REPAIR = frozenset(
    {"window_radius", "minimum_observations", "donor_tolerance_dn", "max_changed_fraction"}
)
_ALLOWED_GHOST = frozenset({"max_residual_dn", "max_local_range_dn"})
_ALLOWED_DEFECT = frozenset({"context_radius_px", "min_context_pixels", "min_context_fraction"})
_ALLOWED_PHOTOMETRIC = frozenset(
    {
        "enabled",
        "max_abs_luma_offset",
        "max_abs_channel_offset",
        "stable_min_frames",
        "stable_min_pixels",
        "stable_max_residual_p95_dn",
        "max_same_sign_run",
    }
)
_ALLOWED_HINTS = frozenset({"mode", "min_confidence", "max_alignment_px"})


def _section(payload: dict, name: str, allowed: frozenset[str]) -> dict:
    value = payload.get(name, {})
    if not isinstance(value, dict):
        raise ValueError(f"config.{name} must be an object")
    unknown = sorted(str(key) for key in value if key not in allowed)
    if unknown:
        raise ValueError(f"config.{name}: unknown field {unknown[0]}")
    return value


def _integer(value: object, label: str, minimum: int, maximum: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"{label} must be an integer")
    if not minimum <= value <= maximum:
        raise ValueError(f"{label} must be within [{minimum}, {maximum}]")
    return value


def _number(value: object, label: str, minimum: float, maximum: float) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"{label} must be a number")
    if not minimum <= value <= maximum:
        raise ValueError(f"{label} must be within [{minimum}, {maximum}]")
    return float(value)


def _fraction(value: object, label: str) -> Fraction:
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a fraction")
    try:
        fraction = Fraction(value) if isinstance(value, (int, float, str)) else None
    except (ValueError, ZeroDivisionError, OverflowError) as error:
        raise ValueError(f"{label} must be a fraction") from error
    if fraction is None or not Fraction(0) < fraction <= Fraction(1):
        raise ValueError(f"{label} must be within (0, 1]")
    return fraction


@dataclass(frozen=True, slots=True)
class RepairConfig:
    profile: str
    window_radius: int
    minimum_observations: int
    donor_tolerance_dn: int
    max_changed_fraction: Fraction
    ghost_max_residual_dn: int
    ghost_max_local_range_dn: int
    defect_context_radius_px: int
    defect_min_context_pixels: int
    defect_min_context_fraction: float
    photometric_enabled: bool
    photometric_max_abs_luma_offset: int
    photometric_max_abs_channel_offset: int
    photometric_stable_min_frames: int
    photometric_stable_min_pixels: int
    photometric_stable_max_residual_p95_dn: float
    photometric_max_same_sign_run: int
    hint_mode: str
    hint_min_confidence: float
    hint_max_alignment_px: int
    # Raw evidence is separate from the normalized configuration identity.
    source_bytes: bytes = field(default=b"", repr=False, compare=False)

    @property
    def digest(self) -> str:
        return digest_json(self.record())

    def record(self) -> dict[str, Any]:
        return {
            "profile": self.profile,
            "repair": {
                "window_radius": self.window_radius,
                "minimum_observations": self.minimum_observations,
                "donor_tolerance_dn": self.donor_tolerance_dn,
                "max_changed_fraction": f"{self.max_changed_fraction.numerator}/"
                f"{self.max_changed_fraction.denominator}",
            },
            "ghost": {
                "max_residual_dn": self.ghost_max_residual_dn,
                "max_local_range_dn": self.ghost_max_local_range_dn,
            },
            "defect": {
                "context_radius_px": self.defect_context_radius_px,
                "min_context_pixels": self.defect_min_context_pixels,
                "min_context_fraction": self.defect_min_context_fraction,
            },
            "photometric": {
                "enabled": self.photometric_enabled,
                "max_abs_luma_offset": self.photometric_max_abs_luma_offset,
                "max_abs_channel_offset": self.photometric_max_abs_channel_offset,
                "stable_min_frames": self.photometric_stable_min_frames,
                "stable_min_pixels": self.photometric_stable_min_pixels,
                "stable_max_residual_p95_dn": self.photometric_stable_max_residual_p95_dn,
                "max_same_sign_run": self.photometric_max_same_sign_run,
            },
            "hints": {
                "mode": self.hint_mode,
                "min_confidence": self.hint_min_confidence,
                "max_alignment_px": self.hint_max_alignment_px,
            },
        }


def parse_config(payload: object) -> RepairConfig:
    if not isinstance(payload, dict):
        raise ValueError("config must be an object")
    unknown = sorted(str(key) for key in payload if key not in _ALLOWED_TOP_LEVEL)
    if unknown:
        raise ValueError(f"config: unknown field {unknown[0]}")
    if payload.get("profile", CONFIG_PROFILE) != CONFIG_PROFILE:
        raise ValueError("config profile is unsupported")
    repair = _section(payload, "repair", _ALLOWED_REPAIR)
    ghost = _section(payload, "ghost", _ALLOWED_GHOST)
    defect = _section(payload, "defect", _ALLOWED_DEFECT)
    photometric = _section(payload, "photometric", _ALLOWED_PHOTOMETRIC)
    hints = _section(payload, "hints", _ALLOWED_HINTS)

    hint_mode = hints.get("mode", "optional")
    if hint_mode not in HINT_MODES:
        raise ValueError("config.hints.mode must be 'off' or 'optional'")
    enabled = photometric.get("enabled", True)
    if not isinstance(enabled, bool):
        raise ValueError("config.photometric.enabled must be a boolean")
    return RepairConfig(
        profile=CONFIG_PROFILE,
        window_radius=_integer(repair.get("window_radius", 2), "window_radius", 0, 8),
        minimum_observations=_integer(
            repair.get("minimum_observations", 2), "minimum_observations", 2, 8
        ),
        donor_tolerance_dn=_integer(
            repair.get("donor_tolerance_dn", 2), "donor_tolerance_dn", 0, 16
        ),
        max_changed_fraction=_fraction(
            repair.get("max_changed_fraction", "1/4"), "max_changed_fraction"
        ),
        ghost_max_residual_dn=_integer(
            ghost.get("max_residual_dn", 80), "ghost.max_residual_dn", 0, 255
        ),
        ghost_max_local_range_dn=_integer(
            ghost.get("max_local_range_dn", 100), "ghost.max_local_range_dn", 0, 255
        ),
        defect_context_radius_px=_integer(
            defect.get("context_radius_px", 2), "defect.context_radius_px", 1, 8
        ),
        defect_min_context_pixels=_integer(
            defect.get("min_context_pixels", 12), "defect.min_context_pixels", 1, 4096
        ),
        defect_min_context_fraction=_number(
            defect.get("min_context_fraction", 0.9), "defect.min_context_fraction", 0.0, 1.0
        ),
        photometric_enabled=enabled,
        photometric_max_abs_luma_offset=_integer(
            photometric.get("max_abs_luma_offset", 32),
            "photometric.max_abs_luma_offset",
            0,
            255,
        ),
        photometric_max_abs_channel_offset=_integer(
            photometric.get("max_abs_channel_offset", 16),
            "photometric.max_abs_channel_offset",
            0,
            255,
        ),
        photometric_stable_min_frames=_integer(
            photometric.get("stable_min_frames", 5), "photometric.stable_min_frames", 1, 256
        ),
        photometric_stable_min_pixels=_integer(
            photometric.get("stable_min_pixels", 64), "photometric.stable_min_pixels", 1, 1 << 20
        ),
        photometric_stable_max_residual_p95_dn=_number(
            photometric.get("stable_max_residual_p95_dn", 2.0),
            "photometric.stable_max_residual_p95_dn",
            0.0,
            255.0,
        ),
        photometric_max_same_sign_run=_integer(
            photometric.get("max_same_sign_run", 2), "photometric.max_same_sign_run", 0, 256
        ),
        hint_mode=hint_mode,
        hint_min_confidence=_number(
            hints.get("min_confidence", 0.9), "hints.min_confidence", 0.0, 1.0
        ),
        hint_max_alignment_px=_integer(
            hints.get("max_alignment_px", 8), "hints.max_alignment_px", 0, 64
        ),
    )


def load_config(path: Path) -> RepairConfig:
    data = path.read_bytes()
    try:
        payload = parse_evidence(data)
    except (ValueError, RecursionError) as error:
        raise ValueError(f"{path.name}: invalid JSON: {error}") from error
    return replace(parse_config(payload), source_bytes=data)
