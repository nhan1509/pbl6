"""Versioned settings and independent resolution/mount geometries."""

import json
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Optional


RESOLUTIONS = {"320x240": (320, 240), "640x480": (640, 480)}
PORTRAIT_SIZE = (240, 320)
THRESHOLD_MODES = ("fixed", "otsu", "adaptive")


@dataclass(frozen=True)
class VisionConfig:
    threshold_mode: str = "otsu"
    fixed_threshold: int = 105
    adaptive_block_fraction: float = 0.58
    adaptive_c: float = 8.0
    gaussian_kernel: int = 5
    morphology_kernel: int = 3
    opening: bool = True
    closing: bool = True
    scanlines: int = 9
    scan_top: float = 0.22
    scan_bottom: float = 0.92
    scan_band: int = 3
    width_min_factor: float = 0.40
    width_max_factor: float = 1.65
    wide_fraction: float = 0.66
    gap_factor: float = 0.20
    shift_fraction: float = 0.23
    ambiguity_margin: float = 0.12
    min_contrast: float = 22.0
    min_normal_rows: int = 2
    tracking_fraction: float = 0.55
    tracking_confidence: float = 0.60
    ema_alpha: float = 0.55
    max_frame_gap_s: float = 0.35
    preview_fps: float = 8.0
    jpeg_quality: int = 75
    target_fps: float = 30.0

    def __post_init__(self):
        if self.threshold_mode not in THRESHOLD_MODES:
            raise ValueError("Unknown threshold_mode")
        for value in (self.gaussian_kernel, self.morphology_kernel, self.scan_band):
            if type(value) is not int or not 1 <= value <= 31 or value % 2 == 0:
                raise ValueError("Kernels and scan band must be odd integers in 1..31")
        if not all(type(flag) is bool for flag in (self.opening, self.closing)):
            raise ValueError("Opening and closing must be Boolean")
        for value, minimum, maximum in ((self.fixed_threshold, 0, 255),
                                         (self.jpeg_quality, 1, 100), (self.scanlines, 3, 31),
                                         (self.min_normal_rows, 2, self.scanlines)):
            if type(value) is not int or not minimum <= value <= maximum:
                raise ValueError("Invalid threshold, JPEG quality or scanline count")
        for value in (self.adaptive_block_fraction, self.wide_fraction, self.shift_fraction,
                      self.tracking_fraction, self.tracking_confidence, self.ema_alpha):
            if not 0 < value <= 1:
                raise ValueError("Fractions must be in (0, 1]")
        if not (0 <= self.scan_top < self.scan_bottom < 1
                and 0 < self.width_min_factor < 1 < self.width_max_factor
                and 0 <= self.gap_factor <= 0.5 and 0 <= self.ambiguity_margin < 1
                and 0 < self.min_contrast <= 255 and 0 <= self.adaptive_c <= 255
                and 0 < self.max_frame_gap_s <= 10
                and 1 <= self.preview_fps <= 30 and 1 <= self.target_fps <= 30):
            raise ValueError("Invalid geometry, thresholds or timing")


@dataclass(frozen=True)
class Calibration:
    resolution: tuple[int, int]
    mount_id: str = "phase2-provisional"
    camera_height_mm: Optional[float] = None
    forward_mount_mm: Optional[float] = None
    lens_position: float = 7.547
    line_width_mm: float = 30.0
    expected_width_px: tuple[tuple[float, float], ...] = ()
    reference_center_fraction: float = 0.5
    evaluation_row_fraction: float = 0.84
    geometry_verified: bool = False
    pixel_to_mm: Optional[float] = None

    def __post_init__(self):
        if (not isinstance(self.mount_id, str) or not self.mount_id.strip()
                or type(self.geometry_verified) is not bool
                or self.resolution not in (*RESOLUTIONS.values(), PORTRAIT_SIZE)):
            raise ValueError("Invalid calibration identity or resolution")
        if not (0 <= self.reference_center_fraction <= 1 and 0 < self.evaluation_row_fraction < 1
                and isfinite(self.line_width_mm) and self.line_width_mm > 0
                and isfinite(self.lens_position) and self.lens_position >= 0):
            raise ValueError("Invalid calibration reference, width or focus")
        for value in (self.camera_height_mm, self.forward_mount_mm, self.pixel_to_mm):
            if value is not None and (not isfinite(value) or value <= 0):
                raise ValueError("Configured physical measurements must be finite and positive")
        rows = [row for row, _ in self.expected_width_px]
        if rows != sorted(set(rows)) or any(
            not 0 <= row <= 1 or not 0 < pixels < self.resolution[0]
            for row, pixels in self.expected_width_px
        ):
            raise ValueError("Width samples require ordered, unique fractional rows and valid pixel widths")
        if self.geometry_verified and (not rows or self.camera_height_mm is None):
            raise ValueError("Verified geometry requires measured height and width samples")
        if self.pixel_to_mm is not None and not self.geometry_verified:
            raise ValueError("Pixel-to-mm requires verified geometry")

    def width_at(self, row):
        if not self.expected_width_px:
            return self.resolution[0] * 0.36
        first = self.expected_width_px[0]
        if row <= first[0]:
            return first[1]
        for second in self.expected_width_px[1:]:
            if row <= second[0]:
                fraction = (row - first[0]) / (second[0] - first[0])
                return first[1] + fraction * (second[1] - first[1])
            first = second
        return first[1]


def load_config(path: Optional[Path], size: tuple[int, int], mount: Optional[str] = None):
    if path is None:
        if mount is not None:
            raise ValueError("Selecting --mount requires a config file")
        return VisionConfig(), Calibration(size)
    data = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or type(data.get("version")) is not int
            or data["version"] != 1 or data.keys() - {"version", "vision", "calibrations"}):
        raise ValueError("Expected version 1 vision configuration")
    vision = data.get("vision", {})
    calibrations = data.get("calibrations", {})
    if not isinstance(vision, dict) or not isinstance(calibrations, dict):
        raise ValueError("Vision settings and calibrations must be JSON objects")
    settings = VisionConfig(**vision)
    key = f"{size[0]}x{size[1]}"
    profiles = calibrations.get(key, {})
    if not isinstance(profiles, dict):
        raise ValueError(f"Calibration profiles for {key} must be a JSON object")
    if mount is None:
        mount = next(iter(profiles)) if len(profiles) == 1 else None
    if mount is None and not profiles:
        return settings, Calibration(size)
    if mount not in profiles:
        raise ValueError(f"Select an existing --mount for resolution {key}")
    if not isinstance(profiles[mount], dict):
        raise ValueError(f"Calibration {mount} must be a JSON object")
    calibration = dict(profiles[mount])
    calibration["expected_width_px"] = tuple(tuple(item) for item in calibration.get("expected_width_px", ()))
    return settings, Calibration(size, mount_id=mount, **calibration)
