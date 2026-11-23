from pathlib import Path
import shutil, subprocess, tempfile, re
base=Path(__file__).resolve().parent
src=base.parents[1]/'arduino/dieu_khien_he_thong'
_tmp=tempfile.TemporaryDirectory(prefix='uno_host_')
work=Path(_tmp.name)
for kind in ['safe','verified','deploy']:
    dest=work/kind
    dest.mkdir(exist_ok=True)
    for p in src.glob('*'):
        if p.suffix in ['.h','.cpp']:shutil.copy(p,dest/p.name)
    f=dest/'chan_va_gioi_han.h'
    s=f.read_text()
    if kind!='deploy':
        s=re.sub(r'DA_XAC_NHAN = (?:true|false)', 'DA_XAC_NHAN = '+('false' if kind=='safe' else 'true'), s)
        s=re.sub(r'BUOC_MM = [0-9.]+f', 'BUOC_MM = '+('0.0f' if kind=='safe' else '10.0f'), s)
        s=re.sub(r'Z_MAX = [0-9.]+f', 'Z_MAX = '+('0.0f' if kind=='safe' else '20.0f'), s)
    f.write_text(s)
    args=['g++','-std=c++17','-Wall','-Wextra','-Werror','-I'+str(base),'-I'+str(dest),str(base/'test.cpp'),str(dest/'dong_co_z.cpp'),'-o',str(dest/'test')]
    if kind=='safe':args.insert(1,'-DSAFE_CONFIG')
    if kind=='deploy':args.insert(1,'-DDEPLOY_PROFILE')
    subprocess.run(args,check=True)
    subprocess.run([str(dest/'test')],check=True)
root=src.parents[1]
for bench in ['thu_servo','thu_stepper','hieu_chuan_z']:
    subprocess.run(['g++','-std=c++17','-Wall','-Wextra','-Werror','-I'+str(base),'-c',str(root/'kiem_tra_phan_cung'/bench/'src/main.cpp'),'-o',str(work/(bench+'.o'))],check=True)
    print('PASS host syntax:',bench)
    source=(root/'kiem_tra_phan_cung'/bench/'src/main.cpp').as_posix()
    if bench=='thu_servo':
        body='''setup();assert(!pan.attached()&&!tilt.attached());
send("PAN 95");assert(pan.attached()&&!tilt.attached()&&gocPan==95);
send("PAN 120");assert(dichPan==95);
send("PAN 90");for(int i=0;i<5;++i){clockUs+=20000;loop();}assert(gocPan==90);
send("TILT 90");assert(tilt.attached());send("OFF");assert(!pan.attached()&&!tilt.attached());'''
    elif bench=='thu_stepper':
        body='''setup();assert(conLai==0);send("STEP 257");assert(conLai==0);
send("STEP 64");assert(conLai==64);send("STEP -64");assert(conLai==64);
for(int i=0;i<64;++i){clockUs+=10000;loop();}assert(conLai==0);
send("STEP -64");clockUs+=10000;loop();assert(conLai==-63);
send("STOP");assert(conLai==0);send("OFF");assert(pins[4]==0&&pins[7]==0&&pins[11]==0&&pins[12]==0);'''
    else:
        body='''setup();assert(!choPhep&&!conLai);
send("LEN 100");assert(!choPhep&&!conLai);
pins[DUOI]=HIGH;send("SAN_SANG");assert(!choPhep);pins[DUOI]=LOW;
send("SAN_SANG");assert(choPhep);send("DAT_MOC");send("LEN 1001");assert(!conLai);
send("LEN 1000");assert(conLai==1000);send("DO 10");assert(conLai==1000);
for(int i=0;i<1000;++i){clockUs+=5000;loop();}assert(!conLai&&tongBuoc==1000);
send("DO 10");assert(Serial.out.find("BUOC_MM=100.000")!=std::string::npos);
send("DO nan");assert(!conLai);send("XUONG 1");clockUs+=5000;loop();assert(daDaoChieu);
Serial.out.clear();send("DO 10");assert(Serial.out.find("BUOC_MM=")==std::string::npos);
send("DAT_MOC");send("LEN 100");clockUs+=5000;loop();pins[TREN]=HIGH;loop();assert(!choPhep&&!conLai);
pins[TREN]=LOW;send("LEN 100");assert(!conLai);
send("SAN_SANG");send("DAT_MOC");send("LEN 100");pins[A4]=HIGH;loop();assert(choPhep&&conLai);send("DUNG");assert(!choPhep&&!conLai);
pins[A4]=LOW;send("SAN_SANG");send("LEN 100");clockUs+=16000000;loop();assert(!choPhep&&!conLai);
send("SAN_SANG");send("LEN 100");send("DUNG");assert(!choPhep&&!conLai);'''
    harness=work/(bench+'_test.cpp')
    harness.write_text('#include <cassert>\n#include <cstring>\n#include "'+source+'"\nvoid send(const char* s){char b[80];strcpy(b,s);xuLy(b);}\nint main(){'+body+'}\n')
    args=['g++','-std=c++17','-Wall','-Wextra','-Werror','-I'+str(base),str(harness)]
    if bench!='thu_servo':args.append(str(src/'dong_co_z.cpp'))
    args+=['-o',str(work/(bench+'_test'))]
    subprocess.run(args,check=True)
    subprocess.run([str(work/(bench+'_test'))],check=True)
    print('PASS bench behavior:',bench)

