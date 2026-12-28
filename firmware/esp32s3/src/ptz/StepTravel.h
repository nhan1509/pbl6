#pragma once
#include "ptz/Axes.h"

namespace pbl6::ptz::hw {
// A finite unloaded run. No conversion from commanded half-steps to millimetres.
class StepTravel {
    uint32_t remaining_ = 0, away_ = 0, leg_ = 0;
    bool cycling_ = false, releasing_ = false;
public:
    int direction = 0;
    uint32_t sent = 0, reversals = 0;

    void start(int steps, bool cycle, const LimitSwitchManager& sw, ZAxisController& axis, uint32_t now) {
        direction = steps > 0 ? 1 : -1;
        remaining_ = std::abs(steps);
        cycling_ = cycle;
        sent = reversals = away_ = leg_ = 0;
        releasing_ = direction > 0 ? sw.low : sw.high;
        if (!axis.homed) axis.position = 0;
        axis.target = !cycle && axis.homed ? axis.position + steps : axis.position;
        axis.restartRamp(now);
    }

    const char* tick(uint32_t now, const LimitSwitchManager& sw, ZAxisController& axis,
                     const Settings& cfg) {
        if (!direction) return nullptr;
        if (!sw.stable) {
            axis.restartRamp(now);
            return nullptr;
        }
        const int maximum = axis.steps(cfg.travelMm);
        const int toBoundary = direction > 0 ? maximum - axis.position : axis.position;
        const bool ahead = direction > 0 ? sw.high : sw.low;
        const bool behind = direction > 0 ? sw.low : sw.high;
        if (ahead || (axis.homed && toBoundary == 0)) {
            if (!cycling_ || (axis.homed && ahead && toBoundary != 0)) return "LIMIT_OR_OPEN";
            if (axis.homed && direction < 0 && !sw.low) return "REFERENCE_LOST";
            direction = -direction;
            ++reversals;
            releasing_ = ahead;
            away_ = leg_ = 0;
            axis.restartRamp(now);
            return nullptr;
        }
        if (!behind) releasing_ = false;
        if (behind && (!releasing_ || away_ >= cfg.releaseBudget)) return "STUCK_OR_OPEN";
        if (leg_ >= uint32_t(maximum)) return "NO_LIMIT";
        auto available = std::min(remaining_, uint32_t(maximum) - leg_);
        if (axis.homed) available = std::min(available, uint32_t(toBoundary));
        if (behind) available = std::min(available, cfg.releaseBudget - away_);
        const int committed = axis.advance(now, direction, cfg.speed, available);
        if (committed < 0) return "Z_IO";
        if (committed) {
            sent += committed;
            leg_ += committed;
            if (behind) away_ += committed;
            remaining_ -= committed;
            if (!remaining_) {
                axis.target = axis.position;
                direction = 0;
            }
        }
        return nullptr;
    }
};
}
