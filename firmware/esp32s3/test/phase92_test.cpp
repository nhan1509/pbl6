#include "ptz/PTZProtocol.h"
#include "communication/UsbPresence.h"
#include <fstream>
#include <string>
#include <cassert>
#include <cstdio>
#include <vector>
#include <string_view>

using namespace pbl6;
using namespace pbl6::ptz;
using namespace pbl6::ptz::hw;

struct Fake : HardwareIo, PwmHardware {
    uint32_t expectedHz = 60;
    unsigned mask = 0, writes = 0;
    std::vector<uint32_t> pulses;
    bool outputLow(int pin) override { return write(pin, false); }
    bool input(int, bool) override { return true; }
    bool read(int) const override { return false; }
    bool write(int pin, bool high) override {
        for (unsigned i = 0; i < board::stepper.size(); ++i)
            if (board::stepper[i] == pin) {
                mask = high ? mask | (1U << i) : mask & ~(1U << i);
                if (high) ++writes;
                return true;
            }
        return false;
    }
    bool start(const PwmRoute& r, uint32_t hz) override { return hz == expectedHz && r.timer == 1; }
    bool duty(const PwmRoute&, uint32_t value) override { pulses.push_back(value); return true; }
    void stop(const PwmRoute&) override {}
};

// Synthetic values for native tests only.
Settings fixture() {
    Settings s;
    s.wiringVerified = s.powerVerified = s.limitsVerified = s.mechanicallySafeOnRelease = s.calibrated = true;
    s.pan = {20, 90, 160, 100, {1000, 2000, 1500}};
    s.lower = s.upper = {Pull::Up, true};
    s.pwmHz = 60;
    s.servoPeriodUs = 10000;
    s.settleUs = 20000;
    s.debounceUs = 2000;
    s.stepsPerMm = 20.0 / 2.0;
    s.backoffMm = 0.2;
    s.minStepUs = 1000;
    s.speed = 1000;
    s.acceleration = 125000;
    s.approachSpeed = 500;
    s.slowSpeed = 250;
    s.maxHomeSteps = 20;
    s.homeTimeoutUs = 200000;
    s.moveTimeoutUs = 1000000;
    s.linkTimeoutUs = 300000;
    return s;
}
struct Rig {
    Settings cfg = fixture();
    Fake io;
    MotionPermit drive;
    OutputPermit permit{drive};
    PwmResources pwm{io, permit, cfg.pwmHz};
    ServoDriver servo{io, pwm, permit};
    StepperDriver stepper{io, permit};
    hw::PTZController c{cfg, permit, servo, stepper};
    uint32_t now = 0;
    explicit Rig(Settings config = fixture()) : cfg(config) {
        io.expectedHz = cfg.pwmHz;
        c.begin(true);
        advance(0);
        advance(cfg.debounceUs);
    }
    void advance(unsigned us, bool low = false, bool high = false) {
        now += us;
        c.sample(now, low, high);
        c.tick(now);
    }
    const char* request(Command cmd) { return c.request(cmd, now); }
    void runHome(int position) {
        advance(1, position == 0);
        advance(cfg.debounceUs, position == 0);
        assert(!request({Op::Home}));
        for (unsigned i = 0; i < 350000 && c.busy(); ++i) {
            if (uint32_t(i * 100) % (cfg.linkTimeoutUs / 2) == 0)
                assert(!request({Op::Status}));
            const auto before = c.home.steps;
            advance(100, position <= 0);
            const int moved = int(c.home.steps - before);
            assert(moved <= 2);
            position += c.home.state == Home::BACKOFF ? moved : -moved;
            assert(position >= -1);
        }
        assert(position <= 0 && c.z.homed && c.z.position == 0 && c.state() == State::READY);
    }
    void home(bool active = false) { runHome(active ? 0 : 4); }
    void finishMove() {
        for (unsigned i = 0; i < 50000 && c.busy(); ++i) {
            if (i % 100 == 0) assert(!request({Op::Status}));
            advance(1000, c.z.position == 0);
        }
        assert(!c.busy());
    }
};

