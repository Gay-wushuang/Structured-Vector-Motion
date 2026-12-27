"""Small deterministic utilities shared by the C7 restoration modules."""

from __future__ import annotations

import hashlib
import json
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np


def canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def digest_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def digest_json(value: Any) -> str:
    return digest_bytes(canonical_json(value).encode("utf-8"))


def digest_array(array: np.ndarray) -> str:
    return digest_bytes(np.ascontiguousarray(array).tobytes())


def digest_file(path: Path) -> str:
    return digest_bytes(path.read_bytes())


def parse_evidence(data: bytes) -> Any:
    """Reject ambiguous mappings and strings that cannot be published as UTF-8."""

    def unique(pairs: list[tuple[str, Any]]) -> dict:
        record = dict(pairs)
        if len(record) != len(pairs):
            raise ValueError("duplicate JSON key")
        return record

    payload = json.loads(data.decode("utf-8"), object_pairs_hook=unique)
    canonical_json(payload).encode("utf-8")
    return payload


def read_json(path: Path) -> Any:
    try:
        return parse_evidence(path.read_bytes())
    except (ValueError, RecursionError) as error:
        raise ValueError(f"{path.name}: invalid JSON: {error}") from error


def write_json(path: Path, content: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(content, indent=2, sort_keys=True, allow_nan=False, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    temporary.replace(path)


def fraction_text(numerator: int, denominator: int) -> str:
    value = Fraction(numerator, denominator)
    return f"{value.numerator}/{value.denominator}"


def fraction_record(numerator: int, denominator: int) -> dict[str, int]:
    value = Fraction(numerator, denominator)
    return {"numerator": value.numerator, "denominator": value.denominator}


def frame_names(frame_count: int) -> tuple[str, ...]:
    return tuple(f"{index:06d}.png" for index in range(frame_count))


def read_fraction(value: object, label: str) -> Fraction:
    if isinstance(value, dict):
        numerator = value.get("numerator")
        denominator = value.get("denominator")
        if not isinstance(numerator, int) or isinstance(numerator, bool):
            raise ValueError(f"{label}: numerator must be an integer")
        if not isinstance(denominator, int) or isinstance(denominator, bool) or denominator <= 0:
            raise ValueError(f"{label}: denominator must be a positive integer")
        return Fraction(numerator, denominator)
    if isinstance(value, str):
        try:
            result = Fraction(value)
        except (ValueError, ZeroDivisionError) as error:
            raise ValueError(f"{label}: invalid rational value") from error
        if result.denominator <= 0:
            raise ValueError(f"{label}: denominator must be positive")
        return result
    raise ValueError(f"{label}: expected an object or rational string")


def freeze_mask(mask: np.ndarray) -> np.ndarray:
    frozen = np.ascontiguousarray(mask, dtype=bool)
    frozen.setflags(write=False)
    return frozen
