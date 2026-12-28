from math import cos, degrees, pi, radians, sin, tan
import unittest

import cv2
import numpy as np

from pbl6_edge.communication.motion_mock import MotionMock
from pbl6_edge.communication.serial_service import SerialMode, SerialService, SerialState
from pbl6_edge.control.spin_turn import HalfTurn, line_error
from pbl6_edge.vision.turn_line import find_cluster, find_direction, find_line

SX, SY = .00059992, .00060898


def picture(heading_deg, right_m, bars=(), background=(205,200,210)):
    """Draw the line as the camera sees it: left-positive heading, offset at the center row."""
    image = np.full((320,240,3),background,np.uint8)
    h, along, across = radians(heading_deg), np.array([-sin(radians(heading_deg)),-cos(radians(heading_deg))]), None
    across = np.array([cos(h),-sin(h)])
    center = np.array([120+right_m/SX,160.])
    def box(a0,a1,half):
        points = [center+along*a/SX+across*b/SX for a,b in ((a0,-half),(a0,half),(a1,half),(a1,-half))]
        cv2.fillConvexPoly(image,np.array(points,np.int32),(48,46,50),cv2.LINE_AA)
    box(-.3,.3,.015)
    for at in bars:
        box(at-.015,at+.015,.040)
    return cv2.GaussianBlur(image,(5,5),1.2)


class LineTests(unittest.TestCase):
    def test_angle_and_offset_with_and_without_bars(self):
        for bars in ((),(-.06,.005,.07)):
            for heading in (-20,-10,0,10,20):
                view = find_line(picture(heading,-.05*heading/20,bars),SX,SY)
                self.assertIsNotNone(view,(bars,heading))
                self.assertAlmostEqual(degrees(view[2]),heading,delta=2)
                self.assertAlmostEqual(view[1],-.05*heading/20,delta=.004)

    def test_bars_give_the_direction_when_the_line_is_at_the_picture_border(self):
        for heading in (-12,0,12):
            for right in (-.060,0.,.060):
                view = find_direction(picture(heading,right,(-.065,0.,.065)),SX,SY)
                self.assertIsNotNone(view,(heading,right))
                self.assertEqual(view[0],'CLUSTER')
                self.assertAlmostEqual(degrees(view[2]),heading,delta=8)
        self.assertIsNone(find_cluster(picture(0,0.),SX,SY))
        self.assertIsNone(find_cluster(picture(0,0.,(0.,)),SX,SY))
        self.assertIsNone(find_cluster(picture(0,0.,(-.05,.05)),SX,SY))

    def test_dark_strips_without_white_mat_on_both_sides_are_not_a_line(self):
        self.assertIsNone(find_line(picture(8,0.,background=(60,150,90)),SX,SY))
        half = picture(0,0.)
        half[:,150:] = (60,150,90)
        self.assertIsNone(find_line(half,SX,SY))
        self.assertIsNone(find_line(np.full((320,240,3),200,np.uint8),SX,SY))
        self.assertIsNone(find_line(np.full((320,240,3),30,np.uint8),SX,SY))
        self.assertIsNone(find_line(None,SX,SY))


class Plant:
    """Two wheels with friction and lag; 5 Hz unsigned encoder; 24 Hz camera."""
    def __init__(self, turn, *, friction=195., lag=.18, visible_deg=20.):
        self.turn, self.friction, self.lag, self.visible = turn, friction, lag, visible_deg
        self.now, self.heading = 10., 0.
        self.speed, self.travel = [0.,0.], [0.,0.]
        self.duty, self.stuck, self.blind = (0,0), None, False
        self.sample = self.encoder()

    def encoder(self):
        return self.now,dict(left_count=int(self.travel[0]/.01021),right_count=int(self.travel[1]/.01021))

    def view(self):
        error = pi-self.heading
        return None if self.blind or abs(error) > radians(self.visible) else (None,-.165*tan(error),error)

    def step(self):
        self.now += .042
        for i,duty in enumerate(self.duty):
            target = 0. if i == self.stuck else max(0.,abs(duty)-self.friction)*.0065*(1 if duty > 0 else -1)
            self.speed[i] += (target-self.speed[i])*min(1.,.042/self.lag)
            self.travel[i] += abs(self.speed[i])*.042
        self.heading += (self.speed[1]-self.speed[0])/.150*.042
        if self.now-self.sample[0] >= .2:
            self.sample = self.encoder()

    def run(self):
        while True:
            self.step()
            result = self.turn.plan(self.now,self.sample,self.view())
            self.duty = result.duty
            if result.done or result.reason:
                return result