void axesTests() {
    Rig r;
    assert(!installed.valid() && !r.permit.allows(Actuator::Drive));
    assert(r.request({Op::Z, 0, 0, 1}));
    r.home(true);
    assert(r.request({Op::Pan, 161}) && r.request({Op::Tilt, 0, 19}));
    assert(r.request({Op::Z, 0, 0, 201}) && r.request({Op::Z, 0, 0, -1, true}));
    assert(!r.request({Op::Preset, 93, 88, 1}));
    assert(r.request({Op::Home}));
    r.finishMove();
    assert(r.c.z.position == 10 && r.c.z.mm(10) == 1);
    assert(!r.io.pulses.empty());
    assert(r.c.pan.commanded == 93);
    assert(r.c.captureReady());
    assert(!r.request({Op::Z, 0, 0, -0.5, true}));
    assert(r.c.z.target == 5);
    r.advance(2000);
    const auto writes = r.io.writes;
    r.advance(1, true);
    r.advance(2000, true);
    assert(r.c.state() == State::FAULT && r.io.writes == writes && !r.io.mask);
    assert(r.request({Op::Clear}));
    r.advance(1);
    r.advance(2000);
    assert(!r.request({Op::Clear}) && !r.c.z.homed);
}

void safetyTests() {
    Rig locked;
    locked.cfg.calibrated = false;
    locked.c.begin(true);
    assert(locked.request({Op::Home}) && locked.request({Op::Clear}));
    assert(!locked.io.mask && !locked.io.writes && locked.io.pulses.empty());
    assert((SwitchConfig{Pull::Up, true}.active(true)));
    assert((SwitchConfig{Pull::Down, true}.active(false)));
    assert((SwitchConfig{Pull::Down, false}.active(true)));
    assert((SwitchConfig{Pull::Up, false}.active(false)));
    Rig upper;
    upper.home();
    assert(upper.request({Op::Z, 0, 0, 151}));
    assert(!upper.request({Op::Z, 0, 0, 150}));
    upper.advance(2000, true);
    upper.advance(1);
    upper.advance(2000);
    upper.advance(1, false, true);
    const auto written = upper.io.writes;
    upper.advance(2000, false, true);
    assert(upper.c.state() == State::FAULT && upper.io.writes == written);
    Rig r;
    r.home();
    r.c.emergency();
    assert(!r.io.mask && r.c.state() == State::ESTOP && !r.c.captureReady());
    assert(!r.request({Op::Stop}) && r.c.state() == State::ESTOP);
    Rig a;
    a.advance(1, true, true);
    assert(a.c.state() == State::FAULT);
    Rig b;
    assert(!b.request({Op::Home}));
    b.advance(b.cfg.homeTimeoutUs);
    assert(std::string_view(b.c.fault()) == "HOME_TIMEOUT");
    Rig d;
    d.home();
    d.advance(d.cfg.linkTimeoutUs, true);
    assert(std::string_view(d.c.fault()) == "LINK_LOST");
    Rig e;
    e.cfg.maxHomeSteps = 1;
    assert(!e.request({Op::Home}));
    e.advance(2000);
    e.advance(2000);
    assert(std::string_view(e.c.fault()) == "HOME_STEP_LIMIT");
    Rig f;
    f.home();
    f.cfg.moveTimeoutUs = 30000;
    assert(!f.request({Op::Pan, 160}));
    f.advance(30000, true);
    assert(std::string_view(f.c.fault()) == "MOVE_TIMEOUT");
    Rig g;
    g.advance(1, true);
    g.advance(2000, true);
    assert(!g.request({Op::Home}));
    for (int i = 0; i < 4; ++i) g.advance(4000, true);
    assert(std::string_view(g.c.fault()) == "MIN_STUCK_OR_OPEN");
}

void missionInterlockTests() {
    assert(missionSettings().valid() && missionSettings().travelMm == 150);
    Rig r;
    assert(!r.c.driveAllowed());
    r.advance(1, true);
    r.advance(2000, true);
#ifdef PBL6_PTZ_HOLD
    assert(!r.c.driveAllowed());
    r.home(true);
    assert(!r.request({Op::Preset, 90, 90, 1}));
    r.finishMove();
    assert(r.c.captureReady() && !r.c.driveAllowed());
    assert(!r.request({Op::Hold}));
    assert(r.c.held() && r.c.driveAllowed() && !r.permit.allows(Actuator::Z));
    const auto writes = r.io.writes;
    r.advance(400000);
    assert(r.c.held() && r.c.driveAllowed() && r.io.writes == writes);
    assert(!r.request({Op::Pan, 93}));
    assert(!r.c.held() && !r.c.driveAllowed());
    r.advance(10000); r.advance(10000); r.advance(10000); r.advance(20000);
    assert(r.c.captureReady());
    assert(!r.request({Op::Hold}) && r.c.driveAllowed());
    r.advance(1, true); r.advance(2000, true);
    assert(!r.c.driveAllowed() && r.c.fault());
#else
    assert(r.c.driveAllowed());
    r.home(true);
    assert(!r.c.driveAllowed());
    assert(!r.request({Op::Preset, 90, 90, 0}));
    r.advance(10000, true);
    r.advance(20000, true);
    assert(r.c.captureReady() && !r.c.driveAllowed());
    assert(!r.request({Op::Stop}));
    assert(r.c.driveAllowed());
    assert(!r.request({Op::Home}));
    assert(!r.request({Op::Stop}));
    assert(!r.c.driveAllowed());
#endif
}

