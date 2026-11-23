"""Một thread sở hữu camera trạm; chỉ giữ quan sát mới nhất, không xếp hàng video."""
import threading, time
from .nhan_vach_do import NhanVach
from .nguon_camera_tram import NguonCameraTram

class CameraTram:
    def __init__(self,cfg):
        self.cfg=cfg
        self.stop=threading.Event()
        self.lock=threading.Lock()
        self.latest=None
        self.loi=None
        self.thread=threading.Thread(target=self.run,daemon=True)
        self.thread.start()

    def run(self):
        cam=None
        try:
            cam=NguonCameraTram(self.cfg['camera'])
            detector=NhanVach(self.cfg['vach'])
            so=0
            while not self.stop.is_set():
                start=time.monotonic()
                frame=cam.doc()
                # Timestamp trước read: read treo lâu không tạo quan sát được xem là mới.
                so+=1
                obs=detector.doc(frame,so,start)
                with self.lock: self.latest=obs
        except Exception as e:
            self.loi=str(e)
        finally:
            if cam: cam.close()

    def doc(self):
        if self.loi: raise RuntimeError(self.loi)
        with self.lock: return self.latest

    def close(self):
        self.stop.set()
        self.thread.join(timeout=2)
