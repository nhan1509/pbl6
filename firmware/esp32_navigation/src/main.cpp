#include <Arduino.h>
#include <driver/gpio.h>
#include "board_config.h"
#include "control/motor_command_arbiter.h"

namespace {
class InhibitedMotorDriver final : public MotorDriver {
    void apply(int16_t, int16_t) override {
        const int pins[] = {board::ena, board::enb, board::in1, board::in2, board::in3, board::in4};
        for (int pin : pins) {
            // Preload the output latch before enabling the GPIO pad.
            gpio_set_level(static_cast<gpio_num_t>(pin), LOW);
            pinMode(pin, OUTPUT);
            digitalWrite(pin, LOW);
        }
    }
};

InhibitedMotorDriver motor;
MotorCommandArbiter arbiter(motor);
}

void setup() {
    arbiter.stop();
    Serial.begin(board::baud);
}

void loop() {}
