#include "control/WheelControl.h"
#include <algorithm>
#include <cmath>

namespace pbl6::drive {
SpeedSample WheelSpeed::observe(uint32_t now, WheelCounterSample input, float scale,
                               const SpeedSettings& settings) {
    SpeedSample result;
    result.count = input.count;
    if (haveCount_ && input.count < lastCount_) {
        reset();
        return result;
    }
    if (!haveCount_) {
        windowStart_ = started_ = lastSample_ = now;
        windowCount_ = lastCount_ = input.count;
        haveCount_ = true;
    }
    if (input.edge.valid && input.edge.edges != edgeSequence_ &&
        now - input.edge.lastUs < settings.zeroTimeoutUs) {
        edgeSequence_ = input.edge.edges;
        haveEdge_ = true;
        lastEdge_ = input.edge.lastUs;
        period_ = input.edge.periodUs <= settings.zeroTimeoutUs ? input.edge.periodUs : 0;
    } else if (input.count != lastCount_) {
        if (input.count - lastCount_ == 1 && haveEdge_) period_ = now - lastEdge_;
        else period_ = 0;
        haveEdge_ = true;
        lastEdge_ = now;
    }
    lastCount_ = input.count;
    const auto elapsed = now - windowStart_;
    if (elapsed >= settings.countWindowUs) {
        const auto delta = input.count - windowCount_;
        useCounting_ = delta >= 3;
        countingRate_ = static_cast<float>(delta) * 1e6f / elapsed;
        windowStart_ = now;
        windowCount_ = input.count;
    }
    result.periodUs = period_;
    result.ageUs = haveEdge_ ? now - lastEdge_ : UINT32_MAX;
    result.stationary = (haveEdge_ ? result.ageUs : now - started_) >= settings.zeroTimeoutUs;
    const float dt = (now - lastSample_) * 1e-6f;
    lastSample_ = now;
    if (scale <= 0 || !std::isfinite(scale)) return result;
    result.distanceM = input.count * scale;
    if (result.stationary) {
        haveFilter_ = false;
        haveEdge_ = false;
        filtered_ = 0;
        result.valid = true;
        result.confidence = 1;
        return result;
    }
    if (!haveEdge_ || (!period_ && !useCounting_)) return result;
    const float periodRate = period_ ? 1e6f / std::max(period_, result.ageUs) : countingRate_;
    const float raw = scale * (useCounting_ ? 0.75f * countingRate_ + 0.25f * periodRate : periodRate);
    const float alpha = dt / (dt + settings.filterSeconds);
    filtered_ = haveFilter_ ? filtered_ + alpha * (raw - filtered_) : raw;
    haveFilter_ = true;
    result.magnitude = filtered_;
    result.valid = true;
    result.confidence = useCounting_ ? 0.9f : (input.edge.valid ? 0.8f : 0.6f);
    return result;
}

namespace {
bool validCurve(const std::array<FeedforwardPoint, 4>& points, uint16_t cap) {
    float speed = 0, duty = 0;
    for (const auto& point : points) {
        if (!std::isfinite(point.speed) || !std::isfinite(point.duty) || point.speed <= speed ||
            point.duty <= 0 || point.duty < duty || point.duty > cap) return false;
        speed = point.speed;
        duty = point.duty;
    }
    return true;
}
}

bool validCalibration(const WheelCalibration& cal, uint16_t maxDuty, bool needReverse) {
    return std::isfinite(cal.effectivePulsesPerWheelTurn) && cal.effectivePulsesPerWheelTurn >= 1 &&
           std::isfinite(cal.kp) && cal.kp > 0 && std::isfinite(cal.ki) && cal.ki >= 0 &&
           cal.stallDuty > 0 && cal.stallDuty <= maxDuty && validCurve(cal.forward, maxDuty) &&
           (!needReverse || validCurve(cal.reverse, maxDuty));
}

float feedforward(const std::array<FeedforwardPoint, 4>& points, float speed) {
    if (speed <= 0) return 0;
    if (speed <= points.front().speed) return points.front().duty;
    for (unsigned i = 1; i < points.size(); ++i) {
        const auto a = points[i - 1], b = points[i];
        if (speed <= b.speed) return a.duty + (b.duty - a.duty) * (speed - a.speed) / (b.speed - a.speed);
    }
    return points.back().duty;
}

std::array<float, 2> differential(float v, float omega, float base, float maxSpeed) {
    const float half = omega * base * 0.5f;
    const float left = v - half, right = v + half;
    const float scale = std::max({1.0f, std::abs(left) / maxSpeed, std::abs(right) / maxSpeed});
    return {left / scale, right / scale};
}

float ramp(float current, float target, float accel, float seconds) {
    const float step = accel * seconds;
    if (current * target < 0) target = 0;
    return current + std::clamp(target - current, -step, step);
}

int WheelPI::step(float target, float speed, float dt, const WheelCalibration& cal, int cap) {
    if (!target) { reset(); return 0; }
    const float requested = std::abs(target);
    error_ = requested - speed;
    const float ff = feedforward(target > 0 ? cal.forward : cal.reverse, requested);
    const float base = ff + cal.kp * error_;
    const float nextI = std::clamp(integral_ + cal.ki * error_ * dt, -float(cap), float(cap));
    if ((base + nextI >= 0 || error_ > 0) && (base + nextI <= cap || error_ < 0)) integral_ = nextI;
    return (target > 0 ? 1 : -1) * static_cast<int>(std::lround(std::clamp(base + integral_, 0.0f, float(cap))));
}

bool StallMonitor::update(uint32_t now, float target, int applied, const SpeedSample& sample,
                         float scale, uint16_t dutyThreshold, bool accelerating,
                         uint32_t startupUs, uint32_t capUs) {
    const float speed = std::abs(target);
    if (speed <= 0 || std::abs(applied) < dutyThreshold) {
        reset();
        return false;
    }
    if (!active_) {
        active_ = true;
        since_ = lastPulse_ = now;
        lastCount_ = sample.count;
    }
    if (sample.count != lastCount_) {
        lastCount_ = sample.count;
        lastPulse_ = now;
    }
    const float periods = (accelerating ? 4.0f : 3.0f) * scale * 1e6f / speed;
    const auto timed = static_cast<uint32_t>(std::clamp(periods, 1.0f, float(capUs)));
    const auto limit = std::min(capUs, std::max(startupUs, timed));
    return now - lastPulse_ >= limit && (sample.ageUs >= limit || !sample.valid || sample.stationary);
}
}
