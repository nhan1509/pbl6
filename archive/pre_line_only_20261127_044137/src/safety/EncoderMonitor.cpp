#include "safety/EncoderMonitor.h"
#include "drivers/EncoderDriver.h"
#include "communication/Logger.h"
#include "communication/Telemetry.h"
#include "safety/SafetyManager.h"
#include "PinConfig.h"
#include <string.h>

namespace pbl6 {
using namespace config;
using namespace gpio;

void EncoderMonitor::updateWheelMonitor(WheelMonitor &wheel, uint32_t count, int target, int actual, MotionContext context, bool insideCurve, float cmPerPulse, uint32_t now) {
  int oldTarget = wheel.targetPWM;
  MotionContext oldContext = wheel.context;
  wheel.pulseDelta = (uint32_t)(count - wheel.lastCount);
  wheel.lastCount = count;
  wheel.targetPWM = target; wheel.actualPWM = actual; wheel.context = context;
  if (wheel.pulseDelta) {
    if (wheel.hasPulse) {
      uint32_t interval = (now - wheel.lastPulseAt) / wheel.pulseDelta;
      wheel.pulseIntervalMs = wheel.pulseIntervalMs ? (wheel.pulseIntervalMs + interval) / 2 : interval;
    }
    wheel.lastPulseAt = now;
    wheel.hasPulse = true;
    wheel.noProgressSince = now;
  }
  if (target == 0 || context == MotionContext::IDLE) {
    wheel.active = wheel.significant = false;
    wheel.direction = 0;
    wheel.timeoutMs = 0;
    wheel.status = WheelMotionStatus::WHEEL_IDLE;
    return;
  }
  int direction = target > 0 ? 1 : -1;
  bool restart = !wheel.active || direction != wheel.direction ||
                 (context == MotionContext::LINE_STRAIGHT && oldContext != context);
  if (restart) {
    wheel.requestSince = wheel.noProgressSince = now;
    wheel.significant = false;
    wheel.pulseIntervalMs = 0;
    wheel.hasPulse = false;
  }
  wheel.active = true; wheel.direction = direction;

  // Inside-wheel motion below the strong-demand threshold is intentionally
  // uncertain at ~1cm/pulse. Outer-wheel and whole-car checks remain enabled.
  bool lowDemand = abs(target) < ENCODER_STALL_PWM || abs(actual) < ENCODER_STALL_PWM ||
                   (insideCurve && min(abs(target), abs(actual)) < ENCODER_STRONG_PWM);
  bool reversing = actual != 0 && (actual > 0 ? 1 : -1) != direction;
  if (lowDemand || reversing) {
    wheel.significant = false;
    wheel.noProgressSince = now;
    wheel.timeoutMs = 0;
    bool startingRamp = !insideCurve && abs(target) >= ENCODER_STALL_PWM && abs(actual) < ENCODER_STALL_PWM;
    wheel.status = reversing || startingRamp ? WheelMotionStatus::WHEEL_ACCELERATING : WheelMotionStatus::WHEEL_LOW_SPEED;
    return;
  }
  // A material increase in demand gets a new acceleration window; tiny PD
  // updates do not perpetually reset the watchdog.
  if (!wheel.significant || abs(target) - abs(oldTarget) >= 20) {
    wheel.significantSince = wheel.noProgressSince = now;
  }
  wheel.significant = true;
  float resolutionScale = constrain(cmPerPulse / ENCODER_REFERENCE_PULSE_CM, 0.5f, 2.0f);
  int effectivePWM = max(ENCODER_STALL_PWM, min(abs(target), abs(actual)));
  float referencePWM = context == MotionContext::AVOID_PRECISE ? (float)AVOID_PWM : 70.0f;
  uint32_t timeout = (uint32_t)(ENCODER_STALL_MS * resolutionScale * referencePWM / effectivePWM);
  if (wheel.pulseIntervalMs) timeout = max(timeout, min(wheel.pulseIntervalMs, (uint32_t)1200) * 3U);
  uint32_t maximum = context == MotionContext::AVOID_PRECISE ? ENCODER_AVOID_MAX_MS : ENCODER_FOLLOW_MAX_MS;
  wheel.timeoutMs = constrain(timeout, (uint32_t)1000, maximum);
  if (now - wheel.significantSince < ENCODER_START_GRACE_MS) {
    wheel.status = WheelMotionStatus::WHEEL_ACCELERATING;
    return;
  }
  if (now - wheel.noProgressSince < wheel.timeoutMs) {
    wheel.status = WheelMotionStatus::WHEEL_MOVING;
    return;
  }
  if (wheel.status != WheelMotionStatus::WHEEL_STALL_SUSPECTED &&
      wheel.status != WheelMotionStatus::WHEEL_STALL_CONFIRMED) wheel.suspectedSince = now;
  wheel.status = now - wheel.suspectedSince >= ENCODER_STALL_CONFIRM_MS ?
                   WheelMotionStatus::WHEEL_STALL_CONFIRMED : WheelMotionStatus::WHEEL_STALL_SUSPECTED;
}

bool EncoderMonitor::checkEncoderStall(uint32_t now) {
  // Called AFTER updateControl(): target and actual PWM describe this tick's
  // intent, including zero commands from WAIT/settling/obstacle/line stops.
  if (ctx_.mode == MANUAL || ctx_.mode == ABORTED) return true;
  uint32_t l, r; encoder_.readEncoderCounts(l, r);
  MotionContext context = ctx_.encoderMotionContext();
  bool insideLeft = context == MotionContext::GENTLE_LEFT || context == MotionContext::SHARP_LEFT;
  bool insideRight = context == MotionContext::GENTLE_RIGHT || context == MotionContext::SHARP_RIGHT;
  updateWheelMonitor(ctx_.leftMonitor, l, ctx_.targetLeftPWM, ctx_.currentLeft, context, insideLeft, encoder_.leftPulseCm(), now);
  updateWheelMonitor(ctx_.rightMonitor, r, ctx_.targetRightPWM, ctx_.currentRight, context, insideRight, encoder_.rightPulseCm(), now);

  // Independent of line-pattern changes: both materially driven wheels cannot
  // evade the no-motion check by alternating steering contexts.
  bool bothDriven = ctx_.targetLeftPWM != 0 && ctx_.targetRightPWM != 0 &&
                    abs(ctx_.currentLeft) >= ENCODER_STALL_PWM && abs(ctx_.currentRight) >= ENCODER_STALL_PWM;
  if (!bothDriven) ctx_.bothMotionArmed = false;
  else {
    if (!ctx_.bothMotionArmed || l != ctx_.bothLeftCount || r != ctx_.bothRightCount) ctx_.bothMotionSince = now;
    ctx_.bothMotionArmed = true;
  }
  ctx_.bothLeftCount = l; ctx_.bothRightCount = r;
  bool stationary = ctx_.bothMotionArmed && now - ctx_.bothMotionSince >= ENCODER_NO_MOTION_MS;
  const char *reason = stationary ? "VEHICLE_NO_MOTION" :
                       (ctx_.leftMonitor.status == WheelMotionStatus::WHEEL_STALL_CONFIRMED ? "LEFT_WHEEL_STALL" :
                        (ctx_.rightMonitor.status == WheelMotionStatus::WHEEL_STALL_CONFIRMED ? "RIGHT_WHEEL_STALL" : nullptr));
  if (!reason) return true;
  if (stationary) ctx_.leftMonitor.status = ctx_.rightMonitor.status = WheelMotionStatus::WHEEL_STALL_CONFIRMED;
  logger_.beginLog("ENCODER STALL", LogLevel::ERROR); telemetry_.printEncoderMonitoring();
  logger_.printf("ACTION: STOP_MOTORS\nREASON: %s\n", reason); logger_.endLog();
  safety_.abortAvoid(reason);
  return false;
}

}
