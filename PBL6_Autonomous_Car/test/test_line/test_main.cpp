#define ENCODER_MONITOR_ONLY
#include "../support/ControllerRegression.cpp"
int main(){
  const Sensors patterns[]={{false,true,false},{true,false,false},{false,false,true},
    {true,true,false},{false,true,true},{true,true,true},{true,false,true}};
  for(int i=0;i<7;i++){
    reset();stable=patterns[i];for(int k=0;k<20;k++)step(10,100,100,100);
    if(i==1||i==3)assert(currentLeft<currentRight);
    else if(i==2||i==4)assert(currentLeft>currentRight);
    else assert(currentLeft==currentRight && currentLeft>0);
  }
  reset();stable={true,false,false};for(int i=0;i<20;i++)step(10,100,100,100);
  stable={false,false,false};for(int i=0;i<40;i++)step(10,100,100,100);
  assert(currentLeft==0 && mode==FOLLOW_LINE);
  stable={false,true,false};for(int i=0;i<3;i++)step(10,100,100,100);
  assert(currentLeft>0 && !recoveringLine);
#ifdef PBL6_MODULAR
  auto snapshot=nativeApp.testTelemetry().snapshot();
  assert(snapshot.mode==mode && snapshot.leftPWM==currentLeft && snapshot.line.c==stable.c);
#endif
  std::cout<<"PASS: line patterns, bounded loss/recovery, telemetry snapshot\n";
}
