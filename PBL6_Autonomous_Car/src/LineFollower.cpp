#include "LineFollower.h"
#include "../include/PinConfig.h"
#include <ctype.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

using namespace config;

uint8_t LineFollower::readHigh() const {
  uint8_t mask = 0;
  for (int i = 0; i < LINE_COUNT; ++i)
    if (digitalRead(pins::LINE[i]) == HIGH) mask |= (1 << (LINE_COUNT - 1)) >> i;
  return mask;
}

uint8_t LineFollower::lineMask() const {
  return blackHigh_ ? stableHigh_ : (stableHigh_ ^ LINE_MASK);
}

bool LineFollower::validLine(uint8_t mask) {
  mask &= LINE_MASK;
  if (!mask || mask == LINE_MASK) return false;
  while (!(mask & 1)) mask >>= 1;
  return (mask & (mask + 1)) == 0; // Exactly one contiguous group.
}

float LineFollower::position(uint8_t mask) {
  int sum = 0, count = 0;
  for (int i = 0; i < LINE_COUNT; ++i) {
    if (mask & ((1 << (LINE_COUNT - 1)) >> i)) { sum += LINE_WEIGHT[i]; ++count; }
  }
  return count ? (float)sum / count : 0.0f;
}

int LineFollower::runningPWM(int pwm) {
  pwm = constrain(pwm, -255, 255);
  if (!pwm) return 0;
  return pwm > 0 ? max(MIN_PWM, pwm) : min(-MIN_PWM, pwm);
}

int LineFollower::ramp(int current, int target) {
  target = runningPWM(target);
  if (!target) return 0;
  if ((current < 0 && target > 0) || (current > 0 && target < 0)) return 0;
  int magnitude = abs(current), desired = abs(target);
  magnitude = magnitude < desired ? min(magnitude + PWM_RISE_STEP, desired)
                                  : max(magnitude - PWM_FALL_STEP, desired);
  magnitude = max(MIN_PWM, magnitude);
  return target > 0 ? magnitude : -magnitude;
}

void LineFollower::setWheel(uint8_t enable, uint8_t a, uint8_t b, int pwm, bool inverted) {
  if (inverted) pwm = -pwm;
  ledcWrite(enable, 0); // Disable PWM before changing direction pins.
  digitalWrite(a, pwm > 0 ? HIGH : LOW);
  digitalWrite(b, pwm < 0 ? HIGH : LOW);
  ledcWrite(enable, abs(pwm));
}

int LineFollower::startBoost(int target, int previous, bool allowed, uint32_t now,
                             bool &active, uint32_t &since) {
  if (!target || !allowed) active = false;
  else if (!previous) { active = true; since = now; }
  if (active && now - since >= START_BOOST_MS) active = false;
  if (!active) return target;
  const int magnitude = min(MAX_MOTOR_PWM, max(abs(target), START_BOOST_PWM));
  return target > 0 ? magnitude : -magnitude;
}

void LineFollower::drive(int left, int right, bool allowBoost) {
  left = motorReady_ ? runningPWM(left) : 0;
  right = motorReady_ ? runningPWM(right) : 0;
  const uint32_t now = millis();
  left_ = startBoost(left, nominalLeft_, allowBoost, now, boostLeft_, boostLeftSince_);
  right_ = startBoost(right, nominalRight_, allowBoost, now, boostRight_, boostRightSince_);
  // A restarting inner wheel must never overpower the outside wheel.
  // Preserve the nominal speed ratio, even during the short boost.
  if (left > 0 && right > 0) {
    if (left < right) left_ = min(left_, max(MIN_PWM, left * right_ / right));
    if (right < left) right_ = min(right_, max(MIN_PWM, right * left_ / left));
  }
  nominalLeft_ = left; nominalRight_ = right;
  setWheel(pins::ENA, pins::IN1, pins::IN2, left_, INVERT_LEFT_MOTOR);
  setWheel(pins::ENB, pins::IN3, pins::IN4, right_, INVERT_RIGHT_MOTOR);
}

void LineFollower::smoothDrive(int left, int right, bool allowBoost) {
  // Ramp the nominal PWM, not the temporary boosted output.
  int l = ramp(nominalLeft_, left), r = ramp(nominalRight_, right);
  if (!allowBoost) {
    l = constrain(l, -abs(left), abs(left));
    r = constrain(r, -abs(right), abs(right));
  }
  drive(l, r, allowBoost);
}

