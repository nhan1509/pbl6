/* CHI THU MOTOR ROI, tach khoi vit me/co cau Z va rut nguon servo.
 * KHONG su dung tren truc dang mang tai: firmware nay KHONG doc limit/E-stop.
 * Serial 115200: STEP 64 / STEP -64 / STOP / OFF / PING.
 * Gioi han 256 half-step/lenh. Khong doi half-step sang mm khi chua do.
 */
#include <Arduino.h>
#include <stdlib.h>
#include <string.h>
#include "../../../arduino/dieu_khien_he_thong/dong_co_z.h"
char buf[48]; byte used = 0; bool overflowed = false;
long conLai = 0;
unsigned long lastStep = 0;
void xuLy(char* line) {
    if (!strcmp(line, "PING")) { Serial.println(F("PONG THU_STEPPER")); return; }
    if (!strcmp(line, "STOP")) { conLai = 0; Serial.println(F("DA_DUNG_GIU_CUON")); return; }
    if (!strcmp(line, "OFF")) {
        conLai = 0; zTatCuonKhiKhongTai(); Serial.println(F("DA_TAT_CUON_CHI_CHO_MOTOR_ROI")); return;
    }
    char* save = nullptr;
    char* cmd = strtok_r(line, " \t", &save);
    char* val = strtok_r(nullptr, " \t", &save);
    char* extra = strtok_r(nullptr, " \t", &save);
    if (!cmd || !val || extra || strcmp(cmd, "STEP")) {
        Serial.println(F("ERR DUNG_STEP_64_HOAC_STEP_-64")); return;
    }
    char* end = nullptr; const long n = strtol(val, &end, 10);
    if (end == val || *end || n < -256 || n > 256 || !n) {
        Serial.println(F("ERR SO_BUOC_1_DEN_256_HOAC_AM_TUONG_UNG")); return;
    }
    if (conLai) { Serial.println(F("ERR BUSY")); return; }
    conLai = n; lastStep = micros(); Serial.println(F("ACK THU_HALF_STEP"));
}
void setup() {
    Serial.begin(115200); zKhoiTao();
    Serial.println(F("THU_MOTOR_ROI: STEP 64 / STEP -64 / STOP / OFF / PING"));
}
void loop() {
    for (byte i = 0; i < 24 && Serial.available(); ++i) {
        char c = Serial.read();
        if (c == '\n') {
            if (!overflowed) { buf[used] = 0; xuLy(buf); }
            else { conLai = 0; Serial.println(F("ERR DONG_QUA_DAI")); }
            used = 0; overflowed = false;
        } else if (c != '\r') {
            if (used < sizeof(buf) - 1) buf[used++] = c; else overflowed = true;
        }
    }
    if (!conLai || micros() - lastStep < 10000) return;
    lastStep = micros();
    const bool tang = conLai > 0;
    zBuoc(tang); conLai += tang ? -1 : 1;
    if (!conLai) Serial.println(F("DONE THU_HALF_STEP_KHONG_PHAI_VI_TRI_DO"));
}
