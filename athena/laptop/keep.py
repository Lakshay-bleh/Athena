"""The settings: one small file, the same as on Linux."""

import json
import os
from pathlib import Path


def settings():
    return (
        json.loads(Path(os.environ["ATHENA_CONFIG"]).read_text())
        if os.path.exists(os.environ["ATHENA_CONFIG"])
        else {}
    )


def change(**new):
    s = {**settings(), **new}
    f = Path(os.environ["ATHENA_CONFIG"])
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({k: v for k, v in s.items() if v is not None}, indent=1))
