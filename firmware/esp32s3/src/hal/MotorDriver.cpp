#include "hal/MotorDriver.h"
#include <algorithm>

namespace pbl6 {
bool MotorDriver::initializeSafe() {
    for (auto& state : wheels_) {
        state.enabled = false;
        state.lowKnown = false;
    }
    pwm_.release(PwmOutput::Left);
    pwm_.release(PwmOutput::Right);
    ready_ = io_.outputLow(board::leftMotor.enable);
    ready_ &= io_.outputLow(board::rightMotor.enable);
    for (const auto pins : {board::leftMotor, board::rightMotor}) {
        ready_ &= io_.outputLow(pins.in1);
        ready_ &= io_.outputLow(pins.in2);
    }
    return ready_;
}

bool MotorDriver::wheel(const board::WheelPins& pins, PwmOutput output, uint32_t hz, int duty) {
    // Disable the bridge before changing either direction input.
    pwm_.release(output);
    if (!io_.outputLow(pins.enable) || !io_.write(pins.in1, duty > 0) ||
        !io_.write(pins.in2, duty < 0)) return false;
    return duty == 0 || pwm_.set(output, hz, static_cast<uint32_t>(duty < 0 ? -duty : duty));
}

bool MotorDriver::apply(const MotorConfig& config, int16_t left, int16_t right) {
    const int maxDuty = config.maxDuty <= 1023 ? static_cast<int>(config.maxDuty) : 0;
    if (ready_ && config.pwmHz && maxDuty && left <= maxDuty && left >= -maxDuty &&
        right <= maxDuty && right >= -maxDuty &&
        wheel(board::leftMotor, PwmOutput::Left, config.pwmHz, left) &&
        wheel(board::rightMotor, PwmOutput::Right, config.pwmHz, right)) return true;
    initializeSafe();
    return false;
}

bool MotorCommandArbiter::request(const MotorConfig& config, int16_t left, int16_t right) {
    if (!permit_.allows(Actuator::Drive)) {
        stop();
        return false;
    }
    return motor_.apply(config, left, right);
}

bool MotorDriver::switchWheel(unsigned index, const DrivePwmConfig& config, uint32_t now,
                              int request, int& applied) {
    const auto pins = index == 0 ? board::leftMotor : board::rightMotor;
    const auto output = index == 0 ? PwmOutput::Left : PwmOutput::Right;
    auto& state = wheels_[index];
    const int electrical = config.inverted[index] ? -request : request;
    const int sign = (electrical > 0) - (electrical < 0);
    if (!sign || (state.direction && sign != state.direction)) {
        if (!state.lowKnown) {
            pwm_.release(output);
            if (!io_.outputLow(pins.enable) || !io_.write(pins.in1, false) || !io_.write(pins.in2, false))
                return false;
            state.enabled = false;
            state.lowKnown = true;
            state.lowSince = now;
        }
        if (!sign || now - state.lowSince < config.deadTimeUs) return true;
    }
    if (!state.enabled) {
        if (!io_.outputLow(pins.enable) || !io_.write(pins.in1, sign > 0) ||
            !io_.write(pins.in2, sign < 0)) return false;
    }
    if (!pwm_.set(output, config.hz, static_cast<uint32_t>(electrical * sign), config.bits)) return false;
    state = {sign, true, false, 0};
    applied = request;
    return true;
}

bool MotorDriver::applyTimed(const DrivePwmConfig& config, uint32_t now,
                             const std::array<int, 2>& requests, std::array<int, 2>& applied) {
    applied = {};
    if (ready_ && config.hz && config.bits >= 1 && config.bits <= 12 && config.maxDuty &&
        config.maxDuty < (1U << config.bits) && config.deadTimeUs) {
        const int limit = config.maxDuty;
        if (switchWheel(config.physicalWheel(0), config, now, std::clamp(requests[0], -limit, limit), applied[0]) &&
            switchWheel(config.physicalWheel(1), config, now, std::clamp(requests[1], -limit, limit), applied[1])) return true;
    }
    applied = {};
    initializeSafe();
    return false;
}

bool MotorCommandArbiter::requestTimed(const DrivePwmConfig& config, uint32_t now,
                                       const std::array<int, 2>& requests, std::array<int, 2>& applied) {
    if (permit_.allows(Actuator::Drive)) return motor_.applyTimed(config, now, requests, applied);
    applied = {};
    stop();
    return false;
}
}
