#pragma once
#include "Config.h"
#include "RobotTypes.h"
#include "core/PiControlState.h"

namespace pbl6 {
struct RobotContext {
  PiControlState pi; // Added integration state; original wheel/sonar fields unchanged.
  int baseSpeed = config::DEFAULT_BASE_SPEED;
  Sensors stable = {false, false, false};
  Sensors rawPrev = {false, false, false};
  uint32_t changedAt[5] = {0, 0, 0, 0, 0};
  float lineError = 0, lineDerivative = 0;
  int lastLineDirection = 0;
  uint32_t lastLineControl = 0, lineLostSince = 0;
  bool recoveringLine = false;
  uint8_t lineReacquireCount = 0;
  SonarFilter sonar[3];
  uint8_t nextSonar = 0;
  uint32_t lastSonar = 0;
  uint32_t lastFrontProcessed = 0;
  uint32_t lastWallProcessed = 0;
  uint32_t sideProcessed[2] = {0, 0};
  uint8_t sideReadyCount[2] = {0, 0};
  uint32_t turnFrontProcessed = 0;
  uint8_t turnClearCount = 0;
  uint32_t clearanceWaitSince = 0;
  bool waitingClearance = false;
  bool avoidRight = true;
  uint8_t wallSide = LEFT;
  uint8_t frontNearCount = 0;
  uint8_t seenWallCount = 0;
  uint8_t clearWallCount = 0;
  uint8_t lineCount = 0;
  bool sawWall = false;
  bool sawOffsetObject = false;
  uint8_t offsetSeenCount = 0, offsetClearCount = 0;
  uint32_t offsetProcessed = 0, offsetLastSeenAt = 0;
  float obstacleReferenceCm = config::OBSTACLE_CM;
  float offsetEdgeDistance = NAN;
  float measuredOffsetCm = 0;
  int currentLeft = 0;
  int currentRight = 0;
  int targetLeftPWM = 0, targetRightPWM = 0;
  uint32_t lastControl = 0;
  uint32_t stateSince = 0;
  uint32_t avoidSince = 0;
  uint32_t wallLastSeenAt = 0;
  Mode mode = MANUAL;
  const char *controlAction = "STOP_MANUAL";
  portMUX_TYPE encoderMux = portMUX_INITIALIZER_UNLOCKED;
  volatile uint32_t encoderLeftPulses = 0;
  volatile uint32_t encoderRightPulses = 0;
  volatile uint32_t encoderLeftEdgeUs = 0;
  volatile uint32_t encoderRightEdgeUs = 0;
  uint32_t phaseLeftStart = 0, phaseRightStart = 0;
  uint32_t syncLeftStart = 0, syncRightStart = 0;
  int syncLeftTarget = 0, syncRightTarget = 0;
  WheelMonitor leftMonitor, rightMonitor;
  bool bothMotionArmed = false;
  uint32_t bothMotionSince = 0, bothLeftCount = 0, bothRightCount = 0;
  bool settlingMotion = false;
  uint32_t settleSince = 0, settleQuietSince = 0;
  uint32_t settleLeftCount = 0, settleRightCount = 0;
  MotionContext encoderMotionContext();
  RobotContext() = default;
  RobotContext(const RobotContext&) = delete;
  RobotContext& operator=(const RobotContext&) = delete;
};
}
