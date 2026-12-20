#pragma once
#include "core/RobotContext.h"

namespace pbl6 {
class Logger;
class EncoderDriver;
class MotionController;
class UltrasonicSensor;
class LineSensor;
class Telemetry {
public:
  Telemetry(RobotContext &context, Logger &logger, EncoderDriver &encoder, MotionController &motion, UltrasonicSensor &sonarDriver, LineSensor &lineSensor) : ctx_(context), logger_(logger), encoder_(encoder), motion_(motion), sonarDriver_(sonarDriver), lineSensor_(lineSensor) {}
  void printWheelMonitor(const char *name, const WheelMonitor &wheel, int target, int actual);
  void printEncoderMonitoring();
  void logEncoderMonitorChanges();
  void printEncoders();
  void printSonar(uint8_t i, const char *name);
  void logSonarStatus(bool grouped = true);
  void printDebugSnapshot();
  RobotSnapshot snapshot() const;

private:
  RobotContext &ctx_;
  Logger &logger_;
  EncoderDriver &encoder_;
  MotionController &motion_;
  UltrasonicSensor &sonarDriver_;
  LineSensor &lineSensor_;
  WheelMotionStatus logEncoderMonitorChanges_leftPrinted = WheelMotionStatus::WHEEL_IDLE;
  WheelMotionStatus logEncoderMonitorChanges_rightPrinted = WheelMotionStatus::WHEEL_IDLE;
  MotionContext logEncoderMonitorChanges_contextPrinted = MotionContext::IDLE;
  uint32_t logEncoderMonitorChanges_lastPrintedAt = 0;
  uint32_t printDebugSnapshot_lastDebugAt = 0;
  bool printDebugSnapshot_debugPrinted = false;
};
}
