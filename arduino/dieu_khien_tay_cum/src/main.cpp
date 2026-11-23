/* Dieu khien tay ca cum tren mot Uno; khong can Pi/server/buoc-mm.
 * Pan D2, Tilt D3. ULN2003 IN1..4: D4/D7/D11/D12. A2/A3/A4 khong dung trong ban kiem tra truc nay.
 * Khong tu quay luc boot. Lenh: PAN 90 / TILT 90 / LEN 100 / XUONG 100 / DUNG / PING.
 * PAN/TILT co the cap nhat trong khi Z chay. Z chi chay toi da 1000 half-step/lenh.
 * Khong co limit: tu quan sat dau/cuoi hanh trinh. DUNG giu cuon va dung cap nhat goc, khong cat nguon.
 */
#include <Arduino.h>
#include <Servo.h>
#include <stdlib.h>
#include <string.h>
#include "../../dieu_khien_he_thong/chan_va_gioi_han.h"
#include "../../dieu_khien_he_thong/dong_co_z.h"

Servo pan, tilt;
int panHienTai=90, tiltHienTai=90, panDich=90, tiltDich=90;
long zConLai=0;
unsigned long lucBuoc=0, lucServo=0, lucBatDau=0;
char dong[64];byte used=0;bool quaDai=false;

void dungCum(const char* lyDo) {
    zConLai=0;panDich=panHienTai;tiltDich=tiltHienTai;
    Serial.print(F("DA_DUNG_GIU_TU_THE "));Serial.println(lyDo);
}
void trangThai() {
    Serial.print(F("PAN_LENH="));Serial.print((long)panHienTai);
    Serial.print(F(" TILT_LENH="));Serial.print((long)tiltHienTai);
    Serial.print(F(" Z_CON_LAI_HALF_STEP="));Serial.print(zConLai);
    Serial.println(F(" CHE_DO_CHECK_TRUC_KHONG_CONG_TAC"));
}
void xuLy(char* line) {
    if(!strcmp(line,"PING")){Serial.println(F("PONG DIEU_KHIEN_TAY_CUM"));return;}
    if(!strcmp(line,"DUNG")){dungCum("THEO_LENH");return;}
    if(!strcmp(line,"TRANG_THAI")){trangThai();return;}
    char* save=nullptr;
    char* cmd=strtok_r(line," \t",&save);
    char* arg=strtok_r(nullptr," \t",&save);
    char* them=strtok_r(nullptr," \t",&save);
    if(!cmd||!arg||them){Serial.println(F("ERR TEN_LENH_VA_MOT_SO"));return;}
    char* end=nullptr;long n=strtol(arg,&end,10);
    if(end==arg||*end){Serial.println(F("ERR SO_NGUYEN"));return;}
    if(!strcmp(cmd,"PAN")||!strcmp(cmd,"TILT")) {
        bool laPan=!strcmp(cmd,"PAN");
        // Giu bien ban chinh; day la gia tri du kien, can can gia co khi.
        long minGoc=laPan?(long)PAN_MIN:(long)TILT_MIN;
        long maxGoc=laPan?(long)PAN_MAX:(long)TILT_MAX;
        if(n<minGoc||n>maxGoc){Serial.println(F("ERR GOC_VUOT_GIOI_HAN_TRONG_CHAN_VA_GIOI_HAN_H"));return;}
        if(laPan) {
            panDich=(int)n;
            if(!pan.attached()){panHienTai=panDich;pan.write(panHienTai);pan.attach(PAN);}
        } else {
            tiltDich=(int)n;
            if(!tilt.attached()){tiltHienTai=tiltDich;tilt.write(tiltHienTai);tilt.attach(TILT);}
        }
        Serial.println(F("DA_NHAN_GOC_LENH"));return;
    }
    if(strcmp(cmd,"LEN")&&strcmp(cmd,"XUONG")){Serial.println(F("ERR LENH_KHONG_HOP_LE"));return;}
    if(n<1||n>1000){Serial.println(F("ERR Z_1_DEN_1000_HALF_STEP"));return;}
    if(zConLai){Serial.println(F("ERR Z_DANG_CHAY_CHO_XONG_HOAC_DUNG"));return;}
    zConLai=!strcmp(cmd,"LEN")?n:-n;
    lucBuoc=micros();lucBatDau=millis();Serial.println(F("ACK Z_CHAY_DOAN_NGAN"));
}
void setup() {
    Serial.begin(115200);zKhoiTao();
    Serial.println(F("DIEU_KHIEN_TAY_CUM: PAN 90 / TILT 90 / LEN 100 / XUONG 100 / DUNG / TRANG_THAI"));
}
void loop() {
    if(zConLai&&millis()-lucBatDau>15000)dungCum("Z_QUA_THOI_GIAN");
    for(byte i=0;i<24&&Serial.available();++i) {
        char c=Serial.read();
        if(c=='\n') {
            if(!quaDai){dong[used]=0;xuLy(dong);}else dungCum("DONG_QUA_DAI");
            used=0;quaDai=false;
        } else if(c!='\r') {
            if(used<sizeof(dong)-1)dong[used++]=c;else quaDai=true;
        }
    }
    if(zConLai&&micros()-lucBuoc>=5000) {
        lucBuoc=micros();bool len=zConLai>0;zBuoc(len);zConLai+=len?-1:1;
        if(!zConLai)Serial.println(F("Z_XONG_DOAN"));
    }
    if(millis()-lucServo>=20) {
        lucServo=millis();
        if(pan.attached()){panHienTai+=(panDich>panHienTai)-(panDich<panHienTai);pan.write(panHienTai);}
        if(tilt.attached()){tiltHienTai+=(tiltDich>tiltHienTai)-(tiltDich<tiltHienTai);tilt.write(tiltHienTai);}
    }
}
