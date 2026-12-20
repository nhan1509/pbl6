#pragma once
#include "hal/EncoderDriver.h"
#include "hal/MotorDriver.h"
#include "hal/Sensors.h"
#include "ptz/PtzOutputs.h"
#include "services/ConfigStorage.h"

namespace pbl6 {
enum class BootState { Boot, SafeOutputInit, ConfigLoad, HalInit, SelfTest, IdleLocked };
const char* bootStateName(BootState state);

struct BootResult {
    ConfigStatus config = ConfigStatus::Uncalibrated;
    bool motorLow = false;
    bool servoInput = false;
    bool stepperLow = false;
    bool sonarTriggerLow = false;
    bool lineInput = false;
    bool sonarEchoInput = false;
    bool limitInput = false;
    bool encodersInitialized = false;
    EncoderStatus snapshotStatus = EncoderStatus::Unavailable;
    bool motionLocked = true;
    bool driveOnly = false;
};

class BootSequence {
public:
    using Observer = void (*)(BootState);
    BootSequence(MotorCommandArbiter& motor, ServoDriver& servo, StepperDriver& stepper,
                 UltrasonicDriver& sonar, LineSensor& line, LimitSwitch& lower,
                 LimitSwitch& upper, EncoderDriver& encoder, ConfigStorage& storage,
                 const MotionPermit& permit)
        : motor_(motor), servo_(servo), stepper_(stepper), sonar_(sonar), line_(line),
          lower_(lower), upper_(upper), encoder_(encoder), storage_(storage), permit_(permit) {}

    BootResult run(Observer observer, bool driveOnly = false, uint32_t defaultGlitchNs = 0);

private:
    MotorCommandArbiter& motor_;
    ServoDriver& servo_;
    StepperDriver& stepper_;
    UltrasonicDriver& sonar_;
    LineSensor& line_;
    LimitSwitch& lower_;
    LimitSwitch& upper_;
    EncoderDriver& encoder_;
    ConfigStorage& storage_;
    const MotionPermit& permit_;
};
}
