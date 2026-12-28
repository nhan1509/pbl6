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
#ifdef PBL6_PAN_TILT_ONLY
        if (a == Actuator::Z) return false;
#else
        if (a == Actuator::Tilt) return false;
#endif
        return a == Actuator::Drive ? drive_.allows(a) && !enabled_ : enabled_ && !drive_.allows(Actuator::Drive);
    }
};

enum class Op { Home, Pan, Tilt, Z, Preset, Status, Stop, Estop, Clear, Pair, Steps, Cycle, Arm, Hold };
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
    bool parked_ = false;
    bool held_ = false;
    uint32_t started_ = 0, settled_ = 0, contact_ = 0;
    int releaseFrom_ = 0;
    const char* fault_ = nullptr;

    void halt(const char* reason, bool emergency = false) {
        if (machine_.latched() && !emergency) return;
        const bool atPark = state() == State::POSITION_REACHED && z.homed && z.position == 0 &&
            pan.known && pan.commanded == cfg_.pan.neutral;
        parked_ = !reason && !emergency && (parked_ || atPark);
        permit_.enabled_ = false;
        held_ = false;
        armed_ = stepping_ = false;
        travel.direction = 0;
        const bool servoSafe = servo_.initializeSafe();
        const bool safe = stepper_.initializeSafe() && servoSafe;
        pan.reset();
#ifdef PBL6_PAN_TILT_ONLY
        tilt.reset();
#endif
        z.homed = false;
        fault_ = safe ? reason : "OUTPUT_IO";
        home.state = fault_ ? Home::FAULT : Home::UNHOMED;
        machine_.apply(emergency ? State::ESTOP : (fault_ ? State::FAULT : State::UNHOMED));
    }
    void move(uint32_t now) {
#ifdef PBL6_PAN_TILT_ONLY
        if (!pan.tick(now, cfg_) || !tilt.tick(now, cfg_)) return halt("SERVO_IO");
        if (!pan.moving && !tilt.moving) {
            machine_.apply(State::SETTLING);
            settled_ = now;
        }
#else
        if (stepping_) {
            if (auto reason = travel.tick(now, limits, z, cfg_)) return halt(reason);
            if (travel.direction) return;
        } else if (!limits.stable) {
            z.restartRamp(now);
        } else if (z.homed && z.position != z.target) {
            const int dir = z.target > z.position ? 1 : -1;
            if ((dir < 0 && limits.low) || (dir > 0 && limits.high)) return halt("LIMIT_OR_OPEN");
            if ((limits.low && releaseFrom_ != 0) ||
                (limits.high && releaseFrom_ != z.steps(cfg_.travelMm))) return halt("LIMIT_OR_OPEN");
            if ((limits.low || limits.high) && std::abs(z.position - releaseFrom_) >= z.backoff())
                return halt("STUCK_OR_OPEN");
            int available = std::abs(z.target - z.position);
            if (limits.low || limits.high)
                available = std::min(available, z.backoff() - std::abs(z.position - releaseFrom_));
            if (z.advance(now, dir, cfg_.speed, available) < 0) return halt("Z_IO");
        }
        if (!pan.tick(now, cfg_)) return halt("SERVO_IO");
        if (inputsStable() && !pan.moving && z.position == z.target) {
            machine_.apply(State::SETTLING);
            settled_ = now;
        }
#endif
    }
public:
    ServoController pan;
#ifdef PBL6_PAN_TILT_ONLY
    ServoController tilt;
#endif
    ZAxisController z;
    LimitSwitchManager limits;
    HomingManager home;
    StepTravel travel;

    PTZController(const Settings& cfg, OutputPermit& permit, ServoDriver& servos, StepperDriver& stepper)
        : cfg_(cfg), permit_(permit), servo_(servos), stepper_(stepper),
          pan(servos, cfg.pan, false),
#ifdef PBL6_PAN_TILT_ONLY
          tilt(servos, cfg.tilt, true),
