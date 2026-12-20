#pragma once

namespace pbl6 {
#ifdef PBL6_BENCH
inline constexpr char firmwareVersion[] = "4.0.4-motor-encoder-bench";
#else
#if defined(PBL6_PWM_FIELD)
inline constexpr char firmwareVersion[] = "6.2.1-drive-polarity";
#elif defined(PBL6_PWM_LIFTED)
inline constexpr char firmwareVersion[] = "6.0.2-pwm-lifted";
#else
inline constexpr char firmwareVersion[] = "5.0.3-phase5-serial";
#endif
#endif
inline constexpr char boardTarget[] = "ESP32-S3-DevKitC-1 N8R2 v1.1";
inline constexpr unsigned expectedFlashBytes = 8U * 1024U * 1024U;
inline constexpr unsigned expectedPsramBytes = 2U * 1024U * 1024U;
inline constexpr unsigned debugBaud = 115200;
}
