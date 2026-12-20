#include <Arduino.h>
#include "bench_config.h"
#include "board_config.h"

namespace {
enum class Motion : uint8_t { Idle, Servo, Stepper };

Motion motion = Motion::Idle;
uint32_t next_edge_us = 0;

uint8_t servo_pin;
uint16_t servo_width_us;
uint8_t servo_pulses_left;
bool servo_high;

uint8_t z_phase = 0;
uint8_t z_steps_left;
bool z_forward;
char pending_command = '\0';
bool discard_line = false;

bool limitsClosed() {
    return digitalRead(board::limit_lower) == LOW && digitalRead(board::limit_upper) == LOW;
}

void clearCoils() {
    for (uint8_t pin : board::stepper) digitalWrite(pin, LOW);
}

void report(const __FlashStringHelper* message) {
    Serial.println(F("----"));
    Serial.println(message);
}

void stopOutputs() {
    if (motion == Motion::Servo) {
        digitalWrite(servo_pin, LOW);
        pinMode(servo_pin, INPUT);
    }
    clearCoils();
    motion = Motion::Idle;
}

void finish(const __FlashStringHelper* message) {
    stopOutputs();
    report(message);
}

void startServo(uint8_t pin, uint16_t width_us) {
    servo_pin = pin;
    servo_width_us = width_us;
    servo_pulses_left = bench::servo_pulses;
    servo_high = false;
    digitalWrite(pin, LOW);
    pinMode(pin, OUTPUT);
    motion = Motion::Servo;
    next_edge_us = micros();
}

void startStepper(bool forward) {
    if (!limitsClosed()) {
        report(F("state=rejected reason=limit_open_or_unwired"));
        return;
    }
    z_forward = forward;
    z_steps_left = bench::z_steps_per_command;
    motion = Motion::Stepper;
    next_edge_us = micros();
}

void tickMotion(uint32_t now) {
    if (motion == Motion::Idle) return;
    if (motion == Motion::Stepper && !limitsClosed()) {
        finish(F("state=stopped reason=limit_open_or_unwired"));
        return;
    }
    if (static_cast<int32_t>(now - next_edge_us) < 0) return;

    if (motion == Motion::Servo) {
        if (servo_high) {
            digitalWrite(servo_pin, LOW);
            servo_high = false;
            if (--servo_pulses_left == 0) {
                finish(F("state=done device=servo"));
                return;
            }
            next_edge_us = now + bench::servo_period_us - servo_width_us;
        } else {
            digitalWrite(servo_pin, HIGH);
            servo_high = true;
            next_edge_us = now + servo_width_us;
        }
        return;
    }

    if (z_steps_left == 0) {
        finish(F("state=done device=z"));
        return;
    }
    // One coil at a time for the ULN2003 bench wiring.
    clearCoils();
    z_phase = (z_phase + (z_forward ? 1 : 3)) % 4;
    digitalWrite(board::stepper[z_phase], HIGH);
    --z_steps_left;
    next_edge_us = now + bench::z_step_interval_us;
}

void handle(char command) {
    switch (command) {
        case '?':
            report(F("mode=bench l=limits p/P=pan t/T=tilt f/r=z ! stop"));
            break;
        case 'l':
            Serial.println(F("----"));
            Serial.print(F("lower="));
            Serial.print(digitalRead(board::limit_lower) == LOW ? F("CLOSED") : F("OPEN"));
            Serial.print(F(" upper="));
            Serial.println(digitalRead(board::limit_upper) == LOW ? F("CLOSED") : F("OPEN"));
            break;
        case 'p':
            startServo(board::pan, bench::servo_center_us - bench::servo_offset_us);
            break;
        case 'P':
            startServo(board::pan, bench::servo_center_us + bench::servo_offset_us);
            break;
        case 't':
            startServo(board::tilt, bench::servo_center_us - bench::servo_offset_us);
            break;
        case 'T':
            startServo(board::tilt, bench::servo_center_us + bench::servo_offset_us);
            break;
        case 'f': startStepper(true); break;
        case 'r': startStepper(false); break;
    }
}

void readCommand(char byte) {
    if (byte == '!') {
        finish(F("state=stopped reason=operator"));
        discard_line = true;
    } else if (byte == '\n' || byte == '\r') {
        if (!discard_line && motion == Motion::Idle) handle(pending_command);
        pending_command = '\0';
        discard_line = false;
    } else if (motion != Motion::Idle || pending_command != '\0' || byte == '\0') {
        discard_line = true;
    } else {
        pending_command = byte;
    }
}
}

void setup() {
    clearCoils();
    for (uint8_t pin : board::stepper) pinMode(pin, OUTPUT);
    pinMode(board::pan, INPUT);
    pinMode(board::tilt, INPUT);
    pinMode(board::limit_lower, INPUT_PULLUP);
    pinMode(board::limit_upper, INPUT_PULLUP);
    Serial.begin(board::baud);
    report(F("mode=bench state=idle"));
}

void loop() {
    tickMotion(micros());
    if (Serial.available()) readCommand(static_cast<char>(Serial.read()));
}
