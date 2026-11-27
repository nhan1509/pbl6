#pragma once
#include "core/RobotContext.h"

namespace pbl6 {

class EncoderDriver {
public:
  EncoderDriver(RobotContext &context) : ctx_(context) { isrContext_ = &ctx_; }
  static void ARDUINO_ISR_ATTR encoderLeftISR();
  static void ARDUINO_ISR_ATTR encoderRightISR();
  void readEncoderCounts(uint32_t &left, uint32_t &right);
  float leftPulseCm();
  float rightPulseCm();
  void resetCounts();
  void beginEncoder();
private:
  RobotContext &ctx_;


  static RobotContext *isrContext_;
};
}
