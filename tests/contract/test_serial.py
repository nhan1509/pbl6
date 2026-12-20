from pathlib import Path
import unittest

from pbl6_edge.communication.frame import Frame, FrameReader, crc16, decode, encode


class SerialTests(unittest.TestCase):
    def test_crc_reference(self):
        self.assertEqual(crc16(b"123456789"), 0x29B1)

    def test_shared_vectors(self):
        reader = FrameReader()
        vectors = Path(__file__).with_name("serial_vectors.tsv")
        for row in vectors.read_bytes().splitlines():
            name, valid, wire = row.split(b"\t")
            with self.subTest(name=name):
                raw = wire + b"\n"
                for byte in wire:
                    self.assertIsNone(reader.feed(byte))
                parsed = reader.feed(10)
                if valid == b"1":
                    self.assertEqual(parsed, decode(raw))
                    self.assertEqual(encode(parsed), raw)
                else:
                    self.assertIsNone(parsed)
                    with self.assertRaises(ValueError):
                        decode(raw)
        # Recover at the next LF after oversized and partial input.
        hello = encode(Frame("0123456789abcdef", 1, "CMD", "HELLO"))
        for byte in b"V1|partial\n" + hello[:-1]:
            self.assertIsNone(reader.feed(byte))
        self.assertEqual(reader.feed(10), decode(hello))
