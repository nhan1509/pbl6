"""Read-only commissioning aid for the PTZ UART0 diagnostic stream."""
import argparse
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
LINE = re.compile(rb"PTZ_LIMIT_V1 us=(\d+) raw=([01]{2}) stable=([01?]{2}) edges=(\d+),(\d+)")
STAGES = (
    ("released", "Nhả cả hai công tắc"),
    ("min_pressed", "Nhấn và giữ riêng Z_MIN"),
    ("min_released", "Nhả Z_MIN"),
    ("max_pressed", "Nhấn và giữ riêng Z_MAX"),
    ("max_released", "Nhả Z_MAX"),
)


@dataclass(frozen=True)
class Sample:
    us: int
    raw: str
    stable: str
    edges: tuple

    @classmethod
    def parse(cls, line):
        match = LINE.fullmatch(line.rstrip(b"\r\n"))
        if not match:
            return None
        us, raw, stable, a, b = match.groups()
        if max(int(us), int(a), int(b)) > 0xffffffff:
            return None
        return cls(int(us), raw.decode(), stable.decode(), (int(a), int(b)))


def snapshot(port, timeout=5):
    port.reset_input_buffer()
    deadline = time.monotonic() + timeout
    previous = None
    while time.monotonic() < deadline:
        item = Sample.parse(port.read_until(b"\n", 256))
        if not item:
            continue
        if item.raw != item.stable:
            previous = None
            continue
        if (previous and item.stable == previous.stable and item.edges == previous.edges
                and 0 < (item.us - previous.us) % (1 << 32) <= 500000):
            return item
        previous = item
    raise TimeoutError("Không có hai mẫu ổn định. Kiểm tra COM debug, firmware và log boot.")


def assess(samples):
    if len(samples) != len(STAGES):
        raise ValueError("Thiếu mẫu")
    errors = []
    for index, (prev, current) in enumerate(zip(samples, samples[1:]), 1):
        label = STAGES[index][0]
        axis = 0 if index <= 2 else 1
        other = 1 - axis
        if current.stable[other] != prev.stable[other]:
            errors.append(f"{label}: kênh còn lại đổi mức, kiểm tra đấu chéo hoặc chập")
        if current.stable[axis] == prev.stable[axis]:
            errors.append(f"{label}: kênh cần kiểm tra không đổi mức")
        expected = (1, 0) if axis == 0 else (0, 1)
        if tuple(b - a for a, b in zip(prev.edges, current.edges)) != expected:
            errors.append(f"{label}: số cạnh bất thường, kiểm tra dội, thao tác lặp hoặc reset")
        if index in (2, 4) and current.stable != samples[0].stable:
            errors.append(f"{label}: chưa trở về mức ban đầu")
    result = {"result": "FAIL" if errors else "PASS", "errors": errors,
              "verified_physical_position": False, "motion_authorized": False}
    if not errors:
        result["pressed_levels"] = {"Z_MIN": int(samples[1].stable[0]), "Z_MAX": int(samples[3].stable[1])}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, help="USB-to-UART debug, ví dụ COM8")
    args = parser.parse_args()
    try:
        import serial
    except ImportError:
        parser.error("Cần pyserial. Dùng Python trong môi trường PlatformIO.")
    samples = []
    print("Chỉ đọc UART0. Ngắt nguồn cơ cấu, cố định tải và đóng monitor trước khi thử.")
    try:
        with serial.Serial(args.port, 115200, timeout=0.3) as port:
            for _, instruction in STAGES:
                input(f"----\n{instruction}. Nhấn Enter và giữ nguyên tới khi hiện kết quả... ")
                item = snapshot(port)
                samples.append(item)
                print(f"Z_MIN={item.stable[0]} Z_MAX={item.stable[1]} edges={item.edges}")
    except OSError as exc:
        parser.error(str(exc))
    report = assess(samples)
    now = datetime.now(timezone.utc)
    report.update(version=1, utc=now.isoformat(), port=args.port,
                  samples={key: asdict(item) for (key, _), item in zip(STAGES, samples)})
    folder = ROOT / "data/ptz_limits"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (now.strftime("%Y%m%dT%H%M%S%fZ") + ".json")
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("----", report["result"], *report["errors"], path, sep="\n")
    return int(bool(report["errors"]))


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    raise SystemExit(main())
