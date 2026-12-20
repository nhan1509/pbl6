#pragma once
#include "core/RobotContext.h"

namespace pbl6 {

class UltrasonicSensor {
public:
  UltrasonicSensor(RobotContext &context) : ctx_(context) {}
  float median3(float a, float b, float c);
  void resetSonarHistory(uint8_t i);
  void refreshSonarStatus(uint8_t i);
  void addSonarSample(uint8_t i, unsigned long us, bool signalFault = false, const char *faultReason = nullptr);
  void inspectPendingEcho(uint8_t i);
  void pollSonar();
  bool sonarOk(uint8_t i);
  bool sonarUsable(uint8_t i);
  bool confirmedClear(uint8_t i, float minimumCm);
  bool sonarNear(uint8_t i, float thresholdCm);
  const char * sonarStatusName(uint8_t i);
  const char * sonarDataName(uint8_t i);
  bool measurementFresh(uint8_t i);
  ClearanceState sonarClearance(uint8_t i);
  const char * measurementName(uint8_t i);
  const char * clearanceName(uint8_t i);
  void beginSonar();
private:
  RobotContext &ctx_;


};
}
