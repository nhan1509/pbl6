#include "LineFollower.h"
#include "PinConfig.h"
#include <cassert>
#include <cstring>
#include <iostream>
#include <cmath>
uint32_t fakeNow = 1000;
int gpioLevels[40] = {}, gpioModes[40] = {}, pwmDuty[40] = {};
bool pwmAttachOkay = true;
SerialMock Serial;

void setLine(int blackMask, bool blackHigh = config::DEFAULT_BLACK_HIGH) {
  for (int i = 0; i < config::LINE_COUNT; ++i) {
    const bool black = blackMask & ((1 << (config::LINE_COUNT - 1)) >> i);
    gpioLevels[pins::LINE[i]] = black == blackHigh ? HIGH : LOW;
  }
}
void prepare(LineFollower &car, int mask) {
  fakeNow = 1000; Serial = SerialMock(); pwmAttachOkay = true;
  for (int i = 0; i < 40; ++i) { gpioLevels[i] = 0; gpioModes[i] = -1; pwmDuty[i] = 0; }
  setLine(mask); car.begin();
  assert(car.status().mode == LineFollower::Mode::STOPPED);
  assert(car.status().left == 0 && car.status().right == 0);
}
void tick(LineFollower &car, int ms = 10) {
  fakeNow += ms; car.tick();
  const auto s = car.status();
  for (int pwm : {s.left, s.right}) assert(pwm == 0 || (abs(pwm) >= 90 && abs(pwm) <= config::MAX_MOTOR_PWM));
  assert(pwmDuty[pins::ENA] == abs(s.left) && pwmDuty[pins::ENB] == abs(s.right));
}
int main() {
  // Both reported pairs turn with two powered wheels. Reversals pass through
  // zero before applying opposite polarity, including the return to straight.
  for (int mask : {12, 8, 3, 1}) {
    LineFollower car; prepare(car,6); car.command("A");
    for (int i=0;i<30;++i) tick(car);
    const bool leftTurn = mask == 12 || mask == 8;
    setLine(mask); tick(car,1); tick(car);
    assert((leftTurn ? car.status().left : car.status().right) == 0);
    tick(car);
    assert((leftTurn ? car.status().left : car.status().right) < 0);
    for (int i=0;i<30;++i) tick(car);
    assert(car.status().left == (leftTurn ? -135 : 210));
    assert(car.status().right == (leftTurn ? 210 : -135));
    assert(gpioLevels[pins::IN1] == !leftTurn);
    assert(gpioLevels[pins::IN2] == leftTurn);
    assert(gpioLevels[pins::IN3] == leftTurn);
    assert(gpioLevels[pins::IN4] == !leftTurn);
    setLine(6); tick(car,1); tick(car);
    assert((leftTurn ? car.status().left : car.status().right) == 0);
    for (int i=0;i<30;++i) tick(car);
    assert(car.status().left == 135 && car.status().right == 135);
    setLine(mask); tick(car,1); tick(car); tick(car);
    car.command("S");
    assert(car.status().left == 0 && car.status().right == 0);
    tick(car,100); assert(car.status().mode == LineFollower::Mode::STOPPED);
  }
  // Periodic logs start enabled, emit every 500ms, and Q toggles them.
  {
    LineFollower car; prepare(car, 6); Serial.output.clear();
    tick(car, 499); assert(Serial.output.empty());
    tick(car, 1); assert(Serial.output.find("RAW=0110") != std::string::npos);
    Serial.output.clear();
    tick(car, 499); assert(Serial.output.empty());
    tick(car, 1); assert(!Serial.output.empty());
    car.command("Q"); Serial.output.clear();
    tick(car, 1000); assert(Serial.output.empty());
    car.command("Q"); Serial.output.clear();
    tick(car); assert(!Serial.output.empty());
  }
  // Startup power is a single bounded pulse, not a repeated on/off cycle.
  {
    LineFollower car; prepare(car, 6); car.command("A"); tick(car);
    assert(car.status().left == 190 && car.status().right == 190);
    for (int i=0;i<40;++i) tick(car);
    assert(car.status().left == 135 && car.status().right == 135);
    // A sensor change while both wheels run must not restart the pulse.
    setLine(4); tick(car,1); tick(car);
    assert(car.status().left < car.status().right && car.status().left < 190);
    for (int i=0;i<20;++i) tick(car);
    assert(car.status().left == 109 && car.status().right == 186);
    // Stop the inner wheel, then restart it: boost must preserve turn direction.
    setLine(8); tick(car,1); tick(car);
    assert(car.status().left == 0);
    setLine(4); tick(car,1); tick(car);
    assert(car.status().left > 0 && car.status().left < car.status().right);
    car.command("S");
    assert(car.status().left == 0 && car.status().right == 0);
    tick(car,100); assert(car.status().left == 0 && car.status().right == 0);
    // Losing line cancels a running boost and uses the recovery cap immediately.
    setLine(8); tick(car,1); tick(car); car.command("A"); tick(car);
    setLine(0); tick(car,1); tick(car);
    assert(car.status().left == 0 && car.status().right <= 120);
    tick(car,config::LOST_TURN_MS);
    assert(car.status().mode == LineFollower::Mode::STOPPED);
    // Duration remains correct across millis() wrap.
    fakeNow = UINT32_MAX - 30; car.command("F");
    tick(car,69); assert(car.status().left == 190);
    tick(car,1); assert(car.status().left == 135);
    car.command("S");
  }
  // Assert the user's physical geometry independently of the config array.
  assert(LineFollower::position(8) == -3.0f);
  assert(LineFollower::position(4) == -1.0f);
  assert(LineFollower::position(2) == 1.0f);
  assert(LineFollower::position(1) == 3.0f);
  assert(LineFollower::position(12) == -2.0f);
  assert(LineFollower::position(3) == 2.0f);
  assert(LineFollower::position(6) == 0.0f);
  // Every electrical pattern, all contiguous centroids, startup rejection,
  // direction, PWM floor/cap and output duty.
  for (int mask = 0; mask < (1 << config::LINE_COUNT); ++mask) {
    LineFollower car; prepare(car, mask);
    int groups = 0, count = 0, sum = 0; bool previous = false;
    for (int i = 0; i < config::LINE_COUNT; ++i) {
      bool active = mask & ((1 << (config::LINE_COUNT - 1)) >> i);
      if (active) { ++count; sum += config::LINE_WEIGHT[i]; if (!previous) ++groups; }
      previous = active;
    }
    bool valid = groups == 1 && mask != config::LINE_MASK;
    assert(car.status().blackHigh && car.status().rawHigh == mask && car.status().line == mask);
    assert(LineFollower::validLine(mask) == valid);
    assert(std::fabs(LineFollower::position(mask) - (count ? (float)sum/count : 0)) < 0.001f);
    car.command("A");
    for (int n = 0; n < 20; ++n) tick(car);
    auto s = car.status();
    if (!valid) assert(s.mode == LineFollower::Mode::STOPPED && s.left == 0 && s.right == 0);
    else {
      assert(s.mode == LineFollower::Mode::FOLLOWING);
      if (sum < 0) assert(s.left < s.right);
      if (sum > 0) assert(s.left > s.right);
      if (sum == 0) assert(s.left == s.right && s.left > 0);
    }
  }
  // Symmetric outer-wheel boost increases with actual line displacement.
  {
    int outside[2] = {};
    for (int mask : {4, 8, 2, 1}) {
      LineFollower car; prepare(car, mask); car.command("A");
      for (int n = 0; n < 25; ++n) tick(car);
      auto s = car.status();
      bool turnLeft = mask == 4 || mask == 8;
      int outerPWM = turnLeft ? s.right : s.left;
      int innerPWM = turnLeft ? s.left : s.right;
      int severity = (mask == 8 || mask == 1) ? 2 : 1;
      if (severity == 2) {
        assert(innerPWM == -config::HARD_TURN_REVERSE_PWM && outerPWM == config::HARD_TURN_PWM);
      } else {
        assert(outerPWM == config::DEFAULT_BASE_PWM + (int)config::KP + (int)(config::TURN_BOOST_PWM / config::OUTER_SENSOR_CM));
        assert(innerPWM >= config::MIN_PWM && innerPWM < outerPWM);
      }
      if (turnLeft) outside[severity-1] = outerPWM;
      else assert(outerPWM == outside[severity-1]);
      car.command("180"); for (int n = 0; n < 25; ++n) tick(car);
      assert(max(car.status().left, car.status().right) == config::MAX_MOTOR_PWM);
      setLine(6); tick(car,1);
      for (int n=0;n<60;++n) tick(car);
      assert(car.status().left == 180 && car.status().right == 180);
      setLine(0); tick(car,1); tick(car); tick(car,config::CENTER_GAP_MS);
      assert(car.status().left == 0 && car.status().right == 0);
    }
    assert(outside[1] > outside[0]);
  }
  // Every input debounces independently. A sub-5ms dropout cannot stop travel.
  for (int i = 0; i < config::LINE_COUNT; ++i) {
    LineFollower car; prepare(car, (1 << (config::LINE_COUNT - 1)) >> i);
    car.command("A"); tick(car);
    setLine(0); tick(car, 1); tick(car, 4);
    assert(car.status().line == ((1 << (config::LINE_COUNT - 1)) >> i));
    setLine((1 << (config::LINE_COUNT - 1)) >> i); tick(car, 1); tick(car, 10);
    assert(car.status().mode == LineFollower::Mode::FOLLOWING);
    setLine(0); tick(car, 1); tick(car, 10);
    tick(car, config::LOST_TURN_MS);
    assert(car.status().mode == LineFollower::Mode::STOPPED && car.status().left == 0);
    setLine(6); tick(car, 1); tick(car, 10);
    assert(car.status().mode == LineFollower::Mode::STOPPED); // No surprise restart.
    car.command("A"); tick(car); assert(car.status().left > 0);
  }
  // Unsafe patterns encountered during travel must latch stopped.
  for (int mask : {0,15,9,10,5}) {
    LineFollower car; prepare(car, 6); car.command("A"); tick(car);
    setLine(mask); tick(car, 1); tick(car, 10);
    if (mask == 0) tick(car, config::CENTER_GAP_MS);
    assert(car.status().mode == LineFollower::Mode::STOPPED);
    assert(car.status().left == 0 && car.status().right == 0);
  }
  // The disconnected middle input must never affect readings or control.
  {
    LineFollower car; prepare(car, 6); gpioModes[32] = -1;
    car.command("A");
    for (int n = 0; n < 30; ++n) {
      gpioLevels[32] = n % 2;
      tick(car);
      assert(car.status().line == 6 && car.status().left == car.status().right);
      assert(gpioModes[32] == -1);
      assert(inputReadCounts()[32] == 0);
    }
  }
  // The middle gap is bounded, never accepted at startup, and can recover.
  {
    LineFollower car; prepare(car, 0); car.command("A");
    assert(car.status().mode == LineFollower::Mode::STOPPED);
    setLine(4); tick(car, 1); tick(car, 10); car.command("A"); tick(car);
    setLine(0); tick(car, 1); tick(car, 10);
    assert(!strcmp(car.status().action, "RECOVER_LEFT"));
    assert(car.status().left == 0 && car.status().right >= config::MIN_PWM);
    tick(car, 50); assert(car.status().mode == LineFollower::Mode::FOLLOWING);
    setLine(2); tick(car, 1); tick(car, 10);
    assert(car.status().mode == LineFollower::Mode::FOLLOWING && car.status().line == 2);
    setLine(0); tick(car, 1); tick(car, 10); tick(car, config::LOST_TURN_MS);
    assert(car.status().mode == LineFollower::Mode::STOPPED && car.status().left == 0);
  }
  // Curves must pivot, retain their direction over a brief dropout, and
  // immediately command the opposite turn when the line crosses sides.
  for (bool leftTurn : {true,false}) {
    LineFollower car; prepare(car,6); car.command("A");
    for(int n=0;n<15;++n) tick(car);
    setLine(leftTurn ? 12 : 3); tick(car,1); tick(car,10);
    assert(!strcmp(car.status().action, leftTurn ? "HARD_LEFT" : "HARD_RIGHT"));
    assert((leftTurn ? car.status().left : car.status().right) == 0);
    setLine(0); tick(car,1); tick(car,10);
    assert(!strcmp(car.status().action,leftTurn ? "RECOVER_LEFT" : "RECOVER_RIGHT"));
    assert((leftTurn ? car.status().left : car.status().right) == 0);
    tick(car,100); assert(car.status().mode == LineFollower::Mode::FOLLOWING);
    setLine(leftTurn ? 2 : 4); tick(car,1); tick(car,10);
    assert(!strcmp(car.status().action,leftTurn ? "FOLLOW_RIGHT" : "FOLLOW_LEFT"));
    setLine(6); tick(car,1); tick(car,10);
    assert(!strcmp(car.status().action,"FOLLOW_STRAIGHT"));
    setLine(leftTurn ? 8 : 1); tick(car,1); tick(car,10);
    setLine(0); tick(car,1); tick(car,10); tick(car,config::LOST_TURN_MS);
    assert(car.status().mode == LineFollower::Mode::STOPPED);
    assert(car.status().left == 0 && car.status().right == 0);
  }
  // Runtime polarity change stops first, then exposes raw and interpreted bits.
  {
    LineFollower car; prepare(car, 6); car.command("A"); tick(car);
    car.command("P1");
    assert(car.status().mode == LineFollower::Mode::STOPPED && car.status().blackHigh);
    setLine(4, true); tick(car, 1); tick(car, 10);
    assert(car.status().line == 4 && car.status().rawHigh == 4);
    car.command("A"); for (int i=0;i<10;++i) tick(car);
    assert(car.status().left < car.status().right);
    car.command("P0"); assert(car.status().left == 0 && !car.status().blackHigh);
    setLine(2, false); tick(car, 1); tick(car, 10);
    assert(car.status().line == 2 && car.status().rawHigh == 13);
  }
  // Base minimum, maximum rejection and steering with minimum cap.
  {
    LineFollower car; prepare(car, 4);
    car.command("1"); assert(car.status().base == 90);
    car.command("A"); for (int i=0;i<20;++i) tick(car);
    assert(car.status().left < car.status().right);
    car.command("180"); assert(car.status().base == 180);
    car.command("255"); assert(car.status().base == 180);
    car.command("0"); assert(car.status().left == 0 && car.status().right == 0);
  }
  // Bounded motor wiring tests and immediate S during each test direction.
  for (const char *cmd : {"F","B","L","R"}) {
    LineFollower car; prepare(car, 0); car.command(cmd);
    const auto s = car.status(); assert(s.mode == LineFollower::Mode::MOTOR_TEST);
    assert(abs(s.left) == config::START_BOOST_PWM && abs(s.right) == config::START_BOOST_PWM);
    assert((s.left > 0) == (cmd[0]=='F' || cmd[0]=='R'));
    assert((s.right > 0) == (cmd[0]=='F' || cmd[0]=='L'));
    assert(gpioLevels[pins::IN1] == (s.left > 0) && gpioLevels[pins::IN2] == (s.left < 0));
    tick(car, config::START_BOOST_MS - 1);
    assert(abs(car.status().left) == config::START_BOOST_PWM);
    tick(car, 1);
    assert(abs(car.status().left) == config::DEFAULT_BASE_PWM);
    tick(car, config::MOTOR_TEST_MS - config::START_BOOST_MS - 1);
    assert(car.status().mode == LineFollower::Mode::MOTOR_TEST);
    tick(car, 1); assert(car.status().left == 0 && car.status().right == 0);
    car.command(cmd); car.command("S"); assert(car.status().left == 0 && car.status().right == 0);
  }
  // Real time advances while parsing Serial and printing the test-start log.
  // A timestamp captured before parsing must not expire a newly started test.
  for (const char *cmd : {"f\n","b\n","l\n","r\n"}) {
    LineFollower car; prepare(car,0);
    Serial.readDelayMs = 1; Serial.printDelayMs = 3; Serial.input = cmd;
    tick(car);
    assert(car.status().mode == LineFollower::Mode::MOTOR_TEST);
    assert(abs(car.status().left) == config::START_BOOST_PWM);
    assert(Serial.output.find("MOTOR_TEST_COMPLETE") == std::string::npos);
    Serial.readDelayMs = Serial.printDelayMs = 0;
    tick(car,config::MOTOR_TEST_MS - 3 - 1);
    assert(car.status().mode == LineFollower::Mode::MOTOR_TEST);
    tick(car,1);
    assert(car.status().mode == LineFollower::Mode::STOPPED);
    assert(car.status().left == 0 && car.status().right == 0);
  }
  {
    LineFollower car; prepare(car,6);
    Serial.readDelayMs = 1; Serial.printDelayMs = 3; Serial.input = "a\n";
    tick(car);
    assert(car.status().mode == LineFollower::Mode::FOLLOWING);
    assert(car.status().left == 0 && car.status().right == 0);
    Serial.readDelayMs = Serial.printDelayMs = 0;
    tick(car,7);
    assert(car.status().left >= config::MIN_PWM && car.status().right >= config::MIN_PWM);
  }
  // Parser: LF, CRLF, lowercase, no-newline idle dispatch, overflow stop, Q/D.
  {
    LineFollower car; prepare(car, 6);
    Serial.input = "a\n"; tick(car); tick(car); assert(car.status().mode == LineFollower::Mode::FOLLOWING);
    Serial.input += "s\r\n"; tick(car); assert(car.status().left == 0);
    Serial.input += "a"; tick(car); assert(car.status().mode == LineFollower::Mode::STOPPED);
    tick(car, 20); tick(car); assert(car.status().mode == LineFollower::Mode::FOLLOWING);
    Serial.input += std::string(30,'X') + "\n"; tick(car);
    assert(car.status().mode == LineFollower::Mode::STOPPED);
    Serial.input += "d\nq\n"; tick(car); tick(car, 250);
    assert(Serial.output.find("RAW=0110 LINE=0110 BLACK=HIGH") != std::string::npos);
    // Unsigned elapsed time works over millis wrap.
    fakeNow = UINT32_MAX - 10; car.command("F"); tick(car, config::MOTOR_TEST_MS);
    assert(car.status().mode == LineFollower::Mode::STOPPED);
  }
  // PWM attach failure blocks both autonomous and manual tests.
  {
    LineFollower car; setLine(6); pwmAttachOkay = false; car.begin();
    car.command("A"); tick(car); assert(car.status().left == 0 && car.status().right == 0);
    car.command("F"); assert(car.status().mode == LineFollower::Mode::STOPPED);
  }
  std::cout << "PASS: 16 four-sensor patterns, centroid/PD, four-channel debounce, safe stop, polarity, PWM, timed motor test, parser, wrap and PWM-init failure\n";
}
