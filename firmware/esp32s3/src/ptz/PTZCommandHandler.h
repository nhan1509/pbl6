#pragma once
#include "PTZSimulation.h"
#include "../../../common/serial_frame.h"
#include <charconv>
#include <cstdio>
#include <string>
#include <string_view>

namespace pbl6::ptz {
// Host-only PTZ_SIM v1 endpoint. The caller owns framing, clock and output queue.
class PTZCommandHandler {
    using View = std::string_view;
    struct Request {
        uint32_t id = 0;
        std::string name;
    };
    std::string session_;
    PTZController controller_;
    uint32_t highId_ = 0, highSequence_ = 0;
    Request pending_;
    std::string output_;

    static View pop(View& s, char separator) {
        auto index = s.find(separator);
        auto token = s.substr(0, index);
        s.remove_prefix(index == View::npos ? s.size() : index + 1);
        return token;
    }
    static bool number(View token, uint32_t& value) {
        auto result = std::from_chars(token.data(), token.data() + token.size(), value);
        return result.ec == std::errc{} && result.ptr == token.data() + token.size();
    }
    static bool field(View& payload, View key, uint32_t& value) {
        auto pair = pop(payload, ',');
        return pop(pair, '=') == key && number(pair, value);
    }
    void reply(const Request& cmd, View kind, const char* code = nullptr, bool accepted = true) {
        static constexpr const char* states[] = {"BOOT", "UNHOMED", "HOMING", "READY", "MOVING",
                                               "SETTLING", "POSITION_REACHED", "FAULT", "ESTOP"};
        auto p = controller_.position();
        const auto name = kind == "EVENT" ? "POSITION_REACHED" : cmd.name;
        std::string body = "V1|" + session_ + "|" + std::to_string(cmd.id) + "|" +
            std::string(kind) + "|" + name + "|accepted=" + (accepted ? "1" : "0") +
            ",state=" + states[static_cast<int>(controller_.state())] +
            ",source=SIM,pan=" + std::to_string(p.pan) + ",tilt=" + std::to_string(p.tilt) +
            ",z=" + std::to_string(p.z) + ",min=" + (limits_.low ? "1" : "0") +
            ",max=" + (limits_.high ? "1" : "0") + ",error=" + (code ? code : "NONE");
        char tail[7];
        std::snprintf(tail, sizeof tail, "|%04X\n", unsigned(serial_v1::crc16(body.data(), body.size())));
        output_ += body + tail;
    }
    LimitSwitchManager limits_{100, {}};
    void finish(const char* error = nullptr) {
        if (!pending_.id) return;
        if (!error && controller_.state() == State::POSITION_REACHED) reply(pending_, "EVENT");
        reply(pending_, error ? "ERR" : "DONE", error);
        pending_ = {};
    }
    void dispatch(uint32_t now, Inputs in, View raw) {
        if (!serial_v1::validate(raw.data(), raw.size())) return;
        raw.remove_suffix(6);
        pop(raw, '|');
        if (pop(raw, '|') != session_) return;
        Request cmd;
        if (!number(pop(raw, '|'), cmd.id) || pop(raw, '|') != "CMD") return;
        cmd.name = pop(raw, '|');
        if (cmd.name.size() > 15) cmd.name = "INVALID";
        auto reject = [&](const char* reason) { reply(cmd, "ERR", reason, false); };
        uint32_t sequence, timestamp;
        if (!field(raw, "seq", sequence) || !field(raw, "ts", timestamp)) return reject("SCHEMA");
        if (cmd.id <= highId_ || sequence <= highSequence_) return reject("STALE");
        highId_ = cmd.id;
        highSequence_ = sequence;
        const auto& name = cmd.name;
        bool moving = name == "PTZ_MOVE" || name == "PTZ_PRESET";
        Target target{};
        if (moving) {
            uint32_t pan, tilt, z;
            if (!field(raw, "pan", pan) || !field(raw, "tilt", tilt) || !field(raw, "z", z))
                return reject("SCHEMA");
            if (pan > 180 || tilt > 180 || z > 150) return reject("RANGE");
            target = {int(pan), int(tilt), int(z)};
        }
        if (!raw.empty()) return reject("SCHEMA");
        if (name == "PTZ_ESTOP" || name == "PTZ_STOP") {
            if (name == "PTZ_ESTOP") controller_.estop();
            else controller_.stop();
            finish(controller_.fault() ? controller_.fault() : "STOPPED");
        } else if (name == "PTZ_CLEAR_FAULT") {
            if (pending_.id) return reject("BUSY");
            if (auto error = controller_.clear(in)) return reject(error);
        } else if (moving || name == "PTZ_HOME") {
            if (pending_.id) return reject("BUSY");
            if (auto error = controller_.start(now, !moving, target)) return reject(error);
            pending_ = cmd;
        } else if (name != "PTZ_STATUS") return reject("UNKNOWN");
        controller_.contact(now);
        reply(cmd, "ACK");
        if (!moving && name != "PTZ_HOME") reply(cmd, "DONE", controller_.fault());
    }
public:
    explicit PTZCommandHandler(std::string session) : session_(session) {}
    std::string step(uint32_t now, Inputs in, View frame = {}) {
        output_.clear();
        controller_.tick(now, in);
        limits_ = LimitSwitchManager(controller_.position().z, in);
        if (!frame.empty()) dispatch(now, in, frame);
        auto state = controller_.state();
        if (controller_.fault() || state == State::READY || state == State::POSITION_REACHED)
            finish(controller_.fault());
        return output_;
    }
};
}
