#pragma once
#include <array>
#include <atomic>
#include <cstdint>

namespace pbl6 {
inline constexpr int pcntLimit = 32767;

struct EncoderSnapshot {
    uint32_t leftPulses = 0;
    uint32_t rightPulses = 0;
};
enum class EncoderStatus { Ok, Unavailable, CounterExhausted };
struct EncoderEdge {
    uint32_t lastUs = 0, periodUs = 0, edges = 0;
    bool valid = false;
};

struct WheelCounterSample {
    uint32_t count = 0;
    EncoderEdge edge{};
};

class PulseCounter {
public:
    virtual ~PulseCounter() = default;
    virtual bool initialize(int pin, uint32_t glitchFilterNs) = 0;
    virtual bool read(int& accumulatedCount) const = 0;
    virtual EncoderEdge timing() const { return {}; }
};

class EncoderDriver {
public:
    EncoderDriver(PulseCounter& left, PulseCounter& right) : counters_{&left, &right} {}
    bool initialize(uint32_t glitchFilterNs);
    // Each wheel is sampled once with the driver's counter lock. No direction
    // or cross-wheel simultaneity is implied.
    EncoderStatus snapshot(EncoderSnapshot& result) const;
    EncoderStatus sample(std::array<WheelCounterSample, 2>& result) const;

private:
    std::array<PulseCounter*, 2> counters_;
    mutable std::atomic<bool> exhausted_{false};
    bool ready_ = false;
};
}
