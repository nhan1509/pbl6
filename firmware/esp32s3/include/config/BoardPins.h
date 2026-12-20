#pragma once
#include <array>
#include <cstddef>

namespace pbl6::board {
struct WheelPins { int enable, in1, in2; };
struct SonarPins { int trigger, echo; };

inline constexpr WheelPins leftMotor{4, 5, 6}, rightMotor{7, 8, 9};
inline constexpr std::array line{10, 11, 12, 13};
inline constexpr std::array sonar{SonarPins{14, 15}, SonarPins{16, 17}, SonarPins{18, 21}};
inline constexpr std::array encoder{39, 40};
inline constexpr std::array servo{1, 2};
inline constexpr std::array stepper{35, 36, 37, 47};
inline constexpr std::array limits{41, 42};
inline constexpr int spare = 48;
inline constexpr std::array nativeUsb{19, 20}; // D-, D+
inline constexpr std::array uart0{43, 44}; // TX, RX
inline constexpr int rgb = 38;
inline constexpr std::array reserved{spare, nativeUsb[0], nativeUsb[1], uart0[0], uart0[1], rgb};

constexpr bool availableOnN8R2(int pin) {
    return (pin >= 0 && pin <= 21) || (pin >= 35 && pin <= 48);
}

constexpr bool usable(int pin) {
    if (!availableOnN8R2(pin) || pin == 0 || pin == 3 || pin == 45 || pin == 46) return false;
    for (int fixed : reserved) {
        if (pin == fixed) return false;
    }
    return true;
}

template<std::size_t Size>
constexpr bool validAssignments(const std::array<int, Size>& pins) {
    for (std::size_t i = 0; i < Size; ++i) {
        if (!usable(pins[i])) return false;
        for (std::size_t j = 0; j < i; ++j) {
            if (pins[i] == pins[j]) return false;
        }
    }
    return true;
}

inline constexpr std::array assignments{
    leftMotor.enable, leftMotor.in1, leftMotor.in2,
    rightMotor.enable, rightMotor.in1, rightMotor.in2,
    line[0], line[1], line[2], line[3],
    sonar[0].trigger, sonar[0].echo, sonar[1].trigger, sonar[1].echo,
    sonar[2].trigger, sonar[2].echo, encoder[0], encoder[1], servo[0], servo[1],
    stepper[0], stepper[1], stepper[2], stepper[3], limits[0], limits[1],
};
static_assert(validAssignments(assignments), "Invalid ESP32-S3 N8R2 pin assignment");
}
