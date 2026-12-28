#include "control/DriveController.h"
#include "config/RecoveryConfig.h"
#include <algorithm>
#include <cmath>

namespace pbl6::drive {
namespace {
constexpr uint32_t comparisonDurationUs = 1000000;
}

bool DriveController::active() const {
    return report_.state == DriveState::Running || report_.state == DriveState::BenchTest;
}

float DriveController::scale(unsigned wheel) const {
    const float ppr = config_.wheels[wheel].effectivePulsesPerWheelTurn;
    return ppr >= 1 ? 3.14159265f * config_.wheelDiameter / ppr : 0;
}

bool DriveController::calibrated() const {
    return config_.calibrationVerified && config_.maxSpeedMps > 0 &&
           std::isfinite(config_.maxSpeedMps) && config_.accelMps2 > 0 &&
           std::isfinite(config_.accelMps2) && config_.wheelBaseM > 0 &&
           std::isfinite(config_.wheelBaseM) && config_.wheelDiameter > 0 &&
           std::isfinite(config_.wheelDiameter) &&
           config_.maxSpeedMps <= config_.wheels[0].forward.back().speed &&
           config_.maxSpeedMps <= config_.wheels[1].forward.back().speed &&
           (!(config_.allowReverse || config_.allowSpin) ||
            (config_.maxSpeedMps <= config_.wheels[0].reverse.back().speed &&
             config_.maxSpeedMps <= config_.wheels[1].reverse.back().speed)) &&
           validCalibration(config_.wheels[0], config_.pwm.maxDuty, config_.allowReverse || config_.allowSpin) &&
           validCalibration(config_.wheels[1], config_.pwm.maxDuty, config_.allowReverse || config_.allowSpin);
}

void DriveController::finish(DriveState state, Fault fault) {
    permit_.enabled_ = report_.permit = false;
    const bool disabled = arbiter_.stop();
    report_.state = disabled ? state : DriveState::Fault;
    report_.fault = disabled ? fault : Fault::MotorIo;
    for (unsigned i = 0; i < report_.wheel.size(); ++i) {
        auto& wheel = report_.wheel[i];
        wheel.target = wheel.ramped = wheel.error = 0;
        wheel.pwm = 0;
        wheel.directionInferred = false;
        pi_[i].reset();
        stall_[i].reset();
    }
    openDuty_ = {};
    startupDuty_ = {};
    directPwm_ = false;
    pivotActive_ = false;
    recoveryOwner_ = false;
    pwmWatchActive_ = {};
    startupUs_ = 0;
    benchPwm_ = config_.pwm;
}

void DriveController::begin(bool safe, uint32_t now) {
    safeBoot_ = safe && config_.intervalUs && config_.intervalUs < config_.maxLoopGapUs &&
                config_.pwm.hz && config_.pwm.bits >= 1 && config_.pwm.bits <= 12 &&
                config_.pwm.maxDuty && config_.pwm.maxDuty < (1U << config_.pwm.bits) &&
                config_.pwm.deadTimeUs &&
                config_.speed.countWindowUs && config_.speed.zeroTimeoutUs &&
                std::isfinite(config_.speed.filterSeconds) && config_.speed.filterSeconds > 0 &&
                config_.openLeaseUs && config_.speedLeaseUs && config_.armWindowUs &&
                config_.stallStartupUs && config_.stallStartupUs <= config_.stallLimitUs;
    lastTick_ = lastCountChange_ = now;
    finish(safeBoot_ ? DriveState::IdleLocked : DriveState::Fault,
           safeBoot_ ? Fault::None : Fault::BootUnsafe);
}

Request DriveController::arm(uint32_t now) {
    tick(now);
    if (!safeBoot_ || !encoderOk_ || report_.state == DriveState::Fault) return Request::Locked;
    if (report_.state != DriveState::IdleLocked && report_.state != DriveState::Stopped) return Request::Busy;
    report_.state = DriveState::Armed;
    since_ = now;
    pivotUsed_ = pivotActive_ = false;
    turnUsed_ = false;
    pivotSide_ = 0;
    return Request::Ok;
}

Request DriveController::openLoop(uint32_t now, unsigned wheel, int duty, uint32_t leaseUs) {
    return startOpenLoop(now, wheel, duty, leaseUs, config_.pwm);
}

Request DriveController::startOpenLoop(uint32_t now, unsigned wheel, int duty, uint32_t leaseUs,
                                      DrivePwmConfig pwm) {
    tick(now);
    if (report_.state != DriveState::Armed) return Request::Locked;
    if (wheel >= 2 || !duty || duty > pwm.maxDuty || duty < -static_cast<int>(pwm.maxDuty) ||
        pwm.maxDuty >= (1U << pwm.bits) ||
        !leaseUs || leaseUs > config_.openLeaseUs) return Request::Invalid;
    openDuty_[wheel] = duty;
    benchPwm_ = pwm;
    since_ = now;
    leaseUs_ = leaseUs;
    report_.state = DriveState::BenchTest;
    return Request::Ok;
}

Request DriveController::openProfile(uint32_t now, unsigned wheel, int direction) {
    const auto& profile = config_.benchProfile;
    if ((direction != -1 && direction != 1) || !profile.holdDuty ||
        profile.holdDuty > profile.startDuty || profile.startDuty > config_.pwm.maxDuty ||
        profile.startupUs < config_.intervalUs || profile.startupUs >= profile.durationUs)
        return Request::Invalid;
    const auto result = openLoop(now, wheel, direction * profile.holdDuty, profile.durationUs);
    if (result == Request::Ok) {
        startupDuty_[wheel] = direction * profile.startDuty;
        startupUs_ = profile.startupUs;
    }
    return result;
}

Request DriveController::compareFrequency(uint32_t now, unsigned wheel, int direction, uint32_t hz) {
    if ((direction != -1 && direction != 1) || !config_.comparisonHz ||
        (hz != config_.pwm.hz && hz != config_.comparisonHz)) return Request::Invalid;
    auto pwm = config_.pwm;
    pwm.hz = hz;
    return startOpenLoop(now, wheel, direction * config_.benchProfile.startDuty, comparisonDurationUs, pwm);
}

Request DriveController::compareDuty(uint32_t now, unsigned wheel, int direction, uint32_t duty) {
    if ((direction != -1 && direction != 1) || !config_.comparisonHz ||
        config_.comparisonDuty <= config_.pwm.maxDuty ||
        (duty != config_.benchProfile.startDuty && duty != config_.comparisonDuty))
        return Request::Invalid;
    auto pwm = config_.pwm;
    pwm.hz = config_.comparisonHz;
    pwm.maxDuty = config_.comparisonDuty;
    return startOpenLoop(now, wheel, direction * static_cast<int>(duty), comparisonDurationUs, pwm);
}

Request DriveController::autonomousPwm(uint32_t now, const std::array<int, 2>& duty, uint32_t leaseUs) {
    tick(now);
    if (recoveryOwner_) return Request::Busy;
    if (report_.state != DriveState::Armed &&
        !(report_.state == DriveState::Running && directPwm_)) return Request::Locked;
    if (!leaseUs || leaseUs > 300000 || duty[0] > config_.pwm.maxDuty ||
        duty[1] > config_.pwm.maxDuty) return Request::Invalid;
    if (duty[0] < 0 || duty[1] < 0) {
        const int side = duty[0] < 0 ? -1 : 1;
        if (!config_.allowPivotPwm || std::min(duty[0], duty[1]) != -pivotReverseDuty ||
            std::max(duty[0], duty[1]) < recovery_config::minDuty || std::max(duty[0], duty[1]) > pivotForwardDuty ||
            leaseUs > pivotLeaseUs || (pivotUsed_ && (!pivotActive_ || side != pivotSide_)))
            return Request::Invalid;
        if (!pivotUsed_) {
            pivotStartedAt_ = now;
            pivotSide_ = side;
            pivotUsed_ = pivotActive_ = true;
        }
        const auto elapsed = now - pivotStartedAt_;
        if (elapsed >= pivotWindowUs || leaseUs > pivotWindowUs - elapsed) return Request::Invalid;
    } else {
        pivotActive_ = false;
    }
    if (!duty[0] && !duty[1] && (report_.permit || report_.wheel[0].pwm || report_.wheel[1].pwm)) {
        stop();
        return Request::Ok;
    }
    openDuty_ = duty;
    directPwm_ = true;
    leaseUs_ = leaseUs;
    since_ = now;
    report_.state = DriveState::Running;
    return Request::Ok;
}

bool DriveController::manualRequestAllowed(const std::array<int, 2>& duty, uint32_t leaseUs) const {
    const int low = std::min(duty[0], duty[1]), high = std::max(duty[0], duty[1]);
    const bool turn = turnReverseDuty() && low < 0 && high > 0;
    return leaseUs && leaseUs <= (turn ? turnLeaseUs : manualPwmLeaseUs) &&
           low >= -(turn ? turnReverseDuty() : manualReverseDuty) && high <= config_.pwm.maxDuty;
}

Request DriveController::manualPwm(uint32_t now, const std::array<int, 2>& duty, uint32_t leaseUs) {
    tick(now);
    if (!config_.allowManualPwm || recoveryOwner_ || pivotUsed_) return Request::Locked;
    if (report_.state != DriveState::Armed &&
        !(report_.state == DriveState::Running && directPwm_)) return Request::Locked;
    if (!manualRequestAllowed(duty, leaseUs)) return Request::Invalid;
    if (std::min(duty[0], duty[1]) < -manualReverseDuty || leaseUs > manualPwmLeaseUs) {
        if (!turnUsed_) {
            turnUsed_ = true;
            turnStartedAt_ = now;
        }
        const auto elapsed = now - turnStartedAt_;
        if (elapsed >= turnWindowUs || leaseUs > turnWindowUs - elapsed) return Request::Invalid;
    }
    if (!duty[0] && !duty[1]) {
        // A released manual control stops the bridge but keeps the explicit
        // operator ARM session available for the next fresh button press.
        if (!arbiter_.stop()) { finish(DriveState::Fault, Fault::MotorIo); return Request::Locked; }
        permit_.enabled_ = report_.permit = false;
        openDuty_ = {};
        directPwm_ = false;
        leaseUs_ = 0;
        since_ = now;
        report_.state = DriveState::Armed;
        for (auto& wheel : report_.wheel) wheel.pwm = 0;
        pwmWatchActive_ = {};
        return Request::Ok;
    }
    openDuty_ = duty;
    directPwm_ = true;
    since_ = now;
    leaseUs_ = leaseUs;
    report_.state = DriveState::Running;
    return Request::Ok;
}

Request DriveController::startRecovery(uint32_t now) {
    tick(now);
    if (!config_.allowPivotPwm || recoveryOwner_ || !recoveryEncoderOk() ||
        !report_.wheel[0].speed.valid || !report_.wheel[1].speed.valid ||
        report_.state != DriveState::Running || !directPwm_)
        return Request::Locked;
    finish(DriveState::Armed, Fault::None);
    if (report_.state != DriveState::Armed) return Request::Locked;
    recoveryOwner_ = directPwm_ = true;
    report_.state = DriveState::Running;
    since_ = now;
    leaseUs_ = recovery_config::driveLeaseUs;
    return Request::Ok;
}

Request DriveController::recoveryPwm(uint32_t now, const std::array<int, 2>& duty) {
    tick(now);
    if (!recoveryOwner_ || report_.state != DriveState::Running) return Request::Locked;
    for (const int value : duty)
        if (value != 0 && !((value >= recovery_config::minDuty && value <= recovery_config::maxDuty) ||
                            (value <= -recovery_config::minDuty && value >= -recovery_config::reverseDuty)))
            return Request::Invalid;
    if (!duty[0] && !duty[1]) {
        permit_.enabled_ = report_.permit = false;
        if (!arbiter_.stop()) { finish(DriveState::Fault, Fault::MotorIo); return Request::Locked; }
        for (auto& wheel : report_.wheel) wheel.pwm = 0;
        pwmWatchActive_ = {};
    }
    openDuty_ = duty;
    since_ = now;
    leaseUs_ = recovery_config::driveLeaseUs;
    return Request::Ok;
}

bool DriveController::completeRecovery(uint32_t now) {
    if (!recoveryOwner_) return false;
    finish(DriveState::Armed, Fault::None);
    since_ = now;
    return report_.state == DriveState::Armed;
}

Request DriveController::velocity(uint32_t now, uint32_t sequence, std::array<float, 2> target, uint32_t leaseUs) {
    tick(now);
    if (directPwm_ || (report_.state != DriveState::Armed && report_.state != DriveState::Running))
        return Request::Locked;
    if (!calibrated()) return Request::Uncalibrated;
    if (sequence <= lastSequence_) return Request::Stale;
    const auto left = target[0], right = target[1];
    const bool spin = (left < 0 && right > 0) || (left > 0 && right < 0);
    if (!std::isfinite(left) || !std::isfinite(right) ||
        (spin ? !config_.allowSpin : ((left < 0 || right < 0) && !config_.allowReverse)) ||
        !leaseUs || leaseUs > config_.speedLeaseUs) return Request::Invalid;
    const float factor = std::max({1.0f, std::abs(left) / config_.maxSpeedMps,
                                  std::abs(right) / config_.maxSpeedMps});
    for (unsigned i = 0; i < target.size(); ++i) report_.wheel[i].target = target[i] / factor;
    lastSequence_ = sequence;
    leaseUs_ = leaseUs;
    since_ = now;
    report_.state = DriveState::Running;
    return Request::Ok;
}

Request DriveController::body(uint32_t now, uint32_t sequence, float v, float omega, uint32_t leaseUs) {
    if (!std::isfinite(v) || !std::isfinite(omega)) return Request::Invalid;
    if (!calibrated()) return Request::Uncalibrated;
    return velocity(now, sequence, differential(v, omega, config_.wheelBaseM, config_.maxSpeedMps), leaseUs);
}

void DriveController::stop() {
    finish(report_.state == DriveState::Fault ? DriveState::Fault : DriveState::Stopped, report_.fault);
}

bool DriveController::clearFault() {
    if (!safeBoot_ || !encoderOk_ || report_.state != DriveState::Fault) return false;
    finish(DriveState::IdleLocked, Fault::None);
    return report_.state == DriveState::IdleLocked;
}

bool DriveController::resetEncoder(uint32_t now) {
    tick(now);
    if (active() || report_.state == DriveState::Armed || !encoderOk_ || now - lastCountChange_ < 500000) return false;
    for (unsigned i = 0; i < zero_.size(); ++i) zero_[i] = raw_[i].count;
    return true;
}

void DriveController::tick(uint32_t now) {
    if (report_.state == DriveState::Armed && now - since_ >= config_.armWindowUs)
        finish(DriveState::IdleLocked, Fault::None);
    if (active() && now - since_ >= leaseUs_) {
        if (report_.state == DriveState::Running) finish(DriveState::Fault, Fault::LeaseExpired);
        else finish(DriveState::Stopped, Fault::None);
    }
    if (active() && pivotActive_ && now - pivotStartedAt_ >= pivotWindowUs)
        finish(DriveState::Fault, Fault::LeaseExpired);
    const auto elapsed = now - lastTick_;
    if (elapsed < config_.intervalUs) return;
    lastTick_ = now;
    report_.loopUs = elapsed;
    if (active() && elapsed > config_.maxLoopGapUs) finish(DriveState::Fault, Fault::ControlLate);

    std::array<WheelCounterSample, 2> samples{};
    encoderOk_ = encoder_.sample(samples) == EncoderStatus::Ok;
    // MotorDriver uses the same logical-to-physical mapping for PWM.
    // Reorder the complete counter/timing pair before any estimator or stall check.
    if (config_.pwm.swapWheels) std::swap(samples[0], samples[1]);
    for (unsigned i = 0; i < samples.size() && encoderOk_; ++i)
        encoderOk_ = samples[i].count >= raw_[i].count;
    if (!encoderOk_) {
        for (auto& wheel : report_.wheel) wheel.speed.valid = false;
        if (active() || report_.state == DriveState::Armed) finish(DriveState::Fault, Fault::EncoderIo);
        return;
    }
    for (unsigned i = 0; i < samples.size(); ++i) {
        if (samples[i].count != raw_[i].count) lastPwmPulseAt_[i] = now;
        if (samples[i].count != raw_[i].count) lastCountChange_ = now;
        raw_[i] = samples[i];
        auto& report = report_.wheel[i];
        report.speed = estimator_[i].observe(now, samples[i], scale(i), config_.speed);
        report.speed.count -= zero_[i];
        report.speed.distanceM = report.speed.count * scale(i);
    }
    if (!active()) return;
    if (recoveryOwner_ && openDuty_[0] == 0 && openDuty_[1] == 0) {
        if (report_.permit || report_.wheel[0].pwm || report_.wheel[1].pwm) {
            permit_.enabled_ = report_.permit = false;
            if (!arbiter_.stop()) { finish(DriveState::Fault, Fault::MotorIo); return; }
        }
        for (auto& wheel : report_.wheel) wheel.pwm = 0;
        pwmWatchActive_ = {};
        return;
    }
    auto request = now - since_ < startupUs_ ? startupDuty_ : openDuty_;
    const float dt = elapsed * 1e-6f;
    if (report_.state == DriveState::Running && !directPwm_) {
        for (unsigned i = 0; i < samples.size(); ++i) {
            auto& wheel = report_.wheel[i];
            const auto previous = wheel.ramped;
            wheel.ramped = ramp(previous, wheel.target, config_.accelMps2, dt);
            if (!wheel.ramped) pi_[i].reset();
            const float speed = wheel.speed.valid ? wheel.speed.magnitude : 0;
            if (wheel.speed.valid)
                request[i] = pi_[i].step(wheel.ramped, speed, dt, config_.wheels[i], config_.pwm.maxDuty);
            else {
                const auto& cal = config_.wheels[i];
                const int direction = (wheel.ramped > 0) - (wheel.ramped < 0);
                request[i] = direction * static_cast<int>(std::lround(
                    feedforward(direction > 0 ? cal.forward : cal.reverse, std::abs(wheel.ramped))));
                pi_[i].reset();
            }
            wheel.error = wheel.speed.valid ? pi_[i].error() : 0;
        }
    }
    permit_.enabled_ = report_.permit = true;
    std::array<int, 2> applied{};
    const auto& pwm = report_.state == DriveState::BenchTest ? benchPwm_ : config_.pwm;
    if (!arbiter_.requestTimed(pwm, now, request, applied)) {
        finish(DriveState::Fault, Fault::MotorIo);
        return;
    }
    for (unsigned i = 0; i < applied.size(); ++i) {
        auto& wheel = report_.wheel[i];
        wheel.pwm = applied[i];
        wheel.directionInferred = wheel.speed.valid && wheel.pwm != 0 && wheel.speed.magnitude > 0;
        if (directPwm_) {
            if (wheel.pwm && !pwmWatchActive_[i]) lastPwmPulseAt_[i] = now;
            pwmWatchActive_[i] = wheel.pwm != 0;
            if (pwmWatchActive_[i] && now - lastPwmPulseAt_[i] >= config_.stallLimitUs) {
                finish(DriveState::Fault, i == 0 ? Fault::LeftStall : Fault::RightStall);
                return;
            }
        } else if (report_.state == DriveState::Running && stall_[i].update(
                now, wheel.target == 0 ? 0 : wheel.ramped, wheel.pwm, wheel.speed, scale(i),
                config_.wheels[i].stallDuty, std::abs(wheel.target - wheel.ramped) > 0.001f,
                config_.stallStartupUs, config_.stallLimitUs)) {
            finish(DriveState::Fault, i == 0 ? Fault::LeftStall : Fault::RightStall);
            return;
        }
    }
}
}
