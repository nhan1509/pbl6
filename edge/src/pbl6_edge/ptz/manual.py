"""Human command syntax for manual control of an unloaded camera head."""
import re


HELP = """arm             xác nhận cơ cấu không tải, dây và nguồn đã kiểm tra
pan 90          đặt riêng Pan
full 36         quãng đường tương đương 36 bước Arduino (72 half-step)
z 512           chạy Z 512 half-step chiều dương
z -512          chạy Z 512 half-step chiều âm
                trước HOME chỉ giới hạn số bước, chưa có vị trí tuyệt đối
cycle 21600     đảo chiều theo MAX/MIN, tối đa 21600 half-step
mm 50           đến Z 50 mm sau home
rel -10         giảm Z 10 mm sau home
preset 60 50    đặt Pan, Z (mm) sau home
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
        if first == "full" and re.fullmatch(r"[+-]?[0-9]{1,4}", second) and 1 <= abs(int(second)) <= 5400:
            return "z", (2 * int(second),)
        if first in ("z", "cycle") and re.fullmatch(r"[+-]?[0-9]{1,5}", second):
            steps = int(second)
            if 1 <= abs(steps) <= (10800 if first == "z" else 21600):
                return first, (steps,)
        if first in ("mm", "rel") and re.fullmatch(r"[+-]?[0-9]{1,3}(?:\.[0-9]{1,3})?", second):
            if (-150 if first == "rel" else 0) <= float(second) <= 150:
                return first, (float(second),)
        if first == "pan" and re.fullmatch(r"[0-9]{1,3}", second) and int(second) <= 180:
            return "pan", (int(second),)
    if len(parts) == 3 and parts[0] == "preset":
        _, pan = parse("pan " + parts[1])
        _, mm = parse("mm " + parts[2])
        return "preset", pan + mm
    raise ValueError("Dùng help. Góc 0..180, full ±1..5400, z ±1..10800, cycle ±1..21600, Z 0..150 mm.")


def command(name, values):
    from .jsonl import FIELDS
    kind = {"arm": "ARM_UNLOADED", "clear": "CLEAR_FAULT", "z": "STEPS",
            "mm": "Z", "rel": "Z"}.get(name, name.upper())
    wire = "PTZ_" + kind
    if name == "preset":
        return wire, dict(pan=values[0], tilt=90, z_mm=values[1])  # JSONL v1 compatibility
    keys = ("delta_mm",) if name == "rel" else FIELDS[wire]
    return wire, dict(zip(keys, values))
