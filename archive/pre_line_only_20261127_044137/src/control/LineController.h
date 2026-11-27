#pragma once
#include "core/RobotContext.h"

namespace pbl6 {
class MotionController;
class MotorDriver;
class LineController {
public:
  LineController(RobotContext &context, MotionController &motion, MotorDriver &motor) : ctx_(context), motion_(motion), motor_(motor) {}
  void resetLineController();
  void followLine(int speed, int pwmCap = 255);
private:
  void driveLinePWM(int left, int right, int pwmCap);
  RobotContext &ctx_;
  MotionController &motion_;
  MotorDriver &motor_;

};
}
