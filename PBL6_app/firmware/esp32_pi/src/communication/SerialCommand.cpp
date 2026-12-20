#include "communication/SerialCommand.h"
#include "communication/Telemetry.h"
#include "communication/Logger.h"
#include "PinConfig.h"
#include <string.h>

namespace pbl6 {
using namespace config;
using namespace gpio;

bool SerialCommand::isNumber(const String &s) {
  if (!s.length()) {
    return false;
  }

  for (unsigned i = 0; i < s.length(); i++) {
    if (!isDigit(s[i])) {
      return false;
    }
  }

  return true;
}

void SerialCommand::handleCommand(String cmd) {
  cmd.trim(); cmd.toUpperCase();
  if(actions_.piCommandsOnly() && !(cmd=="S") && !(cmd=="M") && !(cmd=="D") && !(cmd=="E")) {
    logger_.logMessage("LOCKED", "PI_MODE: use Pi RUN/HOLD; legacy drive disabled");return;
  }
  if (cmd == "S" || cmd == "M") actions_.commandStop();
  else if (cmd == "A") actions_.commandAuto();
  else if (cmd == "D") telemetry_.printDebugSnapshot();
  else if (cmd == "E") { logger_.beginLog("ENCODER"); telemetry_.printEncoders(); logger_.endLog(); }
  else if (cmd == "Z") actions_.commandZero();
  else if (cmd == "F" || cmd == "B" || cmd == "L" || cmd == "R") actions_.commandManual(cmd[0]);
  else if (isNumber(cmd) && cmd.toInt() <= 255) actions_.commandSpeed(cmd.toInt());
  else logger_.logMessage("COMMAND", "UNKNOWN COMMAND");
}

void SerialCommand::pollSerialCommands() {



  auto dispatch = [&]() {
    if (pollSerialCommands_overflow) logger_.logMessage("COMMAND", "COMMAND_TOO_LONG");
    else if (pollSerialCommands_length) { pollSerialCommands_buffer[pollSerialCommands_length] = '\0'; if(!actions_.commandPi(pollSerialCommands_buffer)) handleCommand(String(pollSerialCommands_buffer)); }
    pollSerialCommands_length = 0; pollSerialCommands_overflow = false;
  };
  // Bounded parsing; never wait synchronously for a newline.
  for (int budget = 0; budget < 16 && Serial.available(); budget++) {
    char c = (char)Serial.read();
    pollSerialCommands_lastByteAt = millis();
    if (c == '\n' || c == '\r') dispatch();
    else if (pollSerialCommands_length < sizeof(pollSerialCommands_buffer) - 1) pollSerialCommands_buffer[pollSerialCommands_length++] = c;
    else pollSerialCommands_overflow = true;
  }
  if ((pollSerialCommands_length || pollSerialCommands_overflow) && millis() - pollSerialCommands_lastByteAt >= 20) dispatch();
}

void SerialCommand::beginSerial() {
  Serial.setTxBufferSize(4096); Serial.begin(115200); Serial.setTimeout(20);
}

}
