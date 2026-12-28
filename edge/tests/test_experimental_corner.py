from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace
from threading import Event
import unittest
from unittest.mock import patch

import numpy as np

from pbl6_edge.camera.experimental_reader import ExperimentalCameraReader
from pbl6_edge.camera.frames import CameraError
from pbl6_edge.communication.serial_service import SerialState
from pbl6_edge.control.experimental_corner import ExperimentalCornerController, load_config
from pbl6_edge.control.pure_pursuit import MotionCommand, CommandState
from pbl6_edge.vision.models import ScanlineResult, ScanlineState, TrackingState
from pbl6_edge.control.path_geometry.coordinates import CoordinateSpace


# Synthetic monotonic curves for simulation only, never installed as calibration.
CURVES = (((120,.07),(190,.15),(255,.25)),((130,.07),(200,.15),(255,.25)))
PROFILE = Path(__file__).resolve().parents[1] / 'config/experimental_corner.json'


class ExperimentalCornerTests(unittest.TestCase):
    def setUp(self):
        self.cfg,self.segments = load_config(PROFILE,'both')
        self.controller = ExperimentalCornerController(self.cfg,self.segments,CURVES)

    def step(self,t,counts,state=TrackingState.TRACKING,valid=True,*,reason=None,age=0,serial=SerialState.ARMED,fault='NONE',
             frame_id=1,marker_status=None,marker_suspected=False):
        motion = MotionCommand(frame_id,t,valid,CommandState.FOLLOW,target_curvature=4.,confidence=.9,stop_reason=reason)
        vision = SimpleNamespace(frame_id=frame_id,tracking_state=state,reason=reason,confidence=.9)
        path = SimpleNamespace(command=motion,lookahead=SimpleNamespace(right=0.) if valid else None,
                               geometry=SimpleNamespace(geometry_confidence=.9,heading_error_rad=.34,curvature_estimate=0.,centerline_points=[
                                   SimpleNamespace(row=96,partial=False),SimpleNamespace(row=72,partial=False)]),
                               lookahead_debug=SimpleNamespace(target_confidence=.9,target_support_rows=(96,72)))
        encoder = {'left_count':counts[0],'right_count':counts[1],'left_valid':False,'right_valid':False}
        telemetry = {'fault':fault,'armed':serial==SerialState.ARMED}
        return self.controller.plan(vision,path,t,serial,encoder_sample=(t-age,encoder),telemetry_sample=(t-age,telemetry),
                                    marker_status=marker_status,marker_suspected=marker_suspected)

    # Pin the older encoder goal where a test checks only the pulse hand-off.
    ENCODER_ONLY_EXIT = dict(curve_left_effective_wheelbase_m=.143,curve_left_search_max_deg=0.)
    SEARCH_SETUP = dict(curve_left_effective_wheelbase_m=.160,curve_left_search_max_deg=45.)

    def station_controller(self, **overrides):
        cfg,segments = load_config(PROFILE,'mission')
        cfg.update(json.loads((PROFILE.parent/'phase8_mission.json').read_text()),after_s02=True)
        cfg.update(overrides)
        return ExperimentalCornerController(cfg,segments,CURVES,dynamic=True)

    def test_s02_supported_entry_uses_phase8_advance_capped_by_remaining_distance(self):
        for confirmation,entry in ((19,24),(25,28)):
            with self.subTest(confirmation=confirmation):
                self.controller = self.station_controller()
                with patch.object(self.controller,'late_vision_curvature',return_value=(3.,None)):
                    for i,n in enumerate((0,confirmation,confirmation,confirmation,entry-1,entry)):
                        d = self.step(i*.1,(n,n),frame_id=i,marker_status=dict(visible_bars=0,pending=False))
                        self.assertIsNone(d.stop_reason)
                        self.assertEqual(self.controller.index,int(n==entry))
                self.assertEqual(self.controller.dynamic_entry_log['source'],'S02_SUPPORTED_LEFT')
                self.assertEqual(self.controller.status['arc_target_pulses'],(50,104))

    def test_s02_exit_accepts_only_one_extra_outer_count_after_both_goals(self):
        for counts,accepted in (((55,100),True),((61,106),True),((54,99),False),
                                ((56,99),False),((55,101),False)):
            with self.subTest(counts=counts):
                self.controller = self.station_controller(curve_entry_advance_left_m=0.,**self.ENCODER_ONLY_EXIT)
                with patch.object(self.controller,'observe_dynamic_curve',side_effect=[1,0]):
                    self.step(0.,(0,0))
                    self.step(.5,(29,48))
                    d = self.step(1.,counts,TrackingState.LOST,False,reason='line_lost')
                    self.assertIsNone(d.stop_reason)
                    self.assertEqual(self.controller.index,2 if accepted else 1)
                    if accepted:
                        self.assertTrue(self.controller.completed_segments[-1]['s02_exit_overshoot_used'])
                        self.assertGreater(min(d.target_pwm),0)
                        self.assertEqual(self.controller.status['straight_alignment_source'],'ENCODER_EXIT_HEADING')

    def test_s02_exit_does_not_mask_a_stall(self):
        self.controller = self.station_controller(curve_entry_advance_left_m=0.,**self.ENCODER_ONLY_EXIT)
        with patch.object(self.controller,'observe_dynamic_curve',return_value=1):
            self.step(0.,(0,0))
            d = self.step(.5,(55,100),fault='LEFT_STALL')
        self.assertEqual(d.stop_reason,'LEFT_STALL')
        self.assertEqual(tuple(d.target_pwm),(0,0))

    def test_s02_rolling_outer_wheel_does_not_restart_at_kick_pwm(self):
        self.controller = self.station_controller(curve_entry_advance_left_m=0.,**self.ENCODER_ONLY_EXIT)
        with patch.object(self.controller,'observe_dynamic_curve',side_effect=[1,0,0]):
            self.step(0.,(0,0))
            self.step(.5,(29,48))
            self.step(1.,(52,97))
            d = self.step(1.2,(53,99),TrackingState.LOST,False)
            self.assertEqual(d.target_pwm[1],0)
            d = self.step(1.4,(55,100),TrackingState.LOST,False)
            self.assertEqual(d.state,'VISION_REACQUIRE')
            self.assertEqual(self.controller.startup_phase,['FEEDBACK','FEEDBACK'])
            self.assertGreater(d.target_pwm[0],d.target_pwm[1])
            self.assertEqual(self.step(1.6,(67,112),TrackingState.LOST,False).stop_reason,
                             'vision_reacquire_unavailable')

    def test_left_arc_without_line_keeps_turning_up_to_search_limit(self):
        self.controller = self.station_controller(curve_entry_advance_left_m=0.,**self.SEARCH_SETUP)
        lost = dict(state=TrackingState.LOST,valid=False,reason='line_lost')
        with patch.object(self.controller,'observe_dynamic_curve',side_effect=[1]+[0]*50):
            self.step(0.,(0,0),frame_id=0)
            self.step(.5,(29,50),frame_id=1,**lost)
            d = self.step(1.,(52,101),frame_id=2,**lost)
            self.assertIsNone(d.stop_reason)
            self.assertEqual(self.controller.index,1)
            self.assertGreater(self.controller.status['arc_search_deg'],0)
            self.assertGreater(d.target_pwm[1],d.target_pwm[0])
            left,right = 52,101
            for i in range(3,40):
                left,right = left+1,right+2
                d = self.step(1.+.1*i,(left,right),frame_id=i,**lost)
                if self.controller.index == 2:
                    break
            self.assertEqual(self.controller.index,2)
            self.assertAlmostEqual(self.controller.arc_search_rad*180/np.pi,45.)
            # The line never came back, so the bounded straight search still stops the car.
            left,right = left+13,right+13
            self.assertEqual(self.step(6.,(left,right),frame_id=50,**lost).stop_reason,'vision_reacquire_unavailable')

    def test_left_arc_search_ends_when_whole_line_is_in_view(self):
        self.controller = self.station_controller(curve_entry_advance_left_m=0.,**self.SEARCH_SETUP)
        with patch.object(self.controller,'observe_dynamic_curve',side_effect=[1]+[0]*20):
            self.step(0.,(0,0),frame_id=0)
            self.step(.5,(29,50),TrackingState.LOST,False,frame_id=1)
            self.step(1.,(52,101),TrackingState.LOST,False,frame_id=2)
            with patch.object(self.controller,'straight_observation',return_value=(3.,-.066,.3)):
                # Field run 2026-12-28 11:20: a stripe at the image side is not enough.
                for i in range(3,7):
                    self.step(1.+.05*i,(52,102),frame_id=i)
                self.assertEqual(self.controller.index,1)
            with patch.object(self.controller,'straight_observation',return_value=(2.,-.04,.3)):
                self.step(1.4,(52,102),frame_id=7)
                self.step(1.45,(52,102),frame_id=8)
                self.assertEqual(self.controller.index,1)
                self.step(1.5,(53,103),frame_id=9)
            self.assertEqual(self.controller.index,2)
            self.assertAlmostEqual(self.controller.dynamic_exit_heading or self.controller.odometry_pose[2],
                                   self.controller.odometry_pose[2])

    def test_left_arc_ends_early_only_when_aligned_with_exit_line(self):
        for counts,observation,ends in (((42,84),(.2,-.01,.1),True),((42,84),(3.,-.05,.4),False),
                                        ((20,40),(.2,-.01,.1),False)):
            with self.subTest(counts=counts,observation=observation):
                self.controller = self.station_controller(curve_entry_advance_left_m=0.)
                with patch.object(self.controller,'observe_dynamic_curve',side_effect=[1]+[0]*20):
                    self.step(0.,(0,0),frame_id=0)
                    self.step(.4,tuple(n-1 for n in counts),TrackingState.LOST,False,frame_id=1)
                    with patch.object(self.controller,'straight_observation',return_value=observation):
                        self.step(.5,counts,frame_id=2)
                        self.assertEqual(self.controller.index,1)
                        self.step(.6,counts,frame_id=3)
                self.assertEqual(self.controller.index,2 if ends else 1)

    def test_right_arc_ends_on_exit_line_before_encoder_yaw_completes(self):
        # Field stop 2026-12-27 22:05: aligned on S05, but still waiting for encoder yaw.
        self.controller = self.station_controller(after_s02=False,curve_entry_advance_right_m=0.)
        with patch.object(self.controller,'observe_dynamic_curve',side_effect=[-1]+[0]*20):
            self.step(0.,(0,0),frame_id=0)
            self.step(.4,(98,60),TrackingState.LOST,False,frame_id=1)
            self.assertEqual(self.controller.index,1)
            with patch.object(self.controller,'straight_observation',return_value=(.5,-.012,.05)):
                self.step(.5,(99,60),frame_id=2)
                d = self.step(.6,(99,60),frame_id=3)
        self.assertIsNone(d.stop_reason)
        self.assertEqual(self.controller.index,2)

    def test_hidden_line_is_followed_from_memory_for_a_bounded_distance(self):
        self.controller = self.station_controller(after_s02=False)
        c = self.controller
        c.odometry_pose = (0.,0.,0.)
        c.remember_line(.04,0.)
        curvature,lateral,heading = c.remembered_line()
        self.assertLess(curvature,0)
        self.assertAlmostEqual(lateral,.04)
        c.odometry_pose = (.04,.10,0.)
        self.assertAlmostEqual(c.remembered_line()[0],0.)
        c.odometry_pose = (0.,.30,0.)
        self.assertIsNone(c.remembered_line())
        self.assertIsNotNone(c.remembered_line(end_cluster=True))
        c.odometry_pose = (0.,.45,0.)
        self.assertIsNone(c.remembered_line(end_cluster=True))

    def test_end_bars_allow_bounded_run_out_without_visible_line(self):
        c = self.station_controller(after_s02=False)
        status = dict(pending=True,confirmed_bar_count=3,ready=False,event=None,end_cluster=True)
        self.assertEqual(c.observed_marker_policy(status,0.,0.,current_support=False),(True,None))
        self.assertEqual(c.observed_marker_policy(status,.40,5.,current_support=False),(True,None))
        self.assertEqual(c.observed_marker_policy(status,.42,5.,current_support=False),(False,'observed_marker_passage_limit'))
        c = self.station_controller(after_s02=False)
        self.assertEqual(c.observed_marker_policy(dict(status,end_cluster=False),0.,0.,current_support=False),(False,None))

    def test_s04_right_bend_needs_consistent_line_and_clear_marker_detector(self):
        right = (-3.2,.025,-.32)
        for observation,bars,confirmed in ((right,0,True),(right,1,False),(None,0,False),
                                           ((3.2,-.025,.32),0,False),((-3.2,.025,-.03),0,False)):
            with self.subTest(observation=observation,bars=bars):
                self.controller = self.station_controller(after_s02=False,after_s04=True)
                with patch.object(self.controller,'straight_observation',return_value=observation):
                    self.step(0.,(0,0))
                    for i,n in enumerate((19,20,20,20,24,25),start=2):
                        self.step(.1*i,(n,n),TrackingState.DEGRADED,frame_id=i,
                                  marker_status=dict(visible_bars=bars,pending=False),marker_suspected=True)
                        self.assertEqual(self.controller.index,int(confirmed and n==25))
                if confirmed:
                    self.assertEqual(self.controller.dynamic_entry_log['source'],'S04_SUPPORTED_RIGHT')
                    self.assertEqual(self.controller.status['arc_target_pulses'],(101,53))

    def test_s04_pending_marker_cancels_supported_entry(self):
        self.controller = self.station_controller(after_s02=False,after_s04=True)
        with patch.object(self.controller,'straight_observation',return_value=(-3.2,.025,-.32)):
            self.step(0.,(0,0))
            for i in range(2,5):
                self.step(.1*i,(20,20),frame_id=i,marker_status=dict(visible_bars=0),marker_suspected=True)
            self.assertIsNotNone(self.controller.dynamic_entry)
            self.step(.5,(25,25),frame_id=5,marker_status=dict(visible_bars=0,pending=True),marker_suspected=True)
            self.assertIsNone(self.controller.dynamic_entry)
            self.assertEqual(self.controller.index,0)

    def test_svg_real_geometry(self):
        self.assertEqual([s.kind for s in self.segments],['ARC','STRAIGHT','ARC'])
        self.assertEqual([s.direction for s in self.segments],[1,0,-1])
        self.assertEqual(self.segments[1].length_m,1.)
        self.assertEqual(self.segments[1].marker_intervals_m,((.2525,.2825),(.3175,.3475),(.6525,.6825),(.7175,.7475)))
        left,right = self.segments[0].wheel_distances(.13)
        self.assertAlmostEqual(right/left,1.7027027)
        self.assertEqual(tuple(round(v/self.controller.mpp) for v in (left,right)),(57,97))

    def test_mission_discovers_turns_and_keeps_open_straight(self):
        cfg, segments = load_config(PROFILE, 'mission')
        self.controller = ExperimentalCornerController(cfg, segments, CURVES, dry_run=True, dynamic=True)
        with patch.object(self.controller, 'observe_dynamic_curve', return_value=0):
            for i in range(120):
                self.assertIsNone(self.step(i*.1,(i,i)).stop_reason)
        self.assertGreater(self.controller.segments[0].length_m,1.)
        with patch.object(self.controller, 'observe_dynamic_curve', side_effect=[1]+[0]*200):
            self.assertIsNone(self.step(12.,(120,120)).stop_reason)
            self.assertEqual(self.controller.segments[self.controller.index].kind,'ARC')
            self.assertEqual(self.controller.segments[self.controller.index].direction,1)
            for i in range(1,98):
                decision = self.step(12.+i*.1,(120+round(i*57/97),120+i),TrackingState.LOST,False,reason='line_lost')
                self.assertIsNone(decision.stop_reason)
        self.assertEqual(self.controller.segments[self.controller.index].kind,'STRAIGHT')
        with patch.object(self.controller, 'observe_dynamic_curve', return_value=-1):
            self.assertIsNone(self.step(22.,(178,218)).stop_reason)
        self.assertEqual(self.controller.segments[self.controller.index].direction,-1)

    def test_mission_curve_requires_distinct_supported_frames(self):
        cfg, segments = load_config(PROFILE,'mission')
        controller = ExperimentalCornerController(cfg,segments,CURVES,dynamic=True)
        path = SimpleNamespace(geometry=SimpleNamespace(curvature_estimate=4.,heading_error_rad=.4))
        with patch.object(controller,'late_vision_curvature',return_value=(4.,None)):
            for frame_id in (1,1,2):
                self.assertEqual(controller.observe_dynamic_curve(SimpleNamespace(frame_id=frame_id),path,0,None,None,False),0)
            self.assertEqual(controller.observe_dynamic_curve(SimpleNamespace(frame_id=3),path,0,None,None,False),1)

    def test_mission_confirmed_marker_passage_is_bounded(self):
        cfg,segments = load_config(PROFILE,'mission')
        controller = ExperimentalCornerController(cfg,segments,CURVES,dynamic=True)
        segment = segments[0]
        unconfirmed = dict(pending=True,confirmed_bar_count=0)
        confirmed = dict(pending=True,confirmed_bar_count=2)
        self.assertEqual(controller.observed_marker_policy(unconfirmed,.20,0.),(False,None))
        self.assertEqual(controller.straight_policy(segment,.20,'DEGRADED')[0],'VISION_REACQUIRE')
        active,reason = controller.observed_marker_policy(confirmed,.24,1.)
        self.assertTrue(active)
        self.assertIsNone(reason)
        active,reason = controller.observed_marker_policy(confirmed,.37,2.5)
        self.assertTrue(active)
        self.assertEqual(controller.straight_policy(segment,.37,'DEGRADED',observed_marker=active)[0],'STRAIGHT_MARKER_FALLBACK')
        self.assertEqual(controller.observed_marker_policy(confirmed,.55,3.),(False,'observed_marker_passage_limit'))
        self.assertEqual(controller.observed_marker_policy(confirmed,.40,6.1),(True,None))
        self.assertEqual(controller.observed_marker_policy(confirmed,.40,6.1,current_support=False),(False,'observed_marker_passage_limit'))
        self.assertEqual(controller.observed_marker_policy(dict(ready=True,pending=False),.55,6.2),(False,None))
        self.assertEqual(controller.observed_marker_policy(confirmed,.60,7.),(True,None))

    def test_mission_left_curve_entry_advances_five_encoder_pulses(self):
        cfg,segments = load_config(PROFILE,'mission')
        cfg.update(curve_entry_advance_left_m=.05,curve_entry_timeout_s=1.5)
        self.controller = ExperimentalCornerController(cfg,segments,CURVES,dry_run=True,dynamic=True)
        with patch.object(self.controller,'observe_dynamic_curve',side_effect=[1,0,0,0]):
            first = self.step(0.,(0,0))
            self.assertEqual(first.state,'DYNAMIC_CURVE_APPROACH')
            self.assertEqual(self.controller.index,0)
            self.assertEqual(self.controller.status['straight_alignment_source'],'ENCODER_ENTRY_HEADING')
            self.assertEqual(self.step(.5,(4,4)).state,'DYNAMIC_CURVE_APPROACH')
            self.assertEqual(self.controller.index,0)
            self.assertIsNone(self.step(.7,(5,5)).stop_reason)
            self.assertEqual(self.controller.segments[self.controller.index].kind,'ARC')
            self.assertEqual(self.controller.baseline,(5,5))
            self.assertAlmostEqual(self.controller.status['dynamic_curve_entry']['advance_m'],5*self.controller.mpp)

    def test_mission_curve_entry_timeout_and_right_curve_unchanged(self):
        cfg,segments = load_config(PROFILE,'mission')
        cfg.update(curve_entry_advance_left_m=.05,curve_entry_advance_right_m=0.,curve_entry_timeout_s=1.5)
        self.controller = ExperimentalCornerController(cfg,segments,CURVES,dry_run=True,dynamic=True)
        with patch.object(self.controller,'observe_dynamic_curve',side_effect=[1,0]):
            self.step(0.,(0,0))
            self.assertEqual(self.step(1.6,(2,2)).stop_reason,'dynamic_curve_entry_timeout')
        self.controller = ExperimentalCornerController(cfg,segments,CURVES,dry_run=True,dynamic=True)
        with patch.object(self.controller,'observe_dynamic_curve',return_value=-1):
            self.assertIsNone(self.step(0.,(0,0)).stop_reason)
            self.assertEqual(self.controller.segments[self.controller.index].direction,-1)

    def test_mission_right_curve_entry_uses_same_encoder_advance(self):
        cfg,segments = load_config(PROFILE,'mission')
        cfg.update(curve_entry_advance_left_m=.05,curve_entry_advance_right_m=.05,curve_entry_timeout_s=1.5)
        self.controller = ExperimentalCornerController(cfg,segments,CURVES,dry_run=True,dynamic=True)
        with patch.object(self.controller,'observe_dynamic_curve',side_effect=[-1,0,0]):
            self.assertEqual(self.step(0.,(0,0)).state,'DYNAMIC_CURVE_APPROACH')
            self.assertEqual(self.step(.5,(4,4)).state,'DYNAMIC_CURVE_APPROACH')
            self.assertEqual(self.controller.index,0)
            self.assertIsNone(self.step(.7,(5,5)).stop_reason)
            self.assertEqual(self.controller.segments[self.controller.index].direction,-1)
            self.assertEqual(self.controller.baseline,(5,5))
            self.assertAlmostEqual(self.controller.status['dynamic_curve_entry']['advance_m'],5*self.controller.mpp)

    def test_mission_entry_single_pulse_asymmetry_retains_calibrated_arc_goal(self):
        cfg,segments = load_config(PROFILE,'mission')
        cfg.update(curve_entry_advance_left_m=.05,curve_entry_advance_right_m=.05,
                   curve_entry_yaw_deadband_pulses=1,curve_entry_slow_remaining_m=.02)
        for direction,counts,goal in ((1,(5,6),(55,99)),(-1,(6,5),(101,53))):
            with self.subTest(direction=direction):
                self.controller = ExperimentalCornerController(cfg,segments,CURVES,dynamic=True)
                with patch.object(self.controller,'observe_dynamic_curve',side_effect=[direction,0,0]):
                    self.assertIsNone(self.step(0.,(0,0)).stop_reason)
                    self.assertEqual(self.step(.5,(4,4)).state,'DYNAMIC_CURVE_APPROACH')
                    self.assertAlmostEqual(sum(self.controller.status['target_velocity'])/2,cfg['reacquire_mps'])
                    self.assertIsNone(self.step(.7,counts).stop_reason)
                    self.assertEqual(tuple(self.controller.status['arc_target_pulses']),goal)
                    entry = self.controller.status['dynamic_curve_entry']
                    self.assertEqual(abs(entry['raw_entry_yaw_pulses']),1)
                    self.assertEqual(entry['effective_entry_yaw_pulses'],0)

    def test_mission_exit_reacquires_for_actual_distance_and_corrects_tangent(self):
        cfg,segments = load_config(PROFILE,'mission')
        self.controller = ExperimentalCornerController(cfg,segments,CURVES,dry_run=True,dynamic=True)
        self.controller.prepared = True
        self.controller.reacquiring = True
        self.controller.straight_entry_offset_m = -.08
        self.controller.dynamic_exit_heading = 0.
        self.controller.odometry_pose = (0.,0.,.15)
        with patch.object(self.controller,'observe_dynamic_curve',return_value=0):
            first = self.step(0.,(0,0),TrackingState.LOST,False,reason='line_lost')
            self.assertIsNone(first.stop_reason)
            self.assertEqual(self.controller.status['straight_alignment_source'],'ENCODER_EXIT_HEADING')
            self.assertLess(self.controller.status['vision_correction_curvature'],0.)
            self.assertAlmostEqual(sum(self.controller.status['target_velocity'])/2,cfg['reacquire_mps'])
            self.assertIsNone(self.step(.5,(6,6),TrackingState.LOST,False,reason='line_lost').stop_reason)
            self.assertEqual(self.step(1.,(12,12),TrackingState.LOST,False,reason='line_lost').stop_reason,'vision_reacquire_unavailable')

    def test_mission_physical_left_yaw_trim_preserves_center_distance_and_exit_heading(self):
        cfg,segments = load_config(PROFILE,'mission')
        cfg['curve_left_exit_yaw_trim_deg'] = 20.
        self.controller = ExperimentalCornerController(cfg,segments,CURVES,dynamic=True)
        with patch.object(self.controller,'observe_dynamic_curve',side_effect=[1]+[0]*5):
            self.assertIsNone(self.step(0.,(0,0)).stop_reason)
            self.assertEqual(tuple(self.controller.status['arc_target_pulses']),(58,97))
            self.assertAlmostEqual(self.controller.status['mission_arc_yaw_trim_deg'],20.)
            self.assertIsNone(self.step(.5,(29,48)).stop_reason)
            self.assertIsNone(self.step(1.,(58,97),TrackingState.LOST,False,reason='line_lost').stop_reason)
            self.assertEqual(self.controller.segments[self.controller.index].kind,'STRAIGHT')
            self.assertAlmostEqual(self.controller.dynamic_exit_heading,160*3.141592653589793/180)
        self.controller = ExperimentalCornerController(cfg,segments,CURVES,dynamic=True)
        with patch.object(self.controller,'observe_dynamic_curve',return_value=-1):
            self.assertIsNone(self.step(0.,(0,0)).stop_reason)
            self.assertEqual(tuple(self.controller.status['arc_target_pulses']),(101,53))

    def test_historical_marker_does_not_extend_recovery_without_current_support(self):
        cfg,segments = load_config(PROFILE,'mission')
        controller = ExperimentalCornerController(cfg,segments,CURVES,dynamic=True)
        pending = dict(pending=True,confirmed_bar_count=1,visible_bars=0)
        self.assertEqual(controller.observed_marker_policy(pending,.05,1.,current_support=False),(False,None))
        self.assertEqual(controller.observed_marker_policy(pending,.12,2.,current_support=False),(False,None))

    def test_committed_start_releases_passage_limit_for_the_next_station(self):
        cfg,segments = load_config(PROFILE,'mission')
        cfg.update(marker_passage_max_m=.35,marker_passage_max_s=9.)
        controller = ExperimentalCornerController(cfg,segments,CURVES,dynamic=True)
        bars = dict(ready=True,pending=True,confirmed_bar_count=1,event=None)
        self.assertEqual(controller.observed_marker_policy(bars,.0,0.),(True,None))
        # START is committed while the first station bar is already in view.
        self.assertEqual(controller.observed_marker_policy(dict(bars,event=dict(event='marker_observed',kind='START')),.13,2.),(False,None))
        self.assertEqual(controller.observed_marker_policy(bars,.16,2.1),(True,None))
        self.assertEqual(controller.observed_marker_policy(bars,.45,7.),(True,None))
        # Each cluster stays bounded, and a rejected one releases nothing.
        rejected = dict(bars,event=dict(event='marker_rejected'))
        self.assertEqual(controller.observed_marker_policy(rejected,.52,8.),(False,'observed_marker_passage_limit'))

    def test_mission_exit_heading_is_measured_from_arc_entry(self):
        # Field runs 2026-12-27: aligning left on the straight made the exit
        # target point outward by the same angle after the turn.
        cfg,segments = load_config(PROFILE,'mission')
        cfg['curve_left_exit_yaw_trim_deg'] = 0.
        self.controller = ExperimentalCornerController(cfg,segments,CURVES,dynamic=True)
        with patch.object(self.controller,'observe_dynamic_curve',side_effect=[0,1]+[0]*5):
            self.assertIsNone(self.step(0.,(0,0)).stop_reason)
            self.assertIsNone(self.step(.4,(6,10)).stop_reason)
            entry = self.controller.odometry_pose[2]
            self.assertGreater(entry,.2)
            left,right = self.controller.status['arc_target_pulses']
            self.assertEqual((left,right),(55,99))
            self.assertIsNone(self.step(.9,(6+left//2,10+right//2)).stop_reason)
            self.assertIsNone(self.step(1.4,(6+left,10+right),TrackingState.LOST,False,reason='line_lost').stop_reason)
            self.assertEqual(self.controller.segments[self.controller.index].kind,'STRAIGHT')
            self.assertAlmostEqual(self.controller.dynamic_exit_heading,entry+3.141592653589793)
            self.assertLess(abs(self.controller.dynamic_exit_heading-self.controller.odometry_pose[2]),.04)

    def test_mission_right_yaw_trim_has_independent_goal_and_exit_heading(self):
        cfg,segments = load_config(PROFILE,'mission')
        cfg.update(curve_left_exit_yaw_trim_deg=20.,curve_right_exit_yaw_trim_deg=10.)
        self.controller = ExperimentalCornerController(cfg,segments,CURVES,dynamic=True)
        with patch.object(self.controller,'observe_dynamic_curve',side_effect=[-1]+[0]*5):
            self.assertIsNone(self.step(0.,(0,0)).stop_reason)
            self.assertEqual(tuple(self.controller.status['arc_target_pulses']),(99,54))
            self.assertAlmostEqual(self.controller.status['mission_arc_yaw_trim_deg'],10.)
            self.assertIsNone(self.step(.5,(49,27)).stop_reason)
            self.assertIsNone(self.step(1.,(99,54),TrackingState.LOST,False,reason='line_lost').stop_reason)
            self.assertEqual(self.controller.segments[self.controller.index].kind,'STRAIGHT')
            self.assertAlmostEqual(self.controller.dynamic_exit_heading,-170*3.141592653589793/180)

    def test_two_arc_route_simulation_with_soft_faults(self):
        self.assertEqual(self.step(0,(0,0)).state,'ARC_FOLLOW')
        for i in range(1,56):
            counts=(i,round(i*99/55))
            decision=self.step(i*.12,counts,TrackingState.LOST,False,reason='line_lost')
            if i<55:
                self.assertEqual(decision.state,'ARC_FALLBACK')
                self.assertTrue(any(decision.target_pwm))
        self.assertEqual(decision.state,'STRAIGHT_MARKER_FALLBACK')
        self.assertEqual(self.controller.index,1)
        base=(55,99)
        start=55*.12
        self.assertEqual(self.step(start+.12,base).state,'VISION_REACQUIRE')
        for i in range(1,99):
            decision=self.step(start+.12+i*.12,(base[0]+i,base[1]+i))
        self.assertEqual(self.controller.index,2)
        base=(153,197)
        start+=.12+98*.12
        for i in range(1,102):
            counts=(base[0]+i,base[1]+round(i*53/101))
            decision=self.step(start+i*.12,counts,TrackingState.DEGRADED,False,reason='insufficient_fit_confidence')
        self.assertEqual(decision.stop_reason,'experimental_route_complete')
        self.assertEqual(decision.target_pwm,(0,0))

    def test_hardware_faults_override_fallback(self):
        for counts,age,state,fault,expected in (((0,2),0,SerialState.ARMED,'NONE','encoder_counter_regression'),
            ((2,2),.51,SerialState.ARMED,'NONE','encoder_telemetry_missing'),
            ((2,2),0,SerialState.FAULT,'NONE','serial_fault'),((2,2),0,SerialState.ARMED,'LEFT_STALL','LEFT_STALL')):
            with self.subTest(expected=expected):
                self.controller=ExperimentalCornerController(self.cfg,self.segments,CURVES)
                self.step(0,(0,0))
                self.step(.2,(1,1),TrackingState.LOST,False)
                result=self.step(.4,counts,TrackingState.LOST,False,age=age,serial=state,fault=fault)
                self.assertEqual(result.stop_reason,expected)
                self.assertEqual(result.target_pwm,(0,0))
                self.assertEqual(self.controller.status['hardware_fault_reason'],expected)

    def test_reacquire_requires_consecutive_frames_after_arc(self):
        self.controller = ExperimentalCornerController(self.cfg,self.segments,CURVES,dry_run=True)
        self.step(0,(0,0),serial=SerialState.LOCKED)
        self.step(6,(66,106),TrackingState.DEGRADED,False,serial=SerialState.LOCKED)
        self.assertEqual(self.controller.status['completed_segments'][0]['actual_pulses'],(66,106))
        self.assertEqual(self.step(6.03,(66,106),serial=SerialState.LOCKED).state,'VISION_REACQUIRE')
        result = self.step(6.06,(66,106),TrackingState.DEGRADED,False,serial=SerialState.LOCKED)
        self.assertEqual(result.state,'STRAIGHT_MARKER_FALLBACK')
        self.assertEqual(self.controller.status['reacquire_good_frames'],0)
        for i in range(1,6):
            self.assertEqual(self.step(6.06+i*.03,(67,107),serial=SerialState.LOCKED).state,'VISION_REACQUIRE')
        self.assertEqual(self.step(6.24,(68,108),serial=SerialState.LOCKED).state,'STRAIGHT_FOLLOW')

    def test_arc_does_not_complete_at_135_degrees(self):
        self.controller = ExperimentalCornerController(self.cfg,self.segments,CURVES,dry_run=True)
        self.step(0,(0,0),serial=SerialState.LOCKED)
        result=self.step(6,(69,99),TrackingState.LOST,False,serial=SerialState.LOCKED)
        self.assertEqual(result.state,'ARC_FALLBACK')
        self.assertEqual(self.controller.status['arc_effective_target_pulses'],(69,109))
        self.assertEqual(self.controller.status['arc_yaw_deg'],135.)
        self.assertEqual(result.target_pwm[0],0)
        self.assertEqual(self.step(7,(69,109),serial=SerialState.LOCKED).state,'VISION_REACQUIRE')

    def test_arc_yaw_correction_is_bounded(self):
        self.controller = ExperimentalCornerController(self.cfg,self.segments,CURVES,dry_run=True)
        self.step(0,(0,0),serial=SerialState.LOCKED)
        self.assertEqual(self.step(6,(80,116),serial=SerialState.LOCKED).stop_reason,'arc_yaw_correction_distance_limit')

    def test_measured_approach_excluded_from_arc_counts(self):
        cfg,segments=load_config(PROFILE,'corner1',approach_mm=200)
        self.controller=ExperimentalCornerController(cfg,segments,CURVES,dry_run=True)
        self.assertEqual(self.step(0,(0,0),serial=SerialState.LOCKED).state,'APPROACH')
        self.assertEqual(self.step(1,(19,19),serial=SerialState.LOCKED).state,'APPROACH')
        self.assertEqual(self.step(2,(20,21),serial=SerialState.LOCKED).state,'ARC_FOLLOW')
        self.assertEqual(self.controller.status['arc_travelled_pulses'],(0,1))
        self.assertEqual(self.controller.status['segment_baseline_counts'],(20,20))
        self.assertEqual(self.step(8,(77,117),serial=SerialState.LOCKED).stop_reason,'experimental_route_complete')
        self.assertEqual(self.controller.status['completed_segments'][-1]['actual_pulses'],(57,97))

    def test_asymmetric_approach_reaches_center_distance_even_during_soft_fault(self):
        cfg,segments=load_config(PROFILE,'corner1',approach_mm=200)
        self.controller=ExperimentalCornerController(cfg,segments,CURVES,dry_run=True)
        self.step(0,(0,0),serial=SerialState.LOCKED)
        self.step(1,(17,19),serial=SerialState.LOCKED)
        result=self.step(2,(19,21),TrackingState.DEGRADED,False,serial=SerialState.LOCKED)
        self.assertEqual(result.state,'ARC_FALLBACK')
        self.assertEqual(self.controller.status['segment_baseline_counts'],(19,21))
        self.assertEqual(self.controller.status['arc_entry_yaw_deg'],9.)
        self.assertEqual(self.controller.status['arc_target_pulses'],(54,92))
        self.assertEqual(self.step(12,(88,127),serial=SerialState.LOCKED).stop_reason,'experimental_route_complete')

    def test_approach_soft_fault_does_not_stop_before_first_pulse(self):
        cfg,segments=load_config(PROFILE,'corner2',approach_mm=200)
        self.controller=ExperimentalCornerController(cfg,segments,CURVES,dry_run=True)
        self.assertEqual(self.step(0,(0,0),serial=SerialState.LOCKED).state,'APPROACH')
        self.assertEqual(self.step(.045,(0,0),TrackingState.DEGRADED,False,serial=SerialState.LOCKED).state,'APPROACH_FALLBACK')
        self.assertEqual(self.step(2,(20,20),TrackingState.LOST,False,serial=SerialState.LOCKED).state,'ARC_FALLBACK')
        self.assertEqual(self.step(9,(117,77),TrackingState.LOST,False,serial=SerialState.LOCKED).stop_reason,'experimental_route_complete')

    def test_reacquire_distance_is_bounded(self):
        segments=(self.segments[0],replace(self.segments[1],marker_intervals_m=()),self.segments[2])
        self.controller = ExperimentalCornerController(self.cfg,segments,CURVES,dry_run=True)
        self.step(0,(0,0),serial=SerialState.LOCKED)
        self.step(6,(57,97),TrackingState.DEGRADED,False,serial=SerialState.LOCKED)
        result=self.step(7,(69,109),TrackingState.LOST,False,serial=SerialState.LOCKED)
        self.assertEqual(result.stop_reason,'vision_reacquire_unavailable')

    def test_expected_marker_windows_allow_bounded_straight_fallback(self):
        self.controller=ExperimentalCornerController(self.cfg,self.segments,CURVES,dry_run=True)
        self.step(0,(0,0),serial=SerialState.LOCKED)
        self.step(6,(57,97),TrackingState.LOST,False,serial=SerialState.LOCKED)
        for n in (12,25,30):
            result=self.step(6+n/10,(57+n,97+n),TrackingState.LOST,False,serial=SerialState.LOCKED)
            self.assertEqual(result.state,'STRAIGHT_MARKER_FALLBACK')
        self.assertEqual(self.step(9.4,(91,131),TrackingState.LOST,False,serial=SerialState.LOCKED).state,'VISION_REACQUIRE')
        self.assertEqual(self.step(9.9,(96,136),TrackingState.LOST,False,serial=SerialState.LOCKED).state,'STRAIGHT_MARKER_FALLBACK')
        self.step(13.5,(132,172),TrackingState.LOST,False,serial=SerialState.LOCKED)
        self.assertEqual(self.step(14.7,(144,184),TrackingState.LOST,False,serial=SerialState.LOCKED).state,'STRAIGHT_ARC_APPROACH')
        self.assertEqual(self.step(16,(155,195),TrackingState.LOST,False,serial=SerialState.LOCKED).state,'ARC_FALLBACK')

    def test_marker_only_route_is_bounded_and_stops_explicitly(self):
        cfg,segments=load_config(PROFILE,'marker',approach_mm=600)
        self.assertEqual(len(segments),1)
        self.assertEqual(segments[0].kind,'APPROACH')
        self.controller=ExperimentalCornerController(cfg,segments,CURVES)
        self.step(0,(0,0))
        self.step(.2,(1,1))
        decision=self.controller.stop('marker_stop')
        self.assertEqual(decision.stop_reason,'marker_stop')
        self.assertEqual(decision.target_pwm,(0,0))
        self.assertEqual(self.step(.3,(1,1)).target_pwm,(0,0))
        with self.assertRaises(ValueError):
            load_config(PROFILE,'marker',approach_mm=1200)

    def test_startup_count_progress_and_stall(self):
        self.assertGreater(min(self.step(0,(0,0)).target_pwm),0)
        self.assertNotEqual(self.step(.8,(0,0),TrackingState.LOST,False).target_pwm,(0,0))
        self.assertEqual(self.step(1.01,(0,0)).stop_reason,'encoder_startup_no_progress')
        self.controller=ExperimentalCornerController(self.cfg,self.segments,CURVES)
        self.step(0,(0,0)); self.step(.2,(1,1))
        self.assertEqual(self.step(2.71,(1,4),TrackingState.LOST,False).stop_reason,'left_stall')

    def test_measured_startup_kick_then_settle_then_feedback(self):
        controller=ExperimentalCornerController(self.cfg,self.segments,CURVES)
        self.assertEqual(controller.motor_duty((.10,.12),0,0),(220,220))
        self.assertEqual(controller.startup_phase,['KICK','KICK'])
        self.assertEqual(controller.motor_duty((.10,0.),.2,.2)[1],0)
        settled=controller.motor_duty((.10,.12),.2,.45)
        self.assertLess(settled[0],220)
        self.assertEqual(settled[1],220)
        self.assertEqual(controller.startup_phase,['SETTLE','KICK'])
        controller.actual=(.1,.12)
        controller.motor_duty((.10,.12),.2,1.1)
        self.assertEqual(controller.startup_phase,['FEEDBACK','FEEDBACK'])

    def test_arc_entry_boost_and_underturn_feedback_are_mirrored(self):
        for selection,direction in (('corner1',1),('corner2',-1)):
            cfg,segments=load_config(PROFILE,selection,approach_mm=200)
            self.controller=ExperimentalCornerController(cfg,segments,CURVES)
            self.step(0,(0,0))
            self.step(.5,(7,7))
            self.step(1,(20,20))
            status=self.controller.status
            outside=1 if direction==1 else 0
            inside=1-outside
            self.assertEqual(status['arc_steering_boost_per_m'],2.5)
            self.assertGreater(status['target_velocity'][outside]/status['target_velocity'][inside],1.9)
            self.assertGreater(status['arc_pwm_trim'][outside],0)
            self.assertLess(status['arc_pwm_trim'][inside],0)
            self.step(1.5,(26,26),TrackingState.LOST,False)
            self.assertGreater(self.controller.status['arc_steering_boost_per_m'],2.5)
            self.assertGreater(self.controller.status['arc_progress_yaw_error_deg'],0)
            self.assertGreater(self.controller.status['arc_yaw_pwm_adjustment'],0)
            self.assertLessEqual(self.controller.status['arc_yaw_pwm_adjustment'],12)
            self.assertGreater(self.controller.status['arc_pwm_trim'][outside],cfg['arc_outer_pwm_boost'])
            self.assertLess(self.controller.status['arc_pwm_trim'][inside],-cfg['arc_inner_pwm_trim'])
            arc=segments[1]
            nominal=tuple(round(x/self.controller.mpp) for x in arc.wheel_distances(self.controller.effective_wheelbase(arc)))
            progress=(21,40) if direction==1 else (40,21)
            boost,_,_=self.controller.arc_steering_boost(arc,progress,nominal)
            self.assertLess(boost,.25)

    def test_inner_overspeed_and_yaw_correction_are_mirrored(self):
        for selection,direction in (('corner1',1),('corner2',-1)):
            cfg,segments=load_config(PROFILE,selection)
            self.controller=ExperimentalCornerController(cfg,segments,CURVES)
            self.step(0,(0,0))
            self.step(.75,(8,8),TrackingState.LOST,False)
            status=self.controller.status
            inside = 0 if direction > 0 else 1
            outside = 1-inside
            self.assertGreater(status['arc_progress_yaw_error_deg'],0)
            self.assertGreater(status['arc_inside_trim'],0)
            self.assertGreater(status['arc_outside_yaw_pwm'],0)
            self.assertLessEqual(status['arc_outside_yaw_pwm'],20)
            self.assertGreater(status['arc_pwm_trim'][outside],0)
            self.assertLessEqual(status['arc_pwm_trim'][inside],-status['arc_inside_trim']-status['arc_outside_yaw_pwm'])

    def test_late_arc_vision_confirms_fresh_black_support_and_rejects_colored_stripe(self):
        cfg,segments=load_config(PROFILE,'corner2')
        self.controller=ExperimentalCornerController(cfg,segments,CURVES)
        self.step(0,(0,0))
        self.step(.2,(1,1))
        black=np.full((240,320,3),230,dtype=np.uint8)
        black[:,200:264]=25
        colored=black.copy()
        colored[:,200:264]=[20,30,230]
        rows=tuple(ScanlineResult(y,ScanlineState.NORMAL_LINE,200,263,231.5,64,.9) for y in (24,48,72,96))
        def plan(frame_id,t,frame):
            motion=MotionCommand(frame_id,t,True,CommandState.REDUCED_SPEED,target_curvature=-2.,confidence=.8)
            vision=SimpleNamespace(frame_id=frame_id,tracking_state=TrackingState.DEGRADED,reason=None,scanline_results=rows)
            point=SimpleNamespace(right=.04,forward=.18,distance=np.hypot(.04,.18),coordinate_space=CoordinateSpace.GROUND_SPACE)
            geometry=SimpleNamespace(geometry_confidence=.8,heading_error_rad=0.,coordinate_space=CoordinateSpace.GROUND_SPACE,centerline_points=[
                SimpleNamespace(row=r.y,partial=False) for r in rows])
            path=SimpleNamespace(command=motion,lookahead=point,geometry=geometry,
                                 lookahead_debug=SimpleNamespace(target_confidence=.8,target_support_rows=(48,72)))
            enc={'left_count':55,'right_count':34,'left_valid':False,'right_valid':False}
            tel={'fault':'NONE','armed':True}
            return self.controller.plan(vision,path,t,SerialState.ARMED,encoder_sample=(t,enc),
                                        telemetry_sample=(t,tel),frame=frame,expected_width=64.)
        self.assertEqual(plan(2,3.,black).state,'ARC_FALLBACK')
        self.assertEqual(plan(2,3.05,black).state,'ARC_FALLBACK')
        self.assertEqual(plan(3,3.1,black).state,'ARC_FALLBACK')
        self.assertEqual(plan(4,3.2,black).state,'ARC_VISION_ALIGN')
        self.assertEqual(self.controller.status['right_arc_outer_yaw_pwm'],0)
        self.assertTrue(self.controller.status['late_vision_confirmed'])
        self.assertEqual(plan(5,3.3,colored).state,'ARC_FALLBACK')
        self.assertEqual(self.controller.status['late_vision_frames'],0)
        self.assertEqual(self.controller.status['late_vision_rejection'],'black_line_support_missing')

    def test_right_edge_alignment_uses_observed_stripe_before_full_lookahead(self):
        cfg,segments=load_config(PROFILE,'corner2')
        self.controller=ExperimentalCornerController(cfg,segments,CURVES)
        self.step(0,(0,0))
        self.step(.2,(1,1))
        frame=np.full((240,320,3),230,dtype=np.uint8)
        rows=(ScanlineResult(215,ScanlineState.NORMAL_LINE,220,289,254.5,70,.9),
              ScanlineResult(191,ScanlineState.NORMAL_LINE,234,305,269.5,72,.9),
              ScanlineResult(143,ScanlineState.PARTIAL_LINE,270,None,300.,None,.57))
        for row in rows:
            frame[row.y,row.left_edge:(row.right_edge+1 if row.right_edge is not None else 320)]=25
        geometry=SimpleNamespace(geometry_confidence=.5,coordinate_space=CoordinateSpace.GROUND_SPACE,
            centerline_points=[SimpleNamespace(row=215,image_x=254.5,right=.045,forward=.105,partial=False),
                               SimpleNamespace(row=191,image_x=269.5,right=.052,forward=.117,partial=False)])
        def plan(frame_id,t,img):
            motion=MotionCommand(frame_id,t,False,CommandState.STOP,stop_reason='lookahead_unavailable')
            vision=SimpleNamespace(frame_id=frame_id,tracking_state=TrackingState.DEGRADED,reason=None,scanline_results=rows)
            path=SimpleNamespace(command=motion,lookahead=None,lookahead_debug=None,geometry=geometry)
            enc={'left_count':17,'right_count':11,'left_valid':False,'right_valid':False}
            return self.controller.plan(vision,path,t,SerialState.ARMED,encoder_sample=(t,enc),
                telemetry_sample=(t,{'fault':'NONE','armed':True}),frame=img,expected_width=64.)
        self.assertEqual(plan(2,1.0,frame).state,'ARC_FALLBACK')
        self.assertEqual(plan(3,1.1,frame).state,'ARC_EDGE_ALIGN')
        self.assertEqual(self.controller.status['late_vision_source'],'RIGHT_EDGE')
        self.assertGreater(self.controller.status['target_velocity'][0],self.controller.status['target_velocity'][1])
        colored=frame.copy()
        colored[143,270:]=[20,30,230]
        self.assertEqual(plan(4,1.2,colored).state,'ARC_FALLBACK')

    def test_straight_length_accounts_for_arc_endpoint_displacement(self):
        cfg,segments=load_config(PROFILE,'both')
        self.controller=ExperimentalCornerController(cfg,segments,CURVES)
        self.step(0,(0,0))
        self.step(.2,(1,1))
        self.controller.odometry_pose=(0.,.05,0.)
        result=self.step(5.,(55,99),TrackingState.LOST,False)
        self.assertEqual(result.state,'VISION_REACQUIRE')
        self.assertAlmostEqual(self.controller.straight_entry_offset_m,.05)
        self.assertEqual(self.controller.status['arc_target_pulses'],(103,103))
        self.assertEqual(self.controller.segments[1].length_m,1.)

    def test_straight_stall_assist_keeps_stall_protection(self):
        cfg,segments=load_config(PROFILE,'both')
        self.controller=ExperimentalCornerController(cfg,segments,CURVES)
        self.controller.index=1
        self.step(0,(0,0))
        self.step(.2,(1,1))
        result=self.step(.6,(1,1),TrackingState.LOST,False)
        self.assertEqual(self.controller.status['straight_stall_assist'],[210,210])
        self.assertGreaterEqual(min(result.target_pwm),210)
        self.assertEqual(self.step(2.71,(1,1),TrackingState.LOST,False).stop_reason,'left_stall')

    def test_straight_stall_assist_does_not_stop_on_one_delayed_encoder_pulse(self):
        cfg,segments=load_config(PROFILE,'both')
        self.controller=ExperimentalCornerController(cfg,segments,CURVES)
        self.controller.index=1
        self.step(0,(0,0))
        self.step(.2,(1,1))
        result=self.step(.9,(1,5),TrackingState.LOST,False)
        self.assertIsNone(result.stop_reason)
        self.assertGreaterEqual(result.target_pwm[0],210)
        self.assertEqual(self.controller.status['straight_stall_assist'],[220,0])

    def test_stalled_wheels_get_stepped_torque_until_first_pulse(self):
        # Field runs 2026-12-28 11:33 and 11:53: both wheels stood still at PWM 210.
        cfg,segments=load_config(PROFILE,'both')
        self.controller=ExperimentalCornerController(cfg,segments,CURVES)
        self.controller.index=1
        self.step(0,(0,0))
        self.step(.2,(1,1))
        assist=[self.step(t,(1,1),TrackingState.LOST,False).target_pwm[0] for t in (.6,.9,1.2,1.5,2.4)]
        self.assertEqual(assist,sorted(assist))
        self.assertEqual(assist[-1],240)
        self.step(2.5,(2,2),TrackingState.LOST,False)
        self.assertEqual(self.controller.status['straight_stall_assist'],[0,0])

    def test_unanswered_steering_increases_wheel_difference(self):
        c=self.station_controller(after_s02=False)
        c.odometry_pose=(0.,0.,0.)
        self.assertEqual(c.straight_yaw_trim(-3.,.2),0)
        trims=[]
        for i in range(1,9):
            c.odometry_pose=(0.,.015*i,0.)
            trims.append(c.straight_yaw_trim(-3.,.2))
        self.assertTrue(all(b<=a for a,b in zip(trims,trims[1:])))
        self.assertLess(trims[-1],-8)
        self.assertGreaterEqual(trims[-1],-24)
        # Opposite correction or a responding body removes the extra difference.
        c.odometry_pose=(0.,.135,-.5)
        self.assertEqual(c.straight_yaw_trim(-3.,.2),0)

    def test_straight_alignment_uses_verified_normal_rows_even_at_marker(self):
        cfg,segments=load_config(PROFILE,'both')
        self.controller=ExperimentalCornerController(cfg,segments,CURVES)
        self.controller.index=1
        self.step(0,(0,0))
        self.step(.2,(1,1))
        frame=np.full((240,320,3),230,dtype=np.uint8)
        frame[:,200:264]=25
        rows=tuple(ScanlineResult(y,ScanlineState.NORMAL_LINE,200,263,231.5,64,.9) for y in (24,48,72,96))
        def plan(t,marker=False,img=frame):
            motion=MotionCommand(2,t,True,CommandState.FOLLOW,target_curvature=-2.,confidence=.8)
            vision=SimpleNamespace(frame_id=2,tracking_state=TrackingState.TRACKING,reason=None,scanline_results=rows)
            point=SimpleNamespace(right=.05,forward=.18,distance=np.hypot(.05,.18),coordinate_space=CoordinateSpace.GROUND_SPACE)
            geometry=SimpleNamespace(geometry_confidence=.8,heading_error_rad=0.,coordinate_space=CoordinateSpace.GROUND_SPACE,centerline_points=[
                SimpleNamespace(row=r.y,partial=False,right=.05,forward=.23-r.y*.00047,quality=.9) for r in rows])
            path=SimpleNamespace(command=motion,lookahead=point,geometry=geometry,
                                 lookahead_debug=SimpleNamespace(target_confidence=.8,target_support_rows=(48,72)))
            enc={'left_count':5,'right_count':5,'left_valid':False,'right_valid':False}
            return self.controller.plan(vision,path,t,SerialState.ARMED,encoder_sample=(t,enc),
                telemetry_sample=(t,{'fault':'NONE','armed':True}),marker_suspected=marker,frame=img,expected_width=64.)
        self.assertEqual(plan(.8).state,'STRAIGHT_VISION_ALIGN')
        self.assertGreater(self.controller.status['target_velocity'][0],self.controller.status['target_velocity'][1])
        self.assertGreater(self.controller.status['arc_pwm_trim'][0],0)
        self.assertLess(self.controller.status['arc_pwm_trim'][1],0)
        self.assertEqual(plan(.9,True).state,'STRAIGHT_VISION_ALIGN')
        colored=frame.copy()
        colored[:,200:264]=[20,30,230]
        self.assertNotEqual(plan(1.,True,colored).state,'STRAIGHT_VISION_ALIGN')

    def test_left_edge_alignment_mirrors_right_edge_evidence(self):
        cfg,segments=load_config(PROFILE,'corner1')
        self.controller=ExperimentalCornerController(cfg,segments,CURVES)
        frame=np.full((240,320,3),230,dtype=np.uint8)
        rows=(ScanlineResult(215,ScanlineState.NORMAL_LINE,30,99,64.5,70,.9),
              ScanlineResult(191,ScanlineState.NORMAL_LINE,14,85,49.5,72,.9),
              ScanlineResult(143,ScanlineState.PARTIAL_LINE,None,49,19.,None,.57))
        for row in rows:
            frame[row.y,(row.left_edge or 0):row.right_edge+1]=25
        geometry=SimpleNamespace(coordinate_space=CoordinateSpace.GROUND_SPACE,
            centerline_points=[SimpleNamespace(row=215,image_x=64.5,right=-.045,forward=.105,partial=False),
                               SimpleNamespace(row=191,image_x=49.5,right=-.052,forward=.117,partial=False)])
        vision=SimpleNamespace(frame_id=1,tracking_state=TrackingState.DEGRADED,reason=None,scanline_results=rows)
        path=SimpleNamespace(command=MotionCommand(1,1.,False,CommandState.STOP),geometry=geometry)
        curvature=self.controller.edge_curvature(vision,path,1.,False,frame,64.,1)
        self.assertGreater(curvature,4.)
        self.assertLessEqual(curvature,8.)
        self.assertIsNone(self.controller.edge_curvature(vision,path,1.,False,frame,64.,-1))

    def test_right_late_arc_adds_balanced_trim_only_when_heading_lags(self):
        cfg,segments=load_config(PROFILE,'corner2')
        self.controller=ExperimentalCornerController(cfg,segments,CURVES)
        self.step(0,(0,0))
        self.step(.2,(1,1))
        self.step(4.,(58,38),TrackingState.LOST,False)
        status=self.controller.status
        self.assertTrue(status['right_arc_exit_slow'])
        self.assertGreater(status['right_arc_late_yaw_pwm'],0)
        self.assertLessEqual(status['right_arc_late_yaw_pwm'],12)
        self.assertLess(sum(status['target_velocity'])/2,cfg['cruise_mps'])
        self.step(4.2,(79,40),TrackingState.LOST,False)
        self.assertEqual(self.controller.status['right_arc_late_yaw_pwm'],0)

    def test_right_exit_reduces_speed_and_avoids_restarting_kick(self):
        cfg,segments=load_config(PROFILE,'corner2')
        self.controller=ExperimentalCornerController(cfg,segments,CURVES)
        self.step(0,(0,0))
        self.step(.2,(1,1))
        self.step(6,(90,55),TrackingState.LOST,False)
        self.assertTrue(self.controller.status['right_arc_exit_slow'])
        self.assertTrue(self.controller.status['right_arc_terminal_creep'])
        self.assertGreater(self.controller.status['pwm'][1],0)
        self.assertEqual(self.controller.status['right_arc_outer_yaw_pwm'],0)
        self.step(6.1,(101,55),TrackingState.LOST,False)
        # Overshoot the heading with the right wheel still at its previous count.
        self.step(6.2,(104,55),TrackingState.LOST,False)
        self.assertEqual(self.controller.status['wheel_startup_phase'][1],'FEEDBACK')
        self.assertLess(self.controller.status['pwm'][1],cfg['startup_kick_pwm'])

    def test_loaded_right_arc_uses_provisional_effective_yaw_scale(self):
        cfg,segments=load_config(PROFILE,'corner2')
        self.controller=ExperimentalCornerController(cfg,segments,CURVES)
        self.step(0,(0,0))
        self.step(.2,(1,1))
        decision=self.step(6,(97,57),TrackingState.LOST,False)
        self.assertEqual(decision.state,'ARC_FALLBACK')
        self.assertAlmostEqual(self.controller.status['arc_total_yaw_deg'],-150.)
        self.assertAlmostEqual(self.controller.status['arc_raw_encoder_yaw_deg'],-180.)
        self.assertEqual(self.controller.status['arc_target_pulses'],(101,53))
        self.assertEqual(self.controller.status['effective_wheelbase_m'],.156)
        self.assertGreater(self.controller.status['target_velocity'][0],0.)
        self.assertEqual(ExperimentalCornerController(cfg,segments,dry_run=True).effective_wheelbase(segments[0]),.13)

    def test_right_corner_exit_advance_is_bounded_and_preserves_reference(self):
        cfg,segments=load_config(PROFILE,'corner2')
        self.controller=ExperimentalCornerController(cfg,segments,CURVES)
        self.step(0,(0,0))
        self.step(.2,(1,1))
        self.controller.odometry_pose=(.02,.075,0.)
        decision=self.step(6,(101,53),TrackingState.LOST,False)
        self.assertEqual(decision.state,'EXIT_ADVANCE')
        self.assertEqual(self.controller.status['exit_alignment_source'],'ODOMETRY')
        self.assertGreater(self.controller.status['exit_lateral_error_m'],0)
        self.assertGreater(self.controller.status['target_velocity'][0],self.controller.status['target_velocity'][1])
        self.assertGreater(self.controller.status['arc_pwm_trim'][0],0)
        self.assertLess(self.controller.status['arc_pwm_trim'][1],0)
        self.assertAlmostEqual(self.controller.exit_advance_m,7*self.controller.mpp)
        self.assertAlmostEqual(self.controller.status['svg_reference_pose_m_rad'][1],0.)
        self.assertLessEqual(self.controller.exit_advance_m,cfg['arc_exit_advance_max_m'])
        decision=self.step(7,(108,60),TrackingState.LOST,False)
        self.assertEqual(decision.stop_reason,'experimental_route_complete')
        self.assertEqual(decision.target_pwm,(0,0))

    def test_terminal_creep_uses_loaded_pwm_floor_when_inner_wheel_too_slow(self):
        cfg,segments=load_config(PROFILE,'corner2')
        curves=(((185,.04),(200,.13),(220,.26)),((185,.036),(200,.135),(220,.267)))
        self.controller=ExperimentalCornerController(cfg,segments,curves)
        self.step(0,(0,0))
        self.step(.2,(1,1))
        self.step(6,(96,54),TrackingState.LOST,False)
        result=self.step(6.1,(96,54),TrackingState.LOST,False)
        self.assertTrue(self.controller.status['arc_terminal_creep'])
        self.assertEqual(self.controller.status['terminal_pwm_floor'][1],185)
        self.assertGreaterEqual(result.target_pwm[1],185)
        self.assertEqual(self.step(8.6,(96,54),TrackingState.LOST,False).stop_reason,'left_stall')

    def test_left_corner_exit_advance_and_terminal_creep_mirror(self):
        cfg,segments=load_config(PROFILE,'corner1')
        self.controller=ExperimentalCornerController(cfg,segments,CURVES)
        self.step(0,(0,0))
        self.step(.2,(1,1))
        self.step(6,(55,90),TrackingState.LOST,False)
        self.assertTrue(self.controller.status['arc_terminal_creep'])
        self.assertGreater(self.controller.status['target_velocity'][0],0)
        self.assertGreater(self.controller.status['target_velocity'][1],self.controller.status['target_velocity'][0])
        self.controller=ExperimentalCornerController(cfg,segments,CURVES)
        self.step(0,(0,0))
        self.step(.2,(1,1))
        self.controller.odometry_pose=(-.02,.075,0.)
        decision=self.step(6,(55,99),TrackingState.LOST,False)
        self.assertEqual(decision.state,'EXIT_ADVANCE')
        self.assertEqual(self.controller.segments[-1].direction,1)
        self.assertGreater(self.controller.status['target_velocity'][1],self.controller.status['target_velocity'][0])
        self.assertEqual(self.step(7,(62,106),TrackingState.LOST,False).stop_reason,'experimental_route_complete')

    def test_right_corner_exit_advance_refuses_excess_displacement(self):
        cfg,segments=load_config(PROFILE,'corner2')
        self.controller=ExperimentalCornerController(cfg,segments,CURVES)
        self.step(0,(0,0))
        self.step(.2,(1,1))
        self.controller.odometry_pose=(0.,.12,0.)
        result=self.step(6,(101,53),TrackingState.LOST,False)
        self.assertEqual(result.stop_reason,'arc_exit_advance_distance_limit')
        self.assertEqual(result.target_pwm,(0,0))

    def test_approach_heading_correction_opposes_encoder_drift(self):
        cfg,segments=load_config(PROFILE,'corner1',approach_mm=200)
        self.controller=ExperimentalCornerController(cfg,segments,CURVES)
        self.step(0,(0,0))
        self.step(.7,(5,8))
        self.assertEqual(self.controller.status['arc_pwm_trim'],[9,-9])

    def test_exit_boost_only_when_late_arc_is_behind_expected_yaw(self):
        arc=self.segments[0]
        self.assertEqual(self.controller.arc_steering_boost(arc,(50,79),(51,87))[2],0.)
        self.controller=ExperimentalCornerController(dict(self.cfg,arc_exit_boost_curvature=1.),self.segments,CURVES)
        boost,_,extra=self.controller.arc_steering_boost(arc,(12,16),(51,87))
        self.assertEqual(extra,0.)
        boost,deficit,extra=self.controller.arc_steering_boost(arc,(50,79),(51,87))
        self.assertGreater(extra,.5)
        self.assertGreater(deficit,0.)
        self.assertLessEqual(boost,3.)
        _,_,extra=self.controller.arc_steering_boost(arc,(44,80),(51,87))
        self.assertEqual(extra,0.)

    def test_field_completes_at_exact_encoder_turn_not_one_pulse_short(self):
        cfg,segments=load_config(PROFILE,'corner1')
        self.controller=ExperimentalCornerController(cfg,segments,CURVES)
        self.step(0,(0,0))
        self.step(.2,(1,2))
        result=self.step(6,(56,99),TrackingState.LOST,False)
        self.assertEqual(result.state,'ARC_FALLBACK')
        self.assertEqual(self.controller.status['arc_effective_target_pulses'],(56,100))
        result=self.step(6.2,(56,100),TrackingState.LOST,False)
        self.assertEqual(result.stop_reason,'experimental_route_complete')
        self.assertAlmostEqual(self.controller.status['arc_total_yaw_deg'],180.)

    def test_reference_pose_uses_svg_arc_geometry(self):
        cfg,segments=load_config(PROFILE,'corner1',approach_mm=200)
        controller=ExperimentalCornerController(cfg,segments,CURVES)
        controller.index=1
        x,y,heading=controller.reference_pose(1.)
        self.assertAlmostEqual(x,-.5)
        self.assertAlmostEqual(y,.2)
        self.assertAlmostEqual(heading,3.141592653589793)

    def test_no_calibration_means_locked_and_dry_run_never_sends_pwm(self):
        self.controller=ExperimentalCornerController(self.cfg,self.segments)
        self.assertEqual(self.step(0,(0,0),serial=SerialState.LOCKED).stop_reason,'feedforward_calibration_required')
        self.controller=ExperimentalCornerController(self.cfg,self.segments,dry_run=True)
        self.assertEqual(self.step(0,(0,0),serial=SerialState.LOCKED).target_pwm,(0,0))
        self.assertEqual(self.step(.2,(1,2),TrackingState.LOST,False,serial=SerialState.LOCKED).state,'ARC_FALLBACK')

    def test_camera_reader_does_not_block_control_when_capture_stalls(self):
        ready, closed = Event(), Event()
        class Camera:
            def capture(self):
                ready.wait()
                return 'frame'
            def close(self):
                closed.set()
        reader = ExperimentalCameraReader(Camera())
        try:
            with self.assertRaises(CameraError):
                reader.capture()
            ready.set()
            self.assertEqual(reader.capture(),'frame')
        finally:
            ready.set()
            reader.close()
        self.assertTrue(closed.is_set())


if __name__ == '__main__':
    unittest.main()
