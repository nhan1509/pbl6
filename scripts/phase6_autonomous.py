"""Phase 6 rehearsal and manually armed PWM trials."""

import argparse
from contextlib import ExitStack
from dataclasses import asdict, replace
from datetime import datetime
import json
from math import isfinite, pi, degrees
from pathlib import Path
import sys
from threading import Event, Thread
from time import monotonic, sleep

ROOT = Path(__file__).resolve().parents[1]
LOG_START = monotonic()
sys.path.insert(0, str(ROOT / "edge/src"))

from pbl6_edge.communication.motion_mock import MotionMock
from pbl6_edge.communication.native_usb import NativeUsbTransport
from pbl6_edge.communication.serial_service import (FIELD_PWM_LIMIT, FIELD_PWM_PROFILE, EXPERIMENTAL_PWM_PROFILE, LIFTED_PWM_LIMIT, LIFTED_PWM_PROFILE,
                                                    SerialMode, SerialService, SerialState)
from pbl6_edge.control.autonomous import MAX_AGE_S, AutonomousController, AutonomousDecision, MockPwmOutput
from pbl6_edge.control.active_recovery import ActiveRecovery, RecoveryConfig
from pbl6_edge.control.path_tracking import load_tracking
from pbl6_edge.vision.models import TrackingState

MOCK = "AUTONOMOUS_MOCK"
DRY_RUN = "AUTONOMOUS_DRY_RUN"
LIFTED = "AUTONOMOUS_LIFTED"
FIELD = "AUTONOMOUS_FIELD"
ENCODER_MAX_AGE_S = 0.35
STOP_CONFIRM_TIMEOUT_S = 0.6


def encoder_speed(telemetry_sample, encoder_sample, now):
    if telemetry_sample is None or encoder_sample is None:
        return None
    read_at, telemetry = telemetry_sample
    encoder_at, encoder = encoder_sample
    if (not 0 <= now - read_at <= ENCODER_MAX_AGE_S
            or not 0 <= now - encoder_at <= ENCODER_MAX_AGE_S
            or abs(read_at - encoder_at) > .08 or telemetry.get("fault") != "NONE"
            or not encoder.get("left_valid") or not encoder.get("right_valid")):
        return None
    if telemetry.get("left_pwm", 0) < 0 or telemetry.get("right_pwm", 0) < 0:
        return None
    left, right = telemetry.get("left_measured_abs_mps"), telemetry.get("right_measured_abs_mps")
    if not all(isinstance(value, (int, float)) and isfinite(value) and 0 <= value <= 2
               for value in (left, right)):
        return None
    return (left + right) / 2


def emit(status):
    entry = {"time": datetime.now().astimezone().isoformat(timespec="milliseconds"),
             "elapsed_s": round(monotonic() - LOG_START, 3), **status}
    print("----------------------------------------\nPHASE 6 AUTONOMOUS LINE FOLLOWING · ADAPTIVE LOOKAHEAD\n"
          "----------------------------------------\n" + json.dumps(entry, allow_nan=False), flush=True)


class LockedPermit:
    def permits_motion(self):
        return False


class OperatorPermit:
    def __init__(self):
        self.enabled = Event()
        self.finished = Event()
        self.fresh_until = 0.0

    def permits_motion(self):
        return not self.finished.is_set() and self.enabled.is_set() and monotonic() < self.fresh_until


def motion_console(service, permit, confirmation):
    try:
        for text in sys.stdin:
            command = text.strip().upper()
            if command == f"ARM PWM {confirmation}":
                if permit.finished.is_set():
                    emit({"event": "arm_refused", "reason": "field_run_finished"})
                elif service.state != SerialState.LOCKED:
                    emit({"event": "arm_refused", "reason": "serial_not_locked"})
                else:
                    permit.enabled.set()
                    if not service.arm(confirmation):
                        permit.enabled.clear()
                        emit({"event": "arm_refused", "reason": "requires_live_path_and_matching_pwm_firmware"})
            elif command in ("STOP", "E_STOP", "DISARM"):
                permit.enabled.clear()
                service.stop("operator", command)
            elif command == "RECOVERY_CANCEL":
                service.cancel_recovery()
            elif command == "CLEAR_FAULT" and not permit.finished.is_set():
                service.clear_fault()
    finally:
        permit.enabled.clear()
        service.stop("console_closed")


