#include "phan_camera.h"
char buf[90];
byte used = 0;
bool overflowed = false;
void setup() { cameraKhoiTao(); }
void loop() {
    // Doc toi da 24 byte/luot de Z, servo va bao ve van duoc cap nhat.
    for (byte i = 0; i < 24 && Serial.available(); ++i) {
        const char c = Serial.read();
        if (c == '\n') {
            if (!overflowed) { buf[used] = 0; command(buf); }
            else stopFault("LINE_TOO_LONG");
            used = 0; overflowed = false;
        } else if (c != '\r') {
            if (used < sizeof(buf) - 1) buf[used++] = c;
            else overflowed = true;
        }
    }
    cameraCapNhat();
}
