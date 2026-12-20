#pragma once
#include <stdint.h>

enum { LOW, HIGH, INPUT, OUTPUT, INPUT_PULLUP };
void digitalWrite(int pin, int value);
void pinMode(int pin, int mode);
int digitalRead(int pin);
uint32_t micros();

class __FlashStringHelper;
#define F(value) reinterpret_cast<const __FlashStringHelper*>(value)

struct MockSerial {
    unsigned long baud = 0;
    void begin(unsigned long speed) { baud = speed; }
    int available();
    int read();
    void print(const __FlashStringHelper*);
    void println(const __FlashStringHelper*);
};
extern MockSerial Serial;
