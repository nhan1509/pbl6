"""Emit a configurable number of stations on a synthetic route."""
import argparse

from pbl6_edge.communication.frame import Frame, FrameReader, encode
from simulation.mock_ai.inference import MockInference
from simulation.mock_arduino.device import MockArduino
from simulation.mock_camera.camera import MockCamera
from simulation.mock_esp32.device import MockESP32


def run_route(stations: int):
    if stations < 0:
        raise ValueError("Station count must be nonnegative")
    esp, uno = MockESP32(), MockArduino()
    camera, inference = MockCamera(), MockInference()
    session = "0123456789abcdef"
    for device in (esp, uno):
        device.open()
    try:
        for device in (esp, uno):
            device.send(encode(Frame(session, 1, "CMD", "HELLO")))
            device.receive(300)
        esp.start_reached("demo")
        for index in range(1, stations + 1):
            esp.station_reached("demo", index, index * 500)
            inference.predict(camera.capture())
        esp.end_reached("demo")
        reader = FrameReader()
        return [frame for byte in esp.receive(300) if (frame := reader.feed(byte))]
    finally:
        for device in (uno, esp):
            device.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stations", type=int, default=2)
    for event in run_route(parser.parse_args().stations):
        print(event.name, dict(event.payload))
