#pragma once
#include "core/RobotContext.h"

namespace pbl6 {

class Scheduler {
public:
  Scheduler(RobotContext &context) : ctx_(context) {}
  bool controlDue();
private:
  RobotContext &ctx_;


};
}
