#pragma once
#include "hal/EncoderDriver.h"

namespace pbl6::bench {
class EncoderDiagnostics {
public:
    explicit EncoderDiagnostics(EncoderDriver& encoder) : encoder_(encoder) {}
    void sample(uint32_t now);
    // Zero the displayed run counts, preserving the hardware lifetime count.
    bool reset(uint32_t now, bool motorDisarmed);
    EncoderSnapshot total() const { return latest_; }
    EncoderSnapshot sinceReset() const;
    EncoderStatus status() const { return status_; }

private:
    EncoderDriver& encoder_;
    EncoderStatus status_ = EncoderStatus::Unavailable;
    EncoderSnapshot latest_{}, zero_{};
    uint32_t unchangedSince_ = 0;
};
}
