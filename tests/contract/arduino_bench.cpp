#include "Arduino.h"
#include "bench_config.h"
#include "board_config.h"
#include <cassert>
#include <deque>
#include <iostream>

namespace {
int levels[20]{}, modes[20]{};
uint32_t clock_us = 0;
std::deque<char> input;
}

MockSerial Serial;
void digitalWrite(int pin, int level) { levels[pin] = level; }
void pinMode(int pin, int mode) {
    modes[pin] = mode;
    if (mode == INPUT_PULLUP) levels[pin] = HIGH;
}
int digitalRead(int pin) { return levels[pin]; }
uint32_t micros() { return clock_us; }
int MockSerial::available() { return !input.empty(); }
int MockSerial::read() {
    const char byte = input.front();
    input.pop_front();
    return byte;
}
void MockSerial::print(const __FlashStringHelper*) {}
void MockSerial::println(const __FlashStringHelper*) {}
void setup();
void loop();

namespace {
void send(const char* bytes) {
    for (; *bytes; ++bytes) input.push_back(*bytes);
    while (!input.empty()) loop();
    loop();
}

int activeCoils() {
    int energized = 0;
    for (int pin : board::stepper) energized += levels[pin] == HIGH;
    return energized;
}
}

int main() {
    setup();
    assert(activeCoils() == 0 && modes[board::pan] == INPUT && modes[board::tilt] == INPUT);
    send("f\n");  // Disconnected limits must fail closed.
    assert(activeCoils() == 0);
    levels[board::limit_lower] = LOW;
    levels[board::limit_upper] = LOW;
    send("V1|some_frame\n");
    assert(activeCoils() == 0 && modes[board::pan] == INPUT);
    send("f\n");
    assert(activeCoils() == 1);
    levels[board::limit_upper] = HIGH;
    loop();
    assert(activeCoils() == 0);

    levels[board::limit_upper] = LOW;
    send("r\n");
    for (uint8_t step = 0; step < bench::z_steps_per_command; ++step) {
        assert(activeCoils() == 1);
        clock_us += bench::z_step_interval_us;
        loop();
    }
    assert(activeCoils() == 0);
    send("p\n");
    assert(modes[board::pan] == OUTPUT && levels[board::pan] == HIGH);
    send("!\n");
    assert(modes[board::pan] == INPUT && levels[board::pan] == LOW);
    std::cout << "Arduino bench output and interlock assertions passed\n";
}
