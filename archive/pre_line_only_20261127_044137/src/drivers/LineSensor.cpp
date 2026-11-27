#include "drivers/LineSensor.h"
#include "PinConfig.h"
#include <string.h>

namespace pbl6 {
using namespace config;
using namespace gpio;

Sensors LineSensor::readRaw() {
  return {
    digitalRead(LINE_LEFT) == BLACK_LEVEL,
    digitalRead(LINE_INNER_LEFT) == BLACK_LEVEL,
    digitalRead(LINE_CENTER) == BLACK_LEVEL,
    digitalRead(LINE_INNER_RIGHT) == BLACK_LEVEL,
    digitalRead(LINE_RIGHT) == BLACK_LEVEL
  };
}

void LineSensor::updateLine() {
  Sensors raw = readRaw();

  bool values[5] = {
    raw.l,
    raw.li,
    raw.c,
    raw.ri,
    raw.r
  };

  bool *previous[5] = {
    &ctx_.rawPrev.l,
    &ctx_.rawPrev.li,
    &ctx_.rawPrev.c,
    &ctx_.rawPrev.ri,
    &ctx_.rawPrev.r
  };

  bool *output[5] = {
    &ctx_.stable.l,
    &ctx_.stable.li,
    &ctx_.stable.c,
    &ctx_.stable.ri,
    &ctx_.stable.r
  };

  uint32_t now = millis();

  for (int i = 0; i < 5; i++) {
    if (values[i] != *previous[i]) {
      *previous[i] = values[i];
      ctx_.changedAt[i] = now;
    }

    if (now - ctx_.changedAt[i] >= FILTER_MS) {
      *output[i] = values[i];
    }
  }
}

void LineSensor::beginLine() {
  pinMode(LINE_LEFT, INPUT); pinMode(LINE_CENTER, INPUT); pinMode(LINE_RIGHT, INPUT);
  // GPIO36/39 are input-only and have no internal pull resistors.
  pinMode(LINE_INNER_LEFT, INPUT); pinMode(LINE_INNER_RIGHT, INPUT);
}

}
