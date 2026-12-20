#include <Arduino.h>
#include <esp_arduino_version.h>
#include <sdkconfig.h>
#include "common/Version.h"
#include "config/BoardPins.h"
#include "communication/SerialChannels.h"

static_assert(ESP_ARDUINO_VERSION == ESP_ARDUINO_VERSION_VAL(3, 3, 3));
#if !defined(CONFIG_IDF_TARGET_ESP32S3) || !defined(BOARD_HAS_PSRAM) || \
    !CONFIG_SPIRAM_MODE_QUAD || !CONFIG_ESPTOOLPY_FLASHMODE_QIO || \
    ARDUINO_USB_MODE != 1 || ARDUINO_USB_CDC_ON_BOOT != 1
#error This firmware requires ESP32-S3 N8R2 with native USB CDC and PSRAM enabled
#endif

namespace pbl6 {
void startSerialChannels() {
#ifdef PBL6_BENCH
    // The legacy motor bench keeps its Arduino CDC configuration.
    Serial.begin(debugBaud);
#endif
    Serial0.begin(debugBaud, SERIAL_8N1, board::uart0[1], board::uart0[0]);
}
}
