import unittest

from pbl6_edge.communication.frame import Frame, FrameReader, encode
from simulation.mock_esp32.device import MockESP32
from simulation.scenarios.route import run_route

SESSION = "0123456789abcdef"


def responses(device):
    reader = FrameReader()
    return [frame for byte in device.receive(300) if (frame := reader.feed(byte))]


class SimulationTests(unittest.TestCase):
    def test_routes_with_dynamic_station_counts(self):
        for stations in (0, 2, 6):
            with self.subTest(stations=stations):
                route = run_route(stations)
                self.assertEqual([event.name for event in route], ["START_REACHED"]
                                 + ["STATION_REACHED"] * stations + ["END_REACHED"])
                self.assertEqual([event.payload["ordinal"] for event in route[1:-1]],
                                 [str(index) for index in range(1, stations + 1)])

    def test_dedup_and_cached_reply(self):
        device = MockESP32()
        device.open()
        hello = encode(Frame(SESSION, 1, "CMD", "HELLO"))
        device.send(hello)
        initial = responses(device)
        self.assertEqual([frame.kind for frame in initial], ["ACK", "DONE"])
        device.send(hello)
        self.assertEqual(responses(device), initial)
        self.assertEqual(device.executions, 1)
        device.send(encode(Frame(SESSION, 1, "CMD", "STOP")))
        self.assertEqual(responses(device)[0].payload["code"], "STALE_ID")
        for index in range(2, 10):
            device.send(encode(Frame(SESSION, index, "CMD", "STOP")))
        responses(device)
        device.send(hello)
        self.assertEqual(responses(device)[0].payload["code"], "STALE_ID")
        device.close()

    def test_event_retry_and_disconnect(self):
        device = MockESP32()
        device.open()
        device.send(encode(Frame(SESSION, 1, "CMD", "HELLO")))
        responses(device)
        device.station_reached("demo", 1, 501)
        event, = responses(device)
        device.resend_events()
        self.assertEqual(responses(device), [event])
        device.send(encode(Frame(SESSION, 2, "CMD", "EVENT_ACK", {"event_id": str(event.id)})))
        self.assertEqual([frame.kind for frame in responses(device)], ["ACK", "DONE"])
        device.resend_events()
        self.assertEqual(responses(device), [])
        device.close()
        with self.assertRaises(ConnectionError):
            device.receive(300)

    def test_old_session_rejected_after_new_hello(self):
        device = MockESP32()
        device.open()
        for session in (SESSION, "1111111111111111", SESSION):
            device.send(encode(Frame(session, 1, "CMD", "HELLO")))
            result = responses(device)
        self.assertEqual(result[0].payload["code"], "STALE_SESSION")
        device.close()
