"""Run the Phase 1 camera-only profile or inspect a saved sample."""

import argparse
import json
import logging
import sys
from contextlib import ExitStack
from math import ceil, isfinite
from pathlib import Path
from time import monotonic

from camera_debug import Preview, serve

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "edge/src"))
from pbl6_edge.camera.picamera2_manager import (  # noqa: E402
    RESOLUTIONS, TARGET_FPS, CameraError, Picamera2Manager,
)

LOG = logging.getLogger(__name__)
WARMUP_SECONDS = 2
PROFILE_VERSION = 1


def roi(values, image):
    x, y, width, height = values
    image_height, image_width = image.shape
    if (x < 0 or y < 0 or width <= 0 or height <= 0
            or x + width > image_width or y + height > image_height):
        raise ValueError("ROI (x y width height) must be inside the image")
    return image[y:y + height, x:x + width]


def analyze(cv2, path, line_roi, background_roi):
    gray = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if gray is None:
        raise ValueError("Could not read sample image")
    height, width = gray.shape
    LOG.info(
        "event=image_analysis resolution=%dx%d laplacian_variance=%.2f near_white_pct=%.2f",
        width, height, cv2.Laplacian(gray, cv2.CV_64F).var(), 100 * (gray >= 250).mean(),
    )
    if line_roi is not None:
        import numpy as np

        line = roi(line_roi, gray)
        background = roi(background_roi, gray)
        LOG.info(
            "event=contrast line_median=%.1f background_median=%.1f "
            "background_p10_minus_line_p90=%.1f line_near_white_pct=%.2f",
            np.median(line), np.median(background),
            np.percentile(background, 10) - np.percentile(line, 90),
            100 * (line >= 250).mean(),
        )


def save_sample(cv2, path, frame):
    ok, png = cv2.imencode(".png", frame.bgr)
    if not ok:
        raise CameraError("PNG encoding failed")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as file:
        file.write(png.tobytes())
    LOG.info("event=sample_saved path=%s", path)


