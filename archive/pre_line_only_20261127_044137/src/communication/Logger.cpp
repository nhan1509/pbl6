#include "communication/Logger.h"
#include "PinConfig.h"
#include <string.h>

namespace pbl6 {
using namespace config;
using namespace gpio;

void Logger::printSeparator() { println("--------------------------------------------------"); }

void Logger::beginLog(const char *title, LogLevel level) { groupEnabled_ = (int)level >= (int)minimum_; printSeparator(); printf("[%s]\n", title); }

void Logger::endLog() { printSeparator(); groupEnabled_ = true; }

void Logger::logMessage(const char *title, const char *message) {
  LogLevel level = strcmp(title, "WAIT") == 0 || strcmp(title, "LOCKED") == 0 ? LogLevel::WARN : LogLevel::INFO;
  log(level, title, message);
}

void Logger::logControlAction() {

  if (strcmp(logControlAction_lastPrinted, ctx_.controlAction) != 0 && millis() - logControlAction_lastPrintedAt >= 500) {
    beginLog("CONTROL", LogLevel::DEBUG);
    printf("MODE: %s\nLINE L5: %d%d%d%d%d\nACTION: %s\nPWM_LEFT: %d\nPWM_RIGHT: %d\nFRONT_DISTANCE: %.1f cm\n",
                  modeName(ctx_.mode), ctx_.stable.l, ctx_.stable.li, ctx_.stable.c, ctx_.stable.ri, ctx_.stable.r, ctx_.controlAction,
                  ctx_.currentLeft, ctx_.currentRight, ctx_.sonar[FRONT].raw);
    endLog();
    logControlAction_lastPrinted = ctx_.controlAction;
    logControlAction_lastPrintedAt = millis();
  }
}

const char * Logger::modeName(Mode m) {
  switch (m) {
    case MANUAL: return "MANUAL";
    case FOLLOW_LINE: return "FOLLOW_LINE";
    case CHECK_SIDES: return "CHECK_SIDES";
    case TURN_OUT: return "TURN_OUT";
    case OFFSET_OUT: return "OFFSET_OUT";
    case TURN_PARALLEL: return "TURN_PARALLEL";
    case BYPASS: return "BYPASS";
    case FORWARD_CLEAR: return "FORWARD_CLEAR";
    case TURN_IN: return "TURN_IN";
    case FIND_LINE: return "FIND_LINE";
    case ALIGN_HEADING: return "ALIGN_HEADING";
    case ALIGN_LINE: return "ALIGN_LINE";
    case ABORTED: return "ABORTED";
    default: return "UNKNOWN";
  }
}

void Logger::logStateChange(Mode from, Mode to, const char *reason) {
  beginLog("STATE CHANGE");
  printf("FROM: %s\nTO: %s\nREASON: %s\n", modeName(from), modeName(to), reason);
  endLog();
}

const char * Logger::motionContextName(MotionContext context) {
  switch (context) {
    case MotionContext::LINE_STRAIGHT: return "STRAIGHT";
    case MotionContext::GENTLE_LEFT: return "GENTLE_LEFT";
    case MotionContext::GENTLE_RIGHT: return "GENTLE_RIGHT";
    case MotionContext::SHARP_LEFT: return "SHARP_LEFT";
    case MotionContext::SHARP_RIGHT: return "SHARP_RIGHT";
    case MotionContext::LINE_RECOVERY: return "LINE_RECOVERY";
    case MotionContext::LINE_AMBIGUOUS: return "LINE_AMBIGUOUS";
    case MotionContext::AVOID_PRECISE: return "AVOID_PRECISE";
    default: return "IDLE";
  }
}

const char * Logger::wheelStatusName(WheelMotionStatus status) {
  switch (status) {
    case WheelMotionStatus::WHEEL_LOW_SPEED: return "LOW_SPEED";
    case WheelMotionStatus::WHEEL_ACCELERATING: return "ACCELERATING";
    case WheelMotionStatus::WHEEL_MOVING: return "MOVING";
    case WheelMotionStatus::WHEEL_STALL_SUSPECTED: return "STALL_SUSPECTED";
    case WheelMotionStatus::WHEEL_STALL_CONFIRMED: return "STALL_CONFIRMED";
    default: return "INTENTIONALLY_STOPPED";
  }
}

void Logger::log(LogLevel level,const char *title,const char *message) { beginLog(title,level); println(message); endLog(); }

}
