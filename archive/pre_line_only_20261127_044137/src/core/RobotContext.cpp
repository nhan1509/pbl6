#include "core/RobotContext.h"

namespace pbl6 {
using namespace config;
MotionContext RobotContext::encoderMotionContext() {
  if (mode == MANUAL || mode == ABORTED || (targetLeftPWM == 0 && targetRightPWM == 0))
    return MotionContext::IDLE;
  if (mode != FOLLOW_LINE) return MotionContext::AVOID_PRECISE;
  if (recoveringLine) return MotionContext::LINE_RECOVERY;
  if (!stable.any() || stable.ambiguous()) return MotionContext::LINE_AMBIGUOUS;
  float position = stable.position();
  if (position <= -1.5f) return MotionContext::SHARP_LEFT;
  if (position < 0) return MotionContext::GENTLE_LEFT;
  if (position >= 1.5f) return MotionContext::SHARP_RIGHT;
  if (position > 0) return MotionContext::GENTLE_RIGHT;
  return MotionContext::LINE_STRAIGHT;
}

}
