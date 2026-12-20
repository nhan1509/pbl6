#include "bench/BenchConfig.h"
#include "bench/BenchConsole.h"
#include "config/HardwareProfile.h"
#include "navigation/LinePatternClassifier.h"
#include <cassert>
#include <cmath>
#include <iostream>
#include <limits>
#include <string>

using namespace pbl6;
using namespace pbl6::bench;

namespace {
class FakeIo final : public HardwareIo, public PwmHardware {
public:
    std::array<bool, 49> levels{}, pullups{}, asInput{};
    std::array<uint32_t, 4> duties{};
    unsigned attaches = 0;
    bool outputLow(int pin) override { levels.at(pin) = false; return true; }
    bool input(int pin, bool pullup = false) override {
        asInput.at(pin) = true;
        pullups.at(pin) = pullup;
        levels.at(pin) = pullup;
        return true;
    }
    bool read(int pin) const override { return levels.at(pin); }
    bool write(int pin, bool high) override { levels.at(pin) = high; return true; }
    bool start(const PwmRoute&, uint32_t) override { ++attaches; return true; }
    bool duty(const PwmRoute& route, uint32_t value) override { duties.at(route.channel) = value; return true; }
    void stop(const PwmRoute& route) override { duties.at(route.channel) = 0; }
};

class FakeCounter final : public PulseCounter {
public:
    int count = 0;
    bool ok = true;
    bool initialize(int, uint32_t) override { return ok; }
    bool read(int& value) const override { value = count; return ok; }
};

std::string reply;
void emit(std::string_view value) { reply = value; }

struct Fixture {
    FakeIo io;
    BenchPermit permit;
    PwmResources pwm{io, permit};
    MotorDriver driver{io, pwm};
    MotorCommandArbiter arbiter{driver, permit};
    MotorBench motor{arbiter, permit};
    FakeCounter left, right;
    EncoderDriver encoder{left, right};
    EncoderDiagnostics counts{encoder};
    LineSensor line{io};
    LimitSwitch zMin{io, board::limits[0]}, zMax{io, board::limits[1]};
    BenchConsole console{motor, counts, line, zMin, zMax, emit};

    Fixture() {
        motor.configure(true);
        assert(line.initialize() && zMin.initialize() && zMax.initialize());
        assert(encoder.initialize(0));
        console.begin(ConfigStatus::Uncalibrated);
    }

