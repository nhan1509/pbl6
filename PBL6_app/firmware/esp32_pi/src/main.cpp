#include <Arduino.h>
#include "app/RobotApp.h"

namespace { pbl6::RobotApp app; }
void setup() { app.begin(); }
void loop() { app.tick(); }
