#pragma once
#include "../drivers/motor_driver.h"

// Phase 3 exposes only the safe output. Future setpoints must pass safety here.
class MotorCommandArbiter {
public:
    explicit MotorCommandArbiter(MotorDriver& driver) : driver_(driver) {}
    void stop() { driver_.apply(0, 0); }

private:
    MotorDriver& driver_;
};
