#include "Arduino.h"
#include "board_config.h"
#include <cassert>
#include <iostream>

namespace {
int levels[40]{};
int modes[40]{};
}

MockSerial Serial;
void digitalWrite(int pin, int value) {
    assert(value == LOW);
    levels[pin] = value;
}
void pinMode(int pin, int mode) {
    if (mode == OUTPUT) assert(levels[pin] == LOW);
    modes[pin] = mode;
}
void setup();
void loop();

int main() {
    for (int& level : levels) level = HIGH;
    for (int& mode : modes) mode = -1;
    setup();
    for (int index = 0; index < 3; ++index) loop();
    assert(Serial.baud == 115200);
#ifdef TEST_UNO
    for (int pin : board::stepper) assert(modes[pin] == OUTPUT && levels[pin] == LOW);
    assert(modes[board::pan] == INPUT && modes[board::tilt] == INPUT);
    assert(modes[board::limit_lower] == INPUT && modes[board::limit_upper] == INPUT);
#else
    const int motors[] = {board::ena, board::enb, board::in1, board::in2, board::in3, board::in4};
    for (int pin : motors) assert(modes[pin] == OUTPUT && levels[pin] == LOW);
#endif
    std::cout << "Firmware boot pin assertions passed\n";
}
