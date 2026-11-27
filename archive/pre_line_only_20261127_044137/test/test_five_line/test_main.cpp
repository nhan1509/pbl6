#include "app/RobotApp.h"
#include "PinConfig.h"
#include <cassert>
#include <iostream>
uint32_t fakeNow = 1000;
int pins[40] = {};
SerialStub Serial;
using namespace pbl6;
using namespace pbl6::config;
using namespace pbl6::gpio;

Sensors pattern(int bits) {
  return Sensors(bits & 16, bits & 8, bits & 4, bits & 2, bits & 1);
}
void rawPattern(int bits) {
  const int gpioPins[] = {LINE_LEFT, LINE_INNER_LEFT, LINE_CENTER, LINE_INNER_RIGHT, LINE_RIGHT};
  for (int i = 0; i < 5; ++i) pins[gpioPins[i]] =
    bits & (16 >> i) ? BLACK_LEVEL : !BLACK_LEVEL;
}
void clearSonar(RobotApp &app) {
  for (int i = 0; i < 3; ++i)
    for (int n = 0; n < 3; ++n) app.testUltrasonicSensor().addSonarSample(i, 5831);
}
int main() {
  RobotApp app;
  auto &ctx = app.testContext();
  auto &sensor = app.testLineSensor();
  auto &line = app.testLineController();
  auto &motor = app.testMotorDriver();
  assert(LINE_LEFT == 16 && LINE_INNER_LEFT == 36 && LINE_CENTER == 32 &&
         LINE_INNER_RIGHT == 39 && LINE_RIGHT == 17);
  // Exhaustive electrical mapping, centroid, ambiguity and controller output.
  for (int bits = 0; bits < 32; ++bits) {
    rawPattern(bits);
    assert(sensor.readRaw().mask() == bits);
    const Sensors s = pattern(bits);
    int count = 0, sum = 0, groups = 0;
    bool previous = false;
    for (int i = 0; i < 5; ++i) {
      bool active = bits & (16 >> i);
      if (active) { ++count; sum += i - 2; if (!previous) ++groups; }
      previous = active;
    }
    assert(s.count() == count && s.any() == (count != 0));
    assert(s.ambiguous() == (groups > 1 || bits == 31));
    assert(s.centered() == (bits == 4));
    assert(fabsf(s.position() - (count ? (float)sum / count : 0)) < 0.001f);
    ctx.stable = s; line.resetLineController(); motor.stopMotors();
    for (int tick = 0; tick < 10; ++tick) {
      fakeNow += 10; line.followLine(MIN_MOVE_PWM, MIN_MOVE_PWM);
      for (int pwm : {ctx.currentLeft, ctx.currentRight})
        assert(pwm == 0 || pwm == MIN_MOVE_PWM);
    }
    if (count && !s.ambiguous()) {
      if (sum < 0) assert(ctx.currentLeft < ctx.currentRight);
      if (sum > 0) assert(ctx.currentLeft > ctx.currentRight);
      if (sum == 0) assert(ctx.currentLeft == ctx.currentRight && ctx.currentLeft > 0);
    }
  }
  // Debounce each of the five channels independently, including inner inputs.
  for (int i = 0; i < 5; ++i) {
    rawPattern(0); ctx.stable = Sensors(); ctx.rawPrev = Sensors();
    rawPattern(16 >> i); sensor.updateLine();
    fakeNow += FILTER_MS - 1; sensor.updateLine(); assert(!ctx.stable.any());
    fakeNow += 1; sensor.updateLine(); assert(ctx.stable.mask() == (16 >> i));
    rawPattern(0); sensor.updateLine(); fakeNow += FILTER_MS;
    sensor.updateLine(); assert(!ctx.stable.any());
  }
  // Inner-only line must steer, arm the correct monitor context, recover and stop.
  for (int bits : {8, 2}) {
    ctx.mode = FOLLOW_LINE; ctx.stable = pattern(bits); line.resetLineController();
    fakeNow += 10; line.followLine(MIN_MOVE_PWM, MIN_MOVE_PWM);
    assert(ctx.encoderMotionContext() == (bits == 8 ? MotionContext::GENTLE_LEFT : MotionContext::GENTLE_RIGHT));
    ctx.stable = Sensors(); fakeNow += 10; line.followLine(MIN_MOVE_PWM, MIN_MOVE_PWM);
    assert(ctx.recoveringLine && ctx.encoderMotionContext() == MotionContext::LINE_RECOVERY);
    fakeNow += LINE_LOSS_RECOVERY_MS; line.followLine(MIN_MOVE_PWM, MIN_MOVE_PWM);
    assert(ctx.currentLeft == 0 && ctx.currentRight == 0);
    ctx.stable = pattern(4);
    for (int n = 0; n < LINE_REACQUIRE_CONFIRM; ++n) {
      fakeNow += 10; line.followLine(MIN_MOVE_PWM, MIN_MOVE_PWM);
    }
    assert(!ctx.recoveringLine && (ctx.currentLeft > 0 || ctx.currentRight > 0));
    // EMA retains the prior steering error briefly after reacquisition.
    for (int n = 0; n < 20; ++n) {
      fakeNow += 10; line.followLine(MIN_MOVE_PWM, MIN_MOVE_PWM);
    }
    assert(ctx.currentLeft > 0 && ctx.currentRight > 0);
  }
  // Avoidance must recognize either inner sensor as line evidence.
  for (int bits : {8, 2}) {
    clearSonar(app); ctx.mode = FIND_LINE; ctx.settlingMotion = false;
    ctx.waitingClearance = false; ctx.stateSince = ctx.avoidSince = fakeNow;
    ctx.stable = pattern(bits); ctx.lineCount = 0;
    for (int n = 0; n < LINE_REACQUIRE_CONFIRM; ++n)
      app.testObstacleAvoidance().updateAvoidance(fakeNow);
    assert(ctx.mode == ALIGN_HEADING && ctx.currentLeft == 0 && ctx.currentRight == 0);
  }
  clearSonar(app); ctx.mode = ALIGN_LINE; ctx.settlingMotion = false;
  ctx.waitingClearance = false; ctx.stateSince = ctx.avoidSince = fakeNow;
  ctx.stable = pattern(12); ctx.lineCount = 0;
  app.testObstacleAvoidance().updateAvoidance(fakeNow);
  assert(ctx.mode == ALIGN_LINE && ctx.lineCount == 0);
  ctx.stable = pattern(4);
  for (int n = 0; n < 3; ++n) app.testObstacleAvoidance().updateAvoidance(fakeNow);
  assert(ctx.mode == FOLLOW_LINE);
  // D and snapshot expose both new channels in physical left-to-right order.
  rawPattern(10); ctx.stable = pattern(10); Serial.output.clear();
  app.testTelemetry().printDebugSnapshot();
  assert(Serial.output.find("LINE L5=01010") != std::string::npos);
  assert(app.testTelemetry().snapshot().line.mask() == 10);
  // Pi hold/watchdog remain effective with five-channel control.
  ctx.pi.enabled = true; ctx.pi.held = true; motor.drive(90, 90);
  assert(ctx.currentLeft == 0 && ctx.currentRight == 0);
  ctx.pi.held = false; ctx.pi.fault = false; ctx.pi.session = true;
  ctx.pi.heartbeat = fakeNow; clearSonar(app); ctx.stable = pattern(8);
  line.resetLineController();
  for (int n = 0; n < 8; ++n) { fakeNow += 10; app.control(); }
  assert(ctx.currentRight > ctx.currentLeft);
  fakeNow += 801; app.control();
  assert(ctx.pi.held && ctx.pi.fault && ctx.currentLeft == 0 && ctx.currentRight == 0);
  std::cout << "PASS: five GPIOs, all 32 patterns, weighted PD, independent debounce, inner recovery/alignment, L5 telemetry, Pi hold/watchdog\n";
}
