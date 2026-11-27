#include "safety/SafetyManager.h"
#include "control/MotionController.h"
#include "drivers/MotorDriver.h"
#include "app/RobotStateMachine.h"
#include "communication/Logger.h"
#include "drivers/UltrasonicSensor.h"
#include "drivers/EncoderDriver.h"
#include "PinConfig.h"
#include <string.h>

namespace pbl6 {
using namespace config;
using namespace gpio;

void SafetyManager::abortAvoid(const char *reason) {
  float failedLeftCm = motion_.phaseLeftCm(), failedRightCm = motion_.phaseRightCm();
  float failedTurnTargetCm = motion_.turnWheelCm();
  Mode failedMode = ctx_.mode;
  motor_.stopMotors();
  // Report the first cause before any STATE can expose mode=ABORTED.
  if(ctx_.pi.enabled)Serial.printf("PI 0 ABORT %s\n",reason);
  fsm_.setMode(ABORTED, reason);

  logger_.beginLog("ABORTED", LogLevel::ERROR);
  logger_.printf(
    "ABORT: %s | send S then A after inspection\n",
    reason
  );
  for (int i = 0; i < 3; i++) {
    logger_.printf("SONAR[%d]=%s RAW=%.1f FILTER=%.1f cm\n",
                  i, sonarDriver_.sonarStatusName(i), ctx_.sonar[i].raw, ctx_.sonar[i].filtered);
  }
  logger_.printf("ENC PHASE L=%.1f R=%.1f cm | TURN_WHEEL_TARGET=%.1f cm | OFFSET=%.1f cm\n",
                failedLeftCm, failedRightCm, failedTurnTargetCm, ctx_.measuredOffsetCm);
  logger_.printf("FAILED_STATE=%s\n", logger_.modeName(failedMode));
  logger_.println("ACTION: STOP_MOTORS | send S then A after inspection");
  logger_.endLog();
}

float SafetyManager::sideOffset(uint8_t side) {
  return side == LEFT ? LEFT_BODY_OFFSET_CM : RIGHT_BODY_OFFSET_CM;
}

bool SafetyManager::sidesClear(float extra) {
  return sonarDriver_.confirmedClear(LEFT, SIDE_MIN_GAP_CM + LEFT_BODY_OFFSET_CM + extra) &&
         sonarDriver_.confirmedClear(RIGHT, SIDE_MIN_GAP_CM + RIGHT_BODY_OFFSET_CM + extra);
}

bool SafetyManager::avoidanceClearance(bool frontSafe) {
  if (!frontSafe) return false;
  switch (ctx_.mode) {
    case TURN_OUT: case TURN_PARALLEL: case TURN_IN: case ALIGN_HEADING: case ALIGN_LINE:
      return sidesClear(SIDE_RESUME_MARGIN_CM); // Both sides are in the swept footprint.
    default:
      return sonarDriver_.sonarUsable(ctx_.wallSide); // Translation: front + obstacle side are required.
  }
}

void SafetyManager::resetSideChecks() {
  for (int j = 0; j < 2; j++) {
    ctx_.sideProcessed[j] = ctx_.sonar[LEFT + j].sequence;
    ctx_.sideReadyCount[j] = 0;
  }
}

bool SafetyManager::freshSidesReady() {
  for (int j = 0; j < 2; j++) {
    uint8_t i = LEFT + j;
    bool clear = sonarDriver_.confirmedClear(i, SIDE_MIN_GAP_CM + sideOffset(i) +
                                  SIDE_RESUME_MARGIN_CM);
    if (!clear) ctx_.sideReadyCount[j] = 0;
    if (ctx_.sonar[i].sequence != ctx_.sideProcessed[j]) {
      ctx_.sideProcessed[j] = ctx_.sonar[i].sequence;
      if (clear && ctx_.sideReadyCount[j] < SIDE_CONFIRM) ctx_.sideReadyCount[j]++;
    }
  }
  return ctx_.sideReadyCount[0] >= SIDE_CONFIRM && ctx_.sideReadyCount[1] >= SIDE_CONFIRM;
}

bool SafetyManager::waitForClearance(bool clear, uint32_t now) {
  if (!clear) {
    ctx_.controlAction = ctx_.mode == OFFSET_OUT || ctx_.mode == BYPASS ? "WAIT_EDGE_CONFIRMATION" : "WAIT_CLEARANCE";
    motor_.stopMotors();
    if (!ctx_.waitingClearance) {
      ctx_.waitingClearance = true;
      ctx_.clearanceWaitSince = now;
      resetSideChecks();
      ctx_.turnClearCount = 0;
      ctx_.clearWallCount = ctx_.lineCount = 0;
      ctx_.offsetClearCount = 0;
      ctx_.offsetEdgeDistance = NAN;
      logger_.logMessage("WAIT", "Clearance unknown / recovering; motors stopped");
    }
    if (now - ctx_.clearanceWaitSince > CLEARANCE_WAIT_MS) {
      abortAvoid("clearance not confirmed (front/left/right)");
    }
    return false;
  }
  if (ctx_.waitingClearance) {
    // 'clear' already requires recovery and two real raw measurements on
    // the relevant sensors. Do not wait for an unrelated opposite side here.
    if (ctx_.sawWall) ctx_.wallLastSeenAt += now - ctx_.clearanceWaitSince;
    ctx_.stateSince += now - ctx_.clearanceWaitSince;
    ctx_.waitingClearance = false;
  }
  return true;
}

bool SafetyManager::waitForMotorSettle(uint32_t now) {
  if (!ctx_.settlingMotion) return true;
  motor_.stopMotors();
  uint32_t l, r; encoder_.readEncoderCounts(l, r);
  if (l != ctx_.settleLeftCount || r != ctx_.settleRightCount) {
    ctx_.settleQuietSince = now;
    ctx_.settleLeftCount = l; ctx_.settleRightCount = r;
  }
  if (now - ctx_.settleQuietSince >= MOTOR_SETTLE_MS) {
    motion_.resetEncoderPhase(); // Exclude coast pulses from the NEXT maneuver.
    ctx_.stateSince = now;
    ctx_.settlingMotion = false;
    ctx_.offsetProcessed = ctx_.sonar[ctx_.wallSide].sequence;
    ctx_.lastWallProcessed = ctx_.sonar[ctx_.wallSide].sequence;
    ctx_.turnFrontProcessed = ctx_.sonar[FRONT].sequence;
    ctx_.turnClearCount = 0;
    return true;
  }
  if (now - ctx_.settleSince > MAX_SETTLE_MS) abortAvoid("encoder pulses persist while stopped");
  return false;
}

bool SafetyManager::checkTurnEncoderAgreement() {
  float l = motion_.phaseLeftCm(), r = motion_.phaseRightCm();
  float allowance = max(2.0f * max(encoder_.leftPulseCm(), encoder_.rightPulseCm()), 2.0f);
  if (fabsf(l - r) > allowance || max(l, r) > motion_.turnWheelCm() + allowance) {
    abortAvoid("turn wheel mismatch: check encoder counts and calibration");
    return false;
  }
  return true;
}

bool SafetyManager::checkCollisionAndAvoidLimits(uint32_t now) {  // Both side guards also apply during normal automatic line following.
  if (sonarDriver_.sonarNear(LEFT, SIDE_MIN_GAP_CM + LEFT_BODY_OFFSET_CM) ||
      sonarDriver_.sonarNear(RIGHT, SIDE_MIN_GAP_CM + RIGHT_BODY_OFFSET_CM)) {
    abortAvoid("side gap at/below 4cm (body offset included)");
    return false;
  }
  if (sonarDriver_.sonarNear(FRONT, FRONT_EMERGENCY_CM)) {
    abortAvoid("front emergency distance");
    return false;
  }
  if (ctx_.mode != FOLLOW_LINE && now - ctx_.avoidSince > MAX_AVOID_TOTAL_MS) {
    abortAvoid("avoid total timeout");
    return false;
  }

  return true;
}

}
