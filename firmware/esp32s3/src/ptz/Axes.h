#pragma once
#include "config/PTZConfig.h"
#include "ptz/PtzOutputs.h"
#include <algorithm>

namespace pbl6::ptz::hw {
class ServoController {
    ServoDriver& output_;
    const ServoConfig& cfg_;
    bool tilt_;
    uint32_t last_ = 0;
public:
    double target, commanded;
    bool known = false, moving = false;
    ServoController(ServoDriver& output, const ServoConfig& cfg, bool tilt)
        : output_(output), cfg_(cfg), tilt_(tilt), target(cfg.neutral), commanded(cfg.neutral) {}
    bool accepts(double angle) const { return angle >= cfg_.minimum && angle <= cfg_.maximum; }
    void start(double angle, uint32_t now) {
        target = angle;
        moving = true;
        last_ = now;
    }
    void reset() { known = moving = false; commanded = target = cfg_.neutral; }
    bool tick(uint32_t now, const Settings& cfg) {
        if (!moving || now - last_ < cfg.servoPeriodUs) return true;
        last_ = now;
        const double delta = cfg_.degreesPerSecond * cfg.servoPeriodUs / 1e6;
        const double next = !known ? cfg_.neutral :
            (std::abs(target - commanded) <= delta ? target : commanded + std::copysign(delta, target - commanded));
        const bool upper = next > cfg_.neutral;
        const double end = upper ? cfg_.maximum : cfg_.minimum;
        const double pulse = upper ? cfg_.pulse.maxUs : cfg_.pulse.minUs;
        const double ratio = (next - cfg_.neutral) / (end - cfg_.neutral);
        const auto us = std::lround(cfg_.pulse.parkUs + ratio * (pulse - cfg_.pulse.parkUs));
        if (!output_.setPulse(tilt_, cfg_.pulse, us, cfg.pwmHz)) return false;
        commanded = next;
        known = true;
        moving = next != target;
        return true;
    }
};

struct LimitSwitchManager {
    bool low = false, high = false, stable = false, initialized = false;
    uint32_t changed = 0;
    void sample(uint32_t now, const Settings& cfg, bool lower, bool upper) {
        const bool a = cfg.lower.active(lower), b = cfg.upper.active(upper);
        if (!initialized || low != a || high != b) {
            initialized = true;
            changed = now;
            low = a;
            high = b;
        }
        stable = now - changed >= cfg.debounceUs;
    }
};

class ZAxisController {
    StepperDriver& driver_;
    const Settings& cfg_;
    unsigned phase_ = 0;
    uint32_t last_ = 0, count_ = 0;
public:
    int position = 0, target = 0;
    bool homed = false;
    ZAxisController(StepperDriver& output, const Settings& cfg) : driver_(output), cfg_(cfg) {}
    int steps(double mm) const { return std::lround(mm * cfg_.stepsPerMm); }
    double mm(int value) const { return value / cfg_.stepsPerMm; }
    int backoff() const { return steps(cfg_.backoffMm); }
    void restartRamp(uint32_t now) { last_ = now; count_ = 0; }
    // Return half-step units committed (0, 1 or 2), or -1 on output failure.
    int advance(uint32_t now, int direction, uint32_t speed, uint32_t remaining) {
        if (!remaining) return 0;
        // Odd phases energize two coils. A single half-step aligns the sequence
        // or completes an odd distance without passing the target.
        const unsigned stride = (phase_ & 1U) && remaining >= 2 ? 2 : 1;
        const double ramp = std::sqrt(2.0 * cfg_.acceleration * std::min(count_ + stride, remaining));
        const auto interval = uint32_t(std::ceil(1e6 * stride / std::min<double>(speed, ramp)));
        if (now - last_ < std::max(cfg_.minStepUs * stride, interval)) return 0;
        const bool forward = (direction > 0) != cfg_.reversed;
        const unsigned next = (phase_ + (forward ? stride : 8 - stride)) % 8;
        if (!driver_.halfStep(next)) return -1;
        phase_ = next;
        count_ += stride;
        last_ = now;
        if (homed) position += direction * int(stride);
        return int(stride);
    }
};

enum class Home { UNHOMED, HOMING, HOMING_APPROACH, Z_MIN_DETECTED, BACKOFF, SLOW_REAPPROACH, HOMED, FAULT };
struct HomingManager {
    Home state = Home::UNHOMED;
    uint32_t steps = 0, searchSteps = 0;
    int remaining = 0;
    bool initialRelease = false;
    void begin(ZAxisController& z, uint32_t now) {
        *this = {};
        state = Home::HOMING;
        z.homed = false;
        z.restartRamp(now);
    }
    const char* tick(uint32_t now, const Settings& cfg, const LimitSwitchManager& sw, ZAxisController& z) {
        if (!sw.stable) {
            z.restartRamp(now);
            return nullptr;
        }
        if (sw.high) return "MAX_OR_OPEN";
        if (state == Home::HOMING) {
            initialRelease = sw.low;
            state = sw.low ? Home::Z_MIN_DETECTED : Home::HOMING_APPROACH;
        }
        if (state == Home::HOMING_APPROACH && sw.low) {
            state = Home::Z_MIN_DETECTED;
            return nullptr;
        }
        if (state == Home::Z_MIN_DETECTED) {
            remaining = z.backoff();
            state = Home::BACKOFF;
            z.restartRamp(now);
        }
        if (state == Home::BACKOFF && remaining == 0) {
            if (sw.low) return "MIN_STUCK_OR_OPEN";
            state = initialRelease ? Home::HOMING_APPROACH : Home::SLOW_REAPPROACH;
            initialRelease = false;
            z.restartRamp(now);
        }
        if (state == Home::SLOW_REAPPROACH && sw.low) {
            z.homed = true;
            z.position = z.target = 0;
            state = Home::HOMED;
            return nullptr;
        }
        const bool up = state == Home::BACKOFF;
        if (!up && searchSteps >= cfg.maxHomeSteps) return "HOME_STEP_LIMIT";
        // On the manual head use the same ramp for the outward stroke as for
        // the first approach. Keep the final reference search slow.
        const bool manualBackoff = up && cfg.unloaded;
        const auto speed = (state == Home::HOMING_APPROACH || manualBackoff)
            ? cfg.approachSpeed : cfg.slowSpeed;
        const int result = z.advance(now, up ? 1 : -1, speed, up ? uint32_t(remaining) : cfg.maxHomeSteps - searchSteps);
        if (result < 0) return "Z_IO";
        steps += result;
        if (up) remaining -= result;
        else searchSteps += result;
        return nullptr;
    }
};
}
