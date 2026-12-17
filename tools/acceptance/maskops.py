"""Independent pixel-set, component, topology and boundary oracle math."""

from __future__ import annotations

import hashlib
import math
import struct
from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class Component:
    label: int
    bounds: tuple[int, int, int, int]
    pixel_area: int
    centroid: tuple[float, float]
    hole_count: int
    component_digest: str
    pixels: tuple[int, ...]


def _canonical_number(value: float) -> float:
    result = float(format(value, ".12g"))
    return 0.0 if result == 0 else result


def _flat_mask(mask: bytes, width: int, height: int) -> list[bool]:
    if len(mask) != width * height:
        raise ValueError("Mask length does not match its dimensions")
    return [value != 0 for value in mask]


def label_components(mask: bytes, width: int, height: int) -> list[Component]:
    """8-connected foreground components with deterministic ordering."""

    foreground = _flat_mask(mask, width, height)
    labels = [-1] * (width * height)
    raw: list[tuple[list[int], tuple[int, int, int, int]]] = []
    for start in range(len(foreground)):
        if not foreground[start] or labels[start] != -1:
            continue
        queue = deque([start])
        labels[start] = len(raw)
        pixels: list[int] = []
        while queue:
            index = queue.popleft()
            pixels.append(index)
            x, y = index % width, index // width
            for offset_y in (-1, 0, 1):
                for offset_x in (-1, 0, 1):
                    if offset_x == 0 and offset_y == 0:
                        continue
                    neighbour_x, neighbour_y = x + offset_x, y + offset_y
                    if not (0 <= neighbour_x < width and 0 <= neighbour_y < height):
                        continue
                    neighbour = neighbour_y * width + neighbour_x
                    if foreground[neighbour] and labels[neighbour] == -1:
                        labels[neighbour] = labels[start]
                        queue.append(neighbour)
        xs = [index % width for index in pixels]
        ys = [index // width for index in pixels]
        raw.append((pixels, (min(xs), min(ys), max(xs) + 1, max(ys) + 1)))

    components: list[Component] = []
    for label, (pixels, bounds) in enumerate(raw):
        width_box = bounds[2] - bounds[0]
        height_box = bounds[3] - bounds[1]
        relative = {(index % width - bounds[0], index // width - bounds[1]) for index in pixels}
        hasher = hashlib.sha256()
        hasher.update(b"svm-component-pixel-set-v0.1\x00")
        hasher.update(struct.pack(">II", width_box, height_box))
        for relative_y in range(height_box):
            for relative_x in sorted(x for x, y in relative if y == relative_y):
                hasher.update(struct.pack(">II", relative_x, relative_y))
        centroid = (
            _canonical_number(sum(index % width for index in pixels) / len(pixels)),
            _canonical_number(sum(index // width for index in pixels) / len(pixels)),
        )
        components.append(
            Component(
                label=label,
                bounds=bounds,
                pixel_area=len(pixels),
                centroid=centroid,
                hole_count=_hole_count(relative, width_box, height_box),
                component_digest="sha256:" + hasher.hexdigest(),
                pixels=tuple(pixels),
            )
        )
    components.sort(
        key=lambda item: (
            item.bounds[1],
            item.bounds[0],
            item.bounds[3],
            item.bounds[2],
            item.pixel_area,
            item.centroid,
            item.component_digest,
        )
    )
    return [
        Component(
            label=index,
            bounds=item.bounds,
            pixel_area=item.pixel_area,
            centroid=item.centroid,
            hole_count=item.hole_count,
            component_digest=item.component_digest,
            pixels=item.pixels,
        )
        for index, item in enumerate(components, start=1)
    ]


def _hole_count(relative: set[tuple[int, int]], width: int, height: int) -> int:
    """Count free 4-connected regions enclosed by this pixel set inside its bbox."""

    free = {(x, y) for y in range(height) for x in range(width) if (x, y) not in relative}
    holes = 0
    while free:
        start = next(iter(free))
        queue = deque([start])
        free.remove(start)
        touches_border = False
        while queue:
            x, y = queue.popleft()
            if x in (0, width - 1) or y in (0, height - 1):
                touches_border = True
            for neighbour in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if neighbour in free:
                    free.remove(neighbour)
                    queue.append(neighbour)
        if not touches_border:
            holes += 1
    return holes


def mask_iou(left: bytes, right: bytes) -> float | None:
    if len(left) != len(right) or not left:
        raise ValueError("Masks must be non-empty and equally sized")
    intersection = sum(1 for a, b in zip(left, right, strict=True) if a and b)
    union = sum(1 for a, b in zip(left, right, strict=True) if a or b)
    if union == 0:
        return None
    return intersection / union


def xor_count(left: bytes, right: bytes) -> int:
    if len(left) != len(right):
        raise ValueError("Masks must be equally sized")
    return sum(1 for a, b in zip(left, right, strict=True) if bool(a) != bool(b))


def _boundary_points(mask: bytes, width: int, height: int) -> list[tuple[int, int]]:
    foreground = [value != 0 for value in mask]
    points: list[tuple[int, int]] = []
    for index, value in enumerate(foreground):
        if not value:
            continue
        x, y = index % width, index // width
        if (
            x == 0
            or y == 0
            or x == width - 1
            or y == height - 1
            or not foreground[index - 1]
            or not foreground[index + 1]
            or not foreground[index - width]
            or not foreground[index + width]
        ):
            points.append((x, y))
    return points


def boundary_distances(
    candidate: bytes, truth: bytes, width: int, height: int
) -> tuple[float, float, float, float] | None:
    """Symmetric directed boundary distances, or None when either boundary is empty."""

    candidate_points = _boundary_points(candidate, width, height)
    truth_points = _boundary_points(truth, width, height)
    if not candidate_points or not truth_points:
        return None
    forward = _directed_distances(candidate_points, truth_points)
    backward = _directed_distances(truth_points, candidate_points)
    return (
        sum(forward) / len(forward),
        sum(backward) / len(backward),
        max(forward),
        max(backward),
    )


def _directed_distances(
    points: list[tuple[int, int]], targets: list[tuple[int, int]]
) -> list[float]:
    result = []
    for x, y in points:
        result.append(min(math.hypot(x - tx, y - ty) for tx, ty in targets))
    return result


@dataclass(frozen=True)
class ComponentMatch:
    truth_index: int
    candidate_index: int
    iou: float


def match_components(
    truth: list[Component], candidate: list[Component]
) -> tuple[list[ComponentMatch], list[int], list[int]]:
    """One-to-one IoU matching with deterministic tie-breaking."""

    scored: list[tuple[float, int, int]] = []
    truth_sets = [set(item.pixels) for item in truth]
    candidate_sets = [set(item.pixels) for item in candidate]
    for truth_index, truth_pixels in enumerate(truth_sets):
        for candidate_index, candidate_pixels in enumerate(candidate_sets):
            union = len(truth_pixels | candidate_pixels)
            if union == 0:
                continue
            iou = len(truth_pixels & candidate_pixels) / union
            if iou >= 0.5:
                scored.append((iou, truth_index, candidate_index))
    scored.sort(key=lambda item: (-item[0], item[2], item[1]))
    used_truth: set[int] = set()
    used_candidate: set[int] = set()
    matches: list[ComponentMatch] = []
    for iou, truth_index, candidate_index in scored:
        if truth_index in used_truth or candidate_index in used_candidate:
            continue
        used_truth.add(truth_index)
        used_candidate.add(candidate_index)
        matches.append(ComponentMatch(truth_index, candidate_index, iou))
    matches.sort(key=lambda item: item.truth_index)
    unmatched_truth = [index for index in range(len(truth)) if index not in used_truth]
    unmatched_candidate = [index for index in range(len(candidate)) if index not in used_candidate]
    return matches, unmatched_candidate, unmatched_truth
