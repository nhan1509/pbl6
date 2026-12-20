import unittest
from dataclasses import replace
from types import SimpleNamespace

from pbl6_edge.communication.serial_service import SerialState
from pbl6_edge.control.autonomous import AutonomousController, AutonomousDecision, MockPwmOutput
from pbl6_edge.control.path_geometry.coordinates import CoordinateSpace
from pbl6_edge.control.pure_pursuit import CommandState, MotionCommand, PursuitConfig, command, pursuit_curvature
from pbl6_edge.control.lookahead import LookaheadPoint
from pbl6_edge.control.wheel_pwm import ForwardPwmMapper, USB_FIELD_CRUISE_PWM
from math import hypot
from pbl6_edge.vision.models import TrackingState


class AutonomousTests(unittest.TestCase):
    def setUp(self):
        self.controller = AutonomousController(0.12, min_confidence=0.4)
        self.vision = SimpleNamespace(tracking_state=TrackingState.TRACKING, reason=None)
        self.motion = MotionCommand(1, 1.0, True, CommandState.FOLLOW,
                                    target_left_wheel_velocity=0.12,
                                    target_right_wheel_velocity=0.12, confidence=0.8)

    def plan(self, motion=None, now=1.0, *, serial=SerialState.LOCKED,
             lookahead=True, space=CoordinateSpace.GROUND_SPACE, support_rows=(220, 199)):
        path = SimpleNamespace(command=motion or self.motion, lookahead=lookahead,
                               geometry=SimpleNamespace(coordinate_space=space, centerline_points=[
                                   SimpleNamespace(row=row, partial=False) for row in (220, 199, 178, 157)]),
                               lookahead_debug=SimpleNamespace(target_support_rows=support_rows,
                                                               target_confidence=0.8))
        return self.controller.plan(self.vision, path, now, serial)

    def field_frame(self, frame_id, *, wheels=(.12, .12), state=TrackingState.TRACKING,
                    age=0, serial=SerialState.ARMED, support_rows=(220, 199), lookahead=True):
        stamp = frame_id / 30
        self.vision.tracking_state = state
        motion = replace(self.motion, frame_id=frame_id, timestamp=stamp,
                         target_left_wheel_velocity=wheels[0], target_right_wheel_velocity=wheels[1])
        return self.plan(motion, stamp + age, serial=serial, support_rows=support_rows, lookahead=lookahead)

    def start_field(self, *, grace=True, wheels=(.12, .12)):
        self.controller = AutonomousController(.12, min_confidence=.4, field=True, field_degraded_grace=grace)
        for frame in (1, 2, 3):
            self.assertEqual(self.field_frame(frame, wheels=wheels).state, "FOLLOW_LINE")

    def test_field_allows_supported_degraded_episode_then_requires_three_tracking_frames(self):
        self.start_field()
        degraded = dict(state=TrackingState.DEGRADED, wheels=(.095, .101))
        granted = self.field_frame(4, **degraded)
        self.assertEqual((granted.raw_pwm, granted.target_pwm), ((150, 160), (150, 160)))
        self.assertAlmostEqual(granted.motion_valid_until, 4 / 30 + .070)
        self.assertEqual(self.field_frame(5).state, "FOLLOW_LINE")
        self.assertEqual(self.field_frame(6, **degraded).state, "DEGRADED")
        for frame in (7, 8, 9):
            self.assertEqual(self.field_frame(frame).state, "FOLLOW_LINE")
        self.assertNotEqual(self.field_frame(10, **degraded).target_pwm, (0, 0))
        self.assertNotEqual(self.field_frame(11, **degraded).target_pwm, (0, 0))
        for frame in range(12, 19):
            self.assertEqual(self.field_frame(frame, **degraded).state, "DEGRADED")
        self.assertEqual(self.field_frame(19, **degraded).stop_reason, "field_degraded_timeout")

    def test_usb_field_trial_mapping_retains_interlocks(self):
        self.controller = AutonomousController(.12, min_confidence=.4, field=True,
                                                field_degraded_grace=True,
                                                pwm_field_mapper=ForwardPwmMapper(nominal_pwm=USB_FIELD_CRUISE_PWM))
        def plan(frame, wheels=(.12,.12), state=TrackingState.TRACKING, encoder_valid=True, marker=False,
                 feedback=None, age=0, feedback_age=0, encoder_age=0, reduced_path=False):
            stamp = frame/30
            self.vision.tracking_state = state
            motion = replace(self.motion, frame_id=frame,timestamp=stamp,
                             command_state=CommandState.REDUCED_SPEED if reduced_path else CommandState.FOLLOW,
                             target_left_wheel_velocity=wheels[0],target_right_wheel_velocity=wheels[1])
            path = SimpleNamespace(command=motion,lookahead=True,geometry=SimpleNamespace(
                coordinate_space=CoordinateSpace.GROUND_SPACE,centerline_points=[SimpleNamespace(row=y,partial=False) for y in (220,199,178,157)]),
                lookahead_debug=SimpleNamespace(target_support_rows=(220,199),target_confidence=.8))
            return self.controller.plan(self.vision,path,stamp+age,SerialState.ARMED,
                                        telemetry_sample=(stamp-feedback_age,feedback) if feedback else None,
                                        encoder_sample=(stamp-encoder_age,{'left_valid':encoder_valid,'right_valid':True,
                                                              'left_count':frame,'right_count':frame}),marker_suspected=marker)
        for frame in (1,2,3):
            straight = plan(frame)
            self.assertEqual(straight.target_pwm,(210,210))
            self.assertEqual(straight.raw_pwm,(210,210))
        reduced=plan(4,(.06,.078),TrackingState.DEGRADED)
        self.assertEqual(reduced.target_pwm,(180,234))
        self.assertAlmostEqual(reduced.motion_valid_until,4/30+.150)
        feedback = {'armed':True,'fault':'NONE','left_pwm':180,'right_pwm':235,
                    'left_measured_abs_mps':.114,'right_measured_abs_mps':.172}
        restored = plan(5,(.09875002466527,.14124997533473),feedback=feedback,age=.04)
        self.assertEqual(restored.target_pwm,(178,255))
        self.assertEqual(restored.pwm_mapping_mode,'SATURATED_VISION_FIELD_TRIAL')
        self.assertAlmostEqual(restored.motion_valid_until,5/30+.150)
        feedback = {'armed':True,'fault':'NONE','left_pwm':180,'right_pwm':239,
                    'left_measured_abs_mps':.193,'right_measured_abs_mps':.24}
        bounded = plan(6,(.0712502859,.1025586605),feedback=feedback)
        self.assertEqual((bounded.target_pwm,bounded.pwm_mapping_mode),((177,255),'SATURATED_VISION_FIELD_TRIAL'))
        reverse_turn_feedback = {'armed':True,'fault':'NONE','left_pwm':230,'right_pwm':190,
                                 'left_measured_abs_mps':.212,'right_measured_abs_mps':.219}
        transient = plan(7,(.1410650657,.0989349343),feedback=reverse_turn_feedback,
                         age=.024,feedback_age=.113,encoder_age=.113)
        self.assertEqual((transient.target_pwm,transient.pwm_mapping_mode),((255,179),'SATURATED_VISION_FIELD_TRIAL'))
        for frame in range(8,40):
            supported = plan(frame,(.14377648122428593,.09622351877571407),reduced_path=True)
            self.assertEqual((supported.state,supported.target_pwm),('DEGRADED',(255,171)))
        for frame in range(40,63):
            self.assertEqual(plan(frame,(.06,.078),TrackingState.DEGRADED).state,'DEGRADED')
        self.assertEqual(plan(65,(.06,.078),TrackingState.DEGRADED).stop_reason,'field_degraded_timeout')
        self.assertEqual(plan(66,(.09875002466527,.14124997533473),encoder_age=.4).stop_reason,'field_trial_encoder_stale')
        self.assertEqual(plan(67,encoder_valid=False).stop_reason,'field_trial_encoder_invalid')
        self.assertEqual(plan(68,marker=True).stop_reason,'field_trial_marker_suspected')
        self.assertEqual(plan(69,state=TrackingState.LOST).target_pwm,(0,0))

    def test_field_grace_stops_for_zero_support_and_deadline(self):
        for wheels, support, age, expected in (
            ((0, .105), (220, 199), 0, "field_degraded_zero_wheel"),
            ((.095, .101), (), 0, "field_degraded_support"),
            ((.095, .101), (220, 199), .080, "field_degraded_timeout"),
        ):
            with self.subTest(reason=expected, wheels=wheels):
                self.start_field()
                result = self.field_frame(4, wheels=wheels, support_rows=support, age=age,
                                          state=TrackingState.DEGRADED)
                self.assertEqual((result.stop_reason, result.target_pwm), (expected, (0, 0)))
        self.start_field(wheels=(.10, .10))
        result = self.field_frame(4, wheels=(.095, .101), state=TrackingState.DEGRADED)
        self.assertEqual(result.target_pwm, (150, 160))
        self.start_field()
        self.field_frame(4, wheels=(.095, .101), state=TrackingState.DEGRADED)
        self.assertEqual(self.field_frame(5, age=.05).stop_reason, "field_degraded_timeout")

    def test_field_preserves_cruise_and_steering_demand_up_to_255(self):
        for raw, expected in (
            ((153, 198), (153, 198)),
            ((140, 181), (140, 181)),
            ((110, 200), (110, 200)),
            ((160, 220), (160, 220)),
            ((220, 160), (220, 160)),
            ((125, 255), (125, 255)),
            ((150, 300), (128, 255)),
            ((190, 190), (190, 190)),
        ):
            for state in (TrackingState.TRACKING, TrackingState.DEGRADED):
                with self.subTest(raw=raw, state=state):
                    self.start_field()
                    wheels = tuple(value * .12 / 190 for value in raw)
                    decision = self.field_frame(4, wheels=wheels, state=state)
                    self.assertEqual(decision.raw_pwm, expected)
                    self.assertEqual(decision.target_pwm, expected)
                    if state == TrackingState.DEGRADED:
                        self.assertIsNotNone(decision.motion_valid_until)
                        following = self.field_frame(5, wheels=wheels, state=state)
                        self.assertEqual(following.target_pwm, expected)

    def test_corner_heading_steering_uses_outer_wheel_headroom(self):
        config = PursuitConfig()
        for direction in (-1, 1):
            x, y = direction * .044, .194
            point = LookaheadPoint(x, y, hypot(x, y), (100, 170), CoordinateSpace.GROUND_SPACE)
            result = command(1, 1., point, .72, True, config, None, 1., heading_error=-direction * .584)
            self.assertTrue(result.valid)
            self.assertGreater(abs(result.target_curvature), abs(pursuit_curvature(point)))
            self.assertAlmostEqual(abs(result.target_curvature), 5.14, delta=.15)
            self.assertAlmostEqual(result.target_linear_velocity, config.cruise_mps)
            self.assertGreater(max(result.target_left_wheel_velocity, result.target_right_wheel_velocity), .15)
            self.assertGreater(min(result.target_left_wheel_velocity, result.target_right_wheel_velocity), 0)
            uncertain = command(1, 1., point, .65, True, config, None, 1., heading_error=-direction * .584)
            self.assertLess(uncertain.target_linear_velocity, result.target_linear_velocity)
        straight = LookaheadPoint(0., .19, .19, (160, 170), CoordinateSpace.GROUND_SPACE)
        result = command(1, 1., straight, 1., False, config, None, 1., heading_error=0.)
        self.assertEqual((result.target_left_wheel_velocity, result.target_right_wheel_velocity), (.12, .12))

    def test_field_grace_preserves_hard_stops_and_cannot_start_movement(self):
        for params, expected in (
            ({"state": TrackingState.LOST}, "line_lost"),
            ({"state": TrackingState.CAMERA_FAULT}, "camera_fault"),
            ({"state": TrackingState.DEGRADED, "lookahead": None}, "lookahead_unavailable"),
            ({"serial": SerialState.FAULT}, "serial_fault"),
            ({"serial": SerialState.DISCONNECTED}, "disconnected"),
            ({"age": .25}, "stale_frame"),
            ({"state": TrackingState.DEGRADED, "serial": SerialState.LOCKED}, "field_tracking_required"),
        ):
            with self.subTest(reason=expected):
                self.start_field()
                self.field_frame(4, wheels=(.095, .101), state=TrackingState.DEGRADED)
                result = self.field_frame(5, **params)
                self.assertEqual((result.stop_reason, result.target_pwm), (expected, (0, 0)))
        self.start_field(grace=False)
        self.assertEqual(self.field_frame(4, state=TrackingState.DEGRADED).stop_reason, "field_tracking_required")

    def test_forward_corner_uses_current_evidence_and_longer_but_bounded_lease(self):
        controller = AutonomousController(.12, min_confidence=.4, field=True, field_forward_corner=True,
                                          meters_per_encoder_pulse=.01)
        vision = SimpleNamespace(tracking_state=TrackingState.TRACKING, reason=None)
        point = LookaheadPoint(0., .19, .19, (160, 170), CoordinateSpace.GROUND_SPACE)
        rows = [SimpleNamespace(row=row, partial=False) for row in (220, 199, 178)]
        debug = SimpleNamespace(target_support_rows=(220, 199), target_confidence=.7)

        def frame(index, state, *, counts=(100, 100), encoder_age=.01, marker=False, reduced=False):
            stamp = 10.0 + index / 30
            motion = replace(self.motion, frame_id=index, timestamp=stamp,
                             target_left_wheel_velocity=.09, target_right_wheel_velocity=.15,
                             target_curvature=4., confidence=.7,
                             command_state=CommandState.REDUCED_SPEED if reduced else CommandState.FOLLOW)
            path = SimpleNamespace(command=motion, lookahead=point, lookahead_debug=debug,
                                   geometry=SimpleNamespace(coordinate_space=CoordinateSpace.GROUND_SPACE,
                                                            centerline_points=rows, heading_error_rad=.6,
                                                            curvature_estimate=4.0))
            vision.tracking_state = state
            encoder = {"left_valid": True, "right_valid": True,
                       "left_count": counts[0], "right_count": counts[1]}
            return controller.plan(vision, path, stamp + .01, SerialState.ARMED,
                                   encoder_sample=(stamp + .01 - encoder_age, encoder),
                                   marker_suspected=marker)

        for index in (1, 2):
            self.assertEqual(frame(index, TrackingState.TRACKING).state, "FOLLOW_LINE")
        self.assertEqual(frame(3, TrackingState.TRACKING).state, "FOLLOW_LINE")
        allowed = frame(4, TrackingState.DEGRADED, counts=(102, 103))
        self.assertEqual(allowed.state, "FORWARD_DEGRADED_CORNER")
        self.assertGreater(allowed.target_pwm[0], 0)
        self.assertGreater(allowed.target_pwm[1], 0)
        self.assertAlmostEqual(allowed.motion_valid_until, 10.0 + 4 / 30 + .150)
        self.assertGreater(allowed.motion_valid_until - (10.0 + 4 / 30 + .01), .10)
        recent = frame(5, TrackingState.DEGRADED, counts=(103, 105), encoder_age=.25)
        self.assertEqual(recent.state, "FORWARD_DEGRADED_CORNER")
        rejected = frame(6, TrackingState.DEGRADED, counts=(104, 107), encoder_age=.36)
        self.assertEqual((rejected.target_pwm, rejected.stop_reason),
                         ((0, 0), "field_forward_corner_encoder"))

        controller = AutonomousController(.12, min_confidence=.4, field=True, field_forward_corner=True,
                                          meters_per_encoder_pulse=.01)
        self.assertEqual(frame(1, TrackingState.TRACKING, reduced=True).state, "FORWARD_CORNER_CONFIRMING")
        self.assertEqual(frame(2, TrackingState.TRACKING, counts=(101, 102), reduced=True).state,
                         "FORWARD_CORNER_CONFIRMING")
        confirmed = frame(3, TrackingState.TRACKING, counts=(102, 103), reduced=True)
        self.assertEqual(confirmed.state, "FORWARD_DEGRADED_CORNER")
        self.assertGreater(confirmed.target_pwm[0], 0)
        self.assertGreater(confirmed.target_pwm[1], 0)

    def test_forward_corner_requires_consecutive_supported_degraded_confirmation(self):
        controller = AutonomousController(.12, min_confidence=.4, field=True, field_forward_corner=True,
                                          meters_per_encoder_pulse=.01)
        vision = SimpleNamespace(tracking_state=TrackingState.DEGRADED, reason=None)
        point = LookaheadPoint(0., .19, .19, (160, 170), CoordinateSpace.GROUND_SPACE)
        debug = SimpleNamespace(target_support_rows=(220, 199), target_confidence=.8)
        decisions = []
        for frame_id in (1, 2, 3):
            stamp = 1.0 + frame_id / 30
            motion = replace(self.motion, frame_id=frame_id, timestamp=stamp, target_curvature=4.0,
                             target_left_wheel_velocity=.09, target_right_wheel_velocity=.15)
            path = SimpleNamespace(command=motion, lookahead=point, lookahead_debug=debug,
                                   geometry=SimpleNamespace(coordinate_space=CoordinateSpace.GROUND_SPACE,
                                                            centerline_points=[SimpleNamespace(row=row, partial=False)
                                                                               for row in (220, 199)],
                                                            heading_error_rad=.6, curvature_estimate=4.0))
            encoder = {"left_valid": True, "right_valid": True,
                       "left_count": frame_id, "right_count": frame_id}
            decisions.append(controller.plan(vision, path, stamp + .01, SerialState.ARMED,
                                             encoder_sample=(stamp + .01, encoder)))
        self.assertEqual([decision.state for decision in decisions],
                         ["FORWARD_DEGRADED_CORNER"] * 3)
        self.assertEqual(controller.forward_corner_debug["direction"], 1)
        self.assertEqual(controller.forward_corner_debug["confirmed_frames"], 3)

    def test_forward_corner_confirms_from_heading_and_pursuit_when_path_curvature_missing(self):
        controller = AutonomousController(.12, min_confidence=.4, field=True, field_forward_corner=True,
                                          meters_per_encoder_pulse=.01)
        vision = SimpleNamespace(tracking_state=TrackingState.TRACKING, reason=None)
        point = LookaheadPoint(-.03, .19, .192, (150, 170), CoordinateSpace.GROUND_SPACE)
        debug = SimpleNamespace(target_support_rows=(220, 199), target_confidence=.8)
        encoder = {"left_valid": True, "right_valid": True, "left_count": 100, "right_count": 100}
        last = None
        for frame_id in (1, 2, 3):
            stamp = 20.0 + frame_id / 30
            motion = replace(self.motion, frame_id=frame_id, timestamp=stamp,
                             target_curvature=5.2, confidence=.8,
                             target_left_wheel_velocity=.09, target_right_wheel_velocity=.15)
            path = SimpleNamespace(command=motion, lookahead=point, lookahead_debug=debug,
                                   geometry=SimpleNamespace(coordinate_space=CoordinateSpace.GROUND_SPACE,
                                                            centerline_points=[SimpleNamespace(row=row, partial=False)
                                                                               for row in (220, 199, 178)],
                                                            heading_error_rad=.70, curvature_estimate=-0.0))
            last = controller.plan(vision, path, stamp + .01, SerialState.ARMED,
                                   encoder_sample=(stamp + .01, encoder))
        self.assertEqual(last.state, "FOLLOW_LINE")
        self.assertEqual(controller.forward_corner_debug["direction"], 1)
        self.assertEqual(controller.forward_corner_debug["confirmed_frames"], 3)

    def test_lost_line_uses_bounded_encoder_arc_then_stops_at_half_circle(self):
        controller = AutonomousController(.12, min_confidence=.4, field=True, field_forward_corner=True,
                                          meters_per_encoder_pulse=.01, wheelbase_m=.13,
                                          corner_radius_m=.25, corner_target_turn_rad=3.141592653589793)
        point = LookaheadPoint(-.03, .19, .192, (150, 170), CoordinateSpace.GROUND_SPACE)
        debug = SimpleNamespace(target_support_rows=(220, 199), target_confidence=.8)
        tracking = SimpleNamespace(tracking_state=TrackingState.TRACKING, reason=None)
        for frame_id in (1, 2, 3):
            stamp = 30.0 + frame_id / 30
            motion = replace(self.motion, frame_id=frame_id, timestamp=stamp,
                             target_curvature=5.2, confidence=.8,
                             target_left_wheel_velocity=.09, target_right_wheel_velocity=.15)
            path = SimpleNamespace(command=motion, lookahead=point, lookahead_debug=debug,
                                   geometry=SimpleNamespace(coordinate_space=CoordinateSpace.GROUND_SPACE,
                                                            centerline_points=[SimpleNamespace(row=row, partial=False)
                                                                               for row in (220, 199, 178)],
                                                            heading_error_rad=.70, curvature_estimate=None))
            enc = {"left_valid": True, "right_valid": True, "left_count": 100, "right_count": 100}
            controller.plan(tracking, path, stamp + .01, SerialState.ARMED,
                            encoder_sample=(stamp + .01, enc))

        lost = SimpleNamespace(tracking_state=TrackingState.LOST, reason="insufficient_scanlines")
        stamp = 30.2
        motion = replace(self.motion, frame_id=4, timestamp=stamp, valid=False, stop_reason="line_lost")
        path = SimpleNamespace(command=motion, lookahead=None, lookahead_debug=None,
                               geometry=SimpleNamespace(coordinate_space=CoordinateSpace.GROUND_SPACE,
                                                        centerline_points=[], heading_error_rad=None,
                                                        curvature_estimate=None))
        enc = {"left_valid": True, "right_valid": True, "left_count": 100, "right_count": 100}
        fallback = controller.plan(lost, path, stamp + .01, SerialState.ARMED,
                                   encoder_sample=(stamp + .01, enc))
        self.assertEqual(fallback.state, "FORWARD_ARC_FALLBACK")
        self.assertEqual(fallback.target_pwm, (141, 239))
        self.assertEqual(controller.forward_corner_debug["state"], "ENCODER_ARC_FALLBACK")

        # 41 extra right-wheel pulses represent just over 180 degrees for a 130 mm track.
        stamp += .05
        motion = replace(motion, frame_id=5, timestamp=stamp)
        path.command = motion
        enc = {"left_valid": True, "right_valid": True, "left_count": 158, "right_count": 199}
        complete = controller.plan(lost, path, stamp + .01, SerialState.ARMED,
                                   encoder_sample=(stamp + .01, enc))
        self.assertEqual((complete.target_pwm, complete.stop_reason),
                         ((0, 0), "field_forward_corner_arc_complete"))

    def test_forward_arc_fallback_requires_confirmed_turn_fresh_encoders_and_no_marker(self):
        def prepared_controller():
            controller = AutonomousController(.12, min_confidence=.4, field=True, field_forward_corner=True,
                                              meters_per_encoder_pulse=.01)
            vision = SimpleNamespace(tracking_state=TrackingState.TRACKING, reason=None)
            point = LookaheadPoint(-.03, .19, .192, (150, 170), CoordinateSpace.GROUND_SPACE)
            debug = SimpleNamespace(target_support_rows=(220, 199), target_confidence=.8)
            for frame_id in (1, 2, 3):
                stamp = 40.0 + frame_id / 30
                motion = replace(self.motion, frame_id=frame_id, timestamp=stamp,
                                 target_curvature=5.2, confidence=.8,
                                 target_left_wheel_velocity=.09, target_right_wheel_velocity=.15)
                path = SimpleNamespace(command=motion, lookahead=point, lookahead_debug=debug,
                                       geometry=SimpleNamespace(coordinate_space=CoordinateSpace.GROUND_SPACE,
                                                                centerline_points=[SimpleNamespace(row=row, partial=False)
                                                                                   for row in (220, 199, 178)],
                                                                heading_error_rad=.70, curvature_estimate=None))
                enc = {"left_valid": True, "right_valid": True, "left_count": 100, "right_count": 100}
                controller.plan(vision, path, stamp + .01, SerialState.ARMED,
                                encoder_sample=(stamp + .01, enc))
            return controller

        cases = ((False, .36, TrackingState.LOST, "insufficient_scanlines", SerialState.ARMED,
                  "field_forward_corner_encoder"),
                 (True, .01, TrackingState.LOST, "insufficient_scanlines", SerialState.ARMED, "line_lost"),
                 (False, .01, TrackingState.LOST, "camera_reconfigure", SerialState.ARMED, "line_lost"),
                 (False, .01, TrackingState.CAMERA_FAULT, "camera_fault", SerialState.ARMED, "camera_fault"),
                 (False, .01, TrackingState.LOST, "insufficient_scanlines", SerialState.FAULT, "serial_fault"))
        for marker, age, vision_state, reason, serial, expected in cases:
            controller = prepared_controller()
            stamp = 40.2
            motion = replace(self.motion, frame_id=4, timestamp=stamp, valid=False, stop_reason="line_lost")
            lost = SimpleNamespace(tracking_state=vision_state, reason=reason)
            path = SimpleNamespace(command=motion, lookahead=None, lookahead_debug=None,
                                   geometry=SimpleNamespace(coordinate_space=CoordinateSpace.GROUND_SPACE,
                                                            centerline_points=[], heading_error_rad=None,
                                                            curvature_estimate=None))
            enc = {"left_valid": True, "right_valid": True, "left_count": 100, "right_count": 100}
            decision = controller.plan(lost, path, stamp + .01, serial,
                                        encoder_sample=(stamp + .01 - age, enc), marker_suspected=marker)
            self.assertEqual(decision.stop_reason, expected)

    def test_straight_left_right_saturation_and_one_wheel_stop(self):
        for left, right, expected in (
            (.12, .12, (190, 190)), (.06, .24, (170, 200)),
            (.24, .06, (200, 170)), (0.0, .12, (0, 190)),
            (.117, .123, (185, 195)),
            (.100, .1266, (170, 200)), (.093, .099, (170, 180)),
            (0.0, .04, (0, 170)), (.04, .04, (170, 170)),
        ):
            with self.subTest(left=left, right=right):
                self.setUp()
                motion = replace(self.motion, target_left_wheel_velocity=left,
                                 target_right_wheel_velocity=right)
                self.assertEqual(self.plan(motion).target_pwm, expected)

    def test_invalid_geometry_low_confidence_missing_lookahead_and_reverse_stop(self):
        self.assertEqual(self.plan(space=CoordinateSpace.IMAGE_SPACE).stop_reason,
                         "metric_calibration_required")
        self.setUp()
        self.assertEqual(self.plan(lookahead=None).stop_reason, "lookahead_unavailable")
        self.setUp()
        low = replace(self.motion, confidence=0.3)
        self.vision.tracking_state = TrackingState.DEGRADED
        self.assertEqual(self.plan(low).stop_reason, "low_confidence")
        self.setUp()
        reverse = replace(self.motion, target_left_wheel_velocity=-0.05)
        self.assertEqual(self.plan(reverse).stop_reason, "invalid_wheel_setpoint")

    def test_degraded_below_minimum_stops_without_promoting_duty(self):
        self.vision.tracking_state = TrackingState.DEGRADED
        reduced = replace(self.motion, target_left_wheel_velocity=0.04, target_right_wheel_velocity=0.06)
        decision = self.plan(reduced)
        self.assertEqual((decision.state, decision.target_pwm), ("STOPPED", (0, 0)))
        self.assertEqual(decision.stop_reason, "degraded_pwm_below_floor")

    def test_reduced_path_has_no_boost_even_with_tracking_vision(self):
        reduced = replace(self.motion, command_state=CommandState.REDUCED_SPEED,
                          target_left_wheel_velocity=0.04, target_right_wheel_velocity=0.06)
        self.assertEqual(self.plan(reduced).stop_reason, "degraded_pwm_below_floor")

    def test_loss_disconnect_camera_fault_stale_and_duplicate_stop(self):
        self.assertEqual(self.plan(serial=SerialState.DISCONNECTED).target_pwm, (0, 0))
        self.assertEqual(self.plan(serial=SerialState.FAULT).state, "FAULT")
        self.vision.tracking_state = TrackingState.CAMERA_FAULT
        self.assertEqual(self.plan().state, "FAULT")
        self.vision.tracking_state = TrackingState.LOST
        self.assertEqual(self.plan().state, "LOST_LINE")
        self.vision.tracking_state = TrackingState.TRACKING
        self.assertEqual(self.plan().stop_reason, "stale_frame")
        newer = replace(self.motion, frame_id=2, timestamp=1.1)
        self.assertEqual(self.plan(newer, now=1.4).stop_reason, "stale_frame")

    def test_expired_lease_duplicate_and_line_recovery_do_not_resume(self):
        output = MockPwmOutput()
        follow = AutonomousDecision("FOLLOW_LINE", (120, 100))
        self.assertFalse(output.apply(follow, 1, 1.0))
        self.assertTrue(output.arm(follow))
        self.assertTrue(output.apply(follow, 1, 1.0))
        self.assertFalse(output.apply(follow, 1, 1.1))
        output.tick(1.2)
        self.assertEqual((output.applied_pwm, output.fault), ((0, 0), "lease_expired"))
        self.assertFalse(output.apply(follow, 2, 1.21))
        output = MockPwmOutput()
        output.arm(follow)
        output.apply(follow, 1, 1.0)
        output.apply(AutonomousDecision("LOST_LINE"), 2, 1.01)
        self.assertFalse(output.apply(follow, 3, 1.02))
        output.stop("E_STOP")
        self.assertFalse(output.arm(follow))


if __name__ == "__main__":
    unittest.main()
