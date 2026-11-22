#include "core/RobotContext.h"

namespace pbl6 {
using namespace config;
MotionContext RobotContext::encoderMotionContext() {
  if (mode == MANUAL || mode == ABORTED || (targetLeftPWM == 0 && targetRightPWM == 0))
    return MotionContext::IDLE;
  if (mode != FOLLOW_LINE) return MotionContext::AVOID_PRECISE;
  if (recoveringLine) return MotionContext::LINE_RECOVERY;
  uint8_t pattern = (stable.l ? 4 : 0) | (stable.c ? 2 : 0) | (stable.r ? 1 : 0);
  switch (pattern) {
    case 2: return MotionContext::LINE_STRAIGHT;
    case 6: return MotionContext::GENTLE_LEFT;
    case 3: return MotionContext::GENTLE_RIGHT;
    case 4: return MotionContext::SHARP_LEFT;
    case 1: return MotionContext::SHARP_RIGHT;
    default: return MotionContext::LINE_AMBIGUOUS;
  }
}

}
