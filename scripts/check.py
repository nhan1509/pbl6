"""Run phase-3 host tests without uploading to any device."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def run_native(directory: Path, name: str, sources: list[str], arguments=()) -> None:
    options = [os.getenv("CXX", "g++"), "-std=c++11", "-Wall", "-Wextra", "-Werror"]
    if os.name == "nt":
        options.append("-static")
    executable = directory / (name + (".exe" if os.name == "nt" else ""))
    subprocess.run([*options, *sources, "-o", str(executable)], cwd=ROOT, check=True)
    subprocess.run([str(executable), *arguments], cwd=ROOT, check=True)


def main() -> None:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "edge/src")
    for suite in ("edge/tests", "tests/contract", "tests/integration"):
        subprocess.run([sys.executable, "-m", "unittest", "discover", "-v", "-s", suite],
                       cwd=ROOT, env=env, check=True)
    with TemporaryDirectory() as temporary:
        directory = Path(temporary)
        run_native(directory, "serial_native", ["tests/contract/serial_native.cpp"],
                   ["tests/contract/serial_vectors.tsv"])
        for board in ("esp32_navigation", "arduino_ptz"):
            project = f"firmware/{board}"
            options = ["-DTEST_UNO"] if board == "arduino_ptz" else []
            run_native(directory, board, [*options, "-Itests/contract/arduino_stub",
                       f"-I{project}/include", "tests/contract/firmware_boot.cpp",
                       f"{project}/src/main.cpp"])
        run_native(directory, "arduino_bench", [
            "-Itests/contract/arduino_stub", "-Ifirmware/arduino_ptz/include",
            "tests/contract/arduino_bench.cpp", "firmware/arduino_ptz/src/bench.cpp",
        ])


if __name__ == "__main__":
    main()
