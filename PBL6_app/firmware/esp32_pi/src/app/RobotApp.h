#pragma once
#include "drivers/MotorDriver.h"
#include "drivers/LineSensor.h"
#include "drivers/UltrasonicSensor.h"
#include "drivers/EncoderDriver.h"
#include "control/MotionController.h"
#include "control/LineController.h"
#include "communication/Logger.h"
#include "app/RobotStateMachine.h"
#include "safety/SafetyManager.h"
#include "control/ObstacleAvoidance.h"
#include "communication/Telemetry.h"
#include "safety/EncoderMonitor.h"
#include "communication/SerialCommand.h"
#include "core/Scheduler.h"
#include "communication/PiControl.h"

namespace pbl6 {
class RobotApp final : public CommandActions {
public:
  RobotApp();
  RobotApp(const RobotApp&) = delete;
  RobotApp& operator=(const RobotApp&) = delete;
  void updateControl();
  void control();
  bool commandPi(char* line) override { return pi_.handle(line); }
  bool piCommandsOnly() const override { return ctx_.pi.enabled; }
  void commandStop();
  void commandAuto();
  void commandZero();
  void commandManual(char command);
  void commandSpeed(int speed);
  void begin();
  void tick();
  const RobotContext& context() const {return ctx_;}
#ifdef PBL6_NATIVE_TEST
  RobotContext& testContext() {return ctx_;}
  MotorDriver& testMotorDriver() {return motor_;}
  LineSensor& testLineSensor() {return lineSensor_;}
  UltrasonicSensor& testUltrasonicSensor() {return sonarDriver_;}
  EncoderDriver& testEncoderDriver() {return encoder_;}
  MotionController& testMotionController() {return motion_;}
  LineController& testLineController() {return lineControl_;}
  Logger& testLogger() {return logger_;}
  RobotStateMachine& testRobotStateMachine() {return fsm_;}
  SafetyManager& testSafetyManager() {return safety_;}
  ObstacleAvoidance& testObstacleAvoidance() {return avoidance_;}
  Telemetry& testTelemetry() {return telemetry_;}
  EncoderMonitor& testEncoderMonitor() {return monitor_;}
  SerialCommand& testSerialCommand() {return serial_;}
  Scheduler& testScheduler() {return scheduler_;}
#endif
private:
  RobotContext ctx_;
  MotorDriver motor_;
  LineSensor lineSensor_;
  UltrasonicSensor sonarDriver_;
  EncoderDriver encoder_;
  MotionController motion_;
  LineController lineControl_;
  Logger logger_;
  RobotStateMachine fsm_;
  SafetyManager safety_;
  ObstacleAvoidance avoidance_;
  Telemetry telemetry_;
  EncoderMonitor monitor_;
  PiControl pi_;
  SerialCommand serial_;
  Scheduler scheduler_;
};
}
