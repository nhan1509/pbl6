"""Physical USB adapters for startup preflight only."""
import os
import re
from contextlib import ExitStack
from pathlib import Path

from pbl6_edge.core.config import Settings


def preflight(settings: Settings) -> None:
    settings.validate_hardware()
    camera_path = Path(settings.camera_device).resolve()
    if (camera_path.parent != Path("/dev") or
            not re.fullmatch(r"video[0-9]+", camera_path.name) or
            not camera_path.is_char_device()):
        raise ValueError("Hardware preflight requires a Linux V4L2 device path")

    try:
        from serial import Serial
    except ImportError as error:
        raise ValueError("Install the hardware extra to validate USB serial") from error

    # Open handles to verify device accessibility. Do not send commands.
    with ExitStack() as stack:
        for port in (settings.esp_port, settings.uno_port):
            stack.enter_context(Serial(port, baudrate=115200, timeout=0))
        camera = os.open(camera_path, os.O_RDONLY | os.O_NONBLOCK)
        stack.callback(os.close, camera)
