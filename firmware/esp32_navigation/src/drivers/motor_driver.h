#pragma once
#include <stdint.h>

class MotorDriver {
public:
    virtual ~MotorDriver() = default;

private:
    friend class MotorCommandArbiter;
    virtual void apply(int16_t left, int16_t right) = 0;
};
