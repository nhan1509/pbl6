#include "control/ObstacleAvoidance.h"
#include "drivers/MotorDriver.h"
#include "safety/SafetyManager.h"
#include "drivers/UltrasonicSensor.h"
#include "communication/Logger.h"
#include "app/RobotStateMachine.h"
#include "control/MotionController.h"
#include "PinConfig.h"
#include <string.h>

namespace pbl6 {
using namespace config;
using namespace gpio;

void ObstacleAvoidance::updateAvoidance(uint32_t now) {  if (ctx_.mode == CHECK_SIDES) {
    motor_.stopMotors();
    if (safety_.freshSidesReady() && sonarDriver_.sonarUsable(FRONT)) {
      bool leftRoom = sonarDriver_.confirmedClear(LEFT, TURN_ENTRY_CM + LEFT_BODY_OFFSET_CM);
      bool rightRoom = sonarDriver_.confirmedClear(RIGHT, TURN_ENTRY_CM + RIGHT_BODY_OFFSET_CM);
      if (leftRoom || rightRoom) {
        float leftGap = min(ctx_.sonar[LEFT].raw, ctx_.sonar[LEFT].filtered) - LEFT_BODY_OFFSET_CM;
        float rightGap = min(ctx_.sonar[RIGHT].raw, ctx_.sonar[RIGHT].filtered) - RIGHT_BODY_OFFSET_CM;
        ctx_.avoidRight = rightRoom && (!leftRoom || rightGap + 2.0f >= leftGap);
        ctx_.wallSide = ctx_.avoidRight ? LEFT : RIGHT;
        ctx_.turnClearCount = 0;
        ctx_.turnFrontProcessed = ctx_.sonar[FRONT].sequence;
        ctx_.lastWallProcessed = ctx_.sonar[ctx_.wallSide].sequence;
        logger_.beginLog("AVOID");
        logger_.printf("AVOID=%s WALL=%s L=%.1f R=%.1f cm\n",
                      ctx_.avoidRight ? "RIGHT" : "LEFT",
                      ctx_.wallSide == LEFT ? "LEFT" : "RIGHT", leftGap, rightGap);
        logger_.endLog();
        // Keep valid filter history. Front clearance still needs new echoes.
        fsm_.setMode(TURN_OUT, "TURN_SIDE_CONFIRMED");
        return;
      }
    }
    if (now - ctx_.stateSince > CLEARANCE_WAIT_MS)
      safety_.abortAvoid("both sides need valid gaps; chosen side needs turning room");
    return;
  }

  // Initial turn must tolerate the known obstacle still in the front beam.
  // Fresh measurements and the emergency threshold remain mandatory throughout.
  if (ctx_.mode != TURN_OUT && sonarDriver_.sonarNear(FRONT, OBSTACLE_CM)) {
    safety_.abortAvoid("front blocked during bypass");
    return;
  }
  bool frontSafe = ctx_.mode == TURN_OUT ? sonarDriver_.sonarUsable(FRONT) : sonarDriver_.confirmedClear(FRONT, OBSTACLE_CM);
  if (!safety_.waitForClearance(safety_.avoidanceClearance(frontSafe), now)) return;
  if (!safety_.waitForMotorSettle(now)) return;
  if ((ctx_.mode == TURN_OUT || ctx_.mode == TURN_PARALLEL || ctx_.mode == TURN_IN || ctx_.mode == ALIGN_HEADING) &&
      !safety_.checkTurnEncoderAgreement()) return;

  switch (ctx_.mode) {
    case TURN_OUT:
      motion_.turnAway(AVOID_PWM);
      if (ctx_.sonar[FRONT].sequence != ctx_.turnFrontProcessed) {
        ctx_.turnFrontProcessed = ctx_.sonar[FRONT].sequence;
        if (motion_.turnReached() && sonarDriver_.confirmedClear(FRONT, FRONT_CLEAR_CM)) {
          if (ctx_.turnClearCount < FRONT_CONFIRM) ctx_.turnClearCount++;
        } else ctx_.turnClearCount = 0;
      }
      // Hold at the measured angle while waiting for fresh front clearance.
      if (motion_.turnReached() && ctx_.turnClearCount >= FRONT_CONFIRM) {
        motor_.stopMotors();
        logger_.logMessage("AVOID", "TURN_OUT complete: front clear; moving sideways");
        fsm_.setMode(OFFSET_OUT, "TURN_OUT_COMPLETE");
      } else if (now - ctx_.stateSince > MAX_TURN_OUT_MS) {
        safety_.abortAvoid("front not clear after turn-out");
      }
      break;

    case OFFSET_OUT:
      // Facing sideways: the sonar toward the obstacle scans its front face.
      // It must first see that face, then see a sustained opening. Initial
      // NO_ECHO alone never proves that the body has passed the obstacle edge.
      if (ctx_.sonar[ctx_.wallSide].sequence != ctx_.offsetProcessed) {
        ctx_.offsetProcessed = ctx_.sonar[ctx_.wallSide].sequence;
        // Rotation moves a front-mounted sonar behind its former front plane.
        // Include chassis length so a real front face is not rejected merely
        // because the encoder axle is near the rear of this 25cm chassis.
        float faceLimit = ctx_.obstacleReferenceCm + VEHICLE_LENGTH_CM + VEHICLE_OUTER_WIDTH_CM / 2.0f;
        if (sonarDriver_.sonarNear(ctx_.wallSide, faceLimit + safety_.sideOffset(ctx_.wallSide))) {
          ctx_.offsetLastSeenAt = now;
          if (ctx_.offsetSeenCount < SIDE_CONFIRM) ctx_.offsetSeenCount++;
          if (ctx_.offsetSeenCount >= SIDE_CONFIRM) ctx_.sawOffsetObject = true;
          ctx_.offsetClearCount = 0;
          ctx_.offsetEdgeDistance = NAN;
        } else {
          ctx_.offsetSeenCount = 0;
          if (ctx_.sawOffsetObject && sonarDriver_.confirmedClear(ctx_.wallSide, faceLimit + SIDE_MIN_GAP_CM + safety_.sideOffset(ctx_.wallSide))) {
            if (ctx_.offsetClearCount == 0) ctx_.offsetEdgeDistance = motion_.phaseDistanceCm();
            if (ctx_.offsetClearCount < EDGE_SAMPLES) ctx_.offsetClearCount++;
          } else {
            ctx_.offsetClearCount = 0;
            ctx_.offsetEdgeDistance = NAN;
          }
        }
      }
      if (ctx_.sawOffsetObject && ctx_.offsetClearCount >= EDGE_SAMPLES &&
          now - ctx_.offsetLastSeenAt >= EDGE_CONFIRM_MS && isfinite(ctx_.offsetEdgeDistance) &&
          motion_.phaseDistanceCm() - ctx_.offsetEdgeDistance >= motion_.edgeBodyMarginCm()) {
        motor_.stopMotors();
        ctx_.measuredOffsetCm = motion_.phaseDistanceCm();
        logger_.beginLog("AVOID");
        logger_.printf("OFFSET sonar edge confirmed: moved %.1f cm, body margin %.1f cm\n",
                      ctx_.measuredOffsetCm, motion_.edgeBodyMarginCm());
        logger_.endLog();
        fsm_.setMode(TURN_PARALLEL, "OFFSET_EDGE_AND_BODY_CLEAR");
      } else if (now - ctx_.stateSince > MAX_MOVE_MS || motion_.phaseDistanceCm() > MAX_OFFSET_DISTANCE_CM) {
        safety_.abortAvoid("offset: sonar edge not confirmed within limits");
      } else motion_.smoothDrive(SLOW_PWM, SLOW_PWM);
      break;

    case TURN_PARALLEL:
      motion_.turnToward(AVOID_PWM);
      if (motion_.turnReached()) {
        motor_.stopMotors();
        ctx_.sawWall = false;
        ctx_.seenWallCount = ctx_.clearWallCount = 0;
        ctx_.lastWallProcessed = ctx_.sonar[ctx_.wallSide].sequence;
        logger_.logMessage("AVOID", "BYPASS: straight encoder control; sonar confirms obstacle end");
        fsm_.setMode(BYPASS, "PARALLEL_TURN_COMPLETE");
      } else if (now - ctx_.stateSince > MAX_TURN_OUT_MS) safety_.abortAvoid("parallel turn timeout");
      break;

    case BYPASS: {
      if (ctx_.sonar[ctx_.wallSide].sequence != ctx_.lastWallProcessed) {
        ctx_.lastWallProcessed = ctx_.sonar[ctx_.wallSide].sequence;
        if (sonarDriver_.sonarNear(ctx_.wallSide, motion_.edgeBodyMarginCm() + safety_.sideOffset(ctx_.wallSide))) {
          ctx_.wallLastSeenAt = now;
          if (ctx_.seenWallCount < SIDE_CONFIRM) ctx_.seenWallCount++;
          ctx_.clearWallCount = 0;
          if (ctx_.seenWallCount >= SIDE_CONFIRM) ctx_.sawWall = true;
        } else {
          ctx_.seenWallCount = 0;
          if (sonarDriver_.confirmedClear(ctx_.wallSide, motion_.edgeBodyMarginCm() + SIDE_MIN_GAP_CM + safety_.sideOffset(ctx_.wallSide))) {
            if (ctx_.clearWallCount < EDGE_SAMPLES) ctx_.clearWallCount++;
          } else ctx_.clearWallCount = 0;
        }
      }
      bool edgePassed = ctx_.sawWall && motion_.phaseDistanceCm() >= MIN_BYPASS_CM &&
                        now - ctx_.wallLastSeenAt >= EDGE_CONFIRM_MS;
      if (ctx_.clearWallCount >= EDGE_SAMPLES && edgePassed) {
        motor_.stopMotors();
        logger_.logMessage("AVOID", "BYPASS complete: sonar side edge passed");
        fsm_.setMode(FORWARD_CLEAR, "SONAR_EDGE_CONFIRMED"); // Clear rear of chassis BEFORE turning inward.
        break;
      }
      if (now - ctx_.stateSince > MAX_BYPASS_MS || motion_.phaseDistanceCm() > MAX_BYPASS_DISTANCE_CM) {
        safety_.abortAvoid("obstacle edge not confirmed");
        break;
      }
      motion_.smoothDrive(AVOID_PWM, AVOID_PWM); // Option A: never steer toward the wall.
      break;
    }

    case FORWARD_CLEAR:
      if (motion_.encoderMove(motion_.edgeBodyMarginCm(), motion_.edgeBodyMarginCm(), SLOW_PWM)) {
        motor_.stopMotors();
        fsm_.setMode(TURN_IN, "REAR_CLEARANCE_COMPLETE");
      } else if (now - ctx_.stateSince > MAX_MOVE_MS) safety_.abortAvoid("rear clearance distance timeout");
      break;

    case TURN_IN:
      motion_.turnToward(AVOID_PWM);
      if (motion_.turnReached()) {
        motor_.stopMotors();
        ctx_.lineCount = 0;
        fsm_.setMode(FIND_LINE, "RETURN_TURN_COMPLETE");
      } else if (now - ctx_.stateSince > MAX_TURN_OUT_MS) safety_.abortAvoid("return turn timeout");
      break;

    case FIND_LINE:
      // Translate toward the original line; pivoting alone cannot cross a gap.
      motion_.smoothDrive(SEARCH_PWM, SEARCH_PWM);
      if (ctx_.stable.l || ctx_.stable.c || ctx_.stable.r) {
        motor_.stopMotors();
        if (++ctx_.lineCount >= LINE_REACQUIRE_CONFIRM) {
          ctx_.lineCount = 0;
          // Restore travel heading only after repeated debounced line evidence.
          fsm_.setMode(ALIGN_HEADING, "LINE_REACQUIRED");
        }
      } else ctx_.lineCount = 0;
      if (ctx_.mode == FIND_LINE && (now - ctx_.stateSince > MAX_FIND_MS ||
                 motion_.phaseDistanceCm() > max(MAX_FIND_DISTANCE_CM,
                                         ctx_.measuredOffsetCm + VEHICLE_OUTER_WIDTH_CM + SIDE_MIN_GAP_CM)))
        safety_.abortAvoid("line not found within distance/time limit");
      break;

    case ALIGN_HEADING:
      motion_.turnAway(AVOID_PWM);
      if (motion_.turnReached()) {
        motor_.stopMotors();
        ctx_.lineCount = 0;
        fsm_.setMode(ALIGN_LINE, "HEADING_RESTORED");
      } else if (now - ctx_.stateSince > MAX_TURN_OUT_MS) safety_.abortAvoid("heading turn timeout");
      break;

    case ALIGN_LINE:
      if (ctx_.stable.c && !ctx_.stable.l && !ctx_.stable.r) {
        motor_.stopMotors();
        if (++ctx_.lineCount >= 3) {
          ctx_.frontNearCount = 0;
          ctx_.lastFrontProcessed = ctx_.sonar[FRONT].validSequence;
          fsm_.setMode(FOLLOW_LINE, "LINE_ALIGNED");
        }
      } else {
        ctx_.lineCount = 0;
        if (ctx_.stable.l && !ctx_.stable.r) motion_.smoothDrive(0, SEARCH_PWM);
        else if (ctx_.stable.r && !ctx_.stable.l) motion_.smoothDrive(SEARCH_PWM, 0);
        // Local alignment is not a new measured 90-degree maneuver.
        else if (ctx_.avoidRight) motion_.smoothDrive(-SEARCH_PWM, SEARCH_PWM);
        else motion_.smoothDrive(SEARCH_PWM, -SEARCH_PWM);
      }
      if (ctx_.mode == ALIGN_LINE && now - ctx_.stateSince > MAX_FIND_MS)
        safety_.abortAvoid("line alignment timeout");
      break;

    default:
      break;
  }
}

}
