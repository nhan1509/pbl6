#include "bench/MotorBench.h"
#include "bench/BenchConfig.h"

namespace pbl6::bench {
void MotorBench::configure(bool safeBoot) {
    ready_ = safeBoot;
    stop();
}

MotorResult MotorBench::arm(uint32_t now) {
    if (!ready_) return MotorResult::HardwareFault;
    if (state_ != MotorState::Locked) return MotorResult::Busy;
    state_ = MotorState::Armed;
    since_ = now;
    return MotorResult::Ok;
}

MotorResult MotorBench::start(uint32_t now, Wheel wheel, int signedDuty, uint32_t durationMs) {
    tick(now);
    if (!ready_) return MotorResult::HardwareFault;
    if (state_ == MotorState::Running) return MotorResult::Busy;
    if (state_ != MotorState::Armed) return MotorResult::Locked;

    const int cap = static_cast<int>(motorConfig.maxDuty);
    if ((wheel != Wheel::Left && wheel != Wheel::Right) || signedDuty == 0 ||
        signedDuty < -cap || signedDuty > cap || durationMs == 0 || durationMs > maxRunMs) {
        stop();
        return MotorResult::Invalid;
    }

    duration_ = durationMs;
    since_ = now;
    state_ = MotorState::Running;
    permit_.drive_ = true;
    const auto duty = static_cast<int16_t>(signedDuty);
    if (arbiter_.request(motorConfig, wheel == Wheel::Left ? duty : 0,
                         wheel == Wheel::Right ? duty : 0)) return MotorResult::Ok;
    ready_ = false;
    stop();
    return MotorResult::HardwareFault;
}

MotorTimeout MotorBench::tick(uint32_t now) {
    const bool expired = state_ == MotorState::Armed && now - since_ >= armWindowMs;
    const bool done = state_ == MotorState::Running && now - since_ >= duration_;
    if (!expired && !done) return MotorTimeout::None;
    if (!stop()) return MotorTimeout::StopFailed;
    return expired ? MotorTimeout::ArmExpired : MotorTimeout::RunExpired;
}

bool MotorBench::stop() {
    permit_.drive_ = false;
    const bool stopped = arbiter_.stop();
    ready_ &= stopped;
    state_ = ready_ ? MotorState::Locked : MotorState::Fault;
    return stopped;
}
}
