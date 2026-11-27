#pragma once
#include <Arduino.h>
#include <math.h>

namespace pbl6 {
enum { FRONT=0, LEFT=1, RIGHT=2 };
enum class LogLevel { DEBUG, INFO, WARN, ERROR };

struct Sensors {
  bool l;
  bool li;
  bool c;
  bool ri;
  bool r;
  Sensors() : Sensors(false, false, false, false, false) {}
  // Three-argument form retained for historical test adapters only.
  Sensors(bool left, bool center, bool right)
    : Sensors(left, false, center, false, right) {}
  Sensors(bool left, bool innerLeft, bool center, bool innerRight, bool right)
    : l(left), li(innerLeft), c(center), ri(innerRight), r(right) {}
  uint8_t mask() const { return (l ? 16 : 0) | (li ? 8 : 0) |
    (c ? 4 : 0) | (ri ? 2 : 0) | (r ? 1 : 0); }
  uint8_t count() const { return l + li + c + ri + r; }
  bool any() const { return mask() != 0; }
  bool left() const { return l || li; }
  bool right() const { return ri || r; }
  bool centered() const { return mask() == 4; }
  float position() const {
    return any() ? (-2.0f*l - li + ri + 2.0f*r) / count() : 0.0f;
  }
  bool ambiguous() const {
    uint8_t bits = mask();
    if (!bits) return false;
    if (bits == 31) return true;
    while (!(bits & 1)) bits >>= 1;
    // A single contiguous group is a line; separated groups are ambiguous.
    return (bits & (bits + 1)) != 0;
  }
};

enum SonarStatus {
  SONAR_WAITING,
  SONAR_OK,
  SONAR_TEMP_LOSS,
  SONAR_LOST,
  SONAR_FAULT
};

enum class EchoMeasurement { UNINITIALIZED, ECHO_VALID, NO_ECHO, SIGNAL_FAULT };

enum class ClearanceState { NEAR, CLEAR, UNKNOWN };

struct SonarFilter {
  float samples[3] = {NAN, NAN, NAN};

  uint8_t count = 0;
  uint8_t index = 0;

  float filtered = NAN;
  float raw = NAN;
  float median = NAN;
  float previousRaw = NAN;

  SonarStatus status = SONAR_WAITING;
  EchoMeasurement measurement = EchoMeasurement::UNINITIALIZED;
  float lastValidRaw = NAN;
  bool nearLatched = false;
  bool cautionLatched = false;
  bool faultLatched = false;
  const char *reason = "UNINITIALIZED";
  uint8_t consecutiveFaults = 0;
  uint32_t lastFaultAt = 0;
  bool pendingHigh = false, stuckHighConfirmed = false;
  uint32_t highSince = 0;

  uint32_t lastGood = 0;
  uint32_t lastMeasurement = 0;
  uint32_t sequence = 0;
  uint32_t validSequence = 0;
  uint32_t validMeasurements = 0;
  uint32_t noEchoMeasurements = 0;
  uint32_t faultMeasurements = 0;
  uint8_t consecutiveValid = 0;
  bool latestValid = false;

  uint8_t consecutiveNoEcho = 0;
};

enum Mode {
  MANUAL,
  FOLLOW_LINE,
  CHECK_SIDES,
  TURN_OUT,
  BYPASS,
  TURN_IN,
  FORWARD_CLEAR,
  FIND_LINE,
  ALIGN_LINE,
  OFFSET_OUT,
  TURN_PARALLEL,
  ALIGN_HEADING,
  ABORTED
};

enum class WheelMotionStatus {
  WHEEL_IDLE, WHEEL_LOW_SPEED, WHEEL_ACCELERATING, WHEEL_MOVING,
  WHEEL_STALL_SUSPECTED, WHEEL_STALL_CONFIRMED
};

enum class MotionContext {
  IDLE, LINE_STRAIGHT, GENTLE_LEFT, GENTLE_RIGHT, SHARP_LEFT, SHARP_RIGHT,
  LINE_RECOVERY, LINE_AMBIGUOUS, AVOID_PRECISE
};

struct WheelMonitor {
  int targetPWM = 0, actualPWM = 0, direction = 0;
  uint32_t lastCount = 0, pulseDelta = 0, lastPulseAt = 0;
  uint32_t requestSince = 0, significantSince = 0, noProgressSince = 0;
  uint32_t suspectedSince = 0, pulseIntervalMs = 0, timeoutMs = 0;
  bool active = false, significant = false, hasPulse = false;
  MotionContext context = MotionContext::IDLE;
  WheelMotionStatus status = WheelMotionStatus::WHEEL_IDLE;
};

struct RobotSnapshot { Mode mode; Sensors line; int leftPWM, rightPWM, leftTarget, rightTarget;
  float raw[3], filtered[3]; EchoMeasurement measurement[3]; uint32_t leftPulses, rightPulses; };
}
