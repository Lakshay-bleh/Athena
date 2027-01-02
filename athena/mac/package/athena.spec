# Makes dist/Athena.app, for the kind of Mac it runs on: pyinstaller athena/mac/package/athena.spec
import os
import platform
from PyInstaller.utils.hooks import collect_all, collect_submodules

here = os.path.abspath(os.path.join(SPECPATH, "..", "..", ".."))
assets = "phone-app/app/src/main/assets"
data = [(os.path.join(here, f), to) for f, to in (("athena/data", "athena/data"), (assets + "/apps.json", "athena/data/apps"), ("chrome-addon", "chrome-addon"),
        ("LICENSE", "."), ("THIRD_PARTY.md", "."), ("LICENSES", "LICENSES"))]
more, dlls, hidden = collect_all("mediapipe", filter_submodules=lambda n: not any(p in n for p in (".genai", ".model_maker", ".test", "benchmark")))
shared = ["athena." + f[:-3] for f in os.listdir(os.path.join(here, "athena")) if f.endswith(".py") and not f.startswith("__")]
ours = lambda n: n.split(".")[-1] not in ("film", "pretend", "proof", "rig", "stage")
hidden += shared + collect_submodules("athena.mac", filter=ours) + collect_submodules("athena.laptop", filter=ours) + ["ScreenCaptureKit", "AVFoundation", "PyObjCTools.AppHelper"]
old = platform.machine() == "x86_64"   # the last MediaPipe for Intel draws with matplotlib as soon as it is loaded
a = Analysis([os.path.join(here, "athena", "mac", "__main__.py")], pathex=[here], datas=data + more, binaries=dlls, hiddenimports=hidden,
             excludes=["gi", "scipy", "IPython", "pytest", "jax", "jaxlib", "tensorflow", "torch"] + ([] if old else ["matplotlib"]))
exe = EXE(PYZ(a.pure), a.scripts, [("X utf8=1", None, "OPTION")], exclude_binaries=True, name="Athena", console=False, upx=False)
all = COLLECT(exe, a.binaries, a.datas, name="Athena", upx=False)
BUNDLE(all, name="Athena.app", icon=os.path.join(here, "build", "athena.icns"), bundle_identifier="in.grabthrow.athena", version=os.environ.get("ATHENA_VERSION", "0.1.0"), info_plist={
    "LSUIElement": True, "LSMinimumSystemVersion": "13.0", "NSHighResolutionCapable": True, "LSApplicationCategoryType": "public.app-category.utilities",
    "NSCameraUsageDescription": "Athena looks for your hand while you throw, and for a code when you connect a device. The picture never leaves this Mac.",
    "NSAppleEventsUsageDescription": "Athena asks your browser which page is in front, and the Finder which files are chosen.",
    "NSLocalNetworkUsageDescription": "Athena sends what you throw straight to your phone.",
    "NSBonjourServices": ["_athena._tcp"]})
