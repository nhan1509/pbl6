#include <Arduino.h>
#include "board_config.h"

void setup() {
    for (int pin : board::stepper) {
        digitalWrite(pin, LOW);
        pinMode(pin, OUTPUT);
    }
    // Leave servo pins as inputs until an explicit, validated operation.
    pinMode(board::pan, INPUT);
    pinMode(board::tilt, INPUT);
    pinMode(board::limit_lower, INPUT);
    pinMode(board::limit_upper, INPUT);
    Serial.begin(board::baud);
}

void loop() {}
