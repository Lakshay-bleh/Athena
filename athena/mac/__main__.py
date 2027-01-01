"""Athena on the Mac. See laptop/start.py for what it can be asked."""

import sys
from pathlib import Path

if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from athena.laptop import start

if __name__ == "__main__":
    start.main()
