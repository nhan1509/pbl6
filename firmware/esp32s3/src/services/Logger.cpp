#include <Arduino.h>
#include <esp_psram.h>
#include "common/Version.h"
#include "config/BoardPins.h"
#include "services/Logger.h"

namespace pbl6 {
namespace {
const char* status(bool passed) { return passed ? "OK" : "ERROR"; }
}

void BootLogger::record(BootState state) {
    if (count_ < states_.size()) states_[count_++] = state;
}

void BootLogger::print(const BootResult& result) const {
    Serial0.println("----------------------------------------");
    for (std::size_t i = 0; i < count_; ++i) {
        Serial0.printf("state=%s\n", bootStateName(states_[i]));
    }
    const uint32_t flash = ESP.getFlashChipSize();
    const bool psramInitialized = esp_psram_is_initialized();
    const auto psram = psramInitialized ? esp_psram_get_size() : 0;
    Serial0.printf("board=%s chip=%s firmware=%s\n", boardTarget, ESP.getChipModel(), firmwareVersion);
    Serial0.printf("flash_bytes=%lu flash_check=%s psram_bytes=%lu psram_heap_bytes=%lu psram_init=%s psram_check=%s\n",
                   static_cast<unsigned long>(flash), status(flash == expectedFlashBytes),
                   static_cast<unsigned long>(psram), static_cast<unsigned long>(ESP.getPsramSize()),
                   psramInitialized ? "INITIALIZED" : "NOT_INITIALIZED",
                   status(psramInitialized && psram == expectedPsramBytes));
    Serial0.printf("configuration=%s gpio_validation=%s pwm_routes=%s motion=%s\n",
                   configStatusName(result.config), status(board::validAssignments(board::assignments)),
                   status(validPwmRoutes(pwmRoutes)), result.motionLocked ? "LOCKED" : "ERROR");
    Serial0.printf("hal_gpio_init motor=%s servo=%s stepper=%s sonar_trigger=%s line=%s sonar_echo=%s limit=%s\n",
                   status(result.motorLow), status(result.servoInput), status(result.stepperLow),
                   status(result.sonarTriggerLow), result.driveOnly ? "DISABLED" : status(result.lineInput),
                   result.driveOnly ? "DISABLED" : status(result.sonarEchoInput),
                   status(result.limitInput));
    Serial0.printf("hal_pcnt_init=%s self_test_pcnt_snapshot=%s pwm_attach=NOT_REQUESTED hardware=PENDING_HARDWARE\n",
                   status(result.encodersInitialized), status(result.snapshotStatus == EncoderStatus::Ok));
    Serial0.println("----------------------------------------");
}
}
