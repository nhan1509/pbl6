"""Real Python Pi adapter + production C++ firmware via pipes; no hardware/network."""
import json
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time
import types

REFERENCE = Path(__file__).parent / 'reference'
sys.path.insert(0, str(REFERENCE))
from raspberry_pi.phan_xe.ket_noi_esp32 import KetNoiESP32
from raspberry_pi.phan_xe.xe_esp32 import XeESP32

BRIDGE = sys.argv[1]


class PipeSerial:
    def __init__(self, *args, **kwargs):
        self.incoming = queue.Queue()
        self.process = None

    def open(self):
        self.process = subprocess.Popen([BRIDGE], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        def read_output():
            while True:
                data = self.process.stdout.read1(512)
                if not data:
                    return
                self.incoming.put(data)
        self.reader = threading.Thread(target=read_output, daemon=True)
        self.reader.start()

    def read(self, count):
        try:
            return self.incoming.get(timeout=0.02)
        except queue.Empty:
            return b''

    def write(self, data):
        self.process.stdin.write(data)
        self.process.stdin.flush()

    def close(self):
        if self.process is not None:
            self.process.terminate()
            self.process.wait(timeout=3)
            self.process.stdin.close()
            self.process.stdout.close()


class CameraFixture:
    def doc(self):
        return types.SimpleNamespace(luc=time.monotonic(), so=time.monotonic_ns(), loai='', x=0.5, y=0, goc=0)
    def close(self):
        pass


def wait_for(xe, predicate, timeout=7):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        xe.cap_nhat()
        if predicate():
            return
        if xe.fault:
            raise AssertionError(f'Unexpected adapter fault: {xe.status}')
        time.sleep(0.01)
    raise AssertionError(f'Adapter timeout: {xe.phase}, {xe.status}')


def main():
    sys.modules['serial'] = types.SimpleNamespace(Serial=PipeSerial)
    cfg = json.loads((REFERENCE / 'cau_hinh/xe.json').read_text())
    route = json.loads((REFERENCE / 'cau_hinh/tuyen.json').read_text())
    events = []
    net = KetNoiESP32('/test/piped-firmware')
    xe = XeESP32(net, CameraFixture(), cfg, route, events.append, True)
    try:
        wait_for(xe, xe.da_khoa)
        assert xe.phase == 'IDLE' and xe.status['mode'] == 0
        xe.bat_dau_tuyen(route['tram'])
        xe.di_den('first-run', route['tram'][0])
        wait_for(xe, lambda: xe.phase == 'SEEK')
        assert not xe.status['held'] and xe.status['mode'] == 1
        xe.dung('pause')
        wait_for(xe, lambda: xe.phase == 'IDLE' and xe.da_khoa())
        assert any(event.loai == 'DA_DUNG' for event in events)
        xe.di_den('second-run', route['tram'][0])
        wait_for(xe, lambda: xe.phase == 'SEEK')
        # Stop updating the Pi adapter. Its serial worker stops heartbeat and
        # the ESP32 must latch a fault and hold, even while STATUS is polled.
        time.sleep(1.5)
        xe.cap_nhat()
        assert xe.fault and not xe.da_khoa()
        print('PASS real Pi HELLO -> HOLD/QUIET -> RUN -> HOLD -> RUN -> heartbeat fault; no hardware opened')
    finally:
        xe.close()


if __name__ == '__main__':
    main()
