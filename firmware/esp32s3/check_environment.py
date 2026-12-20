"""Reject unsupported Core versions and invalid flash layouts before build."""
from pathlib import Path
import sys

from platformio import __version__

Import("env")  # noqa: F821 - provided by SCons

if __version__ != "6.1.18":
    raise RuntimeError(f"PlatformIO Core 6.1.18 is required, found {__version__}")

root = Path(env.subst("$PROJECT_DIR"))  # noqa: F821
sys.path.insert(0, str(root / "test"))
from check_layout import check_layout

check_layout(root / "partitions.csv")
