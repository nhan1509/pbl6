#include "communication/MotionLink.h"
#include <algorithm>
#include <charconv>
#include <cinttypes>
#include <cstdio>
#include <cmath>
#include <cstring>

namespace pbl6::link {
namespace {
using drive::DriveState;
constexpr std::string_view noSession = "0000000000000000";
constexpr uint32_t telemetryPeriodUs = 200000;
constexpr int maxWheelMmS = 120;

std::string_view take(std::string_view& input, char separator) {
    const auto cut = input.find(separator);
    const auto result = input.substr(0, cut);
    input.remove_prefix(cut == input.npos ? input.size() : cut + 1);
    return result;
}

template<class T> bool number(std::string_view input, T& value) {
    if (input.empty()) return false;
    const auto end = input.data() + input.size();
    const auto parsed = std::from_chars(input.data(), end, value);
    return parsed.ec == std::errc{} && parsed.ptr == end;
}

struct Fields {
    std::array<std::string_view, 5> keys{}, values{};
    unsigned count = 0;
    explicit Fields(std::string_view raw) {
        while (!raw.empty() && count < keys.size()) {
            auto pair = take(raw, ',');
            keys[count] = take(pair, '=');
            values[count++] = pair;
        }
        if (!raw.empty()) count = keys.size() + 1;
    }
    std::string_view get(std::string_view key) const {
        for (unsigned index = 0; index < count && index < keys.size(); ++index)
            if (keys[index] == key) return values[index];
        return {};
    }
};

const char* stateName(DriveState state) {
    constexpr const char* names[] = {"BOOT", "IDLE_LOCKED", "ARMED", "BENCH_TEST", "RUNNING", "STOPPED", "FAULT"};
    return names[unsigned(state)];
}

const char* faultName(drive::Fault fault) {
    constexpr const char* names[] = {"NONE", "BOOT_UNSAFE", "MOTOR_IO", "ENCODER_IO", "CONTROL_LATE",
                                    "LEASE_EXPIRED", "LEFT_STALL", "RIGHT_STALL"};
    return names[unsigned(fault)];
}

int mmPerSecond(float speed) { return static_cast<int>(std::lround(speed * 1000.0f)); }
uint32_t distanceMm(float distanceM) {
    return static_cast<uint32_t>(std::min(double(UINT32_MAX), double(distanceM) * 1000));
}
}

void MotionLink::emit(std::string_view session, uint32_t id, const char* kind, std::string_view name,
                      std::string_view payload) {
    char frame[serial_v1::max_frame + 1];
    const auto body = std::snprintf(frame, sizeof(frame), "V1|%.*s|%" PRIu32 "|%s|%.*s|%.*s",
                                    int(session.size()), session.data(), id, kind, int(name.size()), name.data(),
                                    int(payload.size()), payload.empty() ? "" : payload.data());
    if (body < 0 || body + 6 > static_cast<int>(serial_v1::max_frame)) return;
    const auto crc = serial_v1::crc16(frame, body);
    std::snprintf(frame + body, sizeof(frame) - body, "|%04X\n", unsigned(crc));
    writer_({frame, static_cast<size_t>(body + 6)});
}

void MotionLink::event(std::string_view name, std::string_view payload) {
    if (eventId_ == UINT32_MAX) return;
    const auto id = ++eventId_;
    emit(session_[0] ? std::string_view(session_.data(), 16) : noSession, id, "EVENT", name, payload);
}

void MotionLink::respond(std::string_view session, uint32_t id, const char* kind, std::string_view name,
                         std::string_view payload) {
    char fields[150];
    const int size = std::snprintf(fields, sizeof(fields), "command_id=%" PRIu32 "%s%.*s", id,
                                   payload.empty() ? "" : ",", int(payload.size()),
                                   payload.empty() ? "" : payload.data());
    if (size >= 0 && size < static_cast<int>(sizeof(fields)))
        emit(session, id, kind, name, {fields, static_cast<size_t>(size)});
}

void MotionLink::connect() {
    connected_ = true;
    reader_.reset();
    char payload[70];
    std::snprintf(payload, sizeof(payload), "boot_id=%08" PRIX32 ",profile=PHASE5", bootId_);
    event("BOOT_STATUS", payload);
}

void MotionLink::disconnect() {
    if (!connected_) return;
    connected_ = false;
    stop("USB_LOST", armed_);
    session_ = {};
    reader_.reset();
}

void MotionLink::stop(const char* reason, bool fault) {
    recovery_.abort(reason);
    drive_.stop();
    armed_ = false;
    pwmArmed_ = false;
    pwmOwner_ = PwmOwner::None;
    leaseUs_ = 0;
    if (fault) {
        fault_ = reason;
        char payload[54];
        std::snprintf(payload, sizeof(payload), "reason=%s", reason);
        if (connected_) event("FAULT", payload);
    }
}

bool MotionLink::feed(char byte, uint32_t now) {
    if (connected_ && reader_.feed(byte)) {
        tick(now);
        const auto frame = reader_.frame();
        dispatch({frame.data, frame.size}, now);
        return true;
    }
    return false;
}

void MotionLink::dispatch(std::string_view raw, uint32_t now) {
    // FrameReader already checked all separators, CRC, field syntax and bounds.
    auto body = raw.substr(0, raw.size() - 6);
    take(body, '|');
    const auto session = take(body, '|');
    uint32_t id = 0;
    number(take(body, '|'), id);
    if (take(body, '|') != "CMD" || !id || session == noSession) return;
    const auto name = take(body, '|');
    const Fields data(body);
    const auto error = [&](const char* code) {
        char payload[64];
        std::snprintf(payload, sizeof(payload), "code=%s", code);
        respond(session, id, "ERR", name, payload);
    };

    if (session != std::string_view(session_.data())) {
        if (name != "HELLO" || data.count || armed_ || drive_.report().permit ||
            generation_ == UINT32_MAX) return error("SESSION");
        stop("HELLO", false);
        std::memcpy(session_.data(), session.data(), session.size());
        ++generation_;
        highWater_ = 0;
        slot_ = 0;
        cache_ = {};
    }
    for (const auto& reply : cache_) {
        if (!reply.length || reply.id != id) continue;
        if (raw != std::string_view(reply.raw.data(), reply.length)) return error("ID_CONFLICT");
        if (reply.error) return error(reply.error);
        respond(session, id, "ACK", name, {});
        respond(session, id, "DONE", name, reply.done.data());
        return;
    }
    if (id <= highWater_) return error("STALE");
    highWater_ = id;
    auto& reply = cache_[slot_++ % cache_.size()];
    reply = {};
    reply.id = id;
    reply.length = raw.size();
    std::memcpy(reply.raw.data(), raw.data(), raw.size());

    if (name == "HELLO" && !data.count) {
        char pwmCapability[64]{};
        if (localPwm_)
        {
            const int size = std::snprintf(pwmCapability, sizeof(pwmCapability), ",ol=%u,pwm_max=%u%s",
                          localField_ ? (mission_ ? 7U : (experimental_ ? 6U : 5U)) : 2U, unsigned(drive_.pwmLimit()),
                          localField_ ? (drive_.manualPwmAllowed() ? ",field=1,manual_pwm=1" : ",field=1") : "");
            if (localField_ && mission_ && drive_.turnReverseDuty() && size > 0 && size < int(sizeof(pwmCapability)))
                std::snprintf(pwmCapability + size, sizeof(pwmCapability) - size, ",turn_rev=%d", drive_.turnReverseDuty());
        }
        std::snprintf(reply.done.data(), reply.done.size(),
                      "boot_id=%08" PRIX32 ",arm_token=%" PRIu32 ",profile=PHASE5,bench=%u,cal=%u%s",
                      bootId_, generation_, unsigned(localBench_), unsigned(drive_.calibrated()),
                      pwmCapability);
    } else if ((name == "STOP" || name == "E_STOP" || name == "DISARM") && !data.count) {
        stop(name == "E_STOP" ? "E_STOP" : "OPERATOR", name == "E_STOP");
        if (name == "E_STOP" && emergency_) emergency_();
        if (drive_.report().fault == drive::Fault::MotorIo) reply.error = "MOTOR_IO";
    } else if (name == "CLEAR_FAULT" && !data.count) {
        if (armed_ || drive_.report().permit) reply.error = "BUSY";
        else if (drive_.report().state == DriveState::Fault && !drive_.clearFault()) reply.error = "FAULT";
        else fault_ = nullptr;
    } else if (name == "STATUS_REQUEST" && !data.count) {
        telemetry(now);
    } else if (name == "ARM" || name == "ARM_PWM") {
        const bool pwmMode = name == "ARM_PWM";
        const std::string_view confirmation = pwmMode && localField_ ? "FIELD" : "LIFTED";
        char boot[10];
        std::snprintf(boot, sizeof(boot), "%08" PRIX32, bootId_);
        uint32_t token = 0;
        if (data.count != 3 || data.get("confirm") != confirmation || data.get("boot_id") != boot ||
            !number(data.get("arm_token"), token) || token != generation_) reply.error = "INVALID";
        else if (pwmMode ? !localPwm_ : !localBench_) reply.error = "SAFE_MODE";
        else if (fault_) reply.error = "FAULT";
        else if (!pwmMode && !drive_.calibrated()) reply.error = "CALIBRATION_PENDING";
        else if (armGuard_ && !armGuard_()) reply.error = "PTZ_INTERLOCK";
        else if (drive_.arm(now) != drive::Request::Ok) reply.error = "INTERLOCK";
        else { armed_ = true; pwmArmed_ = pwmMode; pwmOwner_ = PwmOwner::None; armedAt_ = lastHeartbeat_ = now; recovery_.reset(); }
        event("ARM_STATUS", armed_ ? "armed=1" : "armed=0");
    } else if (name == "HEARTBEAT") {
        const auto permit = data.get("motion_permit");
        if (data.count != 1 || (permit != "0" && permit != "1")) reply.error = "INVALID";
        else if (permit == "0") { if (armed_) stop("PERMIT_REMOVED", false); }
        else if (!armed_) reply.error = "NOT_ARMED";
        else lastHeartbeat_ = now;
    } else if (name == "SET_WHEEL_SPEED") {
        int left = 0, right = 0;
        uint32_t lease = 0;
        if (data.count != 4 || data.get("valid") != "1" ||
            !number(data.get("left_mm_s"), left) || !number(data.get("right_mm_s"), right) ||
            !number(data.get("lease_ms"), lease) || !lease || lease > maxLeaseMs ||
            left < -maxWheelMmS || left > maxWheelMmS || right < -maxWheelMmS || right > maxWheelMmS)
            reply.error = "INVALID";
        else if (!armed_ || fault_) reply.error = "NOT_ARMED";
        else if (pwmArmed_) reply.error = "WRONG_MODE";
        else if (driveSequence_ == UINT32_MAX ||
                 drive_.velocity(now, ++driveSequence_, {left * .001f, right * .001f}, lease * 1000) != drive::Request::Ok)
            reply.error = "DRIVE_REJECTED";
        else { commandAt_ = now; leaseUs_ = lease * 1000; }
    } else if (name == "RECOVERY_REQUEST") {
        uint32_t rid = 0, frame = 0, age = 0;
        int direction = 0;
        if (data.count != 4 || !number(data.get("rid"), rid) || !number(data.get("frame"), frame) ||
            !number(data.get("age"), age) || !number(data.get("dir"), direction)) reply.error = "INVALID";
        else if (!localField_ || !armed_ || !pwmArmed_ || fault_ || pwmOwner_ == PwmOwner::Manual || now - armedAt_ >= fieldLimitUs())
            reply.error = "NOT_ARMED";
        else if (!recovery_.start(now, rid, direction, frame, age)) reply.error = "RECOVERY_REJECTED";
        else { commandAt_ = now; leaseUs_ = 0; }
    } else if (name == "RECOVERY_VISION_UPDATE") {
        uint32_t rid = 0, frame = 0, age = 0, vision = 0;
        int steer = 0;
        if (data.count != 5 || !number(data.get("rid"), rid) || !number(data.get("frame"), frame) ||
            !number(data.get("age"), age) || !number(data.get("vis"), vision) || !number(data.get("steer"), steer))
            reply.error = "INVALID";
        else if (!armed_ || !recovery_.update(now, rid, frame, age, vision, steer)) reply.error = "RECOVERY_REJECTED";
    } else if (name == "RECOVERY_CANCEL") {
        uint32_t rid = 0;
        if (data.count != 1 || !number(data.get("rid"), rid) || rid != recovery_.id() || !recovery_.active())
            reply.error = "RECOVERY_REJECTED";
        else stop("RECOVERY_CANCEL", false);
    } else if (name == "SET_MANUAL_PWM") {
        int left = 0, right = 0;
        uint32_t lease = 0;
        if (data.count != 3 || !number(data.get("left_pwm"), left) ||
            !number(data.get("right_pwm"), right) || !number(data.get("lease_ms"), lease) ||
            !lease || lease > maxLeaseMs || left < -int(drive_.pwmLimit()) ||
            right < -int(drive_.pwmLimit()) || left > drive_.pwmLimit() || right > drive_.pwmLimit() ||
            !drive_.manualRequestAllowed({left, right}, lease * 1000))
            reply.error = "INVALID";
        else if (!localField_ || !localPwm_ || !drive_.manualPwmAllowed()) reply.error = "SAFE_MODE";
        else if (!armed_ || fault_) reply.error = "NOT_ARMED";
        else if (!pwmArmed_) reply.error = "WRONG_MODE";
        else if (recovery_.active()) reply.error = "RECOVERY_OWNS_DRIVE";
        else if (pwmOwner_ == PwmOwner::Autonomous) reply.error = "WRONG_MODE";
        else if (drive_.manualPwm(now, {left, right}, lease * 1000) != drive::Request::Ok)
            reply.error = "DRIVE_REJECTED";
        else { pwmOwner_ = PwmOwner::Manual; commandAt_ = now; leaseUs_ = lease * 1000; }
    } else if (name == "SET_WHEEL_PWM") {
        int left = 0, right = 0;
        uint32_t lease = 0;
        if (data.count != 3 || !number(data.get("left_pwm"), left) ||
            !number(data.get("right_pwm"), right) || !number(data.get("lease_ms"), lease) ||
            !lease || lease > maxLeaseMs || ((!localField_) && (left < 0 || right < 0)) ||
            left < -drive::pivotReverseDuty || right < -drive::pivotReverseDuty ||
            left > drive_.pwmLimit() || right > drive_.pwmLimit())
            reply.error = "INVALID";
        else if (!armed_ || fault_) reply.error = "NOT_ARMED";
        else if (!pwmArmed_) reply.error = "WRONG_MODE";
        else if (recovery_.active()) reply.error = "RECOVERY_OWNS_DRIVE";
        else if (pwmOwner_ == PwmOwner::Manual) reply.error = "WRONG_MODE";
        else if (drive_.autonomousPwm(now, {left, right}, lease * 1000) != drive::Request::Ok)
            reply.error = "DRIVE_REJECTED";
        else if (!left && !right) stop("ZERO_PWM", false);
        else { pwmOwner_ = PwmOwner::Autonomous; commandAt_ = now; leaseUs_ = lease * 1000; }
    } else reply.error = "INVALID";

    if (reply.error) return error(reply.error);
    respond(session, id, "ACK", name, {});
    respond(session, id, "DONE", name, reply.done.data());
}

void MotionLink::telemetry(uint32_t now) {
    const auto& report = drive_.report();
    const auto& left = report.wheel[0];
    const auto& right = report.wheel[1];
    const uint32_t age = armed_ ? (now - lastHeartbeat_) / 1000 : 0;
    const uint32_t used = now - commandAt_;
    const uint32_t remain = used < leaseUs_ ? (leaseUs_ - used) / 1000 : 0;
    char payload[140];
    std::snprintf(payload, sizeof(payload),
                  "st=%s,ar=%u,tl=%d,tr=%d,ml=%d,mr=%d,pl=%d,pr=%d,hb=%" PRIu32
                  ",ms=%" PRIu32 ",fault=%s",
                  stateName(report.state), unsigned(armed_), mmPerSecond(left.target),
                  mmPerSecond(right.target), mmPerSecond(left.speed.magnitude), mmPerSecond(right.speed.magnitude),
                  left.pwm, right.pwm, age, remain, fault_ ? fault_ : faultName(report.fault));
    event("TELEMETRY", payload);
    std::snprintf(payload, sizeof(payload),
                  "nl=%" PRIu32 ",nr=%" PRIu32 ",dl=%" PRIu32 ",dr=%" PRIu32 ",vl=%u,vr=%u",
                  left.speed.count, right.speed.count, distanceMm(left.speed.distanceM),
                  distanceMm(right.speed.distanceM),
                  unsigned(left.speed.valid), unsigned(right.speed.valid));
    event("ENCODER_STATUS", payload);
}

void MotionLink::tick(uint32_t now) {
    if (armed_ && armGuard_ && !armGuard_()) stop("PTZ_INTERLOCK", true);
    if (armed_ && now - lastHeartbeat_ >= heartbeatLimitUs) stop("HEARTBEAT_LOST", true);
    if (armed_ && pwmArmed_ && localField_ && !recovery_.active()) {
        const bool manual = pwmOwner_ == PwmOwner::Manual;
        if ((manual || !mission_) && now - armedAt_ >= (manual ? manualRunLimitUs : fieldLimitUs()))
            stop(manual ? "MANUAL_LIMIT" : "FIELD_LIMIT", true);
    }
    drive_.tick(now);
    if (armed_ && recovery_.active()) {
        recovery_.tick(now);
        // The independently bounded recovery interval does not consume the
        // normal FIELD tracking budget. A completed recovery is counted once.
        if (recovery_.state() == drive::RecoveryState::Complete)
            armedAt_ += recovery_.elapsedMs(now) * 1000;
    }
    if (connected_ && session_[0] && (recovery_.state() != reportedRecovery_ ||
        (recovery_.active() && now - lastRecoveryStatus_ >= 100000))) {
        recoveryStatus(now);
    }
    if (armed_ && (recovery_.state() == drive::RecoveryState::Failed ||
                   recovery_.state() == drive::RecoveryState::FaultStop)) stop(recovery_.reason(), true);
    if (armed_ && drive_.report().state == DriveState::Fault) stop(faultName(drive_.report().fault), true);
    else if (armed_ && drive_.report().state != DriveState::Armed && drive_.report().state != DriveState::Running)
        stop("ARM_EXPIRED", false);
    if (connected_ && session_[0] && now - lastTelemetry_ >= telemetryPeriodUs) {
        lastTelemetry_ = now;
        telemetry(now);
    }
}

void MotionLink::recoveryStatus(uint32_t now) {
    reportedRecovery_ = recovery_.state();
    lastRecoveryStatus_ = now;
    if (reportedRecovery_ == drive::RecoveryState::Idle) return;
    char payload[140];
    std::snprintf(payload, sizeof(payload), "rid=%" PRIu32 ",st=%s,dir=%d,at=%u,ms=%" PRIu32
                  ",rev=%" PRIu32 ",rot=%" PRIu32 ",fwd=%" PRIu32 ",why=%s",
                  recovery_.id(), drive::recoveryStateName(reportedRecovery_), recovery_.direction(), recovery_.attempts(),
                  recovery_.elapsedMs(now), recovery_.reversePulses(), recovery_.rotatePulses(), recovery_.forwardPulses(), recovery_.reason());
    const char* name = reportedRecovery_ == drive::RecoveryState::Complete ? "RECOVERY_COMPLETE" :
        (reportedRecovery_ == drive::RecoveryState::Failed || reportedRecovery_ == drive::RecoveryState::FaultStop) ?
        "RECOVERY_FAILED" : "RECOVERY_STATUS";
    event(name, payload);
}
}
