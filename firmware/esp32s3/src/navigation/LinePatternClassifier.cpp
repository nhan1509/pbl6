#include "navigation/LinePatternClassifier.h"
#include "config/HardwareProfile.h"
#include <array>

namespace pbl6 {
LineObservation classifyLine(uint8_t raw, Polarity blackLevel) {
    if (blackLevel != Polarity::High && blackLevel != Polarity::Low) return {};
    using P = LinePattern;
    constexpr std::array patterns{
        P::Lost, P::Track, P::Track, P::Track,
        P::Track, P::Discontinuous, P::Centered, P::Track,
        P::Track, P::Discontinuous, P::Discontinuous, P::Discontinuous,
        P::Track, P::Discontinuous, P::Track, P::MarkerCandidate,
    };
    const uint8_t bits = (raw ^ (blackLevel == Polarity::Low ? 0x0F : 0)) & 0x0F;
    LineObservation result{bits, patterns[bits]};
    if (result.pattern != P::Track && result.pattern != P::Centered) return result;

    unsigned blackSensors = 0;
    float sum = 0;
    for (unsigned i = 0; i < profile::LINE_SENSOR_POSITIONS_MM.size(); ++i) {
        if (bits & (1U << (3U - i))) {
            sum += profile::LINE_SENSOR_POSITIONS_MM[i];
            ++blackSensors;
        }
    }
    result.hasOffset = true;
    result.offsetMm = sum / blackSensors;
    return result;
}

const char* linePatternName(LinePattern pattern) {
    switch (pattern) {
        case LinePattern::PolarityUnset: return "POLARITY_UNSET";
        case LinePattern::Lost: return "LOST";
        case LinePattern::Track: return "TRACK";
        case LinePattern::Centered: return "CENTERED";
        case LinePattern::Discontinuous: return "DISCONTINUOUS";
        case LinePattern::MarkerCandidate: return "MARKER_CANDIDATE";
    }
    return "UNKNOWN";
}
}
