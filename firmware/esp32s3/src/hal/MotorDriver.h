#pragma once
#include "config/Calibration.h"
#include "hal/PwmResources.h"
#include "safety/MotionPermit.h"

namespace pbl6 {
struct DrivePwmConfig {
    uint32_t hz = 5000;
    uint8_t bits = 8;
    uint16_t maxDuty = 64;
    uint32_t deadTimeUs = 20000;
    std::array<bool, 2> inverted{};
    bool swapWheels = false;
    constexpr unsigned physicalWheel(unsigned logical) const { return swapWheels ? 1U - logical : logical; }
};

class MotorDriver {
public:
    MotorDriver(HardwareIo& io, PwmResources& pwm) : io_(io), pwm_(pwm) {}

private:
    friend class MotorCommandArbiter;
    bool initializeSafe();
    bool apply(const MotorConfig& config, int16_t left, int16_t right);
    bool wheel(const board::WheelPins& pins, PwmOutput output, uint32_t hz, int duty);
    bool applyTimed(const DrivePwmConfig& config, uint32_t now,
                    const std::array<int, 2>& requests, std::array<int, 2>& applied);
    bool switchWheel(unsigned index, const DrivePwmConfig& config, uint32_t now, int request, int& applied);

    struct WheelState {
        int direction = 0;
        bool enabled = false;
        bool lowKnown = false;
        uint32_t lowSince = 0;
    };
    std::array<WheelState, 2> wheels_{};

    HardwareIo& io_;
    PwmResources& pwm_;
    bool ready_ = false;
};

class MotorCommandArbiter {
public:
    MotorCommandArbiter(MotorDriver& motor, const MotionPermit& permit)
        : motor_(motor), permit_(permit) {}
    bool request(const MotorConfig& config, int16_t left, int16_t right);
    bool requestTimed(const DrivePwmConfig& config, uint32_t now,
                      const std::array<int, 2>& requests, std::array<int, 2>& applied);
    bool stop() { return motor_.initializeSafe(); }

private:
    MotorDriver& motor_;
    const MotionPermit& permit_;
};
}
