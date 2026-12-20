#pragma once

namespace board {
constexpr unsigned long baud = 115200;
constexpr int ena = 25, in1 = 26, in2 = 27;
constexpr int enb = 33, in3 = 18, in4 = 19;
constexpr int line[] = {16, 17, 21, 32};
struct SonarPins { int trigger; int echo; };
constexpr SonarPins front{23, 34}, left{22, 35}, right{13, 14};
constexpr int encoder_left = 36, encoder_right = 39;
constexpr int spare = 4;
}
