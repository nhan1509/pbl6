#include "control/LineController.h"
#include "control/MotionController.h"
#include "drivers/MotorDriver.h"
#include "PinConfig.h"
#include <string.h>

namespace pbl6 {
using namespace config;
using namespace gpio;

void LineController::resetLineController() {
  ctx_.lineError = ctx_.lineDerivative = 0;
  ctx_.lastLineDirection = 0;
  ctx_.recoveringLine = false;
  ctx_.lineReacquireCount = 0;
  ctx_.lastLineControl = millis();
}

void LineController::driveLinePWM(int left, int right, int pwmCap) {
  pwmCap = MotorDriver::normalizePWM(constrain(pwmCap, 0, 255));
  left = constrain(left, 0, pwmCap);
  right = constrain(right, 0, pwmCap);
  int movingLeft = MotorDriver::normalizePWM(left);
  int movingRight = MotorDriver::normalizePWM(right);
  // At the minimum speed there is no smaller running PWM. Preserve steering
  // with an idle inner wheel instead of flattening both commands to 90.
  if (left != right && movingLeft == movingRight) {
    if (left < right) movingLeft = 0;
    else movingRight = 0;
  }
  motion_.smoothDrive(movingLeft, movingRight);
  if (ctx_.currentLeft > pwmCap || ctx_.currentRight > pwmCap)
    motor_.applyMotorPWM(min(ctx_.currentLeft, pwmCap), min(ctx_.currentRight, pwmCap));
}

void LineController::followLine(int speed, int pwmCap) {
  auto lineDrive = [this, pwmCap](int left, int right) {
    driveLinePWM(left, right, pwmCap);
  };
  uint32_t now = millis();
  uint8_t pattern = (ctx_.stable.l ? 4 : 0) | (ctx_.stable.c ? 2 : 0) | (ctx_.stable.r ? 1 : 0);
  if (pattern == 0) {
    if (!ctx_.recoveringLine) { ctx_.recoveringLine = true; ctx_.lineLostSince = now; }
    ctx_.lineReacquireCount = 0;
    uint32_t elapsed = now - ctx_.lineLostSince;
    if (elapsed >= LINE_LOSS_RECOVERY_MS ||
        (ctx_.lastLineDirection == 0 && elapsed >= LINE_STRAIGHT_GRACE_MS)) {
      ctx_.controlAction = "STOP_LINE_LOST";
      motor_.stopMotors();
    } else {
      ctx_.controlAction = "RECOVER_LINE_LIMITED";
      int slow = min(speed, LINE_RECOVERY_PWM);
      int correction = ctx_.lastLineDirection * min(20, slow / 2);
      // Recovery also obeys the current sonar PWM cap.
      driveLinePWM(slow + correction, slow - correction, min(pwmCap, LINE_RECOVERY_PWM));
    }
    ctx_.lastLineControl = now;
    return;
  }
  if (ctx_.recoveringLine) {
    if (++ctx_.lineReacquireCount < LINE_REACQUIRE_CONFIRM) {
      ctx_.controlAction = "WAIT_LINE_REACQUIRE";
      motor_.stopMotors();
      return;
    }
    ctx_.recoveringLine = false;
    ctx_.lineDerivative = 0;
  }
  float observed = 0;
  switch (pattern) {
    case 4: observed = -2; break; // 100
    case 6: observed = -1; break; // 110
    case 2: observed = 0; break;  // 010
    case 3: observed = 1; break;  // 011
    case 1: observed = 2; break;  // 001
    case 7: observed = ctx_.lineError * 0.5f; speed = min(speed, LINE_CORNER_PWM); break;
    case 5: observed = (float)ctx_.lastLineDirection; speed = min(speed, LINE_RECOVERY_PWM); break;
  }
  if (pattern == 4 || pattern == 6) ctx_.lastLineDirection = -1;
  if (pattern == 1 || pattern == 3) ctx_.lastLineDirection = 1;
  uint32_t dt = now - ctx_.lastLineControl;
  float previous = ctx_.lineError;
  ctx_.lineError += LINE_ERROR_ALPHA * (observed - ctx_.lineError);
  float delta = (ctx_.lineError - previous) * CONTROL_MS / (float)max((uint32_t)CONTROL_MS, dt);
  ctx_.lineDerivative += 0.3f * (delta - ctx_.lineDerivative);
  ctx_.lastLineControl = now;
  if (abs((int)observed) >= 1) speed = min(speed, LINE_CORNER_PWM);
  int correction = constrain((int)(LINE_KP * ctx_.lineError + LINE_KD * ctx_.lineDerivative),
                             -LINE_MAX_CORRECTION, LINE_MAX_CORRECTION);
  lineDrive(speed + correction, speed - correction);
}

}
