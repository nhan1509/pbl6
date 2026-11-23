#include <cassert>
#include <iostream>
#include <cstring>
#include "phan_camera.cpp"
void send(const char* text){char s[128];std::strcpy(s,text);command(s);}
bool has(const char* text){return Serial.out.find(text)!=std::string::npos;}
void clear(){Serial.out.clear();}
void stepTick(unsigned long us=5000){clockUs+=us;cameraCapNhat();}
void zeroOk(){long before=pos;send("10 SET_ZERO");assert(homed&&!busy&&pos==0&&has("MANUAL_ZERO_CONFIRMED_NO_MOTION"));(void)before;}
int main(){
#ifdef DEPLOY_PROFILE
 assert(DA_XAC_NHAN&&BUOC_MM==25.0f&&Z_MAX==20.0f);
#endif
 cameraKhoiTao();assert(!pan.attached()&&!tilt.attached());
 assert(pins[4]==LOW&&pins[7]==LOW&&pins[11]==LOW&&pins[12]==LOW);
 send("1 PING");assert(has("1 DONE PONG"));clear();
 send("2 HOME");assert(has("NO_AUTO_HOME")&&!busy);clear();
#ifdef SAFE_CONFIG
 send("3 SET_ZERO");assert(has("CONFIG_NOT_VERIFIED")&&!busy&&!homed);
 send("4 POSE 5 90 90");assert(!busy&&!pan.attached());
 std::cout<<"PASS uncalibrated config blocks main motion; no automatic HOME\n";
#else
 send("3 POSE 1 90 90");assert(has("MANUAL_ZERO_REQUIRED")&&!busy);clear();
 pins[A2]=pins[A3]=pins[A4]=HIGH;zeroOk();assert(!pan.attached());clear();
 send("11 POSE 1 95 85");assert(busy&&target==long(BUOC_MM));
 for(int i=0;i<30&&busy;++i)stepTick(20000);
 assert(!busy&&pos==long(BUOC_MM)&&pa==95&&ti==85&&has("11 DONE"));clear();
 send("12 POSE 21 90 90");assert(has("POSE_OUT_OF_RANGE")&&!busy);clear();
 send("13 POSE 2 151 90");assert(has("POSE_OUT_OF_RANGE")&&!busy);clear();
 send("14 POSE 2 90 59");assert(has("POSE_OUT_OF_RANGE")&&!busy);clear();
 send("15 POSE nan 90 90");assert(has("BAD_ARGUMENTS")&&!busy);clear();
 send("16 POSE 2 90 90");send("17 SET_ZERO");assert(has("17 ERR BUSY"));
 send("0 STOP");long old=pos;for(int i=0;i<5;++i)stepTick();
 assert(!busy&&faultLatched&&!homed&&pos==old&&has("16 ERR STOP"));clear();
 send("18 POSE 2 90 90");assert(has("MANUAL_ZERO_REQUIRED"));clear();zeroOk();clear();
 send("19 POSE 2 90 90");stepTick(801000);assert(!busy&&!homed&&has("HEARTBEAT_TIMEOUT"));clear();
 zeroOk();send("20 POSE 20 90 90");
 for(int i=0;i<long(20*BUOC_MM)+10&&busy;++i){if(i%20==0)send("0 HB");stepTick();}
 assert(!busy&&pos==long(20*BUOC_MM));clear();zeroOk();
 zKhoiTao();const int expected[]={1,3,2,6,4,12,8,9,1};
 for(int m:expected){zBuoc(true);int actual=pins[4]+2*pins[7]+4*pins[11]+8*pins[12];assert(m==actual);}
 zBuoc(false);assert(pins[4]+2*pins[7]+4*pins[11]+8*pins[12]==9);
 std::cout<<"PASS SET_ZERO no motion, unused A2/A3/A4, POSE limits, STOP, heartbeat, phase order\n";
#endif
}
