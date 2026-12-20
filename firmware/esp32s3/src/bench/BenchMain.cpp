#include <Arduino.h>
#include <esp_task_wdt.h>
#include <esp_timer.h>
#include <algorithm>
#include <cstring>
#ifdef PBL6_PAN_BENCH
#include "bench/PanConsole.h"
#else
#include "bench/DriveConsole.h"
#endif
#include "communication/SerialChannels.h"
#include "config/DriveCalibration.h"
#include "core/BootSequence.h"
#include "hal/Esp32Hardware.h"
#include "services/Logger.h"

namespace {
using namespace pbl6;
using namespace pbl6::bench;
using namespace pbl6::drive;

Esp32Io io;
#ifdef PBL6_PAN_BENCH
PanPermit permit;
PwmResources pwm(io, permit, pan::hz);
#else
DrivePermit permit;
PwmResources pwm(io, permit);
#endif
MotorDriver motor(io, pwm);
MotorCommandArbiter arbiter(motor, permit);
ServoDriver servo(io, pwm, permit);
StepperDriver stepper(io, permit);
GpioUltrasonic sonar(io);
LineSensor line(io);
LimitSwitch lower(io, board::limits[0]), upper(io, board::limits[1]);
Esp32PulseCounter leftCounter(true), rightCounter(true);
EncoderDriver encoder(leftCounter, rightCounter);
#ifndef PBL6_PAN_BENCH
DriveController driveController(arbiter, permit, encoder, benchDriveConfig);
#endif
NvsCalibrationStore nvs;
ConfigStorage storage(nvs);
BootLogger logger;

// Bounded UART queue. Congested diagnostic output never delays a stop.
constexpr std::string_view separator = "\r\n----------------------------------------\r\n";
struct Group {
    std::array<char, 660> bytes{};
    std::size_t length = 0;
    std::size_t sent = 0;
};
std::array<Group, 4> queue{};
unsigned head = 0, count = 0;

void enqueue(std::string_view message) {
    if (count == queue.size() || message.size() + separator.size() > queue.front().bytes.size()) return;
    auto& group = queue[(head + count) % queue.size()];
    std::memcpy(group.bytes.data(), message.data(), message.size());
    std::memcpy(group.bytes.data() + message.size(), separator.data(), separator.size());
    group.length = message.size() + separator.size();
    group.sent = 0;
    ++count;
}

void drainUart() {
    if (!count) return;
    auto& group = queue[head];
    const int capacity = Serial0.availableForWrite();
    if (capacity <= 0) return;
    const auto chunk = std::min(std::size_t(capacity), group.length - group.sent);
    group.sent += Serial0.write(reinterpret_cast<const uint8_t*>(group.bytes.data() + group.sent), chunk);
    if (group.sent == group.length) {
        head = (head + 1) % queue.size();
        --count;
    }
}

#ifdef PBL6_PAN_BENCH
PanConsole console(permit, servo, lower, upper, enqueue);
#else
DriveConsole console(driveController, benchDriveConfig, enqueue);
#endif

bool watchdogReady = false;

bool startWatchdog() {
    const esp_task_wdt_config_t config{1000, 0, true};
    const auto status = esp_task_wdt_status(nullptr);
    const auto setup = status == ESP_ERR_INVALID_STATE
        ? esp_task_wdt_init(&config) : esp_task_wdt_reconfigure(&config);
    return setup == ESP_OK &&
           (esp_task_wdt_status(nullptr) == ESP_OK || esp_task_wdt_add(nullptr) == ESP_OK);
}

uint32_t nowUs() { return static_cast<uint32_t>(esp_timer_get_time()); }
}

void setup() {
    BootSequence boot(arbiter, servo, stepper, sonar, line, lower, upper, encoder, storage, permit);
    const auto result = boot.run([](BootState state) { logger.record(state); }, true, encoderGlitchNs);
    startSerialChannels();
    logger.print(result);
    watchdogReady = startWatchdog();
#ifdef PBL6_PAN_BENCH
    console.begin(watchdogReady && result.motionLocked && result.motorLow && result.servoInput &&
                  result.stepperLow && result.sonarTriggerLow && result.limitInput &&
                  result.encodersInitialized && result.snapshotStatus == EncoderStatus::Ok);
#else
    driveController.begin(watchdogReady && result.motionLocked && result.motorLow && result.servoInput &&
                          result.stepperLow && result.sonarTriggerLow && result.encodersInitialized &&
                          result.snapshotStatus == EncoderStatus::Ok, nowUs());
#endif
    enqueue(watchdogReady ? "task_watchdog=ARMED" : "task_watchdog=ERROR motion=LOCKED");
}

void loop() {
    console.tick(nowUs());
    for (unsigned count = 0; count < 32 && Serial0.available(); ++count) {
        const uint32_t now = nowUs();
        console.tick(now);
        const int byte = Serial0.read();
        if (byte >= 0) console.feed(static_cast<char>(byte), now);
    }
    drainUart();
    if (watchdogReady && esp_task_wdt_reset() != ESP_OK) {
        watchdogReady = false;
#ifdef PBL6_PAN_BENCH
        console.begin(false);
#else
        driveController.begin(false, nowUs());
#endif
    }
}