#endif
          z(stepper, cfg) {}
    void begin(bool bootSafe) {
#ifdef PBL6_PAN_TILT_ONLY
        initialized_ = bootSafe && cfg_.version == 1 && !cfg_.unloaded &&
            cfg_.wiringVerified && cfg_.powerVerified && cfg_.calibrated &&
            cfg_.mechanicallySafeOnRelease && cfg_.pwmHz && cfg_.pan.valid(cfg_.pwmHz) &&
            cfg_.tilt.valid(cfg_.pwmHz) && cfg_.servoPeriodUs && cfg_.settleUs &&
            cfg_.moveTimeoutUs > cfg_.settleUs && cfg_.linkTimeoutUs;
#else
        initialized_ = bootSafe && (cfg_.valid() || cfg_.manualValid());
#endif
        if (!initialized_) halt("LOCKED");
        else halt(nullptr);
        parked_ = initialized_;
    }
    State state() const { return machine_.state(); }
    bool inputsStable() const {
#ifdef PBL6_PAN_TILT_ONLY
        return initialized_;
#else
        return limits.stable;
#endif
    }
    bool poseWithinLimits() const {
#ifdef PBL6_PAN_TILT_ONLY
        return pan.known && tilt.known && pan.accepts(pan.commanded) && tilt.accepts(tilt.commanded);
#else
        return (limits.low == (z.position == 0) && limits.high == (z.position == z.steps(cfg_.travelMm)));
#endif
    }
    bool busy() const { return machine_.busy(); }
    bool armed() const { return armed_; }
    bool requiresLink() const { return armed_ || permit_.enabled_; }
    bool driveAllowed() const {
#ifdef PBL6_PTZ_HOLD
        return initialized_ && held_ && !requiresLink() && !fault_ && captureReady() && poseWithinLimits();
#else
        return initialized_ && parked_ && !requiresLink() && !fault_ && limits.stable && limits.low && !limits.high;
#endif
    }
    bool held() const { return held_; }
    bool unloaded() const { return cfg_.unloaded; }
    bool metric() const { return z.homed; }
    const char* fault() const { return fault_; }
    bool captureReady() const {
#ifdef PBL6_PAN_TILT_ONLY
        return initialized_ && !fault_ && state() == State::POSITION_REACHED && poseWithinLimits();
#else
        return !cfg_.unloaded && state() == State::POSITION_REACHED && metric() &&
            pan.known && inputsStable();
#endif
    }
    void disconnect() {
        if (requiresLink() || held_) halt("LINK_LOST");
    }
    void emergency() { halt("ESTOP", true); }
    void sample(uint32_t now, bool lower, bool upper) {
        if (!initialized_) return;
#ifdef PBL6_PAN_TILT_ONLY
        (void)lower;
        (void)upper;
#else
        limits.sample(now, cfg_, lower, upper);
        if (limits.low && limits.high) halt("CONTRADICTORY");
        if (held_ && limits.stable && ((limits.low != (z.position == 0)) ||
            (limits.high != (z.position == z.steps(cfg_.travelMm))))) halt("LIMIT_OR_OPEN");
#endif
        if (requiresLink() && now - contact_ >= cfg_.linkTimeoutUs) halt("LINK_LOST");
    }
    const char* request(Command cmd, uint32_t now) {
#ifdef PBL6_PAN_TILT_ONLY
        if (cmd.op != Op::Status && cmd.op != Op::Stop && cmd.op != Op::Estop &&
            cmd.op != Op::Clear && cmd.op != Op::Hold && cmd.op != Op::Pan &&
            cmd.op != Op::Tilt && cmd.op != Op::Pair) return "MODE";
#else
        if (cmd.op == Op::Tilt || cmd.op == Op::Pair) return "TILT_DISABLED";
#endif
        if (cmd.op == Op::Estop) emergency();
        else if (cmd.op == Op::Stop) halt(nullptr);
        else if (cmd.op == Op::Clear) {
            if (!initialized_ || !machine_.latched() || !inputsStable() || (limits.high || limits.low))
                return "UNSAFE";
            haltAfterInspection();
            if (fault_) return fault_;
        } else if (cmd.op == Op::Arm) {
            if (!initialized_ || !cfg_.unloaded || machine_.latched() || busy() || !limits.stable)
                return "UNSAFE";
            armed_ = true;
        } else if (cmd.op == Op::Hold) {
#ifdef PBL6_PTZ_HOLD
            if (!captureReady() || fault_ || busy() || !poseWithinLimits()) return "UNSAFE";
            // Static output remains latched; neither servo updates nor Z steps are permitted.
            permit_.enabled_ = false;
            held_ = true;
#else
            return "MODE";
#endif
        } else if (cmd.op != Op::Status) {
            if (!initialized_ || machine_.latched()) return "LOCKED";
            if (busy()) return "BUSY";
            if (!inputsStable()) return "UNSTABLE";
#ifdef PBL6_PAN_TILT_ONLY
            const bool movePan = cmd.op == Op::Pan || cmd.op == Op::Pair;
            const bool moveTilt = cmd.op == Op::Tilt || cmd.op == Op::Pair;
            if (cmd.op != Op::Pair && (!pan.known || !tilt.known)) return "PAIR_REQUIRED";
            if ((movePan && !pan.accepts(cmd.pan)) || (moveTilt && !tilt.accepts(cmd.tilt)))
                return "RANGE";
            if (!machine_.startUnreferenced() && !machine_.apply(State::MOVING)) return "STATE";
            if (movePan) pan.start(cmd.pan, now);
            if (moveTilt) tilt.start(cmd.tilt, now);
#else
            if (cfg_.unloaded && !armed_) return "NOT_ARMED";
            if (cmd.op == Op::Steps || cmd.op == Op::Cycle) {
                if (!cfg_.unloaded) return "MODE";
                const int cap = cmd.op == Op::Steps ? z.steps(cfg_.travelMm) : int(cfg_.stepBudget);
                if (!cmd.steps || cmd.steps > cap || cmd.steps < -cap)
                    return "RANGE";
                if (z.homed && cmd.op == Op::Steps &&
                    (cmd.steps < -z.position || cmd.steps > z.steps(cfg_.travelMm) - z.position))
                    return "RANGE";
                if ((cmd.steps < 0 && limits.low) || (cmd.steps > 0 && limits.high)) return "LIMIT";
                if (!machine_.startUnreferenced() && !machine_.apply(State::MOVING)) return "STATE";
                if (!z.homed) home.state = Home::UNHOMED;
                travel.start(cmd.steps, cmd.op == Op::Cycle, limits, z, now);
                stepping_ = true;
            } else if (cmd.op == Op::Home) {
                if (limits.high) return "MAX_OR_OPEN";
                if (!machine_.apply(State::HOMING)) return "STATE";
                home.begin(z, now);
            } else {
                const bool p = cmd.op == Op::Pan || cmd.op == Op::Preset;
                const bool lift = cmd.op == Op::Z || cmd.op == Op::Preset;
                if (!p && !lift) return "INVALID";
                if ((lift || !cfg_.unloaded) && !z.homed) return "UNHOMED";
                const double mm = cmd.mm + (lift && cmd.relative ? z.mm(z.position) : 0);
                if ((p && !pan.accepts(cmd.pan)) ||
                    (lift && !(mm >= 0 && mm <= cfg_.travelMm))) return "RANGE";
                const int target = lift ? z.steps(mm) : z.position;
                if (lift && (target < 0 || target > z.steps(cfg_.travelMm))) return "RANGE";
                if ((limits.low && target < z.position) || (limits.high && target > z.position))
                    return "LIMIT";
                if (!(cfg_.unloaded && machine_.startUnreferenced()) && !machine_.apply(State::MOVING))
                    return "STATE";
                if (p) pan.start(cmd.pan, now);
                z.target = target;
                releaseFrom_ = z.position;
                z.restartRamp(now);
            }
#endif
            permit_.enabled_ = true;
            held_ = false;
            parked_ = false;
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
#ifndef PBL6_PAN_TILT_ONLY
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
#endif
        if (state() == State::SETTLING && now - settled_ >= cfg_.settleUs) {
            stepping_ = false;
            machine_.apply(State::POSITION_REACHED);
        }
    }
private:
    void haltAfterInspection() {
        machine_.apply(State::UNHOMED);
        halt(nullptr);
    }
};
}
