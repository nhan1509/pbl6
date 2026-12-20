"""Replay Vision on a Serial mock, inspect hardware, or run an explicit lifted bench."""

import argparse
from contextlib import ExitStack
from datetime import datetime
import json
from pathlib import Path
import sys
from threading import Event, Thread
from time import monotonic, sleep

ROOT = Path(__file__).resolve().parents[1]
LOG_START = monotonic()
sys.path.insert(0, str(ROOT / "edge/src"))

from pbl6_edge.communication.motion_mock import MotionMock
from pbl6_edge.communication.native_usb import NativeUsbTransport
from pbl6_edge.communication.serial_service import PWM_MODES, SerialMode, SerialService, SerialState


class OperatorPermit:
    def __init__(self):
        self.enabled = Event()

    def permits_motion(self):
        return self.enabled.is_set()


def emit(data):
    entry = {"time": datetime.now().astimezone().isoformat(timespec="milliseconds"),
             "elapsed_s": round(monotonic() - LOG_START, 3), **data}
    print("----------------------------------------\nPHASE 5 SERIAL INTEGRATION\n----------------------------------------\n"
          + json.dumps(entry, allow_nan=False), flush=True)


def console(service, permit):
    for line in sys.stdin:
        action = line.strip().upper()
        if action == "ARM LIFTED":
            permit.enabled.set()
            if not service.arm("LIFTED"):
                permit.enabled.clear()
                emit({"operator": "arm_rejected_locally"})
        elif action in ("STOP", "DISARM", "E_STOP"):
            permit.enabled.clear()
            service.stop("operator", action)
        elif action == "CLEAR_FAULT":
            permit.enabled.clear()
            service.clear_fault()
        elif action == "STATUS":
            service.request_status()


def run(args):
    mode = SerialMode(args.mode)
    permit = OperatorPermit()
    transport = MotionMock(monotonic) if mode == SerialMode.SERIAL_MOCK else NativeUsbTransport(args.port)
    service = SerialService(transport, permit, mode, logger=emit)
    use_vision = args.camera or args.image is not None or mode == SerialMode.SERIAL_MOCK
    serial_started = False
    try:
        with ExitStack() as stack:
            if use_vision:
                # Finish camera startup before starting Serial deadlines on the Pi.
                import cv2
                import numpy as np
                from pbl6_edge.control.path_tracking import load_tracking
                from pbl6_edge.vision.config import load_config
                from pbl6_edge.vision.pipeline import VisionPipeline

                camera = None
                if args.camera:
                    from pbl6_edge.camera.usb_profile import load_usb_profile, usb_camera, usb_tracking
                    profile = load_usb_profile(args.usb_profile or ROOT / "edge/config/usb_webcam.json")
                    vision_settings, calibration, tracking = usb_tracking(profile, args.tracking_config)
                    camera = stack.enter_context(usb_camera(profile, args.camera_device))
                else:
                    tracking = load_tracking(args.tracking_config, args.profile)
                    vision_settings, calibration = load_config(ROOT / "edge/config/vision_phase2.json", (320, 240), "phase1-200mm")
                vision = VisionPipeline(vision_settings, calibration)
                image = None
                if args.image:
                    image = cv2.imdecode(np.fromfile(args.image, dtype=np.uint8), cv2.IMREAD_COLOR)
                    if image is None or image.shape[:2] != (240, 320):
                        raise ValueError("Phase 5 expects a 320x240 image")
                if camera is None and image is None:
                    from path_simulate import demo_frame

            service.start()
            serial_started = True
            if mode == SerialMode.BENCH_INTEGRATION:
                print("Lifted bench commands: ARM LIFTED, STOP, DISARM, E_STOP, CLEAR_FAULT, STATUS", flush=True)
                Thread(target=console, args=(service, permit), daemon=True).start()
            started = monotonic()
            if not use_vision:
                while monotonic() - started < args.seconds:
                    sleep(.05)
                return
            count = 0
            sensor_time = None
            last_vision_state = None
            last_vision_log = 0.0
            mock_arm_sent = False
            while monotonic() - started < args.seconds:
                if mode == SerialMode.SERIAL_MOCK and not mock_arm_sent and service.state == SerialState.LOCKED:
                    permit.enabled.set()
                    mock_arm_sent = service.arm("LIFTED")
                if camera:
                    frame = camera.capture()
                    stamp = frame.metadata.get("SensorTimestamp")
                    fresh = stamp is None or sensor_time is None or stamp > sensor_time
                    if stamp is not None and fresh:
                        sensor_time = stamp
                    pixels = frame.bgr if fresh else None
                elif image is not None:
                    pixels = image
                else:
                    pixels = demo_frame(min(count, 29))
                now = monotonic()
                v, _ = vision.process(pixels, now)
                service.publish(tracking.update(v, now), now)
                if v.tracking_state != last_vision_state or now - last_vision_log >= 1.0:
                    emit({"frame_id": v.frame_id, "vision_state": v.tracking_state.value,
                          "vision_reason": v.reason, "serial_state": service.state.value})
                    last_vision_state, last_vision_log = v.tracking_state, now
                count += 1
                if not camera:
                    sleep(max(0, 1 / 30 - (monotonic() - now)))
    except BaseException:
        if serial_started:
            service.stop("capture_or_pipeline_exit")
        raise
    finally:
        permit.enabled.clear()
        if serial_started:
            service.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=tuple(mode.value for mode in SerialMode if mode not in PWM_MODES),
                        default=SerialMode.SERIAL_MOCK.value)
    sources = parser.add_mutually_exclusive_group()
    sources.add_argument("--camera", action="store_true")
    parser.add_argument("--usb-profile", type=Path)
    parser.add_argument("--camera-device")
    sources.add_argument("--image", type=Path)
    parser.add_argument("--port")
    parser.add_argument("--seconds", type=float, default=15)
    parser.add_argument("--tracking-config", type=Path, default=ROOT / "edge/config/phase3_path_tracking.json")
    parser.add_argument("--profile", default="ground-200mm")
    args = parser.parse_args()
    if not 0 < args.seconds < 3600:
        parser.error("--seconds must be greater than zero and less than 3600")
    if args.image and args.mode != SerialMode.SERIAL_MOCK.value:
        parser.error("Play back saved images only in SERIAL_MOCK")
    try:
        run(args)
    except KeyboardInterrupt:
        pass
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"phase5_failed: {error}\n")


if __name__ == "__main__":
    main()
