#include "services/ConfigStorage.h"

namespace pbl6 {
ConfigStatus ConfigStorage::load(Calibration& output) {
    output = {};
    CalibrationRecord record{};
    switch (store_.read(record)) {
        case StorageRead::Missing: return ConfigStatus::Uncalibrated;
        case StorageRead::WrongSize: return ConfigStatus::Invalid;
        case StorageRead::Error: return ConfigStatus::StorageError;
        case StorageRead::Ok: break;
    }
    if (record.magic != CalibrationRecord::magicValue) return ConfigStatus::Invalid;
    if (record.version != CalibrationRecord::schemaVersion) return ConfigStatus::UnsupportedVersion;
    if (!record.values.valid()) return ConfigStatus::Invalid;
    output = record.values;
    return ConfigStatus::Calibrated;
}

bool ConfigStorage::save(const Calibration& data) {
    if (!data.valid()) return false;
    CalibrationRecord record{};
    record.values = data;
    return store_.write(record);
}

const char* configStatusName(ConfigStatus status) {
    switch (status) {
        case ConfigStatus::Uncalibrated: return "UNCALIBRATED";
        case ConfigStatus::UnsupportedVersion: return "UNSUPPORTED_VERSION";
        case ConfigStatus::Invalid: return "INVALID";
        case ConfigStatus::StorageError: return "STORAGE_ERROR";
        case ConfigStatus::Calibrated: return "CALIBRATED";
    }
    return "INVALID";
}
}
