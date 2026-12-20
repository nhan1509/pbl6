from typing import Protocol

from pbl6_edge.communication.frame import Frame


class LocalStorage(Protocol):
    def record_event(self, event: Frame) -> bool:
        """Return true when a new event has been committed."""
        ...
