#pragma once
#include <Arduino.h>

namespace pins {
constexpr uint8_t ENA = 25;
constexpr uint8_t IN1 = 26;
constexpr uint8_t IN2 = 27;
constexpr uint8_t ENB = 33;
constexpr uint8_t IN3 = 18;
constexpr uint8_t IN4 = 19;
// Physical left-to-right order when looking in the direction of travel.
// GPIO36 (VP) and GPIO39 (VN) are INPUT only, without internal pulls.
// Failed center sensor GPIO32 is disconnected and never read/configured.
constexpr uint8_t LINE[4] = {16, 36, 39, 17};
}
