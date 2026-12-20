#pragma once
#include <stdint.h>

class PtzController {
public:
    virtual ~PtzController() = default;
    virtual void tick(uint32_t monotonic_ms) = 0;
    virtual bool safePose() const = 0;
};
