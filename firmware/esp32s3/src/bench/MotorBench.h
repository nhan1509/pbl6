#pragma once
#include "hal/MotorDriver.h"

namespace pbl6::bench {
class MotorBench;

class BenchPermit final : public MotionPermit {
public:
    bool allows(Actuator actuator) const override {
        return actuator == Actuator::Drive && drive_;
    }

private:
    friend class MotorBench;
    bool drive_ = false;
};

enum class Wheel { Left, Right };
enum class MotorState { Locked, Armed, Running, Fault };
enum class MotorResult { Ok, Locked, Busy, Invalid, HardwareFault };
enum class MotorTimeout { None, ArmExpired, RunExpired, StopFailed };

class MotorBench {
public:
    MotorBench(MotorCommandArbiter& arbiter, BenchPermit& permit) : arbiter_(arbiter), permit_(permit) {}
    void configure(bool safeBoot);
    MotorResult arm(uint32_t now);
    MotorResult start(uint32_t now, Wheel wheel, int signedDuty, uint32_t durationMs);
    MotorTimeout tick(uint32_t now);
    bool stop();
    MotorState state() const { return state_; }

private:
    MotorCommandArbiter& arbiter_;
    BenchPermit& permit_;
    MotorState state_ = MotorState::Locked;
    bool ready_ = false;
    uint32_t since_ = 0, duration_ = 0;
};
}
