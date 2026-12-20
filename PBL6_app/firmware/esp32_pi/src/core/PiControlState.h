#pragma once
#include <Arduino.h>
// Default 0 preserves the partner's standalone tests/behavior.
// Integrated PlatformIO explicitly builds with -DPBL6_PI_CONTROL_ENABLED=1.
#ifndef PBL6_PI_CONTROL_ENABLED
#define PBL6_PI_CONTROL_ENABLED 0
#endif
namespace pbl6 {
struct PiControlState {
  bool enabled = PBL6_PI_CONTROL_ENABLED != 0;
  bool held = true, fault = false, session = false;
  int speedCap = 100;
  unsigned long ticket = 0, heartbeat = 0, heldSince = 0, quietSince = 0;
  uint32_t left = 0, right = 0;
};
}
