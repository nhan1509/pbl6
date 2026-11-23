#pragma once
#include <Arduino.h>

// Cau hinh nguoi dung da chot: 500 half-step = 20 mm; chi dung cua so Z 0..20 mm.
constexpr bool DA_XAC_NHAN = true;
constexpr byte PAN = 2, TILT = 3;
constexpr byte Z_IN1 = 4, Z_IN2 = 7, Z_IN3 = 11, Z_IN4 = 12;
// A2/A3/A4 khong dung trong firmware chinh.
// Khong dung nut E-stop trong ban nay; A4 de trong, khong can noi tat.

// Ho so trien khai: 25 half-step/mm theo so do nguoi dung cung cap.
// BUOC_MM la so HALF-STEP / mm, khong phai so full-step / mm.
// Do: lenh N half-step -> do dich chuyen L mm -> BUOC_MM = N / L.
constexpr float BUOC_MM = 25.0f;
// Thanh truc 350 mm KHONG phai hanh trinh su dung. Gioi han phan mem o 20 mm.
constexpr float Z_MAX = 20.0f;  // mm, hanh trinh AN TOAN da do, tu quan sat hai dau hanh trinh

constexpr bool DAO_CHIEU_Z = false; // doi true neu chieu tang Z dang di xuong

constexpr float PAN_MIN = 30, PAN_MAX = 150, TILT_MIN = 60, TILT_MAX = 120;
// Goc la lenh du kien, KHONG phai goc thuc do. Hieu chuan khi chua gan tai.
constexpr unsigned long CHU_KY_US = 5000; // 200 half-step/s, de thu toc do thap
constexpr unsigned long HOME_TIMEOUT_MS = 120000;
constexpr unsigned long HEARTBEAT_TIMEOUT_MS = 800;
