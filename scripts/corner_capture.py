"""Capture synchronized camera, vision/path and encoder data without enabling motion."""

import argparse
from dataclasses import asdict, is_dataclass
from datetime import datetime
from enum import Enum
import json
import math
from pathlib import Path
import queue
import sys
from threading import Event, Lock, Thread
from time import monotonic, sleep

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "edge/src"))

from pbl6_edge.camera.usb_profile import load_usb_profile, usb_camera, usb_tracking
from pbl6_edge.communication.native_usb import NativeUsbTransport
from pbl6_edge.communication.serial_service import SerialMode, SerialService, SerialState
from pbl6_edge.control.path_tracking import load_tracking
from pbl6_edge.vision.config import load_config
from pbl6_edge.vision.pipeline import VisionPipeline

WHEEL_DIAMETER_M = 0.065
WHEELBASE_M = 0.130
PULSES_PER_TURN = 20
METRES_PER_PULSE = math.pi * WHEEL_DIAMETER_M / PULSES_PER_TURN
MAX_QUEUE = 90


def clean(value):
    if is_dataclass(value):
        return clean(asdict(value))
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {str(key): clean(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [clean(item) for item in value]
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if hasattr(value, "tolist"):
        return clean(value.tolist())
    if hasattr(value, "item"):
        return clean(value.item())
    return value


class LockedPermit:
    def permits_motion(self):
        return False


class Samples:
    def __init__(self):
        self.lock = Lock()
        self.encoder = None
        self.telemetry = None
        self.motor_output_seen = False
        self.last_event = None

    def on_serial(self, event):
        now = monotonic()
        with self.lock:
            self.last_event = {key: event[key] for key in ("serial_state", "command", "done", "ack", "nack", "reason")
                               if key in event}
            if "encoder" in event:
                self.encoder = (now, dict(event["encoder"]))
            if "telemetry" in event:
                telemetry = dict(event["telemetry"])
                self.telemetry = (now, telemetry)
                self.motor_output_seen |= bool(telemetry.get("armed") or telemetry.get("left_pwm")
                                               or telemetry.get("right_pwm"))

    def snapshot(self):
        with self.lock:
            encoder, telemetry, output, last_event = (self.encoder, self.telemetry, self.motor_output_seen,
                                                       self.last_event)
        return encoder, telemetry, output, last_event


def writer_worker(out_dir, work, state, cv2):
    records_path = out_dir / "records.jsonl"
    try:
        with records_path.open("x", encoding="utf-8", buffering=1) as records:
            while True:
                item = work.get()
                try:
                    if item is None:
                        return
                    frame_id, image, record = item
                    ok, encoded = cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, 1])
                    if not ok:
                        raise OSError(f"Could not encode frame {frame_id}")
                    image_path = out_dir / "frames" / f"{frame_id:06d}.png"
                    with image_path.open("xb") as image_file:
                        image_file.write(encoded.tobytes())
                    record["image"] = str(image_path.relative_to(out_dir))
                    records.write(json.dumps(clean(record), allow_nan=False) + "\n")
                    state["saved"] += 1
                finally:
                    work.task_done()
    except BaseException as error:
        state["error"] = error
        state["stop"].set()


