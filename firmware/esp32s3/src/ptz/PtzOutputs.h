#pragma once
#include "config/Calibration.h"
#include "hal/PwmResources.h"
#include "safety/MotionPermit.h"

namespace pbl6 {
class ServoDriver {
public:
    ServoDriver(HardwareIo& io, PwmResources& pwm, const MotionPermit& permit)
        : io_(io), pwm_(pwm), permit_(permit) {}
    bool initializeSafe();
    bool setPulse(bool tilt, const ServoRange& range, uint32_t pulseUs, uint32_t hz = profile::SERVO_PWM_HZ);

private:
    HardwareIo& io_;
    PwmResources& pwm_;
    const MotionPermit& permit_;
    bool ready_ = false;
};

class StepperDriver {
public:
    StepperDriver(HardwareIo& io, const MotionPermit& permit) : io_(io), permit_(permit) {}
    bool initializeSafe();
    bool energizePhase(unsigned phase);
    bool halfStep(unsigned phase);

private:
    HardwareIo& io_;
    const MotionPermit& permit_;
    bool ready_ = false;
};
}
