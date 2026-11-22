#include "Arduino.h"
#include <cassert>
#include <iostream>
uint32_t fakeNow=1000;int pins[40]={};SerialStub Serial;
void setup();void loop();
int main(){setup();for(int i=0;i<100;i++){fakeNow+=10;loop();}assert(!Serial.output.empty());std::cout<<"PASS: production main.cpp + all module translation units linked\n";}
