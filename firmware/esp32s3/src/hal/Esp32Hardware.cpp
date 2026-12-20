#include "hal/Esp32Hardware.h"
#include <Arduino.h>
#include <driver/gpio.h>
#include <driver/ledc.h>
#include <esp_timer.h>
#include <nvs.h>

namespace pbl6 {
namespace {
constexpr char nvsNamespace[] = "pbl6";
constexpr char calibrationKey[] = "calibration";
constexpr auto pwmMode = LEDC_LOW_SPEED_MODE;
}

bool Esp32Io::outputLow(int pin) {
    const auto gpio = static_cast<gpio_num_t>(pin);
    if (gpio_set_level(gpio, 0) != ESP_OK) return false;
    gpio_config_t config{};
    config.pin_bit_mask = 1ULL << pin;
    config.mode = GPIO_MODE_OUTPUT;
    return gpio_config(&config) == ESP_OK;
}

bool Esp32Io::input(int pin, bool pullup) {
    gpio_config_t config{};
    config.pin_bit_mask = 1ULL << pin;
    config.mode = GPIO_MODE_INPUT;
    config.pull_up_en = pullup ? GPIO_PULLUP_ENABLE : GPIO_PULLUP_DISABLE;
    return gpio_config(&config) == ESP_OK;
}

bool Esp32Io::switchInput(int pin, bool pullup) {
    return input(pin, pullup) && (pullup ||
        gpio_pulldown_en(static_cast<gpio_num_t>(pin)) == ESP_OK);
}

bool Esp32Io::read(int pin) const {
    return gpio_get_level(static_cast<gpio_num_t>(pin)) != 0;
}

bool Esp32Io::write(int pin, bool high) {
    return gpio_set_level(static_cast<gpio_num_t>(pin), high) == ESP_OK;
}

bool Esp32Io::start(const PwmRoute& route, uint32_t hz) {
    if (timerHz_[route.timer] != hz || timerBits_[route.timer] != route.bits) {
        ledc_timer_config_t timer{};
        timer.speed_mode = pwmMode;
        timer.timer_num = static_cast<ledc_timer_t>(route.timer);
        timer.duty_resolution = static_cast<ledc_timer_bit_t>(route.bits);
        timer.freq_hz = hz;
        timer.clk_cfg = LEDC_USE_XTAL_CLK;
        if (ledc_timer_config(&timer) != ESP_OK) return false;
        timerHz_[route.timer] = hz;
        timerBits_[route.timer] = route.bits;
    }
    ledc_channel_config_t channel{};
    channel.gpio_num = route.pin;
    channel.speed_mode = pwmMode;
    channel.channel = static_cast<ledc_channel_t>(route.channel);
    channel.timer_sel = static_cast<ledc_timer_t>(route.timer);
    return ledc_channel_config(&channel) == ESP_OK;
}

bool Esp32Io::duty(const PwmRoute& route, uint32_t value) {
    // The calling control loop owns the channel. Direct duty updates need no fade service.
    const auto channel = static_cast<ledc_channel_t>(route.channel);
    return ledc_set_duty(pwmMode, channel, value) == ESP_OK &&
           ledc_update_duty(pwmMode, channel) == ESP_OK;
}

void Esp32Io::stop(const PwmRoute& route) {
    if (timerHz_[route.timer]) ledc_stop(pwmMode, static_cast<ledc_channel_t>(route.channel), 0);
    outputLow(route.pin);
}

Esp32PulseCounter::~Esp32PulseCounter() { close(); }

bool Esp32PulseCounter::initialize(int pin, uint32_t glitchFilterNs) {
    if (running_) return false;
    pcnt_unit_config_t config{};
    config.low_limit = -pcntLimit;
    config.high_limit = pcntLimit;
    config.flags.accum_count = true;
    if (pcnt_new_unit(&config, &unit_) != ESP_OK) return false;

    pcnt_chan_config_t channel{};
    channel.edge_gpio_num = pin;
    channel.level_gpio_num = -1;
    pcnt_glitch_filter_config_t filter{};
    filter.max_glitch_ns = glitchFilterNs;
    // accum_count installs the driver's limit ISR. Registering a null
    // callback would disable the interrupt that extends the hardware count.
    if (pcnt_new_channel(unit_, &channel, &channel_) != ESP_OK ||
        pcnt_channel_set_edge_action(channel_, PCNT_CHANNEL_EDGE_ACTION_INCREASE,
                                     PCNT_CHANNEL_EDGE_ACTION_HOLD) != ESP_OK ||
        (glitchFilterNs && pcnt_unit_set_glitch_filter(unit_, &filter) != ESP_OK) ||
        pcnt_unit_add_watch_point(unit_, -pcntLimit) != ESP_OK ||
        pcnt_unit_add_watch_point(unit_, pcntLimit) != ESP_OK ||
        pcnt_unit_enable(unit_) != ESP_OK) {
        close();
        return false;
    }
    enabled_ = true;
    if (pcnt_unit_clear_count(unit_) != ESP_OK || pcnt_unit_start(unit_) != ESP_OK) {
        close();
        return false;
    }
    running_ = true;
    if (captureTiming_) {
        capturePin_ = pin;
        minIntervalUs_ = (glitchFilterNs + 999U) / 1000U;
        attachInterruptArg(pin, onEdge, this, RISING);
    }
    return true;
}

bool Esp32PulseCounter::read(int& accumulatedCount) const {
    return running_ && pcnt_unit_get_count(unit_, &accumulatedCount) == ESP_OK;
}

void IRAM_ATTR Esp32PulseCounter::onEdge(void* arg) {
    auto& self = *static_cast<Esp32PulseCounter*>(arg);
    const auto now = static_cast<uint32_t>(esp_timer_get_time());
    portENTER_CRITICAL_ISR(&self.edgeLock_);
    auto& edge = self.edge_;
    const auto period = now - edge.lastUs;
    if (!edge.valid || period >= self.minIntervalUs_) {
        edge.periodUs = edge.valid ? period : 0;
        edge.lastUs = now;
        ++edge.edges;
        edge.valid = true;
    }
    portEXIT_CRITICAL_ISR(&self.edgeLock_);
}

EncoderEdge Esp32PulseCounter::timing() const {
    portENTER_CRITICAL(&edgeLock_);
    const auto result = edge_;
    portEXIT_CRITICAL(&edgeLock_);
    return result;
}

void Esp32PulseCounter::close() {
    if (capturePin_ >= 0) detachInterrupt(capturePin_);
    capturePin_ = -1;
    if (running_) pcnt_unit_stop(unit_);
    if (enabled_) pcnt_unit_disable(unit_);
    if (channel_) pcnt_del_channel(channel_);
    if (unit_) pcnt_del_unit(unit_);
    unit_ = nullptr;
    channel_ = nullptr;
    enabled_ = running_ = false;
}

StorageRead NvsCalibrationStore::read(CalibrationRecord& record) {
    nvs_handle_t handle;
    const auto opened = nvs_open(nvsNamespace, NVS_READONLY, &handle);
    if (opened == ESP_ERR_NVS_NOT_FOUND) return StorageRead::Missing;
    if (opened != ESP_OK) return StorageRead::Error;

    size_t size = 0;
    auto status = nvs_get_blob(handle, calibrationKey, nullptr, &size);
    if (status == ESP_OK && size == sizeof(record)) {
        status = nvs_get_blob(handle, calibrationKey, &record, &size);
    }
    nvs_close(handle);
    if (status == ESP_ERR_NVS_NOT_FOUND) return StorageRead::Missing;
    if (status != ESP_OK) return StorageRead::Error;
    return size == sizeof(record) ? StorageRead::Ok : StorageRead::WrongSize;
}

bool NvsCalibrationStore::write(const CalibrationRecord& record) {
    nvs_handle_t handle;
    if (nvs_open(nvsNamespace, NVS_READWRITE, &handle) != ESP_OK) return false;
    const bool saved = nvs_set_blob(handle, calibrationKey, &record, sizeof(record)) == ESP_OK
        && nvs_commit(handle) == ESP_OK;
    nvs_close(handle);
    return saved;
}
}
