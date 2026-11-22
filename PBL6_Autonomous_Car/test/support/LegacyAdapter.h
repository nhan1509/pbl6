#pragma once
#include "app/RobotApp.h"
#include "Config.h"
#include "PinConfig.h"
#include <string.h>
using namespace pbl6;
using namespace pbl6::config;
using namespace pbl6::gpio;
static pbl6::RobotApp nativeApp;
static auto &baseSpeed = nativeApp.testContext().baseSpeed;
static auto &stable = nativeApp.testContext().stable;
static auto &rawPrev = nativeApp.testContext().rawPrev;
static auto &changedAt = nativeApp.testContext().changedAt;
static auto &lineError = nativeApp.testContext().lineError;
static auto &lineDerivative = nativeApp.testContext().lineDerivative;
static auto &lastLineDirection = nativeApp.testContext().lastLineDirection;
static auto &lastLineControl = nativeApp.testContext().lastLineControl;
static auto &lineLostSince = nativeApp.testContext().lineLostSince;
static auto &recoveringLine = nativeApp.testContext().recoveringLine;
static auto &lineReacquireCount = nativeApp.testContext().lineReacquireCount;
static auto &sonar = nativeApp.testContext().sonar;
static auto &nextSonar = nativeApp.testContext().nextSonar;
static auto &lastSonar = nativeApp.testContext().lastSonar;
static auto &lastFrontProcessed = nativeApp.testContext().lastFrontProcessed;
static auto &lastWallProcessed = nativeApp.testContext().lastWallProcessed;
static auto &sideProcessed = nativeApp.testContext().sideProcessed;
static auto &sideReadyCount = nativeApp.testContext().sideReadyCount;
static auto &turnFrontProcessed = nativeApp.testContext().turnFrontProcessed;
static auto &turnClearCount = nativeApp.testContext().turnClearCount;
static auto &clearanceWaitSince = nativeApp.testContext().clearanceWaitSince;
static auto &waitingClearance = nativeApp.testContext().waitingClearance;
static auto &avoidRight = nativeApp.testContext().avoidRight;
static auto &wallSide = nativeApp.testContext().wallSide;
static auto &frontNearCount = nativeApp.testContext().frontNearCount;
static auto &seenWallCount = nativeApp.testContext().seenWallCount;
static auto &clearWallCount = nativeApp.testContext().clearWallCount;
static auto &lineCount = nativeApp.testContext().lineCount;
static auto &sawWall = nativeApp.testContext().sawWall;
static auto &sawOffsetObject = nativeApp.testContext().sawOffsetObject;
static auto &offsetSeenCount = nativeApp.testContext().offsetSeenCount;
static auto &offsetClearCount = nativeApp.testContext().offsetClearCount;
static auto &offsetProcessed = nativeApp.testContext().offsetProcessed;
static auto &offsetLastSeenAt = nativeApp.testContext().offsetLastSeenAt;
static auto &obstacleReferenceCm = nativeApp.testContext().obstacleReferenceCm;
static auto &offsetEdgeDistance = nativeApp.testContext().offsetEdgeDistance;
static auto &measuredOffsetCm = nativeApp.testContext().measuredOffsetCm;
static auto &currentLeft = nativeApp.testContext().currentLeft;
static auto &currentRight = nativeApp.testContext().currentRight;
static auto &targetLeftPWM = nativeApp.testContext().targetLeftPWM;
static auto &targetRightPWM = nativeApp.testContext().targetRightPWM;
static auto &lastControl = nativeApp.testContext().lastControl;
static auto &stateSince = nativeApp.testContext().stateSince;
static auto &avoidSince = nativeApp.testContext().avoidSince;
static auto &wallLastSeenAt = nativeApp.testContext().wallLastSeenAt;
static auto &mode = nativeApp.testContext().mode;
static auto &controlAction = nativeApp.testContext().controlAction;
static auto &encoderMux = nativeApp.testContext().encoderMux;
static auto &encoderLeftPulses = nativeApp.testContext().encoderLeftPulses;
static auto &encoderRightPulses = nativeApp.testContext().encoderRightPulses;
static auto &encoderLeftEdgeUs = nativeApp.testContext().encoderLeftEdgeUs;
static auto &encoderRightEdgeUs = nativeApp.testContext().encoderRightEdgeUs;
static auto &phaseLeftStart = nativeApp.testContext().phaseLeftStart;
static auto &phaseRightStart = nativeApp.testContext().phaseRightStart;
static auto &syncLeftStart = nativeApp.testContext().syncLeftStart;
static auto &syncRightStart = nativeApp.testContext().syncRightStart;
static auto &syncLeftTarget = nativeApp.testContext().syncLeftTarget;
static auto &syncRightTarget = nativeApp.testContext().syncRightTarget;
static auto &leftMonitor = nativeApp.testContext().leftMonitor;
static auto &rightMonitor = nativeApp.testContext().rightMonitor;
static auto &bothMotionArmed = nativeApp.testContext().bothMotionArmed;
static auto &bothMotionSince = nativeApp.testContext().bothMotionSince;
static auto &bothLeftCount = nativeApp.testContext().bothLeftCount;
static auto &bothRightCount = nativeApp.testContext().bothRightCount;
static auto &settlingMotion = nativeApp.testContext().settlingMotion;
static auto &settleSince = nativeApp.testContext().settleSince;
static auto &settleQuietSince = nativeApp.testContext().settleQuietSince;
static auto &settleLeftCount = nativeApp.testContext().settleLeftCount;
static auto &settleRightCount = nativeApp.testContext().settleRightCount;
inline void resetLineController() { nativeApp.testLineController().resetLineController(); }
inline void printSeparator() { nativeApp.testLogger().printSeparator(); }
inline void beginLog(const char *title) { nativeApp.testLogger().beginLog(title); }
inline void endLog() { nativeApp.testLogger().endLog(); }
inline void logMessage(const char *title, const char *message) { nativeApp.testLogger().logMessage(title,message); }
inline void  encoderLeftISR() { return nativeApp.testEncoderDriver().encoderLeftISR(); }
inline void  encoderRightISR() { return nativeApp.testEncoderDriver().encoderRightISR(); }
inline void readEncoderCounts(uint32_t &left, uint32_t &right) { nativeApp.testEncoderDriver().readEncoderCounts(left,right); }
inline void resetWheelMonitoring() { nativeApp.testMotionController().resetWheelMonitoring(); }
inline float leftPulseCm() { return nativeApp.testEncoderDriver().leftPulseCm(); }
inline float rightPulseCm() { return nativeApp.testEncoderDriver().rightPulseCm(); }
inline float phaseLeftCm() { return nativeApp.testMotionController().phaseLeftCm(); }
inline float phaseRightCm() { return nativeApp.testMotionController().phaseRightCm(); }
inline float phaseDistanceCm() { return nativeApp.testMotionController().phaseDistanceCm(); }
inline float turnWheelCm() { return nativeApp.testMotionController().turnWheelCm(); }
inline bool turnReached() { return nativeApp.testMotionController().turnReached(); }
inline void resetEncoderPhase() { nativeApp.testMotionController().resetEncoderPhase(); }
inline Sensors readRaw() { return nativeApp.testLineSensor().readRaw(); }
inline void updateLine() { nativeApp.testLineSensor().updateLine(); }
inline void setMotor(int a, int b, int en, int pwm) { nativeApp.testMotorDriver().setMotor(a,b,en,pwm); }
inline void applyMotorPWM(int left, int right) { nativeApp.testMotorDriver().applyMotorPWM(left,right); }
inline void drive(int left, int right) { nativeApp.testMotorDriver().drive(left,right); }
inline void stopMotors() { nativeApp.testMotorDriver().stopMotors(); }
inline int rampPWM(int now, int target) { return nativeApp.testMotionController().rampPWM(now,target); }
inline void smoothDrive(int left, int right) { nativeApp.testMotionController().smoothDrive(left,right); }
inline bool encoderMove(float leftCm, float rightCm, int pwm) { return nativeApp.testMotionController().encoderMove(leftCm,rightCm,pwm); }
inline float median3(float a, float b, float c) { return nativeApp.testUltrasonicSensor().median3(a,b,c); }
inline void resetSonarHistory(uint8_t i) { nativeApp.testUltrasonicSensor().resetSonarHistory(i); }
inline void refreshSonarStatus(uint8_t i) { nativeApp.testUltrasonicSensor().refreshSonarStatus(i); }
inline void addSonarSample(uint8_t i, unsigned long us, bool signalFault = false, const char *faultReason = nullptr) { nativeApp.testUltrasonicSensor().addSonarSample(i,us,signalFault,faultReason); }
inline void inspectPendingEcho(uint8_t i) { nativeApp.testUltrasonicSensor().inspectPendingEcho(i); }
inline void pollSonar() { nativeApp.testUltrasonicSensor().pollSonar(); }
inline bool sonarOk(uint8_t i) { return nativeApp.testUltrasonicSensor().sonarOk(i); }
inline bool sonarUsable(uint8_t i) { return nativeApp.testUltrasonicSensor().sonarUsable(i); }
inline bool confirmedClear(uint8_t i, float minimumCm) { return nativeApp.testUltrasonicSensor().confirmedClear(i,minimumCm); }
inline bool sonarNear(uint8_t i, float thresholdCm) { return nativeApp.testUltrasonicSensor().sonarNear(i,thresholdCm); }
inline const char * sonarStatusName(uint8_t i) { return nativeApp.testUltrasonicSensor().sonarStatusName(i); }
inline const char * sonarDataName(uint8_t i) { return nativeApp.testUltrasonicSensor().sonarDataName(i); }
inline bool measurementFresh(uint8_t i) { return nativeApp.testUltrasonicSensor().measurementFresh(i); }
inline ClearanceState sonarClearance(uint8_t i) { return nativeApp.testUltrasonicSensor().sonarClearance(i); }
inline const char * measurementName(uint8_t i) { return nativeApp.testUltrasonicSensor().measurementName(i); }
inline const char * clearanceName(uint8_t i) { return nativeApp.testUltrasonicSensor().clearanceName(i); }
inline void logControlAction() { nativeApp.testLogger().logControlAction(); }
inline const char * modeName(Mode m) { return nativeApp.testLogger().modeName(m); }
inline void logStateChange(Mode from, Mode to, const char *reason) { nativeApp.testLogger().logStateChange(from,to,reason); }
inline void setMode(Mode m, const char *reason = "STATE_TRANSITION") { nativeApp.testRobotStateMachine().setMode(m,reason); }
inline void abortAvoid(const char *reason) { nativeApp.testSafetyManager().abortAvoid(reason); }
inline void followLine(int speed, int pwmCap = 255) { nativeApp.testLineController().followLine(speed,pwmCap); }
inline float sideOffset(uint8_t side) { return nativeApp.testSafetyManager().sideOffset(side); }
inline bool sidesClear(float extra = 0.0f) { return nativeApp.testSafetyManager().sidesClear(extra); }
inline bool avoidanceClearance(bool frontSafe) { return nativeApp.testSafetyManager().avoidanceClearance(frontSafe); }
inline void resetSideChecks() { nativeApp.testSafetyManager().resetSideChecks(); }
inline bool freshSidesReady() { return nativeApp.testSafetyManager().freshSidesReady(); }
inline bool waitForClearance(bool clear, uint32_t now) { return nativeApp.testSafetyManager().waitForClearance(clear,now); }
inline void turnAway(int pwm) { nativeApp.testMotionController().turnAway(pwm); }
inline void turnToward(int pwm) { nativeApp.testMotionController().turnToward(pwm); }
inline float edgeBodyMarginCm() { return nativeApp.testMotionController().edgeBodyMarginCm(); }
inline bool waitForMotorSettle(uint32_t now) { return nativeApp.testSafetyManager().waitForMotorSettle(now); }
inline bool checkTurnEncoderAgreement() { return nativeApp.testSafetyManager().checkTurnEncoderAgreement(); }
inline MotionContext encoderMotionContext() { return nativeApp.testContext().encoderMotionContext(); }
inline const char * motionContextName(MotionContext context) { return nativeApp.testLogger().motionContextName(context); }
inline const char * wheelStatusName(WheelMotionStatus status) { return nativeApp.testLogger().wheelStatusName(status); }
inline void updateWheelMonitor(WheelMonitor &wheel, uint32_t count, int target, int actual,
                        MotionContext context, bool insideCurve, float cmPerPulse, uint32_t now) { nativeApp.testEncoderMonitor().updateWheelMonitor(wheel,count,target,actual,context,insideCurve,cmPerPulse,now); }
