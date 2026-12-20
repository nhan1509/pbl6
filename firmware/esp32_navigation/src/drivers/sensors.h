#pragma once
#include <stdint.h>

class NavigationSensors {
public:
    virtual ~NavigationSensors() = default;
    virtual uint8_t lineMask() const = 0;
    virtual uint32_t encoderPulses(bool left) const = 0;
    // Return false if there is no fresh, usable measurement.
    virtual bool rangeMm(uint8_t sensor, uint16_t& distance) const = 0;
};
