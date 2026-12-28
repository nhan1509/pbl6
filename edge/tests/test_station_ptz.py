import json
from time import monotonic, sleep
import unittest

from pbl6_edge.ptz.jsonl import PTZChannel
from pbl6_edge.ptz.station_task import StationPTZTask, scan_presets


class StationTaskTests(unittest.TestCase):
    def test_pan_scan_alternates_direction_and_keeps_confirmed_z(self):
        self.assertEqual(scan_presets('S01', 75), [
            ('PAN_000', (0, 75)), ('PAN_180', (180, 75))])
        self.assertEqual(scan_presets('S02', 75), [
            ('PAN_180', (180, 75)), ('PAN_000', (0, 75))])
        self.assertEqual(scan_presets('S03', 75), [
            ('PAN_000', (0, 75)), ('PAN_180', (180, 75))])
        with self.assertRaises(ValueError):
            scan_presets('S01', 151)

    def setUp(self):
        self.channel = PTZChannel()
        self.events, self.commands, self.images, self.command_payloads = [], [], [], []
        self.task = StationPTZTask(self.channel,self.capture,self.events.append,
                                   [('FRONT',(90,50)),('HIGH',(90,150))])
        self.addCleanup(self.task.close)
        self.state = 'UNHOMED'
        self.position = (90,90,0)
        self.held = False
        self.now = monotonic()

    def capture(self, station, session, preset, data):
        self.images.append((station,preset,data['z_estimated_mm']))
        return preset+'.png'

    def pump(self, stopped=True, reject=None):
        self.now += .04
        self.task.update(self.now,True,stopped)
        raw = self.channel.take(self.now,allow_motion=self.task.permit)
        if not raw:
            return
        command = json.loads(raw)
        name = command['type']
        self.commands.append(name)
        self.command_payloads.append(command)
        if name == 'PTZ_HOME':
            self.state = 'READY'
            self.position = (90,90,0)
            self.held = False
        elif name == 'PTZ_PRESET':
            self.state = 'POSITION_REACHED'
            p = command['payload']
            self.position = p['pan'],p['tilt'],p['z_mm']
            self.held = False
        elif name == 'PTZ_PAN':
            self.state = 'POSITION_REACHED'
            self.position = (command['payload']['pan'], *self.position[1:])
            self.held = False
        elif name == 'PTZ_HOLD':
            self.held = True
        elif name == 'PTZ_STOP':
            self.state = 'UNHOMED'
            self.held = False
        reply = dict(v=1,minor=self.task.protocol_minor,held=int(self.held),unloaded=0,verified_physical=False,
                     command_id=command['command_id'],high=command['sequence'],
                     status='REJECTED' if reject==name else 'EXECUTED',
                     error='RANGE' if reject==name else 'NONE',ptz_state=self.state,
                     stable=1,z_min=int(self.position[2]==0),z_max=int(self.position[2]==150),
                     armed=0,capture_ready=int(self.state=='POSITION_REACHED'),
                     pan_estimated=self.position[0],tilt_estimated=None,z_estimated_mm=self.position[2])
        for byte in json.dumps(reply).encode()+b'\n':
            self.channel.vehicle(byte)

    def begin_inspection(self):
        self.task.close()
        self.task = StationPTZTask(self.channel,self.capture,self.events.append,[],hold_pose=True)
        self.addCleanup(self.task.close)
        self.task.configure_scan(130)
        self.task.start_prepare(self.now)
        for _ in range(12):
            self.pump()
        self.assertTrue(self.task.prepared)
        self.task.cancel_task()
        self.task.start_inspection('S03',self.now)
        for _ in range(4):
            self.pump()

    def test_operator_moves_the_camera_and_the_car_may_leave_only_from_a_held_pose(self):
        self.begin_inspection()
        self.assertEqual((self.task.status,self.task.stage,self.task.ready_for_drive),('RUNNING','INSPECT',False))
        self.assertFalse(self.task.set_inspect_pose(181,50))
        self.assertFalse(self.task.set_inspect_pose(90,151))
        self.assertTrue(self.task.set_inspect_pose(45,60))
        self.assertTrue(self.task.set_inspect_pose(90,40))
        for _ in range(6):
            self.pump()
        self.assertEqual((self.position,self.held,self.task.stage),((90,90,40),True,'INSPECT'))
        moves = [c['payload'] for c in self.command_payloads if c['type'] == 'PTZ_PRESET']
        self.assertEqual(len(moves),2)
        self.assertTrue(self.task.end_inspection())
        self.assertFalse(self.task.set_inspect_pose(0,60))
        for _ in range(4):
            self.pump()
        self.assertEqual((self.task.status,self.task.ready_for_drive,self.held),('COMPLETED',True,True))

    def test_inspection_leaves_the_limit_switches_before_driving(self):
        for z,travel in ((0,10),(150,140)):
            self.setUp()
            self.begin_inspection()
            self.task.set_inspect_pose(180,z)
            for _ in range(6):
                self.pump()
            self.assertEqual(self.position[2],z)
            self.task.end_inspection()
            for _ in range(8):
                self.pump()
            self.assertEqual((self.task.status,self.position,self.held),('COMPLETED',(180,90,travel),True))

    def test_live_view_opens_the_camera_only_while_needed(self):
        import numpy as np
        from threading import Lock
        from types import SimpleNamespace
        from pbl6_edge.ptz.live_view import PlantLiveView
        opened = []
        class Camera:
            def __enter__(self): opened.append('open'); return self
            def __exit__(self, *_): opened.append('close')
            def capture(self): sleep(.01); return SimpleNamespace(bgr=np.zeros((48,64,3),np.uint8))
        capture = SimpleNamespace(_camera_lock=Lock(),device='x')
        view = PlantLiveView(capture,self.events.append,open_camera=Camera)
        self.assertIsNone(view.latest())
        view.start()
        view.start()
        sleep(.3)
        self.assertTrue(view.latest().startswith(b'\xff\xd8'))
        view.stop()
        self.assertIsNone(view.latest())
        with capture._camera_lock:
            self.assertEqual(opened,['open','close'])

    def test_complete_sequence_and_park(self):
        self.pump(False)
        self.pump(False)
        self.assertTrue(self.task.ready_for_drive)
        self.task.start_task('S01',self.now)
        for _ in range(200):
            self.pump()
            sleep(.001)
            if self.task.status=='COMPLETED':
                break
            self.assertFalse(self.task.ready_for_drive)
        self.assertEqual(self.task.status,'COMPLETED')
        self.assertEqual(self.images,[('S01','FRONT',50),('S01','HIGH',150)])
        self.assertEqual([c for c in self.commands if c!='PTZ_STATUS'],
                         ['PTZ_HOME','PTZ_PRESET','PTZ_PRESET','PTZ_PRESET','PTZ_STOP'])
        self.assertEqual(self.position,(90,90,0))
        self.assertTrue(self.task.ready_for_drive)
        self.assertFalse(self.task.permit)

    def test_custom_scan_starts_at_180_on_even_stations(self):
        self.task.configure_scan(75)
        self.task.start_task('S02', self.now)
        for _ in range(250):
            self.pump()
            sleep(.001)
            if self.task.status == 'COMPLETED':
                break
        motion = [item for item in self.commands if item == 'PTZ_PRESET']
        self.assertEqual(len(motion), 3)
        targets = [item['payload'] for item in self.command_payloads if item['type'] == 'PTZ_PRESET']
        self.assertEqual(targets, [{'pan': 180, 'tilt': 90, 'z_mm': 75},
                                   {'pan': 0, 'tilt': 90, 'z_mm': 75},
                                   {'pan': 90, 'tilt': 90, 'z_mm': 0}])
        self.assertEqual([item[1] for item in self.images], ['PAN_180', 'PAN_000'])
        self.assertEqual([item[2] for item in self.images], [75, 75])
        self.assertEqual(self.task.status, 'COMPLETED')

    def test_vehicle_motion_cancels_without_capture(self):
        self.task.start_task('S02',self.now)
        self.pump()
        self.pump(False)
        for _ in range(5):
            self.pump(False)
        self.assertEqual(self.task.status,'FAILED')
        self.assertIn('PTZ_STOP',self.commands)
        self.assertFalse(self.task.ready_for_drive)
        self.assertFalse(self.images)

    def test_hold_pose_prepares_once_scans_pan_only_and_homes_at_end(self):
        self.task.hold_pose = True
        self.task.configure_scan(100)
        self.pump(False)
        self.pump(False)
        self.assertTrue(self.task.ready_for_drive)

        def complete():
            for _ in range(250):
                self.pump()
                sleep(.001)
                if self.task.status == 'COMPLETED':
                    break
            self.assertEqual(self.task.status, 'COMPLETED')

        self.task.start_prepare(self.now)
        complete()
        self.assertTrue(self.task.prepared and self.held)
        self.task.cancel_task()
        for station in ('S01', 'S02'):
            self.task.start_task(station, self.now)
            complete()
            self.assertTrue(self.held)
            self.assertEqual(self.position[1:], (90, 100))
            self.task.cancel_task()
        self.assertEqual(self.images, [('S01','PAN_000',100), ('S01','PAN_180',100),
                                       ('S02','PAN_180',100), ('S02','PAN_000',100)])
        self.task.start_finish(self.now)
        complete()
        self.assertEqual(self.position, (90,90,0))
        self.assertFalse(self.held or self.task.prepared)
        self.assertEqual([c for c in self.commands if c != 'PTZ_STATUS'],
                         ['PTZ_HOME','PTZ_PRESET','PTZ_HOLD','PTZ_PAN','PTZ_HOLD','PTZ_PAN','PTZ_HOLD',
                          'PTZ_PAN','PTZ_HOLD','PTZ_PAN','PTZ_HOLD','PTZ_HOME','PTZ_PRESET','PTZ_STOP'])

    def test_arm_can_supersede_idle_status(self):
        self.task.update(self.now,True,False)
        self.assertTrue(self.task.pending)
        self.task.update(self.now+.1,False,False)
        self.task.update(self.now+2.,False,False)
        self.assertEqual(self.task.status,'IDLE')
        self.assertFalse(self.task.ready_for_drive)

    def test_manual_pan_z_hold_without_tilt_feedback(self):
        self.task.hold_pose = True
        self.pump(False)
        self.pump(False)
        self.assertFalse(self.task.manual_pose_held)
        self.task.start_manual_pose(self.now, (75, 20))
        for _ in range(100):
            self.pump()
            if self.task.status == 'COMPLETED':
                break
        self.assertTrue(self.task.manual_pose_held)
        self.assertFalse(self.task.ready_for_drive)
        self.assertEqual(self.position, (75, 90, 20))

    def test_reset_can_home_unreferenced_z_above_minimum(self):
        self.task.hold_pose = True
        self.position = (90,90,50)
        self.pump(False)
        self.pump(False)
        self.assertFalse(self.task.ready_for_drive)
        self.assertTrue(self.task.can_reset(self.now))
        self.task.start_reset(self.now)
        for _ in range(100):
            self.pump()
            if self.task.status == 'COMPLETED':
                break
        self.assertEqual(self.task.status,'COMPLETED')
        self.assertEqual(self.position,(90,90,0))
        self.assertTrue(self.task.ready_for_drive)
