"""A-012 defect fixes: binary validation, edge cases, RSS, and manifest checks."""

from __future__ import annotations

import ctypes
import sys
import threading
import time
import tracemalloc
from typing import Any

import experiments_a010 as exp10
import experiments_a011 as exp11
import mask_geometry as mg


def diagonal_contact_mask() -> Any:
    _, np = mg._opencv()
    mask = np.zeros((6, 6), dtype=np.uint8)
    mask[1:3, 1:3] = 255
    mask[3:5, 3:5] = 255
    return mask


def one_pixel_noise_mask() -> Any:
    _, np = mg._opencv()
    mask = np.zeros((8, 8), dtype=np.uint8)
    mask[1:4, 1:4] = 255
    mask[6, 6] = 255
    return mask


def thin_line_mask() -> Any:
    _, np = mg._opencv()
    mask = np.zeros((8, 8), dtype=np.uint8)
    mask[3, 1:7] = 255
    return mask


def high_noise_mask(size: int = 256, density: float = 0.03) -> Any:
    _, np = mg._opencv()
    rng = np.random.default_rng(20261203)
    mask = (rng.random((size, size)) < density).astype(np.uint8) * 255
    return mask


def non_binary_results() -> dict[str, Any]:
    _, np = mg._opencv()
    masks = {
        "0-1": np.array([[0, 1], [1, 0]], dtype=np.uint8),
        "0-128-255": np.array([[0, 128, 255], [255, 0, 128]], dtype=np.uint8),
    }
    results = {}
    for name, mask in masks.items():
        entry = {}
        for producer, function in (
            ("native", exp11.native_geometry),
            ("python_set", exp11.python_set_geometry),
        ):
            try:
                function(mask)
                entry[producer] = "accepted"
            except exp11.A011Error as error:
                entry[producer] = str(error)
        results[name] = entry
    return results


def diagonal_results() -> dict[str, Any]:
    mask = diagonal_contact_mask()
    entry: dict[str, Any] = {}
    try:
        geometry, _ = exp11.native_geometry(mask)
        entry["native"] = {"status": "accepted", "polygons": len(geometry["polygons"])}
    except exp11.A011Error as error:
        entry["native"] = {"status": str(error)}
    try:
        exp11.python_set_geometry(mask)
        entry["python_set"] = "accepted"
    except mg.MaskGeometryError as error:
        entry["python_set"] = error.code
    return entry


def one_pixel_results() -> dict[str, Any]:
    mask = one_pixel_noise_mask()
    native = exp11.native_metrics(mask)
    python_set = exp11.python_set_metrics(mask)
    return {
        "native": {
            "polygon_count": native["polygon_count"],
            "skipped_polygons": native["skipped_polygons"],
            "area_error": native["area_error"],
            "vertex_count": native["vertex_count"],
        },
        "python_set": {
            "polygon_count": python_set["polygon_count"],
            "component_count": python_set["component_count"],
            "area_error": python_set["area_error"],
            "vertex_count": python_set["vertex_count"],
        },
    }


def thin_results() -> dict[str, Any]:
    mask = thin_line_mask()
    try:
        exp11.native_geometry(mask)
        native = "accepted"
    except exp11.A011Error as error:
        native = str(error)
    python_set = exp11.python_set_metrics(mask)
    return {
        "native": native,
        "python_set": {
            "polygon_count": python_set["polygon_count"],
            "polygon_area": python_set["polygon_area"],
            "vertex_count": python_set["vertex_count"],
        },
    }


def complex_holes_results() -> dict[str, Any]:
    fixture = exp10.concentric_nesting()
    native = exp11.native_metrics(fixture["mask"])
    python_set = exp11.python_set_metrics(fixture["mask"])
    return {
        "native": {
            "contours": native["contour_count"],
            "exteriors": native["exterior_count"],
            "holes": native["hole_count"],
            "polygons": native["polygon_count"],
            "hole_counts": native["hole_counts"],
            "levels": native["hierarchy_levels"],
            "area_error": native["area_error"],
        },
        "python_set": {
            "polygons": python_set["polygon_count"],
            "hole_counts": python_set["hole_counts"],
            "area_error": python_set["area_error"],
        },
    }


