import unittest,json,queue,tempfile
from pathlib import Path
from raspberry_pi.phan_xe.xe_esp32 import XeESP32
from raspberry_pi.phan_xe.nhan_vach_do import QuanSat, NhanVach
from raspberry_pi.dieu_phoi.bo_dieu_phoi import BoDieuPhoi
from raspberry_pi.dieu_phoi.trang_thai import TrangThai
from raspberry_pi.dung_chung.kieu_du_lieu import Lenh
ROOT=Path(__file__).resolve().parents[1]

class Clock:
    t=10.0
    def __call__(self): return self.t

class Net:
    def __init__(self,clock): self.clock=clock;self.n=0;self.sent=[];self.messages=[]
    def gui(self,op,value=None):
        self.n+=1;self.sent.append((str(self.n),op,value));return str(self.n)
    def song(self): pass
    def doc(self):
        m=self.messages;self.messages=[];return m
    def close(self): pass

class Cam:
    def __init__(self):self.obs=None
    def doc(self):return self.obs
    def close(self):pass

class AdapterTest(unittest.TestCase):
    def setUp(self):
        self.clock=Clock();self.net=Net(self.clock);self.cam=Cam();self.events=[];self.seq=0
        self.cfg=json.loads((ROOT/'cau_hinh/xe.json').read_text())
        self.cfg['vach'].update(y_tiep_can=.45,y_dung=.75,y_dung_max=.9)
        self.route=json.loads((ROOT/'cau_hinh/tuyen.json').read_text())
        self.xe=XeESP32(self.net,self.cam,self.cfg,self.route,self.events.append,True,self.clock)
        self.xe.cap_nhat() # HELLO chỉ khi main đã sẵn sàng, không khi đang nạp model
        self.push_state(self.xe.ticket,True,True)
        self.xe.bat_dau_tuyen(self.route['tram'])

    def push_state(self,ticket,held,quiet,fault=False,mode=None):
        if mode is None:mode=0 if held else 1
        self.net.messages.append((self.clock(),f'PI 0 STATE {ticket} {int(held)} {int(quiet)} {int(fault)} {mode} 0 0'.split()))
        self.xe.cap_nhat()

    def frame(self,kind='',y=.5,x=.5,angle=0):
        self.clock.t+=.025;self.seq+=1
        self.cam.obs=QuanSat(self.seq,self.clock(),kind,x,y,angle)
        # Quan sát mới + telemetry mới
        self.xe.last_status=self.clock()
        self.xe.cap_nhat()

    def start_target(self,target,end=False):
        self.frame()
        if end:self.xe.den_end('end')
        else:self.xe.di_den('move_'+target,target)
        self.push_state(self.xe.run_ticket,False,False)
        if self.xe.phase=='LEAVE':
            for _ in range(self.cfg['vach']['clear_frames']):self.frame()
        self.assertEqual(self.xe.phase,'SEEK')

    def arrive(self,kind='TRAM'):
        for _ in range(3):self.frame(kind,.55)
        self.assertEqual(self.xe.phase,'APPROACH')
        self.frame(kind,.76)
        self.assertEqual(self.xe.phase,'WAIT_STOP')
        ticket=self.xe.ticket
        self.frame(kind,.78) # frame sau lệnh HOLD
        self.push_state(ticket,True,True)
        self.assertEqual(self.xe.phase,'IDLE')

    def test_six_stations_then_end(self):
        for target in self.route['tram']:
            self.start_target(target);self.arrive()
            self.assertEqual(self.events[-1].loai,'DEN_TRAM')
            self.assertEqual(self.events[-1].du_lieu,target)
            self.assertTrue(self.xe.da_khoa())
        self.start_target('END',True);self.arrive('END')
        self.assertEqual(self.events[-1].loai,'DEN_END')
        self.assertEqual(self.xe.next,6)
        with self.assertRaises(RuntimeError):self.xe.bat_dau_tuyen(self.route['tram'])

    def test_same_frame_not_counted_three_times(self):
        self.start_target('tram_01');self.frame('TRAM',.55)
        for _ in range(10):self.xe.cap_nhat()
        self.assertEqual(self.xe.hit,1)
        self.assertEqual(self.xe.phase,'SEEK')

    def test_no_resume_on_old_hold_status(self):
        self.start_target('tram_01')
        for _ in range(3):self.frame('TRAM',.76)
        self.assertEqual(self.xe.phase,'WAIT_STOP')
        self.push_state('1',True,True)
        self.assertEqual(self.xe.phase,'WAIT_STOP')
        self.assertFalse(any(e.loai=='DEN_TRAM' for e in self.events))

    def test_station_not_recounted_until_clear(self):
        self.start_target('tram_01');self.arrive()
        self.frame('TRAM',.78)
        self.xe.di_den('m2','tram_02');self.push_state(self.xe.run_ticket,False,False)
        for _ in range(10):self.frame('TRAM',.78)
        self.assertEqual(self.xe.phase,'LEAVE')
        self.assertEqual(self.xe.next,1)

    def test_resume_same_station_does_not_move(self):
        self.start_target('tram_01');self.arrive()
        before=len(self.net.sent)
        self.xe.di_den('resume','tram_01')
        self.assertEqual(len(self.net.sent),before)
        self.assertEqual(self.events[-1].ma,'resume')

    def test_stale_camera_stops(self):
        self.start_target('tram_01')
        self.clock.t+=1;self.xe.last_status=self.clock();self.xe.cap_nhat()
        self.assertTrue(self.xe.fault)
        self.assertEqual(self.net.sent[-1][1],'HOLD')

    def test_missing_telemetry_stops(self):
        self.start_target('tram_01');self.clock.t+=1;self.xe.cap_nhat()
        self.assertTrue(self.xe.fault)

    def test_early_end_stops(self):
        self.start_target('tram_01');self.frame('END',.55)
        self.assertTrue(self.xe.fault)

    def test_bad_final_position_stops(self):
        self.start_target('tram_01')
        for _ in range(3):self.frame('TRAM',.76)
        self.frame('TRAM',.96)
        self.push_state(self.xe.ticket,True,True)
        self.assertTrue(self.xe.fault)
        self.assertFalse(any(e.loai=='DEN_TRAM' for e in self.events))

    def test_unexpected_controller_mode_stops(self):
        self.start_target('tram_01')
        self.push_state(self.xe.run_ticket,False,False,mode=13)
        self.assertTrue(self.xe.fault)

    def test_avoidance_modes_do_not_count_or_stop_at_markers(self):
        self.start_target('tram_01')
        before=len(self.net.sent)
        for mode in range(2,12):
            self.push_state(self.xe.run_ticket,False,False,mode=mode)
            for _ in range(4):self.frame('TRAM',.76)
            self.assertFalse(self.xe.fault)
            self.assertEqual(self.xe.next,0)
            self.assertEqual(self.xe.phase,'AVOID')
        self.assertEqual(len(self.net.sent),before)
        self.push_state(self.xe.run_ticket,False,False,mode=1)
        self.assertEqual(self.xe.phase,'SEEK')
        self.arrive()
        self.assertEqual(self.xe.next,1)

    def test_avoidance_keeps_overall_deadline_and_stop_priority(self):
        self.start_target('tram_01')
        for _ in range(3):self.frame('TRAM',.55)
        self.push_state(self.xe.run_ticket,False,False,mode=2)
        self.clock.t+=15;self.frame()
        self.assertFalse(self.xe.fault)
        self.xe.dung('stop_during_avoid')
        self.assertEqual(self.net.sent[-1][1],'HOLD')
        self.push_state(self.xe.ticket,True,True)
        self.assertEqual(self.events[-1].loai,'DA_DUNG')

    def test_telemetry_loss_still_stops_during_avoidance(self):
        self.start_target('tram_01')
        self.push_state(self.xe.run_ticket,False,False,mode=2)
        self.clock.t+=1;self.xe.cap_nhat()
        self.assertTrue(self.xe.fault)
        self.assertEqual(self.net.sent[-1][1],'HOLD')

    def test_scan_error_keeps_original_photo_and_fails_task(self):
        from raspberry_pi.phan_camera.tac_vu import TacVu
        from raspberry_pi.phan_camera.camera_mo_phong import CameraMoPhong
        class Lock:
            def kiem_tra(self):pass
        class Rig:tu_the_hien_tai={}
        class AI:
            def chay(self,p):raise RuntimeError('model error')
        with tempfile.TemporaryDirectory() as d:
            saved=[];task=TacVu(Rig(),CameraMoPhong(),Lock(),d,saved.append,{},AI())
            with self.assertRaises(RuntimeError):task.thuc_hien({'loai':'chup'})
            self.assertEqual(len(saved),1)
            self.assertTrue(Path(saved[0]['ket_qua']['anh'][0]['anh']).exists())


    def test_dispatcher_full_route_and_no_continue_after_end(self):
        from kiem_tra.test_dieu_phoi import Cam as CameraTask
        q=queue.SimpleQueue();self.xe.phat=q.put
        self.xe.started=False;self.xe.start_armed=True
        camera=CameraTask(q);saved=[]
        dp=BoDieuPhoi(self.xe,camera,saved.append)
        self.frame()
        dp.nhan(Lenh('trip','BAT_DAU_CHUYEN',{'tram':self.route['tram']}))
        def deliver():
            while not q.empty():dp.su_kien(q.get())
        for i,target in enumerate(self.route['tram']):
            self.push_state(self.xe.run_ticket,False,False)
            if i:
                for _ in range(self.cfg['vach']['clear_frames']):self.frame()
            self.arrive();deliver()
            self.assertEqual(dp.state,TrangThai.DANG_CAMERA)
            self.assertEqual(camera.calls[-1][1]['tram'],target)
            self.assertEqual(camera.calls[-1][1]['loai'],'quet')
            camera.done();deliver()
        self.assertEqual(dp.state,TrangThai.DANG_DI_END)
        self.push_state(self.xe.run_ticket,False,False)
        for _ in range(self.cfg['vach']['clear_frames']):self.frame()
        self.arrive('END');deliver()
        self.assertEqual(dp.state,TrangThai.SAN_SANG)
        self.assertEqual(len(camera.calls),6)
        runs=sum(op=='RUN' for _,op,_ in self.net.sent)
        dp.nhan(Lenh('bad-resume','TIEP_TUC'))
        self.assertEqual(sum(op=='RUN' for _,op,_ in self.net.sent),runs)
        self.assertTrue(saved[-1]['loi'])