void sequenceTests() {
    constexpr unsigned masks[]{1, 3, 2, 6, 4, 12, 8, 9};
    for (bool reversed : {false, true}) {
        for (int direction : {-1, 1}) {
            Rig r(unloadedSettings());
            r.cfg.reversed = reversed;
            assert(!r.request({Op::Arm}));
            Command jog{Op::Steps};
            jog.steps = direction * 10;
            assert(!r.request(jog));
            const int expectedDirection = reversed ? -direction : direction;
            unsigned phase = 0;
            for (unsigned stride : {1U, 2U, 2U, 2U, 2U, 1U}) {
                const auto before = r.c.travel.sent;
                r.advance(50000);
                assert(r.c.travel.sent == before + stride);
                phase = (phase + (expectedDirection > 0 ? stride : 8 - stride)) % 8;
                assert(r.io.mask == masks[phase]);
            }
            r.advance(300000);
            assert(!r.c.busy() && r.c.travel.sent == 10 && !r.io.mask);
        }
    }
}

void motionBounceTests() {
    auto settings = unloadedSettings();
    for (auto op : {Op::Home, Op::Steps, Op::Z}) {
        Rig r(settings);
        assert(!r.request({Op::Arm}));
        if (op == Op::Z) {
            r.c.z.homed = true;
            r.c.z.position = 1000;
        }
        assert(!r.request({op, 0, 0, 40, false, 2000}));
        for (int i = 0; i < 300; ++i) {
            if (i % 100 == 0) assert(!r.request({Op::Status}));
            r.advance(2000);
        }
        const auto before = r.io.writes;
        r.advance(1, true);
        r.advance(10000);
        r.advance(49999);
        r.advance(1);
        r.advance(3000);
        assert(r.io.writes == before);
        r.advance(40000);
        assert(r.io.writes > before);
    }
}
std::vector<std::string> replies;
bool record(std::string_view v) {
    assert(v.size() < 640 && v.back() == '\n' && v.find("\"verified_physical\":false") != v.npos);
    replies.emplace_back(v);
    return true;
}
void protocolTests() {
    Rig rig;
    hw::PTZCommandHandler handler(rig.c, record);
    std::ifstream vectors("../../tests/contract/ptz_jsonl_v1.jsonl");
    std::string line;
    int count = 0;
    while (std::getline(vectors, line)) {
        hw::Request request;
        assert(PTZProtocol{}.parse(line, request));
        ++count;
        if (count == 5) assert(request.cmd.relative && request.cmd.mm == -1.25);
        if (count == 11) assert(request.cmd.op == Op::Arm);
        if (count == 12) assert(request.cmd.op == Op::Pair && request.cmd.pan == 60 && request.cmd.tilt == 120);
        if (count == 13) assert(request.cmd.op == Op::Steps && request.cmd.steps == -512);
        if (count == 14) assert(request.cmd.op == Op::Cycle && request.cmd.steps == 21600);
        if (count == 15) assert(request.cmd.op == Op::Hold);
    }
    assert(count == 15);
    constexpr auto first = R"({"command_id":"PTZ_001","sequence":1,"type":"PTZ_HOME","payload":{}})";
    handler.dispatch(first, rig.now);
    assert(replies.size() == 1 && replies.back().find("ACCEPTED") != line.npos);
    handler.dispatch(first, rig.now);
    assert(replies.back().find("DUPLICATE") != line.npos);
    handler.dispatch(R"({"command_id":"PTZ_2","sequence":1,"type":"PTZ_STOP","payload":{}})", rig.now);
    assert(replies.back().find("SEQUENCE") != line.npos);
    for (auto bad : {"{", "{}", R"({"command_id":"PTZ_2","sequence":2,"sequence":3,"type":"PTZ_HOME","payload":{}})",
                     R"({"type":"PTZ_Z","command_id":"PTZ_2","sequence":2,"payload":{"z_mm":1.2.3}})"}) {
        handler.dispatch(bad, rig.now);
        assert(replies.back().find("JSON") != line.npos);
    }
    LineRouter router;
    const std::string stream = "V1|abc\n" + std::string(300, 'x') + "\n" +
        R"({"command_id":"PTZ_3","sequence":3,"type":"PTZ_ESTOP","payload":{}})" "\n";
    std::string vehicle;
    for (auto b : stream) if (router.vehicle(b, handler, rig.now)) vehicle += b;
    assert(vehicle == "V1|abc\n" && rig.c.state() == State::ESTOP);
    assert(replies[replies.size()-3].find("FAILED") != line.npos);
    assert(replies.back().find("EXECUTED") != line.npos);
    Rig preset;
    preset.home();
    hw::PTZCommandHandler endpoint(preset.c, record);
    endpoint.dispatch(R"({"command_id":"PTZ_4","sequence":4,"type":"PTZ_PRESET","payload":{"pan":90,"tilt":90,"z_mm":0}})", preset.now);
    assert(replies.back().find("ACCEPTED") != line.npos);
    endpoint.tick(preset.now + 10000);
    endpoint.tick(preset.now + 30000);
    assert(replies.back().find("POSITION_REACHED") != line.npos);
    assert(replies.back().find("EXECUTED") != line.npos);
}
void headUsbTests() {
    Rig r(unloadedSettings());
    link::UsbPresence usb{link::ptzUsbGraceUs};
    auto sample = [&](unsigned dt, bool present) {
        r.advance(dt);
        const auto event = usb.update(r.now, present, r.c.requiresLink());
        if (event == link::UsbTransition::Disconnected) r.c.disconnect();
        return event;
    };
    using Event = link::UsbTransition;
    assert(sample(0, true) == Event::Connected);
    assert(!r.request({Op::Arm}) && r.c.requiresLink());
    for (int i = 0; i < 8; ++i) {
        assert(sample(220001, false) == Event::None);
        assert(sample(29999, true) == Event::Recovered);
        assert(!r.request({Op::Status}) && r.c.armed());
    }
    assert(!r.request({Op::Pan, 60}));
    assert(sample(20000, false) == Event::None);
    assert(sample(30000, false) == Event::Disconnected);
    assert(!r.c.requiresLink() && r.c.state() == State::FAULT);
    assert(sample(1, true) == Event::Connected);
    assert(r.request({Op::Arm}) && !r.c.armed());
    assert(!r.request({Op::Clear}) && !r.request({Op::Arm}));
    assert(sample(1000000, true) == Event::None);
    assert(!r.c.armed() && std::string_view(r.c.fault()) == "LINK_LOST");
}

