#pragma once
#include "control/DriveController.h"
#include "config/RecoveryConfig.h"
#include <algorithm>

namespace pbl6::drive {
enum class RecoveryState { Idle, DegradedConfirm, Prepare, Reverse, Rotate, Verify, Forward, Align, Complete, Failed, FaultStop };

inline const char* recoveryStateName(RecoveryState state) {
    constexpr const char* names[] = {"IDLE", "DEGRADED_CONFIRM", "RECOVERY_PREPARE", "RECOVERY_REVERSE",
        "RECOVERY_ROTATE", "RECOVERY_VERIFY", "RECOVERY_FORWARD", "RECOVERY_ALIGN", "RECOVERY_COMPLETE",
        "RECOVERY_FAILED", "FAULT_STOP"};
    return names[unsigned(state)];
}

class RecoveryController {
public:
    explicit RecoveryController(DriveController& drive) : drive_(drive) {}
    void reset() { state_ = RecoveryState::Idle; used_ = false; id_ = 0; reason_ = "NONE"; }
    bool active() const { return state_ >= RecoveryState::DegradedConfirm && state_ <= RecoveryState::Align; }
    RecoveryState state() const { return state_; }
    uint32_t id() const { return id_; }
    int direction() const { return direction_; }
    unsigned attempts() const { return attempts_; }
    uint32_t elapsedMs(uint32_t now) const { return id_ ? (now - startedAt_) / 1000 : 0; }
    uint32_t reversePulses() const { return std::max(reverse_[0], reverse_[1]); }
    uint32_t rotatePulses() const { return rotate_[0] + rotate_[1]; }
    uint32_t forwardPulses() const { return std::max(forward_[0], forward_[1]); }
    const char* reason() const { return reason_; }

    bool start(uint32_t now, uint32_t id, int direction, uint32_t frame, uint32_t ageMs) {
        using namespace recovery_config;
        if (used_ || !id || !frame || (direction != -1 && direction != 1) || ageMs > maxAgeMs ||
            drive_.startRecovery(now) != Request::Ok) return false;
        used_ = true; id_ = id; direction_ = direction; frame_ = frame;
        startedAt_ = stateAt_ = lastTickAt_ = now; visionAt_ = now - ageMs * 1000;
        attempts_ = validFrames_ = alignedFrames_ = vision_ = 0; steer_ = 0;
        reverse_ = rotate_ = forward_ = {}; previous_ = counts(); moveOrigin_ = previous_;
        lastDuty_ = {}; pulseAt_ = {now, now};
        moveState_ = RecoveryState::Idle; reason_ = "NONE";
        state_ = RecoveryState::DegradedConfirm;
        return true;
    }

    bool update(uint32_t now, uint32_t id, uint32_t frame, uint32_t ageMs, unsigned vision, int steer) {
        using namespace recovery_config;
        if (!active() || id != id_ || frame <= frame_ || ageMs > maxAgeMs || vision > 3 || steer < -1 || steer > 1)
            return false;
        const uint32_t sourceAt = now - ageMs * 1000;
        if (static_cast<int32_t>(sourceAt - visionAt_) <= 0) return false;
        if (frame != frame_ + 1) validFrames_ = alignedFrames_ = 0;
        frame_ = frame; visionAt_ = sourceAt; vision_ = vision; steer_ = steer;
        if (vision == 3) { fail("MARKER", true); return true; }
        validFrames_ = vision >= 1 ? std::min(validFrames_ + 1, validFrames) : 0;
        alignedFrames_ = vision == 2 ? std::min(alignedFrames_ + 1, validFrames) : 0;
        return true;
    }

    void abort(const char* reason) { if (active()) fail(reason, true); }

