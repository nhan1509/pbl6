"""Validate USB camera, preview frames and create a measured plane profile without Serial."""
import argparse
from contextlib import ExitStack
import json
from math import isfinite
from pathlib import Path
import sys
from time import monotonic, sleep

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'edge/src'))
from pbl6_edge.camera.frames import CameraError
from pbl6_edge.camera.usb_webcam import discover_usb
from pbl6_edge.camera.usb_profile import load_usb_profile, usb_camera, usb_tracking

PAGE = b'''<!doctype html><meta charset="utf-8"><title>USB Webcam calibration</title>
<body style="font:18px system-ui;background:#18202a;color:white"><h2>USB Webcam - camera validation</h2>
<pre id="status"></pre><img src="/stream.mjpg" width="640"><p><a style="color:white" href="/snapshot.png" download>Download original PNG</a></p>
<script>setInterval(async()=>{try{document.querySelector('#status').textContent=JSON.stringify(await(await fetch('/status.json')).json(),null,2)}catch{}},500)</script>'''


def measure_profile(profile, image, x_spans, y_spans, grid_mm):
    """Each span is (pixel distance, number of grid cells), measured on original PNG."""
    import cv2
    pixels = cv2.imread(str(image))
    if pixels is None or pixels.shape[:2] != tuple(profile['resolution'])[::-1]:
        raise ValueError('Grid PNG must match native capture resolution')
    def scale(spans):
        if len(spans) < 3 or any(not isfinite(px) or not isfinite(cells) or px <= 0 or cells <= 0 for px, cells in spans):
            raise ValueError('Use at least three positive spans per axis, across the image')
        values = [grid_mm * cells / (1000 * px) for px, cells in spans]
        mean = sum(values) / len(values)
        if max(abs(v / mean - 1) for v in values) > .05:
            raise ValueError('Scale variation exceeds 5%; inspect distortion or camera tilt')
        return mean
    if not isfinite(grid_mm) or not 0 < grid_mm <= 100:
        raise ValueError('Invalid measured grid pitch')
    return {**profile, 'meters_per_pixel_x': scale(x_spans), 'meters_per_pixel_y': scale(y_spans),
            'calibration_verified': True, 'calibration_image': str(image),
            'measurement': {'grid_mm': grid_mm, 'x_spans': x_spans, 'y_spans': y_spans}}


def run(args, profile):
    import cv2
    from camera_debug import Preview, serve
    from pbl6_edge.vision.debug import encode_png, overlay
    from pbl6_edge.vision.pipeline import VisionPipeline
    from path_simulate import render
    settings, calibration, tracker = usb_tracking(profile, ROOT / 'edge/config/phase3_path_tracking.json')
    pipeline = VisionPipeline(settings, calibration)
    preview = Preview(state='starting', device=None, resolution=profile['resolution'])
    frames = faults = 0
    start = next_log = monotonic()
    with ExitStack() as stack:
        camera = stack.enter_context(usb_camera(profile, args.camera_device))
        if not args.no_web:
            stack.enter_context(serve(args.host, args.port, preview, PAGE, snapshot_encoder=encode_png))
        while monotonic() - start < args.seconds:
            try:
                frame = camera.capture()
            except CameraError as exc:
                faults += 1
                tracker.reset_motion()
                pipeline.reset_tracking()
                preview.update({'state': 'camera_fault', 'reason': str(exc)}, clear_image=True)
                sleep(.2)
                continue
            now = monotonic()
            frames += 1
            result, debug = pipeline.process(frame.bgr, now)
            path = tracker.update(result, now)
            if debug is None:
                continue
            canvas = render(overlay(debug, result), result, tracker, path)
            if not calibration.geometry_verified:
                center = (calibration.resolution[0]//2, calibration.resolution[1]//2)
                cv2.drawMarker(canvas, center, (0,255,255), cv2.MARKER_CROSS, 15, 2)
                cv2.arrowedLine(canvas, center, (center[0]+40, center[1]), (0,255,255), 1)
                cv2.arrowedLine(canvas, center, (center[0], center[1]-40), (0,255,255), 1)
                cv2.putText(canvas, 'Axle projection pending calibration', (3, 12), cv2.FONT_HERSHEY_SIMPLEX, .4, (0,255,255), 1)
            status = {'state': 'streaming', 'device': camera.active_device, 'resolution': profile['resolution'],
                      'negotiated_fps': camera.actual_fps, 'pixel_format': camera.actual_format,
                      'fps': round(frames / max(.001, now-start), 2), 'capture_ms': frame.capture_ms,
                      'frames': frames, 'faults': faults, 'calibration_verified': calibration.geometry_verified,
                      'vision': result.as_dict(), 'lookahead': [path.lookahead.right, path.lookahead.forward] if path.lookahead else None,
                      'steering_rad_s': path.command.target_angular_velocity if path.command.valid else None,
                      'wheel_target_mps': [path.command.target_left_wheel_velocity, path.command.target_right_wheel_velocity]}
            ok, encoded = cv2.imencode('.jpg', canvas)
            if ok:
                preview.update(status, encoded.tobytes(), snapshot=(frames, frame.bgr.copy()))
            if now >= next_log:
                print('----\nUSB CAMERA VALIDATION\n' + json.dumps(status, allow_nan=False), flush=True)
                next_log = now + 1
    print('----\n' + json.dumps({'event': 'usb_camera_complete', 'frames': frames, 'faults': faults,
                                      'elapsed_s': monotonic()-start}), flush=True)
    return 0 if frames and not faults else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--list', action='store_true')
    parser.add_argument('--usb-profile', type=Path, default=ROOT / 'edge/config/usb_webcam.json')
    parser.add_argument('--camera-device')
    parser.add_argument('--seconds', type=float, default=120)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8081)
    parser.add_argument('--no-web', action='store_true')
    parser.add_argument('--grid-image', type=Path)
    parser.add_argument('--grid-mm', type=float, default=10)
    parser.add_argument('--x-span', type=float, nargs=2, action='append', default=[])
    parser.add_argument('--y-span', type=float, nargs=2, action='append', default=[])
    parser.add_argument('--output-profile', type=Path)
    args = parser.parse_args()
    if args.list:
        print(json.dumps(discover_usb()))
        return 0
    profile = load_usb_profile(args.usb_profile)
    if args.grid_image:
        if args.output_profile is None:
            parser.error('--grid-image requires --output-profile (new file)')
        measured = measure_profile(profile, args.grid_image, args.x_span, args.y_span, args.grid_mm)
        if args.camera_device:
            measured['device'] = args.camera_device
        with args.output_profile.open('x', encoding='utf-8') as output:
            json.dump(measured, output, indent=2)
        return 0
    return run(args, profile)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (CameraError, ValueError, OSError) as exc:
        print('----\n' + json.dumps({'event': 'usb_camera_failed', 'reason': str(exc)}))
        raise SystemExit(1)
