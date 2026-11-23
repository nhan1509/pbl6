/* CHI THU SG90 ROI: rut nguon ULN2003 va thao tai camera/gia quay truoc.
 * Khong tu quay luc boot. Lenh Serial 115200: PAN 90 / TILT 90 / OFF / PING.
 * Chi cho 80..100 do de thu khoang nho. Lan attach dau co the nhay ve goc lenh.
 * OFF chi ngung xung servo, KHONG cat dien. Khong OFF khi dang do tai.
 */
#include <Arduino.h>
#include <Servo.h>
#include <stdlib.h>
#include <string.h>
Servo pan, tilt;
int gocPan = 90, gocTilt = 90, dichPan = 90, dichTilt = 90;
char buf[48]; byte used = 0; bool overflowed = false;
unsigned long lastServo = 0;
void xuLy(char* line) {
    if (!strcmp(line, "PING")) { Serial.println(F("PONG THU_SERVO")); return; }
    if (!strcmp(line, "OFF")) {
        pan.detach(); tilt.detach(); dichPan = gocPan; dichTilt = gocTilt;
        Serial.println(F("DA_NGUNG_XUNG_SERVO")); return;
    }
    char* save = nullptr;
    char* cmd = strtok_r(line, " \t", &save);
    char* val = strtok_r(nullptr, " \t", &save);
    char* extra = strtok_r(nullptr, " \t", &save);
    if (!cmd || !val || extra) { Serial.println(F("ERR DUNG_LENH_PAN_90_HOAC_TILT_90")); return; }
    char* end = nullptr; const long angle = strtol(val, &end, 10);
    if (end == val || *end || angle < 80 || angle > 100) {
        Serial.println(F("ERR CHI_THU_80_DEN_100_DO")); return;
    }
    if (!strcmp(cmd, "PAN")) {
        dichPan = (int)angle;
        if (!pan.attached()) { gocPan = dichPan; pan.write(gocPan); pan.attach(2); }
    } else if (!strcmp(cmd, "TILT")) {
        dichTilt = (int)angle;
        if (!tilt.attached()) { gocTilt = dichTilt; tilt.write(gocTilt); tilt.attach(3); }
    } else { Serial.println(F("ERR LENH_KHONG_HOP_LE")); return; }
    Serial.println(F("DA_NHAN_GOC_LENH_KHONG_PHAI_GOC_DO"));
}
void setup() {
    Serial.begin(115200);
    Serial.println(F("THU_SERVO: PAN 90 / TILT 90 / OFF / PING; 80..100 do"));
}
void loop() {
    for (byte i = 0; i < 24 && Serial.available(); ++i) {
        char c = Serial.read();
        if (c == '\n') {
            if (!overflowed) { buf[used] = 0; xuLy(buf); }
            else Serial.println(F("ERR DONG_QUA_DAI"));
            used = 0; overflowed = false;
        } else if (c != '\r') {
            if (used < sizeof(buf) - 1) buf[used++] = c; else overflowed = true;
        }
    }
    if (millis() - lastServo < 20) return;
    lastServo = millis();
    if (pan.attached()) { gocPan += (dichPan > gocPan) - (dichPan < gocPan); pan.write(gocPan); }
    if (tilt.attached()) { gocTilt += (dichTilt > gocTilt) - (dichTilt < gocTilt); tilt.write(gocTilt); }
}
