#include "bench/PanConsole.h"
#include <cassert>
#include <iostream>
#include <string>
#include <vector>

using namespace pbl6;
using namespace pbl6::bench;

namespace {
std::string reply;
bool trace = false;
void record(std::string_view v) {
    reply.assign(v);
    if (trace) std::cout << reply << '\n';
}
bool has(const char* s) { return reply.find(s) != reply.npos; }

struct Fake : HardwareIo, PwmHardware {
    bool low = false, high = false, pwmOk = true, attached = false;
    std::vector<unsigned> dutyLog;
    bool outputLow(int) override { assert(false); return false; }
    bool write(int, bool) override { assert(false); return false; }
    bool input(int pin, bool) override {
        assert(pin == board::servo[0] || pin == board::servo[1]);
        return true;
    }
    bool read(int pin) const override {
        assert(pin == board::limits[0] || pin == board::limits[1]);
        return pin == board::limits[0] ? low : high;
    }
    bool start(const PwmRoute& r, uint32_t hz) override {
        assert(r.pin == board::servo[0] && r.channel == 2 && r.timer == 1 && hz == 50);
        attached = true;
        return true;
    }
    bool duty(const PwmRoute& r, uint32_t duty) override {
        assert(r.pin == board::servo[0] && attached);
        dutyLog.push_back(duty);
        return pwmOk;
    }
    void stop(const PwmRoute& r) override { assert(r.pin == board::servo[0]); attached = false; }
};

struct Rig {
    Fake io;
    PanPermit permit;
    PwmResources pwm{io, permit, pan::hz};
    ServoDriver servo{io, pwm, permit};
    LimitSwitch a{io, board::limits[0]}, b{io, board::limits[1]};
    PanConsole console{permit, servo, a, b, record};
    uint32_t now = UINT32_MAX - 5000;
    Rig() { console.begin(true); tick(0); }
    void tick(unsigned dt) {
        now += dt;
        console.tick(now);
        assert(!permit.allows(Actuator::Drive) && !permit.allows(Actuator::Tilt) && !permit.allows(Actuator::Z));
    }
    void send(std::string_view line) {
        for (char c : line) { tick(0); console.feed(c, now); }
    }
    void arm() {
        tick(pan::releasedUs);
        send("ARM PAN\r\n");
        assert(has("state=ARMED") && !io.attached);
    }
    void center() {
        arm();
        send("PAN 1472\n");
        assert(has("ACCEPTED") && !io.attached);
        tick(pan::frameUs);
        assert(io.attached && io.dutyLog.back() == 1472U * 16384 / 20000);
        tick(pan::settleUs);
        assert(has("DONE") && has("us=1472"));
    }
};
}

int main(int argc, char** argv) {
    if (argc == 2 && std::string_view(argv[1]) == "--replay") {
        Rig rig;
        rig.tick(pan::releasedUs);
        trace = true;
        std::string line;
        while (std::getline(std::cin, line)) {
            rig.send(line + "\n");
            for (unsigned i = 0; i <= pan::maxDeltaUs / pan::incrementUs; ++i) rig.tick(pan::frameUs);
            rig.tick(pan::settleUs);
        }
        assert(!rig.io.attached);
        return 0;
    }
    Rig r;
    r.send("ARM PAN\n");
    assert(has("INTERLOCK") && !r.io.attached);
    r.center();
    unsigned pulse = 1472;
    for (unsigned target : {544U, 2400U}) {
        const auto count = r.io.dutyLog.size();
        r.send("PAN " + std::to_string(target) + "\n");
        assert(has("ACCEPTED"));
        while (pulse != target) {
            pulse = pulse < target ? std::min(target, pulse + 20) : std::max(target, pulse - 20);
            r.tick(pan::frameUs);
            assert(r.io.dutyLog.back() == pulse * 16384 / 20000);
        }
        assert(r.io.dutyLog.size() > count + 1);
        r.tick(pan::settleUs);
        assert(has("DONE"));
    }
    r.send("STOP\n");
    assert(!r.io.attached && has("IDLE"));
    r.send("PAN 1472\n");
    assert(has("ERR STATE"));
    for (auto bad : {"PAN 2401\n", "PAN 543\n", "PAN 1525\n", "PAN 1472x\n",
                     "TILT 1472\n", "ARM LIFTED\n", "0123456789012345678901234\n"}) {
        Rig badInput;
        badInput.arm();
        badInput.send(bad);
        assert(!badInput.io.attached && has("FAULT"));
    }
    Rig bounds;
    bounds.center();
    bounds.send("PAN 2401\n");
    assert(!bounds.io.attached && has("RANGE"));
    Rig estop;
    estop.center();
    estop.send("PAN 15!");
    assert(!estop.io.attached && has("ESTOP"));
    estop.send("25\nSTOP\nARM PAN\nSTATUS\n");
    assert(has("ESTOP") && !estop.io.attached);
    for (bool upper : {false, true}) {
        Rig limit;
        limit.center();
        (upper ? limit.io.high : limit.io.low) = true;
        limit.tick(1);
        assert(!limit.io.attached && has("LIMIT"));
    }
    Rig timer;
    timer.center();
    timer.send("STATUS\n");
    timer.tick(pan::idleUs);
    assert(has("TIMEOUT") && !timer.io.attached);
    Rig partial;
    partial.center();
    partial.send("PAN ");
    partial.tick(pan::inputUs);
    assert(has("PARTIAL") && !partial.io.attached);
    Rig lease;
    lease.center();
    for (int i = 0; i < 5; ++i) {
        lease.tick(5000000);
        lease.send("PAN 1472\n");
        lease.tick(pan::frameUs);
        lease.tick(pan::settleUs);
    }
    lease.tick(5000000);
    assert(has("TIMEOUT") && !lease.io.attached);
    Rig fail;
    fail.arm();
    fail.io.pwmOk = false;
    fail.send("PAN 1472\n");
    fail.tick(pan::frameUs);
    assert(has("FAULT") && !fail.io.attached);
    Rig boot;
    boot.center();
    boot.console.begin(false);
    boot.tick(pan::releasedUs);
    boot.send("ARM PAN\nSTATUS\n");
    assert(has("LOCKED") && !boot.io.attached);
    puts("Phase 9.3.2 Pan bench isolation, limits, ramped PWM and shutdown passed");
}
