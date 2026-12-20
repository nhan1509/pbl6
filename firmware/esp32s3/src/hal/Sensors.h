#pragma once
#include <cstdint>
#include "config/BoardPins.h"
#include "config/HardwareProfile.h"
#include "hal/HardwareIo.h"

namespace pbl6 {
class LineSensor {
public:
    explicit LineSensor(HardwareIo& io) : io_(io) {}
    bool initialize();
    // Bits from left to right, with the leftmost sensor at bit 3.
    uint8_t rawMask() const;

private:
    HardwareIo& io_;
};

class LimitSwitch {
public:
    LimitSwitch(HardwareIo& io, int pin) : io_(io), pin_(pin) {}
    bool initialize() { return io_.input(pin_, profile::Z_LIMIT_PULLUP); }
    bool rawLevel() const { return io_.read(pin_); }
    bool active(bool level) const { return level == profile::Z_LIMIT_ACTIVE_HIGH; }

private:
    HardwareIo& io_;
    int pin_;
};

class UltrasonicDriver {
public:
    virtual ~UltrasonicDriver() = default;
    virtual bool initializeSafe() = 0;
    virtual bool initializeInputs() = 0;
};

class GpioUltrasonic final : public UltrasonicDriver {
public:
    explicit GpioUltrasonic(HardwareIo& io) : io_(io) {}
    bool initializeSafe() override;
    bool initializeInputs() override;

private:
    HardwareIo& io_;
};
}
