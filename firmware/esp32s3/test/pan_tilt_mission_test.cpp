#include "ptz/PTZProtocol.h"
#include <cassert>
#include <string_view>

using namespace pbl6;
using namespace pbl6::ptz;
using namespace pbl6::ptz::hw;

struct CameraIo : HardwareIo, PwmHardware {
    unsigned pulses = 0;
    bool outputLow(int) override { return true; }
    bool input(int, bool) override { return true; }
    bool read(int) const override { return false; }
    bool write(int, bool) override { assert(false); return false; }
    bool start(const PwmRoute& route, uint32_t hz) override {
        return hz == 50 && (route.pin == board::servo[0] || route.pin == board::servo[1]);
    }
    bool duty(const PwmRoute&, uint32_t value) override {
        assert(value > 0);
        ++pulses;
        return true;
    }
    void stop(const PwmRoute&) override {}
};

int main() {
    CameraIo io;
    MotionPermit drive;
    OutputPermit permit(drive);
    PwmResources pwm(io, permit, installed.pwmHz);
    ServoDriver servo(io, pwm, permit);
    StepperDriver stepper(io, permit);
    PTZController head(installed, permit, servo, stepper);
    head.begin(true);
    assert(!head.driveAllowed() && !io.pulses && !head.captureReady());
    uint32_t now = 0;
    for (auto op : {Op::Home, Op::Z, Op::Preset, Op::Steps, Op::Cycle, Op::Arm})
        assert(head.request({op}, now));
    assert(head.request({Op::Pair, 0, 181}, now));
    assert(!io.pulses && !head.busy());
    auto position = [&](Command cmd, int angle) {
        assert(!head.request(cmd, now));
        assert(!head.driveAllowed() && !permit.allows(Actuator::Z));
        for (unsigned i = 0; i < 150 && head.busy(); ++i) {
            now += 20000;
            assert(!head.request({Op::Status}, now));
            head.tick(now);
        }
        assert(head.captureReady() && head.pan.commanded == angle && head.tilt.commanded == 90);
        assert(!head.request({Op::Hold}, now) && head.driveAllowed());
        assert(!permit.allows(Actuator::Pan) && !permit.allows(Actuator::Tilt));
    };
    position({Op::Pair, 0, 90}, 0);
    for (int angle : {0, 180, 0, 180}) position({Op::Pan, double(angle)}, angle);
    position({Op::Pair, 90, 90}, 90);
    char line[PTZTelemetry::capacity];
    const int length = PTZTelemetry::format(line, head, "PTZ_1", "EXECUTED", nullptr, 1);
    assert(length > 0 && size_t(length) < sizeof line);
    assert(std::string_view(line).find("\"minor\":3") != std::string_view::npos);
    assert(!head.request({Op::Stop}, now) && !head.driveAllowed());
    assert(!head.request({Op::Pair, 0, 90}, now));
    head.tick(now + installed.linkTimeoutUs);
    assert(head.fault() && !head.driveAllowed() && !head.captureReady());
}
