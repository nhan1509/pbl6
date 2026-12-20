"""Run a stopped-station simulation without opening any device."""
import asyncio
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "edge/src")]

from simulation.mock_camera.camera import MockCamera
from simulation.mock_esp32.ptz import HostLink, build_host
from pbl6_edge.ptz.manager import PTZManager, PTZPresetManager, PTZSerialClient
from pbl6_edge.ptz.capture import CaptureManager, CaptureSessionManager


async def simulate(link):
    presets = PTZPresetManager(ROOT / "edge/config/ptz_sim_v1.json")
    ptz = PTZManager(PTZSerialClient(link), presets)
    capture = CaptureManager(MockCamera(), ROOT / "data/ptz_sim", stopped=lambda: True)
    session = CaptureSessionManager(ptz, capture)
    await ptz.home()
    images = await session.run("station-sim", ["FRONT", "LEFT", "CENTER", "RIGHT", "HIGH"])
    print(f"source=SIM status={session.status} images={len(images)} directory={capture.directory}")


if __name__ == "__main__":
    with build_host() as host:
        link = HostLink(host)
        try:
            asyncio.run(simulate(link))
        finally:
            link.close()
