"""Validate the explicit Phase 1 layout for the 8 MiB board."""
import csv
import sys
from pathlib import Path

FLASH_BYTES = 0x800000
PARTITION_TABLE_END = 0x9000


def check_layout(path: Path) -> None:
    entries = []
    names = set()
    with path.open(encoding="utf-8", newline="") as stream:
        rows = csv.reader(line for line in stream if line.strip() and not line.lstrip().startswith("#"))
        for row in rows:
            name, kind, subtype, offset, size, flags = (field.strip() for field in row)
            start, length = int(offset, 0), int(size, 0)
            if kind not in {"app", "data"} or name in names or flags:
                raise ValueError(f"Invalid partition type, duplicate name, or flags: {name}")
            alignment = 0x10000 if kind == "app" else 0x1000
            if start < PARTITION_TABLE_END or start % alignment or length <= 0 or length % 0x1000:
                raise ValueError(f"Invalid offset, alignment or size: {name}")
            if start + length > FLASH_BYTES:
                raise ValueError(f"Partition exceeds flash: {name}")
            names.add(name)
            entries.append((start, start + length, name, kind, subtype))

    previous_end = PARTITION_TABLE_END
    for start, end, name, _, _ in sorted(entries):
        if start < previous_end:
            raise ValueError(f"Overlapping partition: {name}")
        previous_end = end
    types = {(name, kind, subtype) for _, _, name, kind, subtype in entries}
    if types != {("nvs", "data", "nvs"), ("factory", "app", "factory"),
                 ("coredump", "data", "coredump")}:
        raise ValueError("Expected NVS, one factory app and core dump")
    factory = next(entry for entry in entries if entry[2] == "factory")
    if factory[:2] != (0x10000, 0x3F0000):
        raise ValueError("Factory app must match the Phase 1 application offset and size")


if __name__ == "__main__":
    check_layout(Path(sys.argv[1]))
    print("8 MiB partition layout passed")
