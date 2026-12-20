"""Camera-independent capture contract."""
from dataclasses import dataclass
from typing import Any


class CameraError(RuntimeError):
    """Camera discovery, configuration or capture failed."""


@dataclass(frozen=True)
class CameraFrame:
    bgr: Any
    metadata: dict
    capture_ms: float
