"""Long-lived structural defects. Only source pixels enter the memory."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import memory_ink as mi
import numpy as np
import part_drift as pd
import part_follow as pf
import run_tracks as rt
import structure_memory as sm


def _collect(frames, gs, pair, parts):
    part, track = pair
    motion, valid, seeds, rect, crops, area = pd._prepare(gs, part, track, margin=24)
    visible = np.array([x is not None for x in crops])
    tiles = np.stack([x if x is not None else np.zeros_like(area) for x in crops])
    bank = sm.gallery(tiles, area, visible)
    track["memory"] = sm.preview(bank, track, rect, frames, area)
    proposals = []
    if len(bank.ids) < 8 or rt._inside(part, parts):
        return proposals
    for seed in mi.seeds(bank, tiles, area):
        case = mi.check(tiles, *seed)
        if case is None or not visible[case["donors"][0] : case["donors"][-1] + 1].all():
            continue
        group = mi.restore(frames, rect, track, case)
        if group:
            kind = "missing" if case["sign"] > 0 else "bridge"
            proposals.append((kind, group, case["donors"], track))
    prep = motion, valid, seeds, rect, tiles, area
    for group, donors in sm.bends(track, bank, prep):
        proposals.append(("warp", group, donors, track))
    return proposals


def _entry(shape, kind, group, donors, track):
    n = len(group)
    peak = max(group, key=lambda t: t[5] - t[6]) if kind == "warp" else group[n // 2]
    i, (x, y) = peak[:2]
    radius = (38 if max(peak[2].shape[:2]) > 41 else 20) if kind == "warp" else 16
    x0, y0 = max(0, x - radius), max(0, y - radius)
    return dict(
        start=group[0][0],
        end=group[-1][0],
        frame=i,
        track=track["id"],
        box=[x0, y0, min(shape[1] - x0, 2 * radius + 1), min(shape[0] - y0, 2 * radius + 1)],
        kind=kind,
        action="repair",
        pixels=0,
        long=True,
        donors=donors,
        path=[[k, *centre] for k, centre, *_ in group],
        reason={
            "missing": "前后三次观测均有连续线段，恢复持续中断的局部笔画",
            "bridge": "两侧各三帧确认分离，移除持续多帧的错误连接",
            "warp": "扣除整体运动后，轮廓持续偏离多次观测的稳定形态，前后均有支持",
        }[kind],
    )


def _ink(frames, out, event, group, used):
    if any(i in used and (used[i][region] & mask).any() for i, _, region, _, mask in group):
        return False
    for i, _, region, result, mask in group:
        if i not in used:
            used[i] = np.zeros(frames[i].shape[:2], bool)
        if out[i] is frames[i]:
            out[i] = frames[i].copy()
        used[i][region] |= mask
        out[i][region][mask] = result[mask]
        event["pixels"] += int(mask.sum())
    return True


def _apply_memory(frames, workers, gs, parts, contacts, out, used):
    with ThreadPoolExecutor(max_workers=workers) as pool:
        groups = pool.map(lambda p: _collect(frames, gs, p, parts), parts)
        proposals = [item for group in groups for item in group]
    events = []

    def priority(p):
        kind, group, _, _ = p
        return (kind == "warp", -len(group), -max(t[7] for t in group) if kind == "warp" else 0)

    for kind, group, donors, track in sorted(proposals, key=priority):
        e = _entry(gs[0].shape, kind, group, donors, track)
        if rt._guard(e, group, contacts):
            e.update(action="review", reason="长时变化与接触或前景轨迹相交，保留原画")
        elif kind == "warp":
            e["peakOffset"] = round(max(t[7] for t in group), 3)
            if not rt._apply(frames, out, e, group, used, gs, track):
                continue
        elif not _ink(frames, out, e, group, used):
            continue
        events.append(e)
    return events


def process(
    frames: list[np.ndarray], workers: int = 1
) -> tuple[list[np.ndarray], list[dict], list[dict]]:
    """Process one shot. Track IDs are temporary and never cross a cut."""
    if not frames or not 1 <= workers <= 8:
        raise ValueError("需要原始画面和 1–8 个工作线程")
    gs, parts = pf.follow(frames, workers)
    return rt.inspect_shot(frames, workers, gs, parts, memory_pass=_apply_memory)