void LineFollower::stop(const char *reason) {
  mode_ = Mode::STOPPED;
  action_ = reason;
  error_ = derivative_ = 0;
  centerGap_ = false; lastLine_ = 0;
  drive(0, 0);
}

void LineFollower::begin() {
  Serial.begin(115200);
  // Put all motor controls low before enabling either PWM channel.
  const uint8_t outputs[] = {pins::ENA, pins::IN1, pins::IN2, pins::ENB, pins::IN3, pins::IN4};
  for (uint8_t pin : outputs) { pinMode(pin, OUTPUT); digitalWrite(pin, LOW); }
  const bool leftReady = ledcAttach(pins::ENA, PWM_FREQUENCY, PWM_RESOLUTION);
  const bool rightReady = ledcAttach(pins::ENB, PWM_FREQUENCY, PWM_RESOLUTION);
  motorReady_ = leftReady && rightReady;
  for (uint8_t pin : pins::LINE) pinMode(pin, INPUT);
  rawHigh_ = previousRaw_ = stableHigh_ = readHigh();
  lastControl_ = lastDebug_ = millis();
  for (int i = 0; i < LINE_COUNT; ++i) changedAt_[i] = lastControl_;
  stop(motorReady_ ? "READY_STOPPED" : "PWM_INIT_FAILED");
  Serial.println("4-LINE READY | GPIO left->right: 16 36 39 17 | center GPIO32 unused");
  Serial.println("A=FOLLOW S=STOP D=DEBUG Q=STREAM P0=BLACK_LOW P1=BLACK_HIGH");
  Serial.println("90..180=BASE | F/B/L/R=700ms motor test at BASE | no sonar/encoder/Pi");
  Serial.printf("POWER: BASE=%d START_BOOST=%d/%lums HARD_TURN=%d MAX=%d\n",
    DEFAULT_BASE_PWM, START_BOOST_PWM, (unsigned long)START_BOOST_MS, HARD_TURN_PWM, MAX_MOTOR_PWM);
  printDebug();
}

void LineFollower::updateSensors(uint32_t now) {
  rawHigh_ = readHigh();
  for (int i = 0; i < LINE_COUNT; ++i) {
    const uint8_t bit = (1 << (LINE_COUNT - 1)) >> i;
    if ((rawHigh_ ^ previousRaw_) & bit) changedAt_[i] = now;
    if (now - changedAt_[i] >= DEBOUNCE_MS) {
      stableHigh_ = (stableHigh_ & ~bit) | (rawHigh_ & bit);
    }
  }
  previousRaw_ = rawHigh_;
}

