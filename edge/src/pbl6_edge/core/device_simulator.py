"""In-memory transport. Fault injection is deterministic and uses no wall-clock sleep."""
from collections import OrderedDict, deque

from pbl6_edge.communication.frame import MAX_ID, Frame, decode, encode


class MockDevice:
    def __init__(self, role: str) -> None:
        if role not in {"esp", "uno"}:
            raise ValueError("Unsupported mock device role")
        self.role = role
        self.connected = False
        self.drop_ack = False
        self.drop_done = False
        self.fail_next = False
        self.executions = 0
        self._session = None
        self._retired_sessions = set()
        self._latest = -1
        self._cached = OrderedDict()
        self._pending = {}
        self._event_id = 0
        self._incoming = deque()

    def open(self) -> None:
        self.connected = True

    def close(self) -> None:
        self.connected = False
        self._incoming.clear()

    def receive(self, timeout_ms: int) -> bytes:
        self._check_connected()
        output = b"".join(self._incoming)
        self._incoming.clear()
        return output

    def _check_connected(self) -> None:
        if not self.connected:
            raise ConnectionError(f"{self.role} USB disconnected")

    def _reply(self, command, kind, **payload):
        return Frame(command.session, command.id, kind, command.name,
                     {"command_id": str(command.id), **payload})

    def send(self, data: bytes) -> None:
        self._check_connected()
        command = decode(data)
        if command.kind != "CMD":
            return
        if command.name == "HELLO" and not command.payload and command.session != self._session:
            if command.session not in self._retired_sessions:
                if self._session is not None:
                    self._retired_sessions.add(self._session)
                self._session = command.session
                self._latest = -1
                self._cached.clear()
                self._pending.clear()
                self._event_id = 0

        if command.session != self._session:
            replies = (self._reply(command, "ERR", code="STALE_SESSION"),)
        elif command.id in self._cached:
            original, replies = self._cached[command.id]
            if original != data:
                replies = (self._reply(command, "ERR", code="STALE_ID"),)
        elif command.id <= self._latest:
            replies = (self._reply(command, "ERR", code="STALE_ID"),)
        else:
            self._latest = command.id
            replies = self._execute(command)
            self._cached[command.id] = (data, replies)
            if len(self._cached) > 8:
                self._cached.popitem(last=False)
        self._incoming.extend(encode(reply) for reply in replies
                              if not (reply.kind == "ACK" and self.drop_ack)
                              and not (reply.kind == "DONE" and self.drop_done))

    def _execute(self, command):
        if self.fail_next:
            self.fail_next = False
            code = "LINE_LOST" if self.role == "esp" else "PTZ_LIMIT"
            return (self._reply(command, "ACK"), self._reply(command, "ERR", code=code))

        if command.name == "HELLO" and not command.payload:
            payload = {"boot_id": f"mock_{self.role}"}
        elif command.name == "EVENT_ACK" and set(command.payload) == {"event_id"}:
            if command.payload["event_id"] not in self._pending:
                return (self._reply(command, "ERR", code="STALE_ID"),)
            del self._pending[command.payload["event_id"]]
            payload = {}
        elif command.name in {"STOP", "E_STOP"} and not command.payload:
            payload = {}
        else:
            return (self._reply(command, "ERR", code="UNSAFE"),)
        self.executions += 1
        return (self._reply(command, "ACK"), self._reply(command, "DONE", **payload))

    def emit(self, name: str, **payload: str) -> Frame:
        self._check_connected()
        if self._session is None:
            raise RuntimeError("HELLO required")
        if self._event_id == MAX_ID:
            raise OverflowError("Start a new mock session before ID exhaustion")
        self._event_id += 1
        frame = Frame(self._session, self._event_id, "EVENT", name, payload)
        wire = encode(frame)
        self._pending[str(frame.id)] = wire
        self._incoming.append(wire)
        return frame

    def resend_events(self) -> None:
        self._check_connected()
        self._incoming.extend(self._pending.values())
