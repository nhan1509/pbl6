#pragma once
#include <cstdint>

namespace pbl6 {
class HardwareIo {
public:
    virtual ~HardwareIo() = default;
    virtual bool outputLow(int pin) = 0;
    virtual bool input(int pin, bool pullup = false) = 0;
    virtual bool read(int pin) const = 0;
    virtual bool write(int pin, bool high) = 0;
};

struct PwmRoute {
    int pin;
    uint8_t channel, timer, bits;
};

class PwmHardware {
public:
    virtual ~PwmHardware() = default;
    virtual bool start(const PwmRoute& route, uint32_t hz) = 0;
    virtual bool duty(const PwmRoute& route, uint32_t value) = 0;
    virtual void stop(const PwmRoute& route) = 0;
};
}
