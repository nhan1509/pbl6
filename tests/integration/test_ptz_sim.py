import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, Mock

from pbl6_edge.communication.frame import Frame, decode, encode
from pbl6_edge.ptz.manager import PTZManager, PTZSerialClient, PTZPresetManager, PTZError
from pbl6_edge.ptz.capture import CaptureManager, CaptureSessionManager
from simulation.mock_camera.camera import MockCamera
from simulation.mock_esp32.ptz import HostLink, build_host, ROOT

SESSION = "0123456789abcdef"
CONFIG = ROOT / "edge/config/ptz_sim_v1.json"


class SimulationTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        build = build_host()
        cls.host = build.__enter__()
        cls.addClassCleanup(build.__exit__, None, None, None)

    def setUp(self):
        self.link = HostLink(self.host, SESSION)
        self.addCleanup(self.link.close)
        self.client = PTZSerialClient(self.link)
        self.ptz = PTZManager(self.client, PTZPresetManager(CONFIG))
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.camera = Mock(wraps=MockCamera())
        self.capture = CaptureManager(self.camera, self.path, lambda: True)
        self.session = CaptureSessionManager(self.ptz, self.capture)

    def request(self, i, name, now=0, **params):
        fields = {"seq": str(i), "ts": str(now), **params}
        raw = encode(Frame(SESSION, i, "CMD", name, fields))
        return [decode(r) for r in self.link.step(now, raw)]

    def test_shared_vectors(self):
        vectors = (ROOT / "tests/contract/ptz_sim_v1.tsv").read_text().splitlines()
        for line in vectors:
            now, *frames = line.split("\t")
            raw = [(frame + "\n").encode() for frame in frames]
            for item in raw:
                self.assertEqual(encode(decode(item)), item)
            self.assertEqual(self.link.step(int(now), raw[0]), raw[1:])

    async def test_home_and_restart(self):
        with self.assertRaisesRegex(PTZError, "STATE"):
            await self.ptz.move(90, 90, 0)
        await self.ptz.home()
        self.assertEqual(self.ptz.tracker.state, "READY")
        self.assertEqual(self.ptz.tracker.limits, (True, False))
        restart = HostLink(self.host)
        self.addCleanup(restart.close)
        _, replies = await PTZSerialClient(restart).send("PTZ_STATUS")
        self.assertEqual(replies[-1].payload["state"], "UNHOMED")

    async def test_ranges_both_ends(self):
        await self.ptz.home()
        for index in range(3):
            for bad in (-1, 181 if index < 2 else 201, True, 1.2):
                target = [0, 0, 0]
                target[index] = bad
                with self.assertRaises(ValueError):
                    await self.ptz.move(*target)
        await self.ptz.move(180, 180, 200)
        self.assertEqual(self.ptz.tracker.limits, (False, True))
        await self.ptz.move(0, 0, 0)
        self.assertEqual(self.ptz.tracker.limits, (True, False))

    def test_mcu_rejections(self):
        for i, target in enumerate([(181, 0, 0), (0, 181, 0), (0, 0, 201), (0, 0, -1)], 1):
            r = self.request(i, "PTZ_MOVE", **dict(zip(("pan", "tilt", "z"), map(str, target))))
            self.assertEqual(r[0].payload["accepted"], "0")
            self.assertIn(r[0].payload["error"], ("RANGE", "SCHEMA"))
        self.assertEqual(self.request(5, "UNKNOWN")[0].payload["error"], "UNKNOWN")
        self.assertEqual(self.request(6, "PTZ_HOME", x="1")[0].kind, "ERR")

    def test_duplicate_sequence_and_busy(self):
        self.assertEqual(self.request(1, "PTZ_HOME")[0].payload["state"], "HOMING")
        self.assertEqual(self.request(1, "PTZ_STOP")[0].payload["error"], "STALE")
        self.assertEqual(self.request(2, "PTZ_HOME", seq="1")[0].payload["error"], "STALE")
        self.assertEqual(self.request(3, "PTZ_HOME")[0].payload["error"], "BUSY")
        self.assertEqual(self.request(4, "PTZ_STOP")[0].payload["error"], "STOPPED")

    def test_loss_without_heartbeat(self):
        self.request(1, "PTZ_HOME")
        result = decode(self.link.step(350)[0])
        self.assertEqual(result.payload["error"], "LINK_LOST")
        self.assertEqual(self.request(2, "PTZ_STATUS", 400)[0].payload["state"], "FAULT")

    async def test_no_ack_latches_client(self):
        self.link.exchange = AsyncMock(return_value=[])
        with self.assertRaisesRegex(PTZError, "LINK_LOST"):
            await self.ptz.home()
        self.assertTrue(self.client.lost)
        self.assertEqual(self.ptz.tracker.state, "FAULT")

    async def test_missing_done(self):
        exchange = self.link.exchange

        async def drop_done(now, raw):
            return [r for r in await exchange(now, raw)
                    if (decode(r).name, decode(r).kind) != ("PTZ_HOME", "DONE")]

        self.link.exchange = drop_done
        with self.assertRaisesRegex(PTZError, "DONE_TIMEOUT"):
            await self.ptz.home()
        self.assertEqual(self.ptz.tracker.state, "UNHOMED")

    async def test_stall(self):
        self.link.flags = HostLink.STALL
        with self.assertRaisesRegex(PTZError, "TIMEOUT"):
            await self.ptz.home()
        self.assertEqual(self.client.now, 2000)

    async def test_switch_fault_requires_clear_and_home(self):
        self.link.flags = HostLink.MIN | HostLink.MAX
        await self.ptz.control("PTZ_STATUS")
        self.assertEqual(self.ptz.tracker.error, "CONTRADICTORY")
        with self.assertRaisesRegex(PTZError, "UNSAFE"):
            await self.ptz.control("PTZ_CLEAR_FAULT")
        self.link.flags = 0
        with self.assertRaises(PTZError):
            await self.ptz.home()
        await self.ptz.control("PTZ_CLEAR_FAULT")
        with self.assertRaises(PTZError):
            await self.ptz.preset("LEFT")
        await self.ptz.home()

    def test_hardware_fault_stops_motion(self):
        self.request(1, "PTZ_HOME")
        self.link.flags = HostLink.FAULT
        r = decode(self.link.step(100)[0])
        self.assertEqual((r.payload["error"], r.payload["z"]), ("HARDWARE", "100"))

    async def test_estop_preempts(self):
        task = asyncio.create_task(self.ptz.home())
        await asyncio.sleep(0)
        await self.ptz.control("PTZ_ESTOP")
        with self.assertRaises(PTZError):
            await task
        await self.ptz.control("PTZ_STOP")
        self.assertEqual(self.ptz.tracker.state, "ESTOP")
        await self.ptz.control("PTZ_CLEAR_FAULT")
        self.assertEqual(self.ptz.tracker.state, "UNHOMED")

    def test_preset_validation(self):
        cfg = json.loads(CONFIG.read_text())
        self.assertEqual(set(cfg["presets"]), set(self.ptz.presets))
        cfg["presets"]["LEFT"]["z_position_mm"] = 201
        path = self.path / "bad.json"
        path.write_text(json.dumps(cfg))
        with self.assertRaises(ValueError):
            PTZPresetManager(path)

    async def test_capture_session(self):
        await self.ptz.home()
        names = ["LEFT", "CENTER", "RIGHT"]
        images = await self.session.run("station-A", names)
        self.assertEqual(self.session.status, "COMPLETED")
        self.assertEqual(len(images), 3)
        for path, name in zip(images, names):
            self.assertEqual(path.read_bytes(), MockCamera().capture())
            data = json.loads(path.with_suffix(".json").read_text())
            self.assertEqual((data["station"], data["preset"]), ("station-A", name))
            self.assertFalse(data["verified_physical"])
            self.assertEqual(data["capture_at_ms"] - data["reached_ms"], 100)

    async def test_capture_guards(self):
        with self.assertRaises(PTZError):
            await self.session.run("A", ["LEFT"])
        await self.ptz.home()
        with self.assertRaisesRegex(PTZError, "DISABLED"):
            await self.session.run("A", ["HOME"])
        command_id = await self.ptz.preset("LEFT")
        with self.assertRaises(PTZError):
            await self.capture.capture(self.ptz, "A", "s", 0, "LEFT", command_id)
        self.capture.stopped = lambda: False
        with self.assertRaisesRegex(PTZError, "NOT_STOPPED"):
            await self.session.run("A", ["FRONT"])
        self.camera.capture.assert_not_called()
        self.assertEqual(self.session.status, "FAILED")

    async def test_camera_failure_aborts_sequence(self):
        self.camera.capture.side_effect = OSError("camera")
        await self.ptz.home()
        with self.assertRaises(OSError):
            await self.session.run("A", ["LEFT", "RIGHT"])
        self.assertEqual(self.session.status, "FAILED")
        self.assertEqual(self.ptz.tracker.position, self.ptz.presets["LEFT"].target)

    async def test_missing_position_event_inhibits_capture(self):
        await self.ptz.home()
        exchange = self.link.exchange

        async def drop_event(now, raw):
            return [r for r in await exchange(now, raw) if decode(r).kind != "EVENT"]

        self.link.exchange = drop_event
        with self.assertRaisesRegex(PTZError, "UNCONFIRMED"):
            await self.session.run("A", ["LEFT"])
        self.camera.capture.assert_not_called()

    async def test_stopped_signal_lost_during_settling(self):
        await self.ptz.home()
        self.capture.stopped = lambda: self.ptz.tracker.state != "POSITION_REACHED"
        with self.assertRaisesRegex(PTZError, "NOT_STOPPED"):
            await self.session.run("A", ["CENTER"])
        self.camera.capture.assert_not_called()
        self.assertEqual(self.session.status, "FAILED")

    async def test_fault_during_settling(self):
        await self.ptz.home()

        def stopped():
            if self.ptz.tracker.state == "POSITION_REACHED":
                self.link.flags = HostLink.FAULT
            return True

        self.capture.stopped = stopped
        with self.assertRaisesRegex(PTZError, "POSITION_LOST"):
            await self.session.run("A", ["LEFT"])
        self.camera.capture.assert_not_called()
