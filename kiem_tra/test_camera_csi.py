import sys, unittest
from types import SimpleNamespace
from unittest.mock import patch
from raspberry_pi.phan_xe.nguon_camera_tram import NguonCameraTram

class TestCSI(unittest.TestCase):
    def test_format_lifecycle_and_frame(self):
        calls=[]
        frame=SimpleNamespace(ndim=3,shape=(480,640,3))
        class Fake:
            def __init__(self,**kw):calls.append(('init',kw))
            def create_video_configuration(self,**kw):calls.append(('cfg',kw));return kw
            def configure(self,cfg):pass
            def start(self):calls.append('start')
            def capture_array(self,name):self.name=name;return frame
            def stop(self):calls.append('stop')
            def close(self):calls.append('close')
        with patch.dict(sys.modules,{'picamera2':SimpleNamespace(Picamera2=Fake)}):
            source=NguonCameraTram(dict(loai='picamera2',camera_num=0,width=640,height=480,fps=15))
            self.assertIs(source.doc(),frame)
            self.assertEqual(calls[1][1]['main']['format'],'RGB888')
            self.assertFalse(calls[1][1]['queue'])
            source.close()
            self.assertEqual(calls[-2:],['stop','close'])

    def test_reject_usb_configuration(self):
        with self.assertRaises(ValueError):NguonCameraTram({'loai':'usb'})

    def test_start_error_releases_camera(self):
        calls=[]
        class Fake:
            def __init__(self,**kw):pass
            def create_video_configuration(self,**kw):return kw
            def configure(self,cfg):raise RuntimeError('CSI unavailable')
            def close(self):calls.append('closed')
        with patch.dict(sys.modules,{'picamera2':SimpleNamespace(Picamera2=Fake)}):
            with self.assertRaises(RuntimeError):
                NguonCameraTram(dict(loai='picamera2',width=640,height=480,fps=15))
        self.assertEqual(calls,['closed'])