class DetectorTest(unittest.TestCase):
    def test_synthetic_colors_and_invalid_shape(self):
        try:
            import cv2,numpy as np
        except ImportError:self.skipTest('Cần OpenCV và numpy để kiểm tra ảnh')
        cfg=json.loads((ROOT/'cau_hinh/xe.json').read_text())['vach']
        d=NhanVach(cfg)
        f=np.full((480,640,3),220,dtype=np.uint8)
        self.assertEqual(d.doc(f,1,0).loai,'')
        cv2.rectangle(f,(120,330),(520,350),(0,0,255),-1)
        self.assertEqual(d.doc(f,2,0).loai,'TRAM')
        self.assertAlmostEqual(d.doc(f,2,0).y,340/480,places=2)
        f[:]=220;cv2.rectangle(f,(120,330),(520,350),(255,0,0),-1)
        self.assertEqual(d.doc(f,3,0).loai,'END')
        f[:]=220
        cv2.rectangle(f,(100,330),(300,350),(0,0,255),-1)
        cv2.rectangle(f,(340,330),(540,350),(0,0,255),-1)
        pair=d.doc(f,4,0)
        self.assertEqual(pair.loai,'TRAM')
        self.assertAlmostEqual(pair.x,.5,places=2)
        f[:]=220;cv2.rectangle(f,(300,200),(320,400),(0,0,255),-1)
        self.assertEqual(d.doc(f,4,0).loai,'')
