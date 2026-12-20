import logging
import secrets
from contextlib import ExitStack
from math import ceil
from time import monotonic

from pbl6_edge.communication.frame import Frame, FrameReader, encode
from pbl6_edge.communication.ports import SerialTransport

LOG = logging.getLogger(__name__)
ACK_TIMEOUT_MS = 300
ACK_RETRIES = 2
HELLO_DONE_TIMEOUT_MS = 300


class Application:
    def __init__(self, esp: SerialTransport, uno: SerialTransport) -> None:
        self.transports = {"esp": esp, "uno": uno}

    def run(self) -> None:
        with ExitStack() as stack:
            for name, transport in self.transports.items():
                transport.open()
                stack.callback(transport.close)
                self._hello(transport)
                LOG.info("device=%s state=initialized", name)

    @staticmethod
    def _hello(transport: SerialTransport) -> None:
        command = Frame(secrets.token_hex(8), 1, "CMD", "HELLO")
        wire = encode(command)
        reader = FrameReader()
        acknowledged = False
        completed = False

        for _ in range(ACK_RETRIES + 1):
            transport.send(wire)
            deadline = monotonic() + ACK_TIMEOUT_MS / 1000
            while (remaining := ceil((deadline - monotonic()) * 1000)) > 0:
                chunk = transport.receive(remaining)
                if not chunk:
                    break
                for byte in chunk:
                    reply = reader.feed(byte)
                    if not reply or (reply.session, reply.id, reply.name) != (
                        command.session, command.id, command.name
                    ) or reply.payload.get("command_id") != str(command.id):
                        continue
                    if reply.kind == "ERR":
                        raise RuntimeError("HELLO rejected")
                    if reply.kind == "ACK" and not acknowledged:
                        acknowledged = True
                        deadline = monotonic() + HELLO_DONE_TIMEOUT_MS / 1000
                    if reply.kind == "DONE" and reply.payload.get("boot_id"):
                        completed = True
                if acknowledged and completed:
                    return
            if acknowledged:
                raise TimeoutError("HELLO DONE timeout")
        raise TimeoutError("HELLO ACK timeout")
