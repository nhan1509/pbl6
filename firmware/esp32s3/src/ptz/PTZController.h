#pragma once
#include "ptz/PTZStateMachine.h"
#include "ptz/Axes.h"
#include "ptz/StepTravel.h"

namespace pbl6::ptz::hw {
// Vehicle authorization remains exclusively owned by DriveController.
class OutputPermit final : public MotionPermit {
    const MotionPermit& drive_;
    bool enabled_ = false;
    friend class PTZController;
public:
    explicit OutputPermit(const MotionPermit& drive) : drive_(drive) {}
    bool allows(Actuator a) const override {
        return a == Actuator::Drive ? drive_.allows(a) : enabled_;
    }
};

enum class Op { Home, Pan, Tilt, Z, Preset, Status, Stop, Estop, Clear, Pair, Steps, Cycle, Arm };
struct Command {
    Op op = Op::Status;
    double pan = 0, tilt = 0, mm = 0;
    bool relative = false;
    int steps = 0;
};

class PTZController {
    const Settings& cfg_;
    OutputPermit& permit_;
    ServoDriver& servo_;
    StepperDriver& stepper_;
    PTZStateMachine machine_;
    bool initialized_ = false;
    bool armed_ = false;
    bool stepping_ = false;
    uint32_t started_ = 0, settled_ = 0, contact_ = 0;
    int releaseFrom_ = 0;
    const char* fault_ = nullptr;

    void halt(const char* reason, bool emergency = false) {
        if (machine_.latched() && !emergency) return;
        permit_.enabled_ = false;
        armed_ = stepping_ = false;
        travel.direction = 0;
        const bool servoSafe = servo_.initializeSafe();
        const bool safe = stepper_.initializeSafe() && servoSafe;
        pan.reset();
        tilt.reset();
        z.homed = false;
        fault_ = safe ? reason : "OUTPUT_IO";
        home.state = fault_ ? Home::FAULT : Home::UNHOMED;
        machine_.apply(emergency ? State::ESTOP : (fault_ ? State::FAULT : State::UNHOMED));
    }
    void move(uint32_t now) {
        if (stepping_) {
            if (auto reason = travel.tick(now, limits, z, cfg_)) return halt(reason);
            if (travel.direction) return;
        }
        if (z.homed && limits.stable && z.position != z.target) {
            const int dir = z.target > z.position ? 1 : -1;
            if ((dir < 0 && limits.low) || (dir > 0 && limits.high)) return halt("LIMIT_OR_OPEN");
            if ((limits.low && releaseFrom_ != 0) ||
                (limits.high && releaseFrom_ != z.steps(cfg_.travelMm))) return halt("LIMIT_OR_OPEN");
            if ((limits.low || limits.high) && std::abs(z.position - releaseFrom_) >= z.backoff())
                return halt("STUCK_OR_OPEN");
            if (z.advance(now, dir, cfg_.speed, std::abs(z.target - z.position)) < 0) return halt("Z_IO");
        }
        if (!pan.tick(now, cfg_) || !tilt.tick(now, cfg_)) return halt("SERVO_IO");
        if (limits.stable && !pan.moving && !tilt.moving && z.position == z.target) {
            machine_.apply(State::SETTLING);
            settled_ = now;
        }
    }
public:
    ServoController pan, tilt;
    ZAxisController z;
    LimitSwitchManager limits;
    HomingManager home;
    StepTravel travel;

