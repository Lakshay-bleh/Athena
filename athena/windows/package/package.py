"""Puts dist/Athena into a zip for friends and an MSIX for the Microsoft Store.
package.py <version>. For the Store, ATHENA_NAME, ATHENA_PUBLISHER and ATHENA_SHOWN hold what
Partner Center says under "Product identity"."""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DIST = ROOT / "dist"
README = """Athena

1. Keep this folder where it is and start Athena.exe. Windows does not know it yet: More info, Run anyway.
2. When Windows asks, allow Athena on private networks.
3. On the phone, in Athena: Connect a device, Scan a code. Point it at the code.
4. Ctrl+Alt+G, open hand, fist, carry it to the phone, open.

To remove Athena: click it beside the clock, Quit, then delete this folder.
"""


def pictures(to):
    from PIL import Image

    face = Image.open(ROOT / "athena/data/athena.png").convert("RGBA")
    to.mkdir(parents=True, exist_ok=True)
    for name, wide, high in (
        ("StoreLogo", 50, 50),
        ("Square44x44Logo", 44, 44),
        ("Square150x150Logo", 150, 150),
        ("Wide310x150Logo", 310, 150),
    ):
        for scale in (100, 200):
            w, h = wide * scale // 100, high * scale // 100
            im, f = Image.new("RGBA", (w, h), (0, 0, 0, 0)), face.resize((h, h), Image.LANCZOS)
            im.paste(f, ((w - h) // 2, 0), f)
            im.save(to / f"{name}.scale-{scale}.png")
    for n in (16, 24, 32, 48, 256):
        for more in ("", "_altform-unplated"):
            face.resize((n, n), Image.LANCZOS).save(
                to / f"Square44x44Logo.targetsize-{n}{more}.png"
            )


def tool(name):
    """Windows' own tools for packages, from its SDK."""
    all = Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")).glob(
        f"Windows Kits/10/bin/*/x64/{name}.exe"
    )
    return str(max(all, key=lambda p: [int(n) for n in re.findall(r"\d+", p.parent.parent.name)]))


def main(version):
    app = DIST / "Athena"
    (app / "Read me.txt").write_text(README, encoding="utf-8")
    shutil.make_archive(str(DIST / f"Athena-{version}-windows"), "zip", DIST, "Athena")
    box = DIST / "msix"
    shutil.copytree(app, box / "Athena")
    pictures(box / "Assets")
    said = (HERE / "AppxManifest.xml").read_text(encoding="utf-8")
    # the last number belongs to the Store
    four = ".".join((version.split(".") + ["0", "0"])[:3]) + ".0"
    for k, v in (
        ("NAME", os.environ.get("ATHENA_NAME") or "Athena.Test"),
        ("PUBLISHER", os.environ.get("ATHENA_PUBLISHER") or "CN=Athena Test"),
        ("SHOWN", os.environ.get("ATHENA_SHOWN") or "Athena"),
        ("VERSION", four),
    ):
        said = said.replace(f"@{k}@", v)
    (box / "AppxManifest.xml").write_text(said, encoding="utf-8")
    subprocess.run(
        [tool("makepri"), "createconfig", "/cf", str(DIST / "pri.xml"), "/dq", "en-US", "/o"],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    subprocess.run(
        [
            tool("makepri"),
            "new",
            "/pr",
            str(box),
            "/cf",
            str(DIST / "pri.xml"),
            "/of",
            str(box / "resources.pri"),
            "/mn",
            str(box / "AppxManifest.xml"),
            "/o",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    subprocess.run(
        [
            tool("makeappx"),
            "pack",
            "/d",
            str(box),
            "/p",
            str(DIST / f"Athena-{version}.msix"),
            "/o",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    for f in DIST.glob("Athena-*"):
        print(f.name, f"{f.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main(sys.argv[1])
