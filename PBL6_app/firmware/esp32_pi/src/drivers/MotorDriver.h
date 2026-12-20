#pragma once
#include "core/RobotContext.h"

namespace pbl6 {

class MotorDriver {
public:
  MotorDriver(RobotContext &context) : ctx_(context) {}
  static int normalizePWM(int pwm);
  void setMotor(int a, int b, int en, int pwm);
  void applyMotorPWM(int left, int right);
  void drive(int left, int right);
  void stopMotors();
  void beginPins();
  void beginPWM();
private:
  RobotContext &ctx_;


};
}
