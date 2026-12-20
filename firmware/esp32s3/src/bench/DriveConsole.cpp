#include "bench/DriveConsole.h"
#include "config/DriveCalibration.h"
#include <charconv>
#include <cinttypes>
#include <cstdio>

namespace pbl6::bench {
namespace {
using namespace drive;
constexpr const char* states[] = {"BOOT", "IDLE_LOCKED", "ARMED", "BENCH_TEST", "RUNNING", "STOPPED", "FAULT"};
constexpr const char* faults[] = {"NONE", "BOOT_UNSAFE", "MOTOR_IO", "ENCODER_IO", "CONTROL_LATE",
                                  "LEASE_EXPIRED", "LEFT_STALL", "RIGHT_STALL"};
constexpr const char* replies[] = {"OK", "ERR NOT_ARMED", "ERR BUSY", "ERR ARGUMENT",
                                   "ERR CALIBRATION_PENDING", "ERR STALE_SEQUENCE"};

std::string_view token(std::string_view& input) {
    const auto begin = input.find_first_not_of(' ');
    if (begin == input.npos) { input = {}; return {}; }
    input.remove_prefix(begin);
    const auto result = input.substr(0, input.find(' '));
    input.remove_prefix(result.size());
    return result;
}

template<class T> bool number(std::string_view input, T& value) {
    if (input.empty()) return false;
    const auto end = input.data() + input.size();
    const auto parsed = std::from_chars(input.data(), end, value);
    return parsed.ec == std::errc{} && parsed.ptr == end;
}
}

void DriveConsole::feed(char byte, uint32_t now) {
    if (byte == '!') {
        length_ = 0;
        discard_ = true;
        drive_.stop();
        endSample(now, "STOPPED");
        status();
    } else if (byte == '\r' || byte == '\n') {
        if (!discard_ && length_) dispatch({line_.data(), length_}, now);
        length_ = 0;
        discard_ = false;
    } else if (length_ == line_.size() || byte < 32 || byte > 126) {
        discard_ = true;
    } else if (!discard_) {
        line_[length_++] = byte;
    }
}

void DriveConsole::dispatch(std::string_view args, uint32_t now) {
    const auto cmd = token(args);
    const auto group = token(args);
    if ((cmd == "STOP" || cmd == "DISARM") && group.empty()) {
        drive_.stop();
        endSample(now, "STOPPED");
        status();
        return;
    }
    if (cmd == "STATUS" || cmd == "ENCODER_STATUS") {
        if (group.empty()) { status(); return; }
    } else if (cmd == "ARM" && group == "LIFTED" && token(args).empty()) {
        emit_(replies[unsigned(drive_.arm(now))]);
        return;
    } else if (cmd == "CLEAR_FAULT" && group.empty()) {
        emit_(drive_.clearFault() ? "OK LOCKED" : "ERR CLEAR_REJECTED");
        return;
    } else if (cmd == "ENCODER_RESET" && group == "STILL" && token(args).empty()) {
        emit_(drive_.resetEncoder(now) ? "OK ENCODER_ZERO" : "ERR NEED_STOPPED_STABLE_ENCODERS");
        return;
    } else if (cmd == "CALIBRATION_STATUS" && group.empty()) {
        char line[240];
        std::snprintf(line, sizeof(line), "calibration=%s version=%u pwm_hz=%" PRIu32
                      " pwm_bits=%u cap=%u ppr=%.2f,%.2f bench_start_pwm=%u bench_hold_pwm=%u",
                      drive_.calibrated() ? "VERIFIED" : "CALIBRATION_PENDING", drive::calibrationVersion,
                      config_.pwm.hz, unsigned(config_.pwm.bits), unsigned(config_.pwm.maxDuty),
                      config_.wheels[0].effectivePulsesPerWheelTurn, config_.wheels[1].effectivePulsesPerWheelTurn,
                      unsigned(config_.benchProfile.startDuty), unsigned(config_.benchProfile.holdDuty));
        emit_(line);
        return;
    } else if (cmd == "HELP" && group.empty()) {
        emit_("STATUS | ARM LIFTED | DISARM | STOP | ENCODER_STATUS | ENCODER_RESET STILL\n"
              "MOTOR_TEST LEFT|RIGHT FWD|REV DUTY MS [MV]\n"
              "MOTOR_PROFILE LEFT|RIGHT FWD|REV\n"
              "MOTOR_AB LEFT|RIGHT FWD|REV 5000|20000\n"
              "MOTOR_DUTY_AB LEFT|RIGHT FWD|REV 120|200\n"
              "SET_WHEEL_SPEED SEQ LEFT_MMPS RIGHT_MMPS MS | SET_BODY_SPEED SEQ MMPS MRADPS MS\n"
              "CALIBRATION_STATUS | CLEAR_FAULT | ! immediate STOP");
        return;
    } else if (cmd == "MOTOR_AB" || cmd == "MOTOR_DUTY_AB") {
        const auto direction = token(args);
        uint32_t setting = 0;
        if ((group == "LEFT" || group == "RIGHT") &&
            (direction == "FWD" || direction == "REV") && number(token(args), setting) && token(args).empty()) {
            const unsigned wheel = group == "LEFT" ? 0U : 1U;
            const int sign = direction == "FWD" ? 1 : -1;
            const bool dutyTest = cmd == "MOTOR_DUTY_AB";
            const auto result = dutyTest ? drive_.compareDuty(now, wheel, sign, setting)
                                         : drive_.compareFrequency(now, wheel, sign, setting);
            if (result == drive::Request::Ok) {
                const uint32_t hz = dutyTest ? config_.comparisonHz : setting;
                const auto duty = static_cast<int>(dutyTest ? setting : config_.benchProfile.startDuty);
                sample_ = {now, drive_.report().wheel[wheel].speed.count, 0, wheel,
                           sign * duty, true, 0, 0, hz};
            }
            emit_(replies[unsigned(result)]);
            return;
        }
    } else if (cmd == "MOTOR_PROFILE") {
        const auto direction = token(args);
        if ((group == "LEFT" || group == "RIGHT") &&
            (direction == "FWD" || direction == "REV") && token(args).empty()) {
            const unsigned wheel = group == "LEFT" ? 0U : 1U;
            const int sign = direction == "FWD" ? 1 : -1;
            const auto result = drive_.openProfile(now, wheel, sign);
            if (result == drive::Request::Ok)
                sample_ = {now, drive_.report().wheel[wheel].speed.count, 0, wheel,
                           sign * config_.benchProfile.holdDuty, true, config_.benchProfile.startDuty};
            emit_(replies[unsigned(result)]);
            return;
        }
    } else if (cmd == "MOTOR_TEST") {
        const auto direction = token(args);
        const auto dutyArg = token(args);
        const auto timeArg = token(args);
        const auto voltageArg = token(args);
        uint32_t duty = 0, ms = 0, voltage = 0;
        if ((group == "LEFT" || group == "RIGHT") && (direction == "FWD" || direction == "REV") &&
            number(dutyArg, duty) && duty > 0 && duty <= config_.pwm.maxDuty &&
            number(timeArg, ms) && ms <= config_.openLeaseUs / 1000 &&
            (voltageArg.empty() || number(voltageArg, voltage)) && token(args).empty()) {
            const unsigned wheel = group == "LEFT" ? 0U : 1U;
            const int signedDuty = int(duty) * (direction == "FWD" ? 1 : -1);
            const auto result = drive_.openLoop(now, wheel, signedDuty, ms * 1000);
            if (result == drive::Request::Ok)
                sample_ = {now, drive_.report().wheel[wheel].speed.count, voltage, wheel, signedDuty, true};
            emit_(replies[unsigned(result)]);
            return;
        }
    } else if (cmd == "SET_WHEEL_SPEED" || cmd == "SET_BODY_SPEED") {
        const auto a = token(args), b = token(args), duration = token(args);
        uint32_t sequence = 0, ms = 0;
        int first = 0, second = 0;
        if (number(group, sequence) && number(a, first) && number(b, second) &&
            number(duration, ms) && ms <= config_.speedLeaseUs / 1000 && token(args).empty()) {
            const auto result = cmd == "SET_WHEEL_SPEED"
                ? drive_.velocity(now, sequence, {first * .001f, second * .001f}, ms * 1000)
                : drive_.body(now, sequence, first * .001f, second * .001f, ms * 1000);
            emit_(replies[unsigned(result)]);
            return;
        }
    }
    emit_("ERR COMMAND_OR_ARGUMENT see HELP");
}

void DriveConsole::tick(uint32_t now) {
    drive_.tick(now);
    const auto state = drive_.report().state;
    if (sample_.active && state != drive::DriveState::BenchTest)
        endSample(now, state == drive::DriveState::Fault ? "FAULT" : "COMPLETE");
    bool profileChanged = false;
    if (sample_.active && sample_.startupDuty) {
        const auto pwm = drive_.report().wheel[sample_.wheel].pwm;
        profileChanged = pwm != sample_.lastPwm;
        sample_.lastPwm = pwm;
    }
    if (profileChanged || state != lastState_ || ((state == drive::DriveState::Running || state == drive::DriveState::BenchTest)
                                && now - lastLog_ >= 250000)) {
        lastState_ = state;
        lastLog_ = now;
        status();
    }
}

void DriveConsole::status() const {
    const auto& report = drive_.report();
    char group[600];
    const auto& l = report.wheel[0];
    const auto& r = report.wheel[1];
    std::snprintf(group, sizeof(group),
                  "PHASE 4 MOTOR CONTROL\n----------------------------------------\n"
                  "state=%s permit=%u loop_us=%" PRIu32 " fault=%s direction=INFERRED_FROM_PWM_ONLY\n"
                  "wheel,target_mps,ramped_mps,measured_abs_mps,valid,confidence,pwm,pulses,period_us,age_us,pi_error\n"
                  "L,%.4f,%.4f,%.4f,%u,%.2f,%d,%" PRIu32 ",%" PRIu32 ",%" PRIu32 ",%.4f\n"
                  "R,%.4f,%.4f,%.4f,%u,%.2f,%d,%" PRIu32 ",%" PRIu32 ",%" PRIu32 ",%.4f",
                  states[unsigned(report.state)], unsigned(report.permit), report.loopUs, faults[unsigned(report.fault)],
                  l.target, l.ramped, l.speed.magnitude, unsigned(l.speed.valid), l.speed.confidence, l.pwm,
                  l.speed.count, l.speed.periodUs, l.speed.ageUs, l.error,
                  r.target, r.ramped, r.speed.magnitude, unsigned(r.speed.valid), r.speed.confidence, r.pwm,
                  r.speed.count, r.speed.periodUs, r.speed.ageUs, r.error);
    emit_(group);
}

void DriveConsole::endSample(uint32_t now, const char* reason) {
    if (!sample_.active) return;
    const auto sample = sample_;
    sample_.active = false;
    const auto count = drive_.report().wheel[sample.wheel].speed.count;
    const auto delta = count >= sample.count ? count - sample.count : 0;
    const auto elapsed = now - sample.start;
    if (sample.comparisonHz) {
        char line[180];
        std::snprintf(line, sizeof(line), "P4_AB %" PRIu32 ",%s,%s,%" PRIu32 ",%d,%" PRIu32 ",%" PRIu32 ",%s",
                      sample.start, sample.wheel == 0 ? "LEFT" : "RIGHT", sample.duty > 0 ? "FWD" : "REV",
                      sample.comparisonHz, sample.duty > 0 ? sample.duty : -sample.duty, delta, elapsed, reason);
        emit_(line);
        return;
    }
    if (sample.startupDuty) {
        char line[185];
        std::snprintf(line, sizeof(line), "P4_PROFILE %" PRIu32 ",%s,%s,%u,%d,%" PRIu32 ",%" PRIu32 ",%s",
                      sample.start, sample.wheel == 0 ? "LEFT" : "RIGHT", sample.duty > 0 ? "FWD" : "REV",
                      unsigned(sample.startupDuty), sample.duty > 0 ? sample.duty : -sample.duty,
                      delta, elapsed, reason);
        emit_(line);
        return;
    }
    const auto ppr = config_.wheels[sample.wheel].effectivePulsesPerWheelTurn;
    char rpm[30] = {}, speed[30] = {}, voltage[24] = {}, line[180];
    if (ppr > 0 && elapsed) {
        const auto revPerSecond = 1e6f * delta / (elapsed * ppr);
        std::snprintf(rpm, sizeof(rpm), "%.4f", 60 * revPerSecond);
        std::snprintf(speed, sizeof(speed), "%.5f", 3.14159265f * config_.wheelDiameter * revPerSecond);
    }
    if (sample.voltageMv) std::snprintf(voltage, sizeof(voltage), "%.3f", sample.voltageMv * .001);
    std::snprintf(line, sizeof(line), "P4_CSV %" PRIu32 ",%s,%s,%d,%" PRIu32 ",%s,%s,%s,%" PRIu32 ",%s",
                  sample.start, sample.wheel == 0 ? "LEFT" : "RIGHT", sample.duty > 0 ? "FWD" : "REV",
                  sample.duty > 0 ? sample.duty : -sample.duty, delta, rpm, speed, voltage, elapsed, reason);
    emit_(line);
}
}
