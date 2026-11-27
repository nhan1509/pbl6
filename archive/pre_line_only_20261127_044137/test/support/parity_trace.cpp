#define ENCODER_MONITOR_ONLY
#include "TraceFixture.cpp"
#include <fstream>
#include <type_traits>
#include <cstring>
std::ofstream trace;
size_t serialCursor=0;unsigned rows=0;
template<class T> typename std::enable_if<std::is_integral<T>::value>::type emit(T v){trace<<+v<<',';}
template<class T> typename std::enable_if<std::is_enum<T>::value>::type emit(T v){trace<<(int)v<<',';}
void emit(float v){uint32_t bits;std::memcpy(&bits,&v,sizeof(bits));trace<<bits<<',';}
void emit(const char* v){trace<<std::strlen(v)<<':'<<v<<',';}
void emit(const Sensors& s){emit(s.l);emit(s.c);emit(s.r);}
void emit(const SonarFilter& s){
  for(float v:s.samples) { emit(v); }
  emit(s.count);emit(s.index);emit(s.filtered);emit(s.raw);emit(s.median);emit(s.previousRaw);
  emit(s.status);emit(s.measurement);emit(s.lastValidRaw);emit(s.nearLatched);emit(s.cautionLatched);emit(s.faultLatched);
  emit(s.reason);emit(s.consecutiveFaults);emit(s.lastFaultAt);emit(s.pendingHigh);emit(s.stuckHighConfirmed);emit(s.highSince);
  emit(s.lastGood);emit(s.lastMeasurement);emit(s.sequence);emit(s.validSequence);emit(s.validMeasurements);
  emit(s.noEchoMeasurements);emit(s.faultMeasurements);emit(s.consecutiveValid);emit(s.latestValid);emit(s.consecutiveNoEcho);
}
void emit(const WheelMonitor& w){
  emit(w.targetPWM);emit(w.actualPWM);emit(w.direction);emit(w.lastCount);emit(w.pulseDelta);emit(w.lastPulseAt);
  emit(w.requestSince);emit(w.significantSince);emit(w.noProgressSince);emit(w.suspectedSince);emit(w.pulseIntervalMs);
  emit(w.timeoutMs);emit(w.active);emit(w.significant);emit(w.hasPulse);emit(w.context);emit(w.status);
}
template<class T,size_t N>void emit(const T(&a)[N]){for(const auto&v:a)emit(v);}
void recordTrace(){
  trace<<rows++<<';'<<fakeNow<<';';
  emit(baseSpeed);emit(stable);emit(rawPrev);emit(changedAt);emit(lineError);emit(lineDerivative);emit(lastLineDirection);emit(lastLineControl);emit(lineLostSince);emit(recoveringLine);emit(lineReacquireCount);emit(sonar);emit(nextSonar);emit(lastSonar);emit(lastFrontProcessed);emit(lastWallProcessed);emit(sideProcessed);emit(sideReadyCount);emit(turnFrontProcessed);emit(turnClearCount);emit(clearanceWaitSince);emit(waitingClearance);emit(avoidRight);emit(wallSide);emit(frontNearCount);emit(seenWallCount);emit(clearWallCount);emit(lineCount);emit(sawWall);emit(sawOffsetObject);emit(offsetSeenCount);emit(offsetClearCount);emit(offsetProcessed);emit(offsetLastSeenAt);emit(obstacleReferenceCm);emit(offsetEdgeDistance);emit(measuredOffsetCm);emit(currentLeft);emit(currentRight);emit(targetLeftPWM);emit(targetRightPWM);emit(lastControl);emit(stateSince);emit(avoidSince);emit(wallLastSeenAt);emit(mode);emit(controlAction);emit(encoderLeftPulses);emit(encoderRightPulses);emit(encoderLeftEdgeUs);emit(encoderRightEdgeUs);emit(phaseLeftStart);emit(phaseRightStart);emit(syncLeftStart);emit(syncRightStart);emit(syncLeftTarget);emit(syncRightTarget);emit(leftMonitor);emit(rightMonitor);emit(bothMotionArmed);emit(bothMotionSince);emit(bothLeftCount);emit(bothRightCount);emit(settlingMotion);emit(settleSince);emit(settleQuietSince);emit(settleLeftCount);emit(settleRightCount);
  if(Serial.output.size()<serialCursor)serialCursor=0;
  std::string added=Serial.output.substr(serialCursor);serialCursor=Serial.output.size();
  trace<<";LOG="<<added.size()<<':'<<added<<";END\n";
}
int main(int argc,char**argv){
  assert(argc==2);trace.open(argv[1],std::ios::binary);assert(trace.good());
  reset();setup();recordTrace();handleCommand(String("A"));recordTrace();
  for(int i=0;i<8;i++){fakeNow+=10;loop();recordTrace();}
  runDetour(false,12);runDetour(false,28);runDetour(true,12);runDetour(true,28);
  reset();const Sensors patterns[]={{false,true,false},{true,false,false},{false,false,true},{true,true,false},
    {false,true,true},{true,true,true},{true,false,true},{false,false,false}};
  for(auto pattern:patterns){stable=pattern;for(int k=0;k<45;k++)step(10,k%3?100:0,k%2?0:90,28);}
  reset();addSonarSample(RIGHT,0,true,"ECHO_STUCK_HIGH");recordTrace();
  for(int i=0;i<15;i++)step(120,90,i%2?100:0,i%3?0:28);
  for(const char*command:{"S","70","F","B","L","R","E","S","Z","A","D","invalid"}){
    fakeNow+=300;handleCommand(String(command));recordTrace();
  }
  reset();for(int i=0;i<350&&mode!=ABORTED;i++)step(10,100,100,100,false);
  reset();fakeNow=UINT32_MAX-100;for(int i=0;i<30;i++)step(10,100,100,100);
  trace.close();std::cout<<"TRACE_ROWS="<<rows<<"\n";
}
