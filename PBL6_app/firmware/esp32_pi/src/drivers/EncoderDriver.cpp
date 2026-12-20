#include "drivers/EncoderDriver.h"
#include "PinConfig.h"
#include <string.h>

namespace pbl6 {
using namespace config;
using namespace gpio;

RobotContext *EncoderDriver::isrContext_ = nullptr;

void ARDUINO_ISR_ATTR EncoderDriver::encoderLeftISR() {
  RobotContext &ctx_ = *isrContext_;

  uint32_t now = micros();
  portENTER_CRITICAL_ISR(&ctx_.encoderMux);
  if (ctx_.encoderLeftPulses == 0 || now - ctx_.encoderLeftEdgeUs >= ENCODER_DEGLITCH_US) {
    ctx_.encoderLeftPulses++;
    ctx_.encoderLeftEdgeUs = now;
  }
  portEXIT_CRITICAL_ISR(&ctx_.encoderMux);
}

void ARDUINO_ISR_ATTR EncoderDriver::encoderRightISR() {
  RobotContext &ctx_ = *isrContext_;

  uint32_t now = micros();
  portENTER_CRITICAL_ISR(&ctx_.encoderMux);
  if (ctx_.encoderRightPulses == 0 || now - ctx_.encoderRightEdgeUs >= ENCODER_DEGLITCH_US) {
    ctx_.encoderRightPulses++;
    ctx_.encoderRightEdgeUs = now;
  }
  portEXIT_CRITICAL_ISR(&ctx_.encoderMux);
}

void EncoderDriver::readEncoderCounts(uint32_t &left, uint32_t &right) {
  portENTER_CRITICAL(&ctx_.encoderMux);
  left = ctx_.encoderLeftPulses;
  right = ctx_.encoderRightPulses;
  portEXIT_CRITICAL(&ctx_.encoderMux);
}

float EncoderDriver::leftPulseCm() {
  return 3.14159265f * WHEEL_LEFT_DIAMETER_CM / ENCODER_LEFT_PPR;
}

float EncoderDriver::rightPulseCm() {
  return 3.14159265f * WHEEL_RIGHT_DIAMETER_CM / ENCODER_RIGHT_PPR;
}

void EncoderDriver::resetCounts() {
  portENTER_CRITICAL(&ctx_.encoderMux);
  ctx_.encoderLeftPulses = ctx_.encoderRightPulses = 0;
  portEXIT_CRITICAL(&ctx_.encoderMux);
}

void EncoderDriver::beginEncoder() {
  pinMode(ENCODER_LEFT_PIN, INPUT_PULLUP); pinMode(ENCODER_RIGHT_PIN, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(ENCODER_LEFT_PIN), EncoderDriver::encoderLeftISR, RISING);
  attachInterrupt(digitalPinToInterrupt(ENCODER_RIGHT_PIN), EncoderDriver::encoderRightISR, RISING);
}

}
