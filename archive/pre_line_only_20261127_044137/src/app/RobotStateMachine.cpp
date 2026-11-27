#include "app/RobotStateMachine.h"
#include "control/MotionController.h"
#include "control/LineController.h"
#include "drivers/MotorDriver.h"
#include "drivers/EncoderDriver.h"
#include "communication/Logger.h"
#include "PinConfig.h"
#include <string.h>

namespace pbl6 {
using namespace config;
using namespace gpio;

void RobotStateMachine::setMode(Mode m, const char *reason) {
  Mode previous = ctx_.mode;
  ctx_.mode = m;
  ctx_.controlAction = m == MANUAL ? "STOP_MANUAL" :
                  (m == ABORTED ? "STOP_ABORTED" :
                   (m == FOLLOW_LINE ? "FOLLOW_LINE_PENDING" : "AVOID_OBSTACLE"));
  ctx_.stateSince = millis();
  ctx_.waitingClearance = false;
  if (m != ABORTED) motion_.resetEncoderPhase();
  if (m == FOLLOW_LINE) lineControl_.resetLineController();
  ctx_.settlingMotion = m != MANUAL && m != ABORTED && m != FOLLOW_LINE && m != CHECK_SIDES;
  if (ctx_.settlingMotion) {
    motor_.stopMotors();
    encoder_.readEncoderCounts(ctx_.settleLeftCount, ctx_.settleRightCount);
    ctx_.settleSince = ctx_.settleQuietSince = millis();
  }
  if (m == OFFSET_OUT) {
    ctx_.sawOffsetObject = false;
    ctx_.offsetSeenCount = ctx_.offsetClearCount = 0;
    ctx_.offsetProcessed = ctx_.sonar[ctx_.wallSide].sequence;
    ctx_.offsetLastSeenAt = millis();
    ctx_.offsetEdgeDistance = NAN;
  }

  if (previous != ctx_.mode) logger_.logStateChange(previous, ctx_.mode, reason);
}

}
