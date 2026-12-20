#pragma once

namespace pbl6 {
enum class Actuator { Drive, Pan, Tilt, Z };

class MotionPermit {
public:
    virtual ~MotionPermit() = default;
    virtual bool allows(Actuator) const { return false; }
};
}
