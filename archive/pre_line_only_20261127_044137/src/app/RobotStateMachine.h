#pragma once
#include "core/RobotContext.h"

namespace pbl6 {
class MotionController;
class LineController;
class MotorDriver;
class EncoderDriver;
class Logger;
class RobotStateMachine {
public:
  RobotStateMachine(RobotContext &context, MotionController &motion, LineController &lineControl, MotorDriver &motor, EncoderDriver &encoder, Logger &logger) : ctx_(context), motion_(motion), lineControl_(lineControl), motor_(motor), encoder_(encoder), logger_(logger) {}
  void setMode(Mode m, const char *reason = "STATE_TRANSITION");
private:
  RobotContext &ctx_;
  MotionController &motion_;
  LineController &lineControl_;
  MotorDriver &motor_;
  EncoderDriver &encoder_;
  Logger &logger_;

};
}
