#include "app/RobotApp.h"
#include "PinConfig.h"

namespace pbl6 {
using namespace config;using namespace gpio;
RobotApp::RobotApp() : motor_(ctx_),
  lineSensor_(ctx_),
  sonarDriver_(ctx_),
  encoder_(ctx_),
  motion_(ctx_, encoder_, motor_),
  lineControl_(ctx_, motion_, motor_),
  logger_(ctx_),
  fsm_(ctx_, motion_, lineControl_, motor_, encoder_, logger_),
  safety_(ctx_, motion_, motor_, fsm_, logger_, sonarDriver_, encoder_),
  avoidance_(ctx_, motor_, safety_, sonarDriver_, logger_, fsm_, motion_),
  telemetry_(ctx_, logger_, encoder_, motion_, sonarDriver_, lineSensor_),
  monitor_(ctx_, encoder_, logger_, telemetry_, safety_),
  pi_(ctx_, motor_, encoder_, sonarDriver_, fsm_, *this),
  serial_(ctx_, telemetry_, logger_, *this),
  scheduler_(ctx_) {}

void RobotApp::updateControl() {
  if (ctx_.mode == MANUAL || ctx_.mode == ABORTED) return;
  ctx_.controlAction = ctx_.mode == FOLLOW_LINE ? "FOLLOW_LINE" : "AVOID_OBSTACLE";
  uint32_t now = millis();


  if (!safety_.checkCollisionAndAvoidLimits(now)) return;
  if (ctx_.mode == FOLLOW_LINE) {
    bool degraded = ctx_.sonar[LEFT].faultLatched || ctx_.sonar[RIGHT].faultLatched || ctx_.sonar[FRONT].faultLatched;
    if (ctx_.sonar[FRONT].validSequence != ctx_.lastFrontProcessed) {
      ctx_.lastFrontProcessed = ctx_.sonar[FRONT].validSequence;
      if (ctx_.sonar[FRONT].latestValid && ctx_.sonar[FRONT].raw <= OBSTACLE_CM) {
        if (ctx_.frontNearCount < FRONT_CONFIRM) ctx_.frontNearCount++;
      } else if (sonarDriver_.confirmedClear(FRONT, FRONT_ALERT_RELEASE_CM)) ctx_.frontNearCount = 0;
      else if (ctx_.frontNearCount > 1) ctx_.frontNearCount = 1;
    }
    // Stop on the first near sample while waiting for confirmation.
    if (ctx_.frontNearCount >= FRONT_CONFIRM && sonarDriver_.sonarOk(FRONT)) {
      motor_.stopMotors();
      logger_.beginLog("OBSTACLE");
      logger_.printf("FRONT_DISTANCE: %.1f cm\nACTION: STOP_AND_CHECK_SIDES\n", ctx_.sonar[FRONT].raw);
      logger_.endLog();
      ctx_.avoidSince = now;
      ctx_.obstacleReferenceCm = min(ctx_.sonar[FRONT].raw, ctx_.sonar[FRONT].filtered);
      ctx_.frontNearCount = 0;
      ctx_.sawWall = false;
      ctx_.seenWallCount = ctx_.clearWallCount = ctx_.lineCount = 0;
      safety_.resetSideChecks();
      fsm_.setMode(CHECK_SIDES, "OBSTACLE_CONFIRMED");
      return;
    }
    if (ctx_.frontNearCount > 0 || ctx_.sonar[FRONT].nearLatched ||
        ctx_.sonar[LEFT].nearLatched || ctx_.sonar[RIGHT].nearLatched) {
      motor_.stopMotors();
      ctx_.waitingClearance = false;
      ctx_.controlAction = ctx_.frontNearCount > 0 || ctx_.sonar[FRONT].nearLatched ?
                        "STOP_OBSTACLE" : "STOP_SIDE_ALERT";
      return;
    }

    // FOLLOW_LINE is a different risk policy from avoidance: side UNKNOWN
    // alone never stops the car, but real side hazards/faults still do.
    ctx_.waitingClearance = false;
    if (ctx_.sonar[FRONT].faultLatched &&
        (now - ctx_.sonar[FRONT].lastFaultAt < FRONT_FAULT_PAUSE_MS ||
         ctx_.sonar[FRONT].consecutiveFaults >= PERSISTENT_FAULT_SAMPLES)) {
      motor_.stopMotors();
      ctx_.controlAction = "STOP_FRONT_FAULT_RETRY";
      return;
    }
    if (!sonarDriver_.measurementFresh(FRONT)) {
      motor_.stopMotors();
      ctx_.controlAction = "STOP_FRONT_STALE_OR_UNINITIALIZED";
      return;
    }
    if (sonarDriver_.sonarOk(FRONT)) {
      bool warning = sonarDriver_.sonarNear(FRONT, FRONT_WARNING_CM);
      int cap = warning ? SLOW_PWM : 255;
      if (degraded) cap = min(cap, DEGRADED_FOLLOW_PWM);
      ctx_.controlAction = warning ? "SLOW_FRONT_WARNING" :
                        (degraded ? "FOLLOW_LINE_SIDE_DEGRADED" : "FOLLOW_LINE");
      lineControl_.followLine(min(ctx_.baseSpeed, cap), cap);
      return;
    }
    if (!ctx_.sonar[FRONT].latestValid && ctx_.sonar[FRONT].cautionLatched) {
      motor_.stopMotors();
      ctx_.controlAction = "STOP_LAST_NEAR_HOLD";
      return;
    }
    bool hasHistory = ctx_.sonar[FRONT].validMeasurements != 0;
    bool allowUnknown = hasHistory ? ALLOW_NO_ECHO_AFTER_FAR : ALLOW_UNKNOWN_STARTUP;
    if (!allowUnknown) {
      motor_.stopMotors();
      ctx_.controlAction = "STOP_UNKNOWN_POLICY_DISABLED";
      return;
    }
    int cap = hasHistory && ctx_.sonar[FRONT].measurement == EchoMeasurement::NO_ECHO ?
                NO_ECHO_FAR_PWM : UNKNOWN_PROBE_PWM;
    if (degraded) cap = min(cap, DEGRADED_FOLLOW_PWM);
    ctx_.controlAction = hasHistory ? "FOLLOW_LINE_LIMITED" : "FOLLOW_LINE_PROBE_UNKNOWN";
    lineControl_.followLine(min(ctx_.baseSpeed, cap), cap);
    return;
  }

  avoidance_.updateAvoidance(now);
}

void RobotApp::control() {
  if (pi_.beforeControl()) return;
  updateControl();
  if (ctx_.mode != MANUAL && ctx_.mode != ABORTED) {
    monitor_.checkEncoderStall(millis());
    telemetry_.logEncoderMonitorChanges();
  }
}

void RobotApp::commandStop() {
    if(ctx_.pi.enabled){ pi_.hold(ctx_.pi.ticket);ctx_.pi.fault=true;return; }
    fsm_.setMode(MANUAL, "STOP_COMMAND");
    motor_.stopMotors();
    logger_.logMessage("STOP", "STOP / MANUAL");}

void RobotApp::commandAuto() {
    motor_.stopMotors();
    if (ctx_.mode == ABORTED) {
      logger_.logMessage("LOCKED", "LOCKED: inspect robot, send S then A");
      return;
    }
    fsm_.setMode(MANUAL, "AUTO_REINITIALIZE");

    Sensors s = lineSensor_.readRaw();

    ctx_.stable = s;
    ctx_.rawPrev = s;

    for (int i = 0; i < 3; i++) {
      ctx_.changedAt[i] = millis();
    }

    // FOLLOW_LINE handles initialization and transient faults without requiring another A.
    ctx_.frontNearCount = 0;
    ctx_.lastFrontProcessed = ctx_.sonar[FRONT].validSequence;

    fsm_.setMode(FOLLOW_LINE, "AUTO_COMMAND");}

void RobotApp::commandZero() {
    if (ctx_.mode != MANUAL || ctx_.currentLeft != 0 || ctx_.currentRight != 0) {
      logger_.logMessage("COMMAND", "STOP FIRST: send S before resetting encoders");
      return;
    }
    encoder_.resetCounts();
    motion_.resetEncoderPhase();
    logger_.logMessage("ENCODER", "ENCODERS ZEROED");}

void RobotApp::commandManual(char command) {    fsm_.setMode(MANUAL, "MANUAL_DRIVE_COMMAND");

    if (command == 'F') {
      motor_.drive(ctx_.baseSpeed, ctx_.baseSpeed);
    }
    else if (command == 'B') {
      motor_.drive(-ctx_.baseSpeed, -ctx_.baseSpeed);
    }
    else if (command == 'L') {
      motor_.drive(-ctx_.baseSpeed, ctx_.baseSpeed);
    }
    else if (command == 'R') {
      motor_.drive(ctx_.baseSpeed, -ctx_.baseSpeed);
    }
    ctx_.controlAction = "MANUAL_DRIVE";
    logger_.logMessage("MANUAL DRIVE", "Motor command applied");}

void RobotApp::commandSpeed(int speed) {
    ctx_.baseSpeed = MotorDriver::normalizePWM(constrain(speed, 0, 255));

    logger_.beginLog("COMMAND");
    logger_.printf(
      "BASE SPEED=%d\n",
      ctx_.baseSpeed
    );
    logger_.endLog();}

void RobotApp::begin() {
  serial_.beginSerial(); motor_.beginPins(); lineSensor_.beginLine(); sonarDriver_.beginSonar(); motor_.beginPWM(); encoder_.beginEncoder(); motion_.resetEncoderPhase();
  ctx_.stable = lineSensor_.readRaw();
  ctx_.rawPrev = ctx_.stable;

  logger_.beginLog("READY");
  logger_.println("ESP32 ROBOT READY");
  if(ctx_.pi.enabled) logger_.println("PBL6_PI_BRIDGE_APP_V1: HELLO HOLD RUN CAP STATUS HB; boot held");
  logger_.println("3 LINE + 3 HC-SR04 + 2 D0 ENCODERS");
  logger_.printf("ENC GPIO L=%u R=%u | PPR L=%.1f R=%.1f | TRACK=%.1f cm\n",
                ENCODER_LEFT_PIN, ENCODER_RIGHT_PIN,
                ENCODER_LEFT_PPR, ENCODER_RIGHT_PPR, WHEEL_TRACK_CM);
  logger_.println("FILTER: MEDIAN + EMA");
  logger_.println("NO_ECHO=UNKNOWN: limited FOLLOW_LINE allowed; never proves avoidance clearance");
  logger_.printf("UNKNOWN startup=%d cap=%d | after-far=%d cap=%d; calibrate braking on chassis\n",
                ALLOW_UNKNOWN_STARTUP, UNKNOWN_PROBE_PWM, ALLOW_NO_ECHO_AFTER_FAR, NO_ECHO_FAR_PWM);
  logger_.println("A=AUTO S=STOP D=DEBUG E=ENCODERS Z=ZERO (stopped only)");
  logger_.endLog();
}

void RobotApp::tick() {
  sonarDriver_.pollSonar(); lineSensor_.updateLine(); serial_.pollSerialCommands();
  if(scheduler_.controlDue()){ control(); logger_.logControlAction(); }
}

}
