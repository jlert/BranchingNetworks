"""Where this project's data lives, resolved from the code's own place.

Every path here is absolute and derived from THIS FILE, never from the
folder you happen to be standing in.

HOUSEKEEPING.md, "Scripts name their data files two ways, and both
break": a bare string like "svg/lung_01_mask.png" resolves against your
working directory and breaks when the DATA moves, and `APP_DIR / name`
resolves against the script's folder and breaks when the SCRIPT moves.
On 20 September 2026 both happened at once, so the checks name their data
through here instead and neither can break them again.

    from netgrow_paths import content
    dom = ng.MaskDomain(content("svg/lung_01_mask.png"))
"""
import os
import sys
from pathlib import Path

# This file sits beside the engine in python_code/, which is one level
# down from the project folder. If the code ever moves again, this is the
# one line to change, and it is the only one.
ROOT = Path(__file__).resolve().parent.parent
# Inside the Mac app PyInstaller builds (the app folder's packaging/),
# the code and the content/ and docs/ folders all sit in one folder of the
# app's own. Never true here.
if getattr(sys, "frozen", False):
    ROOT = Path(sys._MEIPASS)

# In the app folder (made by make_app_folder.py) the data is in
# content/ and docs/, beside src/.
CONTENT = ROOT / "content"
DOCS = ROOT / "docs"
ARCHIVE = ROOT / "archive"
REFERENCE = ROOT / "reference"

SVG = CONTENT / "svg"
MESHES = CONTENT / "meshes"
VOLUMES = CONTENT / "3D_volumes"
PRESETS = CONTENT / "presets"
LIGHTWAVE = CONTENT / "Lightwave_2026"

# Where a person's OWN files go: their settings, the presets they save,
# and the first export of a shape that came with the app. None in this
# project, which keeps Joe's setup exactly as it always was: settings in
# ~/.branching_networks, presets in the content folder's presets/,
# exports beside the shape. The app folder (make_app_folder.py) sets it to
# a folder of the user's own, as Blur Sharpen does, because there the
# content folder belongs to the app and is only read. Request 50, step 2.
# BRANCHING_NETWORKS_FOLDER puts it somewhere else; the tests do.
USER = Path(os.environ.get("BRANCHING_NETWORKS_FOLDER")
            or Path.home() / "Library" / "Application Support"
            / "Branching Networks")


def content(rel):
    """The absolute path of something in the content folder, named the
    way the checks have always named it: content("svg/lung_01_mask.png").
    Returned as a string, because that is what the loaders take."""
    return str(CONTENT.joinpath(*str(rel).split("/")))


def doc(rel):
    """The same, for something in the documentation folder."""
    return str(DOCS.joinpath(*str(rel).split("/")))
