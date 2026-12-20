#pragma once
#include <cstdint>

namespace pbl6::link {
enum class UsbTransition { None, Connected, Recovered, Disconnected };
inline constexpr uint32_t liftedUsbGraceUs = 30000;
inline constexpr uint32_t ptzUsbGraceUs = 30000;

// USB SOF is a presence hint. The armed grace is opt-in and bounded independently
// of the protocol's motion lease and heartbeat.
class UsbPresence {
public:
    static constexpr uint32_t lockedGraceUs = 600000;
    explicit constexpr UsbPresence(uint32_t armedGraceUs = 0) : armedGraceUs_(armedGraceUs) {}

    UsbTransition update(uint32_t now, bool present, bool armed) {
        const uint32_t graceUs = armed ? armedGraceUs_ : lockedGraceUs;
        if (present) {
            if (armed && missing_ && now - missingSince_ >= graceUs) {
                reset();
                return UsbTransition::Disconnected;
            }
            const auto transition = !connected_ ? UsbTransition::Connected :
                                    missing_ ? UsbTransition::Recovered : UsbTransition::None;
            connected_ = true;
            missing_ = false;
            return transition;
        }
        if (!connected_) return UsbTransition::None;
        if (!missing_) {
            missing_ = true;
            missingSince_ = now;
        }
        if (now - missingSince_ >= graceUs) {
            reset();
            return UsbTransition::Disconnected;
        }
        return UsbTransition::None;
    }

    bool connected() const { return connected_; }
    void reset() { connected_ = missing_ = false; }

private:
    const uint32_t armedGraceUs_;
    uint32_t missingSince_ = 0;
    bool connected_ = false, missing_ = false;
};
}
