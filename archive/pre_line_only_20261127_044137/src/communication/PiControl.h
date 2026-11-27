#pragma once
#include "core/RobotContext.h"
namespace pbl6 {
class MotorDriver; class EncoderDriver; class UltrasonicSensor;
class RobotStateMachine; class CommandActions;
class PiControl {
public:
  PiControl(RobotContext& c, MotorDriver& m, EncoderDriver& e,
            UltrasonicSensor& s, RobotStateMachine& f, CommandActions& a)
    : ctx_(c), motor_(m), encoder_(e), sonar_(s), fsm_(f), actions_(a) {}
  bool handle(char* line);
  bool beforeControl();
  void hold(unsigned long ticket);
  bool quiet();
private:
  RobotContext& ctx_; MotorDriver& motor_; EncoderDriver& encoder_;
  UltrasonicSensor& sonar_; RobotStateMachine& fsm_; CommandActions& actions_;
};
}
