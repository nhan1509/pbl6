"""Replay PNG/JPEG files through Vision and Path Tracking on the local computer."""

import argparse
from collections import Counter
from dataclasses import asdict
import json
from math import cos, sin
from pathlib import Path
import sys
from time import perf_counter

import cv2
import numpy as np
from numpy.polynomial import Polynomial

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "edge/src"))

from pbl6_edge.control.path_geometry.coordinates import CoordinateSpace
from pbl6_edge.control.path_tracking import load_tracking
from pbl6_edge.control.pure_pursuit import pursuit_curvature
from pbl6_edge.vision.config import load_config
from pbl6_edge.vision.metrics import summarize_ms
from pbl6_edge.vision.pipeline import VisionPipeline


def render(image, vision, tracker, result):
    canvas = image.copy()
    path, point, motion = result.geometry, result.lookahead, result.command
    transform = tracker.estimator.transform
    width, height = vision.resolution

    def pixel(right, forward):
        value = transform.to_image(right, forward, vision.resolution, vision.reference_center_x)
        if value is not None and 0 <= value[0] < width and 0 <= value[1] < height:
            return tuple(min(bound - 1, round(axis)) for axis, bound in zip(value, (width, height)))
        return None

    def draw(samples, color):
        previous = None
        for x, y in samples:
            current = pixel(x, y)
            if previous is not None and current is not None:
                cv2.line(canvas, previous, current, color, 1, cv2.LINE_AA)
            previous = current

    if transform.ground is not None and transform.ground.forward_offset_m == .15:
        origin = (width // 2, height // 2)
        cv2.drawMarker(canvas, origin, (0, 255, 255), cv2.MARKER_CROSS, 14, 2)
        cv2.arrowedLine(canvas, origin, (min(width-1, origin[0]+45), origin[1]), (0, 255, 255), 1)
        cv2.arrowedLine(canvas, origin, (origin[0], max(0, origin[1]-45)), (0, 255, 255), 1)
        cv2.putText(canvas, '+X', (min(width-20, origin[0]+48), origin[1]), cv2.FONT_HERSHEY_SIMPLEX, .4, (0,255,255), 1)
        cv2.putText(canvas, '+Y', (origin[0]+3, max(10, origin[1]-48)), cv2.FONT_HERSHEY_SIMPLEX, .4, (0,255,255), 1)
        axle = pixel(0, 0)
        if axle is not None:
            cv2.drawMarker(canvas, axle, (255, 80, 255), cv2.MARKER_CROSS, 15, 2)
            cv2.putText(canvas, 'Axle', (axle[0]+5, max(12, axle[1]-6)), cv2.FONT_HERSHEY_SIMPLEX, .4, (255,80,255), 1)
        else:
            cv2.putText(canvas, 'Axle outside image', (3, height-5), cv2.FONT_HERSHEY_SIMPLEX, .4, (255,80,255), 1)

    for observation in path.centerline_points:
        cv2.circle(canvas, (round(observation.image_x), observation.row), 2, (40, 255, 80), -1)
    if path.polynomial_coefficients:
        poly = Polynomial(path.polynomial_coefficients)
        for low, high in path.support_intervals:
            draw(((poly(s), s) for s in np.linspace(low, high, 20)), (30, 245, 255))
        if result.lookahead_debug is not None:
            for low, high in result.lookahead_debug.supported_forward_intervals:
                draw(((poly(s), s) for s in np.linspace(low, high, 12)), (210, 210, 30))
        start = pixel(poly(path.reference_forward), path.reference_forward)
        length = 25 if path.coordinate_space == CoordinateSpace.IMAGE_SPACE else 0.035
        end = pixel(poly(path.reference_forward) - length * sin(path.heading_error_rad),
                    path.reference_forward + length * cos(path.heading_error_rad))
        if start is not None and end is not None:
            cv2.arrowedLine(canvas, start, end, (255, 255, 0), 2, tipLength=0.3)
    if result.lookahead_debug is not None and result.lookahead_debug.fixed_reference_xy is not None:
        reference = tuple(round(value) for value in result.lookahead_debug.fixed_reference_xy)
        cv2.drawMarker(canvas, reference, (255, 210, 80), cv2.MARKER_CROSS, 11, 2)
    if point is not None:
        target = pixel(point.right, point.forward)
        cv2.circle(canvas, target, 5, (0, 135, 255), 2)
        # Show the target arc in the selected coordinate space. Metric motion
        # can differ from this geometric preview while limits are active.
        kappa = pursuit_curvature(point)
        half_angle = np.arctan2(-point.right, point.forward)
        arc_length = point.distance if abs(kappa) < 1e-9 else 2 * half_angle / kappa
        draw(((0, s) if abs(kappa) < 1e-9 else
              (-2 * sin(kappa * s / 2)**2 / kappa, sin(kappa * s) / kappa)
              for s in np.linspace(0, arc_length, 61)), (255, 110, 255))
    panel = np.zeros((112, width, 3), dtype=np.uint8)
    curvature = "--" if path.curvature_estimate is None else f"{path.curvature_estimate:.4f}"
    lines = (
        f"{vision.tracking_state.value} / {path.path_state.value} / {motion.command_state.value}",
        f"Confidence {path.geometry_confidence:.3f} | curvature {curvature}",
        f"v {motion.target_linear_velocity:.3f} m/s | w {motion.target_angular_velocity:.3f} rad/s",
        f"wheels L/R {motion.target_left_wheel_velocity:.3f} / {motion.target_right_wheel_velocity:.3f}",
        motion.stop_reason or "Offline simulation",
    )
    for i, label in enumerate(lines):
        cv2.putText(panel, label, (5, 16 + 21 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.38,
                    (235, 235, 235), 1, cv2.LINE_AA)
    return np.vstack((canvas, panel))


def demo_frame(index):
    image = np.full((240, 320, 3), 225, dtype=np.uint8)
    if index < 24:
        for row in range(240):
            forward = (239 - row) / 239
            center = round(160 + index * 1.1 + 60 * forward**2)
            image[row, center - 37:center + 38] = 30
    return image


def simulate(args):
    if args.demo:
        paths = [Path(f"demo-{index:02d}.png") for index in range(30)]
    elif args.input.is_dir():
        paths = sorted(p for p in args.input.iterdir()
                       if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg"))
    else:
        paths = [args.input]
    if (not paths or args.repeat < 1
            or args.speed is not None and (not np.isfinite(args.speed) or args.speed < 0)):
        raise ValueError("Expected images, a positive repeat count and a nonnegative finite speed")
    if args.compare_lookahead:
        profile = (args.profile or ["ground-200mm"])[0]
        variants = [(f"{profile}-{mode}", profile, mode) for mode in ("fixed", "adaptive")]
    else:
        variants = [(name, name, None) for name in args.profile or ["image-fixed"]]
    if len({variant[0] for variant in variants}) != len(variants):
        raise ValueError("Profile names must be unique")
    args.output.mkdir(parents=True, exist_ok=False)
    summaries = {}
    for name, profile, mode in variants:
        directory = args.output / name
        directory.mkdir()
        timings, vision_timings, records = [], [], []
        processing_timings, radius_changes, curvature_changes = [], [], []
        metrics = Counter()
        states = Counter()
        for repeat in range(args.repeat):
            pipeline = None
            previous_radius = previous_curvature = None
            tracker = load_tracking(args.config, profile, lookahead_mode=mode)
            for index, path in enumerate(paths, 1):
                image = (demo_frame(index - 1) if args.demo else
                         cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR))
                if image is None:
                    raise ValueError(f"Cannot decode {path.name}")
                size = image.shape[1::-1]
                if pipeline is None or not args.sequence:
                    settings, calibration = load_config(args.vision_config, size, args.mount)
                    pipeline = VisionPipeline(settings, calibration)
                    if not args.sequence:
                        tracker = load_tracking(args.config, profile, lookahead_mode=mode)
                elif size != pipeline.calibration.resolution:
                    raise ValueError("A replay sequence must use one resolution")
                timestamp = (index if args.sequence else 1) * tracker.nominal_period_s
                vision, _ = pipeline.process(image, timestamp=timestamp)
                start = perf_counter()
                output = tracker.update(vision, timestamp, args.speed)
                timings.append((perf_counter() - start) * 1000)
                vision_timings.append(vision.processing_ms)
                processing_timings.append(timings[-1] + vision_timings[-1])
                motion = output.command
                point = output.lookahead
                tracking = vision.tracking_state.value == "TRACKING"
                unavailable = motion.stop_reason == "lookahead_unavailable"
                metrics["vision_tracking"] += tracking
                metrics["lookahead_valid"] += point is not None
                metrics["lookahead_unavailable"] += unavailable
                metrics["tracking_without_lookahead"] += tracking and point is None
                if point is not None:
                    if (not any(lo - 1e-10 <= point.forward <= hi + 1e-10
                                for lo, hi in output.geometry.support_intervals)
                            or point.forward <= 0 or not output.lookahead_debug.target_support_rows):
                        metrics["outside_support"] += 1
                    x, y = point.image_xy
                    if not (0 <= x < size[0] and 0 <= y < size[1]):
                        metrics["outside_image"] += 1
                    if args.sequence and previous_radius is not None:
                        radius_changes.append(abs(point.distance - previous_radius))
                if vision.tracking_state.value in ("LOST", "CAMERA_FAULT") and motion.valid:
                    metrics["unsafe_motion"] += 1
                curvature = motion.target_curvature
                if args.sequence and curvature is not None and previous_curvature is not None:
                    curvature_changes.append(abs(curvature - previous_curvature))
                previous_radius = point.distance if point is not None else None
                previous_curvature = curvature
                states[motion.command_state.value] += 1
                if repeat > 0:
                    continue
                record = {"image": path.name, "vision_state": vision.tracking_state.value, **asdict(output)}
                records.append(record)
                print("----------------------------------------\nPHASE 3 PATH TRACKING\n----------------------------------------")
                print(json.dumps(record, allow_nan=False))
                if not cv2.imwrite(str(directory / f"{index:03d}-{path.stem}.png"),
                                   render(image, vision, tracker, output)):
                    raise OSError(f"Could not write preview for {path.name}")
        (directory / "results.json").write_text(json.dumps(records, indent=2, allow_nan=False) + "\n",
                                                encoding="utf-8")
        summaries[name] = {"images": len(paths), "runs": args.repeat, "frames": len(timings),
                           "command_counts": dict(states), "vision_ms": summarize_ms(vision_timings),
                           "path_tracking_ms": summarize_ms(timings),
                           "processing_ms": summarize_ms(processing_timings),
                           "vision_tracking": metrics["vision_tracking"],
                           "lookahead_valid": metrics["lookahead_valid"],
                           "lookahead_unavailable": metrics["lookahead_unavailable"],
                           "tracking_without_lookahead": metrics["tracking_without_lookahead"],
                           "tracking_loss_ratio": (metrics["tracking_without_lookahead"] /
                                                   metrics["vision_tracking"] if metrics["vision_tracking"] else None),
                           "outside_support": metrics["outside_support"],
                           "outside_image": metrics["outside_image"],
                           "unsafe_motion": metrics["unsafe_motion"],
                           "radius_change": summarize_ms(radius_changes),
                           "command_curvature_change": summarize_ms(curvature_changes)}
    report = {"offline": True, "synthetic_demo": args.demo, "sequence": args.sequence,
              "speed_input": args.speed, "delta_units": {"radius_change": "m" if args.compare_lookahead
                                                          and profile == "ground-200mm" else "profile units",
                                                          "command_curvature_change": "1/m"},
              "profiles": summaries}
    (args.output / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, nargs="?")
    parser.add_argument("--demo", action="store_true", help="Generate a virtual curve followed by line loss")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=ROOT / "edge/config/phase3_path_tracking.json")
    parser.add_argument("--vision-config", type=Path, default=ROOT / "edge/config/vision_phase2.json")
    parser.add_argument("--mount", default="phase1-200mm")
    parser.add_argument("--profile", action="append")
    parser.add_argument("--compare-lookahead", action="store_true",
                        help="Replay fixed and adaptive on one ground calibration and identical frames")
    parser.add_argument("--speed", type=float, help="Explicit replay speed in px/s or m/s; otherwise unknown")
    parser.add_argument("--sequence", action="store_true", help="Replay filenames in order at nominal FPS")
    parser.add_argument("--repeat", type=int, default=1)
    args = parser.parse_args()
    if args.demo == (args.input is not None):
        parser.error("Choose either an input path or --demo")
    if args.compare_lookahead and args.profile and len(args.profile) != 1:
        parser.error("--compare-lookahead accepts one profile")
    try:
        simulate(args)
    except (OSError, ValueError, KeyError, TypeError, cv2.error) as exc:
        parser.exit(1, f"path_simulation_failed: {exc}\n")


if __name__ == "__main__":
    main()
