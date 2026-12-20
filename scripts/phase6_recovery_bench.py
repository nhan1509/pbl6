"""Explicitly armed, encoder-limited active recovery motor test on a lifted chassis."""

import argparse
import sys
from threading import Thread
from time import monotonic, sleep

from phase6_autonomous import NativeUsbTransport, OperatorPermit, SerialMode, SerialService, SerialState, emit
from phase6_pivot_bench import wait_for


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial-port", required=True)
    parser.add_argument("--side", choices=("left", "right"), required=True)
    args = parser.parse_args()
    if not sys.stdin.isatty():
        parser.error("Interactive lifted-wheel confirmation required")
    permit = OperatorPermit()
    stop_done = False
    zero_seen = False
    stopping = False

    def observe(event):
        nonlocal stop_done, zero_seen
        if stopping and event.get("done") in ("STOP", "E_STOP", "DISARM"):
            stop_done = True
        if stopping and "telemetry" in event:
            telemetry = event["telemetry"]
            zero_seen |= not telemetry["armed"] and telemetry["left_pwm"] == telemetry["right_pwm"] == 0
        if any(key in event for key in ("telemetry", "encoder", "done", "nack", "reason", "recovery_event")):
            emit(event)

    service = SerialService(NativeUsbTransport(args.serial_port), permit, SerialMode.PWM_FIELD,
                            logger=observe, allow_recovery=True)
    service.start()
    try:
        if not wait_for(lambda: service.state in (SerialState.LOCKED, SerialState.FAULT), 5):
            raise RuntimeError("Serial handshake unavailable")
        if service.state == SerialState.FAULT:
            if input("Type CLEAR_FAULT with motors stopped: ").strip() != "CLEAR_FAULT":
                return 1
            if not service.clear_fault() or not wait_for(lambda: service.state == SerialState.LOCKED, 1):
                raise RuntimeError("Cannot clear fault")
        if input("Both wheels lifted, cutoff ready. Type ARM RECOVERY LIFTED: ").strip() != "ARM RECOVERY LIFTED":
            return 1

        def console():
            for line in sys.stdin:
                command = line.strip().upper()
                if command in ("STOP", "E_STOP", "DISARM"):
                    permit.enabled.clear()
                    service.stop("operator", command)

        Thread(target=console, daemon=True).start()
        permit.fresh_until = monotonic() + .6
        permit.enabled.set()
        if not service.arm("FIELD") or not wait_for(lambda: service.state == SerialState.ARMED, .5):
            raise RuntimeError("ARM refused")
        # Brief forward movement verifies encoder activity before requesting recovery.
        frame_id = 0
        deadline = monotonic() + .45
        while monotonic() < deadline and service.state == SerialState.ARMED and permit.enabled.is_set():
            now = monotonic()
            permit.fresh_until = now + .15
            frame_id += 1
            service.publish_pwm(frame_id, now, (180, 180), now, valid_until=now + .15)
            if (service.encoder.get("left_valid") and service.encoder.get("right_valid")
                    and service.telemetry.get("state") == "RUNNING"):
                break
            sleep(.03)
        else:
            raise RuntimeError("Forward encoder verification failed")
        now = monotonic()
        frame_id += 1
        if not service.request_recovery(1, 1 if args.side == "left" else -1, frame_id, now, now):
            raise RuntimeError("Recovery request refused")
        deadline = now + 15.3
        while monotonic() < deadline and service.recovery_active and service.state == SerialState.ARMED and permit.enabled.is_set():
            now = monotonic()
            permit.fresh_until = now + .15
            frame_id += 1
            state = service.recovery_status.get("st")
            # Explicit bench-only simulated Vision values, never used in FIELD.
            code = 2 if state == "RECOVERY_ALIGN" else 1 if state in ("RECOVERY_VERIFY", "RECOVERY_FORWARD") else 0
            service.publish_recovery_vision(frame_id, now, now, code, 0)
            sleep(.033)
        recovery_result = dict(service.recovery_status)
        stopping = True
        service.stop("recovery_bench_complete")
        permit.enabled.clear()
        wait_for(lambda: stop_done and zero_seen, .8)
        emit({"event": "recovery_bench_result", "side": args.side, "recovery_status": recovery_result,
              "stop_done": stop_done, "pwm_zero_confirmed": zero_seen})
        return 0 if recovery_result.get("st") == "RECOVERY_COMPLETE" and stop_done and zero_seen else 1
    finally:
        permit.enabled.clear()
        service.stop("recovery_bench_exit")
        wait_for(lambda: service.state != SerialState.ARMED, .25)
        service.close()


if __name__ == "__main__":
    raise SystemExit(main())
