import unittest
from raspberry_pi.phan_camera.cum_camera import CumCamera
from raspberry_pi.phan_camera.tac_vu import TacVu
class Uno:
    def __init__(self):self.sent=[];self.fail=False
    def lenh(self, command):
        self.sent.append(command)
        if self.fail:raise RuntimeError('MANUAL_ZERO_REQUIRED')
        return 'DONE'
class Khoa:
    def kiem_tra(self):pass
class TestGocTay(unittest.TestCase):
    def setUp(self):
        self.uno=Uno();self.cfg={'z_max_mm':100,'pan_min':30,'pan_max':150,'tilt_min':60,'tilt_max':120,'on_dinh_s':0}
        self.cum=CumCamera(self.uno,Khoa(),self.cfg)
    def test_explicit_zero_only_no_auto_home(self):
        with self.assertRaises(ValueError):self.cum.home()
        with self.assertRaises(ValueError):self.cum.tu_the(0,90,90)
        self.assertEqual(self.uno.sent,[])
        self.cum.home(True);self.assertEqual(self.uno.sent,['SET_ZERO'])
        self.cum.tu_the(10,150,60);self.assertEqual(self.uno.sent[-1],'POSE 10.00 150.00 60.00')
    def test_original_angles_and_fault(self):
        self.cum.home(True)
        for z,p,t in [(0,0,90),(0,151,90),(0,90,59),(101,90,90)]:
            with self.assertRaises(ValueError):self.cum.tu_the(z,p,t)
        self.uno.fail=True
        with self.assertRaises(RuntimeError):self.cum.tu_the(0,90,90)
        self.assertFalse(self.cum.goc_z_da_xac_nhan)
    def test_scan_cannot_redefine_unknown_zero(self):
        task=object.__new__(TacVu);task.khoa=Khoa();task.cum=self.cum;task.cfg={'quet':{}}
        with self.assertRaisesRegex(RuntimeError,'gốc Z'):task.thuc_hien({'loai':'quet','z':0})
        self.assertEqual(self.uno.sent,[])
