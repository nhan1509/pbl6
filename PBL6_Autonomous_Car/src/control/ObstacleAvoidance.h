#pragma once
#include "core/RobotContext.h"

namespace pbl6 {
class MotorDriver;
class SafetyManager;
class UltrasonicSensor;
class Logger;
class RobotStateMachine;
class MotionController;
class ObstacleAvoidance {
public:
  ObstacleAvoidance(RobotContext &context, MotorDriver &motor, SafetyManager &safety, UltrasonicSensor &sonarDriver, Logger &logger, RobotStateMachine &fsm, MotionController &motion) : ctx_(context), motor_(motor), safety_(safety), sonarDriver_(sonarDriver), logger_(logger), fsm_(fsm), motion_(motion) {}
  void updateAvoidance(uint32_t now);
private:
  RobotContext &ctx_;
  MotorDriver &motor_;
  SafetyManager &safety_;
  UltrasonicSensor &sonarDriver_;
  Logger &logger_;
  RobotStateMachine &fsm_;
  MotionController &motion_;

};
}
