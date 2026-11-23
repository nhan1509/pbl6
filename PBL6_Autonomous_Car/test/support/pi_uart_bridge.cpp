#include "app/RobotApp.h"
#include "PinConfig.h"
#include <chrono>
#include <cstring>
#include <iostream>
#include <string>
uint32_t fakeNow=1000;int pins[40]={};SerialStub Serial;
using namespace pbl6;
int main(int argc,char** argv){
 const bool blocked=argc>1 && std::string(argv[1])=="blocked";
 const auto started=std::chrono::steady_clock::now();
 RobotApp app;app.begin();auto& c=app.testContext();
 std::string line;
 while(std::getline(std::cin,line)){
  fakeNow=1000+(uint32_t)std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now()-started).count();
  pins[16]=0;pins[32]=1;pins[17]=0;
  for(int i=0;i<3;i++){
   auto& s=c.sonar[i];s.raw=s.filtered=s.median=s.lastValidRaw=100;
   s.latestValid=true;s.measurement=EchoMeasurement::ECHO_VALID;s.status=SONAR_OK;
   s.lastGood=s.lastMeasurement=fakeNow;s.validMeasurements=10;s.consecutiveValid=10;
   s.sequence++;s.validSequence++;s.nearLatched=false;s.cautionLatched=false;s.faultLatched=false;
  }
  Serial.input=line+"\n";Serial.readAt=0;
  while(Serial.available())app.testSerialCommand().pollSerialCommands();
  if(blocked&&!c.pi.held){
   c.sonar[LEFT].raw=c.sonar[LEFT].filtered=1;
   c.sonar[LEFT].nearLatched=true;
  }
  app.control();
  if(!c.pi.held){
   if(c.currentLeft)c.encoderLeftPulses++;
   if(c.currentRight)c.encoderRightPulses++;
  }
  std::cout<<Serial.output<<std::flush;Serial.output.clear();
 }
}
