"""Run the local Artha API without publishing a web function."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
from artha_api import make_server, main  # noqa: E402


if __name__ == "__main__":
    main()
