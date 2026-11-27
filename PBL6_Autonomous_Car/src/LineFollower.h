#pragma once
#include <Arduino.h>
#include "../include/Config.h"

class LineFollower {
public:
  enum class Mode { STOPPED, FOLLOWING, MOTOR_TEST };
  struct Status {
    Mode mode;
    uint8_t rawHigh, line;
    bool blackHigh, motorReady;
    int base, left, right;
    float position;
    const char *action;
  };
  void begin();
  void tick();
  void command(const char *text);
  Status status() const;
  static bool validLine(uint8_t mask);
  static float position(uint8_t mask);

private:
  Mode mode_ = Mode::STOPPED;
  bool blackHigh_ = config::DEFAULT_BLACK_HIGH;
  bool motorReady_ = false;
  bool streaming_ = true;
  uint8_t rawHigh_ = 0, previousRaw_ = 0, stableHigh_ = 0;
  uint32_t changedAt_[config::LINE_COUNT] = {};
  uint8_t lastLine_ = 0;
  bool centerGap_ = false;
  uint32_t gapStarted_ = 0;
  uint32_t lastControl_ = 0, lastDebug_ = 0, testStarted_ = 0;
  int base_ = config::DEFAULT_BASE_PWM, left_ = 0, right_ = 0;
  int nominalLeft_ = 0, nominalRight_ = 0;
  bool boostLeft_ = false, boostRight_ = false;
  uint32_t boostLeftSince_ = 0, boostRightSince_ = 0;
  float error_ = 0, derivative_ = 0;
  const char *action_ = "STOPPED";
  char commandBuffer_[24] = {};
  uint8_t commandLength_ = 0;
  bool commandOverflow_ = false;
  uint32_t lastByte_ = 0;
  uint8_t readHigh() const;
  uint8_t lineMask() const;
  void updateSensors(uint32_t now);
  void pollSerial(uint32_t now);
  void dispatchSerial();
  void follow(uint32_t elapsed);
  void stop(const char *reason);
  void drive(int left, int right, bool allowBoost = true);
  void smoothDrive(int left, int right, bool allowBoost = true);
  static int startBoost(int target, int previous, bool allowed, uint32_t now,
                        bool &active, uint32_t &since);
  void setWheel(uint8_t enable, uint8_t a, uint8_t b, int pwm, bool inverted);
  void printDebug();
  static int runningPWM(int pwm);
  static int ramp(int current, int target);
};
