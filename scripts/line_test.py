"""Read-only Phase 2 live line detection, using the Phase 1 camera and HTTP server."""

import argparse
import json
import logging
import sys
from contextlib import ExitStack
from dataclasses import replace
from math import isfinite
from pathlib import Path
from time import monotonic, perf_counter

from camera_debug import Preview, serve
from line_web import LINE_PAGE

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "edge/src"))
from pbl6_edge.camera.picamera2_manager import CameraError, Picamera2Manager  # noqa: E402
from pbl6_edge.vision.config import RESOLUTIONS, THRESHOLD_MODES, load_config  # noqa: E402

LOG = logging.getLogger(__name__)
WARMUP_SECONDS = 2


def arguments(argv, benchmark_default):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resolution", choices=RESOLUTIONS, default="320x240")
    parser.add_argument("--threshold-mode", choices=THRESHOLD_MODES)
    parser.add_argument("--lens-position", type=float)
    parser.add_argument("--host", default="127.0.0.1", help="Use a trusted LAN address for direct access")
    parser.add_argument("--port", type=int, default=8081)
    parser.add_argument("--no-web", action="store_true")
    parser.add_argument("--benchmark", type=float, default=benchmark_default, metavar="SECONDS")
    parser.add_argument("--save-sample", type=Path, metavar="NEW_DIRECTORY")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--mount")
    parser.add_argument("--usb-profile", type=Path)
    parser.add_argument("--camera-device")
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("--port must be in 1..65535")
    if args.benchmark is not None and not (isfinite(args.benchmark) and 0 < args.benchmark <= 3600):
        parser.error("--benchmark must be in (0, 3600] seconds")
    if args.lens_position is not None and not (isfinite(args.lens_position) and args.lens_position >= 0):
        parser.error("--lens-position must be finite and non-negative")
    return args


def log_status(result, model):
    LOG.info("event=vision_status camera=%s frame_id=%d resolution=%dx%d fps=%s "
             "state=%s offset_px=%s confidence=%.3f scanlines=%d/%d processing_ms=%.2f reason=%s",
             model, result.frame_id, *result.resolution, result.fps, result.tracking_state.value,
             result.offset_px, result.confidence, result.valid_scanlines, result.total_scanlines,
             result.processing_ms, result.reason)


def emit_validation(report):
    if report is not None:
        LOG.info("event=phase2_validation result=%s", json.dumps(report, allow_nan=False))