def capture_loop(cv2, args):
    size = RESOLUTIONS[args.resolution]
    width, height = size
    preview = Preview(
        state="starting", model="IMX708", width=width, height=height,
        center=[width // 2, height // 2], target_fps=TARGET_FPS,
        fps=None, lens_dioptres=None, profile_version=PROFILE_VERSION,
    )
    with ExitStack() as stack:
        if not args.no_web:
            port = stack.enter_context(serve(args.host, args.port, preview))
            LOG.info("event=preview_started bind=%s port=%d", args.host, port)
        camera = stack.enter_context(Picamera2Manager(size, args.lens_position))
        LOG.info("event=camera_started profile_version=%d model=%s resolution=%s "
                 "target_fps=%d locked_lens_dioptres=%.3f",
                 PROFILE_VERSION, camera.model, args.resolution, TARGET_FPS, camera.lens_position)
        preview.update({"model": camera.model, "state": "warming_up"})

        warmup_deadline = monotonic() + WARMUP_SECONDS
        while monotonic() < warmup_deadline:
            camera.capture()
        if args.save_sample is not None:
            save_sample(cv2, args.save_sample, camera.capture())

        started = last_log = monotonic()
        latencies = []
        window_frames = 0
        window_start = started
        fps = None
        while True:
            frame = camera.capture()
            if frame.bgr.shape[:2] != (height, width):
                raise CameraError("Captured frame dimensions differ from the requested resolution")
            jpeg = None
            if not args.no_web:
                ok, encoded = cv2.imencode(".jpg", frame.bgr)
                if not ok:
                    raise CameraError("JPEG encoding failed")
                jpeg = encoded.tobytes()

            now = monotonic()
            elapsed = now - started
            window_frames += 1
            if now - window_start >= 1:
                fps = round(window_frames / (now - window_start), 2)
                window_frames = 0
                window_start = now
            lens = frame.metadata.get("LensPosition")
            if lens is not None:
                lens = round(lens, 3)
            preview.update({"state": "streaming", "fps": fps, "lens_dioptres": lens}, jpeg)
            if now - last_log >= 5:
                LOG.info("event=camera_streaming fps=%s capture_ms=%.2f lens_dioptres=%s",
                         fps, frame.capture_ms, lens)
                last_log = now
            if args.benchmark is not None:
                latencies.append(frame.capture_ms)
                if elapsed >= args.benchmark:
                    result = {
                        "profile_version": PROFILE_VERSION, "camera": camera.model,
                        "resolution": args.resolution, "target_fps": TARGET_FPS,
                        "web": not args.no_web, "frames": len(latencies),
                        "elapsed_s": round(elapsed, 3), "fps": round(len(latencies) / elapsed, 2),
                        "capture_mean_ms": round(sum(latencies) / len(latencies), 2),
                        "capture_p95_ms": round(sorted(latencies)[ceil(0.95 * len(latencies)) - 1], 2),
                        "locked_lens_dioptres": camera.lens_position, "observed_lens_dioptres": lens,
                    }
                    LOG.info("event=benchmark result=%s", json.dumps(result))
                    return


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--list-cameras", action="store_true", help="Enumerate cameras and exit")
    mode.add_argument("--analyze", type=Path, metavar="PNG", help="Analyze a saved sample offline")
    parser.add_argument("--resolution", choices=RESOLUTIONS, default="640x480")
    parser.add_argument("--lens-position", type=float, metavar="D",
                        help="Manual focus in dioptres. Default is autofocus once, then lock.")
    parser.add_argument("--host", default="127.0.0.1", help="Use 0.0.0.0 for trusted LAN access")
    parser.add_argument("--port", type=int, default=8081)
    parser.add_argument("--no-web", action="store_true")
    parser.add_argument("--benchmark", type=float, metavar="SECONDS",
                        help="Measure after warmup, then exit")
    parser.add_argument("--save-sample", type=Path, metavar="PNG",
                        help="Save one PNG after warmup without overwriting")
    parser.add_argument("--line-roi", type=int, nargs=4, metavar=("X", "Y", "W", "H"))
    parser.add_argument("--background-roi", type=int, nargs=4, metavar=("X", "Y", "W", "H"))
    args = parser.parse_args(argv)
    if args.benchmark is not None and (
        not isfinite(args.benchmark) or not 0 < args.benchmark <= 3600
    ):
        parser.error("--benchmark must be greater than 0 and at most 3600 seconds")
    if args.save_sample is not None and args.save_sample.suffix.lower() != ".png":
        parser.error("--save-sample requires a .png path")
    if (args.line_roi is None) != (args.background_roi is None) or (
        args.line_roi is not None and args.analyze is None
    ):
        parser.error("Provide both ROIs with --analyze")
    if not 1 <= args.port <= 65535:
        parser.error("--port must be in 1..65535")
    return args


def main(argv=None):
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="----\n%(levelname)s %(message)s")
    try:
        if args.list_cameras:
            models = [entry.get("Model", "") for entry in Picamera2Manager.list_cameras()]
            detected = any("imx708" in model.lower() for model in models)
            LOG.info("event=camera_inventory models=%s imx708_detected=%s", json.dumps(models), detected)
            return 0 if detected else 1
        try:
            import cv2
        except ImportError as error:
            raise CameraError("OpenCV unavailable. Run the Pi installation script.") from error
        try:
            if args.analyze is not None:
                analyze(cv2, args.analyze, args.line_roi, args.background_roi)
            else:
                capture_loop(cv2, args)
        except cv2.error as error:
            raise CameraError(f"OpenCV failed: {error}") from error
        return 0
    except KeyboardInterrupt:
        LOG.info("event=stopped")
        return 130
    except (OSError, RuntimeError, ValueError) as error:
        LOG.error("event=camera_test_failed reason=%s", error)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
