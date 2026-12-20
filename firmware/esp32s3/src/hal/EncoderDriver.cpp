#include "hal/EncoderDriver.h"
#include "config/BoardPins.h"
#include <climits>

namespace pbl6 {
bool EncoderDriver::initialize(uint32_t glitchFilterNs) {
    ready_ = counters_[0]->initialize(board::encoder[0], glitchFilterNs);
    ready_ &= counters_[1]->initialize(board::encoder[1], glitchFilterNs);
    return ready_;
}

EncoderStatus EncoderDriver::snapshot(EncoderSnapshot& result) const {
    if (exhausted_.load()) return EncoderStatus::CounterExhausted;
    int left = 0, right = 0;
    if (!ready_ || !counters_[0]->read(left) || !counters_[1]->read(right)) {
        return EncoderStatus::Unavailable;
    }
    // Fail before using the final hardware window of the signed IDF accumulator.
    if (left < 0 || right < 0 || left >= INT_MAX - pcntLimit || right >= INT_MAX - pcntLimit) {
        exhausted_.store(true);
        return EncoderStatus::CounterExhausted;
    }
    result = {static_cast<uint32_t>(left), static_cast<uint32_t>(right)};
    return EncoderStatus::Ok;
}

EncoderStatus EncoderDriver::sample(std::array<WheelCounterSample, 2>& result) const {
    const std::array before{counters_[0]->timing(), counters_[1]->timing()};
    EncoderSnapshot counts;
    const auto status = snapshot(counts);
    if (status != EncoderStatus::Ok) return status;
    result = {WheelCounterSample{counts.leftPulses, {}}, WheelCounterSample{counts.rightPulses, {}}};
    for (unsigned i = 0; i < result.size(); ++i) {
        const auto edge = counters_[i]->timing();
        const auto count = result[i].count;
        const auto difference = edge.edges > count ? edge.edges - count : count - edge.edges;
        if (before[i].edges == edge.edges && edge.valid && difference <= 1) result[i].edge = edge;
    }
    return status;
}
}