def run(args, settings, calibration, camera_factory=Picamera2Manager):
    import cv2

    from pbl6_edge.vision.debug import encode_png, preview_image, write_images
    from pbl6_edge.vision.metrics import Benchmark, ValidationWindow
    from pbl6_edge.vision.pipeline import VisionPipeline

    size = calibration.resolution
    width, height = size
    preview = Preview(state="starting", model="camera", width=width, height=height,
                      target_fps=settings.target_fps, fps=None, lens_dioptres=None,
                      threshold_mode=settings.threshold_mode, vision=None, snapshot_available=False)
    sample_path = args.save_sample
    if sample_path is not None:
        if sample_path.exists():
            raise FileExistsError(f"Sample directory already exists: {sample_path}")
        sample_path.parent.mkdir(parents=True, exist_ok=True)
    lens = args.lens_position if args.lens_position is not None else calibration.lens_position
    if args.lens_position is not None and args.lens_position != calibration.lens_position:
        calibration = replace(calibration, geometry_verified=False, pixel_to_mm=None,
                              expected_width_px=())
    pipeline = VisionPipeline(settings, calibration)
    benchmark = None
    measure_start = None
    validation = ValidationWindow(monotonic())
    camera_state = "starting"

    with ExitStack() as stack:
        if not args.no_web:
            port = stack.enter_context(serve(args.host, args.port, preview, LINE_PAGE,
                                             snapshot_encoder=encode_png))
            LOG.info("event=preview_started bind=%s port=%d", args.host, port)
        try:
            camera = stack.enter_context(camera_factory(size, lens, target_fps=settings.target_fps))
            camera_state = "warming_up"
            preview.update({"state": "warming_up", "model": camera.model, "lens_dioptres": camera.lens_position})
            LOG.info("event=line_camera_started resolution=%dx%d mount=%s lens_dioptres=%s threshold_mode=%s",
                     width, height, calibration.mount_id, camera.lens_position, settings.threshold_mode)
            warmup = monotonic() + WARMUP_SECONDS
            while monotonic() < warmup:
                camera.capture()
            if sample_path is not None:
                result, debug = pipeline.process(camera.capture().bgr)
                if debug is None:
                    raise CameraError("Could not save sample from an invalid frame")
                write_images(sample_path, debug, result)
                LOG.info("event=line_sample_saved directory=%s", sample_path)
                pipeline.reset_tracking()
            measure_start = window_start = next_preview = monotonic()
            validation = ValidationWindow(measure_start)
            camera_state = "streaming"
            benchmark = Benchmark() if args.benchmark is not None else None
            window_frames, fps = 0, None
            last_state, last_log, sensor_time, preview_frame_id = None, 0.0, None, None
            while True:
                frame = camera.capture()
                now = monotonic()
                new_sensor_time = frame.metadata.get("SensorTimestamp")
                fresh = new_sensor_time is None or sensor_time is None or new_sensor_time > sensor_time
                if fresh and new_sensor_time is not None:
                    sensor_time = new_sensor_time
                result, debug = pipeline.process(frame.bgr if fresh else None, now, fps)
                if not fresh:
                    result = replace(result, reason="stale_sensor_frame")
                lens_observed = frame.metadata.get("LensPosition")
                if lens_observed is not None and not isfinite(lens_observed):
                    lens_observed = None

                jpeg = snapshot = render_ms = jpeg_ms = None
                if not args.no_web and debug is not None and now >= next_preview:
                    start = perf_counter()
                    canvas = preview_image(debug, result)
                    snapshot = (result.frame_id, debug.original.copy())
                    encode_start = perf_counter()
                    ok, encoded = cv2.imencode(".jpg", canvas, [cv2.IMWRITE_JPEG_QUALITY, settings.jpeg_quality])
                    jpeg_ms = (perf_counter() - encode_start) * 1000
                    render_ms = (encode_start - start) * 1000
                    if not ok:
                        raise OSError("Could not encode preview JPEG")
                    jpeg = encoded.tobytes()
                    preview_frame_id = result.frame_id
                    next_preview = now + 1 / settings.preview_fps
                done = monotonic()
                window_frames += 1
                if done - window_start >= 1:
                    fps = window_frames / (done - window_start)
                    window_frames, window_start = 0, done
                    result = replace(result, fps=fps)
                if not args.no_web:
                    if debug is None:
                        preview_frame_id = None
                    preview.update({"state": "streaming", "fps": fps, "lens_dioptres": lens_observed,
                                    "vision": result.as_dict(), "frame_available": debug is not None,
                                    "preview_frame_id": preview_frame_id},
                                   jpeg, clear_image=debug is None, snapshot=snapshot)
                if result.tracking_state != last_state or done - last_log >= 5:
                    log_status(result, camera.model)
                    last_state, last_log = result.tracking_state, done
                validation.record_frame(result)
                finished = benchmark is not None and done - measure_start >= args.benchmark
                emit_validation(validation.sample(done, result, camera_state, final=finished))
                if benchmark is not None:
                    benchmark.record(result, frame.capture_ms, render_ms, jpeg_ms)
                    if finished:
                        emit_benchmark(benchmark, measure_start, args, settings)
                        return 0
        except CameraError as error:
            result = pipeline.fault(str(error))
            validation.capture_errors += int(camera_state != "starting")
            preview.update({"state": "camera_fault", "fps": None,
                            "vision": result.as_dict(), "frame_available": False,
                            "preview_frame_id": None}, clear_image=True)
            log_status(result, preview.status()["model"])
            emit_validation(validation.sample(monotonic(), result, "camera_fault", final=True))
            if benchmark is not None:
                benchmark.record(result, 0)
                emit_benchmark(benchmark, measure_start, args, settings)
            return 1


def emit_benchmark(benchmark, start, args, settings):
    summary = benchmark.summary(monotonic() - start)
    summary.update(resolution=args.resolution, web=not args.no_web,
                   threshold_mode=settings.threshold_mode, target_fps=settings.target_fps)
    LOG.info("event=line_benchmark result=%s", json.dumps(summary, allow_nan=False))


def main(argv=None, benchmark_default=None):
    args = arguments(argv, benchmark_default)
    logging.basicConfig(level=logging.INFO, format="----------------------------------------\n"
                        "PHASE 2 VALIDATION\n%(levelname)s %(message)s")
    try:
        camera_factory = Picamera2Manager
        if args.usb_profile is not None or args.config is None:
            from pbl6_edge.camera.usb_profile import load_usb_profile, usb_tracking, usb_camera
            profile = load_usb_profile(args.usb_profile or ROOT / "edge/config/usb_webcam.json")
            settings, calibration, _ = usb_tracking(profile, ROOT / "edge/config/phase3_path_tracking.json")
            args.resolution = f"{calibration.resolution[0]}x{calibration.resolution[1]}"
            camera_factory = lambda *_args, **_kwargs: usb_camera(profile, args.camera_device)
        else:
            settings, calibration = load_config(args.config, RESOLUTIONS[args.resolution], args.mount)
        if args.threshold_mode is not None:
            settings = replace(settings, threshold_mode=args.threshold_mode)
        return run(args, settings, calibration, camera_factory=camera_factory)
    except KeyboardInterrupt:
        LOG.info("event=line_test_stopped")
        return 130
    except (OSError, RuntimeError, ValueError, TypeError, ImportError) as error:
        LOG.error("event=line_test_failed reason=%s", error)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
