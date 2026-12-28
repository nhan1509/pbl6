"""Điều khiển Pan–Z không tải trên USB Native của ESP32-S3 (n8r2_ptz)."""
import argparse
from pathlib import Path
from queue import Empty, Queue
import sys
from threading import Thread
from time import monotonic, sleep

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "edge/src"))
from pbl6_edge.communication.native_usb import NativeUsbTransport
from pbl6_edge.communication.serial_service import SerialMode, SerialService, SerialState
from pbl6_edge.ptz.jsonl import PTZChannel
from pbl6_edge.ptz.manual import HELP, command, parse


class Console:
    def __init__(self, channel):
        self.channel = channel
        self.high = 0
        self.pending = {}
        self.ready = self.enabled = False
        self.next_status = 0
        self.last = None
        self.last_reply = None
        self.home_started = None
        self.z_run = None

    def permits_motion(self):
        # SerialMode.PTZ_MANUAL independently blocks vehicle ARM.
        return self.enabled or any(item[0] in ("arm", "clear") for item in self.pending.values())

    def send(self, name, values, now, quiet=False):
        urgent = name in ("stop", "estop")
        if name == "help":
            print(HELP)
            return
        if not urgent and name not in ("arm", "status", "clear") and not self.enabled:
            print("Cần arm trước khi chạy.")
            return
        kind, payload = command(name, values)
        seq = self.high + 1
        key = f"PTZ_{seq}"
        if not self.channel.submit(key, seq, kind, payload, now):
            if not quiet:
                print("Cổng đang bận. Lệnh chưa gửi.")
            return
        if urgent:
            self.enabled = False
            self.pending.clear()
            self.z_run = None
        self.high = seq
        self.pending[key] = (name, now + .8, quiet)
        self.next_status = now + .25
        return key

    def pump(self, now):
        while (data := self.channel.poll()) is not None:
            key = data["command_id"]
            if key not in self.pending:
                continue
            if data.get("minor") != 1 or data.get("unloaded") != 1:
                raise OSError("Cần firmware n8r2_ptz JSONL v1.1 không tải.")
            self.high = max(self.high, data["high"])
            name, deadline, quiet = self.pending[key]
            status = data["status"]
            if status == "ACCEPTED":
                if name == "z":
                    self.z_run = (key, now)
                if name == "home":
                    self.home_started = now
                if name not in ("arm", "clear", "stop", "estop", "status"):
                    self.pending[key] = (name, now + 52, quiet)
                    print(f"----\n{name} ACCEPTED")
                continue
            del self.pending[key]
            if not self.ready and status == "REJECTED" and data["error"] in ("DUPLICATE_OR_STALE", "SEQUENCE"):
                self.send("status", (), now)
                continue
            if not self.ready and data["armed"]:
                raise OSError("PTZ đã có phiên điều khiển.")
            self.ready = True
            if not data["armed"]:
                self.enabled = False
            elif name == "arm" and status == "EXECUTED":
                self.enabled = True
            stable = data.get("stable")
            state = (data["ptz_state"], data["error"], data["armed"], data["reversals"],
                     stable, data["z_min"], data["z_max"], data.get("home", "?"))
            previous_reply = self.last_reply
            self.last_reply = now
            if not quiet or state != self.last:
                elapsed = "" if self.home_started is None else f" t={now - self.home_started:.1f}s"
                print(f"----\n{name} {status} {state[0]} {state[1]} arm={state[2]} "
                      f"Pan={data['pan_commanded']} "
                      f"Z={data['z_estimated_mm']} mm MIN={data['z_min']} MAX={data['z_max']} "
                      f"stable={stable} HOME={state[7]}{elapsed} "
                      f"Z/CYCLE steps={data['steps']} dir={data['dir']} đảo={state[3]}")
                if state[0] in ("FAULT", "ESTOP"):
                    if state[1] in ("STUCK_OR_OPEN", "MIN_STUCK_OR_OPEN"):
                        limit = "MIN" if state[1] == "MIN_STUCK_OR_OPEN" or state[5] else "MAX"
                        print(f"{limit} chưa nhả hoặc dây NC bị hở. Dừng thử, đỡ trục và ngắt nguồn cơ cấu. "
                              "Không tăng số bước. Kiểm tra con trượt, công tắc và dây trước khi chạy lại.")
                    if state[1] == "LINK_LOST" and previous_reply is not None:
                        print(f"Khoảng cách giữa hai phản hồi PTZ trên máy tính {(now - previous_reply)*1000:.0f} ms.")
                    print("PTZ đang khóa. Kiểm tra kết nối và cơ cấu, nhả hai công tắc. "
                          "Khi MIN=0 MAX=0 stable=1, gõ clear rồi arm.")
                elif name == "arm" and status == "REJECTED" and stable == 0:
                    print("Tín hiệu MIN/MAX chưa ổn định đủ 50 ms. Gõ status, đợi stable=1 rồi gõ lại arm.")
            if name in ("home", "stop", "estop") or state[0] in ("FAULT", "ESTOP"):
                self.home_started = None
            if self.z_run and self.z_run[0] == key:
                duration = now - self.z_run[1]
                self.z_run = None
                if status == "EXECUTED" and data["error"] == "NONE":
                    # Wall time includes USB delays and the 300 ms settling period.
                    moving = duration - .300
                    print(f"Z tổng {duration:.3f} s (gồm 0.300 s chờ ổn định).")
                    if moving >= .5:
                        rpm = data["steps"] * 60 / (4096 * moving)
                        print(f"Tốc độ lệnh ước tính {rpm:.2f} RPM. Chưa đo chuyển động thực.")
            self.last = state
        if any(now >= deadline for _, deadline, _ in self.pending.values()):
            raise OSError("Quá hạn phản hồi PTZ.")
        if self.enabled and now >= self.next_status:
            self.send("status", (), now, quiet=True)


