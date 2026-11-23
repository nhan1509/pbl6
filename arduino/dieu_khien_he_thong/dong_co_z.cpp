#include <Arduino.h>
#include "chan_va_gioi_han.h"
#include "dong_co_z.h"

namespace {
const byte CHAN[4] = {Z_IN1, Z_IN2, Z_IN3, Z_IN4};
// Bit 0..3 ung voi IN1..IN4. Chuoi half-step 1 / 2 cuon xen ke.
const byte PHA[8] = {0x01, 0x03, 0x02, 0x06, 0x04, 0x0C, 0x08, 0x09};
byte pha = 0;
bool daCapCuon = false;
}
void zTatCuonKhiKhongTai() {
    for (byte i = 0; i < 4; ++i) digitalWrite(CHAN[i], LOW);
    daCapCuon = false;
}
void zKhoiTao() {
    for (byte i = 0; i < 4; ++i) {
        digitalWrite(CHAN[i], LOW);
        pinMode(CHAN[i], OUTPUT);
    }
    pha = 0;
    daCapCuon = false;
}
void zBuoc(bool len) {
    const bool tangPha = len != DAO_CHIEU_Z;
    if (daCapCuon) pha = (pha + (tangPha ? 1 : 7)) & 7;
    daCapCuon = true;
    for (byte i = 0; i < 4; ++i)
        digitalWrite(CHAN[i], (PHA[pha] & (1 << i)) ? HIGH : LOW);
}