void minReleaseTests() {
    for (bool homing : {false, true}) {
        for (bool stuck : {false, true}) {
            Rig r(unloadedSettings());
            r.advance(1, true);
            r.advance(50000, true);
            assert(!r.request({Op::Arm}));
            Command cmd{homing ? Op::Home : Op::Steps};
            cmd.steps = 1440; // CLI full 720
            assert(!r.request(cmd));
            unsigned total = 0;
            bool fastOutward = false;
            unsigned previous = 0;
            for (unsigned i = 0; i < 60000 && r.c.busy(); ++i) {
                if (i % 2000 == 0) assert(!r.request({Op::Status}));
                r.advance(100, stuck || total < 80);
                const unsigned count = homing ? r.c.home.steps : r.c.travel.sent;
                if (count != total) {
                    assert(count == total + 1 || count == total + 2);
                    if (total && r.now - previous <= 5000) fastOutward = true;
                    previous = r.now;
                    total = count;
                }
                if (homing && !stuck && r.c.home.state == Home::HOMING_APPROACH) break;
            }
            assert(fastOutward);
            if (stuck) {
                assert(!r.c.armed() && !r.io.mask && r.c.state() == State::FAULT);
                assert(total == (homing ? 144U : 256U));
                assert(std::string_view(r.c.fault()) == (homing ? "MIN_STUCK_OR_OPEN" : "STUCK_OR_OPEN"));
            } else {
                assert(!r.c.fault() && !r.c.limits.low);
                assert(total == (homing ? 144U : 1440U));
            }
        }
    }
}