void LineFollower::follow(uint32_t elapsed) {
  const uint8_t mask = lineMask();
  // Lost during a curve: keep turning toward the last observed line instead
  // of driving straight off the track. Recovery is bounded, never a startup.
  if (!mask && lastLine_) {
    if (!centerGap_) { centerGap_ = true; gapStarted_ = millis(); }
    const float lastPosition = position(lastLine_);
    const uint32_t limit = lastPosition == 0 ? CENTER_GAP_MS : LOST_TURN_MS;
    if (millis() - gapStarted_ < limit) {
      if (lastPosition < 0) {
        action_ = "RECOVER_LEFT"; smoothDrive(0, RECOVERY_PWM, false);
      } else if (lastPosition > 0) {
        action_ = "RECOVER_RIGHT"; smoothDrive(RECOVERY_PWM, 0, false);
      } else {
        action_ = "CENTER_GAP_LIMITED"; smoothDrive(MIN_PWM, MIN_PWM, false);
      }
      return;
    }
  }
  if (!validLine(mask)) {
    stop(!mask ? "STOP_LINE_LOST" : mask == LINE_MASK ? "STOP_ALL_BLACK" : "STOP_AMBIGUOUS_LINE");
    printDebug();
    return;
  }
  centerGap_ = false; lastLine_ = mask;
  const float observed = position(mask);
  // Counter-rotate as in manual L/R instead of relying on one powered wheel.
  if (fabsf(observed) >= HARD_TURN_ERROR_CM) {
    error_ = observed; derivative_ = 0;
    const int outer = constrain(base_ + TURN_BOOST_PWM, HARD_TURN_PWM, MAX_MOTOR_PWM);
    if (observed < 0) { action_ = "HARD_LEFT"; smoothDrive(-HARD_TURN_REVERSE_PWM, outer); }
    else { action_ = "HARD_RIGHT"; smoothDrive(outer, -HARD_TURN_REVERSE_PWM); }
    return;
  }
  // Once centered, stop the old steering correction immediately. When the
  // line crosses sides, discard the lag that would keep steering the wrong way.
  if (observed == 0) {
    error_ = derivative_ = 0;
    action_ = "FOLLOW_STRAIGHT"; smoothDrive(base_, base_);
    return;
  }
  if (observed * error_ < 0) { error_ = 0; derivative_ = 0; }
  const float previous = error_;
  error_ += ERROR_ALPHA * (observed - error_);
  const float slope = (error_ - previous) * 1000.0f / max((uint32_t)CONTROL_MS, elapsed);
  derivative_ += DERIVATIVE_ALPHA * (slope - derivative_);
  const int correction = constrain((int)(KP * error_ + KD * derivative_),
                                   -MAX_CORRECTION, MAX_CORRECTION);
  // Scale the boost by measured lateral error in cm, not sensor index.
  // An inner sensor at 1cm gets 1/3 of the 3cm outer-sensor boost.
  const int boost = (int)(TURN_BOOST_PWM * min(fabsf(observed), OUTER_SENSOR_CM) / OUTER_SENSOR_CM);
  int left = constrain(base_ + correction + (correction > 0 ? boost : 0), 0, MAX_MOTOR_PWM);
  int right = constrain(base_ - correction + (correction < 0 ? boost : 0), 0, MAX_MOTOR_PWM);
  const int runningLeft = runningPWM(left), runningRight = runningPWM(right);
  // At the motor's minimum PWM, stop the inner wheel to preserve steering.
  if (left != right && runningLeft == runningRight) {
    if (left < right) left = 0;
    else right = 0;
  }
  action_ = correction < 0 ? "FOLLOW_LEFT" : correction > 0 ? "FOLLOW_RIGHT" : "FOLLOW_STRAIGHT";
  smoothDrive(left, right);
}

void LineFollower::printDebug() {
  const uint8_t line = lineMask();
  Serial.printf("RAW=%d%d%d%d LINE=%d%d%d%d BLACK=%s POS_CM=%.2f BASE=%d PWM=%d,%d MODE=%s ACTION=%s\n",
    !!(rawHigh_&8), !!(rawHigh_&4), !!(rawHigh_&2), !!(rawHigh_&1),
    !!(line&8), !!(line&4), !!(line&2), !!(line&1), blackHigh_ ? "HIGH" : "LOW",
    position(line), base_, left_, right_, mode_ == Mode::FOLLOWING ? "FOLLOW" :
    mode_ == Mode::MOTOR_TEST ? "TEST" : "STOP", action_);
}

