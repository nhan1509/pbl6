"""One operator-approved SG90 Pan test, no actuator retries."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from time import monotonic, sleep

ROOT = Path(__file__).resolve().parents[1]
REPLY = re.compile(
    rb"PAN_V1 event=(\w+) state=(\w+) reason=([A-Z_ ]+) pin=(\d+) released=([01]) "
    rb"pwm=([01]) us=(\d+) target=(\d+) verified=0"
)
# Mandatory center initialization, followed by the two nominal SG90 targets.
TARGETS = ((None, 1472), (0, 544), (180, 2400))
STEPS = tuple(pulse for _, pulse in TARGETS)


class BenchError(RuntimeError):
    pass


class DeviceFault(BenchError):
    def __init__(self, line, fields):
        super().__init__(line.decode("ascii"))
        event, state, reason, pin, _, pwm, pulse, target = fields
        self.state = state.decode("ascii")
        self.reason = reason.decode("ascii")
        self.off = (event in (b"STOP", b"STATUS") and pin == b"1" and
                    (pwm, pulse, target) == (b"0", b"0", b"0") and reason != b"IO")


def send(port, cmd):
    raw = (cmd + "\n").encode("ascii")
    if port.write(raw) != len(raw):
        raise BenchError("Gửi lệnh chưa đủ byte")


def receive(port, seconds=1.5):
    deadline = monotonic() + seconds
    pending = bytearray()
    while monotonic() < deadline:
        # A pyserial timeout may return just the first part of a UART line.
        pending.extend(port.read_until(b"\n", 256 - len(pending)))
        if not pending.endswith(b"\n"):
            if len(pending) >= 256:
                raise BenchError("Dòng UART vượt 256 byte")
            continue
        line = bytes(pending[:-1]).removesuffix(b"\r")
        pending.clear()
        if line.startswith(b"ERR "):
            raise BenchError(line.decode("ascii", errors="replace"))
        if not line.startswith(b"PAN_V1 "):
            continue
        match = REPLY.fullmatch(line)
        if not match:
            raise BenchError(f"Bản tin Pan sai định dạng ({len(line)} byte, đầu dòng {line[:32]!r})")
        event, state, reason, pin, released, pwm, pulse, target = match.groups()
        if state in (b"LOCKED", b"ESTOP", b"FAULT"):
            raise DeviceFault(line, match.groups())
        return event, state, reason, int(pin), int(released), int(pwm), int(pulse), int(target)
    if pending:
        raise BenchError(f"Hết hạn khi đang nhận dòng UART ({len(pending)} byte, chưa có LF)")
    return None


def ready(port):
    # Opening CH343 may reset the board. Only STATUS is safe to repeat.
    port.reset_input_buffer()
    for _ in range(6):
        send(port, "STATUS")
        reply = receive(port, 0.5)
        if not reply or reply[0] != b"STATUS":
            continue
        if reply[1] != b"IDLE" or reply[3] != 1 or reply[5:] != (0, 0, 0):
            raise BenchError("Sai profile hoặc PWM chưa tắt")
        if reply[4]:
            return
        sleep(0.06)  # Allow the bench's 50 ms released-input check to finish.
    raise BenchError("Chưa sẵn sàng. Kiểm tra n8r2_pan_bench, COM8 và nhả cả hai limit.")


def expect(port, event, state, pulse, target):
    reply = receive(port, 3.5 if event == b"DONE" else 1.5)
    if (not reply or reply[:2] != (event, state) or reply[3:] !=
            (1, 1, int(pulse != 0), pulse, target)):
        raise BenchError(f"Thiếu hoặc sai phản hồi {event.decode()}")


def run(port, record):
    try:
        return _sequence(port, record)
    except DeviceFault as exc:
        record.update(firmware_state=exc.state, firmware_reason=exc.reason, pwm_off_confirmed=exc.off)
        raise


def emergency_stop(port, record):
    """Best effort only. Do not replace the original error or repeat a movement."""
    try:
        send(port, "!")
        end = monotonic() + 1
        while monotonic() < end:
            try:
                if receive(port, end - monotonic()) is None:
                    return
            except DeviceFault as fault:
                if fault.state == "ESTOP" and fault.off:
                    record.update(pwm_off_confirmed=True, firmware_state=fault.state,
                                  firmware_reason=fault.reason)
                    return
            except BenchError:
                # A pending command may have produced an error before the stop.
                continue
    except (OSError, BenchError, KeyboardInterrupt):
        return


def _sequence(port, record):
    ready(port)
    print("Pan GPIO1 sẵn sàng. Khởi tạo giữa, thử 0° → 180° rồi tắt PWM.")
    print("Ctrl+C để ngắt khẩn. Nếu kẹt hoặc rung mạnh, ngắt nguồn Pan ngay.")
    if input("Gõ y rồi Enter để chạy, phím khác để hủy: ").strip().lower() != "y":
        record.update(stop_reason="CANCELLED", pwm_off_confirmed=True)
        return False
    previous = 0
    try:
        send(port, "ARM PAN")
        expect(port, b"ARM", b"ARMED", 0, 0)
        for angle, pulse in TARGETS:
            record["last_requested_us"] = pulse
            send(port, f"PAN {pulse}")
            expect(port, b"ACCEPTED", b"RAMPING", previous, pulse)
            expect(port, b"DONE", b"HOLDING", pulse, pulse)
            previous = pulse
            record["commanded_us"].append(pulse)
            if angle is not None:
                record.setdefault("requested_angles_deg", []).append(angle)
                print(f"Pan mục tiêu {angle}°", flush=True)
        send(port, "STOP")
        expect(port, b"STOP", b"IDLE", 0, 0)
        record["pwm_off_confirmed"] = True
    except (KeyboardInterrupt, EOFError, OSError, BenchError) as exc:
        # Preserve an already latched, de-energized MCU fault and its original cause.
        if isinstance(exc, DeviceFault) and exc.off:
            raise
        emergency_stop(port, record)
        raise
    return len(record["commanded_us"]) == len(STEPS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    args = parser.parse_args()
    try:
        import serial
    except ImportError:
        parser.error("Cần pyserial. Dùng Python của PlatformIO.")
    print("Chỉ thử SG90 Pan đã tháo tải. Giữ Z và bánh xe ngắt nguồn.")
    now = datetime.now(timezone.utc)
    record = dict(version=1, utc=now.isoformat(), port=args.port, commanded_us=[],
                  verified_physical=False, pwm_off_confirmed=False, result="ABORTED")
    try:
        with serial.Serial(args.port, 115200, timeout=0.1, write_timeout=0.3) as port:
            completed = run(port, record)
        print("Đã hủy trước khi bật PWM." if not completed else "Firmware đã xác nhận PWM tắt.")
        if completed:
            record["result"] = "COMMANDS_COMPLETED"
    except (OSError, BenchError, KeyboardInterrupt, EOFError) as exc:
        record["error"] = str(exc) or type(exc).__name__
        print("Đã ngắt phiên.", str(exc))
        if record.get("firmware_reason") in ("ERR DELTA", "ERR RANGE"):
            print("Kiểm tra đã nạp bản n8r2_pan_bench hỗ trợ 0° và 180°.")
        if record["pwm_off_confirmed"]:
            print("Firmware báo PWM đã tắt. Ngắt nguồn Pan, kiểm tra nguyên nhân rồi nhấn RESET trên bo.")
        else:
            print("Chưa xác nhận PWM tắt. Ngắt nguồn servo và kiểm tra trước khi chạy lại.")
    folder = ROOT / "data/ptz_pan"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (now.strftime("%Y%m%dT%H%M%S%fZ") + ".json")
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    print("----", record["result"], path, sep="\n")
    return int(record["result"] != "COMMANDS_COMPLETED")


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    raise SystemExit(main())
