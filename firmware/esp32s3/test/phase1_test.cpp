#include "core/BootSequence.h"
#include <cassert>
#include <climits>
#include <iostream>
#include <vector>

using namespace pbl6;

namespace {
enum class PinMode { Unknown, Low, Input };
struct FakeIo final : HardwareIo, PwmHardware {
    std::array<PinMode, 49> modes{};
    std::array<bool, 49> levels{};
    unsigned highWrites = 0, pwmStarts = 0, pwmStops = 0;
    int failPin = -1;

    bool outputLow(int pin) override {
        if (pin == failPin) return false;
        modes.at(pin) = PinMode::Low;
        levels.at(pin) = false;
        return true;
    }
    bool input(int pin, bool = false) override {
        modes.at(pin) = PinMode::Input;
        return true;
    }
    bool read(int pin) const override { return levels.at(pin); }
    bool write(int pin, bool high) override {
        highWrites += high;
        levels.at(pin) = high;
        return true;
    }
    bool start(const PwmRoute&, uint32_t) override {
        ++pwmStarts;
        return true;
    }
    bool duty(const PwmRoute&, uint32_t) override { return true; }
    void stop(const PwmRoute&) override { ++pwmStops; }
};

struct FakeCounter final : PulseCounter {
    int pin = -1;
    int value = 0;
    uint32_t filter = 0;
    bool ok = true;

    bool initialize(int inputPin, uint32_t filterNs) override {
        pin = inputPin;
        filter = filterNs;
        return ok;
    }

    bool read(int& count) const override {
        count = value;
        return ok;
    }
};

struct FakeStore final : CalibrationStore {
    StorageRead status = StorageRead::Missing;
    CalibrationRecord record{};
    unsigned writes = 0;

    StorageRead read(CalibrationRecord& output) override {
        output = record;
        return status;
    }

