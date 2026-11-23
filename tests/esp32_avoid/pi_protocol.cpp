#include "Arduino.h"
#include <cassert>
#include <iostream>
uint32_t fakeNow=1000;
int pins[40]={};
SerialStub Serial;
#include "../../esp32_line_3sensor_ultrasonic_avoid/esp32_line_3sensor_ultrasonic_avoid.ino"
void cmd(const char* s){char b[80];std::snprintf(b,sizeof(b),"%s",s);assert(piHandle(b));}
int main(){
  // Startup guard blocks even legacy drive/direct apply.
  drive(120,120);assert(currentLeft==0 && currentRight==0);
  handleCommand(String("A"));assert(mode==MANUAL);
  cmd("PI 100 HELLO");fakeNow+=210;cmd("PI 0 HB");
  cmd("PI 101 RUN 60");assert(!piHeld && mode==FOLLOW_LINE);
  applyMotorPWM(200,-180);assert(currentLeft==60 && currentRight==-60);
  cmd("PI 102 CAP 35");assert(currentLeft==35 && currentRight==-35);
  cmd("PI 103 HOLD");assert(piHeld && currentLeft==0 && currentRight==0);
  fakeNow+=50;encoderLeftPulses++;assert(!piQuiet());
  fakeNow+=210;assert(piQuiet());cmd("PI 0 HB");
  handleCommand(String("F"));assert(currentLeft==0);
  cmd("PI 102 RUN 60");assert(piHeld); // stale request rejected
  cmd("PI 104 RUN 60");assert(!piHeld);
  fakeNow+=801;control();assert(piHeld && piFault && currentLeft==0);
  cmd("PI 105 RUN 60");assert(piHeld); // reconnect does not unlock fault
  cmd("PI 0 STATUS");assert(Serial.output.find("STATE")!=std::string::npos);
  std::cout<<"PASS: Pi startup hold, cap, quiet confirmation, stale ID, legacy lock, watchdog, fault latch\n";
}
