#pragma once
#include "config/Calibration.h"

namespace pbl6::bench::pan {
// SG90 positional, unloaded bench only. Do not import into production PTZ settings.
inline constexpr unsigned version = 1;
// Nominal SG90 mapping 0..180 deg = 544..2400 us. Actual angles are unmeasured.
inline constexpr ServoRange range{544, 2400, 1472};
inline constexpr uint32_t hz = 50, frameUs = 1000000 / hz;
// 20 us per 20 ms frame is about 97 degrees/s.
inline constexpr uint32_t maxDeltaUs = range.maxUs - range.minUs, incrementUs = 20;
inline constexpr uint32_t releasedUs = 50000, settleUs = 800000;
inline constexpr uint32_t idleUs = 10000000, sessionUs = 30000000, inputUs = 1500000;
static_assert(range.minUs < range.parkUs && range.parkUs < range.maxUs &&
              range.maxUs < frameUs && incrementUs > 0 && incrementUs <= maxDeltaUs);
}
