from typing import Protocol

from pbl6_edge.communication.frame import Frame


class SyncService(Protocol):
    def run_once(self) -> None: ...


class BackendClient(Protocol):
    def push_event(self, event: Frame) -> None: ...
