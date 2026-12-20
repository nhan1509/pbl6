#pragma once
#include "PTZStateMachine.h"
#include <algorithm>
#include <cstdint>

namespace pbl6::ptz {
// Integer simulation units only. No PWM, steps, or hardware feedback.
template<int Maximum>
struct SimAxis {
    int position;
    static bool valid(int value) { return value >= 0 && value <= Maximum; }
    void advance(int target, int units) {
        position += std::clamp(target - position, -units, units);
    }
};
struct PanServoController : SimAxis<180> {};
struct TiltServoController : SimAxis<180> {};
struct ZAxisController : SimAxis<200> {};

struct Inputs {
    bool minActive = false, maxActive = false, hardwareFault = false, stalled = false;
};
struct LimitSwitchManager {
    bool low, high;
    LimitSwitchManager(int z, Inputs in)
        : low(z == 0 || in.minActive), high(z == 200 || in.maxActive) {}
    const char* error(int z) const {
        if (low && high) return "CONTRADICTORY";
        if ((low && z != 0) || (high && z != 200)) return "LIMIT";
        return nullptr;
    }
};
struct HomingManager {
    bool seek(ZAxisController& z, int units) const {
        z.advance(0, units);
        return LimitSwitchManager(z.position, {}).low;
    }
};

struct Target { int pan, tilt, z; };
class PTZController {
    PTZStateMachine sm_;
    PanServoController pan_{{90}};
    TiltServoController tilt_{{90}};
    ZAxisController z_{{100}};
    HomingManager homing_;
    Target goal_{};
    uint32_t started_ = 0, advanced_ = 0, contact_ = 0;
    const char* fault_ = nullptr;

    void fail(const char* reason) {
        if (!sm_.latched()) {
            sm_.apply(State::FAULT);
            fault_ = reason;
        }
    }
public:
    PTZController() { sm_.apply(State::UNHOMED); }
    State state() const { return sm_.state(); }
    Target position() const { return {pan_.position, tilt_.position, z_.position}; }
    const char* fault() const { return fault_; }
    void contact(uint32_t now) { contact_ = now; }
    void estop() {
        sm_.apply(State::ESTOP);
        fault_ = "ESTOP";
    }
    void stop() {
        if (!sm_.latched()) sm_.apply(State::UNHOMED);
    }
    const char* clear(Inputs in) {
        if (!sm_.latched()) return "STATE";
        if (in.hardwareFault || LimitSwitchManager(z_.position, in).error(z_.position))
            return "UNSAFE";
        fault_ = nullptr;
        sm_.apply(State::UNHOMED);
        return nullptr;
    }
    const char* start(uint32_t now, bool home, Target goal) {
        if (!pan_.valid(goal.pan) || !tilt_.valid(goal.tilt) || !z_.valid(goal.z))
            return "RANGE";
        if (!sm_.apply(home ? State::HOMING : State::MOVING)) return "STATE";
        started_ = advanced_ = now;
        goal_ = goal;
        return nullptr;
    }
    void tick(uint32_t now, Inputs in) {
        if (in.hardwareFault) fail("HARDWARE");
        if (auto error = LimitSwitchManager(z_.position, in).error(z_.position)) fail(error);
        if (sm_.latched() || state() == State::UNHOMED) return;
        if (now - contact_ >= 350) return fail("LINK_LOST");
        if (!sm_.busy()) return;
        if (now - started_ >= 2000) return fail("TIMEOUT");
        if (state() == State::SETTLING) {
            if (now - advanced_ >= 20) sm_.apply(State::POSITION_REACHED);
            return;
        }
        const int units = (now - advanced_) / 5;
        advanced_ += units * 5;
        if (in.stalled) return;
        if (state() == State::HOMING) {
            if (homing_.seek(z_, units)) sm_.apply(State::READY);
            return;
        }
        pan_.advance(goal_.pan, units);
        tilt_.advance(goal_.tilt, units);
        z_.advance(goal_.z, units);
        if (pan_.position == goal_.pan && tilt_.position == goal_.tilt && z_.position == goal_.z) {
            advanced_ = now;
            sm_.apply(State::SETTLING);
        }
    }
};
}
