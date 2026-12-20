#include "../../firmware/common/serial_frame.h"

#include <fstream>
#include <iostream>
#include <string>

int main(int argc, char** argv) {
    if (argc != 2 || serial_v1::crc16("123456789", 9) != 0x29B1) return 1;
    std::ifstream vectors(argv[1]);
    if (!vectors) return 2;
    serial_v1::FrameReader reader;
    std::string row, hello;
    unsigned count = 0;
    while (std::getline(vectors, row)) {
        if (!row.empty() && row.back() == '\r') row.pop_back();
        const size_t first = row.find('\t');
        const size_t second = row.find('\t', first + 1);
        if (first == std::string::npos || second == std::string::npos) return 3;
        const bool expected = row.substr(first + 1, second - first - 1) == "1";
        const std::string wire = row.substr(second + 1) + '\n';
        if (row.substr(0, first) == "hello") hello = wire;
        for (size_t index = 0; index + 1 < wire.size(); ++index) {
            if (reader.feed(wire[index])) return 4;
        }
        if (reader.feed('\n') != expected ||
            serial_v1::validate(wire.data(), wire.size()) != expected) {
            std::cerr << "Failed vector " << row.substr(0, first) << '\n';
            return 5;
        }
        ++count;
    }
    if (hello.empty()) return 6;
    for (char ch : std::string("V1|partial\n") + hello.substr(0, hello.size() - 1)) {
        if (reader.feed(ch)) return 7;
    }
    if (!reader.feed('\n')) return 8;
    std::cout << count << " shared Serial vectors passed\n";
}
