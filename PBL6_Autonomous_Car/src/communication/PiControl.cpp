#include "communication/PiControl.h"
#include "communication/SerialCommand.h"
#include "drivers/MotorDriver.h"
#include "drivers/EncoderDriver.h"
#include "drivers/UltrasonicSensor.h"
#include "app/RobotStateMachine.h"
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <limits.h>
namespace pbl6 {
using namespace config;
static const unsigned long PI_WATCHDOG_MS = 800;
static const int PI_MAX_PWM = 100;
static_assert(MIN_MOVE_PWM <= PI_MAX_PWM, "Pi speed cap must accommodate partner PWM floor");
static void latchFault(PiControlState& p, const char* reason) {
  if(!p.fault)Serial.printf("PI 0 FAULT %s\n",reason);
  p.fault=true;
}
void PiControl::hold(unsigned long ticket) {
  auto& p=ctx_.pi;p.held=true;if(ticket>p.ticket)p.ticket=ticket;
  fsm_.setMode(MANUAL,"PI_HOLD");motor_.stopMotors();
  encoder_.readEncoderCounts(p.left,p.right);
  p.heldSince=p.quietSince=millis();
}
bool PiControl::quiet() {
  auto& p=ctx_.pi;uint32_t l,r;encoder_.readEncoderCounts(l,r);
  if(l!=p.left||r!=p.right){p.left=l;p.right=r;p.quietSince=millis();}
  return p.held && millis()-p.quietSince>=MOTOR_SETTLE_MS;
}
bool PiControl::beforeControl() {
  auto& p=ctx_.pi;if(!p.enabled)return false;
  const unsigned long now=millis();
  if(p.session && now-p.heartbeat>PI_WATCHDOG_MS && !p.fault){hold(p.ticket);latchFault(p,"HEARTBEAT_TIMEOUT");}
  if(ctx_.mode==ABORTED && !p.fault){hold(p.ticket);latchFault(p,"CONTROLLER_ABORTED");}
  if(p.held||p.fault){
    motor_.stopMotors();
    const bool stopped=quiet();
    if(stopped) p.heldSince=millis();
    // Manual positioning before HELLO is not a commanded braking operation.
    // RUN still requires QUIET; the settling deadline starts with session HOLD.
    if(p.session && !p.fault && !stopped && millis()-p.heldSince>MAX_SETTLE_MS)
      latchFault(p,"ENCODER_NOT_QUIET");
    return true;
  }
  // Give the partner controller its original obstacle handling path.
  // Collision/clearance/stall checks remain in RobotApp and SafetyManager.
  return false;
}
bool PiControl::handle(char* line) {
  auto& p=ctx_.pi;if(!p.enabled||strncmp(line,"PI ",3)!=0)return false;
  char* save=nullptr;strtok_r(line," \t",&save);
  char* idText=strtok_r(nullptr," \t",&save);
  char* op=strtok_r(nullptr," \t",&save);
  char* valueText=strtok_r(nullptr," \t",&save);
  char* extra=strtok_r(nullptr," \t",&save);
  if(!idText||!op)return true;
  for(char* q=idText;*q;++q)if(*q<'0'||*q>'9')return true;
  char* end=nullptr;unsigned long id=strtoul(idText,&end,10);
  if(!end||*end||id==ULONG_MAX)return true;
  if(extra){Serial.printf("PI %lu ERR BAD_ARGUMENTS\n",id);return true;}
  if(!strcmp(op,"HOLD")&&!valueText){hold(id);Serial.printf("PI %lu OK HOLD\n",id);return true;}
  if(!strcmp(op,"HB")&&!valueText){if(p.session)p.heartbeat=millis();return true;}
  if(!strcmp(op,"STATUS")&&!valueText){
    const bool stopped=quiet();uint32_t l,r;encoder_.readEncoderCounts(l,r);
    Serial.printf("PI %lu STATE %lu %d %d %d %d %lu %lu\n",id,p.ticket,
      (int)p.held,(int)stopped,(int)p.fault,(int)ctx_.mode,(unsigned long)l,(unsigned long)r);
    return true;
  }
  if(!strcmp(op,"HELLO")&&!valueText){
    if(p.session){Serial.printf("PI %lu ERR SESSION_ACTIVE\n",id);return true;}
    p.session=true;p.heartbeat=millis();hold(id);Serial.printf("PI %lu OK HELLO\n",id);return true;
  }
  if(!p.session||p.fault||ctx_.mode==ABORTED||millis()-p.heartbeat>PI_WATCHDOG_MS){
    Serial.printf("PI %lu ERR LOCKED\n",id);return true;
  }
  if(id<=p.ticket){Serial.printf("PI %lu ERR OLD_ID\n",id);return true;}
  long value=0;
  if(valueText){end=nullptr;value=strtol(valueText,&end,10);if(!end||end==valueText||*end)value=-1;}
  if(valueText && value>=MIN_MOVE_PWM && value<=PI_MAX_PWM){
    if(!strcmp(op,"CAP")&&!p.held){
      p.ticket=id;p.speedCap=(int)value;actions_.commandSpeed((int)value);motor_.applyMotorPWM(ctx_.currentLeft,ctx_.currentRight);
      Serial.printf("PI %lu OK CAP\n",id);return true;
    }
    if(!strcmp(op,"RUN")&&p.held&&quiet()){
      p.ticket=id;p.speedCap=(int)value;p.held=false;actions_.commandSpeed((int)value);actions_.commandAuto();
      Serial.printf("PI %lu OK RUN\n",id);return true;
    }
  }
  Serial.printf("PI %lu ERR INVALID_OR_NOT_STOPPED\n",id);return true;
}
}
