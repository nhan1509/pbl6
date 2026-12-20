from typing import Protocol


class CameraService(Protocol):
    def capture(self) -> bytes: ...