def arguments(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial-port", required=True)
    parser.add_argument("--camera-height", choices=("200mm", "230mm"), help="Explicit legacy CSI profile")
    parser.add_argument("--usb-profile", type=Path, default=ROOT / "edge/config/usb_webcam.json")
    parser.add_argument("--camera-device")
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--output", type=Path, help="New output directory; defaults to data/corner-captures/<timestamp>")
    args = parser.parse_args(argv)
    if not math.isfinite(args.seconds) or not 5 <= args.seconds <= 180:
        parser.error("--seconds must be between 5 and 180")
    return args


def run(args):
    import cv2

    if args.camera_height is None:
        profile = load_usb_profile(args.usb_profile)
        settings, calibration, tracker = usb_tracking(profile, ROOT / "edge/config/phase3_path_tracking.json", normal_refit=True)
        camera_context = usb_camera(profile, args.camera_device)
    else:
        from pbl6_edge.camera.picamera2_manager import Picamera2Manager
        settings, calibration = load_config(ROOT / "edge/config/vision_phase2.json", (320, 240), f"phase1-{args.camera_height}")
        tracker = load_tracking(ROOT / "edge/config/phase3_path_tracking.json", f"ground-{args.camera_height}", normal_refit=True, field_cornering=True)
        camera_context = Picamera2Manager(calibration.resolution, calibration.lens_position, target_fps=settings.target_fps)
    pipeline = VisionPipeline(settings, calibration, orientation_width=True)

    stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S")
    out_dir = args.output or ROOT / "data" / "corner-captures" / f"manual-corner-{stamp}"
    if out_dir.exists():
        raise FileExistsError(f"Output directory already exists: {out_dir}")
    (out_dir / "frames").mkdir(parents=True)

    samples = Samples()
    serial = SerialService(NativeUsbTransport(args.serial_port), LockedPermit(),
                           SerialMode.SERIAL_CONNECTED_SAFE, logger=samples.on_serial)
    work = queue.Queue(maxsize=MAX_QUEUE)
    worker_state = {"saved": 0, "dropped": 0, "error": None, "stop": Event()}
    worker = Thread(target=writer_worker, args=(out_dir, work, worker_state, cv2), daemon=True)
    worker.start()
    started = monotonic()
    frames = 0
    previous_encoder = None
    previous_encoder_time = None
    last_status = 0.0
    serial_started = False
    camera_model = None
    camera_lens = None
    end_reason = "duration_complete"
    try:
        with camera_context as camera:
            camera_model, camera_lens = camera.model, camera.lens_position
            serial.start()
            serial_started = True
            ready_deadline = monotonic() + 8
            next_wait_log = 0.0
            while monotonic() < ready_deadline:
                enc_sample, telemetry_sample, output_seen, last_event = samples.snapshot()
                if output_seen:
                    serial.stop("capture_safety_output_detected", "STOP")
                    raise RuntimeError("MCU reported armed/non-zero motor output; capture aborted and STOP requested")
                safe_telemetry = telemetry_sample[1] if telemetry_sample is not None else None
                motor_stopped = (safe_telemetry is not None and not safe_telemetry.get("armed")
                                 and safe_telemetry.get("left_pwm") == 0
                                 and safe_telemetry.get("right_pwm") == 0)
                if (serial.state in (SerialState.LOCKED, SerialState.FAULT) and motor_stopped
                        and monotonic() - telemetry_sample[0] <= .35
                        and enc_sample is not None and monotonic() - enc_sample[0] <= .35):
                    break
                if monotonic() >= next_wait_log:
                    current_telemetry = None if telemetry_sample is None else telemetry_sample[1]
                    print("----\n" + json.dumps({"event": "corner_capture_waiting_for_serial",
                          "serial_state": serial.state.value,
                          "encoder_received": enc_sample is not None,
                          "encoder_valid": None if enc_sample is None else
                              [enc_sample[1].get("left_valid"), enc_sample[1].get("right_valid")],
                          "telemetry_received": telemetry_sample is not None,
                          "mcu_fault": None if current_telemetry is None else current_telemetry.get("fault"),
                          "motor_output": None if current_telemetry is None else {
                              "armed": current_telemetry.get("armed"),
                              "left_pwm": current_telemetry.get("left_pwm"),
                              "right_pwm": current_telemetry.get("right_pwm")},
                          "last_serial_event": last_event}, allow_nan=False), flush=True)
                    next_wait_log = monotonic() + 1
                sleep(.02)
            else:
                enc_sample, telemetry_sample, _, last_event = samples.snapshot()
                current_telemetry = None if telemetry_sample is None else telemetry_sample[1]
                raise RuntimeError("ESP32 handshake/telemetry not ready within 8 seconds: " + json.dumps({
                    "serial_state": serial.state.value, "encoder_received": enc_sample is not None,
                    "telemetry_received": telemetry_sample is not None,
                    "mcu_fault": None if current_telemetry is None else current_telemetry.get("fault"),
                    "motor_output": None if current_telemetry is None else {
                        "armed": current_telemetry.get("armed"),
                        "left_pwm": current_telemetry.get("left_pwm"),
                        "right_pwm": current_telemetry.get("right_pwm")},
                    "last_serial_event": last_event}))
            started = monotonic()
            print("----\n" + json.dumps({"event": "corner_capture_ready", "camera": camera.model,
                  "resolution": list(calibration.resolution), "camera_height": args.camera_height or "200mm-usb",
                  "serial_state": serial.state.value,
                  "mcu_fault": safe_telemetry.get("fault"), "motor_output": {
                      "armed": safe_telemetry.get("armed"), "left_pwm": safe_telemetry.get("left_pwm"),
                      "right_pwm": safe_telemetry.get("right_pwm")},
                  "encoder": enc_sample[1], "instruction": "Push forward slowly through the curve now."},
                  allow_nan=False), flush=True)
            deadline = monotonic() + args.seconds
            while monotonic() < deadline and not worker_state["stop"].is_set():
                frame = camera.capture()
                now = monotonic()
                vision, debug = pipeline.process(frame.bgr, now)
                path = tracker.update(vision, now)
                enc_sample, telemetry_sample, output_seen, _ = samples.snapshot()
                if output_seen:
                    serial.stop("capture_safety_output_detected", "STOP")
                    end_reason = "motor_output_detected_stopped"
                    raise RuntimeError("MCU reported armed/non-zero motor output; capture aborted and STOP requested")

                encoder, encoder_age_ms = None, None
                delta = None
                if enc_sample is not None:
                    enc_time, enc_value = enc_sample
                    encoder, encoder_age_ms = enc_value, max(0.0, now - enc_time) * 1000
                    current = (encoder.get("left_count"), encoder.get("right_count"))
                    if (previous_encoder is not None and all(isinstance(v, int) for v in current)
                            and all(isinstance(v, int) for v in previous_encoder)):
                        differences = tuple((current[i] - previous_encoder[i]) & 0xFFFFFFFF for i in range(2))
                        if max(differences) < 0x80000000:
                            delta = {
                                "left_pulses": differences[0], "right_pulses": differences[1],
                                "left_distance_m": differences[0] * METRES_PER_PULSE,
                                "right_distance_m": differences[1] * METRES_PER_PULSE,
                                "yaw_delta_rad_forward_assumption":
                                    (differences[1] - differences[0]) * METRES_PER_PULSE / WHEELBASE_M,
                            }
                    if all(isinstance(v, int) for v in current):
                        previous_encoder = current
                        previous_encoder_time = enc_time

                target = path.lookahead
                record = {
                    "frame_id": vision.frame_id, "monotonic_s": now,
                    "sensor_timestamp": frame.metadata.get("SensorTimestamp"),
                    "capture_ms": frame.capture_ms, "camera_metadata": frame.metadata,
                    "vision": vision.as_dict(),
                    "path": {
                        "state": path.geometry.path_state,
                        "heading_rad": path.geometry.heading_error_rad,
                        "path_curvature_per_m": path.geometry.curvature_estimate,
                        "lookahead": None if target is None else {
                            "right_m": target.right, "forward_m": target.forward,
                            "distance_m": target.distance},
                        "lookahead_debug": path.lookahead_debug,
                        "command": path.command,
                    },
                    "encoder": encoder,
                    "encoder_age_ms": encoder_age_ms,
                    "encoder_delta_since_previous_frame": delta,
                    "encoder_sample_monotonic_s": previous_encoder_time,
                    "telemetry": None if telemetry_sample is None else telemetry_sample[1],
                    "telemetry_age_ms": None if telemetry_sample is None else max(0.0, now - telemetry_sample[0]) * 1000,
                    "serial_state": serial.state.value,
                    "capture_only": True,
                }
                try:
                    work.put_nowait((vision.frame_id, frame.bgr.copy(), clean(record)))
                except queue.Full:
                    worker_state["dropped"] += 1
                frames += 1
                if now - last_status >= 2:
                    print("----\n" + json.dumps({"event": "corner_capture_status", "frame": vision.frame_id,
                          "vision": vision.tracking_state.value, "encoder": encoder,
                          "encoder_age_ms": encoder_age_ms, "saved": worker_state["saved"],
                          "dropped": worker_state["dropped"], "serial_state": serial.state.value},
                          allow_nan=False), flush=True)
                    last_status = now
    except KeyboardInterrupt:
        end_reason = "operator_interrupt"
    finally:
        if serial_started:
            serial.close()
        try:
            work.put(None, timeout=2)
        except queue.Full:
            worker_state["error"] = worker_state["error"] or RuntimeError("Image writer queue did not drain")
        worker.join(timeout=10)
        if worker.is_alive():
            worker_state["error"] = worker_state["error"] or RuntimeError("Image writer did not stop")

    _, _, motor_output_seen, _ = samples.snapshot()
    summary = {
        "capture_only": True, "motion_ever_armed_or_nonzero": motor_output_seen,
        "camera_model": camera_model, "lens_position_d": camera_lens,
        "resolution": list(calibration.resolution), "camera_height": args.camera_height or "200mm-usb",
        "duration_s": round(monotonic() - started, 3), "frames_seen": frames,
        "frames_saved": worker_state["saved"], "frames_dropped": worker_state["dropped"],
        "last_encoder_counts": previous_encoder, "reason": end_reason,
        "wheel_diameter_m": WHEEL_DIAMETER_M, "wheelbase_m": WHEELBASE_M,
        "pulses_per_turn": PULSES_PER_TURN,
        "note": "Encoder-derived yaw assumes positive counts mean forward travel; retain raw counts and inspect during replay.",
    }
    (out_dir / "summary.json").write_text(json.dumps(clean(summary), indent=2, allow_nan=False) + "\n",
                                          encoding="utf-8")
    print("----\n" + json.dumps({"event": "corner_capture_complete", "directory": str(out_dir),
                                **summary}, allow_nan=False), flush=True)
    if worker_state["error"]:
        raise worker_state["error"]
    return 0


def main(argv=None):
    try:
        return run(arguments(argv))
    except (OSError, RuntimeError, ValueError, TypeError, ImportError) as error:
        print("----\n" + json.dumps({"event": "corner_capture_failed", "reason": str(error)}),
              file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
