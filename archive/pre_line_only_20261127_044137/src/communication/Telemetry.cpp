#include "communication/Telemetry.h"
#include "communication/Logger.h"
#include "drivers/EncoderDriver.h"
#include "control/MotionController.h"
#include "drivers/UltrasonicSensor.h"
#include "drivers/LineSensor.h"
#include "PinConfig.h"
#include <string.h>

namespace pbl6 {
using namespace config;
using namespace gpio;

void Telemetry::printWheelMonitor(const char *name, const WheelMonitor &wheel, int target, int actual) {
  logger_.printf("%s:\n  TARGET_PWM: %d\n  ACTUAL_PWM: %d\n  PULSE_DELTA: %lu\n  STATUS: %s\n"
                "  REQUEST_MS: %lu\n  NO_PROGRESS_MS: %lu\n  TIMEOUT_MS: %lu\n",
                name, target, actual, (unsigned long)wheel.pulseDelta, logger_.wheelStatusName(wheel.status),
                wheel.active ? (unsigned long)(millis() - wheel.requestSince) : 0UL,
                wheel.significant ? (unsigned long)(millis() - wheel.noProgressSince) : 0UL,
                (unsigned long)wheel.timeoutMs);
}

void Telemetry::printEncoderMonitoring() {
  logger_.printf("MODE: %s\nLINE L5: %d%d%d%d%d\nMOTION: %s\n", logger_.modeName(ctx_.mode), ctx_.stable.l, ctx_.stable.li, ctx_.stable.c, ctx_.stable.ri, ctx_.stable.r,
                logger_.motionContextName(ctx_.encoderMotionContext()));
  printWheelMonitor("LEFT", ctx_.leftMonitor, ctx_.targetLeftPWM, ctx_.currentLeft);
  printWheelMonitor("RIGHT", ctx_.rightMonitor, ctx_.targetRightPWM, ctx_.currentRight);
  logger_.printf("ACTION: %s\n", ctx_.controlAction);
}

void Telemetry::logEncoderMonitorChanges() {



  MotionContext context = ctx_.encoderMotionContext();
  if (ctx_.mode == MANUAL || ctx_.mode == ABORTED) return;
  if ((logEncoderMonitorChanges_leftPrinted != ctx_.leftMonitor.status || logEncoderMonitorChanges_rightPrinted != ctx_.rightMonitor.status || logEncoderMonitorChanges_contextPrinted != context) &&
      millis() - logEncoderMonitorChanges_lastPrintedAt >= 500) {
    logger_.beginLog("ENCODER MONITOR", LogLevel::DEBUG); printEncoderMonitoring(); logger_.endLog();
    logEncoderMonitorChanges_leftPrinted = ctx_.leftMonitor.status; logEncoderMonitorChanges_rightPrinted = ctx_.rightMonitor.status;
    logEncoderMonitorChanges_contextPrinted = context; logEncoderMonitorChanges_lastPrintedAt = millis();
  }
}

void Telemetry::printEncoders() {
  uint32_t l, r; encoder_.readEncoderCounts(l, r);
  logger_.printf("ENC L=%lu R=%lu | PATH L=%.1f R=%.1f cm | PHASE L=%.1f R=%.1f cm\n",
                (unsigned long)l, (unsigned long)r, l * encoder_.leftPulseCm(), r * encoder_.rightPulseCm(),
                motion_.phaseLeftCm(), motion_.phaseRightCm());
  printEncoderMonitoring();
}

void Telemetry::printSonar(uint8_t i, const char *name) {
  const SonarFilter &s = ctx_.sonar[i];
  const char *status = sonarDriver_.sonarStatusName(i);
  float noEchoRate = s.sequence ? 100.0f * s.noEchoMeasurements / s.sequence : 0.0f;
  logger_.printf(
    "%s | %s | %s | HEALTH=%s DATA=%s RAW=%.1f MED=%.1f EMA=%.1f LAST=%.1f HELD=%.1f cm | "
    "FAIL=%u RECOVERING=%u/%u AGE=%lu ms NO_ECHO=%.1f%% FAULTS=%lu ALERT=%d CAUTION=%d FAULT_LATCH=%d REASON=%s\n",
    name, sonarDriver_.measurementName(i), sonarDriver_.clearanceName(i), status,
    sonarDriver_.sonarDataName(i), s.raw, s.median, s.filtered, s.lastValidRaw,
    !s.latestValid && s.validMeasurements && millis() - s.lastGood <= SONAR_HOLD_MS ? s.filtered : NAN,
    s.consecutiveNoEcho, min((int)s.consecutiveValid, (int)SONAR_RECOVERY_SAMPLES),
    SONAR_RECOVERY_SAMPLES,
    s.validMeasurements ? (unsigned long)(millis() - s.lastGood) : 0UL,
    noEchoRate, (unsigned long)s.faultMeasurements, s.nearLatched, s.cautionLatched, s.faultLatched, s.reason
  );
  if (ctx_.mode == FOLLOW_LINE && i != FRONT && sonarDriver_.sonarClearance(i) == ClearanceState::UNKNOWN &&
      !s.nearLatched && !s.faultLatched)
    logger_.printf("%s ACTION=IGNORE_SIDE_UNKNOWN_WHILE_LINE\n", name);
}

void Telemetry::logSonarStatus(bool grouped) {
  if (grouped) logger_.beginLog("SONAR STATUS", LogLevel::DEBUG);
  printSonar(FRONT, "FRONT"); printSonar(LEFT, "LEFT"); printSonar(RIGHT, "RIGHT");
  if (grouped) logger_.endLog();
}

void Telemetry::printDebugSnapshot() {

    if (printDebugSnapshot_debugPrinted && millis() - printDebugSnapshot_lastDebugAt < 250) return;
    printDebugSnapshot_lastDebugAt = millis();
    printDebugSnapshot_debugPrinted = true;
    Sensors s = lineSensor_.readRaw();

    logger_.beginLog("SNAPSHOT", LogLevel::DEBUG);
    logger_.printf(
      "LINE L5=%d%d%d%d%d | MODE=%d\n",
      s.l, s.li, s.c, s.ri, s.r, (int)ctx_.mode
    );

    logSonarStatus(false);
    logger_.printf("MODE=%s ACTION=%s FRONT_CONFIRM=%u/%u UNKNOWN_CAP=%d FAR_CAP=%d\n",
                  logger_.modeName(ctx_.mode), ctx_.controlAction, ctx_.frontNearCount, FRONT_CONFIRM,
                  UNKNOWN_PROBE_PWM, NO_ECHO_FAR_PWM);
    logger_.printf("SIDE_MIN=%.1f BODY_MARGIN=%.1f AVOID=%s WAIT=%d\n",
                  SIDE_MIN_GAP_CM, motion_.edgeBodyMarginCm(),
                  ctx_.avoidRight ? "RIGHT" : "LEFT", ctx_.waitingClearance);
    logger_.printf("OFFSET saw=%d seen=%u clear=%u edge=%.1f moved=%.1f | BYPASS saw=%d clear=%u\n",
                  ctx_.sawOffsetObject, ctx_.offsetSeenCount, ctx_.offsetClearCount,
                  ctx_.offsetEdgeDistance, motion_.phaseDistanceCm(), ctx_.sawWall, ctx_.clearWallCount);
    printEncoders();
    logger_.endLog();}

RobotSnapshot Telemetry::snapshot() const {
  RobotSnapshot s; s.mode=ctx_.mode;s.line=ctx_.stable;s.leftPWM=ctx_.currentLeft;s.rightPWM=ctx_.currentRight;
  s.leftTarget=ctx_.targetLeftPWM;s.rightTarget=ctx_.targetRightPWM;
  for(int i=0;i<3;i++){s.raw[i]=ctx_.sonar[i].raw;s.filtered[i]=ctx_.sonar[i].filtered;s.measurement[i]=ctx_.sonar[i].measurement;}
  encoder_.readEncoderCounts(s.leftPulses,s.rightPulses);return s;
}

}