void installedAxesTests() {
    Rig pan(unloadedSettings());
    assert(!pan.request({Op::Arm}));
    for (int angle : {0, 180}) {
        assert(!pan.request({Op::Pan, double(angle)}));
        for (int i = 0; i < 115; ++i) {
            if (i % 20 == 0) assert(!pan.request({Op::Status}));
            const double before = pan.c.pan.commanded;
            pan.advance(20000);
            assert(std::abs(pan.c.pan.commanded - before) <= 2);
        }
        assert(!pan.c.busy() && pan.c.pan.commanded == angle);
        assert(pan.io.pulses.back() == (angle ? 2400U : 544U) * 16384 / 20000);
    }
    for (int start : {0, 73, 5400, 10800, 14400}) {
        Rig h(unloadedSettings());
        assert(!h.request({Op::Arm}));
        h.runHome(start);
        assert(h.c.home.searchSteps <= h.cfg.maxHomeSteps);
        assert(h.c.z.steps(h.cfg.travelMm) == 10800);
    }
}

void referencedTravelTests() {
    Rig r(unloadedSettings());
    assert(!r.request({Op::Arm}));
    r.runHome(73);
    const auto before = r.io.writes;
    for (auto cmd : {Command{Op::Steps, 0, 0, 0, false, -1},
                     Command{Op::Steps, 0, 0, 0, false, 10801},
                     Command{Op::Z, 0, 0, 150.001},
                     Command{Op::Preset, 90, 90, -0.001}}) {
        assert(std::string_view(r.request(cmd)) == "RANGE");
        assert(r.io.writes == before && !r.c.busy());
    }
    assert(!r.request({Op::Steps, 0, 0, 0, false, 10799}));
    r.finishMove();
    assert(r.c.metric() && r.c.z.position == 10799 && r.c.home.state == Home::HOMED);
    assert(std::string_view(r.request({Op::Steps, 0, 0, 0, false, 2})) == "RANGE");
    assert(!r.request({Op::Steps, 0, 0, 0, false, 1}));
    r.finishMove();
    assert(r.c.metric() && r.c.z.position == 10800);
    // The mechanical MAX can be beyond the software limit.
    assert(!r.request({Op::Cycle, 0, 0, 0, false, 21600}));
    for (unsigned i = 0; i < 500000 && r.c.busy(); ++i) {
        if (i % 2500 == 0) assert(!r.request({Op::Status}));
        r.advance(100, r.c.z.position == 0);
        assert(r.c.z.position >= 0 && r.c.z.position <= 10800);
    }
    assert(!r.c.busy() && !r.c.fault() && r.c.metric());
    assert(r.c.z.position == 10800 && r.c.travel.sent == 21600 && r.c.travel.reversals == 2);
    assert(!r.request({Op::Steps, 0, 0, 0, false, -10800}));
    r.finishMove();
    assert(r.c.metric() && r.c.z.position == 0);
}

void fullTravelTests() {
    for (bool missing : {false, true}) {
        Rig r(unloadedSettings());
        assert(!r.request({Op::Arm}));
        Command cycle{Op::Cycle};
        cycle.steps = 21600;
        assert(!r.request(cycle));
        int position = 5399;
        for (unsigned i = 0; i < 500000 && r.c.busy(); ++i) {
            if (i % 2500 == 0) assert(!r.request({Op::Status}));
            const int dir = r.c.travel.direction;
            const auto sent = r.c.travel.sent;
            r.advance(100, !missing && position <= 0, !missing && position >= 10800);
            position += dir * int(r.c.travel.sent - sent);
            if (!missing) assert(position >= -1 && position <= 10801);
        }
        assert(!r.c.busy() && r.io.mask == 0);
        if (missing) {
            assert(r.c.state() == State::FAULT && !r.c.armed());
            assert(r.c.travel.sent == 10800 && std::string_view(r.c.fault()) == "NO_LIMIT");
        } else {
            assert(r.c.travel.sent == 21600 && r.c.travel.reversals == 2);
            assert(position == 5399 && r.c.armed() && !r.c.metric());
        }
    }
}

