#pragma once
#include "hal/Sensors.h"
#include <cinttypes>
#include <cstdio>

namespace pbl6::ptz::hw {
// UART0 observation only. These timings are for the bench display, not motion.
struct LimitDisplayV1 {
    static constexpr uint32_t sampleUs = 1000;
    static constexpr uint32_t stableUs = 20000;
    static constexpr uint32_t reportUs = 250000;
};

class LimitDiagnostics {
    struct Channel {
        bool raw = false, value = false, known = false;
        uint32_t changed = 0, edges = 0;

        void sample(uint32_t now, bool level, bool first) {
            if (first || raw != level) {
                changed = now;
                raw = level;
            }
            if (now - changed >= LimitDisplayV1::stableUs) {
                if (known && value != raw) ++edges;
                value = raw;
                known = true;
            }
        }
        char stable(uint32_t now) const {
            return known && now - changed >= LimitDisplayV1::stableUs ? (value ? '1' : '0') : '?';
        }
    };
    const LimitSwitch& lower_;
    const LimitSwitch& upper_;
    Channel min_, max_;
    uint32_t lastSample_ = 0, lastReport_ = 0;
    bool started_ = false;

public:
    LimitDiagnostics(const LimitSwitch& lower, const LimitSwitch& upper)
        : lower_(lower), upper_(upper) {}

    // A missed report is dropped, never retried in a tight loop.
    int tick(uint32_t now, char* line, size_t capacity) {
        if (started_ && now - lastSample_ < LimitDisplayV1::sampleUs) return 0;
        const bool first = !started_;
        if (first) lastReport_ = now;
        const bool gap = first || now - lastSample_ >= LimitDisplayV1::stableUs;
        lastSample_ = now;
        started_ = true;
        min_.sample(now, lower_.rawLevel(), gap);
        max_.sample(now, upper_.rawLevel(), gap);
        if (now - lastReport_ < LimitDisplayV1::reportUs) return 0;
        lastReport_ = now;
        const int n = std::snprintf(line, capacity,
            "----\r\nPTZ_LIMIT_V1 us=%" PRIu32 " raw=%d%d stable=%c%c edges=%" PRIu32 ",%" PRIu32 "\r\n",
            now, min_.raw, max_.raw, min_.stable(now), max_.stable(now), min_.edges, max_.edges);
        return n > 0 && size_t(n) < capacity ? n : 0;
    }
};
}
