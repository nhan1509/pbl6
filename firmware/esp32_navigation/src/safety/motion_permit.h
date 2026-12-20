#pragma once
#include <stdint.h>

class MotionPermit {
public:
    virtual ~MotionPermit() = default;
    virtual bool allowsMotion(uint32_t monotonic_ms) const = 0;
};