inline void printWheelMonitor(const char *name, const WheelMonitor &wheel, int target, int actual) { nativeApp.testTelemetry().printWheelMonitor(name,wheel,target,actual); }
inline void printEncoderMonitoring() { nativeApp.testTelemetry().printEncoderMonitoring(); }
inline void logEncoderMonitorChanges() { nativeApp.testTelemetry().logEncoderMonitorChanges(); }
inline bool checkEncoderStall(uint32_t now) { return nativeApp.testEncoderMonitor().checkEncoderStall(now); }
inline void printEncoders() { nativeApp.testTelemetry().printEncoders(); }
inline void updateControl() { nativeApp.updateControl(); }
inline void control() { nativeApp.control(); }
inline bool isNumber(const String &s) { return nativeApp.testSerialCommand().isNumber(s); }
inline void printSonar(uint8_t i, const char *name) { nativeApp.testTelemetry().printSonar(i,name); }
inline void logSonarStatus(bool grouped = true) { nativeApp.testTelemetry().logSonarStatus(grouped); }
inline void handleCommand(String cmd) { nativeApp.testSerialCommand().handleCommand(cmd); }
inline void pollSerialCommands() { nativeApp.testSerialCommand().pollSerialCommands(); }
inline bool checkCollisionAndAvoidLimits(uint32_t now) { return nativeApp.testSafetyManager().checkCollisionAndAvoidLimits(now); }
inline void updateAvoidance(uint32_t now) { nativeApp.testObstacleAvoidance().updateAvoidance(now); }
inline void commandStop() { nativeApp.commandStop(); }
inline void commandAuto() { nativeApp.commandAuto(); }
inline void printDebugSnapshot() { nativeApp.testTelemetry().printDebugSnapshot(); }
inline void commandZero() { nativeApp.commandZero(); }
inline void commandManual(char command) { nativeApp.commandManual(command); }
inline void commandSpeed(int speed) { nativeApp.commandSpeed(speed); }
inline void resetCounts() { nativeApp.testEncoderDriver().resetCounts(); }
inline void beginPins() { nativeApp.testMotorDriver().beginPins(); }
inline void beginPWM() { nativeApp.testMotorDriver().beginPWM(); }
inline void beginLine() { nativeApp.testLineSensor().beginLine(); }
inline void beginSonar() { nativeApp.testUltrasonicSensor().beginSonar(); }
inline void beginEncoder() { nativeApp.testEncoderDriver().beginEncoder(); }
inline void beginSerial() { nativeApp.testSerialCommand().beginSerial(); }
inline void begin() { nativeApp.begin(); }
inline bool controlDue() { return nativeApp.testScheduler().controlDue(); }
inline void tick() { nativeApp.tick(); }
inline void setup(){nativeApp.begin();}
inline void loop(){nativeApp.tick();}
