#pragma once
#include <stdint.h>

class ServoOutput {
public:
    virtual ~ServoOutput() = default;
    virtual void setAngle(int16_t degrees) = 0;
};

class StepperOutput {
public:
    virtual ~StepperOutput() = default;
    virtual void step(bool upward) = 0;
    virtual void disable() = 0;
};
