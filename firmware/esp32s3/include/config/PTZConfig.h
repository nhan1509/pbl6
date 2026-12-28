#pragma once
#include "config/Calibration.h"
#include <cmath>

namespace pbl6::ptz::hw {

enum class Pull { Unset, Up, Down };
struct SwitchConfig {
    Pull pull = Pull::Unset;
    bool nc = false;
    // Contact closes to the rail opposite the pull resistor.
    bool active(bool high) const { return (high == (pull == Pull::Up)) == nc; }
};

struct ServoConfig {
    double minimum = 0, neutral = 0, maximum = 0, degreesPerSecond = 0;
    ServoRange pulse{};
    bool valid(uint32_t hz) const {
        return std::isfinite(maximum - minimum) && minimum >= -INT32_MAX && maximum <= INT32_MAX &&
            minimum < neutral && neutral < maximum &&
            std::isfinite(degreesPerSecond) && degreesPerSecond > 0 && pulse.valid() &&
            pulse.minUs < pulse.parkUs && pulse.parkUs < pulse.maxUs &&
            uint64_t(pulse.maxUs) * hz < 1000000;
    }
};

struct Settings {
    uint32_t version = 1;
    bool wiringVerified = false, powerVerified = false, limitsVerified = false;
    bool mechanicallySafeOnRelease = false, calibrated = false;
    ServoConfig pan{};
#ifdef PBL6_PAN_TILT_ONLY
    ServoConfig tilt{};
#endif
    SwitchConfig lower{}, upper{};
    uint32_t pwmHz = 0, servoPeriodUs = 0, settleUs = 0, debounceUs = 0;
    double travelMm = 150, stepsPerMm = 0, backoffMm = 0;
    bool reversed = false;
    uint32_t minStepUs = 0, speed = 0, acceleration = 0, approachSpeed = 0, slowSpeed = 0;
    uint32_t maxHomeSteps = 0, homeTimeoutUs = 0, moveTimeoutUs = 0, linkTimeoutUs = 0;
    // Unloaded commissioning uses measured Z scale but does not certify the assembly.
    bool unloaded = false;
    uint32_t stepBudget = 0, releaseBudget = 0;
    bool manualValid() const {
        return version == 1 && unloaded && !calibrated &&
            travelMm > 0 && travelMm <= 150 && stepsPerMm > 0 && travelMm * stepsPerMm < INT32_MAX &&
            backoffMm > 0 && backoffMm < travelMm && backoffMm * stepsPerMm >= 1 &&
            pwmHz && pan.valid(pwmHz) &&
            lower.pull == Pull::Up && upper.pull == Pull::Up && lower.nc && upper.nc &&
            servoPeriodUs && settleUs && debounceUs && minStepUs && speed && acceleration &&
            uint64_t(speed) * minStepUs <= 1000000 && stepBudget && stepBudget < INT32_MAX &&
            releaseBudget && releaseBudget < stepBudget && slowSpeed && slowSpeed < approachSpeed &&
            approachSpeed <= speed && maxHomeSteps && maxHomeSteps <= stepBudget &&
            moveTimeoutUs > settleUs && homeTimeoutUs > debounceUs && linkTimeoutUs &&
            moveTimeoutUs < INT32_MAX && homeTimeoutUs < INT32_MAX && linkTimeoutUs < INT32_MAX;
    }
    bool valid() const {
        return version == 1 && !unloaded && wiringVerified && powerVerified && limitsVerified &&
            mechanicallySafeOnRelease && calibrated && pwmHz && pan.valid(pwmHz) &&
            lower.pull != Pull::Unset && upper.pull != Pull::Unset && debounceUs && settleUs &&
            servoPeriodUs && servoPeriodUs < moveTimeoutUs && settleUs < moveTimeoutUs &&
            travelMm > 0 && travelMm <= 150 && stepsPerMm > 0 && travelMm * stepsPerMm < INT32_MAX &&
            backoffMm > 0 && backoffMm < travelMm && backoffMm * stepsPerMm >= 1 &&
            minStepUs && slowSpeed && slowSpeed < approachSpeed && approachSpeed <= speed &&
            uint64_t(speed) * minStepUs <= 1000000 && acceleration && maxHomeSteps &&
            maxHomeSteps < INT32_MAX && homeTimeoutUs > debounceUs && linkTimeoutUs &&
            linkTimeoutUs < INT32_MAX && homeTimeoutUs < INT32_MAX && moveTimeoutUs < INT32_MAX;
    }
};

// Nominal SG90 pulse mapping, 28BYJ-48 + ULN2003. Never infer steps/mm from steps/rev.
constexpr Settings unloadedSettings() {
    Settings s;
    s.unloaded = true;
    s.pan = {0, 90, 180, 100, {544, 2400, 1472}};
#ifdef PBL6_PAN_TILT_ONLY
    s.tilt = s.pan;
#endif
    s.lower = s.upper = {Pull::Up, true};
    s.pwmHz = 50;
    s.servoPeriodUs = 20000;
    s.settleUs = 300000;
    s.debounceUs = 50000;
    // 6480 calls to Arduino Stepper.step(1) across 180 mm in about 20 s.
    s.travelMm = 150;
    s.stepsPerMm = 72;
    s.backoffMm = 2;
    s.minStepUs = 1465;
    s.speed = 682;  // 2048 full steps/revolution at nominal 10 RPM.
    s.acceleration = 1800;
    s.approachSpeed = 682;
    s.slowSpeed = 120;
    s.stepBudget = 2 * 10800;
    s.releaseBudget = 256;
    s.maxHomeSteps = 15200;
    s.homeTimeoutUs = 40000000;
    s.moveTimeoutUs = 50000000;
    s.linkTimeoutUs = 1000000;
    return s;
}
constexpr Settings missionSettings() {
    Settings s = unloadedSettings();
    // Operator confirmed the installed wiring, limits, holding mechanics and
    // previous Z/servo calibration for the 150 mm installation.
    s.unloaded = false;
    s.wiringVerified = s.powerVerified = s.limitsVerified = true;
    s.mechanicallySafeOnRelease = s.calibrated = true;
    return s;
}
#if defined(PBL6_MISSION_PTZ)
inline constexpr Settings installed = missionSettings();
#else
inline constexpr Settings installed = unloadedSettings();
#endif
}
