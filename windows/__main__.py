"""Moved to athena/windows/__main__.py. Only an installation from before that still asks here, see athena/moved.py."""

import sys
from pathlib import Path

sys.path[0] = str(Path(__file__).resolve().parents[1])
from athena import moved

moved.on(__name__, __file__)
