from pbl6_edge.core.device_simulator import MockDevice


class MockESP32(MockDevice):
    def __init__(self) -> None:
        super().__init__("esp")

    def start_reached(self, mission_token: str) -> None:
        self.emit("START_REACHED", mission_token=mission_token)

    def station_reached(self, mission_token: str, ordinal: int, distance_mm: int) -> None:
        self.emit("STATION_REACHED", mission_token=mission_token, ordinal=str(ordinal),
                  distance_mm=str(distance_mm), stopped="1")

    def end_reached(self, mission_token: str) -> None:
        self.emit("END_REACHED", mission_token=mission_token, stopped="1")
