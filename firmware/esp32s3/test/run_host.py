"""Run ESP32-S3 host tests without using serial hardware."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from check_layout import check_layout

ROOT = Path(__file__).resolve().parents[1]


def test_partition_rejections(directory: Path) -> None:
    layout = (ROOT / "partitions.csv").read_text(encoding="utf-8")
    invalid = directory / "invalid.csv"
    cases = (
        ("0x10000, 0x3E0000", "0x11000, 0x3E0000", "alignment"),
        ("0x9000, 0x6000", "0x9000, 0x8000", "Overlapping"),
        ("0x7F0000, 0x10000", "0x7F0000, 0x11000", "exceeds flash"),
        ("0x7F0000, 0x10000", "0x7F0000, 0x0", "size"),
    )
    for source, replacement, expected in cases:
        assert source in layout
        invalid.write_text(layout.replace(source, replacement), encoding="utf-8")
        try:
            check_layout(invalid)
        except ValueError as error:
            if expected not in str(error):
                raise
        else:
            raise AssertionError(f"Accepted invalid partition layout: {replacement}")


def main() -> None:
    check_layout(ROOT / "partitions.csv")
    shared_sources = [
        "src/core/BootSequence.cpp",
        "src/hal/EncoderDriver.cpp",
        "src/hal/MotorDriver.cpp",
        "src/hal/PwmResources.cpp",
        "src/hal/Sensors.cpp",
        "src/ptz/PtzOutputs.cpp",
        "src/services/ConfigStorage.cpp",
    ]
    options = [os.environ.get("CXX", "g++"), "-std=c++17", "-Wall", "-Wextra", "-Werror"]
    if os.name == "nt":
        options.append("-static")
    with TemporaryDirectory() as directory:
        test_partition_rejections(Path(directory))
        print("8 MiB partition layout and rejection checks passed", flush=True)
        suites = {
            "phase1": [],
            "phase92": [],
            "phase93": [],
            "pan_bench": [],
            "phase2a": [
                "src/bench/BenchConsole.cpp", "src/bench/EncoderDiagnostics.cpp",
                "src/bench/MotorBench.cpp", "src/navigation/LinePatternClassifier.cpp",
            ],
            "phase4": ["src/control/WheelControl.cpp", "src/control/DriveController.cpp",
                       "src/bench/DriveConsole.cpp", "src/communication/MotionLink.cpp"],
        }
        for name, sources in suites.items():
            executable = Path(directory) / (name + (".exe" if os.name == "nt" else ""))
            subprocess.run([*options, "-Iinclude", "-Isrc", f"test/{name}_test.cpp",
                            *shared_sources, *sources, "-o", str(executable)],
                           cwd=ROOT, check=True)
            subprocess.run([str(executable)], cwd=ROOT, check=True)
        name = "pan_tilt_mission"
        executable = Path(directory) / (name + (".exe" if os.name == "nt" else ""))
        subprocess.run([*options, "-DPBL6_PTZ_HOLD=1", "-DPBL6_MISSION_PTZ=1", "-DPBL6_PAN_TILT_ONLY=1",
                        "-Iinclude", "-Isrc", f"test/{name}_test.cpp", *shared_sources, "-o", str(executable)],
                       cwd=ROOT, check=True)
        subprocess.run([str(executable)], cwd=ROOT, check=True)
        name = "phase92_hold"
        executable = Path(directory) / (name + (".exe" if os.name == "nt" else ""))
        subprocess.run([*options, "-DPBL6_PTZ_HOLD=1", "-Iinclude", "-Isrc",
                        "test/phase92_test.cpp", *shared_sources, "-o", str(executable)],
                       cwd=ROOT, check=True)
        subprocess.run([str(executable)], cwd=ROOT, check=True)



if __name__ == "__main__":
    main()
