from typing import Callable, Protocol

from pbl6_edge.communication.frame import Frame


class EventBus(Protocol):
    def subscribe(self, handler: Callable[[Frame], None]) -> None: ...
    def publish(self, event: Frame) -> None: ...
