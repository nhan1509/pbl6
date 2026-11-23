"""Install the complete Pi package; back up code and preserve user assets."""
import argparse, ast, json, os, shutil, subprocess, zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath

def merge(base, old):
    out=dict(base)
    for key,value in old.items():
        out[key]=merge(out[key],value) if isinstance(value,dict) and isinstance(out.get(key),dict) else value
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--goi',type=Path,required=True)
    p.add_argument('--dich',type=Path,default=Path('/home/pi/PBL6_cap_nhat'))
    p.add_argument('--token',type=Path)
    args=p.parse_args();root=args.dich.resolve()
    if root==Path('/home/pi/PBL6_cap_nhat') and shutil.which('pgrep'):
        active=subprocess.run(['pgrep','-f',r'(raspberry_pi[.]main|chay_mot_tram[.]py)'],capture_output=True,text=True)
        if active.returncode==0:
            raise RuntimeError('Robot program is still running. Press Ctrl+C on Pi, then deploy again. PIDs: '+active.stdout.strip())
    with zipfile.ZipFile(args.goi) as z:
        files={}
        for name in z.namelist():
            if name.endswith('/'):continue
            rel=PurePosixPath(name)
            if rel.is_absolute() or '..' in rel.parts:raise ValueError('Unsafe ZIP member')
            if not (name.startswith('raspberry_pi/') or name.startswith('cau_hinh/') or name in {'chay_full.sh','requirements.txt','BAN_PHAT_HANH.json'}):
                raise ValueError('Unexpected package file: '+name)
            files[name]=z.read(name)
        for required in ['raspberry_pi/main.py','cau_hinh/camera.json','cau_hinh/xe.json','cau_hinh/tuyen.json','chay_full.sh']:
            if required not in files:raise ValueError('Incomplete package: '+required)
        for name,data in files.items():
            if name.endswith('.py'):ast.parse(data.decode('utf-8'),filename=name)
        for name in ['camera.json','xe.json','tuyen.json','lich_chay.json']:
            key='cau_hinh/'+name;old=root/key
            if old.is_file():
                existing=json.loads(old.read_text(encoding='utf-8'))
                # A complete local route remains authoritative.
                if name=='tuyen.json' and len(existing.get('tram',[]))!=6:
                    raise ValueError('Existing route is not a six-station route; nothing changed')
                value=merge(json.loads(files[key]),existing)
                files[key]=(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode()
        cam=json.loads(files['cau_hinh/camera.json']);xe=json.loads(files['cau_hinh/xe.json'])
        if 'THAY' in cam['serial']:cam['serial']='/dev/serial/by-id/usb-FIREPHX_USB_SER_FX2348N-if00'
        if 'THAY' in xe['serial']:xe['serial']='/dev/serial/by-id/usb-Silicon_Labs_CP2102_USB_to_UART_Bridge_Controller_0001-if00-port0'
        if cam['server'].startswith('http://127.0.0.1'):cam['server']='http://192.168.137.1:8080'
        cam['z_max_mm']=min(float(cam['z_max_mm']),20.0)
        if cam['z_max_mm']<=0:raise ValueError('Invalid Z limit')
        if cam['camera_usb']['index']==0:cam['camera_usb']['index']='/dev/v4l/by-id/usb-Jieli_Technology_USB_Composite_Device-video-index0'
        if (cam['camera_usb']['width'],cam['camera_usb']['height'])==(1280,720):cam['camera_usb'].update(width=640,height=480)
        if not xe['da_hieu_chinh']:
            v=xe['vach']
            if v['roi']==[.1,.35,.9,.95]:v['roi']=[0,.02,1,.95]
            v.setdefault('khoang_cach_cap_do_max',.55);v.setdefault('khoang_cach_cap_end_max',.55)
            if (v['y_tiep_can'],v['y_dung'],v['y_dung_max'])==(.45,.75,.9):v.update(y_tiep_can=.12,y_dung=.23,y_dung_max=.35)
            xe['pwm_chay']=xe['pwm_tiep_can']=90
        files['cau_hinh/camera.json']=(json.dumps(cam,ensure_ascii=False,indent=2)+'\n').encode()
        files['cau_hinh/xe.json']=(json.dumps(xe,ensure_ascii=False,indent=2)+'\n').encode()
        usb='raspberry_pi/phan_camera/camera_usb.py'
        if (root/usb).is_file() and 'MJPG' in (root/usb).read_text(encoding='utf-8'):
            files.pop(usb,None)  # Retain the camera implementation already working on this Pi.
        if args.token:
            token=args.token.read_bytes().strip()
            if len(token)<24:raise ValueError('Server token is too short')
            files['xe_token.txt']=token+b'\n'
        model=root/cam['model']
        if not model.is_file():
            old_model=Path('/home/pi/Quynh_CameraBenhLa/Quynh_CameraBenhLa/mo_hinh/yolo26.onnx')
            if old_model.is_file():files[cam['model']]=old_model.read_bytes()
            else:print('NOTE: model missing:',model)
        changed={n:b for n,b in files.items() if not (root/n).is_file() or (root/n).read_bytes()!=b}
        if not changed:print('OK: complete Pi release already installed.');return
        backup=root.parent/('PBL6_backup_full_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
        for name in changed:
            current=root/name
            if current.is_file():
                saved=backup/name;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(current,saved)
        written=[]
        try:
            for name,data in changed.items():
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
                tmp=target.with_name(target.name+'.new_full');tmp.write_bytes(data)
                os.replace(tmp,target);written.append(name)
            if (root/'xe_token.txt').is_file():os.chmod(root/'xe_token.txt',0o600)
        except BaseException:
            for name in written:
                if (backup/name).is_file():shutil.copy2(backup/name,root/name)
                else:(root/name).unlink(missing_ok=True)
            raise
        print('OK: complete Pi release installed at',root)
        print('Backup:',backup)
        print('Kept model, venv, photos/data and working USB camera.')
        print('RUN: cd',root,'&& bash chay_full.sh')

if __name__=='__main__':main()