    PTZController(const Settings& cfg, OutputPermit& permit, ServoDriver& servos, StepperDriver& stepper)
        : cfg_(cfg), permit_(permit), servo_(servos), stepper_(stepper),
          pan(servos, cfg.pan, false), tilt(servos, cfg.tilt, true), z(stepper, cfg) {}
    void begin(bool bootSafe) {
        initialized_ = bootSafe && (cfg_.valid() || cfg_.manualValid());
        if (!initialized_) halt("LOCKED");
        else halt(nullptr);
    }
    State state() const { return machine_.state(); }
    bool busy() const { return machine_.busy(); }
    bool armed() const { return armed_; }
    bool requiresLink() const { return armed_ || permit_.enabled_; }
    bool unloaded() const { return cfg_.unloaded; }
    bool metric() const { return z.homed; }
    const char* fault() const { return fault_; }
    bool captureReady() const {
        return !cfg_.unloaded && state() == State::POSITION_REACHED && metric() && pan.known && tilt.known && limits.stable;
    }
    void disconnect() {
        if (requiresLink()) halt("LINK_LOST");
    }
    void emergency() { halt("ESTOP", true); }
    void sample(uint32_t now, bool lower, bool upper) {
        if (!initialized_) return;
        limits.sample(now, cfg_, lower, upper);
        if (limits.low && limits.high) halt("CONTRADICTORY");
        if (requiresLink() && now - contact_ >= cfg_.linkTimeoutUs) halt("LINK_LOST");
    }
    const char* request(Command cmd, uint32_t now) {
        if (cmd.op == Op::Estop) emergency();
        else if (cmd.op == Op::Stop) halt(nullptr);
        else if (cmd.op == Op::Clear) {
            if (!initialized_ || !machine_.latched() || !limits.stable || limits.high || limits.low)
                return "UNSAFE";
            haltAfterInspection();
            if (fault_) return fault_;
        } else if (cmd.op == Op::Arm) {
            if (!initialized_ || !cfg_.unloaded || machine_.latched() || busy() || !limits.stable)
                return "UNSAFE";
            armed_ = true;
        } else if (cmd.op != Op::Status) {
            if (!initialized_ || machine_.latched()) return "LOCKED";
            if (busy()) return "BUSY";
            if (!limits.stable) return "UNSTABLE";
            if (cfg_.unloaded && !armed_) return "NOT_ARMED";
            if (cmd.op == Op::Steps || cmd.op == Op::Cycle) {
                if (!cfg_.unloaded) return "MODE";
                const int cap = cmd.op == Op::Steps ? z.steps(cfg_.travelMm) : int(cfg_.stepBudget);
                if (!cmd.steps || cmd.steps > cap || cmd.steps < -cap)
                    return "RANGE";
                if ((cmd.steps < 0 && limits.low) || (cmd.steps > 0 && limits.high)) return "LIMIT";
                if (!machine_.startUnreferenced() && !machine_.apply(State::MOVING)) return "STATE";
                home.state = Home::UNHOMED;
                travel.start(cmd.steps, cmd.op == Op::Cycle, limits, z, now);
                stepping_ = true;
            } else if (cmd.op == Op::Home) {
                if (limits.high) return "MAX_OR_OPEN";
                if (!machine_.apply(State::HOMING)) return "STATE";
                home.begin(z, now);
            } else {
                const bool p = cmd.op == Op::Pan || cmd.op == Op::Preset || cmd.op == Op::Pair;
                const bool t = cmd.op == Op::Tilt || cmd.op == Op::Preset || cmd.op == Op::Pair;
                const bool lift = cmd.op == Op::Z || cmd.op == Op::Preset;
                if (!p && !t && !lift) return "INVALID";
                if ((lift || !cfg_.unloaded) && !z.homed) return "UNHOMED";
                const double mm = cmd.mm + (lift && cmd.relative ? z.mm(z.position) : 0);
                if ((p && !pan.accepts(cmd.pan)) || (t && !tilt.accepts(cmd.tilt)) ||
                    (lift && !(mm >= 0 && mm <= cfg_.travelMm))) return "RANGE";
                const int target = lift ? z.steps(mm) : z.position;
                if (lift && z.mm(target) > cfg_.travelMm) return "RANGE";
                if ((limits.low && target < z.position) || (limits.high && target > z.position))
                    return "LIMIT";
                if (!(cfg_.unloaded && machine_.startUnreferenced()) && !machine_.apply(State::MOVING))
                    return "STATE";
                if (p) pan.start(cmd.pan, now);
                if (t) tilt.start(cmd.tilt, now);
                z.target = target;
                releaseFrom_ = z.position;
                z.restartRamp(now);
            }
            permit_.enabled_ = true;
            started_ = now;
        }
        contact_ = now;
        return nullptr;
    }
    void tick(uint32_t now) {
        if (requiresLink() && now - contact_ >= cfg_.linkTimeoutUs) return halt("LINK_LOST");
        if (!permit_.enabled_) return;
        if (state() == State::HOMING) {
            if (now - started_ >= cfg_.homeTimeoutUs) return halt("HOME_TIMEOUT");
            if (auto e = home.tick(now, cfg_, limits, z)) return halt(e);
            if (z.homed) machine_.apply(State::READY);
            return;
        }
        if (busy() && now - started_ >= cfg_.moveTimeoutUs) return halt("MOVE_TIMEOUT");
        if (state() == State::MOVING) return move(now);
        if (!limits.stable) {
            settled_ = now;
            return;
        }
        if (cfg_.unloaded && !z.homed) {
            if (state() == State::SETTLING && now - settled_ >= cfg_.settleUs) {
                if (stepping_ && !stepper_.initializeSafe()) return halt("Z_IO");
                stepping_ = false;
                machine_.apply(State::UNHOMED);
            }
            return;
        }
        if ((limits.low && z.position != 0) || (limits.high && z.position != z.steps(cfg_.travelMm)))
            return halt("LIMIT_OR_OPEN");
        if (!limits.low && z.position == 0) return halt("REFERENCE_LOST");
        if (state() == State::SETTLING && now - settled_ >= cfg_.settleUs)
            machine_.apply(State::POSITION_REACHED);
    }
private:
    void haltAfterInspection() {
        machine_.apply(State::UNHOMED);
        halt(nullptr);
    }
};
}
