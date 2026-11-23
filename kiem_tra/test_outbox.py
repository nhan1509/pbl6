import tempfile
import unittest
from pathlib import Path

from raspberry_pi.ket_noi_server.gui_ket_qua import HangDoiKetQua


class TestOutbox(unittest.TestCase):
    def test_timeout_restart_ack(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            f = folder / "test.jpg"
            f.write_bytes(b"jpeg")
            queue = HangDoiKetQua(folder / "cho_gui")
            queue.luu({"id": "test", "ket_qua": {"anh": [{"anh_id": "test", "anh": str(f)}]}})
            def offline(path, payload):
                raise TimeoutError("mất Wi-Fi")
            with self.assertRaises(TimeoutError):
                queue.gui_mot(offline)
            self.assertTrue(f.exists())
            self.assertEqual(len(list(queue.root.glob("*.json"))), 1)
            new_queue = HangDoiKetQua(queue.root)
            received = []
            def online(path, payload):
                received.append(payload)
                return {"ok": True}
            self.assertTrue(new_queue.gui_mot(online))
            self.assertEqual(received[0]["id"], "test")
            self.assertFalse(f.exists())
            self.assertFalse(new_queue.gui_mot(online))
