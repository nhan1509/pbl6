"""Chỉ xử lý ảnh, không gọi motor. Tọa độ chuẩn hóa theo TOÀN FRAME."""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class QuanSat:
    so: int
    luc: float
    loai: str = ""  # TRAM, END hoặc rỗng; frame hợp lệ nhưng không thấy mốc
    x: float = 0.0
    y: float = 0.0
    goc: float = 0.0

class NhanVach:
    def __init__(self, cfg):
        self.cfg = cfg

    def doc(self, frame, so, luc):
        import cv2
        import numpy as np
        h, w = frame.shape[:2]
        a,b,c,d = self.cfg['roi']
        x0,y0,x1,y1 = int(a*w),int(b*h),int(c*w),int(d*h)
        hsv = cv2.cvtColor(frame[y0:y1,x0:x1], cv2.COLOR_BGR2HSV)
        found = []
        for kind,key in [('TRAM','red_hsv'),('END','end_hsv')]:
            mask = np.zeros(hsv.shape[:2], dtype=np.uint8)
            for lo,hi in self.cfg[key]:
                mask |= cv2.inRange(hsv, np.array(lo,dtype=np.uint8), np.array(hi,dtype=np.uint8))
            mask = cv2.morphologyEx(mask,cv2.MORPH_CLOSE,np.ones((3,3),np.uint8))
            contours,_ = cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
            # Hỗ trợ hai mảng đỏ hai bên line: chỉ nối cặp ngang, gần nhau,
            # ở hai phía tâm ảnh. Không lấp một vùng đỏ bất kỳ trên nền.
            joined=[]
            for i,a in enumerate(contours):
                ax,ay,aw,ah=cv2.boundingRect(a)
                for b in contours[i+1:]:
                    bx,by,bw,bh=cv2.boundingRect(b)
                    left,right=(a,b) if ax<bx else (b,a)
                    lx,ly,lw,lh=cv2.boundingRect(left)
                    rx,ry,rw,rh=cv2.boundingRect(right)
                    if (lw>=w*.12 and rw>=w*.12 and
                        abs((ly+lh/2)-(ry+rh/2))<h*.04 and
                        0<=rx-(lx+lw)<=w*self.cfg.get(
                            'khoang_cach_cap_do_max' if kind=='TRAM' else 'khoang_cach_cap_end_max', .15) and
                        lx+lw+x0<=w*.55 and rx+x0>=w*.45):
                        joined.append(cv2.convexHull(np.concatenate((left,right))))
            for contour in list(contours)+joined:
                area = cv2.contourArea(contour)
                (cx,cy),(rw,rh),angle = cv2.minAreaRect(contour)
                if min(rw,rh) <= 0: continue
                if rw < rh: angle += 90
                angle = (angle+90)%180-90
                if (abs(angle)>self.cfg['goc_max_do'] or area/(w*h) < self.cfg['area_min'] or max(rw,rh)/w < self.cfg['width_min']
                        or max(rw,rh)/min(rw,rh) < self.cfg['aspect_min']): continue
                found.append((area,kind,(cx+x0)/w,(cy+y0)/h,angle))
        # Hai loại cùng xuất hiện: không đoán; adapter coi là lỗi mốc mơ hồ.
        if len({p[1] for p in found}) > 1:
            return QuanSat(so,luc,'MO_HO')
        if not found: return QuanSat(so,luc)
        _,kind,x,y,angle = max(found)
        return QuanSat(so,luc,kind,x,y,angle)
