"""Real Pi adapter/dispatcher/camera tasks talking to native C++ firmware.
GPIO, camera images and AI are simulated; no physical device is opened.
"""
import os, queue, select, shutil, subprocess, tempfile, threading, time, types, unittest, sys, urllib.request
from pathlib import Path
from unittest.mock import patch
from raspberry_pi.phan_xe.ket_noi_esp32 import KetNoiESP32
from raspberry_pi.phan_xe.xe_esp32 import XeESP32
from raspberry_pi.phan_xe.nhan_vach_do import QuanSat
from raspberry_pi.dung_chung.kieu_du_lieu import Lenh
from raspberry_pi.dung_chung.khoa_chuyen_dong import KhoaChuyenDong
from raspberry_pi.dung_chung.quan_ly_uno import UnoMoPhong
from raspberry_pi.dieu_phoi.bo_dieu_phoi import BoDieuPhoi
from raspberry_pi.dieu_phoi.trang_thai import TrangThai
from raspberry_pi.phan_camera.cum_camera import CumCamera
from raspberry_pi.phan_camera.tac_vu import TacVu
from raspberry_pi.phan_camera.camera_mo_phong import CameraMoPhong
from raspberry_pi.phan_camera.dich_vu_camera import DichVuCamera
import json
ROOT=Path(__file__).resolve().parents[1]

class CameraFixture:
    def __init__(self): self.obs=None;self.seq=0;self.approach=0
    def update(self,xe):
        self.seq+=1
        kind='';y=0
        if xe.phase in {'SEEK','APPROACH','WAIT_STOP'}:
            kind='END' if xe.target=='END' else 'TRAM'
            y=.25 if xe.phase=='WAIT_STOP' else (.24 if xe.phase=='APPROACH' else .15)
        self.obs=QuanSat(self.seq,time.monotonic(),kind,.5,y,0)
    def doc(self):return self.obs
    def close(self):pass

