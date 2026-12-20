#include "hal/PwmResources.h"
#include "config/HardwareProfile.h"

namespace pbl6 {
bool PwmResources::set(PwmOutput output, uint32_t hz, uint32_t duty, uint8_t motorBits) {
    const auto i = static_cast<std::size_t>(output);
    constexpr std::array actuators{Actuator::Drive, Actuator::Drive, Actuator::Pan, Actuator::Tilt};
    if (i >= pwmRoutes.size()) return false;
    if (!permit_.allows(actuators[i])) {
        release(output);
        return false;
    }
    auto route = pwmRoutes[i];
    if (i < 2) {
        if (motorBits < 1 || motorBits > 12) return false;
        route.bits = motorBits;
    }
    if (!hz || (i >= 2 && hz != servoHz_) || duty >= (1U << route.bits)) return false;
    for (std::size_t j = 0; j < pwmRoutes.size(); ++j) {
        if (pwmRoutes[j].timer == route.timer && activeHz_[j] &&
            (activeHz_[j] != hz || activeBits_[j] != route.bits)) return false;
    }
    if (!activeHz_[i]) {
        if (!hardware_.start(route, hz)) {
            hardware_.stop(route);
            return false;
        }
        activeHz_[i] = hz;
        activeBits_[i] = route.bits;
    }
    if (hardware_.duty(route, duty)) return true;
    release(output);
    return false;
}

void PwmResources::release(PwmOutput output) {
    const auto i = static_cast<std::size_t>(output);
    if (i < activeHz_.size() && activeHz_[i]) {
        hardware_.stop(pwmRoutes[i]);
        activeHz_[i] = 0;
    }
}
}
