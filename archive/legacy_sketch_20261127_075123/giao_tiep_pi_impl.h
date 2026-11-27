#pragma once
// Include sau các hàm điều khiển cũ, trước control(). Không có parser Serial thứ hai.
void handleCommand(String cmd);
void piHold(unsigned long ticket) {
  piHeld=true; if(ticket>piTicket) piTicket=ticket;
  setMode(MANUAL,"PI_HOLD"); stopMotors();
  readEncoderCounts(piLeft,piRight);
  piHeldSince=piQuietSince=millis();
}
bool piQuiet() {
  uint32_t l,r; readEncoderCounts(l,r);
  if(l!=piLeft || r!=piRight) { piLeft=l; piRight=r; piQuietSince=millis(); }
  return piHeld && millis()-piQuietSince>=MOTOR_SETTLE_MS;
}
bool piBeforeControl() {
  if(!PI_CONTROL_ENABLED) return false;
  unsigned long now=millis();
  if(piSession && now-piLastHeartbeat>PI_WATCHDOG_MS && !piFault) {
    piHold(piTicket); piFault=true;
  }
  if(mode==ABORTED && !piFault) { piFault=true; piHold(piTicket); }
  if(piHeld || piFault) {
    stopMotors();
    if(!piQuiet() && now-piHeldSince>MAX_SETTLE_MS) piFault=true;
    return true;
  }
  // Tuyến giữa luống: dừng khi gặp vật thay vì tự đi vòng và bỏ qua trạm.
  if(sonarNear(FRONT,OBSTACLE_CM)) { piHold(piTicket); piFault=true; return true; }
  return false;
}
bool piHandle(char* line) {
  if(!PI_CONTROL_ENABLED || strncmp(line,"PI ",3)!=0) return false;
  unsigned long id=0; char op[16]={0}; int value=0;
  int n=sscanf(line,"PI %lu %15s %d",&id,op,&value);
  if(n<2) return true;
  if(!strcmp(op,"HB")) { if(piSession) piLastHeartbeat=millis(); return true; }
  if(!strcmp(op,"STATUS")) {
    bool quiet=piQuiet();
    uint32_t l,r; readEncoderCounts(l,r);
    Serial.printf("PI %lu STATE %lu %d %d %d %d %lu %lu\n",id,piTicket,
      (int)piHeld,(int)quiet,(int)piFault,(int)mode,(unsigned long)l,(unsigned long)r);
    return true;
  }
  // HOLD luôn được dừng, nhưng RUN/CAP cũ không được phát lại.
  if(!strcmp(op,"HOLD")) { piHold(id); Serial.printf("PI %lu OK HOLD\n",id); return true; }
  if(!strcmp(op,"HELLO")) {
    if(piSession) { Serial.printf("PI %lu ERR SESSION_ACTIVE\n",id); return true; }
    piSession=true; piLastHeartbeat=millis(); piHold(id);
    Serial.printf("PI %lu OK HELLO\n",id); return true;
  }
  if(!piSession || piFault || millis()-piLastHeartbeat>PI_WATCHDOG_MS) {
    Serial.printf("PI %lu ERR LOCKED\n",id); return true;
  }
  if(id<=piTicket) { Serial.printf("PI %lu ERR OLD_ID\n",id); return true; }
  if(!strcmp(op,"CAP") && n==3 && !piHeld && value>0 && value<=PI_MAX_PWM) {
    piTicket=id; piSpeedCap=value;
    applyMotorPWM(currentLeft,currentRight);
    Serial.printf("PI %lu OK CAP\n",id); return true;
  }
  if(!strcmp(op,"RUN") && n==3 && piHeld && piQuiet() && value>0 && value<=PI_MAX_PWM) {
    piTicket=id; piSpeedCap=value; piHeld=false;
    piInternal=true; handleCommand(String("A")); piInternal=false;
    Serial.printf("PI %lu OK RUN\n",id); return true;
  }
  Serial.printf("PI %lu ERR INVALID_OR_NOT_STOPPED\n",id);
  return true;
}
