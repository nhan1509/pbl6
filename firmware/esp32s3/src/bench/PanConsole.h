#pragma once
#include "config/PanBenchConfig.h"
#include "hal/Sensors.h"
#include "ptz/PtzOutputs.h"
#include <algorithm>
#include <charconv>
#include <cstdio>
#include <string_view>

namespace pbl6::bench {
class PanPermit final : public MotionPermit {
    friend class PanConsole;
    bool enabled_ = false;
public:
    bool allows(Actuator a) const override { return enabled_ && a == Actuator::Pan; }
};

class PanConsole {
    enum class State { Locked, Idle, Armed, Ramping, Settling, Holding, Fault, Estop };
    State state_ = State::Locked;
    PanPermit& permit_;
    ServoDriver& driver_;
    const LimitSwitch& lower_;
    const LimitSwitch& upper_;
    void (*emit_)(std::string_view);
    const char* reason_ = "BOOT";
    uint32_t releasedAt_ = 0, armedAt_ = 0, lastCommand_ = 0, lastPulse_ = 0, lastByte_ = 0;
    uint32_t pulse_ = 0, target_ = 0;
    bool released_ = false, stable_ = false, discard_ = false;
    char line_[24]{};
    size_t size_ = 0;

    bool active() const { return state_ >= State::Armed && state_ <= State::Holding; }
    void report(const char* event) const {
        constexpr const char* states[]{"LOCKED","IDLE","ARMED","RAMPING","SETTLING","HOLDING","FAULT","ESTOP"};
        char msg[192];
        int n = std::snprintf(msg, sizeof msg,
            "PAN_V%u event=%s state=%s reason=%s pin=%d released=%d pwm=%d us=%u target=%u verified=0",
            pan::version, event, states[unsigned(state_)], reason_, board::servo[0], stable_,
            permit_.enabled_, unsigned(pulse_), unsigned(target_));
        if (n > 0 && size_t(n) < sizeof msg) emit_({msg, size_t(n)});
    }
    void stop(State next, const char* reason) {
        permit_.enabled_ = false;
        pulse_ = target_ = 0;
        if (!driver_.initializeSafe()) {
            next = State::Fault;
            reason = "IO";
        }
        state_ = next;
        reason_ = reason;
        report("STOP");
    }
    void reject(const char* reason) {
        if (active()) return stop(State::Fault, reason);
        emit_(reason);
    }
    void command(std::string_view cmd, uint32_t now) {
        if (cmd == "STATUS") return report("STATUS");
        if (cmd == "ESTOP") return stop(State::Estop, "ESTOP");
        if (cmd == "STOP") {
            if (active()) return stop(State::Idle, "STOPPED");
            return report("STOP");
        }
        if (cmd == "ARM PAN") {
            if (state_ != State::Idle || !stable_) return reject("ERR INTERLOCK");
            state_ = State::Armed;
            armedAt_ = lastCommand_ = now;
            reason_ = "NONE";
            return report("ARM");
        }
        if (cmd.substr(0, 4) != "PAN ") return reject("ERR COMMAND");
        if (state_ != State::Armed && state_ != State::Holding) return reject("ERR STATE");
        cmd.remove_prefix(4);
        uint32_t requested = 0;
        auto parsed = std::from_chars(cmd.data(), cmd.data() + cmd.size(), requested);
        if (parsed.ec != std::errc{} || parsed.ptr != cmd.data() + cmd.size() ||
            requested < pan::range.minUs || requested > pan::range.maxUs) return reject("ERR RANGE");
        if (!pulse_ && requested != pan::range.parkUs) return reject("ERR CENTER_FIRST");
        if (pulse_ && std::max(pulse_, requested) - std::min(pulse_, requested) > pan::maxDeltaUs)
            return reject("ERR DELTA");
        lastCommand_ = lastPulse_ = now;
        target_ = requested;
        state_ = State::Ramping;
        report("ACCEPTED");
    }
public:
    PanConsole(PanPermit& permit, ServoDriver& servo, const LimitSwitch& lower, const LimitSwitch& upper,
               void (*emit)(std::string_view))
        : permit_(permit), driver_(servo), lower_(lower), upper_(upper), emit_(emit) {}
    void begin(bool ready) {
        released_ = stable_ = discard_ = false;
        size_ = 0;
        stop(ready ? State::Idle : State::Locked, ready ? "NONE" : "BOOT_UNSAFE");
    }
    void tick(uint32_t now) {
        // Both channels were measured released LOW. Any HIGH inhibits immediately.
        const bool clear = !lower_.rawLevel() && !upper_.rawLevel();
        if (clear && !released_) releasedAt_ = now;
        released_ = clear;
        stable_ = clear && now - releasedAt_ >= pan::releasedUs;
        if (size_ && now - lastByte_ >= pan::inputUs) {
            size_ = 0;
            discard_ = true;
            reject("ERR PARTIAL");
        }
        if (!active()) return;
        if (!stable_) return stop(State::Fault, "LIMIT");
        if (now - lastCommand_ >= pan::idleUs || now - armedAt_ >= pan::sessionUs)
            return stop(State::Fault, "TIMEOUT");
        if (state_ == State::Ramping && now - lastPulse_ >= pan::frameUs) {
            const auto next = !pulse_ ? pan::range.parkUs : pulse_ < target_
                ? std::min(target_, pulse_ + pan::incrementUs) : std::max(target_, pulse_ - pan::incrementUs);
            permit_.enabled_ = true;
            if (!driver_.setPulse(false, pan::range, next, pan::hz)) return stop(State::Fault, "PWM");
            pulse_ = next;
            lastPulse_ = now;
            if (pulse_ == target_) state_ = State::Settling;
        }
        if (state_ == State::Settling && now - lastPulse_ >= pan::settleUs) {
            state_ = State::Holding;
            report("DONE");
        }
    }
    void feed(char byte, uint32_t now) {
        if (byte == '!') {
            size_ = 0;
            discard_ = true;
            return stop(State::Estop, "ESTOP");
        }
        if (byte == '\r' || byte == '\n') {
            const auto n = size_;
            size_ = 0;
            const bool valid = !discard_ && n;
            discard_ = false;
            if (valid) command({line_, n}, now);
        } else if (!discard_) {
            if (byte < ' ' || byte > '~' || size_ == sizeof line_) {
                discard_ = true;
                size_ = 0;
                return reject("ERR LINE");
            }
            line_[size_++] = byte;
            lastByte_ = now;
        }
    }
};
}
