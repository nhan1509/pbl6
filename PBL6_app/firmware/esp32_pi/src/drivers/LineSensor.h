#pragma once
#include "core/RobotContext.h"

namespace pbl6 {

class LineSensor {
public:
  LineSensor(RobotContext &context) : ctx_(context) {}
  Sensors readRaw();
  void updateLine();
  void beginLine();
private:
  RobotContext &ctx_;


};
}
