"""What PyInstaller leaves to do on the Mac. package.py icon makes the icon first; package.py
<version> puts dist/Athena.app into a disk image."""

import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
README = """Athena

1. Drag Athena into Applications and start it from there.
2. The Mac does not know it yet: System Settings, Privacy & Security, Open Anyway.
3. Athena shows what the Mac has to allow. Press Allow at each line.
4. On the phone, in Athena: Connect a device, Scan a code. Point it at the code.
5. Ctrl+Option+G, open hand, fist, carry it to the phone, open.
"""


def icon(to):
    from PIL import Image

    face = Image.open(ROOT / "athena/data/athena.png").convert("RGBA")
    # icons of the Mac keep some air around them
    page = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    page.alpha_composite(face.resize((824, 824), Image.LANCZOS), (100, 100))
    to.parent.mkdir(exist_ok=True)
    page.save(to, sizes=[(n, n) for n in (16, 32, 64, 128, 256, 512, 1024)])


def image(version):
    app, box = ROOT / "dist/Athena.app", ROOT / "build/image"
    # signed by nobody in particular, which every Mac with Apple's own chip wants at least
    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(app)], check=True)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(app)], check=True)
    box.mkdir(parents=True)
    subprocess.run(["ditto", str(app), str(box / "Athena.app")], check=True)
    (box / "Applications").symlink_to("/Applications")
    (box / "Read me.txt").write_text(README, encoding="utf-8")
    to = (
        ROOT
        / f"dist/Athena-{version}-mac-{'intel' if platform.machine() == 'x86_64' else 'apple'}.dmg"
    )
    subprocess.run(
        [
            "hdiutil",
            "create",
            "-volname",
            "Athena",
            "-srcfolder",
            str(box),
            "-format",
            "UDZO",
            "-ov",
            str(to),
        ],
        check=True,
    )
    print(to.name, f"{to.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    icon(ROOT / "build/athena.icns") if sys.argv[1] == "icon" else image(sys.argv[1])
