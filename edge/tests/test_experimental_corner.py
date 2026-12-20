from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from threading import Event
import unittest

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

    def step(self,t,counts,state=TrackingState.TRACKING,valid=True,*,reason=None,age=0,serial=SerialState.ARMED,fault='NONE'):
        motion = MotionCommand(1,t,valid,CommandState.FOLLOW,target_curvature=4.,confidence=.9,stop_reason=reason)
        vision = SimpleNamespace(tracking_state=state,reason=reason)
        path = SimpleNamespace(command=motion,lookahead=object() if valid else None,
                               geometry=SimpleNamespace(geometry_confidence=.9,centerline_points=[
                                   SimpleNamespace(row=96,partial=False),SimpleNamespace(row=72,partial=False)]),
                               lookahead_debug=SimpleNamespace(target_confidence=.9,target_support_rows=(96,72)))
        encoder = {'left_count':counts[0],'right_count':counts[1],'left_valid':False,'right_valid':False}
        telemetry = {'fault':fault,'armed':serial==SerialState.ARMED}
        return self.controller.plan(vision,path,t,serial,encoder_sample=(t-age,encoder),telemetry_sample=(t-age,telemetry))

    def test_svg_real_geometry(self):
        self.assertEqual([s.kind for s in self.segments],['ARC','STRAIGHT','ARC'])
        self.assertEqual([s.direction for s in self.segments],[1,0,-1])
        self.assertEqual(self.segments[1].length_m,1.)
        self.assertEqual(self.segments[1].marker_intervals_m,((.2525,.2825),(.3175,.3475),(.6525,.6825),(.7175,.7475)))
        left,right = self.segments[0].wheel_distances(.13)
        self.assertAlmostEqual(right/left,1.7027027)
        self.assertEqual(tuple(round(v/self.controller.mpp) for v in (left,right)),(57,97))

    def test_two_arc_route_simulation_with_soft_faults(self):
        self.assertEqual(self.step(0,(0,0)).state,'ARC_FOLLOW')
        for i in range(1,58):
            counts=(i,round(i*97/57))
            decision=self.step(i*.12,counts,TrackingState.LOST,False,reason='line_lost')
            if i<57:
                self.assertEqual(decision.state,'ARC_FALLBACK')
                self.assertTrue(any(decision.target_pwm))
        self.assertEqual(decision.state,'STRAIGHT_MARKER_FALLBACK')
        self.assertEqual(self.controller.index,1)
        base=(57,97)
        start=57*.12
        self.assertEqual(self.step(start+.12,base).state,'VISION_REACQUIRE')
        for i in range(1,99):
            decision=self.step(start+.12+i*.12,(base[0]+i,base[1]+i))
        self.assertEqual(self.controller.index,2)
        base=(155,195)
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
            progress=(24,41) if direction==1 else (40,21)
            boost,_,_=self.controller.arc_steering_boost(arc,progress,nominal)
            self.assertLess(boost,.25)

    def test_right_corner_corrects_inner_overspeed_without_changing_left_corner(self):
        for selection,direction in (('corner1',1),('corner2',-1)):
            cfg,segments=load_config(PROFILE,selection)
            self.controller=ExperimentalCornerController(cfg,segments,CURVES)
            self.step(0,(0,0))
            self.step(.75,(8,8),TrackingState.LOST,False)
            status=self.controller.status
            self.assertGreater(status['arc_progress_yaw_error_deg'],0)
            if direction == -1:
                self.assertGreater(status['right_arc_inner_trim'],0)
                self.assertLessEqual(status['right_arc_inner_trim'],72)
                self.assertGreater(status['right_arc_yaw_trim'],0)
                self.assertGreater(status['right_arc_outer_yaw_pwm'],0)
                self.assertLessEqual(status['right_arc_outer_yaw_pwm'],20)
                self.assertEqual(status['right_arc_paired_inner_yaw_pwm'],-status['right_arc_outer_yaw_pwm'])
                self.assertLessEqual(status['arc_pwm_trim'][1],-status['right_arc_inner_trim']-status['right_arc_outer_yaw_pwm'])
                self.assertLessEqual(status['right_arc_yaw_trim'],20)
                self.assertLess(status['arc_pwm_trim'][1],-status['right_arc_inner_trim'])
            else:
                self.assertEqual(status['right_arc_inner_trim'],0)
                self.assertEqual(status['right_arc_yaw_trim'],0)
                self.assertEqual(status['right_arc_outer_yaw_pwm'],0)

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
        self.assertEqual(self.controller.status['pwm'][1],0)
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
        self.assertLessEqual(self.controller.exit_advance_m,cfg['right_arc_exit_advance_max_m'])
        decision=self.step(7,(108,60),TrackingState.LOST,False)
        self.assertEqual(decision.stop_reason,'experimental_route_complete')
        self.assertEqual(decision.target_pwm,(0,0))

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
        result=self.step(6,(58,97),TrackingState.LOST,False)
        self.assertEqual(result.state,'ARC_FALLBACK')
        self.assertEqual(self.controller.status['arc_effective_target_pulses'],(58,98))
        result=self.step(6.2,(58,98),TrackingState.LOST,False)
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