def high_noise_results(size: int = 256) -> dict[str, Any]:
    mask = high_noise_mask(size)
    try:
        native = exp11.native_metrics(mask)
        native_result: dict[str, Any] = {
            "contours": native["contour_count"],
            "polygons": native["polygon_count"],
            "skipped": native["skipped_polygons"],
            "holes": native["hole_count"],
            "area_error": native["area_error"],
            "vertices": native["vertex_count"],
            "seconds": native["seconds"],
        }
    except exp11.A011Error as error:
        native_result = {"status": str(error)}
    try:
        python_set = exp11.python_set_metrics(mask)
        python_result: dict[str, Any] = {
            "polygons": python_set["polygon_count"],
            "components": python_set["component_count"],
            "area_error": python_set["area_error"],
            "vertices": python_set["vertex_count"],
            "seconds": python_set["seconds"],
        }
    except mg.MaskGeometryError as error:
        python_result = {"status": error.code}
    return {"size": size, "native": native_result, "python_set": python_result}


def run_all() -> dict[str, Any]:
    return {
        "non_binary": non_binary_results(),
        "diagonal": diagonal_results(),
        "one_pixel": one_pixel_results(),
        "thin": thin_results(),
        "complex_holes": complex_holes_results(),
        "high_noise": high_noise_results(),
    }


def rss_bytes() -> int:
    if sys.platform == "win32":
        return _windows_rss()
    try:
        import resource

        return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024
    except Exception:
        return 0


def _windows_rss() -> int:
    class ProcessMemoryCounters(ctypes.Structure):
        _fields_ = [
            ("cb", ctypes.c_ulong),
            ("PageFaultCount", ctypes.c_ulong),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    counters = ProcessMemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    function = getattr(kernel32, "K32GetProcessMemoryInfo", None)
    if function is None:
        function = ctypes.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
    function.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ProcessMemoryCounters),
        ctypes.c_ulong,
    ]
    function.restype = ctypes.c_int
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    process = kernel32.GetCurrentProcess()
    success = function(process, ctypes.byref(counters), counters.cb)
    return int(counters.WorkingSetSize) if success else 0


def measure_with_rss(function: Any, interval: float = 0.01) -> dict[str, Any]:
    baseline = rss_bytes()
    samples: list[int] = []
    stop = threading.Event()

    def sample() -> None:
        while not stop.wait(interval):
            samples.append(rss_bytes())

    sampler = threading.Thread(target=sample, daemon=True)
    tracemalloc.start()
    sampler.start()
    start = time.perf_counter()
    try:
        result = function()
    finally:
        elapsed = time.perf_counter() - start
        stop.set()
        sampler.join(timeout=1.0)
        _, tracemalloc_peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    peak = max(samples + [baseline, rss_bytes()])
    return {
        "result": result,
        "seconds": elapsed,
        "tracemalloc_peak": tracemalloc_peak,
        "baseline_rss": baseline,
        "peak_rss": peak,
        "rss_delta": peak - baseline,
    }


def rss_rows(include_python: bool = True) -> list[dict[str, Any]]:
    rows = []
    for size in (512, 1024, 2048, 4096):
        mask = exp11.solid_square(size)
        measured = measure_with_rss(lambda mask=mask: exp11.native_geometry(mask), interval=0.002)
        geometry, _ = measured["result"]
        stats = exp11.geometry_stats(geometry, mask)
        rows.append(
            {
                "size": size,
                "producer": "native",
                "seconds": measured["seconds"],
                "tracemalloc_peak": measured["tracemalloc_peak"],
                "baseline_rss": measured["baseline_rss"],
                "peak_rss": measured["peak_rss"],
                "rss_delta": measured["rss_delta"],
                "area_error": stats["area_error"],
            }
        )
        if size == 4096:
            noise = high_noise_mask(2048, density=0.02)
            noisy = measure_with_rss(
                lambda noise=noise: exp11.native_geometry(noise), interval=0.005
            )
            rows.append(
                {
                    "size": 2048,
                    "producer": "native-high-noise",
                    "seconds": noisy["seconds"],
                    "tracemalloc_peak": noisy["tracemalloc_peak"],
                    "baseline_rss": noisy["baseline_rss"],
                    "peak_rss": noisy["peak_rss"],
                    "rss_delta": noisy["rss_delta"],
                    "area_error": None,
                }
            )
    if include_python:
        for size in (512, 1024, 2048):
            mask = exp11.solid_square(size)
            measured = measure_with_rss(
                lambda mask=mask: exp11.python_set_geometry(mask), interval=0.05
            )
            geometry, _ = measured["result"]
            stats = exp11.geometry_stats(geometry, mask)
            rows.append(
                {
                    "size": size,
                    "producer": "python_set",
                    "seconds": measured["seconds"],
                    "tracemalloc_peak": measured["tracemalloc_peak"],
                    "baseline_rss": measured["baseline_rss"],
                    "peak_rss": measured["peak_rss"],
                    "rss_delta": measured["rss_delta"],
                    "area_error": stats["area_error"],
                }
            )
    return rows
