#pragma once
#include "control/DriveController.h"

namespace pbl6::drive {
// Isolated from NVS v1. Populate each wheel from measured bench data.
inline constexpr unsigned calibrationVersion = 1;
inline constexpr uint32_t encoderGlitchNs = 1000;
constexpr DriveConfig makeBenchDriveConfig() {
    DriveConfig config{};
    config.pwm.maxDuty = 120;
    config.benchProfile = {120, 100, 200000, 800000};
    config.comparisonHz = 20000;
    config.comparisonDuty = 200;
    // Confirmed by the operator with manual wheel turns on the bench.
    config.wheels[0].effectivePulsesPerWheelTurn = 20.0f;
    config.wheels[1].effectivePulsesPerWheelTurn = 20.0f;
    return config;
}
inline constexpr auto benchDriveConfig = makeBenchDriveConfig();
constexpr DriveConfig makeSerialDriveConfig() {
    DriveConfig config{};
    config.pwm.hz = 20000;
    config.pwm.bits = 8;
    config.pwm.maxDuty = 170;
    // New vehicle front: reverse both physical motor polarities and exchange
    // logical left/right wheel pairs (motor and encoder) together.
    config.pwm.inverted = {false, false};
    config.pwm.swapWheels = true;
    config.wheels[0].effectivePulsesPerWheelTurn = 20.0f;
    config.wheels[1].effectivePulsesPerWheelTurn = 20.0f;
    return config; // Phase 4 did not supply verified PI gains and feedforward curves.
}
inline constexpr auto serialDriveConfig = makeSerialDriveConfig();
constexpr DriveConfig makeLiftedDriveConfig() {
    auto config = serialDriveConfig;
    config.pwm.maxDuty = 200;
    return config;
}
inline constexpr auto liftedDriveConfig = makeLiftedDriveConfig();
constexpr DriveConfig makeFieldDriveConfig() {
    auto config = liftedDriveConfig;
    config.pwm.maxDuty = 255;
    config.allowPivotPwm = true;
    config.allowManualPwm = true;
    return config;
}
inline constexpr auto fieldDriveConfig = makeFieldDriveConfig();
constexpr DriveConfig makeExperimentalDriveConfig() {
    auto config = fieldDriveConfig;
    config.armWindowUs = 10000000;
    config.turnReverseDuty = 240;
    return config;
}
inline constexpr auto experimentalDriveConfig = makeExperimentalDriveConfig();
// Bench: 5 kHz, 8 bits, cap 120/255, coast, no signed encoder measurement.
static_assert(!benchDriveConfig.calibrationVerified ||
              (benchDriveConfig.wheels[0].effectivePulsesPerWheelTurn > 0 &&
               benchDriveConfig.wheels[1].effectivePulsesPerWheelTurn > 0));
}
