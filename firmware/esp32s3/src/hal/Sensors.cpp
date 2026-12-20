#include "hal/Sensors.h"

namespace pbl6 {
bool LineSensor::initialize() {
    bool ok = true;
    for (int pin : board::line) ok &= io_.input(pin);
    return ok;
}

uint8_t LineSensor::rawMask() const {
    uint8_t raw = 0;
    for (int pin : board::line) raw = static_cast<uint8_t>((raw << 1) | io_.read(pin));
    return raw;
}

bool GpioUltrasonic::initializeSafe() {
    bool ok = true;
    for (auto pins : board::sonar) ok &= io_.outputLow(pins.trigger);
    return ok;
}

bool GpioUltrasonic::initializeInputs() {
    bool ok = true;
    for (auto pins : board::sonar) ok &= io_.input(pins.echo);
    return ok;
}
}
