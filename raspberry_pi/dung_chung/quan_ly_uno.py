"""Một owner Serial. STOP không chờ transaction lock; ID loại phản hồi cũ."""

import time, threading


class Uno:
    def __init__(self, port):
        import serial

        self.s = serial.Serial(port, 115200, timeout=0.05, write_timeout=0.2)
        time.sleep(2)
        self.s.reset_input_buffer()
        self.lock = threading.Lock()
        self.write_lock = threading.Lock()
        self.id = 0
        self.cancel = threading.Event()
        self.check = None

    def _gui(self, s):
        with self.write_lock:
            self.s.write((s + "\n").encode())

    def dung_khan(self):
        self.cancel.set()
        self._gui("0 STOP")

    def lenh(self, command, timeout=130):
        with self.lock:
            self.cancel.clear()
            self.id += 1
            ident = str(self.id)
            self._gui(f"{ident} {command}")
            end = time.monotonic() + timeout
            beat = 0
            while time.monotonic() < end:
                if self.cancel.is_set():
                    raise RuntimeError("Đã hủy lệnh Uno")
                if self.check:
                    self.check()
                if time.monotonic() - beat > 0.2:
                    self._gui("0 HB")
                    beat = time.monotonic()
                line = self.s.readline().decode(errors="replace").strip().split(" ", 2)
                if len(line) >= 2 and line[0] == ident:
                    if line[1] == "DONE":
                        return line[2] if len(line) > 2 else ""
                    if line[1] == "ERR":
                        raise RuntimeError(str(line))
            self.dung_khan()
            raise TimeoutError(command)

    def close(self):
        try:
            self.dung_khan()
        finally:
            self.s.close()


class UnoMoPhong:
    la_mo_phong = True
    def lenh(self, command, timeout=130):
        return "MO_PHONG"

    def dung_khan(self):
        pass

    def close(self):
        pass
