#include "app/RobotApp.h"
#include "PinConfig.h"
#include <cassert>
#include <iostream>
uint32_t fakeNow = 1000;
int pins[40] = {};
SerialStub Serial;
using namespace pbl6;
using namespace pbl6::config;

void verify(const RobotContext &ctx) {
  for (int value : {ctx.currentLeft, ctx.currentRight, ctx.targetLeftPWM, ctx.targetRightPWM})
    assert(value == 0 || (abs(value) >= MIN_MOVE_PWM && abs(value) <= 255));
  assert(motorDuty()[ENA] == abs(ctx.currentLeft));
  assert(motorDuty()[ENB] == abs(ctx.currentRight));
}

int main() {
  RobotApp app;
  auto &ctx = app.testContext();
  auto &motor = app.testMotorDriver();
  auto &motion = app.testMotionController();
  auto &line = app.testLineController();
  // Every manual/direct wheel request, including zero and saturation.
  for (int pwm = -300; pwm <= 300; ++pwm) {
    motor.drive(pwm, -pwm);
    verify(ctx);
    assert((pwm == 0) == (ctx.currentLeft == 0));
    if (pwm) assert((ctx.currentLeft > 0) == (pwm > 0));
  }
  // Ramp never emits the dead band, preserves a zero tick at reversal.
  motor.stopMotors();
  motion.smoothDrive(1, -1);
  assert(ctx.currentLeft == MIN_MOVE_PWM && ctx.currentRight == -MIN_MOVE_PWM);
  for (int i = 0; i < 30; ++i) { motion.smoothDrive(255, -255); verify(ctx); }
  motion.smoothDrive(-100, 100);
  assert(ctx.currentLeft == 0 && ctx.currentRight == 0);
  motion.smoothDrive(-100, 100);
  assert(ctx.currentLeft == -MIN_MOVE_PWM && ctx.currentRight == MIN_MOVE_PWM);
  motion.smoothDrive(0, 0);
  assert(ctx.currentLeft == 0 && ctx.currentRight == 0);
  verify(ctx);
  // Encoder sync at the floor: trimmed wheel must still receive >=MIN_MOVE_PWM.
  motion.smoothDrive(MIN_MOVE_PWM, MIN_MOVE_PWM);
  ctx.encoderLeftPulses += 5;
  for (int i = 0; i < 10; ++i) { motion.smoothDrive(MIN_MOVE_PWM, MIN_MOVE_PWM); verify(ctx); }
  assert(ctx.currentLeft >= MIN_MOVE_PWM && ctx.currentRight > ctx.currentLeft);
  // Completed encoder wheel remains zero, unfinished wheel keeps moving.
  motor.stopMotors(); motion.resetEncoderPhase();
  ctx.encoderLeftPulses += 3;
  assert(!motion.encoderMove(2, 2, 1));
  assert(ctx.currentLeft == 0 && ctx.currentRight == MIN_MOVE_PWM); verify(ctx);
  ctx.encoderRightPulses += 3;
  assert(motion.encoderMove(2, 2, 1));
  assert(ctx.currentLeft == 0 && ctx.currentRight == 0);
  // At a sonar cap of MIN_MOVE_PWM, left/right line corrections must not flatten.
  const Sensors patterns[] = {{false,false,true,false,false}, {true,false,false,false,false},
    {false,false,false,false,true}, {true,true,false,false,false}, {false,false,false,true,true},
    {true,true,true,true,true}, {true,false,false,false,true}};
  for (int index = 0; index < 7; ++index) {
    motor.stopMotors(); line.resetLineController(); ctx.stable = patterns[index];
    for (int i = 0; i < 8; ++i) {
      fakeNow += 10; line.followLine(MIN_MOVE_PWM, MIN_MOVE_PWM); verify(ctx);
      assert(ctx.currentLeft <= MIN_MOVE_PWM && ctx.currentRight <= MIN_MOVE_PWM);
    }
    if (index == 1 || index == 3) assert(ctx.currentLeft == 0 && ctx.currentRight == MIN_MOVE_PWM);
    else if (index == 2 || index == 4) assert(ctx.currentLeft == MIN_MOVE_PWM && ctx.currentRight == 0);
    else assert(ctx.currentLeft == MIN_MOVE_PWM && ctx.currentRight == MIN_MOVE_PWM);
  }
  // Bounded recovery retains the last steering direction and then stops.
  line.resetLineController(); ctx.stable = {true,false,false};
  fakeNow += 10; line.followLine(MIN_MOVE_PWM, MIN_MOVE_PWM);
  ctx.stable = {false,false,false};
  fakeNow += 10; line.followLine(MIN_MOVE_PWM, MIN_MOVE_PWM);
  assert(ctx.currentLeft == 0 && ctx.currentRight == MIN_MOVE_PWM); verify(ctx);
  fakeNow += LINE_LOSS_RECOVERY_MS; line.followLine(MIN_MOVE_PWM, MIN_MOVE_PWM);
  assert(ctx.currentLeft == 0 && ctx.currentRight == 0);
  // Low manual speeds are reported as MIN_MOVE_PWM; speed zero remains stop.
  for (char command : {'F','B','L','R'}) {
    app.commandSpeed(1); app.commandManual(command);
    assert(ctx.baseSpeed == MIN_MOVE_PWM); verify(ctx);
    assert(abs(ctx.currentLeft) == MIN_MOVE_PWM && abs(ctx.currentRight) == MIN_MOVE_PWM);
    app.commandStop();
    assert(ctx.currentLeft == 0 && ctx.currentRight == 0);
  }
  app.commandSpeed(0); app.commandManual('F');
  assert(ctx.currentLeft == 0 && ctx.currentRight == 0);
  // Safety stops remain zero despite the new output floor.
  ctx.mode = FOLLOW_LINE;
  ctx.sonar[FRONT].latestValid = true;
  ctx.sonar[FRONT].lastGood = fakeNow;
  ctx.sonar[FRONT].raw = 3;
  motor.drive(100, 100); app.updateControl();
  assert(ctx.mode == ABORTED && ctx.currentLeft == 0 && ctx.currentRight == 0);
  verify(ctx);
  std::cout << "PASS: PWM floor, hardware duty, ramp/reversal, sync, encoder completion, line steering/recovery, manual and emergency stop\n";
}
