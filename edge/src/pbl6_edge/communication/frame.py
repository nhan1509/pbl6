"""Serial V1 wire codec. Command semantics belong to the contracts."""
from binascii import crc_hqx
from dataclasses import dataclass, field
import re
from typing import Mapping, Optional

MAX_FRAME = 192
MAX_ID = 0xFFFFFFFF
KINDS = {"CMD", "ACK", "DONE", "ERR", "EVENT"}
KEY = r"[A-Za-z_][A-Za-z0-9_]*"
VALUE = r"[A-Za-z0-9_.-]+"
HEADER = re.compile(
    r"V1\|([0-9A-Fa-f]{16})\|([0-9]{1,10})\|([A-Z]+)\|([A-Z][A-Z0-9_]*)\|(.*)"
)


@dataclass(frozen=True)
class Frame:
    session: str
    id: int
    kind: str
    name: str
    payload: Mapping[str, str] = field(default_factory=dict)


def crc16(data: bytes) -> int:
    return crc_hqx(data, 0xFFFF)


def encode(frame: Frame) -> bytes:
    payload = ",".join(f"{key}={value}" for key, value in frame.payload.items())
    body = f"V1|{frame.session}|{frame.id}|{frame.kind}|{frame.name}|{payload}".encode("ascii")
    raw = body + f"|{crc16(body):04X}\n".encode("ascii")
    if decode(raw) != frame:
        raise ValueError("Frame fields do not round-trip")
    return raw


def decode(raw: bytes) -> Frame:
    if len(raw) > MAX_FRAME or not raw.endswith(b"\n"):
        raise ValueError("Invalid frame length or terminator")
    body, sep, crc = raw[:-1].rpartition(b"|")
    if not sep or crc != f"{crc16(body):04X}".encode("ascii"):
        raise ValueError("Invalid CRC")
    match = HEADER.fullmatch(body.decode("ascii"))
    if not match:
        raise ValueError("Invalid header")
    session, id_text, kind, name, payload_text = match.groups()
    message_id = int(id_text)
    if message_id > MAX_ID or kind not in KINDS:
        raise ValueError("Invalid ID or kind")
    payload: dict[str, str] = {}
    for pair in payload_text.split(",") if payload_text else ():
        key, _, value = pair.partition("=")
        if not re.fullmatch(KEY, key) or not re.fullmatch(VALUE, value) or key in payload:
            raise ValueError("Invalid payload")
        payload[key] = value
    return Frame(session, message_id, kind, name, payload)


class FrameReader:
    """Incremental bounded reader. Discard oversized lines through LF."""
    def __init__(self) -> None:
        self._buffer = bytearray()
        self._discard = False

    def feed(self, byte: int) -> Optional[Frame]:
        if self._discard:
            self._discard = byte != 10
        elif byte == 10:
            raw = bytes(self._buffer) + b"\n"
            self._buffer.clear()
            try:
                return decode(raw)
            except ValueError:
                pass
        elif len(self._buffer) == MAX_FRAME - 1:
            self._buffer.clear()
            self._discard = True
        else:
            self._buffer.append(byte)
        return None
