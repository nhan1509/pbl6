import unittest
from dataclasses import replace
from itertools import count
from types import SimpleNamespace

from pbl6_edge.communication.frame import Frame, decode, encode
from pbl6_edge.communication.motion_mock import MotionMock
from pbl6_edge.ptz.jsonl import PTZChannel
from pbl6_edge.communication.serial_service import SerialMode, SerialService, SerialState

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


class Permit:
    allowed = True

    def permits_motion(self):
        return self.allowed


def output(frame_id, timestamp, valid=True, state="FOLLOW", space="GROUND_SPACE"):
    return SimpleNamespace(geometry=SimpleNamespace(coordinate_space=space),
                           command=SimpleNamespace(frame_id=frame_id, timestamp=timestamp, valid=valid,
                                                   command_state=SimpleNamespace(value=state), stop_reason=state,
                                                   target_left_wheel_velocity=.07, target_right_wheel_velocity=.09))


class SerialServiceTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.peer = MotionMock(self.clock)
        self.permit = Permit()
        self.sessions = count(1)
        self.entries = []
        self.service = self.new_service()

    def new_service(self, mode=SerialMode.SERIAL_MOCK):
        return SerialService(self.peer, self.permit, mode,
                             logger=self.entries.append, session_factory=lambda: f"{next(self.sessions):016x}")

    def test_experimental_profile_is_matched_explicitly(self):
        for firmware, requested in ((False,False),(False,True),(True,False),(True,True)):
            with self.subTest(firmware=firmware,requested=requested):
                self.clock.now = 0
                self.peer = MotionMock(self.clock,pwm_field=True,experimental_field=firmware)
                self.service = SerialService(self.peer,self.permit,SerialMode.PWM_FIELD,
                                             experimental_field=requested)
                self.step(0)
                self.assertEqual(self.service.state,SerialState.LOCKED)
                self.assertEqual(self.service.pwm_capable,firmware==requested)
                self.assertEqual(self.service.arm('FIELD'),firmware==requested)

    def step(self, when):
        self.clock.now = when
        self.service.step(when)

    def test_mission_profile_matches_only_explicit_selection(self):
        for peer_mission, requested in ((True,True),(True,False),(False,True),(False,False)):
            self.clock.now = 0
            self.peer = MotionMock(self.clock,pwm_field=True,experimental_field=True,mission_field=peer_mission)
            self.service = SerialService(self.peer,self.permit,SerialMode.PWM_FIELD,
                                         experimental_field=not requested,mission_field=requested)
            self.step(0)
            self.assertEqual(self.service.pwm_capable,peer_mission==requested)
            self.assertEqual(self.service.arm('FIELD'),peer_mission==requested)

    def arm(self):
        self.step(0)
        self.assertEqual(self.service.state, SerialState.LOCKED)
        self.assertTrue(self.service.arm("LIFTED"))
        self.step(.01)
        self.step(.02)
        self.assertEqual(self.service.state, SerialState.ARMED)

    def move(self):
        self.arm()
        self.assertTrue(self.service.publish(output(1, .03), .03))
        self.step(.08)
        self.step(.09)
        self.assertEqual(self.peer.targets, (70, 90))

    def test_optional_ptz_channel_shares_port_and_respects_read_only_mode(self):
        ch = PTZChannel()
        self.service = SerialService(self.peer, self.permit, SerialMode.SERIAL_CONNECTED_SAFE, ptz_channel=ch)
        vehicle_send = self.peer.send
        lines = []
        self.peer.send = lambda b: lines.append(b) if b.startswith(b"{") else vehicle_send(b)
        self.step(0)
        ch.submit("PTZ_1", 1, "PTZ_HOME", {}, 0)
        self.step(.01)
        self.assertEqual(lines, [])
        ch.submit("PTZ_2", 2, "PTZ_STATUS", {}, .02)
        self.step(.02)
        self.assertIn(b"PTZ_STATUS", lines[0])
        self.peer.inbox.append(b'{"v":1,"command_id":"PTZ_2","status":"EXECUTED","error":"NONE",'
                               b'"ptz_state":"UNHOMED","verified_physical":false}\n')
        self.service.request_status()
        self.step(.03)
        self.step(.04)
        self.assertEqual(ch.poll()["command_id"], "PTZ_2")
        self.assertEqual(self.service.telemetry["left_pwm"], 0)
        self.assertEqual(self.service.state, SerialState.LOCKED)

    def test_read_only_mode_blocks_arm_even_with_permissive_peer(self):
        self.service = self.new_service(SerialMode.SERIAL_CONNECTED_SAFE)
        self.step(0)
        self.assertFalse(self.service.arm("LIFTED"))
        self.assertFalse(self.service.publish(output(1, 0), 0))
        self.service.request_status()
        self.step(.05)
        self.step(.06)
        self.assertEqual(self.service.telemetry["left_pwm"], 0)
        self.assertFalse(any(f.name in ("ARM", "SET_WHEEL_SPEED") for f in self.peer.commands))

    def test_pwm_lifted_requires_capability_and_explicit_arm_again_after_stop(self):
        self.service = self.new_service(SerialMode.PWM_LIFTED)
        self.step(0)
        self.assertFalse(self.service.arm("LIFTED"))
        self.peer = MotionMock(self.clock, bench=False, calibrated=False, pwm_capable=True)
        self.service = self.new_service(SerialMode.PWM_LIFTED)
        self.step(.01)
        self.assertTrue(self.service.arm("LIFTED"))
        self.step(.02)
        self.step(.03)
        self.assertEqual(self.peer.commands[-1].name, "ARM_PWM")
        self.assertTrue(self.service.publish_pwm(1, .05, (200, 0), .05))
        self.step(.09)
        self.assertEqual(self.peer.pwm, (200, 0))
        self.service.stop("line_lost")
        self.step(.10)
        self.assertEqual(self.peer.pwm, (0, 0))
        self.assertFalse(self.service.publish_pwm(2, .11, (140, 150), .11))
        self.assertEqual(self.service.last_motion_rejection, 'line_lost')
        self.assertFalse(self.peer.armed)
        self.assertFalse(any(frame.name == "SET_WHEEL_SPEED" for frame in self.peer.commands))

    def test_pwm_lifted_invalid_duty_stops(self):
        self.peer = MotionMock(self.clock, bench=False, calibrated=False, pwm_capable=True)
        self.service = self.new_service(SerialMode.PWM_LIFTED)
        self.arm()
        self.assertFalse(self.service.publish_pwm(1, .04, (201, 0), .04))
        self.assertEqual(self.service.last_motion_rejection, 'invalid_pwm_duty')
        self.step(.05)
        self.assertFalse(self.peer.armed)
        self.assertEqual(self.peer.pwm, (0, 0))

    def test_pwm_expired_frame_reports_precise_rejection_and_stops(self):
        self.peer = MotionMock(self.clock, pwm_capable=True)
        self.service = self.new_service(SerialMode.PWM_LIFTED)
        self.arm()
        self.assertFalse(self.service.publish_pwm(1, .01, (190,190), .20))
        self.assertEqual(self.service.last_motion_rejection,'stale_pwm_frame')
        self.step(.21)
        self.assertFalse(self.peer.armed)

    def test_field_degraded_pwm_uses_remaining_short_lease_and_recovers_promptly(self):
        self.peer = MotionMock(self.clock, bench=False, calibrated=False, pwm_field=True)
        self.service = self.new_service(SerialMode.PWM_FIELD)
        self.step(0)
        self.assertTrue(self.service.arm("FIELD"))
        self.step(.01)
        self.step(.02)
        self.assertTrue(self.service.publish_pwm(1, .06, (190, 190), .06))
        self.step(.08)
        self.assertEqual(self.peer.commands[-1].payload["lease_ms"], "200")
        self.assertTrue(self.service.publish_pwm(2, .09, (150, 255), .10, valid_until=.16))
        self.step(.105)
        sent = self.peer.commands[-1]
        self.assertEqual(sent.name, "SET_WHEEL_PWM")
        self.assertLessEqual(int(sent.payload["lease_ms"]), 55)
        self.assertGreater(int(sent.payload["lease_ms"]), 0)
        self.assertEqual(self.entries[-1]["field_degraded_pwm_tx"],
                         {"frame_id": 2, "pwm": (150, 255), "lease_ms": int(sent.payload["lease_ms"])})
        self.assertTrue(self.service.publish_pwm(3, .11, (190, 190), .115))
        self.step(.115)
        self.assertEqual(self.peer.commands[-1].payload["lease_ms"], "200")
        self.assertEqual(self.peer.pwm, (190, 190))

    def test_field_signed_pwm_requires_opt_in_and_short_lease(self):
        for opt_in, duty, deadline, accepted in (
            (False, (-180, 180), .12, False),
            (True, (-181, 180), .12, False),
            (True, (-170, -180), .12, False),
            (True, (-180, 180), .25, False),
            (True, (-180, 180), .11, True),
        ):
            with self.subTest(duty=duty, opt_in=opt_in, deadline=deadline):
                self.peer = MotionMock(self.clock, bench=False, calibrated=False, pwm_field=True)
                self.service = SerialService(self.peer, self.permit, SerialMode.PWM_FIELD, allow_pivot=opt_in)
                self.step(0)
                self.assertTrue(self.service.arm("FIELD"))
                self.step(.01)
                self.step(.02)
                self.assertEqual(self.service.publish_pwm(1, .04, duty, .04, valid_until=deadline), accepted)
                self.step(.08)
                if accepted:
                    self.assertEqual(self.peer.pwm, duty)
                    self.assertLessEqual(int(self.peer.commands[-1].payload["lease_ms"]), 100)
                    self.service.stop("test")
                    self.step(.09)
                self.assertEqual(self.peer.pwm, (0, 0))

    def test_manual_field_pwm_requires_capability_and_bounded_signed_commands(self):
        self.peer = MotionMock(self.clock, bench=False, calibrated=False, pwm_field=True, manual_pwm=True)
        self.service = SerialService(self.peer, self.permit, SerialMode.PWM_FIELD, require_manual_pwm=True)
        self.step(0)
        self.assertTrue(self.service.manual_pwm_capable)
        self.assertTrue(self.service.arm("FIELD"))
        self.step(.01)
        self.step(.02)
        self.assertTrue(self.service.publish_manual_pwm(1, .03, (-150, 220), .03, valid_until=.18))
        self.step(.04)
        self.assertEqual(self.peer.commands[-1].name, "SET_MANUAL_PWM")
        self.assertEqual(self.peer.pwm, (-150, 220))
        self.assertLessEqual(int(self.peer.commands[-1].payload["lease_ms"]), 140)
        self.assertTrue(self.service.publish_manual_pwm(2, .05, (0, 0), .05, valid_until=.18))
        self.step(.06)
        self.assertEqual(self.peer.pwm, (0, 0))
        self.assertEqual(self.service.state, SerialState.ARMED)
        self.assertTrue(self.service.publish_manual_pwm(3, .07, (170, 170), .07, valid_until=.18))
        self.step(.08)
        self.assertEqual(self.peer.pwm, (170, 170))
        self.assertFalse(self.service.publish_manual_pwm(4, .09, (-181, 190), .09, valid_until=.18))

        self.peer = MotionMock(self.clock, bench=False, calibrated=False, pwm_field=True, manual_pwm=False)
        self.service = SerialService(self.peer, self.permit, SerialMode.PWM_FIELD, require_manual_pwm=True)
        self.step(.06)
        self.assertFalse(self.service.manual_pwm_capable)
        self.assertFalse(self.service.arm("FIELD"))

    def test_mcu_recovery_owns_motion_until_fresh_completion_and_stop(self):
        self.peer = MotionMock(self.clock, bench=False, calibrated=False, pwm_field=True)
        self.service = SerialService(self.peer, self.permit, SerialMode.PWM_FIELD, allow_recovery=True)
        self.step(0)
        self.assertTrue(self.service.arm("FIELD"))
        self.step(.01); self.step(.02)
        self.assertTrue(self.service.publish_pwm(1, .03, (190, 190), .03))
        self.step(.07); self.step(.08)
        self.assertTrue(self.service.request_recovery(2, 1, 2, .08, .08))
        self.step(.09); self.step(.10)
        self.assertTrue(self.service.recovery_active)
        self.assertFalse(self.service.publish_pwm(3, .10, (190, 190), .10))
        for frame in range(3, 8):
            now = .11 + (frame - 3) * .04
            self.assertTrue(self.service.publish_recovery_vision(frame, now, now, 2, 0))
            self.step(now); self.step(now + .01); self.step(now + .02)
        self.assertFalse(self.service.recovery_active)
        self.assertEqual(self.service.recovery_status["st"], "RECOVERY_COMPLETE")
        self.assertTrue(self.service.publish_pwm(8, .30, (180, 190), .30))
        self.step(.31); self.step(.32)
        self.service.stop("test_stop")
        self.step(.33)
        self.assertEqual(self.peer.pwm, (0, 0))

    def test_pwm_lifted_rejects_old_or_mismatched_firmware(self):
        class OtherFirmware(MotionMock):
            def _dispatch(self, frame):
                error, reply = super()._dispatch(frame)
                if frame.name == "HELLO":
                    reply.update(ol=self.version, pwm_max="170")
                return error, reply

        for version in ("1", "2"):
            self.peer = OtherFirmware(self.clock, bench=False, calibrated=False, pwm_capable=True)
            self.peer.version = version
            self.service = self.new_service(SerialMode.PWM_LIFTED)
            self.step(0)
            self.assertEqual(self.service.state, SerialState.LOCKED)
            self.assertFalse(self.service.arm("LIFTED"))
            self.assertFalse(any(frame.name == "ARM_PWM" for frame in self.peer.commands))

    def test_field_requires_matching_firmware_and_stops_at_mcu_limit(self):
        self.peer = MotionMock(self.clock, bench=False, calibrated=False, pwm_capable=True)
        self.service = self.new_service(SerialMode.PWM_FIELD)
        self.step(0)
        self.assertFalse(self.service.arm("FIELD"))
        self.peer = MotionMock(self.clock, bench=False, calibrated=False, pwm_field=True)
        self.service = self.new_service(SerialMode.PWM_LIFTED)
        self.step(0)
        self.assertFalse(self.service.arm("LIFTED"))
        self.peer = MotionMock(self.clock, bench=False, calibrated=False, pwm_field=True)
        self.service = self.new_service(SerialMode.PWM_FIELD)
        self.step(0)
        self.assertFalse(self.service.arm("LIFTED"))
        self.assertTrue(self.service.arm("FIELD"))
        self.step(.01)
        self.step(.02)
        self.assertEqual(self.service.state, SerialState.ARMED)
        for frame_id in range(1, 999):
            now = (frame_id + 2) / 100
            self.service.publish_pwm(frame_id, now, (190, 190), now)
            self.step(now)
        self.assertEqual(self.peer.pwm, (190, 190))
        self.step(10.02)
        self.assertEqual(self.peer.pwm, (0, 0))
        self.assertEqual(self.peer.fault, "FIELD_LIMIT")
        self.assertEqual(self.service.state, SerialState.FAULT)
        self.assertFalse(self.service.publish_pwm(1000, 10.03, (190, 190), 10.03))

    def test_locked_status_probe_distinguishes_recovery_from_ack_only(self):
        for status_telemetry in (True, False):
            with self.subTest(status_telemetry=status_telemetry):
                self.setUp()
                self.service = self.new_service(SerialMode.BENCH_INTEGRATION)
                self.peer.periodic_telemetry = False
                self.peer.status_telemetry = status_telemetry
                self.step(0)
                self.step(.44)
                self.assertEqual(self.peer.commands[-1].name, "HELLO")
                self.step(.46)
                self.assertEqual(self.peer.commands[-1].name, "STATUS_REQUEST")
                self.step(.47)
                self.step(.81)
                self.assertEqual(sum(f.name == "STATUS_REQUEST" for f in self.peer.commands), 1)
                self.assertFalse(any(f.name in ("ARM", "SET_WHEEL_SPEED") for f in self.peer.commands))
                if status_telemetry:
                    self.assertEqual(self.service.state, SerialState.LOCKED)
                    self.assertTrue(any(e.get("status_probe") == "telemetry_restored" for e in self.entries))
                else:
                    self.assertEqual(self.service.state, SerialState.DISCONNECTED)
                    self.assertEqual(self.entries[-1]["reason"], "Telemetry timeout")
                    self.assertTrue(self.entries[-1]["status_probe_sent"])

    def test_session_rejection_discards_arm_and_reconnects_locked(self):
        self.peer.calibrated = False
        self.service = self.new_service(SerialMode.BENCH_INTEGRATION)
        self.step(0)
        old_session = self.peer.session
        self.assertTrue(any(e.get("done") == "HELLO" and e["bench"] and not e["calibrated"]
                            for e in self.entries))
        self.assertTrue(self.service.arm("LIFTED"))
        self.peer.session = None
        self.step(.01)
        self.step(.02)
        self.assertEqual(self.service.state, SerialState.DISCONNECTED)
        self.step(.53)
        self.assertNotEqual(self.peer.session, old_session)
        self.assertEqual(self.service.state, SerialState.LOCKED)
        self.assertEqual(sum(f.name == "ARM" for f in self.peer.commands), 1)
        self.assertTrue(self.service.arm("LIFTED"))
        self.step(.54)
        self.step(.55)
        self.assertTrue(any(e.get("nack") == "ARM" and e["reason"] == "CALIBRATION_PENDING"
                            for e in self.entries))
        self.assertFalse(self.peer.armed)
        self.assertEqual(self.peer.targets, (0, 0))

    def test_fresh_metric_motion_and_all_stop_paths(self):
        for state, space in (("LOST", "GROUND_SPACE"), ("CAMERA_FAULT", "GROUND_SPACE"),
                             ("STALE", "GROUND_SPACE"), ("FOLLOW", "IMAGE_SPACE")):
            with self.subTest(state=state, space=space):
                self.setUp()
                self.move()
                result = output(2, .09, valid=state == "FOLLOW", state=state, space=space)
                self.assertFalse(self.service.publish(result, .10))
                self.step(.10)
                self.assertEqual(self.peer.commands[-1].name, "STOP")
                self.assertEqual(self.peer.targets, (0, 0))

    def test_stale_or_duplicate_camera_result_is_never_refreshed(self):
        self.move()
        self.step(.13)
        self.step(.14)
        self.step(.15)
        self.assertEqual(sum(f.name == "SET_WHEEL_SPEED" for f in self.peer.commands), 1)
        self.assertFalse(self.service.publish(output(1, .03), .16))
        self.step(.16)
        self.assertEqual(self.peer.targets, (0, 0))

    def test_stop_supersedes_inflight_command_and_local_interlock(self):
        self.move()
        self.peer.drop_replies = True
        self.service.publish(output(2, .10), .10)
        self.step(.13)
        self.permit.allowed = False
        self.step(.14)
        self.assertEqual(self.peer.commands[-1].name, "STOP")
        self.assertFalse(self.peer.armed)

    def test_disconnect_reboot_and_pi_restart_never_auto_arm(self):
        self.move()
        first_session = self.peer.session
        self.peer.available = False
        self.step(.11)
        self.assertEqual(self.service.state, SerialState.DISCONNECTED)
        self.assertEqual(self.peer.targets, (0, 0))
        self.peer.available = True
        self.step(.65)
        self.assertNotEqual(self.peer.session, first_session)
        self.assertFalse(self.peer.armed)
        self.peer.reboot()
        self.step(.66)
        self.assertEqual(self.service.state, SerialState.DISCONNECTED)
        self.step(1.2)
        self.assertEqual(self.service.state, SerialState.LOCKED)
        self.service = self.new_service()
        self.step(1.25)
        self.assertEqual(self.service.state, SerialState.LOCKED)
        self.assertFalse(self.peer.armed)

    def test_encoder_fault_needs_clear_and_explicit_arm(self):
        self.move()
        self.peer.encoder_fault()
        self.step(.10)
        self.step(.11)
        self.assertEqual(self.service.state, SerialState.FAULT)
        self.assertFalse(self.service.arm("LIFTED"))
        self.assertTrue(self.service.clear_fault())
        self.step(.12)
        self.step(.13)
        self.assertEqual(self.service.state, SerialState.LOCKED)
        self.assertFalse(self.peer.armed)

    def test_timeout_and_safe_reconnect(self):
        self.move()
        self.peer.drop_replies = True
        self.service.publish(output(2, .10), .10)
        self.step(.13)
        self.step(.34)
        self.step(.50)
        self.assertEqual(self.peer.targets, (0, 0))
        self.assertTrue(self.service.state in (SerialState.DISCONNECTED, SerialState.FAULT))

    def test_wire_replay_and_out_of_order_never_renew_lease(self):
        self.move()
        move = self.peer.commands[-1]
        original_lease = self.peer.lease_until
        self.clock.now = .12
        self.peer.send(encode(move))
        self.assertEqual(self.peer.lease_until, original_lease)
        self.peer.send(encode(replace(move, payload={**move.payload, "lease_ms": "299"})))
        self.assertEqual(decode(self.peer.inbox[-1]).payload["code"], "ID_CONFLICT")
        self.peer.send(encode(Frame(move.session, 1, "CMD", "HEARTBEAT", {"motion_permit": "1"})))
        self.assertEqual(decode(self.peer.inbox[-1]).payload["code"], "ID_CONFLICT")
        self.clock.now = original_lease + .001
        self.peer.tick()
        self.assertEqual(self.peer.fault, "LEASE_EXPIRED")
        self.assertEqual(self.peer.targets, (0, 0))

    def test_heartbeat_loss_with_no_setpoint_and_invalid_payload(self):
        self.arm()
        invalid = Frame(self.peer.session, 87, "CMD", "SET_WHEEL_SPEED",
                        {"left_mm_s": "999", "right_mm_s": "0", "lease_ms": "40", "valid": "1"})
        self.peer.send(encode(invalid))
        self.assertEqual(decode(self.peer.inbox[-1]).payload["code"], "INVALID")
        self.peer.send(encode(replace(invalid, id=86)))
        self.assertEqual(decode(self.peer.inbox[-1]).payload["code"], "STALE")
        self.clock.now = .37
        self.peer.tick()
        self.assertEqual(self.peer.fault, "HEARTBEAT_LOST")

    def test_ack_is_not_done(self):
        self.step(0)
        self.assertTrue(self.service.arm("LIFTED"))
        self.step(.01)
        withheld = self.peer.inbox.pop()
        self.assertEqual(decode(withheld).kind, "DONE")
        self.step(.02)
        self.assertEqual(self.service.state, SerialState.LOCKED)
        self.peer.inbox.append(withheld)
        self.step(.03)
        self.assertEqual(self.service.state, SerialState.ARMED)

    @unittest.skipUnless(cv2 is not None, "OpenCV required for end-to-end path test")
    def test_phase2_phase3_phase5_encoder_and_camera_fault(self):
        from pathlib import Path
        from pbl6_edge.control.path_tracking import load_tracking
        from pbl6_edge.vision.config import load_config
        from pbl6_edge.vision.pipeline import VisionPipeline

        root = Path(__file__).resolve().parents[2]
        cfg, cal = load_config(root / "edge/config/vision_phase2.json", (320, 240), "phase1-200mm")
        vision = VisionPipeline(cfg, cal)
        tracking = load_tracking(root / "edge/config/phase3_path_tracking.json", "ground-200mm")
        self.arm()
        scene = np.full((240, 320, 3), 225, np.uint8)
        scene[:, 122:197] = 25
        for tick in range(3, 45):
            now = tick / 100
            frame, _ = vision.process(scene, timestamp=now)
            self.service.publish(tracking.update(frame, now), now)
            self.step(now)
        self.assertTrue(all(value > 0 for value in self.peer.encoder_counts))
        fault = replace(vision.fault("camera"), timestamp_monotonic=.45)
        self.service.publish(tracking.update(fault, .45), .45)
        self.step(.45)
        self.assertEqual(self.peer.targets, (0, 0))
