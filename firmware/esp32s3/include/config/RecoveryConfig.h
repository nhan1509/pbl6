#pragma once
#include <cstdint>

namespace pbl6::drive::recovery_config {
inline constexpr int minDuty = 180, reverseDuty = 200, forwardDuty = 180, outerForwardDuty = 240, maxDuty = 255;
// 65 mm wheels, 20 pulses/rev, 130 mm track. Hard bounds round down.
inline constexpr uint32_t reverseMin = 4, reverseTarget = 5, reverseLimit = 7, totalReverseLimit = 30;
inline constexpr uint32_t forwardTarget = 5, forwardLimit = 7, totalForwardLimit = 30;
inline constexpr uint32_t confirmUs = 300000, prepareUs = 150000, cooldownUs = 150000;
inline constexpr uint32_t reverseTimeoutUs = 1500000, forwardTimeoutUs = 1000000, alignTimeoutUs = 500000, verifyTimeoutUs = 500000;
inline constexpr uint32_t totalTimeoutUs = 15000000, visionTimeoutUs = 250000, maxAgeMs = 180;
inline constexpr uint32_t stallUs = 350000, driveLeaseUs = 180000;
inline constexpr unsigned maxAttempts = 6, validFrames = 5;
}
