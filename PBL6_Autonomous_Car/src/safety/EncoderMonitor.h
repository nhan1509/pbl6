#pragma once
#include "core/RobotContext.h"

namespace pbl6 {
class EncoderDriver;
class Logger;
class Telemetry;
class SafetyManager;
class EncoderMonitor {
public:
  EncoderMonitor(RobotContext &context, EncoderDriver &encoder, Logger &logger, Telemetry &telemetry, SafetyManager &safety) : ctx_(context), encoder_(encoder), logger_(logger), telemetry_(telemetry), safety_(safety) {}
  void updateWheelMonitor(WheelMonitor &wheel, uint32_t count, int target, int actual,
                        MotionContext context, bool insideCurve, float cmPerPulse, uint32_t now);
  bool checkEncoderStall(uint32_t now);
private:
  RobotContext &ctx_;
  EncoderDriver &encoder_;
  Logger &logger_;
  Telemetry &telemetry_;
  SafetyManager &safety_;

};
}
