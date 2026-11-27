#include "LineFollower.h"

namespace { LineFollower car; }
void setup() { car.begin(); }
void loop() { car.tick(); }
