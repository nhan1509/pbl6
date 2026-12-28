#pragma once
#include <array>
#include <string_view>
#include "../../../common/serial_frame.h"
#include "control/DriveController.h"
#include "control/RecoveryController.h"

namespace pbl6::link {
inline constexpr uint32_t heartbeatLimitUs = 350000;
inline constexpr uint32_t maxLeaseMs = 300;
inline constexpr uint32_t fieldRunLimitUs = 10000000;
inline constexpr uint32_t experimentalFieldRunLimitUs = 60000000;
inline constexpr uint32_t manualRunLimitUs = 120000000;

class MotionLink {
public:
    using Writer = void (*)(std::string_view);
    MotionLink(drive::DriveController& drive, Writer writer, bool localBench, uint32_t bootId,
               bool localPwm = false, bool localField = false, bool experimental = false, bool mission = false)
        : drive_(drive), recovery_(drive), writer_(writer), localBench_(localBench), localPwm_(localPwm),
          localField_(localField), experimental_(experimental), mission_(mission), bootId_(bootId) {}
    void connect();
    void disconnect();
    bool feed(char byte, uint32_t now);
    void tick(uint32_t now);
    bool armed() const { return armed_; }
    void onEmergency(void (*callback)()) { emergency_ = callback; }
    void onArmGuard(bool (*callback)()) { armGuard_ = callback; }

private:
    void (*emergency_)() = nullptr;
    bool (*armGuard_)() = nullptr;
    void dispatch(std::string_view line, uint32_t now);
    void emit(std::string_view session, uint32_t id, const char* kind, std::string_view name,
              std::string_view payload);
    void respond(std::string_view session, uint32_t id, const char* kind, std::string_view name,
                 std::string_view payload);
    void event(std::string_view name, std::string_view payload);
    void telemetry(uint32_t now);
    void recoveryStatus(uint32_t now);
    void stop(const char* reason, bool fault);

    struct Reply {
        uint32_t id = 0;
        std::array<char, serial_v1::max_frame> raw{};
        uint16_t length = 0;
        const char* error = nullptr;
        std::array<char, 128> done{};
    };

    drive::DriveController& drive_;
    drive::RecoveryController recovery_;
    Writer writer_;
    const bool localBench_;
    const bool localPwm_;
    const bool localField_;
    const bool experimental_;
    const bool mission_;
    uint32_t fieldLimitUs() const { return experimental_ ? experimentalFieldRunLimitUs : fieldRunLimitUs; }
    const uint32_t bootId_;
    serial_v1::FrameReader reader_;
    std::array<Reply, 8> cache_{};
    unsigned slot_ = 0;
    std::array<char, 17> session_{};
    uint32_t highWater_ = 0, generation_ = 0, eventId_ = 0, lastHeartbeat_ = 0;
    uint32_t driveSequence_ = 0;
    uint32_t lastTelemetry_ = 0, commandAt_ = 0, leaseUs_ = 0, armedAt_ = 0;
    uint32_t lastRecoveryStatus_ = 0;
    drive::RecoveryState reportedRecovery_ = drive::RecoveryState::Idle;
    const char* fault_ = nullptr;
    bool connected_ = false, armed_ = false, pwmArmed_ = false;
    enum class PwmOwner { None, Autonomous, Manual };
    PwmOwner pwmOwner_ = PwmOwner::None;
};
}
