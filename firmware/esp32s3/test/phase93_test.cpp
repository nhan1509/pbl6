#include "ptz/LimitDiagnostics.h"
#include <cassert>
#include <string_view>

using namespace pbl6;

struct Inputs final : HardwareIo {
    bool low = false, high = true;
    mutable unsigned reads = 0;
    bool outputLow(int) override { assert(false); return false; }
    bool input(int, bool) override { assert(false); return false; }
    bool write(int, bool) override { assert(false); return false; }
    bool read(int pin) const override {
        ++reads;
        assert(pin == board::limits[0] || pin == board::limits[1]);
        return pin == board::limits[0] ? low : high;
    }
};

int main() {
    Inputs io;
    LimitSwitch lower(io, board::limits[0]), upper(io, board::limits[1]);
    ptz::hw::LimitDiagnostics probe(lower, upper);
    char line[96];
    uint32_t now = UINT32_MAX - 100000;
    assert(!probe.tick(now, line, sizeof line));
    assert(!probe.tick(now + 999, line, sizeof line) && io.reads == 2);
    auto run = [&](int ms, const char* expected) {
        for (int i = 1; i <= ms; ++i) {
            now += 1000;
            const auto length = probe.tick(now, line, sizeof line);
            if (i != ms || !expected) assert(length == 0);
            else {
                assert(length > 0 && length < 96);
                std::string_view report(line, length);
                assert(report.find("----\r\nPTZ_LIMIT_V1 us=") == 0);
                assert(report.find(expected) != report.npos);
            }
        }
    };
    run(250, "raw=01 stable=01 edges=0,0");
    io.low = true;
    run(10, nullptr);
    io.low = false;
    run(230, nullptr);
    io.low = true;
    run(10, "raw=11 stable=?1 edges=0,0");
    run(250, "raw=11 stable=11 edges=1,0");
    io.high = false;
    run(250, "raw=10 stable=10 edges=1,1");
    io.low = false;
    io.high = true;
    run(250, "raw=01 stable=01 edges=2,2");
    now += 250000;
    assert(probe.tick(now, line, sizeof line) > 0);
    assert(std::string_view(line).find("stable=??") != std::string_view::npos);
    assert(!probe.tick(now + 250000, line, 8));
    puts("Phase 9.3.1 read-only limits, bounce, wrap and report bounds passed");
}