source=(root/'arduino/dieu_khien_tay_cum/src/main.cpp').as_posix()
harness=work/'tay_cum_test.cpp'
body=r"""setup();assert(!pan.attached()&&!tilt.attached()&&!zConLai);
send("PING");assert(Serial.out.find("PONG DIEU_KHIEN_TAY_CUM")!=std::string::npos);
send("PAN 0");send("TILT 180");assert(!pan.attached()&&!tilt.attached());
send("PAN 90");send("TILT 90");assert(pan.attached()&&tilt.attached());
send("LEN 1001");assert(!zConLai);send("LEN 100");assert(zConLai==100);
send("XUONG 10");assert(zConLai==100);
send("PAN 95");send("TILT 95");pins[A4]=HIGH;
for(int i=0;i<20;++i){clockUs+=5000;loop();}
assert(zConLai==80&&panHienTai==95&&tiltHienTai==95);
send("DUNG");assert(!zConLai);send("PAN 100");clockUs+=20000;loop();send("DUNG");
assert(panDich==panHienTai);int last=panHienTai;clockUs+=20000;loop();assert(panHienTai==last);
send("XUONG 10");for(int i=0;i<10;++i){clockUs+=5000;loop();}assert(!zConLai);
pins[A2]=HIGH;pins[A3]=HIGH;send("LEN 10");assert(zConLai==10);
clockUs+=5000;loop();assert(zConLai==9);send("DUNG");assert(!zConLai);
send("TRANG_THAI");assert(Serial.out.find("CHECK_TRUC_KHONG_CONG_TAC")!=std::string::npos);
send("LEN 10");clockUs+=16000000;loop();assert(!zConLai);
send("LEN 10 extra");assert(!zConLai);
"""
harness.write_text('#include <cassert>\n#include <cstring>\n#include "'+source+'"\nvoid send(const char* s){char b[80];strcpy(b,s);xuLy(b);}\nint main(){'+body+'}\n')
subprocess.run(['g++','-std=c++17','-Wall','-Wextra','-Werror','-I'+str(base),str(harness),str(src/'dong_co_z.cpp'),'-o',str(work/'tay_cum_test')],check=True)
subprocess.run([str(work/'tay_cum_test')],check=True)
print('PASS manual all-axis commands, simultaneous updates, stop, unused A2/A3/A4 and timeout')

_tmp.cleanup()
