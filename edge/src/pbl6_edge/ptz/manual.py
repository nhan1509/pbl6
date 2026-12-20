"""Human command syntax for manual control of an unloaded camera head."""
import re


HELP = """arm             xác nhận cơ cấu không tải, dây và nguồn đã kiểm tra
60 120          đặt Pan 60°, Tilt 120°
pan 90          đặt riêng Pan
tilt 90         đặt riêng Tilt
z 512           chạy Z 512 half-step chiều dương
z -512          chạy Z 512 half-step chiều âm
cycle 25920     đảo chiều theo MAX/MIN, tối đa 25920 half-step
mm 50           đến Z 50 mm sau home
rel -10         giảm Z 10 mm sau home
preset 60 120 50 đặt Pan, Tilt, Z (mm) sau home
home            lấy mốc MIN, lùi rồi tiếp cận chậm
status          xem trạng thái
stop            dừng PTZ, thu hồi quyền
!               ngắt khẩn PTZ
clear           xóa lỗi sau khi kiểm tra và nhả hai công tắc
quit            dừng rồi thoát"""


def parse(text):
    parts = text.lower().split()
    if len(parts) == 1 and parts[0] in ("arm", "status", "stop", "!", "estop", "clear", "home", "quit", "help"):
        return ("estop" if parts[0] == "!" else parts[0]), ()
    if len(parts) == 2:
        first, second = parts
        if first in ("z", "cycle") and re.fullmatch(r"[+-]?[0-9]{1,5}", second):
            steps = int(second)
            if 1 <= abs(steps) <= (12960 if first == "z" else 25920):
                return first, (steps,)
        if first in ("mm", "rel") and re.fullmatch(r"[+-]?[0-9]{1,3}(?:\.[0-9]{1,3})?", second):
            if (-180 if first == "rel" else 0) <= float(second) <= 180:
                return first, (float(second),)
        angles = parts[1:] if first in ("pan", "tilt") else parts
        if all(re.fullmatch(r"[0-9]{1,3}", x) and int(x) <= 180 for x in angles):
            return ("pair" if len(angles) == 2 else first), tuple(map(int, angles))
    if len(parts) == 4 and parts[0] == "preset":
        _, angles = parse(" ".join(parts[1:3]))
        _, mm = parse("mm " + parts[3])
        if len(angles) == 2:
            return "preset", angles + mm
    raise ValueError("Dùng help. Góc 0..180, z ±1..12960, cycle ±1..25920, Z 0..180 mm.")


def command(name, values):
    from .jsonl import FIELDS
    kind = {"arm": "ARM_UNLOADED", "clear": "CLEAR_FAULT", "z": "STEPS",
            "mm": "Z", "rel": "Z"}.get(name, name.upper())
    wire = "PTZ_" + kind
    keys = ("delta_mm",) if name == "rel" else FIELDS[wire]
    return wire, dict(zip(keys, values))
