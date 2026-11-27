#include <Arduino.h>
#include <esp_system.h>

namespace {
uint32_t lastReport = 0;
const char *resetName(esp_reset_reason_t reason) {
  switch (reason) {
    case ESP_RST_POWERON: return "POWERON";
    case ESP_RST_EXT: return "EXTERNAL";
    case ESP_RST_SW: return "SOFTWARE";
    case ESP_RST_PANIC: return "PANIC";
    case ESP_RST_INT_WDT: return "INTERRUPT_WATCHDOG";
    case ESP_RST_TASK_WDT: return "TASK_WATCHDOG";
    case ESP_RST_WDT: return "WATCHDOG";
    case ESP_RST_BROWNOUT: return "BROWNOUT";
    default: return "OTHER";
  }
}
}

// UART0 only. No sensor, motor, encoder, Wi-Fi or Pi initialization.
void setup() {
  Serial.begin(115200);
  delay(200);
  const esp_reset_reason_t reason = esp_reset_reason();
  Serial.printf("\n[DIAG BOOT] reason=%d (%s)\n", (int)reason, resetName(reason));
  Serial.println("Serial-only diagnostic. Expect increasing uptime once per second.");
}

void loop() {
  const uint32_t now = millis();
  if (now - lastReport >= 1000) {
    lastReport = now;
    Serial.printf("[DIAG ALIVE] uptime_ms=%lu free_heap=%lu\n",
                  (unsigned long)now, (unsigned long)ESP.getFreeHeap());
  }
  if (Serial.available()) {
    const int c = Serial.read();
    if (c != '\r' && c != '\n') Serial.printf("[DIAG RX] byte=%d\n", c);
  }
  delay(1);
}
