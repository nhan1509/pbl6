#pragma once
#include "config/Calibration.h"

namespace pbl6::bench {
// Bench policy only. These limits are not a wheel/drive calibration.
inline constexpr MotorConfig motorConfig{1000, 255};
inline constexpr uint32_t maxRunMs = 1000;
inline constexpr uint32_t armWindowMs = 5000;
inline constexpr uint32_t stationaryWindowMs = 500;
inline constexpr uint32_t encoderSampleMs = 25;
inline constexpr uint32_t monitorIntervalMs = 250;
}
