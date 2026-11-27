#pragma once
#include <Arduino.h>

namespace config {
constexpr int LINE_COUNT = 4;
constexpr uint8_t LINE_MASK = 15;
// Measured lateral positions in cm: inner sensors +/-1, outer sensors +/-3.
constexpr int LINE_WEIGHT[LINE_COUNT] = {-3, -1, 1, 3};
constexpr float OUTER_SENSOR_CM = 3.0f;
constexpr float HARD_TURN_ERROR_CM = 2.0f;
constexpr uint32_t CENTER_GAP_MS = 120;
constexpr uint32_t LOST_TURN_MS = 250;
constexpr int RECOVERY_PWM = 120;
constexpr int HARD_TURN_PWM = 210;
constexpr int HARD_TURN_REVERSE_PWM = 135;
constexpr int MIN_PWM = 90;
constexpr int MAX_BASE_PWM = 180;
constexpr int MAX_MOTOR_PWM = 220;
constexpr int TURN_BOOST_PWM = 75; // Outer-wheel boost scaled by cm of error.
constexpr int DEFAULT_BASE_PWM = 135;
constexpr int START_BOOST_PWM = 190;
constexpr uint32_t START_BOOST_MS = 70;
constexpr int PWM_FREQUENCY = 1000;
constexpr int PWM_RESOLUTION = 8;
constexpr int PWM_RISE_STEP = 12;
constexpr int PWM_FALL_STEP = 20;
constexpr int MAX_CORRECTION = 90;
// PD error is lateral position in cm. Tune on the actual chassis.
constexpr float KP = 26.0f;
constexpr float KD = 0.15f; // Derivative per second, not per loop.
constexpr float ERROR_ALPHA = 0.5f;
constexpr float DERIVATIVE_ALPHA = 0.25f;
constexpr uint32_t CONTROL_MS = 10;
constexpr uint32_t DEBOUNCE_MS = 5;
constexpr uint32_t DEBUG_MS = 500;
constexpr uint32_t SERIAL_IDLE_MS = 20;
constexpr uint32_t MOTOR_TEST_MS = 700;
// Confirm with D. P0/P1 can change this at runtime while stopped.
constexpr bool DEFAULT_BLACK_HIGH = true;
constexpr bool INVERT_LEFT_MOTOR = false;
constexpr bool INVERT_RIGHT_MOTOR = false;
}
