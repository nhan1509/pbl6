#pragma once
#include <array>
#include "config/BoardPins.h"
#include "config/HardwareProfile.h"
#include "hal/HardwareIo.h"
#include "safety/MotionPermit.h"

namespace pbl6 {
enum class PwmOutput : uint8_t { Left, Right, Pan, Tilt };

inline constexpr std::array pwmRoutes{
    PwmRoute{board::leftMotor.enable, 0, 0, 10},
    PwmRoute{board::rightMotor.enable, 1, 0, 10},
    PwmRoute{board::servo[0], 2, 1, 14},
    PwmRoute{board::servo[1], 3, 1, 14},
};

constexpr bool validPwmRoutes(const std::array<PwmRoute, 4>& routes) {
    for (std::size_t i = 0; i < routes.size(); ++i) {
        const auto& route = routes[i];
        if (!board::usable(route.pin) || route.channel >= 8 || route.timer >= 4 ||
            route.bits != (i < 2 ? 10 : 14)) return false;
        for (std::size_t j = 0; j < i; ++j) {
            const auto& prior = routes[j];
            if (route.channel == prior.channel || route.pin == prior.pin) return false;
            const bool sameGroup = (i < 2) == (j < 2);
            if ((route.timer == prior.timer) != sameGroup) return false;
        }
    }
    return true;
}
static_assert(validPwmRoutes(pwmRoutes));

class PwmResources {
public:
    PwmResources(PwmHardware& hardware, const MotionPermit& permit, uint32_t servoHz = profile::SERVO_PWM_HZ)
        : hardware_(hardware), permit_(permit), servoHz_(servoHz) {}
    bool set(PwmOutput output, uint32_t hz, uint32_t duty, uint8_t motorBits = 10);
    void release(PwmOutput output);

private:
    PwmHardware& hardware_;
    const MotionPermit& permit_;
    const uint32_t servoHz_;
    std::array<uint32_t, 4> activeHz_{};
    std::array<uint8_t, 4> activeBits_{};
};
}
