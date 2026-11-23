/* HIEU CHUAN Z KHONG TAI: motor da gan co cau, THAO camera/servo/tai khoi cum nang.
 * Bat buoc hai limit NC A2/A3 dung logic. Khong dung nut E-stop; A4 de trong.
 * Khong tu chay. Chi cho 1..1000 half-step/lenh; khong can biet buoc/mm truoc.
 * SAN_SANG -> LEN 10 (kiem tra chieu) -> DAT_MOC -> LEN ... -> DO <mm da do>.
 * Khong dao chieu trong cung lan do de tranh tinh sai do do ro co khi.
 * Day la firmware laptop hieu chuan, KHONG phai firmware de Pi dieu khien.
 */
#include <Arduino.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "../../../arduino/dieu_khien_he_thong/chan_va_gioi_han.h"
constexpr byte DUOI=A2,TREN=A3; // Ban phu cu cho bo CO cong tac; khong dung tren bo hien tai.
#include "../../../arduino/dieu_khien_he_thong/dong_co_z.h"

long conLai = 0, tongBuoc = 0;
bool choPhep = false, daDaoChieu = false;
int huongDo = 0;
unsigned long lastStep = 0, batDau = 0;
char buf[64]; byte used = 0; bool quaDai = false;

bool tinHieuAnToan() {
    return digitalRead(DUOI) == LOW && digitalRead(TREN) == LOW;
}
void dungDo(const char* lyDo) {
    conLai = 0; choPhep = false; daDaoChieu = true;
    Serial.print(F("DUNG_GIU_CUON ")); Serial.println(lyDo);
    // Khong tu tat cuon/tha truc. Nguoi van hanh ngat dung nguon motor neu can dung bang phan cung.
}
void trangThai() {
    Serial.print(F("DUOI=")); Serial.print((long)digitalRead(DUOI));
    Serial.print(F(" TREN=")); Serial.print((long)digitalRead(TREN));
    Serial.print(F(" A4=KHONG_DUNG"));
    Serial.print(F(" CHO_PHEP=")); Serial.print((long)choPhep);
    Serial.print(F(" HALF_STEP_TU_MOC=")); Serial.print(tongBuoc);
    Serial.println(daDaoChieu ? F(" PHEP_DO_CAN_DAT_MOC_LAI") : F(""));
}
void xuLy(char* line) {
    if (!strcmp(line, "PING")) { Serial.println(F("PONG HIEU_CHUAN_Z")); return; }
    if (!strcmp(line, "DUNG")) { dungDo("THEO_LENH"); return; }
    if (!strcmp(line, "TRANG_THAI")) { trangThai(); return; }
    if (conLai) { Serial.println(F("ERR DANG_CHAY_CHO_XONG_HOAC_DUNG")); return; }
    if (!strcmp(line, "SAN_SANG")) {
        if (!tinHieuAnToan()) { dungDo("KIEM_TRA_LIMIT"); return; }
        choPhep = true; Serial.println(F("DA_MO_THU_KHONG_TAI_KHONG_TU_CHAY")); return;
    }
    if (!choPhep || !tinHieuAnToan()) { dungDo("CHUA_SAN_SANG_HOAC_LIMIT"); return; }
    if (!strcmp(line, "DAT_MOC")) {
        tongBuoc = 0; huongDo = 0; daDaoChieu = false;
        Serial.println(F("DA_DAT_MOC_DO_DANH_DAU_VI_TRI_THUOC")); return;
    }
    char* save = nullptr;
    char* cmd = strtok_r(line, " \t", &save);
    char* arg = strtok_r(nullptr, " \t", &save);
    char* extra = strtok_r(nullptr, " \t", &save);
    if (!cmd || !arg || extra) { Serial.println(F("ERR LENH")); return; }
    char* end = nullptr;
    if (!strcmp(cmd, "DO")) {
        double mm = strtod(arg, &end);
        if (end == arg || *end || !isfinite(mm) || mm < 1 || mm > 100 || labs(tongBuoc) < 100 || daDaoChieu) {
            Serial.println(F("ERR DO_1_DEN_100_MM_DI_MOT_CHIEU_TOI_THIEU_100_HALF_STEP")); return;
        }
        Serial.print(F("BUOC_MM=")); Serial.print(labs(tongBuoc) / mm, 3);
        Serial.println(F(" HALF_STEP_MOI_MM_KIEM_CHUNG_LAI_KHONG_PHAI_CAM_BIEN_DO")); return;
    }
    const long n = strtol(arg, &end, 10);
    if (end == arg || *end || n < 1 || n > 1000 || labs(tongBuoc) > 200000) {
        Serial.println(F("ERR SO_BUOC_1_DEN_1000")); return;
    }
    int huong;
    if (!strcmp(cmd, "LEN")) huong = 1;
    else if (!strcmp(cmd, "XUONG")) huong = -1;
    else { Serial.println(F("ERR LENH")); return; }
    if (huongDo && huongDo != huong) daDaoChieu = true;
    huongDo = huong;
    conLai = huong * n; lastStep = micros(); batDau = millis();
    Serial.println(F("ACK CHAY_DOAN_NGAN"));
}
void setup() {
    Serial.begin(115200); zKhoiTao();
    pinMode(DUOI, INPUT_PULLUP); pinMode(TREN, INPUT_PULLUP);
    Serial.println(F("HIEU_CHUAN_Z_KHONG_TAI: TRANG_THAI / SAN_SANG / LEN 10 / DAT_MOC / LEN 100 / DO 10 / DUNG"));
}
void loop() {
    // Bao ve duoc doc truoc ca khi dang nhan Serial.
    if (choPhep && !tinHieuAnToan()) dungDo("LIMIT");
    if (conLai && millis() - batDau > 15000) dungDo("QUA_THOI_GIAN");
    for (byte i = 0; i < 24 && Serial.available(); ++i) {
        char c = Serial.read();
        if (c == '\n') {
            if (!quaDai) { buf[used] = 0; xuLy(buf); }
            else dungDo("DONG_QUA_DAI");
            used = 0; quaDai = false;
        } else if (c != '\r') {
            if (used < sizeof(buf) - 1) buf[used++] = c; else quaDai = true;
        }
    }
    if (!choPhep || !conLai || micros() - lastStep < 5000) return;
    // Kiem tra lai ngay truoc buoc ke tiep.
    if (!tinHieuAnToan()) { dungDo("LIMIT"); return; }
    lastStep = micros(); const bool len = conLai > 0;
    zBuoc(len); tongBuoc += len ? 1 : -1; conLai += len ? -1 : 1;
    if (!conLai) { Serial.println(F("XONG_DOAN_NGAN")); trangThai(); }
}