    void send(std::string_view command, uint32_t now) {
        console.tick(now);
        for (char ch : command) console.feed(ch, now);
    }
};

void testGeometryAndLine() {
    using namespace pbl6::profile;
    static_assert(WHEEL_DIAMETER_MM == 65 && WHEEL_RADIUS_MM == 32.5 && WHEEL_BASE_MM == 130);
    static_assert(LINE_SENSOR_OFFSET_MM == 100 && LINE_WIDTH_MM == 30 && Z_MECHANICAL_TRAVEL_MM == 200);
    static_assert(ENCODER_LEFT_PPR == 20 && ENCODER_RIGHT_PPR == 20);
    static_assert(PAN_PARK_DEG == 90 && TILT_PARK_DEG == 90 && SERVO_PWM_HZ == 50);
    static_assert(MARKER_BAR_LENGTH_MM == 80 && MARKER_BAR_WIDTH_MM == 30 && MARKER_BAR_GAP_MM == 35);
    static_assert(MARKER_LENGTHS_MM[0] == 30 && MARKER_LENGTHS_MM[1] == 95 && MARKER_LENGTHS_MM[2] == 160);
    static_assert(LINE_SENSOR_POSITIONS_MM[1] - LINE_SENSOR_POSITIONS_MM[0] == 30);
    static_assert(LINE_SENSOR_POSITIONS_MM[2] - LINE_SENSOR_POSITIONS_MM[1] == 15);
    static_assert(LINE_SENSOR_POSITIONS_MM[3] - LINE_SENSOR_POSITIONS_MM[2] == 30);
    assert(std::abs(WHEEL_CIRCUMFERENCE_MM - 204.2035) < 0.001);
    assert(std::abs(LEFT_MM_PER_PULSE - 10.2102) < 0.001 && LEFT_MM_PER_PULSE == RIGHT_MM_PER_PULSE);
    constexpr double r = TRACK_CURVE_RADIUS_MM, l = LINE_SENSOR_OFFSET_MM;
    assert(std::abs(r - std::sqrt(r * r - l * l) - 20.8712) < 0.001);
    using P = LinePattern;
    constexpr std::array expected{
        P::Lost, P::Track, P::Track, P::Track, P::Track, P::Discontinuous, P::Centered, P::Track,
        P::Track, P::Discontinuous, P::Discontinuous, P::Discontinuous, P::Track, P::Discontinuous,
        P::Track, P::MarkerCandidate,
    };
    for (uint8_t mask = 0; mask < 16; ++mask) {
        const auto high = classifyLine(mask, Polarity::High);
        const auto low = classifyLine(mask ^ 0xF, Polarity::Low);
        assert(high.normalized == mask && low.normalized == mask);
        assert(high.pattern == expected[mask] && low.pattern == expected[mask]);
        assert(high.hasOffset == (high.pattern == P::Track || high.pattern == P::Centered));
        assert(high.hasOffset == low.hasOffset && high.offsetMm == low.offsetMm);
    }
    assert(classifyLine(0b1100, Polarity::High).offsetMm == -22.5f);
    assert(classifyLine(0b0001, Polarity::High).offsetMm == 37.5f);
    assert(classifyLine(0b0111, Polarity::High).offsetMm == 12.5f);
    assert(classifyLine(0b1111, Polarity::Unset).pattern == P::PolarityUnset);
}

void testReadOnlyAndReset() {
    Fixture f;
    assert(f.motor.state() == MotorState::Locked && f.io.attaches == 0);
    assert(!f.permit.allows(Actuator::Drive));
    f.send("LIMIT_READ\n", 25);
    assert(f.io.pullups[41] && f.io.pullups[42] && reply.find("GPIO41)=HIGH/ACTIVE") != std::string::npos);
    f.io.levels[41] = false;
    f.send("LIMIT_READ\n", 35);
    assert(reply.find("GPIO41)=LOW/INACTIVE") != std::string::npos);
    f.io.levels[11] = f.io.levels[12] = true;
    f.send("LINE_READ\n", 50);
    assert(reply.find("normalized=NA") != std::string::npos);
    f.send("LINE_POLARITY HIGH\n", 60);
    assert(reply.find("normalized=0110") != std::string::npos && reply.find("CENTERED") != std::string::npos);
    f.send("LINE_MONITOR ON\n", 65);
    f.send("MOTOR_ARM LIFTED\n", 70);
    assert(reply == "ERR TURN_MONITOR_OFF");
    f.console.tick(250);
    assert(reply.find("raw=0110") != std::string::npos && f.io.attaches == 0);
    f.send("STOP\n", 260);

    f.left.count = 20;
    f.right.count = 40;
    f.send("ENCODER_RESET STILL\n", 275);
    assert(reply.find("NEEDS_DISARM") != std::string::npos);
    f.send("ENCODER_RESET STILL\n", 775);
    assert(f.counts.total().leftPulses == 20 && f.counts.sinceReset().leftPulses == 0);
    f.left.count += 20;
    f.send("ENCODER_READ\n", 810);
    assert(reply.find("nominal_left_mm=204.20") != std::string::npos);
    f.left.count = 0;
    f.send("ENCODER_READ\n", 811);
    assert(reply == "ENCODER status=UNAVAILABLE");
    f.right.ok = false;
    f.send("ENCODER_READ\n", 815);
    assert(reply == "ENCODER status=UNAVAILABLE");
    assert(f.io.attaches == 0);
}

void testMotionGuard() {
    Fixture f;
    f.send("MOTOR_TEST LEFT FWD 100 200\n", 0);
    assert(reply == "ERR NOT_ARMED" && f.io.attaches == 0);
    f.send("MOTOR_ARM\n", 1);
    assert(f.motor.state() == MotorState::Locked);
    f.send("MOTOR_ARM LIFTED\n", 2);
    assert(f.motor.state() == MotorState::Armed && !f.permit.allows(Actuator::Drive));
    f.send("MOTOR_TEST LEFT FWD 256 200\n", 3);
    assert(f.motor.state() == MotorState::Locked && f.io.attaches == 0);

    f.send("MOTOR_ARM LIFTED\n", 10);
    f.send("MOTOR_TEST LEFT FWD 100 200\n", 11);
    assert(f.io.duties[0] == 100 && f.io.duties[1] == 0 && f.io.levels[board::leftMotor.in1]);
    assert(f.permit.allows(Actuator::Drive) && !f.permit.allows(Actuator::Pan));
    assert(!f.permit.allows(Actuator::Tilt) && !f.permit.allows(Actuator::Z));
    f.send("MOTOR_TEST RIGHT FWD 100 100\n", 12);
    assert(f.motor.state() == MotorState::Running && f.io.duties[1] == 0);
    f.send("STOP\n", 13);
    assert(f.motor.state() == MotorState::Locked && f.io.duties[0] == 0);
    assert(!f.io.levels[board::leftMotor.in1]);
    f.send("MOTOR_TEST RIGHT REV 100 200\n", 14);
    assert(f.io.attaches == 1);

    uint32_t start = std::numeric_limits<uint32_t>::max() - 20;
    f.send("MOTOR_ARM LIFTED\n", start - 1);
    f.send("MOTOR_TEST RIGHT REV 100 100\n", start);
    assert(f.io.duties[0] == 0 && f.io.duties[1] == 100 && f.io.levels[board::rightMotor.in2]);
    f.console.tick(start + 99);
    assert(f.motor.state() == MotorState::Running);
    f.console.tick(start + 100);
    assert(f.motor.state() == MotorState::Locked && f.io.duties[1] == 0);
    assert(reply.find("TEST_TIMEOUT") != std::string::npos);

    f.send("MOTOR_ARM LIFTED\n", 300);
    f.console.tick(300 + armWindowMs);
    assert(f.motor.state() == MotorState::Locked && reply.find("ARM_TIMEOUT") != std::string::npos);
    f.send("MOTOR_ARM LIFTED\nMOTOR_DISARM\n", 6000);
    assert(f.motor.state() == MotorState::Locked);
    f.send("MOTOR_ARM LIFTED\nMOTOR_TEST LEFT FWD 100 500\n", 6010);
    assert(f.motor.state() == MotorState::Running);
    f.send(std::string(120, 'x') + "!", 6011);
    assert(f.motor.state() == MotorState::Locked && f.io.duties[0] == 0);
    f.send("\nMOTOR_ARM LIFTED\n", 6012);
    f.send("MOTOR_TEST LEFT FWD 100 1001\n", 6013);
    assert(f.motor.state() == MotorState::Locked && f.io.duties[0] == 0);
    f.motor.configure(false);
    f.send("MOTOR_ARM LIFTED\n", 6014);
    assert(reply == "ERR MOTOR_HAL_FAULT" && !f.permit.allows(Actuator::Drive));
}
}

int main() {
    testGeometryAndLine();
    testReadOnlyAndReset();
    testMotionGuard();
    std::cout << "Phase 2A: geometry, all 16 line masks, limit, encoder reset and motor interlocks passed\n";
}
