#include "ptz/PtzOutputs.h"

namespace pbl6 {
bool ServoDriver::initializeSafe() {
    pwm_.release(PwmOutput::Pan);
    pwm_.release(PwmOutput::Tilt);
    ready_ = io_.input(board::servo[0]);
    const bool tiltSafe = io_.input(board::servo[1]);
#ifdef PBL6_PAN_TILT_ONLY
    ready_ = ready_ && tiltSafe;
#else
    (void)tiltSafe;
#endif
    return ready_;
}

bool ServoDriver::setPulse(bool tilt, const ServoRange& range, uint32_t pulseUs, uint32_t hz) {
#ifndef PBL6_PAN_TILT_ONLY
    if (tilt) return false;
#endif
    const auto output = tilt ? PwmOutput::Tilt : PwmOutput::Pan;
    const auto actuator = tilt ? Actuator::Tilt : Actuator::Pan;
    if (ready_ && permit_.allows(actuator) && range.valid() &&
        pulseUs >= range.minUs && pulseUs <= range.maxUs &&
        hz && uint64_t(range.maxUs) * hz < 1000000 &&
        pwm_.set(output, hz, uint64_t(pulseUs) * hz * (1U << 14) / 1000000)) return true;
    pwm_.release(output);
    io_.input(board::servo[tilt ? 1 : 0]);
    return false;
}

bool StepperDriver::initializeSafe() {
    ready_ = true;
    for (int pin : board::stepper) ready_ &= io_.outputLow(pin);
    return ready_;
}

bool StepperDriver::halfStep(unsigned phase) {
    // Bit 0 is IN1. Adjacent masks change exactly one coil.
    constexpr unsigned masks[]{1, 3, 2, 6, 4, 12, 8, 9};
    if (ready_ && phase < 8 && permit_.allows(Actuator::Z)) {
        bool ok = true;
        for (unsigned i = 0; i < board::stepper.size(); ++i) {
            if (!io_.write(board::stepper[i], (masks[phase] >> i) & 1U)) {
                ok = false;
                break;
            }
        }
        if (ok) return true;
    }
    initializeSafe();
    return false;
}

bool StepperDriver::energizePhase(unsigned phase) {
    const bool wasReady = ready_;
    const bool cleared = initializeSafe();
    if (wasReady && cleared && permit_.allows(Actuator::Z) && phase < board::stepper.size() &&
        io_.write(board::stepper[phase], true)) return true;
    return false;
}
}