class TurnTests(unittest.TestCase):
    def turn(self):
        return HalfTurn(.01021)

    def test_stops_on_the_line_for_light_and_heavy_wheels(self):
        for friction in (180.,190.,200.,212.):
            for lag in (.10,.25):
                plant = Plant(self.turn(),friction=friction,lag=lag)
                result = plant.run()
                self.assertTrue(result.done,(friction,lag,result,plant.turn.status))
                self.assertLess(abs(degrees(plant.heading)-180),14,(friction,lag))

    def test_advance_before_the_turn_puts_the_marker_ahead_of_the_camera(self):
        for friction in (180.,195.,210.):
            for distance in (.04,.10,.17):
                turn = self.turn()
                turn.reset(distance)
                plant = Plant(turn,friction=friction)
                while turn.mode == 'ADVANCE':
                    plant.step()
                    step = turn.plan(plant.now,plant.sample,None)
                    self.assertIsNone(step.reason)
                    self.assertGreaterEqual(min(step.duty),0)
                    plant.duty = step.duty
                self.assertAlmostEqual(sum(plant.travel)/2,distance,delta=.035)
                self.assertLess(abs(degrees(plant.heading)),6)
                self.assertTrue(plant.run().done,(friction,distance,turn.status))
                self.assertLess(abs(degrees(plant.heading)-180),14)
        with self.assertRaises(ValueError):
            self.turn().reset(.40)

    def test_a_skewed_stop_is_straightened_before_the_advance(self):
        for skew in (-22,-10,10,22):
            for friction in (185.,200.,212.):
                turn = self.turn()
                turn.reset(.10,radians(-skew))
                plant = Plant(turn,friction=friction)
                plant.heading = radians(skew)
                while turn.mode != 'FAST':
                    plant.step()
                    step = turn.plan(plant.now,plant.sample,None)
                    self.assertIsNone(step.reason)
                    if turn.mode == 'ADVANCE':
                        straight = plant.heading
                    plant.duty = step.duty
                self.assertLess(abs(degrees(straight)),12,(skew,friction))

    def test_never_ends_without_a_line_or_with_a_stuck_wheel(self):
        plant = Plant(self.turn())
        plant.blind = True
        self.assertEqual(plant.run().reason,'turn_line_not_found')
        self.assertLess(plant.now,24.)
        plant = Plant(self.turn())
        plant.stuck = 0
        self.assertEqual(plant.run().reason,'turn_wheel_stalled')

    def test_line_at_departure_does_not_end_the_turn(self):
        turn = self.turn()
        for i in range(8):
            step = turn.plan(10.+.04*i,(10.,dict(left_count=0,right_count=0)),(None,0.,0.))
            self.assertFalse(step.done)
        self.assertLess(step.duty[0],0)
        self.assertGreater(step.duty[1],0)

    def test_only_bars_confirm_the_direction_at_end(self):
        turn = self.turn()
        turn.reset(bars_only=True)
        self.assertEqual([turn.verify((None,0.,0.)) for _ in range(5)][-1],'RETRY')
        turn.reset(bars_only=True)
        self.assertEqual([turn.verify(('CLUSTER',.05,0.)) for _ in range(5)][-1],'OK')

    def test_sidestep_brings_the_car_onto_the_line(self):
        for offset in (-.055,-.03,.03,.055):
            turn = self.turn()
            turn.reset(bars_only=True)
            [turn.verify(('CLUSTER',offset,0.)) for _ in range(5)]
            self.assertTrue(turn.recenter())
            plant = Plant(turn)
            x = 0.
            while turn.mode in ('ALIGN','ADVANCE'):
                before = sum(plant.travel)/2
                plant.step()
                step = turn.plan(plant.now,plant.sample,None)
                self.assertIsNone(step.reason)
                if turn.mode == 'ADVANCE':
                    x -= (sum(plant.travel)/2-before)*sin(plant.heading)
                plant.duty = step.duty
            self.assertLess(abs(x-offset),.04,(offset,x))
            # The turn back starts away from the side the car pointed to.
            self.assertEqual(turn.side,1 if offset > 0 else -1)
        turn.view = (.01,0.)
        self.assertFalse(turn.recenter())

    def test_old_encoder_data_stops_the_turn(self):
        self.assertEqual(self.turn().plan(10.,(9.4,dict(left_count=0,right_count=0)),None).reason,'turn_encoder_missing')

    def test_verification_accepts_retries_and_gives_up(self):
        turn = self.turn()
        good, bad = (None,.005,radians(3)), (None,-.06,radians(20))
        self.assertGreater(line_error(bad),0)
        self.assertEqual([turn.verify(good) for _ in range(5)],['WAIT']*4+['OK'])
        bars = ('CLUSTER',-.06,radians(4))
        self.assertEqual([turn.verify(bars) for _ in range(5)][-1],'OK')
        self.assertEqual([[turn.verify(bad) for _ in range(5)][-1] for _ in range(3)],['RETRY','RETRY','FAILED'])


class SerialTurnTests(unittest.TestCase):
    def service(self, turn):
        class Permit:
            def permits_motion(self): return True
        self.now = 100.
        peer = MotionMock(lambda: self.now,pwm_field=True,mission_field=True,manual_pwm=True,turn=turn)
        service = SerialService(peer,Permit(),SerialMode.PWM_FIELD,mission_field=True)
        service.motion_age_s, service.lease_ms = .28, 300
        def spin(seconds):
            end = self.now+seconds
            while self.now < end:
                self.now += .01
                service.step(self.now)
        spin(.5)
        return peer,service,spin

    def test_turn_needs_the_new_firmware_and_counter_rotation(self):
        peer,service,spin = self.service(False)
        self.assertEqual(service.state,SerialState.LOCKED)
        self.assertFalse(service.turn_capable)
        peer,service,spin = self.service(True)
        self.assertTrue(service.turn_capable)
        self.assertTrue(service.arm('FIELD'))
        spin(.05)
        self.assertEqual(service.state,SerialState.ARMED)
        self.assertTrue(service.publish_turn_pwm(1,self.now,(-230,230),self.now,valid_until=self.now+.28))
        spin(.08)
        self.assertEqual(peer.pwm,(-230,230))
        self.assertTrue(service.publish_turn_pwm(2,self.now,(0,0),self.now,valid_until=self.now+.19))
        spin(.08)
        self.assertEqual((peer.pwm,peer.armed),((0,0),True))
        self.assertTrue(service.publish_turn_pwm(3,self.now,(205,207),self.now,valid_until=self.now+.19))
        spin(.08)
        self.assertEqual(peer.pwm,(205,207))
        self.assertFalse(service.publish_turn_pwm(4,self.now,(-230,-230),self.now,valid_until=self.now+.28))
        spin(.05)
        self.assertFalse(peer.armed)


if __name__ == '__main__':
    unittest.main()
