"""Map camera pixels to camera-ground and robot coordinates."""

from dataclasses import dataclass
from enum import Enum
from math import cos, isfinite, sin
from typing import Optional

import numpy as np

USB_CAMERA_ORIGIN = (0.0, 0.0)
USB_WHEEL_AXLE_POSITION = (0.0, -0.15)


class CoordinateSpace(str, Enum):
    IMAGE_SPACE = "IMAGE_SPACE"
    GROUND_SPACE = "GROUND_SPACE"


@dataclass(frozen=True)
class GroundCalibration:
    resolution: tuple[int, int]
    calibration_valid: bool
    camera_height_m: float
    pitch_rad: float
    roll_rad: float
    forward_offset_m: float
    lateral_offset_m: float
    yaw_rad: float
    image_to_camera_ground: tuple[tuple[float, float, float], ...]


class CoordinateTransform:
    def __init__(self, space, ground: Optional[GroundCalibration] = None):
        self.space = CoordinateSpace(space)
        self.ground = ground
        self.forward = self.inverse = None
        if self.space == CoordinateSpace.IMAGE_SPACE or ground is None or ground.calibration_valid is not True:
            return
        pose = (ground.camera_height_m, ground.pitch_rad, ground.roll_rad,
                ground.forward_offset_m, ground.lateral_offset_m, ground.yaw_rad)
        matrix = np.asarray(ground.image_to_camera_ground, dtype=float)
        if (not all(isfinite(value) for value in pose) or ground.camera_height_m <= 0
                or matrix.shape != (3, 3) or not np.isfinite(matrix).all()
                or np.linalg.cond(matrix) >= 1e10):
            raise ValueError("Invalid ground calibration")
        c, s = cos(ground.yaw_rad), sin(ground.yaw_rad)
        robot_from_ground = np.array([[c, -s, ground.lateral_offset_m],
                                      [s, c, ground.forward_offset_m],
                                      [0, 0, 1]])
        self.forward = robot_from_ground @ matrix
        self.inverse = np.linalg.inv(self.forward)

    @staticmethod
    def usb_ground(resolution, meters_per_pixel_x, meters_per_pixel_y, *,
                   camera_height_m=.20, forward_offset_m=-USB_WHEEL_AXLE_POSITION[1],
                   perspective_per_px=0.):
        """Center-relative USB plane. Scale denominator is 1 + k * (cy - y)."""
        sx, sy = meters_per_pixel_x, meters_per_pixel_y
        if not all(isfinite(v) and v > 0 for v in (sx, sy)):
            raise ValueError("USB plane scales must be positive measured values")
        cx, cy = resolution[0] / 2, resolution[1] / 2
        if not isfinite(perspective_per_px) or abs(perspective_per_px) * cy >= 1:
            raise ValueError("Invalid USB perspective denominator in frame")
        return GroundCalibration(tuple(resolution), True, camera_height_m, 0., 0., forward_offset_m, 0., 0.,
                                 ((sx, 0., -cx*sx), (0., -sy, cy*sy),
                                  (0., -perspective_per_px, 1. + cy*perspective_per_px)))

    def to_camera(self, x, y):
        if self.forward is None:
            return None
        return self.project(np.asarray(self.ground.image_to_camera_ground), x, y)

    def available(self, resolution):
        return self.space == CoordinateSpace.IMAGE_SPACE or (
            self.forward is not None and tuple(self.ground.resolution) == tuple(resolution))

    @staticmethod
    def project(matrix, x, y):
        result = matrix @ (x, y, 1)
        if not np.isfinite(result).all() or abs(result[2]) < 1e-10:
            return None
        point = result[:2] / result[2]
        return tuple(map(float, point)) if np.isfinite(point).all() else None

    def to_path(self, x, y, resolution, reference_x):
        if self.space == CoordinateSpace.IMAGE_SPACE:
            return x - reference_x, resolution[1] - 1 - y
        return self.project(self.forward, x, y)

    def to_image(self, right, forward, resolution, reference_x):
        if self.space == CoordinateSpace.IMAGE_SPACE:
            return right + reference_x, resolution[1] - 1 - forward
        return self.project(self.inverse, right, forward)
