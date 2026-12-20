"""Compile the host-only C++ simulation and drive it with a virtual clock."""
import asyncio
import os
from pathlib import Path
import secrets
import subprocess
from tempfile import TemporaryDirectory
from contextlib import contextmanager

ROOT = Path(__file__).resolve().parents[2]


@contextmanager
def build_host():
    with TemporaryDirectory() as tmp:
        executable = Path(tmp) / "ptz_host.exe"
        options = ["-static"] if os.name == "nt" else []
        subprocess.run([os.environ.get("CXX", "g++"), "-std=c++17", "-Wall", "-Wextra",
                        "-Werror", *options, str(Path(__file__).with_name("ptz_host.cpp")),
                        "-o", str(executable)], check=True)
        yield executable


class HostLink:
    MIN, MAX, FAULT, STALL = 1, 2, 4, 8

    def __init__(self, executable, session=None):
        self.session = session or secrets.token_hex(8)
        self.flags = 0
        self.process = subprocess.Popen([str(executable), self.session], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, text=True, encoding="ascii")

    def close(self):
        self.process.stdin.close()
        self.process.terminate()
        self.process.wait()
        self.process.stdout.close()

    def step(self, now_ms, frame=b""):
        if frame and (frame.count(b"\n") != 1 or not frame.endswith(b"\n") or b"\r" in frame):
            raise ValueError("Expected one frame")
        self.process.stdin.write(f"{now_ms} {self.flags} " + (frame or b"\n").decode("ascii"))
        self.process.stdin.flush()
        responses = []
        while True:
            line = self.process.stdout.readline()
            if not line:
                raise OSError("PTZ host disconnected")
            if line == "\n":
                return responses
            responses.append(line.encode("ascii"))

    async def exchange(self, now_ms, frame):
        return await asyncio.to_thread(self.step, now_ms, frame)
