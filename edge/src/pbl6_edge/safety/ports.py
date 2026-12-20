from typing import Protocol


class SafetyManager(Protocol):
    def permits_motion(self) -> bool: ...
