#pragma once

class LimitSwitches {
public:
    virtual ~LimitSwitches() = default;
    virtual bool lowerActive() const = 0;
    virtual bool upperActive() const = 0;
};
