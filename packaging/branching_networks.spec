# PyInstaller recipe for the Mac app. Don't run it by itself: python3 packaging/build_mac.py does that.
# The app's code, shapes, presets and docs all go inside Branching Networks.app; src/netgrow_paths.py
# finds them there.
from pathlib import Path

ROOT = Path(SPECPATH).parent
VERSION = (ROOT / "packaging" / "VERSION").read_text().strip()
ICNS = Path(SPECPATH).parent / "build" / "BranchingNetworks.icns"   # build_mac.py makes it from app_icon.png

a = Analysis(
    [str(ROOT / "branching_networks.py")],
    pathex=[str(ROOT / "src")],
    datas=[(str(ROOT / "content"), "content"),
           (str(ROOT / "docs"), "docs"),
           (str(ROOT / "src" / "app_icon.png"), "."),
           (str(ROOT / "LICENSE"), "."),
           (str(ROOT / "README.md"), ".")],
    # netgrow_run is reached only from branching_networks.py's --check; the rest are found by walking imports
    hiddenimports=["netgrow_run", "PyQt6.QtSvg", "scipy.special._cdflib"],
    # Libraries on this Mac that other libraries can use but the app never does
    excludes=["torch", "torchaudio", "torchvision", "Cython", "google", "lxml", "jinja2",
              "psutil", "yaml", "sympy", "numba", "dask", "pandas", "IPython", "pytest",
              "tkinter", "PyQt5", "PySide6", "PySide2", "cv2", "skimage", "sklearn"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Branching Networks", console=False,
          target_arch="arm64", argv_emulation=False, codesign_identity=None)
coll = COLLECT(exe, a.binaries, a.datas, name="Branching Networks")
app = BUNDLE(
    coll, name="Branching Networks.app", icon=str(ICNS),
    bundle_identifier="com.joelertola.branchingnetworks", version=VERSION,
    info_plist={
        "CFBundleDisplayName": "Branching Networks",
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "LSMinimumSystemVersion": "12.0",   # Qt and SciPy are built for macOS 12 and later
        "LSArchitecturePriority": ["arm64"],
        "NSHighResolutionCapable": True,
        "NSHumanReadableCopyright": "Copyright 2026 Joe Lertola. GNU General Public License, version 3.",
    },
)
