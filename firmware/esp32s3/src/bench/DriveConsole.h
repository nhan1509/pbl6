#pragma once
#include <array>
#include <string_view>
#include "control/DriveController.h"

namespace pbl6::bench {
class DriveConsole {
public:
    using Output = void (*)(std::string_view);
    DriveConsole(drive::DriveController& drive, const drive::DriveConfig& config, Output emit)
        : drive_(drive), config_(config), emit_(emit) {}
    void tick(uint32_t now);
    void feed(char byte, uint32_t now);

private:
    void dispatch(std::string_view command, uint32_t now);
    void status() const;
    void endSample(uint32_t now, const char* reason);

    drive::DriveController& drive_;
    const drive::DriveConfig& config_;
    Output emit_;
    std::array<char, 96> line_{};
    std::size_t length_ = 0;
    bool discard_ = false;
    uint32_t lastLog_ = 0;
    drive::DriveState lastState_ = drive::DriveState::Boot;
    struct Sample {
        uint32_t start = 0, count = 0, voltageMv = 0;
        unsigned wheel = 0;
        int duty = 0;
        bool active = false;
        uint16_t startupDuty = 0;
        int lastPwm = 0;
        uint32_t comparisonHz = 0;
    } sample_;
};
}
