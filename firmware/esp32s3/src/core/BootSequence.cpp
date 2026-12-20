#include "core/BootSequence.h"

namespace pbl6 {
const char* bootStateName(BootState state) {
    switch (state) {
        case BootState::Boot: return "BOOT";
        case BootState::SafeOutputInit: return "SAFE_OUTPUT_INIT";
        case BootState::ConfigLoad: return "CONFIG_LOAD";
        case BootState::HalInit: return "HAL_INIT";
        case BootState::SelfTest: return "SELF_TEST";
        case BootState::IdleLocked: return "IDLE_LOCKED";
    }
    return "UNKNOWN";
}

BootResult BootSequence::run(Observer observer, bool driveOnly, uint32_t defaultGlitchNs) {
    BootResult result;
    result.driveOnly = driveOnly;
    observer(BootState::Boot);
    observer(BootState::SafeOutputInit);
    result.motorLow = motor_.stop();
    result.servoInput = servo_.initializeSafe();
    result.stepperLow = stepper_.initializeSafe();
    result.sonarTriggerLow = sonar_.initializeSafe();

    observer(BootState::ConfigLoad);
    Calibration data;
    result.config = storage_.load(data);

    observer(BootState::HalInit);
    if (!driveOnly) {
        result.lineInput = line_.initialize();
        result.sonarEchoInput = sonar_.initializeInputs();
    }
    result.limitInput = lower_.initialize();
    result.limitInput &= upper_.initialize();
    result.encodersInitialized = encoder_.initialize(driveOnly ? defaultGlitchNs : data.encoder.glitchFilterNs);

    observer(BootState::SelfTest);
    EncoderSnapshot snapshot;
    result.snapshotStatus = encoder_.snapshot(snapshot);
    result.motionLocked = !permit_.allows(Actuator::Drive) && !permit_.allows(Actuator::Pan) &&
                          !permit_.allows(Actuator::Tilt) && !permit_.allows(Actuator::Z);
    observer(BootState::IdleLocked);
    return result;
}
}
