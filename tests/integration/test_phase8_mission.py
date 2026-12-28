import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import monotonic, monotonic_ns, sleep
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))

from pbl6_edge.vision.marker_validation import Observation


class MissionRuntimeTests(unittest.TestCase):
    def test_locked_dry_run_never_sends_arm_or_pwm(self):
        import numpy as np
        import phase8_mission as cli
        from pbl6_edge.camera.frames import CameraFrame
        from pbl6_edge.communication.motion_mock import MotionMock

        peer = MotionMock(monotonic)
        image = np.full((240,320,3),240,np.uint8)
        image[:,128:192] = 10

        class Camera:
            opened = False
            def capture(self):
                if not self.opened:
                    # Opening the USB camera takes longer than one frame.
                    sleep(.8)
                    self.opened = True
                sleep(.03)
                return CameraFrame(image,{'ReceivedMonotonicNs':monotonic_ns()},30)

            def close(self):
                pass

        def operator():
            sleep(2.5)
            yield 'START\n'
            sleep(.65)
            yield 'ABORT\n'

        with TemporaryDirectory() as temp:
            root = Path(temp)
            curves = root/'map.json'
            curves.write_text(json.dumps({'version':1,'measured':True,'load_condition':'loaded',
                                          'left':[[120,.07],[190,.15],[255,.25]],'right':[[130,.07],[200,.15],[255,.25]]}))
            out = root/'run'
            with (patch.object(cli,'NativeUsbTransport',return_value=peer),
                  patch.object(cli,'usb_camera',return_value=Camera()),
                  patch.object(cli,'observe_bars',return_value=Observation((None,),False)),
                  patch.object(cli.sys,'stdin',operator()),patch('builtins.print')):
                cli.main(['--mode','AUTONOMOUS_DRY_RUN','--serial-port','mock',
                          '--experimental-wheel-map',str(curves),'--output',str(out),'--no-web','--routes-dir',str(root/'routes')])
            events = [json.loads(line) for line in (out/'mission.jsonl').read_text().splitlines()]
            states = [e['mission_state'] for e in events if e.get('event') == 'mission_transition']
            self.assertIn('NAVIGATING',states)
            self.assertEqual(states[-1],'ABORTED')
            self.assertTrue(all(command.name not in ('ARM_PWM','SET_WHEEL_PWM','SET_MANUAL_PWM') for command in peer.commands))
            self.assertTrue(all(e['applied_pwm'] == [0,0] for e in events if e.get('event') == 'mission_status' and None not in e['applied_pwm']))

    def test_field_simulation_auto_rearms_at_two_stations_then_ends(self):
        import numpy as np
        import phase8_mission as cli
        from pbl6_edge.camera.frames import CameraFrame
        from pbl6_edge.communication.motion_mock import MotionMock

        class MovingPeer(MotionMock):
            def tick(self):
                # Simulated wheel plant for this test only. The real wheel map
                # and encoder feedback remain the deployed source of truth.
                self.targets = tuple(120 if self.armed and duty else 0 for duty in self.pwm)
                super().tick()

        peer = MovingPeer(monotonic,pwm_field=True,mission_field=True)
        image = np.full((240,320,3),240,np.uint8)
        image[:,128:192] = 10

        class Camera:
            calls = 0
            def capture(self):
                # Every 40th frame is late, as in field run 2026-12-28 13:45:44.
                self.calls += 1
                sleep(.085 if self.calls % 40 == 0 else .03)
                return CameraFrame(image,{'ReceivedMonotonicNs':monotonic_ns()},30)
            def close(self): pass

        class Markers:
            def __init__(self,*_,**kwargs):
                self.next = 0
                self.thresholds = [(4,'START',1),(10,'STATION',2),(22,'STATION',2),(34,'END',3)]
            def update(self, fid, image, encoder, now, segment, active, eligible, **_):
                event = None
                if active and encoder and self.next < len(self.thresholds):
                    data = encoder[1]
                    counts = [data['left_count'],data['right_count']]
                    threshold,kind,count = self.thresholds[self.next]
                    if sum(counts)/2 >= threshold:
                        self.next += 1
                        event = dict(event='marker_observed',kind=kind,count=count,encoder_counts=counts,
                                     frame_id=fid,last_bar_relative_m=0.)
                return dict(ready=True,pending=False,visible_bars=0,event=event)
            def acknowledge(self): pass

        def operator():
            sleep(1.2)
            yield 'START\n'
            sleep(15.)
            yield 'ABORT\n'

        with TemporaryDirectory() as temp:
            root = Path(temp)
            curves = root/'map.json'
            curves.write_text(json.dumps({'version':1,'measured':True,'load_condition':'loaded',
                                          'left':[[120,.07],[190,.15],[255,.25]],'right':[[130,.07],[200,.15],[255,.25]]}))
            out = root/'run'
            with (patch.object(cli,'NativeUsbTransport',return_value=peer),patch.object(cli,'usb_camera',return_value=Camera()),
                  patch.object(cli,'LiveMarkerMonitor',Markers),
                  patch.object(cli,'observe_bars',return_value=Observation((None,),False)),patch.object(cli.sys,'stdin',operator()),patch('builtins.print')):
                result = cli.main(['--mode','AUTONOMOUS_FIELD','--serial-port','mock',
                                   '--experimental-wheel-map',str(curves),'--output',str(out),'--task-seconds','.1','--no-web','--routes-dir',str(root/'routes')])
            summary = json.loads((out/'summary.json').read_text())
            events = [json.loads(line) for line in (out/'mission.jsonl').read_text().splitlines()]
            self.assertEqual(result,0,events[-4:])
            self.assertEqual(summary['stations'],['S01','S02'])
            self.assertEqual(summary['result'],'COMPLETED')
            self.assertEqual(sum(c.name=='ARM_PWM' for c in peer.commands),3)
            self.assertFalse(peer.armed)
            self.assertTrue(any(e.get('event') == 'camera_frame_late' and e['mission_state'] in ('NAVIGATING','STATION_EXIT') for e in events))

    def run_turn(self, first, *, turn=True, markers=True, stations=0, web=()):
        """Run the real loop against a wheel plant whose line view follows the turn."""
        import numpy as np
        import phase8_mission as cli
        from math import pi, radians, tan
        from pbl6_edge.camera.frames import CameraFrame
        from pbl6_edge.communication.motion_mock import MotionMock

        class TurningPeer(MotionMock):
            heading = 0.
            reversed_wheels = 0
            def tick(self):
                self.targets = tuple((120 if min(self.pwm) >= 0 else 90) if self.armed and duty else 0 for duty in self.pwm)
                before = list(self.encoder_counts)
                super().tick()
                moved = [a-b for a,b in zip(self.encoder_counts,before)]
                if min(self.pwm) < 0:
                    self.reversed_wheels += sum(moved)
                    self.heading += (1 if self.pwm[0] < 0 else -1)*sum(moved)*.01021/.150

        peer = TurningPeer(monotonic,pwm_field=True,mission_field=True,turn=turn)
        image = np.full((240,320,3),240,np.uint8)
        image[:,128:192] = 10

        class Camera:
            def capture(self):
                sleep(.03)
                return CameraFrame(image,{'ReceivedMonotonicNs':monotonic_ns()},30)
            def close(self): pass

        class Markers:
            def __init__(self,*_,**__):
                self.next = 0
                self.thresholds = [(4,'START',1),*[(16+12*i,'STATION',2) for i in range(stations)],
                                   (16+12*stations,'END',3)] if markers else []
            def update(self, fid, image, encoder, now, segment, active, eligible, **_):
                event = None
                if active and encoder and self.next < len(self.thresholds):
                    counts = [encoder[1]['left_count'],encoder[1]['right_count']]
                    threshold,kind,count = self.thresholds[self.next]
                    if sum(counts)/2 >= threshold:
                        self.next += 1
                        event = dict(event='marker_observed',kind=kind,count=count,encoder_counts=counts,
                                     frame_id=fid,last_bar_relative_m=0.)
                return dict(ready=True,pending=False,visible_bars=0,event=event)
            def acknowledge(self): pass

        def look(*_,**__):
            error = pi-peer.heading
            return ('CLUSTER',-.165*tan(error),error) if abs(error) < radians(20) else None

        def operator():
            sleep(1.2)
            yield first+'\n'
            sleep(25.)
            yield 'ABORT\n'

        with TemporaryDirectory() as temp:
            root = Path(temp)
            curves = root/'map.json'
            curves.write_text(json.dumps({'version':1,'measured':True,'load_condition':'loaded',
                                          'left':[[120,.07],[190,.15],[255,.25]],'right':[[130,.07],[200,.15],[255,.25]]}))
            out = root/'run'
            with (patch.object(cli,'NativeUsbTransport',return_value=peer),patch.object(cli,'usb_camera',return_value=Camera()),
                  patch.object(cli,'LiveMarkerMonitor',Markers),patch.object(cli,'find_direction',look),
                  patch.object(cli,'observe_bars',return_value=Observation((None,),False)),patch.object(cli.sys,'stdin',operator()),patch('builtins.print')):
                result = cli.main(['--mode','AUTONOMOUS_FIELD','--serial-port','mock',
                                   '--experimental-wheel-map',str(curves),'--output',str(out),'--task-seconds','.1',*(web or ['--no-web']),'--routes-dir',str(root/'routes')])
            summary = json.loads((out/'summary.json').read_text())
            events = [json.loads(line) for line in (out/'mission.jsonl').read_text().splitlines()]
        return result,summary,events,peer

    def test_end_is_followed_by_a_half_turn_that_stops_on_the_line(self):
        from math import degrees
        result,summary,events,peer = self.run_turn('START')
        self.assertEqual((result,summary['result'],summary['half_turns']),(0,'COMPLETED',1),events[-6:])
        self.assertLess(abs(degrees(peer.heading)-180),12)
        self.assertLess(summary['distance_m'],.30)
        self.assertFalse(peer.armed)
        turn = [c for c in peer.commands if c.name == 'SET_MANUAL_PWM']
        self.assertTrue(any(int(c.payload['left_pwm']) > 0 < int(c.payload['right_pwm']) for c in turn))
        self.assertTrue(any(int(c.payload['left_pwm']) < 0 < int(c.payload['right_pwm']) for c in turn))
        checked = [e for e in events if e.get('event') == 'half_turn_checked'][-1]
        self.assertGreater(checked['advanced_m'],.03)
        self.assertTrue(any(e.get('event') == 'half_turn_planned' for e in events))

    def test_operator_can_turn_the_car_without_a_route(self):
        result,summary,events,peer = self.run_turn('TURN',markers=False)
        self.assertEqual((result,summary['result'],summary['half_turns']),(0,'COMPLETED',1),events[-6:])
        self.assertFalse(any(c.name == 'SET_WHEEL_PWM' for c in peer.commands))

    def test_inspection_trip_over_the_web_page(self):
        import phase8_mission as cli
        import socket
        from threading import Thread
        from urllib.error import HTTPError
        from urllib.request import Request, urlopen
        with socket.socket() as probe:
            probe.bind(('127.0.0.1',0))
            port = probe.getsockname()[1]
        log, key = [], 'k'*40
        def status():
            return json.loads(urlopen(f'http://127.0.0.1:{port}/status.json',timeout=2).read())
        def post(**body):
            request = Request(f'http://127.0.0.1:{port}/mission/command',json.dumps(body).encode(),{'X-Mission-Token':key})
            try:
                return urlopen(request,timeout=2).status
            except HTTPError as error:
                return error.code
        def wait(state, station=None):
            deadline = monotonic()+15
            while monotonic() < deadline:
                try:
                    now = status()
                    if now.get('mission_state') == state and station in (None,now.get('station_id')):
                        return now
                except OSError:
                    pass
                sleep(.05)
            raise AssertionError(f'{state} not reached: {status()}')
        def operate():
            try:
                deadline = monotonic()+10
                while monotonic() < deadline:
                    try:
                        if status().get('mission_state') == 'IDLE' and not status().get('start_blocker'):
                            break
                    except OSError:
                        pass
                    sleep(.05)
                log.append(post(command='GO_HOME'))
                log.append(post(command='GOTO',station=7,z=100))
                log.append(post(command='GOTO',station=2,z=100))
                log.append(wait('INSPECTING','S02')['inspection']['next'])
                log.append(post(command='GOTO',station=1))
                log.append(post(command='PTZ_POSE',pan=200,z=10))
                log.append(post(command='GOTO',station=3))
                wait('INSPECTING','S03')
                log.append(post(command='GO_HOME'))
            except BaseException as error:
                log.append(repr(error))
        Thread(target=operate,daemon=True).start()
        with TemporaryDirectory() as temp:
            token = Path(temp)/'token'
            token.write_text(key)
            result,summary,events,peer = self.run_turn('',turn=False,stations=3,web=['--web-port',str(port),'--web-token-file',str(token)])
        self.assertEqual(log,[409,400,202,[3,4,5,6],409,400,202,202])
        self.assertEqual((result,summary['stations']),(0,['S01','S02','S03']),events[-4:])

    def test_old_firmware_finishes_at_end_without_a_turn(self):
        result,summary,events,peer = self.run_turn('START',turn=False)
        self.assertEqual((result,summary['result'],summary['half_turns']),(0,'COMPLETED',0),events[-6:])
        self.assertTrue(any(e.get('event') == 'half_turn_skipped' for e in events))
        self.assertEqual(peer.reversed_wheels,0)

    def test_camera_that_stays_silent_still_stops_the_mission(self):
        import phase8_mission as cli
        self.assertLessEqual(cli.CAMERA_MISS_S,cli.MOTION_AGE_S)
        self.assertLessEqual(cli.CAMERA_MISS_FRAMES*.05,cli.CAMERA_MISS_S)

    def test_start_gate_messages(self):
        import phase8_mission as cli
        bars = [0]
        gate = cli.StartBarGate(True,lambda image: Observation((None,)*bars[0],False))
        self.assertIsNotNone(gate.blocker())
        def look(count,start):
            bars[0] = count
            for i in range(5):
                gate.update(start+.25*i,object())
            return gate.blocker()
        self.assertIn('Lùi xe',look(0,1.))
        self.assertIsNone(look(1,10.))
        self.assertIn('nhiều vạch',look(2,20.))
        self.assertIsNone(cli.StartBarGate(False,None).blocker())

    def test_log_writer_does_not_wait_for_a_slow_disk_and_keeps_order(self):
        import phase8_mission as cli
        written = []
        def slow(line):
            sleep(.05)
            written.append(line)
        writer = cli.LogWriter(slow)
        started = monotonic()
        for i in range(10):
            writer.put(i)
        self.assertLess(monotonic()-started,.04)
        writer.close()
        self.assertEqual(written,list(range(10)))
        writer.put('after')
        self.assertEqual(written[-1],'after')

    def test_slow_loop_names_the_stage(self):
        import phase8_mission as cli
        timer = cli.LoopTimer()
        timer.mark('camera')
        self.assertIsNone(timer.slow())
        sleep(.17)
        timer.mark('status')
        slow = timer.slow()
        self.assertGreaterEqual(slow['stages_ms']['status'],160)
        self.assertLess(slow['cpu_ms'],100)


if __name__ == '__main__':
    unittest.main()
