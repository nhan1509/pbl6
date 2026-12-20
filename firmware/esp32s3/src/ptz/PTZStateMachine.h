#pragma once
namespace pbl6::ptz {
enum class State { BOOT, UNHOMED, HOMING, READY, MOVING, SETTLING, POSITION_REACHED, FAULT, ESTOP };

class PTZStateMachine {
    State state_ = State::BOOT;
public:
    State state() const { return state_; }
    bool busy() const {
        return state_ == State::HOMING || state_ == State::MOVING || state_ == State::SETTLING;
    }
    bool latched() const { return state_ == State::FAULT || state_ == State::ESTOP; }
    bool startUnreferenced() {
        if (state_ != State::UNHOMED) return false;
        state_ = State::MOVING;
        return true;
    }
    bool apply(State next) {
        if (next == State::ESTOP || (next == State::FAULT && state_ != State::ESTOP)
            || next == State::UNHOMED // boot, explicit reset, or stop
            || (next == State::HOMING && !busy() && !latched() && state_ != State::BOOT)
            || (next == State::READY && state_ == State::HOMING)
            || (next == State::MOVING && (state_ == State::READY || state_ == State::POSITION_REACHED))
            || (next == State::SETTLING && state_ == State::MOVING)
            || (next == State::POSITION_REACHED && state_ == State::SETTLING)) {
            state_ = next;
            return true;
        }
        return false;
    }
};

}
