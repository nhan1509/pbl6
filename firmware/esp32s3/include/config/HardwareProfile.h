#pragma once
#include <array>
#include <cstdint>

namespace pbl6::profile {
// Design values. Physical verification and NVS calibration are separate.
inline constexpr char GEOMETRY_STATUS[] = "NOMINAL";
inline constexpr char MOTOR_DRIVER[] = "L298N";
inline constexpr char SONAR_MODEL[] = "HC-SR04";
inline constexpr char SERVO_MODEL[] = "UNVERIFIED_POSITIONAL";
inline constexpr char Z_STEPPER_FAMILY[] = "28BYJ-48";
inline constexpr float WHEEL_DIAMETER_MM = 65.0f;
inline constexpr float WHEEL_RADIUS_MM = WHEEL_DIAMETER_MM / 2.0f;
inline constexpr float WHEEL_BASE_MM = 130.0f;
inline constexpr float LINE_SENSOR_OFFSET_MM = 100.0f;
inline constexpr float TRACK_CURVE_RADIUS_MM = 250.0f;
inline constexpr uint32_t ENCODER_LEFT_PPR = 20;
inline constexpr uint32_t ENCODER_RIGHT_PPR = 20;
inline constexpr double WHEEL_CIRCUMFERENCE_MM = WHEEL_DIAMETER_MM * 3.141592653589793;
inline constexpr double LEFT_MM_PER_PULSE = WHEEL_CIRCUMFERENCE_MM / ENCODER_LEFT_PPR;
inline constexpr double RIGHT_MM_PER_PULSE = WHEEL_CIRCUMFERENCE_MM / ENCODER_RIGHT_PPR;
inline constexpr std::array LINE_SENSOR_POSITIONS_MM{-37.5f, -7.5f, 7.5f, 37.5f};
inline constexpr float LINE_SENSOR_SPAN_MM = LINE_SENSOR_POSITIONS_MM.back() - LINE_SENSOR_POSITIONS_MM.front();
inline constexpr float LINE_WIDTH_MM = 30.0f;
inline constexpr float MARKER_BAR_LENGTH_MM = 80.0f;
inline constexpr float MARKER_BAR_WIDTH_MM = 30.0f;
inline constexpr float MARKER_BAR_GAP_MM = 35.0f; // Nominal edge-to-edge assumption.
inline constexpr bool MARKER_BAR_GAP_VERIFIED = false;
inline constexpr float MARKER_BAR_PITCH_MM = MARKER_BAR_WIDTH_MM + MARKER_BAR_GAP_MM;
inline constexpr std::array MARKER_LENGTHS_MM{
    MARKER_BAR_WIDTH_MM,
    MARKER_BAR_WIDTH_MM + MARKER_BAR_PITCH_MM,
    MARKER_BAR_WIDTH_MM + 2 * MARKER_BAR_PITCH_MM,
};
inline constexpr uint32_t SERVO_PWM_HZ = 50;
inline constexpr float SERVO_MIN_DEG = 0.0f;
inline constexpr float SERVO_MAX_DEG = 180.0f;
inline constexpr float PAN_PARK_DEG = 90.0f;
inline constexpr float TILT_PARK_DEG = 90.0f;
inline constexpr float Z_MECHANICAL_TRAVEL_MM = 200.0f;
inline constexpr bool Z_PARK_VERIFIED = false;
inline constexpr bool Z_LIMIT_PULLUP = true;
inline constexpr bool Z_LIMIT_ACTIVE_HIGH = true;
}
