#pragma once
#include "core/RobotContext.h"

namespace pbl6 {
class EncoderDriver;
class MotorDriver;
class MotionController {
public:
  MotionController(RobotContext &context, EncoderDriver &encoder, MotorDriver &motor) : ctx_(context), encoder_(encoder), motor_(motor) {}
  void resetWheelMonitoring();
  float phaseLeftCm();
  float phaseRightCm();
  float phaseDistanceCm();
  float turnWheelCm();
  bool turnReached();
  void resetEncoderPhase();
  int rampPWM(int now, int target);
  void smoothDrive(int left, int right);
  bool encoderMove(float leftCm, float rightCm, int pwm);
  void turnAway(int pwm);
  void turnToward(int pwm);
  float edgeBodyMarginCm();
private:
  RobotContext &ctx_;
  EncoderDriver &encoder_;
  MotorDriver &motor_;

};
}
