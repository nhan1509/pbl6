#include <cassert>
#include <climits>
#include <cmath>
#include <iostream>
#include <string>
#include <vector>
#include "communication/MotionLink.h"
#include "communication/UsbPresence.h"
#include "bench/DriveConsole.h"
#include "config/DriveCalibration.h"
#include "control/DriveController.h"

using namespace pbl6;
using namespace pbl6::drive;

namespace {
struct Io : HardwareIo, PwmHardware {
    std::array<bool, 49> levels{};
    std::array<uint32_t, 2> applied{};
    uint32_t hz = 0;
    uint8_t bits = 0;
    bool outputLow(int pin) override { levels[pin] = false; return true; }
    bool input(int, bool) override { return true; }
    bool read(int pin) const override { return levels[pin]; }
    bool write(int pin, bool high) override { levels[pin] = high; return true; }
    bool start(const PwmRoute& route, uint32_t frequency) override {
        bits = route.bits;
        hz = frequency;
        return true;
    }
    bool duty(const PwmRoute& route, uint32_t value) override {
        applied[route.channel] = value;
        return true;
    }
    void stop(const PwmRoute& route) override { applied[route.channel] = 0; }
};

struct Encoder : PulseCounter {
    int total = 0;
    EncoderEdge edge{};
    bool initialize(int, uint32_t) override { return true; }
    bool read(int& value) const override { value = total; return total >= 0; }
    EncoderEdge timing() const override { return edge; }
};

struct Permit : MotionPermit {
    bool allowed = true;
    bool allows(Actuator actuator) const override { return allowed && actuator == Actuator::Drive; }
};

WheelCalibration mockCalibration() {
    WheelCalibration cal;
    cal.effectivePulsesPerWheelTurn = 20; // Host model only.
    cal.kp = 200;
    cal.ki = 80;
    cal.stallDuty = 8;
    cal.forward = {{{.01f, 8}, {.04f, 16}, {.08f, 32}, {.12f, 55}}};
    cal.reverse = cal.forward;
    return cal;
}

void motor() {
    Io io;
    Permit permit;
    PwmResources pwm(io, permit);
    MotorDriver motor(io, pwm);
    MotorCommandArbiter arbiter(motor, permit);
    DrivePwmConfig config;
    std::array<int, 2> applied{};
    assert(arbiter.stop());
    assert(arbiter.requestTimed(config, 0, {500, 20}, applied));
    assert(applied[0] == 64 && io.levels[board::leftMotor.in1]);
    assert(io.bits == 8 && io.hz == 5000);
    assert(arbiter.requestTimed(config, 10000, {-10, 20}, applied));
    assert(applied[0] == 0 && applied[1] == 20 && !io.applied[0]);
    assert(arbiter.requestTimed(config, 29999, {-10, 20}, applied) && applied[0] == 0);
    assert(arbiter.requestTimed(config, 30000, {-10, 20}, applied) && applied[0] == -10);
    assert(io.levels[board::leftMotor.in2] && !io.levels[board::leftMotor.in1]);
    assert(arbiter.stop());
    config.inverted[1] = true;
    assert(arbiter.requestTimed(config, 31000, {0, 15}, applied) && !applied[1]);
    assert(arbiter.requestTimed(config, 51000, {0, 15}, applied) && applied[1] == 15);
    assert(!io.levels[board::rightMotor.in1] && io.levels[board::rightMotor.in2]);
    permit.allowed = false;
    assert(!arbiter.requestTimed(config, 55000, {20, 20}, applied) && !io.applied[1]);
}

void encoderAndPi() {
    Encoder l, r;
    EncoderDriver driver(l, r);
    assert(driver.initialize(1000));
    l.total = 2;
    l.edge = {200000, 100000, 2, true};
    std::array<WheelCounterSample, 2> samples;
    assert(driver.sample(samples) == EncoderStatus::Ok);
    assert(samples[0].count == 2 && samples[0].edge.periodUs == 100000);
    l.total = 32772;
    assert(driver.sample(samples) == EncoderStatus::Ok && samples[0].count == 32772);
    assert(!samples[0].edge.valid);
    l.total = INT_MAX - pcntLimit;
    assert(driver.sample(samples) == EncoderStatus::CounterExhausted);
    l.total = 0;
    assert(driver.sample(samples) == EncoderStatus::CounterExhausted);

    WheelSpeed speed;
    SpeedSettings settings;
    constexpr float scale = .01f;
    auto current = speed.observe(200000, {2, l.edge}, scale, settings);
    assert(current.valid && std::abs(current.magnitude - .1f) < .001f);
    current = speed.observe(210000, {2, l.edge}, scale, settings);
    assert(current.valid && current.magnitude > .09f);
    current = speed.observe(700000, {2, l.edge}, scale, settings);
    assert(current.magnitude > 0 && current.magnitude < .1f);
    current = speed.observe(1700000, {2, l.edge}, scale, settings);
    assert(current.magnitude == 0 && current.stationary);
    speed.reset();
    current = speed.observe(10000, {1, {UINT32_MAX - 9999U, 150000, 1, true}}, scale, settings);
    assert(current.valid && current.ageUs == 20000 && current.magnitude > 0);
    speed.reset();
    speed.observe(1000, {0, {}}, scale, settings);
    current = speed.observe(81000, {20, {}}, scale, settings);
    assert(current.valid && current.confidence == .9f && current.magnitude > 2);

    const auto wheels = differential(.2f, 1, .13f, .12f);
    assert(std::abs(wheels[1] - .12f) < 1e-5f);
    assert(std::abs(wheels[0] / wheels[1] - .135f / .265f) < 1e-5f);
    assert(ramp(.005f, -.1f, .25f, .01f) > 0);
    assert(ramp(.001f, -.1f, .25f, .01f) == 0);
    WheelPI pi;
    auto cal = mockCalibration();
    for (int i = 0; i < 500; ++i) assert(pi.step(.12f, 0, .01f, cal, 64) == 64);
    assert(pi.integral() == 0);
    assert(pi.step(0, .1f, .01f, cal, 64) == 0);
}

struct Rig {
    Io io;
    DrivePermit permit;
    PwmResources pwm{io, permit};
    MotorDriver motor{io, pwm};
    MotorCommandArbiter arbiter{motor, permit};
    Encoder l, r;
    EncoderDriver encoder{l, r};
    DriveConfig config;
    static DriveConfig settings(bool verified) {
        DriveConfig result;
        if (verified) {
            result.wheels = {mockCalibration(), mockCalibration()};
            result.calibrationVerified = true;
        }
        return result;
    }
    DriveController drive;
    explicit Rig(bool verified) : Rig(settings(verified)) {}
    explicit Rig(const DriveConfig& setup) : config(setup), drive(arbiter, permit, encoder, config) {
        assert(encoder.initialize(1000));
        drive.begin(true, 0);
        drive.tick(10000);
    }
};

std::string last;
std::string abRecord;
void emit(std::string_view value) {
    last = value;
    if (value.substr(0, 6) == "P4_AB ") abRecord = value;
}
void send(pbl6::bench::DriveConsole& console, std::string_view value, uint32_t now) {
    for (char byte : value) console.feed(byte, now);
}

void stateMachine() {
    Rig uncalibrated(false);
    auto& bench = uncalibrated.drive;
    assert(bench.report().state == DriveState::IdleLocked && !bench.report().permit);
    assert(bench.openLoop(10000, 0, 20, 20000) == Request::Locked);
    assert(bench.arm(10000) == Request::Ok);
    assert(bench.velocity(10000, 1, {.02f, .02f}, 100000) == Request::Uncalibrated);
    assert(bench.openLoop(10000, 0, 20, 20000) == Request::Ok);
    bench.tick(20000);
    assert(uncalibrated.io.applied[0] == 20 && uncalibrated.io.applied[1] == 0);
    pbl6::bench::DriveConsole console(bench, uncalibrated.config, emit);
    send(console, "bad incomplete line!", 21000);
    assert(bench.report().state == DriveState::Stopped && !uncalibrated.io.applied[0]);
    send(console, "\nCALIBRATION_STATUS\n", 22000);
    assert(last.find("CALIBRATION_PENDING") != std::string::npos);
    assert(bench.arm(22000) == Request::Ok);
    bench.tick(5022000);
    assert(bench.report().state == DriveState::IdleLocked);

    Rig rig(true);
    auto& drive = rig.drive;
    assert(drive.arm(10000) == Request::Ok);
    assert(drive.velocity(10000, 1, {-.03f, .03f}, 100000) == Request::Invalid);
    assert(drive.velocity(10000, 1, {0, .04f}, 200000) == Request::Ok);
    drive.tick(20000);
    assert(rig.io.applied[0] == 0 && rig.io.applied[1] > 0);
    assert(drive.report().wheel[1].ramped <= .0026f);
    assert(drive.velocity(20000, 1, {0, .06f}, 500000) == Request::Stale);
    for (uint32_t now = 30000; now <= 210000; now += 10000) drive.tick(now);
    assert(drive.report().fault == Fault::LeaseExpired && !rig.io.applied[1]);
    assert(drive.velocity(210000, 2, {.03f, .03f}, 100000) == Request::Locked);
    assert(drive.clearFault() && drive.report().state == DriveState::IdleLocked);
    assert(drive.arm(210000) == Request::Ok);
    assert(drive.velocity(210000, 2, {0, .1f}, 3000000) == Request::Ok);
    for (uint32_t now = 220000; now <= 2800000; now += 10000) drive.tick(now);
    assert(drive.report().fault == Fault::RightStall && !rig.io.applied[1]);
    drive.stop();
    assert(drive.report().fault == Fault::RightStall);
    assert(drive.clearFault());
    assert(drive.arm(2800000) == Request::Ok);
    assert(drive.velocity(2800000, 3, {0, 0}, 200000) == Request::Ok);
    drive.tick(2810000);
    assert(!rig.io.applied[0] && !rig.io.applied[1] && drive.report().fault == Fault::None);
    drive.tick(2900000);
    assert(drive.report().fault == Fault::ControlLate);
    drive.begin(false, 2900000);
    assert(drive.report().fault == Fault::BootUnsafe && !drive.clearFault());

    Rig turning(true);
    assert(turning.drive.arm(10000) == Request::Ok);
    assert(turning.drive.body(10000, 1, .04f, .04f / .065f, 3000000) == Request::Ok);
    turning.drive.tick(20000);
    assert(turning.io.applied[0] == 0 && turning.io.applied[1] > 0);
    for (uint32_t now = 30000; now <= 2200000; now += 10000) {
        if (now % 120000 == 0) {
            ++turning.r.total;
            turning.r.edge = {now, turning.r.total == 1 ? 0U : 120000U,
                              static_cast<uint32_t>(turning.r.total), true};
        }
        turning.drive.tick(now);
        assert(turning.drive.report().fault == Fault::None);
        assert(turning.io.applied[0] == 0);
    }
    turning.r.total = -1;
    turning.drive.tick(2210000);
    assert(turning.drive.report().fault == Fault::EncoderIo && turning.io.applied[1] == 0);
}

void benchProfileRunsStartupAndHold() {
    Rig rig(benchDriveConfig);
    pbl6::bench::DriveConsole console(rig.drive, rig.config, emit);
    send(console, "MOTOR_PROFILE LEFT FWD\n", 10000);
    assert(last == "ERR NOT_ARMED");
    send(console, "ARM LIFTED\nMOTOR_PROFILE LEFT FWD\n", 10000);
    assert(last == "OK");
    console.tick(20000);
    assert(rig.io.applied[0] == 120 && rig.io.applied[1] == 0);
    assert(!rig.drive.calibrated());
    for (uint32_t now = 30000; now <= 200000; now += 10000) console.tick(now);
    assert(rig.io.applied[0] == 120);
    console.tick(210000);
    assert(rig.io.applied[0] == 100 && rig.io.applied[1] == 0);
    send(console, "STOP\n", 215000);
    assert(rig.drive.report().state == DriveState::Stopped && !rig.io.applied[0]);
    send(console, "ARM LIFTED\nMOTOR_PROFILE RIGHT REV\n", 220000);
    assert(last == "OK");
    console.tick(230000);
    assert(rig.io.applied[0] == 0 && rig.io.applied[1] == 120 && rig.io.levels[board::rightMotor.in2]);
    for (uint32_t now = 240000; now <= 1020000; now += 10000) console.tick(now);
    assert(rig.drive.report().state == DriveState::Stopped && !rig.io.applied[1]);
    send(console, "ARM LIFTED\nMOTOR_TEST LEFT FWD 42 300\n", 1020000);
    console.tick(1030000);
    assert(rig.io.applied[0] == 42 && rig.io.applied[1] == 0);
}

void benchFrequencyComparisonUsesSameDutyAndLease() {
    Rig rig(benchDriveConfig);
    pbl6::bench::DriveConsole console(rig.drive, rig.config, emit);
    send(console, "MOTOR_AB LEFT FWD 20000\n", 10000);
    assert(last == "ERR NOT_ARMED");
    send(console, "ARM LIFTED\nMOTOR_AB LEFT FWD 10000\n", 10000);
    assert(last == "ERR ARGUMENT" && !rig.drive.report().permit);
    send(console, "MOTOR_AB LEFT FWD 5000\n", 10000);
    console.tick(20000);
    assert(rig.io.hz == 5000 && rig.io.applied[0] == 120 && rig.io.applied[1] == 0);
    for (uint32_t now = 30000; now <= 1010000; now += 10000) console.tick(now);
    assert(rig.drive.report().state == DriveState::Stopped && rig.io.applied[0] == 0);
    assert(abRecord == "P4_AB 10000,LEFT,FWD,5000,120,0,1000000,COMPLETE");

    send(console, "ARM LIFTED\nMOTOR_AB LEFT FWD 20000\n", 1020000);
    console.tick(1030000);
    assert(rig.io.hz == 20000 && rig.io.applied[0] == 120 && rig.io.applied[1] == 0);
    send(console, "!\n", 1035000);
    assert(rig.drive.report().state == DriveState::Stopped && rig.io.applied[0] == 0);
    assert(abRecord == "P4_AB 1020000,LEFT,FWD,20000,120,0,15000,STOPPED");
    send(console, "ARM LIFTED\nMOTOR_TEST LEFT FWD 120 300\n", 1040000);
    console.tick(1050000);
    assert(rig.io.hz == 5000 && rig.io.applied[0] == 120 && rig.io.applied[1] == 0);
}

void benchDutyComparisonScopesHigherCapToOneRun() {
    Rig rig(benchDriveConfig);
    pbl6::bench::DriveConsole console(rig.drive, rig.config, emit);
    send(console, "MOTOR_DUTY_AB LEFT FWD 200\n", 10000);
    assert(last == "ERR NOT_ARMED");
    send(console, "ARM LIFTED\nMOTOR_DUTY_AB LEFT FWD 180\n", 10000);
    assert(last == "ERR ARGUMENT" && !rig.drive.report().permit);
    send(console, "MOTOR_TEST LEFT FWD 200 300\n", 10000);
    assert(last == "ERR COMMAND_OR_ARGUMENT see HELP");
    send(console, "MOTOR_DUTY_AB LEFT FWD 120\n", 10000);
    console.tick(20000);
    assert(rig.io.hz == 20000 && rig.io.applied[0] == 120 && rig.io.applied[1] == 0);
    for (uint32_t now = 30000; now <= 1010000; now += 10000) console.tick(now);
    assert(abRecord == "P4_AB 10000,LEFT,FWD,20000,120,0,1000000,COMPLETE");

    send(console, "ARM LIFTED\nMOTOR_DUTY_AB LEFT FWD 200\n", 1020000);
    console.tick(1030000);
    assert(rig.io.hz == 20000 && rig.io.applied[0] == 200 && rig.io.applied[1] == 0);
    for (uint32_t now = 1040000; now <= 2020000; now += 10000) console.tick(now);
    assert(rig.drive.report().state == DriveState::Stopped && rig.io.applied[0] == 0);
    assert(abRecord == "P4_AB 1020000,LEFT,FWD,20000,200,0,1000000,COMPLETE");
    send(console, "ARM LIFTED\nMOTOR_DUTY_AB RIGHT FWD 200\n", 2030000);
    console.tick(2040000);
    assert(rig.io.applied[0] == 0 && rig.io.applied[1] == 200);
    send(console, "!\n", 2045000);
    assert(rig.drive.report().state == DriveState::Stopped && rig.io.applied[1] == 0);
    assert(abRecord == "P4_AB 2030000,RIGHT,FWD,20000,200,0,15000,STOPPED");
    send(console, "ARM LIFTED\nMOTOR_TEST LEFT FWD 120 300\n", 2050000);
    console.tick(2060000);
    assert(rig.io.hz == 5000 && rig.io.applied[0] == 120 && rig.io.applied[1] == 0);
}

std::vector<std::string> frames;
void recordFrame(std::string_view frame) {
    assert(serial_v1::validate(frame.data(), frame.size()));
    frames.emplace_back(frame);
}

void wire(link::MotionLink& link, unsigned seq, std::string_view name, std::string_view data,
          uint32_t now, std::string_view session = "0123456789abcdef") {
    std::string line = "V1|" + std::string(session) + "|" + std::to_string(seq) + "|CMD|" +
                       std::string(name) + "|" + std::string(data);
    char tail[7];
    std::snprintf(tail, sizeof(tail), "|%04X\n", unsigned(serial_v1::crc16(line.data(), line.size())));
    line += tail;
    for (const char ch : line) link.feed(ch, now);
}

bool sent(std::string_view text) {
    for (const auto& frame : frames) if (frame.find(text) != frame.npos) return true;
    return false;
}

void serialPhase5() {
    constexpr auto arm = "confirm=LIFTED,boot_id=00001234,arm_token=1";
    constexpr auto speed = "left_mm_s=0,right_mm_s=60,lease_ms=200,valid=1";
    {
        Rig rig(true);
        link::MotionLink safe(rig.drive, recordFrame, false, 0x1234);
        safe.connect();
        frames.clear();
        wire(safe, 1, "HELLO", "", 10000);
        wire(safe, 2, "ARM", arm, 20000);
        assert(sent("|ERR|ARM|command_id=2,code=SAFE_MODE|") && !rig.drive.report().permit);
        wire(safe, 3, "STATUS_REQUEST", "", 30000);
        assert(sent("|EVENT|TELEMETRY|") && sent("|EVENT|ENCODER_STATUS|"));
    }
    {
        Rig rig(false);
        link::MotionLink uncalibrated(rig.drive, recordFrame, true, 0x1234);
        uncalibrated.connect();
        frames.clear();
        wire(uncalibrated, 1, "HELLO", "", 10000);
        wire(uncalibrated, 2, "ARM", arm, 20000);
        assert(sent("|ERR|ARM|command_id=2,code=CALIBRATION_PENDING|") && !rig.drive.report().permit);
    }
    Rig rig(true);
    link::MotionLink bench(rig.drive, recordFrame, true, 0x1234);
    bench.connect();
    frames.clear();
    wire(bench, 1, "HELLO", "", 10000);
    wire(bench, 2, "ARM", arm, 20000);
    assert(sent("|ACK|ARM|") && sent("|DONE|ARM|"));
    wire(bench, 3, "SET_WHEEL_SPEED", speed, 30000);
    bench.tick(40000);
    assert(rig.io.applied[0] == 0 && rig.io.applied[1] > 0);
    for (uint32_t now = 50000; now <= 160000; now += 10000) bench.tick(now);
    wire(bench, 3, "SET_WHEEL_SPEED", speed, 160000);
    wire(bench, 3, "SET_WHEEL_SPEED", "left_mm_s=121,right_mm_s=60,lease_ms=200,valid=1", 160000);
    assert(sent("|ERR|SET_WHEEL_SPEED|command_id=3,code=ID_CONFLICT|"));
    wire(bench, 4, "HEARTBEAT", "motion_permit=1", 160000);
    for (uint32_t now = 170000; now <= 230000; now += 10000) bench.tick(now);
    assert(rig.drive.report().fault == Fault::LeaseExpired && rig.io.applied[1] == 0);
    assert(sent("|EVENT|FAULT|reason=LEASE_EXPIRED|"));
    bench.disconnect();
    bench.connect();
    constexpr auto newSession = "1111222233334444";
    wire(bench, 1, "HELLO", "", 240000, newSession);
    wire(bench, 2, "ARM", arm, 250000, newSession);
    assert(sent("|ERR|ARM|command_id=2,code=INVALID|"));
    wire(bench, 3, "CLEAR_FAULT", "", 260000, newSession);
    wire(bench, 4, "ARM", "confirm=LIFTED,boot_id=00001234,arm_token=2", 270000, newSession);
    wire(bench, 5, "SET_WHEEL_SPEED", speed, 280000, newSession);
    bench.tick(290000);
    assert(rig.io.applied[1] > 0);
    wire(bench, 6, "STOP", "", 291000, newSession);
    assert(rig.io.applied[1] == 0);
    wire(bench, 7, "SET_WHEEL_SPEED", speed, 292000, newSession);
    assert(sent("|ERR|SET_WHEEL_SPEED|command_id=7,code=NOT_ARMED|"));
}

void serialPwmLifted() {
    constexpr auto arm = "confirm=LIFTED,boot_id=00001234,arm_token=1";
    constexpr auto pwm = "left_pwm=200,right_pwm=0,lease_ms=200";
    constexpr auto heartbeat = "motion_permit=1";
    Rig rig(drive::liftedDriveConfig);
    link::MotionLink serial(rig.drive, recordFrame, false, 0x1234, true);
    serial.connect();
    frames.clear();
    wire(serial, 1, "HELLO", "", 10000);
    assert(sent("bench=0,cal=0,ol=2,pwm_max=200|"));
    wire(serial, 2, "SET_WHEEL_PWM", pwm, 20000);
    assert(sent("command_id=2,code=NOT_ARMED"));
    wire(serial, 3, "ARM_PWM", arm, 30000);
    assert(serial.armed() && !rig.drive.calibrated() && !rig.drive.report().permit);
    wire(serial, 4, "SET_WHEEL_PWM", "left_pwm=201,right_pwm=0,lease_ms=200", 40000);
    assert(sent("command_id=4,code=INVALID"));
    wire(serial, 5, "SET_WHEEL_SPEED", "left_mm_s=40,right_mm_s=0,lease_ms=200,valid=1", 50000);
    assert(sent("command_id=5,code=WRONG_MODE"));
    wire(serial, 6, "SET_WHEEL_PWM", pwm, 60000);
    for (uint32_t now = 70000; now <= 250000; now += 10000) {
        serial.tick(now);
        if (now == 160000) wire(serial, 7, "HEARTBEAT", heartbeat, now);
        if (now == 200000) wire(serial, 6, "SET_WHEEL_PWM", pwm, now);
    }
    assert(rig.drive.report().permit && rig.drive.report().wheel[0].pwm == 200 &&
           rig.drive.report().wheel[1].pwm == 0);
    serial.tick(260000);
    assert(!serial.armed() && !rig.drive.report().permit && sent("reason=LEASE_EXPIRED"));
    wire(serial, 8, "CLEAR_FAULT", "", 270000);
    wire(serial, 9, "ARM_PWM", arm, 280000);
    unsigned seq = 10;
    for (uint32_t now = 290000; now <= 2820000 && serial.armed(); now += 10000) {
        serial.tick(now);
        if (now % 100000 == 90000) {
            wire(serial, seq++, "HEARTBEAT", heartbeat, now);
            wire(serial, seq++, "SET_WHEEL_PWM", pwm, now);
        }
    }
    assert(!serial.armed() && !rig.drive.report().permit && sent("reason=LEFT_STALL"));

    wire(serial, seq++, "CLEAR_FAULT", "", 2830000);
    wire(serial, seq++, "ARM_PWM", arm, 2840000);
    wire(serial, seq++, "SET_WHEEL_PWM", pwm, 2850000);
    serial.tick(2860000);
    assert(rig.drive.report().permit);
    static bool emergency = false;
    serial.onEmergency([] { emergency = true; });
    wire(serial, seq++, "E_STOP", "", 2870000);
    assert(emergency);
    assert(!serial.armed() && !rig.drive.report().permit && sent("reason=E_STOP"));
    wire(serial, seq++, "CLEAR_FAULT", "", 2880000);
    wire(serial, seq++, "ARM_PWM", arm, 2890000);
    for (uint32_t now = 2900000; now <= 3240000; now += 10000) {
        serial.tick(now);
        if (now % 100000 == 0) wire(serial, seq++, "SET_WHEEL_PWM", pwm, now);
    }
    assert(!serial.armed() && !rig.drive.report().permit && sent("reason=HEARTBEAT_LOST"));
    wire(serial, seq++, "CLEAR_FAULT", "", 3250000);
    wire(serial, seq++, "ARM_PWM", arm, 3260000);
    wire(serial, seq++, "SET_WHEEL_PWM", pwm, 3270000);
    serial.tick(3280000);
    assert(rig.drive.report().permit);
    serial.disconnect();
    assert(!serial.armed() && !rig.drive.report().permit);

    link::MotionLink phase5(rig.drive, recordFrame, true, 0x1234);
    phase5.connect();
    wire(phase5, 1, "HELLO", "", 3290000);
    wire(phase5, 2, "ARM_PWM", arm, 3300000);
    assert(sent("|ERR|ARM_PWM|command_id=2,code=SAFE_MODE|"));
}

void usbPresenceKeepsOnlyLockedSessionsAcrossBriefGaps() {
    link::UsbPresence presence;
    using Transition = link::UsbTransition;
    assert(presence.update(0, false, false) == Transition::None);
    assert(presence.update(10, true, false) == Transition::Connected);
    assert(presence.update(20, false, false) == Transition::None);
    assert(presence.update(400020, false, false) == Transition::None && presence.connected());
    assert(presence.update(450020, true, false) == Transition::Recovered);
    assert(presence.update(450030, false, true) == Transition::Disconnected && !presence.connected());

    assert(presence.update(UINT32_MAX - 10, true, false) == Transition::Connected);
    assert(presence.update(UINT32_MAX - 9, false, false) == Transition::None);
    assert(presence.update(link::UsbPresence::lockedGraceUs - 11, false, false) == Transition::None);
    assert(presence.update(link::UsbPresence::lockedGraceUs - 10, false, false) == Transition::Disconnected);

    Rig rig(false);
    link::MotionLink serial(rig.drive, recordFrame, true, 0x1234);
    assert(presence.update(10000, true, false) == Transition::Connected);
    serial.connect();
    wire(serial, 1, "HELLO", "", 10000);
    assert(presence.update(20000, false, serial.armed()) == Transition::None);
    assert(presence.update(30000, true, serial.armed()) == Transition::Recovered);
    frames.clear();
    wire(serial, 2, "STATUS_REQUEST", "", 30000);
    assert(sent("|DONE|STATUS_REQUEST|command_id=2|"));
    assert(!sent("code=SESSION") && !rig.drive.report().permit);
}

void liftedUsbPresenceRejectsContinuousLoss() {
    link::UsbPresence presence{link::liftedUsbGraceUs};
    using Transition = link::UsbTransition;
    const auto grace = link::liftedUsbGraceUs;
    assert(presence.update(0, true, false) == Transition::Connected);
    assert(presence.update(10000, false, true) == Transition::None);
    assert(presence.update(10000 + grace - 1, true, true) == Transition::Recovered);
    assert(presence.update(50000, false, true) == Transition::None);
    assert(presence.update(50000 + grace - 1, false, true) == Transition::None);
    assert(presence.update(50000 + grace, false, true) == Transition::Disconnected);
    assert(!presence.connected());
    assert(presence.update(UINT32_MAX - 10, true, false) == Transition::Connected);
    assert(presence.update(UINT32_MAX - 9, false, true) == Transition::None);
    assert(presence.update(grace - 10, true, true) == Transition::Disconnected);
}

void serialPwmFieldRequiresFieldConfirmationAndStopsAtLimit() {
    Rig rig(drive::fieldDriveConfig);
    link::MotionLink serial(rig.drive, recordFrame, false, 0x1234, true, true);
    serial.connect();
    frames.clear();
    wire(serial, 1, "HELLO", "", 10000);
    assert(sent("ol=5,pwm_max=255,field=1,manual_pwm=1|"));
    wire(serial, 2, "ARM_PWM", "confirm=LIFTED,boot_id=00001234,arm_token=1", 20000);
    assert(sent("command_id=2,code=INVALID") && !serial.armed());
    constexpr uint32_t armAt = 30000;
    wire(serial, 3, "ARM_PWM", "confirm=FIELD,boot_id=00001234,arm_token=1", armAt);
    assert(serial.armed() && !rig.drive.report().permit);
    unsigned seq = 4;
    for (uint32_t now = armAt + 10000; now < armAt + link::fieldRunLimitUs; now += 10000) {
        if ((now - armAt) % 30000 == 0) {
            ++rig.l.total;
            ++rig.r.total;
        }
        serial.tick(now);
        if ((now - armAt) % 100000 == 10000) {
            wire(serial, seq++, "HEARTBEAT", "motion_permit=1", now);
            wire(serial, seq++, "SET_WHEEL_PWM", "left_pwm=150,right_pwm=255,lease_ms=200", now);
        }
    }
    assert(rig.drive.report().permit && rig.drive.report().wheel[0].pwm == 150 &&
           rig.drive.report().wheel[1].pwm == 255);
    serial.tick(armAt + link::fieldRunLimitUs);
    assert(!serial.armed() && !rig.drive.report().permit && sent("reason=FIELD_LIMIT"));
    wire(serial, seq++, "SET_WHEEL_PWM", "left_pwm=190,right_pwm=190,lease_ms=200",
         armAt + link::fieldRunLimitUs + 10000);
    assert(!rig.drive.report().permit);
}

void serialExperimentalFieldHasSeparateCapabilityAndLimits() {
    static_assert(drive::fieldDriveConfig.armWindowUs == 5000000);
    static_assert(drive::experimentalDriveConfig.armWindowUs == 10000000);
    Rig rig(drive::experimentalDriveConfig);
    link::MotionLink serial(rig.drive, recordFrame, false, 0x1234, true, true, true);
    serial.connect();
    frames.clear();
    wire(serial, 1, "HELLO", "", 10000);
    assert(sent("ol=6,pwm_max=255,field=1,manual_pwm=1|"));
    constexpr uint32_t armAt = 30000;
    wire(serial, 2, "ARM_PWM", "confirm=FIELD,boot_id=00001234,arm_token=1", armAt);
    unsigned seq = 3;
    for (uint32_t now = armAt+10000; now < armAt+link::experimentalFieldRunLimitUs; now += 10000) {
        if ((now-armAt)%30000 == 0) { ++rig.l.total; ++rig.r.total; }
        serial.tick(now);
        if ((now-armAt)%100000 == 10000) {
            wire(serial, seq++, "HEARTBEAT", "motion_permit=1", now);
            wire(serial, seq++, "SET_WHEEL_PWM", "left_pwm=120,right_pwm=200,lease_ms=200", now);
        }
    }
    assert(serial.armed() && rig.drive.report().permit);
    serial.tick(armAt+link::experimentalFieldRunLimitUs);
    assert(!serial.armed() && !rig.drive.report().permit && sent("reason=FIELD_LIMIT"));
}

void serialFieldPivotIsBoundedAndCannotRestart() {
    Rig rig(drive::fieldDriveConfig);
    link::MotionLink serial(rig.drive, recordFrame, false, 0x1234, true, true);
    serial.connect();
    wire(serial, 1, "HELLO", "", 10000);
    wire(serial, 2, "ARM_PWM", "confirm=FIELD,boot_id=00001234,arm_token=1", 20000);
    wire(serial, 3, "SET_WHEEL_PWM", "left_pwm=150,right_pwm=190,lease_ms=200", 30000);
    serial.tick(40000);
    wire(serial, 4, "SET_WHEEL_PWM", "left_pwm=-180,right_pwm=180,lease_ms=90", 50000);
    serial.tick(60000);
    assert(rig.drive.report().wheel[0].pwm == 0);
    serial.tick(80000);
    assert(rig.drive.report().wheel[0].pwm == -180 && rig.drive.report().wheel[1].pwm == 180);
    wire(serial, 5, "SET_WHEEL_PWM", "left_pwm=-180,right_pwm=-180,lease_ms=90", 90000);
    assert(sent("command_id=5,code=INVALID") || sent("command_id=5,code=DRIVE_REJECTED"));
    wire(serial, 6, "SET_WHEEL_PWM", "left_pwm=130,right_pwm=180,lease_ms=100", 100000);
    serial.tick(110000);
    wire(serial, 7, "SET_WHEEL_PWM", "left_pwm=-180,right_pwm=180,lease_ms=90", 120000);
    assert(sent("command_id=7,code=DRIVE_REJECTED"));
    wire(serial, 8, "STOP", "", 130000);
    assert(!serial.armed() && !rig.drive.report().permit);
}

void serialMissionMaintainsLeaseBeyondExperimentalLimit() {
    Rig rig(drive::experimentalDriveConfig);
    link::MotionLink serial(rig.drive, recordFrame, false, 0x1234, true, true, true, true);
    serial.connect();
    frames.clear();
    wire(serial, 1, "HELLO", "", 10000);
    assert(sent("ol=7,pwm_max=255,field=1,manual_pwm=1,turn_rev=240|"));
    constexpr uint32_t armAt = 30000;
    wire(serial, 2, "ARM_PWM", "confirm=FIELD,boot_id=00001234,arm_token=1", armAt);
    unsigned seq = 3;
    uint32_t now = armAt+10000;
    for (; now < armAt+61000000; now += 10000) {
        if ((now-armAt)%30000 == 0) { ++rig.l.total; ++rig.r.total; }
        serial.tick(now);
        if ((now-armAt)%100000 == 10000) {
            wire(serial, seq++, "HEARTBEAT", "motion_permit=1", now);
            wire(serial, seq++, "SET_WHEEL_PWM", "left_pwm=120,right_pwm=200,lease_ms=200", now);
        }
    }
    assert(serial.armed() && rig.drive.report().permit);
    for (uint32_t end=now+400000; now<end; now+=10000) serial.tick(now);
    assert(!serial.armed() && !rig.drive.report().permit);
}

void serialHalfTurnIsBoundedAndTimed() {
    Rig rig(drive::experimentalDriveConfig);
    // Largest ids and token: the HELLO reply must still fit one frame.
    link::MotionLink serial(rig.drive, recordFrame, false, 0xFFFFFFFF, true, true, true, true);
    serial.connect();
    frames.clear();
    wire(serial, 4294960000U, "HELLO", "", 10000);
    assert(sent("|DONE|HELLO|") && sent("manual_pwm=1,turn_rev=240|"));

    Rig turnRig(drive::experimentalDriveConfig);
    link::MotionLink turn(turnRig.drive, recordFrame, false, 0x1234, true, true, true, true);
    turn.connect();
    wire(turn, 1, "HELLO", "", 10000);
    wire(turn, 2, "ARM_PWM", "confirm=FIELD,boot_id=00001234,arm_token=1", 20000);
    frames.clear();
    wire(turn, 3, "SET_MANUAL_PWM", "left_pwm=-241,right_pwm=230,lease_ms=280", 30000);
    assert(sent("command_id=3,code=INVALID"));
    wire(turn, 4, "SET_MANUAL_PWM", "left_pwm=-230,right_pwm=-230,lease_ms=150", 40000);
    assert(sent("command_id=4,code=INVALID"));
    wire(turn, 5, "SET_MANUAL_PWM", "left_pwm=-230,right_pwm=0,lease_ms=150", 50000);
    assert(sent("command_id=5,code=INVALID"));
    wire(turn, 6, "SET_MANUAL_PWM", "left_pwm=200,right_pwm=200,lease_ms=280", 60000);
    assert(sent("command_id=6,code=INVALID"));
    unsigned seq = 7;
    bool rejected = false;
    uint32_t now = 70000, rejectedAt = 0;
    for (; now < 18000000 && !rejected; now += 10000) {
        if (now % 50000 == 0) { ++turnRig.l.total; ++turnRig.r.total; }
        turn.tick(now);
        if (now % 100000 != 0) continue;
        frames.clear();
        wire(turn, seq++, "HEARTBEAT", "motion_permit=1", now);
        wire(turn, seq++, "SET_MANUAL_PWM", "left_pwm=-230,right_pwm=230,lease_ms=280", now);
        if (now == 200000) assert(sent("|DONE|SET_MANUAL_PWM|"));
        if (now == 300000) assert(turnRig.drive.report().wheel[0].pwm == -230 && turnRig.drive.report().wheel[1].pwm == 230);
        rejected = sent("code=DRIVE_REJECTED");
        rejectedAt = now;
    }
    assert(rejected && rejectedAt >= 14500000 && rejectedAt <= 15200000);
    // Without a newer accepted command the lease stops both wheels.
    for (const uint32_t end = now + 400000; now < end; now += 10000) turn.tick(now);
    assert(!turn.armed() && !turnRig.drive.report().permit && turnRig.drive.report().wheel[0].pwm == 0);

    // A burst turn rests between commands without a new ARM.
    Rig restRig(drive::experimentalDriveConfig);
    link::MotionLink rest(restRig.drive, recordFrame, false, 0x1234, true, true, true, true);
    rest.connect();
    wire(rest, 1, "HELLO", "", 10000);
    wire(rest, 2, "ARM_PWM", "confirm=FIELD,boot_id=00001234,arm_token=1", 20000);
    seq = 3;
    for (now = 30000; now < 6000000; now += 10000) {
        const bool powered = (now / 500000) % 2;
        if (powered && now % 50000 == 0) { ++restRig.l.total; ++restRig.r.total; }
        rest.tick(now);
        if (now % 50000 != 0) continue;
        frames.clear();
        if (now % 100000 == 0) wire(rest, seq++, "HEARTBEAT", "motion_permit=1", now);
        else {
            wire(rest, seq++, "SET_MANUAL_PWM", powered ? "left_pwm=205,right_pwm=-205,lease_ms=280" :
                 "left_pwm=0,right_pwm=0,lease_ms=200", now);
            assert(sent("|DONE|SET_MANUAL_PWM|"));
            if (!powered) assert(!restRig.drive.report().permit);
        }
    }
    assert(rest.armed());

    // Losing the Pi in the middle of a turn also stops it.
    Rig lostRig(drive::experimentalDriveConfig);
    link::MotionLink lost(lostRig.drive, recordFrame, false, 0x1234, true, true, true, true);
    lost.connect();
    wire(lost, 1, "HELLO", "", 10000);
    wire(lost, 2, "ARM_PWM", "confirm=FIELD,boot_id=00001234,arm_token=1", 20000);
    wire(lost, 3, "SET_MANUAL_PWM", "left_pwm=-240,right_pwm=240,lease_ms=280", 30000);
    for (now = 40000; now < 400000; now += 10000) lost.tick(now);
    assert(!lost.armed() && !lostRig.drive.report().permit);
}

void serialManualPwmIsCapabilityGatedBoundedAndReleasable() {
    auto config = drive::fieldDriveConfig;
    config.allowManualPwm = true;
    Rig rig(config);
    link::MotionLink serial(rig.drive, recordFrame, false, 0x1234, true, true);
    serial.connect();
    frames.clear();
    wire(serial, 1, "HELLO", "", 10000);
    assert(sent("ol=5,pwm_max=255,field=1,manual_pwm=1|"));
    wire(serial, 2, "ARM_PWM", "confirm=FIELD,boot_id=00001234,arm_token=1", 20000);
    assert(serial.armed());
    wire(serial, 3, "SET_MANUAL_PWM", "left_pwm=-180,right_pwm=220,lease_ms=150", 30000);
    assert(sent("|ACK|SET_MANUAL_PWM|") && sent("|DONE|SET_MANUAL_PWM|"));
    serial.tick(40000);
    rig.l.total += 3; rig.r.total += 7;
    serial.tick(50000);
    assert(rig.drive.report().permit);
    assert(rig.drive.report().wheel[0].pwm == -180 && rig.drive.report().wheel[1].pwm == 220);
    assert(rig.io.levels[board::leftMotor.in1] && !rig.io.levels[board::leftMotor.in2]);
    assert(!rig.io.levels[board::rightMotor.in1] && rig.io.levels[board::rightMotor.in2]);
    assert(rig.drive.report().wheel[0].speed.count == 7 && rig.drive.report().wheel[1].speed.count == 3);
    wire(serial, 4, "SET_MANUAL_PWM", "left_pwm=-181,right_pwm=220,lease_ms=150", 60000);
    assert(sent("command_id=4,code=INVALID"));
    wire(serial, 5, "SET_MANUAL_PWM", "left_pwm=0,right_pwm=0,lease_ms=150", 70000);
    assert(serial.armed() && !rig.drive.report().permit);
    wire(serial, 6, "SET_MANUAL_PWM", "left_pwm=170,right_pwm=170,lease_ms=150", 80000);
    assert(sent("|DONE|SET_MANUAL_PWM|"));
    wire(serial, 7, "SET_WHEEL_PWM", "left_pwm=190,right_pwm=190,lease_ms=150", 90000);
    assert(sent("command_id=7,code=WRONG_MODE"));
    unsigned seq = 8;
    for (uint32_t now = 100000; now <= 12000000; now += 10000) {
        if (now % 30000 == 0) { ++rig.l.total; ++rig.r.total; }
        serial.tick(now);
        if (now % 100000 == 0) {
            wire(serial, seq++, "HEARTBEAT", "motion_permit=1", now);
            wire(serial, seq++, "SET_MANUAL_PWM", "left_pwm=170,right_pwm=170,lease_ms=150", now);
        }
    }
    assert(serial.armed() && rig.drive.report().wheel[0].pwm == 170);
    wire(serial, seq++, "SET_MANUAL_PWM", "left_pwm=0,right_pwm=0,lease_ms=150", 12010000);
    assert(serial.armed() && !rig.drive.report().permit);
    wire(serial, seq++, "STOP", "", 12020000);
    assert(!serial.armed() && !rig.drive.report().permit);

    auto disabled = drive::fieldDriveConfig;
    disabled.allowManualPwm = false;
    Rig lockedRig(disabled);
    link::MotionLink locked(lockedRig.drive, recordFrame, false, 0x1234, true, true);
    locked.connect();
    frames.clear();
    wire(locked, 1, "HELLO", "", 10000);
    assert(sent("ol=5,pwm_max=255,field=1|"));
    assert(!sent("manual_pwm=1"));
    wire(locked, 2, "ARM_PWM", "confirm=FIELD,boot_id=00001234,arm_token=1", 20000);
    wire(locked, 3, "SET_MANUAL_PWM", "left_pwm=-100,right_pwm=100,lease_ms=100", 30000);
    assert(sent("command_id=3,code=SAFE_MODE"));
}

void activeRecoverySequenceAndSafety() {
    for (const int direction : {-1, 1}) {
        Rig rig(drive::fieldDriveConfig);
        assert(rig.drive.arm(20000) == Request::Ok);
        assert(rig.drive.autonomousPwm(30000, {190, 190}, 200000) == Request::Ok);
        ++rig.l.total; ++rig.r.total;
        rig.drive.tick(40000);
        ++rig.l.total; ++rig.r.total;
        RecoveryController recovery(rig.drive);
        assert(recovery.start(50000, 7, direction, 100, 0));
        assert(rig.drive.autonomousPwm(50000, {190, 190}, 200000) == Request::Busy);
        unsigned frame = 100;
        bool reverseSeen = false, forwardSeen = false;
        for (uint32_t now = 60000; now < 4000000 && recovery.active(); now += 10000) {
            if (now % 40000 == 0) {
                if (rig.drive.report().wheel[0].pwm) ++rig.r.total;
                if (rig.drive.report().wheel[1].pwm) ++rig.l.total;
            }
            rig.drive.tick(now);
            if (now % 30000 == 0) {
                const auto state = recovery.state();
                const unsigned vision = state == RecoveryState::Verify || state == RecoveryState::Forward ||
                                        state == RecoveryState::Reverse ? 1 :
                                        state == RecoveryState::Align ? 2 : 0;
                assert(recovery.update(now, 7, ++frame, 0, vision, direction));
            }
            recovery.tick(now);
            const auto left = rig.drive.report().wheel[0].pwm, right = rig.drive.report().wheel[1].pwm;
            for (int duty : {left, right}) assert(!duty || (duty >= 180 && duty <= 255) || duty == -200);
            if (left < 0 || right < 0) {
                assert(left < 0 && right < 0);
                reverseSeen = true;
            }
            if (left > 0 && right > 0) {
                assert(direction > 0 ? left == 180 && right == 240 : left == 240 && right == 180);
                forwardSeen = true;
            }
        }
        assert(recovery.state() == RecoveryState::Complete && reverseSeen && forwardSeen);
        assert(!rig.drive.recovering() && rig.drive.report().state == DriveState::Armed && !rig.drive.report().permit);
        assert(recovery.reversePulses() <= 30 && recovery.rotatePulses() == 0 && recovery.forwardPulses() <= 30);
        assert(recovery.reversePulses() == 4U && recovery.forwardPulses() == 5);
        assert(!recovery.start(4000000, 8, direction, frame + 1, 0));
    }
    // Two complete reverse/forward cycles with fresh but unaligned Vision.
    Rig cycleRig(drive::fieldDriveConfig);
    assert(cycleRig.drive.arm(20000) == Request::Ok);
    assert(cycleRig.drive.autonomousPwm(30000, {190, 190}, 200000) == Request::Ok);
    ++cycleRig.l.total; ++cycleRig.r.total;
    cycleRig.drive.tick(40000);
    ++cycleRig.l.total; ++cycleRig.r.total;
    RecoveryController cycle(cycleRig.drive);
    assert(cycle.start(50000, 8, 1, 100, 0));
    unsigned cycleFrame = 100;
    unsigned reverseCycles = 0, forwardCycles = 0;
    auto lastState = cycle.state();
    for (uint32_t now = 60000; now < 12000000 && cycle.active(); now += 10000) {
        if (now % 40000 == 0) {
            if (cycleRig.drive.report().wheel[0].pwm) ++cycleRig.l.total;
            if (cycleRig.drive.report().wheel[1].pwm) ++cycleRig.r.total;
        }
        cycleRig.drive.tick(now);
        if (now % 30000 == 0) {
            const auto state = cycle.state();
            const unsigned vision = cycle.attempts() >= 2 && state == RecoveryState::Align ? 2 :
                                    state == RecoveryState::Verify || state == RecoveryState::Forward ? 1 : 0;
            assert(cycle.update(now, 8, ++cycleFrame, 0, vision, 1));
        }
        cycle.tick(now);
        if (cycle.state() != lastState) {
            reverseCycles += cycle.state() == RecoveryState::Reverse;
            forwardCycles += cycle.state() == RecoveryState::Forward;
            lastState = cycle.state();
        }
    }
    assert(reverseCycles == 2 && forwardCycles == 2 && cycle.state() == RecoveryState::Complete);
    assert(cycle.reversePulses() <= 30 && cycle.forwardPulses() <= 30);
    for (const bool sendVision : {false, true}) {
        Rig rig(drive::fieldDriveConfig);
        assert(rig.drive.arm(20000) == Request::Ok);
        assert(rig.drive.autonomousPwm(30000, {190, 190}, 200000) == Request::Ok);
        ++rig.l.total; ++rig.r.total;
        rig.drive.tick(40000);
        ++rig.l.total; ++rig.r.total;
        RecoveryController recovery(rig.drive);
        assert(recovery.start(50000, 7, 1, 100, 0));
        unsigned frame = 100;
        for (uint32_t now = 60000; now < 2000000 && recovery.active(); now += 10000) {
            rig.drive.tick(now);
            if (sendVision && now % 30000 == 0) assert(recovery.update(now, 7, ++frame, 0, 0, 0));
            recovery.tick(now);
        }
        assert(!recovery.active() && !rig.drive.report().permit);
        assert(std::string(recovery.reason()) == (sendVision ? "ENCODER_STALL" : "VISION_TIMEOUT"));
    }
}

void serialActiveRecoveryRejectsTrackingAndStops() {
    Rig rig(drive::fieldDriveConfig);
    link::MotionLink serial(rig.drive, recordFrame, false, 0x1234, true, true);
    serial.connect();
    wire(serial, 1, "HELLO", "", 10000);
    wire(serial, 2, "ARM_PWM", "confirm=FIELD,boot_id=00001234,arm_token=1", 20000);
    wire(serial, 3, "SET_WHEEL_PWM", "left_pwm=190,right_pwm=190,lease_ms=200", 30000);
    ++rig.l.total; ++rig.r.total;
    serial.tick(40000);
    ++rig.l.total; ++rig.r.total;
    wire(serial, 4, "RECOVERY_REQUEST", "rid=7,dir=1,frame=100,age=0", 50000);
    assert(rig.drive.recovering() && sent("|DONE|RECOVERY_REQUEST|command_id=4"));
    wire(serial, 5, "SET_WHEEL_PWM", "left_pwm=190,right_pwm=190,lease_ms=200", 60000);
    assert(sent("code=RECOVERY_OWNS_DRIVE"));
    wire(serial, 6, "RECOVERY_VISION_UPDATE", "rid=7,frame=101,age=0,vis=0,steer=0", 70000);
    assert(sent("|DONE|RECOVERY_VISION_UPDATE|command_id=6"));
    wire(serial, 7, "RECOVERY_VISION_UPDATE", "rid=7,frame=101,age=0,vis=2,steer=0", 80000);
    assert(sent("command_id=7,code=RECOVERY_REJECTED"));
    wire(serial, 8, "E_STOP", "", 90000);
    assert(!serial.armed() && !rig.drive.recovering() && !rig.drive.report().permit);
}

void activeRecoveryStopCancelAndUsbDisconnect() {
    for (const std::string_view action : {"STOP", "RECOVERY_CANCEL", "USB"}) {
        Rig rig(drive::fieldDriveConfig);
        link::MotionLink serial(rig.drive, recordFrame, false, 0x1234, true, true);
        serial.connect();
        wire(serial, 1, "HELLO", "", 10000);
        wire(serial, 2, "ARM_PWM", "confirm=FIELD,boot_id=00001234,arm_token=1", 20000);
        wire(serial, 3, "SET_WHEEL_PWM", "left_pwm=190,right_pwm=190,lease_ms=200", 30000);
        ++rig.l.total; ++rig.r.total;
        serial.tick(40000);
        ++rig.l.total; ++rig.r.total;
        wire(serial, 4, "RECOVERY_REQUEST", "rid=1,dir=-1,frame=100,age=0", 50000);
        assert(rig.drive.recovering());
        if (action == "USB") serial.disconnect();
        else wire(serial, 5, action, action == "RECOVERY_CANCEL" ? "rid=1" : "", 60000);
        assert(!serial.armed() && !rig.drive.recovering() && !rig.drive.report().permit);
        assert(!rig.drive.report().wheel[0].pwm && !rig.drive.report().wheel[1].pwm);
    }
}
}

int main() {
    motor();
    encoderAndPi();
    stateMachine();
    benchProfileRunsStartupAndHold();
    benchFrequencyComparisonUsesSameDutyAndLease();
    benchDutyComparisonScopesHigherCapToOneRun();
    serialPhase5();
    usbPresenceKeepsOnlyLockedSessionsAcrossBriefGaps();
    liftedUsbPresenceRejectsContinuousLoss();
    serialPwmFieldRequiresFieldConfirmationAndStopsAtLimit();
    serialExperimentalFieldHasSeparateCapabilityAndLimits();
    serialMissionMaintainsLeaseBeyondExperimentalLimit();
    serialFieldPivotIsBoundedAndCannotRestart();
    serialManualPwmIsCapabilityGatedBoundedAndReleasable();
    serialHalfTurnIsBoundedAndTimed();
    activeRecoverySequenceAndSafety();
    serialActiveRecoveryRejectsTrackingAndStops();
    activeRecoveryStopCancelAndUsbDisconnect();
    serialPwmLifted();
    std::cout << "Phase 4 motor, encoder, PI, state machine and console assertions passed\n";
}
