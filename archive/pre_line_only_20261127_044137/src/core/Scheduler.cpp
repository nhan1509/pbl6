#include "core/Scheduler.h"
#include "PinConfig.h"
#include <string.h>

namespace pbl6 {
using namespace config;
using namespace gpio;

bool Scheduler::controlDue() {
  if(millis() - ctx_.lastControl < CONTROL_MS) return false;
  ctx_.lastControl = millis();
  return true;
}

}
