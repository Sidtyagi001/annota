"""Build standalone ANNOTA executable with PyInstaller (Windows / Linux / macOS)."""

from __future__ import annotations

import subprocess
import sys


def build() -> int:
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--name",
        "ANNOTA",
        "--windowed",
        "--noconfirm",
        "--clean",
        "src/annota/__main__.py",
    ]
    print("Running:", " ".join(cmd))
    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(build())
