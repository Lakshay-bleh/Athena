#!/usr/bin/python3 -IS
"""Moved to athena/host.py. Only an installation from before that still asks here, see athena/moved.py."""

import os, runpy

here = os.path.dirname(os.path.realpath(__file__))
runpy.run_path(os.path.join(here, "athena/host.py"), run_name="__main__")
