#pragma once
#include <stdint.h>
#include <stdlib.h>
#include <algorithm>
#include <cstdio>
#include <string>
using std::min;
using std::max;
#define LOW 0
#define HIGH 1
#define INPUT 0
#define OUTPUT 1
extern uint32_t fakeNow;
extern int gpioLevels[40], gpioModes[40], pwmDuty[40];
extern bool pwmAttachOkay;
inline uint32_t millis() { return fakeNow; }
inline int *inputReadCounts() { static int counts[40] = {}; return counts; }
inline int digitalRead(int pin) { ++inputReadCounts()[pin]; return gpioLevels[pin]; }
inline void digitalWrite(int pin, int value) { gpioLevels[pin] = value; }
inline void pinMode(int pin, int mode) { gpioModes[pin] = mode; }
inline bool ledcAttach(int, int, int) { return pwmAttachOkay; }
inline void ledcWrite(int pin, int value) { pwmDuty[pin] = value; }
template<class T> T constrain(T value, T low, T high) { return min(max(value, low), high); }
struct SerialMock {
  std::string input, output;
  size_t cursor = 0;
  uint32_t readDelayMs = 0, printDelayMs = 0;
  void begin(int) {}
  int available() { return (int)(input.size() - cursor); }
  int read() {
    if (!available()) return -1;
    fakeNow += readDelayMs;
    return input[cursor++];
  }
  void println(const char *text) { output += text; output += '\n'; }
  template<class... Args> void printf(const char *fmt, Args... args) {
    fakeNow += printDelayMs;
    char buffer[512]; const int n = std::snprintf(buffer, sizeof(buffer), fmt, args...);
    if (n > 0) output.append(buffer, (size_t)min(n, (int)sizeof(buffer) - 1));
  }
};
extern SerialMock Serial;
