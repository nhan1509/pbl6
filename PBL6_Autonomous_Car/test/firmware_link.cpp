#include "Arduino.h"
#include "PinConfig.h"
#include <cassert>
#include <iostream>
uint32_t fakeNow = 1000;
int gpioLevels[40] = {}, gpioModes[40] = {}, pwmDuty[40] = {};
bool pwmAttachOkay = true;
SerialMock Serial;
void setup(); void loop();
int main() {
  for (int pin : pins::LINE) gpioLevels[pin] = LOW;
  gpioLevels[pins::LINE[2]] = HIGH;
  gpioLevels[pins::LINE[1]] = HIGH;
  setup();
  Serial.input = "A\n";
  for (int i = 0; i < 20; ++i) { fakeNow += 10; loop(); }
  assert(pwmDuty[pins::ENA] >= 90 && pwmDuty[pins::ENB] >= 90);
  Serial.input += "S\n"; fakeNow += 10; loop();
  assert(pwmDuty[pins::ENA] == 0 && pwmDuty[pins::ENB] == 0);
  for (int pin : {4,21,23,22,13,34,35,14}) assert(gpioModes[pin] != OUTPUT);
  std::cout << "PASS: real setup/loop, Serial A/S, no sonar/encoder/Pi initialization\n";
}
