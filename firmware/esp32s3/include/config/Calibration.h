#pragma once
#include <cstdint>
#include <type_traits>
#include "config/HardwareProfile.h"

namespace pbl6 {
enum class Polarity : uint32_t { Unset, Low, High };

struct MotorConfig {
    uint32_t pwmHz = 0;
    uint32_t maxDuty = 0;
};

struct EncoderConfig {
    uint32_t leftMicrometresPerPulse = 0;
    uint32_t rightMicrometresPerPulse = 0;
    uint32_t glitchFilterNs = 0; // Zero disables the optional PCNT filter.
};

struct LineConfig {
    Polarity blackLevel = Polarity::Unset;
    uint32_t sensorPitchMm = 0;
    uint32_t sensorHeightMm = 0;
};

struct SonarConfig {
    uint32_t echoTimeoutUs = 0;
    uint32_t stopDistanceMm = 0;
    uint32_t slowDistanceMm = 0;
};

struct MarkerConfig {
    static constexpr auto lineWidthMm = profile::LINE_WIDTH_MM;
    static constexpr auto barLengthMm = profile::MARKER_BAR_LENGTH_MM;
    static constexpr auto barWidthMm = profile::MARKER_BAR_WIDTH_MM;
    uint32_t minGapMm = 0;
    uint32_t maxGapMm = 0;
    uint32_t endGapMm = 0;
    uint32_t minGroupGapMm = 0;
};

struct ServoRange {
    uint32_t minUs = 0;
    uint32_t maxUs = 0;
    uint32_t parkUs = 0;

    bool valid() const { return minUs > 0 && minUs < maxUs && maxUs < 20000 &&
                                parkUs >= minUs && parkUs <= maxUs; }
};

struct PTZConfig {
    ServoRange pan{}, tilt{};  // Reserved Tilt bytes keep the NVS layout unchanged.
    uint32_t stepsPerMillimetreMilli = 0;
    uint32_t zTravelSteps = 0;
    Polarity limitActiveLevel = Polarity::Unset;
};

struct SafetyConfig {
    uint32_t heartbeatTimeoutMs = 0;
    uint32_t manualLeaseMs = 0;
};

struct Calibration {
    MotorConfig motor{};
    EncoderConfig encoder{};
    LineConfig line{};
    SonarConfig sonar{};
    MarkerConfig marker{};
    PTZConfig ptz{};
    SafetyConfig safety{};

    bool valid() const {
        const auto validPolarity = [](Polarity level) {
            return level == Polarity::Low || level == Polarity::High;
        };
        return motor.pwmHz > 0 && motor.maxDuty > 0 && motor.maxDuty <= 1023
            && encoder.leftMicrometresPerPulse > 0 && encoder.rightMicrometresPerPulse > 0
            && encoder.glitchFilterNs <= 12000 && validPolarity(line.blackLevel)
            && line.sensorPitchMm > 0 && line.sensorHeightMm > 0
            && sonar.echoTimeoutUs > 0 && sonar.stopDistanceMm > 0
            && sonar.stopDistanceMm < sonar.slowDistanceMm
            && marker.minGapMm > 0 && marker.minGapMm <= marker.maxGapMm
            && marker.maxGapMm < marker.endGapMm && marker.endGapMm < marker.minGroupGapMm
            && ptz.pan.valid() && ptz.stepsPerMillimetreMilli > 0
            && ptz.zTravelSteps > 0 && validPolarity(ptz.limitActiveLevel)
            && safety.heartbeatTimeoutMs > 0 && safety.manualLeaseMs > 0;
    }
};

struct CalibrationRecord {
    static constexpr uint32_t magicValue = 0x50424C36;
    static constexpr uint32_t schemaVersion = 1;
    uint32_t magic = magicValue;
    uint32_t version = schemaVersion;
    Calibration values{};
};

// NVS v1 blob uses only 32-bit fields in the target's little-endian layout.
static_assert(std::is_trivially_copyable_v<CalibrationRecord>);
static_assert(sizeof(CalibrationRecord) == 28 * sizeof(uint32_t));
}
