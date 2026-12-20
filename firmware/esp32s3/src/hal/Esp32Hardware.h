#pragma once
#include <array>
#include <driver/pulse_cnt.h>
#include <freertos/FreeRTOS.h>
#include "hal/EncoderDriver.h"
#include "hal/HardwareIo.h"
#include "services/ConfigStorage.h"

namespace pbl6 {
class Esp32Io final : public HardwareIo, public PwmHardware {
public:
    bool outputLow(int pin) override;
    bool input(int pin, bool pullup = false) override;
    bool switchInput(int pin, bool pullup);
    bool read(int pin) const override;
    bool write(int pin, bool high) override;
    bool start(const PwmRoute& route, uint32_t hz) override;
    bool duty(const PwmRoute& route, uint32_t value) override;
    void stop(const PwmRoute& route) override;

private:
    std::array<uint32_t, 4> timerHz_{};
    std::array<uint8_t, 4> timerBits_{};
};

class Esp32PulseCounter final : public PulseCounter {
public:
    explicit Esp32PulseCounter(bool captureTiming = false) : captureTiming_(captureTiming) {}
    ~Esp32PulseCounter() override;
    bool initialize(int pin, uint32_t glitchFilterNs) override;
    bool read(int& accumulatedCount) const override;
    EncoderEdge timing() const override;

private:
    void close();
    static void onEdge(void* arg);
    pcnt_unit_handle_t unit_ = nullptr;
    pcnt_channel_handle_t channel_ = nullptr;
    bool enabled_ = false;
    bool running_ = false;
    bool captureTiming_;
    int capturePin_ = -1;
    uint32_t minIntervalUs_ = 0;
    mutable portMUX_TYPE edgeLock_ = portMUX_INITIALIZER_UNLOCKED;
    EncoderEdge edge_{};
};

class NvsCalibrationStore final : public CalibrationStore {
public:
    StorageRead read(CalibrationRecord& record) override;
    bool write(const CalibrationRecord& record) override;
};
}
