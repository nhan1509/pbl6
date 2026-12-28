#pragma once
#include "ptz/PTZController.h"
#include <array>
#include <charconv>
#include <cstdio>
#include <cstring>
#include <string_view>

namespace pbl6::ptz::hw {
using View = std::string_view;
struct Request {
    Command cmd{};
    char id[15]{};
    uint32_t number = 0, sequence = 0;
};

// Restricted JSONL v1 grammar. Fixed depth, unique keys, no heap or recursion.
class PTZProtocol {
    View s_;
    void space() {
        while (!s_.empty() && (s_.front() == ' ' || s_.front() == '\t' || s_.front() == '\r'))
            s_.remove_prefix(1);
    }
    bool take(char c) {
        space();
        if (s_.empty() || s_.front() != c) return false;
        s_.remove_prefix(1);
        return true;
    }
    View token() {
        if (!take('"')) return {};
        auto end = s_.find('"');
        if (end == View::npos) return {};
        auto t = s_.substr(0, end);
        s_.remove_prefix(end + 1);
        return t;
    }
    bool integer(uint32_t& n) {
        space();
        if (s_.empty()) return false;
        auto result = std::from_chars(s_.data(), s_.data() + s_.size(), n);
        const auto count = result.ptr - s_.data();
        if (result.ec != std::errc{} || (count > 1 && s_.front() == '0')) return false;
        s_.remove_prefix(count);
        return true;
    }
    bool decimal(double& value) {
        bool negative = take('-');
        if (negative && (s_.empty() || !serialDigit(s_.front()))) return false;
        uint32_t n;
        if (!integer(n)) return false;
        value = n;
        if (!s_.empty() && s_.front() == '.') {
            s_.remove_prefix(1);
            unsigned fraction = 0, scale = 1;
            while (!s_.empty() && serialDigit(s_.front())) {
                if (scale == 1000) return false;
                fraction = fraction * 10 + (s_.front() - '0');
                scale *= 10;
                s_.remove_prefix(1);
            }
            if (scale == 1) return false;
            value += double(fraction) / scale;
        }
        if (negative) value = -value;
        return true;
    }
    static bool serialDigit(char c) { return '0' <= c && c <= '9'; }
    bool payload(Command& cmd, unsigned& seen) {
        if (!take('{')) return false;
        if (take('}')) return true;
        do {
            auto key = token();
            if (!take(':')) return false;
            unsigned bit = key == "pan" ? 1 : key == "tilt" ? 2 : key == "z_mm" ? 4 :
                           key == "delta_mm" ? 8 : key == "steps" ? 16 : 0;
            if (!bit || (seen & bit)) return false;
            seen |= bit;
            if (bit == 16) {
                const bool negative = take('-');
                uint32_t steps;
                if (negative && (s_.empty() || !serialDigit(s_.front()))) return false;
                if (!integer(steps) || steps > INT32_MAX) return false;
                cmd.steps = negative ? -int(steps) : int(steps);
            } else if (!decimal(bit == 1 ? cmd.pan : bit == 2 ? cmd.tilt : cmd.mm)) return false;
        } while (take(','));
        cmd.relative = seen == 8;
        return take('}');
    }
public:
    bool parse(View raw, Request& r) {
        s_ = raw;
        r = {};
        if (!take('{')) return false;
        unsigned seen = 0, axes = 0;
        View name;
        do {
            auto key = token();
            if (!take(':')) return false;
            unsigned bit = key == "command_id" ? 1 : key == "sequence" ? 2 :
                           key == "type" ? 4 : key == "payload" ? 8 : 0;
            if (!bit || (seen & bit)) return false;
            seen |= bit;
            if (bit == 1) {
                auto id = token();
                if (id.size() < 5 || id.size() >= sizeof r.id || id.substr(0, 4) != "PTZ_") return false;
                auto n = std::from_chars(id.data() + 4, id.data() + id.size(), r.number);
                if (n.ec != std::errc{} || n.ptr != id.data() + id.size() || !r.number) return false;
                std::memcpy(r.id, id.data(), id.size());
            } else if (bit == 2) {
                if (!integer(r.sequence) || !r.sequence) return false;
            } else if (bit == 4) name = token();
            else if (!payload(r.cmd, axes)) return false;
        } while (take(','));
        if (!take('}') || seen != 15) return false;
        space();
        if (!s_.empty()) return false;
        constexpr View names[]{"PTZ_HOME","PTZ_PAN","PTZ_TILT","PTZ_Z","PTZ_PRESET",
                               "PTZ_STATUS","PTZ_STOP","PTZ_ESTOP","PTZ_CLEAR_FAULT",
                               "PTZ_PAIR","PTZ_STEPS","PTZ_CYCLE","PTZ_ARM_UNLOADED","PTZ_HOLD"};
        constexpr unsigned required[]{0,1,2,4,7,0,0,0,0,3,16,16,0,0};
        for (unsigned i = 0; i < std::size(names); ++i) {
            if (name == names[i]) {
                r.cmd.op = static_cast<Op>(i);
                return axes == required[i] || (r.cmd.op == Op::Z && axes == 8);
            }
        }
        return false;
    }
};

struct PTZTelemetry {
    static constexpr size_t capacity = 640;
    static void number(char* out, bool known, double v) {
        if (known) std::snprintf(out, 32, "%.3f", v);
        else std::strcpy(out, "null");
    }
    static int format(char* out, const PTZController& c, const char* id, const char* status,
                      const char* error, uint32_t high) {
        constexpr const char* states[]{"BOOT","UNHOMED","HOMING","READY","MOVING","SETTLING",
                                      "POSITION_REACHED","FAULT","ESTOP"};
        constexpr const char* phases[]{"UNHOMED","HOMING","HOMING_APPROACH","Z_MIN_DETECTED",
                                      "BACKOFF","SLOW_REAPPROACH","HOMED","FAULT"};
        char p[32], z[32], target[32], pt[32];
        number(p, c.pan.known, c.pan.commanded);
        number(pt, c.pan.known || c.pan.moving, c.pan.target);
#ifdef PBL6_PAN_TILT_ONLY
        char t[32], tt[32];
        number(t, c.tilt.known, c.tilt.commanded);
        number(tt, c.tilt.known || c.tilt.moving, c.tilt.target);
#else
        constexpr auto t = "null", tt = "null";
#endif
        number(z, c.metric(), c.metric() ? c.z.mm(c.z.position) : 0);
        number(target, c.metric(), c.metric() ? c.z.mm(c.z.target) : 0);
        return std::snprintf(out, capacity,
            R"({"v":1,"command_id":"%s","status":"%s","ptz_state":"%s","error":"%s","home":"%s",)"
            R"("pan_target":%s,"tilt_target":%s,"pan_commanded":%s,"tilt_commanded":%s,)"
            R"("pan_estimated":%s,"tilt_estimated":%s,"z_target_mm":%s,"z_estimated_mm":%s,)"
            R"("z_min":%d,"z_max":%d,"stable":%d,"capture_ready":%d,"verified_physical":false,)"
#ifdef PBL6_PAN_TILT_ONLY
            R"("minor":3,"held":%d,"armed":%d,"unloaded":%d,"high":%u,"steps":%u,"dir":%d,"reversals":%u})" "\n",
#elif defined(PBL6_PTZ_HOLD)
            R"("minor":2,"held":%d,"armed":%d,"unloaded":%d,"high":%u,"steps":%u,"dir":%d,"reversals":%u})" "\n",
#else
            R"("minor":1,"armed":%d,"unloaded":%d,"high":%u,"steps":%u,"dir":%d,"reversals":%u})" "\n",
#endif
            id, status, states[unsigned(c.state())], error ? error : "NONE", phases[unsigned(c.home.state)],
            pt, tt, p, t, p, t, target, z, c.limits.low, c.limits.high, c.inputsStable(), c.captureReady(),
#ifdef PBL6_PTZ_HOLD
            c.held(),
#endif
            c.armed(), c.unloaded(), unsigned(high), unsigned(c.travel.sent), c.travel.direction,
            unsigned(c.travel.reversals));
    }
};

class PTZCommandHandler {
    PTZController& c_;
    bool (*write_)(View);
    bool (*motionAllowed_)() = nullptr;
    uint32_t highId_ = 0, highSequence_ = 0;
    char pending_[15]{};
    void emit(const char* id, const char* status, const char* error = nullptr) {
        char raw[PTZTelemetry::capacity];
        const int n = PTZTelemetry::format(raw, c_, id, status, error, std::max(highId_, highSequence_));
        if (n <= 0 || size_t(n) >= sizeof raw || !write_({raw, size_t(n)})) c_.disconnect();
    }
    void finish(const char* reason = nullptr) {
        if (!pending_[0]) return;
        if (!reason) reason = c_.fault();
        emit(pending_, reason ? "FAILED" : "EXECUTED", reason);
        pending_[0] = 0;
    }
public:
    PTZCommandHandler(PTZController& c, bool (*writer)(View), bool (*motionAllowed)() = nullptr)
        : c_(c), write_(writer), motionAllowed_(motionAllowed) {}
    void dispatch(View line, uint32_t now) {
        if (pending_[0] && c_.fault()) finish();
        Request r;
        if (!PTZProtocol{}.parse(line, r)) return emit("", "REJECTED", "JSON");
        if (r.number <= highId_) return emit(r.id, "REJECTED", "DUPLICATE_OR_STALE");
        if (r.sequence <= highSequence_) return emit(r.id, "REJECTED", "SEQUENCE");
        highId_ = r.number;
        highSequence_ = r.sequence;
        const auto op = r.cmd.op;
        if (motionAllowed_ && op != Op::Status && op != Op::Stop && op != Op::Estop && !motionAllowed_())
            return emit(r.id, "REJECTED", "VEHICLE_ARMED");
        if (auto error = c_.request(r.cmd, now)) return emit(r.id, "REJECTED", error);
        if (op == Op::Stop || op == Op::Estop) finish(op == Op::Stop ? "STOPPED" : "ESTOP");
        const bool longRunning = op <= Op::Preset || op == Op::Pair || op == Op::Steps || op == Op::Cycle;
        if (longRunning) std::strcpy(pending_, r.id);
        emit(r.id, "ACCEPTED");
        if (!longRunning) emit(r.id, "EXECUTED", c_.fault());
    }
    void tick(uint32_t now) {
        c_.tick(now);
        if (!c_.busy()) finish();
    }
    void disconnect() { c_.disconnect(); pending_[0] = 0; }
    void emergency() { c_.emergency(); finish("ESTOP"); }
};

// Only route complete JSON lines to PTZ. V1 bytes are still decoded by MotionLink.
class LineRouter {
    enum class Mode { Start, Vehicle, Json, Discard };
    Mode mode_ = Mode::Start;
    char buffer_[256]{};
    size_t size_ = 0;
    bool reported_ = false;
public:
    void beginBatch() { reported_ = false; }
    void reset() { mode_ = Mode::Start; size_ = 0; }
    bool vehicle(char byte, PTZCommandHandler& handler, uint32_t now) {
        if (mode_ == Mode::Start) mode_ = byte == 'V' ? Mode::Vehicle : Mode::Json;
        const bool pass = mode_ == Mode::Vehicle;
        if (byte == '\n') {
            // At most one short malformed line per 64-byte read. A legal
            // command cannot be shorter than 60 bytes, including its LF.
            if (!pass && (size_ >= 60 || !reported_)) {
                handler.dispatch({buffer_, mode_ == Mode::Discard ? 0 : size_}, now);
                reported_ = true;
            }
            reset();
        } else if (mode_ == Mode::Json) {
            if (size_ == sizeof buffer_) mode_ = Mode::Discard;
            else buffer_[size_++] = byte;
        }
        return pass;
    }
};
}