    void tick(uint32_t now) {
        using namespace recovery_config;
        if (!active()) return;
        if (!drive_.recovering() || !drive_.recoveryEncoderOk()) { fail("ENCODER_OR_DRIVE", true); return; }
        if (now - startedAt_ >= totalTimeoutUs) { fail("TOTAL_TIMEOUT"); return; }
        if (now - visionAt_ >= visionTimeoutUs) { fail("VISION_TIMEOUT", true); return; }
        if (now - lastTickAt_ < 10000) return;
        lastTickAt_ = now;
        const auto current = counts();
        if (current[0] < previous_[0] || current[1] < previous_[1]) { fail("ENCODER_RESET", true); return; }
        for (unsigned i = 0; i < 2; ++i) {
            const auto change = current[i] - previous_[i];
            if (change) pulseAt_[i] = now;
            if (moveState_ == RecoveryState::Reverse) reverse_[i] += change;
            if (moveState_ == RecoveryState::Rotate) rotate_[i] += change;
            if (moveState_ == RecoveryState::Forward) forward_[i] += change;
        }
        previous_ = current;
        const std::array<uint32_t, 2> moved{current[0] - moveOrigin_[0], current[1] - moveOrigin_[1]};
        if (reversePulses() > totalReverseLimit || forwardPulses() > totalForwardLimit ||
            (moveState_ == RecoveryState::Reverse && std::max(moved[0], moved[1]) > reverseLimit) ||
            (moveState_ == RecoveryState::Forward && std::max(moved[0], moved[1]) > forwardLimit)) {
            fail("DISTANCE_LIMIT"); return;
        }
        const auto age = now - stateAt_;
        std::array<int, 2> duty{};
        switch (state_) {
            case RecoveryState::DegradedConfirm:
                if (alignedFrames_ >= validFrames) { complete(now); return; }
                if (age >= confirmUs) prepare(now);
                break;
            case RecoveryState::Prepare:
                if (age >= (attempts_ > 1 ? cooldownUs : prepareUs)) {
                    enterMove(RecoveryState::Reverse, now);
                    duty = {-reverseDuty, -reverseDuty};
                }
                break;
            case RecoveryState::Reverse:
                if (alignedFrames_ >= validFrames) { complete(now); return; }
                if ((std::min(moved[0], moved[1]) >= reverseMin && validFrames_ >= validFrames) ||
                    (moved[0] >= reverseTarget && moved[1] >= reverseTarget) ||
                    reversePulses() >= totalReverseLimit || age >= reverseTimeoutUs)
                    enter(RecoveryState::Verify, now);
                else duty = {moved[0] < reverseTarget ? -reverseDuty : 0,
                             moved[1] < reverseTarget ? -reverseDuty : 0};
                break;
            case RecoveryState::Verify:
                if (alignedFrames_ >= validFrames) { complete(now); return; }
                if (age >= prepareUs && validFrames_ >= validFrames) {
                    enterMove(RecoveryState::Forward, now);
                    duty = forwardPwm();
                } else if (age >= verifyTimeoutUs) prepare(now);
                break;
            case RecoveryState::Forward:
                if (alignedFrames_ >= validFrames) { complete(now); return; }
                if (vision_ == 0 || std::max(moved[0], moved[1]) >= forwardTarget || age >= forwardTimeoutUs ||
                    forwardPulses() >= totalForwardLimit) enter(RecoveryState::Align, now);
                else duty = forwardPwm();
                break;
            case RecoveryState::Align:
                if (alignedFrames_ >= validFrames) { complete(now); return; }
                if (age >= alignTimeoutUs) prepare(now);
                break;
            default: return;
        }
        if (!active()) return;
        for (unsigned i = 0; i < 2; ++i) {
            const int applied = drive_.report().wheel[i].pwm;
            const bool powered = duty[i] && applied && (duty[i] > 0) == (applied > 0);
            if (!powered || !lastDuty_[i]) pulseAt_[i] = now;
            if (powered && now - pulseAt_[i] >= stallUs) { fail("ENCODER_STALL", true); return; }
        }
        lastDuty_ = duty;
        if (drive_.recoveryPwm(now, duty) != Request::Ok) fail("DRIVE_REJECTED", true);
    }

private:
    std::array<int, 2> forwardPwm() const {
        using namespace recovery_config;
        return {steer_ < 0 ? outerForwardDuty : forwardDuty,
                steer_ > 0 ? outerForwardDuty : forwardDuty};
    }
    std::array<uint32_t, 2> counts() const {
        return {drive_.report().wheel[0].speed.count, drive_.report().wheel[1].speed.count};
    }
    void enter(RecoveryState state, uint32_t now) { state_ = state; stateAt_ = now; validFrames_ = alignedFrames_ = 0; }
    void enterMove(RecoveryState state, uint32_t now) {
        enter(state, now); moveState_ = state; moveOrigin_ = counts(); pulseAt_ = {now, now};
    }
    void prepare(uint32_t now) {
        if (attempts_ >= recovery_config::maxAttempts || reversePulses() >= recovery_config::totalReverseLimit ||
            forwardPulses() >= recovery_config::totalForwardLimit) {
            fail("ATTEMPT_LIMIT"); return;
        }
        ++attempts_; enter(RecoveryState::Prepare, now);
    }
    void complete(uint32_t now) {
        if (!drive_.completeRecovery(now)) { fail("DRIVE_REJECTED", true); return; }
        state_ = RecoveryState::Complete; reason_ = "SUCCESS";
    }
    void fail(const char* reason, bool fault = false) {
        drive_.stop(); reason_ = reason; state_ = fault ? RecoveryState::FaultStop : RecoveryState::Failed;
    }
    DriveController& drive_;
    RecoveryState state_ = RecoveryState::Idle, moveState_ = RecoveryState::Idle;
    bool used_ = false;
    uint32_t id_ = 0, frame_ = 0, startedAt_ = 0, stateAt_ = 0, visionAt_ = 0, lastTickAt_ = 0;
    unsigned attempts_ = 0, validFrames_ = 0, alignedFrames_ = 0, vision_ = 0;
    int direction_ = 0, steer_ = 0;
    const char* reason_ = "NONE";
    std::array<uint32_t, 2> reverse_{}, rotate_{}, forward_{}, previous_{}, moveOrigin_{}, pulseAt_{};
    std::array<int, 2> lastDuty_{};
};
}
