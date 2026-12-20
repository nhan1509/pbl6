#pragma once
#include <stddef.h>
#include <stdint.h>
#include <string.h>

namespace serial_v1 {
constexpr size_t max_frame = 192;

inline uint16_t crc16(const char* data, size_t size) {
    uint16_t crc = 0xFFFF;
    for (size_t index = 0; index < size; ++index) {
        crc ^= static_cast<uint16_t>(static_cast<uint8_t>(data[index])) << 8;
        for (uint8_t bit = 0; bit < 8; ++bit) {
            crc = (crc & 0x8000) ? (crc << 1) ^ 0x1021 : crc << 1;
        }
    }
    return crc;
}

inline bool upper(char ch) { return ch >= 'A' && ch <= 'Z'; }
inline bool lower(char ch) { return ch >= 'a' && ch <= 'z'; }
inline bool digit(char ch) { return ch >= '0' && ch <= '9'; }
inline bool letter(char ch) { return upper(ch) || lower(ch); }

struct Field {
    const char* data;
    size_t size;
    bool equals(const char* expected) const {
        return size == strlen(expected) && memcmp(data, expected, size) == 0;
    }
};

inline bool valid_payload(Field field) {
    size_t start = 0;
    while (start < field.size) {
        size_t equals = start;
        if (!letter(field.data[start]) && field.data[start] != '_') return false;
        while (equals < field.size && field.data[equals] != '=') {
            const char ch = field.data[equals++];
            if (!letter(ch) && !digit(ch) && ch != '_') return false;
        }
        if (equals + 1 >= field.size) return false;
        for (size_t prior = 0; prior < start;) {
            size_t key_end = prior;
            while (field.data[key_end] != '=') ++key_end;
            if (key_end - prior == equals - start &&
                memcmp(field.data + prior, field.data + start, equals - start) == 0) return false;
            while (field.data[prior++] != ',') {}
        }
        size_t end = equals + 1;
        while (end < field.size && field.data[end] != ',') {
            const char ch = field.data[end++];
            if (!letter(ch) && !digit(ch) && ch != '_' && ch != '.' && ch != '-') return false;
        }
        if (end == equals + 1 || (end + 1 == field.size && field.data[end] == ',')) return false;
        start = end + 1;
    }
    return true;
}

inline bool validate(const char* data, size_t size) {
    if (size < 6 || size > max_frame || data[size - 1] != '\n' || data[size - 6] != '|') {
        return false;
    }
    constexpr char hex[] = "0123456789ABCDEF";
    const size_t body_size = size - 6;
    const uint16_t crc = crc16(data, body_size);
    for (uint8_t index = 0; index < 4; ++index) {
        if (data[body_size + index + 1] != hex[(crc >> (12 - 4 * index)) & 15]) return false;
    }

    Field fields[6]{};
    size_t start = 0;
    uint8_t count = 0;
    for (size_t index = 0; index <= body_size; ++index) {
        if (index != body_size && data[index] != '|') continue;
        if (count == 6) return false;
        fields[count++] = {data + start, index - start};
        start = index + 1;
    }
    if (count != 6 || !fields[0].equals("V1") || fields[1].size != 16) return false;
    for (size_t index = 0; index < fields[1].size; ++index) {
        const char ch = fields[1].data[index];
        if (!digit(ch) && !(ch >= 'a' && ch <= 'f') && !(ch >= 'A' && ch <= 'F')) return false;
    }
    if (fields[2].size == 0 || fields[2].size > 10) return false;
    uint32_t id = 0;
    for (size_t index = 0; index < fields[2].size; ++index) {
        const char ch = fields[2].data[index];
        if (!digit(ch) || id > (UINT32_MAX - (ch - '0')) / 10) return false;
        id = id * 10 + (ch - '0');
    }
    const Field kind = fields[3];
    if (!kind.equals("CMD") && !kind.equals("ACK") && !kind.equals("DONE") &&
        !kind.equals("ERR") && !kind.equals("EVENT")) return false;
    const Field name = fields[4];
    if (!name.size || !upper(name.data[0])) return false;
    for (size_t index = 1; index < name.size; ++index) {
        const char ch = name.data[index];
        if (!upper(ch) && !digit(ch) && ch != '_') return false;
    }
    return valid_payload(fields[5]);
}

class FrameReader {
public:
    bool feed(char byte) {
        if (discard_) {
            discard_ = byte != '\n';
            return false;
        }
        if (byte == '\n') {
            buffer_[used_++] = byte;
            const bool valid = validate(buffer_, used_);
            last_size_ = valid ? used_ : 0;
            used_ = 0;
            return valid;
        }
        if (used_ == max_frame - 1) {
            used_ = 0;
            discard_ = true;
        } else {
            buffer_[used_++] = byte;
        }
        return false;
    }

    Field frame() const { return {buffer_, last_size_}; }
    void reset() { used_ = last_size_ = 0; discard_ = false; }

private:
    char buffer_[max_frame];
    size_t used_ = 0;
    size_t last_size_ = 0;
    bool discard_ = false;
};
}
