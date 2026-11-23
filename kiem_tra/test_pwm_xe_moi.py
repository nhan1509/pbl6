import unittest
from raspberry_pi.phan_xe.xe_esp32 import XeESP32
class TestPWMXeMoi(unittest.TestCase):
    def make(self, approach,run):
        return XeESP32(None,None,{'pwm_tiep_can':approach,'pwm_chay':run},{'tram':[]},lambda e:None)
    def test_reject_old_and_invalid_speeds(self):
        for approach,run in [(45,65),(90,101),(100,90),(True,100),(90.0,100)]:
            with self.assertRaises(ValueError):self.make(approach,run)
    def test_current_floor_and_cap(self):
        self.assertEqual(self.make(90,100).phase,'BOOT')
