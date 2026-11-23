import json, unittest
from pathlib import Path
from raspberry_pi.phan_xe.nhan_vach_do import NhanVach

class WideMarkerTest(unittest.TestCase):
    def setUp(self):
        import cv2,numpy as np
        self.cv2,self.np=cv2,np
        root=Path(__file__).resolve().parents[1]
        self.cfg=json.loads((root/'cau_hinh/xe.json').read_text())['vach']
        self.cfg.update(roi=[0,.02,1,.95],khoang_cach_cap_do_max=.55,khoang_cach_cap_end_max=.55)

    def image(self,color):
        frame=self.np.full((480,640,3),220,dtype=self.np.uint8)
        self.cv2.rectangle(frame,(0,31),(103,175),color,-1)
        self.cv2.rectangle(frame,(416,39),(639,191),color,-1)
        return frame

    def test_red_and_blue_pairs_across_wide_black_line(self):
        for color,kind in [((0,0,255),'TRAM'),((255,0,0),'END')]:
            obs=NhanVach(self.cfg).doc(self.image(color),1,0)
            self.assertEqual(obs.loai,kind)
            self.assertAlmostEqual(obs.x,.5,delta=.02)

    def test_one_side_is_not_station(self):
        for cut in (slice(0,130),slice(400,640)):
            frame=self.image((0,0,255));frame[:,cut]=220
            self.assertEqual(NhanVach(self.cfg).doc(frame,1,0).loai,'')

if __name__=='__main__':unittest.main()
