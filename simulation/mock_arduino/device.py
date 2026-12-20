from pbl6_edge.core.device_simulator import MockDevice


class MockArduino(MockDevice):
    def __init__(self) -> None:
        super().__init__("uno")
