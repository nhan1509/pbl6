#include "drivers/MotorDriver.h"
#include "PinConfig.h"
#include <string.h>

namespace pbl6 {
using namespace config;
using namespace gpio;

int MotorDriver::normalizePWM(int pwm) {
  pwm = constrain(pwm, -255, 255);
  if (pwm == 0) return 0;
  return pwm > 0 ? max(pwm, MIN_MOVE_PWM) : min(pwm, -MIN_MOVE_PWM);
}

void MotorDriver::setMotor(int a, int b, int en, int pwm) {
  pwm = normalizePWM(pwm);

  digitalWrite(a, pwm > 0 ? HIGH : LOW);
  digitalWrite(b, pwm < 0 ? HIGH : LOW);

  ledcWrite(en, abs(pwm));
}

void MotorDriver::applyMotorPWM(int left, int right) {
  left = normalizePWM(left);
  right = normalizePWM(right);
  if(ctx_.pi.enabled) {
    if(ctx_.pi.held || ctx_.pi.fault) left=right=0;
    else {
      left=constrain(left,-ctx_.pi.speedCap,ctx_.pi.speedCap);
      right=constrain(right,-ctx_.pi.speedCap,ctx_.pi.speedCap);
    }
  }
  setMotor(IN1, IN2, ENA, left);
  setMotor(IN3, IN4, ENB, right);

  ctx_.currentLeft = left;
  ctx_.currentRight = right;
}

void MotorDriver::drive(int left, int right) {
  ctx_.targetLeftPWM = normalizePWM(left);
  ctx_.targetRightPWM = normalizePWM(right);
  applyMotorPWM(ctx_.targetLeftPWM, ctx_.targetRightPWM);
}

void MotorDriver::stopMotors() {
  drive(0, 0);
  ctx_.syncLeftTarget = ctx_.syncRightTarget = 0;
}

void MotorDriver::beginPins() {
  pinMode(IN1, OUTPUT); pinMode(IN2, OUTPUT); pinMode(IN3, OUTPUT); pinMode(IN4, OUTPUT);
}

void MotorDriver::beginPWM() {
  ledcAttach(ENA, 1000, 8); ledcAttach(ENB, 1000, 8); stopMotors();
}

}
