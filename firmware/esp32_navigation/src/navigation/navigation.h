#pragma once
#include <stdint.h>

class Navigation {
public:
    virtual ~Navigation() = default;
    virtual void tick(uint32_t monotonic_ms) = 0;
};
