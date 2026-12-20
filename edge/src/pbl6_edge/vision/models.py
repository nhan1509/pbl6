"""Local vision result and debug images."""

import json
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any, Optional


class TrackingState(str, Enum):
    TRACKING = "TRACKING"
    DEGRADED = "DEGRADED"
    LOST = "LOST"
    CAMERA_FAULT = "CAMERA_FAULT"


class ScanlineState(str, Enum):
    NORMAL_LINE = "NORMAL_LINE"
    WIDE_REGION = "WIDE_REGION"
    PARTIAL_LINE = "PARTIAL_LINE"
    AMBIGUOUS = "AMBIGUOUS"
    INVALID = "INVALID"


class CenterSource(str, Enum):
    NORMAL_AT_REFERENCE = "NORMAL_AT_REFERENCE"
    INTERPOLATED_NORMAL = "INTERPOLATED_NORMAL"
    NEAREST_NORMAL = "NEAREST_NORMAL"
    NEAREST_PARTIAL = "NEAREST_PARTIAL"


@dataclass(frozen=True)
class CenterEstimate:
    x: float
    source: CenterSource
    nearest_row: int
    interpolation_rows: tuple[int, ...] = ()


@dataclass(frozen=True)
class ScanlineResult:
    y: int
    state: ScanlineState
    left_edge: Optional[int] = None
    right_edge: Optional[int] = None
    center_x: Optional[float] = None
    width_px: Optional[int] = None
    quality: float = 0.0
    candidate_count: int = 0
    wide_region_detected: bool = False


@dataclass(frozen=True)
class VisionResult:
    frame_id: int
    timestamp_monotonic: float
    resolution: tuple[int, int]
    line_valid: bool
    tracking_state: TrackingState
    center_x: Optional[float]
    reference_center_x: float
    offset_px: Optional[float]
    filtered_offset_px: Optional[float]
    offset_normalized: Optional[float]
    offset_mm: Optional[float]
    confidence: float
    valid_scanlines: int
    total_scanlines: int
    wide_region_detected: bool
    scanline_results: tuple[ScanlineResult, ...]
    processing_ms: float
    fps: Optional[float]
    evaluation_y: int
    reason: Optional[str] = None
    center_source: Optional[CenterSource] = None
    interpolation_source_rows: tuple[int, ...] = ()
    nearest_valid_row: Optional[int] = None
    normal_scanline_count: int = 0
    wide_region_count: int = 0
    ambiguous_count: int = 0

    def as_dict(self):
        return asdict(self)

    def to_json(self):
        return json.dumps(self.as_dict(), allow_nan=False)


@dataclass(frozen=True)
class DebugImages:
    original: Any
    grayscale: Any
    binary_raw: Any
    binary_clean: Any
