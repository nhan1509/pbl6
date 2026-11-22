#pragma once
#include "core/RobotContext.h"

namespace pbl6 {
class MotionController;
class MotorDriver;
class RobotStateMachine;
class Logger;
class UltrasonicSensor;
class EncoderDriver;
class SafetyManager {
public:
  SafetyManager(RobotContext &context, MotionController &motion, MotorDriver &motor, RobotStateMachine &fsm, Logger &logger, UltrasonicSensor &sonarDriver, EncoderDriver &encoder) : ctx_(context), motion_(motion), motor_(motor), fsm_(fsm), logger_(logger), sonarDriver_(sonarDriver), encoder_(encoder) {}
  void abortAvoid(const char *reason);
  float sideOffset(uint8_t side);
  bool sidesClear(float extra = 0.0f);
  bool avoidanceClearance(bool frontSafe);
  void resetSideChecks();
  bool freshSidesReady();
  bool waitForClearance(bool clear, uint32_t now);
  bool waitForMotorSettle(uint32_t now);
  bool checkTurnEncoderAgreement();
  bool checkCollisionAndAvoidLimits(uint32_t now);
private:
  RobotContext &ctx_;
  MotionController &motion_;
  MotorDriver &motor_;
  RobotStateMachine &fsm_;
  Logger &logger_;
  UltrasonicSensor &sonarDriver_;
  EncoderDriver &encoder_;

};
}
