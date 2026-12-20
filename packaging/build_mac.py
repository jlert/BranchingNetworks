"""Make the Mac download: dist/Branching Networks.app and dist/BranchingNetworks-<version>.dmg.

Run from anywhere:  python3 packaging/build_mac.py   (a few minutes; needs: pip3 install pyinstaller)

It builds the app with PyInstaller for Apple silicon (branching_networks.spec), grows two sample presets
with the built app, off screen and with the Mac's bare search path, so without Homebrew (a flat shape
read from SVG, and a sphere), and only then makes the disk image: the app, a shortcut to Applications,
and "How to open Branching Networks.txt". The app is not signed by Apple, so a Mac asks before opening
it the first time; the text file says what to do. The version is in packaging/VERSION.
"""
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST, BUILD = ROOT / "dist", ROOT / "build"
VERSION = (HERE / "VERSION").read_text().strip()
APP = DIST / "Branching Networks.app"
DMG = DIST / f"BranchingNetworks-{VERSION}.dmg"
ICNS = BUILD / "BranchingNetworks.icns"

HOW_TO_OPEN = f"""Branching Networks {VERSION}, for Macs with Apple silicon (M1 or later), macOS 12 or later.

1. Drag Branching Networks to the Applications folder.
2. Double-click it. The first time, the Mac says it can't check the app for malware, because
   Branching Networks isn't signed by Apple. Click Done.
3. Open System Settings, Privacy & Security. Near the bottom it says "Branching Networks" was
   blocked. Click Open Anyway, then Open Anyway again, and enter your Mac's password.

After that it opens like any other app.

The "?" on each section of the panel explains it, and Help > Control Atlas shows every control
in pictures. Pictures made with it: https://branching.joelertola.com
Source code: https://github.com/jlert/BranchingNetworks
Free to use, change and share under the GNU General Public License, version 3.
"""


def run(cmd, **kw):
    print("$", " ".join(str(c) for c in cmd), flush=True)
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def make_icns():
    """The Mac's icon file, from src/app_icon.png (1024 px)."""
    iconset = BUILD / "BranchingNetworks.iconset"
    shutil.rmtree(iconset, True)
    iconset.mkdir(parents=True)
    src = ROOT / "src" / "app_icon.png"
    for px in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            out = iconset / f"icon_{px}x{px}{'@2x' if scale == 2 else ''}.png"
            run(["sips", "-z", px * scale, px * scale, src, "--out", out], capture_output=True)
    run(["iconutil", "-c", "icns", iconset, "-o", ICNS])


def main():
    shutil.rmtree(DIST, True)
    shutil.rmtree(BUILD, True)
    make_icns()
    run(["/usr/bin/arch", "-arm64", sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
         "--distpath", DIST, "--workpath", BUILD / "pyinstaller", HERE / "branching_networks.spec"])
    shutil.rmtree(DIST / "Branching Networks", True)   # the loose copy; the .app holds the same files

    for preset in ("circle_2", "sphere_v001_simple"):
        print(f"\nChecking the built app, off screen, on {preset}:", flush=True)
        r = subprocess.run([APP / "Contents" / "MacOS" / "Branching Networks", "--check", preset],
                           capture_output=True, text=True, timeout=900,
                           env={"QT_QPA_PLATFORM": "offscreen", "HOME": str(Path.home()),
                                "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
                                "BRANCHING_NETWORKS_FOLDER": str(BUILD / "check_user_folder")})
        print(r.stdout)
        if r.returncode:
            print(r.stderr[-3000:])
            sys.exit("The built app failed its check; no disk image made.")

    stage = BUILD / "dmg"
    shutil.rmtree(stage, True)
    stage.mkdir(parents=True)
    run(["ditto", APP, stage / APP.name])   # ditto keeps the app's links and signatures
    (stage / "Applications").symlink_to("/Applications")
    (stage / "How to open Branching Networks.txt").write_text(HOW_TO_OPEN)
    run(["hdiutil", "create", "-volname", f"Branching Networks {VERSION}", "-srcfolder", stage, "-ov",
         "-format", "UDZO", DMG])
    size = lambda p: sum(f.stat().st_size for f in p.rglob("*") if f.is_file() and not f.is_symlink())
    print(f"\nMade {APP.relative_to(ROOT)} ({size(APP) / 1e6:.0f} MB) and {DMG.relative_to(ROOT)} "
          f"({DMG.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
