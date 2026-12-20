#pragma once
#include <array>
#include <cstddef>
#include "core/BootSequence.h"

namespace pbl6 {
class BootLogger {
public:
    void record(BootState state);
    void print(const BootResult& result) const;

private:
    std::array<BootState, 6> states_{};
    std::size_t count_ = 0;
};
}
