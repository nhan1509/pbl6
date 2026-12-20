#include "bench/EncoderDiagnostics.h"
#include "bench/BenchConfig.h"

namespace pbl6::bench {
void EncoderDiagnostics::sample(uint32_t now) {
    EncoderSnapshot next;
    auto status = encoder_.snapshot(next);
    if (status == EncoderStatus::Ok &&
        (next.leftPulses < latest_.leftPulses || next.rightPulses < latest_.rightPulses)) {
        // Reject a regressing snapshot rather than subtracting across an epoch.
        status = EncoderStatus::Unavailable;
    }
    if (status != EncoderStatus::Ok || status_ != EncoderStatus::Ok ||
        latest_.leftPulses != next.leftPulses || latest_.rightPulses != next.rightPulses) {
        unchangedSince_ = now;
    }
    status_ = status;
    if (status_ == EncoderStatus::Ok) latest_ = next;
}

bool EncoderDiagnostics::reset(uint32_t now, bool motorDisarmed) {
    sample(now);
    if (!motorDisarmed || status_ != EncoderStatus::Ok ||
        now - unchangedSince_ < stationaryWindowMs) return false;
    zero_ = latest_;
    return true;
}

EncoderSnapshot EncoderDiagnostics::sinceReset() const {
    return {latest_.leftPulses - zero_.leftPulses, latest_.rightPulses - zero_.rightPulses};
}
}
