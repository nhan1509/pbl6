import os
import sys
from collections import deque
from math import ceil
from statistics import mean, median
from time import process_time

from .models import TrackingState


def summarize_ms(values):
    if not values:
        return None
    ordered = sorted(values)
    return {
        "mean": round(mean(values), 3),
        "median": round(median(values), 3),
        "p95": round(ordered[ceil(0.95 * len(ordered)) - 1], 3),
        "max": round(ordered[-1], 3),
    }


def current_rss_mib():
    if sys.platform.startswith("linux"):
        try:
            with open("/proc/self/statm", encoding="ascii") as statm:
                pages = int(statm.readline().split()[1])
            return round(pages * os.sysconf("SC_PAGE_SIZE") / (1024 * 1024), 3)
        except (OSError, IndexError, ValueError):
            return None
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class MemoryCounters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD), ("page_faults", wintypes.DWORD),
                ("peak_working_set", ctypes.c_size_t), ("working_set", ctypes.c_size_t),
                ("pool_and_pagefile", ctypes.c_size_t * 6),
            ]

        counters = MemoryCounters()
        size = ctypes.sizeof(counters)
        counters.cb = size
        if ctypes.windll.psapi.GetProcessMemoryInfo(
            wintypes.HANDLE(-1), ctypes.byref(counters), size
        ):
            return round(counters.working_set / (1024 * 1024), 3)
    return None


class ValidationWindow:
    """Five-second resource/latency windows, independent of the web client."""

    def __init__(self, started):
        self.started = self.window_start = started
        self.cpu_start = process_time()
        self.frames = self.window_frames = self.capture_errors = 0
        self.processing = deque(maxlen=512)

    def record_frame(self, result):
        self.frames += 1
        self.window_frames += 1
        self.processing.append(result.processing_ms)

    def sample(self, now, result, camera_state, *, final=False):
        elapsed = now - self.window_start
        if elapsed < 5 and not final:
            return None
        cpu_now = process_time()
        timing = summarize_ms(self.processing)
        report = {
            "elapsed_s": round(now - self.started, 3),
            "interval_s": round(elapsed, 3), "frames": self.frames, "window_frames": self.window_frames,
            "fps": round(self.window_frames / elapsed, 3) if elapsed > 0 else None,
            "processing_p95_ms": timing["p95"] if timing else None,
            "rss_mib": current_rss_mib(),
            "cpu_percent_one_core": round(100 * (cpu_now - self.cpu_start) / elapsed, 1) if elapsed > 0 else None,
            "capture_errors": self.capture_errors, "camera_state": camera_state,
            "tracking_state": result.tracking_state.value, "confidence": round(result.confidence, 3),
            "valid_scanlines": result.valid_scanlines, "total_scanlines": result.total_scanlines,
            "frame_id": result.frame_id, "final": final,
        }
        self.window_start, self.cpu_start, self.window_frames = now, cpu_now, 0
        self.processing.clear()
        return report


class Benchmark:
    def __init__(self):
        self.cpu_start = process_time()
        self.frames = self.invalid = self.lost = self.camera_faults = 0
        self.capture, self.processing, self.render, self.jpeg = [], [], [], []

    def record(self, result, capture, render=None, jpeg=None):
        if result.tracking_state == TrackingState.CAMERA_FAULT:
            self.camera_faults += 1
            return
        self.frames += 1
        self.invalid += int(not result.line_valid)
        self.lost += int(result.tracking_state == TrackingState.LOST)
        self.capture.append(capture)
        self.processing.append(result.processing_ms)
        if jpeg is not None:
            self.render.append(render)
            self.jpeg.append(jpeg)

    def summary(self, elapsed):
        rss = None
        if sys.platform.startswith("linux"):
            import resource

            rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
        return {
            "frames": self.frames, "elapsed_s": round(elapsed, 3),
            "fps": round(self.frames / elapsed, 3) if elapsed > 0 else None,
            "invalid_ratio": self.invalid / self.frames if self.frames else None,
            "lost_ratio": self.lost / self.frames if self.frames else None,
            "camera_faults": self.camera_faults,
            "capture_ms": summarize_ms(self.capture),
            "processing_ms": summarize_ms(self.processing),
            "preview_render_ms": summarize_ms(self.render),
            "jpeg_ms": summarize_ms(self.jpeg),
            "cpu_percent_one_core": (round(100 * (process_time() - self.cpu_start) / elapsed, 1)
                                     if elapsed > 0 else None),
            "process_peak_rss_mib": rss,
            "network_latency_ms": None,
        }
