"""Chỉ xem ảnh và quan sát mốc; KHÔNG mở Serial hoặc điều khiển motor.
python -m raspberry_pi.phan_xe.hieu_chinh_tram --camera-num 0
ESC để thoát. Chạy trên desktop/Pi có màn hình; SSH không GUI dùng --anh.
"""
import argparse,json,time
from pathlib import Path
from .nhan_vach_do import NhanVach
from .nguon_camera_tram import NguonCameraTram

def main():
    import cv2
    p=argparse.ArgumentParser()
    p.add_argument('--camera-num',type=int,help='Số Pi Camera CSI, mặc định từ xe.json')
    p.add_argument('--anh',help='Đường dẫn ảnh mẫu để chỉ in kết quả, không mở cửa sổ')
    args=p.parse_args()
    cfg=json.loads((Path(__file__).resolve().parents[2]/'cau_hinh/xe.json').read_text())
    detector=NhanVach(cfg['vach'])
    if args.anh:
        frame=cv2.imread(args.anh)
        if frame is None:raise RuntimeError('Không đọc được ảnh')
        print(detector.doc(frame,1,time.monotonic()));return
    if args.camera_num is not None:cfg['camera']['camera_num']=args.camera_num
    cam=NguonCameraTram(cfg['camera'])
    try:
        seq=0
        while True:
            start=time.monotonic();frame=cam.doc()
            seq+=1;obs=detector.doc(frame,seq,start)
            h,w=frame.shape[:2]
            for key,color in [('y_tiep_can',(0,200,255)),('y_dung',(0,255,0)),('y_dung_max',(0,0,255))]:
                y=int(h*cfg['vach'][key]);cv2.line(frame,(0,y),(w-1,y),color,2)
            a,b,c,d=cfg['vach']['roi'];cv2.rectangle(frame,(int(a*w),int(b*h)),(int(c*w),int(d*h)),(255,200,0),1)
            cv2.putText(frame,f'{obs.loai} x={obs.x:.2f} y={obs.y:.2f} a={obs.goc:.1f}',(10,25),cv2.FONT_HERSHEY_SIMPLEX,.6,(0,0,0),2)
            cv2.imshow('CAMERA TRAM - KHONG DIEU KHIEN XE',frame)
            if cv2.waitKey(1)==27:break
    finally:cam.close();cv2.destroyAllWindows()

if __name__=='__main__':main()
