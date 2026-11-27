#include "drivers/UltrasonicSensor.h"
#include "PinConfig.h"
#include <string.h>

namespace pbl6 {
using namespace config;
using namespace gpio;

float UltrasonicSensor::median3(float a, float b, float c) {
  if (a > b) {
    float t = a; a = b; b = t;
  }

  if (b > c) {
    float t = b; b = c; c = t;
  }

  if (a > b) {
    float t = a; a = b; b = t;
  }

  return b;
}

void UltrasonicSensor::resetSonarHistory(uint8_t i) {
  SonarFilter &s = ctx_.sonar[i];
  s.count = s.index = 0;
  s.filtered = s.median = NAN;
  s.previousRaw = NAN;
  for (int j = 0; j < 3; j++) s.samples[j] = NAN;
}

void UltrasonicSensor::refreshSonarStatus(uint8_t i) {
  SonarFilter &s = ctx_.sonar[i];
  if (s.status == SONAR_WAITING || s.status == SONAR_FAULT) return;
  // LOST means the polling stream is stale, NOT repeated ordinary timeouts.
  if (s.sequence != 0 && millis() - s.lastMeasurement > SENSOR_STALE_MS) {
    s.status = SONAR_LOST;
    s.consecutiveValid = 0;
  }
}

void UltrasonicSensor::addSonarSample(uint8_t i, unsigned long us, bool signalFault, const char *faultReason) {
  SonarFilter &s = ctx_.sonar[i];
  uint32_t now = millis();
  refreshSonarStatus(i);
  bool resetHistory = s.status == SONAR_LOST || s.status == SONAR_FAULT ||
                      (s.faultLatched && s.consecutiveValid == 0) ||
                      (s.consecutiveNoEcho >= SONAR_FILTER_RESET_LOSSES && s.consecutiveValid == 0) ||
                      (s.validMeasurements != 0 && now - s.lastGood > SONAR_FILTER_RESET_MS);
  s.lastMeasurement = now;
  s.sequence++;
  s.latestValid = false;

  float cm = us * 0.0343f / 2.0f;
  if (signalFault || (us != 0 && (!isfinite(cm) || cm < MIN_VALID_CM || cm > MAX_VALID_CM))) {
    s.status = SONAR_FAULT;
    s.measurement = EchoMeasurement::SIGNAL_FAULT;
    s.faultLatched = true;
    s.reason = signalFault ? (faultReason ? faultReason : "SIGNAL_ABNORMAL") :
               (cm < MIN_VALID_CM ? "PULSE_TOO_SHORT" : "PULSE_EXCEEDS_TIMEOUT");
    s.lastFaultAt = now;
    if (s.consecutiveFaults < 255) s.consecutiveFaults++;
    s.faultMeasurements++;
    s.consecutiveValid = 0;
    s.raw = NAN;
    // Preserve old MED/EMA for diagnostics, never for clearance.
    return;
  }
  if (us == 0) {
    s.reason = "TIMEOUT";
    s.measurement = EchoMeasurement::NO_ECHO;
    s.noEchoMeasurements++;
    if (s.consecutiveNoEcho < 255) s.consecutiveNoEcho++;
    s.consecutiveValid = 0;
    s.raw = NAN;
    s.status = SONAR_TEMP_LOSS;
    return;
  }

  if (resetHistory) resetSonarHistory(i);
  s.previousRaw = s.consecutiveValid > 0 ? s.raw : NAN;
  s.raw = cm;
  s.reason = cm > MAX_USAGE_CM ? "OUTSIDE_USAGE_RANGE" : "ECHO_OK";
  s.consecutiveNoEcho = 0;
  s.lastValidRaw = cm;
  s.measurement = EchoMeasurement::ECHO_VALID;
  s.latestValid = true;
  s.lastGood = now;
  s.validSequence++;
  s.validMeasurements++;
  if (s.consecutiveValid < 255) s.consecutiveValid++;

  s.samples[s.index] = cm;
  s.index = (s.index + 1) % 3;
  if (s.count < 3) s.count++;
  s.median = cm;
  if (s.count == 2) s.median = (s.samples[0] + s.samples[1]) / 2.0f;
  else if (s.count == 3) s.median = median3(s.samples[0], s.samples[1], s.samples[2]);

  if (!isfinite(s.filtered)) s.filtered = s.median;
  else {
    s.filtered = EMA_ALPHA * s.median + (1.0f - EMA_ALPHA) * s.filtered;
    // Three mutually consistent valid samples establish a changed distance.
    // Rebase only then, avoiding an old EMA tail without accepting one spike.
    if (s.count == 3) {
      float spread = max(s.samples[0], max(s.samples[1], s.samples[2])) -
                     min(s.samples[0], min(s.samples[1], s.samples[2]));
      if (spread <= MEDIAN_STABLE_SPREAD_CM &&
          fabsf(s.filtered - s.median) > EMA_REBASE_DELTA_CM) s.filtered = s.median;
    }
  }
  if (s.consecutiveValid >= SONAR_RECOVERY_SAMPLES) {
    s.status = SONAR_OK;
    s.consecutiveNoEcho = 0;
    s.faultLatched = false;
    s.consecutiveFaults = 0;
  } else s.status = SONAR_TEMP_LOSS; // Fresh raw, but RECOVERING, not clear yet.

  float nearThreshold = i == FRONT ? OBSTACLE_CM :
                        SIDE_MIN_GAP_CM + (i == LEFT ? LEFT_BODY_OFFSET_CM : RIGHT_BODY_OFFSET_CM);
  float cautionThreshold = i == FRONT ? FRONT_WARNING_CM : nearThreshold;
  if (cm <= nearThreshold) s.nearLatched = true;
  if (cm <= cautionThreshold) s.cautionLatched = true;
  float nearRelease = i == FRONT ? FRONT_ALERT_RELEASE_CM : nearThreshold + SIDE_RESUME_MARGIN_CM;
  float cautionRelease = i == FRONT ? FRONT_CAUTION_RELEASE_CM : nearRelease;
  if (s.consecutiveValid >= SONAR_RECOVERY_SAMPLES && isfinite(s.previousRaw)) {
    if (min(cm, min(s.previousRaw, s.filtered)) >= nearRelease) s.nearLatched = false;
    if (min(cm, min(s.previousRaw, s.filtered)) >= cautionRelease) s.cautionLatched = false;
  }
}

void UltrasonicSensor::inspectPendingEcho(uint8_t i) {
  SonarFilter &s = ctx_.sonar[i];
  if (digitalRead(ECHO[i]) == LOW) {
    s.pendingHigh = s.stuckHighConfirmed = false;
  } else if (s.pendingHigh && millis() - s.highSince >= ECHO_HIGH_FAULT_MS) {
    s.pendingHigh = false;
    s.stuckHighConfirmed = true;
    addSonarSample(i, 0, true, "ECHO_STUCK_HIGH");
  }
}

void UltrasonicSensor::pollSonar() {
  uint32_t now = millis();
  for (int j = 0; j < 3; j++) { inspectPendingEcho(j); refreshSonarStatus(j); }

  if (now - ctx_.lastSonar < SONAR_GAP_MS) {
    return;
  }

  ctx_.lastSonar = now;

  // FRONT -> LEFT -> FRONT -> RIGHT
  uint8_t i;

  switch (ctx_.nextSonar) {
    case 0: i = FRONT; break;
    case 1: i = LEFT;  break;
    case 2: i = FRONT; break;
    default: i = RIGHT; break;
  }

  ctx_.nextSonar = (ctx_.nextSonar + 1) % 4;

  if (digitalRead(ECHO[i]) == HIGH) {
    // A single HIGH observation is not proof of a stuck pin. Wait for a
    // falling edge over subsequent loop iterations; do not trigger while busy.
    if (ctx_.sonar[i].stuckHighConfirmed) addSonarSample(i, 0, true, "ECHO_STUCK_HIGH");
    else {
      if (!ctx_.sonar[i].pendingHigh) { ctx_.sonar[i].pendingHigh = true; ctx_.sonar[i].highSince = now; }
      addSonarSample(i, 0);
      ctx_.sonar[i].reason = "ECHO_BUSY_RETRY";
    }
    return;
  }

  digitalWrite(TRIG[i], LOW);
  delayMicroseconds(3);

  digitalWrite(TRIG[i], HIGH);
  delayMicroseconds(10);

  digitalWrite(TRIG[i], LOW);

  unsigned long us = pulseIn(
    ECHO[i],
    HIGH,
    ECHO_TIMEOUT_US
  );

  // A far echo may still be HIGH at the 12ms timeout. Diagnose it only if
  // HIGH persists, instead of converting every out-of-range pulse to FAULT.
  bool incomplete = us == 0 && digitalRead(ECHO[i]) == HIGH;
  addSonarSample(i, us);
  if (incomplete) {
    ctx_.sonar[i].pendingHigh = true;
    ctx_.sonar[i].highSince = millis();
    ctx_.sonar[i].reason = "TIMEOUT_WAITING_FALL";
  }
}

bool UltrasonicSensor::sonarOk(uint8_t i) {
  refreshSonarStatus(i);
  return ctx_.sonar[i].status == SONAR_OK && ctx_.sonar[i].latestValid &&
         ctx_.sonar[i].consecutiveValid >= SONAR_RECOVERY_SAMPLES &&
         isfinite(ctx_.sonar[i].raw) && isfinite(ctx_.sonar[i].filtered) &&
         millis() - ctx_.sonar[i].lastGood <= SENSOR_STALE_MS;
}

bool UltrasonicSensor::sonarUsable(uint8_t i) {
  return sonarOk(i);
}

bool UltrasonicSensor::confirmedClear(uint8_t i, float minimumCm) {
  return sonarOk(i) && isfinite(ctx_.sonar[i].previousRaw) &&
         ctx_.sonar[i].raw >= minimumCm && ctx_.sonar[i].previousRaw >= minimumCm &&
         ctx_.sonar[i].filtered >= minimumCm;
}

bool UltrasonicSensor::sonarNear(uint8_t i, float thresholdCm) {
  // Stop on the first new close echo even while RECOVERING. A HELD value
  // cannot fabricate a new near observation, or a new edge/clear observation.
  bool freshEcho = ctx_.sonar[i].latestValid && isfinite(ctx_.sonar[i].raw) &&
                   millis() - ctx_.sonar[i].lastGood <= SENSOR_STALE_MS;
  return freshEcho && (ctx_.sonar[i].raw <= thresholdCm ||
                      (sonarOk(i) && ctx_.sonar[i].filtered <= thresholdCm));
}

const char * UltrasonicSensor::sonarStatusName(uint8_t i) {
  refreshSonarStatus(i);
  switch (ctx_.sonar[i].status) {
    case SONAR_WAITING: return "WAITING";
    case SONAR_OK: return "OK";
    case SONAR_TEMP_LOSS: return "TEMP_LOSS";
    case SONAR_LOST: return "LOST";
    case SONAR_FAULT: return "FAULT";
    default: return "UNKNOWN";
  }
}

const char * UltrasonicSensor::sonarDataName(uint8_t i) {
  refreshSonarStatus(i);
  if (ctx_.sonar[i].status == SONAR_LOST) return "STALE";
  if (ctx_.sonar[i].validMeasurements == 0) return "UNKNOWN";
  uint32_t age = millis() - ctx_.sonar[i].lastGood;
  if (ctx_.sonar[i].latestValid && age <= SENSOR_STALE_MS) return "FRESH";
  if (age > SONAR_HOLD_MS || ctx_.sonar[i].status == SONAR_FAULT) return "STALE";
  return ctx_.sonar[i].latestValid ? "FRESH" : "HELD";
}

bool UltrasonicSensor::measurementFresh(uint8_t i) {
  return ctx_.sonar[i].measurement != EchoMeasurement::UNINITIALIZED &&
         millis() - ctx_.sonar[i].lastMeasurement <= SENSOR_STALE_MS;
}

ClearanceState UltrasonicSensor::sonarClearance(uint8_t i) {
  float nearThreshold = i == FRONT ? FRONT_WARNING_CM :
                        SIDE_MIN_GAP_CM + (i == LEFT ? LEFT_BODY_OFFSET_CM : RIGHT_BODY_OFFSET_CM);
  float clearThreshold = i == FRONT ? FRONT_CAUTION_RELEASE_CM : nearThreshold + SIDE_RESUME_MARGIN_CM;
  if (ctx_.sonar[i].latestValid && millis() - ctx_.sonar[i].lastGood <= SENSOR_STALE_MS &&
      ctx_.sonar[i].raw <= nearThreshold) return ClearanceState::NEAR;
  if (confirmedClear(i, clearThreshold)) return ClearanceState::CLEAR;
  return ClearanceState::UNKNOWN;
}

const char * UltrasonicSensor::measurementName(uint8_t i) {
  switch (ctx_.sonar[i].measurement) {
    case EchoMeasurement::ECHO_VALID: return "VALID";
    case EchoMeasurement::NO_ECHO: return "NO_ECHO";
    case EchoMeasurement::SIGNAL_FAULT: return "FAULT";
    default: return "UNINITIALIZED";
  }
}

const char * UltrasonicSensor::clearanceName(uint8_t i) {
  switch (sonarClearance(i)) {
    case ClearanceState::NEAR: return "NEAR";
    case ClearanceState::CLEAR: return "CLEAR";
    default: return "UNKNOWN";
  }
}

void UltrasonicSensor::beginSonar() {
  for(int i=0;i<3;i++){ pinMode(TRIG[i], OUTPUT); digitalWrite(TRIG[i], LOW); pinMode(ECHO[i], INPUT); }
}

}
