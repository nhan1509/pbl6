#pragma once
#include <Arduino.h>

#define ENA 25
#define IN1 26
#define IN2 27
#define ENB 33
#define IN3 18
#define IN4 19
#define LINE_LEFT   16
#define LINE_INNER_LEFT 36
#define LINE_CENTER 32
#define LINE_INNER_RIGHT 39
#define LINE_RIGHT  17

namespace pbl6 { namespace gpio {
const uint8_t ENCODER_LEFT_PIN = 21;
const uint8_t ENCODER_RIGHT_PIN = 4;
const int BLACK_LEVEL = HIGH;
const uint8_t TRIG[3] = {23, 22, 13};
const uint8_t ECHO[3] = {34, 35, 14};
}}
