import unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

from pbl6_edge.mission.manager import (MissionManager, MockStationTaskExecutor, Snapshot, State,
                                       entered_motion_state, fresh_motion_frame)


class Motor:
    def __init__(self):
        self.enabled = False
        self.enable_calls = 0
        self.arms = 0
        self.stops = []
        self.published = []

    def enable(self, now):
        self.enabled = True
        self.enable_calls += 1

    def blocked(self):
        return False

    def disable(self):
        self.enabled = False

    def arm(self):
        self.arms += 1
        return self.enabled

    def stop(self, reason, emergency=False):
        self.stops.append((reason, emergency))

    def publish(self, *args):
        self.published.append(args)
        return self.enabled


class MissionTests(unittest.TestCase):
    def setUp(self):
        self.motor = Motor()
        self.events = []
        self.tasks = MockStationTaskExecutor(.1)
        self.m = MissionManager(self.motor,self.tasks,self.events.append,meters_per_pulse=.01)

    def snap(self, now, counts=0, state='LOCKED', stop=None, arm=None, fault=None, pwm=0, ready=True):
        left,right = counts if isinstance(counts,tuple) else (counts,counts)
        return Snapshot(now,state,True,(now,{'left_count':left,'right_count':right}),
                        (now,{'armed':state=='ARMED','fault':fault or 'NONE','left_pwm':pwm,'right_pwm':pwm}),
                        stop,arm,ready,ready,fault)

    def start(self):
        self.assertTrue(self.m.start(0.))
        self.m.tick(self.snap(.01))
        self.assertEqual(self.m.state,State.ARMING)
        self.m.tick(self.snap(.02,state='ARMED',arm=.02))
        self.assertEqual(self.m.state,State.NAVIGATING)

    def event(self, kind, relative=0.):
        return dict(event='marker_observed',kind=kind,count={'START':1,'STATION':2,'END':3}[kind],last_bar_relative_m=relative)

    def stop_at_station(self):
        self.start()
        self.m.tick(self.snap(.1,100,'ARMED',arm=.02),self.event('STATION'))
        self.m.tick(self.snap(.2,100,stop=.2))
        self.tasks.duration_s = 10.
        self.m.tick(self.snap(.75,100,stop=.2))
        self.assertEqual(self.m.state,State.STATION_TASK)

    def test_pan_vibration_of_one_pulse_does_not_stop_the_route(self):
        # Field run 2026-12-27 19:49, S03: right encoder 728 -> 729 as Pan started.
        self.stop_at_station()
        for step in range(5):
            self.m.tick(self.snap(.8+step*.1,(100,101),stop=.2))
        self.assertEqual(self.m.state,State.STATION_TASK)
        jitter = [e for e in self.events if e['event'] == 'ptz_encoder_jitter']
        self.assertEqual([e['delta'] for e in jitter],[(0,1)])

    def test_real_motion_or_stale_telemetry_at_station_still_stops(self):
        for creep in ([(100,101),(101,102),(102,103)],[(103,100)]):
            self.setUp()
            self.stop_at_station()
            for step,counts in enumerate(creep):
                self.m.tick(self.snap(.8+step*.1,counts,stop=.2))
            self.assertEqual((self.m.state,self.m.reason),(State.FAULT_STOP,'station_motion_or_telemetry_invalid'))
        for bad in (dict(pwm=190),dict(state='ARMED')):
            self.setUp()
            self.stop_at_station()
            self.m.tick(self.snap(.8,100,**{'stop':.2,**bad}))
            self.assertEqual(self.m.state,State.FAULT_STOP)
        self.setUp()
        self.stop_at_station()
        fresh = self.snap(1.3,100,stop=.2)
        self.m.tick(Snapshot(1.3,'LOCKED',True,fresh.encoder,(.8,fresh.telemetry[1]),.2,None,True,True,None))
        self.assertEqual(self.m.state,State.FAULT_STOP)

    def test_motion_entry_frame_is_not_reused_for_first_pwm(self):
        self.assertTrue(entered_motion_state(State.ARMING,State.NAVIGATING))
        self.assertTrue(entered_motion_state(State.ARMING,State.STATION_EXIT))
        self.assertFalse(entered_motion_state(State.NAVIGATING,State.NAVIGATING))
        self.assertFalse(entered_motion_state(State.STATION_EXIT,State.NAVIGATING))

    def test_frame_publish_requires_deadline_margin(self):
        self.assertTrue(fresh_motion_frame(1.0,1.159,.16))
        self.assertFalse(fresh_motion_frame(1.0,1.161,.16))
        self.assertFalse(fresh_motion_frame(float('nan'),1.1,.16))

    def test_arming_refreshes_motion_permit_until_arm_ack(self):
        self.assertTrue(self.m.start(0.))
        self.m.tick(self.snap(.01))
        self.assertEqual(self.m.state,State.ARMING)
        after_arm_request=self.motor.enable_calls
        self.m.tick(self.snap(.10,state='LOCKED'))
        self.assertEqual(self.m.state,State.ARMING)
        self.assertGreater(self.motor.enable_calls,after_arm_request)
        self.m.tick(self.snap(.18,state='ARMED',arm=.18))
        self.assertEqual(self.m.state,State.NAVIGATING)

    def test_held_ptz_preparation_and_end_task_gate_motion_and_completion(self):
        tasks = self.tasks
        tasks.hold_pose = True
        tasks.needs_prepare = True
        tasks.ready_for_drive = True
        def prepare(now):
            tasks.needs_prepare = False
            tasks.start_task('PREPARE', now)
        tasks.start_prepare = prepare
        tasks.start_finish = lambda now: tasks.start_task('END', now)
        self.m.start(0.)
        self.m.tick(self.snap(.01))
        self.assertEqual(self.m.state, State.PREPARING_PTZ)
        self.assertEqual(self.motor.arms, 0)
        self.m.tick(self.snap(.2))
        self.assertEqual(self.m.state, State.PRECHECK)
        self.m.tick(self.snap(.21))
        self.m.tick(self.snap(.22, state='ARMED', arm=.22))
        self.assertEqual(self.m.state, State.NAVIGATING)
        self.m.tick(self.snap(1., 30, 'ARMED'), self.event('END'))
        self.m.tick(self.snap(1.1, 30, stop=1.1))
        self.m.tick(self.snap(1.7, 30, stop=1.1))
        self.assertEqual(self.m.state, State.END_TASK)
        self.m.tick(self.snap(1.9, 30, stop=1.1))
        self.assertEqual(self.m.state, State.COMPLETED)
        self.assertEqual(self.motor.arms, 1)

    def turn_after_end(self):
        class Turn:
            status = {}
            verdicts = ['RETRY','OK']
            resets = 0
            def reset(self, advance_m=0., align_rad=0., *, bars_only=False): self.resets += 1; self.advance_m, self.align_rad = advance_m, align_rad
            progress_m = 0.
            view = None
            def recenter(self): return False
            def plan(self, now, encoder, view): return SimpleNamespace(duty=(-205,205),done=view == 'line',reason=None)
            def verify(self, view): return self.verdicts.pop(0)
        self.motor.turn_ready = True
        self.motor.publish_turn = lambda *args: True
        self.m.half_turn, self.m.turn_at_end, self.m.turn_advance_m = Turn(), True, .10
        self.tasks.hold_pose = True
        self.tasks.start_finish = lambda now: self.tasks.start_task('END', now)
        self.start()
        self.m.tick(self.snap(1.,30,'ARMED'),self.event('END'))
        self.m.tick(self.snap(1.1,32,stop=1.1))
        self.m.tick(self.snap(1.7,32,stop=1.1),line_heading=-.3)
        self.assertEqual(self.m.half_turn.align_rad,-.3)
        self.assertAlmostEqual(self.m.half_turn.advance_m,.08)
        self.assertEqual((self.m.state,self.m.inspection_done),(State.PRECHECK,True))
        self.m.tick(self.snap(1.71,32,stop=1.1))
        self.m.tick(self.snap(1.72,32,'ARMED',arm=1.72))
        self.assertEqual(self.m.state,State.TURNING)

    def test_half_turn_keeps_the_ptz_pose_until_the_car_faces_the_line(self):
        self.turn_after_end()
        self.assertEqual(self.m.drive_turn(self.snap(1.8,40,'ARMED'),None,5,1.8,1.8),(-205,205))
        self.m.tick(self.snap(2.,45,'ARMED'))
        for at in (2.1,3.1):
            self.m.drive_turn(self.snap(at,50,'ARMED'),'line',6,at,at)
            self.assertEqual((self.m.state,self.motor.stops[-1][0]),(State.TURN_STOPPING,'turn_stop'))
            self.m.tick(self.snap(at+.1,50,stop=at+.1))
            self.m.tick(self.snap(at+.7,50,stop=at+.1))
            if at < 3:
                self.assertEqual(self.m.state,State.PRECHECK)
                self.m.tick(self.snap(at+.71,50,stop=at+.1))
                self.m.tick(self.snap(at+.72,50,'ARMED',arm=at+.72))
                self.assertEqual(self.m.state,State.TURNING)
        self.assertEqual(self.m.state,State.END_TASK)
        self.m.tick(self.snap(4.,50,stop=3.2))
        self.assertEqual(self.m.state,State.COMPLETED)
        self.assertAlmostEqual(self.m.distance,.32)

    def outward(self, target):
        """Drive an inspection trip; yields after each confirmed station stop."""
        self.m = MissionManager(self.motor,self.tasks,self.events.append,meters_per_pulse=.01)
        self.assertTrue(self.m.start(0.,target))
        self.now, self.pulses = 1., 0

    def outward_to(self, meters):
        m = self.m
        self.now += 1.
        m.tick(self.snap(self.now,self.pulses,stop=self.now-.9))
        m.tick(self.snap(self.now+.01,self.pulses,'ARMED',arm=self.now+.01))
        self.pulses = round(meters*100)
        m.tick(self.snap(self.now+.5,self.pulses,'ARMED'),self.event('STATION'))
        m.tick(self.snap(self.now+.6,self.pulses,stop=self.now+.6))
        m.tick(self.snap(self.now+1.2,self.pulses,stop=self.now+.6))
        self.now += 1.3

    def test_inspection_trip_stops_only_at_the_chosen_stations(self):
        self.outward(3)
        for at in (.35,.76):
            self.outward_to(at)
            self.assertEqual(self.m.state,State.PRECHECK)
        self.outward_to(2.04)
        self.assertEqual((self.m.state,self.m.station,self.m.next_targets),(State.INSPECTING,'S03',[4,5,6]))
        self.m.tick(self.snap(self.now+60.,self.pulses,stop=self.now-.7))
        self.assertEqual(self.m.state,State.INSPECTING)
        self.now += 60.
        self.assertFalse(self.m.leave_inspection(self.now,3))
        self.assertTrue(self.m.leave_inspection(self.now,5))
        self.m.tick(self.snap(self.now+.1,self.pulses,stop=self.now-60.7))
        self.assertEqual(self.m.state,State.PRECHECK)
        self.outward_to(2.46)
        self.assertEqual(self.m.state,State.PRECHECK)
        self.outward_to(3.88)
        self.assertEqual((self.m.state,self.m.station),(State.INSPECTING,'S05'))
        self.assertTrue(self.m.leave_inspection(self.now))
        self.m.tick(self.snap(self.now+.1,self.pulses,stop=self.now-.7))
        self.outward_to(4.29)
        self.assertEqual((self.m.state,self.m.served),(State.PRECHECK,[f'S0{i}' for i in range(1,7)]))
        self.assertFalse(any(e['event'] == 'station_task_start' for e in self.events))

    def test_inspection_trip_names_the_station_right_after_a_missed_one(self):
        self.outward(4)
        for at in (.35,.76,2.46):
            self.outward_to(at)
        self.assertEqual((self.m.state,self.m.station),(State.INSPECTING,'S04'))
        self.outward(2)
        for at in (.35,2.04):
            self.outward_to(at)
        self.assertEqual((self.m.state,self.m.station),(State.INSPECTING,'S03'))

    def start_return(self):
        self.m = MissionManager(self.motor,self.tasks,self.events.append,meters_per_pulse=.01,return_to_start=True)
        self.m.half_turn = SimpleNamespace(progress_m=0.)
        self.m.served = [f'S0{i}' for i in range(1,7)]
        self.m.started = 0.
        self.m.tick(self.snap(.01,1000))
        self.m.baseline = self.m.last_counts = (1000,1000)
        self.m.begin_return(.02)
        self.now, self.pulses = 1., 1000

    def drive_to(self, meters, kind=None, ahead=()):
        """Drive to a point of the way back; stop there, pass and leave when `kind` is a station."""
        m = self.m
        self.now += 1.
        if m.state == State.PRECHECK:
            m.tick(self.snap(self.now,self.pulses,stop=self.now-.9))
            m.tick(self.snap(self.now+.01,self.pulses,'ARMED',arm=self.now+.01))
            self.now += .02
        self.pulses = 1000+round(meters*100)
        m.tick(self.snap(self.now,self.pulses,'ARMED'),self.event(kind) if kind else None,bars_ahead=ahead)
        if m.state in (State.STATION_STOPPING,State.END_STOPPING):
            m.tick(self.snap(self.now+.1,self.pulses,stop=self.now+.1))
            m.tick(self.snap(self.now+.7,self.pulses,stop=self.now+.1))
            self.now += .8

    def test_way_back_passes_every_station_without_a_scan_and_stops_at_start(self):
        self.start_return()
        self.drive_to(.25,'END')
        self.assertIn(self.m.state,(State.NAVIGATING,State.STATION_EXIT))
        for i,at in enumerate((.52,.94,2.45,2.87,4.20,4.62)):
            self.drive_to(at,'STATION')
            self.assertEqual((self.m.state,self.m.returned[-1]),(State.PRECHECK,f'S0{6-i}'))
        self.assertFalse(any(e['event'] == 'station_task_start' for e in self.events))
        self.assertEqual(len(self.m.served),6)
        for at in (4.66,4.70,4.74,4.78):
            self.drive_to(at,ahead=(4.90-at,))
            self.assertIn(self.m.state,(State.NAVIGATING,State.STATION_EXIT))
        self.drive_to(4.89)
        self.assertTrue(self.m.home)
        self.assertEqual(self.m.state,State.COMPLETED)

    def test_way_back_finds_its_place_after_a_missed_station(self):
        self.start_return()
        for at,name in ((.52,'S06'),(.94,'S05'),(2.85,'S03'),(4.22,'S02'),(4.64,'S01')):
            self.drive_to(at,'STATION')
            self.assertEqual(self.m.returned[-1],name)
        self.start_return()
        for at in (.52,.94,2.39,2.81):
            self.drive_to(at,'STATION')
        # S02 was missed after the curve; one bar .28 m behind the next pair is START.
        self.drive_to(4.40,'STATION')
        for at in (4.44,4.48,4.52):
            self.drive_to(at,ahead=(4.68-at,))
        self.assertTrue(self.m.approaching_start)
        self.drive_to(4.67)
        self.assertTrue(self.m.home)

    def test_way_back_never_turns_at_an_unconfirmed_start(self):
        self.start_return()
        for at in (.52,.94,2.39,2.81,4.18,4.60):
            self.drive_to(at,'STATION')
        self.drive_to(4.70)
        self.drive_to(4.87)
        self.assertEqual((self.m.state,self.m.reason),(State.FAULT_STOP,'return_start_not_seen'))

    def test_pause_or_fault_in_a_half_turn_stops_for_good(self):
        self.turn_after_end()
        self.assertTrue(self.m.pause(1.8))
        self.assertEqual((self.m.state,self.motor.stops[-1][0]),(State.ABORTED,'operator_abort'))
        self.setUp()
        self.turn_after_end()
        self.m.tick(self.snap(1.8,40,'ARMED',ready=False))
        self.assertEqual((self.m.state,self.m.reason,self.m.inspection_done),(State.FAULT_STOP,'motion_evidence_lost',True))

    def test_reset_ptz_requires_idle_and_stop_confirmation(self):
        self.tasks.can_reset = lambda _: True
        self.tasks.start_reset = lambda now: self.tasks.start_task('RESET',now)
        self.assertFalse(self.m.reset_ptz(self.snap(0., state='ARMED', pwm=100)))
        self.assertTrue(self.m.reset_ptz(self.snap(.1)))
        self.assertEqual(self.m.state,State.RESET_STOPPING)
        self.m.tick(self.snap(.2, stop=.2))
        self.m.tick(self.snap(.8, stop=.2))
        self.assertEqual(self.m.state,State.RESETTING_PTZ)
        self.m.tick(self.snap(1., stop=.2))
        self.assertEqual(self.m.state,State.IDLE)
        self.assertEqual(self.m.reason,'ptz_reset_complete')
        self.assertEqual(self.motor.arms, 0)

    def station(self, t, counts):
        self.m.tick(self.snap(t,counts,'ARMED',pwm=200), self.event('STATION'))
        self.assertEqual(self.m.state,State.STATION_STOPPING)
        self.m.tick(self.snap(t+.1,counts,stop=t+.1))
        self.m.tick(self.snap(t+.7,counts,stop=t+.1))
        self.assertEqual(self.m.state,State.STATION_TASK)
        self.m.tick(self.snap(t+.9,counts,stop=t+.1))
        self.assertEqual(self.m.state,State.PRECHECK)
        self.m.tick(self.snap(t+1.,counts,stop=t+.1))
        self.assertEqual(self.m.state,State.ARMING)
        self.m.tick(self.snap(t+1.1,counts,'ARMED',arm=t+1.1))
        self.assertEqual(self.m.state,State.STATION_EXIT)

    def test_start_station_task_exit_end(self):
        self.m.require_start_marker = True
        self.start()
        self.m.tick(self.snap(.1,10,'ARMED'),self.event('START'))
        self.assertEqual(self.m.state,State.NAVIGATING)
        self.assertEqual(self.motor.stops,[])
        self.station(1.,30)
        self.m.tick(self.snap(2.2,30,'ARMED'),self.event('STATION'))
        self.assertEqual(len(self.motor.stops),1)
        self.m.tick(self.snap(2.3,36,'ARMED'),clearance=True)
        self.assertEqual(self.m.state,State.NAVIGATING)
        self.station(3.,60)
        self.m.tick(self.snap(4.2,66,'ARMED'),clearance=True)
        self.m.tick(self.snap(5.,90,'ARMED'),self.event('END'))
        self.assertEqual(self.m.state,State.END_STOPPING)
        self.m.tick(self.snap(5.1,90,stop=5.1))
        self.m.tick(self.snap(5.7,90,stop=5.1))
        self.assertEqual(self.m.state,State.COMPLETED)
        self.assertEqual(self.m.served,['S01','S02'])
        self.assertEqual(self.motor.arms,3)
        self.assertFalse(self.m.start(6.))

    def test_station_before_start_stops_without_scanning(self):
        self.m.require_start_marker = True
        self.start()
        self.m.tick(self.snap(.2, 10, 'ARMED'), self.event('STATION'))
        self.assertEqual(self.m.state, State.FAULT_STOP)
        self.assertEqual(self.m.reason, 'missing_start_marker')
        self.assertFalse(self.motor.enabled)
        self.assertEqual(self.m.served, [])

    def test_no_task_without_done_zero_and_stable_encoder(self):
        self.start()
        self.m.tick(self.snap(1.,30,'ARMED'),self.event('STATION'))
        for t,counts,pwm,done in ((1.1,30,0,None),(1.2,30,20,1.1),(1.3,31,0,1.1),(1.7,32,0,1.1)):
            self.m.tick(self.snap(t,counts,stop=done,pwm=pwm))
            self.assertEqual(self.m.state,State.STATION_STOPPING)
        self.assertEqual(len(self.motor.stops),1)
        self.m.tick(self.snap(4.1,32))
        self.assertEqual(self.m.state,State.FAULT_STOP)

    def test_task_fault_and_disconnect(self):
        for fault in ('task','serial'):
            self.setUp(); self.start()
            self.m.tick(self.snap(1.,30,'ARMED'),self.event('STATION'))
            self.m.tick(self.snap(1.1,30,stop=1.1))
            self.m.tick(self.snap(1.7,30,stop=1.1))
            if fault == 'task':
                self.tasks.poll_status = lambda _: 'FAILED'
                self.m.tick(self.snap(1.8,30,stop=1.1))
            else:
                self.m.tick(self.snap(1.8,30,'DISCONNECTED',stop=1.1))
            self.assertEqual(self.m.state,State.FAULT_STOP)
            self.assertEqual(self.motor.arms,1)

    def test_mission_stop_position_warning_can_continue_with_confirmed_stop(self):
        self.m.stop_acceptance_m = .075
        self.start()
        self.m.tick(self.snap(1.,30,'ARMED'),self.event('STATION'))
        self.m.tick(self.snap(1.1,34,stop=1.1))
        self.m.tick(self.snap(1.7,34,stop=1.1))
        self.assertEqual(self.m.state,State.STATION_TASK)
        self.assertEqual(len(self.m.station_warnings),1)
        self.m.tick(self.snap(1.9,34,stop=1.1))
        self.assertEqual(self.m.served,['S01'])
        self.assertEqual(self.m.state,State.PRECHECK)

    def test_mission_stop_exceeding_relaxed_acceptance_still_faults(self):
        self.m.stop_acceptance_m = .075
        self.start()
        self.m.tick(self.snap(1.,30,'ARMED'),self.event('STATION'))
        self.m.tick(self.snap(1.1,38,stop=1.1))
        self.m.tick(self.snap(1.7,38,stop=1.1))
        self.assertEqual(self.m.state,State.FAULT_STOP)

    def test_pause_resume_and_abort(self):
        self.start()
        self.assertTrue(self.m.pause(.1))
        self.assertFalse(self.m.resume(self.snap(.2)))
        self.m.tick(self.snap(.2,stop=.2))
        self.assertTrue(self.m.resume(self.snap(.8,stop=.2)))
        self.m.tick(self.snap(.9,stop=.2))
        self.m.tick(self.snap(1.,state='ARMED',arm=1.))
        self.assertEqual(self.m.state,State.NAVIGATING)
        self.m.abort(1.1)
        self.assertEqual(self.m.state,State.ABORTED)
        self.assertFalse(self.m.resume(self.snap(2.)))

    def test_estop_station_exit_and_no_second_owner(self):
        self.start(); self.station(1.,30)
        decision = SimpleNamespace(stop_reason=None,target_pwm=(190,190),motion_valid_until=None)
        self.assertTrue(self.m.publish(decision,1,2.1,2.1))
        self.m.abort(2.2,True)
        self.assertEqual(self.motor.stops[-1],('emergency_stop',True))
        self.assertFalse(self.m.publish(decision,2,2.3,2.3))
        self.assertFalse(self.motor.enabled)

    def test_many_stations_without_fixed_count(self):
        self.start()
        for i in range(20):
            self.station(1.+3*i,30+30*i)
            self.m.tick(self.snap(2.2+3*i,36+30*i,'ARMED'),clearance=True)
        self.assertEqual(self.m.served[-1],'S20')
        self.assertEqual(len(self.m.served),20)

    def test_restart_requires_start_and_fault_never_rearms(self):
        self.start()
        self.m.tick(self.snap(.1,1,'FAULT',fault='RIGHT_STALL'))
        self.assertEqual(self.m.state,State.FAULT_STOP)
        self.m.tick(self.snap(.2,1))
        restart = MissionManager(self.motor,self.tasks,self.events.append,meters_per_pulse=.01)
        restart.tick(self.snap(.3,1))
        self.assertEqual(restart.state,State.IDLE)
        self.assertNotEqual(restart.id,self.m.id)
        self.assertEqual(self.motor.arms,1)

    def test_simulated_mission_two_stations_two_observed_corners_and_end(self):
        from pbl6_edge.control.experimental_corner import ExperimentalCornerController, load_config
        from pbl6_edge.control.pure_pursuit import MotionCommand, CommandState
        from pbl6_edge.communication.serial_service import SerialState
        from pbl6_edge.vision.models import TrackingState

        profile = Path(__file__).resolve().parents[1]/'config/experimental_corner.json'
        cfg,segments = load_config(profile,'mission')
        curves = (((120,.07),(190,.15),(255,.25)),((130,.07),(200,.15),(255,.25)))
        self.start()
        counts = (30,30)
        frame_id = 0
        for index,direction in enumerate((1,-1)):
            t = 1.+index*14
            self.station(t,counts)
            counts = tuple(c+6 for c in counts)
            self.m.tick(self.snap(t+1.2,counts,'ARMED'),clearance=True)
            navigator = ExperimentalCornerController(cfg,segments,curves,dry_run=True,dynamic=True)
            base = counts
            with patch.object(navigator,'observe_dynamic_curve',side_effect=[direction]+[0]*200):
                for i in range(98):
                    frame_id += 1
                    now = t+1.3+i*.1
                    inner,outer = round(i*57/97),i
                    delta = (inner,outer) if direction > 0 else (outer,inner)
                    counts = tuple(a+b for a,b in zip(base,delta))
                    s = self.snap(now,counts,'ARMED')
                    vision = SimpleNamespace(tracking_state=TrackingState.TRACKING,reason=None)
                    geometry = SimpleNamespace(geometry_confidence=.9,centerline_points=[SimpleNamespace(row=96,partial=False),SimpleNamespace(row=72,partial=False)])
                    path = SimpleNamespace(command=MotionCommand(frame_id,now,True,CommandState.FOLLOW,target_curvature=direction*4.,confidence=.9),
                                           lookahead=object(),geometry=geometry,lookahead_debug=SimpleNamespace(target_confidence=.9,target_support_rows=(96,72)))
                    self.m.tick(s)
                    decision = navigator.plan(vision,path,now,SerialState.ARMED,encoder_sample=s.encoder,telemetry_sample=s.telemetry)
                    self.assertTrue(self.m.publish(decision,frame_id,now,now),decision)
            self.assertEqual(navigator.segments[navigator.index].kind,'STRAIGHT')
        self.m.tick(self.snap(29.,counts,'ARMED'),self.event('END'))
        self.m.tick(self.snap(29.1,counts,stop=29.1))
        self.m.tick(self.snap(29.7,counts,stop=29.1))
        self.assertEqual(self.m.state,State.COMPLETED)
        self.assertEqual(self.m.served,['S01','S02'])


if __name__ == '__main__':
    unittest.main()
