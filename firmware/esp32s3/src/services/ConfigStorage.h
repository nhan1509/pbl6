#pragma once
#include "config/Calibration.h"

namespace pbl6 {
enum class StorageRead { Ok, Missing, WrongSize, Error };

class CalibrationStore {
public:
    virtual ~CalibrationStore() = default;
    virtual StorageRead read(CalibrationRecord& record) = 0;
    virtual bool write(const CalibrationRecord& record) = 0;
};

enum class ConfigStatus { Uncalibrated, UnsupportedVersion, Invalid, StorageError, Calibrated };
const char* configStatusName(ConfigStatus status);

class ConfigStorage {
public:
    explicit ConfigStorage(CalibrationStore& store) : store_(store) {}
    ConfigStatus load(Calibration& output);
    // Explicit provisioning only. No write is performed at boot.
    bool save(const Calibration& data);

private:
    CalibrationStore& store_;
};
}
