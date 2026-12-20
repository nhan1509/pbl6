#pragma once
#include "core/RobotContext.h"

namespace pbl6 {

class Logger {
public:
  Logger(RobotContext &context) : ctx_(context) {}
  void printSeparator();
  void beginLog(const char *title, LogLevel level = LogLevel::INFO);
  void endLog();
  void logMessage(const char *title, const char *message);
  void logControlAction();
  const char * modeName(Mode m);
  void logStateChange(Mode from, Mode to, const char *reason);
  const char * motionContextName(MotionContext context);
  const char * wheelStatusName(WheelMotionStatus status);
  void setMinimumLevel(LogLevel level) { minimum_ = level; }
  void log(LogLevel level, const char *title, const char *message);
  template<typename... Args> void printf(const char *format, Args... args) { if(groupEnabled_) Serial.printf(format,args...); }
  void println(const char *message) { if(groupEnabled_) Serial.println(message); }

private:
  RobotContext &ctx_;

  const char *logControlAction_lastPrinted = "";
  uint32_t logControlAction_lastPrintedAt = 0;
  LogLevel minimum_ = LogLevel::DEBUG;
  bool groupEnabled_ = true;
};
}
