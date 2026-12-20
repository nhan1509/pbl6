#pragma once
#include <array>
#include "hal/EncoderDriver.h"

namespace pbl6::drive {
inline constexpr float wheelDiameterM = 0.065f;
inline constexpr float wheelbaseM = 0.130f;
inline constexpr float circumferenceM = 3.14159265f * wheelDiameterM;

struct SpeedSettings {
    uint32_t countWindowUs = 80000;
    uint32_t zeroTimeoutUs = 1500000;
    float filterSeconds = 0.10f;
};

struct SpeedSample {
    uint32_t count = 0, periodUs = 0, ageUs = UINT32_MAX;
    float magnitude = 0, distanceM = 0, confidence = 0;
    bool valid = false;
    bool stationary = false;
};

class WheelSpeed {
public:
    SpeedSample observe(uint32_t now, WheelCounterSample input, float metresPerPulse,
                        const SpeedSettings& settings);
    void reset() { *this = {}; }

private:
    bool haveCount_ = false, haveEdge_ = false, haveFilter_ = false;
    uint32_t lastCount_ = 0, started_ = 0, lastSample_ = 0, lastEdge_ = 0, period_ = 0, edgeSequence_ = 0;
    uint32_t windowStart_ = 0, windowCount_ = 0;
    float countingRate_ = 0, filtered_ = 0;
    bool useCounting_ = false;
};

struct FeedforwardPoint { float speed = 0; float duty = 0; };
struct WheelCalibration {
    float effectivePulsesPerWheelTurn = 0;
    float kp = 0, ki = 0;
    uint16_t stallDuty = 0;
    std::array<FeedforwardPoint, 4> forward{}, reverse{};
};

bool validCalibration(const WheelCalibration& calibration, uint16_t maxDuty, bool needReverse);
float feedforward(const std::array<FeedforwardPoint, 4>& points, float speed);
std::array<float, 2> differential(float v, float omega, float base, float maxSpeed);
float ramp(float current, float target, float accel, float seconds);

class WheelPI {
public:
    int step(float target, float speedMagnitude, float dt, const WheelCalibration& cal, int cap);
    void reset() { integral_ = 0; error_ = 0; }
    float error() const { return error_; }
    float integral() const { return integral_; }

private:
    float integral_ = 0, error_ = 0;
};

class StallMonitor {
public:
    bool update(uint32_t now, float target, int applied, const SpeedSample& sample,
                float metresPerPulse, uint16_t dutyThreshold, bool accelerating,
                uint32_t startupUs, uint32_t capUs);
    void reset() { active_ = false; }

private:
    bool active_ = false;
    uint32_t since_ = 0, lastPulse_ = 0, lastCount_ = 0;
};
}