    bool write(const CalibrationRecord& input) override {
        record = input;
        status = StorageRead::Ok;
        ++writes;
        return true;
    }
};

Calibration fixtureCalibration() {
    // Unit-test inputs only. These are never persisted on a robot.
    Calibration data;
    data.motor = {1200, 500};
    data.encoder = {100, 102, 900};
    data.line = {Polarity::High, 15, 5};
    data.sonar = {10, 20, 30};
    data.marker = {10, 20, 30, 40};
    data.ptz = {{1400, 1600, 1500}, {1400, 1600, 1500}, 1000, 5, Polarity::High};
    data.safety = {100, 50};
    return data;
}

void testPins() {
    static_assert(board::validAssignments(board::assignments));
    static_assert(!board::validAssignments(std::array{4, 4}));
    static_assert(!board::validAssignments(std::array{4, 19}));
    static_assert(!board::validAssignments(std::array{4, 38}));
    static_assert(!board::validAssignments(std::array{4, 48}));
    static_assert(!board::validAssignments(std::array{4, 43}));
    static_assert(!board::validAssignments(std::array{4, 26}));
    static_assert(!board::validAssignments(std::array{4, 45}));
}

void testConfig() {
    FakeStore device;
    ConfigStorage storage(device);
    Calibration data = fixtureCalibration();
    assert(storage.load(data) == ConfigStatus::Uncalibrated && !data.valid());
    assert(!storage.save(data) && device.writes == 0);

    assert(storage.save(fixtureCalibration()) && device.writes == 1);
    assert(storage.load(data) == ConfigStatus::Calibrated && data.valid());
    device.record.version++;
    assert(storage.load(data) == ConfigStatus::UnsupportedVersion && !data.valid());
    device.record.version = CalibrationRecord::schemaVersion;
    device.record.values.encoder.leftMicrometresPerPulse = 0;
    assert(storage.load(data) == ConfigStatus::Invalid && !data.valid());
    device.status = StorageRead::WrongSize;
    assert(storage.load(data) == ConfigStatus::Invalid);
    device.status = StorageRead::Error;
    assert(storage.load(data) == ConfigStatus::StorageError);
}

void testPwm() {
    auto routes = pwmRoutes;
    routes[1].channel = routes[0].channel;
    assert(!validPwmRoutes(routes));
    routes = pwmRoutes;
    routes[2].timer = routes[0].timer;
    assert(!validPwmRoutes(routes));
    routes = pwmRoutes;
    routes[1].pin = routes[0].pin;
    assert(!validPwmRoutes(routes));
    FakeIo io;
    struct FixturePermit final : MotionPermit {
        bool allows(Actuator) const override { return true; }
    } fixturePermit;
    PwmResources pwm(io, fixturePermit);
    assert(pwm.set(PwmOutput::Left, 300, 10));
    assert(!pwm.set(PwmOutput::Right, 400, 10));
    assert(pwm.set(PwmOutput::Right, 300, 10));
    assert(!pwm.set(PwmOutput::Pan, 60, 10));
    assert(pwm.set(PwmOutput::Pan, 50, 10));
    assert(io.pwmStarts == 3);
    pwm.release(PwmOutput::Pan);
    assert(io.pwmStops == 1);
}

void testEncoder() {
    FakeCounter left, right;
    EncoderDriver encoder(left, right);
    EncoderSnapshot snapshot{};
    assert(encoder.snapshot(snapshot) == EncoderStatus::Unavailable);
    assert(encoder.initialize(900));
    assert(left.pin == 39 && right.pin == 40 && left.filter == 900 && right.filter == 900);
    left.value = pcntLimit - 1;
    right.value = 42;
    assert(encoder.snapshot(snapshot) == EncoderStatus::Ok);
    assert(snapshot.leftPulses == pcntLimit - 1 && snapshot.rightPulses == 42);
    // Fake the IDF driver result after the underlying hardware counter wraps.
    left.value = pcntLimit + 3;
    assert(encoder.snapshot(snapshot) == EncoderStatus::Ok);
    assert(snapshot.leftPulses == pcntLimit + 3 && snapshot.rightPulses == 42);
    right.ok = false;
    assert(encoder.snapshot(snapshot) == EncoderStatus::Unavailable);
    right.ok = true;
    left.value = INT_MAX - pcntLimit;
    assert(encoder.snapshot(snapshot) == EncoderStatus::CounterExhausted);
    left.value = 0;
    assert(encoder.snapshot(snapshot) == EncoderStatus::CounterExhausted);
}

std::vector<BootState> states;
void record(BootState state) { states.push_back(state); }

void testBoot(bool calibrated, bool gpioFailure) {
    FakeIo io;
    if (gpioFailure) io.failPin = board::leftMotor.enable;
    MotionPermit permit;
    PwmResources pwm(io, permit);
    MotorDriver motor(io, pwm);
    MotorCommandArbiter arbiter(motor, permit);
    ServoDriver servo(io, pwm, permit);
    StepperDriver stepper(io, permit);
    GpioUltrasonic sonar(io);
    LineSensor line(io);
    LimitSwitch lower(io, board::limits[0]), upper(io, board::limits[1]);
    FakeCounter left, right;
    FakeStore device;
    ConfigStorage storage(device);
    EncoderDriver encoder(left, right);
    const Calibration data = fixtureCalibration();
    if (calibrated) assert(storage.save(data));

    states.clear();
    BootSequence boot(arbiter, servo, stepper, sonar, line, lower, upper, encoder, storage, permit);
    const auto result = boot.run(record);
    assert((states == std::vector{BootState::Boot, BootState::SafeOutputInit, BootState::ConfigLoad,
                                  BootState::HalInit, BootState::SelfTest, BootState::IdleLocked}));
    assert(result.motionLocked && result.motorLow == !gpioFailure);
    assert(result.servoInput && result.stepperLow && result.sonarTriggerLow);
    assert(result.lineInput && result.limitInput && result.sonarEchoInput);
    assert(result.encodersInitialized && result.snapshotStatus == EncoderStatus::Ok);
    assert(result.config == (calibrated ? ConfigStatus::Calibrated : ConfigStatus::Uncalibrated));
    assert(left.filter == (calibrated ? data.encoder.glitchFilterNs : 0));
    assert(device.writes == (calibrated ? 1U : 0U));
    if (!gpioFailure) assert(io.modes[board::leftMotor.enable] == PinMode::Low);
    assert(io.modes[board::rightMotor.enable] == PinMode::Low);
    for (int pin : board::stepper) assert(io.modes[pin] == PinMode::Low && !io.levels[pin]);
    for (int pin : board::servo) assert(io.modes[pin] == PinMode::Input);

    assert(!permit.allows(Actuator::Drive) && !permit.allows(Actuator::Pan));
    assert(!permit.allows(Actuator::Tilt) && !permit.allows(Actuator::Z));
    assert(!arbiter.request(data.motor, 10, 10));
    assert(!servo.setPulse(false, data.ptz.pan, 1500));
    assert(!servo.setPulse(true, data.ptz.tilt, 1500));
    assert(!stepper.energizePhase(0));
    assert(!pwm.set(PwmOutput::Left, 300, 10));
    assert(io.pwmStarts == 0 && io.highWrites == 0);
}
}

int main() {
    testPins();
    testConfig();
    testPwm();
    testEncoder();
    testBoot(false, false);
    testBoot(true, false);
    testBoot(false, true);
    std::cout << "Phase 1: GPIO, NVS schema, PWM, PCNT snapshot and boot checks passed\n";
}
