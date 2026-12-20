#pragma once
#include <stdint.h>

namespace bench {
constexpr uint16_t servo_center_us = 1500;
constexpr uint16_t servo_offset_us = 100;
constexpr uint32_t servo_period_us = 20000;
constexpr uint8_t servo_pulses = 20;

constexpr uint8_t z_steps_per_command = 4;
constexpr uint32_t z_step_interval_us = 15000;
}