def run(args):
    import cv2
    import numpy as np
    from pbl6_edge.camera.frames import CameraError
    from pbl6_edge.camera.usb_profile import load_usb_profile, usb_camera, usb_tracking
    from pbl6_edge.control.path_geometry.coordinates import USB_CAMERA_ORIGIN
    from pbl6_edge.vision.config import load_config
    from pbl6_edge.vision.pipeline import VisionPipeline
    from pbl6_edge.vision.scanline import pivot_recovery_direction

    usb = args.camera_height is None and args.mode != MOCK or args.usb_profile is not None
    if usb:
        usb_profile = load_usb_profile(args.usb_profile or ROOT / "edge/config/usb_webcam.json")
        if args.mode in (FIELD, LIFTED) and usb_profile.get('field_verified', True) is not True:
            raise ValueError('USB profile restricted to static tests and dry-run')
        if (args.usb_field_trial or args.experimental_corner) and (not usb_profile['calibration_verified'] or not usb_profile.get('device')):
            raise ValueError('USB FIELD trial requires a measured, device-specific profile')
        settings, calibration, tracker = usb_tracking(usb_profile, ROOT / "edge/config/phase3_path_tracking.json",
                                                       lookahead_mode=args.lookahead_mode, normal_refit=args.normal_path_refit)
    else:
        height = args.camera_height or "200mm"
        settings, calibration = load_config(ROOT / "edge/config/vision_phase2.json", (320, 240), f"phase1-{height}")
    recovery_config = RecoveryConfig.load(ROOT / "edge/config/phase6_recovery.json")
    corner_config = {"line_center_radius_m": 0.25, "target_turn_rad": pi} if args.field_forward_corner else {}
    if args.field_forward_corner:
        with (ROOT / "edge/config/phase6_forward_corner.json").open(encoding="utf-8") as config_file:
            corner_config = json.load(config_file)
        if (corner_config.get("version") != 1
                or not all(isinstance(corner_config.get(key), (int, float)) and isfinite(corner_config[key])
                           for key in ("line_center_radius_m", "target_turn_rad"))):
            raise ValueError("Invalid versioned forward-corner geometry configuration")
    recovery_enabled = args.active_recovery or recovery_config.enabled
    if recovery_enabled and (args.mode not in (FIELD, DRY_RUN) or args.field_pivot_recovery):
        raise ValueError("Active recovery requires FIELD or DRY_RUN and excludes legacy pivot")
    active_recovery = ActiveRecovery(recovery_config) if recovery_enabled else None
    marker_guard = active_recovery or (ActiveRecovery(recovery_config) if args.field_forward_corner or args.usb_field_trial or args.experimental_corner else None)
    recovery_dry_run = recovery_enabled and args.mode == DRY_RUN
    corner_dry_run = args.field_forward_corner and args.mode == DRY_RUN
    lookahead_mode = "fixed" if args.lookahead_m is not None else args.lookahead_mode
    if not usb:
        tracker = load_tracking(ROOT / "edge/config/phase3_path_tracking.json", f"ground-{height}",
                                lookahead_mode=lookahead_mode, normal_refit=args.normal_path_refit,
                                field_cornering=args.mode == FIELD or recovery_dry_run or corner_dry_run)
    elif args.lookahead_m is not None:
        tracker.lookahead = replace(tracker.lookahead, mode="fixed")
    if args.lookahead_m is not None:
        tracker.lookahead = replace(tracker.lookahead, base_distance=args.lookahead_m)
    field = args.mode == FIELD
    pwm_preview_mapper = None
    pwm_field_mapper = None
    if args.pwm_preview:
        from pbl6_edge.control.wheel_pwm import ForwardPwmMapper
        curves = None
        if args.wheel_map is not None:
            wheel_map = json.loads(args.wheel_map.read_text(encoding='utf-8'))
            if wheel_map.get('version') != 1 or not wheel_map.get('measured'):
                raise ValueError('Wheel map must contain validated measured curves')
            curves = [wheel_map['left'], wheel_map['right']]
        pwm_preview_mapper = ForwardPwmMapper(nominal_mps=tracker.pursuit.cruise_mps, curves=curves)
    if args.usb_field_trial:
        from pbl6_edge.control.wheel_pwm import ForwardPwmMapper, USB_FIELD_CRUISE_PWM
        pwm_field_mapper = ForwardPwmMapper(nominal_mps=tracker.pursuit.cruise_mps,
                                           nominal_pwm=USB_FIELD_CRUISE_PWM)
    planner = AutonomousController(tracker.pursuit.cruise_mps,
                                   min_confidence=tracker.estimator.config.min_confidence,
                                   field=field or recovery_dry_run or corner_dry_run,
                                   field_degraded_grace=args.field_degraded_grace or recovery_dry_run or args.usb_field_trial,
                                   field_pivot_recovery=args.field_pivot_recovery,
                                   field_forward_corner=args.field_forward_corner,
                                   meters_per_encoder_pulse=(pi * recovery_config.wheel_diameter_mm / 1000
                                                             / recovery_config.pulses_per_turn
                                                             if args.field_forward_corner else None),
                                   wheelbase_m=recovery_config.wheelbase_mm / 1000,
                                   corner_radius_m=corner_config.get("line_center_radius_m", 0.25),
                                   corner_target_turn_rad=corner_config.get("target_turn_rad", pi),
                                   pwm_preview_mapper=pwm_preview_mapper, pwm_field_mapper=pwm_field_mapper)
    experimental = None
    if args.experimental_corner:
        from pbl6_edge.control.experimental_corner import ExperimentalCornerController, load_config as load_experimental, load_wheel_map
        config, segments = load_experimental(args.experimental_config, args.experimental_route,
                                             approach_mm=args.experimental_approach_mm)
        curves = load_wheel_map(args.experimental_wheel_map) if args.experimental_wheel_map else None
        if field:
            speeds = [config['cruise_mps']*(1+side*s.curvature*config['wheelbase_m']/2)
                      for s in segments for side in (-1,1)]
            if any(points[0][1] > min(speeds) or points[-1][1] < max(speeds) for points in curves):
                raise ValueError('Measured loaded curves must bracket the nominal inner and outer wheel speeds')
        experimental = ExperimentalCornerController(config, segments, curves, dry_run=not field)
        emit({"event":"experimental_route_loaded", "selection":args.experimental_route,
              "approach_mm":args.experimental_approach_mm,
              "segments":[asdict(segment) for segment in segments], "measured_wheel_map":curves is not None,
              "capture_only":not field})
    marker_monitor = None
    marker_status = None
    marker_event_emitted = None
    if args.marker_stop:
        from pbl6_edge.vision.marker_validation import load_marker_config, LiveMarkerMonitor
        marker_config = load_marker_config(ROOT / 'edge/config/marker_validation.json')
        marker_monitor = LiveMarkerMonitor(marker_config,usb_profile['meters_per_pixel_x'],
                                           usb_profile['meters_per_pixel_y'],experimental.mpp)
    simulation = MockPwmOutput() if args.mode == MOCK else None
    motion_enabled = args.mode in (LIFTED, FIELD)
    confirmation = "FIELD" if field else "LIFTED"
    permit = OperatorPermit() if motion_enabled else LockedPermit()
    arm_pending = args.arm_mock
    images = [cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR) for path in args.image]
    if any(image is None or image.shape[:2] != (240, 320) for image in images):
        raise ValueError("Phase 6 requires 320x240 input images")
    if simulation and not images:
        from path_simulate import demo_frame

    link_events = {"command_seq": None, "serial_reason": None, "serial_disconnects": 0}
    telemetry_samples = 0
    unexpected_output = False
    telemetry_sample = encoder_sample = None
    reset_generation = 0
    serial_stop_reason = None
    field_armed_at = None
    field_serial_stop = Event()
    field_stop_done = Event()
    recovery_was_active = False
    recovery_attempted = False
    recovery_dry_reported = False

    def observe(event):
        nonlocal telemetry_samples, unexpected_output, telemetry_sample, encoder_sample, reset_generation
        nonlocal serial_stop_reason, field_armed_at
        if field and event.get("done") == "ARM_PWM":
            field_armed_at = monotonic()
            serial_stop_reason = None
        if field_armed_at is not None:
            if (event.get("command") in ("STOP", "DISARM", "E_STOP")
                    or event["serial_state"] in ("FAULT", "DISCONNECTED")):
                permit.finished.set()
                field_serial_stop.set()
            if event.get("done") in ("STOP", "DISARM", "E_STOP"):
                field_stop_done.set()
        if "command" in event:
            link_events["command_seq"] = event["seq"]
        if "telemetry" in event:
            telemetry_samples += 1
            telemetry = event["telemetry"]
            telemetry_sample = monotonic(), telemetry
            if not motion_enabled:
                unexpected_output |= bool(telemetry["armed"] or telemetry["left_pwm"] or telemetry["right_pwm"]
                                          or telemetry["left_target_mps"] or telemetry["right_target_mps"])
        if "encoder" in event:
            encoder_sample = monotonic(), event["encoder"]
        if (event.get("done") == "HELLO" or event.get("command") in ("STOP", "DISARM", "E_STOP")
                or event["serial_state"] == "DISCONNECTED"):
            telemetry_sample = encoder_sample = None
            reset_generation += 1
        if (event.get("reason") and event["reason"] != "closed"
                and event["serial_state"] in ("ARMED", "FAULT", "LOCKED", "DISCONNECTED")):
            serial_stop_reason = event["reason"]
        if event.get("done") == "HELLO":
            link_events.pop("operator_reply", None)
            link_events.pop("field_degraded_pwm_tx", None)
            link_events.update(serial_reason=None, boot_id=event["boot_id"],
                               pwm_capable=event["pwm_capable"], pwm_max=event["pwm_max"],
                               pwm_field=event["pwm_field"])
        if "field_degraded_pwm_tx" in event:
            link_events["field_degraded_pwm_tx"] = event["field_degraded_pwm_tx"]
        if "recovery_event" in event:
            link_events["recovery_event"] = event["recovery_event"]
            state = event["recovery_status"].get("st")
            previous = link_events.get("recovery_status_state")
            link_events["recovery_status_state"] = state
            transition = {"RECOVERY_REVERSE": "RECOVERY_REVERSE_START", "RECOVERY_ROTATE": "RECOVERY_ROTATE_START",
                          "RECOVERY_VERIFY": "RECOVERY_VERIFY_START", "RECOVERY_FORWARD": "RECOVERY_FORWARD_START",
                          "RECOVERY_COMPLETE": "RECOVERY_SUCCESS", "FAULT_STOP": "RECOVERY_FAILED"}.get(state, state)
            emit({"event": transition if state != previous else "RECOVERY_STATUS", **event,
                  "encoder": encoder_sample[1] if encoder_sample else {},
                  "pwm": [telemetry_sample[1].get("left_pwm"), telemetry_sample[1].get("right_pwm")] if telemetry_sample else [None, None]})
        if (event.get("done") in ("RECOVERY_REQUEST", "RECOVERY_CANCEL")
                or str(event.get("nack", "")).startswith("RECOVERY_")):
            emit({"event": "RECOVERY_REJECTED" if "nack" in event else "RECOVERY_ACCEPTED", **event})
        for kind in ("ack", "done", "nack"):
            if event.get(kind) in ("ARM_PWM", "STOP", "E_STOP", "DISARM", "CLEAR_FAULT"):
                link_events["operator_reply"] = {"kind": kind, "command": event[kind],
                                                 "seq": event["seq"], "reason": event.get("reason")}
        if "reason" in event and event.get("serial_state") == "DISCONNECTED":
            link_events["serial_reason"] = event["reason"]
            if event["reason"] != "closed":
                link_events["serial_disconnects"] += 1
        if motion_enabled and (event.get("serial_state") in ("FAULT", "DISCONNECTED")
                       or event.get("nack") == "ARM_PWM"
                       or event.get("command") in ("STOP", "DISARM", "E_STOP")
                       or ("reason" in event and event.get("serial_state") == "ARMED")):
            permit.enabled.clear()

    transport = MotionMock(monotonic, calibrated=False) if simulation else NativeUsbTransport(args.serial_port)
    serial_mode = {LIFTED: SerialMode.PWM_LIFTED, FIELD: SerialMode.PWM_FIELD}.get(
        args.mode, SerialMode.SERIAL_CONNECTED_SAFE)
    service = SerialService(transport, permit, serial_mode, logger=observe,
                            allow_pivot=args.field_pivot_recovery, allow_recovery=recovery_enabled and field,
                            experimental_field=args.experimental_corner and field)
    with ExitStack() as stack:
        camera = None
        if not simulation:
            if usb:
                camera = usb_camera(usb_profile, args.camera_device)
                if experimental is None:
                    camera = stack.enter_context(camera)
            else:
                from pbl6_edge.camera.picamera2_manager import Picamera2Manager
                camera = stack.enter_context(Picamera2Manager(calibration.resolution, calibration.lens_position,
                                                               target_fps=settings.target_fps))
        if experimental is not None:
            from pbl6_edge.camera.experimental_reader import ExperimentalCameraReader
            camera_reader = ExperimentalCameraReader(camera)
            stack.callback(camera_reader.close)
        else:
            camera_reader = camera
        pipeline = VisionPipeline(settings, calibration, orientation_width=field or recovery_dry_run)
        preview = None
        recorder = None
        if args.capture_lookahead_loss is not None:
            from lookahead_record import LookaheadRecorder

            recorder = stack.enter_context(LookaheadRecorder(args.capture_lookahead_loss, tracker, emit,
                                                             capture_field_stops=field))
        if not args.no_web:
            from autonomous_web import AutonomousPreview, PAGE
            from camera_debug import serve

            preview = stack.enter_context(AutonomousPreview(tracker, args.mode))
            port = stack.enter_context(serve(args.host, args.web_port, preview, PAGE))
            emit({"event": "preview_started", "host": args.host, "port": port})
        service.start()
        stack.callback(service.close)
        if motion_enabled:
            stack.callback(permit.enabled.clear)
            emit({"event": "motion_console", "input": [f"ARM PWM {confirmation}", "STOP", "E_STOP", "CLEAR_FAULT"]})
            Thread(target=motion_console, args=(service, permit, confirmation), daemon=True).start()
        if simulation:
            stack.callback(simulation.stop)
        started = monotonic()
        next_preview = next_log = started
        previous_key = None
        last_stop_reason = None
        tracker_generation = 0
        sensor_timestamp = None
        index = 0
        field_stop = None
        period = 1 / settings.target_fps
        capture_count = 0
        capture_window = started
        measured_fps = None
        while (iteration := monotonic()) - started < args.seconds:
            if unexpected_output:
                raise RuntimeError("MCU reported active output in locked mode")
            if motion_enabled and link_events.get("pwm_capable") is False:
                profile, limit = (FIELD_PWM_PROFILE, FIELD_PWM_LIMIT) if field else (LIFTED_PWM_PROFILE, LIFTED_PWM_LIMIT)
                if experimental is not None:
                    profile = EXPERIMENTAL_PWM_PROFILE
                raise RuntimeError(f"{args.mode} requires matching firmware: HELLO ol={profile},pwm_max={limit}")
            failed_camera = stale_sensor = False
            if camera:
                try:
                    frame = camera_reader.capture()
                    stamp = frame.metadata.get("SensorTimestamp")
                    stale_sensor = (stamp is not None and sensor_timestamp is not None and stamp <= sensor_timestamp
                                    or monotonic() - iteration >= MAX_AGE_S)
                    if experimental is not None:
                        received_ns = frame.metadata.get('ReceivedMonotonicNs')
                        stale_sensor |= (received_ns is None or not 0 <= monotonic()-received_ns/1e9 <= MAX_AGE_S)
                    if stamp is not None and not stale_sensor:
                        sensor_timestamp = stamp
                    pixels = None if stale_sensor else frame.bgr
                    if pixels is not None:
                        capture_count += 1
                        elapsed = monotonic() - capture_window
                        if elapsed >= 1:
                            measured_fps = capture_count / elapsed
                            capture_count = 0
                            capture_window = monotonic()
                except CameraError:
                    failed_camera = True
                    pixels = None
            else:
                scene = int(iteration - started)
                pixels = images[min(scene, len(images) - 1)] if images else demo_frame(min(index, 29))

            if failed_camera:
                vision, debug = pipeline.fault("camera_fault"), None
            else:
                vision, debug = pipeline.process(pixels, monotonic(), measured_fps)
            if stale_sensor:
                vision = replace(vision, tracking_state=TrackingState.LOST, reason="stale_frame")
            if tracker_generation != reset_generation:
                tracker_generation = reset_generation
                tracker.reset_motion()
                if serial_stop_reason is not None:
                    last_stop_reason = serial_stop_reason
            speed_telemetry_sample, speed_encoder_sample = telemetry_sample, encoder_sample
            path_now = monotonic()
            speed = None if simulation else encoder_speed(speed_telemetry_sample, speed_encoder_sample, path_now)
            path = tracker.update(vision, path_now, speed)
            now = monotonic()
            if unexpected_output:
                raise RuntimeError("MCU reported active output in locked mode")
            serial_state = service.state
            recovery_direction = None
            if (args.field_pivot_recovery and debug is not None
                    and (vision.tracking_state in (TrackingState.LOST, TrackingState.DEGRADED)
                         or path.geometry.path_state.value == "DEGRADED")):
                recovery_direction = pivot_recovery_direction(vision.scanline_results, debug.binary_clean,
                                                              calibration.width_at(vision.evaluation_y / (calibration.resolution[1] - 1)),
                                                              vision.reference_center_x,
                                                              degraded=vision.tracking_state == TrackingState.DEGRADED)
            marker_suspected = bool(marker_guard and marker_guard.marker_suspected(
                debug.binary_clean if debug is not None else None, calibration.width_at(.5),
                grayscale=debug.grayscale if debug is not None else None, scanlines=vision.scanline_results))
            # Capture immutable timestamp/value tuples before reading the clock.
            # Serial worker may publish a newer tuple during this iteration.
            frame_encoder_sample, frame_telemetry_sample = encoder_sample, telemetry_sample
            now = monotonic()
            if experimental is not None:
                marker_ready = False
                marker_speed = None
                marker_kick = None
                marker_event = None
                if marker_monitor is not None:
                    segment = experimental.segments[experimental.index]
                    eligible = segment.kind in ('APPROACH','STRAIGHT')
                    active = serial_state == SerialState.ARMED or (not field and serial_state == SerialState.LOCKED)
                    marker_frame = debug.original if (debug is not None and not failed_camera and not stale_sensor
                                                      and 0 <= now-vision.timestamp_monotonic <= .18) else None
                    marker_status = marker_monitor.update(vision.frame_id,marker_frame,frame_encoder_sample,
                                                          now,experimental.index,active,eligible,frame_timestamp=vision.timestamp_monotonic)
                    line_ready = (experimental.straight_observation(vision,path,now,marker_frame,calibration.width_at(.5))
                                  if eligible else None)
                    verified_target = (experimental.late_vision_curvature(vision,path,now,False,marker_frame,
                                                                         calibration.width_at(.5))[0]
                                       if eligible and line_ready is None else None)
                    verified_line = line_ready is not None or verified_target is not None
                    marker_ready = eligible and (marker_status['ready'] or verified_line)
                    marker_status['line_ready'] = verified_line
                    if marker_ready:
                        marker_status['ready'] = True
                    if eligible and (args.experimental_route == 'marker' or marker_status['pending']):
                        marker_speed = marker_config['approach_mps']
                        marker_kick = (marker_config['startup_pwm'],marker_config['startup_s'])
                    marker_event = marker_status.get('event')
                    if marker_event is not None and marker_event != marker_event_emitted:
                        emit(marker_event)
                        if marker_event.get('kind') == 'START':
                            emit({'event':'marker_start_continue','frame_id':vision.frame_id})
                        marker_event_emitted = marker_event
                decision = experimental.plan(vision,path,now,serial_state,encoder_sample=frame_encoder_sample,
                                             telemetry_sample=frame_telemetry_sample,marker_suspected=marker_suspected,
                                             frame=debug.original if debug is not None else None,
                                             expected_width=calibration.width_at(.5),
                                             marker_ready=marker_ready,marker_speed=marker_speed,marker_kick=marker_kick)
                if (marker_event is not None and marker_event['event'] == 'marker_observed'
                        and marker_event.get('kind') in ('STATION','END')
                        and (not decision.stop_reason or decision.stop_reason == 'experimental_route_complete')
                        and (serial_state == SerialState.ARMED or (not field and serial_state == SerialState.LOCKED))):
                    decision = experimental.stop('marker_stop')
                    experimental.status['marker_kind'] = marker_event['kind']
                elif args.experimental_route == 'marker' and decision.stop_reason == 'experimental_route_complete':
                    decision = experimental.stop('marker_not_found')
            else:
                decision = planner.plan(vision, path, now, SerialState.ARMED if recovery_dry_run else serial_state,
                                        recovery_direction=recovery_direction, encoder_sample=frame_encoder_sample,
                                        telemetry_sample=frame_telemetry_sample,
                                        marker_suspected=marker_suspected)
            recovery_handled = False
            recovery_reject_reason = None
            if active_recovery is not None:
                if recovery_dry_run or (serial_state == SerialState.ARMED and not service.recovery_active
                                        and not recovery_was_active and not recovery_attempted):
                    active_recovery.observe(vision, path, marker_suspected, now, decision.target_pwm, service.encoder)
                if recovery_dry_run:
                    direction, recovery_reject_reason = active_recovery.request_direction(
                        vision, decision, marker_suspected, now, encoder_sample, telemetry_sample, path=path, dry_run=True)
                    if direction is not None and not recovery_dry_reported:
                        emit({"event": "RECOVERY_DRY_RUN_TRIGGER", "direction": direction,
                              "last_valid_path": asdict(active_recovery.last)})
                        recovery_dry_reported = True
                    elif decision.state == "FOLLOW_LINE":
                        recovery_dry_reported = False
                elif service.recovery_active:
                    recovery_was_active = True
                    if failed_camera or stale_sensor or marker_suspected or not 0 <= now - vision.timestamp_monotonic <= MAX_AGE_S:
                        service.stop("recovery_marker" if marker_suspected else "recovery_vision_unavailable")
                    else:
                        recovery_stage = service.recovery_status.get("st")
                        tracking_decision = decision if recovery_stage in ("RECOVERY_FORWARD", "RECOVERY_ALIGN") else None
                        code, steer = active_recovery.vision_code(
                            vision, path, marker_suspected, expected_direction=int(service.recovery_status.get("dir", 0)),
                            tracking_decision=tracking_decision)
                        permit.fresh_until = vision.timestamp_monotonic + MAX_AGE_S
                        service.publish_recovery_vision(vision.frame_id, vision.timestamp_monotonic, now, code, steer)
                        decision = AutonomousDecision("MCU_RECOVERY")
                        recovery_handled = True
                elif recovery_was_active and service.recovery_status.get("st") == "RECOVERY_COMPLETE" and serial_state == SerialState.ARMED:
                    recovery_was_active = False
                    tracker.reset_motion()
                    telemetry_sample = encoder_sample = None
                    planner = AutonomousController(tracker.pursuit.cruise_mps,
                                                   min_confidence=tracker.estimator.config.min_confidence,
                                                   field=True, field_degraded_grace=args.field_degraded_grace)
                    permit.fresh_until = vision.timestamp_monotonic + MAX_AGE_S
                    decision = AutonomousDecision("RECOVERY_COMPLETE")
                    recovery_handled = True
                    active_recovery.clear()
                elif (not recovery_attempted and serial_state == SerialState.ARMED and field_armed_at is not None
                      and permit.enabled.is_set() and (decision.target_pwm == (0, 0) or decision.state == "DEGRADED")):
                    direction, recovery_reject_reason = active_recovery.request_direction(
                        vision, decision, marker_suspected, now, encoder_sample, telemetry_sample, path=path)
                    if direction is not None:
                        permit.fresh_until = vision.timestamp_monotonic + MAX_AGE_S
                        if service.request_recovery(vision.frame_id, direction, vision.frame_id, vision.timestamp_monotonic, now):
                            recovery_attempted = recovery_was_active = recovery_handled = True
                            trigger_reason = decision.stop_reason or "supported_degraded_curve"
                            decision = AutonomousDecision("RECOVERY_REQUESTED")
                            emit({"event": "RECOVERY_TRIGGERED", "rid": vision.frame_id, "direction": direction,
                                  "reason": trigger_reason,
                                  "last_valid_path": asdict(active_recovery.last), "vision_state": vision.tracking_state.value,
                                  "encoder": service.encoder, "pwm": [service.telemetry.get("left_pwm"), service.telemetry.get("right_pwm")]})
                    if not recovery_handled and decision.target_pwm == (0, 0):
                        emit({"event": "RECOVERY_REJECTED", "reason": recovery_reject_reason or "SERIAL_REFUSED"})
            field_stopping = field_armed_at is not None and (
                field_serial_stop.is_set()
                or serial_state in (SerialState.FAULT, SerialState.DISCONNECTED)
                or (serial_state == SerialState.ARMED and decision.target_pwm == (0, 0) and not recovery_handled))
            field_stop_reason = None
            if field_stopping:
                if field_serial_stop.is_set() or serial_state != SerialState.ARMED:
                    fault = service.telemetry.get("fault")
                    field_stop_reason = fault if fault and fault != "NONE" else serial_stop_reason
                else:
                    field_stop_reason = decision.stop_reason or "zero_pwm"
                    service.stop(field_stop_reason)
                permit.finished.set()
                permit.enabled.clear()
                permit.fresh_until = 0.0
            if decision.stop_reason and (serial_state == SerialState.ARMED or not motion_enabled):
                last_stop_reason = decision.stop_reason
            if decision.target_pwm == (0, 0) and experimental is None:
                tracker.reset_motion()
            if motion_enabled and not field_stopping and not recovery_handled:
                if decision.target_pwm == (0, 0):
                    permit.fresh_until = 0.0
                    if permit.enabled.is_set() or serial_state == SerialState.ARMED:
                        permit.enabled.clear()
                        service.stop(decision.stop_reason or "zero_pwm")
                else:
                    control_timestamp = now if experimental is not None else path.command.timestamp
                    permit.fresh_until = (decision.motion_valid_until if decision.motion_valid_until is not None
                                          else control_timestamp + MAX_AGE_S)
                    if serial_state == SerialState.ARMED:
                        accepted = service.publish_pwm(vision.frame_id, control_timestamp, decision.target_pwm, now,
                                                       valid_until=decision.motion_valid_until)
                        if experimental is not None and not accepted:
                            experimental.stop('lease_refresh_rejected',hardware=True)
                            service.stop('lease_refresh_rejected')
            if simulation:
                if arm_pending and simulation.arm(decision):
                    arm_pending = False
                simulation.apply(decision, vision.frame_id, now)
            telemetry, encoder = service.telemetry, service.encoder
            if args.usb_field_trial or experimental is not None:
                telemetry = frame_telemetry_sample[1] if frame_telemetry_sample is not None else {}
                encoder = frame_encoder_sample[1] if frame_encoder_sample is not None else {}
            point = path.lookahead
            mm_per_pulse = pi * recovery_config.wheel_diameter_mm / recovery_config.pulses_per_turn
            recovery_deltas = service.recovery_status
            reverse_estimate = int(recovery_deltas["rev"]) * mm_per_pulse if "rev" in recovery_deltas else None
            rotate_estimate = degrees(int(recovery_deltas["rot"]) * mm_per_pulse / recovery_config.wheelbase_mm) if "rot" in recovery_deltas else None
            forward_estimate = int(recovery_deltas["fwd"]) * mm_per_pulse if "fwd" in recovery_deltas else None
            status = {
                "mode": args.mode,
                "state": "camera_fault" if failed_camera else "streaming",
                "frame_id": vision.frame_id, "vision_state": vision.tracking_state.value,
                "vision_confidence": vision.confidence,
                "path_state": path.geometry.path_state.value,
                "camera_calibration": calibration.mount_id,
                "camera_device": getattr(camera, "active_device", None),
                "camera_resolution": vision.resolution,
                "camera_fps": vision.fps,
                "camera_negotiated_fps": getattr(camera, "actual_fps", None),
                "line_center_pixel": [vision.center_x, vision.evaluation_y] if vision.center_x is not None else None,
                "line_center_camera_m": tracker.estimator.transform.to_camera(vision.center_x, vision.evaluation_y)
                    if vision.center_x is not None and usb else None,
                "camera_origin_m": USB_CAMERA_ORIGIN if usb else None,
                "wheel_axle_camera_m": (0., -calibration.forward_mount_mm / 1000) if usb else None,
                "lateral_error_axle_m": next((float(np.polynomial.Polynomial(path.geometry.polynomial_coefficients)(0))
                    for low, high in path.geometry.support_intervals if low <= 0 <= high), None)
                    if usb and path.geometry.polynomial_coefficients else None,
                "steering_angular_rps": path.command.target_angular_velocity if path.command.valid else None,
                "wheel_target_mps": [path.command.target_left_wheel_velocity, path.command.target_right_wheel_velocity],
                "encoder_speed_abs_mps": [telemetry.get("left_measured_abs_mps"), telemetry.get("right_measured_abs_mps")],
                "normal_path_refit": args.normal_path_refit,
                "normal_path_refit_used": path.geometry.normal_refit_used,
                "partial_path_rows": path.geometry.partial_observation_rows,
                "heading_rad": path.geometry.heading_error_rad,
                "curvature_per_m": path.command.target_curvature,
                "path_curvature_per_m": path.geometry.curvature_estimate,
                "command_curvature_per_m": path.command.target_curvature,
                "lookahead_target_m": tracker.lookahead.base_distance,
                "lookahead": [point.right, point.forward] if point else None,
                "target_pwm": decision.target_pwm,
                "raw_pwm": decision.raw_pwm,
                "pwm_mapping_mode": decision.pwm_mapping_mode,
                "pwm_mapping_scale": decision.pwm_mapping_scale,
                "field_trial_encoder_gate": planner.field_trial_encoder_gate.debug() if planner.field_trial_encoder_gate else None,
                "field_degraded_grace": args.field_degraded_grace or args.usb_field_trial,
                "usb_field_trial": args.usb_field_trial,
                "field_degraded_frame_allowed": decision.state in (
                    "DEGRADED", "FORWARD_DEGRADED_CORNER", "FORWARD_CORNER_CONFIRMING")
                                                and decision.motion_valid_until is not None,
                "field_forward_corner": planner.forward_corner_debug,
                "field_recovery_short_lease": decision.state == "FOLLOW_LINE" and decision.motion_valid_until is not None,
                "field_pivot_recovery": decision.state == "PIVOT_RECOVERY",
                "pivot_evidence_direction": recovery_direction,
                "motor_control_owner": ("RECOVERY_REQUESTED" if service.recovery_active and service.recovery_status.get("st") == "REQUESTED"
                                        else "RECOVERY_CONTROLLER" if service.recovery_active
                                        else "AUTONOMOUS_TRACKING" if motion_enabled and serial_state == SerialState.ARMED else "LOCKED"),
                "recovery_state": service.recovery_status.get("st"),
                "recovery_attempt": service.recovery_status.get("at"),
                "recovery_elapsed_ms": service.recovery_status.get("ms"),
                "recovery_reverse_pulses": service.recovery_status.get("rev"),
                "recovery_rotate_pulses": service.recovery_status.get("rot"),
                "recovery_forward_pulses": service.recovery_status.get("fwd"),
                "recovery_reverse_mm_estimate": reverse_estimate,
                "recovery_rotate_deg_estimate": rotate_estimate,
                "recovery_forward_mm_estimate": forward_estimate,
                "recovery_direction": service.recovery_status.get("dir"),
                "recovery_failure_reason": service.recovery_status.get("why") or recovery_reject_reason,
                "last_valid_path": asdict(active_recovery.last) if active_recovery and active_recovery.last else None,
                "marker_suspected": marker_suspected,
                "marker_status": marker_status,
                "frame_age_ms": round((now - path.command.timestamp) * 1000, 2),
                "applied_pwm": (simulation.applied_pwm if simulation else
                                [telemetry.get("left_pwm"), telemetry.get("right_pwm")]),
                "encoder_counts": [encoder.get("left_count"), encoder.get("right_count")],
                "encoder_sample_age_ms": (round((now - frame_encoder_sample[0]) * 1000, 2)
                                          if frame_encoder_sample is not None else None),
                "encoder_sample_valid": ([frame_encoder_sample[1].get("left_valid"),
                                           frame_encoder_sample[1].get("right_valid")]
                                          if frame_encoder_sample is not None else None),
                "encoder_sample_counts": ([frame_encoder_sample[1].get("left_count"),
                                            frame_encoder_sample[1].get("right_count")]
                                           if frame_encoder_sample is not None else None),
                "safety_state": ("MOCK_ARMED" if simulation and simulation.armed else
                                 serial_state.value if motion_enabled and serial_state in (SerialState.ARMED, SerialState.FAULT)
                                 else "LOCKED"),
                "planner_state": decision.state, "stop_reason": decision.stop_reason,
                "field_stop_triggered": field_stopping,
                "last_stop_reason": last_stop_reason,
                "lookahead_debug": asdict(path.lookahead_debug),
                "serial_state": serial_state.value, **link_events,
                "lease_ms": (max(0, round((simulation.deadline - now) * 1000)) if simulation and
                             simulation.deadline is not None else telemetry.get("lease_remaining_ms")),
                "mock_seq": simulation.sequence if simulation else None,
                "fault": (simulation.fault if simulation and simulation.fault else telemetry.get("fault")),
            }
            if experimental is not None:
                status.update(experimental.status)
                status['stop_reason'] = decision.stop_reason or status.get('stop_reason')
                remaining = telemetry.get('lease_remaining_ms')
                status.update(path_confidence=path.geometry.geometry_confidence,
                              vision_reason=vision.reason, path_reason=path.geometry.reason,
                              motion_stop_reason=path.command.stop_reason,
                              lease_age_ms=(max(0,200-remaining) if remaining is not None and telemetry.get('armed') else None))
                if field_stopping and not status.get('stop_module'):
                    status.update(stop_module='serial_or_mcu',hardware_fault_reason=field_stop_reason)
            key = (status["vision_state"], status["path_state"], status["planner_state"], status["safety_state"],
                   status["serial_state"], status["stop_reason"], status["last_stop_reason"],
                   status["fault"], status.get("operator_reply"),
                   status.get("field_degraded_pwm_tx"),
                   status["field_forward_corner"]["state"], status["field_forward_corner"]["direction"],
                   status["field_forward_corner"]["reject_reason"],
                   status["normal_path_refit_used"],
                   path.lookahead_debug.reject_reason, status.get('soft_fault_reason'),
                   status.get('arc_fallback_state'), status.get('corner_id'))
            if now >= next_log or key != previous_key:
                emit(status)
                previous_key = key
                next_log = now + 1
            if preview and (now >= next_preview or failed_camera):
                preview.submit(status, debug, vision, path)
                next_preview = now + .2
            if recorder:
                recorder.observe(status, vision, debug, path)
            if field_stopping:
                field_stop = (field_stop_reason, status, now)
                break
            if failed_camera and not usb:
                raise CameraError("Phase 6 image capture failed")
            if failed_camera and usb:
                sleep(.01 if experimental is not None else .1)
            index += 1
            if camera is None:
                sleep(max(0, period - (monotonic() - iteration)))
        if field_armed_at is not None:
            if field_stop is None:
                permit.finished.set()
                permit.enabled.clear()
                service.stop("session_timeout")
                field_stop = ("session_timeout", None, monotonic())
            reason, stop_frame, stopped_at = field_stop
            wait_started = monotonic()
            deadline = wait_started + STOP_CONFIRM_TIMEOUT_S
            zero_confirmed = False
            while monotonic() < deadline:
                sample = telemetry_sample
                if sample is not None:
                    stamp, telemetry = sample
                    zero_confirmed = (stamp >= wait_started and not telemetry["armed"]
                                      and telemetry["left_pwm"] == telemetry["right_pwm"] == 0)
                if field_stop_done.is_set() and zero_confirmed:
                    break
                sleep(.01)
            confirmed = field_stop_done.is_set()
            telemetry = service.telemetry
            fault = telemetry.get("fault")
            reason = reason or (fault if fault and fault != "NONE" else serial_stop_reason) or "serial_stop"
            if reason == 'marker_stop' and confirmed and zero_confirmed:
                # Collect encoder pulses from mechanical rundown after output is disabled.
                settle_until = monotonic()+.5
                while monotonic() < settle_until:
                    sleep(.02)
            final_encoder = [service.encoder.get('left_count'),service.encoder.get('right_count')]
            marker_stop_result = None
            if reason == 'marker_stop' and marker_status is not None:
                event = marker_status.get('event')
                if (event and confirmed and zero_confirmed and encoder_sample is not None
                        and 0 <= monotonic()-encoder_sample[0] <= .35
                        and all(type(v) is int for v in final_encoder)):
                    delta = [a-b for a,b in zip(final_encoder,event['encoder_counts'])]
                    if min(delta) >= 0:
                        error_m = sum(delta)*experimental.mpp/2-event['last_bar_relative_m']
                        marker_stop_result = dict(event,final_encoder_counts=final_encoder,
                                                  estimated_stop_error_m=error_m,
                                                  within_tolerance=abs(error_m)<=marker_config['stop_tolerance_m'])
                        emit({"event":"marker_stop_result","result":marker_stop_result})
            stop_encoder = (stop_frame or {}).get('encoder_sample_counts')
            post_stop_delta = ([a-b for a,b in zip(final_encoder,stop_encoder)]
                               if stop_encoder and all(type(v) is int for v in final_encoder+list(stop_encoder)) else None)
            emit({"event": "field_run_stopped", "mode": args.mode, "reason": reason,
                  "seconds_since_arm": round(max(0.0, stopped_at - field_armed_at), 3),
                  "fault": fault, "stop_done": confirmed, "pwm_zero_confirmed": zero_confirmed,
                  "serial_state": service.state.value,
                  "applied_pwm": [telemetry.get("left_pwm"), telemetry.get("right_pwm")],
                  **({"stop_module": "session_manager" if reason == "session_timeout" else
                       (stop_frame or {}).get('stop_module') or 'serial_or_mcu',
                       "soft_fault_reason": (stop_frame or {}).get('soft_fault_reason'),
                       "hardware_fault_reason": (stop_frame or {}).get('hardware_fault_reason'),
                       "final_encoder_counts":final_encoder,"post_stop_encoder_delta":post_stop_delta}
                     if experimental is not None else {}),
                  "marker_stop_result": marker_stop_result, "stop_frame": stop_frame})
            return 0 if confirmed and zero_confirmed and reason in ("FIELD_LIMIT", "session_timeout", "operator", "experimental_route_complete", "marker_stop") else 1
    if unexpected_output:
        raise RuntimeError("MCU reported active output in locked mode")
    if args.mode in (DRY_RUN, LIFTED, FIELD) and (not telemetry_samples or link_events["serial_disconnects"]):
        raise RuntimeError(f"Serial validation failed: telemetry_samples={telemetry_samples}, "
                           f"serial_disconnects={link_events['serial_disconnects']}")
    emit({"event": "run_complete", "mode": args.mode, "serial_state": service.state.value,
          "telemetry_samples": telemetry_samples, **link_events})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=(MOCK, DRY_RUN, LIFTED, FIELD), default=MOCK)
    parser.add_argument("--seconds", type=float, default=30)
    parser.add_argument("--serial-port")
    parser.add_argument("--camera-height", choices=("200mm", "230mm"),
                        help="Explicit legacy CSI calibration for historical replay")
    parser.add_argument("--usb-profile", type=Path, help="USB webcam profile (default for live camera)")
    parser.add_argument("--camera-device", help="USB V4L2 stable device path")
    parser.add_argument("--pwm-preview", action="store_true", help="Preview ratio-preserving PWM only in locked USB dry-run")
    parser.add_argument("--usb-field-trial", action="store_true", help="Explicit operator-armed, bounded forward USB trial")
    parser.add_argument("--experimental-corner", action="store_true", help="Explicit SVG/encoder corner experiment")
    parser.add_argument("--experimental-config", type=Path, default=ROOT / 'edge/config/experimental_corner.json')
    parser.add_argument("--experimental-route", choices=('corner1','corner2','both','marker'), default='corner1')
    parser.add_argument("--experimental-approach-mm",type=int,default=0,
                        help="Measured axle-to-tangent distance along the preceding straight")
    parser.add_argument("--experimental-wheel-map", type=Path, help="Measured loaded independent wheel curves")
    parser.add_argument("--marker-stop", action="store_true", help="Explicit camera marker STOP trial within experimental route")
    parser.add_argument("--wheel-map", type=Path, help="Measured left/right PWM-speed curves for preview")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--web-port", type=int, default=8081)
    parser.add_argument("--no-web", action="store_true")
    parser.add_argument("--image", type=Path, action="append", default=[])
    parser.add_argument("--lookahead-m", type=float, help="Test a fixed lookahead in mock or locked dry-run")
    parser.add_argument("--lookahead-mode", choices=("fixed", "adaptive"))
    parser.add_argument("--capture-lookahead-loss", type=Path, metavar="NEW_DIRECTORY")
    parser.add_argument("--field-degraded-grace", action="store_true",
                        help="Allow a bounded episode of supported DEGRADED frames in FIELD")
    parser.add_argument("--field-forward-corner", action="store_true",
                        help="Allow a bounded, encoder-monitored forward-only corner episode in FIELD")
    parser.add_argument("--field-pivot-recovery", action="store_true",
                        help="Opt in to one bounded, observed pivot recovery per FIELD arm")
    parser.add_argument("--active-recovery", action="store_true",
                        help="Opt in to MCU-owned reverse/rotate recovery (DRY_RUN only observes)")
    parser.add_argument("--normal-path-refit", action="store_true",
                        help="Prefer a contiguous normal-only ground fit around the reference row")
    parser.add_argument("--arm-mock", action="store_true", help="Arm the simulated PWM output once")
    args = parser.parse_args(argv)
    if args.experimental_corner and (args.mode not in (FIELD,DRY_RUN) or not args.usb_profile or args.camera_height
                                     or args.usb_field_trial or args.pwm_preview or args.field_forward_corner
                                     or args.field_pivot_recovery or args.active_recovery or args.field_degraded_grace):
        parser.error("Experimental corner requires measured USB FIELD/DRY_RUN and excludes other motor modes")
    if args.marker_stop and not args.experimental_corner:
        parser.error('--marker-stop requires --experimental-corner')
    if args.experimental_route == 'marker' and not args.marker_stop:
        parser.error('Marker-only route requires --marker-stop')
    if args.experimental_corner and args.mode == FIELD and not args.experimental_wheel_map:
        parser.error("Experimental FIELD requires --experimental-wheel-map with measured loaded curves")
    if args.experimental_wheel_map and not args.experimental_corner:
        parser.error("--experimental-wheel-map requires --experimental-corner")
    if args.experimental_approach_mm and not args.experimental_corner:
        parser.error("--experimental-approach-mm requires --experimental-corner")
    if args.usb_field_trial and (args.mode != FIELD or args.camera_height or not args.usb_profile or args.pwm_preview
                                 or args.field_forward_corner or args.field_pivot_recovery or args.active_recovery):
        parser.error("--usb-field-trial requires FIELD, measured --usb-profile, and excludes recovery")
    if args.pwm_preview and (args.mode != DRY_RUN or args.camera_height or args.active_recovery
                             or args.field_forward_corner or args.field_pivot_recovery or args.field_degraded_grace):
        parser.error("--pwm-preview is restricted to locked USB dry-run without recovery")
    if args.wheel_map and not args.pwm_preview:
        parser.error("--wheel-map requires --pwm-preview")
    if args.usb_profile and args.camera_height:
        parser.error("USB profile and legacy CSI height are mutually exclusive")
    if args.mode in (LIFTED, FIELD) and (args.camera_height is None or args.usb_profile) and not (args.usb_field_trial or args.experimental_corner):
        parser.error("USB migration is currently restricted to AUTONOMOUS_DRY_RUN pending hardware calibration and steering validation")
    if args.field_degraded_grace and args.mode != FIELD:
        parser.error("--field-degraded-grace requires AUTONOMOUS_FIELD")
    if args.field_forward_corner and args.mode not in (FIELD, DRY_RUN):
        parser.error("--field-forward-corner requires AUTONOMOUS_FIELD or AUTONOMOUS_DRY_RUN")
    if args.field_forward_corner and (args.field_degraded_grace or args.field_pivot_recovery or args.active_recovery):
        parser.error("--field-forward-corner excludes degraded-grace, pivot, and active recovery modes")
    if args.field_pivot_recovery and (args.mode != FIELD or not args.field_degraded_grace):
        parser.error("--field-pivot-recovery requires AUTONOMOUS_FIELD and --field-degraded-grace")
    if args.active_recovery and (args.mode not in (FIELD, DRY_RUN) or args.field_pivot_recovery):
        parser.error("--active-recovery requires FIELD or DRY_RUN and excludes legacy pivot")
    if (args.lookahead_m is not None or args.lookahead_mode is not None) and args.mode not in (MOCK, DRY_RUN):
        parser.error("Lookahead overrides require AUTONOMOUS_MOCK or AUTONOMOUS_DRY_RUN")
    if args.lookahead_m is not None and args.lookahead_mode == "adaptive":
        parser.error("--lookahead-m sets a fixed radius")
    if args.mode in (LIFTED, FIELD) and not sys.stdin.isatty():
        parser.error(f"{args.mode} requires an interactive operator console")
    if args.mode != MOCK and (args.image or args.arm_mock):
        parser.error("--image and --arm-mock require AUTONOMOUS_MOCK")
    if args.mode == MOCK and args.serial_port:
        parser.error("AUTONOMOUS_MOCK uses an in-memory transport")
    if not isfinite(args.seconds) or not 0 < args.seconds <= 3600 or not 1 <= args.web_port <= 65535:
        parser.error("Invalid run time or web port")
    try:
        return run(args) or 0
    except KeyboardInterrupt:
        return 130
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        emit({"event": "run_failed", "mode": args.mode, "reason": str(error)})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
