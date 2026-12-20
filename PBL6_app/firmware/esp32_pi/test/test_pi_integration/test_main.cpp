#include "app/RobotApp.h"
#include "PinConfig.h"
#include <cassert>
#include <cstring>
#include <iostream>
uint32_t fakeNow=1000;int pins[40]={};SerialStub Serial;
using namespace pbl6;
bool has(const char* s){return Serial.output.find(s)!=std::string::npos;}
void cmd(RobotApp& app,const char* s){char line[96];std::strcpy(line,s);assert(app.commandPi(line));}
void idle(RobotApp& app){fakeNow+=210;app.control();}
int main(){
 RobotApp app;auto& c=app.testContext();auto& m=app.testMotorDriver();
 app.begin();assert(c.pi.enabled&&c.pi.held&&!c.pi.fault);
 m.drive(255,-255);assert(!c.currentLeft&&!c.currentRight);
 app.testSerialCommand().handleCommand(String("A"));assert(c.mode==MANUAL);
 app.testSerialCommand().handleCommand(String("F"));assert(!c.currentLeft);
 cmd(app,"PI 1 RUN 100");assert(has("PI 1 ERR LOCKED"));
 // Positioning the chassis before a Pi session must not latch a drive fault.
 fakeNow+=2000;c.encoderLeftPulses+=23;app.control();
 assert(c.pi.held&&!c.pi.session&&!c.pi.fault);
 assert(!c.currentLeft&&!c.currentRight);
 cmd(app,"PI 10 HELLO");assert(c.pi.session&&c.pi.held);idle(app);
 cmd(app,"PI 11 RUN 65");assert(c.pi.held&&has("ERR INVALID_OR_NOT_STOPPED"));
 cmd(app,"PI 12 RUN 100 extra");assert(c.pi.held&&has("ERR BAD_ARGUMENTS"));
 cmd(app,"PI 13 RUN 100");assert(!c.pi.held&&c.mode==FOLLOW_LINE&&c.baseSpeed==100);
 m.drive(255,-255);assert(c.currentLeft==100&&c.currentRight==-100);
 cmd(app,"PI 14 CAP 90");assert(c.currentLeft==90&&c.currentRight==-90&&c.baseSpeed==90);
 cmd(app,"PI 15 HOLD");assert(c.pi.held&&!c.currentLeft&&!c.currentRight);
 cmd(app,"PI 0 STATUS");assert(has("STATE 15 1 0 0 0"));
 fakeNow+=100;c.encoderLeftPulses++;cmd(app,"PI 0 STATUS");
 fakeNow+=150;cmd(app,"PI 0 STATUS");assert(!c.pi.fault);
 fakeNow+=60;cmd(app,"PI 0 STATUS");assert(has("STATE 15 1 1 0 0"));
 cmd(app,"PI 13 RUN 100");assert(c.pi.held&&has("ERR OLD_ID"));
 cmd(app,"PI 16 RUN 100");assert(!c.pi.held);
 cmd(app,"PI 0 HB");fakeNow+=801;app.control();assert(c.pi.fault&&c.pi.held&&!c.currentLeft);
 cmd(app,"PI 17 RUN 100");assert(c.pi.held&&has("PI 17 ERR LOCKED"));
 cmd(app,"PI 18 HELLO");assert(c.pi.fault&&has("ERR SESSION_ACTIVE"));
 // A legacy stop cannot be undone by a later RUN.
 c.pi.fault=false;c.pi.heartbeat=fakeNow;idle(app);cmd(app,"PI 20 RUN 100");
 app.testSerialCommand().handleCommand(String("S"));assert(c.pi.held&&c.pi.fault);
 // Pi integration must allow the partner FSM to enter obstacle avoidance.
 c.pi.fault=false;c.pi.heartbeat=fakeNow;idle(app);cmd(app,"PI 21 RUN 100");
 auto& f=c.sonar[FRONT];f.raw=9;f.filtered=9;f.latestValid=true;f.lastGood=fakeNow;
 f.lastMeasurement=fakeNow;f.measurement=EchoMeasurement::ECHO_VALID;f.status=SONAR_OK;
 f.validMeasurements=10;f.consecutiveValid=10;f.previousRaw=9;
 f.validSequence++;app.control();f.validSequence++;app.control();
 assert(!c.pi.fault&&!c.pi.held&&c.mode==CHECK_SIDES);
 // A genuine emergency remains an ABORT, not a permitted detour.
 f.raw=f.filtered=1;f.validSequence++;app.control();
 assert(c.mode==ABORTED&&!c.currentLeft);
 app.control();assert(c.pi.fault&&c.pi.held&&c.mode==MANUAL);
 // Test the real bounded serial dispatch, not only the direct protocol method.
 Serial.input="PI 0 STATUS\n";Serial.readAt=0;app.testSerialCommand().pollSerialCommands();
 assert(Serial.readAt==Serial.input.size());
 // Once a session exists, persistent encoder pulses must still block RUN.
 c.pi.fault=false;cmd(app,"PI 30 HOLD");
 for(int i=0;i<16;i++){
   fakeNow+=100;c.encoderLeftPulses++;cmd(app,"PI 0 HB");app.control();
 }
 assert(c.pi.held&&c.pi.fault&&has("PI 0 FAULT ENCODER_NOT_QUIET"));
 cmd(app,"PI 31 RUN 90");assert(c.pi.held&&has("PI 31 ERR LOCKED"));
 // Exercise fragmented UART frames with a fresh production controller.
 RobotApp uartApp;auto& u=uartApp.testContext();uartApp.begin();
 Serial.output.clear();Serial.input="PI 123456789 HELLO\n";Serial.readAt=0;
 uartApp.testSerialCommand().pollSerialCommands();
 assert(!u.pi.session); // The parser must not execute a partial command.
 uartApp.testSerialCommand().pollSerialCommands();
 assert(u.pi.session&&u.pi.held&&has("PI 123456789 OK HELLO"));
 fakeNow+=210;uartApp.control();
 Serial.input="PI 123456790 RUN 90\n";Serial.readAt=0;
 while(Serial.available())uartApp.testSerialCommand().pollSerialCommands();
 assert(!u.pi.held&&u.mode==FOLLOW_LINE);
 Serial.input="PI 0 HOLD\n";Serial.readAt=0;
 while(Serial.available())uartApp.testSerialCommand().pollSerialCommands();
 assert(u.pi.held&&!u.currentLeft&&!u.currentRight);
 Serial.input=std::string(50,'X')+"\n";Serial.readAt=0;
 while(Serial.available())uartApp.testSerialCommand().pollSerialCommands();
 assert(has("COMMAND_TOO_LONG")&&u.pi.held);
 std::cout<<"PASS integrated startup hold, parser, QUIET, STOP/watchdog, original avoidance entry and emergency ABORT\n";
}
