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
        axis.homed = false;
        axis.position = axis.target = 0;
        axis.restartRamp(now);
    }

    const char* tick(uint32_t now, const LimitSwitchManager& sw, ZAxisController& axis,
                     const Settings& cfg) {
        if (!direction || !sw.stable) return nullptr;
        const bool ahead = direction > 0 ? sw.high : sw.low;
        const bool behind = direction > 0 ? sw.low : sw.high;
        if (ahead) {
            if (!cycling_) return "LIMIT_OR_OPEN";
            direction = -direction;
            ++reversals;
            releasing_ = true;
            away_ = leg_ = 0;
            axis.restartRamp(now);
            return nullptr;
        }
        if (!behind) releasing_ = false;
        if (behind && (!releasing_ || away_ >= cfg.releaseBudget)) return "STUCK_OR_OPEN";
        if (leg_ >= uint32_t(axis.steps(cfg.travelMm))) return "NO_LIMIT";
        const int committed = axis.advance(now, direction, cfg.speed, remaining_);
        if (committed < 0) return "Z_IO";
        if (committed) {
            ++sent;
            ++leg_;
            if (behind) ++away_;
            if (!--remaining_) direction = 0;
        }
        return nullptr;
    }
};
}
