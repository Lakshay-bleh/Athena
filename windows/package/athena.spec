# Makes the folder dist/Athena with Athena.exe: pyinstaller windows/package/athena.spec
import os
from PyInstaller.utils.hooks import collect_all, collect_submodules

here = os.path.abspath(os.path.join(SPECPATH, "..", ".."))
assets = "phone-app/app/src/main/assets"
data = [(os.path.join(here, f), to) for f, to in (("sounds", "sounds"), ("hand_landmarker.task", "."), ("face.tflite", "."), (assets + "/apps.json", assets), ("chrome-addon", "chrome-addon"),
        ("windows/athena.ico", "windows"), ("laptop/athena.png", "laptop"), ("LICENSE", "."), ("THIRD_PARTY.md", "."), ("LICENSES", "LICENSES"))]
more, dlls, hidden = collect_all("mediapipe", filter_submodules=lambda n: not any(p in n for p in (".genai", ".model_maker", ".test", "benchmark")))
shared = [f[:-3] for f in os.listdir(here) if f.endswith(".py") and not f.startswith("test_")]
ours = lambda n: n.split(".")[-1] not in ("film", "pretend", "proof", "rig", "stage")
hidden += shared + collect_submodules("windows", filter=ours) + collect_submodules("laptop", filter=ours) + collect_submodules("winrt") + ["comtypes.stream", "comtypes.persist"]
a = Analysis([os.path.join(here, "windows", "__main__.py")], pathex=[here], datas=data + more, binaries=dlls, hiddenimports=hidden,
             excludes=["gi", "matplotlib", "scipy", "IPython", "pytest", "jax", "jaxlib", "tensorflow", "torch"])
exe = EXE(PYZ(a.pure), a.scripts, [("X utf8=1", None, "OPTION")], exclude_binaries=True, name="Athena", console=False, icon=os.path.join(here, "windows", "athena.ico"), upx=False,
          version=os.environ.get("ATHENA_VERSION_FILE"))
COLLECT(exe, a.binaries, a.datas, name="Athena", upx=False)
