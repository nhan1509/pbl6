"""Run one bounded, manually confirmed Phase 6C PWM check on a lifted wheel."""

import argparse
import sys
from time import monotonic, sleep

from phase6_autonomous import emit
from pbl6_edge.communication.native_usb import NativeUsbTransport
from pbl6_edge.communication.serial_service import LIFTED_PWM_LIMIT, SerialMode, SerialService, SerialState


BURST_S = 3.0


class BurstPermit:
    def __init__(self):
        self.until = 0.0

    def permits_motion(self):
        return monotonic() < self.until


def run_wheel(transport, selected, pwm):
    permit = BurstPermit()
    opposite = 1 - selected
    duty = (pwm, 0) if selected == 0 else (0, pwm)
    session_lost = False
    handshaken = False
    stop_done = False
    stopped_telemetry = False
    encoder_after_stop = False
    saw_pwm = False
    wrong_wheel_pwm = False

    def observe(event):
        nonlocal session_lost, handshaken, stop_done, stopped_telemetry, encoder_after_stop
        nonlocal saw_pwm, wrong_wheel_pwm
        if event.get("done") == "HELLO":
            handshaken = True
        if event["serial_state"] == "DISCONNECTED" and event.get("reason") != "closed":
            session_lost |= handshaken
        if event.get("done") == "STOP":
            stop_done = True
        telemetry = event.get("telemetry")
        if telemetry is not None:
            applied = telemetry["left_pwm"], telemetry["right_pwm"]
            if applied[selected] == pwm:
                saw_pwm = True
            wrong_wheel_pwm |= applied[opposite] != 0
            if stop_done and not telemetry["armed"] and applied == (0, 0):
                stopped_telemetry = True
        if stopped_telemetry and "encoder" in event:
            encoder_after_stop = True
        if telemetry or event.get("done") or event.get("nack") or event.get("reason"):
            emit(event)

    service = SerialService(transport, permit, SerialMode.PWM_LIFTED, logger=observe)

    def poll_until(ready, seconds):
        deadline = monotonic() + seconds
        while monotonic() < deadline and not session_lost:
            service.step(monotonic())
            if ready():
                return True
            sleep(.01)
        return False

    try:
        if not poll_until(lambda: service.state in (SerialState.LOCKED, SerialState.FAULT)
                          and service.telemetry and service.encoder, 4):
            raise RuntimeError("No fresh HELLO, telemetry or encoder snapshot")
        if (service.state != SerialState.LOCKED or wrong_wheel_pwm or service.telemetry["fault"] != "NONE"
                or service.telemetry["armed"] or service.telemetry["left_pwm"] or service.telemetry["right_pwm"]):
            raise RuntimeError("Expected a fault-free, locked MCU with PWM zero")
        channels = ("left", "right")
        if not all(service.encoder.get(f"{channel}_valid") for channel in channels):
            raise RuntimeError("Both encoder channels must report valid")
        before = tuple(service.encoder[f"{channel}_count"] for channel in channels)
        # Budget the ARM exchange separately. The actual output window starts
        # only after ARM DONE and is never extended by incoming packets.
        permit.until = monotonic() + .5
        if not service.arm("LIFTED") or not poll_until(lambda: service.state == SerialState.ARMED, .5):
            raise RuntimeError("ARM_PWM refused or timed out")
        permit.until = monotonic() + BURST_S
        frame_id = 0
        while permit.permits_motion() and not session_lost and not wrong_wheel_pwm:
            now = monotonic()
            frame_id += 1
            if not service.publish_pwm(frame_id, now, duty, now):
                break
            service.step(now)
            if service.state != SerialState.ARMED:
                break
            sleep(.02)

        burst_completed = not permit.permits_motion() and service.state == SerialState.ARMED
        permit.until = 0.0
        service.stop("wheel_test_complete")
        if session_lost or not poll_until(lambda: encoder_after_stop, 1):
            raise RuntimeError("STOP and a fresh encoder snapshot could not be confirmed")
        counts = tuple(service.encoder[f"{channel}_count"] for channel in channels)
        delta = tuple(end - start for start, end in zip(before, counts))
        fault = service.telemetry["fault"]
        passed = (burst_completed and saw_pwm and not wrong_wheel_pwm and delta[selected] > 0 and delta[opposite] == 0
                  and fault == "NONE")
        emit({"event": "wheel_test_result", "result": "PASS" if passed else "FAIL",
              "target_pwm": duty, "encoder_delta": delta, "stop_confirmed": True, "fault": fault})
        return 0 if passed else 1
    finally:
        permit.until = 0.0
        service.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", choices=("LEFT", "RIGHT"), required=True)
    parser.add_argument("--pwm", type=int, default=190)
    parser.add_argument("--serial-port", required=True)
    args = parser.parse_args()
    if not 1 <= args.pwm <= LIFTED_PWM_LIMIT:
        parser.error(f"--pwm must be in 1..{LIFTED_PWM_LIMIT}")
    if not sys.stdin.isatty():
        parser.error("Use an interactive terminal for the lifted-wheel test")
    try:
        confirmation = input(f"Both wheels raised, load cutoff ready. {args.wheel} wheel only, "
                             f"PWM {args.pwm} for up to {BURST_S:g} s. Enter ARM PWM LIFTED: ")
        if confirmation.strip() != "ARM PWM LIFTED":
            return 2
        return run_wheel(NativeUsbTransport(args.serial_port), int(args.wheel == "RIGHT"), args.pwm)
    except KeyboardInterrupt:
        return 130
    except (EOFError, OSError, RuntimeError) as error:
        emit({"event": "wheel_test_failed", "reason": str(error)})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