void LineFollower::command(const char *text) {
  char cmd[24];
  while (isspace((unsigned char)*text)) ++text;
  const size_t length = strlen(text);
  if (length >= sizeof(cmd)) { stop("COMMAND_TOO_LONG"); printDebug(); return; }
  memcpy(cmd, text, length + 1);
  size_t end = length;
  while (end && isspace((unsigned char)cmd[end-1])) cmd[--end] = '\0';
  for (size_t i = 0; i < end; ++i) cmd[i] = (char)toupper((unsigned char)cmd[i]);
  if (!end) return;
  if (!strcmp(cmd,"S") || !strcmp(cmd,"M")) { stop("STOP_COMMAND"); printDebug(); }
  else if (!strcmp(cmd,"D")) printDebug();
  else if (!strcmp(cmd,"Q")) { streaming_ = !streaming_; printDebug(); }
  else if (!strcmp(cmd,"P0") || !strcmp(cmd,"P1")) {
    stop("POLARITY_CHANGED");
    blackHigh_ = cmd[1] == '1';
    rawHigh_ = previousRaw_ = stableHigh_ = readHigh();
    for (int i = 0; i < LINE_COUNT; ++i) changedAt_[i] = millis();
    printDebug();
  }
  else if (!strcmp(cmd,"A")) {
    stop("START_CHECK");
    if (!motorReady_) action_ = "PWM_INIT_FAILED";
    else if (!validLine(lineMask())) action_ = "START_BLOCKED_CHECK_LINE_OR_POLARITY";
    else {
      mode_ = Mode::FOLLOWING;
      error_ = position(lineMask()); derivative_ = 0;
      lastLine_ = lineMask(); centerGap_ = false;
      lastControl_ = millis(); action_ = "FOLLOW_ENABLED";
    }
    printDebug();
  }
  else if (end == 1 && strchr("FBLR", cmd[0])) {
    stop("MOTOR_TEST");
    if (!motorReady_) { action_ = "PWM_INIT_FAILED"; printDebug(); return; }
    mode_ = Mode::MOTOR_TEST; testStarted_ = millis();
    action_ = cmd[0]=='F' ? "TEST_FORWARD" : cmd[0]=='B' ? "TEST_BACKWARD" :
              cmd[0]=='L' ? "TEST_LEFT" : "TEST_RIGHT";
    const int left = (cmd[0]=='B' || cmd[0]=='L') ? -base_ : base_;
    const int right = (cmd[0]=='B' || cmd[0]=='R') ? -base_ : base_;
    drive(left, right); printDebug();
  }
  else {
    bool numeric = true;
    for (size_t i = 0; i < end; ++i) if (!isdigit((unsigned char)cmd[i])) numeric = false;
    const long value = numeric ? strtol(cmd, nullptr, 10) : -1;
    if (value == 0) { stop("ZERO_SPEED"); printDebug(); }
    else if (value > 0 && value <= MAX_BASE_PWM) {
      base_ = max(MIN_PWM, (int)value); printDebug();
    } else Serial.println("ERR: A S D Q P0 P1 F B L R or speed 0..180");
  }
}

void LineFollower::dispatchSerial() {
  if (commandOverflow_) { stop("COMMAND_TOO_LONG"); printDebug(); }
  else if (commandLength_) { commandBuffer_[commandLength_] = '\0'; command(commandBuffer_); }
  commandLength_ = 0; commandOverflow_ = false;
}

void LineFollower::pollSerial(uint32_t now) {
  for (int budget = 0; budget < 32 && Serial.available(); ++budget) {
    const char c = (char)Serial.read(); lastByte_ = now;
    if (c == '\n' || c == '\r') dispatchSerial();
    else if (commandLength_ < sizeof(commandBuffer_) - 1) commandBuffer_[commandLength_++] = c;
    else commandOverflow_ = true;
  }
  if ((commandLength_ || commandOverflow_) && now - lastByte_ >= SERIAL_IDLE_MS) dispatchSerial();
}

void LineFollower::tick() {
  uint32_t now = millis();
  updateSensors(now);
  pollSerial(now);
  // A command may set testStarted_/lastControl_ after the earlier timestamp.
  // Refresh after parsing/logging to avoid unsigned underflow and immediate stop.
  now = millis();
  if (mode_ == Mode::MOTOR_TEST && now - testStarted_ >= MOTOR_TEST_MS) {
    stop("MOTOR_TEST_COMPLETE"); printDebug();
  }
  if ((boostLeft_ && now - boostLeftSince_ >= START_BOOST_MS) ||
      (boostRight_ && now - boostRightSince_ >= START_BOOST_MS)) {
    drive(nominalLeft_, nominalRight_);
  }
  if (now - lastControl_ >= CONTROL_MS) {
    const uint32_t elapsed = now - lastControl_;
    lastControl_ = now;
    if (mode_ == Mode::FOLLOWING) follow(elapsed);
    else if (mode_ == Mode::MOTOR_TEST) {
      // Refresh the output so the boost expires while the 700ms test continues.
      drive(nominalLeft_, nominalRight_);
    }
  }
  if (streaming_ && now - lastDebug_ >= DEBUG_MS) { lastDebug_ = now; printDebug(); }
}

LineFollower::Status LineFollower::status() const {
  return {mode_, rawHigh_, lineMask(), blackHigh_, motorReady_, base_, left_, right_, position(lineMask()), action_};
}
