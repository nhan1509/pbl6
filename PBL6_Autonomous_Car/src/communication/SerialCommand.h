#pragma once
#include "core/RobotContext.h"

namespace pbl6 {
class Telemetry;
class Logger;
class CommandActions {
public:
  virtual ~CommandActions() = default;
  virtual bool commandPi(char*) { return false; }
  virtual bool piCommandsOnly() const { return false; }
  virtual void commandStop() = 0;
  virtual void commandAuto() = 0;
  virtual void commandManual(char command) = 0;
  virtual void commandZero() = 0;
  virtual void commandSpeed(int speed) = 0;
};
class SerialCommand {
public:
  SerialCommand(RobotContext &context, Telemetry &telemetry, Logger &logger, CommandActions &actions) : ctx_(context), telemetry_(telemetry), logger_(logger), actions_(actions) {}
  bool isNumber(const String &s);
  void handleCommand(String cmd);
  void pollSerialCommands();
  void beginSerial();
private:
  RobotContext &ctx_;
  Telemetry &telemetry_;
  Logger &logger_;
  char pollSerialCommands_buffer[32];
  uint8_t pollSerialCommands_length = 0;
  bool pollSerialCommands_overflow = false;
  uint32_t pollSerialCommands_lastByteAt = 0;
  CommandActions &actions_;
};
}
