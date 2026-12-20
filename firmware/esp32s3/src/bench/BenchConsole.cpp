#include "bench/BenchConsole.h"
#include "bench/BenchConfig.h"
#include "config/HardwareProfile.h"
#include "navigation/LinePatternClassifier.h"
#include <charconv>
#include <cinttypes>
#include <cstdio>

namespace pbl6::bench {
namespace {
std::string_view token(std::string_view& text) {
    const auto start = text.find_first_not_of(' ');
    if (start == std::string_view::npos) {
        text = {};
        return {};
    }
    text.remove_prefix(start);
    const auto end = text.find(' ');
    const auto result = text.substr(0, end);
    text.remove_prefix(result.size());
    return result;
}

bool number(std::string_view word, uint32_t& value) {
    if (word.empty()) return false;
    const char* end = word.data() + word.size();
    const auto parsed = std::from_chars(word.data(), end, value);
    return parsed.ec == std::errc{} && parsed.ptr == end;
}

std::array<char, 5> bits(uint8_t mask) {
    std::array<char, 5> output{};
    for (unsigned i = 0; i < 4; ++i) output[i] = mask & (1U << (3U - i)) ? '1' : '0';
    return output;
}

const char* polarityName(Polarity polarity) {
    if (polarity == Polarity::High) return "HIGH";
    if (polarity == Polarity::Low) return "LOW";
    return "UNSET";
}

const char* motorName(MotorState state) {
    switch (state) {
        case MotorState::Locked: return "LOCKED";
        case MotorState::Armed: return "ARMED";
        case MotorState::Running: return "RUNNING";
        case MotorState::Fault: return "HAL_FAULT";
    }
    return "UNKNOWN";
}

const char* motorReply(MotorResult result) {
    switch (result) {
        case MotorResult::Ok: return "OK";
        case MotorResult::Locked: return "ERR NOT_ARMED";
        case MotorResult::Busy: return "ERR BUSY";
        case MotorResult::Invalid: return "ERR TEST_LIMIT DISARMED";
        case MotorResult::HardwareFault: return "ERR MOTOR_HAL_FAULT";
    }
    return "ERR INTERNAL";
}
}

void BenchConsole::begin(ConfigStatus config) {
    config_ = config;
    printStatus();
}

void BenchConsole::tick(uint32_t now) {
    switch (motor_.tick(now)) {
        case MotorTimeout::ArmExpired: emit_("motor=LOCKED reason=ARM_TIMEOUT"); break;
        case MotorTimeout::RunExpired: emit_("motor=LOCKED reason=TEST_TIMEOUT"); break;
        case MotorTimeout::StopFailed: emit_("motor=HAL_FAULT reason=STOP_FAILED"); break;
        case MotorTimeout::None: break;
    }
    if (now - lastSample_ >= encoderSampleMs) {
        lastSample_ = now;
        encoder_.sample(now);
    }
    if (now - lastMonitor_ < monitorIntervalMs || motor_.state() == MotorState::Armed ||
        motor_.state() == MotorState::Running) return;
    lastMonitor_ = now;
    if (monitor_ == Monitor::Line) printLine();
    if (monitor_ == Monitor::Encoder) printEncoder();
}

void BenchConsole::feed(char byte, uint32_t now) {
    // A single '!' bypasses even an invalid or overlong line.
    if (byte == '!') {
        length_ = 0;
        discard_ = true;
        monitor_ = Monitor::Off;
        emit_(motor_.stop() ? "motor=LOCKED reason=STOP" : "motor=HAL_FAULT reason=STOP_FAILED");
        return;
    }
    if (byte == '\r' || byte == '\n') {
        if (!discard_ && length_) dispatch({input_.data(), length_}, now);
        length_ = 0;
        discard_ = false;
    } else if (length_ == input_.size() || byte < 32 || byte > 126) {
        discard_ = true;
    } else if (!discard_) {
        input_[length_++] = byte;
    }
}

void BenchConsole::dispatch(std::string_view args, uint32_t now) {
    const auto command = token(args);
    if ((command == "STOP" || command == "MOTOR_DISARM") && token(args).empty()) {
        monitor_ = Monitor::Off;
        emit_(motor_.stop() ? "motor=LOCKED reason=OPERATOR" : "motor=HAL_FAULT reason=STOP_FAILED");
        return;
    }
    // Do not queue or run other work during a motor burst.
    if (motor_.state() == MotorState::Running) return;

    if (command == "MOTOR_TEST") {
        motorCommand(args, now);
        return;
    }
    const auto first = token(args);
    if (!token(args).empty()) {
        emit_("ERR ARGUMENT");
        return;
    }
    if (command == "HELP" && first.empty()) {
        emit_("HELP STATUS LINE_READ LINE_MONITOR ON|OFF LINE_POLARITY HIGH|LOW\n"
              "ENCODER_READ ENCODER_RESET STILL ENCODER_MONITOR ON|OFF LIMIT_READ\n"
              "MOTOR_ARM LIFTED MOTOR_TEST LEFT|RIGHT FWD|REV DUTY MS MOTOR_DISARM STOP (! immediate)");
    } else if (command == "STATUS" && first.empty()) {
        printStatus();
    } else if (command == "MOTOR_ARM" && first == "LIFTED") {
        if (monitor_ != Monitor::Off) {
            emit_("ERR TURN_MONITOR_OFF");
        } else {
            const auto result = motor_.arm(now);
            if (result == MotorResult::Ok) {
                char line[60];
                std::snprintf(line, sizeof(line), "motor=ARMED one_test window_ms=%" PRIu32, armWindowMs);
                emit_(line);
            } else {
                emit_(motorReply(result));
            }
        }
    } else if (motor_.state() == MotorState::Armed) {
        emit_("ERR DISARM_FIRST");
    } else if (command == "LINE_READ" && first.empty()) {
        printLine();
    } else if (command == "LINE_POLARITY" && (first == "HIGH" || first == "LOW")) {
        polarity_ = first == "HIGH" ? Polarity::High : Polarity::Low;
        printLine();
    } else if (command == "ENCODER_READ" && first.empty()) {
        encoder_.sample(now);
        printEncoder();
    } else if (command == "ENCODER_RESET" && first == "STILL") {
        if (encoder_.reset(now, motor_.state() == MotorState::Locked)) printEncoder();
        else emit_("ERR ENCODER_RESET_NEEDS_DISARM_AND_STABLE_COUNTS");
    } else if (command == "LIMIT_READ" && first.empty()) {
        printLimits();
    } else if ((command == "LINE_MONITOR" || command == "ENCODER_MONITOR") &&
               (first == "ON" || first == "OFF")) {
        monitor_ = first == "OFF" ? Monitor::Off : command == "LINE_MONITOR" ? Monitor::Line : Monitor::Encoder;
        emit_(monitor_ == Monitor::Off ? "monitor=OFF" : "monitor=ON");
    } else {
        emit_("ERR COMMAND_OR_ARGUMENT see HELP");
    }
}

void BenchConsole::motorCommand(std::string_view args, uint32_t now) {
    const auto wheel = token(args);
    const auto direction = token(args);
    const auto dutyArg = token(args);
    const auto durationArg = token(args);
    uint32_t duty = 0, duration = 0;
    if ((wheel != "LEFT" && wheel != "RIGHT") || (direction != "FWD" && direction != "REV") ||
        !number(dutyArg, duty) || duty > motorConfig.maxDuty || !number(durationArg, duration) ||
        !token(args).empty()) {
        motor_.stop();
        emit_("ERR MOTOR_TEST_ARGUMENT DISARMED");
        return;
    }
    const int signedDuty = direction == "FWD" ? int(duty) : -int(duty);
    const auto result = motor_.start(now, wheel == "LEFT" ? Wheel::Left : Wheel::Right, signedDuty, duration);
    if (result != MotorResult::Ok) {
        emit_(motorReply(result));
        return;
    }
    char line[120];
    std::snprintf(line, sizeof(line), "motor=RUNNING wheel=%s requested_direction=%s duty=%" PRIu32
                  "/1023 duration_ms=%" PRIu32, wheel == "LEFT" ? "LEFT" : "RIGHT",
                  direction == "FWD" ? "FWD" : "REV", duty, duration);
    emit_(line);
}

void BenchConsole::printLine() const {
    const uint8_t raw = line_.rawMask();
    const auto values = bits(raw);
    const auto observation = classifyLine(raw, polarity_);
    const auto normalized = bits(observation.normalized);
    char offset[32] = "NA";
    if (observation.hasOffset) std::snprintf(offset, sizeof(offset), "%+.2f", observation.offsetMm);
    char line[240];
    std::snprintf(line, sizeof(line), "LINE raw=%s normalized=%s polarity=%s pattern=%s offset_mm=%s\n"
                  "S1(GPIO%d)=%c S2(GPIO%d)=%c S3(GPIO%d)=%c S4(GPIO%d)=%c",
                  values.data(), polarity_ == Polarity::Unset ? "NA" : normalized.data(),
                  polarityName(polarity_), linePatternName(observation.pattern), offset,
                  board::line[0], values[0], board::line[1], values[1],
                  board::line[2], values[2], board::line[3], values[3]);
    emit_(line);
}

void BenchConsole::printEncoder() const {
    if (encoder_.status() != EncoderStatus::Ok) {
        emit_(encoder_.status() == EncoderStatus::CounterExhausted ?
              "ENCODER status=COUNTER_EXHAUSTED" : "ENCODER status=UNAVAILABLE");
        return;
    }
    const auto total = encoder_.total();
    const auto run = encoder_.sinceReset();
    char line[230];
    std::snprintf(line, sizeof(line), "ENCODER status=OK total_left=%" PRIu32 " total_right=%" PRIu32
                  " run_left=%" PRIu32 " run_right=%" PRIu32 " nominal_left_mm=%.2f nominal_right_mm=%.2f",
                  total.leftPulses, total.rightPulses, run.leftPulses, run.rightPulses,
                  run.leftPulses * profile::LEFT_MM_PER_PULSE, run.rightPulses * profile::RIGHT_MM_PER_PULSE);
    emit_(line);
}

void BenchConsole::printLimits() const {
    const bool lowerLevel = lower_.rawLevel(), upperLevel = upper_.rawLevel();
    char line[160];
    std::snprintf(line, sizeof(line),
                  "LIMIT NC_PULLUP Z_MIN(GPIO%d)=%s/%s Z_MAX(GPIO%d)=%s/%s",
                  board::limits[0], lowerLevel ? "HIGH" : "LOW", lower_.active(lowerLevel) ? "ACTIVE" : "INACTIVE",
                  board::limits[1], upperLevel ? "HIGH" : "LOW", upper_.active(upperLevel) ? "ACTIVE" : "INACTIVE");
    emit_(line);
}

void BenchConsole::printStatus() const {
    char line[205];
    std::snprintf(line, sizeof(line), "mode=BENCH motor=%s configuration=%s geometry=%s lookahead_mm=%.0f "
                  "line_polarity=%s max_duty=%" PRIu32 "/1023 max_test_ms=%" PRIu32,
                  motorName(motor_.state()), configStatusName(config_), profile::GEOMETRY_STATUS,
                  profile::LINE_SENSOR_OFFSET_MM, polarityName(polarity_), motorConfig.maxDuty, maxRunMs);
    emit_(line);
}
}
