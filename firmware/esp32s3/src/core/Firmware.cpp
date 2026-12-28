#include <Arduino.h>
#include <algorithm>
#include <array>
#include <cinttypes>
#include <cstdio>
#include <cstring>
#include <driver/usb_serial_jtag.h>
#include <esp_random.h>
#include <esp_task_wdt.h>
#include <esp_timer.h>
#include "communication/MotionLink.h"
#include "communication/SerialChannels.h"
#include "communication/UsbPresence.h"
#include "config/DriveCalibration.h"
#include "core/BootSequence.h"
#include "core/Firmware.h"
#include "hal/Esp32Hardware.h"
#include "services/Logger.h"
#ifdef PBL6_PTZ
#include "ptz/LimitDiagnostics.h"
#include "ptz/PTZProtocol.h"
#endif

namespace pbl6 {
namespace {
Esp32Io io;
drive::DrivePermit permit;
#ifdef PBL6_PTZ
namespace head = ptz::hw;
head::OutputPermit outputs(permit);
PwmResources pwm(io, outputs, head::installed.pwmHz);
#else
const MotionPermit& outputs = permit;
PwmResources pwm(io, permit);
#endif
MotorDriver motor(io, pwm);
MotorCommandArbiter motorArbiter(motor, permit);
ServoDriver servo(io, pwm, outputs);
StepperDriver stepper(io, outputs);
GpioUltrasonic sonar(io);
LineSensor line(io);
LimitSwitch lower(io, board::limits[0]), upper(io, board::limits[1]);
Esp32PulseCounter leftCounter(true), rightCounter(true);
EncoderDriver encoder(leftCounter, rightCounter);
#if defined(PBL6_EXPERIMENTAL_CORNER)
drive::DriveController driveController(motorArbiter, permit, encoder, drive::experimentalDriveConfig);
#elif defined(PBL6_PWM_FIELD)
drive::DriveController driveController(motorArbiter, permit, encoder, drive::fieldDriveConfig);
#elif defined(PBL6_PWM_LIFTED)
drive::DriveController driveController(motorArbiter, permit, encoder, drive::liftedDriveConfig);
#else
drive::DriveController driveController(motorArbiter, permit, encoder, drive::serialDriveConfig);
#endif
NvsCalibrationStore nvs;
ConfigStorage storage(nvs);
BootLogger logger;
#if defined(PBL6_PTZ)
link::UsbPresence usbPresence{link::ptzUsbGraceUs};
#elif defined(PBL6_PWM_LIFTED) || defined(PBL6_PWM_FIELD)
link::UsbPresence usbPresence{link::liftedUsbGraceUs};
#else
link::UsbPresence usbPresence;
#endif
bool usbReady = false, watchdogReady = false;

struct UsbFrame {
    std::array<uint8_t, serial_v1::max_frame> bytes{};
    std::size_t length = 0, sent = 0;
};
std::array<UsbFrame, 8> txQueue{};
unsigned txHead = 0, txSize = 0;
uint32_t rxBytes = 0, rxFrames = 0, txFrames = 0, txDropped = 0, lastTrace = 0;
uint32_t usbRecovered = 0, usbDisconnected = 0, armedUsbRecovered = 0;
std::array<uint32_t, 7> lastTraceCounts{};

void writeFrame(std::string_view frame) {
    if (frame.size() > serial_v1::max_frame || txSize == txQueue.size()) {
        ++txDropped;
        return;
    }
    auto& queued = txQueue[(txHead + txSize) % txQueue.size()];
    std::memcpy(queued.bytes.data(), frame.data(), frame.size());
    queued.length = frame.size();
    queued.sent = 0;
    ++txSize;
}

#ifdef PBL6_PTZ
struct HeadFrame {
    char data[head::PTZTelemetry::capacity]{};
    size_t length = 0, sent = 0;
};
std::array<HeadFrame, 6> headTx{};
unsigned headIndex = 0, headSize = 0;
bool enqueueHead(std::string_view line) {
    if (headSize == headTx.size() || line.size() > sizeof headTx[0].data) return false;
    auto& item = headTx[(headIndex + headSize++) % headTx.size()];
    std::memcpy(item.data, line.data(), line.size());
    item.length = line.size();
    item.sent = 0;
    return true;
}
head::PTZController cameraHead(head::installed, outputs, servo, stepper);
#ifdef PBL6_MISSION_PTZ
head::PTZCommandHandler headCommands(cameraHead, enqueueHead, [] { return !permit.allows(Actuator::Drive); });
#else
head::PTZCommandHandler headCommands(cameraHead, enqueueHead);
#endif
head::LineRouter router;
head::LimitDiagnostics limitDisplay(lower, upper);
bool observeLimits = false;

void traceLimits(uint32_t now) {
    if (!observeLimits) return;
    char line[96];
    const int n = limitDisplay.tick(now, line, sizeof line);
    if (n && Serial0.availableForWrite() >= n)
        Serial0.write(reinterpret_cast<const uint8_t*>(line), n);
}

void disconnectHead() {
    headCommands.disconnect();
    router.reset();
    headIndex = headSize = 0;
}
#endif

void drainUsb() {
    if (!usbPresence.connected()) return;
#ifdef PBL6_PTZ
    // Never interleave bytes. Prefer vehicle traffic at every frame boundary.
    if (headSize && (!txSize || headTx[headIndex].sent)) {
        auto& item = headTx[headIndex];
        const auto count = std::min(item.length - item.sent, std::size_t{64});
        const int n = usb_serial_jtag_write_bytes(item.data + item.sent, count, 0);
        if (n > 0) item.sent += n;
        if (item.sent == item.length) {
            headIndex = (headIndex + 1) % headTx.size();
            --headSize;
        }
        return;
    }
#endif
    if (!txSize) return;
    auto& frame = txQueue[txHead];
    const auto bytes = std::min(frame.length - frame.sent, std::size_t{64});
    const int written = usb_serial_jtag_write_bytes(frame.bytes.data() + frame.sent, bytes, 0);
    if (written <= 0) return;
    frame.sent += static_cast<std::size_t>(written);
    if (frame.sent == frame.length) {
        txHead = (txHead + 1) % txQueue.size();
        --txSize;
        ++txFrames;
    }
}

void traceUsb(uint32_t now) {
    const std::array counters{rxBytes, rxFrames, txFrames, txDropped, usbRecovered, usbDisconnected,
                              armedUsbRecovered};
    if (now - lastTrace < 500000 || counters == lastTraceCounts) return;
    char line[160];
    const int length = std::snprintf(line, sizeof(line),
                                    "phase5_usb rx=%" PRIu32 " valid=%" PRIu32
                                    " tx=%" PRIu32 " dropped=%" PRIu32 " queued=%u"
                                    " recovered=%" PRIu32 " disconnects=%" PRIu32
                                    " armed_recovered=%" PRIu32 "\r\n",
                                    rxBytes, rxFrames, txFrames, txDropped, txSize, usbRecovered,
                                    usbDisconnected, armedUsbRecovered);
    if (length <= 0 || length >= static_cast<int>(sizeof(line)) || Serial0.availableForWrite() < length) return;
    Serial0.write(reinterpret_cast<const uint8_t*>(line), length);
    lastTraceCounts = counters;
    lastTrace = now;
}

link::MotionLink& motionLink() {
#if defined(PBL6_SERIAL_BENCH)
    constexpr bool bench = true;
#else
    constexpr bool bench = false;
#endif
#if defined(PBL6_PWM_LIFTED) || defined(PBL6_PWM_FIELD)
    constexpr bool pwmEnabled = true;
#else
    constexpr bool pwmEnabled = false;
#endif
#if defined(PBL6_PWM_FIELD)
    constexpr bool pwmField = true;
#else
    constexpr bool pwmField = false;
#endif
#if defined(PBL6_EXPERIMENTAL_CORNER)
    constexpr bool experimental = true;
#else
    constexpr bool experimental = false;
#endif
#if defined(PBL6_MISSION)
    constexpr bool mission = true;
#else
    constexpr bool mission = false;
#endif
    static link::MotionLink link(driveController, writeFrame, bench, esp_random(), pwmEnabled, pwmField, experimental, mission);
    return link;
}

uint32_t nowUs() { return static_cast<uint32_t>(esp_timer_get_time()); }

bool startWatchdog() {
    const esp_task_wdt_config_t settings{1000, 0, true};
    const auto status = esp_task_wdt_status(nullptr);
    const auto ready = status == ESP_ERR_INVALID_STATE
        ? esp_task_wdt_init(&settings) : esp_task_wdt_reconfigure(&settings);
    return ready == ESP_OK &&
           (esp_task_wdt_status(nullptr) == ESP_OK || esp_task_wdt_add(nullptr) == ESP_OK);
}
}

void initializeFirmware() {
    BootSequence boot(motorArbiter, servo, stepper, sonar, line, lower, upper, encoder, storage, permit);
    const auto result = boot.run([](BootState state) { logger.record(state); }, true, drive::encoderGlitchNs);
    startSerialChannels();
    usb_serial_jtag_driver_config_t usbConfig{};
    usbConfig.rx_buffer_size = 512;
    usbConfig.tx_buffer_size = 512;
    usbReady = usb_serial_jtag_driver_install(&usbConfig) == ESP_OK;
    logger.print(result);
    Serial0.println(usbReady ? "phase5_usb_driver=IDF_JTAG ready=1" : "phase5_usb_driver=IDF_JTAG ready=0");
    watchdogReady = startWatchdog();
#ifdef PBL6_PTZ
    const auto& cfg = head::installed;
    // Only observe the boot inputs when the hardware profile cannot authorize PTZ.
    observeLimits = !cfg.valid() && !cfg.manualValid() && result.limitInput && result.motionLocked && result.motorLow &&
                    result.servoInput && result.stepperLow && watchdogReady;
    const bool inputs = (cfg.valid() || cfg.manualValid()) &&
        io.switchInput(board::limits[0], cfg.lower.pull == head::Pull::Up) &&
        io.switchInput(board::limits[1], cfg.upper.pull == head::Pull::Up) && result.limitInput;
    cameraHead.begin(inputs && result.motionLocked && result.motorLow &&
                     result.stepperLow && result.servoInput && usbReady && watchdogReady);
    motionLink().onEmergency([] { headCommands.emergency(); });
#ifdef PBL6_MISSION_PTZ
    motionLink().onArmGuard([] { return cameraHead.driveAllowed(); });
#endif
#endif
    driveController.begin(usbReady && watchdogReady && result.motionLocked && result.motorLow && result.servoInput &&
                          result.stepperLow && result.sonarTriggerLow && result.encodersInitialized &&
                          result.snapshotStatus == EncoderStatus::Ok, nowUs());
}

void runFirmware() {
    auto& link = motionLink();
    std::array<uint8_t, 64> received{};
#ifdef PBL6_PTZ
    // PTZ can be armed while the vehicle remains locked. Apply the short
    // SOF filter to the shared USB session even before the first pulse.
    const bool armed = link.armed() || cameraHead.requiresLink();
#else
    const bool armed = link.armed();
#endif
    const bool hasSof = usbReady && usb_serial_jtag_is_connected();
    // During a missing-SOF window, do not consume buffered commands that
    // could renew the motion lease. Keep ticking the independent timeouts.
    const int bytes = usbReady && (hasSof || !armed)
        ? usb_serial_jtag_read_bytes(received.data(), received.size(), 0) : 0;
    const bool present = hasSof || bytes > 0;
    const auto transition = usbPresence.update(nowUs(), present, armed);
    if (transition == link::UsbTransition::Disconnected) {
        link.disconnect();
#ifdef PBL6_PTZ
        disconnectHead();
#endif
        txHead = txSize = 0;
        ++usbDisconnected;
    } else if (transition == link::UsbTransition::Connected) {
        link.connect();
    } else if (transition == link::UsbTransition::Recovered) {
        ++usbRecovered;
        if (armed) ++armedUsbRecovered;
    }
    link.tick(nowUs());
#ifdef PBL6_PTZ
    cameraHead.sample(nowUs(), lower.rawLevel(), upper.rawLevel());
    router.beginBatch();
#endif
    for (int i = 0; usbPresence.connected() && i < bytes; ++i) {
        ++rxBytes;
#ifdef PBL6_PTZ
        if (!router.vehicle(static_cast<char>(received[i]), headCommands, nowUs())) continue;
#endif
        if (link.feed(static_cast<char>(received[i]), nowUs())) ++rxFrames;
    }
#ifdef PBL6_PTZ
    cameraHead.sample(nowUs(), lower.rawLevel(), upper.rawLevel());
    headCommands.tick(nowUs());
#endif
    if (hasSof || !armed) drainUsb();
    traceUsb(nowUs());
#ifdef PBL6_PTZ
    traceLimits(nowUs());
#endif
    if (watchdogReady && esp_task_wdt_reset() != ESP_OK) {
        watchdogReady = false;
#ifdef PBL6_PTZ
        observeLimits = false;
        disconnectHead();
        cameraHead.begin(false);
#endif
        driveController.begin(false, nowUs());
        link.disconnect();
        txHead = txSize = 0;
        usbPresence.reset();
    }
}
}