void unloadedTests() {
    Rig r(unloadedSettings());
    assert(r.cfg.manualValid() && !r.cfg.valid());
    assert(!r.c.armed() && !r.io.writes && r.io.pulses.empty());
    assert(r.request({Op::Pair, 60, 120}));
    assert(!r.request({Op::Arm}));
    assert(r.request({Op::Z, 0, 0, 1}));
    assert(r.request({Op::Pair, 60, 181}));
    assert(r.request({Op::Tilt, 0, 90}));
    assert(r.request({Op::Pair, 60, 120}));
    assert(!r.request({Op::Pan, 60}));
    assert(!r.permit.allows(Actuator::Tilt));
    r.advance(20000);
    assert(r.c.pan.commanded == 90);
    r.advance(20000);
    assert(r.c.pan.commanded == 88);
    for (int i = 0; i < 32; ++i) r.advance(20000);
    assert(r.c.state() == State::UNHOMED && !r.c.captureReady());
    assert(r.c.pan.commanded == 60 && r.io.mask == 0);
    Command steps{Op::Steps};
    steps.steps = 12961;
    assert(r.request(steps));
    steps.op = Op::Cycle;
    steps.steps = -25921;
    assert(r.request(steps));
    steps.op = Op::Steps;
    steps.steps = -4;
    assert(!r.request(steps));
    for (int i = 0; i < 3; ++i) r.advance(50000);
    assert(r.c.travel.sent == 4 && r.io.mask && !r.c.metric());
    r.advance(300000);
    assert(!r.io.mask);
    steps.op = Op::Cycle;
    steps.steps = 1000;
    assert(!r.request(steps));
    r.advance(20000);
    assert(r.c.travel.direction == 1);
    auto count = r.io.writes;
    r.advance(10, false, true);
    r.advance(49999, false, true);
    assert(r.io.writes == count && r.c.travel.direction == 1);
    r.advance(1, false, true);
    assert(r.io.writes == count && r.c.travel.direction == -1);
    r.advance(20000, false, true);
    r.advance(1);
    r.advance(50000);
    r.advance(1, true);
    r.advance(50000, true);
    assert(r.c.travel.direction == 1 && r.c.travel.reversals == 2);
    r.advance(1, true, true);
    assert(!r.c.armed() && !r.io.mask && r.c.state() == State::FAULT);
    r.advance(1);
    r.advance(50000);
    assert(!r.request({Op::Clear}));
    assert(!r.request({Op::Arm}));
    r.advance(1000000);
    assert(!r.c.armed() && std::string_view(r.c.fault()) == "LINK_LOST");

    Rig h(unloadedSettings());
    assert(!h.request({Op::Arm}));
    h.runHome(73);
    assert(h.c.z.steps(150) == 10800 && h.c.z.mm(6480) == 90);
    assert(h.request({Op::Preset, 60, 120, 181}));
    assert(!h.request({Op::Preset, 60, 120, 1}));
    h.advance(20000, true);
    h.advance(1);
    h.advance(50000);
    for (int i = 0; i < 120; ++i) {
        if (i % 25 == 0) assert(!h.request({Op::Status}));
        h.advance(20000);
    }
    assert(h.c.z.position == 72 && h.c.state() == State::POSITION_REACHED);
    assert(!h.request({Op::Stop}));
    h.advance(1, true);
    h.advance(50000, true);
    assert(!h.request({Op::Arm}));
    steps.steps = -1;
    assert(h.request(steps));
    steps.steps = 1;
    assert(!h.request(steps));
    h.advance(20000, true);
    h.advance(300000, true);
    assert(h.c.travel.sent == 1 && !h.io.mask);
    h.c.disconnect();
    assert(!h.c.armed() && h.c.state() == State::FAULT);

    Rig unsafe(unloadedSettings());
    unsafe.c.begin(false);
    assert(unsafe.request({Op::Arm}) && unsafe.request({Op::Pair, 90, 90}));
    assert(!unsafe.io.writes && unsafe.io.pulses.empty());
}
int main() {
    headUsbTests();
    motionBounceTests();
    minReleaseTests();
    installedAxesTests();
    referencedTravelTests();
    fullTravelTests();
    unloadedTests();
    protocolTests();
    axesTests();
    safetyTests();
    missionInterlockTests();
    sequenceTests();
    puts("Phase 9.2 PTZ native checks passed");
}

