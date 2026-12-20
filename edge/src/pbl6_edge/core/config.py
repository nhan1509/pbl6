import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass(frozen=True)
class Settings:
    mode: str = "simulation"
    esp_port: str = ""
    uno_port: str = ""
    camera_device: str = ""
    model_path: str = ""

    @classmethod
    def load(cls, config: Optional[Path] = None) -> "Settings":
        values = json.loads(config.read_text(encoding="utf-8")) if config else {}
        fields = cls.__dataclass_fields__
        if not isinstance(values, dict) or values.keys() - fields.keys():
            raise ValueError("Expected a JSON object with supported settings")
        for name in fields:
            env = os.getenv("PBL6_" + name.upper())
            if env is not None:
                values[name] = env
        if any(not isinstance(value, str) for value in values.values()):
            raise ValueError("Settings must be strings")
        settings = cls(**values)
        if settings.mode not in {"simulation", "hardware"}:
            raise ValueError("mode must be simulation or hardware")
        if settings.mode == "hardware":
            settings.validate_hardware()
        return settings

    def validate_hardware(self) -> None:
        ports = (self.esp_port, self.uno_port)
        if not all(port.strip() for port in ports):
            raise ValueError("Hardware requires two USB serial ports")
        if len({str(Path(port).resolve()).casefold() for port in ports}) != 2:
            raise ValueError("USB serial ports must be distinct")
        if not self.camera_device.strip() or not self.model_path.strip():
            raise ValueError("Hardware requires a USB webcam path and model artifact")
        if not Path(self.model_path).is_file():
            raise ValueError("Model artifact must be an existing file")
