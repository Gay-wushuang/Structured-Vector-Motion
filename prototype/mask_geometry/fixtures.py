"""Named positive and negative fixtures for the mask-geometry prototype.

The fixtures are human-readable ASCII masks. ``encode_rows`` turns them into
8-bit grayscale PNG bytes at test time, so no binary fixture needs to be
regenerated. A row character of ``1`` means foreground 255; ``0`` means
background 0.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

from mask_geometry import FrameSource, MaskGeometryRequest

FIXTURE_SOURCE_ID = "artifact:" + hashlib.sha256(b"mask-geometry-fixture-source").hexdigest()


@dataclass(frozen=True)
class MaskCase:
    name: str
    rows: tuple[str, ...]
    seed: tuple[int, int] | None = None
    expected_error: str | None = None
    description: str = ""


CASES: tuple[MaskCase, ...] = (
    MaskCase(
        name="single_rect",
        rows=(
            "000000",
            "011100",
            "011100",
            "011100",
            "000000",
            "000000",
        ),
        description="One 3x3 rectangle away from the border.",
    ),
    MaskCase(
        name="l_shape",
        rows=(
            "000000",
            "011000",
            "011000",
            "011000",
            "011100",
            "000000",
        ),
        description="One 4-connected L-shaped component; polygon area must be below AABB area.",
    ),
    MaskCase(
        name="minimal_2x2_block",
        rows=(
            "0000",
            "0110",
            "0110",
            "0000",
        ),
        description="The smallest accepted component is one 2x2 pixel square.",
    ),
    MaskCase(
        name="same_shape_two_positions",
        rows=(
            "00000000",
            "01100000",
            "01100000",
            "00000000",
            "00000000",
            "00000110",
            "00000110",
            "00000000",
        ),
        seed=(1, 1),
        description="Two 2x2 components with the same digest at different positions.",
    ),
    MaskCase(
        name="two_components_seed_left",
        rows=(
            "00000000",
            "01100110",
            "01100110",
            "00000000",
            "00000000",
        ),
        seed=(1, 1),
        description="Two components; the explicit seed selects only the left 2x2 block.",
    ),
    MaskCase(
        name="two_components_no_seed",
        rows=(
            "00000000",
            "01100110",
            "01100110",
            "00000000",
            "00000000",
        ),
        expected_error="MULTIPLE_COMPONENTS",
        description="Two components without a seed are ambiguous.",
    ),
    MaskCase(
        name="hole_ring",
        rows=(
            "0000000",
            "0111110",
            "0100010",
            "0100010",
            "0100010",
            "0111110",
            "0000000",
        ),
        seed=(1, 1),
        expected_error="HOLE_NOT_SUPPORTED",
        description="A 5x5 ring has an interior hole.",
    ),
    MaskCase(
        name="nested_island_outer",
        rows=(
            "000000000",
            "011111110",
            "010000010",
            "010000010",
            "010011010",
            "010011010",
            "010000010",
            "011111110",
            "000000000",
        ),
        seed=(1, 1),
        expected_error="HOLE_NOT_SUPPORTED",
        description="Selecting the enclosing ring still has a hole.",
    ),
    MaskCase(
        name="nested_island_inner",
        rows=(
            "000000000",
            "011111110",
            "010000010",
            "010000010",
            "010011010",
            "010011010",
            "010000010",
            "011111110",
            "000000000",
        ),
        seed=(4, 4),
        expected_error="NESTED_COMPONENT",
        description="A 2x2 island inside another component's hole is nested.",
    ),
    MaskCase(
        name="border_touching",
        rows=(
            "00000",
            "11100",
            "11100",
            "11100",
            "00000",
        ),
        expected_error="BORDER_TOUCHING_COMPONENT",
        description="A component touching x=0 may be clipped.",
    ),
    MaskCase(
        name="full_foreground",
        rows=(
            "1111",
            "1111",
            "1111",
            "1111",
        ),
        expected_error="FULL_FOREGROUND_MASK",
        description="The whole canvas is foreground; no background boundary exists.",
    ),
    MaskCase(
        name="empty_mask",
        rows=(
            "0000",
            "0000",
            "0000",
        ),
        expected_error="EMPTY_MASK",
        description="No foreground pixels.",
    ),
    MaskCase(
        name="diagonal_touch",
        rows=(
            "000000",
            "011000",
            "011000",
            "000110",
            "000110",
            "000000",
        ),
        expected_error="NON_MANIFOLD_SUPPORT",
        description="Two 2x2 blocks touch only at one corner under 8-connectivity.",
    ),
    MaskCase(
        name="single_pixel",
        rows=(
            "0000",
            "0100",
            "0000",
            "0000",
        ),
        expected_error="DEGENERATE_COMPONENT",
        description="One-pixel components are rejected by the prototype minimum area.",
    ),
    MaskCase(
        name="seed_on_background",
        rows=(
            "0000",
            "0110",
            "0110",
            "0000",
        ),
        seed=(0, 0),
        expected_error="SEED_NOT_FOREGROUND",
        description="An explicit seed must lie on a foreground pixel.",
    ),
    MaskCase(
        name="seed_out_of_bounds",
        rows=(
            "0000",
            "0110",
            "0110",
            "0000",
        ),
        seed=(9, 9),
        expected_error="SEED_OUT_OF_BOUNDS",
        description="An explicit seed must be inside the mask.",
    ),
)


def case_size(case: MaskCase) -> tuple[int, int]:
    _validate_rows(case.rows)
    return len(case.rows[0]), len(case.rows)


def case_pixel_count(case: MaskCase) -> int:
    return sum(row.count("1") for row in case.rows)


def selected_pixel_count(case: MaskCase) -> int:
    """Count the foreground component selected by the case, using 8-connectivity."""

    _validate_rows(case.rows)
    if case.seed is None:
        return case_pixel_count(case)
    width, height = case_size(case)
    seed_x, seed_y = case.seed
    if not (0 <= seed_x < width and 0 <= seed_y < height) or case.rows[seed_y][seed_x] != "1":
        return 0
    pending = [(seed_x, seed_y)]
    visited: set[tuple[int, int]] = set()
    while pending:
        x, y = pending.pop()
        if (x, y) in visited:
            continue
        visited.add((x, y))
        for delta_y in (-1, 0, 1):
            for delta_x in (-1, 0, 1):
                if delta_x == 0 and delta_y == 0:
                    continue
                next_x, next_y = x + delta_x, y + delta_y
                if (
                    0 <= next_x < width
                    and 0 <= next_y < height
                    and case.rows[next_y][next_x] == "1"
                    and (next_x, next_y) not in visited
                ):
                    pending.append((next_x, next_y))
    return len(visited)


def encode_rows(rows: tuple[str, ...]) -> bytes:
    """Encode ASCII rows as an 8-bit grayscale PNG using OpenCV."""

    _validate_rows(rows)
    cv2, np = _opencv()
    image = np.array(
        [[255 if character == "1" else 0 for character in row] for row in rows],
        dtype=np.uint8,
    )
    success, encoded = cv2.imencode(".png", image)
    if not success:
        raise RuntimeError("OpenCV failed to encode the fixture mask")
    return encoded.tobytes()


def encode_rows_pillow(rows: tuple[str, ...]) -> bytes:
    """Encode the same ASCII rows with Pillow, for encoding-independence tests."""

    _validate_rows(rows)
    from io import BytesIO

    from PIL import Image

    image = Image.new("L", (len(rows[0]), len(rows)), 0)
    for y, row in enumerate(rows):
        for x, character in enumerate(row):
            if character == "1":
                image.putpixel((x, y), 255)
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def make_request(
    case: MaskCase,
    *,
    content: bytes | None = None,
    mask_artifact_id: str | None = None,
    expected_dimensions: tuple[int, int] | None = None,
    expected_component_digest: str | None = None,
    expected_mask_pixel_digest: str | None = None,
    threshold: int = 128,
    polarity: str = "light",
) -> MaskGeometryRequest:
    mask_bytes = content if content is not None else encode_rows(case.rows)
    return MaskGeometryRequest(
        mask_bytes=mask_bytes,
        mask_artifact_id=mask_artifact_id
        if mask_artifact_id is not None
        else artifact_id(mask_bytes),
        frame_source=FrameSource(
            source_artifact_id=FIXTURE_SOURCE_ID,
            occurrence_id="fixture:occurrence:0001",
            tick=0,
            frame_index=0,
        ),
        threshold=threshold,
        polarity=polarity,
        component_seed=case.seed,
        expected_dimensions=expected_dimensions,
        expected_component_digest=expected_component_digest,
        expected_mask_pixel_digest=expected_mask_pixel_digest,
    )


def artifact_id(content: bytes) -> str:
    return "artifact:" + hashlib.sha256(content).hexdigest()


def _validate_rows(rows: tuple[str, ...]) -> None:
    if not rows or not rows[0]:
        raise ValueError("Fixture rows must be non-empty")
    width = len(rows[0])
    if any(len(row) != width for row in rows):
        raise ValueError("Fixture rows must have equal length")
    if any(character not in {"0", "1"} for row in rows for character in row):
        raise ValueError("Fixture rows may contain only 0 and 1")


def _opencv() -> tuple[Any, Any]:
    try:
        import cv2  # pyright: ignore[reportMissingImports]
        import numpy as np
    except ImportError as exc:
        raise RuntimeError("Fixture encoding requires the 'analysis' optional dependency") from exc
    return cv2, np
