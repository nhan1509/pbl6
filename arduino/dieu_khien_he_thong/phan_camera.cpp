/* Uno cum camera: 28BYJ-48 5V + ULN2003 + 2 SG90.
 * ESP32 van lo banh xe. Pi gui id SET_ZERO / POSE z pan tilt / HB / STOP.
 * A2/A3/A4 de trong. SET_ZERO chi xac nhan goc dat tay, khong di chuyen.
 * Khong dung nut E-stop/A4; STOP phan mem va heartbeat van hoat dong.
 * Khi dung/loi: giu pha Z cuoi, KHONG tu tat cuon de tranh tha tai.
 * Giu cuon khong dam bao chong roi. Van can co cau chong tut khi mat dien.
 */
#include <Arduino.h>
#include <Servo.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "chan_va_gioi_han.h"
#include "dong_co_z.h"
#include "phan_camera.h"

enum PhaCamera : byte { RANH = 0, DI_TU_THE = 3 };
Servo pan, tilt;
long pos = 0, target = 0;
bool homed = false, busy = false, faultLatched = false;
PhaCamera mode = RANH;
float pa = 90, ti = 90, goalPa = 90, goalTi = 90;
unsigned long started = 0, hb = 0, lastPulse = 0, lastServo = 0, activeId = 0;

void answer(unsigned long id, const char* state, const char* msg = "") {
    Serial.print(id); Serial.print(' '); Serial.print(state);
    Serial.print(' '); Serial.println(msg);
}
bool cauHinhHopLe() {
    return DA_XAC_NHAN && isfinite(BUOC_MM) && BUOC_MM > 0
        && isfinite(Z_MAX) && Z_MAX > 0 && Z_MAX * BUOC_MM < 1000000000.0f;
}
void stopFault(const char* msg) {
    if (busy) answer(activeId, "ERR", msg);
    busy = false; mode = RANH; homed = false; faultLatched = true;
    target = pos; goalPa = pa; goalTi = ti;
    // Giu pha Z cuoi; khong di them, khong tu disable output.
}
void motBuoc(bool len) {
    zBuoc(len);
    pos += len ? 1 : -1;
}
void command(char* s) {
    char* save = nullptr;
    char* idText = strtok_r(s, " \t", &save);
    char* cmd = strtok_r(nullptr, " \t", &save);
    if (!idText || !cmd) return;
    for (char* q = idText; *q; ++q) if (*q < '0' || *q > '9') return;
    unsigned long id = strtoul(idText, nullptr, 10);
    float vals[3] = {0, 0, 0}; int count = 0; bool valid = true;
    for (char* tok = strtok_r(nullptr, " \t", &save); tok; tok = strtok_r(nullptr, " \t", &save)) {
        if (count >= 3) { valid = false; break; }
        char* end = nullptr; double v = strtod(tok, &end);
        if (end == tok || *end != 0 || !isfinite(v)) { valid = false; break; }
        vals[count++] = (float)v;
    }
    // STOP luon duoc uu tien, ke ca cau hinh chua xac nhan.
    if (!strcmp(cmd, "STOP")) { stopFault("STOP"); answer(id, "DONE"); return; }
    if (!valid) { answer(id, "ERR", "BAD_ARGUMENTS"); return; }
    if (!strcmp(cmd, "PING")) {
        answer(id, count ? "ERR" : "DONE", count ? "BAD_ARGUMENTS" : "PONG"); return;
    }
    if (!strcmp(cmd, "HB")) {
        if (!count) hb = millis();
        return;
    }
    if (!strcmp(cmd, "HOME")) { answer(id, "ERR", "NO_AUTO_HOME_USE_SET_ZERO_AFTER_MANUAL_POSITION"); return; }
    if (strcmp(cmd, "SET_ZERO") && strcmp(cmd, "POSE")) { answer(id, "ERR", "UNKNOWN"); return; }
    if (!cauHinhHopLe()) { answer(id, "ERR", "CONFIG_NOT_VERIFIED"); return; }
    if (busy) { answer(id, "ERR", "BUSY"); return; }
    if (!strcmp(cmd, "SET_ZERO")) {
        if (count) { answer(id, "ERR", "BAD_ARGUMENTS"); return; }
        pos = target = 0; homed = true; faultLatched = false; mode = RANH;
        answer(id, "DONE", "MANUAL_ZERO_CONFIRMED_NO_MOTION"); return;
    }
    if (faultLatched || !homed) { answer(id, "ERR", "MANUAL_ZERO_REQUIRED"); return; }
    const float z = vals[0], p = vals[1], t = vals[2];
    if (count != 3 || z < 0 || z > Z_MAX
        || p < PAN_MIN || p > PAN_MAX || t < TILT_MIN || t > TILT_MAX) {
        answer(id, "ERR", "POSE_OUT_OF_RANGE"); return;
    }
    target = lround(z * BUOC_MM); goalPa = p; goalTi = t; mode = DI_TU_THE;
    // Khong tu attach/quay servo luc boot hoac SET_ZERO.
    if (!pan.attached()) { pan.write(pa); pan.attach(PAN); }
    if (!tilt.attached()) { tilt.write(ti); tilt.attach(TILT); }
    busy = true; activeId = id; started = hb = millis(); lastPulse = micros();
    answer(id, "ACK");
}
void cameraKhoiTao() {
    Serial.begin(115200);
    zKhoiTao();

}
void cameraCapNhat() {
    if (!busy) return;
    if (millis() - hb > HEARTBEAT_TIMEOUT_MS) { stopFault("HEARTBEAT_TIMEOUT"); return; }
    if (millis() - started > HOME_TIMEOUT_MS) { stopFault("MOVE_TIMEOUT"); return; }
    const unsigned long now = micros();
    if (now - lastPulse >= CHU_KY_US) {
        lastPulse = now;  // Khong chay bu nhieu buoc lien tuc khi main bi cham.
        if (pos != target) motBuoc(target > pos);
    }
    if (millis() - lastServo >= 20) {
        lastServo = millis();
        pa += constrain(goalPa - pa, -1.0f, 1.0f);
        ti += constrain(goalTi - ti, -1.0f, 1.0f);
        pan.write(pa); tilt.write(ti);
    }
    if (mode == DI_TU_THE && pos == target && fabs(pa - goalPa) < .1 && fabs(ti - goalTi) < .1) {
        busy = false;
        answer(activeId, "DONE", "COMMAND_COMPLETE_NOT_MEASURED_POSITION");
    }
}
