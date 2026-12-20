"""
netgrow_app8.py

Interactive front end for the branching-network engine, with 3D SHAPES.

VERSION 8 was made on 18 December 2026 as a copy of netgrow_app7.py, the
first step of the calmer interface Joe asked for after months away
(documentation/interface_proposal.md, "The order of the work", step 1).
app7 is untouched and still runs. Step 1 changes only WHERE the controls
are: the panel is on the RIGHT of the picture, 440 px wide as in Blur
Sharpen, and the seven tabs are sections that open and close, drawn by
sections.py, which is Blur Sharpen's own file copied unchanged. Same
controls, same names, same order inside each section; the bottom buttons
are as they were, under the sections. The open sections are remembered.
Version 8 keeps its own settings file, settings_v8.json, and starts from
version 7's the first time it runs.

The sections are reached by INDEX through SectionTabs, which answers the
few QTabWidget calls the app and its tests make (addTab, tabText, widget,
currentIndex, setCurrentIndex), so tab_3d and the rest still name a
section and smoke_app8 reads the panel the way smoke_app7 does.

Everything below this paragraph was written for version 7 and still holds
unless a later note says otherwise.

VERSION 7 header:

VERSION 7 was made on 15 September 2026 as a straight copy of
netgrow_app6.py, at Joe's request, before the trunk exclusion zone
(feature request 15) went in: "this looks like a big change so before
making any changes to the Network application, can you increment the
version number so that the current version remains intact?" app6 is left
exactly as it was, tabs rearranged (request 19) and all, and still runs.
Version 7 keeps its own settings file, settings_v7.json, and starts from
version 6's the first time it runs.

Everything below this paragraph was written for version 6 and still holds
unless a later note says otherwise.

netgrow_app5.py is untouched and still runs. This is a copy of it plus one
new thing, and it is the one the whole tab layout was rearranged for in
version 5: the shape no longer has to be flat. Load a mesh and the network
grows either INSIDE it or ON its skin, with the trunk read from a two-point
polygon in the file. The engine side is netgrow_solid.py; see SURFACES.md.

That header note from version 5 turned out to be right, and is left below
because it is the reason this version was small: "Shape is now the one
place that says where the network lives, so a 3D surface or volume domain
becomes another entry in a combo that is already there, rather than another
tab." That is exactly what happened.

WHAT A 3D SHAPE CHANGES, AND WHAT IT DOES NOT
---------------------------------------------
Nothing about the solver, the tips, the trunk controls or the export. Every
knob on Growth, Look and 3D means the same thing and does the same work.
Three things in the APP have to change, and only three:

  the preview   a flat network is drawn straight; a 3D one is projected,
                and the projection needs to be turned. Two modes, because
                they want different things: a WIREFRAME redraws fast
                enough to drag, and a SHADED pass shows the real tubes but
                takes a second or two, so it runs when the mouse comes up
                and is abandoned if you start dragging again.
  the trunk     the draggable handles are 2D and cannot place a point on a
                surface in space. A 3D shape takes its trunk from the file
                instead, which is the whole reason two-point polygons are
                read, and the handles hide.
  the outputs   PNG and SVG draw what the preview draws. The 3D export
                needs nothing: it already takes the network on screen.

WHY THE TABS WERE REORGANISED
-----------------------------
Version 4 had two tabs, Network and 3D, which is a split by OUTPUT FORMAT.
That split was about to fail. A network grown on the SURFACE of a 3D object
or inside its VOLUME is a SHAPE question, not a mesh question, and under
that arrangement it had no home: not 2D, not about polygons. Confining the
tips is the same kind of question and made the problem immediate.

So the split is now by STAGE of the pipeline, which is the algorithm's own
structure:

    Shape    where the network may live, and where it must END.
             Shape and root, Tips, Density painting.
    Growth   how the solver behaves. Density, Structure, Trunk,
             Capillaries, Variation.
    Look     the 2D drawing. Appearance.
    3D       turning it into geometry. Unchanged from version 4.

Every group already existed and only Tips is new. The gain is that Shape is
now the one place that says where the network lives, so a 3D surface or
volume domain becomes another entry in a combo that is already there,
rather than another tab.

REARRANGED AGAIN ON 15 SEPTEMBER 2026, at Joe's word. The Tips box was
"a little confusing and hard to find as it's far from the other controls",
so it went to the TOP of Growth, where it is the first thing that decides
the growth. Density painting went into Growth's Density box: "That seems
more logical to me." And trunk width and tip width left Look for a tab of
their own, Network Width, because the trunk exclusion zone (feature request
15) is to sit beside them and will make the trunk width a GROWTH setting.
The Second tab follows suit with a Width box of its own. Now:

    Shape          the shape, its trunks, presets. Shape and root.
    Growth         where the tips go and how the solver behaves. Tips,
                   Density (with the painting), Structure, Trunk,
                   Capillaries, Variation.
    Network Width  how wide the drawn vessels are. Width.
    Look           the rest of the 2D drawing. Appearance, Meander.
    3D             turning it into geometry.
    Second         the second network, every box in the same order.

Presets store controls by KEY, never by tab, so every preset loads exactly
as before; smoke_app6.py asserts the layout and the keys.

The old promise still holds and is worth restating: nothing on the 3D tab
ever re-solves. Everything on Shape and Growth does; Look and Network Width
redraw.

HOW 2D WORK CARRIES INTO 3D, WHICH IS THE POINT
-----------------------------------------------
The 3D exporter does not have its own copy of anything. netgrow_mesh.read()
reduces a Network or a JoinedNetwork to one common form, positions, edges,
flow, side, the Murray exponent, the domain and the roots, and everything
downstream works on that. So a change to the solver that shows up in those
arrays shows up in the mesh with no work at all: a new cost term, a new
lattice, branch asymmetry, terminal tufts, a direction field. The app helps
by exporting THE NETWORK ON SCREEN rather than re-solving, so what you see
is what you get.

The seam where a 2D change would NOT carry through by itself is anything
that adds a new per-edge property, a new colour rule for instance. That
lives in netgrow_mesh._from_network and _from_joined, and those two
functions are the only place to touch.

Interactive front end for the branching-network engine (netgrow.py, v1).

The engine is not reimplemented here: every image this app makes is one the
scripts could make too. The app gathers parameters, runs the solve on a
background thread, and draws the result.

Draft / final split
-------------------
Full density takes 30 to 50 seconds, far too slow to drag a slider against,
so while you adjust anything the app regrows at a low terminal count (about
2 seconds) on a background thread. Press Render Final for the real thing.
This is honest because the engine is deterministic and scale-consistent: the
draft has the same trunk, the same major limbs and the same style as the
final, just fewer twigs.

Threading
---------
Exactly ONE solve runs at a time. A new request cancels the running one and
waits for it to stop before starting; the finished thread is kept referenced
until Qt says it has ended. (Replacing a running QThread instead lets Python
collect it mid-run, and Qt aborts the process with "Destroyed while thread
is still running" — that was a real crash.)

Typing past a slider
--------------------
Every slider's number box accepts a much wider range than the slider covers.
The slider spans the useful range; type into the box to go beyond it.

What is new in this version (netgrow_app.py is untouched and still works)
------------------------------------------------------------------------
* Fast scattering, about 9x quicker, so high densities are practical. The
  original sampler is still there behind a tick box if you ever want an
  older image reproduced exactly.
* Export dialog: choose the pixel width, up to 20,000. Height, dpi, print
  size and an estimate are all shown before you commit.
* Scroll wheel zooms the canvas, and there is a Fit button. See the note on
  the toolbar's magnifier below.

Zooming
-------
The magnifier in the toolbar zooms IN when you drag with the left button
and OUT when you drag with the right button, which is not obvious. The
house icon resets, and the left arrow steps back through previous views.
This version adds the scroll wheel, which is easier: roll to zoom about
the pointer, and press Fit to see everything again.

App 8 (step 7, 19 December 2026) has no toolbar and so no magnifier: a View
box above the picture with minus and plus, the wheel, double-click, and a
drag on the picture to move it (Shift-drag on a 3D shape, where a drag
turns it).

Run:  python3 netgrow_app4.py
"""

import functools
import html
import inspect
import json
import os
import re
import sys
import tempfile
import time
import traceback
from pathlib import Path

import numpy as np
from dataclasses import replace

import matplotlib
matplotlib.use("QtAgg")
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from matplotlib.collections import LineCollection, PolyCollection

from PyQt6.QtCore import QEvent, Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import (QAction, QActionGroup, QDesktopServices, QIcon,
                         QKeySequence)
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog,
    QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QMessageBox,
    QPushButton, QScrollArea, QSlider, QSpinBox, QVBoxLayout, QWidget,
    QDialog, QDialogButtonBox, QSplitter, QTabWidget,
    QLayout, QSizePolicy, QToolButton, QAbstractButton, QAbstractSpinBox,
    QMenu, QPlainTextEdit,
)

import netgrow as ng
import netgrow_cap2 as c2
import netgrow_target as tg
import netgrow_solid as nsd
import netgrow_anim as na
import netgrow_solveranim as sa
import netgrow_animview as anv
import netgrow_mesh as nm
import netgrow_meander as mdr
import netgrow_lwo as lwo
import netgrow_usd as usd
import netgrow_avoid as nav
import netgrow_layers as ly
# Blur Sharpen's control panel, copied unchanged (version 8)
from PyQt6 import sip
from sections import (HEADER_H, HelpButton, Section, SectionPanel,
                      is_dark, quiet)
from mac_app import set_app_name

APP_DIR = Path(__file__).resolve().parent
APP_ICON = APP_DIR / "app_icon.png"      # step 9; make_mac_app.py draws it
# The shapes, the presets and the folders the file dialogs open in moved
# into the content folder on 20 September 2026. They used to sit beside
# the code, which is why this was APP_DIR everywhere.
from netgrow_paths import CONTENT as CONTENT_DIR
from netgrow_paths import DOCS as DOCS_DIR
# The user's own folder, or None in Joe's project: see netgrow_paths.
# With one, the settings, saved presets and first exports go there, and
# nothing is read from ~/.branching_networks (request 50, step 2).
from netgrow_paths import USER as USER_DIR
SETTINGS_HOME = (Path.home() / ".branching_networks" / "settings_v8.json"
                 if USER_DIR is None else USER_DIR / "settings.json")
# NETGROW_SETTINGS lets tests use a scratch file instead of your own
SETTINGS = Path(os.environ.get("NETGROW_SETTINGS", SETTINGS_HOME))
SETTINGS_V7 = Path.home() / ".branching_networks" / "settings_v7.json"
SETTINGS_V6 = Path.home() / ".branching_networks" / "settings_v6.json"
SETTINGS_V1 = Path.home() / ".branching_networks" / "settings.json"
SETTINGS_V2 = Path.home() / ".branching_networks" / "settings_v2.json"
SETTINGS_V3 = Path.home() / ".branching_networks" / "settings_v3.json"
SETTINGS_V4 = Path.home() / ".branching_networks" / "settings_v4.json"
SETTINGS_V5 = Path.home() / ".branching_networks" / "settings_v5.json"
# Pointing NETGROW_SETTINGS at a file means THAT file, with no inheriting
# from an older version behind your back. Without this the headless test
# picked up whatever shape and join style were last used in app3, so it
# passed or failed depending on the machine it ran on.
SETTINGS_PINNED = "NETGROW_SETTINGS" in os.environ
# The older versions' files are Joe's, so a copy with a folder of its
# own never reads them, even on his Mac.
SETTINGS_INHERIT = not SETTINGS_PINNED and USER_DIR is None
DEFAULT_SHAPE = CONTENT_DIR / "svg" / "lung_01.svg"
DRAFT_TERMINALS = 450
POINTS_SLOW = 120_000        # warn beyond this many routing points
POINTS_MAX = 600_000         # refuse beyond this, rather than run out of RAM

# The floor of the detail ratio, on the slider, in the box, and in every
# place that divides by it. It was 1.05 until 16 September 2026, on the
# reasoning that below 1 the lattice is coarser than the tips it has to
# carry. True, and Joe found the look that produces worth having: tips
# merge onto shared lattice nodes, the network thins to a few heavy
# limbs, and in artery and vein the two trees fence each other out of
# whole regions. Measured on hexigon_1, nothing fails and nothing leaves
# the shape down to 0.1 in either kind, flat, in a volume or on a skin;
# the one failure is artery and vein at a few dozen terminals, which says
# "no lobules could be formed; raise the detail ratio", the right advice.
# Below 0.1 the interior lattice is all but gone and only the outline's
# own tips are left, so nothing new happens there.
#
# The SLIDER stops at 1 and only the BOX goes lower, at Joe's word: below 1
# is for experiments, interesting on a single trunk and not much use for
# artery and vein, so the slider keeps its travel for the everyday range.
# That is a deliberate exception to "a slider's floor is its box's floor",
# and the tooltip says to type.
DETAIL_MIN = 0.10
DETAIL_SLIDER_MIN = 1.0

# HOW BIG A POINT IS, and there is one answer since version 7. The PNG
# export draws the VIEW across a figure this many inches wide, and a line
# width in points is 1/72 inch of that. Since 20 September 2026 that view
# is the PAGE plus padding, not the shape plus padding, so a point is a
# point on the artboard: see Main.view_box and Main.units_per_point. Until 15
# September 2026 that was the only place the number lived, and the SVG
# export used 700 pixels per shape unit instead, which drew every line 2.2
# times thinner relative to the shape (measured on hexigon_1: 0.00317
# shape units per point in the PNG, 0.00143 in the SVG). The trunk
# exclusion zone needs a trunk width in the shape's own units, so the
# width had to mean one thing: Joe chose the PNG's, and the SVG now draws
# to it too. `units_per_point` is where it is computed, for the zone and
# for the SVG both. The on-screen preview still draws in screen points,
# which at Joe's window size agrees with the PNG within 3% and gets
# thinner relative to the shape as you zoom in, so fine work can be seen.
PAGE_INCHES = 8.0

# Pixels per shape unit in an exported SVG. It sets the numbers in the
# file and nothing else: line widths are converted into it from points
# through `units_per_point`, so the drawing is the same size whatever
# this is. It was a bare 700 inside `export_svg` until the layered
# export needed the same number for the routing grid.
SVG_PX = 700

SEEDED_ROOTS = {str(DEFAULT_SHAPE): [-0.30, -0.10, 1.0, 0.30, 0.19]}

# ---------------- export names ----------------
#
# Joe asked for three things and they are one mechanism: the first export
# of a shape should be named after the SHAPE, the next should offer the
# folder and the name he chose last time, and a tick box should number
# them.
#
# The memory is kept PER SHAPE, beside the trunk positions and for the
# same reason: it is a fact about that drawing rather than about the
# sliders, so it does not belong in a preset. The FOLDER is remembered
# per kind as well, because a PNG and an LWO go to different places, and
# the NAME is shared across kinds, because box_new.png and box_new.lwo
# are one piece of work in two formats.
#
# The version NUMBER is not stored at all. It is read back off the DISK
# each time: the highest box_NNN already sitting in that folder, plus
# one. A stored counter drifts the moment you rename a file, delete one,
# or export from somewhere else, and nothing would ever check it; the
# folder is the truth. It also keeps a matched set in step, because each
# kind counts its own files, so box_003.png and box_003.lwo are the same
# network.
EXPORT_EXT = {"png": (".png",), "svg": (".svg",), "psd": (".psd",),
              "3d": (".lwo", ".obj", ".usda"), "gif": (".gif",)}
# Two or more digits, so a shape genuinely called lung_01 keeps its own
# number and simply continues from it rather than becoming lung_01_001.
# The optional v is because Joe's own objects are named that way,
# cap_v001.lwo and artery_vein_uv_tree_v002.lwo, so a versioned export
# beside them has to continue his series rather than start a rival one.
VERSION_RE = re.compile(r"^(.*?)_(v?)(\d{2,})$", re.I)


def split_version(name):
    """A file name without its extension, as (base, prefix, width).

    prefix is "" or "v" as it was typed, width is how many digits. Both
    are None when the name carries no number at all, which is a
    different answer from zero and is what tells the caller to go and
    look at the folder instead.
    """
    hit = VERSION_RE.match(name)
    if hit:
        return hit.group(1), hit.group(2), len(hit.group(3))
    return name, None, None


def disk_version(folder, base, exts, pre=None):
    """The highest base_NNN already in `folder` with one of those
    extensions, as (number, prefix, width). (0, None, None) when there is
    nothing there, or when the folder cannot be read at all, which is the
    same answer a fresh name wants.

    `pre` is the style we already know we are writing in, "v" or "", and
    then only files in THAT style count. It matters because a version and
    a frame number are the same string: LightWave writes
    pulse_animation_beds_v003_000.png, so in Joe's render folders a
    trailing _NNN is a FRAME and only _vNNN is a version. Without this a
    still exported beside 264 frames would be offered number 265.
    """
    pat = re.compile(re.escape(base) + r"_(v?)(\d+)$", re.I)
    try:
        here = os.listdir(folder)
    except Exception:
        return 0, None, None
    best = (0, None, None)
    for f in here:
        stem, ext = os.path.splitext(f)
        if ext.lower() not in exts:
            continue
        hit = pat.match(stem)
        if not hit or (pre is not None and hit.group(1).lower() != pre.lower()):
            continue
        if int(hit.group(2)) >= best[0]:
            best = (int(hit.group(2)), hit.group(1), len(hit.group(2)))
    return best


# A PRESET BESIDE EVERY EXPORT. Joe, 19 September 2026: tick a box and
# each export leaves a preset beside itself, named after it, so
# my_image.png gets my_image.netgrow.json in the same folder and the
# settings that made a picture can be found again from the picture.
#
# The one thing it must not do is quietly destroy another export's
# preset. The name is shared across kinds on purpose (see EXPORT_EXT), so
# box.png followed by box.lwo both want box.netgrow.json, and if the
# settings changed in between, writing the second over the first would
# leave box.png with somebody else's settings and no way to tell. So a
# preset already at that name is only replaced when it holds the SAME
# settings (the new file is added to its list) or when every file it was
# made for is gone or is being written over right now. Otherwise the new
# one takes the format into its name, box.lwo.netgrow.json. A preset
# saved by hand carries no list of files and is never replaced.
PRESET_EXT = ".netgrow.json"
# what decides the network, and so what "the same settings" means
PRESET_CORE = ("shape", "params", "roots", "roots_v", "roots2", "roots2_v")


def preset_core(d):
    """The network-deciding part of a preset, as a string two presets can
    be compared by. Through JSON, so a tuple on one side and the list it
    becomes on disk compare equal."""
    return json.dumps({k: d.get(k) for k in PRESET_CORE}, sort_keys=True)


def shape_in_content(path):
    """A shape's place inside the content folder, as text with forward
    slashes ("svg/basic_svg/circle_2.svg"), or None when it is anywhere
    else. Saved in a preset beside the absolute path, so a preset of one
    of the app's own shapes still finds it on another machine or after
    the app has moved (request 50, step 2)."""
    if not path:
        return None
    try:
        return Path(path).resolve().relative_to(CONTENT_DIR).as_posix()
    except (ValueError, OSError):
        return None


def preset_shape(data, preset_file=None):
    """Where a preset's shape is on THIS machine.

    A preset names its shape by the absolute path it had when it was
    saved, and since 20 December 2026 also by `shape_in_content` when it
    was one of the content folder's. The presets that come with the app
    name theirs by that place alone, as a relative "shape". Tried in
    order: the path as saved; a relative one in the content folder, then
    beside the preset; `shape_in_content`. When none is there the saved
    path comes back as it was (a relative one inside the content folder),
    and the load asks about it as it always has: "The preset's shape has
    moved". A preset whose saved path is still there loads exactly as
    before.
    """
    shape = data.get("shape")
    if not shape:
        return shape
    p = Path(shape)
    tries = []
    if p.is_absolute():
        if p.exists():
            return shape
    else:
        tries.append(CONTENT_DIR / p)
        if preset_file:
            tries.append(Path(preset_file).parent / p)
    rel = data.get("shape_in_content")
    if isinstance(rel, str) and rel:
        tries.append(CONTENT_DIR / rel)
    for t in tries:
        if t.exists():
            return str(t.resolve())
    return shape if p.is_absolute() else str(CONTENT_DIR / p)


def preset_trunk(got, saved_shape):
    """One trunk's position from a preset's dict of them: the one filed
    under the preset's own shape, or else the only one there is."""
    if not isinstance(got, dict):
        return None
    if saved_shape in got:
        return got[saved_shape]
    return next(iter(got.values()), None)


def place_export_preset(data, made, here, stem, ext):
    """Where the preset for one export goes, and what it holds.

    `data` is the preset, `made` the record of this export with `files`
    naming what was written into `here`. Returns (path, body): body is
    `data` with an `exports` list, this export last.
    """
    here = Path(here)
    written = set(made["files"])
    names = ([stem + PRESET_EXT, f"{stem}.{ext}{PRESET_EXT}"]
             + [f"{stem}.{ext}.{i}{PRESET_EXT}" for i in range(2, 1000)])
    for name in names:
        path = here / name
        if not path.exists():
            return path, dict(data, exports=[made])
        try:
            with open(path) as fh:
                old = json.load(fh)
        except Exception:
            continue                    # unreadable: not ours to replace
        if not isinstance(old, dict) or not isinstance(old.get("exports"),
                                                       list):
            continue                    # saved by hand
        # what it was made for that is still there and not being replaced
        keep = []
        for e in old["exports"]:
            if not isinstance(e, dict):
                continue
            left = [f for f in e.get("files", [])
                    if f not in written and (here / f).exists()]
            if left:
                keep.append(dict(e, files=left))
        if preset_core(old) == preset_core(data):
            return path, dict(data, exports=keep + [made])
        if not keep:
            return path, dict(data, exports=[made])
    raise RuntimeError(f"no free name for a preset beside {stem}")



DEFAULTS = dict(
    terminals=4500, draft_terminals=450, detail=3.0,
    stem_len=0.19, fast_sample=True,
    pad_pct=3.0, show_outline=True, lattice='hex', jitter=0.33, bundle=0.80, trunk=0.45, join_strength=0.0,
    join_ratio=8.0, noise_amp=1.0, stem_wiggle=40.0, stem_bare=0.40,
    # murray 3.0 and flow_var 0.0 are what every version before them did,
    # so the defaults reproduce existing work exactly
    murray=3.0, flow_var=0.0,
    stem_join_penalty=2.5, seed=3, noise_seed=11,
    trunk_pt=7.0, tip_pt=0.16, color_mode="Solid", cmap="inferno",
    # 0 is no zone, which is every version before 7
    trunk_zone=0.0,
    # ---- tips GROWN IN ROUNDS (feature request 36, 29 September 2026).
    # Off, which is every version before it: the tips are scattered
    # before the solve. The three dials are only read when it is on.
    grow_rounds=False, grow_front=0.0, grow_step=2.0, grow_stop=100.0,
    # ---- the LAYERS under the network (feature requests 10 to 13,
    # 20 September 2026). Both off, which is every version before them.
    # `draw_layers` puts the drawing's own colour areas, and the
    # scattered tufts, behind the network; `show_grid` draws the routing
    # lattice the branches were allowed to travel on, and costs a re-grow
    # the first time it is turned on because the engines only keep the
    # lattice when asked to.
    draw_layers=False, layer_fill=35.0, show_grid=False, grid_fill=30.0,
    straighten=0.0, guide=True,
    # meander: post-solve, Look tab, nothing re-solves. NOT called
    # "wander": that label is already taken by noise_amp on Growth, and
    # two controls with one name is how the atlas got written twice.
    meander=1.0, meander_scale="Radius", meander_bends=2.0,
    meander_wavelength=0.35,
    # capillary mode
    net_kind="Single trunk", lobule_gap=0.72, cap_join="Smoothed",
    cap_repel=3.0, tip_toll=6.0, smooth_strength=0.45, smooth_iters=12,
    smooth_rings=2, cap_blend_span=0.0,
    cost_strength=1.6, cost_invert=False,
    # ---- where the tips are allowed to be. "Fill the shape" is what
    # every version until now did, and is the default.
    tips_from="Fill the shape", tips_canopy=0.12, tips_comb=1.0,
    tips_background=0.0,
    tips_tufts=40, tips_tuft_size=0.05, tips_exchange=0.0,
    # ---- 3D. Radii are in MILLIMETRES in the panel and metres in the file,
    # because 15 mm reads and 0.015 does not.
    m_size=1.0, m_trunk_mm=15.0, m_tip_mm=1.1, m_tip_taper=0.35,
    m_sides_trunk=12, m_sides_tip=4, m_ring=1.0, m_cap="One ring",
    m_z_radius=0.10, m_z_depth=0.0, m_z_noise=0.0, m_z_noise_scale=0.6,
    m_z_blend=3.0, m_z_image_amount=0.0, m_segments=1,
    m_morphs=False, m_morph_scale=150.0, m_morph_uniform=5.0,
    m_uv_tree=True, m_tree_order="Centre", m_v_mode="Automatic",
    m_tree_alt="None",
    m_canvas=True, m_format="Both", m_sketch="None", m_steady=True,
    m_side_fade=True, m_grown=False, m_tree_maps=False, m_surface="",
    # ---- separate arteries and veins into two layers (25 September
    # 2026, replacing request 21's weave). "Off" is what every version
    # before it exported. The gap is in millimetres like the tube sizes;
    # 30 is Joe's pick, layer 7 of square_1_layers_comparison_v002.lwo.
    # For its first hour it was `m_sep_gap` in tip diameters, which
    # `sep_gap_mm` converts.
    m_sep="Off", m_sep_outside="Arteries", m_sep_gap_mm=30.0, m_sep_ease=0.3,
    # ---- a SECOND network woven through the first. Off by default, and
    # off is bit-identical to every version before it. These five say how
    # it RELATES to the first; everything it shares with the first network
    # is in SECOND_DEFAULTS below, under the same names with second_ in
    # front.
    second_on=False, second_amount=1.0, second_price=6.0,
    second_clear=1.0, second_name="collagen",
    # ---- the Animation tab (22 September 2026). These lived in the
    # export dialog until Joe said "since the controls have gotten quite
    # complicated, I wonder if they deserve to be promoted to a regular
    # tab". Being panel controls now, they are in _control_table, so they
    # ride in presets and the atlas walk sees them, neither of which was
    # true while they were in a dialog. On 23 September the FILE
    # questions followed them, and the dialog went altogether: Joe wanted
    # to change the frame rate and the export size while PREVIEWING,
    # which a dialog you only meet on the way to saving a file cannot do.
    # There is no `anim_terms` since 27 September 2026 (request 43): the
    # animation is of the network ON SCREEN, so it has no count of its
    # own. An old preset carrying one loads without complaint, because
    # apply_params reads only the keys in its table.
    anim_what="Growth",
    anim_kind="PNG sequence",
    anim_frames=120, anim_px=1600, anim_fps=24, anim_hold=24,
    anim_watch=True,
    anim_ease=1.0, anim_bend=0.0, anim_settle=0.16, anim_stiff=1.0,
    anim_overshoot=1.7,
    anim_crowd=0.0, anim_crowd_when="swell", anim_crowd_release=0.45,
    anim_crowd_reach=6.0, anim_crowd_yield=0.25, anim_crowd_wall=4.0,
    anim_pass_even="paced by movement", anim_pass_ink=0.10,
    anim_pass_width=0.5,
)

# The Animation tab's three menus. One place, because the value a combo
# puts in the settings is its TEXT: these strings ARE the saved format.
ANIM_WHAT = ["Growth", "Solver passes"]
ANIM_WHEN = ["swell", "fade"]
ANIM_CLOCK = ["paced by movement", "one step per pass"]
# The format was an INDEX while it lived in the dialog, because a dialog
# reads its own combo back by index. On the tab it is a control like any
# other, so it is stored as TEXT; `load_settings` converts an old file.
# Short labels on purpose: a combo saves its TEXT, and a widget's
# minimum width is the widest thing in it. What each one is for is in
# the tooltip, where a sentence belongs.
ANIM_KIND = ["PNG sequence", "Animated GIF"]


def is_gif(kind):
    """Is this animation format the GIF one?

    One reader, because the value has been an INDEX and is now TEXT, and
    an export preset written yesterday still holds the index. `1`, `"1"`
    and the GIF label all mean GIF; anything else means PNG frames.
    """
    if isinstance(kind, str):
        return "gif" in kind.lower() or kind.strip() == "1"
    return bool(int(kind or 0))

# The settings that belong to ONE network, as opposed to the shape, the
# page or the export. Since 14 September 2026 the second network has its
# own copy of every one of them, on the Second tab, at Joe's request: "I
# would like independent control over the second network." Each is saved
# as second_<the main network's own key>, so one rule names all of them
# and a preset can be read without a lookup table.
#
# The values are what the second network looked like before it had these
# controls, the near-uniform collagen fibre, so turning it on still gives
# what it always gave. The colours are the ones that were picked out in
# the first picture of a two-trunk second network: green, purple and
# yellow, chosen to read against the red and blue of the first.
SECOND_DEFAULTS = dict(
    net_kind="Single trunk",
    detail=3.0, point_pattern="Hexagonal", jitter=0.33, guide=True,
    bundle=0.97, trunk=0.05, join_strength=0.0, join_ratio=8.0,
    noise_amp=0.9, straighten=0.0, murray=14.0, flow_var=0.0,
    stem_len=0.05, stem_wiggle=40.0, stem_bare=0.30, stem_join_penalty=3.0,
    cap_join="Smoothed", lobule_gap=0.72, cap_repel=3.0, tip_toll=6.0,
    smooth_strength=0.45, smooth_iters=12, smooth_rings=2,
    seed=7, noise_seed=12,
    trunk_pt=1.1, tip_pt=0.825, color_mode="Solid", cmap="viridis",
    trunk_zone=0.0,
    cap_blend_span=0.0,
    meander=1.0, meander_scale="Radius", meander_bends=2.0,
    meander_wavelength=0.35,
    m_trunk_mm=2.3, m_tip_mm=2.0, m_tip_taper=0.35,
    m_sides_trunk=8, m_sides_tip=4,
)
DEFAULTS.update({"second_" + k: v for k, v in SECOND_DEFAULTS.items()})
SECOND_COLOURS = {"A": "#1e8449", "V": "#6c3483", "C": "#d4ac0d",
                  "N": "#b8860b"}

# What the second network was called before it had its own controls, and
# which of the new ones each became. `migrate_second` is the one place
# that reads these.
SECOND_RENAMED = {"second_uniform": "second_murray",
                  "second_noise": "second_noise_amp",
                  "second_stem": "second_stem_len"}


def migrate_second(p, live=None):
    """A settings dict or preset from before the Second tab, as one after.

    NOTHING MAY CHANGE IN THE PICTURE OR THE FILE. The old second network
    was grown with a handful of its own dials and took everything else
    from the FIRST network or from the engine's defaults, silently. So
    the new controls are filled in with exactly what it was being handed:
    the first network's detail ratio, point pattern, jitter and trunk
    wiggle, the first network's wander seed plus one, the engine's own
    trunk toll of 3, a flat line width with the tip at three quarters of
    it, a tube 1.15 times as thick at the trunk, and no meander, since the
    Look tab's meander never reached it.

    Checked against files made by the app before the change, on the lung
    as single trunk and as artery and vein, draft and final, and inside a
    mesh: both networks, the drawn widths and colours, the LWO and the OBJ
    are byte for byte identical. Two things are not, and both are the last
    digit of a float. The second network's own SVG writes a tip stroke of
    0.82 where it wrote 0.83, because 1.1 x 0.75 is 0.8250000000000001 and
    the number box holds 0.825. And 52 of 9,717 normal components in a USD
    moved by at most 3e-17, values that are zero in all but name.

    `live` is what the panel holds now. A first-network setting the dict
    does not carry is read from there, because that is where the old
    second network read it from: a preset missing its detail ratio left
    the detail ratio on screen alone, and the second network was grown
    with that. Falling back to the factory value instead gave a different
    second network inside a mesh, and the fingerprint test caught it.

    Returns a new dict and leaves the argument alone. A dict that already
    has the new controls, or never had a second network, comes back as it
    went in.
    """
    p = dict(p)
    live = live or {}

    def get(k, dflt):
        return p.get(k, live.get(k, dflt))
    old = any(k in p for k in ("second_uniform", "second_pt", "second_mm",
                               "second_noise", "second_stem",
                               "second_colour"))
    if not old or "second_murray" in p:
        return p
    for a, b in SECOND_RENAMED.items():
        if a in p:
            p[b] = p.pop(a)
    pattern = p.get("point_pattern")
    if pattern is None and ("fast_sample" in p or "lattice" in p):
        pattern = (DART if not p.get("fast_sample", True) else
                   "Square" if p.get("lattice", "hex") == "square"
                   else "Hexagonal")
    if pattern is None:
        pattern = live.get("point_pattern", "Hexagonal")
    width = float(p.pop("second_pt", 1.1))
    mm = float(p.pop("second_mm", 2.0))
    solo = p.pop("second_colour", SECOND_COLOURS["N"])
    p.update(
        second_net_kind="Single trunk",
        second_detail=float(get("detail", 3.0)),
        second_point_pattern=pattern,
        second_jitter=float(get("jitter", 0.33)),
        # the old second network was never guided by its own draft
        second_guide=False,
        second_bundle=0.97, second_trunk=0.05,
        second_join_strength=0.0, second_join_ratio=8.0,
        second_straighten=0.0, second_flow_var=0.0,
        second_stem_wiggle=float(get("stem_wiggle", 40.0)),
        second_stem_bare=0.30, second_stem_join_penalty=3.0,
        second_noise_seed=int(get("noise_seed", 11)) + 1,
        second_trunk_pt=width, second_tip_pt=width * 0.75,
        second_color_mode="Solid", second_cap_blend_span=0.0,
        second_meander=1.0,
        second_m_tip_mm=mm, second_m_trunk_mm=mm * 1.15,
        second_m_tip_taper=float(get("m_tip_taper", 0.35)),
        second_m_sides_trunk=max(4, min(int(get("m_sides_trunk", 12)), 8)),
        second_m_sides_tip=max(3, min(int(get("m_sides_tip", 4)), 6)),
    )
    cols = dict(SECOND_COLOURS)
    cols["N"] = solo
    p["second_cap_colours"] = cols
    return p

# the panel says it in words, MeshParams wants the token
CAP_KIND = {"Flat": "flat", "One ring": "one", "Two rings": "two",
            "Open": "none"}
TREE_ORDER = {"Centre": "centre", "Indent": "indent"}
V_MODE = {"Automatic": "auto", "Along the flow": "flow",
          "Along the flow, evened": "pulse",
          "Arteriovenous potential": "potential",
          "Potential, evened": "route", "From the nearest root": "root"}
SKETCH = {"None": "none", "Distance from the root": "depth",
          "Distance, even amounts": "depth_even", "Limbs": "limb",
          "One per vessel": "vessel", "Artery and vein": "side"}

# Where an artery and a vein cross (request 21). "Front" is +z on a flat
# network, the front "trunks forward" means, and outward on a skin.
SEPARATE = {"Off": "off", "By branch radius": "branch",
            "By trunk radius": "trunk"}
SEP_OUTSIDE = {"Arteries": "arteries", "Veins": "veins"}


def sep_gap_mm(p):
    """The separation gap in millimetres from a settings dict. It was
    `m_sep_gap`, in tip diameters, for an hour on 25 September 2026, and
    a settings file or preset saved then says so: convert it by its own
    tip size rather than reading 10 tip diameters as 10 mm."""
    if "m_sep_gap_mm" in p:
        return float(p["m_sep_gap_mm"])
    if "m_sep_gap" in p:
        return float(p["m_sep_gap"]) * 2.0 * float(p.get("m_tip_mm", 1.1))
    return 30.0

JOIN_KIND = {"Smoothed": "smooth", "Averaged": "merge",
             "Link": "link", "Bed": "bed"}
# version 3.0 spelled these out in full; keep old settings files working
JOIN_MIGRATE = {"Averaged, smoothed": "Smoothed", "Averaged point": "Averaged",
                "Capillary link": "Link", "Capillary bed": "Bed"}

COLOR_MODES = ["Solid", "Thickness", "Depth"]
# the colour menu said Black before the network got a colour chip
COLOR_MIGRATE = {"Black": "Solid"}
COLOR_BY = {"Solid": None, "Thickness": "thickness", "Depth": "depth"}

TIPS_FROM = ["Fill the shape", "The shape outline",
             "The drawing's colours", "Scattered tufts"]

DART = "Dart throwing"
NET_KINDS = ["Single trunk", "Artery and vein"]
PATTERNS = ["Hexagonal", "Square", DART]
JOIN_STYLES = ["Smoothed", "Averaged", "Link", "Bed"]
CMAPS = ["inferno", "viridis", "plasma", "magma", "cividis", "coolwarm",
         "Reds", "Blues", "gray", "gray_r"]
MEANDER_SCALES = ["Radius", "Length"]

# ONE table of the controls a network owns: the label on its row, its
# range, and its tooltip. The main network's widgets and the Second tab's
# are both built from it, so the two cannot drift apart in range or in
# name. `smoke_app6.py` checks the finished panel against this: a row on
# one tab and not the other, or a label spelled two ways, fails the test.
#
# kind   knob: lo, hi and whatever else Knob takes
#        spin: a QSpinBox with `range`
# tip    a key into TIPS, or the tooltip itself
NET_SPEC = {
    # Density
    "detail": ("detail ratio", "knob",
               dict(lo=DETAIL_SLIDER_MIN, hi=6.0, decimals=2,
                    hard_lo=DETAIL_MIN, hard_hi=99.0),
               "detail"),
    "jitter": ("point jitter", "knob",
               dict(lo=0.0, hi=0.5, decimals=3, hard_hi=1.5), "jitter"),
    # Structure
    "bundle": ("twig branchiness", "knob",
               dict(lo=0.50, hi=1.00, hard_lo=0.30, hard_hi=2.00), "bundle"),
    "trunk": ("trunk dominance", "knob",
              dict(lo=0.00, hi=0.70, hard_hi=0.95), "trunk"),
    "join_strength": ("hierarchy (0 = off)", "knob",
                      dict(lo=0.00, hi=2.00, hard_hi=6.0), "hier"),
    "join_ratio": ("hierarchy limit", "knob",
                   dict(lo=4.0, hi=60.0, decimals=1, hard_lo=1.5,
                        hard_hi=2000.0), "hratio"),
    "noise_amp": ("wander", "knob", dict(lo=0.00, hi=2.00, hard_hi=6.0),
                  "noise"),
    "straighten": ("straighten big", "knob",
                   dict(lo=0.00, hi=3.00, hard_hi=20.0), "straighten"),
    "murray": ("uniform thickness", "knob",
               dict(lo=2.00, hi=12.00, hard_lo=1.50, hard_hi=200.0),
               "murray"),
    "flow_var": ("uneven demand", "knob", dict(lo=0.00, hi=2.00, hard_hi=6.0),
                 "flow_var"),
    # Trunk
    "stem_len": ("length", "knob", dict(lo=0.00, hi=0.50, hard_hi=1.5),
                 "slen"),
    "stem_wiggle": ("wiggle", "knob",
                    dict(lo=0.0, hi=80.0, decimals=0, hard_hi=180.0), "swig"),
    "stem_bare": ("bare fraction", "knob",
                  dict(lo=0.00, hi=0.80, hard_hi=0.98), "sbare"),
    "stem_join_penalty": ("entry toll", "knob",
                          dict(lo=1.0, hi=6.0, hard_hi=50.0), "stoll"),
    # Capillaries
    "lobule_gap": ("terminal size", "knob",
                   dict(lo=0.30, hi=1.20, hard_lo=0.10, hard_hi=2.0),
                   "lobule"),
    "cap_repel": ("avoidance", "knob", dict(lo=0.0, hi=8.0, hard_hi=20.0),
                  "repel"),
    "tip_toll": ("terminal toll", "knob", dict(lo=1.0, hi=12.0, hard_hi=50.0),
                 "toll"),
    "smooth_strength": ("smooth strength", "knob",
                        dict(lo=0.0, hi=1.0, hard_hi=4.0), "sstr"),
    "smooth_iters": ("smooth passes", "knob",
                     dict(lo=0, hi=40, decimals=0, step=1, hard_hi=200),
                     "sit"),
    "smooth_rings": ("smooth spread", "knob",
                     dict(lo=1, hi=6, decimals=0, step=1, hard_hi=20),
                     "srings"),
    # Width, on the Network Width tab (on Look's Appearance box until
    # 15 September 2026). The trunk width can be typed down to 0.05 because the
    # second network's old "second width" could, and a fibre is drawn that
    # thin; the slider still starts at 1.
    "trunk_pt": ("trunk width", "knob",
                 dict(lo=1.0, hi=16.0, hard_lo=0.05, hard_hi=80.0),
                 "trunk_pt"),
    "tip_pt": ("tip width", "knob",
               dict(lo=0.05, hi=1.50, decimals=3, hard_lo=0.01,
                    hard_hi=20.0), "tip_pt"),
    # Feature request 15, version 7. In TRUNK WIDTHS, at Joe's word: 0 is
    # none, 1 keeps branches out of the trunk's own drawn width, 2 out of
    # twice it. 0 to 2 on the slider, more typed, the house pattern.
    "trunk_zone": ("trunk exclusion zone", "knob",
                   dict(lo=0.0, hi=2.0, hard_hi=10.0), "trunk_zone"),
    "cap_blend_span": ("fade to capillary", "knob",
                       dict(lo=0.0, hi=12.0, hard_hi=60.0), "blend"),
    # Meander
    "meander": ("amount", "knob",
                dict(lo=1.00, hi=1.60, hard_lo=1.0, hard_hi=3.0), "meander"),
    "meander_bends": ("bends per vessel", "knob",
                      dict(lo=0.5, hi=8.0, hard_lo=0.25, hard_hi=40.0),
                      "meander_bends"),
    "meander_wavelength": ("trunk wavelength", "knob",
                           dict(lo=0.05, hi=1.00, hard_lo=0.01, hard_hi=4.0),
                           "meander_wavelength"),
    # Vessel size
    # Two decimals, where it had one, and the tip width three: an old
    # preset's second network becomes 1.15 times its fibre radius at the
    # trunk and 0.75 times its line width at the tip, and a number box
    # with too few places rounds those, which moves the tube.
    "m_trunk_mm": ("trunk radius, mm", "knob",
                   dict(lo=0.5, hi=60.0, decimals=2, hard_lo=0.001,
                        hard_hi=1000.0), "m_trunk"),
    "m_tip_mm": ("tip radius, mm", "knob",
                 dict(lo=0.05, hi=10.0, decimals=2, hard_lo=0.001,
                      hard_hi=1000.0), "m_tip"),
    "m_tip_taper": ("tip narrowing", "knob",
                    dict(lo=0.0, hi=1.0, decimals=2), "m_taper"),
    # Polygons
    "m_sides_trunk": ("sides at the trunk", "spin", dict(range=(1, 64)),
                      "m_sides_trunk"),
    "m_sides_tip": ("sides at the tip", "spin", dict(range=(1, 32)),
                    "m_sides_tip"),
}
# Where the second network's slider wants a different SPAN from the first
# one's. Only the slider: the typed box, the label and the meaning are the
# same. Its thickness defaults to 14, a near-uniform fibre, which the first
# network's 2 to 12 slider could not even show.
SECOND_SPAN = {"murray": (3.0, 30.0)}
# and where its tooltip has something more to say
SECOND_TIP = {"murray": "second_uniform", "m_tip_mm": "second_mm"}

TIPS = dict(
    # ---- the Grow in rounds box, feature request 36
    grow_rounds=(
        "Grow the tips in rounds, instead of scattering them all before "
        "the solve.\n\n"
        "Each round, any part of the shape that no vessel is close enough "
        "to feed is hungry. New tips sprout just outside the fed edge, "
        "where the hungry tissue calls loudest, and the whole network is "
        "solved again, starting from the vessels the last round left. So "
        "the vessels that led the growth become the trunks, and the "
        "network looks grown rather than planned.\n\n"
        "Off scatters the tips as every version before it did, and gives "
        "exactly the network it always gave.\n\n"
        "terminals still sets the tip count: a grown network lands within "
        "about 10 to 15% of what scattered tips give. follow the draft "
        "does nothing here, because a grown draft's vessels are where its "
        "own rounds put them.\n\n"
        "Slower than scattering, 3 to 10 times. Measured on the lung at "
        "4,500 tips and a path detail of 6: 11 seconds with an even "
        "front and 26 with a fingered one, against 3 scattered.\n\n"
        "Flat shapes, one trunk, and tips that fill the shape, for now. "
        "Anywhere else the box greys out and says why."),
    grow_front=(
        "How the growth front advances.\n\n"
        "0, an even front: every spot along the fed edge sprouts each "
        "round, so the network grows outward as a ring, and the finished "
        "network keeps faint growth rings.\n\n"
        "1, a fingered front: only the loudest tenth of the edge sprouts "
        "each round, and the call of the hungry tissue carries far. A "
        "bump that sticks out into open ground hears more hunger than a "
        "bay beside it, so it wins and sticks out further. The fingers "
        "race ahead and become the big trunks.\n\n"
        "In between blends the two. Type past 1 for fewer, longer "
        "fingers; above about 1.5 a growth can take thousands of "
        "rounds.\n\n"
        "One dial for what the prototype had as two, how much of the front "
        "sprouts and how far the call carries, because both push the same "
        "way."),
    grow_step=(
        "How far past the fed edge a round may sprout, in feeding radii "
        "(how far a vessel feeds the tissue around it).\n\n"
        "Short steps give a lumpy, slower front; long leaps scatter each "
        "round's sprouts more widely. It changes the front while it grows "
        "much more than the finished network. The pictures were made at "
        "2."),
    grow_stop=(
        "Stop growing once this much of the shape is fed, to keep a "
        "network part way through its growth: fingers reaching into "
        "ground not yet served, the look that is lost once everything "
        "fills in.\n\n"
        "100 grows until nothing is hungry enough to be worth a tip. The "
        "share is measured on the routing points, so a finished network "
        "reads 96 to 99, not 100."),
    meander=(
        "Make the vessels WANDER instead of running straight between "
        "their junctions, the way a capillary or a marsh creek does.\n\n"
        "The number is SINUOSITY: the vessel's length divided by the "
        "straight-line distance between its two ends. 1.00 is off and "
        "returns exactly the network the solver produced. Real vessels "
        "run about 1.1 in quiet tissue and 1.2 to 1.5 in a healing "
        "wound; tumour vasculature goes higher still.\n\n"
        "Every vessel is given the same sinuosity whatever its size, so "
        "this sets HOW MUCH they wander and `scale by` sets how big the "
        "wandering is. Above about 1.3 the finest vessels have too few "
        "vertices to bend smoothly and start to look angular.\n\n"
        "It runs after the solve and changes no topology, so nothing "
        "re-grows when you move it."),
    meander_scale=(
        "What decides the SIZE of the wandering.\n\n"
        "Radius: the wavelength is proportional to the vessel's own "
        "radius, so a thick vessel gets a few long slow bends and a twig "
        "gets short tight ones. This is the one to use on a capillary "
        "bed. Measured there, wiggle size against radius correlates "
        "+0.72 with this and -0.10 with Length.\n\n"
        "Length: every vessel gets the same NUMBER of bends over its own "
        "length. On a single trunk the two look nearly identical, "
        "because a tree's vessel length already tracks its radius at "
        "+0.80. In a capillary bed the same figure is +0.03, so Length "
        "makes every vessel wiggle at the same size there."),
    meander_bends=(
        "Length mode only. How many bends a vessel gets over its whole "
        "length, whatever its size. 1.5 to 2.5 reads as a river; above "
        "about 6 it stops being a meander and becomes crinkle."),
    meander_wavelength=(
        "Radius mode only. The wavelength of the THICKEST vessel's "
        "meander, as a fraction of the whole shape. Every thinner vessel "
        "gets a proportionally shorter one.\n\n"
        "A vessel is never given a bend longer than itself: a short twig "
        "whose radius asks for a long wavelength would otherwise be bent "
        "into a loop several times its own length and drawn as a long "
        "straight line across the picture."),
    guide=(
        "Start the final render from the layout the draft found, instead "
        "of letting it discover a different one.\n\n"
        "Every edge of the finer graph looks for the nearest vessel of the "
        "draft, and if it finds one carrying a real share of the flow it "
        "begins already believing that traffic runs there. It is a "
        "starting point, not a constraint: every pass is free to "
        "renegotiate it, which is the only kind of rule this solver does "
        "not eventually undo.\n\n"
        "Measured, the big vessels of a dense render sit 0.13 draft tip "
        "spacings from the draft's with this on, against 0.25 to 0.35 "
        "with it off. Costs no extra time.\n\n"
        "OFF, and disabled, in artery and vein mode. Measured, it does "
        "not work there and at high density it makes things worse: big "
        "vessel drift went from 1.24 draft tip spacings unguided to 2.25 "
        "guided. Two trees competing for the same ground have many "
        "near-equal arrangements, and biasing the start just tips the "
        "competition into a different one.\n\n"
        "Disabled, too, while Grow in rounds is ticked: a grown draft's "
        "vessels are where its own rounds put them, so there is no layout "
        "for a final to follow.\n\n"
        "What it cannot do is make a 450-tip draft LOOK like a 45,000-tip "
        "render. The dense one has three more generations of vessel below "
        "the draft's finest, so its middle sizes sit lower in the range "
        "and read as thinner. The draft previews the layout, not the "
        "weight."),
    straighten=(
        "Fractal wiggle. 0 leaves every vessel as wiggly as every other, "
        "which is what versions up to now did and what makes a dense "
        "render look uniformly restless.\n\n"
        "Above 0 each vessel is pulled onto its OWN course, ignoring the "
        "side branches hanging off it, by an amount that rises with its "
        "size. A trunk then runs nearly straight through its own forks "
        "while the twigs keep wandering, the way a real artery does "
        "against its capillaries.\n\n"
        "Measured turning per unit length against the thinnest vessels: "
        "off it runs 1.00, 1.40, 0.92, 0.86, 0.24 from twig to trunk, "
        "which is flat and worst in the middle. At 1.0 it runs 1.00, "
        "0.73, 0.43, 0.25, 0.14, so every doubling of radius roughly "
        "halves the wiggle.\n\n"
        "There is no ceiling at 1. Above it the per-step strength is held "
        "and the number of passes grows, so the big vessels keep "
        "straightening while the taper holds and the twigs still never "
        "move. Measured at 4.0 the bands run 1.00, 0.53, 0.27, 0.23, "
        "0.22, and nothing leaves the shape.\n\n"
        "`wander` still sets how much anything wiggles at all. This sets "
        "how that is shared out by size."),
    cap_join=(
        "How the artery is joined to the vein at a terminal.\n\n"
        "Smoothed: the two tips become one point and the vessels "
        "around it are relaxed, so the artery runs into the vein without a "
        "corner. This is the one to use.\n"
        "Averaged: the same merge, with no relaxing.\n"
        "Link: the two tips stay separate and one capillary is drawn "
        "between them.\n"
        "Bed: a rounded arcade of several capillaries."),
    lobule=(
        "How far apart the arterial tip and the venous tip of one terminal "
        "sit, as a fraction of the spacing between terminals. This is the "
        "size of a capillary bed, and it is the real control over how much "
        "the two trees appear to interleave."),
    repel=(
        "How hard each tree avoids the other's channels. 0 lets them "
        "overlap and the picture turns to hash. 3 gives a clear "
        "interdigitation."),
    toll=(
        "The toll a path pays for touching a terminal. A path that ENDS at "
        "one pays it once; a path that passes THROUGH pays it twice, so "
        "passing through is always the more expensive thing to do and the "
        "solver routes around instead. This is what stops a capillary "
        "joining the middle of a trunk. At 1 it is off, and only 18% of "
        "terminals end up being true dead ends instead of 91%."),
    sstr=(
        "Smoothing strength, as in LightWave Modeler's Smooth: each point "
        "moves this fraction of the way toward the average of the points "
        "it is joined to.\n\n"
        "The box goes to 4 if you want to play. Past 1 a point does not "
        "stop at the average, it shoots past it, and with more than one "
        "pass that oscillates and can tear the geometry. It is there to "
        "experiment with, not because it is sensible."),
    sit="How many times the smoothing is repeated.",
    srings=(
        "How far out from each join the smoothing reaches, in vessel "
        "segments. The strength tapers to nothing at the last one, so there "
        "is no seam where the smoothing stops. Higher smooths more and "
        "shrinks more: at 2 the network loses about 11% of its total vessel "
        "length, at 8 about 15%."),
    blend=(
        "Fade the artery and vein colours into the capillary colour as the "
        "vessels get fine, so a trunk leaves deep red and arrives at the "
        "bed pink.\n\n"
        "The number is where the fade starts, in capillary radii. 0 is off "
        "and every vessel keeps its flat colour. 5 means a vessel five "
        "times a capillary's radius is still fully red, and everything "
        "thinner slides toward the capillary colour. Larger fades over a "
        "wider range of sizes.\n\n"
        "It used to fade by distance from a join instead of by size, which "
        "only ever touched the one or two thinnest segments beside each "
        "join and was invisible at any sensible zoom.\n\n"
        "It also sets where the \"side_fade\" weight map in 3D export "
        "starts to fall."),
    draft=("How many terminals the quick preview uses while you adjust "
           "things.\n"
           "450 keeps every change nearly instant. Raising it shows more of "
           "the fine detail without pressing Render Final, at the cost of a "
           "slower response to each slider move.\n"
           "It is used as set even when it is MORE than the terminals "
           "above, so a draft can show more branches than the final will."),
    lattice=("The arrangement the points sit on, which decides the "
             "directions a branch is allowed to travel.\n"
             "Hexagonal gives sixfold combs, like a fern or a feather. "
             "Square gives right angles, like weaving or hatching.\n"
             "Only matters when jitter is low; at 0.33 the lattice "
             "is invisible either way.\n\n"
             "Dart throwing is the original scatterer, and it is a "
             "different thing rather than a third lattice. It flings a "
             "point down at random, and if it lands too close to one "
             "already placed it is thrown away and tried again, so there "
             "is a GUARANTEED minimum gap. Measured, it never puts two "
             "points closer than 1.00 spacings; a hexagonal lattice "
             "jittered by 0.33 sometimes puts them at 0.49, so the "
             "lattice occasionally clumps in a way this never does.\n\n"
             "It costs about 9x the time: measured on the lung, 7.1 "
             "seconds against 62.3 at 20,000 tips. Point jitter greys out "
             "when it is chosen, because there is no lattice to nudge the "
             "points off."),
    jitter=("How far each point is nudged off its lattice position.\n"
            "0.33 (default) looks completely scattered and organic.\n"
            "0 leaves the lattice perfectly regular, and the branches "
            "inherit its symmetry: measured direction bias rises from "
            "1.8x to about 6x, which is the fern or weave look.\n"
            "Anything between slides smoothly from one to the other."),
    fast=("Fast scattering: lays the points on a jittered lattice instead "
          "of the slower dart-throwing method. About 9x quicker at the same "
          "density, and the network it produces differs about as much as a "
          "draft differs from its final.\n"
          "Untick to reproduce images made before this version exactly."),
    export=("Width of the exported image in pixels. Height follows the "
            "shape. The picture looks identical at every size, only finer."),
    terminals=(
        "How many end-tips (the finest twigs) the network has.\n"
        "This is the single density control. Doubling it roughly halves the "
        "spacing between tips, so the picture gets finer, not bigger.\n"
        "It is used only by Render Final. The preview is grown at draft "
        "terminals, so moving this changes nothing on screen until you "
        "render.\n"
        "Cost: time and memory grow with it. 4,500 takes about 25 s."),
    detail=(
        "How much finer the invisible routing lattice is than the tip "
        "spacing.\n"
        "Branches may only travel along that lattice, so this sets how much "
        "room a branch has to wander between one tip and the next.\n"
        "Type into the box to go past the slider: it accepts up to 99, "
        "and the estimate under these controls tells you what it will "
        "cost before you commit.\n"
        "1.5 = branches run nearly straight and angular. 3 (default) = "
        "natural meander. 5+ = slightly smoother, and much slower: cost "
        "grows with the SQUARE of this number.\n\n"
        "BELOW 1 the lattice is COARSER than the tips, which is a look of "
        "its own rather than a finer or coarser version of the normal "
        "one. Tips that land on the same lattice point merge, so the "
        "inside of the shape thins to a few heavy limbs while the tips "
        "along the outline stay. With artery and vein nearly every "
        "lattice point becomes a capillary tip, a tree may not pass "
        "through the other tree's tips, and the two fence each other out "
        "of whole regions, leaving parts of the shape empty. The lower, "
        "the emptier. Most worth trying on a single trunk.\n"
        "The slider stops at 1: TYPE into the box to go lower, down to "
        "0.1. At a few dozen terminals artery and vein can fail down "
        "there, and says so.\n"
        "For a sparser network of the NORMAL look, lower the terminals "
        "instead."),
    bundle=(
        "How freely the SMALLEST vessels branch.\n"
        "1.0 = every twig keeps its own channel: the river-delta / fan look. "
        "0.67 = Murray's law, the vascular look. Lower = twigs merge early "
        "into fewer, heavier lines.\n\n"
        "The box goes to 2, but the real ceiling is 1 PLUS trunk "
        "dominance: past that the solver clips it and nothing more "
        "changes. Measured at trunk dominance 0.45, values up to 1.6 still "
        "did something and 1.6 and 3.0 were identical. At trunk dominance "
        "0, anything at or above 1.0 is identical."),
    trunk=(
        "How much of that branching freedom the THICK vessels lose.\n"
        "0 = all sizes behave alike. Higher = big vessels merge harder than "
        "small ones, so flow gathers into dominant trunks while the "
        "periphery stays feathery."),
    hier=(
        "Blend between the two looks: 0 = twigs may sprout anywhere, "
        "including straight off a trunk. Higher = a branch may only join a "
        "vessel of comparable size, so twigs must gather into a limb before "
        "meeting a main. 1.6 is full strength."),
    hratio=(
        "The size threshold the rule uses, in FLOW. 8 means a branch must "
        "carry at least one eighth of the vessel it joins.\n"
        "Flow 8 is a 2x radius ratio, 27 is 3x, 64 is 4x. Lower = stricter. "
        "Only has an effect when hierarchy is above 0."),
    noise=(
        "How much branches meander.\n"
        "0 = shortest paths, which run straight at the root and read as a "
        "fan. 1 = organic wander. 2 = restless and curly."),
    slen=("How far the trunk runs from the root before anything may branch "
          "off it, as a fraction of the shape's width. Also set by dragging "
          "on the canvas."),
    swig=("How much the trunk bows on its way in, in degrees. 0 is a ruler "
          "line, 40 reads as natural, 70+ looks gnarled."),
    sbare=("The fraction of the trunk nearest the root that is kept "
           "completely bare. Nothing may attach there at all, so the trunk "
           "emerges cleanly the way a real bronchus does."),
    stoll=("Extra cost charged for joining the trunk along its length. A "
           "thick limb spreads the toll over lots of flow and can pay it; a "
           "single twig cannot. Raise it for a barer trunk."),
    seed=("Changes every point and inlet: a completely different network in "
          "the same style. Deterministic, so a number you like can be "
          "written down and returned to."),
    nseed=("Keeps the layout but re-routes the meander: a family "
           "resemblance rather than a new network."),
    trunk_pt=("Drawn width of the thickest vessel, in points. A point is "
              "measured as it is in the PNG export, which draws the view "
              "8 inches across, so the SVG export draws the same width.\n\n"
              "While trunk exclusion zone is above 0 this also sizes the "
              "zone, so changing it grows the network again."),
    tip_pt=("Drawn width of the finest twig, in points.\n\n"
            "While trunk exclusion zone is above 0 this also sizes the zone "
            "near the top of the trunk, where the trunk tapers toward it, "
            "so changing it grows the network again."),
    trunk_zone=(
        "Keeps branches and tips out of the TRUNK, from its base to the "
        "top of its handle on the canvas (Trunk length, in Branches). "
        "In trunk widths: 0 is off, 1 keeps them out of the width "
        "the trunk is drawn at, 2 out of twice that.\n\n"
        "Two things happen while the network grows. Travel inside the zone "
        "costs more, so twigs stop running along beside the trunk, and "
        "tips that would sit inside the zone are dropped, because a tip is "
        "a place the network must reach and no price talks it out of "
        "going there. Branches still leave the trunk; they cross the zone "
        "on the way out.\n\n"
        "The zone is sized by trunk width and tip width, so while it is "
        "on, those two and padding grow "
        "the network again instead of only redrawing it.\n\n"
        "In 3D the network is the same one, so the zone carries into the "
        "mesh. The TUBES take their thickness from trunk radius in "
        "3D export, though, and can still overlap if that is set wider than "
        "the width the zone was grown for."),
    m_size=("The larger side of the whole artboard, in metres. LightWave's "
            "default unit is the metre, so 1.0 arrives as 1 m.\n\n"
            "This measures the ARTBOARD, not the drawn shape. The lung comes "
            "out 0.77 x 1.00 m with the vessels filling 0.46 x 0.87 of it. "
            "That is deliberate: the artboard is written as its own layer, "
            "so you can line it up with the same artboard in Illustrator and "
            "an image painted there projects onto the network in register."),
    m_trunk=("Radius of the thickest vessel, in millimetres. This is the 3D "
             "twin of the drawn trunk width, and it uses the same law, so "
             "the object matches the picture you already tuned by eye."),
    m_tip=("Radius of the finest twig, in millimetres."),
    m_taper=("Narrow each terminal tip to this fraction of its radius. 0 "
             "leaves the tip full width, 0.5 halves it. It is what stops a "
             "twig ending in a blunt dome."),
    m_sides_trunk=("Polygons around the thickest vessel. 12 is round enough "
                   "under subdivision; 20 and up only matters if you plan to "
                   "look down the barrel of the trunk."),
    m_sides_tip=("Polygons around the finest twig. Every vessel in between "
                 "is interpolated between this and the trunk, so capillaries "
                 "stay cheap while the trunk stays round. 4 is enough for "
                 "something a millimetre across.\n\n"
                 "Below 3 a vessel stops being a tube:\n\n"
                 "2 gives a RIBBON, one flat strip of quads across the "
                 "vessel's own width. No inside, so the surfaces come out "
                 "double sided.\n\n"
                 "1 gives a POLYLINE, a chain of two-point polygons down "
                 "the centre, which LightWave draws as an edge. It carries "
                 "no width of its own: edge width in LightWave is set per "
                 "OBJECT, so every two-point polygon in the file shares "
                 "one. That is the whole reason everything else here is "
                 "built as tubes.\n\n"
                 "Set the tip to 1 and the trunk to 12 and the finest "
                 "vessels cost one point each while the big ones stay "
                 "round. On the test circle that took 5,758 points down to "
                 "2,706, and neither end is capped, because there is "
                 "nothing to close.\n\n"
                 "One oddity to know: at 3 and above the count is forced "
                 "EVEN, so asking for 3 gives you 4. That is left over from "
                 "the all-quad junction work, which was rejected."),
    m_ring=("How far apart the rings sit ALONG a vessel, measured in that "
            "vessel's own radius. 1 means a ring every radius. Near the "
            "trunk the network's own nodes are closer together than the "
            "trunk is wide, 6.3 mm apart on a 15 mm vessel, which is wasted "
            "geometry; this thins them out. 0 keeps every node."),
    m_cap=("How a vessel's two ends are closed, and the biggest single lever "
           "you have on polygon count, because a network is mostly ends: the "
           "lung is 1,499 vessels, so 2,998 of them.\n\n"
           "Measured against two rings: one ring 82%, flat 59%. Coarsening "
           "sides and ring spacing over the whole network only reaches 89%, "
           "so reach for this first. At normal viewing one ring is "
           "indistinguishable from two. Flat is visibly squared off. Open "
           "leaves holes and is for further modelling."),
    m_z_radius=("Lifts thick vessels out of the plane and pushes thin ones "
                "back, which reproduces in 3D the overlap the flat drawing "
                "gets for free by drawing thick vessels last. Negative puts "
                "the trunks behind instead."),
    m_z_depth=("Lifts by path length from the root, so the network becomes a "
               "shallow dome deepening away from the trunk."),
    m_z_noise=("A smooth undulation, as a fraction of the object size. This "
               "is the one that stops it looking pressed flat."),
    m_z_noise_scale=("Feature size of that undulation, in shape widths. "
                     "Small makes it crinkly, large makes it a gentle bow."),
    m_z_blend=("Smooths the relief along each vessel, over this many local "
               "radii. Depth from vessel size alone comes out as a "
               "staircase, because flow is constant along a run and steps at "
               "a junction. This is what makes it a surface rather than a "
               "flight of stairs. It moves depth only, never the taper."),
    m_sep=("Puts the arteries and the veins in two LAYERS either side of "
           "a gap, so their tubes cannot run through each other, and the "
           "capillaries cross the gap from one to the other. Along z on a "
           "flat network, along the surface's normal on a skin; `outside` "
           "says which tree goes which way.\n\n"
           "By branch radius: every vessel RESTS on the gap, so a trunk "
           "rides high and a twig sits close to it, and a branch settles "
           "from its parent onto its own height.\n"
           "By trunk radius: every artery at one height and every vein at "
           "another, as if each tree were moved as a whole.\n\n"
           "Nothing looks for crossings: the layers alone keep the two "
           "apart. Artery and vein only, flat or on a skin; a network "
           "grown inside a volume has no \"up\" to separate along."),
    m_sep_outside=("Which tree goes on the OUTSIDE: outward along the "
                   "surface's normal on a skin, toward the viewer on a flat "
                   "network (+z here, and the side facing LightWave's "
                   "default camera once the LWO is written). The other "
                   "tree goes the other way."),
    m_sep_gap_mm=("The gap between the two layers, in millimetres, like "
                  "the trunk and tip sizes above, and scaled into a mesh's "
                  "own units the same way they are. With By trunk radius "
                  "the trunks' centres are half the gap plus a trunk "
                  "radius from the middle.\n\n"
                  "On a skin, keep the layers well inside the surface's "
                  "tightest bend: where the surface turns sharply, a "
                  "vessel pushed out on one side can reach one pushed in "
                  "on the other."),
    m_sep_ease=("By branch radius only. How far along a branch it takes to "
                "settle from its parent's centre down onto its own height, "
                "as a share of the branch's length. Small drops a branch "
                "quickly onto the gap; 1 lowers it gradually all the way "
                "to its end. A branch never bends tighter than a tube can, "
                "whatever this says."),
    m_z_image=("A grey PNG read as a height field, white high. Line it up "
               "with the artboard layer and the network drapes over it."),
    m_uv_tree=("Write a SECOND UV map beside the ordinary tube unwrap. In "
               "the ordinary one, u runs right round the vessel; in the tree "
               "map each vessel gets one narrow column of its own, so there "
               "is no seam and the map is a readable picture of the "
               "branching. v is identical in both, so a texture that only "
               "reads v behaves the same either way.\n\n"
               "Both go into the LWO and you pick one per texture. OBJ has "
               "room for one, and gets the ordinary one."),
    m_tree_alt=("Writes a SECOND tree map, tree2_UV, with the same layout "
                "but a different flow direction, so you can keep the "
                "correct one and a different one side by side in the same "
                "object and choose per texture without exporting twice.\n\n"
                "Arteriovenous potential is the one worth having: it is "
                "what version 4.0 used, and its motion across the network "
                "reads more smoothly because nothing waits at the "
                "capillary. It is also WRONG, in that a pulse doubles back "
                "inside 38 of 329 vessels. Use it where the look matters "
                "more than the direction.\n\n"
                "Costs about another 16% of the file."),
    m_tree_order=("Centre puts a vessel's own line in the middle of "
                  "everything hanging off it, which reads as a dendrogram. "
                  "Indent puts the trunk hard left and reads as an indented "
                  "list."),
    m_v_mode=("Which way a texture animated along v travels.\n\n"
              "Automatic is right for both kinds and is what you want. With "
              "one trunk it is path length from the trunk. With two it is "
              "Along the flow.\n\n"
              "Along the flow puts v = 0 at the artery trunk and v = 1 at "
              "the vein trunk, and guarantees that v climbs in the "
              "direction the blood moves along EVERY vessel: out from the "
              "artery trunk to its tips, across the capillary, and in from "
              "the venous tips to the vein trunk. Measured on the test "
              "circle, 0 of 329 vessels double back. Both trees keep real "
              "distance, so the pattern moves at a constant speed; the one "
              "place it is stretched is the handover at each capillary, "
              "where a shallow join hands a low arterial v to a high "
              "venous one.\n\n"
              "Along the flow, evened reaches every capillary at the same "
              "moment, half way along v, so the speed changes from branch "
              "to branch instead. It moves the step onto larger vessels "
              "rather than removing it.\n\n"
              "The other three run backwards in places, and each is a look "
              "of its own. Arteriovenous potential is the smoothest, with "
              "no step at the capillary, and is what version 4.0 did; it "
              "doubles back inside 38 of 329 vessels, which shows as a "
              "pulse meeting itself in the middle of a vessel, and it is "
              "the usual choice for \"save 2nd flow tree UV\". Potential, "
              "evened is an early attempt at the same idea, 135 of 329. "
              "From the nearest root is what version 3 did, and exactly "
              "right for a single trunk; with two, both trunks sit at "
              "v = 0 with a ridge between them, 165 of 329. All three also "
              "rebuild an object made with them.\n\n"
              "The control atlas has a picture of all six moving."),
    m_steady=("Writes a weight map called \"steady\", which is 1 wherever "
              "the animated texture moves at its ordinary rate and fades to "
              "0 on the handful of capillary segments where it hands over "
              "from artery to vein in one step.\n\n"
              "Multiply a displacement by it and the handover stops "
              "displacing anything, while every vessel you can actually see "
              "is untouched. Measured, the biggest step it leaves open is "
              "0.008 of the range against 0.59 unmasked, 76 times smaller, "
              "and it only ever touches vessels under about 14% of trunk "
              "radius.\n\n"
              "The handover itself cannot be removed: the route from the "
              "arterial trunk through a capillary and out to the venous "
              "trunk varies from 2.20 to 4.51 in length on the test "
              "network, so a pulse arriving by a short route has to wait "
              "for one arriving by a long route, and one number per vertex "
              "has nowhere to put that wait except in one step.\n\n"
              "Only written for artery and vein. A single trunk has no "
              "handover, so the map would read 100% everywhere."),
    m_grown=("Writes a weight map called \"grown\", for animating the "
             "network being built in LightWave.\n\n"
             "Every export already carries a map called \"depth\", which "
             "is how far each point is from the root, 0% at the trunk and "
             "100% at the furthest tip. That is also WHEN each point "
             "appears in the growth animation, so an envelope running 0 to "
             "100% over your shot reveals the network exactly as the "
             "animation here does.\n\n"
             "\"grown\" is the other half: the moment everything BELOW "
             "that point has arrived, which is when the vessel reaches its "
             "full thickness. At a tip it equals \"depth\", because a tip "
             "is full size as soon as it exists. At the trunk it is 100%, "
             "because the trunk is not finished until the last twig is.\n\n"
             "Use them together: reveal by \"depth\", and drive thickness "
             "between \"depth\" and \"grown\", so the trunk goes on "
             "swelling while the twigs fill in. Both are on the same clock, "
             "so they can be compared directly. Note the two are EQUAL at a "
             "tip, so guard the division if you take (t - depth) / (grown - "
             "depth).\n\n"
             "Off by default: it is one more map in every file, and only "
             "worth writing when you mean to animate the growth.\n\n"
             "Written for an artery and a vein too, since 21 September "
             "2026. Each tree is timed from its OWN root, so the arteries "
             "grow out from the arterial trunk and the veins from the "
             "venous one, and every capillary is full size the moment it "
             "appears."),
    m_tree_maps=(
        "Writes two more weight maps, \"tree_depth\" and \"tree_grown\": "
        "the same pair as \"depth\" and \"grown\", but measured along "
        "each tree from its OWN trunk.\n\n"
        "Use them for growing an artery and a vein. \"depth\" is measured "
        "from whichever trunk is NEAREST, through the capillaries, so an "
        "artery twig far out near the vein's trunk gets a small value and "
        "appears at the start. Here the arteries run from their trunk to "
        "their own furthest tips and the veins from theirs, so the far "
        "twigs arrive last. Each half of a capillary takes its own tree's "
        "value, and the join between them the lower of the two, so a "
        "capillary closes from whichever side reaches it first.\n\n"
        "Both trees grow at the same speed, so the shorter one finishes a "
        "little early. Use the pair exactly as depth and grown: reveal by "
        "tree_depth, swell between tree_depth and tree_grown.\n\n"
        "\"depth\" and \"grown\" are still written as before. On a single "
        "trunk there is one tree, and these two come out identical to "
        "them. Off by default: two more maps in every file."),

    m_side_fade=("Writes a weight map called \"side_fade\": +100% on the "
                 "arteries, -100% on the veins, and 0% in the MIDDLE of "
                 "every capillary, falling steadily between with no step "
                 "and no flat stretch. It is for putting artery, capillary "
                 "and vein on ONE surface and driving the colour, or any "
                 "other channel, from this map through a gradient.\n\n"
                 "Feed it to a gradient with three keys: the vein colour at "
                 "-100%, the capillary colour at 0% and the artery colour at "
                 "+100%. Other channels work the same way. To put every "
                 "vessel on that one surface, type a name in \"one surface, "
                 "called\" in the Output box below.\n\n"
                 "Two rules meet. On a vessel it is the vessel's radius as "
                 "a share of \"fade to capillary\" in Draw, so "
                 "anything that wide or wider is 100% and thinner vessels "
                 "fall in proportion. On a capillary, meaning everything "
                 "from the last artery branch to the first vein branch, it "
                 "falls by distance, through 0 at the halfway point. With "
                 "fade to capillary at 0 every vessel is 100% and the whole "
                 "change happens along the capillaries.\n\n"
                 "It is not the same as the vertex colours on the fine "
                 "vessels: those are fully capillary colour at capillary "
                 "size, which is what made a long capillary one flat "
                 "stretch.\n\n"
                 "Written beside \"side\", which stays a plain +1 / 0 / -1 "
                 "label. Only for artery and vein. About 6% of the LWO."),
    m_surface=("Put every vessel of the network on ONE surface with this "
               "name, instead of the usual three: artery, vein and "
               "capillary (or vessel, for a single trunk). Leave it empty "
               "for the usual three.\n\n"
               "Made for the \"side_fade\" weight map on the Texture box: "
               "one surface whose gradient reads that map shades artery, "
               "capillary and vein in one go, with nothing to reassign in "
               "Modeler.\n\n"
               "The same name is used in all three formats: the LWO "
               "surface, the OBJ group and material, and the USD subset. "
               "Anything but letters, digits and underscores becomes an "
               "underscore, because a USD name has to be a plain "
               "identifier. The second network keeps its own name, from "
               "\"called\" in Interstitial network, and the artboard keeps its "
               "own surface. Vertex colours, weight maps and sketch colours "
               "are untouched."),
    m_canvas=("Write the artboard as its own layer, a single double-sided "
              "rectangle at depth zero. It is what you line up against in "
              "Illustrator or Photoshop."),
    m_sketch=("LightWave's SKETCH COLOURS, written per polygon so Modeler "
              "can select by them. LWO only: OBJ has nowhere to put them.\n\n"
              "Distance from the root spreads the 13 colours over path "
              "length in equal steps, so they read as rings spreading out "
              "from the trunk. Distance, even amounts makes every colour "
              "cover about the same amount of model instead, at the cost of "
              "the rings no longer being equal distances. Limbs cuts the "
              "branching tree into 13 contiguous pieces. One per vessel "
              "cycles, so neighbouring vessels differ and you can pick out "
              "a single one. Artery and vein uses three.\n\n"
              "Size and flow are deliberately NOT offered. A network is "
              "overwhelmingly twigs, so banding by size leaves most of the "
              "colours empty: measured over 13 bands, radius left 5 empty "
              "and put 63% of the model in one colour. Distance leaves "
              "none empty and its biggest band holds 12.6%."),
    m_format=("OBJ carries points, polygons, groups, UVs and normals, and "
              "nothing else: the weight maps and the vertex colours do not "
              "survive it.\n\n"
              "LWO2 carries all of that plus vertex colours matching the 2D "
              "render, the weight maps, and the sketch colours. Only "
              "LightWave reads it. In LightWave, use this one.\n\n"
              "USD (.usda) is the one for everybody else: Blender, Maya, "
              "Houdini, C4D and Unreal all read it, and it carries the "
              "quads without triangulating, both UV sets, the vertex "
              "colours, every weight map as a named per-point array, and "
              "the sketch colours per face. It is a text format, so it is "
              "larger on disk and slower to load than the LWO."),
    tips_from=(
        "Where the tips are allowed to be.\n\n"
        "Fill the shape scatters them evenly through it, which is what "
        "every version until now did and is still the default.\n\n"
        "The shape outline puts every tip on the edge of the shape and "
        "nowhere else, so the branches reach outward and the middle fills "
        "with the vessels going there. Needs no extra drawing, and it is "
        "the one worth trying first.\n\n"
        "The drawing's colours reads a multi-colour SVG: draw the shape in "
        "one colour and each target in another, in the SAME file. Which "
        "colour is which is measured, not guessed, so a stroked outline, a "
        "filled patch and a drawn line are all told apart.\n\n"
        "Scattered tufts puts a burst of fine twigs at the end of each "
        "stalk, the way a glomerulus sits at the end of its tubule."),
    tips_canopy=(
        "How far below the target the last big branching happens, as a "
        "fraction of the shape. This is the control that decides whether "
        "the middle of the shape is bare or full of structure.\n\n"
        "It exists because naming where the tips go does not say how to "
        "reach them: the cheapest way to touch a row of tips is one pipe "
        "running ALONG the row with stubs hanging off it, which is a "
        "gutter and not a tree. This prices travel near the target, so "
        "the branches have to arrive already divided.\n\n"
        "0.03 gives a fringe right at the target, 0.12 gives a tree, and "
        "past about 0.2 it goes backwards: measured, it starves the "
        "middle and leaves a few long parallel trunks. To fill the shape "
        "use Background instead.\n\n"
        "Disabled for a target that is an AREA, which has nothing to run "
        "along, and in artery-and-vein mode, where it measured worse."),
    tips_comb=(
        "Combs the last twigs straight into the target instead of letting "
        "them lean together the moment they can. 1 is off.\n\n"
        "Two neighbouring tips sit one tip spacing apart, so merging costs "
        "only that much sideways travel and they merge almost at once: "
        "measured, the branch point a tip hangs off sits 1 to 2 TIP "
        "SPACINGS from the target no matter what Canopy depth is doing. "
        "That is the frill hugging the target, and canopy depth has no "
        "grip on it at all. This does: it makes SIDEWAYS travel near the "
        "target dear while travel straight AT it stays free, so a stalk "
        "may run in but two stalks cannot lean together to meet.\n\n"
        "Worth about 1.75x on the stalk length at its best, around 8 to "
        "16, and it goes BACKWARDS past about 25 by that measure. It is "
        "not capped there: the slider runs to 1,000 and you can type up "
        "to a million.\n\n"
        "What happens up there, measured, is that the tree loses its "
        "forks one by one and finally collapses into a single path: 162 "
        "leaves at comb 1, 80 at 100, 10 at 1,000, 2 at 10,000, and 1 "
        "with no forks at all above about 300,000. The solver is being "
        "correct, not breaking. Once sideways travel near the target is "
        "dear enough, sharing ONE expensive corridor beats 162 separate "
        "crossings of it, so everything piles into one vessel.\n\n"
        "Above about 300,000 the result stops changing: checked, "
        "byte for byte identical at 300,000 and at 10^18. Every value "
        "still gives a valid network with every tip reached and nothing "
        "outside the shape.\n\n"
        "Be warned it is the smaller of the two controls here. The TIP "
        "COUNT has a bigger grip on how crowded the frill looks: halving "
        "the tips doubles the stalk in absolute terms. What the comb "
        "changes that nothing else does is the character, twigs running "
        "straight and parallel into the target."),
    tips_background=(
        "Extra tips scattered through the whole shape, as a percentage of "
        "the target's own.\n\n"
        "The rest of the shape is bare because nothing there draws flow: "
        "between the root and the target the tree is pure transport, and "
        "cheap transport means few thick trunks. If vessels are wanted "
        "there, something there has to ask for blood. This is that.\n\n"
        "Measured on a box with the tips on its top edge, the gap from a "
        "random point to the nearest vessel: 9.2% of the box at 0%, 2.8% "
        "at 25%, 1.6% at 100%, 0.9% at 300%. The hierarchy survives, "
        "because these are real terminals at real depths.\n\n"
        "It is a percentage and not a spacing on purpose. A line gets its "
        "tips in one dimension and the shape around it in two, so one "
        "spacing for both swamps the target nine to one.\n\n"
        "Disabled in artery-and-vein mode: there a terminal is a capillary "
        "join, so a background puts joins all over the shape. Measured, "
        "capillary lying off the target went from 26% to 65%. Use "
        "Exchange zone depth there instead."),
    tips_exchange=(
        "How deep the zone is that the artery and the vein are allowed to "
        "meet in, as a fraction of the shape. 0 keeps the target exactly "
        "as drawn.\n\n"
        "A line target puts every join on one line and the two trees meet "
        "in a seam. Thickening it gives them a real organ to "
        "interdigitate in, and it is the dial that keeps the artery below "
        "and the vein above while filling more of the shape. Measured on "
        "the box, with the share of each tree that stays on its own side: "
        "a line gives 62 joins and 28%, 14% deep gives 357 joins and 86%, "
        "29% deep gives 772 and 90%."),
    tips_tufts=(
        "How many tufts. Each one is a little burst of fine twigs at the "
        "end of its own stalk, so the trunk reaches out to a field of "
        "glands rather than to a spread of single tips."),
    tips_tuft_size=(
        "How big each tuft is, in fractions of the shape. 0.05 on a lung "
        "gives about twenty tips per tuft. Larger tufts take more of the "
        "tip budget each, so at a fixed density fewer, bigger tufts and "
        "more, smaller ones cost the same."),
    cost_file=(
        "A grey image that says where the network should crowd: dark areas "
        "are cheap to travel through, so vessels gather there. It is "
        "stretched over the page the shape was drawn on. Clear takes it "
        "away.\n\n"
        "It shapes the first network only. The second network's keep-out "
        "takes the same slot in the solver, so the second network cannot "
        "follow a painting yet."),
    cost=("How hard the density painting pulls. 0 ignores it. Higher makes "
          "vessels crowd into the dark areas more strongly.\n\n"
          "The box goes to 60 and it keeps doing something most of that "
          "way: measured, the network was still changing at 40. Past "
          "roughly 80 it stops improving and starts going WRONG, because "
          "the edge costs are exponential in this number and the "
          "shortest-path arithmetic runs out of float precision. If a "
          "very high value looks worse rather than stronger, that is why."),
    # ---- the second network
    second_on=(
        "Grow a SECOND network through the first, kept clear of it.\n\n"
        "Built for collagen fibres woven through a capillary bed. The "
        "same thing does bronchi through a lung's vasculature, or any two "
        "systems that share a space and must not share a point.\n\n"
        "The first network is grown exactly as it would be on its own and "
        "is not disturbed by this. The second is then grown in what is "
        "left, so turning this on never changes the network you already "
        "have."),
    m_segments=(
        "Cut every segment of the network into this many, on a smooth "
        "curve through the nodes the solver found. 1 leaves the mesh "
        "exactly as it was.\n\n"
        "It is a plain COUNT so you can predict it: the mesh comes out at "
        "about this many times the rings it had, and measured on a real "
        "block the points went up by the same 20,321 for every extra "
        "segment.\n\n"
        "NO ORIGINAL NODE MOVES, so the layout does not change at all: "
        "this only puts more, and smoother, geometry along the same "
        "vessels. Measured at those original node positions, the crease at "
        "a vertex went 38.4 degrees at 1, to 29.8 at 2, 23.9 at 3, 20.0 at "
        "4 and 11.9 at 8.\n\n"
        "This was a SPACING in vessel radii for about a day and it was the "
        "wrong unit. The network's segments are all about the same length, "
        "so tying rings to the local radius put eight points on a typical "
        "tip segment and four on a trunk one, which is the most where they "
        "are least wanted.\n\n"
        "Ring spacing above does nothing while this is over 1: that "
        "control only removes rings, and having both decide the same "
        "number made them argue. So the first click, from 1 to 2, adds a "
        "little more than the ones after it, because it also stops "
        "ring spacing taking rings away."),
    second_amount=(
        "How much collagen there is COMPARED TO the vessels.\n\n"
        "1.0 gives the second network the same number of tips as the "
        "first, 0.5 half as many, 3.0 three times. It follows the "
        "terminals knob in the Density group, so lowering the vessel count "
        "for a more mature block carries the collagen down with it unless "
        "you raise this.\n\n"
        "It is a count, not a bulk. The readout under these controls says "
        "what the bulk ratio actually came out as, because that is what "
        "the eye reads and it also depends on how thick each network is. "
        "Measured on Joe's block: 440 vessel tips at 18 mm with 1,500 "
        "collagen tips at 6 mm gave a bulk ratio of 0.30.\n\n"
        "Its own count also keeps the two apart for a reason worth "
        "knowing: both networks ask the shape for boundary points at their "
        "own spacing, and at exactly the SAME count they are handed "
        "identical points and share nodes."),
    second_terminals=(
        "How many tips the second network has, and so how dense it is.\n\n"
        "It does NOT have to match the first. A collagen weave usually "
        "wants to be finer than the vessels it runs between; a bronchial "
        "tree wants to be coarser. Its own count also keeps the two apart "
        "for a reason worth knowing: both networks ask the shape for "
        "boundary points at their own spacing, and at the SAME count they "
        "are handed identical points and share nodes exactly."),
    second_price=(
        "How dearly the second network pays to travel near the first.\n\n"
        "0 ignores the first network completely and the two run straight "
        "through each other. Raising it pushes the second into the gaps.\n\n"
        "It stops helping fairly early. Measured on a wound-healing "
        "volume, going from 6 to 10 moved almost nothing, because what is "
        "left by then is not travel at all: it is tips that were asked to "
        "sit inside a vessel. Clearance is the control for that, not this "
        "one."),
    second_clear=(
        "How much room to leave, in the second network's OWN widths.\n\n"
        "Two tubes clear each other when their centrelines are further "
        "apart than the sum of their radii, so this is what turns 'kept "
        "away' into 'does not interpenetrate in the export'. It also "
        "decides which terminals are refused for sitting inside a vessel, "
        "which is the half that actually does the work.\n\n"
        "Measured on Joe's wound-healing volume, tube vertices inside a "
        "vessel out of about 11,000: 380 with no avoidance, 62 with the "
        "price alone at any setting, 4 with the price and the clearance "
        "together."),
    murray=(
        "How UNIFORM the vessel thickness is.\n\n"
        "This is Murray's exponent, and the whole taper hangs off it. 3 "
        "is the physiological value for a blood vessel and is what every "
        "version of this app until now used. LOWER makes the trunk "
        "dominate: at 2 a vessel carrying 1,000 tips is 32 times a twig "
        "instead of 10 times. HIGHER flattens the taper towards a "
        "constant-diameter tube.\n\n"
        "Measured exponents in real vasculature run about 2.3 to 3.0 in "
        "large arteries and close to 3 in small ones, so 2.3 to 3.0 is "
        "the anatomically defensible range and anything outside it is a "
        "stylistic choice.\n\n"
        "The interstitial network has its own copy, under the same "
        "name."),
    flow_var=(
        "How UNEVENLY the tissue draws blood. 0 gives every terminal the "
        "same appetite, which is what every version until now did and is "
        "bit-identical to it.\n\n"
        "What it buys is BRANCH ASYMMETRY. A network whose sinks all "
        "draw the same amount branches evenly, two similar children at "
        "every fork, and that evenness is the main thing that reads as "
        "computer-generated. Give the terminals different appetites and "
        "the forks go lopsided on their own: one dominant axis shedding "
        "side branches, which is what a real tree does.\n\n"
        "Measured on the lung, the median ratio of the two children's "
        "flows at a fork:\n"
        "    0.0    0.400      forks under 0.15:  21%\n"
        "    0.8    0.269                         28%\n"
        "    1.6    0.137                         51%\n\n"
        "The number is the spread (log-normal sigma). The total flow is "
        "held at exactly what it was, so the trunk does not change size "
        "as you raise this. Above about 2 the spread gets extreme and a "
        "few terminals take most of the blood.\n\n"
        "It goes into the cost function, not on top of it, so every pass "
        "renegotiates the layout around it and the result is a network "
        "the solver believes in rather than one bent afterwards."),
    second_uniform=(
        "How UNIFORM the second network's thickness is.\n\n"
        "This is Murray's exponent, and the whole taper hangs off it. 3 "
        "is a blood vessel, thick at the trunk and fine at the tips. High "
        "values flatten that towards a constant-diameter fibre, which is "
        "what collagen looks like: 14 is nearly uniform, 30 is "
        "indistinguishable from uniform.\n\n"
        "Leave it near 3 if the second network is another vascular tree, "
        "or a bronchial one."),
    m_morphs=(
        "Write two ENDOMORPHS into the LWO, which LightWave's Morph Mixer "
        "reads as sliders on the object.\n\n"
        "Both move every ring vertex along its OWN radius and nothing "
        "else, so the centreline, the vessel lengths, the UVs and the "
        "polygon list are all untouched and only the thickness changes. "
        "Nothing else in the object is affected, and at 0% the object is "
        "exactly what it is now.\n\n"
        "Off by default because it costs file size: an offset per point "
        "that moves. Only points that actually move are stored, so a "
        "network drawn as polylines costs almost nothing."),
    m_morph_scale=(
        "Radius.expand. At 100% in Morph Mixer every vessel is this per "
        "cent of the thickness it has now.\n\n"
        "150 with a 10 mm trunk and 1 mm tips gives 15 mm and 1.5 mm: the "
        "whole network thicker in proportion, the taper unchanged. Under "
        "100 thins it the same way. This is the one for 'a bit heavier' "
        "without going back to the exporter."),
    m_morph_uniform=(
        "Radius.uniform. At 100% in Morph Mixer every vessel is this "
        "thick, whatever it is now, so the taper is gone.\n\n"
        "The useful part is in between, because Morph Mixer reads a target "
        "at any percentage. With a 10 mm trunk, 1 mm tips and this set to "
        "5 mm, 100% gives 5 mm everywhere and 50% gives 7.5 mm trunks and "
        "3 mm tips. So the slider is a control over HOW MUCH DIFFERENCE "
        "there is between trunk and twig, after export.\n\n"
        "In the same units as the trunk and tip radii above, so it is read "
        "against object size like they are.\n\n"
        "0 shrinks every vessel onto its own centreline, where it renders "
        "nothing. That is the one for growing the network in LightWave: "
        "with the \"grown\" map on, let a node setup run this morph from "
        "100% down to 0% at each point as its time comes, reading "
        "\"depth\" for when it appears and \"grown\" for when it is full "
        "size."),
    second_name=(
        "What the second network is called in an exported file.\n\n"
        "It becomes both the LAYER name and the SURFACE name, so in "
        "Modeler you can take it by layer or select it by surface inside "
        "one. In OBJ it is the group name and in USD the prim name.\n\n"
        "Both networks go in ONE file. Two files were two things to keep "
        "together and line up, and there was never a reason for it: LWO "
        "has held more than one layer here since the artboard needed its "
        "own."),
    second_mm=(
        "Radius of the second network's thinnest tubes, in millimetres, "
        "on the same scale as the first network's radii in 3D export.\n\n"
        "It feeds the clearance as well as the export, so a thicker "
        "fibre is automatically given more room to pass. That is why "
        "changing it grows the second network again, where the trunk "
        "radius does not."),
    second_kind=(
        "Single trunk grows the second network as one tree from one "
        "root, which is what it always was.\n\n"
        "Artery and vein grows it as two trees meeting at every terminal "
        "through a capillary, exactly as the first network does, with its "
        "own three colours and its own Capillaries box below. Two "
        "overlapping capillary beds are not anatomy, but they can stand "
        "for something that is: an exchange zone between blood vessels "
        "and lymphatics, for instance.\n\n"
        "Independent of the first network's type: any of the four "
        "combinations works."),
)


# ----------------------------------------------------------------------
# settings
# ----------------------------------------------------------------------
MESH_EXT = (".obj", ".lwo", ".lwo2", ".lwo3")


def _hex_rgb(c):
    """"#rrggbb" as three floats, which is what a face colour wants."""
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def camera(az_deg, el_deg):
    """right / up / toward-the-eye, as an orthographic basis.

    Y is up, because LightWave's is and because every shape in this
    project already treats it that way: `default_root` takes the topmost
    point as the top by looking at y. At az 0, el 0 you are looking along
    +z at x across and y up, which is the front view in any y-up package.
    """
    az, el = np.radians(az_deg), np.radians(el_deg)
    d = np.array([np.cos(el) * np.sin(az), np.sin(el),
                  np.cos(el) * np.cos(az)])
    up0 = np.array([0.0, 1.0, 0.0])
    if abs(float(d @ up0)) > 0.999:
        up0 = np.array([0.0, 0.0, 1.0])
    right = np.cross(up0, d)
    right /= np.linalg.norm(right)
    return right, np.cross(d, right), d


def shade_faces(V, faces, right, up, d, base, light=(0.45, 0.55, 0.70),
                ambient=0.30):
    """Polygons ready for a PolyCollection: front faces only, shaded by
    how each one meets the light, ordered far to near.

    A painter's algorithm, which is all a preview needs and is why this
    application still has no 3D engine in it. Roughly a second for 70,000
    polygons, against a wireframe's small fraction of one, which is the
    whole reason there are two preview modes rather than one.
    """
    F = np.asarray(faces)
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    nrm = np.cross(b - a, c - a)
    n = np.linalg.norm(nrm, axis=1)
    nrm = nrm / np.maximum(n, 1e-30)[:, None]
    keep = (nrm @ d) > 0.0
    if not keep.any():
        return [], np.zeros((0, 3))
    # The light is fixed to the EYE, not to the world: `light` is read as
    # (right, up, toward the viewer), so it always comes from over your
    # right shoulder however far the shape is turned.
    #
    # A world-fixed light seems right and is not. Turn the object round and
    # its far side comes into view unlit, so the form disappears, and worse,
    # a rotating shape whose shading does not follow it reads as turning
    # INSIDE OUT rather than spinning. Joe caught exactly that.
    L = np.asarray(light, float)
    L = L[0] * right + L[1] * up + L[2] * d
    L = L / np.linalg.norm(L)
    lam = np.clip(nrm @ L, 0.0, 1.0)
    sh = ambient + (1.0 - ambient) * lam ** 0.9
    # `base` is one RGB, or one per face when two networks are drawn
    # together. atleast_2d makes (3,) into (1, 3), which broadcasts against
    # sh[:, None] exactly as before, and leaves an (n, 3) alone.
    col = np.clip(np.atleast_2d(np.asarray(base, float)) * sh[:, None]
                  + 0.14 * (sh ** 6)[:, None], 0.0, 1.0)
    depth = V[F].mean(axis=1) @ d
    idx = np.where(keep)[0][np.argsort(depth[keep])]
    polys = [np.stack([V[F[i]] @ right, V[F[i]] @ up], axis=1) for i in idx]
    return polys, col[idx]


def load_settings():
    s = {}
    chain = ((SETTINGS,) if not SETTINGS_INHERIT
             else (SETTINGS, SETTINGS_V7, SETTINGS_V6, SETTINGS_V5,
                   SETTINGS_V4, SETTINGS_V3, SETTINGS_V2, SETTINGS_V1))
    for path in chain:
        try:
            with open(path) as fh:
                s = json.load(fh)
            break
        except Exception:
            continue
    s.setdefault("roots", {})
    for k, v in SEEDED_ROOTS.items():
        s["roots"].setdefault(k, list(v))
    p = dict(DEFAULTS)
    # Migrated BEFORE the defaults go under it, not after. Once DEFAULTS
    # is merged in, every new second-network key is present and a file
    # from before the Second tab looks as though it already had them.
    p.update(migrate_second(s.get("params", {})))
    # The animation settings were saved at the TOP level of the file
    # while they belonged to a dialog. Lift them into params, where the
    # panel now reads them, and only where params has not got them
    # already: a file written since the tab existed is the authority for
    # its own values. Same rule as every other migration here, which is
    # to fall back to what the OLD code read and not to the default.
    have = s.get("params", {})
    for k in [k for k in DEFAULTS if k.startswith("anim_")]:
        if k not in have and k in s:
            p[k] = s[k]
    # Two of the menus were stored as an INDEX while they lived in the
    # dialog and are stored as their text now, so an old file would set a
    # combo to "0", which setCurrentText silently ignores: the trap that
    # once broke the smoke test quietly and made three join styles export
    # identical files. Convert rather than let that happen.
    for k, names in (("anim_what", ANIM_WHAT),
                     ("anim_pass_even", ANIM_CLOCK)):
        v = p.get(k)
        if not isinstance(v, str):
            p[k] = names[1] if int(v or 0) else names[0]
        elif v not in names:
            p[k] = names[1] if v.strip().startswith(("1", "one", "Solver")) \
                else names[0]
    if str(p.get("anim_crowd_when", "swell")) not in ANIM_WHEN:
        p["anim_crowd_when"] = "swell"
    # The format moved from the dialog to the tab on 23 September 2026
    # and changed from an index to text with it. Read on its own rather
    # than in the loop above, because "which of two" is decided here by
    # the word GIF and not by a leading digit.
    v = p.get("anim_kind")
    if not isinstance(v, str):
        p["anim_kind"] = ANIM_KIND[1] if int(v or 0) else ANIM_KIND[0]
    elif v not in ANIM_KIND:
        p["anim_kind"] = ANIM_KIND[1] if "gif" in v.lower() else ANIM_KIND[0]
    s["params"] = p
    return s


def save_settings(s):
    try:
        SETTINGS.parent.mkdir(parents=True, exist_ok=True)
        with open(SETTINGS, "w") as fh:
            json.dump(s, fh, indent=2)
    except Exception:
        pass


def form_layout(parent=None):
    """A QFormLayout that behaves the same everywhere.

    On macOS the default keeps fields at their size hint and right-aligns
    labels, so a slider-plus-box never fills its group and the controls
    drift toward the middle with part of them clipped. These three settings
    pin labels left and let the fields take the full width.
    """
    f = QFormLayout(parent) if parent is not None else QFormLayout()
    f.setFieldGrowthPolicy(
        QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    f.setLabelAlignment(Qt.AlignmentFlag.AlignLeft
                        | Qt.AlignmentFlag.AlignVCenter)
    f.setFormAlignment(Qt.AlignmentFlag.AlignLeft
                       | Qt.AlignmentFlag.AlignTop)
    f.setHorizontalSpacing(6)
    f.setContentsMargins(6, 4, 6, 4)
    return f


# ----------------------------------------------------------------------
# a labelled slider bound to a spin box.
# The slider spans the useful range; the box accepts a much wider one, so
# a value outside the slider can still be typed.
# ----------------------------------------------------------------------
class Knob(QWidget):
    changed = pyqtSignal()

    def __init__(self, lo, hi, value, decimals=2, step=None, log=False,
                 hard_lo=None, hard_hi=None):
        super().__init__()
        self.lo, self.hi, self.log = float(lo), float(hi), log
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 1000)
        self.spin = QDoubleSpinBox()
        self.spin.setDecimals(decimals)
        self.spin.setRange(float(self.lo if hard_lo is None else hard_lo),
                           float(self.hi if hard_hi is None else hard_hi))
        self.spin.setSingleStep(step or (self.hi - self.lo) / 100.0)
        self.spin.setKeyboardTracking(False)     # wait for Enter / focus-out
        # Wide enough for the numbers, and no wider. These two minimums
        # are multiplied by every row in the panel, so an extra 20 pixels
        # here is what pushes the whole column off the edge.
        self.spin.setMinimumWidth(58)
        self.spin.setMaximumWidth(96)
        self.slider.setMinimumWidth(48)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        lay.addWidget(self.slider, 3)
        lay.addWidget(self.spin, 0)
        self.set_value(value)
        self.slider.valueChanged.connect(self._from_slider)
        self.spin.valueChanged.connect(self._from_spin)

    def _to_pos(self, v):
        v = float(np.clip(v, self.lo, self.hi))
        if self.log:
            t = (np.log(max(v, 1e-9)) - np.log(self.lo)) / (
                np.log(self.hi) - np.log(self.lo))
        else:
            t = (v - self.lo) / (self.hi - self.lo)
        return int(round(np.clip(t, 0, 1) * 1000))

    def _from_pos(self, i):
        t = i / 1000.0
        if self.log:
            return float(np.exp(np.log(self.lo)
                                + t * (np.log(self.hi) - np.log(self.lo))))
        return float(self.lo + t * (self.hi - self.lo))

    def _from_slider(self, i):
        self.spin.blockSignals(True)
        self.spin.setValue(self._from_pos(i))
        self.spin.blockSignals(False)
        self.changed.emit()

    def _from_spin(self, v):
        self.slider.blockSignals(True)
        self.slider.setValue(self._to_pos(v))
        self.slider.blockSignals(False)
        self.changed.emit()

    def value(self):
        return float(self.spin.value())

    def set_value(self, v):
        self.spin.blockSignals(True)
        self.slider.blockSignals(True)
        self.spin.setValue(float(v))
        self.slider.setValue(self._to_pos(float(v)))
        self.spin.blockSignals(False)
        self.slider.blockSignals(False)


# ----------------------------------------------------------------------
# background solve
# ----------------------------------------------------------------------
def guarded(fn):
    """A handler that cannot take the whole application down with it.

    An exception escaping a Qt slot does not merely print a traceback:
    PyQt calls qFatal and the process aborts. That is how a finished
    high-resolution render was lost to a one-line type error in the PNG
    export. Anything that could destroy work is wrapped in this.
    """
    sig = inspect.signature(fn)
    star = any(prm.kind is prm.VAR_POSITIONAL for prm in sig.parameters.values())
    n_pos = sum(1 for prm in sig.parameters.values()
                if prm.kind in (prm.POSITIONAL_ONLY, prm.POSITIONAL_OR_KEYWORD))

    @functools.wraps(fn)
    def wrapper(self, *a, **k):
        # Qt hands a slot every argument its signal carries, and normally
        # PyQt quietly drops the ones the slot has no room for. A wrapper
        # taking *args defeats that, so a checkbox's bool arrived at a
        # handler that takes none. Do the dropping here instead.
        if not star:
            a = a[:max(n_pos - 1, 0)]
        try:
            return fn(self, *a, **k)
        except Exception as exc:
            traceback.print_exc()
            try:
                self.status(f"failed: {type(exc).__name__}: {exc}")
                QMessageBox.critical(
                    self, "Something went wrong",
                    f"{type(exc).__name__}: {exc}\n\n"
                    "The network you have grown is still here, and the "
                    "window is still running. Nothing has been lost.")
            except Exception:
                pass
    return wrapper


class TrunkWidget:
    """A trunk you can pick up and move.

    A filled handle at the root, an open handle at the tip, and the shaft
    between them. Drag the root to move the whole trunk; drag the tip to
    aim it and to set how far it runs before anything may branch off.

    It replaces the arm-then-drag gesture of version 2, which was a
    one-shot: it disarmed on release and left nothing on screen to grab.
    With two trunks that would have been worse than inconvenient, because
    there would have been no way to see which one you were about to place.

    Hit testing is done in SCREEN pixels, not world units, so the handles
    stay equally easy to grab however far you have zoomed in.
    """

    GRAB_PX = 13

    def __init__(self, colour, name):
        self.colour, self.name = colour, name
        self.root = None          # world coords
        self.tip = None
        self.visible = True
        self.ax = None
        self._art = []

    # ---- geometry ----
    def direction(self):
        d = self.tip - self.root
        n = float(np.linalg.norm(d))
        return (d / n) if n > 1e-12 else np.array([0.0, -1.0])

    def length(self):
        return float(np.linalg.norm(self.tip - self.root))

    def place(self, root, direction, length):
        self.root = np.asarray(root, float)
        d = np.asarray(direction, float)
        n = float(np.linalg.norm(d))
        d = d / n if n > 1e-12 else np.array([0.0, -1.0])
        self.tip = self.root + d * max(length, 1e-6)

    def move_root(self, p):
        d = self.tip - self.root
        self.root = np.asarray(p, float)
        self.tip = self.root + d

    def move_tip(self, p):
        self.tip = np.asarray(p, float)

    # ---- drawing ----
    def attach(self, ax):
        """Create the artists. Called again after every ax.clear()."""
        self.ax = ax
        self._art = []
        if self.root is None or not self.visible:
            return
        halo, = ax.plot([], [], color="white", lw=6.0, alpha=0.85,
                        zorder=60, solid_capstyle="round")
        shaft, = ax.plot([], [], color=self.colour, lw=2.4, alpha=0.95,
                         zorder=61, solid_capstyle="round")
        hr, = ax.plot([], [], "o", ms=12, mfc=self.colour, mec="white",
                      mew=2.0, zorder=63)
        ht, = ax.plot([], [], "o", ms=11, mfc="white", mec=self.colour,
                      mew=2.6, zorder=63)
        self._art = [halo, shaft, hr, ht]
        self.refresh()

    def refresh(self):
        if not self._art or self.root is None:
            return
        x = [self.root[0], self.tip[0]]
        y = [self.root[1], self.tip[1]]
        self._art[0].set_data(x, y)
        self._art[1].set_data(x, y)
        self._art[2].set_data([self.root[0]], [self.root[1]])
        self._art[3].set_data([self.tip[0]], [self.tip[1]])

    def set_visible(self, on):
        self.visible = on
        for a in self._art:
            a.set_visible(on)

    # ---- picking ----
    def hit(self, ev):
        """Which handle is under the pointer, if any. The tip wins when
        the two overlap, because a zero-length trunk must still be
        openable."""
        if (self.ax is None or self.root is None or not self.visible
                or ev.x is None):
            return None
        want = np.array([ev.x, ev.y], float)
        for name, p in (("tip", self.tip), ("root", self.root)):
            q = self.ax.transData.transform(p)
            if float(np.hypot(*(q - want))) <= self.GRAB_PX:
                return name
        return None


class _Abort(Exception):
    pass


class Solver(QThread):
    # `done` carries BOTH networks. The second is None unless one was
    # asked for, and every path that ever handled one network still gets
    # exactly the object it always did in the first slot.
    done = pyqtSignal(object, object, bool, float)
    progress = pyqtSignal(int, int, bool)
    failed = pyqtSignal(str)

    def __init__(self, domain, params, root, stem_dir, cost_image,
                 cost_strength, final, rootV=None, dirV=None, guide=None,
                 terminals=None, second=None, first=None):
        super().__init__()
        self.domain, self.params = domain, params
        self.terminals = terminals
        self.root, self.stem_dir = root, stem_dir
        self.rootV, self.dirV = rootV, dirV
        self.cost_image, self.cost_strength = cost_image, cost_strength
        self.final = final
        self.guide = guide
        self.second = second          # a spec dict, or None
        # The first network, already grown, when only the SECOND one's
        # controls moved. Growing the first again would give the very same
        # network, because the solver is deterministic, and a final render
        # of it can take a minute.
        self.first = first
        self.second_only = first is not None
        self.note2 = ""
        self.terms = None             # the terminal count, set by the app
        self.phase = "first"
        self._abort = False

    def cancel(self):
        self._abort = True

    def recipe(self):
        """What the first network was grown FROM, exactly as the engine
        was handed it. Kept by the app beside the network, so the solver
        animation can grow the network on screen again with a recorder
        attached, tips target and guide included (request 43). Taken from
        the solve itself rather than from the controls, which may have
        moved since without asking for a solve (the terminals slider does
        exactly that)."""
        return dict(params=self.params, terminals=self.terminals,
                    guide=self.guide, cost=self.cost_image,
                    cost_strength=self.cost_strength, root=self.root,
                    stem_dir=self.stem_dir, rootV=self.rootV,
                    dirV=self.dirV, terms=self.terms, final=self.final)

    def run(self):
        t0 = time.time()

        def cb(it, parent, flow):
            if self._abort:
                raise _Abort()
            self.progress.emit(it + 1, self.params.iters, self.final)
        try:
            if self.first is not None:
                net = self.first
            elif isinstance(self.params, c2.Cap2Params):
                net = c2.build_pair(self.domain, self.params,
                                    rootA=self.root, rootV=self.rootV,
                                    dirA=self.stem_dir, dirV=self.dirV,
                                    cost_image=self.cost_image,
                                    cost_strength=self.cost_strength,
                                    on_iter=cb, guide=self.guide,
                                    terminals=self.terminals)
            else:
                net = ng.build(self.domain, self.params,
                               cost_image=self.cost_image,
                               cost_strength=self.cost_strength,
                               root=self.root, stem_dir=self.stem_dir,
                               on_iter=cb, guide=self.guide,
                               terminals=self.terminals)
        except _Abort:
            return
        except MemoryError:
            self.failed.emit("ran out of memory - lower the density")
            return
        except Exception as exc:
            traceback.print_exc()
            self.failed.emit(f"{type(exc).__name__}: {exc}")
            return
        net2 = None
        # which network the progress reports are about, for the panel's
        # wording: a growth in rounds is reported as a share fed
        self.phase = "second"
        if self.second is not None and not self._abort:
            try:
                net2 = self._grow_second(net)
            except _Abort:
                return
            except Exception as exc:
                # The FIRST network is finished and good. Losing the
                # second one is a reason to say so and show the first, not
                # to throw away a solve that may have taken a minute.
                traceback.print_exc()
                self.note2 = (f"the second network failed: "
                              f"{type(exc).__name__}: {exc}")
        if not self._abort:
            self.done.emit(net, net2, self.final, time.time() - t0)

    def _grow_second(self, net):
        """Grow the second network in what the first one left.

        Two halves, and both are needed. `VesselField` prices TRAVEL near
        the first network; `FreeSpace` refuses TERMINALS that sit inside
        it. Pricing alone leaves tips stranded in vessels, because a
        terminal is a place the network is obliged to reach and no travel
        cost can talk it out of arriving. See netgrow_avoid.
        """
        s = self.second

        def cb2(it, parent, flow):
            if self._abort:
                raise _Abort()
            # the second network's own pass count, not the first one's, or
            # the bar reports 24 of 18 and then stops moving
            self.progress.emit(it + 1, s["params"].iters, self.final)

        fld, target = nav.keepout(
            net, self.domain, tip_r=s["tip_r"], trunk_r=s["trunk_r"],
            margin=s["margin"], band=s["band"], clearance=s["clearance"])
        # Ask the target for its points HERE, before the engine does, so
        # that a shape with no room left says so in its own words.
        #
        # Left to the engine this comes out as "the terminal target holds
        # fewer than two points inside the shape. Widen it, or lower
        # inlet_spacing", which names two controls that are not the cause
        # and does not mention the one that is. The cause is that the
        # first network plus the clearance covers everything, and the
        # dials for that are the clearance, the second network's radius,
        # and how dense the first network is.
        W = self.domain.bounds()[1] - self.domain.bounds()[0]
        probe = target.points(s["params"].inlet_spacing * float(max(W)),
                              np.random.default_rng(s["params"].seed))
        if len(probe) < 2:
            raise RuntimeError(
                f"there is no room for a second network: all "
                f"{target.n_offered:,} of its terminals sat inside the "
                f"first one. Lower the clearance, or the tip radius in the "
                f"Interstitial network's Vessel size box, or grow the first network "
                f"less densely.")
        # Either engine, exactly as the first network would be grown. Both
        # reach the keep-out through the same ImageField check, which is
        # why a second network of either kind needed no engine change.
        if isinstance(s["params"], c2.Cap2Params):
            net2 = c2.build_pair(self.domain, s["params"],
                                 rootA=s["root"], rootV=s["rootV"],
                                 dirA=s["stem_dir"], dirV=s["dirV"],
                                 cost_image=fld, cost_strength=s["price"],
                                 on_iter=cb2, guide=s["guide"],
                                 terminals=target)
        else:
            net2 = ng.build(self.domain, s["params"], cost_image=fld,
                            cost_strength=s["price"], root=s["root"],
                            stem_dir=s["stem_dir"], on_iter=cb2,
                            guide=s["guide"], terminals=target)
        self.note2 = target.describe()
        return net2


class ExportDialog(QDialog):
    """Pick the pixel width. Height, dpi and print size follow from it."""

    def __init__(self, parent, aspect, start_px):
        super().__init__(parent)
        self.setWindowTitle("Export image")
        self.aspect = aspect
        lay = QVBoxLayout(self)
        form = form_layout()
        self.sp = QSpinBox()
        self.sp.setRange(200, 20000)
        self.sp.setSingleStep(500)
        self.sp.setValue(int(np.clip(start_px, 200, 20000)))
        self.sp.setToolTip(TIPS["export"])
        self.sp.valueChanged.connect(self._update)
        form.addRow("width in pixels", self.sp)
        lay.addLayout(form)
        row = QHBoxLayout()
        # 1000 is Joe's own: a web-sized look at the network, and what
        # his last few star_2 exports were set to by hand.
        for lab, px in (("1000", 1000), ("2000", 2000), ("4000", 4000),
                        ("9000", 9000), ("12000", 12000)):
            b = QPushButton(lab)
            b.clicked.connect(lambda _, v=px: self.sp.setValue(v))
            row.addWidget(b)
        lay.addLayout(row)
        self.info = QLabel("")
        quiet(self.info)
        lay.addWidget(self.info)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                              | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._update()

    def width_px(self):
        return int(self.sp.value())

    def _update(self):
        w = self.width_px()
        h = int(round(w * self.aspect))
        mp = w * h / 1e6
        ram = w * h * 4 / 1e9
        note = ""
        if mp > 250:
            note = f"   heavy: about {ram:.1f} GB while rendering"
        self.info.setText(
            f"{w} x {h} pixels,  {mp:.0f} megapixels\n"
            f"{w/300:.1f} x {h/300:.1f} inches at 300 dpi   "
            f"({w/600:.1f} x {h/600:.1f} in at 600 dpi){note}")


# The animation's export dialog stood here until 23 September 2026.
# Everything it asked, format, frames, width, speed, hold and whether to
# watch, is on the Animation tab now, in the "Frames and file" box, and
# Export animation goes straight to the save box. Joe asked for it so
# that the frame rate and the export size could be changed while
# PREVIEWING, which a dialog on the way to saving a file cannot do.


class AnimWorker(QThread):
    progress = pyqtSignal(int, int)
    # One frame, small, for the preview window: (number, total, RGB
    # array). It is a SIGNAL and not a call because the frames are drawn
    # in this thread and Qt may only be touched in the other one.
    frame = pyqtSignal(int, int, object)
    done = pyqtSignal(int, float)
    failed = pyqtSignal(str)

    def __init__(self, domain, params, root, stem_dir, cost, cost_strength,
                 view, dest, opts, style, pair=None,
                 preview_px=0, preview_only=False, net=None, terminals=None,
                 guide=None):
        super().__init__()
        self.domain, self.params = domain, params
        self.root, self.stem_dir = root, stem_dir
        self.cost, self.cost_strength = cost, cost_strength
        self.view, self.dest = view, dest
        self.opts, self.style = opts, style
        # Request 43, 27 September 2026. `net` is the network ON SCREEN,
        # which the growth animation draws as it is. `terminals` and
        # `guide` are what that network was grown with, which the solver
        # animation needs to grow the same one again. Until then the
        # worker grew a network of its own and was handed neither.
        self.net = net
        self.terminals, self.guide = terminals, guide
        # For a solver animation of an artery and a vein: the second root
        # and the two stem directions, or None for a single trunk. The
        # growth animation has never taken these, because it refuses in
        # artery and vein mode.
        self.pair = pair
        # Feature request 38. preview_px is how wide the small frames
        # are; preview_only means make those and nothing else, so no file
        # is written and `dest` is not even looked at.
        self.preview_px = int(preview_px)
        self.preview_only = bool(preview_only)
        self._abort = False

    def cancel(self):
        self._abort = True

    def _kind(self):
        # The format is the combo's TEXT since it moved to the tab. Read
        # it as text: an old opts dict carrying the index 1 would be a
        # non-empty value that is not the GIF string, and silently
        # writing PNG frames when a GIF was asked for is exactly the
        # fault `anim_what` had.
        if self.preview_only:
            return "preview"
        return "gif" if is_gif(self.opts.get("anim_kind")) else "png_seq"

    def _watch(self):
        """What to hand the renderers so the frames can be watched, or
        nothing at all when no window is listening."""
        if not self.preview_px:
            return dict(preview=None, preview_px=0)
        return dict(preview=lambda i, t, rgb: self.frame.emit(i, t, rgb),
                    preview_px=self.preview_px)

    def run(self):
        t0 = time.time()
        try:
            self.progress.emit(0, self.opts["anim_frames"])
            # "0" as well as "Growth", because this menu was an INDEX
            # until 22 September 2026 and an opts dict can still arrive
            # carrying one; the panel's own migration cannot reach a dict
            # handed straight to the worker. Read the wrong way round it
            # silently runs the OTHER animation, which is what a bare
            # `!= "Growth"` did.
            if str(self.opts.get("anim_what", "Growth")) not in ("Growth",
                                                                 "0"):
                n = self._run_passes()
                if not self._abort:
                    self.done.emit(n, time.time() - t0)
                return
            # The network on screen, as drawn. It used to be grown again
            # here at a count of the tab's own, without the tips target.
            # The progress total render_growth reports already counts the
            # settling tail, so nothing here needs to know about it.
            net = self.net
            if net is None:
                raise ValueError("there is no network on screen to animate")
            n = na.render_growth(
                net, self.domain, self.view, self.dest,
                kind=self._kind(),
                n_frames=self.opts["anim_frames"],
                width_px=self.opts["anim_px"],
                fps=self.opts["anim_fps"], hold=self.opts["anim_hold"],
                ease=self.opts["anim_ease"],
                bend=self.opts.get("anim_bend", 0.0),
                settle=self.opts.get("anim_settle", 0.16),
                stiff=self.opts.get("anim_stiff", 1.0),
                overshoot=self.opts.get("anim_overshoot", 1.7),
                # crowding, feature request 31. The domain is what lets
                # the shape's own edge push back, and the spacing is the
                # unit `crowd_reach` is measured in; without either, the
                # field falls back to the network's bounding box and
                # there is no edge.
                crowd=self.opts.get("anim_crowd", 0.0),
                crowd_reach=self.opts.get("anim_crowd_reach", 6.0),
                crowd_yield=self.opts.get("anim_crowd_yield", 0.25),
                crowd_when=self.opts.get("anim_crowd_when", "swell"),
                crowd_release=self.opts.get("anim_crowd_release", 0.45),
                crowd_wall=self.opts.get("anim_crowd_wall", 4.0),
                spacing=self._spacing(), **self.style, **self._watch(),
                progress=lambda i, t: self.progress.emit(i, t),
                cancel=lambda: self._abort)
        except Exception as exc:
            traceback.print_exc()
            self.failed.emit(f"{type(exc).__name__}: {exc}")
            return
        if not self._abort:
            self.done.emit(n, time.time() - t0)

    def _spacing(self):
        """The terminal spacing in world units, which is what crowd_reach
        counts in. Taken from the params the network on screen was grown
        with, so it is that network's own spacing."""
        try:
            lo, hi = self.domain.bounds()
            W = float(np.max(np.asarray(hi) - np.asarray(lo)))
            return float(self.params.inlet_spacing) * W
        except Exception:
            return None

    def _run_passes(self):
        """Feature request 32: animate the solve, not the finished network.

        The solve is run again with a recorder attached, because the
        passes are not kept by the solve that made the network on screen.
        Since request 43 it is run from exactly what made that network,
        tips target and guide included, so the passes end on the network
        you are looking at. `keep_lattice` is forced on because the
        per-pass parent arrays index the ROUTING LATTICE, and without the
        points they index into there is nothing to draw.
        """
        rec = sa.PassRecorder()
        params = replace(self.params, keep_lattice=True)
        if self.pair is not None:
            rootV, dirA, dirV = self.pair
            net = c2.build_pair(self.domain, params,
                                rootA=self.root, rootV=rootV,
                                dirA=dirA, dirV=dirV,
                                cost_image=self.cost,
                                cost_strength=self.cost_strength,
                                on_pass=rec.on_pass, guide=self.guide,
                                terminals=self.terminals)
        else:
            net = ng.build(self.domain, params,
                           cost_image=self.cost,
                           cost_strength=self.cost_strength,
                           root=self.root, stem_dir=self.stem_dir,
                           on_iter=rec.on_iter, guide=self.guide,
                           terminals=self.terminals)
        if self._abort:
            return 0
        if rec.empty():
            raise ValueError("the solver reported no passes to animate")
        lat = getattr(net, "lattice", None)
        if not lat:
            raise ValueError("the solve kept no routing lattice to draw")
        return sa.render_passes(
            rec, lat["pts"], self.domain, self.view, self.dest,
            kind=self._kind(),
            n_frames=self.opts["anim_frames"],
            width_px=self.opts["anim_px"],
            fps=self.opts["anim_fps"], hold=self.opts["anim_hold"],
            # the menu stores its TEXT, so read it as text: bool() on a
            # non-empty string is True whatever it says, which would have
            # pinned this to the even clock for ever
            even_clock=str(self.opts.get("anim_pass_even",
                                         ANIM_CLOCK[0])) != ANIM_CLOCK[0],
            ink=float(self.opts.get("anim_pass_ink", 0.10)),
            line_pt=float(self.opts.get("anim_pass_width", 0.5)),
            outline=self.style.get("outline", True),
            color=self.style.get("color", "black"),
            **self._watch(),
            progress=lambda i, t: self.progress.emit(i, t),
            cancel=lambda: self._abort)


# ----------------------------------------------------------------------
# main window
# ----------------------------------------------------------------------
PANEL_W = 440
# Undo (step 5): a change is recorded once the controls have been still
# this long, so a slider dragged across its range is ONE step, and at most
# this many steps are kept.
UNDO_QUIET_MS = 600
# Step 8: light, dark, or whichever the Mac is set to, as in Blur Sharpen.
# Kept in the settings as "look"; it is not part of a preset.
LOOKS = {"light": ("Light", Qt.ColorScheme.Light),
         "dark": ("Dark", Qt.ColorScheme.Dark),
         "mac": ("Match Mac", Qt.ColorScheme.Unknown)}
UNDO_KEEP = 100
TRUNK_KEYS = ("roots", "roots_v", "roots2", "roots2_v")    # the control panel, as in Blur Sharpen (version 8)

# Version 8, step 3: plain labels. App 7's name on the left, app 8's on
# the right; every other row and tick box only gains a capital (sentence
# case). Units go after a comma, and only real ones: pt, mm, m, %,
# degrees, px, frames. A control quoted in its own terms (a fraction of
# the shape, trunk widths) says so in its tooltip instead. A renamed
# control's tooltip ends with its app 7 name, so presets, CONTROLS.md and
# the notes, which all use the old names, still make sense. The keys are
# the labels app 7's code builds, so app 7 is untouched; _plain_labels
# fails if one of them is not found.
PLAIN = {
    # Shape
    "network type": "Network",
    "grow (for 3D networks only)": "Grow",       # hidden on a flat shape
    "how many": "How many tufts",
    "background %": "Background, %",
    # Grow
    "terminals": "Tips",
    "draft terminals": "Draft tips",
    "detail ratio": "Path detail",
    "point jitter": "Jitter",
    "meander": "Meander number",                 # the seed, not the box
    # Branches
    "twig branchiness": "Twig branching",
    "hierarchy limit": "Smallest side branch, 1 in",
    "uniform thickness": "Even thickness",
    "uneven demand": "Lopsided forks",
    "straighten big": "Straighten big vessels",
    "length": "Trunk length",
    "wiggle": "Trunk wiggle, degrees",
    "bare fraction": "Bare trunk",
    "entry toll": "Fewer branches on trunk",
    # Capillaries
    "terminal size": "Capillary bed size",
    "avoidance": "Keep the trees apart",
    "terminal toll": "Route around tips",
    # Draw
    "trunk width": "Trunk width, pt",
    "tip width": "Tip width, pt",
    "padding %": "Padding, %",
    "fill %": "Fill, %",
    "grid %": "Grid, %",
    # 3D export
    "trunks forward": "Thick vessels forward",
    "depth by length": "Z depth by length",      # Joe's pick, 19 Dec 2026
    "gap (mm)": "Gap, mm",
    # Animation
    "path width": "Path width, pt",
    "width in pixels": "Width, px",
    "hold at end": "Hold at end, frames",
    # Interstitial network
    "amount, x the vessels": "Tips, × the first network",
    "keep clear": "Avoid the first",
    "Second network": "Grow an interstitial network",   # its on switch
}


def _words(name):
    """A label without its case or unit: what it CALLS the control."""
    t = name.lower().replace(" (mm)", "").replace(" %", "")
    return t.split(",")[0].strip()


def sentence(text):
    return text[:1].upper() + text[1:] if text else text


_TIME = re.compile(r"^\d+(\.\d+)?\s?s$")


def short_line(msg, limit=110):
    """What the status bar shows of a message (step 4): the whole of it is
    in the tooltip and in View > Info.

    A line of parts joined by " · " keeps its first two and its time; any
    other keeps its first sentence. The advice set off by three spaces and
    a bracket ("   (press Render Final ...)") goes, and the result is cut
    at a word to `limit` characters. An ellipsis says something was left
    out."""
    text = msg.split("   (")[0].strip()
    parts = [p.strip() for p in re.split(r"\s+·\s+", text) if p.strip()]
    if len(parts) > 1:
        out = " · ".join(parts[:2] + [p for p in parts[2:]
                                       if _TIME.match(p)][-1:])
    else:
        out = text
        m = re.search(r"[.;](\s|$)", out)
        if m and m.start() >= 12:
            out = out[:m.start()]
    if len(out) > limit:
        out = out[:limit].rsplit(" ", 1)[0].rstrip(",;:·")
    return out if out == msg.strip() else out + " …"


def plain_label(old):
    """App 8's name for a row app 7 calls `old`."""
    return PLAIN.get(old, sentence(old))


def old_label(new):
    """App 7's name for a row app 8 calls `new`: the inverse, for the
    atlas and the tests."""
    back = {v: k for k, v in PLAIN.items()}
    return back.get(new, new[:1].lower() + new[1:] if new else new)


# ----------------------------------------------------------------------
# Version 8, step 2: the eight sections.
#
# The panels are still BUILT exactly as app 7 builds them, every control
# with its own signals, and then each row (its label and its control
# together) is MOVED into the section it now belongs to. Nothing is made
# twice, so nothing can drift from app 7. What a section shows first is
# what Joe's saved presets show he reaches for; the rest folds away under
# a More line, in the box it came from, so a row like "wiggle" keeps its
# "Trunk" heading. documentation/interface_proposal.md has the table.
# ----------------------------------------------------------------------
def _layouts_under(roots):
    seen, out = set(), []
    for r in roots:
        top = [r.layout()] if r.layout() is not None else []
        for L in top + r.findChildren(QLayout):
            if id(L) not in seen:
                seen.add(id(L))
                out.append(L)
    return out


def _holder(roots, x):
    """The layout that holds x (a widget or a layout) directly, and where."""
    for L in _layouts_under(roots):
        for i in range(L.count()):
            it = L.itemAt(i)
            if it is not None and (it.widget() is x or it.layout() is x):
                return L, i
    return None, -1


def _drop(item):
    """Delete the layout item a widget was held by, never the widget.
    Qt sends a widget's size changes to the FIRST item made for it, so an
    old item left alive kept the new one's height from ever updating: the
    3D size estimate grew to two lines and was drawn in one."""
    if item is not None and item.widget() is not None:
        sip.delete(item)


def take_row(roots, w):
    """Take the form row that w is on, label and all, out of its layout.
    w is the row's control, or sits in the row's own little layout (a
    menu and its colour chip). Returns (label, control, spans)."""
    L, i = _holder(roots, w)
    if L is not None and not isinstance(L, QFormLayout):
        L, i = _holder(roots, L)
    if not isinstance(L, QFormLayout):
        raise LookupError(f"{type(w).__name__} is on no form row")
    r, _role = L.getItemPosition(i)
    li = L.itemAt(r, QFormLayout.ItemRole.LabelRole)
    fi = L.itemAt(r, QFormLayout.ItemRole.FieldRole)
    si = L.itemAt(r, QFormLayout.ItemRole.SpanningRole)
    it = si or fi
    field = it.widget() or it.layout()
    lab = li.widget() if li is not None else None
    L.takeRow(r)
    _drop(li)
    _drop(it)
    return lab, field, si is not None


def take_item(roots, x):
    """Take x, a widget or a layout, out of the plain layout it is in."""
    L, i = _holder(roots, x)
    if L is None or isinstance(L, QFormLayout):
        raise LookupError(f"{type(x).__name__} is not in a plain layout")
    _drop(L.takeAt(i))
    return x


def warn_red():
    """A red that reads on a light window and on a dark one."""
    return "#ff8a80" if is_dark() else "#b3261e"


def link_blue():
    """sections.py's LinkLabel blue: Qt's own is the same dark blue in
    light and dark."""
    return "#7ab8ff" if is_dark() else "#0b57c4"


def form_row(w):
    """The form layout and row that w is on, as its label, its field, or
    one of the widgets in its field's own little layout."""
    p = w.parentWidget()
    if p is None:
        return None, -1
    for L in [p.layout()] + p.findChildren(QFormLayout):
        if not isinstance(L, QFormLayout):
            continue
        for r in range(L.rowCount()):
            for role in (QFormLayout.ItemRole.LabelRole,
                         QFormLayout.ItemRole.FieldRole,
                         QFormLayout.ItemRole.SpanningRole):
                it = L.itemAt(r, role)
                if it is None:
                    continue
                if it.widget() is w:
                    return L, r
                lay = it.layout()
                if lay is not None and any(
                        lay.itemAt(i).widget() is w for i in range(lay.count())):
                    return L, r
    return None, -1


def show_row(w, on):
    """Show or hide what w stands for: its whole form row, label and all,
    or, for a box or anything not on a form row, w itself."""
    L, r = (None, -1) if isinstance(w, QGroupBox) else form_row(w)
    if L is None:
        w.setVisible(on)
    elif L.isRowVisible(r) != on:
        L.setRowVisible(r, on)


class AtlasHelp(HelpButton):
    """App 8, step 6: the "?" on a section's header. Blur Sharpen's button,
    with its text written when it is clicked, so it can say what in the
    section is hidden NOW, and with the link to the section's page of
    the control atlas live."""

    def __init__(self, text_fn, parent):
        self.text_fn = text_fn
        super().__init__("", parent)
        self.setToolTip("What this section is for, what in it is hidden "
                        "now, and pictures of its controls")

    def show_help(self):
        self.text_shown = self.text_fn()
        super().show_help()
        lab = self.popup.label
        lab.setOpenExternalLinks(True)
        lab.setTextInteractionFlags(
            Qt.TextInteractionFlag.LinksAccessibleByMouse)


class FitSection(Section):
    """Blur Sharpen's Section, measured at the width its controls have
    WITH a scroll bar showing. Measured without one, a section that only
    just fitted could show a scroll bar for a moment, which made its
    wrapped text narrower and so taller than measured, and the bar then
    stayed, clipping the last line (the Animation section, 380 px
    measured against 395 needed). sections.py stays as Blur Sharpen has
    it; this is the app's own."""

    def give_help(self, text_fn):
        """A "?" on the header (step 6), as Blur Sharpen's sections have."""
        self.help = AtlasHelp(text_fn, self)
        self.help.move(self.width() - 25, 6)
        self.help.show()

    def min_height(self):
        if self.isHidden():
            return 0      # hidden because it doesn't apply: no room at all
        if not self.is_open:
            return HEADER_H
        lay = self.content.layout()
        for w in reversed(self.content.findChildren(QWidget)):
            if w.layout():
                w.layout().activate()
        lay.activate()
        bar = self.scroll.verticalScrollBar().sizeHint().width()
        width = max(self.width() - 2 - bar, 50)
        h = (lay.minimumHeightForWidth(width) if lay.hasHeightForWidth()
             else lay.totalMinimumSize().height())
        return HEADER_H + h + 1

    def preferred_height(self):
        return 0 if self.isHidden() else super().preferred_height()


def control_names(layout, visible=True):
    """The names of the controls in a layout, in the order they show: each
    row's label, a tick box's own text, a box that switches on and off by
    its title. Status lines and buttons are not controls. With `visible`,
    rows and boxes hidden because they don't apply are left out."""
    out = []

    def widget(x):
        if visible and x.isHidden():
            return
        if isinstance(x, QGroupBox):
            if x.isCheckable():
                out.append(x.title())
            walk(x.layout())
        elif isinstance(x, QCheckBox):
            out.append(x.text())
        elif (type(x) is QWidget or isinstance(x, MoreLine)) and x.layout():
            walk(x.layout())

    def walk(L):
        if L is None:
            return
        if isinstance(L, QFormLayout):
            for r in range(L.rowCount()):
                if visible and not L.isRowVisible(r):
                    continue
                li = L.itemAt(r, QFormLayout.ItemRole.LabelRole)
                fi = (L.itemAt(r, QFormLayout.ItemRole.FieldRole)
                      or L.itemAt(r, QFormLayout.ItemRole.SpanningRole))
                text = li.widget().text() if li and li.widget() else ""
                if text:
                    # a row whose field is plain text is a status line
                    if fi is None or type(fi.widget()) is not QLabel:
                        out.append(text)
                elif fi is not None:
                    item(fi)
            return
        for i in range(L.count()):
            item(L.itemAt(i))

    def item(it):
        if it.widget() is not None:
            widget(it.widget())
        elif it.layout() is not None:
            walk(it.layout())

    walk(layout)
    return out


class MoreLine(QWidget):
    """"More (n)" and the names of what is folded under it, so nothing is
    out of mind. A click anywhere on the line opens or closes it."""

    toggled = pyqtSignal(bool)

    def __init__(self, body):
        super().__init__()
        self.body = body
        self.names = []
        self._open = False
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 2, 0, 2)
        self.btn = QToolButton()
        self.btn.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.btn.setAutoRaise(True)
        self.btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn.clicked.connect(lambda: self.flip())
        self.lbl = quiet(QLabel())
        self.lbl.setSizePolicy(QSizePolicy.Policy.Ignored,
                               QSizePolicy.Policy.Preferred)
        h.addWidget(self.btn)
        h.addWidget(self.lbl, 1)
        self.name_them()
        self.set_open(False)

    def name_them(self):
        """Read the names off what is really folded under the line."""
        self.names = control_names(self.body.layout())
        self.btn.setText(f"More ({len(self.names)})")
        shown = self.names[:3] + (["…"] if len(self.names) > 3 else [])
        self.text = ", ".join(shown)
        self.setToolTip("Under More: " + ", ".join(self.names))
        if not self._open:
            self.lbl.setText(self.text)
        # nothing under it applies: no line at all
        self.setVisible(bool(self.names))
        self.body.setVisible(bool(self.names) and self._open)

    @property
    def is_open(self):
        return self._open

    def set_open(self, on):
        self._open = bool(on)
        self.btn.setArrowType(Qt.ArrowType.DownArrow if on
                              else Qt.ArrowType.RightArrow)
        self.body.setVisible(self._open and bool(self.names))
        # emptied rather than hidden, which would let the button drift
        # to the middle of the line
        self.lbl.setText("" if self._open else self.text)

    def flip(self):
        self.set_open(not self._open)
        self.toggled.emit(self._open)

    def mousePressEvent(self, e):
        self.flip()


class Page:
    """One section's contents: rows first, then a More line and what is
    folded under it. Rows go into forms; boxes and plain widgets go in as
    they are."""

    def __init__(self, key):
        self.key = key
        self.w = QWidget()
        self.v = QVBoxLayout(self.w)
        self.v.setContentsMargins(8, 6, 8, 6)
        self.v.setSpacing(6)
        self.cur = self.v
        self.form = None
        self.holders = []     # the widgets the first rows sit in
        self.labels = []      # the page's own row labels, lined up
        self.more = None
        self.more_body = None

    def row(self, taken, text=None):
        lab, field, span = taken
        if span and isinstance(field, QLabel):
            # A line of text across the row goes in the page itself: in a
            # form row, Qt under-counted its wrapped lines (the 3D page's
            # polygon count got one line of its two).
            self.item(field)
            return
        if self.form is None:
            holder = QWidget()
            self.form = form_layout(holder)
            self.form.setContentsMargins(0, 0, 0, 0)
            self.cur.addWidget(holder)
            if self.more is None:
                self.holders.append(holder)
        if text is not None and lab is not None:
            lab.setText(text)
        # the name carries the tooltip as well as the field, as _row
        # does; the Shape menus' names were plain labels above them
        if (lab is not None and not lab.toolTip()
                and isinstance(field, QWidget) and field.toolTip()):
            lab.setToolTip(field.toolTip())
        if span:
            self.form.addRow(field)
        elif lab is None:
            self.form.addRow("", field)
        else:
            self.form.addRow(lab, field)
            self.labels.append(lab)

    def item(self, x):
        self.form = None
        if isinstance(x, QLayout):
            self.cur.addLayout(x)
        else:
            self.cur.addWidget(x)

    def start_more(self):
        self.more_body = QWidget()
        mv = QVBoxLayout(self.more_body)
        mv.setContentsMargins(0, 0, 0, 0)
        mv.setSpacing(6)
        self.more = MoreLine(self.more_body)
        self.v.addWidget(self.more)
        self.v.addWidget(self.more_body)
        self.cur, self.form = mv, None

    def line_up(self):
        """Every slider on the page's own rows starts at the same place,
        under More too (the boxes keep their own), and the page keeps to
        the top of whatever height it is given."""
        self.v.addStretch(1)
        if self.more is not None:
            self.more.name_them()
        if self.labels:
            wide = max(lab.sizeHint().width() for lab in self.labels)
            for lab in self.labels:
                lab.setMinimumWidth(wide)


class SectionTabs(SectionPanel):
    """The control panel of version 8: app 7's seven tabs as sections that
    open and close, one under another, drawn by Blur Sharpen's
    sections.py.

    It answers the QTabWidget calls the app and its tests make, BY INDEX,
    so nothing that names a tab (tab_3d and the rest) had to change.
    widget(i) is the section's scroll area, as it was the tab's, and
    widget(i).widget() the panel inside it. "Current" means the open
    section used last, the nearest thing to the tab on top; opening a
    section by hand makes it current.

    Like Blur Sharpen's, the column never scrolls: when the open sections
    do not fit, the one used longest ago closes, and a single section
    taller than the window scrolls inside itself. In step 1 the Growth,
    Shape and Second sections are each taller than a laptop screen, so
    they scroll; step 2 folds most of them away under More lines.
    """

    currentChanged = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        self._keys = []
        self.changed.connect(
            lambda: self.currentChanged.emit(self.currentIndex()))

    @staticmethod
    def key_for(title):
        return title.lower().replace(" ", "_")

    def addTab(self, content, title, key=None):
        key = key or self.key_for(title)
        self.add(FitSection(key, title, content))
        self._keys.append(key)
        return len(self._keys) - 1

    def section(self, i):
        return self.sections[self._keys[i]]

    def set_shown(self, key, on):
        """Hide a section that doesn't apply, or bring it back as it was,
        open or closed. Returns whether anything changed."""
        s = self.sections[key]
        if s.isHidden() == (not on):
            return False
        s.setVisible(on)
        return True

    def open_keys(self):
        """Open sections, the one used last first; a hidden section is not
        counted, so it is neither saved as open nor closed to make room."""
        return [k for k in self.recent if self.sections[k].is_open
                and not self.sections[k].isHidden()]

    def count(self):
        return len(self._keys)

    def tabText(self, i):
        return self.section(i).header.text()

    def widget(self, i):
        return self.section(i).scroll

    def setTabToolTip(self, i, text):
        self.section(i).header.setToolTip(text)

    def tabToolTip(self, i):
        return self.section(i).header.toolTip()

    def isOpen(self, i):
        return self.section(i).is_open

    def currentIndex(self):
        keys = self.open_keys()
        return self._keys.index(keys[0]) if keys else -1

    def setCurrentIndex(self, i):
        self.open(self._keys[i])


class InfoWindow(QDialog):
    """View > Info (step 4): the status line whole, newest first, with the
    lines before it, because a line printed just before a solve is printed
    over by that solve within a second."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Info")
        self.resize(760, 380)
        v = QVBoxLayout(self)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        v.addWidget(self.text)

    def show_lines(self, lines):
        self.text.setPlainText("\n\n".join(
            f"{when}   {msg}" for when, msg in reversed(lines)))


class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Branching Networks 8")
        self.resize(1440, 960)
        self.settings = load_settings()
        self.domain = None
        self.shape_path = None
        self.cost_path = None
        self.net = None
        self.net_solved = None
        self.player = None           # the animation preview window, once made
        self.net2 = None             # the second network, or None
        self.net2_solved = None      # ... as the solver made it, unmeandered
        self.draft_net2 = None       # its last draft, to guide its final
        self.note2 = ""              # what the keep-out did, for the status
        self.worker = None
        self._live = []              # running threads keep a strong ref here
        self._pending = None         # the next solve, if one is queued
        self._pending_second = False  # ... and whether it is the second only
        self._first_final = None     # whether the first network in hand is
                                     # a final, so a second-only solve can
                                     # match its density
        self._first_made = None      # what that network was grown FROM,
                                     # so an animation can be of it (43)
        # Undo and Redo (step 5): what the controls and trunks were before
        # each change, recorded once a change has been quiet for a moment
        self._undo, self._redo = [], []
        self._undo_now = None        # the state on screen, as last recorded
        self._undo_ready = False     # not until the window has settled
        self._undoing = self._recording = False
        self._undo_name = ""         # what to call the next change, if known
        self.undo_timer = QTimer(self)
        self.undo_timer.setSingleShot(True)
        self.undo_timer.setInterval(UNDO_QUIET_MS)
        self.undo_timer.timeout.connect(self._record_state)
        self._lines = []             # the status lines, for View > Info
        self.status_text = ""        # the whole of the last one
        self.info_win = None         # ... and its window, once made
        self._load_note = ""         # what a loaded preset said, for the
                                     # end of the solve it started
        self.root_xy = None
        self.stem_dir = None
        self.arming = False
        self._press = None
        self.wA = TrunkWidget("#c0392b", "artery")
        self.wV = TrunkWidget("#2b4c9b", "vein")
        # The second network's own trunks. Coloured from its chips when
        # they are drawn, so they read as belonging to it.
        self.wA2 = TrunkWidget(SECOND_COLOURS["N"], "second network trunk")
        self.wV2 = TrunkWidget(SECOND_COLOURS["V"],
                               "second network vein trunk")
        self._drag = None            # (widget, which handle)
        self.draft_net = None        # the last draft, to guide the final
        self.height_path = None      # grey PNG used as 3D relief
        self.layers = []             # colours found in a multi-colour SVG
        self.shape_colour = None     # which of them is the shape
        self._shape_tmp = None       # the folder an SVG was drawn into

        # ---- the layers under the network (requests 10 to 13)
        self._tuft_art = None        # (centres, radius) of the tufts the
                                     # last solve actually aimed at
        self._rings = {}             # traced outlines, per drawn colour.
                                     # Tracing a 1,600 px mask is real
                                     # work and the drawing does not
                                     # change between solves, so it is
                                     # done once per shape and kept.

        # ---- 3D shapes
        self.is3d = False            # False, "volume" or "surface"
        self.mesh_report = ""        # what the reader made of the file
        self.trunks3d = []           # (root, direction) out of the file
        v = self.settings.get("view3d", [25.0, 14.0])
        self.view_az = float(v[0])   # where the preview is looking from
        self.view_el = float(v[1])
        self._orbit = None           # (x, y, az, el) while dragging
        self._pan = None             # (x, y, xlim, ylim) while moving the view
        self._fitted = True          # the view is Fit in Window's
        self._shade = None           # the shaded preview, once built
        self._shade_net = None       # which network it was built from
        self.shade_timer = QTimer(self)
        self.shade_timer.setSingleShot(True)
        self.shade_timer.timeout.connect(self._build_shade)

        self._build_ui()

        self.debounce = QTimer(self)
        self.debounce.setSingleShot(True)
        self.debounce.setInterval(350)
        self.debounce.timeout.connect(lambda: self.solve(final=False))
        # A control on the Second tab moved. Only the second network needs
        # growing again, so it has its own timer, and a change to the first
        # network's controls always wins over it: see `solve`.
        self.debounce2 = QTimer(self)
        self.debounce2.setSingleShot(True)
        self.debounce2.setInterval(350)
        self.debounce2.timeout.connect(
            lambda: self.solve(final=False, second_only=True))

        self._kind_changed()
        self._sync_second()
        self._tips_changed()
        self._pattern_changed()
        self._join_changed()
        self._paint_colour_buttons()

        h = self.settings.get("last_height")
        if h and Path(h).exists():
            self.height_path = h
            self.lbl_height.setText(Path(h).name)

        last = self.settings.get("last_shape")
        start = (last if last and Path(last).exists()
                 else (str(DEFAULT_SHAPE) if DEFAULT_SHAPE.exists() else None))
        if start:
            self.load_shape(start)
        else:
            self.status("Load a shape to begin (SVG or PNG).")
        # the first state is what the window opened with
        QTimer.singleShot(0, self._undo_begin)

    # ---------------- UI ----------------
    @staticmethod
    def _row(form, text, widget, tip):
        lab = QLabel(text)
        lab.setToolTip(tip)
        widget.setToolTip(tip)
        form.addRow(lab, widget)

    @staticmethod
    def _net_control(key, p, which="main"):
        """One of a network's own controls, built from NET_SPEC.

        Returns (widget, label, tooltip). The main network reads its value
        from `key` and the second from `second_<key>`, which is the whole
        naming rule for the second network's settings.
        """
        label, kind, spec, tip = NET_SPEC[key]
        name = key if which == "main" else "second_" + key
        value = p.get(name, DEFAULTS.get(name))
        if which == "second":
            tip = SECOND_TIP.get(key, tip)
        text = TIPS.get(tip, tip)
        if kind == "knob":
            s = dict(spec)
            lo, hi = s.pop("lo"), s.pop("hi")
            if which == "second" and key in SECOND_SPAN:
                lo, hi = SECOND_SPAN[key]
            w = Knob(lo, hi, float(value), **s)
        else:
            w = QSpinBox()
            w.setRange(*spec["range"])
            w.setValue(int(value))
        return w, label, text

    def _add_net(self, form, key, p, which, store):
        """Build a network control, put it on its row, and remember it."""
        w, label, tip = self._net_control(key, p, which)
        self._row(form, label, w, tip)
        store[key] = w
        return w

    @staticmethod
    def _allow_narrow(panel):
        """Let the control column be dragged narrow without a horizontal
        scroll bar swallowing the right-hand edge.

        A widget's minimum width is the widest thing it contains, and the
        panel's minimum is the widest widget in it. Measured, one label
        was doing almost all the damage: the density estimate, a single
        line of text 568 pixels wide with no wrapping, against 333 for the
        next widest group.

        Nothing here forces a group narrower than its contents. Overriding
        the minimum would only clip the right-hand edge, which is worse
        than the scroll bar it removes.
        """
        for lab in panel.findChildren(QLabel):
            # only the ones that carry a sentence; a form row label like
            # "wander" is short already and wrapping it just makes the
            # rows taller for nothing
            if len(lab.text()) > 26 or lab.wordWrap():
                lab.setWordWrap(True)
                lab.setMinimumWidth(1)
        for box in panel.findChildren(QGroupBox):
            lay = box.layout()
            if lay is not None:
                m = lay.contentsMargins()
                lay.setContentsMargins(6, m.top(), 6, m.bottom())
        for sp in panel.findChildren(QSpinBox):
            sp.setMaximumWidth(110)
        for cb in panel.findChildren(QComboBox):
            cb.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(6)

    def _build_ui(self):
        p = self.settings["params"]
        panel = QWidget()
        col = QVBoxLayout(panel)
        col.setSpacing(8)

        g = QGroupBox("Shape and root")
        f = QVBoxLayout(g)
        row = QHBoxLayout()
        b = QPushButton("Load shape…")
        b.clicked.connect(self.pick_shape)
        row.addWidget(b)
        self.lbl_shape = QLabel("—")
        self.lbl_shape.setWordWrap(True)
        self.lbl_shape.setMinimumWidth(1)
        self.lbl_shape.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        quiet(self.lbl_shape)
        f.addLayout(row)
        # on its own row: a file name has no spaces to wrap on, so beside
        # the button it simply gets cut off when the panel is narrow
        f.addWidget(self.lbl_shape)
        # Presets. App 7 kept them here, under Load shape, because a preset
        # IS "what am I working on": every control, the shape, and that
        # shape's trunk positions. Since version 8 step 4 they are on the
        # File menu with the rest of the files; they are made here so the
        # tooltips stay with them, and _make_menus places them.
        self.act_save_preset = bs = QAction("Save Preset…", self)
        bs.setToolTip(
            "Save every control, the shape, and the shape's trunk "
            "positions, so you can come back to exactly this later.\n\n"
            "The shape path is always saved. What to do about it is asked "
            "when you LOAD, where you can see the preset and answer it, "
            "and only when it is a real question: a preset pointing at the "
            "shape already open asks nothing.")
        bs.triggered.connect(lambda _on=False: self.save_preset())
        self.act_load_preset = bl = QAction("Load Preset…", self)
        bl.setToolTip(
            "Load a saved preset.\n\n"
            "If it names a different shape you are asked whether to load "
            "that too or to apply the settings to the shape you have, "
            "which is how one look is carried onto a new shape. If its "
            "shape has moved you are offered the chance to find it.")
        bl.triggered.connect(lambda _on=False: self.load_preset())
        # Under the presets, where Joe asked for it (on the File menu since
        # step 4), and kept in the settings rather than in a preset, like
        # "number the exports": it is a habit about files, not a look. A
        # checkable action answers isChecked, setChecked and toggled as the
        # tick box did, so it keeps the tick box's name.
        self.chk_auto_preset = QAction("Save a Preset With Each Export", self)
        self.chk_auto_preset.setCheckable(True)
        self.chk_auto_preset.setChecked(
            bool(self.settings.get("export_preset", False)))
        self.chk_auto_preset.setToolTip(
            "Every export also saves a preset beside it, named after it: "
            "my_image.png gets my_image.netgrow.json in the same folder. "
            "Load preset… on that file brings back the settings that made "
            "the picture.\n\n"
            "It also notes what it was made for: whether the network was "
            "a draft or a Final, the PNG width, the animation's settings "
            "and a 3D shape's view angle. Loading it puts those back and "
            "tells you if a Final is needed.\n\n"
            "A preset already there for a DIFFERENT file, with different "
            "settings, is never overwritten: the new one is then called "
            "my_image.png.netgrow.json. Nor is one you saved by hand.")
        self.chk_auto_preset.toggled.connect(self._auto_preset_toggled)
        # A MESH shape grows either inside or on the skin. The combo is
        # here rather than on the 3D tab because it is a question about
        # WHERE THE NETWORK LIVES, which is what this tab is for, and it
        # is the entry the version 5 rearrangement was made to leave room
        # for. It does nothing at all for a flat shape.
        self.cb_grow = QComboBox()
        self.cb_grow.addItems(["Filling the shape", "On its surface"])
        self.cb_grow.setCurrentText(p.get("grow_in", "Filling the shape"))
        self.cb_grow.setToolTip(
            "Only for a 3D mesh.\n"
            "Filling the shape puts the network through the inside of a "
            "closed mesh, like the bronchi of a lung.\n"
            "On its surface lays it across the skin, like the veins of a "
            "leaf. The mesh may be open there, and its rim then behaves "
            "exactly like a flat shape's outline.")
        self.lbl_grow = QLabel("grow (for 3D networks only)")
        f.addWidget(self.lbl_grow)
        f.addWidget(self.cb_grow)
        self.cb_grow.currentTextChanged.connect(self._grow_changed)

        self.cb_kind_net = QComboBox()
        self.cb_kind_net.addItems(["Single trunk", "Artery and vein"])
        self.cb_kind_net.setCurrentText(p.get("net_kind", "Single trunk"))
        self.cb_kind_net.setToolTip(
            "Single trunk grows one tree from one root, as version 2 did.\n"
            "Artery and vein grows two, from two roots, meeting at every "
            "terminal through a capillary. Put the two trunks on opposite "
            "sides of the shape: that is what gives the two trees a "
            "consistent direction to run in.")
        f.addWidget(QLabel("network type"))
        f.addWidget(self.cb_kind_net)
        self.cb_kind_net.currentTextChanged.connect(self._kind_changed)

        self.lbl_root = QLabel("drag the handles on the canvas")
        quiet(self.lbl_root)
        self.lbl_root.setWordWrap(True)
        f.addWidget(self.lbl_root)
        row = QHBoxLayout()
        b = QPushButton("Reset trunks")
        b.setToolTip("Put both trunks back where the shape suggests: the "
                     "artery at the default root, the vein at the point of "
                     "the outline farthest from it.")
        b.clicked.connect(self.reset_trunks)
        row.addWidget(b)
        f.addLayout(row)

        # 3D preview. Drag on the canvas to turn it. On the View menu since
        # step 4 (3D Preview); the combo stays, hidden, as the setting the
        # menu sets, because presets and apply_params read it as a combo.
        self.cb_prev = QComboBox(self)
        self.cb_prev.hide()
        self.cb_prev.addItems(["Wireframe", "Wireframe, then shaded"])
        self.cb_prev.setCurrentText(p.get("preview3d",
                                          "Wireframe, then shaded"))
        self.cb_prev.setToolTip(
            "Only for a 3D shape. Drag on the picture to turn it.\n"
            "Wireframe redraws fast enough to follow the mouse.\n"
            "Wireframe, then shaded also draws the real tubes once you let "
            "go, which takes a second or two and is abandoned the moment "
            "you start dragging again.")
        self.cb_prev.currentTextChanged.connect(self._preview_changed)
        col.addWidget(g)

        # ================= the Growth tab =================
        # Where the tips go, then how the solver behaves. Everything here
        # re-grows the network.
        panel_g = QWidget()
        col_g = QVBoxLayout(panel_g)
        col_g.setSpacing(8)

        # ---------------- Tips ----------------
        # Where the tips are ALLOWED to be, which is a different question
        # from where the network may travel. The shape answers the second;
        # this group answers the first. See TARGETS.md.
        #
        # It was on the Shape tab until 15 September 2026, on exactly that
        # reasoning, and Joe found it "a little confusing and hard to find
        # as it's far from the other controls". So it heads the Growth tab,
        # as the setting that decides the most about the growth.
        g = QGroupBox("Tips")
        f = QVBoxLayout(g)
        self.cb_tips = QComboBox()
        self.cb_tips.addItems(TIPS_FROM)
        self.cb_tips.setCurrentText(p.get("tips_from", TIPS_FROM[0]))
        self.cb_tips.setToolTip(TIPS["tips_from"])
        f.addWidget(QLabel("tips come from"))
        f.addWidget(self.cb_tips)
        self.cb_tips.currentTextChanged.connect(self._tips_changed)

        # the per-colour role list, filled in by load_shape when the file
        # turns out to have more than one colour in it
        self.wrap_colours = QWidget()
        self.lay_colours = QVBoxLayout(self.wrap_colours)
        self.lay_colours.setContentsMargins(0, 0, 0, 0)
        self.lay_colours.setSpacing(3)
        self.colour_roles = {}
        self.layers = []
        self.lbl_layers = QLabel("load an SVG with more than one colour")
        quiet(self.lbl_layers)
        self.lbl_layers.setWordWrap(True)
        self.lay_colours.addWidget(self.lbl_layers)
        f.addWidget(self.wrap_colours)

        self.wrap_tufts = QWidget()
        ft = form_layout(self.wrap_tufts)
        ft.setContentsMargins(0, 0, 0, 0)
        self.sp_tufts = QSpinBox()
        self.sp_tufts.setRange(1, 400)
        self.sp_tufts.setValue(int(p.get("tips_tufts", 40)))
        self._row(ft, "how many", self.sp_tufts, TIPS["tips_tufts"])
        self.k_tuft_size = Knob(0.01, 0.30, p.get("tips_tuft_size", 0.05),
                                decimals=3, step=0.005)
        self._row(ft, "tuft size", self.k_tuft_size, TIPS["tips_tuft_size"])
        # A shape only holds so many tufts of a given size. Asking for more
        # than fit used to give you fewer with no word said, so say it.
        self.lbl_tufts = QLabel("")
        quiet(self.lbl_tufts)
        self.lbl_tufts.setWordWrap(True)
        self.lbl_tufts.setMinimumWidth(1)
        ft.addRow(self.lbl_tufts)
        f.addWidget(self.wrap_tufts)

        fk = form_layout()
        self.k_canopy = Knob(0.0, 0.40, p.get("tips_canopy", 0.12),
                             decimals=3, step=0.005)
        self._row(fk, "canopy depth", self.k_canopy, TIPS["tips_canopy"])
        # The slider covers 1 to 1,000 on a log scale, which is the whole
        # range where the picture keeps changing. The BOX goes to a
        # million, because a cap that stops you experimenting is a cap in
        # the wrong place, and because above about 300,000 the output is
        # byte for byte identical anyway. Same pattern as the terminals
        # knob.
        self.k_comb = Knob(1.0, 1000.0, p.get("tips_comb", 1.0),
                           decimals=1, step=0.5, log=True, hard_hi=1e6)
        self._row(fk, "comb the ends", self.k_comb, TIPS["tips_comb"])
        self.k_bg = Knob(0.0, 400.0, p.get("tips_background", 0.0),
                         decimals=0, step=5.0)
        self._row(fk, "background %", self.k_bg, TIPS["tips_background"])
        self.k_exch = Knob(0.0, 1.00, p.get("tips_exchange", 0.0),
                           decimals=3, step=0.01)
        self._row(fk, "exchange zone depth", self.k_exch,
                  TIPS["tips_exchange"])
        f.addLayout(fk)
        # A control that is greyed out with no reason on screen is worse
        # than no control at all: the group reads as broken. The tooltip
        # says why, but only if you think to hover, and on the DEFAULT
        # screen all four of these are off at once.
        self.lbl_why = QLabel("")
        quiet(self.lbl_why)
        self.lbl_why.setWordWrap(True)
        self.lbl_why.setMinimumWidth(1)
        f.addWidget(self.lbl_why)
        for w in (self.k_canopy, self.k_comb, self.k_bg, self.k_exch,
                  self.k_tuft_size):
            w.changed.connect(self.queue)
        self.sp_tufts.valueChanged.connect(self.queue)
        col_g.addWidget(g)
        self.grp_tips = g

        # Tips GROWN IN ROUNDS, feature request 36, 29 September 2026.
        # Beside Tips because it is another answer to where the tips come
        # from. The box's own tick is the on switch, as the Second tab's
        # is; the prototype's nine settings are three dials here, and the
        # rest were measured not to show (feature_requests.md, item 36).
        g = QGroupBox("Grow in rounds")
        g.setCheckable(True)
        g.setChecked(bool(p.get("grow_rounds", False)))
        g.setToolTip(TIPS["grow_rounds"])
        f = form_layout(g)
        self.k_gfront = Knob(0.0, 1.0, p.get("grow_front", 0.0), decimals=2,
                             step=0.05, hard_hi=2.0)
        self._row(f, "even to fingered", self.k_gfront, TIPS["grow_front"])
        self.k_gstep = Knob(1.0, 5.0, p.get("grow_step", 2.0), decimals=2,
                            step=0.25, hard_lo=0.25, hard_hi=20.0)
        self._row(f, "step", self.k_gstep, TIPS["grow_step"])
        self.k_gstop = Knob(5.0, 100.0, p.get("grow_stop", 100.0),
                            decimals=0, step=1.0, hard_lo=1.0, hard_hi=100.0)
        self._row(f, "stop at % fed", self.k_gstop, TIPS["grow_stop"])
        # how the last growth went, or why there can be none here
        self.lbl_rounds = QLabel("")
        quiet(self.lbl_rounds)
        self.lbl_rounds.setWordWrap(True)
        self.lbl_rounds.setMinimumWidth(1)
        f.addRow(self.lbl_rounds)
        g.toggled.connect(self._grow_toggled)
        for w in (self.k_gfront, self.k_gstep, self.k_gstop):
            w.changed.connect(self.queue)
        col_g.addWidget(g)
        self.grp_grow = g

        g = QGroupBox("Density")
        f = form_layout(g)
        # The slider reaches as low as the typed box does. It used to stop
        # at 200 while the box went to 20, so the bottom of the range was
        # there but hidden, and Joe went looking for a sparser capillary
        # bed than the slider would give him. Measured, the low end is
        # real: 20 terminals gives 43 inlets and 112 segments, and artery
        # and vein at 30 gives 40 capillary joins.
        self.k_terms = Knob(20, 40000, p["terminals"], decimals=0, log=True,
                            hard_lo=20, hard_hi=400000)
        # Not self.queue: terminals is Render Final's count and no draft
        # reads it, so a redraft would only grow the same network again.
        self.k_terms.changed.connect(self.terms_changed)
        self._row(f, "terminals", self.k_terms, TIPS["terminals"])
        self.k_draft = Knob(20, 20000, float(p.get("draft_terminals", 450)),
                            decimals=0, log=True, hard_lo=20, hard_hi=400000)
        self.k_draft.changed.connect(self.queue)
        self._row(f, "draft terminals", self.k_draft, TIPS["draft"])
        # The detail ratio's floor is DETAIL_MIN, 0.1, and was 1.05. It is
        # a RATIO: the lattice spacing is the terminal spacing divided by
        # it, so below 1 the lattice is coarser than the tips and they
        # start landing on the same lattice node. Measured at 400 tips, the
        # tips that survive as separate inlets: 469 at ratio 3, 443 at 1.5,
        # 380 at 1.05. Joe wanted that sparse look, so the box goes down to
        # 0.1; the slider stops at 1 (DETAIL_SLIDER_MIN), at his word.
        # Every control a network OWNS goes in here as well as onto its
        # own attribute, so the code that grows, draws and exports a
        # network can be handed "main" or "second" and read either.
        self.W = {"main": {}, "second": {}}
        WM = self.W["main"]
        WM["net_kind"] = self.cb_kind_net
        self.k_detail = self._add_net(f, "detail", p, "main", WM)
        self.k_detail.changed.connect(self.queue)
        self.chk_guide = QCheckBox("follow the draft")
        self.chk_guide.setChecked(bool(p.get("guide", True)))
        self.chk_guide.setToolTip(TIPS["guide"])
        f.addRow("", self.chk_guide)
        # Fast scattering used to be a checkbox of its own, which was a
        # trap: off, it silently disabled point pattern and point jitter,
        # so those read as broken rather than switched off. It is now the
        # third entry in point pattern, where the choice belongs, and
        # jitter greys out when it is chosen because there is no lattice
        # left to nudge the points off.
        self.cb_lattice = QComboBox()
        self.cb_lattice.addItems(PATTERNS)
        # a settings file from before this version says only whether fast
        # scattering was on; that is exactly what dart throwing means
        if not p.get("fast_sample", True):
            p = dict(p, point_pattern=DART)
        self.cb_lattice.setCurrentText(p.get(
            "point_pattern",
            "Square" if p.get("lattice", "hex") == "square" else "Hexagonal"))
        self.cb_lattice.currentTextChanged.connect(self._pattern_changed)
        self._row(f, "point pattern", self.cb_lattice, TIPS["lattice"])
        self.k_jit = self._add_net(f, "jitter", p, "main", WM)
        self.k_jit.changed.connect(self.queue)
        WM.update(guide=self.chk_guide, point_pattern=self.cb_lattice)
        self.lbl_skin_pts = self._skin_points_label()
        f.addRow(self.lbl_skin_pts)

        # Density painting, a box of its own on the Shape tab until 15
        # September 2026, when Joe moved it in here: "That seems more
        # logical to me." A painting is a density control, a picture of
        # where the network should crowd. Its rows say "painting", because
        # a bare "strength" under terminals and detail ratio would read as
        # the strength of the density itself. The file name sits on a row
        # of its own, where a long one can wrap instead of widening the box.
        row = QHBoxLayout()
        b1 = QPushButton("Load…")
        b1.clicked.connect(self.pick_cost)
        b2 = QPushButton("Clear")
        b2.clicked.connect(self.clear_cost)
        row.addWidget(b1)
        row.addWidget(b2)
        lab = QLabel("density painting")
        lab.setToolTip(TIPS["cost_file"])
        for b in (b1, b2):
            b.setToolTip(TIPS["cost_file"])
        f.addRow(lab, row)
        self.lbl_cost = QLabel("none")
        quiet(self.lbl_cost)
        self.lbl_cost.setWordWrap(True)
        self.lbl_cost.setMinimumWidth(1)
        f.addRow("", self.lbl_cost)
        self.k_cost = Knob(0.0, 10.0, p["cost_strength"], hard_hi=60.0)
        self.k_cost.changed.connect(self.queue)
        self._row(f, "painting strength", self.k_cost, TIPS["cost"])
        self.chk_invert = QCheckBox("invert painting")
        self.chk_invert.setChecked(bool(p["cost_invert"]))
        self.chk_invert.setToolTip("Swap the painting, so the LIGHT areas "
                                   "are where the network crowds.")
        self.chk_invert.toggled.connect(self.queue)
        f.addRow("", self.chk_invert)
        self.lbl_est = QLabel("")
        self.lbl_est.setWordWrap(True)
        self.lbl_est.setMinimumWidth(1)
        quiet(self.lbl_est)
        f.addRow(self.lbl_est)
        col_g.addWidget(g)

        g = QGroupBox("Structure")
        f = form_layout(g)
        (self.k_bundle, self.k_trunkd, self.k_hier, self.k_hratio,
         self.k_noise, self.k_str8, self.k_murray, self.k_fvar) = [
            self._add_net(f, k, p, "main", WM)
            for k in ("bundle", "trunk", "join_strength", "join_ratio",
                      "noise_amp", "straighten", "murray", "flow_var")]
        for k in ("bundle", "trunk", "join_strength", "join_ratio",
                  "noise_amp", "straighten", "murray", "flow_var"):
            WM[k].changed.connect(self.queue)
        col_g.addWidget(g)

        g = QGroupBox("Trunk")
        f = form_layout(g)
        (self.k_slen, self.k_swig, self.k_sbare, self.k_stoll) = [
            self._add_net(f, k, p, "main", WM)
            for k in ("stem_len", "stem_wiggle", "stem_bare",
                      "stem_join_penalty")]
        for w in (self.k_slen, self.k_swig, self.k_sbare, self.k_stoll):
            w.changed.connect(self.queue)
        col_g.addWidget(g)

        self.grp_cap = QGroupBox("Capillaries")
        f = form_layout(self.grp_cap)
        self.cb_join = QComboBox()
        self.cb_join.addItems(JOIN_STYLES)
        self.cb_join.setCurrentText(JOIN_MIGRATE.get(
            p.get("cap_join", "Smoothed"), p.get("cap_join", "Smoothed")))
        self.cb_join.currentTextChanged.connect(self._join_changed)
        self._row(f, "join style", self.cb_join, TIPS["cap_join"])
        WM["cap_join"] = self.cb_join
        (self.k_lob, self.k_repel, self.k_toll, self.k_sstr, self.k_sit,
         self.k_srings) = [
            self._add_net(f, k, p, "main", WM)
            for k in ("lobule_gap", "cap_repel", "tip_toll",
                      "smooth_strength", "smooth_iters", "smooth_rings")]
        for w in (self.k_lob, self.k_repel, self.k_toll, self.k_sstr,
                  self.k_sit, self.k_srings):
            w.changed.connect(self.queue)
        col_g.addWidget(self.grp_cap)

        # The SECOND network's own box used to sit here. It moved to the
        # Second tab on 14 September 2026, when the second network got a
        # copy of every control the first one has.

        g = QGroupBox("Variation")
        f = form_layout(g)
        row = QHBoxLayout()
        self.sp_seed = QSpinBox()
        self.sp_seed.setRange(0, 999999)
        self.sp_seed.setMinimumWidth(64)
        self.sp_seed.setValue(int(p["seed"]))
        self.sp_seed.setToolTip(TIPS["seed"])
        self.sp_seed.valueChanged.connect(self.queue)
        row.addWidget(self.sp_seed, 1)
        b = QPushButton("Re-roll 🎲")
        b.setMaximumWidth(74)
        b.clicked.connect(self.reroll)
        row.addWidget(b)
        lab = QLabel("variation")
        lab.setToolTip(TIPS["seed"])
        f.addRow(lab, row)
        self.sp_nseed = QSpinBox()
        self.sp_nseed.setRange(0, 999999)
        self.sp_nseed.setMinimumWidth(64)
        self.sp_nseed.setValue(int(p["noise_seed"]))
        self.sp_nseed.valueChanged.connect(self.queue)
        self._row(f, "meander", self.sp_nseed, TIPS["nseed"])
        WM.update(seed=self.sp_seed, noise_seed=self.sp_nseed)
        col_g.addWidget(g)

        # ================= the Network Width tab =================
        # How wide the drawn vessels are. Trunk width and tip width were
        # the first two rows of Look's Appearance box until 15 September
        # 2026. Joe gave them a tab of their own because the trunk
        # exclusion zone (feature request 15) is to sit beside them, and
        # that will make the trunk width decide where branches may GROW,
        # not only how the picture is drawn. Until then both only redraw.
        # The 3D widths stay on the 3D tab: they do not size the zone.
        panel_w = QWidget()
        col_w = QVBoxLayout(panel_w)
        col_w.setSpacing(8)

        g = QGroupBox("Width")
        f = form_layout(g)
        self.k_tw = self._add_net(f, "trunk_pt", p, "main", WM)
        self.k_tp = self._add_net(f, "tip_pt", p, "main", WM)
        # The widths only redraw, unless the zone is on: then they size
        # the zone and the network has to grow again to respect it.
        for w in (self.k_tw, self.k_tp):
            w.changed.connect(lambda: self._width_changed("main"))
        # Version 7, feature request 15: keep branches off the trunk.
        self.k_zone = self._add_net(f, "trunk_zone", p, "main", WM)
        self.k_zone.changed.connect(self.queue)
        self.lbl_zone = QLabel("")
        quiet(self.lbl_zone)
        self.lbl_zone.setWordWrap(True)
        self.lbl_zone.setMinimumWidth(1)
        f.addRow(self.lbl_zone)
        col_w.addWidget(g)

        # ================= the Look tab =================
        # The rest of the 2D drawing. Nothing here re-grows: redraw_only
        # handles all of it.
        panel_l = QWidget()
        col_l = QVBoxLayout(panel_l)
        col_l.setSpacing(8)

        g = QGroupBox("Appearance")
        f = form_layout(g)
        # "Solid" was "Black" until the colour became something you pick.
        # The chip sits beside the menu because it is the menu's first
        # entry made adjustable, and it greys out for the other two, which
        # take their colours from the colour map instead.
        self.cb_color = QComboBox()
        self.cb_color.addItems(COLOR_MODES)
        self.cb_color.setCurrentText(
            COLOR_MIGRATE.get(p["color_mode"], p["color_mode"]))
        self.cb_color.currentTextChanged.connect(self._color_mode_changed)
        tip = ("Solid draws the whole network in one colour, which the "
               "chip beside it sets. Thickness and Depth shade it by vessel "
               "thickness or by distance travelled from the root, using the "
               "colour map below.")
        self.btn_col_net = QPushButton("network")
        self.btn_col_net.setMinimumWidth(1)
        self.btn_col_net.setToolTip("Colour of the network when the colour "
                                    "menu says Solid. Redraws instantly.")
        self.btn_col_net.clicked.connect(
            lambda _=False: self.pick_colour("N"))
        crow = QHBoxLayout()
        crow.addWidget(self.cb_color, 1)
        crow.addWidget(self.btn_col_net)
        lab = QLabel("colour")
        lab.setToolTip(tip)
        self.cb_color.setToolTip(tip)
        f.addRow(lab, crow)
        self.k_blend = self._add_net(f, "cap_blend_span", p, "main", WM)
        self.k_blend.changed.connect(self.redraw_only)

        self.col_btn = {}
        crow = QHBoxLayout()
        for key, label, dflt in (("A", "artery", "#c0392b"),
                                 ("V", "vein", "#2b4c9b"),
                                 ("C", "capillary", "#d96b9a")):
            b = QPushButton(label)
            b.setMinimumWidth(1)
            b.setToolTip(f"Colour of the {label}. Redraws instantly.")
            b.clicked.connect(lambda _=False, k=key: self.pick_colour(k))
            self.col_btn[key] = b
            crow.addWidget(b)
        self.colours = dict(p.get("cap_colours",
                                  {"A": "#c0392b", "V": "#2b4c9b",
                                   "C": "#d96b9a"}))
        f.addRow("colours", crow)

        # the single-trunk network's own colour. Black, because that is
        # what every version before the chip drew. (The second network's
        # "second width" row and chip used to follow here; both are on the
        # Second tab now, as its own trunk width, tip width and colours.)
        self.colours.setdefault("N", "#000000")
        self.colours.pop("F", None)

        self.cb_cmap = QComboBox()
        self.cb_cmap.addItems(CMAPS)
        self.cb_cmap.setCurrentText(p["cmap"])
        self.cb_cmap.currentTextChanged.connect(self.redraw_only)
        self._row(f, "colour map", self.cb_cmap, "Palette for the shading.")
        WM.update(color_mode=self.cb_color, cmap=self.cb_cmap)
        self.k_pad = Knob(0.0, 20.0, float(p.get("pad_pct", 3.0)),
                          decimals=1, hard_hi=100.0)
        self.k_pad.changed.connect(self._pad_changed)
        self._row(f, "padding %", self.k_pad,
                  "Extra white margin OUTSIDE the page, as a percentage of "
                  "the page's larger side.\n\n"
                  "0 gives you the page exactly: a shape 800 pt across on a "
                  "1000 pt artboard exports at 1000 px with the shape 800 px "
                  "across, standing where you drew it. The page is the SVG "
                  "artboard, or the whole image for a PNG.\n\n"
                  "A 3D SHAPE HAS NO PAGE. There the margin is measured off "
                  "the mesh's own silhouette, so at 0 the mesh touches all "
                  "four edges of the export and this is the only way to put "
                  "air round it. Measured on sphere.obj at 0: the ink "
                  "reaches every edge, inside the mesh and on its skin "
                  "alike. Raise it before exporting a 3D view.\n\n"
                  "Line widths are measured in points across the framed "
                  "view, so while the trunk exclusion zone is on, changing "
                  "this changes the zone: grow the network again rather "
                  "than only redrawing it.")
        self.chk_outline = QCheckBox("show outline")
        self.chk_outline.setChecked(bool(p.get("show_outline", True)))
        self.chk_outline.setToolTip(
            "The grey line marking the shape, and a second one round the "
            "whole page it was drawn on. The view is now the page, so that "
            "second line shows only when padding % puts a margin outside "
            "it. Turn this off for a clean export.")
        self.chk_outline.toggled.connect(self.redraw_only)
        f.addRow(self.chk_outline)
        col_l.addWidget(g)

        # ---- Layers: what goes UNDER the network (requests 10 to 13).
        # Both are off by default and both only add: the network is drawn
        # by exactly the code that drew it before. Flat shapes only, for
        # now, and the box says so rather than leaving you to find out.
        g = QGroupBox("Layers")
        f = form_layout(g)
        self.chk_draw_layers = QCheckBox("show the drawing")
        self.chk_draw_layers.setChecked(bool(p.get("draw_layers", False)))
        self.chk_draw_layers.setToolTip(
            "Fill the shape, and every colour area you drew in the same "
            "Illustrator file, in ITS OWN colour, behind the network. "
            "With Scattered tufts it draws the tufts instead, in the "
            "colour of the tuft chip.\n\n"
            "The areas are traced from the drawing, so they stay sharp at "
            "any export size, and they go to the layered SVG and PSD as "
            "layers of their own.")
        self.chk_draw_layers.toggled.connect(self.redraw_only)
        f.addRow(self.chk_draw_layers)
        self.k_layer_fill = Knob(0.0, 100.0, float(p.get("layer_fill", 35.0)),
                                 decimals=0, step=5.0)
        self.k_layer_fill.changed.connect(self.redraw_only)
        self._row(f, "fill %", self.k_layer_fill,
                  "How solid those areas are. It is the layer's opacity, "
                  "not a paler colour, so in Photoshop and Illustrator it "
                  "arrives as an opacity you can go on changing.")
        self.chk_grid = QCheckBox("show the routing grid")
        self.chk_grid.setChecked(bool(p.get("show_grid", False)))
        self.chk_grid.setToolTip(
            "The lattice the branches were allowed to travel on: every "
            "edge the solver could have used, under the ones it chose.\n\n"
            "The engines throw the lattice away at the end of a solve "
            "unless they are asked to keep it, so turning this on GROWS "
            "THE NETWORK AGAIN, once. At final density it is tens of "
            "thousands of points and is mostly useful on a draft.")
        self.chk_grid.toggled.connect(self._grid_toggled)
        f.addRow(self.chk_grid)
        self.k_grid_fill = Knob(0.0, 100.0, float(p.get("grid_fill", 30.0)),
                                decimals=0, step=5.0)
        self.k_grid_fill.changed.connect(self.redraw_only)
        self._row(f, "grid %", self.k_grid_fill,
                  "How strongly the grid is drawn. Low: there are far "
                  "more lattice edges than vessels, and at full strength "
                  "they bury the network.")
        # Two more chips, kept OUT of self.col_btn because everything in
        # there is greyed out whenever the network is a single trunk.
        self.col_btn_layer = {}
        crow = QHBoxLayout()
        for key, label, dflt in (("T", "tufts", "#1f77b4"),
                                 ("G", "grid", "#7f7f7f")):
            self.colours.setdefault(key, dflt)
            b = QPushButton(label)
            b.setMinimumWidth(1)
            b.setToolTip(f"Colour of the {label} layer. Redraws instantly.")
            b.clicked.connect(lambda _=False, k=key: self.pick_colour(k))
            self.col_btn_layer[key] = b
            crow.addWidget(b)
        f.addRow("colours", crow)
        self.lbl_grid = QLabel("")
        quiet(self.lbl_grid)
        self.lbl_grid.setWordWrap(True)
        self.lbl_grid.setMinimumWidth(1)
        f.addRow(self.lbl_grid)
        col_l.addWidget(g)
        self.grp_layers = g

        # ---- Meander: post-solve geometry, so it belongs on Look
        g = QGroupBox("Meander")
        f = form_layout(g)
        self.k_mean = self._add_net(f, "meander", p, "main", WM)
        self.cb_mscale = QComboBox()
        self.cb_mscale.addItems(MEANDER_SCALES)
        self.cb_mscale.setCurrentText(str(p.get("meander_scale", "Radius")))
        self._row(f, "scale by", self.cb_mscale, TIPS["meander_scale"])
        WM["meander_scale"] = self.cb_mscale
        self.k_mbends = self._add_net(f, "meander_bends", p, "main", WM)
        self.k_mwave = self._add_net(f, "meander_wavelength", p, "main", WM)
        self.lbl_mean = QLabel("")
        self._row(f, "measured", self.lbl_mean,
                  "The sinuosity actually achieved, and how strongly the "
                  "wiggle size follows vessel radius. The second number "
                  "is what tells you the scaling is really happening: it "
                  "wants to be well above zero in Radius mode.")
        for w in (self.k_mean, self.k_mbends, self.k_mwave):
            w.changed.connect(lambda: self._remeander("main"))
        # a lambda, not the method: the combo's signal carries its text,
        # and _remeander's first argument says WHICH network to bend
        self.cb_mscale.currentTextChanged.connect(
            lambda *_: self._remeander("main"))
        col_l.addWidget(g)

        col.addStretch(1)
        col_g.addStretch(1)
        col_w.addStretch(1)
        col_l.addStretch(1)

        # ================= the 3D tab =================
        # Nothing on this tab starts a solve. Every control here only
        # changes how the network already on screen is turned into
        # polygons, which is why it is a tab of its own rather than four
        # more groups on the end of the first one.
        panel3 = QWidget()
        c3 = QVBoxLayout(panel3)
        c3.setSpacing(8)

        g = QGroupBox("Vessel size")
        f = form_layout(g)
        self.k_msize = Knob(0.05, 5.0, p["m_size"], decimals=2,
                            hard_lo=0.001, hard_hi=1000.0)
        self._row(f, "object size, m", self.k_msize, TIPS["m_size"])
        (self.k_mtrunk, self.k_mtip, self.k_mtaper) = [
            self._add_net(f, k, p, "main", WM)
            for k in ("m_trunk_mm", "m_tip_mm", "m_tip_taper")]
        # Version 7. The 2D trunk width and this radius are set apart, at
        # Joe's decision, and only the 2D width sizes the trunk exclusion
        # zone. So say what radius the 2D width IS, here, where the radius
        # is set: match it and the tubes fill exactly the room the zone
        # left; go wider and they can overlap again.
        self.lbl_mm = QLabel("")
        quiet(self.lbl_mm)
        self.lbl_mm.setWordWrap(True)
        self.lbl_mm.setMinimumWidth(1)
        f.addRow(self.lbl_mm)
        # The second network's keep-out is sized from these two, so with a
        # second network on, changing them grows the second one again.
        # Only the second: the first network does not depend on its own
        # tube radius. (The second network's own radius used to have a row
        # here; it is in the Second tab's Vessel size box now.)
        for w in (self.k_mtrunk, self.k_mtip):
            w.changed.connect(self.queue2)
        # Endomorphs. They belong with the radii because that is all they
        # change, and they are off by default because they cost file size.
        self.chk_morphs = QCheckBox("radius morphs")
        self.chk_morphs.setChecked(bool(p.get("m_morphs", False)))
        self.chk_morphs.setToolTip(TIPS["m_morphs"])
        self.chk_morphs.toggled.connect(self._queue_mesh_estimate)
        f.addRow("", self.chk_morphs)
        self.k_morph_scale = Knob(25.0, 300.0,
                                  float(p.get("m_morph_scale", 150.0)),
                                  decimals=0, hard_lo=1.0, hard_hi=2000.0)
        self._row(f, "expand to, %", self.k_morph_scale, TIPS["m_morph_scale"])
        # The slider reaches 0 since 28 September 2026: 0 is a morph onto
        # the centreline, the start of a growth driven by the depth and
        # grown maps. Its floor was 0.05 and a typed 0 wrote no morph.
        self.k_morph_uniform = Knob(0.0, 30.0,
                                    float(p.get("m_morph_uniform", 5.0)),
                                    decimals=2, hard_lo=0.0, hard_hi=1000.0)
        self._row(f, "uniform at, mm", self.k_morph_uniform,
                  TIPS["m_morph_uniform"])
        c3.addWidget(g)

        g = QGroupBox("Polygons")
        f = form_layout(g)
        self.sp_sides_trunk = self._add_net(f, "m_sides_trunk", p, "main", WM)
        self.sp_sides_tip = self._add_net(f, "m_sides_tip", p, "main", WM)
        self.k_mring = Knob(0.0, 4.0, p["m_ring"], decimals=2)
        self._row(f, "ring spacing", self.k_mring, TIPS["m_ring"])
        # A COUNT, not a spacing. It was a spacing in vessel radii for
        # about a day and Joe caught the problem: the network's segments
        # are all about the same LENGTH, so tying the ring spacing to the
        # local RADIUS put the most rings on the thinnest vessels, which is
        # where they are least wanted, and gave no way to predict from the
        # panel how many were coming.
        #
        # A settings file from that day says m_smooth instead. On is
        # carried across as 3, which is about what it was giving.
        seg = p.get("m_segments")
        if seg is None:
            seg = 3 if p.get("m_smooth") else 1
        self.sp_segments = QSpinBox()
        self.sp_segments.setRange(1, 32)
        self.sp_segments.setValue(int(seg))
        self.sp_segments.setToolTip(TIPS["m_segments"])
        self.sp_segments.valueChanged.connect(self._smooth_toggled)
        self._row(f, "segments per edge", self.sp_segments, TIPS["m_segments"])
        self.cb_cap = QComboBox()
        self.cb_cap.addItems(list(CAP_KIND))
        self.cb_cap.setCurrentText(p["m_cap"])
        self._row(f, "vessel ends", self.cb_cap, TIPS["m_cap"])
        self.lbl_mesh = QLabel("grow a network to see the size")
        quiet(self.lbl_mesh)
        self.lbl_mesh.setWordWrap(True)
        self.lbl_mesh.setMinimumWidth(1)
        f.addRow(self.lbl_mesh)
        c3.addWidget(g)

        g = QGroupBox("Relief")
        f = form_layout(g)
        self.k_mzr = Knob(-0.4, 0.4, p["m_z_radius"], decimals=3,
                          hard_lo=-5.0, hard_hi=5.0)
        self._row(f, "trunks forward", self.k_mzr, TIPS["m_z_radius"])
        self.k_mzd = Knob(-0.4, 0.4, p["m_z_depth"], decimals=3,
                          hard_lo=-5.0, hard_hi=5.0)
        self._row(f, "depth by length", self.k_mzd, TIPS["m_z_depth"])
        self.k_mzn = Knob(0.0, 0.3, p["m_z_noise"], decimals=3,
                          hard_lo=0.0, hard_hi=5.0)
        self._row(f, "undulation", self.k_mzn, TIPS["m_z_noise"])
        self.k_mzns = Knob(0.1, 2.0, p["m_z_noise_scale"], decimals=2)
        self._row(f, "undulation size", self.k_mzns, TIPS["m_z_noise_scale"])
        self.k_mzb = Knob(0.0, 10.0, p["m_z_blend"], decimals=1)
        self._row(f, "smooth the relief", self.k_mzb, TIPS["m_z_blend"])
        row = QHBoxLayout()
        b = QPushButton("Height PNG…")
        b.setToolTip(TIPS["m_z_image"])
        b.clicked.connect(self.pick_height)
        row.addWidget(b)
        b = QPushButton("Clear")
        b.clicked.connect(self.clear_height)
        row.addWidget(b)
        f.addRow(row)
        self.lbl_height = QLabel("no height image")
        quiet(self.lbl_height)
        self.lbl_height.setWordWrap(True)
        self.lbl_height.setMinimumWidth(1)
        f.addRow(self.lbl_height)
        self.k_mzi = Knob(0.0, 0.5, p["m_z_image_amount"], decimals=3,
                          hard_lo=-5.0, hard_hi=5.0)
        self._row(f, "height amount", self.k_mzi, TIPS["m_z_image"])
        c3.addWidget(g)

        # Only the tubes change, so nothing here grows anything; see
        # netgrow_separate.py. Replaced request 21's "Where vessels cross"
        # on 25 September 2026, at Joe's word.
        g = QGroupBox("Separate arteries and veins")
        f = form_layout(g)
        self.cb_sep = QComboBox()
        self.cb_sep.addItems(list(SEPARATE))
        self.cb_sep.setCurrentText(str(p.get("m_sep", "Off")))
        self._row(f, "separate", self.cb_sep, TIPS["m_sep"])
        self.cb_sep_out = QComboBox()
        self.cb_sep_out.addItems(list(SEP_OUTSIDE))
        self.cb_sep_out.setCurrentText(str(p.get("m_sep_outside", "Arteries")))
        self._row(f, "outside", self.cb_sep_out, TIPS["m_sep_outside"])
        self.k_sep_gap = Knob(0.0, 100.0, sep_gap_mm(p),
                              decimals=1, hard_lo=0.0, hard_hi=2000.0)
        self._row(f, "gap (mm)", self.k_sep_gap, TIPS["m_sep_gap_mm"])
        self.k_sep_ease = Knob(0.0, 1.0, float(p.get("m_sep_ease", 0.3)),
                               decimals=2, hard_lo=0.0, hard_hi=1.0)
        self._row(f, "ease", self.k_sep_ease, TIPS["m_sep_ease"])
        self.lbl_sep = QLabel("")
        quiet(self.lbl_sep)
        self.lbl_sep.setWordWrap(True)
        self.lbl_sep.setMinimumWidth(1)
        f.addRow(self.lbl_sep)
        self.cb_sep.currentTextChanged.connect(self._sep_changed)
        self.cb_sep_out.currentTextChanged.connect(self._sep_changed)
        self.k_sep_gap.changed.connect(self._sep_changed)
        self.k_sep_ease.changed.connect(self._sep_changed)
        self._sync_sep()
        c3.addWidget(g)

        g = QGroupBox("Texture")
        f = form_layout(g)
        self.chk_uv_tree = QCheckBox("save flow tree UV")
        self.chk_uv_tree.setChecked(bool(p["m_uv_tree"]))
        self.chk_uv_tree.setToolTip(TIPS["m_uv_tree"])
        f.addRow(self.chk_uv_tree)
        self.cb_tree_order = QComboBox()
        self.cb_tree_order.addItems(list(TREE_ORDER))
        self.cb_tree_order.setCurrentText(p["m_tree_order"])
        self._row(f, "tree layout", self.cb_tree_order, TIPS["m_tree_order"])
        self.chk_steady = QCheckBox("write the \"steady\" mask")
        self.chk_steady.setChecked(bool(p["m_steady"]))
        self.chk_steady.setToolTip(TIPS["m_steady"])
        f.addRow(self.chk_steady)
        self.chk_grown = QCheckBox("write the \"grown\" map (for growth)")
        self.chk_grown.setChecked(bool(p["m_grown"]))
        self.chk_grown.setToolTip(TIPS["m_grown"])
        f.addRow(self.chk_grown)
        # Request 48. A second pair rather than a change to the first,
        # at Joe's word: he wants to keep nearest-trunk depth available.
        self.chk_tree_maps = QCheckBox(
            "write \"tree_depth\" and \"tree_grown\"")
        self.chk_tree_maps.setChecked(bool(p.get("m_tree_maps", False)))
        self.chk_tree_maps.setToolTip(TIPS["m_tree_maps"])
        f.addRow(self.chk_tree_maps)
        self.chk_side_fade = QCheckBox("write the \"side_fade\" map")
        self.chk_side_fade.setChecked(bool(p["m_side_fade"]))
        self.chk_side_fade.setToolTip(TIPS["m_side_fade"])
        f.addRow(self.chk_side_fade)
        self.cb_vmode = QComboBox()
        self.cb_vmode.addItems(list(V_MODE))
        self.cb_vmode.setCurrentText(p["m_v_mode"])
        self._row(f, "flow direction", self.cb_vmode, TIPS["m_v_mode"])
        self.cb_tree_alt = QComboBox()
        self.cb_tree_alt.addItems(["None"] + [k for k in V_MODE
                                              if k != "Automatic"])
        self.cb_tree_alt.setCurrentText(p["m_tree_alt"])
        self._row(f, "save 2nd flow tree UV", self.cb_tree_alt,
                  TIPS["m_tree_alt"])
        c3.addWidget(g)

        g = QGroupBox("Output")
        f = form_layout(g)
        self.chk_canvas = QCheckBox("write the artboard layer")
        self.chk_canvas.setChecked(bool(p["m_canvas"]))
        self.chk_canvas.setToolTip(TIPS["m_canvas"])
        f.addRow(self.chk_canvas)
        self.cb_sketch = QComboBox()
        self.cb_sketch.addItems(list(SKETCH))
        self.cb_sketch.setCurrentText(p["m_sketch"])
        self._row(f, "sketch colour", self.cb_sketch, TIPS["m_sketch"])
        self.ed_surface = QLineEdit(str(p["m_surface"]))
        self.ed_surface.setPlaceholderText("empty: artery, vein, capillary")
        self.ed_surface.setToolTip(TIPS["m_surface"])
        self.ed_surface.setMinimumWidth(1)
        self._row(f, "one surface, called", self.ed_surface,
                  TIPS["m_surface"])
        self.cb_format = QComboBox()
        self.cb_format.addItems(["Both", "LWO for LightWave", "OBJ",
                                 "USD for everything else", "All three"])
        self.cb_format.setCurrentText(p["m_format"])
        self._row(f, "file format", self.cb_format, TIPS["m_format"])
        c3.addWidget(g)
        c3.addStretch(1)

        # the estimate is exact except that it spaces rings along the FLAT
        # network, so it is debounced rather than instant: on a big final
        # it is a fifth of a second of real work.
        self.mesh_timer = QTimer(self)
        self.mesh_timer.setSingleShot(True)
        self.mesh_timer.setInterval(300)
        self.mesh_timer.timeout.connect(self._update_mesh_estimate)
        for w in (self.k_msize, self.k_mtrunk, self.k_mtip, self.k_mtaper,
                  self.k_mring):
            w.changed.connect(self._queue_mesh_estimate)
        self.k_msize.changed.connect(self._report_mm)
        for w in (self.sp_sides_trunk, self.sp_sides_tip):
            w.valueChanged.connect(self._queue_mesh_estimate)
        self.cb_cap.currentTextChanged.connect(self._queue_mesh_estimate)
        self.chk_canvas.toggled.connect(self._queue_mesh_estimate)

        panel2 = self._build_second_tab(p)
        panel_a = self._build_anim_tab(p)

        for w in (panel, panel_g, panel_w, panel_l, panel3, panel2, panel_a):
            self._allow_narrow(w)

        # Version 8: the tabs are SECTIONS that open and close, in a panel
        # on the right, and since step 2 there are eight of them, built by
        # moving app 7's rows: see _regroup.
        self.tabs = SectionTabs()
        pages = self._regroup(panel, panel_g, panel_w, panel_l, panel3,
                              panel_a, panel2)
        # The index of every section is taken from addTab and kept by
        # NAME. Nothing may write a number for one: a section added in the
        # middle points a literal index silently at its neighbour. The old
        # tab names stay as names for the sections that took their place,
        # so tab_width and tab_look are both Draw now.
        titles = {"shape": "Shape", "grow": "Grow", "branches": "Branches",
                  "capillaries": "Capillaries", "draw": "Draw",
                  "3d": "3D export", "animation": "Animation",
                  "interstitial": "Interstitial network"}
        at = {k: self.tabs.addTab(pages[k].w, t, key=k)
              for k, t in titles.items()}
        self.tab_shape, self.tab_growth = at["shape"], at["grow"]
        self.tab_branches, self.tab_caps = at["branches"], at["capillaries"]
        self.tab_draw = self.tab_width = self.tab_look = at["draw"]
        self.tab_3d, self.tab_anim = at["3d"], at["animation"]
        self.tab_second = at["interstitial"]
        self.pages = pages
        self.scroll = self.tabs.widget(self.tab_shape)
        self.scroll_growth = self.tabs.widget(self.tab_caps)
        self.scroll_second = self.tabs.widget(self.tab_second)
        self.section_intro = {}
        for k, text in (
                ("shape", "The outline, what kind of network, where its "
                 "tips go, and the trunks. Presets are on the File menu."),
                ("grow", "How many tips, and how fine the paths between "
                 "them are. Touching any of it re-grows."),
                ("branches", "How the tree branches and tapers, and its "
                 "trunk. Touching any of it re-grows."),
                ("capillaries", "Where an artery and a vein meet. For "
                 "Artery and vein only."),
                ("draw", "Line widths, colours, padding, and the layers "
                 "under the network. Nothing here re-grows; it redraws "
                 "the network on screen."),
                ("3d", "Turning the network on screen into tubes for "
                 "LightWave. Nothing here re-grows."),
                ("animation", "Growth or the solver's passes, to watch or "
                 "export."),
                ("interstitial", "A second network, grown in the spaces "
                 "the first one leaves (the idea was collagen holding the "
                 "capillaries in place). It has its own copy of every "
                 "control the first network has, under the same names; "
                 "they grow only this network again.")):
            self.tabs.setTabToolTip(at[k], text)
            self.section_intro[k] = text
        for k in titles:
            self.tabs.sections[k].give_help(
                lambda k=k: self._section_help(k))
        self.tabs.currentChanged.connect(self._queue_mesh_estimate)
        # Which sections are open is remembered, the one used last first,
        # and so is which More lines are open. The first time, Grow and
        # Shape, where a network starts. Keys from step 1 are read as the
        # section that took that tab's place.
        step1 = {"growth": "grow", "network_width": "draw", "look": "draw",
                 "second": "interstitial"}
        opened = []
        for k in self.settings.get("open_sections", []):
            k = step1.get(k, k) if isinstance(k, str) else None
            if k in titles and k not in opened:
                opened.append(k)
        self.tabs.restore(opened or ["grow", "shape"])
        self.tabs.changed.connect(self._save_sections)
        more = set(self.settings.get("more_open", []))
        for k, pg in pages.items():
            if pg.more is not None:
                pg.more.set_open(k in more)
                pg.more.toggled.connect(
                    lambda _on, k=k: self._more_toggled(k))

        # Step 4: the eight buttons under the sections are gone. Render
        # Final and Export stay in view ABOVE the sections, with the preset
        # in hand. The exports are actions, so the Export button's menu and
        # the File menu share them, one text and one enabled state each.
        # Preview and Export animation went to the Animation section
        # (_anim_buttons), Fit view to the View menu, "number the exports"
        # to the File menu.
        self._make_export_actions()
        top = QWidget()
        tv = QVBoxLayout(top)
        tv.setContentsMargins(4, 0, 4, 4)
        tv.setSpacing(2)
        r1 = QHBoxLayout()
        self.btn_final = QPushButton("Render Final")
        self.btn_final.clicked.connect(lambda: self.solve(final=True))
        r1.addWidget(self.btn_final, 2)
        self.btn_export = QPushButton("Export")
        self.btn_export.setMenu(self.menu_export)
        self.btn_export.setToolTip(
            "PNG, SVG, PSD, 3D and the animation, the same five as on the "
            "File menu.")
        r1.addWidget(self.btn_export, 1)
        tv.addLayout(r1)
        self.lbl_preset = QLabel()
        quiet(self.lbl_preset)
        self.lbl_preset.setMinimumWidth(1)
        tv.addWidget(self.lbl_preset)

        # Version 8: the controls on the RIGHT, a fixed 440 px, as in
        # Blur Sharpen, with Render Final and Export above the sections.
        controls = QWidget()
        cv = QVBoxLayout(controls)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.addWidget(top)
        cv.addWidget(self.tabs, 1)
        controls.setFixedWidth(PANEL_W)
        self.controls = controls

        self.fig = Figure(figsize=(7, 9))
        self.ax = self.fig.add_subplot(111)
        self.ax.set_axis_off()
        self.canvas = FigureCanvasQTAgg(self.fig)
        self.canvas.mpl_connect("button_press_event", self.on_press)
        self.canvas.mpl_connect("button_release_event", self.on_release)
        self.canvas.mpl_connect("motion_notify_event", self.on_motion)
        self.canvas.mpl_connect("scroll_event", self.on_scroll)

        picture = QWidget()
        rl = QVBoxLayout(picture)
        rl.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        bar.setContentsMargins(8, 6, 6, 2)
        self._view_bar(bar)
        rl.addLayout(bar)
        rl.addWidget(self.canvas, 1)
        self._watch_zoom()

        # The picture on the left takes whatever the panel leaves. App 7
        # had a splitter here; the panel is a fixed width now, so there
        # is nothing to drag and split_sizes is no longer read.
        central = QWidget()
        row = QHBoxLayout(central)
        row.setContentsMargins(6, 6, 6, 2)
        row.addWidget(picture, 1)
        row.addWidget(controls)
        self.setCentralWidget(central)
        self._label_png_button()
        self._make_menus()
        self._show_preset()
        self.status("ready")

    def _make_export_actions(self):
        """The five exports as actions, made once and shared by the Export
        button's menu and the File menu (step 4)."""
        def act(text, fn, tip, keys=None):
            a = QAction(text, self)
            a.setToolTip(tip)
            if keys:
                a.setShortcut(QKeySequence(keys))
            a.triggered.connect(lambda _on=False: fn())
            return a
        self.act_png = act(
            "Export PNG…", self.export_png,
            "Opens a dialog where you choose the pixel width, up to 20,000. "
            "Height, dpi and print size are worked out for you.", "Ctrl+E")
        self.act_svg = act(
            "Export SVG…", self.export_svg,
            "Vector paths for Illustrator, in LAYERS: the drawing, the "
            "routing grid, the network and the second network each as a "
            "named group, which Illustrator opens as a layer. A layer that "
            "is off on screen arrives hidden rather than missing.\n\n"
            "Gets unwieldy past about 20,000 tips; prefer PNG up there.")
        self.act_psd = act(
            "Export PSD…", self.export_psd,
            "A layered Photoshop file: the same layers the SVG gets, each "
            "one rendered at the pixel width you choose.\n\n"
            "Every layer is a full-size image and they are all in memory "
            "at once, so a wide export is a big file; it says how big "
            "before it starts. Flat shapes only.")
        self.act_3d = act(
            "Export 3D…", self.export_3d,
            "Writes the network on screen as real tube polygons, using the "
            "settings in 3D export. It exports what you can see: no "
            "re-solve, so the object and the picture are the same network.")
        self.act_anim = act("Export Animation…", self.export_anim,
                            self.ANIM_TIP)
        m = self.menu_export = QMenu(self)
        m.setToolTipsVisible(True)
        for a in (self.act_png, self.act_svg, self.act_psd, self.act_3d):
            m.addAction(a)
        m.addSeparator()
        m.addAction(self.act_anim)

    ANIM_TIP = (
        "Two animations, chosen at the top of the Animation section.\n\n"
        "Growth grows the network from the root: branches creep outward and "
        "every vessel thickens as the territory beyond it fills, so the "
        "trunk reaches full weight last.\n\n"
        "Solver passes shows the 24 reinforcement passes instead, in which "
        "every terminal starts with its own route home and they gather "
        "into a tree. That one also works for an artery and a vein.")

    def _anim_buttons(self):
        """Preview and Export animation, at the foot of the Animation
        section's first rows (step 4; they were under the sections)."""
        holder = QWidget()
        r = QHBoxLayout(holder)
        r.setContentsMargins(0, 4, 0, 0)
        # Feature request 38: the same animation, the same settings, shown
        # instead of written.
        self.btn_anim_view = QPushButton("Preview animation…")
        self.btn_anim_view.setMinimumWidth(1)
        self.btn_anim_view.setToolTip(
            "Plays the animation in a window instead of writing it, so "
            "you can judge the Animation section without exporting a file "
            "and opening it in something else.\n\n"
            "The frames are made small and shown as they are drawn, then "
            "played in a loop with a slider to scrub. Re-render in that "
            "window makes it again from the controls as they are then, "
            "which is the quick way to compare two settings.\n\n"
            "It takes the frame count and the speed from Frames and file, "
            "and both can be changed in the window. A growth preview comes "
            "back about four times faster than the same animation exported "
            "at 1600 px, because the frames are small. Solver passes are "
            "only a little faster: their cost is the number of paths "
            "drawn, not the size of the picture.")
        # Through a lambda: `guarded` gives a signal's argument to the
        # first optional parameter, and clicked carries a bool, which
        # would arrive as the frame count.
        self.btn_anim_view.clicked.connect(lambda: self.preview_anim())
        r.addWidget(self.btn_anim_view)
        self.btn_anim = QPushButton("Export animation…")
        self.btn_anim.setMinimumWidth(1)
        self.btn_anim.setToolTip(self.ANIM_TIP)
        self.btn_anim.clicked.connect(lambda: self.export_anim())
        r.addWidget(self.btn_anim)
        return holder

    def _make_menus(self):
        """File, Edit, View and Help (step 4), laid out as Blur Sharpen's
        are, with its shortcuts where the two apps do the same thing. In
        the key names Ctrl is the Mac's Cmd. Undo and Redo come in step 5,
        Appearance in step 8, the "?" texts in step 6."""
        def act(menu, text, fn, keys=None, check=False,
                role=QAction.MenuRole.NoRole, tip=""):
            a = QAction(text, self)
            a.setMenuRole(role)    # else macOS may move it to the app menu
            a.setCheckable(check)
            if keys:
                a.setShortcuts([QKeySequence(k) for k in
                                (keys if isinstance(keys, list) else [keys])])
            if tip:
                a.setToolTip(tip)
            if fn:
                a.triggered.connect(lambda _on=False: fn())
            menu.addAction(a)
            return a
        bar = self.menuBar()

        m = self.menu_file = bar.addMenu("File")
        m.setToolTipsVisible(True)
        act(m, "Load Shape…", self.pick_shape, "Ctrl+O",
            tip="The outline or mesh the network grows in: SVG, PNG, OBJ "
                "or LWO. The same as Load shape in the Shape section.")
        self.act_load_preset.setShortcut(QKeySequence("Ctrl+Shift+O"))
        m.addAction(self.act_load_preset)
        self.act_save_preset.setShortcut(QKeySequence("Ctrl+S"))
        m.addAction(self.act_save_preset)
        m.addAction(self.chk_auto_preset)
        m.addSeparator()
        for a in (self.act_png, self.act_svg, self.act_psd, self.act_3d,
                  self.act_anim):
            m.addAction(a)
        self.chk_version = act(
            m, "Number the Exports", None, check=True,
            tip="Offer box_001, then box_002, and so on, instead of the same "
                "name every time.\n\n"
                "The number is read off the folder you are exporting into, "
                "not counted here, so it carries on from the highest file "
                "already there and never offers to overwrite one. Each kind "
                "of export counts its own files, so box_003.png and "
                "box_003.lwo are the same network.")
        self.chk_version.setChecked(
            bool(self.settings.get("export_version", False)))
        self.chk_version.toggled.connect(self._version_toggled)
        m.addSeparator()
        act(m, "Quit Branching Networks", self.close, "Ctrl+Q",
            role=QAction.MenuRole.QuitRole)

        # macOS adds Writing Tools, AutoFill, Dictation and Emoji to a menu
        # called exactly "Edit"; the invisible character keeps them out,
        # as in Blur Sharpen.
        m = self.menu_edit = bar.addMenu("Edit\u200b")
        self.undo_act = act(m, "Undo", self.undo, "Ctrl+Z")
        self.redo_act = act(m, "Redo", self.redo, "Ctrl+Shift+Z")
        m.addSeparator()
        act(m, "Copy Image", self.copy_image, "Ctrl+Shift+C",
            tip="The picture as it is on screen, on the clipboard. Cmd C "
                "stays with the text in a box.")

        m = self.menu_view = bar.addMenu("View")
        m.setToolTipsVisible(True)
        act(m, "Zoom In", lambda: self.zoom_step(1.25), ["Ctrl++", "Ctrl+="])
        act(m, "Zoom Out", lambda: self.zoom_step(1 / 1.25), "Ctrl+-")
        act(m, "Fit in Window", self.fit_view, "Ctrl+0",
            tip="Show the whole page again after zooming. For a flat shape "
                "that is the artboard it was drawn on, which is also what "
                "an export gives you.")
        m.addSeparator()
        self.menu_prev = m.addMenu("3D Preview")
        self.menu_prev.setToolTipsVisible(True)
        group = QActionGroup(self)
        self.prev_acts = []
        for i, text in enumerate(("Wireframe", "Wireframe, Then Shaded")):
            a = act(self.menu_prev, text,
                    lambda i=i: self.cb_prev.setCurrentIndex(i), check=True,
                    tip=self.cb_prev.toolTip())
            group.addAction(a)
            self.prev_acts.append(a)
        m.addSeparator()
        # Every section, ticked when open; a hidden one is listed greyed,
        # so nothing is out of sight entirely (Joe's rule, 18 December).
        self.section_acts = {
            k: act(m, self.tabs.tabText(i),
                   lambda k=k: self.tabs.toggle(k), check=True)
            for i, k in enumerate(self.tabs._keys)}
        m.addSeparator()
        looks = self.menu_look = m.addMenu("Appearance")
        group = QActionGroup(self)
        self.look_acts = {}
        for look, (title, _scheme) in LOOKS.items():
            self.look_acts[look] = a = act(
                looks, title, lambda look=look: self.set_look(look),
                check=True)
            group.addAction(a)
        self.set_look(self.settings.get("look", "mac"))
        m.addSeparator()
        act(m, "Info", self.show_info, "Ctrl+I",
            tip="The whole status line, and the ones before it.")
        m.aboutToShow.connect(self._sync_view_menu)
        self._sync_view_menu()
        self.menu_edit.aboutToShow.connect(self._record_state)
        self._update_undo_menu()

        m = self.menu_help = bar.addMenu("Help")
        act(m, "Control Atlas", self.open_atlas,
            tip="Every control in pictures, one page per section, in your "
                "browser.")

    def _sync_view_menu(self):
        """The View menu's ticks and greys, as things are now."""
        for k, a in self.section_acts.items():
            s = self.tabs.sections[k]
            a.setEnabled(not s.isHidden())
            a.setChecked(s.is_open and not s.isHidden())
            a.setToolTip(self.SECTION_WHY.get(k, "") if s.isHidden()
                         else self.section_intro.get(k, ""))
        self.menu_prev.setEnabled(bool(self.is3d))
        for i, a in enumerate(self.prev_acts):
            a.setChecked(self.cb_prev.currentIndex() == i)

    # Why a whole section is hidden, for its greyed line in the View menu
    SECTION_WHY = {
        "capillaries": "Shown for Artery and vein only (Network, in the "
                       "Shape section).",
        "animation": "Shown for flat shapes only: both animations draw in "
                     "the plane."}

    def _widget_name(self, w):
        """The name the panel shows for a widget: a box's title, its form
        row's label, or a button's own text, without the unit after the
        comma ("Trunk width", not "Trunk width, pt")."""
        name = self._panel_name(w)
        return name.split(",")[0] if name else name

    def _panel_name(self, w):
        if w is getattr(self, "cb_grow", None):
            return "Grow inside the mesh or on its skin"   # its row says Grow
        if isinstance(w, QGroupBox):
            return w.title()
        if isinstance(w, QCheckBox) and w.text():
            return w.text()
        L, r = form_row(w)
        it = (L.itemAt(r, QFormLayout.ItemRole.LabelRole)
              if L is not None else None)
        if (it is not None and isinstance(it.widget(), QLabel)
                and it.widget().text()):
            return it.widget().text()
        if isinstance(w, QAbstractButton) and w.text():
            return w.text()
        return None

    def atlas_page(self, key):
        """The section's page of the control atlas."""
        title = self.tabs.tabText(self.tabs._keys.index(key))
        return (DOCS_DIR / "slider_atlas"
                / f"section_{title.lower().replace(' ', '_')}.html")

    def _section_help(self, key):
        """What a section's "?" says (step 6): what the section is for,
        what in it is hidden now and why, and its atlas page."""
        title = self.tabs.tabText(self.tabs._keys.index(key))
        out = [f"<p><b>{html.escape(title)}.</b> "
               f"{html.escape(self.section_intro.get(key, ''))}</p>"]
        page = self.pages[key].w
        hidden, seen = [], set()
        for w, why in getattr(self, "_hidden_now", []):
            name = self._widget_name(w)
            if name and name not in seen and page.isAncestorOf(w):
                seen.add(name)
                hidden.append(f"{html.escape(name)} ({html.escape(why)})")
        if hidden:
            out.append("<p>Hidden now, because they don't apply to what "
                       "you are making: " + "; ".join(hidden) + ".</p>")
        out.append("<p>A greyed control says why in its tooltip.</p>")
        p = self.atlas_page(key)
        if p.exists():
            out.append(f'<p><a style="color:{link_blue()}" href="'
                       f'{QUrl.fromLocalFile(str(p)).toString()}">Pictures '
                       "of every control in this section</a>, in your "
                       "browser.</p>")
        return "".join(out)

    def set_look(self, look):
        """Light, dark, or whichever the Mac is set to (step 8). Kept in
        the settings, not in a preset. The picture itself stays as it
        will be exported, dark lines on white."""
        look = look if look in LOOKS else "mac"
        self.look_acts[look].setChecked(True)
        if self.settings.get("look") != look:
            self.settings["look"] = look
            save_settings(self.settings)
        QApplication.styleHints().setColorScheme(LOOKS[look][1])

    def changeEvent(self, e):
        """Light to dark or back: the few colours written into text."""
        if e.type() in (QEvent.Type.PaletteChange,
                        QEvent.Type.ApplicationPaletteChange):
            QTimer.singleShot(0, self._look_changed)
        super().changeEvent(e)

    @guarded
    def _look_changed(self):
        if self.domain is not None and self.is3d:
            self._show_root()      # its "Check:" lines are in warn_red

    def zoom_step(self, factor):
        """View > Zoom In and Zoom Out: about the middle of the view."""
        if self.domain is None:
            return
        x0, x1 = self.ax.get_xlim()
        y0, y1 = self.ax.get_ylim()
        self.zoom_about(0.5 * (x0 + x1), 0.5 * (y0 + y1), factor)

    @guarded
    def copy_image(self):
        """Edit > Copy Image: the picture as it is on screen."""
        pm = self.canvas.grab()
        QApplication.clipboard().setPixmap(pm)
        self.status(f"copied the picture, {pm.width()} x {pm.height()} "
                    f"pixels")

    def open_atlas(self):
        """Help > Control Atlas, in the browser."""
        page = DOCS_DIR / "slider_atlas" / "index.html"
        if not page.exists():
            # Joe's project builds it (slider_atlas.py); a copy of the app
            # may come without it (request 50)
            self.status(f"the control atlas is not built: {page}"
                        if USER_DIR is None else
                        "the control atlas, pictures of every control, is "
                        "not included in this copy of the app")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(page)))

    def show_info(self):
        """View > Info: the whole status line, and the ones before it."""
        if self.info_win is None:
            self.info_win = InfoWindow(self)
        self.info_win.show_lines(self._lines)
        self.info_win.show()
        self.info_win.raise_()
        self.info_win.activateWindow()

    # The preset in hand, named above the sections (step 4). What the
    # controls said when it was loaded or saved is kept, so the name can
    # say when they have moved since; both are in the settings, so a
    # restart still knows.
    def _set_preset(self, path, params):
        self.settings["preset_in_hand"] = {
            "path": str(path), "params": json.loads(
                json.dumps(params, default=str))}
        save_settings(self.settings)
        self._show_preset(params)

    def _show_preset(self, params=None):
        if not hasattr(self, "lbl_preset"):
            return
        got = self.settings.get("preset_in_hand")
        if not isinstance(got, dict) or "path" not in got:
            self.lbl_preset.setText("No preset loaded")
            self.lbl_preset.setToolTip(
                "Load Preset or Save Preset, on the File menu, names one "
                "here.")
            return
        name = Path(got["path"]).name.removesuffix(".json").removesuffix(
            ".netgrow")
        same = params is None or (
            json.dumps(params, sort_keys=True, default=str)
            == json.dumps(got.get("params"), sort_keys=True, default=str))
        self.lbl_preset.setText(f"Preset {name}" + ("" if same else
                                                     ", changed"))
        self.lbl_preset.setToolTip(
            got["path"] + ("" if same else
                           "\n\nChanged: a control has moved since it was "
                           "loaded or saved. Save Preset keeps the change."))

    # ---------------- Undo and Redo (step 5) ----------------
    #
    # A STATE is every control a preset holds (`collect`) and, on a flat
    # shape, the four trunk handles for the shape in hand. A change is
    # recorded once things have been still for UNDO_QUIET_MS, so a slider
    # drag is one step; Undo first records a change still inside that
    # moment, so nothing is lost by being quick. Putting a state back sets
    # each changed control as Joe would, signals on, so its own handler
    # decides between a re-grow and a redraw: undoing a line width after a
    # Final keeps the Final. More than three controls at once (a preset)
    # go back the way a preset loads, and grow a draft.

    def _undo_begin(self):
        self._undo_now = self._undo_state()
        self._undo_ready = True
        self._update_undo_menu()

    def _note_change(self):
        if self._undo_ready and not (self._recording or self._undoing):
            self.undo_timer.start()

    def _undo_state(self):
        self._recording = True
        try:
            params = self.collect()
        finally:
            self._recording = False
        shape = self.shape_path
        trunks = ({k: self.settings.get(k, {}).get(shape) for k in TRUNK_KEYS}
                  if shape and not self.is3d else {})
        return {"params": json.loads(json.dumps(params, default=str)),
                "shape": shape, "trunks": json.loads(json.dumps(trunks))}

    @staticmethod
    def _same(a, b, key=None):
        if key is not None:
            a, b = a.get(key), b.get(key)
        return (json.dumps(a, sort_keys=True, default=str)
                == json.dumps(b, sort_keys=True, default=str))

    def _undo_diff(self, a, b):
        """What differs between two states: control keys, the colours,
        and whether the trunks moved (on the same shape)."""
        table = {k for k, _w, _kind, _c in self._control_table()}
        pa, pb = a["params"], b["params"]
        keys = [k for k in pa.keys() | pb.keys() if k in table
                and not self._same(pa, pb, k)]
        colours = [k for k in ("cap_colours", "second_cap_colours")
                   if not self._same(pa, pb, k)]
        trunks = (a.get("shape") == b.get("shape")
                  and not self._same(a, b, "trunks"))
        return sorted(keys), colours, trunks

    def _control_name(self, key):
        """A control's name as the panel shows it, for the Edit menu."""
        w = {k: w for k, w, _kind, _c in self._control_table()}.get(key)
        name = None
        if w is self.cb_prev:
            name = "3D preview"
        elif w is not None:
            name = self._widget_name(w)
        name = name or key
        return (f"{name} ({self.second_label()})"
                if key.startswith("second_") else name)

    def _change_name(self, a, b):
        keys, colours, trunks = self._undo_diff(a, b)
        parts = [self._control_name(k) for k in keys]
        parts += ["Colours"] * bool(colours) + ["Trunks"] * bool(trunks)
        if not parts:
            return "Change"
        if len(parts) > 2:
            return f"{len(parts)} Controls"
        return " and ".join(parts)

    @guarded
    def _record_state(self):
        """Take the state as it is now; if it changed, the old one goes on
        the Undo list and the Redo list is emptied."""
        self.undo_timer.stop()
        if not self._undo_ready or self._undoing:
            return
        s = self._undo_state()
        name, self._undo_name = self._undo_name, ""
        if self._undo_now is None:
            self._undo_now = s
        elif s.get("shape") != self._undo_now.get("shape"):
            # a shape loaded: Undo goes back as far as that and no further,
            # since a step from another shape has trunks that are not here
            self._undo_now = s
            self._undo.clear()
            self._redo.clear()
        elif not self._same(s, self._undo_now):
            self._undo.append({"name": name or self._change_name(
                self._undo_now, s), "state": self._undo_now})
            del self._undo[:-UNDO_KEEP]
            self._redo.clear()
            self._undo_now = s
        self._update_undo_menu()

    def _update_undo_menu(self):
        if not hasattr(self, "undo_act"):
            return
        for a, word, todo in ((self.undo_act, "Undo", self._undo),
                              (self.redo_act, "Redo", self._redo)):
            a.setText(f"{word} {todo[-1]['name']}" if todo else word)
            a.setEnabled(bool(todo))

    @staticmethod
    def _typing_in(w):
        """A number box or text field holding something typed and not yet
        entered: there, Undo takes back the typing only, as in Blur
        Sharpen."""
        if isinstance(w, QLineEdit) and isinstance(w.parentWidget(),
                                                   QAbstractSpinBox):
            w = w.parentWidget()
        if isinstance(w, (QSpinBox, QDoubleSpinBox)):
            return w.cleanText() != w.textFromValue(w.value())
        return isinstance(w, QLineEdit) and w.isModified()

    @guarded
    def undo(self):
        box = QApplication.focusWidget()
        if self._typing_in(box):
            (box if isinstance(box, QLineEdit)
             else box.findChild(QLineEdit)).undo()
            return
        self._record_state()
        self._travel(self._undo, self._redo, "undid")

    @guarded
    def redo(self):
        self._record_state()
        self._travel(self._redo, self._undo, "redid")

    def _travel(self, source, other, word):
        if not source:
            self.status(f"nothing to {word[:-2]}o")
            return
        e = source.pop()
        other.append({"name": e["name"], "state": self._undo_now})
        notes = self._put_state(e["state"])
        self._undo_now = self._undo_state()
        self._update_undo_menu()
        msg = f"{word} {e['name']}" + ("" if not notes else
                                       "  ·  " + "; ".join(notes[:3]))
        # a solve is on its way and would print over this within a second,
        # so it goes on the end of the line that solve settles on as well
        if (self.worker is not None or self._pending is not None
                or self.debounce.isActive() or self.debounce2.isActive()):
            self._load_note = (f"{self._load_note}  ·  {msg}"
                               if self._load_note else msg)
        self.status(msg)

    def _put_state(self, s):
        """Put a remembered state back. Returns notes on anything that
        could not be."""
        keys, colours, trunks = self._undo_diff(self._undo_now, s)
        table = {k: (w, kind) for k, w, kind, _c in self._control_table()}
        notes = []
        self._undoing = True
        try:
            if len(keys) <= 3:
                for k in keys:
                    w, kind = table[k]
                    v = s["params"].get(k)
                    if v is None:
                        continue
                    if kind == "knob":
                        w.set_value(float(v))
                        w.changed.emit()
                    elif kind == "spin":
                        w.setValue(int(v))
                    elif kind == "check":
                        w.setChecked(bool(v))
                    elif kind == "text":
                        w.setText(str(v))
                    else:
                        w.setCurrentText(str(v))
                        if w.currentText() != str(v):
                            notes.append(f"{self._control_name(k)} has no "
                                         f"{v!r} now")
            else:
                notes += self.apply_params(s["params"])
                self.solve(final=False)
            if colours:
                for k, mine in (("cap_colours", self.colours),
                                ("second_cap_colours", self.colours2)):
                    if k in colours and isinstance(s["params"].get(k), dict):
                        mine.clear()
                        mine.update(s["params"][k])
                self._paint_colour_buttons()
                self.redraw_only()
            if trunks:
                self._put_trunks(s["trunks"])
        finally:
            self._undoing = False
        return notes

    def _put_trunks(self, trunks):
        """The four trunk handles as they were, on the shape in hand."""
        if self.is3d or self.domain is None or not self.shape_path:
            return
        for k in TRUNK_KEYS:
            if trunks.get(k):
                self.settings.setdefault(k, {})[self.shape_path] = list(
                    trunks[k])
        _, W = self.area_W()
        for w, k in ((self.wA, "roots"), (self.wV, "roots_v")):
            r = trunks.get(k)
            if r:
                w.place((r[0], r[1]), (r[2], r[3]), float(r[4]) * W)
        self._place_second_handles()
        save_settings(self.settings)
        self._show_root()
        self.redraw_only()
        self.solve(final=False)

    def _more_toggled(self, key):
        """A More line opened or closed by hand: remember it, and make
        room the way opening a section does."""
        self.settings["more_open"] = [k for k, pg in self.pages.items()
                                      if pg.more is not None
                                      and pg.more.is_open]
        save_settings(self.settings)
        self.tabs.used(key)
        self.tabs.fit_soon()

    def _regroup(self, panel, panel_g, panel_w, panel_l, panel3, panel_a,
                 panel2):
        """Version 8, step 2: app 7's seven panels, built as they always
        were, MOVED row by row into the eight sections of the proposal.

        Every control keeps its own signals because it is the same widget.
        Three containers are switched on and off by the code and stay
        containers: grow in rounds and the second network's on switch are
        whole boxes, and `grp_cap`, which greys the capillary controls for
        a single trunk, becomes the whole Capillaries page. The second
        network's greying list, `grp2_boxes`, becomes its section's rows
        and its More. App 7's panels are kept, empty, and anything left in
        them by mistake is listed in `_left_behind` for the smoke test."""
        roots = [panel, panel_g, panel_w, panel_l, panel3, panel_a, panel2]
        W, WS = self.W["main"], self.W["second"]

        def row(w):
            return take_row(roots, w)

        def item(x):
            return take_item(roots, x)

        def box(w):
            while w is not None and not isinstance(w, QGroupBox):
                w = w.parentWidget()
            return w

        def holder(w):
            return _holder(roots, w)[0]

        def find(root, kind, text):
            hits = [x for x in root.findChildren(kind) if x.text() == text]
            assert len(hits) == 1, (text, len(hits))
            return hits[0]

        # The boxes the leftovers stay in, found BEFORE any row leaves.
        b_shape = box(self.lbl_shape)
        b_density, b_variation = box(self.k_cost), box(W["noise_seed"])
        b_structure, b_trunk = box(W["join_ratio"]), box(W["stem_wiggle"])
        b_meander = box(W["meander"])
        b_size, b_poly = box(self.k_msize), box(self.k_mring)
        b_relief, b_sep = box(self.k_mzd), box(self.cb_sep)
        self.box_relief, self.box_sep = b_relief, b_sep
        b_tex, b_out = box(self.cb_vmode), box(self.ed_surface)
        b_agrow, b_crowd = box(self.k_ease), box(self.cb_when)
        b_solver, b_frames = box(self.cb_clock), box(self.cb_kind_out)
        second = [x for x in panel2.findChildren(QGroupBox)
                  if x.parentWidget() is panel2 and x is not self.grp_two]
        pages = {}

        # ---- Shape: the shape, the network, where it grows, where the
        # tips go and their own sliders, the trunks, and (until the File
        # menu) the presets
        # In app 7 each menu sat UNDER its label; here they are form rows,
        # label beside menu, like every other control. Same labels.
        pg = pages["shape"] = Page("shape")
        pg.item(item(holder(find(b_shape, QPushButton, "Load shape…"))))
        pg.item(item(self.lbl_shape))
        tips = self.grp_tips
        for lab, menu in ((find(b_shape, QLabel, "network type"),
                           W["net_kind"]),
                          (self.lbl_grow, self.cb_grow),
                          (find(tips, QLabel, "tips come from"),
                           self.cb_tips)):
            pg.row((item(lab), item(menu), False))
        pg.item(item(self.wrap_colours))
        pg.item(item(self.wrap_tufts))
        for w in (self.k_canopy, self.k_comb, self.k_bg, self.k_exch):
            pg.row(row(w))
        pg.item(item(self.lbl_why))
        assert not [x for x in tips.findChildren(QWidget)
                    if x.parentWidget() is tips], "the Tips box is not empty"
        tips.hide()
        pg.item(item(self.lbl_root))
        pg.item(item(holder(find(b_shape, QPushButton, "Reset trunks"))))

        # ---- Grow
        pg = pages["grow"] = Page("grow")
        for w in (self.k_terms, self.k_draft, W["detail"], W["jitter"],
                  self.lbl_skin_pts, W["seed"], self.lbl_est):
            pg.row(row(w))
        pg.start_more()
        for b in (b_density, b_variation, self.grp_grow):
            pg.item(item(b))

        # ---- Branches. "length" leaves its Trunk box, so it says whose.
        pg = pages["branches"] = Page("branches")
        for w in (W["bundle"], W["trunk"], W["join_strength"], W["murray"]):
            pg.row(row(w))
        pg.row(row(W["stem_len"]))
        pg.row(row(W["stem_bare"]))
        pg.start_more()
        for b in (b_structure, b_trunk):
            pg.item(item(b))

        # ---- Capillaries. The page is grp_cap now, so a single trunk
        # greys all of it, as it greyed the box.
        pg = pages["capillaries"] = Page("capillaries")
        for w in (W["lobule_gap"], W["cap_repel"], W["tip_toll"]):
            pg.row(row(w))
        pg.start_more()
        self.grp_cap.setTitle("Joins")
        pg.item(item(self.grp_cap))
        self.grp_cap = pg.w

        # ---- Draw: Network Width and Look together
        pg = pages["draw"] = Page("draw")
        for w in (W["trunk_pt"], W["tip_pt"], self.k_pad, W["color_mode"],
                  self.col_btn["A"], W["cmap"], self.chk_draw_layers):
            pg.row(row(w))
        pg.start_more()
        for w in (W["trunk_zone"], self.lbl_zone, W["cap_blend_span"],
                  self.chk_outline):
            pg.row(row(w))
        for b in (self.grp_layers, b_meander):
            pg.item(item(b))

        # ---- 3D export
        pg = pages["3d"] = Page("3d")
        for w in (W["m_trunk_mm"], W["m_tip_mm"], self.k_mzr, self.cb_sketch,
                  self.cb_format, self.lbl_mesh):
            pg.row(row(w))
        pg.start_more()
        for b in (b_size, b_poly, b_relief, b_sep, b_tex, b_out):
            pg.item(item(b))

        # ---- Animation
        pg = pages["animation"] = Page("animation")
        for w in (self.cb_what, self.lbl_anim_net, self.k_crowd, self.k_wall,
                  self.k_reach, self.k_yield, self.k_settle, self.k_ink,
                  self.k_pw):
            pg.row(row(w))
        pg.item(item(self.lbl_anim))
        pg.item(self._anim_buttons())
        pg.start_more()
        for b in (b_agrow, b_crowd, b_solver, b_frames):
            pg.item(item(b))

        # ---- Interstitial network: its on switch, its everyday rows,
        # then everything else in the same boxes as the first network's
        pg = pages["interstitial"] = Page("interstitial")
        pg.item(item(self.grp_two))
        pg.row(row(WS["stem_len"]))
        for w in (WS["trunk_pt"], WS["tip_pt"], WS["detail"], WS["jitter"],
                  self.lbl_skin_pts2, WS["color_mode"], WS["m_trunk_mm"],
                  WS["m_tip_mm"]):
            pg.row(row(w))
        pg.start_more()
        for b in second:
            pg.item(item(b))
        self.grp2_boxes = pg.holders + [pg.more_body]

        self._plain_labels(pages)
        for pg in pages.values():
            self._allow_narrow(pg.w)
            pg.line_up()
        # App 7's panels, empty now. Kept alive so nothing in them is
        # deleted under a reference, and checked: anything you could see
        # or use that is still in one was left behind by mistake.
        self._app7_panels = roots
        seen = (QLabel, QAbstractButton, QComboBox, QAbstractSpinBox,
                QLineEdit, Knob)
        self._left_behind = [
            (type(x).__name__, getattr(x, "text", lambda: "")())
            for r in roots for x in r.findChildren(QWidget)
            if isinstance(x, seen) and not isinstance(x.parentWidget(), Knob)
            and box(x) is not self.grp_two]
        return pages

    def _plain_labels(self, pages):
        """Step 3: every row label and tick box in the sections gets app
        8's plain name (PLAIN, or a capital), and a renamed one's tooltip
        ends with what app 7 called it. A box that switches on and off is
        a control too, and is renamed when PLAIN names it."""
        used = set()
        for pg in pages.values():
            names = [(lab, lab.text()) for L in pg.w.findChildren(QFormLayout)
                     for r in range(L.rowCount())
                     for it in [L.itemAt(r, QFormLayout.ItemRole.LabelRole)]
                     if it is not None and isinstance(it.widget(), QLabel)
                     for lab in [it.widget()]]
            names += [(t, t.text()) for t in pg.w.findChildren(QCheckBox)]
            names += [(b, b.title()) for b in pg.w.findChildren(QGroupBox)
                      if b.isCheckable() and b.title() in PLAIN]
            for x, old in names:
                if not old:
                    continue
                new = plain_label(old)
                used.add(old)
                (x.setTitle if isinstance(x, QGroupBox) else x.setText)(new)
                if _words(old) != _words(new):
                    tip = x.toolTip()
                    note = f'Called "{old}" in app 7 and in the notes.'
                    x.setToolTip(f"{tip}\n\n{note}" if tip else note)
        lost = sorted(set(PLAIN) - used)
        assert not lost, f"PLAIN names rows that are not there: {lost}"

    def _build_second_tab(self, p):
        """The Second tab: the second network's own copy of every control
        the first network has, plus the five that say how it relates to
        the first.

        Joe chose a tab of its own over one set of controls with a switch
        between the networks, knowing it is the longer panel: "I would
        like independent control over the second network." So nothing
        here is hidden behind a mode. The boxes and rows carry the SAME
        names as on Growth, Network Width, Look and 3D, in that order, so
        a control learned there
        is recognised here, and the widgets come from the same NET_SPEC,
        so their ranges cannot drift apart.

        Everything here is greyed out while the second network is off,
        because every control on the tab then does nothing.
        """
        panel = QWidget()
        col = QVBoxLayout(panel)
        col.setSpacing(8)
        WS = self.W["second"]

        def val(k):
            return p.get("second_" + k, DEFAULTS["second_" + k])

        # ---- how it relates to the first
        self.grp_two = QGroupBox("Second network")
        self.grp_two.setCheckable(True)
        self.grp_two.setChecked(bool(p.get("second_on", False)))
        self.grp_two.setToolTip(TIPS["second_on"])
        self.grp_two.toggled.connect(self._second_toggled)
        f = form_layout(self.grp_two)
        self.ed_two_name = QLineEdit(str(p.get("second_name", "collagen")))
        self.ed_two_name.setMinimumWidth(1)
        # the readout under the box names it, so a new name redraws that too
        self.ed_two_name.editingFinished.connect(self.redraw_only)
        self.ed_two_name.editingFinished.connect(self._report_second)
        self._row(f, "called", self.ed_two_name, TIPS["second_name"])
        self.cb_kind2 = QComboBox()
        self.cb_kind2.addItems(NET_KINDS)
        self.cb_kind2.setCurrentText(val("net_kind"))
        self._row(f, "network type", self.cb_kind2, TIPS["second_kind"])
        self.cb_kind2.currentTextChanged.connect(self._kind2_changed)
        WS["net_kind"] = self.cb_kind2
        # A RATIO, not a count. Joe asked for "how dense the collagen is in
        # relation to the capillary network", and two absolute counts do
        # not answer that: lowering the vessels for a mature block left the
        # collagen where it was, and measured, the bulk ratio then went the
        # WRONG way, 0.30 down to 0.18, because thicker vessels fill more
        # space than fewer vessels save. It stands in for the first
        # network's terminals and draft terminals, which is why the
        # Density box below has neither.
        #
        # A settings file from before this carries an absolute count; turn
        # it into the ratio it was, so his saved look survives.
        amt = p.get("second_amount")
        if amt is None:
            amt = (float(p.get("second_terminals", 1200))
                   / max(float(p.get("terminals", 4500)), 1.0))
        self.k2_terms = Knob(0.1, 6.0, float(amt), decimals=2,
                             hard_lo=0.01, hard_hi=100.0)
        self._row(f, "amount, x the vessels", self.k2_terms,
                  TIPS["second_amount"])
        self.k2_price = Knob(0.0, 15.0, float(p.get("second_price", 6.0)),
                             hard_hi=60.0)
        self._row(f, "keep clear", self.k2_price, TIPS["second_price"])
        self.k2_clear = Knob(0.0, 6.0, float(p.get("second_clear", 1.0)),
                             hard_hi=40.0)
        self._row(f, "clearance", self.k2_clear, TIPS["second_clear"])
        for w in (self.k2_terms, self.k2_price, self.k2_clear):
            w.changed.connect(self.queue2)
        self.lbl_root2 = QLabel("")
        quiet(self.lbl_root2)
        self.lbl_root2.setWordWrap(True)
        self.lbl_root2.setMinimumWidth(1)
        f.addRow(self.lbl_root2)
        b = QPushButton("Reset trunks")
        b.setToolTip(
            "Put the second network's trunks back where they start: the "
            "point of the shape's outline farthest from the first "
            "network's trunks, and for artery and vein, the vein at the "
            "point farthest from all three.")
        b.clicked.connect(self.reset_trunks2)
        f.addRow(b)
        self.lbl_two = QLabel("")
        self.lbl_two.setWordWrap(True)
        self.lbl_two.setMinimumWidth(1)
        quiet(self.lbl_two)
        f.addRow(self.lbl_two)
        col.addWidget(self.grp_two)
        boxes = []

        # ---- Growth, in the Growth tab's own order
        g = QGroupBox("Density")
        f = form_layout(g)
        self._add_net(f, "detail", p, "second", WS)
        self.chk_guide2 = QCheckBox("follow the draft")
        self.chk_guide2.setChecked(bool(val("guide")))
        self.chk_guide2.setToolTip(TIPS["guide"])
        f.addRow("", self.chk_guide2)
        WS["guide"] = self.chk_guide2
        self.cb_lattice2 = QComboBox()
        self.cb_lattice2.addItems(PATTERNS)
        self.cb_lattice2.setCurrentText(val("point_pattern"))
        self._row(f, "point pattern", self.cb_lattice2, TIPS["lattice"])
        self.cb_lattice2.currentTextChanged.connect(self._pattern2_changed)
        WS["point_pattern"] = self.cb_lattice2
        self._add_net(f, "jitter", p, "second", WS)
        self.lbl_skin_pts2 = self._skin_points_label()
        f.addRow(self.lbl_skin_pts2)
        col.addWidget(g)
        boxes.append(g)

        g = QGroupBox("Structure")
        f = form_layout(g)
        for k in ("bundle", "trunk", "join_strength", "join_ratio",
                  "noise_amp", "straighten", "murray", "flow_var"):
            self._add_net(f, k, p, "second", WS)
        col.addWidget(g)
        boxes.append(g)

        g = QGroupBox("Trunk")
        f = form_layout(g)
        for k in ("stem_len", "stem_wiggle", "stem_bare",
                  "stem_join_penalty"):
            self._add_net(f, k, p, "second", WS)
        col.addWidget(g)
        boxes.append(g)

        self.grp_cap2 = QGroupBox("Capillaries")
        f = form_layout(self.grp_cap2)
        self.cb_join2 = QComboBox()
        self.cb_join2.addItems(JOIN_STYLES)
        self.cb_join2.setCurrentText(JOIN_MIGRATE.get(val("cap_join"),
                                                      val("cap_join")))
        self._row(f, "join style", self.cb_join2, TIPS["cap_join"])
        self.cb_join2.currentTextChanged.connect(self._join2_changed)
        WS["cap_join"] = self.cb_join2
        for k in ("lobule_gap", "cap_repel", "tip_toll", "smooth_strength",
                  "smooth_iters", "smooth_rings"):
            self._add_net(f, k, p, "second", WS)
        col.addWidget(self.grp_cap2)
        boxes.append(self.grp_cap2)

        for k in ("detail", "jitter", "bundle", "trunk", "join_strength",
                  "join_ratio", "noise_amp", "straighten", "murray",
                  "flow_var", "stem_len", "stem_wiggle", "stem_bare",
                  "stem_join_penalty", "lobule_gap", "cap_repel", "tip_toll",
                  "smooth_strength", "smooth_iters", "smooth_rings"):
            WS[k].changed.connect(self.queue2)

        g = QGroupBox("Variation")
        f = form_layout(g)
        row = QHBoxLayout()
        self.sp_seed2 = QSpinBox()
        self.sp_seed2.setRange(0, 999999)
        self.sp_seed2.setMinimumWidth(64)
        self.sp_seed2.setValue(int(val("seed")))
        self.sp_seed2.setToolTip(TIPS["seed"])
        row.addWidget(self.sp_seed2, 1)
        b = QPushButton("Re-roll 🎲")
        b.setMaximumWidth(74)
        b.clicked.connect(self.reroll2)
        row.addWidget(b)
        lab = QLabel("variation")
        lab.setToolTip(TIPS["seed"])
        f.addRow(lab, row)
        self.sp_nseed2 = QSpinBox()
        self.sp_nseed2.setRange(0, 999999)
        self.sp_nseed2.setMinimumWidth(64)
        self.sp_nseed2.setValue(int(val("noise_seed")))
        self._row(f, "meander", self.sp_nseed2, TIPS["nseed"])
        for w in (self.sp_seed2, self.sp_nseed2):
            w.valueChanged.connect(self.queue2)
        WS.update(seed=self.sp_seed2, noise_seed=self.sp_nseed2)
        col.addWidget(g)
        boxes.append(g)

        # ---- Network Width, a box of its own as on the first network's
        # tab (both rows were in Appearance until 15 September 2026)
        g = QGroupBox("Width")
        f = form_layout(g)
        for k in ("trunk_pt", "tip_pt"):
            self._add_net(f, k, p, "second", WS).changed.connect(
                lambda: self._width_changed("second"))
        # its own zone, round its own trunks (version 7)
        self._add_net(f, "trunk_zone", p, "second", WS).changed.connect(
            self.queue2)
        self.lbl_zone2 = QLabel("")
        quiet(self.lbl_zone2)
        self.lbl_zone2.setWordWrap(True)
        self.lbl_zone2.setMinimumWidth(1)
        f.addRow(self.lbl_zone2)
        col.addWidget(g)
        boxes.append(g)

        # ---- Look
        g = QGroupBox("Appearance")
        f = form_layout(g)
        self.cb_color2 = QComboBox()
        self.cb_color2.addItems(COLOR_MODES)
        self.cb_color2.setCurrentText(COLOR_MIGRATE.get(val("color_mode"),
                                                        val("color_mode")))
        self.cb_color2.currentTextChanged.connect(self._color_mode2_changed)
        tip = ("Solid draws the whole second network in one colour, which "
               "the chip beside it sets. Thickness and Depth shade it by "
               "vessel thickness or by distance travelled from its own "
               "root, using the colour map below.")
        self.btn_col_net2 = QPushButton("network")
        self.btn_col_net2.setMinimumWidth(1)
        self.btn_col_net2.setToolTip("Colour of the second network when the "
                                     "colour menu says Solid. Redraws "
                                     "instantly.")
        self.btn_col_net2.clicked.connect(
            lambda _=False: self.pick_colour("N", "second"))
        crow = QHBoxLayout()
        crow.addWidget(self.cb_color2, 1)
        crow.addWidget(self.btn_col_net2)
        lab = QLabel("colour")
        lab.setToolTip(tip)
        self.cb_color2.setToolTip(tip)
        f.addRow(lab, crow)
        WS["color_mode"] = self.cb_color2
        self._add_net(f, "cap_blend_span", p, "second", WS).changed.connect(
            self.redraw_only)
        self.col_btn2 = {}
        crow = QHBoxLayout()
        for key, label in (("A", "artery"), ("V", "vein"),
                           ("C", "capillary")):
            b = QPushButton(label)
            b.setMinimumWidth(1)
            b.setToolTip(f"Colour of the second network's {label}. Redraws "
                         f"instantly.")
            b.clicked.connect(
                lambda _=False, k=key: self.pick_colour(k, "second"))
            self.col_btn2[key] = b
            crow.addWidget(b)
        f.addRow("colours", crow)
        self.colours2 = dict(SECOND_COLOURS)
        got = p.get("second_cap_colours")
        if isinstance(got, dict):
            self.colours2.update({k: v for k, v in got.items()
                                  if isinstance(v, str)})
        self.cb_cmap2 = QComboBox()
        self.cb_cmap2.addItems(CMAPS)
        self.cb_cmap2.setCurrentText(val("cmap"))
        self.cb_cmap2.currentTextChanged.connect(self.redraw_only)
        self._row(f, "colour map", self.cb_cmap2, "Palette for the shading.")
        WS["cmap"] = self.cb_cmap2
        col.addWidget(g)
        boxes.append(g)

        g = QGroupBox("Meander")
        f = form_layout(g)
        self._add_net(f, "meander", p, "second", WS)
        self.cb_mscale2 = QComboBox()
        self.cb_mscale2.addItems(MEANDER_SCALES)
        self.cb_mscale2.setCurrentText(str(val("meander_scale")))
        self._row(f, "scale by", self.cb_mscale2, TIPS["meander_scale"])
        WS["meander_scale"] = self.cb_mscale2
        self._add_net(f, "meander_bends", p, "second", WS)
        self._add_net(f, "meander_wavelength", p, "second", WS)
        self.lbl_mean2 = QLabel("")
        self._row(f, "measured", self.lbl_mean2,
                  "The sinuosity the second network actually achieved, and "
                  "how strongly its wiggle size follows vessel radius.")
        for k in ("meander", "meander_bends", "meander_wavelength"):
            WS[k].changed.connect(lambda: self._remeander("second"))
        self.cb_mscale2.currentTextChanged.connect(
            lambda *_: self._remeander("second"))
        col.addWidget(g)
        boxes.append(g)

        # ---- 3D
        g = QGroupBox("Vessel size")
        f = form_layout(g)
        for k in ("m_trunk_mm", "m_tip_mm", "m_tip_taper"):
            self._add_net(f, k, p, "second", WS)
        self.lbl_mm2 = QLabel("")
        quiet(self.lbl_mm2)
        self.lbl_mm2.setWordWrap(True)
        self.lbl_mm2.setMinimumWidth(1)
        f.addRow(self.lbl_mm2)
        # the tip radius is the second network's claim on space, so the
        # clearance is measured against it and it grows the network again
        WS["m_tip_mm"].changed.connect(self.queue2)
        for k in ("m_trunk_mm", "m_tip_taper"):
            WS[k].changed.connect(self._second_size_changed)
        col.addWidget(g)
        boxes.append(g)

        g = QGroupBox("Polygons")
        f = form_layout(g)
        for k in ("m_sides_trunk", "m_sides_tip"):
            self._add_net(f, k, p, "second", WS).valueChanged.connect(
                self._second_size_changed)
        col.addWidget(g)
        boxes.append(g)

        self.grp2_boxes = boxes
        col.addStretch(1)
        return panel

    # ---------------- helpers ----------------
    def status(self, msg, short=None, progress=False):
        """The status line. Since step 4 the bar shows a SHORT form
        (`short`, or `short_line`'s cut) and the whole line is in its
        tooltip and in View > Info, which also keeps the lines before it.
        A progress line ("pass 3/24") is shown and not kept."""
        self.status_text = msg       # the whole line, as the tests read it
        shown = short if short is not None else short_line(msg)
        self.statusBar().showMessage(shown)
        self.statusBar().setToolTip(
            msg + ("" if shown == msg else
                   "\n\nView > Info (Cmd I) has this and the lines before "
                   "it."))
        if progress:
            return
        self._lines.append((time.strftime("%H:%M:%S"), msg))
        del self._lines[:-40]
        if self.info_win is not None and self.info_win.isVisible():
            self.info_win.show_lines(self._lines)

    def view_box(self):
        """The world box to render: the PAGE the shape was drawn on, plus
        padding.

        The page is the whole artboard for an Illustrator SVG and the
        whole image for a PNG, because `MaskDomain` rasterizes the
        artboard and not the drawn shape. So a shape 800 pt across,
        centred on a 1000 pt artboard, exports at 1000 px with the shape
        800 px across and standing where it was drawn. Joe asked for that
        on 20 September 2026, and it also makes the PNG agree with the
        two exports that already framed the artboard: `to_svg` writes a
        document `domain.bounds()` across, and the mesher centres a flat
        network on the artboard and writes it as its own layer.

        Until then this framed `shape_bounds()`, the drawn shape, on the
        grounds that the artboard was padding every render with dead
        white space. What that really cost was control: the canvas came
        out at the shape's proportions, so a drawing could not say where
        its own picture ended, and a set of shapes drawn on one artboard
        exported at a different size each.

        Only `MaskDomain` has a page. Circle, ball, box, mesh and skin
        all return the same box from `bounds` and `shape_bounds`, so for
        every one of those this is the same view it always was.
        """
        lo2, hi2 = self.domain.bounds()
        m = (self.k_pad.value() / 100.0) * max(hi2[0] - lo2[0],
                                               hi2[1] - lo2[1])
        return (np.array([lo2[0] - m, lo2[1] - m]),
                np.array([hi2[0] + m, hi2[1] + m]))

    # ---------------- the layers under the network ----------------
    #
    # Feature requests 10 to 13 are one thing seen four ways: a list of
    # layers that the screen, the PNG, the SVG and the PSD all read. So
    # there is ONE list, `picture_layers`, and four short routines that
    # walk it. A layer added here appears in all four without anything
    # else being touched, which is the same rule `_control_table` follows
    # for the preset: a hand-kept second list drifts silently.
    #
    # Flat shapes only, for now. A 3D view has no drawing behind it, and
    # its network is drawn by `_draw_3d` as one picture rather than as
    # parts; `_layers_off` says so on screen rather than leaving it to be
    # discovered.

    def _layers_off(self):
        """Why the Layers box can do nothing here, or "" when it can."""
        if self.is3d:
            return ("A 3D shape has no drawing behind it, and the 3D view "
                    "is drawn as one picture. Layers are for flat shapes.")
        if self.domain is None:
            return "no shape loaded"
        return ""

    def _drawn_colours(self):
        """The drawn areas, back to front, as (name, colour, load), where
        `load` returns that area's (mask, lo, scale) when it is wanted.

        One entry per colour chip in the Tips box, the shape's own first,
        and every one of them in the colour it was DRAWN in, which is
        what makes the layered exports "in the real colours". A colour
        set to Ignore is left out; it is not in the picture either.

        A one-colour drawing has no chips at all, so the shape falls back
        to the domain's own mask and a neutral grey. Every drawing Joe
        already has is one of those, so without it the commonest file in
        the folder would export with no shape layer in it.

        The mask is behind a CALLABLE because reading it means opening a
        PNG and eroding it, and this runs on every redraw. Measured on
        target_layers.svg: 49, 21 and 21 ms for its three colours, so
        loading them here cost 91 ms of every redraw to re-make a picture
        that had already been traced once and cached.
        """
        out = []
        if self.domain is None or self.is3d:
            return out
        if self.layers:
            order = ([L for L in self.layers if L.role == "Shape"]
                     + [L for L in self.layers if L.role == "Target"])
            for L in order:
                def load(L=L):
                    d = ng.MaskDomain(L.png, width=2.0)
                    return d.mask_draw, d.lo, d.scale
                out.append((f"{'shape' if L.role == 'Shape' else 'colour'}"
                            f"_{L.colour[1:]}", L.colour, load))
            return out
        if getattr(self.domain, "mask_draw", None) is not None:
            out.append(("shape", "#b0b0b0",
                        lambda: (self.domain.mask_draw, self.domain.lo,
                                 self.domain.scale)))
        return out

    def _rings_for(self, key, load):
        """Traced outlines, cached per drawn colour. Cleared when a shape
        is loaded, because the key is only unique within one drawing."""
        got = self._rings.get(key)
        if got is None:
            got = ly.mask_rings(*load())
            self._rings[key] = got
        return got

    def _tuft_rings(self):
        """The tufts as an outline, or None when the tips do not come
        from tufts.

        The discs are cut off at the shape first: see `disc_mask`. The
        key carries every number the region depends on, so changing the
        count, the size or the seed traces it again and nothing else
        does.
        """
        if self._tuft_art is None or self.domain is None or self.is3d:
            return None
        cent, rad = self._tuft_art
        cent = np.asarray(cent, float)
        mask = getattr(self.domain, "mask_draw", None)
        if mask is None or cent.ndim != 2 or cent.shape[1] != 2:
            return None
        key = ("tufts", len(cent), round(rad, 9),
               round(float(cent.sum()), 9))
        got = self._rings.get(key)
        if got is None:
            got = ly.mask_rings(
                ly.disc_mask(cent, rad, mask, self.domain.lo,
                             self.domain.scale),
                self.domain.lo, self.domain.scale)
            self._rings[key] = got
        return got

    def lattice(self):
        """The routing grid the network in hand was solved on, or None.

        Read off `net_solved` and not off `net`: the meander bends the
        drawn copy and the lattice belongs to the solve. Only the FIRST
        network's is kept; see `net_params`.
        """
        if self.is3d or self.net_solved is None:
            return None
        got = getattr(self.net_solved, "lattice", None)
        if got is None:
            return None
        P = np.asarray(got["pts"], float)
        return (P, np.asarray(got["edges"], int)) if P.shape[1] == 2 else None

    def picture_layers(self):
        """Every layer of the flat picture, BACK TO FRONT.

        Each is a dict: `name` for the SVG group and the Photoshop layer,
        `on` for whether it is showing, `alpha` for its opacity, `draw`
        to put it on a matplotlib axes, and `svg` to turn it into SVG
        elements given the world-to-file transform.

        A layer that is switched off is still in the list, marked `on`
        False. The exports write it hidden rather than dropping it, so
        the file opens looking exactly like the screen and Joe still has
        every piece to turn on in Photoshop or Illustrator. That is what
        request 13 asks for: the colour chips are layers whether or not
        they are showing.
        """
        out = []
        if self._layers_off():
            return out
        show = self.chk_draw_layers.isChecked()
        a_fill = self.k_layer_fill.value() / 100.0
        for name, colour, load in self._drawn_colours():
            rings = self._rings_for(name, load)
            out.append(dict(
                name=name, on=show, alpha=a_fill,
                draw=(lambda ax, r=rings, c=colour, z=len(out):
                      ly.draw_area(ax, r, c, 1.0, -20 + z)),
                svg=(lambda tx, r=rings, c=colour: ly.svg_area(r, tx, c))))
        rings = self._tuft_rings()
        if rings is not None:
            out.append(dict(
                name="tufts", on=show, alpha=a_fill,
                draw=(lambda ax, r=rings: ly.draw_area(
                    ax, r, self.colours["T"], 1.0, -10)),
                svg=(lambda tx, r=rings: ly.svg_area(
                    r, tx, self.colours["T"]))))
        lat = self.lattice()
        if lat is not None:
            P, E = lat
            # The grid is drawn a fifth of a TIP's width, so it reads as
            # a web under the finest vessel rather than competing with
            # it, and it follows the tip width for the same reason every
            # other width does. Points on screen, points converted to
            # this file's pixels in the SVG: the same two units, and the
            # same conversion, `export_svg` uses.
            wpt = max(0.2 * self.k_tp.value(), 0.1)
            out.append(dict(
                name="grid", on=self.chk_grid.isChecked(),
                alpha=self.k_grid_fill.value() / 100.0,
                draw=(lambda ax, w=wpt: ly.draw_lattice(
                    ax, P, E, self.colours["G"], 1.0, w, -8)),
                svg=(lambda tx, w=wpt: ly.svg_lattice(
                    P, E, tx, self.colours["G"], 1.0,
                    max(w * self.units_per_point() * SVG_PX, 0.1)))))
        return out

    def _draw_underlay(self, ax):
        """Everything behind the network: the drawing, the tufts, the
        grid. Nothing here touches the network itself, so with both boxes
        off a redraw is the redraw that happened before any of it."""
        for L in self.picture_layers():
            if not L["on"] or L["alpha"] <= 0:
                continue
            art = L["draw"](ax)
            if art is not None:
                art.set_alpha(L["alpha"])

    @guarded
    def _grid_toggled(self, on):
        """The grid was switched on or off.

        Off is only a redraw. ON may need the network grown again, because
        the engines drop the lattice at the end of a solve unless they
        were asked to keep it, and the network in hand was grown without
        being asked. It is re-grown at the density it already has, so a
        Final stays a Final.
        """
        self.settings["params"] = self.collect()
        save_settings(self.settings)
        if on and self.net_solved is not None and self.lattice() is None:
            self._report_grid()
            # Carried to the END of the solve, not printed now: a status
            # line printed just before a solve starts is printed over by
            # that solve within a second. `_load_note` is the mechanism
            # that already exists for exactly this, and it is appended to
            # rather than replaced, so a preset's own note is not lost.
            note = "grown again to keep the routing grid"
            self._load_note = (f"{self._load_note}  ·  {note}"
                               if self._load_note else note)
            self.solve(final=bool(self._first_final))
            return
        self._report_grid()
        self.redraw_only()

    def _report_grid(self):
        """Say what the grid layer has, or why it has nothing. A greyed
        control with no reason on screen reads as broken."""
        why = self._layers_off()
        if why:
            self.lbl_grid.setText(why)
            return
        lat = self.lattice()
        if lat is None:
            self.lbl_grid.setText(
                "the grid is kept only when the box above is ticked, and "
                "only from the next solve"
                if self.chk_grid.isChecked() else
                "the routing grid is not being kept")
            return
        P, E = lat
        self.lbl_grid.setText(f"{len(P):,} points, {len(E):,} edges")

    def _draw_page(self, ax):
        """A thin grey line round the whole PAGE the shape was drawn on.

        Since 20 September 2026 the view IS the page, so at padding 0 this
        line would sit exactly on the edge of the picture, half of it
        clipped away, marking a boundary the picture already has. It is
        drawn only when there is padding to separate it from the frame,
        and then it says where the artboard ends and the margin begins.

        Only a shape read from an image has a page. `bounds()` on a
        MaskDomain is the whole image, which for an Illustrator export is
        the artboard; `shape_bounds()` existing is how to tell. It follows
        `show outline`, so turning that off still gives a clean export.
        """
        if (self.domain is None or self.is3d
                or not hasattr(self.domain, "shape_bounds")
                or self.k_pad.value() <= 0
                or not self.chk_outline.isChecked()):
            return
        lo, hi = self.domain.bounds()
        ax.plot([lo[0], hi[0], hi[0], lo[0], lo[0]],
                [lo[1], lo[1], hi[1], hi[1], lo[1]],
                color="0.78", lw=1.0, zorder=0,
                scalex=False, scaley=False)

    def _frame(self, ax):
        lo2, hi2 = self.view_box()
        ax.set_xlim(lo2[0], hi2[0])
        ax.set_ylim(lo2[1], hi2[1])
        ax.set_aspect("equal")
        ax.set_axis_off()

    def _save_sections(self, *_):
        self.settings["open_sections"] = self.tabs.open_keys()
        save_settings(self.settings)

    @guarded
    def _version_toggled(self, on):
        self.settings["export_version"] = bool(on)
        save_settings(self.settings)

    @guarded
    def _auto_preset_toggled(self, on):
        self.settings["export_preset"] = bool(on)
        save_settings(self.settings)

    def _label_png_button(self):
        px = int(self.settings.get("export_px", 4000))
        self.act_png.setText(f"Export PNG… ({px:,} px)")

    def area_W(self):
        """How much shape there is, and how big it is across.

        The first is an AREA in the plane, a VOLUME inside a mesh, and a
        surface area on a skin. Every estimate that turns a terminal count
        into a spacing goes through here, so this one method is where the
        dimension enters and the rest of the app never asks.
        """
        lo, hi = self.domain.bounds()
        W = float(max(hi - lo))
        if self.is3d == "volume":
            return float(self.domain.mesh.volume), W
        if self.is3d == "surface":
            return float(self.domain.mesh.area()), W
        A = float(self.domain.mask.mean()) * self.domain.width \
            * self.domain.h_world
        return A, W

    def inlet_spacing_for(self, n):
        """Tips scattered through a VOLUME pack as the cube root, not the
        square root: 0.615 points per r cubed for the FCC lattice, against
        0.67 per r squared for hex in the plane. A surface is a
        two-dimensional thing living in space, so it takes the plane's
        law."""
        A, W = self.area_W()
        if self.is3d == "volume":
            return float(np.cbrt(0.615 * A / max(n, 1)) / W)
        return float(np.sqrt(0.67 * A / max(n, 1)) / W)

    def est_points(self, n):
        A, W = self.area_W()
        sp = (self.inlet_spacing_for(n)
              / max(self.k_detail.value(), DETAIL_MIN) * W)
        if self.is3d == "volume":
            return int(0.615 * A / max(sp ** 3, 1e-12))
        return int(0.67 * A / max(sp * sp, 1e-12))

    def _update_estimate(self):
        if self.domain is None:
            return
        n, d = self.solve_terms(True), self.solve_terms(False)
        pts, dpts = self.est_points(n), self.est_points(d)
        note = ""
        if pts > POINTS_MAX:
            note = "  — TOO MANY, lower density or detail"
        elif pts > POINTS_SLOW:
            note = "  — final will take minutes"
        if dpts > 60000:
            note += "  — draft is heavy, sliders will lag"
        if d > n:
            note += "  ·  draft denser than the final"
        if self.cb_lattice.currentText() == DART:
            note += "  ·  dart throwing, about 9x slower"
        # (app 8: the slider says Tips for either network type, so the
        # line under it does too; app 7 said terminals for artery and vein)
        word = "tips"
        if self.cap_mode():
            note += "  ·  two trees, so about twice the time"
        if getattr(self, "grp_grow", None) is not None and self.grow_on():
            # measured on the lung at 4,500 terminals: detail 3, 5.2 s even
            # and 11.4 s fingered against 1.2 s scattered; detail 6, 10.9 s
            # and 26.1 s against 3.2 s
            note += "  ·  grown in rounds, about 3 to 10 times slower"
        if self.cb_tips.currentText() != TIPS_FROM[0]:
            # With a target the tip count is set by the TARGET, not by the
            # density slider, and on a line it is far smaller: a line takes
            # its tips in one dimension where the slider assumes two. The
            # honest thing is to say the number is an upper bound rather
            # than to quote it as if it were exact.
            note += "  ·  tips confined, so the count is an upper bound"
        self.lbl_est.setText(
            f"draft {d:,} {word}, {dpts:,} pts  ·  "
            f"final {n:,}, {pts:,} pts{note}")

    def solve_terms(self, final):
        """How many terminals a solve is grown at: terminals for a final,
        draft terminals for a draft, and never one standing in for the
        other.

        The draft used to take whichever was SMALLER, so that it could not
        show more branches than the final. That put the terminals slider
        in charge of the draft over the whole of its travel below draft
        terminals, which on Joe's triangle_2 at a 2,334 draft was the left
        63% of it, and he read the preview changing as the slider doing
        what it should not. His decision, 14 September 2026: the draft is
        always draft terminals, even above the final."""
        return int(self.k_terms.value() if final else self.k_draft.value())

    def params_for(self, final):
        return self.net_params("main", self.solve_terms(final))

    @guarded
    def terms_changed(self):
        """The terminals slider moved. Save it and update the estimate,
        and start no solve, because no draft reads it.

        A FINAL already under way was asked for at the old count, so it is
        cancelled rather than left to land looking current. The draft it
        started from stays on screen and Render Final comes back when the
        cancelled solve has stopped."""
        self.settings["params"] = self.collect()
        save_settings(self.settings)
        self._update_estimate()
        running_final = (self.worker is not None and self.worker.isRunning()
                         and self.worker.final)
        if self._pending is True or running_final:
            if self._pending is True:      # a waiting DRAFT is left alone
                self._pending = None
                self._pending_second = False
            if running_final:
                self.worker.cancel()
            self.status("final cancelled: terminals changed. "
                        "Press Render Final to render at the new count.")

    def nv(self, which, key):
        """The value of one of a network's own controls, "main" or
        "second", whatever kind of widget holds it."""
        w = self.W[which][key]
        if isinstance(w, Knob):
            return w.value()
        if isinstance(w, QSpinBox):
            return int(w.value())
        if isinstance(w, QComboBox):
            return w.currentText()
        return bool(w.isChecked())

    def net_params(self, which, n):
        """The engine's parameters for one network at `n` terminals.

        The SAME code for both networks, which is the point: the second
        network used to be grown from a short list of its own dials and
        whatever the engine's defaults were for the rest, so nothing but
        reading this function could tell you what it had been handed.
        """
        def v(k):
            return self.nv(which, k)
        isp = self.inlet_spacing_for(n)
        pattern = v("point_pattern")
        common = dict(
            spacing=isp / max(v("detail"), DETAIL_MIN), inlet_spacing=isp,
            bundle=v("bundle"), trunk=v("trunk"),
            join_strength=v("join_strength"),
            join_ratio=(v("join_ratio") if v("join_strength") > 0 else 0.0),
            noise_amp=v("noise_amp"),
            straighten=v("straighten"),
            murray=v("murray"),
            flow_var=v("flow_var"),
            stem_len=v("stem_len"), stem_wiggle=v("stem_wiggle"),
            stem_bare=v("stem_bare"),
            stem_join_penalty=v("stem_join_penalty"),
            seed=int(v("seed")),
            noise_seed=int(v("noise_seed")),
            fast_sample=pattern != DART,
            lattice=("square" if pattern == "Square" else "hex"),
            jitter=v("jitter"),
            # Keeping the routing lattice is not a network control and
            # has no copy on the Second tab: one grid is drawn, the first
            # network's, so only that solve is asked to hold on to it.
            keep_lattice=(which == "main" and self.chk_grid.isChecked()))
        common["stem_clear"], common["stem_clear_tip"] = \
            self.zone_widths(which)
        if self.cap_mode(which):
            join = JOIN_KIND[v("cap_join")]
            # two trees each get half the terminals, so they need the
            # branch-order rule more, not less; supply it if it is off
            if common["join_ratio"] <= 0:
                common["join_ratio"] = 8.0
                common["join_strength"] = 1.6
            return c2.Cap2Params(
                join=join, lobule_gap=v("lobule_gap"),
                repel=v("cap_repel"), tip_toll=v("tip_toll"),
                smooth_strength=v("smooth_strength"),
                smooth_iters=int(v("smooth_iters")),
                smooth_rings=int(v("smooth_rings")), **common)
        if which == "main" and self.grow_on():
            # On the Params, so everything that carries them carries these
            # too: the solver animation's re-run (request 43's recipe) and
            # a preset's record of what an export was made with.
            common.update(grow=True, grow_front=self.k_gfront.value(),
                          grow_step=self.k_gstep.value(),
                          grow_stop=self.k_gstop.value())
        return ng.Params(**common)

    def _grow_why(self):
        """Why tips cannot be grown in rounds here, or "" when they can.
        Said in the box, because a control greyed out with no reason on
        screen reads as broken."""
        if self.is3d:
            return ("Flat shapes only, for now: in a volume or on a skin "
                    "the rounds need another way to hear the hungry "
                    "tissue.")
        if self.cap_mode():
            return ("One trunk only, for now: artery and vein pick all "
                    "their capillary beds before they grow.")
        if self.cb_tips.currentText() != TIPS_FROM[0]:
            return ("Only when tips come from Fill the shape: growing in "
                    "rounds decides where the tips go.")
        return ""

    def grow_on(self):
        """Is the network to be grown in rounds? Ticked, and possible."""
        return bool(self.grp_grow.isChecked()) and not self._grow_why()

    def _sync_grow(self):
        """Grey the box where it cannot work, and say why. The tick is
        left as it is, so going back to a flat shape brings it back."""
        why = self._grow_why()
        # A checkable box greys and wakes its own dials as it is ticked,
        # even when a preset sets the tick with signals blocked: measured
        # (smoke_app7's s_grow_preset passes with no help from here).
        self.grp_grow.setEnabled(not why)
        # follow the draft does nothing to a grown network, so it greys
        # out, as it does for artery and vein; see TIPS["guide"]
        self.chk_guide.setEnabled(not self.cap_mode() and not self.grow_on())
        if why:
            self.lbl_rounds.setText(why)
        elif not self.grp_grow.isChecked():
            self.lbl_rounds.setText("")

    @guarded
    def _grow_toggled(self, on):
        self._sync_grow()
        self._update_estimate()
        self.queue()

    def _report_grow(self):
        """How the growth on screen went, in the box."""
        why = self._grow_why()
        if why:
            self.lbl_rounds.setText(why)
            return
        net = self.net_solved
        g = getattr(net, "grown", None)
        if g is None:
            self.lbl_rounds.setText("")
            return
        # One line, short: wrapped, the second line was clipped by the box
        how = {"finished": "finished",
               "stopped": "stopped part way",
               "round limit": "stopped at the round limit"}.get(
                   g["reason"], g["reason"])
        self.lbl_rounds.setText(
            f"{g['tips']:,} tips in {g['rounds']:,} rounds, "
            f"{100 * g['fed']:.0f}% fed: {how}")

    def second_on(self):
        return bool(self.grp_two.isChecked())

    @staticmethod
    def _export_name(raw):
        """A name as the three writers need it: letters, digits and
        underscores, not starting with a digit. It becomes a LightWave
        surface name, an OBJ group and a USD prim or subset, and a USD
        name has to be a C identifier. Cleaning it here means the three
        files agree rather than each writer inventing its own repair.
        Empty in, empty out."""
        raw = (raw or "").strip()
        safe = "".join(c if (c.isalnum() or c == "_") else "_" for c in raw)
        return safe.lstrip("0123456789")

    def second_label(self):
        """What the second network is called in an export."""
        return self._export_name(self.ed_two_name.text()) or "collagen"

    def surface_label(self):
        """The one surface the main network goes on, or None for the usual
        artery, vein and capillary."""
        return self._export_name(self.ed_surface.text()) or None

    def _far_points(self, used, S, count):
        """`count` points of S, each as far as it can be from `used` and
        from the ones already picked. The rule `build_pair` uses to place
        a vein when it is handed only an artery, applied once per trunk.
        """
        used = [np.asarray(u, float) for u in used]
        out = []
        for _ in range(count):
            if used:
                far = np.min([np.linalg.norm(S - u, axis=1) for u in used],
                             axis=0)
                r = np.asarray(S[int(np.argmax(far))], float)
            else:
                r = np.asarray(self.domain.default_root(), float)
            out.append(r)
            used.append(r)
        return out

    def second_auto_roots(self):
        """Where the second network's trunks START, before anyone moves
        them: the point of the shape farthest from the first network's
        trunks, and for artery and vein, the vein farthest from all three.

        On a flat shape this is where its handles are first put. On a 3D
        shape it is used for any trunk the file does not supply, and the
        file supplies them as its THIRD and FOURTH two-point polygons,
        after the first network's two.
        """
        used = []
        if self.is3d:
            for r, _d in self.roots_3d()[:2 if self.cap_mode() else 1]:
                used.append(np.asarray(r, float))
            S = self.domain.S
        else:
            for w in (self.wA, self.wV if self.cap_mode() else None):
                if w is not None and w.root is not None:
                    used.append(np.asarray(w.root, float))
            S = self.domain.boundary_points(0.02 * self._domain_W())
        if not len(S):
            return []
        deep = self.domain.inside_point()
        return [(r, deep - r) for r in self._far_points(used, S, 2)]

    def second_roots(self):
        """(root, aim) for the second network's artery, or its only trunk,
        and for its vein. None where there is none to be had."""
        if self.is3d:
            out = [(np.asarray(r, float), np.asarray(d, float))
                   for r, d in list(self.trunks3d)[2:4]]
            if len(out) < 2:
                auto = self.second_auto_roots()
                if len(out) == 1 and auto:
                    # the vein as far from the file's second-network trunk
                    # as from the first network's
                    used = [r for r, _d in
                            self.roots_3d()[:2 if self.cap_mode() else 1]]
                    r = self._far_points(used + [out[0][0]],
                                         self.domain.S, 1)[0]
                    out.append((r, self.domain.inside_point() - r))
                else:
                    out = auto
            return out if len(out) == 2 else [(None, None), (None, None)]
        if self.wA2.root is None:
            self._place_second_handles()
        if self.wA2.root is None:
            return [(None, None), (None, None)]
        return [(self.wA2.root, self.wA2.direction()),
                (self.wV2.root, self.wV2.direction())]

    def _place_second_handles(self, saved=True):
        """Put the second network's handles on a flat shape: where they
        were left last time on this shape, or where they start."""
        if self.is3d or self.domain is None:
            return
        _, W = self.area_W()
        L = max(self.W["second"]["stem_len"].value(), 0.02) * W
        auto = self.second_auto_roots()
        for i, (w, key) in enumerate(((self.wA2, "roots2"),
                                      (self.wV2, "roots2_v"))):
            r = (self.settings.get(key, {}).get(self.shape_path)
                 if saved else None)
            if r:
                w.place((r[0], r[1]), (r[2], r[3]), float(r[4]) * W)
                if i == 0:
                    # the trunk's length IS the handle's length, exactly as
                    # for the first network's
                    k = self.W["second"]["stem_len"]
                    k.blockSignals(True)
                    k.set_value(float(r[4]))
                    k.blockSignals(False)
            elif len(auto) > i:
                w.place(auto[i][0], auto[i][1], L)

    def _domain_W(self):
        lo, hi = self.domain.bounds()
        return float(max(hi - lo))

    def second_count(self, final):
        """The second network's tips: its amount times the first
        network's count for the same kind of solve, so a draft is amount
        times DRAFT terminals and the terminals slider never reaches it.

        A final is exactly what it always was. A draft used to be the
        final count scaled by draft over terminals, which is the same
        number to within the rounding, except that it moved by a tip as
        the terminals slider did."""
        amount = self.k2_terms.value()
        if final:
            return max(int(round(amount * self.k_terms.value())), 40)
        return max(int(amount * self.k_draft.value()), 40)

    def second_spec(self, final):
        """Everything the worker needs to grow the second network, or None.

        The radii here are the ones the MESHER is given, converted to
        domain widths, so the room the solver leaves is the size of the
        tube that actually gets exported rather than a number picked to
        look right. For a 3D shape the network keeps the source mesh's own
        world units and `size` is only the yardstick radii are quoted
        against, so the conversion is the same in both cases.
        """
        if not self.second_on() or self.domain is None:
            return None
        W = self._domain_W()
        size = max(self.k_msize.value(), 1e-9)
        # mm in the panel, metres in the file, and the mesher quotes a
        # radius against `size`; widths is what every rule here uses
        to_widths = 1.0 / (1000.0 * size)
        tip_r = self.k_mtip.value() * to_widths
        trunk_r = self.k_mtrunk.value() * to_widths
        # The room the second network claims is its THINNEST tube. A
        # tapered second network's trunk is thicker than that, and is
        # allowed closer than its own radius; claiming the trunk radius
        # everywhere would refuse every tip a fibre could have reached.
        fibre_r = self.W["second"]["m_tip_mm"].value() * to_widths
        n = self.second_count(final)
        (root, aim), (rootV, aimV) = self.second_roots()
        if root is None:
            return None
        p2 = self.net_params("second", n)
        # its OWN draft guides its final, under the same rule as the first
        # network's: measured not to work with two trees, so not there
        guide = None
        if (final and self.chk_guide2.isChecked()
                and not self.cap_mode("second")
                and self.draft_net2 is not None
                and not isinstance(self.draft_net2, (c2.JoinedNetwork,
                                                     c2.Cap2Network))):
            guide = self.draft_net2
        # The band is how far past the claim the price fades out, and it
        # is a statement about the GAPS BETWEEN THE FIRST NETWORK'S
        # VESSELS, so its unit is that network's own terminal spacing and
        # not the shape.
        #
        # Fixed at 0.020 widths it was wrong in the way this project has
        # been caught by twice already. On a dense first network the band
        # is then wider than the gaps, every edge in the shape is priced
        # near the maximum, and a field with no gradient prices nothing:
        # measured on the lung at 2,500 tips, avoidance was worth only
        # 1.6x against grown blind. Scaled to the gaps it has somewhere to
        # fall away to, which is what makes it a gradient at all.
        band = 0.6 * self.inlet_spacing_for(self.solve_terms(final))
        return dict(
            params=p2, price=self.k2_price.value(),
            tip_r=tip_r, trunk_r=trunk_r,
            margin=fibre_r * max(self.k2_clear.value(), 0.0),
            band=band, clearance=1.0,
            root=(None if root is None else tuple(root)),
            stem_dir=(None if aim is None else tuple(aim)),
            rootV=(None if rootV is None else tuple(rootV)),
            dirV=(None if aimV is None else tuple(aimV)),
            guide=guide, fibre_r=fibre_r, W=W)

    # ONE table, read in both directions.
    #
    # `collect` used to be a hand-written dict and there was nothing that
    # went the other way, because the widgets are built FROM the settings
    # at startup and never written to afterwards. A preset needs the other
    # direction, and a second hand-written list would drift from this one
    # the first time a control was added: the new control would save and
    # never load, silently, which is the worst way for this to fail.
    #
    # So both directions come from here, and `smoke_app6.py` asserts that
    # every key in DEFAULTS appears, so a control added without a line
    # here fails the test rather than half-working.
    #
    # kind is how the widget is read and written:
    #   knob   Knob.value / set_value
    #   spin   QSpinBox.value / setValue, cast to int
    #   combo  QComboBox.currentText / setCurrentText. NOTE that
    #          setCurrentText does NOTHING on a value the combo does not
    #          have, silently, so `apply_params` checks it took.
    #   check  QCheckBox.isChecked / setChecked
    # ------------------------------------------------------------------
    def _build_anim_tab(self, p):
        """The Animation tab, 22 September 2026.

        These sixteen controls were inside the export dialog until Joe
        said the controls had got complicated enough to deserve a tab of
        their own. Being panel controls now buys three things a dialog
        could not: they are in `_control_table`, so they ride in a preset
        like everything else; `slider_atlas.py --missing` walks them, so
        they cannot stay undocumented quietly; and they can be set and
        compared without opening an export.

        What stayed in the dialog is the FILE questions only: format,
        frames, size, speed and hold. Those are about the output and not
        about the animation.
        """
        panel = QWidget()
        col = QVBoxLayout(panel)
        col.setSpacing(8)

        g = QGroupBox("What to animate")
        f = form_layout(g)
        self.cb_what = QComboBox()
        # Short labels on purpose. A combo goes into the settings as its
        # TEXT, so a sentence here would be what a preset carries; and a
        # widget's minimum width is the widest thing in it, which is how
        # one unwrapped label once set the whole panel's width.
        self.cb_what.addItems(ANIM_WHAT)
        self.cb_what.setCurrentText(str(p.get("anim_what", ANIM_WHAT[0])))
        self.cb_what.setToolTip(
            "Growth reveals a FINISHED network from the root outwards, "
            "branch by branch. Two kinds of movement can be mixed into "
            "it, bend and crowding, and they are independent: either, "
            "both, or neither.\n\n"
            "Solver passes shows something that happens before any of "
            "that: the 24 reinforcement passes the progress bar counts, "
            "in which every terminal starts with its own separate route "
            "home and they gather into a tree. It is a picture of the "
            "program deciding where the vessels go, and it is the only "
            "one of the two that works for an artery and a vein.")
        # through _row, so the tooltip is on the LABEL as well as the
        # field: every other tab does that and Joe noticed this one did not
        self._row(f, "what to animate", self.cb_what, self.cb_what.toolTip())

        # Where a `terminals` box was until 27 September 2026 (request 43).
        # The animation used to grow a network of its own at that count,
        # and that network was never told where the tips go, so with tips
        # on the outline it quietly filled the whole shape instead. Joe
        # asked for the count to come from the Growth tab; the animation
        # now IS the network on screen, and this line says which one.
        self.lbl_anim_net = QLabel("")
        quiet(self.lbl_anim_net)
        self.lbl_anim_net.setWordWrap(True)
        self.lbl_anim_net.setMinimumWidth(1)
        self.lbl_anim_net.setToolTip(
            "The animation is of the network on screen: the draft, or the "
            "final once Render Final has run. Its size comes from the "
            "Grow section (Draft tips, or Tips for a final), and "
            "everything that shaped it comes too: where the tips go, the "
            "meander, the density painting.\n\n"
            "A big final makes a slow animation. To animate fewer tips, "
            "lower draft terminals and animate the draft.")
        f.addRow(self.lbl_anim_net)
        col.addWidget(g)

        g = QGroupBox("Growth")
        f = form_layout(g)
        self.k_ease = Knob(0.3, 3.0, float(p.get("anim_ease", 1.0)),
                           decimals=2, step=0.05,
                           hard_lo=-20.0, hard_hi=100.0)
        self.k_ease.setToolTip(
            "How the growth is spread over the frames. It changes WHEN "
            "things appear, never where.\n\n"
            "1 is even: the growing front travels at a steady rate from "
            "the trunk to the tips.\n\n"
            "Below 1 races out early and then dawdles over the fine "
            "twigs. Above 1 starts slowly near the trunk and rushes the "
            "twigs at the end. Most of a network IS twigs, so above 1 "
            "spends most of the animation on the big vessels.")
        self._row(f, "speed curve", self.k_ease, self.k_ease.toolTip())

        self.k_bend = Knob(0.0, 1.0, float(p.get("anim_bend", 0.0)),
                           decimals=2, step=0.05,
                           hard_lo=-20.0, hard_hi=100.0)
        self.k_bend.setToolTip(
            "How far a vessel is bent as it grows. Every vessel starts as a "
            "straight shoot carrying on from its parent, then swings into "
            "the angle it was solved at, so the growing edge of the network "
            "moves instead of appearing finished.\n\n"
            "0 is off, and with crowding also 0 the animation is exactly "
            "what this app drew before either setting existed. The "
            "finished network is the same whatever this is: only the way "
            "it gets there changes.")
        self._row(f, "bend as they grow", self.k_bend, self.k_bend.toolTip())

        self.k_settle = Knob(0.0, 0.6, float(p.get("anim_settle", 0.16)),
                             decimals=2, step=0.02,
                             hard_lo=-10.0, hard_hi=100.0)
        self.k_settle.setToolTip(
            "How long a vessel takes to swing into place, as a fraction of "
            "the whole growth. Small keeps the movement in a narrow band at "
            "the growing tips; large leaves whole limbs still settling while "
            "the network fills in around them.\n\n"
            "This adds frames: the animation runs on past the last tip so "
            "everything has come to rest at the end.\n\n"
            "It is NOT an off switch. At 0 a vessel snaps to its solved "
            "angle the instant it lands, but it still extends along its "
            "birth direction. Use bend for off.")
        self._row(f, "settling time", self.k_settle, self.k_settle.toolTip())

        self.k_stiff = Knob(0.2, 5.0, float(p.get("anim_stiff", 1.0)),
                            decimals=2, step=0.1, log=True,
                            hard_lo=-50.0, hard_hi=500.0)
        self.k_stiff.setToolTip(
            "Which vessels are free to BEND. A vessel resists by how much "
            "flow it carries, so the trunk never moves and the finest twigs "
            "swing the whole way.\n\n"
            "Higher is stiffer: only the very finest twigs move. Lower lets "
            "whole limbs swing. Crowding has its own version of this, "
            "called yield.")
        self._row(f, "stiffness", self.k_stiff, self.k_stiff.toolTip())

        self.k_spring = Knob(0.0, 3.0, float(p.get("anim_overshoot", 1.7)),
                             decimals=2, step=0.1,
                             hard_lo=-50.0, hard_hi=500.0)
        self.k_spring.setToolTip(
            "How far past its final angle a vessel swings before it comes "
            "back. 0 is a plain settle with no spring at all; higher "
            "overshoots further and rebounds.\n\n"
            "This was fixed at 1.7 until you asked for it.")
        self._row(f, "spring", self.k_spring, self.k_spring.toolTip())
        col.addWidget(g)

        g = QGroupBox("Crowding")
        f = form_layout(g)
        self.k_crowd = Knob(0.0, 3.0, float(p.get("anim_crowd", 0.0)),
                            decimals=2, step=0.1,
                            hard_lo=-100.0, hard_hi=1000.0)
        self.k_crowd.setToolTip(
            "How hard a vessel is shoved aside by what grows up around "
            "it. This is a DIFFERENT motion from bend, not more of it: "
            "bend is each branch against its own parent and neighbours "
            "move independently, while crowding is a field, so "
            "neighbouring branches lean away from a busy region "
            "together. Correlated movement is what reads as pressure "
            "rather than as wobble.\n\n"
            "0 is off. Both this and bend can be on at once.")
        self._row(f, "crowding", self.k_crowd, self.k_crowd.toolTip())

        self.cb_when = QComboBox()
        self.cb_when.addItems(ANIM_WHEN)
        self.cb_when.setCurrentText(str(p.get("anim_crowd_when",
                                              ANIM_WHEN[0])))
        self.cb_when.setToolTip(
            "WHEN the shoving happens.\n\n"
            "Swell measures the crowding really present, so the push "
            "starts at nothing, grows as the region fills in, and is let "
            "go at the end. That is a branch being shoved by what "
            "arrives after it.\n\n"
            "Fade is largest at the start and decays, so the network "
            "begins splayed and tightens, which is the same story "
            "backwards. It is here because it is a different look, not "
            "because it is right.")
        self._row(f, "when", self.cb_when, self.cb_when.toolTip())

        self.k_release = Knob(0.05, 1.0,
                              float(p.get("anim_crowd_release", 0.45)),
                              decimals=2, step=0.05,
                              hard_lo=-10.0, hard_hi=100.0)
        self.k_release.setToolTip(
            "For swell, the fraction of the run over which the shoving is "
            "let go. Small releases everything in a hurry at the end; "
            "large eases off over most of the animation.\n\n"
            "Whatever it is set to, the push reaches exactly zero on the "
            "last frame, so the finished network is still the one that "
            "was solved.")
        self._row(f, "release", self.k_release, self.k_release.toolTip())

        self.k_reach = Knob(0.5, 15.0,
                            float(p.get("anim_crowd_reach", 6.0)),
                            decimals=2, step=0.5,
                            hard_lo=0.0, hard_hi=500.0)
        self.k_reach.setToolTip(
            "How far crowding is felt, in terminal spacings. Small is "
            "local jostling between neighbouring twigs; large makes "
            "whole limbs lean apart.")
        self._row(f, "reach", self.k_reach, self.k_reach.toolTip())

        self.k_yield = Knob(0.0, 3.0,
                            float(p.get("anim_crowd_yield", 0.25)),
                            decimals=2, step=0.1,
                            hard_lo=-50.0, hard_hi=500.0)
        self.k_yield.setToolTip(
            "Which vessels are shoved. Same thick-pushes-thin rule as "
            "stiffness, on its own dial: higher spares the big vessels "
            "and moves only twigs, 0 moves every size alike.\n\n"
            "Below 0 inverts it and the trunk moves more than the twigs, "
            "which is wrong and worth seeing once.")
        self._row(f, "yield", self.k_yield, self.k_yield.toolTip())

        self.k_wall = Knob(0.0, 12.0,
                           float(p.get("anim_crowd_wall", 4.0)),
                           decimals=2, step=0.5,
                           hard_lo=-200.0, hard_hi=2000.0)
        self.k_wall.setToolTip(
            "How hard the OUTSIDE of the shape crowds, so that branches "
            "are pushed away from the edge instead of through it.\n\n"
            "Without this the density near the outline is all on one "
            "side, so the push points outward and vessels leave the "
            "shape and settle back in at the end. Measured on the lung "
            "at crowding 2: 8.2% of the drawn picture was outside the "
            "outline with no edge, 0.05% at 4, and it costs about 1% of "
            "the movement.\n\n"
            "Below 0 the edge pulls outward instead.")
        self._row(f, "edge pushes back", self.k_wall, self.k_wall.toolTip())
        col.addWidget(g)

        g = QGroupBox("Solver passes")
        f = form_layout(g)
        self.cb_clock = QComboBox()
        self.cb_clock.addItems(ANIM_CLOCK)
        self.cb_clock.setCurrentText(str(p.get("anim_pass_even",
                                               ANIM_CLOCK[0])))
        self.cb_clock.setToolTip(
            "A single trunk does nearly all of its rearranging in the "
            "first few passes: measured on the lung, the first pass-to-"
            "pass change carries half of all the movement and the last "
            "ten carry under one percent. One step per pass therefore "
            "spends most of the animation holding still.\n\n"
            "Paced by how much moves spreads the frames along the total "
            "movement instead, so the speed on screen stays even. An "
            "artery and a vein need it much less, because the two trees "
            "keep renegotiating for the whole run.")
        self._row(f, "pass pacing", self.cb_clock, self.cb_clock.toolTip())

        self.k_ink = Knob(0.01, 1.0, float(p.get("anim_pass_ink", 0.10)),
                          decimals=3, step=0.01,
                          hard_lo=0.0, hard_hi=100.0)
        self.k_ink.setToolTip(
            "How dark ONE path is drawn. Every terminal's route home is "
            "drawn as a single translucent line, so the thickness of a "
            "vessel is just how many routes run along it: nothing "
            "computes a width.\n\n"
            "That means the contrast depends on the terminal count, though "
            "less sharply than it sounds: measured on the lung, 0.1 reads "
            "well at 400 paths and is still legible at 3,800. Much past "
            "that, come down.")
        self._row(f, "ink per path", self.k_ink, self.k_ink.toolTip())

        self.k_pw = Knob(0.1, 3.0, float(p.get("anim_pass_width", 0.5)),
                         decimals=2, step=0.1,
                         hard_lo=0.0, hard_hi=500.0)
        self.k_pw.setToolTip(
            "How wide one path is drawn, in points on the page, the same "
            "unit the network widths use.")
        self._row(f, "path width", self.k_pw, self.k_pw.toolTip())
        col.addWidget(g)

        # ---- the file questions, which were a dialog until 23 September
        # 2026. Joe: "I would like to be able to change the frame rate
        # and the export dimensions without having to save an animation
        # file." A dialog you only meet on the way to a save cannot do
        # that, so these are controls now and the dialog is gone; Export
        # animation goes straight to the save box.
        g = QGroupBox("Frames and file")
        f = form_layout(g)
        self.cb_kind_out = QComboBox()
        self.cb_kind_out.addItems(ANIM_KIND)
        self.cb_kind_out.setCurrentText(str(p.get("anim_kind", ANIM_KIND[0])))
        self.cb_kind_out.setToolTip(
            "PNG sequence writes one file per frame into a folder you "
            "choose, which is what LightWave and a video editor want.\n\n"
            "Animated GIF writes one file that anything will play, at "
            "256 colours. It gets very large above about 2000 px wide; "
            "use PNG frames up there.\n\n"
            "The preview ignores this: it writes nothing either way.")
        self._row(f, "format", self.cb_kind_out, self.cb_kind_out.toolTip())

        self.sp_frames_out = QSpinBox()
        self.sp_frames_out.setRange(12, 1200)
        self.sp_frames_out.setSingleStep(12)
        self.sp_frames_out.setValue(int(p.get("anim_frames", 120)))
        self.sp_frames_out.setToolTip(
            "How many frames the animation is made of, for the preview "
            "and for the export alike.\n\n"
            "Bending or crowding adds a settling tail on top of this, so "
            "that the last tip has come to rest before the film ends. "
            "The line under these boxes says what the total comes to.")
        self._row(f, "frames", self.sp_frames_out,
                  self.sp_frames_out.toolTip())

        self.sp_px_out = QSpinBox()
        self.sp_px_out.setRange(200, 8000)
        self.sp_px_out.setSingleStep(200)
        self.sp_px_out.setValue(int(p.get("anim_px", 1600)))
        self.sp_px_out.setToolTip(
            "How wide each exported frame is, in pixels. The height "
            "follows the page, as it does for every other export.\n\n"
            "The PREVIEW is not drawn at this size. It picks its own "
            "width so that the whole animation fits in memory and can be "
            "replayed and scrubbed, which is why a preview is quicker "
            "than the export it stands for.")
        self._row(f, "width in pixels", self.sp_px_out,
                  self.sp_px_out.toolTip())

        self.sp_fps_out = QSpinBox()
        self.sp_fps_out.setRange(1, 60)
        self.sp_fps_out.setValue(int(p.get("anim_fps", 24)))
        self.sp_fps_out.setToolTip(
            "Frames per second. It is written into a GIF, it sets how "
            "long a PNG sequence runs for in an editor, and it is the "
            "speed the preview window plays at.\n\n"
            "Changing it while a preview is on screen takes effect at "
            "once: it is the clock, not the animation, so nothing has to "
            "be rendered again.")
        self._row(f, "frames per second", self.sp_fps_out,
                  self.sp_fps_out.toolTip())

        self.sp_hold_out = QSpinBox()
        self.sp_hold_out.setRange(0, 240)
        self.sp_hold_out.setValue(int(p.get("anim_hold", 24)))
        self.sp_hold_out.setToolTip(
            "Extra frames holding on the finished network at the end, so "
            "a loop pauses on the result instead of restarting the "
            "instant it arrives.\n\n"
            "A PNG sequence gets real duplicate frames, a GIF gets a "
            "longer last frame, and the preview simply holds its last "
            "one for as long.")
        self._row(f, "hold at end", self.sp_hold_out,
                  self.sp_hold_out.toolTip())

        self.chk_watch = QCheckBox("")
        self.chk_watch.setChecked(bool(p.get("anim_watch", True)))
        self.chk_watch.setToolTip(
            "While an export is being written, put each frame in the "
            "preview window as it is made, so a long one can be judged "
            "without waiting for the file.\n\n"
            "The growth animation hardly notices: the frame is drawn a "
            "second time at about a third the width, measured at 12 ms "
            "against the 200 ms a 1600 px frame costs to make, so about "
            "2 percent on the export.\n\n"
            "Solver passes cost more, about a sixth, because a frame "
            "there is hundreds of thousands of separate paths and "
            "drawing them costs much the same at any size. Turn this "
            "off for a long one.")
        self._row(f, "watch while writing", self.chk_watch,
                  self.chk_watch.toolTip())
        col.addWidget(g)

        self.lbl_anim = QLabel("")
        quiet(self.lbl_anim)
        self.lbl_anim.setWordWrap(True)
        col.addWidget(self.lbl_anim)
        col.addStretch(1)

        # None of these changes the picture on screen, so none of them
        # asks for a solve or a redraw. They are saved on a debounce
        # rather than on every step of a slider drag, which would be a
        # JSON write per pixel.
        self._anim_save = QTimer(self)
        self._anim_save.setSingleShot(True)
        self._anim_save.setInterval(400)
        self._anim_save.timeout.connect(self._save_anim)
        for w in (self.k_ease, self.k_bend, self.k_settle, self.k_stiff,
                  self.k_spring, self.k_crowd, self.k_release, self.k_reach,
                  self.k_yield, self.k_wall, self.k_ink, self.k_pw):
            w.changed.connect(self._anim_touched)
        for w in (self.cb_what, self.cb_when, self.cb_clock,
                  self.cb_kind_out):
            w.currentIndexChanged.connect(self._anim_touched)
        for w in (self.sp_frames_out, self.sp_px_out, self.sp_hold_out):
            w.valueChanged.connect(self._anim_touched)
        self.chk_watch.toggled.connect(self._anim_touched)
        # Speed is the one that reaches an open preview window: it is the
        # playback clock, so it can change what you are watching without
        # anything being rendered again.
        self.sp_fps_out.valueChanged.connect(self._anim_fps)
        self._anim_note()
        return panel

    @guarded
    def _anim_touched(self):
        self._anim_note()
        self._anim_save.start()

    @guarded
    def _save_anim(self):
        self.settings["params"] = self.collect()
        save_settings(self.settings)

    @guarded
    def _anim_fps(self, v=24):
        """Speed changed on the tab.

        A preview already on screen follows at once, without anything
        being rendered again, because frames per second is the playback
        clock and not the film. That is the whole reason this control
        was worth moving out of a dialog.
        """
        self._anim_touched()
        pl = getattr(self, "player", None)
        if pl is not None:
            pl.set_fps(int(v))

    def _anim_tail(self, frames):
        """The settling frames bending or crowding adds on top, which the
        solver animation never has. One place, because the estimate on
        the tab and the preview's memory budget must agree about how long
        the animation really is."""
        if self.cb_what.currentIndex() == 1:
            return 0
        if not (self.k_bend.value() or self.k_crowd.value()):
            return 0
        return na.tail_frames(int(frames), float(self.k_settle.value()))

    def _anim_note(self):
        """What the tab says about itself, under the boxes: what is being
        animated, and what the file will be. The second half was the
        export dialog's own summary line until 23 September 2026."""
        what = self.cb_what.currentIndex()
        if what == 1:
            first = ("Solver passes: the 24 reinforcement passes, grown "
                     "again from exactly what made the network on screen. "
                     "The Growth and Crowding boxes do not apply. This is "
                     "the one that works for an artery and a vein.")
        else:
            bits = []
            if self.k_bend.value():
                bits.append("bending")
            if self.k_crowd.value():
                bits.append("crowded")
            moving = (" and ".join(bits) if bits
                      else "a plain reveal, nothing moving sideways")
            first = (f"Growth: {moving}. The Solver passes box does not "
                     f"apply.")
        self.lbl_anim.setText(first + "\n" + self._anim_file_note())
        self.lbl_anim_net.setText(self._anim_subject_note())

    def _anim_subject(self):
        """The network an animation would be of, as (net, "draft" or
        "final", the terminal count it was grown at, its size in words),
        or None when there is none yet. Request 43: the animation is of
        the network ON SCREEN, so this is the one place that says which.

        The counts are read off the solve that made it, not the sliders,
        which can have moved since without asking for a solve: moving the
        terminals slider after a final does exactly that."""
        net, made = self.net, self._first_made
        if net is None or made is None or self.net_solved is None:
            return None
        which = "final" if made.get("final") else "draft"
        solved = self.net_solved
        if isinstance(solved, c2.JoinedNetwork):
            size = f"{solved.n_joins:,} capillary joins"
        elif isinstance(solved, c2.Cap2Network):
            size = f"{solved.n_paired:,} capillary beds"
        else:
            size = f"{solved.n_inlets:,} tips"
        return net, which, made.get("terms"), size

    def _anim_subject_note(self):
        s = self._anim_subject()
        if s is None:
            return ("The animation is of the network on screen, and there "
                    "is none yet.")
        _net, which, n, size = s
        slider = "tips" if which == "final" else "draft tips"
        grown = f", grown at {n:,} {slider}" if n else ""
        return f"Animates the {which} on screen{grown}: {size}."

    def _anim_file_note(self):
        """One line on what the export would be: frames, size, seconds."""
        frames = int(self.sp_frames_out.value())
        tail = self._anim_tail(frames)
        hold = int(self.sp_hold_out.value())
        total = frames + tail + hold
        px = int(self.sp_px_out.value())
        fps = max(int(self.sp_fps_out.value()), 1)
        size = f"{px} px wide"
        if self.domain is not None:
            try:
                lo, hi = self.view_box()
                a = float((hi[1] - lo[1]) / (hi[0] - lo[0]))
                size = f"{px} x {int(round(px * a))} px"
            except Exception:
                pass
        gif = self.cb_kind_out.currentIndex() == 1
        made = ("one .gif file" if gif
                else "one PNG per frame, in a folder you choose")
        extra = ([f"{tail} settling"] if tail else []) + \
               ([f"{hold} held"] if hold else [])
        note = (f"{total} frames"
                f"{' (' + ', '.join(extra) + ')' if extra else ''}"
                f" at {size}, {total / fps:.1f} seconds at {fps} fps: "
                f"{made}.")
        if gif and px > 2000:
            note += (" GIF is 256 colours and gets very large; PNG frames "
                     "are better above about 2000 px.")
        return note

    def _control_table(self):
        return [
            ("terminals", self.k_terms, "knob", int),
            ("draft_terminals", self.k_draft, "knob", int),
            ("detail", self.k_detail, "knob", float),
            ("stem_len", self.k_slen, "knob", float),
            ("bundle", self.k_bundle, "knob", float),
            ("trunk", self.k_trunkd, "knob", float),
            ("join_strength", self.k_hier, "knob", float),
            ("join_ratio", self.k_hratio, "knob", float),
            ("noise_amp", self.k_noise, "knob", float),
            ("straighten", self.k_str8, "knob", float),
            ("murray", self.k_murray, "knob", float),
            ("flow_var", self.k_fvar, "knob", float),
            ("stem_wiggle", self.k_swig, "knob", float),
            ("stem_bare", self.k_sbare, "knob", float),
            ("stem_join_penalty", self.k_stoll, "knob", float),
            ("seed", self.sp_seed, "spin", int),
            ("noise_seed", self.sp_nseed, "spin", int),
            ("trunk_pt", self.k_tw, "knob", float),
            ("tip_pt", self.k_tp, "knob", float),
            ("trunk_zone", self.k_zone, "knob", float),
            ("color_mode", self.cb_color, "combo", str),
            ("meander", self.k_mean, "knob", float),
            ("meander_scale", self.cb_mscale, "combo", str),
            ("meander_bends", self.k_mbends, "knob", float),
            ("meander_wavelength", self.k_mwave, "knob", float),
            ("cmap", self.cb_cmap, "combo", str),
            ("cost_strength", self.k_cost, "knob", float),
            ("cost_invert", self.chk_invert, "check", bool),
            ("tips_from", self.cb_tips, "combo", str),
            ("tips_canopy", self.k_canopy, "knob", float),
            ("tips_comb", self.k_comb, "knob", float),
            ("tips_background", self.k_bg, "knob", float),
            ("tips_tufts", self.sp_tufts, "spin", int),
            ("tips_tuft_size", self.k_tuft_size, "knob", float),
            ("tips_exchange", self.k_exch, "knob", float),
            ("grow_rounds", self.grp_grow, "check", bool),
            ("grow_front", self.k_gfront, "knob", float),
            ("grow_step", self.k_gstep, "knob", float),
            ("grow_stop", self.k_gstop, "knob", float),
            ("point_pattern", self.cb_lattice, "combo", str),
            ("jitter", self.k_jit, "knob", float),
            ("pad_pct", self.k_pad, "knob", float),
            ("show_outline", self.chk_outline, "check", bool),
            ("draw_layers", self.chk_draw_layers, "check", bool),
            ("layer_fill", self.k_layer_fill, "knob", float),
            ("show_grid", self.chk_grid, "check", bool),
            ("grid_fill", self.k_grid_fill, "knob", float),
            ("guide", self.chk_guide, "check", bool),
            ("net_kind", self.cb_kind_net, "combo", str),
            ("grow_in", self.cb_grow, "combo", str),
            ("cap_join", self.cb_join, "combo", str),
            ("lobule_gap", self.k_lob, "knob", float),
            ("cap_repel", self.k_repel, "knob", float),
            ("tip_toll", self.k_toll, "knob", float),
            ("smooth_strength", self.k_sstr, "knob", float),
            ("smooth_iters", self.k_sit, "knob", int),
            ("smooth_rings", self.k_srings, "knob", int),
            ("cap_blend_span", self.k_blend, "knob", float),
            ("m_size", self.k_msize, "knob", float),
            ("m_trunk_mm", self.k_mtrunk, "knob", float),
            ("m_tip_mm", self.k_mtip, "knob", float),
            ("m_tip_taper", self.k_mtaper, "knob", float),
            ("m_sides_trunk", self.sp_sides_trunk, "spin", int),
            ("m_sides_tip", self.sp_sides_tip, "spin", int),
            ("m_ring", self.k_mring, "knob", float),
            ("m_cap", self.cb_cap, "combo", str),
            ("m_z_radius", self.k_mzr, "knob", float),
            ("m_z_depth", self.k_mzd, "knob", float),
            ("m_z_noise", self.k_mzn, "knob", float),
            ("m_z_noise_scale", self.k_mzns, "knob", float),
            ("m_z_blend", self.k_mzb, "knob", float),
            ("m_z_image_amount", self.k_mzi, "knob", float),
            ("m_segments", self.sp_segments, "spin", int),
            ("m_morphs", self.chk_morphs, "check", bool),
            ("m_morph_scale", self.k_morph_scale, "knob", float),
            ("m_morph_uniform", self.k_morph_uniform, "knob", float),
            ("m_uv_tree", self.chk_uv_tree, "check", bool),
            ("m_tree_order", self.cb_tree_order, "combo", str),
            ("m_tree_alt", self.cb_tree_alt, "combo", str),
            ("m_v_mode", self.cb_vmode, "combo", str),
            ("m_canvas", self.chk_canvas, "check", bool),
            ("m_format", self.cb_format, "combo", str),
            ("m_sketch", self.cb_sketch, "combo", str),
            ("m_steady", self.chk_steady, "check", bool),
            ("m_side_fade", self.chk_side_fade, "check", bool),
            ("m_grown", self.chk_grown, "check", bool),
            ("m_tree_maps", self.chk_tree_maps, "check", bool),
            ("m_surface", self.ed_surface, "text", str),
            ("m_sep", self.cb_sep, "combo", str),
            ("m_sep_outside", self.cb_sep_out, "combo", str),
            ("m_sep_gap_mm", self.k_sep_gap, "knob", float),
            ("m_sep_ease", self.k_sep_ease, "knob", float),
            # ---- the Animation tab. In the table like everything else,
            # so a preset carries them and the atlas walk sees them.
            ("anim_what", self.cb_what, "combo", str),
            ("anim_ease", self.k_ease, "knob", float),
            ("anim_bend", self.k_bend, "knob", float),
            ("anim_settle", self.k_settle, "knob", float),
            ("anim_stiff", self.k_stiff, "knob", float),
            ("anim_overshoot", self.k_spring, "knob", float),
            ("anim_crowd", self.k_crowd, "knob", float),
            ("anim_crowd_when", self.cb_when, "combo", str),
            ("anim_crowd_release", self.k_release, "knob", float),
            ("anim_crowd_reach", self.k_reach, "knob", float),
            ("anim_crowd_yield", self.k_yield, "knob", float),
            ("anim_crowd_wall", self.k_wall, "knob", float),
            ("anim_pass_even", self.cb_clock, "combo", str),
            ("anim_pass_ink", self.k_ink, "knob", float),
            ("anim_pass_width", self.k_pw, "knob", float),
            # the file questions, a dialog until 23 September 2026
            ("anim_kind", self.cb_kind_out, "combo", str),
            ("anim_frames", self.sp_frames_out, "spin", int),
            ("anim_px", self.sp_px_out, "spin", int),
            ("anim_fps", self.sp_fps_out, "spin", int),
            ("anim_hold", self.sp_hold_out, "spin", int),
            ("anim_watch", self.chk_watch, "check", bool),
            ("second_on", self.grp_two, "check", bool),
            ("second_amount", self.k2_terms, "knob", float),
            ("second_price", self.k2_price, "knob", float),
            ("second_clear", self.k2_clear, "knob", float),
        ] + [
            # The second network's own copy of every control above that a
            # network owns, named second_<the same key>. Generated from
            # the registry the Second tab was built into, so a control
            # added there cannot be forgotten here.
            ("second_" + k, w, self._kind_of(w), self._cast_of(k, w))
            for k, w in self.W["second"].items()
        ]

    @staticmethod
    def _kind_of(w):
        if isinstance(w, Knob):
            return "knob"
        if isinstance(w, QSpinBox):
            return "spin"
        if isinstance(w, QComboBox):
            return "combo"
        return "check"

    @staticmethod
    def _cast_of(key, w):
        """int for the counts the main table casts to int, float for every
        other knob."""
        if isinstance(w, Knob):
            return int if key in ("smooth_iters", "smooth_rings") else float
        return int if isinstance(w, QSpinBox) else (
            str if isinstance(w, QComboBox) else bool)

    @staticmethod
    def _get(w, kind, cast):
        if kind == "knob":
            return cast(w.value())
        if kind == "spin":
            return int(w.value())
        if kind == "combo":
            return w.currentText()
        if kind == "text":
            return w.text()
        return bool(w.isChecked())

    def collect(self):
        out = {k: self._get(w, kind, cast)
               for k, w, kind, cast in self._control_table()}
        # Derived, and kept because the engines and older settings files
        # read them. They are outputs of the point pattern combo, not
        # controls of their own, so they are not in the table.
        out["fast_sample"] = out["point_pattern"] != DART
        out["lattice"] = ("square" if out["point_pattern"] == "Square"
                          else "hex")
        out["cap_colours"] = dict(self.colours)
        out["second_cap_colours"] = dict(self.colours2)
        out["second_name"] = self.second_label()
        self._show_preset(out)
        self._note_change()
        return out

    def apply_params(self, p):
        """Push a saved dict back into the live widgets.

        Signals are blocked throughout and ONE solve is asked for at the
        end. Without that, setting seventy controls queues seventy solves,
        and the ones that change the network kind or the tips mode also
        throw the network away mid-flight.

        Returns a list of complaints, which the caller shows. It does not
        raise: a preset from a newer version with a value this build has
        never heard of should load everything it can and say what it
        could not, rather than refusing the lot.
        """
        notes = []
        # a preset from before the Second tab gets the controls its second
        # network was really grown with; see migrate_second
        p = migrate_second(p, live=self.collect())
        # A preset from before version 7 has no trunk exclusion zone, and
        # the network it was saved with had none. So a missing zone is 0,
        # not "leave the slider where it is", or loading an old preset
        # with the zone on would grow a different network from the one it
        # was saved with. The same fall-back-to-what-the-old-code-did rule
        # as `migrate_second`.
        p = dict(p)
        p.setdefault("trunk_zone", 0.0)
        p.setdefault("second_trunk_zone", 0.0)
        # A preset from before the Layers box was drawn with neither
        # layer, so a missing key is off and not "leave the box as it is".
        # Same rule as the zone above: fall back to what the OLD code did.
        p.setdefault("draw_layers", False)
        p.setdefault("show_grid", False)
        # A preset from before tips could be grown had them scattered.
        p.setdefault("grow_rounds", False)
        # A preset from before the layers were separated was exported
        # with them together, so a missing key is Off. One made with the
        # crossing lift that separation replaced cannot be reproduced,
        # and says so rather than quietly exporting something else.
        p.setdefault("m_sep", "Off")
        # before `outside` existed, arteries were always outside
        p.setdefault("m_sep_outside", "Arteries")
        if "m_sep_gap_mm" not in p and "m_sep_gap" in p:
            p["m_sep_gap_mm"] = sep_gap_mm(p)
        if p.get("m_weave", "Pass through") != "Pass through":
            notes.append(f"this preset lifted crossings ({p['m_weave']}); "
                         "that control is gone, and separation is off")
        table = self._control_table()
        widgets = [w for _k, w, _kind, _c in table]
        blocked = [(w, w.blockSignals(True)) for w in widgets]
        try:
            for k, w, kind, cast in table:
                if k not in p:
                    continue
                v = p[k]
                try:
                    if kind == "knob":
                        w.set_value(float(v))
                    elif kind == "spin":
                        w.setValue(int(v))
                    elif kind == "check":
                        w.setChecked(bool(v))
                    elif kind == "text":
                        w.setText(str(v))
                    else:
                        # setCurrentText on an unknown value does NOTHING,
                        # silently. This project has been bitten by that
                        # once already, so it is checked rather than hoped.
                        if k in ("color_mode", "second_color_mode"):
                            v = COLOR_MIGRATE.get(v, v)
                        if k in ("cap_join", "second_cap_join"):
                            v = JOIN_MIGRATE.get(v, v)
                        w.setCurrentText(str(v))
                        if w.currentText() != str(v):
                            notes.append(f"{k}: this build has no "
                                         f"{v!r}, left at "
                                         f"{w.currentText()!r}")
                except Exception as exc:
                    notes.append(f"{k}: {exc}")
            cols = p.get("cap_colours")
            if isinstance(cols, dict):
                # a preset from before the network chip drew in black, so
                # it must not inherit whatever colour is on the chip now
                self.colours["N"] = "#000000"
                self.colours.update({k: v for k, v in cols.items()
                                     if isinstance(v, str)})
            self.colours.pop("F", None)
            cols2 = p.get("second_cap_colours")
            if isinstance(cols2, dict):
                self.colours2 = dict(SECOND_COLOURS)
                self.colours2.update({k: v for k, v in cols2.items()
                                      if isinstance(v, str)})
            if isinstance(p.get("second_name"), str):
                self.ed_two_name.setText(p["second_name"])
        finally:
            for w, was in blocked:
                w.blockSignals(was)
        self._paint_colour_buttons()
        # the handful of widgets that gate others have to be re-run by
        # hand, because their signals were blocked on the way in
        self._kind_changed()
        self._pattern_changed()
        self._tips_changed()
        self._join_changed()
        self._sync_second()
        self._sync_3d()
        self._update_estimate()
        # The Animation tab's line describes what the tab says, and every
        # widget it reads was just set with its signals blocked, so it
        # would otherwise go on describing the preset before this one.
        self._anim_note()
        return notes

    # ---------------- presets ----------------
    #
    # A preset is the whole workbench: every control, the shape it was
    # pointed at, and that shape's trunk positions. The trunks matter and
    # are easy to forget: they are stored per SHAPE PATH, not in the
    # parameters, so a preset that carried only the sliders would give you
    # the right network in the wrong place.
    #
    # THE SHAPE IS ALWAYS SAVED, and the choice is made on LOAD instead.
    # Joe asked whether a tick box should decide it at save time; the
    # answer is no, because throwing the path away is the one thing you
    # cannot undo later, and at load time the question is a real one you
    # can answer with the preset in front of you. It is also only asked
    # when it is a question at all: if the preset points at the shape
    # already open, nothing is asked.
    PRESET_FILTER = "Netgrow preset (*.netgrow.json);;All files (*)"

    def preset_dir(self):
        """Where Save preset offers to put one: the content folder's
        presets/ in Joe's project, as always, and the user's own folder
        in a copy that has one, where the app's content is only read."""
        d = (CONTENT_DIR / "presets" if USER_DIR is None
             else USER_DIR / "presets")
        try:
            d.mkdir(parents=True, exist_ok=True)
        except Exception:
            return CONTENT_DIR
        return d

    def preset_open_dir(self):
        """Where Load preset opens: the same, except that a copy with a
        folder of its own opens on the presets that came with it until
        the user has saved one of theirs. Only looks: the user's folder
        is made when a preset is first saved there, not by a load."""
        if USER_DIR is None:
            return self.preset_dir()
        d = USER_DIR / "presets"
        if d.is_dir() and any(d.glob("*" + PRESET_EXT)):
            return d
        return CONTENT_DIR / "presets"

    def _preset_data(self):
        """The preset as a dict. Save preset writes it, and so does every
        export when "save a preset with each export" is ticked: one
        function, so the two cannot drift apart."""
        self._save_trunks()
        data = {
            "app": "netgrow_app8",
            "format": 1,
            "saved": time.strftime("%Y-%m-%d %H:%M"),
            "shape": self.shape_path,
            "params": self.collect(),
            "roots": {}, "roots_v": {}, "roots2": {}, "roots2_v": {},
        }
        inside = shape_in_content(self.shape_path)
        if inside:
            # one of the content folder's own shapes: found by this too
            # when the absolute path is not there (preset_shape)
            data["shape_in_content"] = inside
        # roots2 are the SECOND network's handles, kept the same way
        for key in ("roots", "roots_v", "roots2", "roots2_v"):
            got = self.settings.get(key, {}).get(self.shape_path)
            if got is not None:
                data[key][self.shape_path] = got
        return data

    @guarded
    def save_preset(self):
        stem = (Path(self.shape_path).stem if self.shape_path else "preset")
        fn, _ = QFileDialog.getSaveFileName(
            self, "Save preset", str(self.preset_dir() / f"{stem}.netgrow.json"),
            self.PRESET_FILTER)
        if not fn:
            return
        if not fn.endswith(".json"):
            fn += ".netgrow.json"
        data = self._preset_data()
        try:
            with open(fn, "w") as fh:
                json.dump(data, fh, indent=1)
        except Exception as exc:
            QMessageBox.warning(self, "Could not save", str(exc))
            return
        self._set_preset(fn, data["params"])
        self.status(f"saved preset {Path(fn).name}"
                    + ("" if self.shape_path else "  (no shape loaded)"))

    # A preset beside every export, when the box under the preset buttons
    # is ticked. The rule for its NAME, and for never writing over another
    # export's preset, is `place_export_preset`, beside EXPORT_EXT.
    def _export_snapshot(self, kind, **extra):
        """The preset for an export, taken BEFORE it writes, or None when
        the box is not ticked.

        Before, because the animation writes in a worker thread and the
        controls can go on moving while it does: a preset read at the end
        would hold whatever the panel said by then. The other four are
        quick, and all five taking it the same way keeps them one rule.
        """
        if not self.chk_auto_preset.isChecked():
            return None
        made = {"kind": kind}
        # Every export writes the network ON SCREEN, which is a draft or a
        # Final. Loading a preset always grows the draft, so the record
        # says which, for the load to tell you. The animations were the
        # exception until 27 September 2026, when each grew a network of
        # its own; since request 43 they are of the one on screen too.
        made["network"] = "final" if self._first_final else "draft"
        # A re-grow still to come, or under way, means the controls
        # are already newer than the picture being written.
        if ((self.worker is not None and self.worker.isRunning())
                or self.debounce.isActive() or self.debounce2.isActive()
                or self._pending is not None):
            made["settling"] = True
        if self.is3d and kind not in ("gif", "frames"):
            made["view3d"] = [float(self.view_az), float(self.view_el)]
        made.update(extra)
        return self._preset_data(), made

    def _export_preset(self, snap, written, ext, folder=None, **more):
        """Write the snapshot beside what an export wrote, and return a
        few words for its status line; "" when the box is off.

        `written` are the files, and the first one names the preset. The
        animation's PNG frames choose a FOLDER and never a name, so their
        preset goes inside it and is named after it:
        lung_growth/lung_growth.netgrow.json.
        """
        if snap is None:
            return ""
        data, made = snap
        made = dict(made, files=[Path(f).name for f in written], **more)
        if folder is not None:
            here, stem = Path(folder), Path(folder).name
        else:
            here = Path(written[0]).parent
            stem = os.path.splitext(Path(written[0]).name)[0]
        try:
            path, body = place_export_preset(data, made, here, stem, ext)
            with open(path, "w") as fh:
                json.dump(body, fh, indent=1)
        except Exception as exc:
            # The export itself worked. Saying so, rather than raising,
            # keeps a failed preset from reading as a failed export.
            return f"  ·  its preset was NOT saved: {exc}"
        return f"  ·  preset {path.name}"

    def _ask_about_shape(self, preset_name, shape):
        """Load the preset's shape too, or only its settings?

        Its own method so the headless test can answer it. Returns
        (want_shape, path) or None for cancel.
        """
        here = Path(shape)
        box = QMessageBox(self)
        if not here.exists():
            # The commonest thing that goes wrong with a saved path, and
            # worth offering to fix rather than merely reporting.
            box.setWindowTitle("The preset's shape has moved")
            box.setText(f"{preset_name} was made with {here.name}, and "
                        f"there is nothing at\n{here}")
            box.setInformativeText("Find it, or load the settings only and "
                                   "keep the shape you have?")
            first = box.addButton("Find it…",
                                  QMessageBox.ButtonRole.AcceptRole)
            only = box.addButton("Settings only",
                                 QMessageBox.ButtonRole.DestructiveRole)
        else:
            box.setWindowTitle("Load preset")
            box.setText(f"{preset_name} was made with {here.name}.")
            box.setInformativeText(
                "Load its shape too, or apply the settings to the shape "
                "you already have?")
            first = box.addButton("Load its shape",
                                  QMessageBox.ButtonRole.AcceptRole)
            only = box.addButton("Settings only",
                                 QMessageBox.ButtonRole.DestructiveRole)
            box.setDefaultButton(first)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        hit = box.clickedButton()
        if hit is only:
            return False, shape
        if hit is not first:
            return None
        if here.exists():
            return True, shape
        got, _ = QFileDialog.getOpenFileName(
            self, f"Find {here.name}", str(here.parent),
            "Shapes and meshes (*.svg *.png *.jpg *.jpeg *.obj *.lwo);;"
            "All files (*)")
        return (True, got) if got else None

    @guarded
    def load_preset(self):
        fn, _ = QFileDialog.getOpenFileName(
            self, "Load preset", str(self.preset_open_dir()),
            self.PRESET_FILTER)
        if not fn:
            return
        self._record_state()
        try:
            with open(fn) as fh:
                data = json.load(fh)
        except Exception as exc:
            QMessageBox.warning(self, "Could not read the preset", str(exc))
            return
        if not isinstance(data, dict) or "params" not in data:
            QMessageBox.warning(
                self, "Not a preset",
                f"{Path(fn).name} does not hold a params block, so it is "
                f"not a preset this application wrote.")
            return

        # The shape where this machine has it (preset_shape): the path as
        # saved when it is there, which is every preset made before 20
        # December 2026 on the Mac it was made on.
        saved_shape = data.get("shape")
        shape = preset_shape(data, fn)
        want_shape = False
        if shape and str(shape) != str(self.shape_path or ""):
            got = self._ask_about_shape(Path(fn).name, shape)
            if got is None:
                return
            want_shape, shape = got
        # the preset's own shape is the one already open
        same = (not want_shape and bool(shape)
                and str(shape) == str(self.shape_path or ""))

        # A preset saved beside an export says what it was made for. Put
        # back what that export used beyond the controls, BEFORE the solve
        # below, so a 3D view angle is already the one the solve draws.
        exports = data.get("exports")
        exports = ([e for e in exports if isinstance(e, dict)]
                   if isinstance(exports, list) else [])
        if exports:
            self._restore_export_state(exports)

        # The trunk positions go in FIRST. load_shape reads them back out
        # of the settings when it places the handles, so writing them
        # afterwards would leave the handles where the old shape had them.
        for key in TRUNK_KEYS:
            got = data.get(key)
            if isinstance(got, dict):
                # filed under the paths the preset names, as always; a
                # relative one, as the app's own presets have, means
                # nothing outside the preset and is not kept
                self.settings.setdefault(key, {}).update(
                    {k: v for k, v in got.items() if Path(k).is_absolute()})
                v = preset_trunk(got, saved_shape)
                if shape and shape != saved_shape and v is not None:
                    # found somewhere else, or named by its place in the
                    # content folder: carry the trunk to the path it
                    # has on this machine
                    self.settings[key][shape] = v
                elif shape and v is None and key in ("roots2", "roots2_v"):
                    # Saved with the second network's handle where it
                    # starts, so put it there and not where it was last
                    # dragged on this shape. The first network's two are
                    # in every preset of a flat shape.
                    self.settings[key].pop(str(shape), None)

        notes = self.apply_params(data["params"])
        if want_shape and shape:
            # after the parameters, because load_shape reads the tips mode
            # and the grow-in combo to decide how to read the file
            self.load_shape(str(shape))
        else:
            if same and not self.is3d and self.domain is not None:
                # The preset's shape is already open, so load_shape is not
                # called, and until 20 December 2026 nothing moved the
                # handles: the trunks went into the settings and the
                # network grew from wherever they were last dragged on
                # this shape. Joe's lung preset grew two different
                # networks that way. Placed now as loading the shape would.
                self._place_trunks()
                self._show_root()
            self.settings["params"] = self.collect()
            save_settings(self.settings)
            if self.domain is not None:
                self.solve(final=False)
        self._undo_name = f"Load Preset {Path(fn).name}"
        self._record_state()
        self._set_preset(fn, self.collect())
        made = data.get("saved", "")
        msg = f"loaded {Path(fn).name}" + (f", saved {made}" if made else "")
        if not want_shape and shape and not same:
            msg += "  ·  settings only, shape unchanged"
        if notes:
            msg += "  ·  " + "; ".join(notes[:3])
            if len(notes) > 3:
                msg += f" (+{len(notes)-3} more)"
        if exports:
            # The solve just started prints its own line within a second,
            # over this one, so what the export record has to say is also
            # kept for the end of that line: see on_done.
            said = self._exports_phrase(Path(fn).name, exports)
            msg += "  ·  " + said
            if self.worker is not None or self._pending is not None:
                self._load_note = said
        self.status(msg)

    def _restore_export_state(self, made):
        """What an export used beyond the controls: the PNG width, the
        animation dialog's settings and a 3D shape's view angle. Put back
        in the order they were made, so the latest of each wins; each one
        only fills in what its dialog will offer next time."""
        for e in made:
            if e.get("kind") == "png" and e.get("width_px"):
                self.settings["export_px"] = int(e["width_px"])
            if e.get("kind") == "psd" and e.get("width_px"):
                self.settings["export_psd_px"] = int(e["width_px"])
            anim = e.get("animation")
            if isinstance(anim, dict):
                self.settings.update({k: v for k, v in anim.items()
                                      if str(k).startswith("anim_")})
                # Since 23 September the file questions are CONTROLS, so
                # put them back on the tab as well. A preset written
                # since then carries them in its params too and
                # apply_params, which runs after this, sets the same
                # values again; one written before carries them only
                # here, and this is what keeps it working.
                self._apply_anim_file(anim)
            v = e.get("view3d")
            if isinstance(v, (list, tuple)) and len(v) == 2:
                self.view_az, self.view_el = float(v[0]), float(v[1])
                self.settings["view3d"] = [self.view_az, self.view_el]
        self._label_png_button()
        save_settings(self.settings)

    def _apply_anim_file(self, anim):
        """The five file settings from an export's own record, onto the
        tab. The format is read through `is_gif`, because a record
        written before 23 September 2026 holds an index."""
        for key, w in (("anim_frames", self.sp_frames_out),
                       ("anim_px", self.sp_px_out),
                       ("anim_fps", self.sp_fps_out),
                       ("anim_hold", self.sp_hold_out)):
            if key in anim:
                try:
                    w.setValue(int(anim[key]))
                except Exception:
                    pass
        if "anim_kind" in anim:
            self.cb_kind_out.setCurrentText(
                ANIM_KIND[1] if is_gif(anim["anim_kind"]) else ANIM_KIND[0])
        if "anim_watch" in anim:
            self.chk_watch.setChecked(bool(anim["anim_watch"]))

    @staticmethod
    def _exports_phrase(name, made):
        """One line on what a preset beside an export was made for."""
        files = [f for e in made for f in e.get("files", [])]
        s = f"{name} was made for " + ", ".join(files[:3])
        if len(files) > 3:
            s += f" (+{len(files) - 3} more)"
        # Loading always grows a DRAFT, and a picture of a Final is a
        # different network: denser, and guided by that draft. So say so;
        # Render Final then gives back the same network.
        if any(e.get("network") == "final" for e in made):
            s += ", from a FINAL render: press Render Final to match it"
        if any(e.get("settling") for e in made):
            s += (". It was exported while a re-grow was still under way, "
                  "so the picture may be from slightly older settings")
        return s

    # ---------------- loading ----------------
    def pick_shape(self):
        fn, _ = QFileDialog.getOpenFileName(
            self, "Load shape", str(CONTENT_DIR),
            "Shapes and meshes (*.svg *.png *.jpg *.jpeg *.obj *.lwo);;"
            "Flat shapes (*.svg *.png *.jpg *.jpeg);;"
            "3D meshes (*.obj *.lwo);;All files (*)")
        if fn:
            self.load_shape(fn)

    def load_shape(self, path):
        """Load a shape, and its targets if the file carries any.

        A MESH goes to `load_mesh` instead. Everything below this line is
        the flat path and is exactly what version 5 did.

        A one-colour SVG takes exactly the path version 4 took, so every
        existing drawing loads identically. Only a file with more than one
        colour in it goes through svg_layers, and then the biggest region
        becomes the shape and the rest become targets.
        """
        if str(path).lower().endswith(MESH_EXT):
            return self.load_mesh(path)
        tmp = None
        try:
            path = str(Path(path).resolve())
            self.is3d = False
            self.trunks3d = []
            self.mesh_report = ""
            self._shade = None
            self.net = self.draft_net = self.net2 = None
            self.net_solved = self.net2_solved = self.draft_net2 = None
            self.layers, self.shape_colour = [], None
            # the traced outlines belong to the drawing that is going
            # away: the keys are only unique inside one file
            self._rings = {}
            self._tuft_art = None
            if path.lower().endswith(".svg"):
                tmp = tempfile.TemporaryDirectory(prefix="netgrow_shape_")
                lays = tg.svg_layers(path, px_width=1600, out_dir=tmp.name)
                if len(lays) > 1:
                    self.layers = lays
                    big = next((L for L in lays if L.is_region), lays[0])
                    for L in lays:
                        L.role = "Shape" if L is big else "Target"
                    self.shape_colour = big.colour
                    mask = big.png
                else:
                    mask = os.path.join(tmp.name,
                                        Path(path).stem + "_mask.png")
                    ng.svg_to_mask_png(path, mask, px_width=1600)
            else:
                mask = path
            dom = ng.MaskDomain(mask, width=2.0)
            dom._boundary_px()
        except Exception as exc:
            if tmp is not None:
                tmp.cleanup()
            QMessageBox.warning(self, "Could not load shape", str(exc))
            return
        self._keep_shape_pictures(tmp)
        self._show_layers()
        if self.layers:
            # The drawing came with targets in it, so use them. Drawing a
            # second colour is a deliberate act; loading the file and
            # seeing no change would look broken, and it would look broken
            # in a way that is hard to guess at, since the combo would be
            # sitting on some mode left over from the last session.
            self.cb_tips.blockSignals(True)
            self.cb_tips.setCurrentText("The drawing's colours")
            self.cb_tips.blockSignals(False)
        # `is3d` and `domain` have to change together, and the domain
        # has to be in place before anything reads it. Clearing the
        # flag first left `area_W` reading a 3D shape by the flat
        # rules in the window between the two, and `_tips_changed`
        # does exactly that.
        self.is3d = False
        self.domain, self.shape_path = dom, path
        self._sync_3d()
        self._tips_changed()

        self.lbl_shape.setText(Path(path).name)
        self._place_trunks()
        self._show_root()
        self._update_estimate()
        self.settings["last_shape"] = path
        save_settings(self.settings)
        self.solve(final=False)

    def _place_trunks(self):
        """Put all four trunk handles on the flat shape in hand: where the
        settings have them for this shape, or where they start. Part of
        load_shape until 20 December 2026, and its own method since, so
        that loading a preset whose shape is already open puts the
        handles where the preset has them too."""
        dom, path = self.domain, self.shape_path
        _, W = self.area_W()
        deep = dom.inside_point()
        r = self.settings["roots"].get(path)
        if r:
            self.wA.place((r[0], r[1]), (r[2], r[3]), float(r[4]) * W)
            self.k_slen.set_value(float(r[4]))
        else:
            rA = dom.default_root()
            self.wA.place(rA, deep - rA,
                          max(self.k_slen.value(), 0.02) * W)
        rv = self.settings.get("roots_v", {}).get(path)
        if rv:
            self.wV.place((rv[0], rv[1]), (rv[2], rv[3]), float(rv[4]) * W)
        else:
            b = dom.boundary_points(0.04 * W)
            rV = b[int(np.argmax(np.linalg.norm(b - self.wA.root, axis=1)))]
            self.wV.place(rV, deep - rV, max(self.k_slen.value(), 0.02) * W)
        self.wA2.root = self.wV2.root = None
        self._place_second_handles()

    def _keep_shape_pictures(self, tmp):
        """Hold the folder the shape just loaded was drawn into, and delete
        the one before it.

        An SVG has to become pictures before anything can read it: one PNG
        per colour, and a mask as well for a one-colour file. Those are
        read again AFTER loading, by `_use_shape_layer` when a colour's
        role changes and by `_tips_target` on every solve aimed at the
        drawing's colours, so they have to live exactly as long as the
        shape does. Until 14 September 2026 they were written beside the
        SVG and rewritten on every load, which filled the shape folders
        with copies nothing ever read twice. A TemporaryDirectory also
        deletes itself when Python exits, so quitting needs nothing here.
        """
        old, self._shape_tmp = self._shape_tmp, tmp
        if old is not None and old is not tmp:
            old.cleanup()

    @guarded
    def load_mesh(self, path):
        """A 3D shape. The network grows inside the mesh or on its skin,
        and the trunk comes out of the file.

        The draggable handles cannot help here: they place a point in the
        plane of the picture, and a root has to sit on a surface in space.
        So a 3D shape takes its trunk from a two-point polygon in the file,
        which is the whole reason netgrow_solid reads them, and the handles
        hide. See SURFACES.md for which end of that polygon is the base:
        the one sticking out through the surface, so flipping it in
        Modeller changes nothing.
        """
        surface = self.cb_grow.currentText().startswith("On")
        try:
            path = str(Path(path).resolve())
            if surface:
                dom, tk, rep = nsd.load_surface(path)
            else:
                dom, tk, rep = nsd.load(path)
        except Exception as exc:
            QMessageBox.warning(self, "Could not load mesh", str(exc))
            # the mesh in hand is unchanged, so the grow combo must say
            # what it IS: a flat sheet refused as a volume left it
            # reading "Filling the shape" over a network on the skin
            if self.is3d:
                self.cb_grow.blockSignals(True)
                self.cb_grow.setCurrentIndex(
                    1 if self.is3d == "surface" else 0)
                self.cb_grow.blockSignals(False)
            return
        self.layers, self.shape_colour = [], None
        self._rings = {}
        self._tuft_art = None
        self._keep_shape_pictures(None)
        self._show_layers()
        self.is3d = "surface" if surface else "volume"
        self.domain, self.shape_path = dom, path
        self.mesh_report, self.trunks3d = rep, tk
        self._shade = None
        self.net = self.draft_net = self.net2 = None   # the old shape's
        self.net_solved = self.net2_solved = self.draft_net2 = None
        self.wA2.root = self.wV2.root = None
        self.lbl_shape.setText(Path(path).name)
        self.lbl_shape.setToolTip(rep)
        self._tips_changed()          # which greys out what a mesh lacks
        self._sync_3d()
        self._show_root()
        self._update_estimate()
        self.settings["last_shape"] = path
        save_settings(self.settings)
        self.solve(final=False)

    def _sync_3d(self):
        """Show what applies to the shape in hand and hide what does not."""
        on = bool(self.is3d)
        self._sync_sep()
        if hasattr(self, "lbl_skin_pts"):
            self._sync_density()
        if hasattr(self, "lbl_skin_pts2"):
            self._sync_second()
        for w in (self.cb_grow, self.lbl_grow):
            w.setEnabled(on)
        self.wA.set_visible(not on)
        self.wV.set_visible(not on and self.cap_mode())
        if on:
            n = len(self.trunks3d)
            if n:
                r = np.asarray(self.trunks3d[0][0], float)
                t = (f"trunk from the file, entering at "
                     f"({r[0]:.2f}, {r[1]:.2f}, {r[2]:.2f})")
                if n > 1:
                    r2 = np.asarray(self.trunks3d[1][0], float)
                    t += (f"\nvein trunk at ({r2[0]:.2f}, {r2[1]:.2f}, "
                          f"{r2[2]:.2f})")
                elif self.cap_mode():
                    t += "\nno second polygon, so the vein starts opposite"
            else:
                t = ("no two-point polygon in the file, so the trunk starts "
                     "at the top of the shape")
            # What the load found worth checking, where it will be read.
            # It used to be only in the tooltip over the shape's name, and
            # sphere_v002's "NOT CLOSED" and "BOTH ENDS ARE OUTSIDE" sat
            # there unseen while the solve blamed the detail ratio.
            warn = list(getattr(self.domain, "warnings", []) or [])
            # A skin trunk standing straight out has no run, so the trunk
            # length does nothing for it: not a fault, but worth a line.
            notes = list(getattr(self.domain, "notes", []) or [])
            if warn or notes:
                t = (html.escape(t).replace("\n", "<br>")
                     + "".join(f"<br>{html.escape(x)}" for x in notes)
                     + "".join(f"<br><span style='color:{warn_red()}'>"
                               "Check: "
                               f"{html.escape(w)}</span>" for w in warn))
            self.lbl_root.setText(t)
            self.lbl_root.setToolTip(
                "Where the trunk enters, in the mesh's own units, taken "
                "from the two-point polygon in the file."
                + ("\n\nIn red, what reading the mesh found worth checking. "
                   "The full report is in the tooltip over the shape's "
                   "name." if warn else ""))
        else:
            self.lbl_root.setText("drag the handles on the canvas")
            self.lbl_root.setToolTip("")
        self._hide_what_does_not_apply()

    @guarded
    def _grow_changed(self, *_):
        """Inside or on the skin. Only a mesh has the choice, and changing
        it means reading the file again as the other kind of shape."""
        if self.is3d and self.shape_path:
            self.load_mesh(self.shape_path)

    @guarded
    def _preview_changed(self, *_):
        self._shade = None
        self.redraw_only()

    def roots_3d(self):
        """(root, direction) for the artery and, in capillary mode, the
        vein. Taken from the file's two-point polygons, and falling back to
        the top of the shape aimed at its middle, which is what every
        domain here has always offered."""
        out = list(self.trunks3d)
        while len(out) < 2:
            r = self.domain.default_root()
            aim = self.domain.inside_point() - r
            if len(out) == 1:
                # a second trunk with nothing to say where it goes: put it
                # as far from the first as the shape allows, which is what
                # build_pair does when it is given only one root
                S = self.domain.S
                r = S[int(np.argmax(np.linalg.norm(S - out[0][0], axis=1)))]
                aim = self.domain.inside_point() - r
            out.append((np.asarray(r, float), np.asarray(aim, float)))
        return out

    @guarded
    def _use_shape_layer(self, colour):
        """Rebuild the domain from a different colour of the same file."""
        lay = next((L for L in self.layers if L.colour == colour), None)
        if lay is None:
            return
        try:
            dom = ng.MaskDomain(lay.png, width=2.0)
            dom._boundary_px()
        except Exception as exc:
            QMessageBox.warning(self, "Could not use that colour", str(exc))
            return
        self.domain, self.shape_colour = dom, colour
        for L in self.layers:
            L.role = self.colour_roles[L.colour].currentText()
        _, W = self.area_W()
        deep = dom.inside_point()
        rA = dom.default_root()
        self.wA.place(rA, deep - rA, max(self.k_slen.value(), 0.02) * W)
        b = dom.boundary_points(0.04 * W)
        rV = b[int(np.argmax(np.linalg.norm(b - self.wA.root, axis=1)))]
        self.wV.place(rV, deep - rV, max(self.k_slen.value(), 0.02) * W)
        # the second network's start is measured from the first's, which
        # just moved
        self._place_second_handles(saved=False)
        self._show_root()
        self.k_canopy.setEnabled(self._canopy_applies())
        self._update_estimate()
        self.fit_view()
        self.solve(final=False)

    def pick_cost(self):
        fn, _ = QFileDialog.getOpenFileName(
            self, "Load density painting", str(CONTENT_DIR),
            "Images (*.png *.jpg *.jpeg);;All files (*)")
        if fn:
            self.cost_path = fn
            self.lbl_cost.setText(Path(fn).name)
            self.queue()

    def clear_cost(self):
        self.cost_path = None
        self.lbl_cost.setText("none")
        self.queue()

    def _show_root(self):
        if self.is3d:
            # a 3D shape has no draggable root to report, and its trunk
            # label is written by _sync_3d from what the file carried
            self._sync_3d()
            return
        if self.wA.root is None:
            self.lbl_root.setText("drag the handles on the canvas")
            self.lbl_root.setToolTip("")
            return
        _, W = self.area_W() if self.domain is not None else (0, 1.0)
        # "artery trunk", not "artery": Joe could not tell what the numbers
        # were about. A single trunk is not necessarily an artery at all.
        first = "artery trunk" if self.cap_mode() else "trunk"
        t = (f"{first} ({self.wA.root[0]:.2f}, {self.wA.root[1]:.2f}) "
             f"length {self.wA.length() / W:.2f}")
        if self.cap_mode():
            t += (f"\nvein trunk ({self.wV.root[0]:.2f}, "
                  f"{self.wV.root[1]:.2f}) length {self.wV.length() / W:.2f}")
        self.lbl_root.setText(t)
        self.lbl_root.setToolTip(
            "Where each trunk starts, and how far it runs before anything "
            "may branch off it. The same thing the handles on the canvas "
            "show, as numbers you can write down.\n\n"
            "The page is 2 units wide with 0, 0 at its centre, so x runs "
            "from -1 at the left edge to 1 at the right. Length is a "
            "fraction of the page's longer side.")

    def _show_root2(self):
        """The Second tab's trunk line: the same numbers the first
        network's line shows, for the second network's own trunks."""
        if not hasattr(self, "lbl_root2"):
            return
        if self.is3d and self.domain is not None:
            n = max(len(self.trunks3d) - 2, 0)
            if n:
                t = (f"{n} trunk{'s' if n > 1 else ''} from the file's "
                     f"third and fourth two-point polygons")
            else:
                t = ("no third two-point polygon in the file, so it starts "
                     "at the point farthest from the first network's "
                     "trunks")
            self.lbl_root2.setText(t)
            return
        if self.wA2.root is None or self.domain is None:
            self.lbl_root2.setText("drag its handles on the canvas")
            return
        _, W = self.area_W()
        two = self.cap_mode("second")
        first = "artery trunk" if two else "trunk"
        t = (f"{first} ({self.wA2.root[0]:.2f}, {self.wA2.root[1]:.2f}) "
             f"length {self.wA2.length() / W:.2f}")
        if two and self.wV2.root is not None:
            t += (f"\nvein trunk ({self.wV2.root[0]:.2f}, "
                  f"{self.wV2.root[1]:.2f}) length "
                  f"{self.wV2.length() / W:.2f}")
        self.lbl_root2.setText(t)
        self.lbl_root2.setToolTip(
            "Where each of the second network's trunks starts, and how far "
            "it runs before anything may branch off it. Drag the handles on "
            "the canvas drawn in the second network's colours to move "
            "them. Same units as the first network's line in the Shape "
            "section.")

    def _save_trunks2(self):
        """The second network's handles, kept per shape exactly as the
        first network's are, and under the same guard: a 3D shape has no
        handles to keep."""
        if (not self.shape_path or self.domain is None or self.is3d
                or self.wA2.root is None or self.wV2.root is None):
            return
        _, W = self.area_W()
        for w, key in ((self.wA2, "roots2"), (self.wV2, "roots2_v")):
            d = w.direction()
            self.settings.setdefault(key, {})[self.shape_path] = [
                float(w.root[0]), float(w.root[1]),
                float(d[0]), float(d[1]), float(w.length() / W)]
        k = self.W["second"]["stem_len"]
        k.blockSignals(True)
        k.set_value(float(np.clip(self.wA2.length() / W, 0.0, 1.5)))
        k.blockSignals(False)
        save_settings(self.settings)
        self._note_change()

    @guarded
    def reset_trunks2(self):
        if self.is3d:
            self.status("a 3D shape takes the second network's trunks from "
                        "its third and fourth two-point polygons, so there "
                        "is nothing to reset")
            return
        if self.domain is None:
            return
        self._place_second_handles(saved=False)
        self._save_trunks2()
        self._show_root2()
        self.redraw_only()
        self.solve(final=False, second_only=True)

    # ---------------- canvas interaction ----------------
    def _widgets(self):
        if self.is3d:
            return []
        out = [self.wA, self.wV] if self.cap_mode() else [self.wA]
        if self.second_on():
            out += ([self.wA2, self.wV2] if self.cap_mode("second")
                    else [self.wA2])
        return out

    @guarded
    def on_press(self, ev):
        self._pan = None
        if ev.inaxes is not self.ax:
            return
        # Step 7: matplotlib's Pan mode is gone. Shift-drag or the middle
        # button moves the view anywhere; on a flat shape a plain drag
        # that misses the trunk handles does too, as in Blur Sharpen.
        # The modifier comes from Qt, for the reason given below.
        shift = bool(QApplication.keyboardModifiers()
                     & Qt.KeyboardModifier.ShiftModifier)
        if not ev.dblclick and (shift or ev.button == 2):
            self._start_pan(ev)
            return
        if self.is3d:
            # Turning the shape. The pending shaded pass is abandoned here
            # rather than left to finish: it takes a second or two on the
            # main thread, and a preview that stutters every time you grab
            # it is worse than one that never shades at all.
            self.shade_timer.stop()
            if ev.x is not None:
                self._orbit = (ev.x, ev.y, self.view_az, self.view_el)
            return
        for w in self._widgets():
            h = w.hit(ev)
            if h:
                self._drag = (w, h)
                self.status(f"moving the {w.name} "
                            f"{'tip' if h == 'tip' else 'root'}")
                return
        if ev.dblclick and ev.xdata is not None:
            # Photoshop's magnifier: the point you click stays where it is
            # and the picture grows around it. Option to shrink instead.
            #
            # The modifier is read from Qt rather than from the event.
            # Matplotlib fills event.key from key presses the CANVAS
            # received, so after a click in the control panel the canvas
            # has not seen the Option key go down and reports None: the
            # zoom then goes the wrong way and stays wrong until the
            # canvas is given focus again.
            mods = QApplication.keyboardModifiers()
            out = bool(mods & Qt.KeyboardModifier.AltModifier)
            self.zoom_about(ev.xdata, ev.ydata, 0.5 if out else 2.0)
        elif ev.button == 1:
            self._start_pan(ev)

    def _start_pan(self, ev):
        if ev.x is None:
            return
        self._pan = (ev.x, ev.y, self.ax.get_xlim(), self.ax.get_ylim())
        self.canvas.setCursor(Qt.CursorShape.ClosedHandCursor)

    @guarded
    def on_motion(self, ev):
        if self._pan is not None:
            if ev.x is None:
                return
            x, y, (x0, x1), (y0, y1) = self._pan
            bb = self.ax.bbox
            dx = (ev.x - x) * (x1 - x0) / max(bb.width, 1.0)
            dy = (ev.y - y) * (y1 - y0) / max(bb.height, 1.0)
            self.ax.set_xlim(x0 - dx, x1 - dx)
            self.ax.set_ylim(y0 - dy, y1 - dy)
            self._fitted = False
            self._show_zoom()
            self.canvas.draw_idle()
            return
        if self._orbit is not None:
            if ev.x is None:
                return
            x0, y0, az0, el0 = self._orbit
            self.view_az = (az0 + 0.45 * (ev.x - x0)) % 360.0
            # stop short of straight up: at the pole the horizontal
            # reference vanishes and the picture spins about nothing
            self.view_el = float(np.clip(el0 - 0.45 * (ev.y - y0),
                                         -88.0, 88.0))
            self.redraw_only()
            return
        if self._drag is None or ev.xdata is None:
            return
        w, h = self._drag
        if h == "root":
            w.move_root((ev.xdata, ev.ydata))
        else:
            w.move_tip((ev.xdata, ev.ydata))
        w.refresh()
        self.canvas.draw_idle()

    @guarded
    def on_release(self, ev):
        """Solve on release, not during the drag: a solve takes about a
        second, so following the mouse would only ever show stale pictures.
        The widget itself tracks live."""
        if self._pan is not None:
            self._pan = None
            self.canvas.unsetCursor()
            return
        if self._orbit is not None:
            self._orbit = None
            self.settings["view3d"] = [self.view_az, self.view_el]
            save_settings(self.settings)
            if self.cb_prev.currentText().endswith("shaded"):
                # a short wait, so a pause in the middle of turning the
                # shape does not start a shade you are about to throw away
                self.shade_timer.start(220)
            return
        if self._drag is None:
            return
        w, _ = self._drag
        self._drag = None
        if self.domain is not None:
            w.root = self.domain.snap_inside(w.root)
            w.refresh()
        if w in (self.wA2, self.wV2):
            # the second network's handle: the first network is untouched
            self._save_trunks2()
            self._show_root2()
            self.solve(final=False, second_only=True)
            return
        self._show_root()
        self._save_trunks()
        self.solve(final=False)

    def _save_trunks(self):
        if not self.shape_path or self.domain is None:
            return
        # NOTHING TO SAVE FOR A 3D SHAPE. It takes its trunk from a
        # two-point polygon in the file and the drag handles hide, so
        # either the widgets were never placed, in which case root is None
        # and this threw, or they still hold the LAST FLAT SHAPE's
        # positions, in which case it files those under the mesh's path as
        # coordinates that mean nothing.
        #
        # The guard was on there being a shape and a domain, which is not
        # the same question. Joe found it by pressing Save preset on his
        # own block, where the app had started on the mesh and the handles
        # had never been placed at all:
        #   TypeError: unsupported operand type(s) for -: 'NoneType' and
        #   'NoneType'
        if self.is3d or self.wA.root is None or self.wV.root is None:
            return
        _, W = self.area_W()
        d = self.wA.direction()
        self.settings["roots"][self.shape_path] = [
            float(self.wA.root[0]), float(self.wA.root[1]),
            float(d[0]), float(d[1]), float(self.wA.length() / W)]
        dv = self.wV.direction()
        self.settings.setdefault("roots_v", {})[self.shape_path] = [
            float(self.wV.root[0]), float(self.wV.root[1]),
            float(dv[0]), float(dv[1]), float(self.wV.length() / W)]
        self.k_slen.blockSignals(True)
        self.k_slen.set_value(float(np.clip(self.wA.length() / W, 0.0, 1.5)))
        self.k_slen.blockSignals(False)
        save_settings(self.settings)
        self._note_change()

    @guarded
    def reset_trunks(self):
        if self.is3d:
            self.status("a 3D shape takes its trunk from a two-point "
                        "polygon in the file, so there is nothing to reset")
            return
        """Artery at the shape's default root, vein at the point of the
        outline farthest from it, both aimed at the deep interior."""
        if self.domain is None:
            return
        _, W = self.area_W()
        L = max(self.k_slen.value(), 0.02) * W
        deep = self.domain.inside_point()
        rA = self.domain.default_root()
        b = self.domain.boundary_points(0.04 * W)
        rV = b[int(np.argmax(np.linalg.norm(b - rA, axis=1)))]
        self.wA.place(rA, deep - rA, L)
        self.wV.place(rV, deep - rV, L)
        self.redraw_only()
        self._show_root()
        self._save_trunks()
        self.solve(final=False)

    @guarded
    @guarded
    def _pattern_changed(self, *_):
        """Dart throwing has no lattice, so there is nothing for jitter to
        nudge the points off. Grey it out rather than leaving a control
        that quietly does nothing."""
        self._sync_density()
        self.queue()

    # What the Density box says on a SKIN, where it is not read at all.
    SKIN_POINTS = ("On a surface, point pattern and jitter do nothing: the "
                   "points are sprinkled over the mesh's triangles and "
                   "thinned to the spacing, so there is no lattice to "
                   "choose or nudge.")

    def _skin_points_label(self):
        lab = QLabel(self.SKIN_POINTS)
        quiet(lab)
        lab.setWordWrap(True)
        lab.setMinimumWidth(1)
        lab.setVisible(False)
        return lab

    def _sync_density(self):
        """Point pattern and jitter for the main network: jitter off for
        dart throwing, and both off on a SKIN, where neither is read.

        Measured 18 September 2026 on a sphere's skin: every change of
        either started a solve that returned the identical network, bit
        for bit, so Joe reported them as the controls that do not
        recalculate. `SurfaceDomain.scatter` takes neither; inside a mesh
        and on a flat shape both work. Greyed with a line saying why,
        which is this app's rule for a control that does nothing."""
        skin = self.is3d == "surface"
        self.cb_lattice.setEnabled(not skin)
        self.k_jit.setEnabled(not skin
                              and self.cb_lattice.currentText() != DART)
        self.lbl_skin_pts.setVisible(skin)

    @guarded
    def _join_changed(self, *_):
        """The three smoothing controls only do anything in the Smoothed
        style; grey them out elsewhere rather than leave sliders that
        quietly have no effect."""
        on = self.cb_join.currentText() == "Smoothed"
        for k in (self.k_sstr, self.k_sit, self.k_srings):
            k.setEnabled(on)
        self.queue()

    def _kind_changed(self, *_):
        """Switching kind invalidates the current network: the two engines
        return different objects and the drawing code branches on type."""
        on = self.cap_mode()
        self.grp_cap.setEnabled(on)
        self._sync_sep()
        self.wV.set_visible(on)
        self.cb_color.setEnabled(not on)
        self.cb_cmap.setEnabled(not on)
        self._color_mode_changed(redraw=False)
        self.k_blend.setEnabled(on)
        for b in self.col_btn.values():
            b.setEnabled(on)
        # the guide is measured NOT to work with two trees; see its tooltip
        self.chk_guide.setEnabled(not on)
        self.net = None
        self.net_solved = None
        self.draft_net = None
        self.net2 = self.net2_solved = self.draft_net2 = None
        self._show_root()
        self._tips_changed()
        # Version 8: only for a switch made while the window is showing.
        # At load it scrolled Growth to its bottom before you saw it,
        # hidden in app 7 because that opened on Shape, and plain to see
        # once Growth is a section that can be open at start.
        if on and hasattr(self, "scroll_growth") and self.isVisible():
            # Scroll the group the switch just woke up into view, so it is
            # waiting there when you go and look. Do NOT change tabs: in
            # version 4 the group was on the same tab and scrolling to it
            # was helpful, but pulling the whole panel out from under you
            # is not. Nothing moves the tabs except clicking a tab.
            self.scroll_growth.ensureWidgetVisible(self.grp_cap)
            # ensureWidgetVisible scrolls sideways too, which clips the
            # labels off the left edge; put the horizontal bar back
            self.scroll_growth.horizontalScrollBar().setValue(0)
        self._hide_what_does_not_apply()
        self.queue()

    @guarded
    def _smooth_toggled(self, *_):
        """Nothing re-grows: this is geometry for output, not a solve. But
        the shaded preview caches its tubes against the network, and the
        network has not changed, so the cache has to be dropped by hand or
        the picture keeps the old rings."""
        self._shade = None
        self._shade_net = None
        self.redraw_only()
        if self.is3d and self.cb_prev.currentText().endswith("shaded"):
            self.shade_timer.start(220)

    def bulk_ratio(self):
        """Tube volume of the second network over the first's.

        The COUNT is what you set and the BULK is what you see, and they
        are not the same number: thicker vessels fill more space than
        fewer vessels save. Measured on Joe's block, halving the vessel
        count and thickening them left the collagen count untouched and
        still moved this from 0.30 to 0.18. So it is reported rather than
        assumed.
        """
        if self.net is None or self.net2 is None:
            return None
        W = self._domain_W()
        k = W / max(self.k_msize.value(), 1e-9)

        def bulk(net, tip_mm, trunk_mm):
            a, b, r = nav.segments_of(net)
            L = np.linalg.norm(b - a, axis=1)
            tp, tr = tip_mm / 1000.0 * k, trunk_mm / 1000.0 * k
            R = ng.taper(r, tp, tr)
            return float((np.pi * R * R * L).sum())

        try:
            WS = self.W["second"]
            v1 = bulk(self.net, self.k_mtip.value(), self.k_mtrunk.value())
            v2 = bulk(self.net2, WS["m_tip_mm"].value(),
                      WS["m_trunk_mm"].value())
        except Exception:
            return None
        return None if v1 <= 0 else v2 / v1

    def _report_second(self):
        """The line under the Second network box: the bulk ratio actually
        achieved, and what the keep-out did."""
        if self.net2 is not None:
            br = self.bulk_ratio()
            bit = "" if br is None else (
                f"{self.second_label()} is {br:.2f}x the first network by "
                f"bulk.  ")
            self.lbl_two.setText(bit + self.note2)
        else:
            self.lbl_two.setText(self.note2)

    @guarded
    def _second_toggled(self, *_):
        """Turning the second network off must also throw the one in hand
        away, or it keeps drawing and keeps exporting after the box is
        clear. Turning it on grows the second network only: the first one
        in hand is exactly what it would be grown as again."""
        self._sync_second()
        if not self.second_on():
            self.net2 = self.net2_solved = self.draft_net2 = None
            self.note2 = ""
            self.lbl_two.setText("")
            self._shade = None
            self.redraw_only()
            return
        if self.wA2.root is None:
            self._place_second_handles()
        self._show_root2()
        self.queue2()

    @guarded
    def _second_size_changed(self, *_):
        """The second network's trunk radius, tip narrowing or sides. None
        of them grows anything: they change the tubes and the bulk."""
        self._shade = None
        self._report_second()
        self._queue_mesh_estimate()
        if self.is3d:
            self.redraw_only()
            if self.cb_prev.currentText().endswith("shaded"):
                self.shade_timer.start(220)

    @guarded
    def _sep_changed(self, *_):
        """The separation box. Nothing grows: only the tubes change, so
        the shaded preview is thrown away and built again, and the rows
        that mean nothing in the current mode are greyed."""
        self._sync_sep()
        self._shade = None
        self.settings["params"] = self.collect()
        save_settings(self.settings)
        self._queue_mesh_estimate()
        if self.is3d:
            self.redraw_only()
            if self.cb_prev.currentText().endswith("shaded"):
                self.shade_timer.start(220)

    def _sync_sep(self):
        """Grey what means nothing in the current mode, and say what the
        box will do with the network in hand. Not a slot: the widgets
        that gate it call it, and so does a preset being applied."""
        if not hasattr(self, "cb_sep"):
            return
        mode = SEPARATE[self.cb_sep.currentText()]
        self.k_sep_gap.setEnabled(mode != "off")
        self.cb_sep_out.setEnabled(mode != "off")
        self.k_sep_ease.setEnabled(mode == "branch")
        self._sep_note()

    def _sep_note(self, mesh=None):
        """Say what the separation box will do, or, after a build, what it
        did. It acts only on artery and vein, flat or on a skin."""
        if SEPARATE[self.cb_sep.currentText()] == "off":
            self.lbl_sep.setText("")
            return
        if not self.cap_mode():
            self.lbl_sep.setText("does nothing on a single trunk: there "
                                 "is only one tree")
            return
        if self.is3d and self.cb_grow.currentText() != "On its surface":
            self.lbl_sep.setText("does nothing inside a volume: there is "
                                 "no up to separate along, and the vessels "
                                 "already pass each other in depth")
            return
        sp = getattr(mesh, "separate", None) if mesh is not None else None
        if sp is None:
            out = self.cb_sep_out.currentText().lower()
            inn = "veins" if out == "arteries" else "arteries"
            self.lbl_sep.setText(f"{out} on the outside, {inn} on the "
                                 "inside" if self.is3d else
                                 f"{out} on +z, {inn} on -z")
            return
        # in the mesh's own units: millimetres on a flat board, the
        # source mesh's units on a skin
        unit, k = ("mm", 1000.0) if not self.is3d else ("units", 1.0)
        self.lbl_sep.setText(
            f"gap {sp['gap'] * k:.3g} {unit}; vessel centres from "
            f"{sp['top'] * k:+.3g} to {sp['bottom'] * k:+.3g} {unit} "
            "off the middle")

    def queue2(self):
        """queue, for a control that only the SECOND network reads."""
        self.settings["params"] = self.collect()
        save_settings(self.settings)
        if self.domain is not None and self.second_on():
            self.debounce2.start()

    def reroll2(self):
        for sp in (self.sp_seed2, self.sp_nseed2):
            sp.blockSignals(True)
            sp.setValue(int(np.random.randint(0, 999999)))
            sp.blockSignals(False)
        self.queue2()

    @guarded
    def _kind2_changed(self, *_):
        """The second network switched between single trunk and artery and
        vein. The two engines return different objects, so the one in hand
        is thrown away, and only that one."""
        self.net2 = self.net2_solved = self.draft_net2 = None
        self._shade = None
        self._sync_second()
        self._show_root2()
        if (self.second_on() and hasattr(self, "scroll_second")
                and self.isVisible()):
            self.scroll_second.ensureWidgetVisible(self.grp_cap2)
            self.scroll_second.horizontalScrollBar().setValue(0)
        self.redraw_only()
        self.queue2()

    @guarded
    def _join2_changed(self, *_):
        self._sync_second()
        self.queue2()

    @guarded
    def _pattern2_changed(self, *_):
        self._sync_second()
        self.queue2()

    @guarded
    def _color_mode2_changed(self, *_):
        self._sync_second()
        self.redraw_only()

    def _sync_second(self):
        """Grey out whatever on the Second tab does nothing right now, the
        same rules the first network's controls follow: the whole tab when
        the second network is off, Capillaries unless it is artery and
        vein, the smoothing unless the join is Smoothed, jitter for dart
        throwing, and the colour chip unless it is drawn Solid."""
        if not hasattr(self, "grp2_boxes"):
            return
        on = self.second_on()
        two = self.cap_mode("second")
        for g in self.grp2_boxes:
            g.setEnabled(on)
        WS = self.W["second"]
        self.grp_cap2.setEnabled(on and two)
        smooth = self.cb_join2.currentText() == "Smoothed"
        for k in ("smooth_strength", "smooth_iters", "smooth_rings"):
            WS[k].setEnabled(smooth)
        skin = self.is3d == "surface"
        self.cb_lattice2.setEnabled(not skin)
        WS["jitter"].setEnabled(not skin
                                and self.cb_lattice2.currentText() != DART)
        self.lbl_skin_pts2.setVisible(skin)
        self.chk_guide2.setEnabled(not two)
        self.cb_color2.setEnabled(not two)
        self.cb_cmap2.setEnabled(not two)
        self.btn_col_net2.setEnabled(
            not two and self.cb_color2.currentText() == "Solid")
        WS["cap_blend_span"].setEnabled(two)
        for b in self.col_btn2.values():
            b.setEnabled(two)
        self._hide_what_does_not_apply()

    def _hide_what_does_not_apply(self):
        """Version 8, step 2b. HIDE what depends on what you are making: the
        kind of shape (flat, inside a mesh, on its skin) and the kind of
        network (one tree, or artery and vein), for the first network and
        the second. GREY what depends on a control beside it: that is
        left to the code that always did it (the smoothing greys with the
        join style, the tips sliders with where the tips go, and so on).
        Joe's rule, 18 December 2026, documentation/interface_proposal.md.

        Hidden is hidden only: every control keeps its value and its
        setting, a preset still carries it, and it comes back as it was
        when the shape or network brings it back. Each rule below names
        what the app itself already says about it, or the code that
        ignores it."""
        if not hasattr(self, "pages"):
            return
        two, two2 = self.cap_mode(), self.cap_mode("second")
        flat, skin = not self.is3d, self.is3d == "surface"
        volume = self.is3d == "volume"
        # Each rule says why, for the section's "?" (step 6): the
        # reason Joe would otherwise have had greyed on the panel.
        one, av, flat_only = "one tree only", "artery and vein only", "flat shapes only"
        skin_pts = "not on a skin, where the points come from the mesh"
        rules = [
            # Shape: grow inside or on the skin is a question only a mesh
            # asks (the 3D preview is on the View menu, greyed when flat)
            (self.cb_grow, not flat, "3D shapes only"),
            # where the tips go: background fills around one tree, the
            # exchange zone is where an artery meets a vein
            (self.k_bg, not two, one), (self.k_exch, two, av),
            # Grow: on a skin the points come from the mesh, so the point
            # pattern and jitter do nothing (the line under detail says so)
            (self.cb_lattice, not skin, skin_pts),
            (self.k_jit, not skin, skin_pts),
            # follow the draft: one tree only (artery and vein are always
            # grown fresh); grown in rounds it greys, beside its box
            (self.chk_guide, not two,
             "one tree only: artery and vein are always grown fresh"),
            # grow in rounds: flat shapes and one tree only (_grow_why);
            # its third reason, where the tips go, greys it as before
            (self.grp_grow, flat and not two, "flat shapes and one tree only"),
            # Draw: one tree has a colour or a colour map; artery and vein
            # have three colours and the fade between them
            (self.cb_color, not two, one), (self.cb_cmap, not two, one),
            (self.col_btn["A"], two, av), (self.k_blend, two, av),
            # the drawing's colour areas and the routing grid: flat only
            (self.chk_draw_layers, flat, flat_only),
            (self.grp_layers, flat, flat_only),
            # 3D export: the relief fakes depth a flat network lacks; a
            # network grown in a mesh has the real thing, and the mesher
            # ignores all of it there (netgrow_mesh.build, "Only for a
            # flat network")
            (self.k_mzr, flat, "flat shapes only: grown in a mesh, a "
             "network has real depth"),
            (self.box_relief, flat, "flat shapes only: grown in a mesh, a "
             "network has real depth"),
            # separating needs two trees, flat or on a skin (_sep_note)
            (self.box_sep, two and not volume,
             "artery and vein only, flat or on a skin"),
            # the second network, by its own kind
            (self.grp_cap2, two2, av),
            (self.W["second"]["cap_blend_span"], two2, av),
            (self.col_btn2["A"], two2, av),
            (self.chk_guide2, not two2, one), (self.cb_color2, not two2, one),
            (self.cb_cmap2, not two2, one),
            (self.cb_lattice2, not skin, skin_pts),
            (self.W["second"]["jitter"], not skin, skin_pts),
        ]
        for w, on, _why in rules:
            show_row(w, on)
        self._hidden_now = [(w, why) for w, on, why in rules if not on]
        changed = self.tabs.set_shown("capillaries", two)
        # both animations draw in the plane (_anim_job refuses a mesh)
        changed |= self.tabs.set_shown("animation", flat)
        for pg in self.pages.values():
            if pg.more is not None:
                pg.more.name_them()
        self.tabs.relayout()
        if changed:
            self.tabs.fit_soon()

    def cap_mode(self, which="main"):
        combo = self.cb_kind_net if which == "main" else self.cb_kind2
        return combo.currentText() == "Artery and vein"

    # ---------------- tips ----------------
    def _target_layers(self):
        """The layers the colour list has marked as targets."""
        return [L for L in self.layers
                if L.colour in self.colour_roles
                and self.colour_roles[L.colour].currentText() == "Target"]

    def _tips_target(self, final=True):
        """The target the Tips group is asking for, or None for the old
        behaviour of filling the shape.

        Everything here is netgrow_target; the app only decides which
        pieces to stack up and in what order. Thicken first, then
        background, because a background is a share of the target's OWN
        tips and thickening changes how many those are.
        """
        if self.domain is None:
            return None
        mode = self.cb_tips.currentText()
        self._tuft_art = None
        t = None
        if mode in self._tips_off():
            raise RuntimeError(self._tips_off()[mode])
        if mode == "The shape outline":
            t = tg.LineTarget.rim_of(self.domain)
        elif mode == "The drawing's colours":
            parts = [L.target(width=2.0) for L in self._target_layers()]
            if not parts:
                return None
            t = parts[0] if len(parts) == 1 else tg.MultiTarget(parts)
        elif mode == "Scattered tufts":
            _, W = self.area_W()
            r = self.k_tuft_size.value() * W
            t = tg.tufts(self.domain, count=int(self.sp_tufts.value()),
                         radius=r, seed=int(self.sp_seed.value()))
            # Where the tufts ACTUALLY landed, for the tuft layer to
            # draw. Taken here rather than worked out again at draw time
            # because `tufts` squeezes the gap until the count is met, so
            # asking a second time is asking a question, not reading an
            # answer. `thicken` and `with_background` below wrap the
            # target and would hide `centres`, which is the other reason.
            self._tuft_art = (np.asarray(t.centres, float).copy(), float(r))
        if t is None:
            return None
        if self.cap_mode() and self.k_exch.value() > 0:
            t = tg.thicken(t, self.domain, self.k_exch.value())
        t.approach(keepout=(self.k_canopy.value()
                            if self._canopy_applies(t) else 0.0),
                   comb=self.k_comb.value())
        share = self.k_bg.value() / 100.0
        if share > 0 and not self.cap_mode():
            t = tg.with_background(t, self.domain, share=share)
        # refinement is not a control: it exists to make a line target
        # affordable and there is no artistic reason to turn it off
        # at the count this solve is grown at: the ratio below is the same
        # at any count bar its last digit, and that digit still reached
        # the draft through the terminals slider
        isp = self.inlet_spacing_for(self.solve_terms(final))
        sp = isp / max(self.k_detail.value(), DETAIL_MIN)
        t.refine(ratio=max(sp / (isp / 2.0), 1.0),
                 band=max(0.18, 1.5 * self.k_canopy.value()))
        return t

    def _canopy_applies(self, t=None):
        """The band is for a THIN target and for ONE tree. On an area it
        makes the tree circle the target, and with two trunks it makes
        them go round it. Both measured; see TARGETS.md."""
        if self.cap_mode():
            return False
        mode = self.cb_tips.currentText()
        if mode == "Scattered tufts":
            return False
        if mode == "The drawing's colours":
            lays = self._target_layers()
            return bool(lays) and all(L.kind == "open stroke" for L in lays)
        return mode == "The shape outline"

    def _tips_why(self):
        """Why whichever sliders are greyed out are greyed out, in one
        line, on screen. Every reason here is a measurement; the tooltips
        carry the numbers."""
        mode = self.cb_tips.currentText()
        off = self._tips_off()
        grey = ""
        if off:
            grey = " " + " ".join(
                f"{k} is greyed out, because {v[0].lower()}{v[1:]}"
                for k, v in off.items())
        if mode == TIPS_FROM[0]:
            # this line sits UNDER the sliders it is about
            return ("The sliders above need somewhere for the tips to go. "
                    "Pick a target in tips come from and they wake up."
                    + grey)
        if self.cap_mode():
            return ("Artery and vein: use exchange zone depth. Canopy "
                    "depth and background both measured WORSE with two "
                    "trees, which is why they are off.")
        if mode == "The drawing's colours" and not self.layers:
            return ("This drawing has only one colour in it, so there is "
                    "no target to confine the tips to. Draw the target in "
                    "a second colour in the same file.")
        if not self._canopy_applies():
            return ("Canopy depth is off because this target is an AREA. "
                    "A patch has nothing to run along, and a band round "
                    "one makes the branches circle it instead of entering. "
                    "Exchange zone depth is for artery and vein.")
        return "Exchange zone depth is for artery and vein."

    def _tips_off(self):
        """{entry: why} for the tips-come-from entries the shape in hand
        cannot use. A mesh has no drawing's colours, which silently acted
        as Fill the shape; a CLOSED skin has no outline, and measured on a
        sphere 18 September 2026 artery and vein then failed with no
        terminal position inside the shape. Inside a mesh the outline is
        its skin, and works."""
        off = {}
        if self.is3d:
            off["The drawing's colours"] = (
                "Only a flat drawing has colours; a mesh has none.")
        if self.is3d == "surface" and self.domain is not None:
            n = getattr(self.domain, "_rim_edges", None)
            if n is None:
                n = len(self.domain.mesh.boundary_loops())
                self.domain._rim_edges = n
            if n == 0:
                off["The shape outline"] = (
                    "A closed surface has no outline: no open edge for the "
                    "tips to go on. Open a hole in the mesh to give it one.")
        return off

    def _sync_tips_items(self):
        """Grey out the entries the shape cannot use, and leave one that is
        selected for Fill the shape, the way loading a mesh always did for
        the drawing's colours."""
        off = self._tips_off()
        model = self.cb_tips.model()
        for i in range(self.cb_tips.count()):
            item = model.item(i)
            why = off.get(item.text(), "")
            item.setEnabled(not why)
            item.setToolTip(why)
        if self.cb_tips.currentText() in off:
            self.cb_tips.blockSignals(True)
            self.cb_tips.setCurrentText(TIPS_FROM[0])
            self.cb_tips.blockSignals(False)

    @guarded
    def _tips_changed(self, *_):
        self._sync_tips_items()
        mode = self.cb_tips.currentText()
        on = mode != "Fill the shape"
        self.wrap_colours.setVisible(mode == "The drawing's colours")
        self.wrap_tufts.setVisible(mode == "Scattered tufts")
        self.k_canopy.setEnabled(self._canopy_applies())
        # the comb works on any target, unlike the canopy band: it prices
        # the DIRECTION of travel rather than the fact of it, so a patch
        # and a field of tufts get combed ends too
        self.k_comb.setEnabled(on)
        self.k_bg.setEnabled(on and not self.cap_mode())
        self.k_exch.setEnabled(on and self.cap_mode())
        self.lbl_why.setText(self._tips_why())
        self._sync_grow()
        self.lbl_tufts.setText("")
        if mode == "Scattered tufts" and self.domain is not None:
            _, W = self.area_W()
            t = tg.tufts(self.domain, count=int(self.sp_tufts.value()),
                         radius=self.k_tuft_size.value() * W,
                         seed=int(self.sp_seed.value()))
            self.lbl_tufts.setText(
                f"{t.made} placed"
                + ("" if t.made >= t.asked
                   else f" of {t.asked} asked for: they will not fit at "
                        f"this size"))
        self._update_estimate()
        self.queue()

    def _show_layers(self):
        """Rebuild the per-colour role list after a shape is loaded."""
        while self.lay_colours.count():
            w = self.lay_colours.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        self.colour_roles = {}
        if not self.layers:
            self.lbl_layers = QLabel("load an SVG with more than one colour")
            quiet(self.lbl_layers)
            self.lbl_layers.setWordWrap(True)
            self.lay_colours.addWidget(self.lbl_layers)
            return
        for L in self.layers:
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 0, 0, 0)
            sw = QLabel("  ")
            sw.setFixedWidth(14)
            sw.setStyleSheet(f"background:{L.colour};border:1px solid #888")
            h.addWidget(sw)
            lab = QLabel(L.kind)
            quiet(lab)
            lab.setMinimumWidth(1)
            h.addWidget(lab, 1)
            cb = QComboBox()
            cb.addItems(["Shape", "Target", "Ignore"])
            cb.setCurrentText(L.role)
            cb.setMinimumWidth(1)
            cb.setToolTip(
                f"{L.colour}, read as a {L.kind}.\n\n"
                "Shape is where the branches may travel. Target is where "
                "the tips must land. Ignore leaves it out.\n\n"
                "What it was read AS is measured, not guessed: filling its "
                "holes grew it "
                f"{L.grew:.0f}x and eroding it took {L.half_px} pixels. "
                "In an Illustrator export a shape outline and a drawn line "
                "are both stroked paths, so they cannot be told apart any "
                "other way.")
            cb.currentTextChanged.connect(self._roles_changed)
            self.colour_roles[L.colour] = cb
            h.addWidget(cb)
            self.lay_colours.addWidget(row)

    def _set_role(self, colour, role):
        """Set a role combo without setting off another round of this."""
        cb = self.colour_roles.get(colour)
        if cb is None or cb.currentText() == role:
            return
        cb.blockSignals(True)
        cb.setCurrentText(role)
        cb.blockSignals(False)

    @guarded
    def _roles_changed(self, *_):
        """A colour became the shape, or stopped being it, so the domain
        may have to be rebuilt from a different layer.

        Exactly one colour is the shape at any moment. Naming a new one
        demotes the old one rather than leaving two, and clearing the last
        one puts it back, because a network with no shape has nowhere to
        grow.
        """
        want = [c for c, cb in self.colour_roles.items()
                if cb.currentText() == "Shape"]
        fresh = [c for c in want if c != self.shape_colour]
        if fresh:
            pick = fresh[0]
            for c in self.colour_roles:
                if c != pick:
                    self._set_role(c, "Target" if c in want else
                                   self.colour_roles[c].currentText())
            for c in want:
                if c != pick:
                    self._set_role(c, "Target")
            self._use_shape_layer(pick)
            return
        if not want and self.shape_colour in self.colour_roles:
            self._set_role(self.shape_colour, "Shape")
            self.status("something has to be the shape, so that colour "
                        "stays the shape")
        for L in self.layers:
            L.role = self.colour_roles[L.colour].currentText()
        self.k_canopy.setEnabled(self._canopy_applies())
        self._update_estimate()
        self.queue()

    def _watch_zoom(self):
        """Keep the zoom box in step with the view.

        Re-armed after every redraw, because ax.clear() drops the callback
        and the box then silently stops following the view.
        """
        cid = getattr(self, "_zoom_cid", None)
        if cid is not None:
            try:
                self.ax.callbacks.disconnect(cid)
            except Exception:
                pass
        self._zoom_cid = self.ax.callbacks.connect("xlim_changed",
                                                   self._show_zoom)

    def _fit_span(self):
        if self.domain is None:
            return None
        lo2, hi2 = self.view_box()
        return float(hi2[0] - lo2[0])

    def zoom_about(self, x, y, factor):
        """Scale the view about one point, so that point stays put."""
        s = 1.0 / float(factor)
        x0, x1 = self.ax.get_xlim()
        y0, y1 = self.ax.get_ylim()
        self.ax.set_xlim(x - (x - x0) * s, x + (x1 - x) * s)
        self.ax.set_ylim(y - (y - y0) * s, y + (y1 - y) * s)
        self._fitted = False
        self._show_zoom()
        self.canvas.draw_idle()

    # ---------------- the view bar (step 7) ----------------
    #
    # Blur Sharpen's, in place of matplotlib's toolbar: a View box to pick
    # or type a size, and minus and plus. The toolbar's Pan and Zoom were
    # MODES, and its Home, Back and Forward walked a view stack that only
    # heard about its own zooms; the wheel, double-click and dragging the
    # picture do all of it without a mode.

    ZOOM_ITEMS = ["Fit in window", "200%", "400%", "800%", "1600%"]
    ZOOM_TIP = ("View size: 100% is the whole page framed, the same as Fit "
                "in Window. Pick one, or type any percent and press "
                "Return.\nKeys: Cmd + and Cmd - zoom, Cmd 0 fits the "
                "window.\n\nOn the picture: roll the wheel to zoom about "
                "the pointer, double-click to zoom in about the point you "
                "click, Option double-click to zoom out. Drag the picture to "
                "move it; on a 3D shape a drag turns it, so hold Shift to "
                "move it.")

    def _view_bar(self, bar):
        self.zoom_combo = c = QComboBox()
        c.setEditable(True)
        c.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        c.addItems(self.ZOOM_ITEMS)
        c.setMinimumContentsLength(13)
        c.setFocusPolicy(Qt.FocusPolicy.ClickFocus)  # not the first focus
        c.setToolTip(self.ZOOM_TIP)
        c.activated.connect(lambda i: self.zoom_typed(c.itemText(i)))
        c.lineEdit().returnPressed.connect(
            lambda: self.zoom_typed(c.currentText()))
        self.btn_zoom_out = QPushButton("\u2212")
        self.btn_zoom_in = QPushButton("+")
        for b, f, tip in ((self.btn_zoom_out, 1 / 1.25, "Zoom out (Cmd -)"),
                          (self.btn_zoom_in, 1.25, "Zoom in (Cmd +)")):
            b.setFixedWidth(36)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, f=f: self.zoom_step(f))
        lab = QLabel("View")
        lab.setToolTip(self.ZOOM_TIP)
        bar.addWidget(lab)
        bar.addWidget(c)
        bar.addWidget(self.btn_zoom_out)
        bar.addWidget(self.btn_zoom_in)
        bar.addStretch()

    def zoom_percent(self):
        """The view size: 100 is the whole page framed."""
        fit = self._fit_span()
        if not fit:
            return None
        x0, x1 = self.ax.get_xlim()
        return 100.0 * fit / max(abs(x1 - x0), 1e-12)

    @guarded
    def zoom_typed(self, text):
        if text.strip().lower().startswith("fit"):
            self.fit_view()
            return
        m = re.search(r"\d+(\.\d+)?", text)
        if m and float(m.group()) > 0:
            self.set_zoom(float(m.group()))
        else:
            self._show_zoom()      # not a number: put back what it was

    def set_zoom(self, pct):
        """Go to pct percent, about the middle of the view."""
        now = self.zoom_percent()
        if not now:
            return
        pct = float(np.clip(pct, 1.0, 100000.0))
        x0, x1 = self.ax.get_xlim()
        y0, y1 = self.ax.get_ylim()
        self.zoom_about(0.5 * (x0 + x1), 0.5 * (y0 + y1), pct / now)

    @guarded
    def _show_zoom(self, *_):
        pct = self.zoom_percent()
        if pct is None or not hasattr(self, "zoom_combo"):
            return
        if self._fitted and abs(pct - 100.0) < 0.5:
            text = "Fit in window"
        else:
            text = f"{pct:.0f}%" if pct >= 10 else f"{pct:.1f}%"
        self.zoom_combo.setEditText(text)

    def on_scroll(self, ev):
        """Roll to zoom about the pointer."""
        if ev.inaxes is not self.ax or ev.xdata is None:
            return
        self.zoom_about(ev.xdata, ev.ydata,
                        1.25 if ev.button == "up" else 1 / 1.25)

    @guarded
    def fit_view(self):
        """Undo any zooming and frame the shape again."""
        if self.domain is None:
            return
        # A 3D shape's picture is in PROJECTED coordinates and its own
        # bounds are not: framing by those left the object a speck in the
        # corner, and the zoom box read 1% instead of 100%.
        if self.is3d:
            self._frame_3d(self.ax)
        else:
            self._frame(self.ax)
        self._fitted = True
        self._show_zoom()
        self.canvas.draw_idle()

    # ---------------- solving (one at a time) ----------------
    def queue(self):
        self.settings["params"] = self.collect()
        save_settings(self.settings)
        self._update_estimate()
        if self.domain is not None:
            self.debounce.start()

    def reroll(self):
        self.sp_seed.blockSignals(True)
        self.sp_nseed.blockSignals(True)
        self.sp_seed.setValue(int(np.random.randint(0, 999999)))
        self.sp_nseed.setValue(int(np.random.randint(0, 999999)))
        self.sp_seed.blockSignals(False)
        self.sp_nseed.blockSignals(False)
        self.queue()

    def solve(self, final=False, second_only=False):
        """Ask for a solve. `second_only` keeps the first network in hand
        and grows only the second one through it.

        A second-only request is only honoured when nothing about the
        FIRST network is waiting to happen, and it is quietly widened to a
        full solve otherwise. The order of those checks is the whole
        safety of it: a first network grown from stale settings, with a
        second one carefully fitted around it, is the one outcome here
        that would look right and be wrong.
        """
        if self.domain is None:
            return
        if second_only:
            if self.debounce.isActive():
                return          # a full solve is on its way and will do this
            if self._pending is not None and not self._pending_second:
                return          # ... or is queued already
            running = self.worker is not None and self.worker.isRunning()
            if running and not getattr(self.worker, "second_only", False):
                # the first network is being grown right now, from settings
                # newer than the one in hand: do that again, all of it
                second_only, final = False, self.worker.final
            elif self.net_solved is None or self._first_final is None:
                second_only = False
            else:
                final = self._first_final
        self.debounce.stop()
        self.debounce2.stop()
        if (final and not second_only
                and self.est_points(int(self.k_terms.value())) > POINTS_MAX):
            QMessageBox.warning(
                self, "Too dense",
                f"That would need more than {POINTS_MAX:,} routing points "
                f"and would likely exhaust memory.\n\nLower Tips, "
                f"or lower Path detail.")
            return
        self._pending = bool(final)
        self._pending_second = bool(second_only)
        if self.worker is not None and self.worker.isRunning():
            self.worker.cancel()          # the next one starts when it ends
            self.status("cancelling…")
            return
        self._start_pending()

    @guarded
    def _start_pending(self):
        if self._pending is None or self.domain is None:
            return
        final = self._pending
        second_only = self._pending_second
        self._pending = None
        self._pending_second = False
        if second_only:
            if self.net_solved is None:
                second_only = False
            else:
                try:
                    second = self.second_spec(final)
                except Exception as exc:
                    self.status(f"failed: the second network - {exc}")
                    return
                if second is None:
                    return
                w = Solver(self.domain, second["params"], None, None, None,
                           0.0, final, second=second, first=self.net_solved)
                w.done.connect(self.on_done)
                w.progress.connect(self.on_progress)
                w.failed.connect(self.on_failed)
                w.finished.connect(self._worker_finished)
                self._live.append(w)
                self.worker = w
                self.status("growing the second network…")
                w.start()
                return
        try:
            p = self.params_for(final)
            cost = self.cost_path
            if cost is not None:
                cost = ng.ImageField(cost, self.domain,
                                     invert=self.chk_invert.isChecked())
        except Exception as exc:
            self.status(f"failed: {exc}")
            return
        if self.is3d:
            (rA, dA), (rV, dV) = self.roots_3d()
            rA, dA, rV, dV = (tuple(rA), tuple(dA), tuple(rV), tuple(dV))
        else:
            rA = None if self.wA.root is None else tuple(self.wA.root)
            dA = None if self.wA.root is None else tuple(self.wA.direction())
            rV = None if self.wV.root is None else tuple(self.wV.root)
            dV = None if self.wV.root is None else tuple(self.wV.direction())
        guide = None
        if (final and self.chk_guide.isChecked() and not self.cap_mode()
                and self.draft_net is not None):
            guide = self.draft_net
        try:
            target = self._tips_target(final)
        except Exception as exc:
            self.status(f"failed: the tips target - {exc}")
            return
        try:
            second = self.second_spec(final)
        except Exception as exc:
            self.status(f"failed: the second network - {exc}")
            return
        w = Solver(self.domain, p, rA, dA, cost, self.k_cost.value(), final,
                   rootV=rV, dirV=dV, guide=guide, terminals=target,
                   second=second)
        w.terms = self.solve_terms(final)
        w.done.connect(self.on_done)
        w.progress.connect(self.on_progress)
        w.failed.connect(self.on_failed)
        w.finished.connect(self._worker_finished)
        self._live.append(w)              # never let Qt collect a live thread
        self.worker = w
        self.btn_final.setEnabled(not final)
        self.status("rendering final…" if final else "drafting…")
        w.start()

    def _worker_finished(self):
        w = self.sender()
        if w is not None:
            w.wait(5000)
            if w in self._live:
                self._live.remove(w)
        if self.worker is w:
            self.worker = None
            self.btn_final.setEnabled(True)
        self._start_pending()

    def on_progress(self, i, n, final):
        # A growth in rounds reports once a ROUND, with the count running
        # up as the shape fills, so "pass 12/24" would be wrong about what
        # is happening; say how much is fed instead.
        w = self.worker
        if (w is not None and getattr(w, "phase", "first") == "first"
                and getattr(w.params, "grow", False)):
            self.status(f"{'final' if final else 'draft'}: growing in "
                        f"rounds, {100 * min(i / max(n, 1), 1.0):.0f}% fed",
                        progress=True)
            return
        self.status(f"{'final' if final else 'draft'}: pass {i}/{n}",
                    progress=True)

    def on_failed(self, msg):
        self.btn_final.setEnabled(True)
        self.status(f"failed: {msg}" + self._mesh_warning_clause())

    def _mesh_warning_clause(self):
        """What the mesh load found, to stand beside a failure. The engine
        can say a trunk is cut off; only the file can say why the trunk
        was put there, so a failed solve on a mesh repeats this."""
        warn = (getattr(self.domain, "warnings", []) or []) if self.is3d \
            else []
        return ("  Also in this mesh: " + "; ".join(warn) + ".") if warn \
            else ""

    def meander_params(self, which="main"):
        def v(k):
            return self.nv(which, k)
        return mdr.MeanderParams(
            amount=float(v("meander")),
            scale_by=("radius" if v("meander_scale") == "Radius"
                      else "length"),
            wiggles=float(v("meander_bends")),
            wavelength=float(v("meander_wavelength")),
            seed=int(v("noise_seed")))

    def _meandered(self, net, which="main"):
        """The network as drawn. At amount 1.0 this is the solver's own
        object, unchanged and not even copied, so the meander being off
        runs exactly the code that ran before it existed.

        The Bed join style is refused rather than mangled: a Cap2Network
        is not one graph but two trees plus a list of loose arcades, so
        neither the tree walk nor the graph walk applies to it, and
        bending the trees alone would leave the arcades behind.
        """
        if net is None or float(self.nv(which, "meander")) <= 1.0:
            return net
        who = "meander" if which == "main" else "second network meander"
        if isinstance(net, c2.Cap2Network):
            self.status(f"{who}: not available for the Bed join style")
            return net
        try:
            return mdr.meander(net, self.meander_params(which))
        except Exception as exc:
            self.status(f"{who} failed: {exc}")
            return net

    @guarded
    def _remeander(self, which="main"):
        """A meander control moved. Re-bend the network already solved
        and redraw. Nothing re-grows, which is the rule for these boxes."""
        if which == "second":
            if self.net2_solved is None:
                return
            self.net2 = self._meandered(self.net2_solved, "second")
        else:
            if self.net_solved is None:
                return
            self.net = self._meandered(self.net_solved)
        self._shade = None            # new geometry needs new tubes
        self._report_meander(which)
        self.redraw_only()
        self._queue_mesh_estimate()

    def _report_meander(self, which="main"):
        """Say what was actually achieved, not what was asked for.

        The sinuosity is printed because short vessels cannot always
        reach the number requested, and the correlation is printed
        because it is the only thing that says whether the wiggle size is
        really following vessel radius. Measured on a capillary bed it is
        +0.72 in Radius mode and -0.10 in Length mode, and no amount of
        looking at the amount slider would tell you that.
        """
        lbl = getattr(self, "lbl_mean" if which == "main" else "lbl_mean2",
                      None)
        if lbl is None:
            return
        solved = self.net_solved if which == "main" else self.net2_solved
        if solved is None or float(self.nv(which, "meander")) <= 1.0:
            lbl.setText("off")
            return
        net = self.net if which == "main" else self.net2
        try:
            import numpy as _np
            if isinstance(net, c2.JoinedNetwork):
                runs = mdr._paths(len(net.pos), net.edges, net.flow)
                R = _np.zeros(len(net.pos))
                re_ = _np.maximum(net.flow, 1.0) ** (1.0 / net.murray)
                _np.maximum.at(R, net.edges[:, 0], re_)
                _np.maximum.at(R, net.edges[:, 1], re_)
            elif hasattr(net, "parent"):
                runs = mdr.strands(net.parent, net.flow)
                R = _np.maximum(net.flow, 1.0) ** (1.0 / net.murray)
            else:
                lbl.setText("not available here")
                return
            if not runs:
                lbl.setText("no vessels long enough")
                return
            R = R / max(R.max(), 1e-12)
            S = mdr._sinuosity(net.pos, runs)
            def _sw(X):
                v = X[-1] - X[0]
                n = _np.linalg.norm(v)
                if n < 1e-12:
                    return 0.0
                v = v / n
                q = X - X[0]
                return float(_np.abs(q[:, 0] * -v[1] + q[:, 1] * v[0]).max())
            if net.pos.shape[1] == 2:
                sw = _np.array([_sw(net.pos[r]) for r in runs])
                cr = _np.array([R[r].mean() for r in runs])
                c = (_np.corrcoef(sw, cr)[0, 1]
                     if len(sw) > 2 and sw.std() > 0 else float("nan"))
                lbl.setText(
                    f"sinuosity {_np.median(S):.2f}, size follows "
                    f"radius {c:+.2f}")
            else:
                lbl.setText(f"sinuosity {_np.median(S):.2f}")
        except Exception as exc:
            lbl.setText(f"({exc})")

    @guarded
    def on_done(self, net, net2, final, secs):
        # `net_solved` is what the solver produced and `net` is what gets
        # drawn, meshed and exported. They differ only when the meander is
        # on. Keeping both is what lets a Look-tab control change the
        # geometry without re-growing anything, which is the rule for that
        # whole tab, and it keeps the DRAFT that guides the final solve in
        # the solver's own coordinates.
        second_only = bool(getattr(self.sender(), "second_only", False))
        # What loading a preset had to say, put at the end of whichever
        # line this solve settles on, once it has. Otherwise the solve the
        # load started would print over it before it could be read.
        note, self._load_note = self._load_note, ""

        def settled(msg, short=None):
            """Set the line this solve settles on, with whatever a preset
            load or a re-grow had to say appended to it.

            Appended HERE, and not on a `QTimer.singleShot(0)` as it was
            until 20 September 2026. `redraw_only()` below re-enters the
            Qt event loop, so a zero-delay timer can fire in the MIDDLE
            of this function: the note then landed on the previous
            message and was printed over by this one a moment later. It
            survived in a light app, where the redraw does not spin the
            loop, and started failing once the routing-grid layer made
            the redraw heavy enough that it did. Deferring was the right
            idea in the wrong place: the point was to get past the SOLVE,
            and the solve is already over by the time we are here.
            """
            tail = "  ·  " + note if note else ""
            self.status(msg + tail,
                        None if short is None else short + tail)
        if not (second_only and net is self.net_solved):
            self.net_solved = net
            self.net = self._meandered(net)
            self._report_meander()
            if not final:
                self.draft_net = net   # raw: it guides the next solve
            src = self.sender()
            self._first_made = (src.recipe() if isinstance(src, Solver)
                                else None)
        self._first_final = bool(final)
        self.net2_solved = net2
        self.net2 = self._meandered(net2, "second")
        self._report_meander("second")
        if net2 is not None and not final:
            self.draft_net2 = net2     # raw, and it guides ITS next final
        self.note2 = getattr(self.sender(), "note2", "") or ""
        self._report_zone()
        self._report_grow()
        self._report_mm()
        self._report_grid()
        self._anim_note()             # the Animation tab names this network
        self._shade = None            # a new network needs new tubes
        self._show_root2()
        self.redraw_only()
        if net2 is not None or self.note2:
            self._report_second()
        if getattr(net, "empty", False):
            # The engine says why when the TRUNK is the reason, which is
            # the case the old line below sent Joe to the wrong controls
            # for: on a sphere's skin with the trunk polygon pointing out.
            why = getattr(net, "why_empty", "")
            settled(
                (f"the solve found a root and no branches: {why}"
                 if why else
                 "the solve found a root and no branches: nothing drew "
                 "flow. Raise Tips, or lower Path detail.")
                + self._mesh_warning_clause())
            return
        if self.is3d and self.cb_prev.currentText().endswith("shaded"):
            self.shade_timer.start(220)
        tag = "FINAL" if final else "draft"
        # The second network's own clause, appended to whichever of the
        # three status lines below is the right one for the kind of
        # network in hand. Empty when there is no second network, so all
        # three read exactly as they always did.
        two = ""
        if net2 is not None:
            if isinstance(net2, (c2.JoinedNetwork, c2.Cap2Network)):
                joins = getattr(net2, "n_joins", None)
                if joins is None:
                    joins = getattr(net2, "n_paired", 0)
                two = f" · second network {joins:,} capillary joins"
            else:
                a, b, _f = net2.segments()
                two = f" · second network {len(a):,} fibres"
            if second_only:
                two += " (grown alone; the first was kept)"
        elif self.note2:
            two = f" · {self.note2}"
        gapnote = gapshort = ""
        if getattr(net, "gap_actual", 0) > getattr(net, "gap_asked", 1) * 1.05:
            gapshort = " · capillary bed size raised"
            gapnote = (f"   (capillary bed size raised to "
                       f"{net.gap_actual:.2f}; raise Path detail to get "
                       f"the {net.gap_asked:.2f} you asked for)")
        if isinstance(net, c2.JoinedNetwork):
            jm, j99, jx = net.join_radius()
            # `crossings` is a test in the PLANE and refuses in space,
            # where the question is how close the two trees come instead.
            # One phrase answers both, and it lives in the engine so the
            # app and the stats line cannot drift apart.
            import netgrow_cap as _c1
            xphrase = _c1._crossing_phrase(net, len(net.edges))
            settled(f"{tag} · {net.n_joins:,} capillary joins · "
                        f"{net.n_points:,} routing points · vessel at a join "
                        f"{jm:.2f} median / {jx:.1f} worst · "
                        f"{xphrase} · {secs:.1f}s"
                        + two + gapnote
                        + ("" if final else "   (press Render Final for full "
                                            "density)"),
                    f"{tag} · {net.n_joins:,} capillary joins · {secs:.1f}s"
                    + two + gapshort)
            return
        if isinstance(net, c2.Cap2Network):
            import netgrow_cap as _c1
            seg = len(net.A.pos) + len(net.V.pos)
            settled(f"{tag} · {net.n_paired:,} capillary beds · "
                        f"{net.n_points:,} routing points · "
                        f"{_c1._crossing_phrase(net, seg)} · {secs:.1f}s"
                        + two + gapnote
                        + ("" if final else "   (press Render Final for full "
                                            "density)"),
                    f"{tag} · {net.n_paired:,} capillary beds · {secs:.1f}s"
                    + two + gapshort)
            return
        g = getattr(net, "grown", None)
        grown = (f" grown in {g['rounds']:,} rounds, "
                 f"{100 * g['fed']:.0f}% fed" if g else "")
        settled(f"{tag} · {net.n_inlets} tips{grown} · "
                    f"{net.n_points:,} routing points · trunk/twig "
                    f"{net.flow.max() ** (1 / net.murray):.1f}x · {secs:.1f}s"
                    + two
                    + ("" if final else "   (press Render Final for full "
                                        "density)"),
                f"{tag} · {net.n_inlets:,} tips{grown} · {secs:.1f}s" + two)

    def _paint_colour_buttons(self):
        btns = [(dict(self.col_btn), self.colours)]
        if getattr(self, "btn_col_net", None) is not None:
            btns[0][0]["N"] = self.btn_col_net
        btns[0][0].update(getattr(self, "col_btn_layer", {}))
        if getattr(self, "col_btn2", None) is not None:
            btns.append((dict(self.col_btn2, N=self.btn_col_net2),
                         self.colours2))
        for chips, cols in btns:
            for k, b in chips.items():
                c = cols[k]
                dark = sum(int(c[i:i + 2], 16) for i in (1, 3, 5)) < 380
                b.setStyleSheet(f"background:{c}; color:"
                                f"{'white' if dark else 'black'};")

    @guarded
    def _color_mode_changed(self, *_, redraw=True):
        """The network chip only means something for a single trunk drawn
        Solid: Thickness and Depth take the colour map instead, and artery
        and vein take the three chips below."""
        self.btn_col_net.setEnabled(
            not self.cap_mode() and self.cb_color.currentText() == "Solid")
        if redraw:
            self.redraw_only()

    @guarded
    def pick_colour(self, key, which="main"):
        from PyQt6.QtWidgets import QColorDialog
        from PyQt6.QtGui import QColor
        cols = self.colours if which == "main" else self.colours2
        c = QColorDialog.getColor(QColor(cols[key]), self, "Pick a colour")
        if c.isValid():
            cols[key] = c.name()
            self._paint_colour_buttons()
            if which == "second":
                self._shade = None     # the shaded preview carries colour
            self.redraw_only()

    def draw_kwargs(self, which="main"):
        """Whichever arguments the network in hand actually takes.

        The three engines return three different objects and they do not
        share a drawing signature: a single tree takes color_by and cmap,
        a joined artery and vein takes blend_hops, a bed network takes
        cap_pt. This lives in ONE place because it did not, and the copy
        in the PNG export was left behind and aborted the application.

        `which` is "main" or "second". The second network is drawn by
        exactly these rules from its own controls, which is what its taper
        and its colour map are.
        """
        net = self.net if which == "main" else self.net2
        cols = self.colours if which == "main" else self.colours2

        def v(k):
            return self.nv(which, k)
        kw = dict(trunk_pt=v("trunk_pt"), tip_pt=v("tip_pt"),
                  outline=self.chk_outline.isChecked())
        if isinstance(net, c2.JoinedNetwork):
            kw["blend_span"] = v("cap_blend_span")
            kw.update(colorA=cols["A"], colorV=cols["V"], colorC=cols["C"])
        elif isinstance(net, c2.Cap2Network):
            kw["cap_pt"] = max(v("tip_pt") * 0.8, 0.05)
            kw["blend_span"] = v("cap_blend_span")
            kw.update(colorA=cols["A"], colorV=cols["V"], colorC=cols["C"])
        else:
            kw["color_by"] = COLOR_BY[v("color_mode")]
            kw["color"] = cols["N"]
            kw["cmap"] = v("cmap")
        return kw

    def draw_second(self, ax):
        """The second network, over the first, by its own controls.

        It is drawn LAST so it reads as the layer in front, and with
        `outline=False` because the first network has already drawn the
        shape and a second dashed outline on top of it is just heavier.
        """
        if self.net2 is None or getattr(self.net2, "empty", False):
            return
        # Between a shape swap and the next solve the network in hand can
        # be the previous shape's, and after a swap between flat and 3D
        # that one has the wrong number of columns. _draw_3d guards the
        # same way; this is the flat half of it.
        if self._dim_of(self.net2) != self.net_dim():
            return
        kw = self.draw_kwargs("second")
        kw["outline"] = False
        self.net2.draw(ax, **kw)

    @staticmethod
    def _dim_of(net):
        v = getattr(net, "pos", None)
        if v is None:
            tree = getattr(net, "A", None)
            v = None if tree is None else tree.pos
        return 0 if v is None else int(np.asarray(v).shape[1])

    def net_dim(self):
        """How many coordinates the network in hand carries.

        The Bed style keeps two whole TREES and a list of loose arcades
        rather than one welded graph, so it has no `pos` of its own. Asking
        it for one crashed the preview, and it crashed on every redraw, so
        it was another loop you could not click out of.
        """
        n = self.net
        if n is None:
            return 0
        for a in ("pos",):
            v = getattr(n, a, None)
            if v is not None:
                return int(np.asarray(v).shape[1])
        tree = getattr(n, "A", None)
        return 0 if tree is None else int(np.asarray(tree.pos).shape[1])

    def segments_3d(self, net=None):
        """(ends A, ends B, flow, side) for whatever kind of network is in
        hand. The three engines return three different objects and none of
        them shares a drawing signature, which is why draw_kwargs exists;
        this is the same problem for the 3D preview and the same answer."""
        net = self.net if net is None else net
        if isinstance(net, c2.JoinedNetwork):
            e = np.asarray(net.edges)
            return (net.pos[e[:, 0]], net.pos[e[:, 1]],
                    np.asarray(net.flow), np.asarray(net.side))
        if isinstance(net, c2.Cap2Network):
            A, B, F, S = [], [], [], []
            for t, lab in ((net.A, 0), (net.V, 1)):
                a, b, f = t.segments()
                A.append(a)
                B.append(b)
                F.append(f)
                S.append(np.full(len(a), lab))
            for arc in net.caps:
                q = np.asarray(arc, float)
                if len(q) > 1:
                    A.append(q[:-1])
                    B.append(q[1:])
                    F.append(np.ones(len(q) - 1))
                    S.append(np.full(len(q) - 1, 2))
            return (np.vstack(A), np.vstack(B), np.concatenate(F),
                    np.concatenate(S))
        a, b, f = net.segments()
        return a, b, f, None

    def _preview_mesh(self):
        """The tubes, at preview quality. Cached against the network it
        came from, so turning the shape does not build them again: the
        picture changes, the geometry does not."""
        if self._shade is not None and self._shade_net == (self.net, self.net2):
            return self._shade

        def tubes(net, mp):
            m = nm.build(net, mp)
            if net is self.net:
                self._sep_note(m)
            V = np.asarray(m.V)
            F = ([list(q[:3]) for q in np.asarray(m.quads)]
                 + [list(q[[0, 2, 3]]) for q in np.asarray(m.quads)]
                 + [list(t) for t in np.asarray(m.tris)])
            return V, np.asarray(F, int)

        mp = self.mesh_params()
        mp.sides_tip = max(3, min(mp.sides_tip, 5))
        mp.sides_trunk = max(6, min(mp.sides_trunk, 14))
        mp.cap = "flat" if mp.cap != "none" else "none"
        mp.uv_tree = False
        mp.sketch = "none"
        V, F = tubes(self.net, mp)
        base = np.tile(_hex_rgb(self.colours["A"]) if self.cap_mode()
                       else (0.80, 0.30, 0.26), (len(F), 1))
        if self.net2 is not None and not getattr(self.net2, "empty", False):
            # One mesh, not two collections. The painter's algorithm sorts
            # by depth across everything it is handed, so two separate
            # collections would each be sorted correctly and then stacked
            # wrongly: the whole of one would sit in front of the whole of
            # the other. Colour per FACE is what lets them interleave.
            mp2 = self.second_mesh_params()
            mp2.sides_tip = max(3, min(mp2.sides_tip, 5))
            mp2.sides_trunk = max(4, min(mp2.sides_trunk, 14))
            mp2.cap = "flat" if mp2.cap != "none" else "none"
            mp2.uv_tree = False
            V2, F2 = tubes(self.net2, mp2)
            F = np.vstack([F, F2 + len(V)])
            V = np.vstack([V, V2])
            # one colour for the whole of it, as the first network has:
            # its artery colour when it has one, its solid chip otherwise
            c2nd = self.colours2["A" if self.cap_mode("second") else "N"]
            base = np.vstack([base, np.tile(_hex_rgb(c2nd), (len(F2), 1))])
        self._shade = (V, F, base)
        self._shade_net = (self.net, self.net2)
        return self._shade

    @guarded
    def _build_shade(self):
        """Draw the real tubes, once the mouse has been still long enough
        to be worth it. Abandoned by `shade_timer.stop()` the moment a new
        drag starts, which is what keeps the turning smooth."""
        if not self.is3d or self.net is None:
            return
        if not self.cb_prev.currentText().endswith("shaded"):
            return
        if getattr(self.net, "empty", False):
            return
        QApplication.setOverrideCursor(Qt.CursorShape.BusyCursor)
        try:
            self._preview_mesh()
        finally:
            QApplication.restoreOverrideCursor()
        self.redraw_only()

    def _draw_3d(self, ax):
        """The 3D preview: the shape's own silhouette, then the network,
        drawn far to near so the near side covers the far one.

        No 3D engine, and it does not need one. Everything here is a dot
        product and an argsort.
        """
        dom = self.domain
        right, up, d = camera(self.view_az, self.view_el)
        ctr = 0.5 * (dom.lo + dom.hi)
        rng = np.random.default_rng(5)
        k = rng.integers(0, len(dom.S), min(70_000, len(dom.S)))
        S, N = dom.S[k] - ctr, dom.N[k]
        # the silhouette is where the surface turns away from the eye
        P = S[np.abs(N @ d) < 0.07]
        if len(P) and self.chk_outline.isChecked():
            ax.plot(P @ right, P @ up, color="0.84", marker=".",
                    ls="none", ms=0.7, zorder=0)
        # Between loading a shape and the first solve landing, the
        # network in hand is still the PREVIOUS shape's, and after a swap
        # between flat and 3D that one has the wrong number of columns.
        # Drawing the shape alone until the solve arrives is the honest
        # picture anyway.
        if self.net is None or self.net_dim() != 3:
            return
        if getattr(self.net, "empty", False):
            # a root and no branches. Draw the shape and say so, rather
            # than throwing here and again in the shaded pass, which is a
            # loop you cannot click your way out of.
            return
        shade_it = (self.cb_prev.currentText().endswith("shaded")
                    and self._shade is not None
                    and self._shade_net == (self.net, self.net2))
        if shade_it:
            V, F, base = self._shade
            polys, cols = shade_faces(V - ctr, F, right, up, d, base=base)
            if polys:
                ax.add_collection(PolyCollection(polys, facecolors=cols,
                                                 edgecolors="none",
                                                 antialiased=False, zorder=4))
            return
        a, b, f, side = self.segments_3d()
        r = f ** (1.0 / self.net.murray)
        lo, hi = self.k_tp.value(), self.k_tw.value()
        lw = ng.taper(r, lo, hi)
        if side is None:
            # black, which the aerial fade below turns to grey with
            # distance. Only used if a second network joins the sort and
            # forces the per-colour path; alone it takes the grey branch
            # and comes out byte for byte as it always did.
            g0 = np.zeros((len(a), 3))
            flat = True
        else:
            key = {0: "A", 1: "V", 2: "C"}
            g0 = np.array([_hex_rgb(self.colours[key.get(int(v), "C")])
                           for v in side])
            flat = False
        # The second network joins the SAME depth sort. Two collections
        # would each be ordered correctly and then stacked wrongly, one
        # entirely in front of the other. Its widths taper by its own
        # trunk and tip width, and its colours are its own.
        if self.net2 is not None and not getattr(self.net2, "empty", False):
            a2, b2, f2, side2 = self.segments_3d(self.net2)
            if a2.shape[1] == a.shape[1]:
                WS = self.W["second"]
                r2 = np.asarray(f2, float) ** (1.0 / self.net2.murray)
                lo2, hi2 = WS["tip_pt"].value(), WS["trunk_pt"].value()
                lw2 = ng.taper(r2, lo2, hi2)
                if side2 is None:
                    g2 = np.tile(_hex_rgb(self.colours2["N"]), (len(a2), 1))
                else:
                    key = {0: "A", 1: "V", 2: "C"}
                    g2 = np.array([_hex_rgb(self.colours2[key.get(int(q), "C")])
                                   for q in side2])
                a, b = np.vstack([a, a2]), np.vstack([b, b2])
                lw = np.concatenate([lw, lw2])
                g0 = np.vstack([g0, g2])
                flat = False
        a, b = a - ctr, b - ctr
        depth = 0.5 * (a @ d + b @ d)
        t = (depth - depth.min()) / (np.ptp(depth) + 1e-12)
        if flat:
            g = 0.70 * (1.0 - t)                 # aerial perspective: the
            cols = np.stack([g, g, g], axis=1)   # far side sits back
        else:
            cols = g0 * (1.0 - 0.5 * (1.0 - t))[:, None] \
                + 0.5 * (1.0 - t)[:, None]
        o = np.argsort(depth)
        segs = np.stack([np.stack([a @ right, a @ up], axis=1),
                         np.stack([b @ right, b @ up], axis=1)], axis=1)
        ax.add_collection(LineCollection(segs[o], linewidths=lw[o],
                                         colors=cols[o], capstyle="round",
                                         zorder=4))

    def _frame_3d(self, ax):
        right, up, _d = camera(self.view_az, self.view_el)
        S = self.domain.S - 0.5 * (self.domain.lo + self.domain.hi)
        x, y = S @ right, S @ up
        m = (self.k_pad.value() / 100.0) * max(np.ptp(x), np.ptp(y))
        ax.set_xlim(x.min() - m, x.max() + m)
        ax.set_ylim(y.min() - m, y.max() + m)
        ax.set_aspect("equal")
        ax.set_axis_off()

    def units_per_point(self):
        """Shape units in one point of line width: THE size of a point.

        A flat shape: the view box across PAGE_INCHES, exactly as the PNG
        export draws it, so the page and any padding both count. A 3D
        shape has no single view, because turning it changes how wide it
        looks, so its largest side with the same padding stands in for
        the view: the zone must not change when you orbit.

        Since the view became the PAGE rather than the shape, a point is
        a point on the ARTBOARD. Measured on lung_01, whose shape is
        0.594 of the artboard across, the view went from 1.3216 units
        wide (shape plus 3%) to 2.0, and a point from 0.002294 shape
        units to 0.003472. So a trunk of a given width in points covers
        1.51 times as much of the SHAPE as it did, and the trunk
        exclusion zone, which is also quoted in points, grows with it.
        The tube on the PAGE is unchanged: at 1000 px a 4 pt trunk is
        6.94 px either way. What moved is the shape, from 899 px across
        to 594.
        """
        if self.is3d:
            lo, hi = self.domain.bounds()
            span = float(max(hi - lo)) * (1.0 + 2.0 * self.k_pad.value()
                                          / 100.0)
        else:
            lo, hi = self.view_box()
            span = float(hi[0] - lo[0])
        return span / (PAGE_INCHES * 72.0)

    def zone_widths(self, which):
        """(stem_clear, stem_clear_tip) for the engine: the zone's HALF
        width where the trunk is at full thickness and where a vessel is at
        tip thickness, in widths of the domain, which is the unit every
        spacing in Params is in. Both 0 while the zone is off, which is
        what makes off run exactly the code that ran before it existed.
        The engine interpolates between the two by the drawing's own width
        law, so the zone tapers with the trunk as it gives off branches."""
        z = float(self.nv(which, "trunk_zone"))
        if z <= 0 or self.domain is None:
            return 0.0, 0.0
        _, W = self.area_W()
        k = 0.5 * z * self.units_per_point() / max(W, 1e-12)
        return (k * float(self.nv(which, "trunk_pt")),
                k * float(self.nv(which, "tip_pt")))

    def width_as_radius_mm(self, which):
        """The 2D trunk width as a 3D trunk radius, in the 3D tab's mm.

        The mesher quotes a radius against object size and the shape's
        larger side, the same in the plane and in a mesh (netgrow_mesh
        _place), so a radius over object size is a fraction of the shape's
        width. The drawn half width is the same kind of fraction: half the
        trunk width in points, times shape units per point, over the
        width."""
        if self.domain is None:
            return None
        _, W = self.area_W()
        half = 0.5 * float(self.nv(which, "trunk_pt")) * self.units_per_point()
        return half / max(W, 1e-12) * self.k_msize.value() * 1000.0

    def _report_mm(self):
        for which, lab in (("main", getattr(self, "lbl_mm", None)),
                           ("second", getattr(self, "lbl_mm2", None))):
            if lab is None:
                continue
            mm = self.width_as_radius_mm(which)
            if mm is None:
                lab.setText("")
                continue
            zone = self.nv(which, "trunk_zone") > 0
            lab.setText(f"the 2D trunk width is a trunk radius of {mm:.3g} mm"
                        + ("; the trunk exclusion zone was grown for that"
                           if zone else ""))

    def _report_zone(self):
        """Under each zone slider, what the zone cost: how many tips it
        refused. A tip refused is a tip the network does not reach, so it
        is worth seeing rather than inferring from a thinner picture."""
        for which, lab, net in (("main", getattr(self, "lbl_zone", None),
                                 self.net_solved),
                                ("second", getattr(self, "lbl_zone2", None),
                                 self.net2_solved)):
            if lab is None:
                continue
            n = getattr(net, "n_refused", None)
            if net is None or self.nv(which, "trunk_zone") <= 0 or n is None:
                lab.setText("")
                continue
            of = getattr(net, "n_offered_zone", 0)
            what = ("capillary beds" if isinstance(
                net, (c2.JoinedNetwork, c2.Cap2Network)) else "tips")
            lab.setText(f"{n:,} of {of:,} {what} kept out of the trunk"
                        if of else f"{n:,} {what} kept out of the trunk")

    @guarded
    def _width_changed(self, which):
        """A trunk or tip width moved. It is only drawing, unless that
        network's trunk exclusion zone is on, which the widths size. The
        new width is drawn at once either way, so the picture answers the
        slider while the network grows again behind it."""
        self.redraw_only()
        self._report_mm()
        if self.nv(which, "trunk_zone") > 0:
            if which == "main":
                self.queue()
            else:
                self.queue2()

    @guarded
    def _pad_changed(self):
        """Padding frames the picture, and a point is measured across the
        framed view, so while a zone is on the zone's size moves with it."""
        self.redraw_only()
        self._report_mm()
        if self.nv("main", "trunk_zone") > 0:
            self.queue()
        elif self.second_on() and self.nv("second", "trunk_zone") > 0:
            self.queue2()

    @guarded
    def redraw_only(self):
        self.ax.clear()
        if self.is3d and self.domain is not None:
            self._draw_3d(self.ax)
            self._frame_3d(self.ax)
            self._show_zoom()
            self._watch_zoom()
            for h in (self.wA, self.wV, self.wA2, self.wV2):
                h.set_visible(False)
            self.canvas.draw_idle()
            self.settings["params"] = self.collect()
            save_settings(self.settings)
            self._queue_mesh_estimate()
            return
        # A root and no branches draws the shape alone, the same as no
        # network at all. _draw_3d has guarded this since 18 September and
        # the flat half had not: `draw` reached `r.min()` on an empty
        # radius array and threw out of a Qt slot, so Joe was shown
        # numpy's "zero-size array to reduction operation minimum"
        # instead of the engine's own account of why his trunk reached
        # nothing, on_done never got as far as printing it, and every
        # later redraw threw again, which made it look like the sliders.
        self._draw_underlay(self.ax)
        if self.net is not None and not getattr(self.net, "empty", False):
            self.net.draw(self.ax, **self.draw_kwargs())
            self.draw_second(self.ax)
        elif self.domain is not None and self.chk_outline.isChecked():
            self.domain.outline(self.ax)
        self._draw_page(self.ax)
        self._frame(self.ax)
        # ax.clear() dropped the xlim callback, so _frame just moved the
        # view with nobody listening. Update the box by hand, THEN re-arm.
        self._show_zoom()
        # the handles are artists on this axes, so ax.clear() destroyed
        # them; put them back on top of whatever was just drawn
        self._watch_zoom()
        self.wA.attach(self.ax)
        self.wV.attach(self.ax)
        self.wV.set_visible(self.cap_mode())
        # the second network's handles, in its own colours, and only while
        # it is on
        two = self.cap_mode("second")
        self.wA2.colour = self.colours2["A" if two else "N"]
        self.wV2.colour = self.colours2["V"]
        self.wA2.visible = self.second_on()
        self.wV2.visible = self.second_on() and two
        self.wA2.attach(self.ax)
        self.wV2.attach(self.ax)
        self.canvas.draw_idle()
        self.settings["params"] = self.collect()
        save_settings(self.settings)
        self._queue_mesh_estimate()

    # ---------------- 3D ----------------
    # mesh_params is deliberately NOT @guarded: it returns a value, and a
    # guard would swallow the error and hand back None, which fails later
    # and somewhere else. Only the slots Qt calls are guarded.
    def mesh_params(self):
        """The panel as a MeshParams.

        The colours are NOT set here from a second copy of the 2D colour
        rules: MeshParams takes the same names netgrow_mesh already reads
        off the network, so an artery-and-vein object carries the exact
        colours the picture has. That is the whole reason the mesher reuses
        the 2D colour code rather than approximating it.
        """
        kw = dict(
            size=self.k_msize.value(),
            trunk_r=self.k_mtrunk.value() / 1000.0,
            tip_r=self.k_mtip.value() / 1000.0,
            tip_taper=self.k_mtaper.value(),
            sides_trunk=int(self.sp_sides_trunk.value()),
            sides_tip=int(self.sp_sides_tip.value()),
            ring_spacing=self.k_mring.value(),
            segments=int(self.sp_segments.value()),
            morph_scale=(self.k_morph_scale.value()
                         if self.chk_morphs.isChecked() else 0.0),
            morph_uniform=(self.k_morph_uniform.value() / 1000.0
                           if self.chk_morphs.isChecked() else 0.0),
            # the tick box decides, so "uniform at 0 mm" is a real morph
            # onto the centreline and not the same thing as off
            morph_uniform_on=self.chk_morphs.isChecked(),
            cap=CAP_KIND[self.cb_cap.currentText()],
            z_radius=self.k_mzr.value(),
            z_depth=self.k_mzd.value(),
            z_noise=self.k_mzn.value(),
            z_noise_scale=self.k_mzns.value(),
            z_blend=self.k_mzb.value(),
            uv_tree=self.chk_uv_tree.isChecked(),
            tree_order=TREE_ORDER[self.cb_tree_order.currentText()],
            uv_tree_alt=V_MODE.get(self.cb_tree_alt.currentText()),
            v_mode=V_MODE[self.cb_vmode.currentText()],
            steady=self.chk_steady.isChecked(),
            side_fade=self.chk_side_fade.isChecked(),
            grown=self.chk_grown.isChecked(),
            tree_maps=self.chk_tree_maps.isChecked(),
            canvas=self.chk_canvas.isChecked(),
            sketch=SKETCH[self.cb_sketch.currentText()],
            seed=int(self.sp_nseed.value()),
            colorA=self.colours["A"], colorV=self.colours["V"],
            colorC=self.colours["C"],
            blend_span=self.k_blend.value(),
            separate=SEPARATE[self.cb_sep.currentText()],
            separate_gap=self.k_sep_gap.value() / 1000.0,
            separate_outside=SEP_OUTSIDE[self.cb_sep_out.currentText()],
            separate_ease=self.k_sep_ease.value(),
        )
        if self.surface_label():
            kw["surface"] = self.surface_label()
        if self.height_path:
            kw["z_image"] = self.height_path
            kw["z_image_amount"] = self.k_mzi.value()
        if not self.cap_mode():
            kw["color_mode"] = {"Solid": "auto", "Thickness": "thickness",
                                "Depth": "depth"}[self.cb_color.currentText()]
            kw["cmap"] = self.cb_cmap.currentText()
        return nm.MeshParams(**kw)

    def second_mesh_params(self):
        """The second network's tubes.

        It shares the first network's z relief, canvas and UV settings, so
        the two sit in the same space and the same texture projects across
        both. Its radii, taper, sides and colours are its own, from the
        Second tab.

        It always goes on ONE surface, named by "called", so it can be
        selected apart from the first network inside a layer. An artery
        and vein second network still carries the side and side_fade maps,
        so one surface can still be shaded artery to vein.
        """
        mp = replace(self.mesh_params())
        WS = self.W["second"]
        two = self.cap_mode("second")
        mp.trunk_r = WS["m_trunk_mm"].value() / 1000.0
        mp.tip_r = WS["m_tip_mm"].value() / 1000.0
        mp.tip_taper = WS["m_tip_taper"].value()
        mp.sides_trunk = int(WS["m_sides_trunk"].value())
        mp.sides_tip = int(WS["m_sides_tip"].value())
        mp.sketch = "none"
        # Separation acts on the FIRST network only, for now: Joe, 18
        # September 2026, get the first network right before the second.
        mp.separate = "off"
        mp.surface = self.second_label()   # its own surface, so it can be
                                           # selected apart inside a layer
        # the capillary handover only exists with two trees
        mp.steady = self.chk_steady.isChecked() if two else False
        mp.canvas = False           # one artboard between them, not two
        mp.colorA, mp.colorV = self.colours2["A"], self.colours2["V"]
        mp.colorC = self.colours2["C"]
        mp.blend_span = WS["cap_blend_span"].value()
        if two:
            mp.color_mode = "auto"
        else:
            mp.color_mode = {"Solid": "auto", "Thickness": "thickness",
                             "Depth": "depth"}[WS["color_mode"].currentText()]
            mp.cmap = WS["cmap"].currentText()
        return mp

    @guarded
    def _queue_mesh_estimate(self):
        # The estimate is written on the 3D tab. This said index 1, which
        # was the 3D tab in version 4 and has been Growth since version 5,
        # so the estimate only refreshed while you were looking at Growth.
        # No default index either: before the tabs exist there is nothing
        # to estimate for.
        # Version 8: the 3D tab is a section, and its estimate is kept up
        # whenever that section is OPEN, whichever was used last.
        if (getattr(self, "tab_3d", None) is not None
                and self.tabs.isOpen(self.tab_3d)):
            self.mesh_timer.start()

    @guarded
    def _update_mesh_estimate(self):
        if self.net is None:
            self.lbl_mesh.setText("grow a network to see the size")
            return
        pts, polys = nm.estimate(self.net, self.mesh_params())
        extra = ""
        if self.net2 is not None and not getattr(self.net2, "empty", False):
            p2, q2 = nm.estimate(self.net2, self.second_mesh_params())
            extra = f", plus {p2:,} and {q2:,} in the second object"
            pts += p2
        # LWO is the bigger of the two and the one that matters in
        # LightWave. Measured across the demo objects it lands very close
        # to 66 bytes a point with both UV maps, 52 with one.
        per = 52 + (14 if self.chk_uv_tree.isChecked() else 0) \
            + (14 if (self.chk_uv_tree.isChecked()
                      and self.cb_tree_alt.currentText() != "None") else 0)
        self.lbl_mesh.setText(
            f"about {pts:,} points and {polys:,} polygons{extra}"
            f"   (LWO roughly {pts * per / 1e6:.1f} MB)")

    @guarded
    def pick_height(self):
        fn, _ = QFileDialog.getOpenFileName(
            self, "Height image", str(CONTENT_DIR), "Images (*.png *.jpg *.jpeg)")
        if not fn:
            return
        self.height_path = fn
        self.lbl_height.setText(Path(fn).name)
        self.settings["last_height"] = fn
        save_settings(self.settings)
        if self.k_mzi.value() == 0:
            self.k_mzi.set_value(0.05)

    @guarded
    def clear_height(self):
        self.height_path = None
        self.lbl_height.setText("no height image")
        self.settings.pop("last_height", None)
        save_settings(self.settings)

    @guarded
    def export_3d(self):
        if self.net is None:
            return
        want = self.cb_format.currentText()
        first = {"OBJ": "obj", "USD for everything else": "usda"}.get(
            want, "lwo")
        pat = {"lwo": "LightWave (*.lwo)", "obj": "Wavefront (*.obj)",
               "usda": "USD (*.usda)"}
        order = [first] + [k for k in ("lwo", "obj", "usda") if k != first]
        fn, _ = QFileDialog.getSaveFileName(
            self, "Export 3D", self._export_path("3d", "." + first),
            ";;".join(pat[k] for k in order))
        if not fn:
            return
        snap = self._export_snapshot("3d")
        base = os.path.splitext(fn)[0]
        name = Path(base).name or "network"
        self.status("building the mesh…")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        t0 = time.time()
        try:
            wrote = []
            mesh = nm.build(self.net, self.mesh_params())
            # ONE file, with the second network as its own LAYER beside
            # the first. It used to go out as a separate object, on the
            # reasoning that collagen and blood want different shaders.
            # They do, but a surface name gives you that inside one file,
            # and Joe pointed out that two files are two things to keep
            # together and line up for no gain. LWO has carried more than
            # one layer here since the artboard needed its own; OBJ gets a
            # group and USD a sibling prim, which is what each has instead
            # of layers.
            mesh2 = None
            extra = None
            if self.net2 is not None and not getattr(self.net2, "empty",
                                                     False):
                mesh2 = nm.build(self.net2, self.second_mesh_params())
                extra = [(self.second_label(), mesh2)]
            if want in ("Both", "All three", "OBJ"):
                nm.write_obj(mesh, base + ".obj", extra=extra)
                wrote.append(("obj", base + ".obj"))
            if want in ("Both", "All three", "LWO for LightWave"):
                lwo.write_lwo(mesh, base + ".lwo", name=name, extra=extra)
                wrote.append(("lwo", base + ".lwo"))
            if want in ("All three", "USD for everything else"):
                usd.write_usd(mesh, base + ".usda", name=name, extra=extra)
                wrote.append(("usda", base + ".usda"))
        finally:
            QApplication.restoreOverrideCursor()
        sizes = "  ".join(f"{k} {os.path.getsize(f)/1e6:.1f} MB"
                          for k, f in wrote)
        stats = mesh.stats() + ("" if mesh2 is None else
                                f"  +  layer '{self.second_label()}': "
                                f"{mesh2.stats()}")
        self._remember_export("3d", base + "." + first)
        self.status(f"wrote {base}  ({stats})  {sizes}  "
                    f"{time.time()-t0:.1f}s"
                    + self._export_preset(snap, [f for _k, f in wrote], first))
        self.lbl_mesh.setText(f"last export: {stats}")
        self._sep_note(mesh)

    # ---------------- export names ----------------
    #
    # See the note beside EXPORT_EXT for why the memory is shaped the way
    # it is. These four are all the exports use.

    def _export_mem(self, make=False):
        """What is remembered about exporting the shape now loaded."""
        key = str(self.shape_path or "")
        if make:
            return self.settings.setdefault("exports", {}).setdefault(key, {})
        return self.settings.get("exports", {}).get(key, {})

    def _export_dir(self, kind):
        """Where to open the dialog, in order of how much it knows: where
        this shape's last export of this kind went; where the last export
        of this kind went at all, which is what makes a brand new shape
        open in your renders folder rather than here; where this shape
        went in some other format; and finally beside the shape itself."""
        mine = self._export_mem().get("dir", {})
        for got in (mine.get(kind),
                    self.settings.get("export_dirs", {}).get(kind),
                    *(mine.get(k) for k in EXPORT_EXT if k != kind)):
            if got and os.path.isdir(got):
                return got
        if USER_DIR is not None and (not self.shape_path
                                     or shape_in_content(self.shape_path)):
            # A copy with a folder of its own: the app's shapes are in
            # the app's folder, which is only read, so the first export
            # of one of them goes to Pictures, as Blur Sharpen's does.
            pics = Path.home() / "Pictures"
            return str(pics if pics.is_dir() else Path.home())
        if self.shape_path:
            return str(Path(self.shape_path).parent)
        return str(CONTENT_DIR)

    def _export_path(self, kind, ext):
        """The whole suggestion for a Save dialog: folder, name, and a
        version number when the box is ticked."""
        folder = self._export_dir(kind)
        name = self._export_mem().get("name") or (
            Path(self.shape_path).stem if self.shape_path else "network")
        if self.chk_version.isChecked():
            base, pre, width = split_version(name)
            n, pre_d, width_d = disk_version(
                folder, base, EXPORT_EXT.get(kind, (ext,)), pre)
            # The STYLE of the number follows, in order: the name you
            # last used, then whatever is already lying in that folder,
            # then box_v001. The v is the default because it is what Joe
            # names his own files: measured over his LightWave content
            # directory, 178 of 188 numbered LWOs and every one of 183
            # scenes carry _vNNN, and so do the PNG sequences, where the
            # v number is the VERSION and the plain number after it is
            # the frame. Type a name without the v once and that shape
            # keeps it off.
            if pre is None:
                pre, width = (pre_d, width_d) if pre_d is not None else ("v", 3)
            name = f"{base}_{pre}{n + 1:0{max(width, 1)}d}"
        return str(Path(folder) / (name + ext))

    def _remember_export(self, kind, path, folder=False):
        """Keep what was actually written. The NAME is kept exactly as
        typed, version number and all, so that unticking the box offers
        you the last real file rather than a name you never used; the
        number is stripped again on the way out when it is ticked.

        `folder=True` is the animation's PNG frames, which choose a
        directory and never a name, so there is only a place to keep.
        """
        p = Path(path)
        m = self._export_mem(make=True)
        if not folder:
            m["name"] = p.stem
        here = str(p if folder else p.parent)
        m.setdefault("dir", {})[kind] = here
        self.settings.setdefault("export_dirs", {})[kind] = here
        save_settings(self.settings)

    # ---------------- export ----------------
    @guarded
    def view_aspect(self):
        """Height over width of what the preview is showing. A 3D shape's
        box depends on where you are looking from, so it cannot come from
        the shape's bounds the way a flat one's does."""
        if self.is3d:
            right, up, _d = camera(self.view_az, self.view_el)
            S = self.domain.S
            x, y = S @ right, S @ up
            return float(np.ptp(y) / max(np.ptp(x), 1e-12))
        lo2, hi2 = self.view_box()
        return float((hi2[1] - lo2[1]) / (hi2[0] - lo2[0]))

    def draw_into(self, ax):
        """Put the picture on screen onto any axes, which is what every
        export needs and what stops a second copy of the drawing rules
        drifting away from the first."""
        if self.is3d:
            self._draw_3d(ax)
            self._frame_3d(ax)
        else:
            self._draw_underlay(ax)
            self.net.draw(ax, **self.draw_kwargs())
            self.draw_second(ax)
            self._draw_page(ax)
            self._frame(ax)

    @guarded
    def export_png(self):
        if self.net is None or self.domain is None:
            return
        aspect = self.view_aspect()
        dlg = ExportDialog(self, aspect,
                           int(self.settings.get("export_px", 4000)))
        if not dlg.exec():
            return
        px = dlg.width_px()
        self.settings["export_px"] = px
        save_settings(self.settings)
        self._label_png_button()
        fn, _ = QFileDialog.getSaveFileName(
            self, "Export PNG", self._export_path("png", ".png"),
            "PNG (*.png)")
        if not fn:
            return
        snap = self._export_snapshot("png", width_px=px)
        # figure size stays fixed and dpi carries the resolution, so the
        # exported picture looks exactly like the preview, only finer
        base_in = PAGE_INCHES
        dpi = px / base_in
        fig = Figure(figsize=(base_in, base_in * aspect), dpi=dpi)
        ax = fig.add_axes([0, 0, 1, 1])
        self.status(f"rendering {px} px wide…")
        QApplication.processEvents()
        t0 = time.time()
        self.draw_into(ax)
        try:
            fig.savefig(fn, dpi=dpi, facecolor="white")
        except Exception as exc:
            QMessageBox.warning(self, "Export failed", str(exc))
            self.status("export failed")
            return
        self._remember_export("png", fn)
        h = int(round(base_in * aspect * dpi))
        self.status(f"wrote {fn}  ({px} x {h} px, {time.time()-t0:.0f}s)"
                    + self._export_preset(snap, [fn], "png"))

    def _svg_kwargs(self, which="main"):
        """`svg_body`'s arguments for one network.

        Taken from `draw_kwargs`, the table the SCREEN reads, so an
        exported file cannot be drawn by a second set of rules: that is
        the fault that once left the PNG export behind and aborted the
        application. Only the widths differ, and only in their unit: the
        panel quotes points, and this file counts pixels.

        Stroke widths in the PNG's points, converted to this file's
        pixels, so a line is as wide against the shape here as in the PNG
        and as the trunk exclusion zone assumed. Until version 7 the
        points went in as pixels unchanged, 2.2 times too thin on
        hexigon_1. The 0.2 floor is on the result, as it was.
        """
        kw = dict(self.draw_kwargs(which))
        kw.pop("outline", None)
        # `cap_pt` is deliberately NOT carried over. The screen draws a
        # capillary at 0.8 of the tip width and `svg_body` has always
        # defaulted it to 0.6, so passing it would quietly rewrite every
        # capillary in every bed export. It is an old disagreement, and
        # not this one's to settle.
        kw.pop("cap_pt", None)
        f = self.units_per_point() * SVG_PX
        kw["trunk_pt"] = kw["trunk_pt"] * f
        kw["tip_pt"] = max(kw["tip_pt"] * f, 0.2)
        if "color" in kw:                  # a single trunk's one colour
            kw["stroke"] = kw.pop("color")
        return kw

    def _svg_groups(self):
        """The whole flat picture as (name, body, opacity, visible), back
        to front: the drawing, the tufts, the routing grid, the network,
        the second network.

        Illustrator makes a LAYER of each top-level named group, which is
        what feature request 12 asks for. A layer switched off on screen
        is written with display:none rather than left out, so the file
        opens looking exactly like the preview and every piece is still
        there to turn on.

        The second network is a layer here and no longer a file of its
        own. It used to go to `<name>_second.svg`, the same way it gets
        its own object in the 3D export; Joe reversed that for the LWO on
        6 September 2026 and reversed it here on 20 September, for the
        same reason: one file that opens with the parts separated beats
        two files that have to be lined up.
        """
        tx = ly.svg_transform(*self.domain.bounds(), SVG_PX)
        groups = [(L["name"], L["svg"](tx), L["alpha"], L["on"])
                  for L in self.picture_layers()]
        groups.append(("network", self.net.svg_body(tx, **self._svg_kwargs()),
                       1.0, True))
        if self.net2 is not None and not getattr(self.net2, "empty", False):
            groups.append((self.second_label(),
                           self.net2.svg_body(
                               tx, **self._svg_kwargs("second")), 1.0, True))
        return groups

    @guarded
    def export_svg(self):
        if self.net is None:
            return
        fn, _ = QFileDialog.getSaveFileName(
            self, "Export SVG", self._export_path("svg", ".svg"),
            "SVG (*.svg)")
        if not fn:
            return
        snap = self._export_snapshot("svg")
        if self.is3d:
            # `to_svg` writes the network's own coordinates as paths, and
            # a network in space has no such thing: what you want is the
            # VIEW. So it goes out through the same figure the PNG uses,
            # saved as vector, which means it is the picture on screen
            # from the direction on screen.
            aspect = self.view_aspect()
            fig = Figure(figsize=(PAGE_INCHES, PAGE_INCHES * aspect))
            ax = fig.add_axes([0, 0, 1, 1])
            self.draw_into(ax)
            try:
                fig.savefig(fn, format="svg", facecolor="white")
            except Exception as exc:
                QMessageBox.warning(self, "Export failed", str(exc))
                return
            self._remember_export("svg", fn)
            self.status(f"wrote {fn}  (the view, as vector)"
                        + self._export_preset(snap, [fn], "svg"))
            return
        groups = self._svg_groups()
        lo, hi = self.domain.bounds()
        ly.write_svg(fn, lo, hi, SVG_PX, groups)
        self._remember_export("svg", fn)
        named = ", ".join(g[0] for g in groups if g[1])
        self.status(f"wrote {fn}  ({len(named.split(', '))} layers: {named})"
                    + self._export_preset(snap, [fn], "svg"))

    def _layer_rgba(self, drawfn, aspect, dpi):
        """One layer of the picture as an RGBA image, transparent
        wherever nothing was drawn.

        Same figure size, same dpi and same frame as the PNG export, so
        every layer lands on the same grid and they stack back into the
        picture exactly. That is the whole registration argument: nothing
        is positioned, everything is rendered through `_frame`.
        """
        fig = Figure(figsize=(PAGE_INCHES, PAGE_INCHES * aspect), dpi=dpi)
        fig.patch.set_alpha(0.0)
        ax = fig.add_axes([0, 0, 1, 1])
        ax.patch.set_alpha(0.0)
        drawfn(ax)
        self._frame(ax)
        return ly.figure_rgba(fig)

    def _psd_layers(self):
        """Every layer of the flat picture, bottom first, as
        (name, opacity, visible, draw), ready to render.

        The order is the order on screen: the drawing, the tufts, the
        routing grid, then the grey outline, the network and the second
        network. The outline is a layer of its OWN here, although it is
        drawn by `Network.draw` on screen, so that in Photoshop it can be
        turned off without touching the vessels; the network is therefore
        drawn with `outline=False` and the two together are the picture.
        """
        out = [(L["name"], L["alpha"], L["on"], L["draw"])
               for L in self.picture_layers()]
        if self.chk_outline.isChecked():
            def _outline(ax):
                self.domain.outline(ax)
                self._draw_page(ax)
            out.append(("outline", 1.0, True, _outline))

        def _net(ax):
            kw = dict(self.draw_kwargs())
            kw["outline"] = False
            self.net.draw(ax, **kw)
        out.append(("network", 1.0, True, _net))
        if self.net2 is not None and not getattr(self.net2, "empty", False):
            out.append((self.second_label(), 1.0, True, self.draw_second))
        return out

    @guarded
    def export_psd(self):
        """A layered Photoshop file (feature request 13).

        Every layer is rendered on its own at the export size and written
        as a Photoshop layer, with the opacity the panel gives it and
        hidden if it is hidden on screen. The flattened composite is
        built out of those very layers rather than by rendering the
        picture a second time, so what Photoshop shows with everything on
        IS the preview, by construction and not by hope.
        """
        if self.net is None or self.domain is None:
            return
        why = self._layers_off()
        if why:
            QMessageBox.information(
                self, "Flat shapes only",
                "A layered PSD is built out of the parts of a FLAT "
                f"picture. {why}\n\nExport a PNG instead: a 3D view is "
                "drawn as one picture and would come out as one layer.")
            return
        aspect = self.view_aspect()
        dlg = ExportDialog(self, aspect,
                           int(self.settings.get("export_psd_px", 3000)))
        if not dlg.exec():
            return
        px = dlg.width_px()
        self.settings["export_psd_px"] = px
        save_settings(self.settings)
        layers = self._psd_layers()
        h = int(round(PAGE_INCHES * aspect * (px / PAGE_INCHES)))
        if max(px, h) > 30000:
            QMessageBox.warning(
                self, "Too big for a PSD",
                f"A PSD cannot be more than 30,000 px on a side, and this "
                f"would be {px:,} x {h:,}. Lower the pixel width.")
            return
        # Every layer is a full-size image and they are all in memory at
        # once, because that is what the writer needs. Say so before
        # spending the minutes rather than after.
        gb = px * h * 4 * (len(layers) + 1) / 1e9
        if gb > 2.0:
            if QMessageBox.question(
                    self, "That is a big file",
                    f"{len(layers)} layers at {px:,} x {h:,} px is about "
                    f"{gb:.1f} GB of image while it is being written. "
                    f"Carry on?") != QMessageBox.StandardButton.Yes:
                return
        fn, _ = QFileDialog.getSaveFileName(
            self, "Export PSD", self._export_path("psd", ".psd"),
            "Photoshop (*.psd)")
        if not fn:
            return
        snap = self._export_snapshot("psd", width_px=px)
        dpi = px / PAGE_INCHES
        t0 = time.time()
        made, flat = [], None
        for i, (name, alpha, on, drawfn) in enumerate(layers):
            self.status(f"rendering layer {i + 1} of {len(layers)}, "
                        f"{name}…", progress=True)
            QApplication.processEvents()
            rgba = self._layer_rgba(drawfn, aspect, dpi)
            if flat is None:
                flat = np.full((rgba.shape[0], rgba.shape[1], 3), 255,
                               np.uint8)
            if on and alpha > 0:
                faded = rgba.copy()
                faded[:, :, 3] = (faded[:, :, 3] * alpha).astype(np.uint8)
                flat = ly.over(flat, faded)
            made.append((name, alpha, on, rgba))
        self.status("writing the PSD…")
        QApplication.processEvents()
        try:
            ly.write_psd(fn, made, flat=flat)
        except Exception as exc:
            QMessageBox.warning(self, "Export failed", str(exc))
            self.status("export failed")
            return
        self._remember_export("psd", fn)
        size = os.path.getsize(fn) / 1e6
        # the height as RENDERED, not as arithmetic says: the two differ
        # by a pixel wherever the aspect ratio does not land on one
        self.status(f"wrote {fn}  ({flat.shape[1]} x {flat.shape[0]} px, "
                    f"{len(made)} layers, {size:.0f} MB, "
                    f"{time.time() - t0:.0f}s)"
                    + self._export_preset(snap, [fn], "psd"))

    def _anim_job(self):
        """Everything the export and the preview both need: what to
        animate, the settings it is grown from, and the style it is
        drawn in. None when there is nothing to animate, having said so.

        Split out of export_anim on 22 September 2026 for feature
        request 38. The two paths differ only in where the frames go,
        and a second copy of this is exactly the fault that once left
        the PNG export behind the screen.
        """
        if self.net is None or self.domain is None:
            return None
        # Request 43: the animation is of the network ON SCREEN. A solve
        # still to come means that picture is about to be replaced, and
        # animating it would be animating the one before.
        if ((self.worker is not None and self.worker.isRunning())
                or self.debounce.isActive() or self._pending is not None):
            self.status("the network is still growing: animate it once it "
                        "has settled")
            return None
        if self.is3d:
            # Both animators draw in the plane. This used to be attempted
            # and fail part way, with the engine's own error.
            QMessageBox.information(
                self, "Flat shapes only",
                "The animations are drawn in the plane, so they are for "
                "flat shapes.\n\n"
                "A network grown in 3D can be animated in LightWave "
                "instead: tick Write the \"grown\" map (for growth) in the "
                "3D export section's Texture box, export, and let the depth map drive "
                "the reveal and the two maps together drive the "
                "thickness.")
            return None
        subject = self._anim_subject()
        if subject is None:
            return None
        net, which, terms, _size = subject
        made = self._first_made
        lo2, hi2 = self.view_box()
        aspect = float((hi2[1] - lo2[1]) / (hi2[0] - lo2[0]))
        # The animation itself is set on the Animation tab; the dialog
        # asks only about the file. Both halves are merged into one opts
        # dict here, because everything downstream, the worker and the
        # export preset, has always taken exactly one.
        tabbed = {k: v for k, v in self.collect().items()
                  if k.startswith("anim_")}
        passes = tabbed.get("anim_what", "Growth") != "Growth"
        # Read off the NETWORK, not the kind combo: the combo can be
        # changed before the solve it asks for has happened.
        pair_net = isinstance(self.net_solved,
                              (c2.JoinedNetwork, c2.Cap2Network))
        # The GROWTH animation still grows one tree from one root, and
        # netgrow_anim has no rule for two. The SOLVER animation does:
        # every terminal has a route home in every pass whichever engine
        # produced it, so request 32 is the one that works for a pair.
        # Said BEFORE the dialog, because what to animate is known from
        # the tab now and there is no reason to ask where to put a file
        # and then refuse to write one.
        if pair_net and not passes:
            QMessageBox.information(
                self, "Not yet",
                "The growth animation grows one tree from one root. It has "
                "no idea what to do with two, so it is switched off in "
                "artery and vein mode rather than quietly animating only "
                "half the picture.\n\n"
                "The solver animation does work for an artery and a vein: "
                "set What to animate to Solver passes in the Animation "
                "section.")
            return None

        mode = COLOR_BY[self.cb_color.currentText()]
        style = dict(trunk_pt=self.k_tw.value(), tip_pt=self.k_tp.value(),
                     outline=self.chk_outline.isChecked(),
                     color=self.colours["N"], color_by=mode,
                     cmap=self.cb_cmap.currentText())

        # Everything below comes from the solve that made the network on
        # screen (Solver.recipe), not from the controls as they are now.
        # Growth animates that network itself, meander and all. Solver
        # passes grows it again with a recorder attached, and needs the
        # same params, tips target and guide to grow the SAME network:
        # until 27 September 2026 it was handed none of the three, so
        # tips on the outline were silently a filled shape.
        pair = None
        if passes and pair_net:
            pair = (made["rootV"], made["stem_dir"], made["dirV"])
        return dict(view=(lo2, hi2), aspect=aspect, tabbed=tabbed,
                    passes=passes, gif=is_gif(tabbed.get("anim_kind")),
                    style=style, params=made["params"], cost=made["cost"],
                    cost_strength=made["cost_strength"],
                    root=made["root"], stem_dir=made["stem_dir"], pair=pair,
                    net=net, terminals=made["terminals"],
                    guide=made["guide"], which=which, terms=terms)

    def _anim_total(self, frames):
        """How many frames the animation really comes to, tail and all.
        The line under the tab says it, and the preview needs it to
        decide how big a frame it can afford to keep."""
        return int(frames) + self._anim_tail(frames)

    def _anim_busy(self, on):
        self.btn_anim.setEnabled(not on)
        self.btn_anim_view.setEnabled(not on)
        self.act_anim.setEnabled(not on)

    def _anim_player(self, title, fps, hold, px, owns=True):
        """The preview window, made once and then reused.

        Reused, because the whole point of Re-render is that the window
        stays where it was put while the controls move: a new window each
        take would jump back to the middle of the screen every time.
        """
        p = getattr(self, "player", None)
        if p is None:
            p = anv.AnimPlayer(self, title, fps=fps, hold=hold, px=px,
                               owns=owns)
            p.cancelled.connect(self._anim_cancel)
            # no arguments: what to make is on the tab, so Re-render
            # means "again, with whatever it says now"
            p.rerender.connect(lambda: self.preview_anim())
            self.player = p
        else:
            p.reset(px=px, hold=hold, owns=owns)
        p.set_fps(int(fps))
        p.setWindowTitle(title)
        p.show()
        p.raise_()
        return p

    @guarded
    def _anim_cancel(self):
        """The preview window was closed while frames were still coming.

        What that means depends on whose render it is. A preview exists
        only to be looked at, so closing it stops it. An EXPORT is being
        written to disk and the window is a bystander: closing it stops
        the watching and lets the file finish, because losing a
        half-hour render by shutting a window you were done looking at
        would be an unpleasant surprise.
        """
        aw = getattr(self, "anim", None)
        if aw is None or not aw.isRunning():
            return
        if aw.preview_only:
            aw.cancel()
            self.status("preview stopped")
        else:
            try:
                aw.frame.disconnect()
            except TypeError:
                pass        # nothing was listening
            self.status("stopped watching; the export is still being written")

    @guarded
    def preview_anim(self, frames=None, fps=None):
        """Feature request 38: watch the animation without writing it.

        Nothing is exported and nothing is asked: the frames are made
        small, shown as they are drawn, and then played back in a loop.
        The file questions are not asked because there is no file. The
        frame count and the speed start from whatever the export dialog
        was last told, and are then the window's own: both can be
        changed in it, and what it says is what the next press uses.
        """
        job = self._anim_job()
        if job is None:
            return
        # Straight off the tab, which since 23 September 2026 is the
        # one place frames, speed and hold are set. `frames` and `fps`
        # are still arguments so a check can ask for a short one.
        frames = int(frames or self.sp_frames_out.value())
        fps = int(fps or self.sp_fps_out.value())
        hold = int(self.sp_hold_out.value())
        opts = dict(job["tabbed"])
        # The format and the export width do not apply: nothing is
        # written, and the preview picks its own width from how many
        # frames it has to keep.
        opts.update(anim_frames=frames, anim_px=0, anim_fps=fps,
                    anim_hold=hold)
        px = anv.preview_width(self._anim_total(frames), job["aspect"])
        what = ("the solver's passes" if job["passes"] else "the growth")
        player = self._anim_player(f"Animation preview: {what}",
                                   fps, hold, px)
        player.set_rendering(
            True, f"solving the {job['which']} again…" if job["passes"]
            else f"drawing the {job['which']} on screen…")
        self._start_anim(job, opts, None, preview_px=px, preview_only=True,
                         player=player, snap=None)

    @guarded
    def export_anim(self):
        job = self._anim_job()
        if job is None:
            return
        # No dialog any more: everything it asked is on the Animation
        # tab, so the next question really is where to put the file.
        opts = dict(job["tabbed"])
        watch = bool(opts.get("anim_watch", True))
        self.settings["params"] = self.collect()
        save_settings(self.settings)

        gif = job["gif"]
        if gif:
            dest, _ = QFileDialog.getSaveFileName(
                self, "Save animated GIF", self._export_path("gif", ".gif"),
                "GIF (*.gif)")
        else:
            # A folder chooser has nowhere to put a name, so the frames
            # remember only WHERE they went.
            dest = QFileDialog.getExistingDirectory(
                self, "Choose a folder for the PNG frames",
                self._export_dir("frames"))
        if not dest:
            return
        # now, while the controls still say what the animation is grown
        # from; it is written only once the worker has succeeded
        snap = self._export_snapshot("gif" if gif else "frames",
                                     animation=dict(opts))
        if self.net2 is not None:
            # Say so rather than quietly leaving it out. Neither animator
            # has a rule for the SECOND network: netgrow_anim grows one
            # tree from one root, and the solver animation reads one
            # solve's passes, which is the first network's.
            self.status(f"note: the {'solver' if job['passes'] else 'growth'} "
                        "animation shows the FIRST network only")

        # Feature request 38, the other half: the frames go into the
        # preview window as they are written, so a long export can be
        # judged while it runs. See netgrow_anim.frame_rgb for the cost.
        player, px = None, 0
        if watch:
            frames = int(opts["anim_frames"])
            # never wider than the export itself: a preview with more
            # detail in it than the file is drawing for nobody
            px = min(anv.preview_width(self._anim_total(frames),
                                       job["aspect"]),
                     int(opts["anim_px"]))
            player = self._anim_player(
                "Animation being written",
                int(opts["anim_fps"]), int(opts["anim_hold"]), px,
                owns=False)
            player.set_rendering(
                True, f"solving the {job['which']} again…" if job["passes"]
                else f"drawing the {job['which']} on screen…")
        self._start_anim(job, opts, dest, preview_px=px, preview_only=False,
                         player=player, snap=snap, gif=gif)

    def _start_anim(self, job, opts, dest, preview_px=0, preview_only=False,
                    player=None, snap=None, gif=False):
        """Start the worker and wire it up. One place, because the export
        and the preview differ only in where the frames land."""
        self.anim = AnimWorker(self.domain, job["params"], job["root"],
                               job["stem_dir"], job["cost"],
                               job["cost_strength"], job["view"], dest,
                               opts, job["style"], pair=job["pair"],
                               preview_px=preview_px,
                               preview_only=preview_only, net=job["net"],
                               terminals=job["terminals"],
                               guide=job["guide"])
        doing = "previewing" if preview_only else "animating"
        first = (f"solving the {job['which']} again to record its passes…"
                 if job["passes"] else
                 f"animating the {job['which']} on screen…")
        self.anim.progress.connect(
            lambda i, t: self.status(
                first if i == 0 else f"{doing} frame {i}/{t}",
                progress=i > 0))
        if player is not None:
            self.anim.frame.connect(player.add_frame)
            self.anim.failed.connect(player.failed)
            self.anim.done.connect(lambda n, s: player.finished(s))
        self.anim.failed.connect(
            lambda m: self.status(f"animation failed: {m}"))
        if preview_only:
            self.anim.done.connect(
                lambda n, s: self.status(f"previewed {n} frames ({s:.0f}s)"))
        else:
            self.anim.done.connect(
                lambda n, s: self._anim_done(gif, dest, n, s, snap))
        self.anim.finished.connect(lambda: self._anim_busy(False))
        self._anim_busy(True)
        self.status("previewing…" if preview_only else "animating…")
        self.anim.start()

    @guarded
    def _anim_done(self, gif, dest, n, secs, snap=None):
        """The animation writes in a worker thread, so what was really
        written is only known here. Remembering the name on the way out
        rather than on the way in keeps it the same rule as the other
        three: a failed export teaches the dialog nothing. Its preset,
        likewise, is written only now, from the snapshot taken when the
        animation started."""
        self._remember_export("gif" if gif else "frames", dest,
                              folder=not gif)
        if gif:
            note = self._export_preset(snap, [dest], "gif")
        else:
            # netgrow_anim names the frames frame_0001.png onwards; the
            # first one is enough to tell whether they are still there
            note = self._export_preset(
                snap, [os.path.join(dest, "frame_0001.png")], "frames",
                folder=dest, frames=int(n))
        self.status(f"wrote {n} frames to {dest} ({secs:.0f}s)" + note)

    def closeEvent(self, ev):
        self._pending = None
        if self.player is not None:
            # before the worker is asked to stop, so its own close does
            # not race the cancel below
            self.player.close()
        aw = getattr(self, "anim", None)
        if aw is not None and aw.isRunning():
            aw.cancel()
            aw.wait(8000)
        for w in list(self._live):
            w.cancel()
        for w in list(self._live):
            w.wait(8000)
        self._live.clear()
        self.settings["params"] = self.collect()
        self.settings["open_sections"] = self.tabs.open_keys()
        save_settings(self.settings)
        super().closeEvent(ev)



def main():
    # Step 9: its own name in the Mac menu bar and an icon in the Dock,
    # as Blur Sharpen does (mac_app.py is Blur Sharpen's, unchanged). The
    # Dock app itself is made by make_mac_app.py.
    set_app_name("Branching Networks")
    app = QApplication(sys.argv)
    app.setApplicationName("Branching Networks")
    if APP_ICON.exists():
        app.setWindowIcon(QIcon(str(APP_ICON)))
    w = Main()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
