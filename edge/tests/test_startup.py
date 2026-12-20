from unittest import mock
import os
import unittest

from pbl6_edge.core.application import Application
from pbl6_edge.core.config import Settings
from pbl6_edge.core.device_simulator import MockDevice


class StartupTests(unittest.TestCase):
    def test_default_simulation(self):
        with mock.patch.dict(os.environ, clear=True):
            self.assertEqual(Settings.load().mode, "simulation")
        esp, uno = MockDevice("esp"), MockDevice("uno")
        Application(esp, uno).run()
        self.assertEqual((esp.executions, uno.executions), (1, 1))
        self.assertFalse(esp.connected or uno.connected)

    def test_fragmented_handshake(self):
        class FragmentedDevice(MockDevice):
            pending = b""

            def receive(self, timeout_ms):
                if not self.pending:
                    self.pending = super().receive(timeout_ms)
                chunk, self.pending = self.pending[:7], self.pending[7:]
                return chunk

        esp, uno = FragmentedDevice("esp"), FragmentedDevice("uno")
        Application(esp, uno).run()
        self.assertEqual((esp.executions, uno.executions), (1, 1))

    def test_hardware_requires_explicit_values(self):
        with mock.patch.dict(os.environ, {"PBL6_MODE": "hardware"}, clear=True):
            with self.assertRaisesRegex(ValueError, "USB serial"):
                Settings.load()

    def test_timeouts_close_transports(self):
        for drop in ("ack", "done"):
            esp, uno = MockDevice("esp"), MockDevice("uno")
            setattr(uno, f"drop_{drop}", True)
            with self.subTest(drop=drop):
                with self.assertRaisesRegex(TimeoutError, drop.upper()):
                    Application(esp, uno).run()
                self.assertFalse(esp.connected or uno.connected)
                self.assertEqual(uno.executions, 1)

    def test_device_fault(self):
        esp, uno = MockDevice("esp"), MockDevice("uno")
        esp.fail_next = True
        with self.assertRaisesRegex(RuntimeError, "HELLO rejected"):
            Application(esp, uno).run()
        self.assertFalse(esp.connected or uno.connected)
