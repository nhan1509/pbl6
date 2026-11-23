#pragma once
// Bản tích hợp mặc định chỉ nhận quyền chạy từ Pi. Đặt 0 để thử code xe cũ riêng.
#ifndef PI_CONTROL_ENABLED
#define PI_CONTROL_ENABLED 1
#endif
bool piHeld = true, piFault = false, piInternal = false, piSession = false;
int piSpeedCap = 65;
unsigned long piTicket = 0, piLastHeartbeat = 0, piHeldSince = 0, piQuietSince = 0;
uint32_t piLeft = 0, piRight = 0;
const unsigned long PI_WATCHDOG_MS = 800;
const int PI_MAX_PWM = 100; // Trần thử nghiệm; cần hiệu chỉnh tốc độ/quãng phanh thật.
bool piHandle(char* line);
bool piBeforeControl();
void piHold(unsigned long ticket);
