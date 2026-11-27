#include "control/MotionController.h"
#include "drivers/EncoderDriver.h"
#include "drivers/MotorDriver.h"
#include "PinConfig.h"
#include <string.h>

namespace pbl6 {
using namespace config;
using namespace gpio;

void MotionController::resetWheelMonitoring() {
  uint32_t l, r; encoder_.readEncoderCounts(l, r);
  ctx_.leftMonitor = WheelMonitor(); ctx_.rightMonitor = WheelMonitor();
  ctx_.leftMonitor.lastCount = l; ctx_.rightMonitor.lastCount = r;
  ctx_.bothMotionArmed = false;
}

float MotionController::phaseLeftCm() {
  uint32_t l, r; encoder_.readEncoderCounts(l, r);
  return (uint32_t)(l - ctx_.phaseLeftStart) * encoder_.leftPulseCm();
}

float MotionController::phaseRightCm() {
  uint32_t l, r; encoder_.readEncoderCounts(l, r);
  return (uint32_t)(r - ctx_.phaseRightStart) * encoder_.rightPulseCm();
}

float MotionController::phaseDistanceCm() {
  uint32_t l, r; encoder_.readEncoderCounts(l, r);
  return min((uint32_t)(l - ctx_.phaseLeftStart) * encoder_.leftPulseCm(),
             (uint32_t)(r - ctx_.phaseRightStart) * encoder_.rightPulseCm());
}

float MotionController::turnWheelCm() {
  bool rightTurn = ctx_.mode == TURN_OUT || ctx_.mode == ALIGN_HEADING ? ctx_.avoidRight : !ctx_.avoidRight;
  float scale = rightTurn ? TURN_RIGHT_SCALE : TURN_LEFT_SCALE;
  return 3.14159265f * WHEEL_TRACK_CM * TURN_DEGREES / 360.0f * scale;
}

bool MotionController::turnReached() {
  return phaseDistanceCm() >= turnWheelCm();
}

void MotionController::resetEncoderPhase() {
  encoder_.readEncoderCounts(ctx_.phaseLeftStart, ctx_.phaseRightStart);
  ctx_.syncLeftTarget = ctx_.syncRightTarget = 0;
  resetWheelMonitoring();
}

int MotionController::rampPWM(int now, int target) {
  target = MotorDriver::normalizePWM(target);
  // Stop immediately. Reverse through a zero-output control tick before
  // starting in the other direction; never output the motor dead band.
  if (target == 0) return 0;
  if ((now > 0 && target < 0) || (now < 0 && target > 0)) {
    return 0;
  }
  int magnitude = abs(now), desired = abs(target);
  magnitude = desired > magnitude ? min(magnitude + PWM_STEP_UP, desired) :
                                    max(magnitude - PWM_STEP_DOWN, desired);
  magnitude = max(magnitude, MIN_MOVE_PWM);
  return target < 0 ? -magnitude : magnitude;
}

void MotionController::smoothDrive(int left, int right) {
  ctx_.targetLeftPWM = MotorDriver::normalizePWM(left);
  ctx_.targetRightPWM = MotorDriver::normalizePWM(right);
  left = ctx_.targetLeftPWM; right = ctx_.targetRightPWM;
  uint32_t l, r; encoder_.readEncoderCounts(l, r);
  // Correct equal-speed straight travel and in-place turns only. Unequal
  // targets belong to line/wall steering and must not be cancelled by sync.
  if (left != 0 && abs(left) == abs(right)) {
    if (left != ctx_.syncLeftTarget || right != ctx_.syncRightTarget) {
      ctx_.syncLeftStart = l; ctx_.syncRightStart = r;
    }
    float error = (uint32_t)(l - ctx_.syncLeftStart) * encoder_.leftPulseCm() -
                  (uint32_t)(r - ctx_.syncRightStart) * encoder_.rightPulseCm();
    int trim = constrain((int)(error * ENCODER_SYNC_KP),
                         -ENCODER_MAX_TRIM, ENCODER_MAX_TRIM);
    ctx_.syncLeftTarget = left; ctx_.syncRightTarget = right;
    left = (left > 0 ? 1 : -1) * constrain(abs(left) - trim, 0, 255);
    right = (right > 0 ? 1 : -1) * constrain(abs(right) + trim, 0, 255);
  } else {
    ctx_.syncLeftTarget = ctx_.syncRightTarget = 0;
  }
  motor_.applyMotorPWM(
    rampPWM(ctx_.currentLeft, left),
    rampPWM(ctx_.currentRight, right)
  );
}

bool MotionController::encoderMove(float leftCm, float rightCm, int pwm) {
  float leftRemaining = fabsf(leftCm) - phaseLeftCm();
  float rightRemaining = fabsf(rightCm) - phaseRightCm();
  bool leftDone = leftRemaining <= 0;
  bool rightDone = rightRemaining <= 0;
  if (leftDone && rightDone) {
    motor_.stopMotors();
    return true;
  }
  // Slow down near the endpoint to reduce coast/overshoot at coarse PPR.
  if (max(leftRemaining, rightRemaining) <= 3.0f) pwm = min(pwm, SLOW_PWM);
  // Stop each completed wheel immediately, while the other catches up.
  int l = leftDone ? 0 : (leftCm >= 0 ? pwm : -pwm);
  int r = rightDone ? 0 : (rightCm >= 0 ? pwm : -pwm);
  smoothDrive(l, r);
  if (leftDone || rightDone) motor_.applyMotorPWM(leftDone ? 0 : ctx_.currentLeft, rightDone ? 0 : ctx_.currentRight);
  return false;
}

void MotionController::turnAway(int pwm) {
  float arc = turnWheelCm();
  if (ctx_.avoidRight) encoderMove(arc, -arc, pwm);
  else encoderMove(-arc, arc, pwm);
}

void MotionController::turnToward(int pwm) {
  float arc = turnWheelCm();
  if (ctx_.avoidRight) encoderMove(-arc, arc, pwm);
  else encoderMove(arc, -arc, pwm);
}

float MotionController::edgeBodyMarginCm() {
  float halfWidth = VEHICLE_OUTER_WIDTH_CM / 2.0f;
  // Conservative 90-degree sweep bound: rear clearance + half width + gap.
  // Does not assume that the wheel axle is at the chassis longitudinal center.
  return SIDE_SONAR_TO_REAR_CM + halfWidth + SIDE_MIN_GAP_CM;
}

}