@unittest.skipUnless(shutil.which('g++'),'Needs g++ for native firmware bridge')
class FullNativeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        r=ROOT/'PBL6_Autonomous_Car'
        cls.exe=Path(cls.tmp.name)/'bridge'
        sources=sorted(p for p in (r/'src').rglob('*.cpp') if p.name!='main.cpp')
        subprocess.run(['g++','-std=c++11','-Wall','-Wextra','-Werror',
            '-DPBL6_NATIVE_TEST','-DPBL6_PI_CONTROL_ENABLED=1',
            '-I'+str(r/'test/support'),'-I'+str(r/'include'),'-I'+str(r/'src'),
            str(r/'test/support/pi_uart_bridge.cpp'),*map(str,sources),'-o',str(cls.exe)],check=True)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()

    def connect(self,blocked=False):
        process=subprocess.Popen([str(self.exe)]+(['blocked'] if blocked else []),stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        written=[]
        class PipeSerial:
            def __init__(self,*a,**k):pass
            def open(self):os.set_blocking(process.stdout.fileno(),False)
            def write(self,data):
                written.append(data)
                process.stdin.write(data);process.stdin.flush()
            def read(self,n):
                if select.select([process.stdout],[],[],.02)[0]:
                    return os.read(process.stdout.fileno(),n)
                return b''
            def close(self):
                process.terminate();process.wait(timeout=3)
                process.stdin.close();process.stdout.close()
        with patch.dict('sys.modules',{'serial':types.SimpleNamespace(Serial=PipeSerial)}):
            net=KetNoiESP32('/dev/native')
        return net,written

    def cfg(self):
        c=json.loads((ROOT/'cau_hinh/xe.json').read_text())
        c['vach'].update(y_tiep_can=.12,y_dung=.23,y_dung_max=.35)
        return c,json.loads((ROOT/'cau_hinh/tuyen.json').read_text())

    def test_full_six_station_twelve_images_and_end(self):
        net,written=self.connect();cfg,route=self.cfg()
        frames=CameraFixture();events=queue.SimpleQueue();saved=[]
        xe=XeESP32(net,frames,cfg,route,events.put,True)
        lock=KhoaChuyenDong(xe);uno=UnoMoPhong()
        cam_cfg=json.loads((ROOT/'cau_hinh/camera.json').read_text());cam_cfg['on_dinh_s']=0
        rig=CumCamera(uno,lock,cam_cfg)
        rig.goc_z_da_xac_nhan=False
        ai_calls=[]
        class AI:
            def chay(self,path):ai_calls.append(path);return {'mo_phong':True,'detections':[]}
        def preflight():
            if not rig.goc_z_da_xac_nhan:raise RuntimeError('Z_ZERO_REQUIRED')
        with tempfile.TemporaryDirectory() as out:
            task=TacVu(rig,CameraMoPhong(),lock,out,saved.append,cam_cfg,AI())
            service=DichVuCamera(task,events.put,threading.Lock(),uno)
            dp=BoDieuPhoi(xe,service,saved.append,10,20,truoc_chuyen=preflight)
            rejected=started=ended=False
            end=time.monotonic()+15
            try:
                while time.monotonic()<end:
                    frames.update(xe)
                    while not events.empty():dp.su_kien(events.get())
                    dp.tick()
                    if dp.fault:self.fail(str(saved[-1]))
                    if xe.da_khoa() and not rejected:
                        dp.nhan(Lenh('reject','BAT_DAU_CHUYEN',{'tram':route['tram']}))
                        self.assertEqual(saved[-1]['loi'],'Z_ZERO_REQUIRED')
                        self.assertFalse(any(b' RUN ' in x for x in written))
                        self.assertFalse(xe.started)
                        rejected=True;rig.goc_z_da_xac_nhan=True
                    if rejected and not started:
                        dp.nhan(Lenh('full','BAT_DAU_CHUYEN',{'tram':route['tram']}));started=True
                    ended=any(x.get('ket_qua',{}).get('ket_thuc_chuyen') for x in saved)
                    if ended:break
                    time.sleep(.01)
                self.assertTrue(ended,'Full route did not reach END')
                self.assertEqual(xe.next,6);self.assertTrue(xe.da_khoa())
                self.assertEqual(dp.state,TrangThai.SAN_SANG)
                images=[a for x in saved for a in x.get('ket_qua',{}).get('anh',[])]
                self.assertEqual(len(images),12);self.assertEqual(len(ai_calls),12)
                for station in route['tram']:
                    pair=[x for x in images if x['tram']==station]
                    self.assertEqual({x['ben'] for x in pair},{'phai','trai'})
                    self.assertEqual({x['tu_the']['z'] for x in pair},{10})
                self.assertEqual(rig.tu_the_hien_tai['z'],10)
                self.assertEqual(sum(b' RUN ' in x for x in written),7)
                for _ in range(10):frames.update(xe);dp.tick();time.sleep(.01)
                self.assertEqual(sum(b' RUN ' in x for x in written),7)
            finally:
                xe.close();service.close()

    def test_native_abort_keeps_first_cause(self):
        net,written=self.connect(True);cfg,route=self.cfg()
        frames=CameraFixture();events=[]
        xe=XeESP32(net,frames,cfg,route,events.append,True)
        started=False;end=time.monotonic()+7
        try:
            while time.monotonic()<end and not xe.fault:
                frames.update(xe);xe.cap_nhat()
                if xe.da_khoa() and not started:
                    xe.bat_dau_tuyen(route['tram']);xe.di_den('blocked',route['tram'][0]);started=True
                time.sleep(.01)
            self.assertTrue(started);self.assertTrue(xe.fault)
            self.assertIn('side gap at/below 4cm',events[-1].du_lieu)
            self.assertEqual(sum(b' RUN ' in x for x in written),1)
        finally:xe.close()

    def test_production_main_web_start_zero_six_stations_end(self):
        """Actual --xe-that main, HTTP server and C++ protocol; hardware replaced."""
        from raspberry_pi import main as app
        from contextlib import ExitStack
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            shutil.copytree(ROOT/'cau_hinh',folder/'cau_hinh')
            cfg=json.loads((folder/'cau_hinh/camera.json').read_text())
            cfg.update(serial='/dev/uno_fixture',server='http://127.0.0.1:8080',on_dinh_s=0,z_max_mm=20)
            (folder/'cau_hinh/camera.json').write_text(json.dumps(cfg))
            wheel,route=self.cfg();wheel['serial']='/dev/native'
            (folder/'cau_hinh/xe.json').write_text(json.dumps(wheel))
            token='fixture-token-01234567890123456789'
            env=dict(os.environ,XE_TOKEN=token,XE_DATA=str(folder/'server'),XE_BIND='127.0.0.1')
            server=subprocess.Popen([sys.executable,'-m','may_chu.chay_server'],cwd=ROOT,env=env,stdout=subprocess.DEVNULL)
            def api(path,data=None):
                req=urllib.request.Request('http://127.0.0.1:8080'+path,
                    data=None if data is None else json.dumps(data).encode(),
                    headers={'Authorization':'Bearer '+token})
                with urllib.request.urlopen(req,timeout=2) as response:return json.load(response)
            def robot():
                r=api('/api/trang_thai')['robot']
                return json.loads(r['payload']) if r else {}
            def wait(predicate,seconds=10):
                end=time.monotonic()+seconds
                while time.monotonic()<end:
                    try:
                        if predicate():return
                    except (OSError,KeyError):pass
                    time.sleep(.03)
                self.fail('Timed out waiting for full-main condition')
            process=subprocess.Popen([str(self.exe)],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
            writes=[];uno_commands=[];ai_calls=[];done=threading.Event();errors=[]
            class PipeSerial:
                def __init__(self,*a,**k):pass
                def open(self):os.set_blocking(process.stdout.fileno(),False)
                def write(self,data):writes.append(data);process.stdin.write(data);process.stdin.flush()
                def read(self,n):
                    return os.read(process.stdout.fileno(),n) if select.select([process.stdout],[],[],.02)[0] else b''
                def close(self):
                    if process.poll() is None:process.terminate();process.wait(timeout=3)
                    process.stdin.close();process.stdout.close()
            class FixtureUno:
                def __init__(self,port):self.check=None
                def lenh(self,command,timeout=130):
                    uno_commands.append(command)
                    return 'PONG' if command=='PING' else ''
                def dung_khan(self):pass
                def close(self):pass
            class USB(CameraMoPhong):
                def __init__(self,*args):pass
            class AI:
                def __init__(self,*args):pass
                def chay(self,path):ai_calls.append(path);return {'mo_phong':True,'detections':[]}
            class Frames(CameraFixture):
                def __init__(self,cfg):super().__init__();self.xe=None
                def doc(self):
                    if self.xe:self.update(self.xe)
                    return self.obs
            class Wheel(XeESP32):
                def __init__(self,*args,**kwargs):
                    super().__init__(*args,**kwargs);self.cam.xe=self
            class StopMain(BaseException):pass
            def sleep_main(seconds):
                if done.is_set():raise StopMain()
                time.sleep(seconds)
            def run_main():
                try:app.main()
                except StopMain:pass
                except BaseException as error:errors.append(error)
            worker=None
            try:
                wait(lambda:api('/api/trang_thai') is not None)
                with ExitStack() as stack:
                    for name,value in {'ROOT':folder,'Uno':FixtureUno,'CameraUSB':USB,
                        'CameraTram':Frames,'XeESP32':Wheel,'NhanDien':AI,
                        'time':types.SimpleNamespace(sleep=sleep_main)}.items():
                        stack.enter_context(patch.object(app,name,value))
                    stack.enter_context(patch.dict('sys.modules',{'serial':types.SimpleNamespace(Serial=PipeSerial)}))
                    stack.enter_context(patch.dict(os.environ,{'XE_TOKEN':token,'XE_PI_DATA':str(folder/'pi')}))
                    stack.enter_context(patch.object(sys,'argv',['main','--che-do','xe-that','--xac-nhan-start','--xac-nhan-phan-cung','--dung-nguong-mac-dinh']))
                    worker=threading.Thread(target=run_main);worker.start()
                    try:
                        wait(lambda:robot().get('xe_san_sang'))
                        status=robot()
                        self.assertFalse(status['mo_phong_chuyen_dong'])
                        self.assertFalse(status['da_hieu_chinh'])
                        self.assertTrue(status['dung_nguong_chua_hieu_chinh'])
                        rejected=api('/api/lenh',{'loai':'BAT_DAU_CHUYEN','tram':route['tram']})['id']
                        def rejected_job():
                            return next((x for x in api('/api/trang_thai')['jobs'] if x['id']==rejected and x['state']=='LOI'),None)
                        wait(rejected_job)
                        self.assertFalse(any(b' RUN ' in x for x in writes))
                        api('/api/lenh',{'loai':'home','xac_nhan_dat_tay':True})
                        wait(lambda:robot().get('goc_z_da_xac_nhan') and robot().get('xe_san_sang'))
                        api('/api/lenh',{'loai':'BAT_DAU_CHUYEN','tram':route['tram']})
                        def ended():
                            return any(x['result'] and json.loads(x['result']).get('ket_qua',{}).get('ket_thuc_chuyen') for x in api('/api/trang_thai')['jobs'])
                        wait(ended,15)
                        jobs=api('/api/trang_thai')['jobs']
                        images=[a for x in jobs if x['result'] for a in json.loads(x['result']).get('ket_qua',{}).get('anh',[])]
                        self.assertEqual(len(images),12);self.assertEqual(len(ai_calls),12)
                        self.assertEqual(sum(b' RUN ' in x for x in writes),7)
                        self.assertIn('SET_ZERO',uno_commands)
                        self.assertFalse(errors,errors)
                    finally:
                        done.set();worker.join(timeout=8)
                        self.assertFalse(worker.is_alive(),'Main did not cleanly stop')
            finally:
                if process.poll() is None:process.terminate();process.wait(timeout=3)
                server.terminate();server.wait(timeout=3)

if __name__=='__main__':unittest.main()
