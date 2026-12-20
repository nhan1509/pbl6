#include "../../firmware/esp32s3/src/ptz/PTZCommandHandler.h"
#include <iostream>

// Host test harness only. The time and injected inputs are outside Serial V1.
int main(int argc, char** argv) {
    if (argc != 2) return 1;
    pbl6::ptz::PTZCommandHandler endpoint(argv[1]);
    uint32_t now;
    unsigned flags;
    std::string frame;
    while (std::cin >> now >> flags && std::getline(std::cin, frame)) {
        if (!frame.empty()) frame = frame.substr(1) + "\n";
        pbl6::ptz::Inputs inputs{bool(flags & 1), bool(flags & 2), bool(flags & 4), bool(flags & 8)};
        std::cout << endpoint.step(now, inputs, frame) << std::endl;
    }
}
