#pragma once
#include "control/WheelControl.h"
#include "hal/MotorDriver.h"

namespace pbl6::drive {
inline constexpr int pivotReverseDuty = 180, pivotForwardDuty = 190;
inline constexpr uint32_t pivotLeaseUs = 100000, pivotWindowUs = 300000;
inline constexpr int manualReverseDuty = 180;
inline constexpr uint32_t manualPwmLeaseUs = 200000;
// An in-place half turn under load needs more than manualReverseDuty: the loaded
// wheel map starts near duty 185. Only counter-rotating wheels may use it.
inline constexpr uint32_t turnLeaseUs = 300000, turnWindowUs = 15000000;
class DriveController;

class DrivePermit final : public MotionPermit {
public:
    bool allows(Actuator actuator) const override { return actuator == Actuator::Drive && enabled_; }

private:
    friend class DriveController;
    bool enabled_ = false;
};

enum class DriveState { Boot, IdleLocked, Armed, BenchTest, Running, Stopped, Fault };
enum class Fault { None, BootUnsafe, MotorIo, EncoderIo, ControlLate, LeaseExpired, LeftStall, RightStall };
enum class Request { Ok, Locked, Busy, Invalid, Uncalibrated, Stale };

struct BenchProfile {
    uint16_t startDuty = 0, holdDuty = 0;
    uint32_t startupUs = 0, durationUs = 0;
};

struct DriveConfig {
    DrivePwmConfig pwm{};
    BenchProfile benchProfile{};
    std::array<WheelCalibration, 2> wheels{};
    SpeedSettings speed{};
    float wheelBaseM = wheelbaseM, wheelDiameter = wheelDiameterM;
    float maxSpeedMps = 0.12f, accelMps2 = 0.25f;
    uint32_t intervalUs = 10000, maxLoopGapUs = 50000, armWindowUs = 5000000;
    uint32_t openLeaseUs = 1000000, speedLeaseUs = 3000000;
    uint32_t comparisonHz = 0;
    uint16_t comparisonDuty = 0;
    uint32_t stallStartupUs = 350000, stallLimitUs = 2500000;
    bool calibrationVerified = false, allowReverse = false, allowSpin = false, allowPivotPwm = false;
    bool allowManualPwm = false;
    int turnReverseDuty = 0; // 0 disables the in-place turn.
};

struct WheelReport {
    float target = 0, ramped = 0, error = 0;
    int pwm = 0;
    bool directionInferred = false;
    SpeedSample speed{};
};

struct DriveReport {
    DriveState state = DriveState::Boot;
    Fault fault = Fault::None;
    bool permit = false;
    uint32_t loopUs = 0;
    std::array<WheelReport, 2> wheel{};
};

class DriveController {
public:
    DriveController(MotorCommandArbiter& arbiter, DrivePermit& permit, EncoderDriver& encoder,
                    const DriveConfig& config)
        : arbiter_(arbiter), permit_(permit), encoder_(encoder), config_(config) {}
    void begin(bool safe, uint32_t now);
    Request arm(uint32_t now);
    Request openLoop(uint32_t now, unsigned wheel, int duty, uint32_t leaseUs);
    Request openProfile(uint32_t now, unsigned wheel, int direction);
    Request compareFrequency(uint32_t now, unsigned wheel, int direction, uint32_t hz);
    Request compareDuty(uint32_t now, unsigned wheel, int direction, uint32_t duty);
    Request autonomousPwm(uint32_t now, const std::array<int, 2>& duty, uint32_t leaseUs);
    Request manualPwm(uint32_t now, const std::array<int, 2>& duty, uint32_t leaseUs);
    Request startRecovery(uint32_t now);
    Request recoveryPwm(uint32_t now, const std::array<int, 2>& duty);
    bool completeRecovery(uint32_t now);
    bool recovering() const { return recoveryOwner_; }
    // A direction change can temporarily invalidate the speed estimator; the
    // unsigned hardware counts and explicit stall timer remain authoritative.
    bool recoveryEncoderOk() const { return encoderOk_ && scale(0) > 0 && scale(1) > 0; }
    Request velocity(uint32_t now, uint32_t sequence, std::array<float, 2> target, uint32_t leaseUs);
    Request body(uint32_t now, uint32_t sequence, float v, float omega, uint32_t leaseUs);
    bool resetEncoder(uint32_t now);
    bool clearFault();
    void stop();
    void tick(uint32_t now);
    const DriveReport& report() const { return report_; }
    uint16_t pwmLimit() const { return config_.pwm.maxDuty; }
    bool manualPwmAllowed() const { return config_.allowManualPwm; }
    bool manualRequestAllowed(const std::array<int, 2>& duty, uint32_t leaseUs) const;
    int turnReverseDuty() const { return config_.allowManualPwm ? config_.turnReverseDuty : 0; }
    bool calibrated() const;

private:
    bool active() const;
    Request startOpenLoop(uint32_t now, unsigned wheel, int duty, uint32_t leaseUs, DrivePwmConfig pwm);
    float scale(unsigned wheel) const;
    void finish(DriveState state, Fault fault);

    MotorCommandArbiter& arbiter_;
    DrivePermit& permit_;
    EncoderDriver& encoder_;
    DriveConfig config_;
    DriveReport report_{};
    std::array<WheelSpeed, 2> estimator_{};
    std::array<WheelPI, 2> pi_{};
    std::array<StallMonitor, 2> stall_{};
    std::array<int, 2> openDuty_{};
    std::array<int, 2> startupDuty_{};
    std::array<uint32_t, 2> lastPwmPulseAt_{};
    std::array<bool, 2> pwmWatchActive_{};
    uint32_t startupUs_ = 0;
    DrivePwmConfig benchPwm_{};
    std::array<uint32_t, 2> zero_{};
    std::array<WheelCounterSample, 2> raw_{};
    uint32_t lastTick_ = 0, since_ = 0, leaseUs_ = 0, lastSequence_ = 0, lastCountChange_ = 0;
    uint32_t pivotStartedAt_ = 0;
    int pivotSide_ = 0;
    bool pivotUsed_ = false, pivotActive_ = false;
    uint32_t turnStartedAt_ = 0;
    bool turnUsed_ = false;
    bool recoveryOwner_ = false;
    bool safeBoot_ = false, encoderOk_ = false, directPwm_ = false;
};
}
