"""Bounded, nonblocking USB transport for the ESP32-S3 native port."""


class NativeUsbTransport:
    def __init__(self, port=None):
        self.port = port
        self.handle = None

    def open(self):
        try:
            from serial import Serial
            from serial.tools.list_ports import comports
        except ImportError as exc:
            raise OSError("Install the edge hardware extra (pyserial)") from exc
        candidates = [device.device for device in comports()
                      if (device.vid, device.pid) == (0x303A, 0x1001)]
        port = self.port or (candidates[0] if len(candidates) == 1 else None)
        if port is None:
            raise OSError("Expected one native ESP32-S3 USB port or an explicit --port")
        import os
        options = {'exclusive': True} if os.name == 'posix' else {}
        self.handle = Serial(port, baudrate=115200, timeout=0, write_timeout=0, **options)

    def close(self):
        if self.handle is not None:
            try:
                self.handle.close()
            finally:
                self.handle = None

    def send(self, data):
        if self.handle.write(data) != len(data):
            raise OSError("Incomplete USB frame write")

    def receive(self, timeout_ms):
        return self.handle.read(1024)
