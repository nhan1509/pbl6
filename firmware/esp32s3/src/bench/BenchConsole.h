#pragma once
#include <array>
#include <string_view>
#include "bench/EncoderDiagnostics.h"
#include "bench/MotorBench.h"
#include "hal/Sensors.h"
#include "services/ConfigStorage.h"

namespace pbl6::bench {
class BenchConsole {
public:
    // Output consumer must enqueue or drop an entire group without blocking.
    using Output = void (*)(std::string_view);
    BenchConsole(MotorBench& motor, EncoderDiagnostics& encoder, LineSensor& line,
                 LimitSwitch& lower, LimitSwitch& upper, Output emit)
        : motor_(motor), encoder_(encoder), line_(line), lower_(lower), upper_(upper), emit_(emit) {}

    void begin(ConfigStatus config);
    void tick(uint32_t now);
    void feed(char byte, uint32_t now);

private:
    enum class Monitor { Off, Line, Encoder };
    void dispatch(std::string_view command, uint32_t now);
    void motorCommand(std::string_view args, uint32_t now);
    void printLine() const;
    void printEncoder() const;
    void printLimits() const;
    void printStatus() const;

    MotorBench& motor_;
    EncoderDiagnostics& encoder_;
    LineSensor& line_;
    LimitSwitch& lower_;
    LimitSwitch& upper_;
    Output emit_;
    std::array<char, 96> input_{};
    std::size_t length_ = 0;
    bool discard_ = false;
    Monitor monitor_ = Monitor::Off;
    Polarity polarity_ = Polarity::Unset;
    ConfigStatus config_ = ConfigStatus::Uncalibrated;
    uint32_t lastSample_ = 0;
    uint32_t lastMonitor_ = 0;
};
}