def read_keys(lines):
    try:
        while True:
            lines.put(input())
    except EOFError:
        lines.put("quit")


def run(port):
    channel = PTZChannel()
    console = Console(channel)
    link = SerialService(NativeUsbTransport(port), console, SerialMode.PTZ_MANUAL, ptz_channel=channel)
    lines = Queue()
    started = monotonic()
    emergency = False
    try:
        while link.state != SerialState.LOCKED:
            if monotonic() - started > 4:
                raise OSError("Không kết nối được USB Native. Kiểm tra cổng và đóng monitor.")
            link.step(monotonic())
            sleep(.005)
        console.send("status", (), monotonic())
        listening = False
        while True:
            now = monotonic()
            link.step(now)
            if link.state != SerialState.LOCKED:
                raise OSError("Mất kết nối hoặc xe không ở trạng thái khóa.")
            console.pump(now)
            if console.ready and not listening:
                print("----\nChỉ chạy không tải. Ctrl+C ngắt khẩn PTZ. Chờ EXECUTED giữa các lệnh.")
                print("Pan 0–180° (544–2400 µs). Thử từ giữa, dừng ngay nếu chạm chặn hoặc rung.")
                print(HELP)
                Thread(target=read_keys, args=(lines,), daemon=True).start()
                listening = True
            try:
                line = lines.get(timeout=.005)
            except Empty:
                continue
            if not line.strip():
                continue
            try:
                name, args = parse(line)
            except ValueError as exc:
                print(exc)
                continue
            if name == "quit":
                break
            console.send(name, args, monotonic())
    except KeyboardInterrupt:
        emergency = True
    finally:
        try:
            if console.ready and link.state == SerialState.LOCKED:
                key = console.send("estop" if emergency else "stop", (), monotonic())
                end = monotonic() + .6
                while key in console.pending and monotonic() < end:
                    link.step(monotonic())
                    console.pump(monotonic())
                    sleep(.005)
                if not key or key in console.pending:
                    print("Chưa xác nhận dừng. Ngắt nguồn cơ cấu.")
        finally:
            link.close()


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", help="USB Native, ví dụ COM10. Tự tìm nếu bỏ trống.")
    try:
        run(parser.parse_args().port)
    except (OSError, ValueError, KeyError) as exc:
        sys.exit(f"Lỗi PTZ — {exc} Nếu chưa xác nhận dừng, ngắt nguồn cơ cấu.")
