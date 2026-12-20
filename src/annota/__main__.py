from pathlib import Path
import sys

from annota.app import launch_app


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    sys.exit(launch_app(folder))
