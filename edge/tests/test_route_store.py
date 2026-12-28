from datetime import datetime
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import sleep
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

import cv2
import numpy as np

from pbl6_edge.mission.route_store import RouteStore, StationAnalyzer
from pbl6_edge.ptz.station_capture import StationCapture
from pbl6_edge.camera.frames import CameraError

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts'))
FOUND = [dict(nhan='Early_blight', tin_cay=.9, xyxy=[100., 80., 400., 300.])]


class Detector:
    path = Path('model.onnx')

    def __init__(self, delay=0., failures=0):
        self.delay, self.failures = delay, failures

    def infer(self, image):
        sleep(self.delay)
        if self.failures:
            self.failures -= 1
            raise RuntimeError('inference')
        return FOUND, 12.3


class RouteTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.store = RouteStore(self.base/'routes')
        self.store.begin('ab'*16, datetime(2026, 12, 27, 17, 5, 12).astimezone())
        self.id = '20261227-170512-abababab'
        self.events = []

    def photo(self, station='S01', preset='PAN_000'):
        path = self.base/f'{station}{preset}.png'
        cv2.imwrite(str(path), np.full((480, 640, 3), 128, np.uint8))
        return dict(station=station, preset=preset, path=path, captured_at_unix=1.)

    def analyzer(self, detector, **options):
        analyzer = StationAnalyzer(self.store, lambda: detector, self.events.append, **options)
        self.addCleanup(analyzer.close)
        return analyzer

    def test_route_appears_with_first_photo_and_groups_two_per_station(self):
        self.assertEqual(self.store.listing(), [])
        analyze = self.analyzer(Detector())
        for station, preset in (('S01', 'PAN_000'), ('S01', 'PAN_180'), ('S02', 'PAN_180'), ('S02', 'PAN_000')):
            path = analyze(self.photo(station, preset))
            self.assertTrue(path.is_file())
        row, = self.store.listing()
        self.assertEqual((row['id'], row['stations'], row['images'], row['status']), (self.id, 2, 4, 'RUNNING'))
        detail = self.store.detail(self.id)
        self.assertEqual([[i['pan'] for i in s['images']] for s in detail['stations']], [[0, 180], [0, 180]])
        self.assertEqual(detail['stations'][0]['images'][0]['names'], ['Early blight'])
        shown = cv2.imdecode(np.frombuffer(self.store.jpeg(self.id, 'S01-PAN_000.jpg'), np.uint8), cv2.IMREAD_COLOR)
        self.assertGreater(int(np.ptp(shown[200, 90:110])), 40)
        self.store.finish('FAULT_STOP', 'RIGHT_STALL')
        self.assertEqual(self.store.listing()[0]['status'], 'FAULT_STOP')

    def test_failed_analysis_keeps_driving_and_is_retried_at_the_end(self):
        analyze = self.analyzer(Detector(failures=1))
        analyze(self.photo())
        self.assertEqual(self.store.detail(self.id)['stations'][0]['images'][0]['state'], 'PENDING')
        analyze.retry_pending()
        self.assertEqual(self.store.pending(), [])

    def test_repeated_failure_is_reported_not_shown_as_healthy(self):
        analyze = self.analyzer(Detector(failures=9))
        analyze(self.photo())
        analyze.retry_pending()
        image = self.store.detail(self.id)['stations'][0]['images'][0]
        self.assertEqual((image['state'], image['image'], image['names']), ('ERROR', None, []))

    def test_slow_analysis_does_not_hold_the_station(self):
        analyze = self.analyzer(Detector(delay=.4), wait_s=.05)
        analyze(self.photo())
        self.assertIn('leaf_image_deferred', [e['event'] for e in self.events])
        self.assertEqual(self.store.pending(), ['S01-PAN_000'])
        analyze.retry_pending()
        self.assertEqual(self.store.pending(), [])

    def test_delete_refuses_current_route_and_unsafe_ids(self):
        self.analyzer(Detector())(self.photo())
        for value in (self.id, '../routes', None, '20200101-000000-aaaaaaaa'):
            self.assertIsNotNone(self.store.delete(value))
        later = RouteStore(self.base/'routes')
        self.assertEqual(later.listing()[0]['status'], 'INTERRUPTED')
        self.assertIsNone(later.delete(self.id))
        self.assertEqual(list((self.base/'routes').iterdir()), [])

    def test_web_serves_only_route_files(self):
        from camera_debug import Preview, serve
        self.analyzer(Detector())(self.photo())
        with serve('127.0.0.1', 0, Preview(state='x'), get_handler=self.store.web_get) as port:
            url = f'http://127.0.0.1:{port}'
            self.assertEqual(json.loads(urlopen(url+'/routes.json').read())[0]['id'], self.id)
            image = urlopen(f'{url}/routes/{self.id}/S01-PAN_000.jpg?v=1')
            self.assertEqual(image.headers['Content-Type'], 'image/jpeg')
            for bad in (f'/routes/{self.id}/route.json', f'/routes/{self.id}/..%2froute.json', '/routes/x.json',
                        f'/routes/{self.id}/S01-PAN_000.png', '/routes/../../etc/passwd'):
                with self.assertRaises(HTTPError):
                    urlopen(url+bad)

    def test_camera_streams_until_settled_and_returns_analyzer_path(self):
        frames = []

        class Camera:
            def __init__(self, *_, **__): pass
            def __enter__(self): return self
            def __exit__(self, *_): pass
            def capture(self):
                sleep(.02)
                frames.append(1)
                return type('F', (), dict(bgr=np.full((480, 640, 3), len(frames), np.uint8), capture_ms=1., metadata={}))()

        capture = StationCapture('cam', self.base/'out', self.analyzer(Detector()), settle_s=.2)
        with patch('pbl6_edge.ptz.station_capture.UsbWebcam', Camera):
            path = capture('S01', 'session', 'PAN_000', dict(command_id='x', pan_estimated=0, z_estimated_mm=20))
        self.assertGreater(len(frames), 3)
        self.assertEqual(path.parent.name, self.id)
        self.assertEqual(int(cv2.imread(str(path))[0, 0, 0]), len(frames))

    def test_camera_that_reappears_is_retried(self):
        opened = []

        class Camera:
            def __init__(self, *_, **__): pass
            def __enter__(self):
                opened.append(1)
                if len(opened) < 3:
                    raise CameraError('Cannot open')
                return self
            def __exit__(self, *_): pass
            def capture(self):
                return type('F', (), dict(bgr=np.zeros((480, 640, 3), np.uint8), capture_ms=1., metadata={}))()

        position = dict(command_id='x', pan_estimated=0, z_estimated_mm=20)
        with patch('pbl6_edge.ptz.station_capture.UsbWebcam', Camera), patch('pbl6_edge.ptz.station_capture.time.sleep'):
            StationCapture('cam', self.base/'out', retry_s=5.)('S01', 'session', 'PAN_000', position)
            self.assertEqual(len(opened), 3)
            opened.clear()
            with self.assertRaises(CameraError):
                StationCapture('cam', self.base/'out')('S01', 'session', 'PAN_000', position)


if __name__ == '__main__':
    unittest.main()
