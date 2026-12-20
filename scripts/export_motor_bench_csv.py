"""Extract Phase 4 motor observations from a saved UART0 log."""

import argparse
import csv
from pathlib import Path


FIELDS = ("timestamp_uptime_us", "motor_id", "direction", "pwm", "pulse_count",
          "measured_rpm", "measured_velocity_mps", "supply_voltage_v", "elapsed_us", "result")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    rows = []
    for line in args.log.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        prefix, marker, record = line.partition("P4_CSV ")
        if marker:
            row = next(csv.reader([record]))
            if len(row) != len(FIELDS) or row[1] not in ("LEFT", "RIGHT") or row[2] not in ("FWD", "REV"):
                parser.error(f"Invalid record: {prefix}{marker}{record}")
            rows.append(row)
    if not rows:
        parser.error("No P4_CSV records in this log")
    with args.csv.open("x", newline="", encoding="utf-8") as output:
        writer = csv.writer(output)
        writer.writerow(FIELDS)
        writer.writerows(rows)
    print(f"{len(rows)} measurements exported")


if __name__ == "__main__":
    main()
