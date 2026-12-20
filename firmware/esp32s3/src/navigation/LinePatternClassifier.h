#pragma once
#include <cstdint>
#include "config/Calibration.h"

namespace pbl6 {
enum class LinePattern { PolarityUnset, Lost, Track, Centered, Discontinuous, MarkerCandidate };

struct LineObservation {
    uint8_t normalized = 0;
    LinePattern pattern = LinePattern::PolarityUnset;
    bool hasOffset = false;
    float offsetMm = 0;
};

LineObservation classifyLine(uint8_t raw, Polarity blackLevel);
const char* linePatternName(LinePattern pattern);
}
