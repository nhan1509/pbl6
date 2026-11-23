import contextlib
import io
import queue
import threading
import types
import unittest
from unittest.mock import patch

from raspberry_pi.phan_xe.ket_noi_esp32 import KetNoiESP32


class Port:
    def __init__(self, *args, **kwargs):
        self.changes = []
        self.closed = False
        self.fail_reset = False
    def __setattr__(self, name, value):
        if name in {'rts', 'dtr'} and 'changes' in self.__dict__:
            self.changes.append((name, value))
        object.__setattr__(self, name, value)
    def open(self):
        assert self.dtr is False and self.rts is False
        self.changes.append(('open', self.port))
    def close(self):
        self.closed = True


class SerialStartupTest(unittest.TestCase):
    def construct(self, reset):
        port = Port()
        serial = types.SimpleNamespace(Serial=lambda *a, **k: port)
        with patch.dict('sys.modules', {'serial': serial}), \
             patch('raspberry_pi.phan_xe.ket_noi_esp32.threading.Thread'), \
             patch('raspberry_pi.phan_xe.ket_noi_esp32.time.sleep'):
            net = KetNoiESP32('/dev/fake', reset_on_open=reset)
        return net, port

    def test_status_connection_does_not_reset_board(self):
        _, port = self.construct(False)
        self.assertEqual(port.changes, [('dtr', False), ('rts', False), ('open', '/dev/fake')])

    def test_explicit_new_run_pulses_reset_with_boot_pin_released(self):
        net, port = self.construct(True)
        self.assertEqual(port.changes[-2:], [('rts', True), ('rts', False)])
        self.assertFalse(port.dtr)
        self.assertTrue(net.out.empty())  # Connecting never issues RUN.

    def read_chunks(self, chunks):
        net = KetNoiESP32.__new__(KetNoiESP32)
        net.stop = threading.Event()
        net.out = queue.Queue()
        net.messages = queue.SimpleQueue()
        net.last_main = 0
        class ReadPort:
            def read(self, n):
                if chunks:
                    return chunks.pop(0)
                net.stop.set()
                return b''
            def write(self, data): pass
            def close(self): pass
        net.s = ReadPort()
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            net.run()
        return [row for _, row in net.doc()], printed.getvalue()

    def test_fragmented_lines_keep_abort_reason_and_state(self):
        rows, printed = self.read_chunks([
            b'AB', b'ORT: front emergency distance\nPI 0 STA',
            b'TE 1 1 1 0 0 0 0\n',
        ])
        self.assertEqual(rows, [['PI', '0', 'STATE', '1', '1', '1', '0', '0', '0', '0']])
        self.assertIn('ABORT: front emergency distance', printed)

    def test_partial_line_does_not_access_unassigned_variable(self):
        self.assertEqual(self.read_chunks([b'partial'])[0], [])

    def test_firmware_fault_cause_reaches_controller(self):
        rows, _ = self.read_chunks([b'PI 0 FAULT ENCODER_NOT_QUIET\n'])
        self.assertEqual(rows, [['ERROR', 'ESP32: ENCODER_NOT_QUIET']])


if __name__ == '__main__':
    unittest.main()
