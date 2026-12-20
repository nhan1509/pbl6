"""Manually armed, one-shot FIELD pivot verification with both wheels lifted."""

import argparse
import sys
from time import monotonic, sleep

from phase6_autonomous import NativeUsbTransport, OperatorPermit, SerialMode, SerialService, SerialState, emit


def wait_for(predicate, timeout):
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        if predicate():
            return True
        sleep(.01)
    return predicate()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial-port", required=True)
    parser.add_argument("--side", choices=("left", "right"), required=True)
    args = parser.parse_args()
    if not sys.stdin.isatty():
        parser.error("An interactive lifted-wheel confirmation is required")

    permit = OperatorPermit()
    duty = (-180, 180) if args.side == "left" else (180, -180)
    signed_seen = False
    stopped_at = None
    zero_seen = False
    stop_done = False

    def observe(event):
        nonlocal signed_seen, zero_seen, stop_done
        if event.get("done") == "STOP" and stopped_at is not None:
            stop_done = True
        if "telemetry" in event:
            telemetry = event["telemetry"]
            applied = telemetry["left_pwm"], telemetry["right_pwm"]
            signed_seen |= applied == duty
            if stopped_at is not None:
                zero_seen |= applied == (0, 0) and not telemetry["armed"]
        if "telemetry" in event or any(key in event for key in ("done", "nack", "reason")):
            emit(event)

    service = SerialService(NativeUsbTransport(args.serial_port), permit, SerialMode.PWM_FIELD,
                            logger=observe, allow_pivot=True)
    service.start()
    try:
        if not wait_for(lambda: service.state in (SerialState.LOCKED, SerialState.FAULT), 5):
            raise RuntimeError("Serial handshake unavailable")
        if service.state == SerialState.FAULT:
            if input("Type CLEAR_FAULT with motors stopped: ").strip() != "CLEAR_FAULT":
                return 1
            if not service.clear_fault() or not wait_for(lambda: service.state == SerialState.LOCKED, 1):
                raise RuntimeError("Cannot clear fault")
        if input(f"Both wheels lifted, cutoff ready. Type ARM PIVOT LIFTED to test {duty}: ").strip() != "ARM PIVOT LIFTED":
            return 1
        permit.fresh_until = monotonic() + 1
        permit.enabled.set()
        if not service.arm("FIELD") or not wait_for(lambda: service.state == SerialState.ARMED, .5):
            raise RuntimeError("ARM refused")
        end = monotonic() + .20
        permit.fresh_until = end + .04
        frame_id = 0
        while monotonic() < end and service.state == SerialState.ARMED:
            now = monotonic()
            frame_id += 1
            if not service.publish_pwm(frame_id, now, duty, now, valid_until=min(now + .085, end + .03)):
                break
            sleep(.025)
        stopped_at = monotonic()
        service.stop("pivot_bench_complete")
        permit.enabled.clear()
        wait_for(lambda: stop_done and zero_seen, .8)
        emit({"event": "pivot_bench_result", "side": args.side, "signed_pwm_observed": signed_seen,
              "stop_done": stop_done, "pwm_zero_confirmed": zero_seen})
        return 0 if signed_seen and stop_done and zero_seen else 1
    finally:
        permit.enabled.clear()
        service.stop("pivot_bench_exit")
        wait_for(lambda: service.state != SerialState.ARMED, .25)
        service.close()


if __name__ == "__main__":
    raise SystemExit(main())
