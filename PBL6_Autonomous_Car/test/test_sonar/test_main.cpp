#define ENCODER_MONITOR_ONLY
#include "../support/ControllerRegression.cpp"
int main(){
  reset();clearFront();echo(FRONT,15);echo(FRONT,16);float old=sonar[FRONT].filtered;
  addSonarSample(FRONT,0);assert(!confirmedClear(FRONT,10) && sonar[FRONT].filtered==old);
  echo(FRONT,15);assert(!sonarOk(FRONT));echo(FRONT,14);assert(sonarOk(FRONT));
  reset();sonar[LEFT]=SonarFilter();for(int i=0;i<20;i++){step(240,90,0,28);assert(mode==FOLLOW_LINE);}
  reset();setMode(BYPASS);settle(100,20,100);sawWall=true;clearWallCount=2;
  step(240,100,0,100);assert(waitingClearance && clearWallCount==0 && mode==BYPASS);
  reset();addSonarSample(RIGHT,11500);assert(sonar[RIGHT].raw>190 && !sonar[RIGHT].faultLatched);
  std::cout<<"PASS: held/recovery, side UNKNOWN, bypass edge safety, real far echo\n";
}
