"""Versioned USB camera and measured plane configuration."""
import json
from pathlib import Path
from dataclasses import replace

from .usb_webcam import UsbWebcam
from ..vision.config import Calibration, VisionConfig, RESOLUTIONS, PORTRAIT_SIZE
from ..control.path_geometry.coordinates import CoordinateTransform
from ..control.path_tracking import load_tracking


def load_usb_profile(path):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    rotation = data.get('rotation_cw_deg', 0)
    if type(rotation) is not int or rotation not in (0, 90):
        raise ValueError('Unsupported USB camera rotation')
    sizes = (PORTRAIT_SIZE,) if rotation == 90 else RESOLUTIONS.values()
    if data.get('version') != 1 or tuple(data['resolution']) not in sizes:
        raise ValueError('Invalid USB camera profile')
    if type(data['calibration_verified']) is not bool or not 1 <= data['fps'] <= 30 or len(data['pixel_format']) != 4:
        raise ValueError('Invalid USB camera settings')
    return data


def usb_camera(profile, device=None):
    if profile['calibration_verified'] and device and profile.get('device') and device != profile['device']:
        raise ValueError('Selected webcam differs from calibrated device')
    rotate = profile.get('rotation_cw_deg', 0) == 90
    size = tuple(profile['resolution'])
    return UsbWebcam(size[::-1] if rotate else size, rotate_clockwise=rotate,
                     device=device or profile.get('device'), target_fps=profile['fps'],
                     pixel_format=profile['pixel_format'], controls=profile.get('controls'))


def usb_tracking(profile, tracking_path, *, lookahead_mode=None, normal_refit=False):
    size = tuple(profile['resolution'])
    settings = replace(VisionConfig(), scan_top=profile['scan_top'], scan_bottom=profile['scan_bottom'],
                       target_fps=profile['fps'], threshold_mode=profile['threshold_mode'])
    height_mm = profile.get('camera_height_mm', 200)
    forward_mm = profile.get('forward_mount_mm', 150)
    ground = None
    values = {}
    if profile['calibration_verified']:
        if not profile.get('calibration_image'):
            raise ValueError('Verified USB profile requires a calibration image reference')
        sx, sy = profile['meters_per_pixel_x'], profile['meters_per_pixel_y']
        k = profile.get('perspective_per_px', 0.)
        ground = CoordinateTransform.usb_ground(size, sx, sy, camera_height_m=height_mm / 1000,
                                                forward_offset_m=forward_mm / 1000, perspective_per_px=k)
        width = profile.get('expected_line_width_px', .030/sx)
        half_height = size[1] / 2
        values = {'geometry_verified': True, 'pixel_to_mm': sx*1000,
                  'expected_width_px': ((0., width*(1+k*half_height)), (1., width*(1-k*half_height)))}
    elif 'expected_line_width_px' in profile:
        # Pixel-only preview can use a measured stripe before axle geometry is available.
        width = profile['expected_line_width_px']
        values['expected_width_px'] = ((0., width), (1., width))
    calibration = Calibration(size, mount_id=profile.get('mount_id', 'usb-200mm'), camera_height_mm=height_mm,
                              forward_mount_mm=forward_mm, reference_center_fraction=.5,
                              evaluation_row_fraction=.5, lens_position=0., **values)
    tracker = load_tracking(tracking_path, 'ground-usb', lookahead_mode=lookahead_mode,
                            normal_refit=normal_refit, ground_override=ground)
    if 'lookahead_min_m' in profile:
        minimum = profile['lookahead_min_m']
        if not isinstance(minimum, (int, float)) or isinstance(minimum, bool) or not 0 < minimum <= tracker.lookahead.base_distance:
            raise ValueError('Invalid measured USB lookahead minimum')
        tracker.lookahead = replace(tracker.lookahead, min_distance=minimum)
    return settings, calibration, tracker
