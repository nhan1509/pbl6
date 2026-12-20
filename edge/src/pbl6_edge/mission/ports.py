from typing import Protocol

from pbl6_edge.communication.frame import Frame


class MissionManager(Protocol):
    def handle(self, event: Frame) -> None: ...
