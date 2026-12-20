"""Headless test of app8: the trunk widget, both network kinds, the Tips
group, and 2D and 3D export.

Made from smoke_app7.py on 18 December 2026 with app 8. The app 7 steps
are all here and unchanged, because app 8's sections answer the same
calls by index that app 7's tabs did; s_sections is new, and checks the
panel on the right, the sections opening and closing, and that the open
ones are remembered.

Drives the real window: drags the widget handles the way a mouse would,
switches kind, and exports both an SVG and a PNG in each mode.
"""
import os, sys, time, tempfile
# The code is in ../src in the app folder
sys.path.insert(0, os.path.join(os.path.dirname(
    os.path.abspath(__file__)), os.pardir, "src"))
os.environ["NETGROW_SETTINGS"] = tempfile.mktemp(suffix=".json")
# A copy of the app with a folder of its own (netgrow_paths.USER) keeps
# the user's presets there: never the real one in a test
os.environ["BRANCHING_NETWORKS_FOLDER"] = tempfile.mkdtemp(prefix="bn_user_")
import numpy as np
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QTimer
import netgrow_app8 as A
import netgrow_mesh as nm
from netgrow_paths import content
OUT3D = tempfile.mkdtemp(prefix='netgrow_3d_')
from pathlib import Path
# the control atlas, which a copy of the app may come without
ATLAS = A.DOCS_DIR / "slider_atlas" / "index.html"

app = QApplication(sys.argv)
w = A.Main()
w.show()
# pin the density so the test is fast and does not depend on saved state
w.k_terms.set_value(2500)
w.k_draft.set_value(600)
print("shape:", w.lbl_shape.text(), "| kind:", w.cb_kind_net.currentText())
print("capillary panel enabled at start:", w.grp_cap.isEnabled())


class Ev:
    """Enough of a matplotlib event for the widget code."""
    def __init__(self, ax, xy=None, disp=None, dbl=False, key=None):
        self.inaxes = ax
        self.xdata, self.ydata = (xy if xy is not None else (None, None))
        self.x, self.y = (disp if disp is not None else (None, None))
        self.dblclick = dbl
        self.key = key
        self.button = 1


def drag(widget, handle, to_xy):
    """Press on a handle, move, release, exactly as the canvas would."""
    p = widget.tip if handle == "tip" else widget.root
    dx, dy = w.ax.transData.transform(p)
    w.on_press(Ev(w.ax, tuple(p), (dx, dy)))
    assert w._drag is not None, f"failed to grab the {handle} handle"
    w.on_motion(Ev(w.ax, to_xy))
    w.on_release(Ev(w.ax, to_xy))


steps = []
state = {"i": 0, "t0": time.time(), "failed": None,
         "cost": [], "began": time.time()}


def idle():
    # Wait until the app has HANDLED the solve, not merely until its thread
    # stopped. The result arrives as a queued signal after the thread
    # exits, and `worker` is cleared only once it has been delivered, in
    # _worker_finished. Testing isRunning() alone let a step start in that
    # gap whenever the machine was busy: it found net2 None in
    # s_parity_pair, or a draft landing mid-step in s_draft_terms_still,
    # one run in three on 15 September 2026.
    if w.worker is not None:
        return
    # a control on the Second tab waits 350 ms before it grows anything,
    # so a step that moved one has not finished until that has fired
    if w.debounce2.isActive() or w._pending is not None:
        return
    if w.net is None:
        if time.time() - state["t0"] > 180:
            print("TIMEOUT"); state["failed"] = "timeout"; app.quit()
        return
    if state["i"] >= len(steps):
        app.quit(); return
    fn = steps[state["i"]]
    if state["i"]:
        # What each step COST, kept so that a run which stops at the cap
        # below can be read as the timing result it is. On 20 September
        # 2026 a truncated run cost an hour of looking for a regression
        # that was not there: the same test at the previous commit
        # truncated too, and a step-by-step comparison showed a flat
        # 2.77x across nearly every step, trivial ones included, which is
        # a loaded machine and not a code path.
        state["cost"].append((time.time() - state["t0"],
                              steps[state["i"] - 1].__name__))
    state["i"] += 1
    state["t0"] = time.time()
    try:
        fn()
    except Exception:
        # Exit NONZERO. This printed the traceback and quit with status 0,
        # so a broken app passed anything that only checked the exit code,
        # and the agreement to run this after every app change was worth
        # less than it looked.
        import traceback
        traceback.print_exc()
        state["failed"] = fn.__name__
        app.quit()


def s_single():
    print("single trunk:", w.status_text)
    # the zoom box must read the truth the moment the first picture
    # appears. ax.clear() drops the xlim callback, so a redraw moves the
    # view with nobody listening and the box kept its start value of 1%.
    assert round(w.zoom_percent()) == 100, (
        f"the view is {w.zoom_percent():.0f}% on a freshly framed view")
    assert w.zoom_combo.currentText() == "Fit in window", (
        w.zoom_combo.currentText())
    print("  hit test finds the tip handle:",
          w.wA.hit(Ev(w.ax, disp=w.ax.transData.transform(w.wA.tip))))
    print("  vein handle hidden in single mode:", not w.wV.visible)


def s_drag():
    before = w.wA.length()
    drag(w.wA, "tip", (0.2, 0.2))
    print(f"  dragged the artery tip: length {before:.3f} -> "
          f"{w.wA.length():.3f}, stem_len knob now {w.k_slen.value():.3f}")


def s_switch():
    # nothing but clicking a tab may change the tab. Switching the network
    # type used to jump you to Growth, which pulls the panel out from
    # under you while you are reading it.
    w.tabs.setCurrentIndex(w.tab_shape)
    opened = w.tabs.open_keys()
    w.cb_kind_net.setCurrentText("Artery and vein")
    assert w.tabs.currentIndex() == w.tab_shape, (
        "switching the network type moved the tab")
    # app 8: nor may it open or close a section
    assert w.tabs.open_keys() == opened, (opened, w.tabs.open_keys())
    # the Tips box is at the top of Growth since 15 September 2026
    w.tabs.setCurrentIndex(w.tab_growth)
    w.cb_tips.setCurrentText("Fill the shape")
    assert w.tabs.currentIndex() == w.tab_growth, (
        "switching the tips mode moved the tab")
    w.tabs.setCurrentIndex(w.tab_shape)
    print("switched to artery and vein; capillary panel enabled:",
          w.grp_cap.isEnabled(), "| vein visible:", w.wV.visible,
          "| tab stayed put:", w.tabs.tabText(w.tabs.currentIndex()))


def s_cap():
    print("capillary draft:", w.status_text)
    drag(w.wV, "root", tuple(w.domain.inside_point() * 0.4))
    print(f"  moved the vein root to ({w.wV.root[0]:.2f}, "
          f"{w.wV.root[1]:.2f})")
    t = w.lbl_root.text()
    assert t.startswith("artery trunk (") and "\nvein trunk (" in t, t
    assert not w.btn_col_net.isEnabled(), (
        "the single-trunk colour chip must be grey with artery and vein")


def export_both(tag):
    """The real export paths, not a hand-rolled imitation. This is what
    the PNG export crash slipped through: the preview and the exports
    used to build their own draw arguments separately."""
    from matplotlib.figure import Figure
    fig = Figure(figsize=(4, 5), dpi=60)
    ax = fig.add_axes([0, 0, 1, 1])
    w.net.draw(ax, **w.draw_kwargs())          # exactly what export_png does
    w._frame(ax)
    png = tempfile.mktemp(suffix=".png")
    fig.savefig(png, dpi=60, facecolor="white")
    svg = tempfile.mktemp(suffix=".svg")
    kw = dict(px_per_unit=300, trunk_pt=6.0, tip_pt=0.4)
    if isinstance(w.net, A.c2.JoinedNetwork):
        kw["blend_span"] = w.k_blend.value()
    w.net.to_svg(svg, **kw)
    layers = [ln.split('id="')[1].split('"')[0]
              for ln in open(svg) if "<g id=" in ln]
    print(f"  {tag}: PNG {os.path.getsize(png)//1024} kB, "
          f"SVG {os.path.getsize(svg)//1024} kB, layers {layers}")


def s_export():
    print("capillary re-solve:", w.status_text)
    export_both("smoothed join")
    w.k_blend.set_value(6.0)
    w.colours["A"] = "#8e2b1f"
    w.redraw_only()
    export_both("size fade + custom artery colour")
    assert w.k_sstr.isEnabled(), "smoothing controls should be live here"


def restyle(style):
    """Change the join and force the re-solve to actually happen before
    the next step. Without this the test exported the previous network
    three times over and reported three identical files."""
    before = w.cb_join.currentText()
    w.cb_join.setCurrentText(style)
    assert w.cb_join.currentText() == style, (
        f"no such join style {style!r}; setCurrentText on a QComboBox with "
        f"an unknown value silently does nothing, and the test then "
        f"exported {before!r} three times over")
    w.net = None
    w.solve(final=False)


def s_bed():
    restyle("Bed")
    assert not w.k_sstr.isEnabled(), (
        "the smoothing controls do nothing outside the Smoothed style and "
        "must be greyed out")


def s_bed_export():
    export_both("capillary bed")
    # The Bed style is a Cap2Network, a different shape from the other two,
    # and exporting one used to fail outright with "'Cap2Network' object
    # has no attribute 'edges'". Drive the real button.
    w.tabs.setCurrentIndex(w.tab_3d)
    w._update_mesh_estimate()
    export_3d("capillary bed", "Both")
    m = A.nm.build(w.net, w.mesh_params())
    assert len(m.surfaces()) >= 3, (
        f"a bed export should carry artery, vein and capillary, got "
        f"{[A.nm.SURF_NAMES.get(int(x)) for x in m.surfaces()]}")
    import numpy as _np2
    ncol = len(_np2.unique(_np2.round(_np2.asarray(m.attr["rgb"]), 6), axis=0))
    assert ncol > 1, "the bed exported as one flat colour"
    print(f"  bed 3D: {m.stats()}, {ncol} vertex colours")
    w.tabs.setCurrentIndex(w.tab_shape)
    restyle("Link")


def s_link_export():
    export_both("capillary link")
    w.cb_kind_net.setCurrentText("Single trunk")


def s_pattern():
    """All three point patterns must reach the engine. Dart throwing is a
    different sampler, not a third lattice, so it also has to switch
    fast_sample off and grey out point jitter."""
    for pat in ("Hexagonal", "Square", A.DART):
        w.cb_lattice.setCurrentText(pat)
        assert w.cb_lattice.currentText() == pat, f"no such pattern {pat!r}"
        q = w.params_for(False)
        print(f"  {pat:14s} fast_sample={q.fast_sample!s:5s} "
              f"lattice={q.lattice:6s} jitter enabled={w.k_jit.isEnabled()}")
    w.cb_lattice.setCurrentText("Hexagonal")
    w.net = None
    w.solve(final=False)


def s_zoom():
    """The View box must follow the view, the point you double-click must
    stay put, the way Photoshop's magnifier behaves, and a drag on the
    picture moves it (step 7: matplotlib's toolbar is gone)."""
    assert not hasattr(w, "toolbar"), "matplotlib's toolbar is back"
    from matplotlib.backends.backend_qtagg import NavigationToolbar2QT
    assert not w.findChildren(NavigationToolbar2QT)
    w.fit_view()
    assert round(w.zoom_percent()) == 100, w.zoom_percent()
    assert w.zoom_combo.currentText() == "Fit in window"
    px, py = -0.30, 0.35
    w.on_press(Ev(w.ax, (px, py), (0, 0), dbl=True))
    x0, x1 = w.ax.get_xlim(); y0, y1 = w.ax.get_ylim()
    assert round(w.zoom_percent()) == 200, w.zoom_percent()
    assert w.zoom_combo.currentText() == "200%", w.zoom_combo.currentText()
    assert x0 < px < x1 and y0 < py < y1, "clicked point left the view"
    # the modifier must come from Qt, not from the event: matplotlib
    # leaves event.key None whenever the canvas has not seen the key go
    # down, which is what made Option zoom the wrong way
    from PyQt6.QtWidgets import QApplication as _QA
    from PyQt6.QtCore import Qt as _Qt
    real_mods = _QA.keyboardModifiers
    _QA.keyboardModifiers = staticmethod(
        lambda: _Qt.KeyboardModifier.AltModifier)
    w.on_press(Ev(w.ax, (px, py), (0, 0), dbl=True, key=None))
    _QA.keyboardModifiers = real_mods
    assert round(w.zoom_percent()) == 100, (
        "Option double-click must zoom out even when event.key is None")
    # typed, picked, and minus and plus
    w.zoom_combo.setEditText("350"); w.zoom_combo.lineEdit().returnPressed.emit()
    assert round(w.zoom_percent()) == 350, w.zoom_percent()
    assert w.zoom_combo.currentText() == "350%", w.zoom_combo.currentText()
    w.zoom_combo.setEditText("nonsense"); w.zoom_combo.lineEdit().returnPressed.emit()
    assert w.zoom_combo.currentText() == "350%", "a bad entry must go back"
    w.btn_zoom_in.click()
    assert abs(w.zoom_percent() / 350 - 1.25) < 0.01, w.zoom_percent()
    w.btn_zoom_out.click()
    assert abs(w.zoom_percent() - 350) < 0.5, w.zoom_percent()
    w.zoom_combo.activated.emit(0)              # Fit in window
    assert round(w.zoom_percent()) == 100 and abs(
        w.ax.get_xlim()[1] - w.ax.get_xlim()[0] - w._fit_span()) < 1e-9
    assert w.zoom_combo.currentText() == "Fit in window"
    # a drag on the picture, away from the handles, moves the view by
    # what the pointer moved, and keeps its size
    w.set_zoom(300)
    (x0, x1), (y0, y1) = w.ax.get_xlim(), w.ax.get_ylim()
    at = w.ax.transData.transform((0.5 * (x0 + x1), 0.5 * (y0 + y1)))
    far = min(np.hypot(*(w.ax.transData.transform(p) - at))
              for wd in w._widgets() for p in (wd.root, wd.tip)
              if p is not None)
    assert far > 2 * A.TrunkWidget.GRAB_PX, "the middle is on a handle"
    w.on_press(Ev(w.ax, (0, 0), tuple(at)))
    assert w._pan is not None and w._drag is None, "the drag did not pan"
    w.on_motion(Ev(w.ax, (0, 0), (at[0] + 40, at[1] - 30)))
    w.on_release(Ev(w.ax, (0, 0), (at[0] + 40, at[1] - 30)))
    assert w._pan is None
    per = (x1 - x0) / w.ax.bbox.width
    nx0, nx1 = w.ax.get_xlim(); ny0, ny1 = w.ax.get_ylim()
    assert abs((x0 - nx0) - 40 * per) < 1e-9 * max(1, abs(x0)), (x0, nx0)
    assert abs((ny0 - y0) - 30 * (y1 - y0) / w.ax.bbox.height) < 1e-9 * max(
        1, abs(y0)), (y0, ny0)
    assert abs(w.zoom_percent() - 300) < 0.01, w.zoom_percent()
    w.fit_view()
    print("  zoom: fit 100, double-click 200, Option-double 100, typed 350, "
          "plus and minus, a drag moves the view 40 x 30 px")


def s_back():
    print("back to single trunk:", w.status_text)
    print("  capillary panel disabled again:", not w.grp_cap.isEnabled())
    export_both("single trunk")
    for mode in A.COLOR_MODES:
        w.cb_color.setCurrentText(mode)
        assert w.cb_color.currentText() == mode, f"no colour mode {mode!r}"
        w.redraw_only()
    print("  every colour mode still redraws")


def s_quick_fixes():
    """The 13 September 2026 round: the renamed labels, the trunk line, the
    network's own colour chip, and the grey line round the page."""
    from matplotlib.collections import LineCollection
    from matplotlib.colors import to_hex
    # (app 8, step 3: plain labels; hidden on a flat shape, so "for 3D
    # networks only" went)
    assert w.lbl_grow.text() == "Grow", w.lbl_grow.text()
    assert w.chk_uv_tree.text() == "Save flow tree UV", w.chk_uv_tree.text()
    t = w.lbl_root.text()
    assert t.startswith("trunk (") and "vein" not in t, (
        f"single trunk line should read 'trunk (...)', got {t!r}")

    # the chip: live for Solid, grey for the colour-map modes
    w.cb_color.setCurrentText("Thickness")
    assert not w.btn_col_net.isEnabled(), "chip live while Thickness is on"
    w.cb_color.setCurrentText("Solid")
    assert w.btn_col_net.isEnabled(), "chip dead while Solid is on"
    w.colours["N"] = "#1f7a4d"
    w.redraw_only()
    got = {to_hex(c) for col in w.ax.collections
           if isinstance(col, LineCollection) for c in col.get_colors()}
    assert "#1f7a4d" in got, f"the network did not take the chip: {got}"

    # and so does the SVG, through the real handler
    fn = tempfile.mktemp(suffix=".svg")
    A.QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (fn, ""))
    w.export_svg()
    assert 'stroke="#1f7a4d"' in open(fn).read(), "SVG ignored the chip"
    os.unlink(fn)

    # a preset saved while the menu still said Black loads as Solid, in
    # black, and says nothing about it
    old = dict(w.collect(), color_mode="Black")
    old["cap_colours"] = {k: v for k, v in old["cap_colours"].items()
                          if k != "N"}
    notes = w.apply_params(old)
    assert not any("color_mode" in n for n in notes), notes
    assert w.cb_color.currentText() == "Solid", w.cb_color.currentText()
    assert w.colours["N"] == "#000000", w.colours["N"]
    w.redraw_only()

    # The view IS the page now, and the page line marks it only when
    # padding holds the two apart. At padding 0 the line would sit on the
    # edge of the picture, half clipped, saying nothing the frame does not
    # already say, so it is not drawn: see Main._draw_page.
    lo, hi = w.domain.bounds()
    want = ([lo[0], hi[0], hi[0], lo[0], lo[0]],
            [lo[1], lo[1], hi[1], hi[1], lo[1]])

    def page_lines():
        # the trunk handles are lines too, of two points
        return [ln for ln in w.ax.lines
                if len(ln.get_xdata()) == 5
                and np.allclose(ln.get_xdata(), want[0])
                and np.allclose(ln.get_ydata(), want[1])]

    was_pad = w.k_pad.value()
    w.k_pad.set_value(0.0)                       # set_value blocks signals
    w.redraw_only()
    assert not page_lines(), "page line drawn at padding 0, on the frame"
    vlo, vhi = w.view_box()
    assert np.allclose((vlo, vhi), (lo, hi)), (
        f"at padding 0 the view must be the page exactly: "
        f"{vlo}..{vhi} against {lo}..{hi}")
    assert np.allclose(w.ax.get_xlim(), (lo[0], hi[0])), (
        "the drawn view is not the page")
    tight = vhi[0] - vlo[0]

    w.k_pad.set_value(4.0)
    w.redraw_only()
    view = (w.ax.get_xlim(), w.ax.get_ylim())
    assert len(page_lines()) == 1, "no page line drawn with padding on"
    vlo, vhi = w.view_box()
    assert np.allclose(view[0], (vlo[0], vhi[0])), (
        "drawing the page line moved the view")
    assert vlo[0] < lo[0] and vhi[0] > hi[0], (
        "padding did not widen the view beyond the page")
    w.chk_outline.setChecked(False)
    assert not page_lines(), "page line still drawn with the outline off"
    w.chk_outline.setChecked(True)

    # A point is measured across the framed view, so padding moves it and
    # the page, not the shape, is what it is measured against.
    upp = w.units_per_point()
    w.k_pad.set_value(0.0)
    w.redraw_only()
    assert abs(w.units_per_point() * (vhi[0] - vlo[0]) / tight - upp) < 1e-9, (
        "units_per_point does not follow the framed view")
    slo, shi = w.domain.shape_bounds()
    assert tight > (shi[0] - slo[0]) + 1e-6, (
        "the view is framing the shape, not the page it was drawn on")
    w.k_pad.set_value(was_pad)
    w.redraw_only()
    print(f"  labels renamed, trunk line {t.splitlines()[0]!r}, chip reaches "
          f"the picture and the SVG, a Black preset loads as Solid, the view "
          f"at padding 0 is the page {tight:.2f} x {hi[1] - lo[1]:.2f} with "
          f"no line on it, the shape {shi[0] - slo[0]:.2f} across inside it, "
          f"and 4% padding puts the page line back inside a view "
          f"{vhi[0] - vlo[0]:.2f} wide")


def export_3d(tag, want="Both"):
    """The real 3D export path, driven the way the button drives it, with
    the file dialog answered for us. Anything the panel gets wrong shows up
    here rather than in LightWave."""
    base = tempfile.mktemp()
    ext = {"OBJ": "obj", "USD for everything else": "usda"}.get(want, "lwo")
    w.cb_format.setCurrentText(want)
    assert w.cb_format.currentText() == want, (
        f"the format combo refused {want!r}; setCurrentText on an unknown "
        f"value does nothing at all, silently")
    A.QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (base + "." + ext, ""))
    est_p, est_q = A.nm.estimate(w.net, w.mesh_params())
    w.export_3d()
    made = {e: os.path.getsize(base + "." + e)
            for e in ("obj", "lwo", "usda") if os.path.exists(base + "." + e)}
    want_files = {"Both": {"obj", "lwo"}, "OBJ": {"obj"},
                  "LWO for LightWave": {"lwo"},
                  "USD for everything else": {"usda"},
                  "All three": {"obj", "lwo", "usda"}}[want]
    assert set(made) == want_files, (
        f"{want}: wrote {sorted(made)}, expected {sorted(want_files)}")
    assert all(v > 0 for v in made.values()), f"{want}: an empty file"
    print(f"  3D {tag} [{want}]: " + ", ".join(
        f"{k} {v/1e6:.2f} MB" for k, v in sorted(made.items())))
    # the estimate is what the panel promises. It must match what was
    # written, or the budget is a lie.
    if "lwo" in made:
        d = A.lwo.read_lwo(base + ".lwo")
        got = len(d["points"])
        # The estimate spaces rings along the FLAT network, so it is
        # slightly low by a fixed amount per vessel. That is a fraction of
        # a percent on a big mesh and a percent or two on a small one:
        # measured 0.12% at 29k points, 0.52% at 6.5k, 0.77% at 116k and
        # 1.4% at 1.9k. It is a budget indicator, so allow 2%, and keep an
        # absolute floor for the very small ones.
        assert abs(got - est_p) <= max(60, est_p * 0.02), (
            f"estimate {est_p:,} points but the file has {got:,}")
        names = sorted(n for t, k, n, dd, i, v in d["vmaps"]
                       if k == "TXUV" and t == "VMAP")
        want_uv = (["base_UV", "tree1_UV"] if w.chk_uv_tree.isChecked()
                   else ["base_UV"])
        assert names == want_uv, f"UV maps {names}, expected {want_uv}"
        # side is written only when there IS a side; a map that reads the
        # same everywhere is worse than no map
        wm = sorted(n for t, k, n, dd, i, v in d["vmaps"] if k == "WGHT")
        want_w = ["depth", "flow", "radius"]
        # "grown" is request 33, written for BOTH kinds since 21 September
        # 2026 (this said single trunk only, which passed only because no
        # step ticked it with a pair on screen). "tree_depth" and
        # "tree_grown" are request 48, both kinds, own tick box.
        if w.chk_grown.isChecked():
            want_w.append("grown")
        if w.chk_tree_maps.isChecked():
            want_w += ["tree_depth", "tree_grown"]
        if w.cap_mode():
            want_w.append("side")
            if w.chk_side_fade.isChecked():
                want_w.append("side_fade")
            if w.chk_steady.isChecked():
                want_w.append("steady")
        want_w = sorted(want_w)
        assert wm == want_w, f"weight maps {wm}, expected {want_w}"
        print(f"     {got:,} points (estimate said {est_p:,}), "
              f"UV maps {names}")
    for e in made:
        os.unlink(base + "." + e)
    if os.path.exists(base + ".mtl"):
        os.unlink(base + ".mtl")


import numpy as _np


def s_3d_cap():
    """3D from an artery-and-vein network: both UV maps, and the flow
    direction that version 3 got wrong.

    This has to run while a two-trunk network is on screen. s_link_export
    switches back to Single trunk at its end, so ordering matters and the
    step asserts what it is looking at rather than assuming."""
    assert w.cap_mode(), "s_3d_cap needs a two-trunk network on screen"
    assert len(A.nm.read(w.net)[-1]) == 2, (
        f"expected two roots, got {A.nm.read(w.net)[-1]}")
    w.tabs.setCurrentIndex(w.tab_3d)
    assert w.tabs.currentIndex() == w.tab_3d, (
        "the 3D tab would not come forward")
    w.sp_sides_trunk.setValue(8)
    w.sp_sides_tip.setValue(4)
    w.chk_uv_tree.setChecked(True)
    w._update_mesh_estimate()
    print("3D tab, artery and vein:", w.lbl_mesh.text())
    export_3d("artery and vein")
    # side_fade: on by default, the tick box takes it out of the file, and
    # "fade to capillary" on the Look tab is what shapes it
    assert A.DEFAULTS["m_side_fade"] is True, "side_fade should default on"
    w.chk_side_fade.setChecked(False)
    assert w.mesh_params().side_fade is False, "tick box not reaching MeshParams"
    export_3d("artery and vein, no side_fade", "LWO for LightWave")
    w.chk_side_fade.setChecked(True)
    # Request 48: the growth pair from each tree's own trunk, with "grown"
    # beside it, through the real export. export_3d asserts the file holds
    # exactly the maps the boxes ask for, so this proves both boxes reach
    # the LWO for a pair, and that the old pair is still written with them.
    assert A.DEFAULTS["m_tree_maps"] is False, "tree maps should default off"
    w.chk_grown.setChecked(True)
    w.chk_tree_maps.setChecked(True)
    assert w.mesh_params().tree_maps is True, "tick box not reaching MeshParams"
    try:
        export_3d("artery and vein, both growth pairs", "LWO for LightWave")
    finally:
        w.chk_grown.setChecked(False)
        w.chk_tree_maps.setChecked(False)
    k0 = w.k_blend.value()
    fades = []
    for span in (0.0, 5.0):
        w.k_blend.set_value(span)
        fm = A.nm.build(w.net, w.mesh_params()).attr["side_fade"]
        fades.append(fm)
    w.k_blend.set_value(k0)
    assert not _np.allclose(fades[0], fades[1]), (
        "fade to capillary does not reach the side_fade map")
    assert fades[0].max() == 1.0 and fades[0].min() == -1.0, (
        f"side_fade runs {fades[0].min()} to {fades[0].max()}, not -1 to +1")
    print(f"  side_fade written, left out when unticked, and fade to "
          f"capillary moves it: mean |value| {_np.abs(fades[0]).mean():.2f} "
          f"at 0, {_np.abs(fades[1]).mean():.2f} at 5")

    # one surface, called: every vessel on ONE surface in all three
    # formats, cleaned to a plain identifier, and empty gives the usual
    # three back. The names are READ BACK OUT OF THE FILES, because the
    # feature is the string that reaches LightWave.
    import re as _re
    w.cb_format.setCurrentText("All three")
    base = tempfile.mktemp()
    A.QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (base + ".lwo", ""))

    def surfaces_written():
        w.export_3d()
        lw_s = sorted(A.lwo.read_lwo(base + ".lwo")["surfs"])
        obj_s = sorted(set(_re.findall(r"^usemtl (\S+)$",
                                       open(base + ".obj").read(), _re.M)))
        usd_s = sorted(set(_re.findall(r'def GeomSubset "([^"]+)"',
                                       open(base + ".usda").read())))
        for e in ("lwo", "obj", "usda", "mtl"):
            if os.path.exists(base + "." + e):
                os.unlink(base + "." + e)
        drop = {"canvas"}
        return ([x for x in lw_s if x not in drop],
                [x for x in obj_s if x not in drop],
                [x for x in usd_s if x not in drop])

    w.ed_surface.setText("blood vessels")
    assert w.surface_label() == "blood_vessels", w.surface_label()
    one = surfaces_written()
    assert one == (["blood_vessels"],) * 3, (
        f"one surface asked for, got LWO/OBJ/USD {one}")
    w.ed_surface.setText("")
    three = surfaces_written()
    assert three == (["artery", "capillary", "vein"],) * 3, (
        f"empty should give the usual three, got {three}")
    w.cb_format.setCurrentText("Both")
    print(f"  one surface, called 'blood vessels': {one[0]} in LWO, OBJ "
          f"and USD; empty gives {three[0]}")
    # v must run artery to vein, which is the whole point of the fix
    v_auto = A.nm.node_v(w.net, w.mesh_params())
    w.cb_vmode.setCurrentText("From the nearest root")
    v_old = A.nm.node_v(w.net, w.mesh_params())
    w.cb_vmode.setCurrentText("Automatic")
    assert not _np.array_equal(v_auto, v_old), (
        "Automatic and the old root mode gave the same v on a two-trunk "
        "network, so the fix is not reaching the export")
    # the number that matters is not the range, which both cover, but
    # whether v runs ONE WAY along a vessel. That is the bug Joe saw.
    # Measure with the mesher's OWN per-strand resolution, not node_v,
    # which collapses a capillary join to its arterial value. Using node_v
    # here reported 41 false turns on a field that has none.
    _p, _e, _f, _sd, _m, _d, _r = A.nm.read(w.net)
    runs = [r for r in A.nm.strands(_e, _f, len(_p)) if len(r[0]) >= 3]

    def turns(mode):
        vt = A.nm.depth_and_v(_p, _e, _r, len(_p), mode, _sd)[1]
        k = 0
        for nd, ei in runs:
            d = _np.diff(A.nm.v_along(vt, nd, ei, _sd))
            if (d > 1e-12).any() and (d < -1e-12).any():
                k += 1
        return k
    ta, to = turns("auto"), turns("root")
    print(f"  flow direction, strands whose v turns round: automatic {ta} "
          f"of {len(runs)}, the old root mode {to}")
    assert ta == 0, (
        f"{ta} of {len(runs)} vessels have a pulse that doubles back; the "
        f"whole point of the flow mode is that none do")
    assert to > 0, "the old root mode should still show the fault"
    w.tabs.setCurrentIndex(w.tab_shape)


def s_3d_single():
    """3D from a single trunk, and every control actually reaching
    MeshParams. A knob that is wired to nothing looks fine until you
    export."""
    w.tabs.setCurrentIndex(w.tab_3d)
    w.cb_cap.setCurrentText("Flat")
    assert w.cb_cap.currentText() == "Flat", "the cap combo refused Flat"
    flat, _q = A.nm.estimate(w.net, w.mesh_params())
    w.cb_cap.setCurrentText("Two rings")
    two, _q = A.nm.estimate(w.net, w.mesh_params())
    w.cb_cap.setCurrentText("One ring")
    one, _q = A.nm.estimate(w.net, w.mesh_params())
    assert flat < one < two, (
        f"cap style did not change the size: flat {flat}, one {one}, "
        f"two {two}")
    print(f"  vessel ends drive the count: flat {flat:,}, one ring {one:,}, "
          f"two rings {two:,}  ({100*flat/two:.0f}% and {100*one/two:.0f}% "
          f"of two rings)")

    w.sp_sides_trunk.setValue(24)
    big, _q = A.nm.estimate(w.net, w.mesh_params())
    w.sp_sides_trunk.setValue(8)
    small, _q = A.nm.estimate(w.net, w.mesh_params())
    assert big > small, "sides at the trunk changed nothing"
    print(f"  sides at the trunk: 24 gives {big:,} points, 8 gives "
          f"{small:,}")

    before = w.mesh_params()
    w.k_mzr.set_value(0.2)
    assert w.mesh_params().z_radius != before.z_radius, "relief not wired"
    w.k_mtrunk.set_value(20.0)
    assert abs(w.mesh_params().trunk_r - 0.020) < 1e-9, (
        "trunk radius must reach MeshParams in METRES; the panel is in mm")
    print("  millimetres in the panel arrive as metres in the file")
    # 1 and 2 sides: ribbons and two-point polygons, which is what makes
    # a very dense network affordable at the fine end
    w.sp_sides_trunk.setValue(12)
    w.sp_sides_tip.setValue(4)
    tube, _q = A.nm.estimate(w.net, w.mesh_params())
    w.sp_sides_tip.setValue(2)
    ribbon, _q = A.nm.estimate(w.net, w.mesh_params())
    w.sp_sides_tip.setValue(1)
    line, _q = A.nm.estimate(w.net, w.mesh_params())
    assert line < ribbon < tube, (
        f"1 and 2 sides did not save anything: tube {tube}, ribbon "
        f"{ribbon}, polyline {line}")
    m = A.nm.build(w.net, w.mesh_params())
    assert len(m.lines) > 0, "sides at the tip = 1 produced no two-point polygons"
    print(f"  fine end as tubes {tube:,} points, ribbons {ribbon:,}, "
          f"polylines {line:,}  ({m.stats()})")
    export_3d("polyline tips", "LWO for LightWave")
    w.sp_sides_tip.setValue(4)

    # sketch colours: every mode must reach the file and actually use the
    # colours, not leave most of them empty
    import numpy as _n
    for mode in ("Distance from the root", "Distance, even amounts",
                 "Limbs", "One per vessel"):
        w.cb_sketch.setCurrentText(mode)
        assert w.cb_sketch.currentText() == mode, f"combo refused {mode!r}"
        base = tempfile.mktemp()
        A.QFileDialog.getSaveFileName = staticmethod(
            lambda *a, **k: (base + ".lwo", ""))
        w.cb_format.setCurrentText("LWO for LightWave")
        w.export_3d()
        m0 = A.nm.build(w.net, w.mesh_params())
        d = A.lwo.read_lwo(base + ".lwo")
        tags = d.get("ptags", {}).get("COLR")
        assert tags, f"{mode}: no sketch colours in the file"
        # A sketch colour is a TAGS index pointing at the colour's NAME,
        # not a colour number. Writing the number gave a file Modeler
        # showed no colours in at all.
        tg = d["tags"]
        names = [tg[t[1]] for t in tags]
        used = sorted(set(names))
        assert all(x in A.lwo.SKETCH_NAMES for x in used), (
            f"{mode}: COLR points at {used}, which are not LightWave "
            f"colour names")
        assert len(used) >= 10, f"{mode}: only used {len(used)} of 13 colours"
        # the colour names sit in front of the surface names in the same
        # TAGS list, so check the surfaces survived the shift
        want_s = sorted([A.nm.SURF_NAMES.get(int(x), f"surf{int(x)}")
                         for x in m0.surfaces()] + ["canvas"])
        assert sorted(d["surfs"]) == want_s, (
            f"{mode}: surfaces came out {sorted(d['surfs'])}, expected "
            f"{want_s}")
        c = _n.array([names.count(x) for x in used])
        print(f"  sketch {mode:24s} {len(used)} of 13 colours, "
              f"biggest band {100*c.max()/c.sum():.1f}%, surfaces intact")
        os.unlink(base + ".lwo")
    w.cb_sketch.setCurrentText("None")

    export_3d("single trunk", "OBJ")
    # USD is the one that has to carry everything OBJ cannot
    base = tempfile.mktemp()
    A.QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (base + ".usda", ""))
    w.cb_format.setCurrentText("USD for everything else")
    w.cb_sketch.setCurrentText("Distance from the root")
    w.export_3d()
    m = A.nm.build(w.net, w.mesh_params())
    d = A.usd.read_usd(base + ".usda")
    ar = d["arrays"]
    for k, want_n in (("points", len(m.V)), ("primvars:st", len(m.T)),
                      ("primvars:tree1_UV", len(m.T2)),
                      ("primvars:radius", len(m.V)),
                      ("primvars:flow", len(m.V)),
                      ("primvars:depth", len(m.V)),
                      ("primvars:displayColor", len(m.V)),
                      ("primvars:sketch", len(m.quads) + len(m.tris))):
        assert k in ar, f"USD is missing {k}"
        assert len(ar[k]) == want_n, (
            f"USD {k} has {len(ar[k])}, expected {want_n}")
    fi, fc = ar["faceVertexIndices"], ar["faceVertexCounts"]
    assert int(fc.sum()) == len(fi), "USD face indices do not match the counts"
    assert fi.min() >= 0 and fi.max() < len(m.V), "USD index out of range"
    print(f"  USD: {os.path.getsize(base+'.usda')/1e6:.2f} MB, "
          f"prims {[n for _k, n in d['prims']]}, "
          f"{len(fc):,} faces, every array the right length")
    os.unlink(base + ".usda")
    w.cb_sketch.setCurrentText("None")
    w.cb_format.setCurrentText("Both")
    w.chk_uv_tree.setChecked(False)
    export_3d("single trunk, no tree UV", "LWO for LightWave")
    w.chk_uv_tree.setChecked(True)
    # a second tree map, so the correct flow and the older prettier one can
    # live in one object
    w.cb_tree_alt.setCurrentText("Arteriovenous potential")
    assert w.cb_tree_alt.currentText() == "Arteriovenous potential"
    base = tempfile.mktemp()
    A.QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (base + ".lwo", ""))
    w.cb_format.setCurrentText("LWO for LightWave")
    w.export_3d()
    d = A.lwo.read_lwo(base + ".lwo")
    names = sorted(n for t, k, n, dd, i, v in d["vmaps"]
                   if k == "TXUV" and t == "VMAP")
    assert names == list(A.nm.UV_NAMES), (
        f"a second tree map gave {names}, expected {list(A.nm.UV_NAMES)}")
    print(f"  second tree map: {names}")
    os.unlink(base + ".lwo")
    w.cb_tree_alt.setCurrentText("None")
    w.tabs.setCurrentIndex(w.tab_shape)


LUNG = str(A.DEFAULT_SHAPE)
LAYERS = str(A.CONTENT_DIR / "svg" / "target_layers.svg")


def tip_points(net):
    """The leaf ends of the network, which is where a target is judged."""
    kids = _np.zeros(len(net.pos), int)
    for i, pa in enumerate(net.parent):
        if pa >= 0:
            kids[pa] += 1
    return net.pos[kids == 0]


def s_tips_start():
    """Every mode of the Tips combo must reach the engine, and the enable
    rules must follow it. A combo whose value is refused does nothing at
    all, silently, which is how three join styles once exported the same
    file three times."""
    for mode in A.TIPS_FROM:
        w.cb_tips.setCurrentText(mode)
        assert w.cb_tips.currentText() == mode, f"the combo refused {mode!r}"
        t = w._tips_target()
        want = mode != "Fill the shape" and not (
            mode == "The drawing's colours" and not w.layers)
        assert (t is not None) == want, (
            f"{mode}: target is {t!r} but {'one' if want else 'none'} "
            f"was expected")
    # a greyed-out control must say on screen WHY, not only in a tooltip.
    # On the default screen all four are off at once.
    for kind in ("Single trunk", "Artery and vein"):
        w.cb_kind_net.setCurrentText(kind)
        for mode in A.TIPS_FROM:
            w.cb_tips.setCurrentText(mode)
            off = [n for n, k in (("canopy", w.k_canopy), ("comb", w.k_comb),
                                  ("background", w.k_bg), ("exchange", w.k_exch))
                   if not k.isEnabled()]
            if off:
                assert w.lbl_why.text().strip(), (
                    f"{kind} / {mode}: {off} greyed out with no reason "
                    f"shown on screen")
    w.cb_kind_net.setCurrentText("Single trunk")
    w.cb_tips.setCurrentText("The shape outline")
    assert w.k_canopy.isEnabled(), "a line target takes the canopy band"
    assert w.k_bg.isEnabled(), "and a background"
    assert not w.k_exch.isEnabled(), "the exchange zone is capillary-only"
    w.k_canopy.set_value(0.14)
    w.k_bg.set_value(0.0)
    w.net = None
    w.solve(final=False)


def s_tips_outline():
    """The tips must actually be ON the outline, not merely near it. This
    is the measurement the whole feature stands on."""
    tips = tip_points(w.net)
    b = w.domain._boundary_px()
    from scipy.spatial import cKDTree
    d = cKDTree(b).query(tips)[0]
    _, W = w.area_W()
    print(f"tips on the outline: {len(tips)} of them, worst one "
          f"{d.max()/W:.4f} of the shape from the edge")
    assert d.max() / W < 0.02, (
        f"a tip sits {d.max()/W:.3f} of the shape from the outline")
    # a background must add tips WITHOUT moving the ones on the outline
    # the comb must reach the engine and must lengthen the stalks. The
    # canopy band cannot do this: measured, the stalk stays at 1 to 2 tip
    # spacings whatever the band is set to.
    assert w.k_comb.isEnabled(), "the comb applies to any target"
    t0 = w._tips_target()
    w.k_comb.set_value(16.0)
    t1 = w._tips_target()
    assert t0.comb == 1.0 and t1.comb == 16.0, (
        f"the comb is not reaching the target: {t0.comb} then {t1.comb}")
    # the box must take far more than the slider shows, so the values can
    # be played with past where they are sensible
    for v, want in ((0.5, 1.0), (250.0, 250.0), (5000.0, 5000.0),
                    (1e6, 1e6), (5e6, 1e6)):
        w.k_comb.set_value(v)
        assert abs(w.k_comb.value() - want) < 1e-6, (
            f"typed {v} into the comb and got {w.k_comb.value()}, "
            f"expected {want}")
    assert w.k_comb.log, "the comb slider must be logarithmic to stay usable"
    w.k_comb.slider.setValue(400)
    assert 10 < w.k_comb.value() < 25, (
        f"mid-slider should land in the useful range, got "
        f"{w.k_comb.value():.1f}")
    w.k_comb.set_value(1.0)
    n0 = w.net.n_inlets
    w.k_bg.set_value(100.0)
    w.net = None
    state["n0"] = n0
    w.solve(final=False)


def s_tips_background():
    n0, n1 = state["n0"], w.net.n_inlets
    print(f"  background 100%: {n0} tips -> {n1}")
    assert n1 > 1.4 * n0, (
        f"a 100% background should roughly double the tips, {n0} -> {n1}")
    w.k_bg.set_value(0.0)
    w.cb_tips.setCurrentText("Scattered tufts")
    w.sp_tufts.setValue(24)
    w.k_tuft_size.set_value(0.05)
    assert not w.k_canopy.isEnabled(), (
        "a tuft is a compact patch and must not take the canopy band")
    w.net = None
    w.solve(final=False)


def s_tips_tufts():
    """Every tip must be inside a tuft, and there must be as many clusters
    as were asked for."""
    tips = tip_points(w.net)
    t = w._tips_target()
    from scipy.spatial import cKDTree
    d, which = cKDTree(t.centres).query(tips)
    _, W = w.area_W()
    r = w.k_tuft_size.value() * W
    print(f"  tufts: {len(tips)} tips over {len(_np.unique(which))} of "
          f"{len(t.centres)} tufts, worst tip {d.max()/r:.2f} tuft radii out")
    assert d.max() <= r * 1.35, "a tip landed outside every tuft"
    # asking for more tufts than fit used to give you fewer in silence
    assert t.made == t.asked == w.sp_tufts.value(), (
        f"asked for {w.sp_tufts.value()} tufts and placed {t.made}")
    assert "placed" in w.lbl_tufts.text(), "the panel does not say how many"

    state["t_layers"] = time.time()
    w.load_shape(LAYERS)


def s_tips_colours():
    """A multi-colour drawing: the roles, and the arbitration that keeps
    exactly one colour as the shape."""
    assert w.cb_tips.currentText() == "The drawing's colours", (
        "loading a drawing with targets in it should switch to using them")
    kinds = {L.colour: L.kind for L in w.layers}
    print(f"  drawing has {len(w.layers)} colours: " + ", ".join(
        f"{c} {k}" for c, k in kinds.items()))
    assert kinds.get("#231f20") == "closed outline"
    assert kinds.get("#0071bc") == "filled blob"
    assert kinds.get("#ed1c24") == "open stroke"
    assert w.shape_colour == "#231f20", (
        f"the biggest region should be the shape, got {w.shape_colour}")
    # The pictures a drawing is split into belong to the app, not to the
    # folder the drawing is in. They used to be rewritten beside the SVG on
    # every load, which filled svg/ with copies nobody opened. They are read
    # again after loading, so they must still EXIST while the shape is up.
    here = os.path.dirname(LAYERS)
    fresh = [f for f in os.listdir(here) if f.endswith(".png") and
             os.path.getmtime(os.path.join(here, f)) >= state["t_layers"]]
    assert not fresh, f"loading the drawing wrote {fresh} beside it"
    for L in w.layers:
        assert os.path.dirname(L.png) == w._shape_tmp.name, L.png
        assert os.path.exists(L.png), f"{L.png} is gone while in use"
    state["layer_pictures"] = w._shape_tmp.name
    print(f"  {len(w.layers)} colour pictures kept outside svg/, "
          f"in {os.path.basename(w._shape_tmp.name)}")
    # every layer must land on the same grid, or the target misregisters
    doms = [L.domain() for L in w.layers]
    assert len({(round(d.scale, 9), tuple(_np.round(d.lo, 9)))
                for d in doms}) == 1, "the layers do not register"
    print("  all layers register: scale "
          f"{doms[0].scale:.6f}, origin ({doms[0].lo[0]:.3f}, "
          f"{doms[0].lo[1]:.3f})")
    # only the open stroke is left, so the band comes back
    w.colour_roles["#0071bc"].setCurrentText("Ignore")
    assert w.k_canopy.isEnabled(), (
        "with only a drawn LINE as the target the canopy band applies")
    state["shape_before"] = w.shape_colour
    w.colour_roles["#0071bc"].setCurrentText("Shape")


def s_tips_arbitrate():
    got = {c: cb.currentText() for c, cb in w.colour_roles.items()}
    shapes = [c for c, r in got.items() if r == "Shape"]
    assert shapes == ["#0071bc"], (
        f"exactly one colour may be the shape, got {shapes}")
    assert w.shape_colour == "#0071bc", (
        f"the domain did not follow: {w.shape_colour}")
    print(f"  role arbitration: shape moved "
          f"{state['shape_before']} -> {w.shape_colour}, roles {got}")
    # clearing the last shape must put it back rather than leave none
    w.colour_roles["#0071bc"].setCurrentText("Ignore")
    assert w.colour_roles["#0071bc"].currentText() == "Shape", (
        "clearing the only shape left the network with nowhere to grow")
    w.colour_roles["#231f20"].setCurrentText("Shape")


def s_tips_3d():
    """A confined network has to go through the mesher like any other.
    Nothing downstream was touched, but that is a claim, not a check."""
    w.tabs.setCurrentIndex(w.tab_3d)
    w._update_mesh_estimate()
    export_3d("tips on a drawn target", "LWO for LightWave")
    m = A.nm.build(w.net, w.mesh_params())
    print(f"  confined network meshes: {m.stats()}")
    w.tabs.setCurrentIndex(w.tab_shape)
    w.cb_tips.setCurrentText("Fill the shape")
    state["t_lung"] = time.time()
    w.load_shape(LUNG)


def s_tips_done():
    assert not w.layers, "a one-colour SVG must load with no layers at all"
    # a one-colour SVG took the older mask route, and it too used to write
    # beside the drawing; svg/lung_01_mask.png is a test fixture that three
    # scripts read, so it must be left exactly as it was
    here = os.path.dirname(LUNG)
    fresh = [f for f in os.listdir(here) if f.endswith(".png") and
             os.path.getmtime(os.path.join(here, f)) >= state["t_lung"]]
    assert not fresh, f"loading the lung wrote {fresh} beside it"
    assert not os.path.exists(state["layer_pictures"]), (
        "the last drawing's pictures outlived it")
    assert os.listdir(w._shape_tmp.name), "the lung's mask is not kept"
    print(f"  the drawing's pictures went with it; the lung's are in "
          f"{os.path.basename(w._shape_tmp.name)}")
    assert w.net is not None
    print(f"  back to the lung, filling it: {w.net.n_inlets} tips")


def _tab_of(x):
    """The name of the tab a widget is on, or None if it is on none."""
    pages = {id(w.tabs.widget(i).widget()): w.tabs.tabText(i)
             for i in range(w.tabs.count())}
    while x is not None:
        if id(x) in pages:
            return pages[id(x)]
        x = x.parentWidget()
    return None


def _box_of(x):
    while x is not None:
        if isinstance(x, A.QGroupBox):
            return x.title()
        x = x.parentWidget()
    return None


def s_tabs():
    """Version 8, step 2: the eight sections of the interface proposal
    (documentation/interface_proposal.md), each with what is used most
    first and the rest folded under a More line.

    The rows are app 7's own widgets MOVED, so four things can go wrong
    silently: a row left behind in app 7's hidden panels cannot be seen,
    a control taken out and never put back is in no section at all, a
    section index written as a number points at its neighbour, and a
    preset stops loading. Each is checked here, and so is the whole
    arrangement, so a row that wanders is caught by name."""
    T = w.tabs
    names = [T.tabText(i) for i in range(T.count())]
    assert names == ["Shape", "Grow", "Branches", "Capillaries", "Draw",
                     "3D export", "Animation", "Interstitial network"], names
    for attr, name in (("tab_shape", "Shape"), ("tab_growth", "Grow"),
                       ("tab_branches", "Branches"),
                       ("tab_caps", "Capillaries"), ("tab_draw", "Draw"),
                       ("tab_width", "Draw"), ("tab_look", "Draw"),
                       ("tab_3d", "3D export"), ("tab_anim", "Animation"),
                       ("tab_second", "Interstitial network")):
        assert T.tabText(getattr(w, attr)) == name, (attr, name)
    assert not w._left_behind, f"rows left in app 7's panels: {w._left_behind}"
    boxes = {T.tabText(i): [b.title() for b in T.widget(i).widget()
                            .findChildren(A.QGroupBox)]
             for i in range(T.count())}
    assert boxes == {
        "Shape": [],
        "Grow": ["Density", "Variation", "Grow in rounds"],
        "Branches": ["Structure", "Trunk"],
        "Capillaries": ["Joins"],
        "Draw": ["Layers", "Meander"],
        "3D export": ["Vessel size", "Polygons", "Relief",
                      "Separate arteries and veins", "Texture", "Output"],
        "Animation": ["Growth", "Crowding", "Solver passes",
                      "Frames and file"],
        "Interstitial network": ["Grow an interstitial network", "Density",
                                 "Structure",
                                 "Trunk", "Capillaries", "Variation",
                                 "Width", "Appearance", "Meander",
                                 "Vessel size", "Polygons"]}, boxes
    # what shows first, by the label Joe reads, and how much is folded
    first = {}
    for k, pg in w.pages.items():
        # the whole arrangement, rows hidden for this shape included
        allnames = A.control_names(pg.v, visible=False)
        more = (A.control_names(pg.more_body.layout(), visible=False)
                if pg.more else [])
        assert allnames[len(allnames) - len(more):] == more, k
        first[k] = allnames[:len(allnames) - len(more)]
    assert first == {
        "shape": ["Network", "Grow", "Tips come from", "How many tufts",
                  "Tuft size", "Canopy depth", "Comb the ends",
                  "Background, %", "Exchange zone depth"],
        "grow": ["Tips", "Draft tips", "Path detail", "Jitter",
                 "Variation"],
        "branches": ["Twig branching", "Trunk dominance",
                     "Hierarchy (0 = off)", "Even thickness",
                     "Trunk length", "Bare trunk"],
        "capillaries": ["Capillary bed size", "Keep the trees apart",
                        "Route around tips"],
        "draw": ["Trunk width, pt", "Tip width, pt", "Padding, %", "Colour",
                 "Colours", "Colour map", "Show the drawing"],
        "3d": ["Trunk radius, mm", "Tip radius, mm", "Thick vessels forward",
               "Sketch colour", "File format"],
        "animation": ["What to animate", "Crowding", "Edge pushes back",
                      "Reach", "Yield", "Settling time", "Ink per path",
                      "Path width, pt"],
        "interstitial": ["Grow an interstitial network", "Called", "Network",
                         "Tips, × the first network", "Avoid the first",
                         "Clearance", "Trunk length", "Trunk width, pt",
                         "Tip width, pt", "Path detail", "Jitter", "Colour",
                         "Trunk radius, mm", "Tip radius, mm"]}, first
    folded = {k: len(A.control_names(pg.more_body.layout(), visible=False))
              for k, pg in w.pages.items() if pg.more}
    assert folded == {"grow": 10, "branches": 6, "capillaries": 4,
                      "draw": 11, "3d": 29, "animation": 13,
                      "interstitial": 33}, folded
    WS = w.W["second"]
    where = {
        "tips come from": (w.cb_tips, "Shape", None),
        "canopy depth": (w.k_canopy, "Shape", None),
        "tuft size": (w.k_tuft_size, "Shape", None),
        "terminals": (w.k_terms, "Grow", None),
        "even to fingered": (w.k_gfront, "Grow", "Grow in rounds"),
        "step": (w.k_gstep, "Grow", "Grow in rounds"),
        "stop at % fed": (w.k_gstop, "Grow", "Grow in rounds"),
        "painting strength": (w.k_cost, "Grow", "Density"),
        "invert painting": (w.chk_invert, "Grow", "Density"),
        "painting file name": (w.lbl_cost, "Grow", "Density"),
        "wiggle": (w.W["main"]["stem_wiggle"], "Branches", "Trunk"),
        "terminal size": (w.k_lob, "Capillaries", None),
        "join style": (w.cb_join, "Capillaries", "Joins"),
        "trunk width": (w.k_tw, "Draw", None),
        "tip width": (w.k_tp, "Draw", None),
        "colour": (w.cb_color, "Draw", None),
        "show the drawing": (w.chk_draw_layers, "Draw", None),
        "show the routing grid": (w.chk_grid, "Draw", "Layers"),
        "grid %": (w.k_grid_fill, "Draw", "Layers"),
        "second trunk width": (WS["trunk_pt"], "Interstitial network", None),
        "second tip width": (WS["tip_pt"], "Interstitial network", None),
        "second join style": (w.cb_join2, "Interstitial network",
                              "Capillaries"),
    }
    for what, (x, tab, box) in where.items():
        assert (_tab_of(x), _box_of(x)) == (tab, box), (
            f"{what} is on {_tab_of(x)} / {_box_of(x)}, not {tab} / {box}")
    assert _row_label(w.k_cost) == "Painting strength", _row_label(w.k_cost)
    assert _row_label(w.k_tw) == "Trunk width, pt"
    assert _row_label(WS["trunk_pt"]) == "Trunk width, pt"
    assert _row_label(w.cb_kind_net) == "Network"
    # The capillary controls grey as a whole for a single trunk, as the
    # box did: grp_cap is the Capillaries page now
    assert w.grp_cap is w.pages["capillaries"].w
    assert w.k_lob.isEnabled() == w.cap_mode(), "capillary greying lost"
    # every saved control is in SOME section: one lifted out of a layout
    # and never put back would still save and load, and could not be seen
    lost = [k for k, x, _kind, _c in w._control_table() if _tab_of(x) is None]
    assert not lost, f"controls in no section at all: {lost}"
    # Presets store controls by KEY, not by section, so moving a control
    # cannot stop one loading. Asserted anyway, on whatever presets are in
    # the folder: every one of them was saved with the old arrangement.
    import glob, json
    base = w.collect()
    found = sorted(glob.glob(str(A.CONTENT_DIR / "presets" / "*.netgrow.json")))
    for fn in found:
        d = json.load(open(fn))
        notes = w.apply_params(d.get("params", d))
        assert not notes, (os.path.basename(fn), notes)
    notes = w.apply_params(base)
    assert not notes, notes
    after = w.collect()
    bad = {k: (base[k], after[k]) for k in base if not _same(base[k], after[k])}
    assert not bad, f"restoring after the presets changed {bad}"
    print(f"  sections {names}; folded under More {folded}; "
          f"{len(where)} moved controls where they belong; "
          f"{len(found)} presets load with no complaint")


def s_panel_width():
    """The control column must still fit, on every tab. One unwrapped
    label once forced the whole panel to 622 px."""
    worst = []
    for i in range(w.tabs.count()):
        for box in w.tabs.widget(i).widget().findChildren(A.QGroupBox):
            worst.append((box.minimumSizeHint().width(), box.title()))
    worst.sort(reverse=True)
    # A group's own minimum is the honest number: a scroll area will
    # happily report less and then grow a horizontal scroll bar that eats
    # the right-hand edge. Version 3 measured 269 px at its widest.
    wide = worst[0][0]
    print(f"  widest group needs {wide} px: "
          + ", ".join(f"{t} {n}" for n, t in worst[:3]))
    assert wide <= 300, f"the widest group now needs {wide} px"


def s_sections():
    """Version 8, step 1: the panel on the RIGHT, 440 px wide, and the
    tabs as sections that open and close, remembered between runs. Since
    step 2 there are eight, with More lines, remembered too.

    Checked the way Joe would see it: where the panel is against the
    picture, what a click on a header does, that nothing in a section is
    wider than the section, and that a SECOND run of the app, in its own
    process on the same settings file, opens the same sections."""
    import json, subprocess
    T = w.tabs
    assert w.windowTitle() == "Branching Networks 8", w.windowTitle()
    # the panel is right of the picture, and it is 440 px
    px = w.canvas.mapTo(w, w.canvas.rect().topRight()).x()
    cx = w.controls.mapTo(w, w.controls.rect().topLeft()).x()
    assert cx >= px, f"the panel starts at {cx}, left of the picture's edge {px}"
    assert w.controls.width() == A.PANEL_W == 440, w.controls.width()
    # step 4: Render Final and Export are ABOVE the sections and are the
    # only buttons outside them; the animation's two are in its section
    from PyQt6.QtWidgets import QPushButton
    for b in (w.btn_final, w.btn_export):
        assert w.controls.isAncestorOf(b) and not T.isAncestorOf(b), b.text()
        assert (b.mapTo(w, b.rect().bottomLeft()).y()
                <= T.mapTo(w, T.rect().topLeft()).y()), f"{b.text()} is not above"
    outside = [b.text() for b in w.controls.findChildren(QPushButton)
               if not T.isAncestorOf(b)]
    assert sorted(outside) == ["Export", "Render Final"], outside
    for b in (w.btn_anim, w.btn_anim_view):
        assert w.pages["animation"].w.isAncestorOf(b), b.text()
    # nothing in any section is wider than the section, so nothing is
    # clipped on the right (a section has no sideways scroll bar)
    room = T.section(0).scroll.viewport().width()
    for i in range(T.count()):
        need = T.section(i).content.minimumSizeHint().width()
        assert need <= room, f"{T.tabText(i)} needs {need} px of {room}"
    # a click on a header opens its section and makes it current; a
    # second click closes it
    T.restore(["draw"])
    draw = T.section(w.tab_draw)
    draw.header.click()
    assert not draw.is_open, "a click did not close Draw"
    draw.header.click()
    assert draw.is_open and T.currentIndex() == w.tab_draw, T.open_keys()
    # A More line opens and closes what is folded under it, and says
    # what is there while it is closed
    for k, pg in w.pages.items():
        if pg.more is None:
            continue
        m = pg.more
        assert not m.is_open and not m.body.isVisibleTo(w), k
        assert m.btn.text() == f"More ({len(m.names)})", (k, m.btn.text())
        assert m.lbl.text().startswith(", ".join(m.names[:2])), (k, m.lbl.text())
    w.pages["draw"].more.btn.click()
    assert w.pages["draw"].more.is_open
    assert w.pages["draw"].more.body.isVisibleTo(w)
    assert w.chk_grid.isVisibleTo(w), "the routing grid is not showing"
    assert w.settings["more_open"] == ["draw"], w.settings["more_open"]
    w.pages["draw"].more.btn.click()
    assert not w.chk_grid.isVisibleTo(w)
    assert w.settings["more_open"] == [], w.settings["more_open"]
    # Two sections that fit both stay open; opening one that does not
    # fit closes the one used longest ago, and the one used last always
    # stays open.
    # Grow and Branches (Capillaries is hidden for one tree, step 2b), in a
    # tall window: at this test's own size they don't fit together
    size = w.size()
    w.resize(size.width(), 1400); app.processEvents(); T.relayout()
    T.restore(["grow"])
    T.section(w.tab_branches).header.click()
    assert T.open_keys() == ["branches", "grow"], (
        T.open_keys(), T.needed(), T.height())
    w.resize(size); app.processEvents(); T.relayout()
    w.pages["3d"].more.set_open(True)
    T.section(w.tab_3d).header.click()
    assert T.open_keys() == ["3d"], T.open_keys()
    w.pages["3d"].more.set_open(False)
    # Opening a More line makes room the same way, once its rows are laid
    # out: the panel waits for that on a 60 ms timer, and so does this
    def fitted():
        t0 = time.time()
        while time.time() - t0 < 0.5:
            app.processEvents(); time.sleep(0.01)
    T.restore(["grow", "draw"])
    assert T.open_keys() == ["grow", "draw"], T.open_keys()
    w.pages["draw"].more.btn.click(); fitted()
    assert T.open_keys() == ["draw"], (T.open_keys(), T.needed())
    w.pages["draw"].more.btn.click(); fitted()
    for i in (w.tab_shape, w.tab_draw, w.tab_growth, w.tab_branches):
        # a click on an OPEN header closes it, so start from closed: since
        # step 4 took the buttons away there is room for more to stay open
        key = T.key_for(T.tabText(i))
        if T.sections[key].is_open:
            T.restore([k for k in T.open_keys() if k != key])
        T.section(i).header.click()
        assert T.open_keys()[0] == T.key_for(T.tabText(i)), T.open_keys()
        assert T.needed() <= T.height() or len(T.open_keys()) == 1, (
            T.needed(), T.height(), T.open_keys())
    # the 3D estimate is kept up while the 3D section is OPEN
    T.restore(["draw"])
    w.mesh_timer.stop(); w.k_msize.changed.emit()
    assert not w.mesh_timer.isActive(), "estimate ran with 3D closed"
    T.setCurrentIndex(w.tab_3d)
    assert T.isOpen(w.tab_3d)
    w.mesh_timer.stop(); w.k_msize.changed.emit()
    assert w.mesh_timer.isActive(), "estimate not kept up with 3D open"
    # remembered: the settings say so at once, and a second app reads it
    T.restore(["branches", "capillaries"])
    T.section(w.tab_3d).header.click()
    want = T.open_keys()
    assert want[0] == "3d", want
    w.pages["animation"].more.btn.click(); fitted()
    want = T.open_keys()
    assert w.settings["more_open"] == ["animation"], w.settings["more_open"]
    assert w.settings["open_sections"] == want, w.settings["open_sections"]
    on_disk = json.load(open(os.environ["NETGROW_SETTINGS"]))
    assert on_disk["open_sections"] == want, on_disk["open_sections"]
    code = ("import os,sys; os.environ['QT_QPA_PLATFORM']='offscreen'\n"
            "from PyQt6.QtWidgets import QApplication\n"
            "import netgrow_app8 as A\n"
            "app=QApplication([]); w=A.Main(); w.resize(1440, 960)\n"
            "print('@@'+','.join(w.tabs.open_keys()))\n"
            "print('@M'+','.join(k for k, p in w.pages.items()\n"
            "                     if p.more and p.more.is_open))\n")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True,
                       text=True, cwd=os.path.dirname(os.path.abspath(A.__file__)),
                       env=dict(os.environ), timeout=120)
    got = [ln[2:] for ln in r.stdout.splitlines() if ln.startswith("@@")]
    assert got, r.stderr[-800:]
    assert got[0].split(",") == want, (got[0], want)
    more = [ln[2:] for ln in r.stdout.splitlines() if ln.startswith("@M")]
    assert more == ["animation"], more
    w.pages["animation"].more.btn.click()
    T.restore(["shape"])
    print(f"  panel at x {cx}, {w.controls.width()} px, right of the picture;"
          f" sections {[T.tabText(i) for i in range(T.count())]};"
          f" a second run opened {got[0]} and More on {more[0]}")


def s_menus():
    """Version 8, step 4: the menus. Their entries, the shortcuts, the
    exports shared with the Export button, the sections ticked when open
    and greyed when hidden, the short status line with the whole one in
    Info, and the preset named above the sections."""
    from PyQt6.QtWidgets import QApplication
    bar = w.menuBar()
    menus = [a.menu() for a in bar.actions() if a.menu() is not None]
    items = {m.title(): [a.text() or "-" for a in m.actions()] for m in menus}
    assert [m.title() for m in menus] == ["File", "Edit\u200b", "View",
                                          "Help"], items.keys()
    f = items["File"]
    for want in ("Load Shape…", "Load Preset…", "Save Preset…",
                 "Save a Preset With Each Export", "Export SVG…",
                 "Export PSD…", "Export 3D…", "Export Animation…",
                 "Number the Exports"):
        assert want in f, (want, f)
    assert f.index("Load Preset…") < f.index("Save a Preset With Each Export")
    assert any(x.startswith("Export PNG…") for x in f), f
    assert items["Edit\u200b"][0].startswith("Undo") and items["Edit\u200b"][
        1].startswith("Redo") and items["Edit\u200b"][-1] == "Copy Image", (
        items["Edit\u200b"])
    v = items["View"]
    assert v[:3] == ["Zoom In", "Zoom Out", "Fit in Window"], v
    titles = [w.tabs.tabText(i) for i in range(w.tabs.count())]
    assert [x for x in v if x in titles] == titles, v
    assert v[-1] == "Info" and "3D Preview" in v, v
    assert items["Help"] == ["Control Atlas"], items["Help"]
    # the shortcuts, Blur Sharpen's where the two apps do the same thing
    keys = {a.text(): a.shortcut().toString() for m in menus
            for a in m.actions() if not a.shortcut().isEmpty()}
    for text, key in (("Load Shape…", "Ctrl+O"), ("Save Preset…", "Ctrl+S"),
                      ("Load Preset…", "Ctrl+Shift+O"),
                      ("Fit in Window", "Ctrl+0"), ("Info", "Ctrl+I"),
                      ("Copy Image", "Ctrl+Shift+C")):
        assert keys.get(text) == key, (text, keys.get(text))
    assert w.act_png.shortcut().toString() == "Ctrl+E"
    # one action per export, on the File menu AND the Export button's
    file_menu = menus[0]
    for a in (w.act_png, w.act_svg, w.act_psd, w.act_3d, w.act_anim):
        assert a in file_menu.actions() and a in w.menu_export.actions(), a.text()
    assert w.btn_export.menu() is w.menu_export
    # the ticks are the old tick boxes, and remembered as they were
    assert w.chk_version in file_menu.actions() and w.chk_version.isCheckable()
    assert w.chk_auto_preset in file_menu.actions()
    # sections: ticked when open, greyed when hidden; a tick opens one
    w._sync_view_menu()
    cap = w.section_acts["capillaries"]
    assert cap.isEnabled() == bool(w.cap_mode()), "Capillaries greyed wrongly"
    if not w.cap_mode():
        assert not cap.isChecked(), "a hidden section ticked"
    for k, a in w.section_acts.items():
        s = w.tabs.sections[k]
        assert a.isChecked() == (s.is_open and not s.isHidden()), k
    was = w.tabs.open_keys()
    shut = next(k for k, a in w.section_acts.items()
                if a.isEnabled() and not a.isChecked())
    w.section_acts[shut].trigger()
    assert w.tabs.sections[shut].is_open, f"View > {shut} did not open it"
    assert w.settings["open_sections"][0] == shut
    w.section_acts[shut].trigger()
    assert not w.tabs.sections[shut].is_open, f"View > {shut} did not close"
    w.tabs.restore(was)
    # the 3D preview is greyed on a flat shape and sets the hidden combo
    assert w.is3d is False and not w.menu_prev.isEnabled()
    assert w.cb_prev.isHidden() and w.cb_prev.parentWidget() is w
    # zoom from the menu, about the middle of the view
    w.fit_view()
    z0 = w.zoom_percent()
    [a for a in w.menu_view.actions() if a.text() == "Zoom In"][0].trigger()
    assert abs(w.zoom_percent() / z0 - 1.25) < 0.01, (z0, w.zoom_percent())
    [a for a in w.menu_view.actions() if a.text() == "Fit in Window"][0].trigger()
    assert abs(w.zoom_percent() - z0) < 0.5, w.zoom_percent()
    # Copy Image puts the picture on the clipboard
    QApplication.clipboard().clear()
    [a for a in w.menu_edit.actions() if a.text() == "Copy Image"][0].trigger()
    pm = QApplication.clipboard().pixmap()
    assert not pm.isNull() and pm.width() > 100, "nothing copied"
    # Help opens the atlas, and not in a test
    seen = []
    old_open = A.QDesktopServices.openUrl
    A.QDesktopServices.openUrl = staticmethod(lambda u: seen.append(u))
    try:
        [a for a in w.menu_help.actions()][0].trigger()
    finally:
        A.QDesktopServices.openUrl = old_open
    if ATLAS.exists():
        assert seen and seen[0].toLocalFile().endswith(
            "slider_atlas/index.html"), seen
    else:
        # a copy of the app without it: said, and nothing opened
        assert not seen, seen
        assert "control atlas" in w.status_text, w.status_text
    # the status line: short in the bar, whole in the tooltip and Info;
    # a progress line is shown and not kept
    long = ("FINAL · 4,500 tips · 38,000 routing points · trunk/twig "
            "12.3x · 1.6s   (press Render Final for full density)")
    w.status(long)
    assert w.statusBar().currentMessage() == "FINAL · 4,500 tips · 1.6s …", (
        w.statusBar().currentMessage())
    assert w.status_text == long and w.statusBar().toolTip().startswith(long)
    w.status("draft: pass 3/24", progress=True)
    assert w._lines[-1][1] == long, w._lines[-1]
    w.show_info()
    assert long in w.info_win.text.toPlainText()
    w.status("wrote box.png")
    assert w.info_win.text.toPlainText().split("\n")[0].endswith(
        "wrote box.png"), "Info does not follow the line"
    w.info_win.close()
    assert A.short_line("wrote box.png  (300 x 400 px, 1s)") == (
        "wrote box.png  (300 x 400 px, 1s)")
    assert A.short_line("failed: the trunk is cut off. Draw it longer.") == (
        "failed: the trunk is cut off …")
    # the done line says it short, and the bar shows it
    w.solve(final=False)
    _settle()
    bar_now = w.statusBar().currentMessage()
    assert bar_now.startswith("draft · ") and " tips · " in bar_now, bar_now
    assert "routing points" in w.status_text, w.status_text
    # the preset in hand, and when it has changed
    keep = w.settings.pop("preset_in_hand", None)
    w._show_preset()
    assert w.lbl_preset.text() == "No preset loaded", w.lbl_preset.text()
    w._set_preset("/somewhere/lung_test.netgrow.json", w.collect())
    assert w.lbl_preset.text() == "Preset lung_test", w.lbl_preset.text()
    v0 = w.k_detail.value()
    w.k_detail.set_value(v0 + 0.5)
    w.collect()
    assert w.lbl_preset.text() == "Preset lung_test, changed", w.lbl_preset.text()
    w.k_detail.set_value(v0)
    w.collect()
    assert w.lbl_preset.text() == "Preset lung_test", w.lbl_preset.text()
    if keep is None:
        w.settings.pop("preset_in_hand", None)
    else:
        w.settings["preset_in_hand"] = keep
    w._show_preset(w.collect())
    print(f"  {len(f)} File entries, {len(v)} View entries; bar: {bar_now}")


def s_look():
    """Version 8, step 8: View > Appearance, Light, Dark and Match Mac,
    kept in the settings and not in a preset, and the grey text, the
    warning red and the help's link follow the window. Offscreen, Qt
    keeps one look whatever is asked, so the scheme asked for is read
    from the call, and dark is put on by hand: a dark palette, and the
    ApplicationPaletteChange a Mac sends every widget when its look
    changes (QApplication.setPalette alone does not reach a label that
    has a palette of its own, which every quiet() label has)."""
    from PyQt6.QtCore import Qt as _Qt
    from PyQt6.QtGui import QColor, QPalette
    assert [a.text() for a in w.menu_look.actions()] == [
        "Light", "Dark", "Match Mac"]
    asked, real = [], QApplication.styleHints

    class Hints:
        def setColorScheme(self, c):
            asked.append(c)
    QApplication.styleHints = staticmethod(lambda: Hints())
    try:
        was = w.settings.get("look", "mac")
        for look, scheme in (("dark", _Qt.ColorScheme.Dark),
                             ("light", _Qt.ColorScheme.Light),
                             ("mac", _Qt.ColorScheme.Unknown)):
            w.look_acts[look].trigger(); app.processEvents()
            assert asked[-1] == scheme, (look, asked)
            assert w.settings["look"] == look, w.settings.get("look")
            assert w.look_acts[look].isChecked()
        assert not any("look" in k for k in w.collect()), "look is in presets"
        w.set_look(was)
    finally:
        QApplication.styleHints = real
    src = open(A.__file__).read()
    assert 'setStyleSheet("color:#6' not in src, "a grey that ignores dark"
    old = QApplication.palette()
    dark = QPalette(old)
    dark.setColor(QPalette.ColorRole.Window, QColor("#323232"))
    dark.setColor(QPalette.ColorRole.WindowText, QColor("#f0f0f0"))
    from PyQt6.QtCore import QEvent

    def look_changed():
        for x in QApplication.allWidgets():
            QApplication.sendEvent(
                x, QEvent(QEvent.Type.ApplicationPaletteChange))
        app.processEvents()
    QApplication.setPalette(dark); look_changed()
    try:
        c = w.lbl_anim.palette().color(QPalette.ColorRole.WindowText)
        assert c.lightness() > 128 and c.alpha() == 170, (c.name(), c.alpha())
        assert A.warn_red() == "#ff8a80" and A.link_blue() == "#7ab8ff"
        if ATLAS.exists():               # the link is the atlas's
            assert "#7ab8ff" in w._section_help("grow")
    finally:
        QApplication.setPalette(old); look_changed()
    c = w.lbl_anim.palette().color(QPalette.ColorRole.WindowText)
    assert c.lightness() < 128, c.name()
    assert A.warn_red() == "#b3261e"
    print("  Appearance: Light, Dark, Match Mac kept in the settings; grey "
          "text, red and links follow a dark window")


def s_help():
    """Version 8, step 6: a "?" on every section's header. It says what
    the section is for, what in it is hidden NOW and why, and links the
    section's page of the atlas; the View menu says why a hidden
    section is greyed."""
    import html as _html
    from sections import HEADER_H, HelpButton
    for k in w.tabs._keys:
        sec = w.tabs.sections[k]
        assert isinstance(sec.help, HelpButton), k
        text = _html.unescape(w._section_help(k))
        if ATLAS.exists():
            assert w.atlas_page(k).exists(), w.atlas_page(k)
            assert w.atlas_page(k).name in text, (k, text)
        else:
            # no atlas in this copy: the "?" still says the rest
            assert "href" not in text, (k, text)
        assert w.section_intro[k] in text, (k, text)
    was = w.cb_kind_net.currentText()
    for kind, gone, kept in (("Single trunk", w.k_exch, w.k_bg),
                             ("Artery and vein", w.k_bg, w.k_exch)):
        w.cb_kind_net.setCurrentText(kind); _settle()
        t = _html.unescape(w._section_help("shape"))
        assert "Hidden now" in t, (kind, t)
        hid = t.split("Hidden now")[1].split("A greyed")[0]
        assert w._widget_name(gone) + " (" in hid, (kind, hid)
        assert w._widget_name(kept) + " (" not in hid, (kind, hid)
        w._sync_view_menu()
        tip = w.section_acts["capillaries"].toolTip()
        assert (tip == w.SECTION_WHY["capillaries"]) == (
            kind == "Single trunk"), (
            kind, tip)
    w.cb_kind_net.setCurrentText(was); _settle()
    sec = w.tabs.sections["grow"]
    g = sec.help.geometry()
    assert g.right() < sec.width() and g.bottom() <= HEADER_H, (g, sec.width())
    sec.help.click(); app.processEvents()
    p = sec.help.popup
    assert p is not None and p.isVisible(), "no popup"
    if ATLAS.exists():
        assert p.label.openExternalLinks() and " href=" in p.label.text()
    else:
        assert " href=" not in p.label.text(), p.label.text()
    p.close(); app.processEvents()
    print(f"  a ? on {len(w.tabs._keys)} sections; Shape's lists what is "
          "hidden, by network kind")


def s_undo():
    """Version 8, step 5: Undo and Redo. A drag is one step; each is named
    for its control; a line width goes back without re-growing, so a
    Final stays a Final; trunk moves go back; a new change empties Redo;
    and a box being typed in takes back only the typing."""
    def quiet():
        t0 = time.time()
        while time.time() - t0 < (A.UNDO_QUIET_MS + 300) / 1000:
            app.processEvents(); time.sleep(0.01)
    _settle(); quiet(); w._record_state()
    assert w.undo_act.shortcut().toString() == "Ctrl+Z"
    assert w.redo_act.shortcut().toString() == "Ctrl+Shift+Z"
    k = w.W["main"]["bundle"]
    twig = w._control_name("bundle")
    v0, n0 = k.value(), len(w._undo)
    for v in (v0 + 0.05, v0 + 0.1, v0 + 0.15):       # a drag
        k.set_value(v); k.changed.emit(); app.processEvents()
    quiet(); _settle(); quiet()
    assert len(w._undo) == n0 + 1, ("a drag is one step", n0, len(w._undo))
    assert w.undo_act.text() == f"Undo {twig}", w.undo_act.text()
    # a line width only redraws, and so does its undo: the Final stays
    w.solve(final=True); _settle(); quiet()
    net = w.net_solved
    assert w._first_final, "no Final to keep"
    tw = w.W["main"]["trunk_pt"]
    t0v = tw.value()
    tw.set_value(t0v + 1); tw.changed.emit(); quiet(); _settle(); quiet()
    width = w._control_name("trunk_pt")
    assert w.undo_act.text() == f"Undo {width}", w.undo_act.text()
    w.undo_act.trigger(); _settle(); quiet()
    assert tw.value() == t0v, tw.value()
    assert w.net_solved is net and w._first_final, "the undo re-grew"
    assert w.redo_act.text() == f"Redo {width}", w.redo_act.text()
    # the Final was grown from the dragged value, so it is a state too
    w.undo_act.trigger(); _settle(); quiet()
    assert abs(k.value() - v0) < 1e-9, (k.value(), v0)
    assert f"undid {twig}" in w.status_text, w.status_text
    w.redo_act.trigger(); _settle(); quiet()
    assert abs(k.value() - (v0 + 0.15)) < 1e-9, k.value()
    w.redo_act.trigger(); _settle(); quiet()
    assert tw.value() == t0v + 1 and not w.redo_act.isEnabled()
    # a new change after an Undo empties Redo
    w.undo_act.trigger(); _settle(); quiet()
    assert w.redo_act.isEnabled()
    k.set_value(v0); k.changed.emit(); quiet(); _settle(); quiet()
    assert not w.redo_act.isEnabled(), "Redo kept after a new change"
    # the trunks
    if not w.is3d:
        old = tuple(w.wA.root)
        _, W = w.area_W()
        w.wA.place((old[0] + 0.05 * W, old[1]), w.wA.direction(),
                   w.wA.length())
        w._save_trunks(); w.solve(final=False); quiet(); _settle(); quiet()
        assert w.undo_act.text() == "Undo Trunks", w.undo_act.text()
        w.undo_act.trigger(); _settle(); quiet()
        assert np.allclose(w.wA.root, old), (w.wA.root, old)
        assert w.redo_act.text() == "Redo Trunks"
    # typing in a box: Undo is the box's, not the app's
    sp = k.spin
    sp.lineEdit().setText(sp.textFromValue(sp.value() + 0.5))
    assert w._typing_in(sp.lineEdit()), "typing not seen"
    sp.lineEdit().setText(sp.textFromValue(sp.value()))
    assert not w._typing_in(sp.lineEdit())
    # a shape loaded starts Undo again: its steps have trunks that are
    # not on the new shape
    n = len(w._undo)
    w._undo_now = dict(w._undo_now, shape="another_shape.svg")
    w._record_state()
    assert not w._undo and not w._redo and w._undo_now["shape"] == (
        w.shape_path), "Undo reaches back past a shape load"
    assert w.undo_act.text() == "Undo" and not w.undo_act.isEnabled()
    print(f"  {n} steps to undo; a drag was one; a Final kept "
          f"through a width undo; trunks back")


def s_plain():
    """Version 8, step 3: plain labels. Every row and tick box in the
    sections starts with a capital; the proposal's renames are on screen;
    a renamed control's tooltip says what app 7 called it, and one that
    only gained a capital or a unit does not. Both networks alike."""
    from PyQt6.QtWidgets import QCheckBox, QFormLayout, QLabel
    rows, lower = 0, []
    for k, pg in w.pages.items():
        labs = [it.widget() for L in pg.w.findChildren(QFormLayout)
                for r in range(L.rowCount())
                for it in [L.itemAt(r, QFormLayout.ItemRole.LabelRole)]
                if it is not None and isinstance(it.widget(), QLabel)]
        labs += pg.w.findChildren(QCheckBox)
        for x in labs:
            t = x.text()
            if t:
                rows += 1
                if not (t[0].isupper() or t[0].isdigit()):
                    lower.append((k, t))
    assert not lower, f"not in sentence case: {lower}"
    WM, WS = w.W["main"], w.W["second"]
    want = {"detail": "Path detail", "jitter": "Jitter",
            "bundle": "Twig branching", "join_ratio": "Smallest side branch, 1 in",
            "murray": "Even thickness", "flow_var": "Lopsided forks",
            "straighten": "Straighten big vessels", "stem_len": "Trunk length",
            "stem_wiggle": "Trunk wiggle, degrees", "stem_bare": "Bare trunk",
            "stem_join_penalty": "Fewer branches on trunk",
            "lobule_gap": "Capillary bed size",
            "cap_repel": "Keep the trees apart",
            "tip_toll": "Route around tips", "trunk_pt": "Trunk width, pt"}
    for key, name in want.items():
        for W in (WM, WS):
            assert _row_label(W[key]) == name, (key, _row_label(W[key]), name)
    assert _row_label(w.k_terms) == "Tips"
    assert _row_label(w.k_draft) == "Draft tips"
    assert _row_label(w.k_mzr) == "Thick vessels forward"
    def label_of(x):
        L, r = A.form_row(x)
        return L.itemAt(r, QFormLayout.ItemRole.LabelRole).widget()
    tip = label_of(w.k_terms).toolTip()
    assert tip.endswith('Called "terminals" in app 7 and in the notes.'), tip
    assert 'Called "stem_join_penalty"' not in tip
    assert "in app 7" not in label_of(w.k_tw).toolTip(), "a unit is no rename"
    assert "in app 7" not in label_of(WM["noise_amp"]).toolTip()
    # A message that sends you to a control names it as the panel does
    from pathlib import Path
    import ast
    tree = ast.parse(Path(A.__file__).read_text())
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef))
            and n.body and isinstance(n.body[0], ast.Expr)
            and isinstance(n.body[0].value, ast.Constant)}
    # the strings the app can show: every literal but a docstring (a
    # comment is not a string at all); f-strings come apart in pieces,
    # so a phrase is looked for within each piece
    src = "\n".join(n.value for n in ast.walk(tree)
                    if isinstance(n, ast.Constant) and isinstance(n.value, str)
                    and id(n) not in docs)
    for stale in ("raise the detail ratio", "Lower the terminals",
                  "Raise the terminals", "on the Look tab", "on the 3D tab",
                  "on the Second tab", "Growth tab (draft terminals"):
        assert stale not in src, stale
    print(f"  {rows} row and tick box names, all in sentence case; "
          f"{len(A.PLAIN)} renamed, each with its app 7 name in the tooltip")


def _shown(x):
    """Is the row x is on (or the box x is) shown, as far as hiding goes?
    A menu (the 3D preview, step 4) is greyed rather than hidden."""
    if isinstance(x, A.QMenu):
        w._sync_view_menu()
        return x.isEnabled()
    L, r = (None, -1) if isinstance(x, A.QGroupBox) else A.form_row(x)
    return L.isRowVisible(r) if L is not None else not x.isHidden()


def _check_shown(want, where):
    bad = [(getattr(x, "title", getattr(x, "text", lambda: type(x).__name__))(),
            on) for x, on in want.items() if _shown(x) != on]
    assert not bad, f"{where}: shown should be {bad}"


def _by_kind(two):
    """What hides with the network type, on a flat shape."""
    return {w.k_exch: two, w.k_bg: not two, w.chk_guide: not two,
            w.grp_grow: not two, w.cb_color: not two, w.cb_cmap: not two,
            w.col_btn["A"]: two, w.k_blend: two, w.box_sep: two}


def s_hide_flat():
    """Version 8, step 2b: what depends on what you are MAKING is hidden,
    and comes back as it was. On the flat lung, by the network type: the
    Capillaries section, and the rows _hide_what_does_not_apply names."""
    T = w.tabs
    kind = w.cb_kind_net.currentText()
    assert w.is3d is False
    flat = {w.cb_grow: False, w.menu_prev: False, w.chk_draw_layers: True,
            w.grp_layers: True, w.k_mzr: True, w.box_relief: True,
            w.cb_lattice: True, w.k_jit: True}
    T.restore(["capillaries"])
    w.cb_kind_net.setCurrentText("Artery and vein")
    _check_shown({**flat, **_by_kind(True)}, "flat, artery and vein")
    assert not T.section(w.tab_caps).isHidden()
    assert not T.section(w.tab_anim).isHidden()
    assert T.open_keys() == ["capillaries"], T.open_keys()
    grow_av = len(w.pages["grow"].more.names)
    w.cb_kind_net.setCurrentText("Single trunk")
    _check_shown({**flat, **_by_kind(False)}, "flat, single trunk")
    assert T.section(w.tab_caps).isHidden(), "Capillaries shows for one tree"
    assert T.open_keys() == [], T.open_keys()
    grow_one = len(w.pages["grow"].more.names)
    # follow the draft and Grow in rounds with its three dials
    assert grow_one - grow_av == 5, (grow_one, grow_av)
    # hidden is hidden only: it comes back OPEN, as it was left
    w.cb_kind_net.setCurrentText("Artery and vein")
    assert T.open_keys() == ["capillaries"], T.open_keys()
    w.cb_kind_net.setCurrentText(kind)
    T.restore(["shape"])
    print(f"  one tree hides Capillaries and {sum(not v for v in _by_kind(False).values())}"
          f" rows or boxes, artery and vein {sum(not v for v in _by_kind(True).values())};"
          f" Grow's More holds {grow_one} and {grow_av}; Capillaries came back open")


def s_hide_volume():
    """Inside a mesh: no animation (both draw in the plane), no relief
    (the mesher ignores it in space), no layers, no grow in rounds, no
    separating, and the 3D-only Shape rows appear."""
    T = w.tabs
    assert w.is3d == "volume", w.is3d
    _check_shown({w.cb_grow: True, w.menu_prev: True, w.chk_draw_layers: False,
                  w.grp_layers: False, w.k_mzr: False, w.box_relief: False,
                  w.grp_grow: False, w.box_sep: False, w.cb_lattice: True,
                  w.k_jit: True}, "inside a mesh")
    assert T.section(w.tab_anim).isHidden(), "Animation shows on a mesh"
    print(f"  inside a mesh: Animation hidden; 3D export's More holds "
          f"{len(w.pages['3d'].more.names)}")


def s_hide_skin():
    """On a skin the points come from the mesh: no point pattern or
    jitter. Separating works on a skin, for artery and vein."""
    assert w.is3d == "surface", w.is3d
    _check_shown({w.cb_lattice: False, w.k_jit: False,
                  w.box_sep: w.cap_mode(), w.cb_grow: True,
                  w.k_mzr: False}, "on a skin")
    assert w.tabs.section(w.tab_anim).isHidden()
    print(f"  on a skin: point pattern and jitter hidden; Grow's More holds "
          f"{len(w.pages['grow'].more.names)}")


def s_hide_back():
    """Back on a flat shape, everything the mesh hid is back."""
    assert w.is3d is False
    _check_shown({w.cb_grow: False, w.menu_prev: False, w.k_mzr: True,
                  w.box_relief: True, w.grp_layers: True, w.cb_lattice: True,
                  w.k_jit: True}, "back to flat")
    assert not w.tabs.section(w.tab_anim).isHidden()
    print("  back to flat: Animation, relief, layers, point pattern back")


def s_guard():
    """A handler that throws must NOT abort the process. That is what
    turned a one-line type error into a lost high-resolution render."""
    A.QMessageBox.critical = staticmethod(lambda *a, **k: None)
    real = w.draw_kwargs
    w.draw_kwargs = lambda: {"nonsense_argument": 1}
    w.redraw_only()
    w.draw_kwargs = real
    print("  survived a deliberately broken redraw:",
          w.status_text[:60])
    w.redraw_only()
    print("clean exit")


# ----------------------------------------------------------------------
# 3D shapes: the one thing version 6 adds
# ----------------------------------------------------------------------
def s_mesh_volume():
    """Load a mesh and grow inside it. The trunk comes from the file."""
    w.cb_grow.setCurrentText("Filling the shape")
    w.load_shape(content("meshes/bean_trunk.obj"))
    assert w.is3d == "volume", w.is3d
    assert len(w.trunks3d) == 1, w.trunks3d
    assert not w.wA.visible, "the drag handles must hide on a 3D shape"
    assert w._shape_tmp is None, "a mesh kept the last SVG's pictures"
    print(f"  mesh loaded as a volume: {len(w.trunks3d)} trunk from the file")


def s_mesh_grown():
    n = w.net
    assert n.pos.shape[1] == 3, n.pos.shape
    assert n.outside_count() == 0, n.outside_count()
    w.redraw_only()
    assert len(w.ax.collections) == 1, len(w.ax.collections)
    print(f"  grew inside it: {len(n.pos):,} nodes, "
          f"{n.outside_count()} outside, and the preview drew")


def s_mesh_orbit():
    """Turning the shape must change the picture and nothing else."""
    w.cb_prev.setCurrentText("Wireframe")     # the mode you drag in
    w.shade_timer.stop()
    w.redraw_only()
    before = w.ax.collections[0].get_segments()[0].copy()
    az = w.view_az
    w.view_az += 55.0
    w.redraw_only()
    after = w.ax.collections[0].get_segments()[0]
    assert not np.allclose(before, after), "orbiting did not move anything"
    assert w.net is not None and len(w.net.pos), "orbiting must not re-solve"
    w.view_az = az
    w.redraw_only()
    print("  orbiting turns the picture and does not re-solve")


def s_mesh_shade():
    w.cb_prev.setCurrentText("Wireframe, then shaded")
    w._build_shade()
    kinds = [type(c).__name__ for c in w.ax.collections]
    assert "PolyCollection" in kinds, kinds
    V, F, base = w._shade
    assert len(base) == len(F), (
        f"the shaded preview needs one base colour per face when two "
        f"networks share the depth sort: {len(base)} for {len(F)}")
    # and starting a drag must abandon a pending pass
    w.shade_timer.start(5_000)
    w.on_press(Ev(w.ax, xy=(0.0, 0.0), disp=(10, 10)))
    assert not w.shade_timer.isActive(), "a new drag must cancel the shade"
    w._orbit = None
    print(f"  shaded preview: {len(F):,} triangles, and a new drag "
          f"cancels a pending one")


def s_mesh_export():
    m = nm.build(w.net, w.mesh_params())
    assert m.world is True, "a 3D network must keep the mesh's own units"
    assert m.canvas is None, "no artboard for a 3D network"
    V = np.asarray(m.V)
    lo, hi = w.domain.bounds()
    assert (V.min(0) >= lo - 1e-6).all() and (V.max(0) <= hi + 1e-6).all()
    from matplotlib.figure import Figure
    for ext in ("png", "svg"):
        fig = Figure(figsize=(4, 4 * w.view_aspect()))
        ax = fig.add_axes([0, 0, 1, 1])
        w.draw_into(ax)
        fig.savefig(os.path.join(OUT3D, "view." + ext),
                    facecolor="white")
    print(f"  exports: {len(V):,} tube points in the mesh's own units, "
          f"and PNG and SVG of the view")


def s_mesh_surface():
    w.cb_grow.setCurrentText("On its surface")
    w.load_shape(content("meshes/leaf.obj"))
    assert w.is3d == "surface", w.is3d
    print("  same file read as a skin instead")


def s_mesh_surface_grown():
    n = w.net
    assert n.pos.shape[1] == 3
    off = np.linalg.norm(n.pos - w.domain.project(n.pos), axis=1)
    assert off.max() < 0.05 * w.domain.W, off.max()
    w.redraw_only()
    print(f"  grew on the skin: {len(n.pos):,} nodes lying on it")


def _sphere_obj(extra, lines):
    """A plain sphere of radius 1, poles on y, as Modeler makes one, with
    extra points and faces (each a list) and trunk polygons (pairs of
    point indices, where -1 is the first extra point, -2 the second...)
    Returns the path of an OBJ in a scratch folder."""
    n_lat, n_lon = 10, 16
    V = [(0.0, 1.0, 0.0)]
    for i in range(1, n_lat):
        t = np.pi * i / n_lat
        for j in range(n_lon):
            f = 2 * np.pi * j / n_lon
            V.append((np.sin(t) * np.cos(f), np.cos(t),
                      np.sin(t) * np.sin(f)))
    V.append((0.0, -1.0, 0.0))
    ring = lambda i, j: 1 + (i - 1) * n_lon + (j % n_lon)
    F = [(0, ring(1, j + 1), ring(1, j)) for j in range(n_lon)]
    for i in range(1, n_lat - 1):
        for j in range(n_lon):
            F.append((ring(i, j), ring(i, j + 1), ring(i + 1, j + 1),
                      ring(i + 1, j)))
    s = len(V) - 1
    F += [(s, ring(n_lat - 1, j), ring(n_lat - 1, j + 1))
          for j in range(n_lon)]
    n0 = len(V)
    pts, faces = extra
    V += [tuple(p) for p in pts]
    F += [tuple(n0 + i for i in f) for f in faces]
    path = os.path.join(tempfile.mkdtemp(prefix="netgrow_sphere_"),
                        "sphere.obj")
    with open(path, "w") as fh:
        for v in V:
            fh.write("v %r %r %r\n" % tuple(v))
        fh.write("g sphere\n")
        for f in F:
            fh.write("f " + " ".join(str(i + 1) for i in f) + "\n")
        fh.write("g trunks\n")
        for a, b in lines:
            a = a if a >= 0 else n0 + (-a - 1)
            b = b if b >= 0 else n0 + (-b - 1)
            fh.write(f"l {a + 1} {b + 1}\n")
    return path


def _settle(limit=180):
    """Wait for a solve that may FAIL. The idle loop waits for a network to
    exist, which a failed artery-and-vein solve never makes, so a step
    that can fail has to wait for itself."""
    t0 = time.time()
    while time.time() - t0 < limit:
        app.processEvents()
        if (w.worker is None and not w.debounce.isActive()
                and not w.debounce2.isActive() and w._pending is None):
            return
        time.sleep(0.02)
    raise AssertionError("the solve never settled")


def _keep():
    return dict(kind=w.cb_kind_net.currentText(), det=w.k_detail.value(),
                draft=w.k_draft.value(), bare=w.k_sbare.value(),
                slen=w.k_slen.value())


def _restore(k):
    w.cb_kind_net.setCurrentText(k["kind"])
    w.k_detail.set_value(k["det"])
    w.k_draft.set_value(k["draft"])
    w.k_sbare.set_value(k["bare"])
    w.k_slen.set_value(k["slen"])
    _settle()


def _skin_greys():
    """(point pattern on, jitter on, the Density box's skin line shown,
    'The shape outline' on, 'The drawing's colours' on)"""
    m = w.cb_tips.model()
    on = {m.item(i).text(): m.item(i).isEnabled()
          for i in range(w.cb_tips.count())}
    return (w.cb_lattice.isEnabled(), w.k_jit.isEnabled(),
            not w.lbl_skin_pts.isHidden(), on["The shape outline"],
            on["The drawing's colours"])


def s_mesh_skin_trunk():
    """A trunk polygon standing straight out of a skin grows from where it
    touches. Joe's sphere_v001, 17 September 2026: drawn that way, artery
    and vein failed with "no lobules could be formed; raise the detail
    ratio or lobule_gap", because the trunk stepped off the skin and the
    artery reached 4 of 42,100 routing points. His own density: 4,754
    draft terminals at detail 3.15, bare fraction 0.78."""
    keep = _keep()
    w.cb_kind_net.setCurrentText("Artery and vein")
    w.k_detail.set_value(3.15)
    w.k_draft.set_value(4754)
    w.k_sbare.set_value(0.78)
    w.k_slen.set_value(0.08)
    w.cb_grow.setCurrentText("On its surface")
    w.load_shape(_sphere_obj(([(0, 1.32, 0), (0, -1.32, 0)], []),
                             [(0, -1), (145, -2)]))
    _settle()
    msg = w.status_text
    assert w.net is not None and "capillary joins" in msg, msg
    shown = w.lbl_root.text()
    assert "stands straight out" in shown and "Check:" not in shown, shown
    print(f"  standing trunks on a skin grow: {msg[:70]}...")
    print("  and the Shape tab says those trunks start with no run")
    # on a skin, point pattern and jitter are not read, and a closed one
    # has no outline: greyed out, with the reason on screen
    assert _skin_greys() == (False, False, True, False, False), _skin_greys()
    assert "no outline" in w.lbl_why.text(), w.lbl_why.text()
    print("  and on a closed skin point pattern, jitter, the outline and "
          "the drawing's colours are greyed, saying why")
    _restore(keep)


def s_mesh_cut_off():
    """A trunk that reaches nothing says so, and says it about the TRUNK:
    a root in a small cube beside the sphere, in the same layer, which
    the lattice is too coarse to reach into."""
    keep = _keep()
    cube = [(3 + x, y, z) for x in (-.03, .03) for y in (-.03, .03)
            for z in (-.03, .03)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6),
             (0, 2, 6, 4), (1, 5, 7, 3)]
    path = _sphere_obj((cube + [(3, 0.2, 0), (3, 0, 0), (0, -1.3, 0),
                                (0, -0.7, 0)], faces),
                       [(-9, -10), (-11, -12)])
    w.cb_kind_net.setCurrentText("Artery and vein")
    w.k_draft.set_value(150)
    w.cb_grow.setCurrentText("Filling the shape")
    w.load_shape(path)
    _settle()
    msg = w.status_text
    assert ("artery trunk is connected to nothing" in msg
            or "artery trunk is shut in a small pocket" in msg), msg
    assert "detail ratio and terminal size are not the cause" in msg, msg
    print(f"  artery and vein: {msg[:110]}...")
    # inside a mesh the pattern works and the outline is its skin
    assert _skin_greys()[:4] == (True, w.cb_lattice.currentText() != A.DART,
                                 False, True), _skin_greys()
    assert _skin_greys()[4] is False, "a mesh has no drawing's colours"

    w.cb_kind_net.setCurrentText("Single trunk")
    _settle()
    msg = w.status_text
    assert w.net is not None and w.net.empty, "a single trunk grew after all"
    assert "connected to nothing" in msg, msg
    assert "Raise the terminals" not in msg, msg
    print(f"  single trunk: {msg[:110]}...")
    _restore(keep)


def s_mesh_flat_sheet():
    """A perfectly flat mesh grows on its skin, tufts work in 3D, and a
    flat mesh asked to be FILLED says it is flat. Until 18 September 2026
    the first crashed 3D Delaunay ("initial simplex is flat"), tufts gave
    one capillary join in any mesh, and the third divided by zero."""
    keep = _keep()
    V = [(-1 + 0.2 * i, 0.0, -1 + 0.2 * j) for i in range(11)
         for j in range(11)]
    F = [(i * 11 + j, i * 11 + j + 1, i * 11 + j + 12, i * 11 + j + 11)
         for i in range(10) for j in range(10)]
    V += [(-0.9, 0.0, 0.0), (-0.9, 0.4, 0.0), (0.9, 0.0, 0.0),
          (0.6, 0.2, 0.0)]
    path = os.path.join(tempfile.mkdtemp(prefix="netgrow_flat_"),
                        "flat_sheet.obj")
    with open(path, "w") as fh:
        for v in V:
            fh.write("v %r %r %r\n" % v)
        fh.write("g sheet\n")
        for f in F:
            fh.write("f " + " ".join(str(k + 1) for k in f) + "\n")
        fh.write("g trunks\nl 122 123\nl 124 125\n")
    w.cb_kind_net.setCurrentText("Single trunk")
    w.cb_grow.setCurrentText("On its surface")
    w.load_shape(path)
    _settle()
    assert w.net is not None and not w.net.empty and len(w.net.pos) > 200, (
        w.status_text)
    print(f"  a flat sheet grows on its skin: {len(w.net.pos):,} nodes")

    w.sp_tufts.setValue(8)
    w.k_tuft_size.spin.setValue(0.15)
    w.cb_tips.setCurrentText("Scattered tufts")
    _settle()
    tips = getattr(w.net, "n_inlets", 0)
    assert "8 placed" in w.lbl_tufts.text() and tips >= 16, (
        w.lbl_tufts.text(), tips, w.status_text)
    print(f"  and grows to 8 scattered tufts on it: {tips} tips")
    w.cb_tips.setCurrentText("Fill the shape")
    _settle()

    said = []
    saved = A.QMessageBox.warning
    A.QMessageBox.warning = staticmethod(lambda *a, **k: said.append(a[2]))
    try:
        w.cb_grow.setCurrentText("Filling the shape")
        _settle()
    finally:
        A.QMessageBox.warning = saved
    assert said and "is flat, so it has no inside" in said[0], said
    assert w.cb_grow.currentText() == "On its surface", (
        "the grow combo no longer says what is loaded")
    print(f"  asked to fill it: {said[0][:60]}...")
    _restore(keep)


def s_mesh_back_to_flat():
    """And a flat shape still works afterwards, which is the whole test."""
    w.cb_tips.setCurrentText("Fill the shape")
    w.load_shape(str(A.DEFAULT_SHAPE))
    assert w.is3d is False, w.is3d
    assert w.wA.visible, "the drag handles must come back for a flat shape"
    g = _skin_greys()
    assert g[0] and not g[2] and g[3] and g[4], g
    print("  and a flat shape loads again, handles and all")


def s_mesh_flat_ok():
    assert w.net.pos.shape[1] == 2, w.net.pos.shape
    w.redraw_only()
    print(f"  flat again: {len(w.net.pos):,} nodes in the plane")


# ----------------------------------------------------------------------
# presets: save and load the whole workbench
# ----------------------------------------------------------------------
def s_preset_table():
    """Every saved key is reachable in BOTH directions.

    The control table is the only thing that goes both ways, so a control
    added without a line in it would save and never load, silently. This
    is the test that makes that impossible: it is the reason the table
    exists rather than two hand-written lists.
    """
    keys = {k for k, _w, _kind, _c in w._control_table()}
    derived = {"fast_sample", "lattice", "cap_colours", "second_cap_colours",
               "second_name"}
    got = set(w.collect())
    missing = (set(A.DEFAULTS) - keys - derived)
    assert not missing, (
        f"in DEFAULTS but in neither the control table nor the derived "
        f"set, so they save and never load: {sorted(missing)}")
    assert got >= set(A.DEFAULTS), (
        f"collect() drops {sorted(set(A.DEFAULTS) - got)}")
    print(f"  control table: {len(keys)} controls + {len(derived)} derived, "
          f"covering all {len(A.DEFAULTS)} saved keys")


def s_preset_roundtrip():
    """collect -> apply -> collect must be identical. If applying a value
    changes it, a preset would not survive being loaded twice."""
    before = w.collect()
    notes = w.apply_params(before)
    assert not notes, notes
    after = w.collect()
    bad = {k: (before[k], after[k]) for k in before
           if not _same(before[k], after[k])}
    assert not bad, f"changed by a round trip: {bad}"
    print(f"  round trip clean over {len(before)} keys")


def _same(a, b):
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) < 1e-9
    return a == b


def s_preset_save_load():
    """Save, change things, load, and get the saved state back."""
    w.k_terms.set_value(3100)
    w.k_bundle.set_value(0.93)
    w.cb_color.setCurrentText("Depth")
    w.sp_segments.setValue(3)
    w.ed_two_name.setText("bronchi")
    w.ed_surface.setText("blood")         # the one text box in the table
    saved = w.collect()
    fn = tempfile.mktemp(suffix=".netgrow.json")
    A.QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (fn, ""))
    w.save_preset()
    assert os.path.exists(fn), "no preset written"
    import json as _j
    d = _j.load(open(fn))
    assert d["app"] == "netgrow_app8" and "params" in d
    assert d["shape"] == w.shape_path, (d["shape"], w.shape_path)

    # now move everything away from what was saved
    w.k_terms.set_value(900)
    w.k_bundle.set_value(0.61)
    w.cb_color.setCurrentText("Solid")
    assert w.cb_color.currentText() == "Solid"
    w.sp_segments.setValue(1)
    w.ed_two_name.setText("something-else")
    w.ed_surface.setText("")
    assert w.collect()["terminals"] != saved["terminals"]

    A.QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (fn, ""))
    w.load_preset()                       # same shape, so nothing is asked
    got = w.collect()
    bad = {k: (saved[k], got[k]) for k in saved if not _same(saved[k], got[k])}
    assert not bad, f"not restored: {bad}"
    print(f"  saved and restored {len(saved)} settings, "
          f"including the name {got['second_name']!r} and the one surface "
          f"{got['m_surface']!r}")
    w.ed_surface.setText("")
    os.unlink(fn)


def s_preset_settings_only():
    """A preset from another shape, applied WITHOUT changing the shape.
    This is what carries one look onto a new drawing."""
    here = w.shape_path
    fn = tempfile.mktemp(suffix=".netgrow.json")
    import json as _j
    body = {"app": "netgrow_app6", "format": 1, "saved": "test",
            "shape": "/nowhere/that/exists/other.svg",
            "params": dict(w.collect(), terminals=2222, bundle=0.77),
            "roots": {}, "roots_v": {}}
    _j.dump(body, open(fn, "w"))
    w.k_terms.set_value(500)
    # answer the dialog: settings only
    w._ask_about_shape = lambda *a, **k: (False, body["shape"])
    A.QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (fn, ""))
    w.load_preset()
    assert w.shape_path == here, (
        f"settings-only changed the shape to {w.shape_path}")
    assert int(w.k_terms.value()) == 2222, w.k_terms.value()
    print(f"  settings-only: terminals now {int(w.k_terms.value())}, "
          f"shape still {os.path.basename(here)}")
    os.unlink(fn)


def _trunks_at(want, wantv, tol=1e-9):
    """The two first-network handles are where a preset's trunks say."""
    _, W = w.area_W()
    for h, r in ((w.wA, want), (w.wV, wantv)):
        assert np.allclose(h.root, r[:2], atol=tol), (h.root, r[:2])
        assert np.allclose(h.direction(), r[2:4], atol=1e-6), (
            h.direction(), r[2:4])
        assert abs(h.length() / W - r[4]) < 1e-6, (h.length() / W, r[4])


def s_preset_same_shape_trunks():
    """A preset whose shape is ALREADY OPEN puts the trunks where it has
    them. Until 20 December 2026 they went into the settings while the
    handles stayed where they were last dragged, so Joe's lung preset grew
    one network when the lung was open and another when it was not."""
    assert not w.is3d and w.shape_path, w.shape_path
    fn = tempfile.mktemp(suffix=".netgrow.json")
    A.QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (fn, ""))
    w.save_preset()
    import json as _j
    d = _j.load(open(fn))
    want, wantv = d["roots"][w.shape_path], d["roots_v"][w.shape_path]
    # one of the content folder's shapes says so (request 50, step 2)
    assert d.get("shape_in_content") == A.shape_in_content(w.shape_path), d
    # drag both trunks somewhere else, as a mouse would leave them
    _, W = w.area_W()
    for h in (w.wA, w.wV):
        h.place(tuple(h.root + 0.04 * W * h.direction()), h.direction(),
                0.8 * h.length())
    w._save_trunks()
    assert not np.allclose(w.settings["roots"][w.shape_path], want)
    A.QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (fn, ""))
    w.load_preset()                       # same shape, so nothing is asked
    _trunks_at(want, wantv)
    assert np.allclose(w.settings["roots"][w.shape_path], want)
    assert "settings only" not in w.status_text, w.status_text
    print("  a preset of the shape already open puts its trunks back")
    os.unlink(fn)


SHAPE_BEFORE = {}


def s_preset_relative_shape():
    """The presets that come with the app name their shape by its place
    in the content folder, so they load on any machine: the shape is
    found there and the trunks are filed under the path it has here."""
    import json as _j
    SHAPE_BEFORE["path"] = w.shape_path
    SHAPE_BEFORE["ask"] = w.__dict__.get("_ask_about_shape")
    # circle_2 is artery and vein at 40,000 tips: the steps after this
    # one want the controls they had
    SHAPE_BEFORE["params"] = w.collect()
    src = _j.load(open(A.CONTENT_DIR / "presets" / "circle_2.netgrow.json"))
    rel = "svg/basic_svg/circle_2.svg"
    body = dict(src, shape=rel)
    for k in A.TRUNK_KEYS:
        v = A.preset_trunk(src.get(k), src.get("shape"))
        body[k] = {rel: v} if v is not None else {}
    fn = tempfile.mktemp(suffix=".netgrow.json")
    _j.dump(body, open(fn, "w"))
    found = str((A.CONTENT_DIR / rel).resolve())
    assert A.preset_shape(body, fn) == found, A.preset_shape(body, fn)
    # a missing absolute path falls back on shape_in_content ...
    assert A.preset_shape({"shape": "/gone/circle_2.svg",
                           "shape_in_content": rel}) == found
    # ... and a path that is there is used exactly as saved
    assert A.preset_shape({"shape": found + "",
                           "shape_in_content": "svg/lung_01.svg"}) == found
    asked = []
    w._ask_about_shape = lambda name, shape: (asked.append(shape)
                                              or (True, shape))
    A.QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (fn, ""))
    w.load_preset()
    assert asked == [found], asked
    assert w.shape_path == found, w.shape_path
    _trunks_at(body["roots"][rel], body["roots_v"][rel])
    for k in A.TRUNK_KEYS:
        assert rel not in w.settings.get(k, {}), f"{k} kept the relative key"
    print(f"  a preset naming {rel} loads it from the content folder, "
          f"trunks and all")
    os.unlink(fn)


def s_preset_relative_back():
    """Back to the shape and the controls the steps before had, for the
    steps after."""
    if SHAPE_BEFORE.get("ask") is not None:
        w._ask_about_shape = SHAPE_BEFORE["ask"]
    else:
        w.__dict__.pop("_ask_about_shape", None)
    notes = w.apply_params(SHAPE_BEFORE["params"])
    assert not notes, notes
    w.load_shape(SHAPE_BEFORE["path"])
    assert w.shape_path == SHAPE_BEFORE["path"]
    got = w.collect()
    bad = {k: (v, got[k]) for k, v in SHAPE_BEFORE["params"].items()
           if not _same(v, got[k])}
    assert not bad, f"not put back: {bad}"


def s_own_folder():
    """A copy of the app with a folder of its own (netgrow_paths.USER):
    settings there and never Joe's older files, presets saved there, Load
    preset opening on the app's own until there are some, and the first
    export of one of the app's shapes going to Pictures. Joe's project
    has none, and is exactly as it was."""
    home = Path.home() / ".branching_networks" / "settings_v8.json"
    if A.USER_DIR is None:
        assert A.SETTINGS_HOME == home, A.SETTINGS_HOME
    else:
        assert A.SETTINGS_HOME == A.USER_DIR / "settings.json"
        assert not A.SETTINGS_INHERIT
    assert not A.SETTINGS_INHERIT        # the test pins its own file
    was = A.USER_DIR
    mine = Path(tempfile.mkdtemp(prefix="bn_own_"))
    try:
        A.USER_DIR = None
        assert w.preset_dir() == A.CONTENT_DIR / "presets"
        assert w.preset_open_dir() == A.CONTENT_DIR / "presets"
        A.USER_DIR = mine
        # looking for presets makes no folder; saving one does
        assert w.preset_open_dir() == A.CONTENT_DIR / "presets"
        assert not (mine / "presets").exists(), "a load made the folder"
        assert w.preset_dir() == mine / "presets" and w.preset_dir().is_dir()
        assert w.preset_open_dir() == A.CONTENT_DIR / "presets"
        (mine / "presets" / "x.netgrow.json").write_text("{}")
        assert w.preset_open_dir() == mine / "presets"
        if A.shape_in_content(w.shape_path) and not w._export_mem():
            pics = Path.home() / "Pictures"
            old = w.settings.pop("export_dirs", None)
            try:
                assert w._export_dir("png") == str(
                    pics if pics.is_dir() else Path.home())
            finally:
                if old is not None:
                    w.settings["export_dirs"] = old
    finally:
        A.USER_DIR = was
    print("  own folder: settings, presets and first exports placed")


def s_preset_unknown_value():
    """A preset naming something this build has never heard of must load
    everything else and SAY so, not refuse the lot or fail silently.

    setCurrentText on an unknown value does nothing at all, which is a
    trap this project has already been caught by once."""
    p = dict(w.collect(), cmap="no_such_colour_map", terminals=1750)
    notes = w.apply_params(p)
    assert any("cmap" in n for n in notes), notes
    assert int(w.k_terms.value()) == 1750, "it gave up instead of continuing"
    print(f"  unknown value reported and the rest applied: {notes[0]}")
    # put the density back where the rest of the run expects it
    w.cb_cmap.setCurrentText("inferno")
    w.sp_segments.setValue(1)
    w.k_terms.set_value(2500)
    w.k_draft.set_value(600)
    # A preset test SETS controls and then loads them back, so it leaves
    # whatever it saved switched on. Everything after it would then run
    # with a setting it never asked for, which is how this block first
    # broke the 3D export check three steps later.


steps.extend([s_preset_table, s_preset_roundtrip, s_preset_save_load,
              s_preset_settings_only, s_preset_same_shape_trunks,
              s_preset_relative_shape, s_preset_relative_back,
              s_own_folder, s_preset_unknown_value])


# ----------------------------------------------------------------------
# a preset beside every export (Joe, 19 September 2026)
# ----------------------------------------------------------------------
AP = {}                     # what the steps below hand each other


class _FakeSize:
    """The PNG size dialog, answered small so this stays quick."""
    def __init__(self, *a, **k):
        pass

    def exec(self):
        return 1

    def width_px(self):
        return 300


# The animation export dialog was faked here until 23 September 2026.
# There is no dialog now: format, frames, size, speed, hold and watching
# are controls on the Animation tab, so a step sets the widgets like any
# other control and `_anim` only has to answer the file chooser.
# The smallest animation the real controls allow: the frame count stops
# at 12 and the width at 200, where the faked dialog could return 3 and
# 120. Being the widget's own floor is the point: a test that sets a
# value the user cannot is testing something the user cannot reach.
ANIM_FILE = dict(anim_frames=12, anim_px=200, anim_fps=10, anim_hold=0)
ANIM_WATCH = [False]        # one step turns this on


def _anim_file():
    """What the tab says the file will be, the way the old dialog's
    `values()` said it."""
    return dict(anim_kind=1 if A.is_gif(w.cb_kind_out.currentText()) else 0,
                anim_frames=int(w.sp_frames_out.value()),
                anim_px=int(w.sp_px_out.value()),
                anim_fps=int(w.sp_fps_out.value()),
                anim_hold=int(w.sp_hold_out.value()))


def _png(path):
    """Export PNG through the real handler, into `path`."""
    real, A.ExportDialog = A.ExportDialog, _FakeSize
    A.QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (path, ""))
    try:
        w.export_png()
    finally:
        A.ExportDialog = real
    assert os.path.exists(path), f"export_png wrote no {path}"


def _read(path):
    import json as _j
    with open(path) as fh:
        return _j.load(fh)


def _fingerprint(net):
    a, b, _f = net.segments()
    return np.vstack([a, b])


def _other(v, a=0.61, b=0.93):
    return a if abs(v - a) > 1e-6 else b


def s_auto_off():
    """Unticked, which is how it starts, an export writes NO preset: it
    does exactly what it did before the box existed."""
    assert not w.chk_auto_preset.isChecked(), "the box must start unticked"
    d = tempfile.mkdtemp(prefix="netgrow_auto_")
    AP["dir"] = d
    _png(os.path.join(d, "plain.png"))
    left = sorted(os.listdir(d))
    assert left == ["plain.png"], f"unticked, yet it wrote {left}"
    # kept in the settings, like "number the exports", not in a preset
    w.chk_auto_preset.setChecked(True)
    assert w.settings.get("export_preset") is True, w.settings.get(
        "export_preset")
    assert "export_preset" not in w.collect(), "it is a habit, not a look"
    w.solve(final=False)                  # the panel and the picture agree
    print("  unticked: the PNG alone; ticked: remembered in the settings")


def s_auto_png_svg():
    """my_image.png gets my_image.netgrow.json, holding exactly what is on
    the panel, and an SVG of the same network under the same name joins
    that preset rather than writing a second one."""
    d = AP["dir"]
    _png(os.path.join(d, "pic.png"))
    p = os.path.join(d, "pic.netgrow.json")
    assert os.path.exists(p), f"no preset beside pic.png: {os.listdir(d)}"
    got = _read(p)
    now = w.collect()
    bad = {k: (got["params"].get(k), now[k]) for k in now
           if not _same(got["params"].get(k), now[k])}
    assert not bad, f"the preset is not what the panel says: {bad}"
    assert got["shape"] == w.shape_path, (got["shape"], w.shape_path)
    assert got["roots"].get(w.shape_path), "the trunk positions are missing"
    e = got["exports"]
    assert (len(e) == 1 and e[0]["kind"] == "png"
            and e[0]["files"] == ["pic.png"] and e[0]["width_px"] == 300
            and e[0]["network"] == "draft" and not e[0].get("settling")), e
    msg = w.status_text
    assert "preset pic.netgrow.json" in msg, msg

    A.QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (os.path.join(d, "pic.svg"), ""))
    w.export_svg()
    files = [f for x in _read(p)["exports"] for f in x["files"]]
    assert files == ["pic.png", "pic.svg"], files
    assert not os.path.exists(os.path.join(d, "pic.svg.netgrow.json"))
    AP["bundle"] = now["bundle"]
    print(f"  pic.png -> pic.netgrow.json, {len(now)} settings; pic.svg "
          f"joined it: {files}")
    # a control that re-grows, for the next step
    w.k_bundle.set_value(_other(now["bundle"]))
    w.solve(final=False)


def s_auto_protect():
    """Three ways a preset could be lost, and none of them may happen."""
    d = AP["dir"]
    # 1. The settings changed, so pic.lwo must NOT write over the preset
    #    of pic.png, which is still there. Written over, that picture
    #    would silently carry another export's settings.
    before = open(os.path.join(d, "pic.netgrow.json")).read()
    w.cb_format.setCurrentText("LWO for LightWave")
    A.QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (os.path.join(d, "pic.lwo"), ""))
    w.export_3d()
    assert open(os.path.join(d, "pic.netgrow.json")).read() == before, (
        "pic.png's preset was written over by pic.lwo's")
    p2 = os.path.join(d, "pic.lwo.netgrow.json")
    assert os.path.exists(p2), sorted(os.listdir(d))
    got = _read(p2)
    assert _same(got["params"]["bundle"], w.k_bundle.value())
    assert got["exports"][-1]["files"] == ["pic.lwo"], got["exports"]
    assert "pic.lwo.netgrow.json" in w.status_text

    # 2. But a file written over takes its preset with it: q.png, other
    #    settings, q.png again leaves ONE preset, the new one. (Only the
    #    name is being tested, so no re-grow is needed in between.)
    _png(os.path.join(d, "q.png"))
    w.k_bundle.set_value(AP["bundle"])
    _png(os.path.join(d, "q.png"))
    got = _read(os.path.join(d, "q.netgrow.json"))
    assert len(got["exports"]) == 1, got["exports"]
    assert _same(got["params"]["bundle"], AP["bundle"]), got["params"]["bundle"]
    assert not os.path.exists(os.path.join(d, "q.png.netgrow.json"))

    # 3. A preset saved BY HAND is never written over, even when it holds
    #    the same settings: it carries no list of files to reason about.
    hand = os.path.join(d, "hand.netgrow.json")
    A.QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (hand, ""))
    w.save_preset()
    kept = open(hand).read()
    _png(os.path.join(d, "hand.png"))
    assert open(hand).read() == kept, "a hand-saved preset was written over"
    assert os.path.exists(os.path.join(d, "hand.png.netgrow.json"))
    print("  pic.lwo beside pic.png with other settings -> "
          "pic.lwo.netgrow.json; q.png written over -> its preset replaced; "
          "hand.netgrow.json untouched -> hand.png.netgrow.json")
    w.solve(final=False)                  # the picture matches again


def s_auto_final_start():
    w.solve(final=True)


def s_auto_final_export():
    """A Final on screen, and the preset says so."""
    assert w._first_final, "the Final did not arrive"
    d = AP["dir"]
    _png(os.path.join(d, "fin.png"))
    got = _read(os.path.join(d, "fin.netgrow.json"))
    assert got["exports"][-1]["network"] == "final", got["exports"]
    AP["fp"] = _fingerprint(w.net_solved)
    AP["fp_drawn"] = _fingerprint(w.net)
    AP["params"] = w.collect()
    # move well away: other settings, another network on screen
    w.k_bundle.set_value(_other(w.k_bundle.value()))
    w.k_terms.set_value(1800)
    w.solve(final=False)


def s_auto_final_load():
    fn = os.path.join(AP["dir"], "fin.netgrow.json")
    A.QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (fn, ""))
    w.load_preset()                       # same shape, so nothing is asked
    assert "FINAL" in w._load_note, (
        f"the note for the end of the draft is {w._load_note!r}")


def s_auto_final_note():
    """What the load had to say survives the draft's own status line,
    which would otherwise print over it within a second."""
    msg = w.status_text
    assert msg.startswith("draft"), msg
    assert "fin.netgrow.json was made for fin.png" in msg, msg
    assert "press Render Final to match it" in msg, msg
    got = w.collect()
    bad = {k: (AP["params"][k], got[k]) for k in got
           if not _same(AP["params"][k], got[k])}
    assert not bad, f"not restored: {bad}"
    print(f"  after loading: ...{msg[msg.index('fin.netgrow.json'):]}")
    w.solve(final=True)


def s_auto_final_same():
    """THE POINT OF THE FEATURE: the preset beside a picture of a Final,
    loaded after the panel had moved on, and Render Final, give back the
    SAME network, every point of it. Not just the same settings."""
    fp = _fingerprint(w.net_solved)
    assert fp.shape == AP["fp"].shape, (fp.shape, AP["fp"].shape)
    assert np.array_equal(fp, AP["fp"]), (
        f"a different network: worst point {np.abs(fp - AP['fp']).max()}")
    assert np.array_equal(_fingerprint(w.net), AP["fp_drawn"]), (
        "the solver's network matches but the one drawn does not")
    print(f"  loaded + Render Final = the exported network, all "
          f"{len(fp) // 2:,} segments identical")


def _anim(dest, kind):
    """Export the animation through the real handler, move a control
    while it runs, and wait for it to finish.

    Since 23 September 2026 there is no dialog to stand in for: the tiny
    animation is set on the Animation tab, like a user would, and the
    only thing faked is where the file goes.
    """
    _anim_set(anim_kind=A.ANIM_KIND[1 if kind == 1 else 0],
              anim_watch=ANIM_WATCH[0], **ANIM_FILE)
    # Since request 43 the animation is of the network ON SCREEN and
    # refuses while one is still growing, as a user would wait for it.
    _settle()
    before = getattr(w, "anim", None)
    if kind == 1:
        A.QFileDialog.getSaveFileName = staticmethod(
            lambda *a, **k: (dest, ""))
    else:
        A.QFileDialog.getExistingDirectory = staticmethod(
            lambda *a, **k: dest)
    w.export_anim()
    # a refused export starts no worker, and waiting on the OLD one would
    # return at once and pass everything below
    assert getattr(w, "anim", None) is not before, (
        f"the export did not start: {w.status_text}")
    started = w.k_bundle.value()
    # the preset must hold the settings the animation STARTED from, not
    # whatever the panel says by the time it has finished
    w.k_bundle.set_value(_other(started))
    assert w.anim.wait(120_000), "the animation did not finish"
    # Deliver `done`, which writes the preset. sendPostedEvents and NOT
    # processEvents: the second also runs timers, and this harness's own
    # 200 ms timer, overdue after the wait, would start the NEXT step in
    # the middle of this one.
    app.sendPostedEvents()
    w.k_bundle.set_value(started)
    return started


ANIM_WIDGETS = {"anim_kind": "cb_kind_out", "anim_frames": "sp_frames_out",
                "anim_px": "sp_px_out", "anim_fps": "sp_fps_out",
                "anim_hold": "sp_hold_out", "anim_watch": "chk_watch",
                "anim_what": "cb_what",
                "anim_ease": "k_ease", "anim_bend": "k_bend",
                "anim_settle": "k_settle", "anim_stiff": "k_stiff",
                "anim_overshoot": "k_spring", "anim_crowd": "k_crowd",
                "anim_crowd_when": "cb_when",
                "anim_crowd_release": "k_release",
                "anim_crowd_reach": "k_reach", "anim_crowd_yield": "k_yield",
                "anim_crowd_wall": "k_wall", "anim_pass_even": "cb_clock",
                "anim_pass_ink": "k_ink", "anim_pass_width": "k_pw"}


def _anim_set(**kw):
    """Set Animation tab controls by their setting key, and say what they
    were, so a step can put them back.

    The animation moved onto a panel tab on 22 September 2026, so a step
    that wants bending or crowding can no longer say so through the fake
    dialog: it has to drive the widgets the app really reads.
    """
    was = {}
    for k, v in kw.items():
        wid = getattr(w, ANIM_WIDGETS[k])
        if isinstance(wid, A.QCheckBox):
            was[k] = wid.isChecked()
            wid.setChecked(bool(v))
        elif hasattr(wid, "set_value"):
            was[k] = wid.value()
            wid.set_value(v)
        elif hasattr(wid, "setCurrentText"):
            was[k] = wid.currentText()
            wid.setCurrentText(v)
            assert wid.currentText() == v, (
                f"{k}: setCurrentText({v!r}) did not take; it is "
                f"{wid.currentText()!r}")
        else:
            was[k] = wid.value()
            wid.setValue(v)
    # A Knob's set_value blocks its own signals, so nothing told the tab
    # to describe itself again. Dragging one does; this is the same
    # thing, and without it the line under the boxes is a step behind.
    w._anim_note()
    return was


def s_auto_anim():
    """The GIF gets a preset like any other file. The PNG frames choose a
    FOLDER, so theirs goes inside it and is named after it. Both hold the
    animation settings, which the preset's params now carry too."""
    d = AP["dir"]
    # bend ON, so the export drives feature request 30's real path and
    # not the generator that was there before it
    back = _anim_set(anim_ease=1.2, anim_bend=1.0,
                     anim_settle=0.34, anim_stiff=0.8, anim_overshoot=1.4)
    started = _anim(os.path.join(d, "grow.gif"), 1)
    got = _read(os.path.join(d, "grow.netgrow.json"))
    e = got["exports"][-1]
    assert e["kind"] == "gif" and e["files"] == ["grow.gif"], e
    # the record holds the whole tab: the file questions and the
    # animation, merged the way the worker gets them
    for k, v in ANIM_FILE.items():
        assert e["animation"][k] == v, (k, e["animation"].get(k), v)
    assert A.is_gif(e["animation"]["anim_kind"]), e["animation"]["anim_kind"]
    assert _same(e["animation"]["anim_bend"], 1.0), e["animation"]
    assert _same(e["animation"]["anim_settle"], 0.34), e["animation"]
    assert e["animation"]["anim_what"] == "Growth", e["animation"]
    # Since request 43 the animation is of the network on screen, so its
    # preset says which one, as a PNG's does, for the load to tell you.
    assert e["network"] == ("final" if w._first_final else "draft"), e
    assert _same(got["params"]["bundle"], started), (
        f"the preset was read when the animation FINISHED: bundle "
        f"{got['params']['bundle']}, started at {started}")

    fr = os.path.join(d, "growth_frames")
    os.makedirs(fr)
    _anim(fr, 0)
    got = _read(os.path.join(fr, "growth_frames.netgrow.json"))
    e = got["exports"][-1]
    assert e["kind"] == "frames" and e["files"] == ["frame_0001.png"], e
    v = _anim_file()
    want = v["anim_frames"] + A.na.tail_frames(
        v["anim_frames"], w.k_settle.value()) + v["anim_hold"]
    assert e["frames"] == want, (
        f"bending adds a settling tail after the last tip: expected "
        f"{want} frames, got {e['frames']}")
    assert os.path.exists(os.path.join(fr, "frame_0001.png")), os.listdir(fr)

    # The two promises netgrow_anim.deflect_frames makes, on this network.
    # Both have already been wrong once: the first version stretched the
    # clock, so the growth ran ahead of the old animation and the two
    # could not be compared; and it ended before the youngest tips had
    # settled, so the last frame was not the network that was solved.
    net = w.net
    old_fr = list(A.na.growth_frames(net, 24))
    new_fr = list(A.na.deflect_frames(net, 24, settle=0.2))
    assert all(np.array_equal(a[3], b[3]) for a, b in zip(old_fr, new_fr)), (
        "the growth front must advance frame for frame with growth_frames")
    d_end = float(np.max(np.abs(new_fr[-1][1] - net.pos[new_fr[-1][3]])))
    assert d_end == 0.0, f"the last frame is not the solved network: {d_end}"
    off_fr = list(A.na.deflect_frames(net, 24, settle=0.2, bend=0.0))
    d_off = max(float(np.max(np.abs(a[1] - b[1])))
                for a, b in zip(old_fr, off_fr))
    assert d_off < 1e-12, f"bend=0 should redraw the old geometry: {d_off}"

    # loading puts the file settings back as they were for that export
    w.sp_frames_out.setValue(96)
    w.settings["export_px"] = 4321
    A.QFileDialog.getOpenFileName = staticmethod(
        lambda *a, **k: (os.path.join(d, "grow.netgrow.json"), ""))
    w.load_preset()
    # the CONTROL, not the settings file: since 23 September 2026 the
    # frame count is a widget on the Animation tab like any other
    assert w.sp_frames_out.value() == ANIM_FILE["anim_frames"], (
        w.sp_frames_out.value())
    assert A.is_gif(w.cb_kind_out.currentText()), (
        f"grow.gif was a GIF export; the format came back "
        f"{w.cb_kind_out.currentText()!r}")
    # Since the controls moved to a tab they are ordinary params, so the
    # preset carries them like any other control and loading one puts the
    # whole animation back. That is what Joe asked the tab for. Asserted
    # HERE and not at the end of the step: the next load is the PNG
    # export's preset, written before any of this was set.
    assert _same(w.k_bend.value(), 1.0), (
        f"loading the preset did not restore bend: {w.k_bend.value()}")
    assert _same(w.k_settle.value(), 0.34), w.k_settle.value()
    assert _same(w.k_stiff.value(), 0.8), w.k_stiff.value()
    A.QFileDialog.getOpenFileName = staticmethod(
        lambda *a, **k: (os.path.join(d, "pic.netgrow.json"), ""))
    w.load_preset()
    assert w.settings["export_px"] == 300, w.settings["export_px"]
    assert w.act_png.text().endswith("(300 px)"), w.act_png.text()
    _anim_set(**back)
    print(f"  grow.gif -> grow.netgrow.json, frames -> "
          f"growth_frames/growth_frames.netgrow.json ({e['frames']} frames, "
          f"{want - v['anim_frames'] - v['anim_hold']} of them settling); "
          f"the preset's params carried the Animation tab and loading put "
          f"bend, settling and stiffness back; "
          f"bending keeps growth_frames' clock and lands on net.pos exactly")


def s_auto_3d_start():
    w.cb_grow.setCurrentText("Filling the shape")
    w.load_shape(content("meshes/bean_trunk.obj"))


def s_auto_3d():
    """A 3D network's picture depends on where you look from, so its
    preset keeps the view angle and loading it turns the preview back."""
    assert w.is3d == "volume", w.is3d
    d = AP["dir"]
    w.view_az, w.view_el = 61.0, -8.5
    A.QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (os.path.join(d, "bean.svg"), ""))
    w.export_svg()
    got = _read(os.path.join(d, "bean.netgrow.json"))
    assert got["exports"][-1]["view3d"] == [61.0, -8.5], got["exports"]
    w.view_az, w.view_el = 25.0, 14.0
    A.QFileDialog.getOpenFileName = staticmethod(
        lambda *a, **k: (os.path.join(d, "bean.netgrow.json"), ""))
    w.load_preset()
    assert (w.view_az, w.view_el) == (61.0, -8.5), (w.view_az, w.view_el)
    assert w.settings["view3d"] == [61.0, -8.5], w.settings["view3d"]
    print("  bean.svg -> bean.netgrow.json with its view, 61 / -8.5, "
          "and loading it turned the preview back")
    # Both animators draw in the plane. Until request 43 an animation of a
    # 3D network was attempted and failed part way; it is refused now,
    # and the message says how to do it in LightWave instead.
    said = []
    real_box = A.QMessageBox.information
    A.QMessageBox.information = staticmethod(
        lambda *a, **k: said.append(a[2]))
    try:
        _settle()                # the preset load above asked for a solve
        before = getattr(w, "anim", None)
        w.preview_anim()
    finally:
        A.QMessageBox.information = real_box
    assert getattr(w, "anim", None) is before, "a 3D animation was started"
    assert said and "grown" in said[0] and "LightWave" in said[0], said
    print("  a 3D network is not animated: the message points to the "
          "\"grown\" map in LightWave")
    import shutil
    shutil.rmtree(d, ignore_errors=True)
    # leave the run as it found it: box off, flat lung, the usual density
    w.chk_auto_preset.setChecked(False)
    w.view_az, w.view_el = 25.0, 14.0
    w.settings["view3d"] = [25.0, 14.0]
    w.cb_format.setCurrentText("Both")
    w.cb_tips.setCurrentText("Fill the shape")
    w.k_terms.set_value(2500)
    w.k_draft.set_value(600)
    w.load_shape(str(A.DEFAULT_SHAPE))


def s_anim_dialog():
    """The Animation TAB, built for real, and no dialog left anywhere.

    There was an export dialog until 23 September 2026 and every other
    animation step faked it, so its own code was executed by no check at
    all: "a check that cannot see the thing it checks reports success",
    which bit twice on 21 September. The whole of it is on the tab now,
    where this walks it, along with the two things Joe asked for when
    the first sixteen controls moved: every slider takes typed values
    past BOTH ends, and every control is a real setting that `collect`
    round-trips.
    """
    pan = w.tabs.widget(w.tab_anim).widget()
    boxes = [b.title() for b in pan.findChildren(A.QGroupBox)]
    # since app 8 step 2 the What to animate box's rows are the
    # section's own first rows, and its other boxes are under More
    assert boxes == ["Growth", "Crowding", "Solver passes",
                     "Frames and file"], boxes

    # every control on the tab is in the one table, so a preset carries
    # it and slider_atlas can walk it
    keys = {k for k, _w, _k, _c in w._control_table()}
    missing = sorted(set(ANIM_WIDGETS) - keys)
    assert not missing, f"not in _control_table: {missing}"
    got = w.collect()
    assert all(k in got for k in ANIM_WIDGETS), sorted(
        set(ANIM_WIDGETS) - set(got))

    # Every row's NAME must carry the tooltip, not only its field. Joe,
    # 22 September 2026: "the tool tips only show up when the mouse hovers
    # over the Edit field in each slider. At first, I thought there was no
    # tool tips." Main._row has put it on both since long before this tab
    # existed; this tab was built with plain addRow and got a bare label.
    # Measured at the time: Growth 62 of 62 labels, 3D 54 of 54,
    # Animation 0 of 32.
    bare = []
    for lay in pan.findChildren(A.QFormLayout):
        for i in range(lay.rowCount()):
            li = lay.itemAt(i, A.QFormLayout.ItemRole.LabelRole)
            fi = lay.itemAt(i, A.QFormLayout.ItemRole.FieldRole)
            if li is None or fi is None or li.widget() is None:
                continue
            if not li.widget().toolTip():
                bare.append(li.widget().text())
    assert not bare, f"these rows have no tooltip on their name: {bare}"

    # the three menus store their TEXT, and setCurrentText on an unknown
    # value does nothing at all, which is how three join styles once
    # exported identical files
    for key, names in (("anim_what", A.ANIM_WHAT),
                       ("anim_crowd_when", A.ANIM_WHEN),
                       ("anim_pass_even", A.ANIM_CLOCK)):
        wid = getattr(w, ANIM_WIDGETS[key])
        for nm in names:
            wid.setCurrentText(nm)
            assert wid.currentText() == nm, (key, nm)
            assert w.collect()[key] == nm, (key, nm)
        wid.setCurrentText(names[0])

    # defaults: both motions off, growth selected
    assert w.collect()["anim_bend"] == 0.0 and w.collect()["anim_crowd"] == 0.0
    assert w.collect()["anim_what"] == "Growth"

    # Joe, 21 Sep: type past the ends of every slider, both ways
    knobs = ("k_ease", "k_bend", "k_settle", "k_stiff", "k_spring",
             "k_crowd", "k_release", "k_reach", "k_yield", "k_wall",
             "k_ink", "k_pw")
    narrow = []
    for name in knobs:
        kn = getattr(w, name)
        was = kn.value()
        if not (kn.spin.minimum() < kn.lo or kn.spin.maximum() > kn.hi):
            narrow.append(name)
        far = kn.spin.maximum()
        kn.set_value(far)
        assert abs(kn.value() - far) < 1e-6, f"{name} would not hold {far}"
        kn.set_value(was)
    assert not narrow, f"these sliders cannot be typed past: {narrow}"

    # There is no dialog left to build. Joe, 23 September 2026: "when
    # actually exporting an animation, we would not need the pop-up
    # window anymore. We could go directly to the save dialogue box."
    assert not hasattr(A, "AnimDialog"), (
        "the export dialog is supposed to be gone")

    # The file questions are controls now, and the line under the boxes
    # is where the dialog's summary went. It has to follow them: it is
    # the only place the settling tail and the total are said.
    back = _anim_set(anim_frames=48, anim_px=1600, anim_fps=24,
                     anim_hold=12, anim_kind=A.ANIM_KIND[1],
                     anim_bend=0.0, anim_crowd=0.0)
    try:
        note = w.lbl_anim.text()
        assert "60 frames" in note, note          # 48 + 12 held, no tail
        assert "2.5 seconds at 24 fps" in note, note
        assert ".gif" in note, note
        w.sp_px_out.setValue(4000)
        assert "256 colours" in w.lbl_anim.text(), w.lbl_anim.text()
        _anim_set(anim_kind=A.ANIM_KIND[0], anim_bend=1.0)
        note = w.lbl_anim.text()
        tail = A.na.tail_frames(48, w.k_settle.value())
        assert f"{48 + tail + 12} frames" in note, (note, tail)
        assert "settling" in note, note
        assert "PNG" in note, note
        # speed reaches an open preview window without re-rendering, and
        # that is the reason these moved out of the dialog at all
        assert hasattr(w.player, "set_fps") if w.player else True
    finally:
        _anim_set(**back)
    print(f"the Animation tab: {len(boxes)} boxes, {len(ANIM_WIDGETS)} "
          f"controls, all in _control_table, every row's NAME carries its "
          f"tooltip, all {len(knobs)} sliders take typed values past both "
          f"ends; no export dialog left, and the line under the boxes "
          f"counts the frames, the settling tail and the seconds")


def s_auto_crowd_anim():
    """Feature request 31: crowding, and the shape's edge pushing back.

    Three claims, and each is the kind that goes quietly wrong.

    * OFF IS OFF. With crowding 0 the export must be byte-identical to
      the same export before crowding existed. That is checked against
      the file written by the growth step just above, at the same
      settings, rather than against an idea of what should happen.
    * The frame count. Crowding adds the same settling tail bending
      does, so an animation with crowding on and bend 0 must still carry
      one. The estimate in the dialog used to count the tail for bend
      alone.
    * The shape holds the picture in. With the edge pushing back, no
      drawn vessel may stray far outside the outline while it settles,
      which is the thing Joe spotted by eye.
    """
    d = tempfile.mkdtemp()
    a = os.path.join(d, "no_crowd.gif")
    b = os.path.join(d, "crowd.gif")
    back = _anim_set(anim_ease=1.2, anim_bend=1.0,
                     anim_settle=0.34, anim_stiff=0.8, anim_crowd=0.0,
                     anim_crowd_reach=5.0, anim_crowd_yield=0.3,
                     anim_crowd_when="swell", anim_crowd_release=0.4,
                     anim_crowd_wall=4.0)
    _anim(a, 1)
    _anim_set(anim_crowd=2.0)
    try:
        _anim(b, 1)
    finally:
        _anim_set(anim_crowd=0.0)
    same = (open(a, "rb").read() == open(b, "rb").read())
    assert not same, "crowding 2 wrote the same file as crowding 0"

    # off is off, byte for byte, against a fresh export at crowd 0
    c = os.path.join(d, "no_crowd_again.gif")
    _anim(c, 1)
    assert open(a, "rb").read() == open(c, "rb").read(), (
        "two exports at crowding 0 differ: something is not deterministic")

    # crowding alone still carries a settling tail
    v = _anim_file()
    want = v["anim_frames"] + A.na.tail_frames(
        v["anim_frames"], w.k_settle.value()) + v["anim_hold"]
    msg = w.status_text
    assert f"wrote {want} frames" in msg, msg

    # and the generator keeps the picture inside the shape
    net, dom = w.net, w.domain
    sp = w.params_for(False).inlet_spacing * float(
        _np.max(_np.asarray(dom.bounds()[1]) - _np.asarray(dom.bounds()[0])))
    out_no = out_yes = n_tot = 0
    for wall, tally in ((0.0, "no"), (4.0, "yes")):
        bad = tot = 0
        for A_, B_, F_, I_ in A.na.deflect_frames(
                net, 20, bend=1.0, crowd=2.0, crowd_yield=0.25,
                crowd_reach=6.0, crowd_wall=wall, domain=dom, spacing=sp):
            if not len(A_):
                continue
            q = _np.concatenate([A_ + t * (B_ - A_) for t in (0.0, 0.5, 1.0)])
            bad += int((~dom.contains(q)).sum())
            tot += len(q)
        if tally == "no":
            out_no, n_tot = bad, tot
        else:
            out_yes = bad
    assert out_yes * 8 < max(out_no, 1), (
        f"the edge barely helped: {out_no} outside without it, "
        f"{out_yes} with it")
    # --- and it must not SHAKE. Joe, 22 September 2026: "the animations
    # I'm getting usually have a bad flickering look to them where the
    # branches jump back-and-forth between a couple positions".
    #
    # The cause was a feedback loop: the crowding field was rebuilt from
    # the PREVIOUS frame's displaced positions, so a push moved the
    # nodes, the moved nodes moved the field, and the field pushed back.
    # It is built from the solved positions now, which makes the field a
    # function of time alone and cannot ring.
    #
    # Measured as the share of moving nodes whose step this frame points
    # AGAINST its step last frame. A settle reverses rarely; an
    # oscillation reverses about half the time, because it alternates.
    # At the worst setting this was 98.7% before the fix and 6.2% after,
    # against a baseline of 10.3% for bend alone, so the threshold here
    # is set well above the baseline and far below the fault.
    def reversals(**kw):
        prev = cur = None
        rev = tot = 0
        for A_, B_, F_, I_ in A.na.deflect_frames(
                net, 24, domain=dom, spacing=sp, **kw):
            pos = {int(i): b for i, b in zip(I_, B_)}
            if cur is not None and prev is not None:
                sh = set(pos) & set(cur) & set(prev)
                if sh:
                    a1 = _np.array([cur[i] - prev[i] for i in sh])
                    b1 = _np.array([pos[i] - cur[i] for i in sh])
                    n1 = _np.linalg.norm(a1, axis=1)
                    n2 = _np.linalg.norm(b1, axis=1)
                    live = (n1 > 1e-9) & (n2 > 1e-9)
                    if live.any():
                        c = _np.einsum("ij,ij->i", a1[live], b1[live]) / (
                            n1[live] * n2[live])
                        rev += int((c < -0.2).sum())
                        tot += int(live.sum())
            prev, cur = cur, pos
        return rev / max(tot, 1)

    base = reversals(bend=1.0)
    worst = max(reversals(bend=1.0, crowd=3.0, crowd_yield=0.0,
                          crowd_reach=2.0),
                reversals(bend=1.0, crowd=3.0, crowd_reach=1.0),
                reversals(bend=1.0, crowd=8.0, crowd_reach=6.0))
    # The threshold has to be one the FAULT exceeds and the fix does not,
    # and it has to be able to fire at all: an earlier version used
    # 3 * base, and base is 0.38 on this small network at 24 frames, so
    # the bound came out above 1.0 and no result could ever have failed
    # it. Measured here: 0.92 to 0.99 with the loop in, 0.09 without.
    assert worst < max(1.5 * base, 0.50), (
        f"the crowding animation is oscillating: {worst*100:.1f}% of "
        f"moving nodes reverse each frame, against {base*100:.1f}% for "
        f"bend alone")

    print(f"crowding: a different file from crowding 0 and byte-identical "
          f"to it when off; {want} frames with a settling tail; outside the "
          f"shape {out_no / n_tot * 100:.2f}% with no edge and "
          f"{out_yes / n_tot * 100:.2f}% with it; direction reversals "
          f"{base * 100:.1f}% for bend alone and {worst * 100:.1f}% at "
          f"the settings that used to oscillate")
    _anim_set(**back)


def s_auto_pass_anim():
    """Feature request 32: the SOLVER animation, both engines.

    Three things are worth a test here and each of them has already been
    got wrong somewhere in this program.

    * The frame count. A growth animation with bending adds a settling
      tail; a pass animation has no growth to settle, so its frames are
      its frames, and an off-by-a-tail here would go unnoticed.
    * Artery and vein. This is the whole reason the item was worth
      building: the growth animation refuses a pair, and this one does
      not. It runs through netgrow_cap2's new `on_pass` hook, which
      nothing else in this test suite calls.
    * The refusal that is LEFT. Growth in artery and vein mode must
      still be turned away, and the message must now say where to go
      instead, or the choice at the top of the tab is a trap. Since the
      tab exists it is also said BEFORE the file dialog, so there is no
      asking where to put a file and then declining to write one.
    """
    d = tempfile.mkdtemp()
    back = _anim_set(anim_what="Solver passes",
                     anim_pass_even="paced by movement", anim_pass_ink=0.12,
                     anim_pass_width=0.6)
    try:
        assert not w.cap_mode(), "this step starts on a single trunk"
        _anim(os.path.join(d, "passes.gif"), 1)
        v = _anim_file()
        want = v["anim_frames"] + v["anim_hold"]
        got = _read(os.path.join(d, "passes.netgrow.json"))
        e = got["exports"][-1]
        assert e["animation"]["anim_what"] == "Solver passes", e["animation"]
        assert e["animation"]["anim_pass_ink"] == 0.12, e["animation"]
        assert os.path.getsize(os.path.join(d, "passes.gif")) > 0
        single = w.status_text
        assert f"wrote {want} frames" in single, single

        # ... and the same thing for an artery and a vein, which the
        # growth animation has never been able to do
        w.cb_kind_net.setCurrentText("Artery and vein")
        _settle()
        assert w.cap_mode(), "failed to switch to artery and vein"
        _anim(os.path.join(d, "pair.gif"), 1)
        pair = w.status_text
        assert f"wrote {want} frames" in pair, pair
        assert os.path.getsize(os.path.join(d, "pair.gif")) > 0

        # growth is still refused for a pair, and the message now says
        # what to choose instead
        _anim_set(anim_what="Growth")
        said = []
        real_box = A.QMessageBox.information
        A.QMessageBox.information = staticmethod(
            lambda *a, **k: said.append(a[2]))
        try:
            w.export_anim()
        finally:
            A.QMessageBox.information = real_box
        assert said and "solver animation" in said[0], said
    finally:
        _anim_set(**back)
        w.cb_kind_net.setCurrentText("Single trunk")
        _settle()
    print(f"solver animation: {want} frames single trunk and {want} for an "
          f"artery and a vein, no settling tail; growth still refuses a "
          f"pair and says to use the solver one")


def s_anim_preview():
    """Feature request 38: watching the animation instead of writing it.

    Three things, and the first two are the request:

    * Preview writes NOTHING and still produces every frame, small, in
      the window. The renderers grew a third `kind` for it, so the check
      is that the frames arrive and no file does.
    * Watching an EXPORT gives the same window the same small frames
      while the full-size ones are written. What the export writes must
      not change by a byte for being watched; that is measured in
      archive/demos_and_measurements, and asserted here as file count
      and frame count so the wiring cannot rot.
    * `preview_width` keeps the kept frames inside a memory budget, so a
      long animation is previewed smaller rather than filling memory.

    And since 23 September 2026 the window holds no settings of its own:
    frames and speed are the tab's, and Re-render means "again, with
    whatever it says now", so its signal carries nothing.
    """
    import shutil
    assert not w.cap_mode(), "this step starts on a single trunk"
    back = _anim_set(anim_bend=0.0, anim_crowd=0.0,
                     anim_frames=12, anim_fps=10, anim_hold=0)
    d = tempfile.mkdtemp()
    try:
        # how wide a preview frame can afford to be
        want = A.anv.preview_width(60, 1.3)
        long_one = A.anv.preview_width(1200, 1.3)
        assert want == A.anv.WANT_PX, want
        assert A.anv.FLOOR_PX <= long_one < want, (long_one, want)

        # no arguments: the tab says 12 frames at 10 fps
        _settle()
        w.preview_anim()
        assert w.anim.preview_only, "preview_anim asked for a file"
        assert w.anim.dest is None, w.anim.dest
        assert w.anim.preview_px > 0, "the worker was given no preview width"
        px = w.anim.preview_px
        assert w.anim.wait(180_000), "the preview did not finish"
        app.sendPostedEvents()
        pl = w.player
        assert pl is not None, "no preview window was made"
        assert len(pl.frames) == 12, f"{len(pl.frames)} frames, wanted 12"
        assert pl.frames[0].width() == px, (
            f"the frames came back {pl.frames[0].width()} px wide, not {px}")
        assert px == want, f"a 12-frame preview should be {want} px: {px}"
        assert not pl.rendering and pl.btn_play.isEnabled(), (
            "the window never came out of rendering")
        assert pl.owns_render, "a preview is the window own render"
        # The frames must be the animation and not one picture repeated:
        # a preview is drawn from a canvas that is redrawn under it, and
        # reading that at the wrong moment gives the same frame twice.
        assert pl.frames[0] != pl.frames[-1], (
            "every preview frame came back identical")
        assert pl.frames[-2] != pl.frames[-1], (
            "the last two preview frames are identical")
        assert pl.slider.maximum() == 11, pl.slider.maximum()
        assert not hasattr(pl, "sp_frames") and not hasattr(pl, "sp_fps"), (
            "the window still keeps its own copy of a tab control")
        assert pl.fps == 10, pl.fps
        # speed is the playback clock, so the tab reaches the open
        # window without anything being rendered again
        w.sp_fps_out.setValue(15)
        assert pl.fps == 15, f"the tab did not reach the window: {pl.fps}"
        assert "15 fps" in pl.note.text(), pl.note.text()
        w.sp_fps_out.setValue(10)
        assert w.btn_anim.isEnabled() and w.btn_anim_view.isEnabled(), (
            "the buttons were left disabled")
        small = len(pl.frames)

        # Re-render: the same window, filled again, still where it was.
        pl.rerender.emit()
        assert w.anim.wait(180_000), "the re-render did not finish"
        app.sendPostedEvents()
        assert w.player is pl, "Re-render made a second window"
        assert len(pl.frames) == small, (
            f"Re-render added to the old take: {len(pl.frames)} frames")

        # and now the export, watched. The file is written as well.
        ANIM_WATCH[0] = True
        fr = os.path.join(d, "watched")
        os.makedirs(fr)
        _anim(fr, 0)
        pngs = sorted(f for f in os.listdir(fr) if f.endswith(".png"))
        v = _anim_file()
        assert len(pngs) == v["anim_frames"] + v["anim_hold"], pngs
        assert len(w.player.frames) == v["anim_frames"], (
            f"the window got {len(w.player.frames)} of "
            f"{v['anim_frames']} frames while the file was written")
        # and never bigger than the export it is watching: a preview
        # wider than the file would be drawing detail nobody is getting
        # Closing the window during an EXPORT must not throw the export
        # away: it is being written to disk and the window is only
        # watching. The preview above is the opposite, and owns its own.
        assert not w.player.owns_render, (
            "closing the window would have cancelled a real export")
        assert w.player.btn_close.text() in ("Hide", "Close"), (
            w.player.btn_close.text())
        assert w.player.frames[0].width() <= v["anim_px"], (
            f"watched at {w.player.frames[0].width()} px an export only "
            f"{v['anim_px']} px wide")
        pl.close()
    finally:
        ANIM_WATCH[0] = False
        _anim_set(**back)
        shutil.rmtree(d, ignore_errors=True)
    print(f"  preview: {small} frames at {px} px, no file; "
          f"Re-render refilled the same window; a watched export wrote "
          f"{len(pngs)} frames and showed {v['anim_frames']}; a 1200-frame "
          f"preview would be drawn {long_one} px wide, not {want}")


steps.extend([s_auto_off, s_auto_png_svg, s_auto_protect,
              s_auto_final_start, s_auto_final_export, s_auto_final_load,
              s_auto_final_note, s_auto_final_same, s_auto_anim,
              s_anim_dialog, s_auto_crowd_anim, s_auto_pass_anim,
              s_anim_preview, s_auto_3d_start, s_auto_3d])


# ----------------------------------------------------------------------
# Request 43, 27 September 2026: the animation is of the network ON SCREEN
# ----------------------------------------------------------------------
# Joe asked for the Animation tab's own terminals box to go, and for the
# count to come from the Growth tab: the draft, or the final once
# rendered. Answering him found why it mattered more than tidiness. The
# worker grew a network of its own and was never handed the tips target,
# so with tips on the outline every animation silently filled the whole
# shape. Measured before the fix, on the lung at a 600 draft with tips
# on the outline: the screen had 96 tips and the animation 4,758, and the
# solver animation's solve was given no target at all. Both checks below
# failed on that code, run from a copy of it, before the fix went in.

AS = {}


def _spy():
    """Record what the animators are really handed. The growth animator
    gets a network; the solver animation builds one, so `ng.build` is
    watched for what it was given and what it made."""
    AS.update(growth=None, built=[])
    real_rg, real_build = A.na.render_growth, A.ng.build

    def rg(net, *a, **k):
        AS["growth"] = net
        return real_rg(net, *a, **k)

    def build(*a, **k):
        r = real_build(*a, **k)
        AS["built"].append((k.get("terminals"), r))
        return r
    A.na.render_growth, A.ng.build = rg, build
    return lambda: (setattr(A.na, "render_growth", real_rg),
                    setattr(A.ng, "build", real_build))


def _preview_short():
    _settle()
    before = getattr(w, "anim", None)
    w.preview_anim(frames=6, fps=10)
    assert w.anim is not before, (
        f"the preview did not start: {w.status_text}")
    assert w.anim.wait(180_000), "the preview did not finish"
    app.sendPostedEvents()


def s_anim_screen_start():
    assert not w.cap_mode(), "this step starts on a single trunk"
    AS["keep"] = dict(tips=w.cb_tips.currentText(), terms=w.k_terms.value())
    w.cb_tips.setCurrentText("The shape outline")
    w.solve(final=False)


def s_anim_screen():
    undo = _spy()
    back = _anim_set(anim_bend=0.0, anim_crowd=0.0, anim_what="Growth")
    try:
        # the box is gone and a line says which network it will be
        assert not hasattr(w, "sp_terms"), "the terminals box is still there"
        assert "anim_terms" not in w.collect(), "anim_terms is still saved"
        screen = w.net_solved.n_inlets
        txt = w.lbl_anim_net.text()
        assert "draft on screen" in txt and f"{screen:,} tips" in txt, txt
        assert f"{int(w.k_draft.value()):,} draft tips" in txt, txt

        _preview_short()
        g = AS["growth"]
        assert g is w.net, (
            f"the growth animation was not handed the network on screen: "
            f"{getattr(g, 'n_inlets', None)} tips against {screen}")

        _anim_set(anim_what="Solver passes")
        AS["built"].clear()
        _preview_short()
        assert AS["built"], "the solver animation built nothing"
        target, made = AS["built"][-1]
        assert target is not None, (
            "the solver animation's solve was given no tips target")
        assert made.n_inlets == screen, (made.n_inlets, screen)
        assert np.array_equal(made.pos, w.net_solved.pos), (
            "the passes do not end on the network on screen")
        AS["draft_tips"] = screen
    finally:
        undo()
        _anim_set(**back)
    # a final, then the terminals slider moved WITHOUT a solve: the line
    # must name the count the final was grown at, not the slider
    w.k_terms.set_value(1500)
    w.solve(final=True)


def s_anim_screen_final():
    undo = _spy()
    back = _anim_set(anim_bend=0.0, anim_crowd=0.0, anim_what="Growth")
    try:
        assert w._first_final, "Render Final did not land"
        w.k_terms.set_value(4000)            # moves no network
        w._anim_note()
        txt = w.lbl_anim_net.text()
        assert "final on screen" in txt and "1,500 tips" in txt, txt
        _preview_short()
        assert AS["growth"] is w.net, "the final was not the one animated"
        fin = w.net_solved.n_inlets
        # an old preset carrying the retired key loads without a word
        notes = w.apply_params({"anim_terms": 300})
        assert not any("anim_terms" in n for n in notes), notes
    finally:
        undo()
        _anim_set(**back)
        w.player.close()
        w.cb_tips.setCurrentText(AS["keep"]["tips"])
        w.k_terms.set_value(AS["keep"]["terms"])
        w.solve(final=False)
    print(f"  the animation is of the network on screen: tips on the "
          f"outline, {AS['draft_tips']} in the draft and {fin} in the "
          f"final, both animated as drawn; the solver animation was "
          f"given the tips target and ended on the screen's network point "
          f"for point; the tab named the final at the count it was grown "
          f"at after the slider moved; an old anim_terms loads silently")


steps.extend([s_anim_screen_start, s_anim_screen, s_anim_screen_final])

def s_preset_3d():
    """Saving a preset while a 3D shape is loaded.

    A 3D shape takes its trunk from a two-point polygon in the file and
    the drag handles HIDE, so the trunk widgets have no root at all.
    `_save_trunks` guarded on there being a shape and a domain but not on
    the handles having been placed, and saving a preset threw:
    unsupported operand type(s) for -: 'NoneType' and 'NoneType'. Joe hit
    it on his own block within a minute of the feature existing, because
    every preset test here had been run on a flat shape.
    """
    w.cb_grow.setCurrentText("Filling the shape")
    w.load_shape(content("meshes/bean_trunk.obj"))
    assert w.is3d == "volume", w.is3d
    assert not w.wA.visible, "the handles must hide on a 3D shape"
    # Joe's own state, and the reason this run would not reproduce it on
    # its own: his app STARTED on the 3D block, so the handles had never
    # been placed and both roots were still None. Here a flat shape ran
    # first and left its roots behind, so they are cleared by hand. The
    # bug needs a 3D shape AND unplaced handles, and only the first of
    # those was ever tested.
    w.wA.root = w.wA.tip = None
    w.wV.root = w.wV.tip = None


def s_preset_3d_save():
    fn = tempfile.mktemp(suffix=".netgrow.json")
    A.QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (fn, ""))
    w.save_preset()                       # this is what threw
    assert os.path.exists(fn), "no preset written for a 3D shape"
    import json as _j
    d = _j.load(open(fn))
    assert d["shape"] == w.shape_path
    assert d["roots"] == {} and d["roots_v"] == {}, (
        f"a 3D shape has no draggable trunks, so there is nothing to save: "
        f"{d['roots']} {d['roots_v']}")
    assert w.shape_path not in w.settings.get("roots", {}), (
        "a 3D shape recorded trunk coordinates, which can only have come "
        "from whatever flat shape was open before it")
    terms = int(w.k_terms.value())
    w.k_terms.set_value(777)
    A.QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (fn, ""))
    w.load_preset()                       # same shape, nothing asked
    assert int(w.k_terms.value()) == terms, (w.k_terms.value(), terms)
    assert w.is3d == "volume", "loading it lost the 3D shape"
    print(f"  3D preset saved and loaded, {terms} terminals, no trunks")
    os.unlink(fn)
    w.cb_tips.setCurrentText("Fill the shape")
    w.load_shape(str(A.DEFAULT_SHAPE))


steps.extend([s_preset_3d, s_preset_3d_save])

def s_morphs():
    """Endomorphs: off writes none, on writes two that are exactly right.

    Checked against the ANCHOR the mesher used, not against a
    nearest-centreline guess: once the expand morph fattens the tubes they
    overlap each other, and a nearest-centreline probe then reports a fat
    trunk's surface as belonging to a thin twig. That measurement said the
    tips were 2.25x instead of 1.5x, and the morph was right all along.
    """
    import numpy as _n
    w.chk_morphs.setChecked(False)
    assert not nm.build(w.net, w.mesh_params()).morphs, (
        "morphs were written with the box unticked")

    w.chk_morphs.setChecked(True)
    w.k_morph_scale.set_value(150.0)
    w.k_morph_uniform.set_value(5.0)
    mp = w.mesh_params()

    grab = {}
    real = nm._morphs

    def spy(mesh, mp_, rscale):
        grab["A"] = _n.asarray(mesh.attr["_anch"], float).copy()
        return real(mesh, mp_, rscale)

    nm._morphs = spy
    try:
        m = nm.build(w.net, mp)
    finally:
        nm._morphs = real
    assert set(m.morphs) == {"Radius.expand", "Radius.uniform"}, list(m.morphs)
    V, A = _n.vstack(m.V), grab["A"]
    off = _n.linalg.norm(V - A, axis=1)
    live = off > 1e-9
    assert live.any()

    ratio = (_n.linalg.norm(V + m.morphs["Radius.expand"] - A, axis=1)[live]
             / off[live])
    assert _n.allclose(ratio, 1.5, atol=1e-6), (ratio.min(), ratio.max())

    # The radius scale is 1.0 for a FLAT network, where radii are absolute
    # metres on the artboard, and W/size for one grown in a mesh, where the
    # network keeps the mesh's own units and `size` is only the yardstick.
    # _place decides that; using the 3D formula on a flat shape is what
    # this assertion got wrong first time round.
    rscale = (w._domain_W() / mp.size) if w.net.pos.shape[1] == 3 else 1.0
    want = mp.morph_uniform * rscale
    got = _n.linalg.norm(V + m.morphs["Radius.uniform"] - A, axis=1)[live]
    assert _n.allclose(got, want, atol=1e-9), (got.min(), got.max(), want)
    half = _n.linalg.norm(V + 0.5 * m.morphs["Radius.uniform"] - A,
                          axis=1)[live]
    assert _n.allclose(half, 0.5 * (off[live] + want), atol=1e-9), (
        "half the morph must land half way, or the in-between values are "
        "not a taper control at all")
    # Uniform at 0, 28 September 2026. Joe typed 0 to get a morph that
    # shrinks every vessel onto its centreline, the start of a growth
    # driven by the depth and grown maps, and the file came out without
    # Radius.uniform: 0 meant "off" to the mesher. The tick box decides
    # now, so 0 is a real target, and at 50% every radius is exactly half,
    # which is what makes "amount = 1 - how grown" a linear swell.
    w.k_morph_uniform.set_value(0.0)
    try:
        m0 = nm.build(w.net, w.mesh_params())
        assert "Radius.uniform" in m0.morphs, (
            f"uniform at 0 wrote no morph: {sorted(m0.morphs)}")
        V0 = _n.vstack(m0.V)
        gone = _n.linalg.norm(V0 + m0.morphs["Radius.uniform"] - A, axis=1)
        assert gone.max() < 1e-12, f"not onto the centreline: {gone.max()}"
        mid = _n.linalg.norm(V0 + 0.5 * m0.morphs["Radius.uniform"] - A,
                             axis=1)
        assert _n.allclose(mid, 0.5 * off, atol=1e-12), "50% is not half"
        # and the rule app 6 still uses, 0 with no flag, writes none
        from dataclasses import replace as _rep
        old = _rep(w.mesh_params(), morph_uniform=0.0, morph_scale=0.0,
                   morph_uniform_on=None)
        assert not nm.build(w.net, old).morphs, "0 with no flag wrote a morph"
    finally:
        w.k_morph_uniform.set_value(5.0)
    print(f"  morphs exact: expand {ratio.min():.6f}x, uniform "
          f"{got.max():.6f} world, and 50% lands half way; uniform at 0 "
          f"puts every vertex on its centreline and 50% halves every radius")


def s_morphs_export():
    """They must survive the LWO, on a mesh AND on a flat shape, which
    mirror z differently."""
    import numpy as _n
    base = tempfile.mktemp()
    w.cb_format.setCurrentText("LWO for LightWave")
    A.QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (base + ".lwo", ""))
    w.chk_morphs.setChecked(False)
    w.export_3d()
    plain = os.path.getsize(base + ".lwo")
    d0 = A.lwo.read_lwo(base + ".lwo")
    assert not [1 for t, k, n, dd, i, v in d0["vmaps"] if k == "MORF"]

    w.chk_morphs.setChecked(True)
    w.export_3d()
    big = os.path.getsize(base + ".lwo")
    d = A.lwo.read_lwo(base + ".lwo")
    got = {n: len(i) for t, k, n, dd, i, v in d["vmaps"] if k == "MORF"}
    assert set(got) == {"Radius.expand", "Radius.uniform"}, got
    assert all(v > 0 for v in got.values()), got
    assert big > plain, "the morphs cost nothing, so they are not in there"
    print(f"  LWO carries {sorted(got)}, {plain/1e6:.2f} -> {big/1e6:.2f} MB "
          f"(+{100*(big-plain)/plain:.0f}%)")
    for e in (".lwo", ".obj", ".mtl"):
        if os.path.exists(base + e):
            os.unlink(base + e)
    w.chk_morphs.setChecked(False)


steps.extend([s_morphs, s_morphs_export])

def s_sparse():
    """The bottom of the density sliders is real, not just reachable.

    They used to stop at 200 and 100 while their typed boxes went to 20, so
    the bottom of the range was there but hidden, and Joe went looking for
    a sparser capillary bed than the slider would give. A slider that
    cannot reach where the box can is a range you have to know about to
    use.
    """
    for k in (w.k_terms, w.k_draft):
        k.slider.setValue(0)
        assert abs(k.value() - k.spin.minimum()) < 1e-6, (
            f"the slider bottoms out at {k.value()} but the box allows "
            f"{k.spin.minimum()}")
    # The detail ratio is the one DELIBERATE exception, at Joe's word on
    # 16 September 2026: below 1 is for experiments, so the slider stops at
    # 1 and the box goes to 0.1. What has to hold instead is that a typed
    # value below the slider SURVIVES and reaches the solver. Four places
    # used to divide by max(ratio, 1.01), which would have ignored it.
    for k, which in ((w.k_detail, "main"), (w.W["second"]["detail"],
                                            "second")):
        was = k.value()
        k.slider.setValue(0)
        assert abs(k.value() - A.DETAIL_SLIDER_MIN) < 1e-6, k.value()
        assert abs(k.spin.minimum() - A.DETAIL_MIN) < 1e-6, k.spin.minimum()
        k.spin.setValue(0.3)                      # as if typed
        assert abs(k.value() - 0.3) < 1e-6, k.value()
        assert k.slider.value() == 0, k.slider.value()
        p = w.net_params(which, 1000)
        r = p.inlet_spacing / p.spacing
        assert abs(r - 0.3) < 1e-6, f"{which} solves at ratio {r}, not 0.3"
        k.set_value(was)
    print(f"  detail ratio: slider stops at {A.DETAIL_SLIDER_MIN}, a typed "
          f"0.3 reaches both networks' solves")
    w.cb_kind_net.setCurrentText("Artery and vein")
    w.cb_tips.setCurrentText("Fill the shape")
    w.k_terms.set_value(40)
    w.k_draft.set_value(30)
    w.k_detail.set_value(3.0)
    w.solve(final=True)


def s_sparse_grew():
    """A network that sparse still has to BE a network."""
    n = w.net
    assert not getattr(n, "empty", False), "40 terminals gave a bare root"
    assert getattr(n, "n_joins", 0) > 0, "no capillary joins at all"
    assert n.outside_count() == 0, n.outside_count()
    w.redraw_only()
    print(f"  at 40 terminals: {n.n_joins} capillary joins, "
          f"{len(n.edges):,} segments, nothing outside")
    w.k_terms.set_value(2500)
    w.k_draft.set_value(600)
    w.cb_kind_net.setCurrentText("Single trunk")


def s_draft_terms():
    """Set up a plain draft for the two steps after this one."""
    w.cb_tips.setCurrentText("Fill the shape")
    w.k_terms.set_value(2500)
    w.k_draft.set_value(600)
    w.solve(final=False)


def s_draft_terms_still():
    """The terminals slider belongs to Render Final and nothing else.

    It used to reach the draft whenever it went below draft terminals,
    because the draft took whichever count was smaller. Joe found it on
    triangle_2 on 14 September 2026, with the draft at 2,334 tips: the
    left 63% of the terminals slider's travel changed the preview. At his
    word the draft now uses draft terminals ALWAYS, even above the final,
    and moving the terminals slider starts no solve at all.
    """
    net0 = w.net_solved
    assert net0 is not None and not w._first_final, "no draft to start from"
    # drag it BELOW the draft, which is where the old rule took over
    w.k_terms.slider.setValue(w.k_terms._to_pos(300))
    assert int(w.k_terms.value()) < int(w.k_draft.value())
    assert not w.debounce.isActive(), "moving terminals queued a redraft"
    assert w._pending is None, "moving terminals queued a solve"
    assert w.worker is None or not w.worker.isRunning(), "a solve started"
    assert w.net_solved is net0
    isp = w.params_for(False).inlet_spacing
    assert isp == w.inlet_spacing_for(600), (
        f"the draft is not at draft terminals: spacing {isp}, want "
        f"{w.inlet_spacing_for(600)} for 600 and not "
        f"{w.inlet_spacing_for(300)} for 300")
    # the slider lands on its own step, near 300 and not exactly on it
    n = int(w.k_terms.value())
    assert w.params_for(True).inlet_spacing == w.inlet_spacing_for(n)
    assert w.second_count(False) == max(int(w.k2_terms.value() * 600), 40)
    assert "draft 600" in w.lbl_est.text(), w.lbl_est.text()
    assert "denser than the final" in w.lbl_est.text(), w.lbl_est.text()
    print(f"  terminals {n} under a 600 draft: no solve, draft still at 600")
    # A FINAL already under way was asked for at the old count, so it is
    # stopped rather than left to land looking current.
    w.k_terms.set_value(2500)
    w.solve(final=True)
    assert w.worker is not None and w.worker.isRunning() and w.worker.final
    state["final_worker"] = w.worker
    w.k_terms.slider.setValue(w.k_terms._to_pos(2000))
    assert w.worker._abort, "a final at the old count was left running"
    assert not w.debounce.isActive() and w._pending is None
    state["draft_net"] = net0


def s_draft_terms_cancelled():
    assert w.net_solved is state["draft_net"], "the stale final still landed"
    assert w.btn_final.isEnabled(), "Render Final stayed greyed out"
    print(f"  a running final was cancelled: {w.status_text}")
    w.k_terms.set_value(2500)
    w.k_draft.set_value(600)


steps.extend([s_sparse, s_sparse_grew, s_draft_terms, s_draft_terms_still,
              s_draft_terms_cancelled])

steps.extend([s_mesh_volume, s_mesh_grown, s_hide_volume, s_mesh_orbit,
              s_mesh_shade, s_mesh_export, s_mesh_surface,
              s_mesh_surface_grown, s_hide_skin,
              s_mesh_skin_trunk, s_mesh_cut_off, s_mesh_flat_sheet,
              s_mesh_back_to_flat, s_mesh_flat_ok, s_hide_back])

# ----------------------------------------------------------------------
# a SECOND network, woven through the first
# ----------------------------------------------------------------------
def _second_overlap():
    """How much of the second network lies INSIDE the first one's tubes.

    The radii come from the panel the same way second_spec derives them,
    so this measures the geometry that would really be exported rather
    than a proxy for it.
    """
    import netgrow_avoid as nav
    size = max(w.k_msize.value(), 1e-9)
    to_widths = 1.0 / (1000.0 * size)
    bad, total, worst = nav.overlap(
        w.net, w.net2, tip_r=w.k_mtip.value() * to_widths,
        trunk_r=w.k_mtrunk.value() * to_widths, domain=w.domain)
    return bad / max(total, 1)


def s_second_shape():
    """Start from a known flat shape. Loading one kicks off its own draft,
    so this is a step of its own: asking for a shape and a re-solve in the
    same step races the idle loop, which advances as soon as any worker
    finishes and would move on while the second one was still queued."""
    assert w.net2 is None, "there was a second network before one was asked for"
    w.cb_kind_net.setCurrentText("Single trunk")
    w.cb_tips.setCurrentText("Fill the shape")
    w.cb_grow.setCurrentText("Filling the shape")
    w.load_shape(str(A.DEFAULT_SHAPE))
    assert w.is3d is False, w.is3d


def s_second_on():
    w.grp_two.setChecked(True)
    w.k2_terms.set_value(0.30)
    w.k2_price.set_value(6.0)
    w.k2_clear.set_value(1.0)
    w.W["second"]["m_tip_mm"].set_value(2.0)
    w.solve(final=True)
    print("second network: asked for one")


def s_second_grown():
    assert w.net2 is not None, "the second network never arrived"
    assert not w.net2.empty, "the second network came out empty"
    a, b, f = w.net2.segments()
    assert len(a) > 50, f"only {len(a)} fibres"
    assert w.net2.pos.shape[1] == w.net.pos.shape[1]
    # it must stay in the shape, exactly as the first one must
    assert w.net2.outside_count() == 0, w.net2.outside_count()
    state["avoid"] = _second_overlap()
    # and it must actually be DRAWN. The picture is the deliverable, and
    # a network that solves and never reaches the canvas passes every
    # other check here.
    keep = w.net2
    w.ax.clear()
    w.net.draw(w.ax, **w.draw_kwargs())
    n_one = len(w.ax.collections)
    w.ax.clear()
    w.net.draw(w.ax, **w.draw_kwargs())
    w.draw_second(w.ax)
    assert len(w.ax.collections) == n_one + 1, (
        f"draw_second added {len(w.ax.collections) - n_one} collections, "
        f"expected exactly 1")
    w.net2 = keep
    print(f"  grew {len(a):,} fibres, {100*state['avoid']:.2f}% of them "
          f"inside a vessel")


def s_second_blind():
    """The control. Price 0 and clearance 0 is the same network grown with
    no knowledge of the first, and it must be measurably worse. Without
    this the test would pass just as well if the keep-out did nothing."""
    w.k2_price.set_value(0.0)
    w.k2_clear.set_value(0.0)
    w.solve(final=True)


def s_second_compare():
    assert w.net2 is not None, "the blind second network never arrived"
    blind = _second_overlap()
    avoid = state["avoid"]
    assert blind > avoid, (
        f"grown blind {100*blind:.2f}% of the second network sits inside "
        f"the first, and with the keep-out on {100*avoid:.2f}%. The "
        f"keep-out is doing nothing.")
    print(f"  blind {100*blind:.2f}% inside vs {100*avoid:.2f}% avoided, "
          f"{blind/max(avoid,1e-9):.1f}x better")
    w.k2_price.set_value(6.0)
    w.k2_clear.set_value(1.0)
    w.solve(final=True)


def s_second_export():
    """ONE file, with the second network as its own layer.

    It used to write a second file beside the first. Joe: two files are
    two things to keep together and line up. The layer names and the
    surface names both have to come through, because the point counts
    alone cannot tell a real second layer from one welded into the first.
    """
    assert w.net2 is not None
    label = w.second_label()
    base = tempfile.mktemp()
    w.cb_format.setCurrentText("All three")
    assert w.cb_format.currentText() == "All three"
    A.QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (base + ".lwo", ""))
    w.export_3d()
    assert not os.path.exists(base + "_second.lwo"), (
        "a second FILE was written; both networks belong in one")
    for e in ("lwo", "obj", "usda"):
        assert os.path.exists(base + "." + e), f"missing {e}"

    d = A.lwo.read_lwo(base + ".lwo")
    names = [L.get("name") for L in d["layers"]]
    # A FLAT network also writes the artboard as its own layer, so the
    # count is 3 there and 2 in a mesh. Assert on the NAMES, which say what
    # is actually in the file, rather than on a number that depends on
    # whether the canvas is switched on.
    assert names[1] == label, (
        f"the second layer is {names[1]!r}, not {label!r}; layers {names}")
    assert names[0] != label
    assert label in d["tags"], (
        f"{label!r} is not among the surfaces {d['tags']}, so it cannot be "
        f"selected by surface inside a layer")
    n1 = len(d["layers"][0]["points"])
    n2 = len(d["layers"][1]["points"])
    assert n2 > 0 and n1 > 0

    groups = [ln.split()[1] for ln in open(base + ".obj")
              if ln.startswith("g ")]
    assert label in groups, f"OBJ groups {groups} lack {label!r}"
    prims = A.usd.read_usd(base + ".usda")["prims"]
    assert ("Mesh", label) in prims, f"USD prims {prims} lack a {label!r} mesh"
    print(f"  one file, two layers: {n1:,} + {n2:,} points, "
          f"layers {names}, OBJ group and USD prim both {label!r}")

    # The second network is a LAYER of the one SVG now, not a file of its
    # own. It went to `<name>_second.svg` until 20 September 2026, on the
    # grounds that two placed files on one artboard is the Illustrator
    # layer workflow; feature request 12 replaced that with real layers,
    # the same reversal Joe made for the LWO on 6 September. The layer is
    # named after the second network, so it arrives called `collagen`.
    svg = tempfile.mktemp(suffix=".svg")
    A.QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (svg, ""))
    w.export_svg()
    svg2 = os.path.splitext(svg)[0] + "_second.svg"
    assert not os.path.exists(svg2), (
        "the second network still wrote a file of its own")
    import re
    tops = [t.split('"')[1] for t in
            re.findall(r'^<g (id="[^"]+"[^>]*)>$', open(svg).read(), re.M)]
    assert tops[-2:] == ["network", label], tops
    print(f"  one SVG, {os.path.getsize(svg)//1024} kB, layers {tops}")
    for f in (base + ".lwo", base + ".obj", base + ".usda",
              base + ".mtl", svg, svg2):
        if os.path.exists(f):
            os.unlink(f)


def s_export_names():
    """What the Save dialog SUGGESTS: the shape's own name first, then
    whatever you called it last time, in the folder you put it in, and
    numbered when the box is ticked.

    Driven through the real handlers, because the whole feature is the
    string that reaches the dialog and nothing else can see it. This is
    also the only test that drives export_png end to end: it used to be
    imitated here, which is how it went years without a @guarded.
    """
    box = tempfile.mkdtemp(prefix="netgrow_names_")
    w.shape_path = os.path.join(box, "box.svg")
    w.settings.pop("exports", None)
    w.settings.pop("export_dirs", None)
    w.chk_version.setChecked(False)

    seen = []

    def answer(name):
        """Take the suggestion, and reply with `name` in the box folder."""
        def dlg(*a, **k):
            seen.append(os.path.basename(a[2]))
            return (os.path.join(box, name), "")
        A.QFileDialog.getSaveFileName = staticmethod(dlg)

    class FakeSize:
        """The PNG size dialog, answered small so this stays quick."""
        def __init__(self, *a, **k):
            pass

        def exec(self):
            return 1

        def width_px(self):
            return 500

    answer("box.svg"); w.export_svg()
    assert seen[-1] == "box.svg", (
        f"a fresh shape should be offered its own name, got {seen[-1]!r}")
    answer("box_new.svg"); w.export_svg()
    assert seen[-1] == "box.svg", f"still box.svg, got {seen[-1]!r}"
    answer("box_new.svg"); w.export_svg()
    assert seen[-1] == "box_new.svg", (
        f"the rename should stick, got {seen[-1]!r}")
    assert os.path.dirname(w._export_path("svg", ".svg")) == box, (
        "the folder of the last export is not being offered back")

    real, A.ExportDialog = A.ExportDialog, FakeSize
    try:
        answer("box_new.png"); w.export_png()
    finally:
        A.ExportDialog = real
    assert seen[-1] == "box_new.png", (
        f"the name is shared across kinds, got {seen[-1]!r}")

    w.chk_version.setChecked(True)
    answer("box_new_v001.svg"); w.export_svg()
    assert seen[-1] == "box_new_v001.svg", (
        f"ticked, the first number is v001, which is how Joe names his "
        f"own files, got {seen[-1]!r}")
    answer("box_new_v002.svg"); w.export_svg()
    assert seen[-1] == "box_new_v002.svg", (
        f"the number comes off the disk and must advance, got {seen[-1]!r}")

    # each KIND counts its own files, so a matched set keeps one number
    assert os.path.basename(w._export_path("3d", ".lwo")) \
        == "box_new_v001.lwo", w._export_path("3d", ".lwo")

    # a RENDER FRAME is not a version. LightWave writes name_v003_000.png,
    # so a folder of frames beside a still must not push its version to
    # 265. Only files in the style being written are counted.
    for i in range(4):
        open(os.path.join(box, f"box_new_{i:03d}.png"), "w").close()
    got = os.path.basename(w._export_path("png", ".png"))
    assert got == "box_new_v001.png", (
        f"frames were counted as versions: {got}")

    # and a name without the v keeps it off, for that shape, for good
    w.shape_path = os.path.join(box, "plain.svg")
    answer("plain_007.svg"); w.export_svg()
    answer("ignored.svg"); w.export_svg()
    assert seen[-1] == "plain_008.svg", (
        f"a plain number should stay plain and keep its width, got "
        f"{seen[-1]!r}")

    # and Joe's own _v001 naming is continued rather than restarted
    open(os.path.join(box, "cap_v004.lwo"), "w").close()
    w.shape_path = os.path.join(box, "cap.svg")
    got = os.path.basename(w._export_path("3d", ".lwo"))
    assert got == "cap_v005.lwo", got
    print(f"  suggestions in order: {seen}, then {got} beside cap_v004.lwo")

    w.chk_version.setChecked(False)
    A.QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (tempfile.mktemp(suffix=".svg"), ""))


def s_smooth_off_identical():
    """Smoothing off must leave the mesh byte for byte what it was. This is
    the working agreement in executable form for this control."""
    import numpy as _n
    w.sp_segments.setValue(1)
    a = _n.vstack(nm.build(w.net, w.mesh_params()).V)
    b = _n.vstack(nm.build(w.net, w.mesh_params()).V)
    assert a.shape == b.shape and _n.array_equal(a, b)
    # LINEAR AND PREDICTABLE, which is the whole point of it being a count:
    # every extra segment adds the same number of points. As a spacing in
    # vessel radii it was neither, and there was no way to tell from the
    # panel what was coming.
    got = []
    for k in (2, 3, 4, 5):
        w.sp_segments.setValue(k)
        got.append(len(_n.vstack(nm.build(w.net, w.mesh_params()).V)))
    step = [b - a_ for a_, b in zip(got, got[1:])]
    assert max(step) - min(step) <= max(2, 0.02 * max(step)), (
        f"points per extra segment {step}, which is not linear")
    # The step from 1 to 2 is BIGGER than the rest and that is correct:
    # at 1 the ring-spacing decimator still runs, and at 2 and above it is
    # switched off so the two controls cannot argue. So the first click
    # buys the subdivision AND the rings decimation had been removing.
    first = got[0] - len(a)
    assert first > step[0], (first, step[0])
    print(f"  segments: {len(a):,} points at 1, then {got}; "
          f"+{step[0]:,} for each extra segment, and +{first:,} for the "
          f"first because decimation stops there")
    w.sp_segments.setValue(1)


def s_smooth_creases():
    """It must SMOOTH, not merely add rings.

    Measured at the ORIGINAL node positions only. Those survive the
    subdivision exactly, so this compares like with like; a statistic over
    ALL nodes is diluted by however many were inserted, and flatters a
    straight-line insertion into reading 0 degrees while every original
    corner is still there.
    """
    import numpy as _n

    def creases(mp):
        pos0, e0, f0, s0, mur, dm, roots = nm.read(w.net)
        n0 = len(pos0)
        pos, edges, ef, es, _m = nm._subdivided(pos0, e0, f0, s0, mur, dm, mp)
        at = {}
        for e, (u, v) in enumerate(edges):
            at.setdefault(u, []).append(e); at.setdefault(v, []).append(e)
        ang = []
        for nd, es2 in at.items():
            if nd >= n0 or len(es2) != 2: continue
            e, f = es2
            d1 = pos[edges[e, 1]] - pos[edges[e, 0]]
            d2 = pos[edges[f, 1]] - pos[edges[f, 0]]
            if edges[e, 1] != nd: d1 = -d1
            if edges[f, 0] != nd: d2 = -d2
            n1, n2 = _n.linalg.norm(d1), _n.linalg.norm(d2)
            if n1 > 1e-12 and n2 > 1e-12:
                ang.append(_n.degrees(_n.arccos(
                    _n.clip(d1 @ d2 / (n1 * n2), -1, 1))))
        return float(_n.percentile(_n.array(ang), 50))

    w.sp_segments.setValue(1)
    off = creases(w.mesh_params())
    w.sp_segments.setValue(4)
    mp = w.mesh_params()
    on = creases(mp)
    straight = creases(A.replace(mp, subdivide_tension=0.0))
    assert on < off * 0.95, (
        f"crease at the original nodes went {off:.1f} to {on:.1f} degrees, "
        f"which is not smoothing")
    assert abs(straight - off) < 1e-6, (
        f"a straight-line insertion must leave the original corners exactly "
        f"as they were ({off:.1f}), not {straight:.1f}; if it changes them "
        f"the curve is not what is doing the work")
    print(f"  crease at the original nodes: {off:.1f}° at 1 segment, "
          f"{on:.1f}° at 4, {straight:.1f}° with no curve")
    w.sp_segments.setValue(1)


def s_bulk_ratio():
    """The collagen amount is a RATIO of the vessel tips, and the readout
    reports the bulk that came out."""
    a, _b, _r = A.nav.segments_of(w.net2)
    before = len(a)
    br = w.bulk_ratio()
    assert br is not None and br > 0, br
    assert "x the first network by bulk" in w.lbl_two.text(), w.lbl_two.text()
    print(f"  amount {w.k2_terms.value():.2f}x the vessel tips -> "
          f"{before:,} fibres, bulk ratio {br:.2f}")
    state["bulk"] = br
    w.k2_terms.set_value(w.k2_terms.value() * 2.0)
    w.solve(final=True)


def s_bulk_doubled():
    a, _b, _r = A.nav.segments_of(w.net2)
    br = w.bulk_ratio()
    # SUBLINEAR, and deliberately checked as such. Doubling the tip count
    # does not double the bulk: a denser network has finer and shorter
    # vessels, so measured on the flat lung 2x the count gave 1.36x the
    # bulk, close to a square root. That is exactly why the panel reports
    # the bulk instead of leaving you to assume it follows the knob.
    assert br > state["bulk"] * 1.2, (
        f"doubling the amount moved the bulk ratio only "
        f"{state['bulk']:.2f} -> {br:.2f}")
    assert br < state["bulk"] * 2.0, (
        f"bulk ratio {state['bulk']:.2f} -> {br:.2f} is linear or better in "
        f"the count, which contradicts the measured 1.36x; check the "
        f"radius map before believing it")
    print(f"  doubling it: bulk ratio {state['bulk']:.2f} -> {br:.2f}, "
          f"{len(a):,} fibres")


def s_second_3d():
    """It has to work inside a mesh too, which is where it is going to be
    used. The preview must survive it in both modes."""
    w.grp_two.setChecked(False)
    w.cb_grow.setCurrentText("Filling the shape")
    w.load_shape(content("meshes/bean_trunk.obj"))
    assert w.is3d == "volume", w.is3d


def s_second_3d_on():
    w.k_terms.set_value(700)
    w.k2_terms.set_value(0.60)
    w.grp_two.setChecked(True)
    w.k2_price.set_value(6.0)
    w.k2_clear.set_value(1.0)
    w.solve(final=True)


def s_second_3d_grown():
    assert w.net2 is not None, "no second network in the volume"
    assert w.net2.pos.shape[1] == 3, w.net2.pos.shape
    assert w.net2.outside_count() == 0, (
        f"{w.net2.outside_count()} second-network segments left the mesh")
    w.cb_prev.setCurrentText("Wireframe only")
    w.redraw_only()                       # the wireframe path
    w.cb_prev.setCurrentText("Wireframe, then shaded")
    w._build_shade()
    V, F, base = w._shade
    assert len(base) == len(F)
    # two colours in the base array means both networks reached the sort
    assert len(np.unique(base, axis=0)) >= 2, (
        "the shaded preview has one colour, so the second network is not "
        "in the same depth sort as the first")
    print(f"  in the volume: {len(w.net2.pos):,} fibre nodes, "
          f"{len(F):,} triangles shaded, both networks in one sort")


def s_second_off():
    w.grp_two.setChecked(False)
    assert w.net2 is None, "turning it off left the second network in hand"
    w.redraw_only()
    print("  switched off, and the second network went with it")


def _fork_ratio(net):
    """Median ratio of the two children's flows at every Y, and how many
    Ys there were. This is the number the asymmetry control moves."""
    par, flw = net.parent, net.flow
    ch = {}
    for i in range(len(par)):
        if par[i] >= 0:
            ch.setdefault(par[i], []).append(i)
    r = []
    for c in ch.values():
        if len(c) == 2:
            lo, hi = sorted(flw[c])
            if hi > 0:
                r.append(lo / hi)
    return float(np.median(r)), len(r)


def s_asym_base():
    """Baseline for `uneven demand`, measured through the app's own solve
    path. Both new controls must first reach the engine: a control can sit
    in the panel, save, load and still never be read, which is exactly
    what `grow_in` did before the preset work found it."""
    w.k_fvar.set_value(0.0)
    w.k_murray.set_value(3.0)
    q = w.params_for(False)
    assert q.flow_var == 0.0, f"uneven demand not read: {q.flow_var}"
    assert q.murray == 3.0, f"uniform thickness not read: {q.murray}"
    w.k_murray.set_value(2.0)
    assert w.params_for(False).murray == 2.0, "uniform thickness is pinned"
    w.k_murray.set_value(3.0)
    state["asym0"] = _fork_ratio(w.net)
    w.k_fvar.set_value(1.6)
    assert w.params_for(False).flow_var == 1.6, "uneven demand is pinned"
    w.net = None
    w.solve(final=False)


def s_asym_on():
    """Lopsided forks, and nothing bought at the cost of leaving the
    shape: every terminal now draws a different amount, so the trunk
    sizes and the tip positions are all renegotiated."""
    m0, n0 = state["asym0"]
    m1, n1 = _fork_ratio(w.net)
    assert m1 < 0.8 * m0, (
        f"uneven demand did not make the forks lopsided: median fork "
        f"ratio {m0:.3f} -> {m1:.3f}")
    bad = int((~w.domain.contains(w.net.pos)).sum())
    assert bad == 0, f"{bad} nodes outside the shape with uneven demand on"
    print(f"  uneven demand 1.6: median fork ratio {m0:.3f} ({n0:,} forks)"
          f" -> {m1:.3f} ({n1:,}), nothing outside")
    state["asym1"] = m1
    w.k_fvar.set_value(0.0)
    w.net = None
    w.solve(final=False)


def s_asym_off():
    """And off must really be off, not merely small."""
    m0, _ = state["asym0"]
    m2, _ = _fork_ratio(w.net)
    assert abs(m2 - m0) < 1e-12, (
        f"turning uneven demand back off did not restore the network: "
        f"{m0:.6f} against {m2:.6f}")
    print(f"  and back off: fork ratio {m2:.3f}, the network it started as")


def s_meander_off():
    """Off must be the identity, and off is where every other step ran."""
    w.k_mean.set_value(1.00); w.k_mean.changed.emit()
    assert w.net is w.net_solved, (
        "meander off returned a different object; every step above ran "
        "through this path and would have been testing bent geometry")
    print(f"  meander off: drawn network IS the solver's own object")


def s_meander_on():
    n0 = len(w.net.pos)
    w.k_mean.set_value(1.15); w.k_mean.changed.emit()
    assert w.net is not w.net_solved, "meander on did not change the network"
    assert len(w.net.pos) > n0, "meander on added no vertices"
    assert len(w.net_solved.pos) == n0, "the meander damaged the solver's copy"
    bad = int((~w.domain.contains(w.net.pos)).sum())
    assert bad == 0, f"{bad} meandered nodes outside the shape"
    print(f"  meander 1.15: {n0} -> {len(w.net.pos)} nodes, none outside")
    print(f"    panel reports: {w.lbl_mean.text()}")


def s_meander_scale():
    """Radius mode must make the wiggle FOLLOW the radius, and the panel
    must report the correlation that says so. This is the whole point of
    the control, and it is not visible in the amount slider."""
    import netgrow_meander as mdr
    got = {}
    for mode in ("Radius", "Length"):
        w.cb_mscale.setCurrentText(mode)
        assert w.cb_mscale.currentText() == mode, (
            f"setCurrentText({mode!r}) did not take")
        runs = mdr.strands(w.net.parent, w.net.flow)
        R = np.maximum(w.net.flow, 1.0) ** (1.0 / w.net.murray)
        R = R / R.max()
        sw, cr = [], []
        for r in runs:
            X = w.net.pos[r]
            v = X[-1] - X[0]
            n = np.linalg.norm(v)
            if n < 1e-12:
                continue
            v = v / n
            q = X - X[0]
            sw.append(float(np.abs(q[:, 0] * -v[1] + q[:, 1] * v[0]).max()))
            cr.append(float(R[r].mean()))
        got[mode] = float(np.corrcoef(sw, cr)[0, 1])
    print(f"  wiggle size vs radius: Radius {got['Radius']:+.2f}, "
          f"Length {got['Length']:+.2f}")
    assert got["Radius"] > 0.3, (
        f"Radius mode is not scaling with radius ({got['Radius']:+.2f})")


def s_meander_no_spikes():
    """No vessel may be flung further than its own length. Without the
    cap a short twig whose radius asked for a long wavelength was bent
    into a loop and drawn as a long straight line across everything: 26x
    the median edge, and Joe found it in the picture."""
    w.cb_mscale.setCurrentText("Radius")
    w.k_mean.set_value(1.30); w.k_mean.changed.emit()
    ww = np.where(w.net.parent >= 0)[0]
    L = np.linalg.norm(w.net.pos[ww] - w.net.pos[w.net.parent[ww]], axis=1)
    worst = float(L.max() / np.median(L))
    print(f"  worst edge is {worst:.1f}x the median at amount 1.30")
    assert worst < 12.0, f"a vessel was flung across the picture ({worst:.1f}x)"
    w.k_mean.set_value(1.00); w.k_mean.changed.emit()


steps.extend([s_single, s_drag, s_switch, s_cap, s_export, s_3d_cap,
              s_bed, s_bed_export, s_link_export, s_pattern, s_zoom,
              s_back, s_quick_fixes, s_asym_base, s_asym_on, s_asym_off, s_3d_single,
              s_tips_start, s_tips_outline, s_tips_background, s_tips_tufts,
              s_tips_colours, s_tips_arbitrate, s_tips_3d, s_tips_done,
              s_tabs, s_plain, s_panel_width, s_sections, s_menus, s_undo, s_help, s_look, s_hide_flat,
              s_guard,
              # last, because they load a mesh and leave 3D state behind
              s_second_shape, s_second_on, s_second_grown,
              s_second_blind, s_second_compare,
              s_second_export, s_export_names,
              s_smooth_off_identical, s_smooth_creases,
              s_bulk_ratio, s_bulk_doubled,
              s_second_3d, s_second_3d_on,
              s_second_3d_grown, s_second_off,
              s_meander_off, s_meander_on, s_meander_scale,
              s_meander_no_spikes])

# ----------------------------------------------------------------------
# the second network as an EQUAL PARTNER: the Second tab, 14 Sep 2026.
# Joe: "I would like independent control over the second network."
# ----------------------------------------------------------------------
def _row_label(x):
    """The label a widget is read under: the text on its form row, or,
    for a widget laid out under a QLabel of its own the way the Shape
    tab's network type is, that label. None when it shares a row with
    something else, as the colour menu does with its chip."""
    from PyQt6.QtWidgets import QFormLayout, QLabel
    lay = x.parentWidget().layout() if x.parentWidget() else None
    if isinstance(lay, QFormLayout):
        r, _role = lay.getWidgetPosition(x)
        if r < 0:
            return None
        it = lay.itemAt(r, QFormLayout.ItemRole.LabelRole)
        return it.widget().text() if it is not None and it.widget() else ""
    if lay is None:
        return None
    for k in range(lay.count()):
        if lay.itemAt(k).widget() is x:
            prev = lay.itemAt(k - 1).widget() if k > 0 else None
            return prev.text() if isinstance(prev, QLabel) else None
    return None


def s_parity_panel():
    """Every control the first network owns has a twin on the Second tab,
    under the SAME label and with the same range. A control added to one
    and not the other fails here, and so does a label spelled two ways,
    which is the thing Joe found in the atlas and asked never to see."""
    WM, WS = w.W["main"], w.W["second"]
    assert set(WM) == set(WS), sorted(set(WM) ^ set(WS))
    assert set(A.NET_SPEC) <= set(WM), sorted(set(A.NET_SPEC) - set(WM))
    checked = 0
    for k in WM:
        a, b = WM[k], WS[k]
        assert type(a) is type(b), (k, type(a), type(b))
        la, lb = _row_label(a), _row_label(b)
        assert la == lb, f"{k}: {la!r} on the main tabs, {lb!r} on Second"
        if isinstance(a, A.Knob):
            for f in ("minimum", "maximum", "decimals"):
                assert getattr(a.spin, f)() == getattr(b.spin, f)(), (k, f)
            assert a.log == b.log, k
            if k not in A.SECOND_SPAN:
                assert (a.lo, a.hi) == (b.lo, b.hi), (k, a.lo, a.hi, b.lo, b.hi)
        elif isinstance(a, A.QComboBox):
            assert ([a.itemText(i) for i in range(a.count())]
                    == [b.itemText(i) for i in range(b.count())]), k
        elif isinstance(a, A.QSpinBox):
            assert (a.minimum(), a.maximum()) == (b.minimum(), b.maximum()), k
        checked += 1
    assert w.tabs.tabText(w.tab_second) == "Interstitial network"
    gone = []
    for i in (w.tab_growth, w.tab_look, w.tab_3d):
        for lab in w.tabs.widget(i).widget().findChildren(A.QLabel):
            if lab.text() in ("second width", "second network, mm"):
                gone.append(lab.text())
    assert not gone, f"old second-network rows still on the main tabs: {gone}"
    assert not w.second_on() and not w.grp2_boxes[0].isEnabled(), (
        "the Second tab's boxes must be grey while the second network is off")
    print(f"  Second tab: {checked} controls twin the first network's, "
          f"same labels and ranges")


def s_parity_flat():
    w.cb_grow.setCurrentText("Filling the shape")
    w.cb_kind_net.setCurrentText("Single trunk")
    w.cb_tips.setCurrentText("Fill the shape")
    w.k_mean.set_value(1.0)
    w.load_shape(str(A.DEFAULT_SHAPE))
    assert w.is3d is False


def s_parity_on():
    WS = w.W["second"]
    w.grp_two.setChecked(True)
    assert w.grp2_boxes[0].isEnabled()
    assert w.wA2.root is not None, "no handle placed for the second trunk"
    w.k2_terms.set_value(0.5)
    WS["murray"].set_value(3.0)
    WS["trunk_pt"].set_value(4.0)
    WS["tip_pt"].set_value(0.3)
    w.cb_color2.setCurrentText("Depth")
    w.cb_cmap2.setCurrentText("viridis")
    state["first"] = w.net_solved


def s_parity_tapered():
    """The first two things Joe asked for: taper, and a colour map."""
    from matplotlib.figure import Figure
    assert w.net2 is not None and not w.net2.empty
    assert w.net_solved is state["first"], (
        "a control on the Second tab grew the FIRST network again")
    assert "the first was kept" in w.status_text
    ax = Figure().add_subplot(111)
    w.draw_second(ax)
    c = ax.collections[-1]
    lw = np.asarray(c.get_linewidths())
    assert abs(lw.min() - 0.3) < 1e-6 and abs(lw.max() - 4.0) < 1e-6, (
        f"widths run {lw.min():.3f} to {lw.max():.3f}, not 0.3 to 4.0")
    cols = np.unique(np.round(np.asarray(c.get_edgecolor()), 4), axis=0)
    assert len(cols) > 20, f"Depth drew only {len(cols)} colours"
    w.cb_color2.setCurrentText("Solid")
    assert w.btn_col_net2.isEnabled()
    ax = Figure().add_subplot(111)
    w.draw_second(ax)
    solid = np.asarray(ax.collections[-1].get_edgecolor())
    assert len(np.unique(np.round(solid, 6), axis=0)) == 1
    assert np.allclose(solid[0][:3], A._hex_rgb(w.colours2["N"])), solid[0]
    print(f"  tapered {lw.min():.2f} to {lw.max():.2f} pt, {len(cols)} "
          f"colours by Depth, one colour Solid; the first network was kept")


def s_parity_pair_on():
    state["first"] = w.net_solved
    w.cb_kind2.setCurrentText("Artery and vein")
    assert w.grp_cap2.isEnabled(), "its Capillaries box stayed grey"
    assert not w.cb_color2.isEnabled(), "its colour menu must grey for two trees"


def s_parity_pair():
    """The third thing: a second network that is itself artery and vein."""
    from matplotlib.figure import Figure
    n2 = w.net2
    assert isinstance(n2, A.c2.JoinedNetwork), type(n2).__name__
    assert w.net_solved is state["first"], "switching its type re-grew the first"
    assert n2.outside_count() == 0, n2.outside_count()
    assert n2.n_joins > 10, n2.n_joins
    assert w.wV2.visible, "the second network's vein handle is hidden"
    ax = Figure().add_subplot(111)
    w.draw_second(ax)
    cols = np.round(np.asarray(ax.collections[-1].get_edgecolor())[:, :3], 4)
    for key in ("A", "V"):
        want = np.round(A._hex_rgb(w.colours2[key]), 4)
        assert (np.abs(cols - want).sum(axis=1) < 1e-3).any(), (
            f"no segment drawn in the second network's {key} colour")
    state["first"] = w.net_solved
    state["v2"] = w.wV2.root.copy()
    to = tuple(0.6 * w.wV2.root + 0.4 * np.asarray(w.domain.inside_point()))
    drag(w.wV2, "root", to)
    print(f"  second network as artery and vein: {n2.n_joins} joins, both "
          f"of its colours drawn; dragging its vein handle")


def s_parity_dragged():
    assert w.net_solved is state["first"], "moving its handle re-grew the first"
    saved = w.settings["roots2_v"][w.shape_path]
    assert np.allclose(saved[:2], w.wV2.root), (saved, w.wV2.root)
    assert not np.allclose(state["v2"], w.wV2.root)
    assert "vein trunk (" in w.lbl_root2.text(), w.lbl_root2.text()
    print(f"  handle moved and kept for this shape: {w.lbl_root2.text()!r}")


def s_parity_pair_export():
    """Its layer carries the artery-and-vein maps, and its SVG the three
    named groups, exactly as the first network's would."""
    assert not w.cap_mode(), "this check needs a single-trunk FIRST network"
    base = tempfile.mktemp()
    w.cb_format.setCurrentText("All three")
    A.QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (base + ".lwo", ""))
    w.export_3d()
    d = A.lwo.read_lwo(base + ".lwo")
    names = [L.get("name") for L in d["layers"]]
    assert w.second_label() in names, names
    # a single trunk writes no side map, so one here is the second network's
    sides = [v for v in d.get("vmaps", []) if v[2] == "side"]
    assert sides, "the artery-and-vein second network wrote no side map"
    svg = tempfile.mktemp(suffix=".svg")
    A.QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (svg, ""))
    w.export_svg()
    # Since 20 September 2026 the second network is a LAYER of the one
    # SVG (feature request 12), so its artery and vein groups are nested
    # inside the layer named after it rather than sitting in a file of
    # their own.
    import re
    body = open(svg).read()
    layer = re.search(r'<g id="' + re.escape(w.second_label())
                      + r'"[^>]*>(.*?)</g>\n</svg>', body, re.S)
    assert layer, f"no {w.second_label()!r} layer in the SVG"
    assert 'id="artery"' in layer.group(1), layer.group(1)[:200]
    assert 'id="vein"' in layer.group(1), layer.group(1)[:200]
    print(f"  exported: layers {names}, a side map on the second, and its "
          f"SVG layer in artery and vein groups")
    for f in (base + ".lwo", base + ".obj", base + ".usda", base + ".mtl",
              svg):
        if os.path.exists(f):
            os.unlink(f)


def s_parity_old_preset():
    """A preset saved before the Second tab gets exactly the second
    network it was grown with. The fingerprint check that this is
    bit-identical lives outside the round, because it needs the old app."""
    old = {k: v for k, v in w.collect().items() if not k.startswith("second_")}
    old.update(second_on=True, second_amount=0.4, second_price=6.0,
               second_clear=1.0, second_uniform=11.0, second_noise=0.7,
               second_seed=5, second_stem=0.08, second_colour="#123456",
               second_name="fibre", second_pt=1.3, second_mm=4.0)
    notes = w.apply_params(old)
    assert not notes, notes
    WS = w.W["second"]
    want = dict(murray=11.0, noise_amp=0.7, stem_len=0.08, seed=5,
                trunk_pt=1.3, tip_pt=0.975, m_tip_mm=4.0, m_trunk_mm=4.6,
                bundle=0.97, trunk=0.05, stem_bare=0.30,
                stem_join_penalty=3.0, meander=1.0,
                detail=w.k_detail.value(), jitter=w.k_jit.value(),
                stem_wiggle=w.k_swig.value(),
                noise_seed=int(w.sp_nseed.value()) + 1,
                net_kind="Single trunk", color_mode="Solid", guide=False)
    bad = {k: (v, w.nv("second", k)) for k, v in want.items()
           if not _same(float(v) if isinstance(v, (int, float))
                        and not isinstance(v, bool) else v,
                        float(w.nv("second", k))
                        if isinstance(v, (int, float))
                        and not isinstance(v, bool) else w.nv("second", k))}
    assert not bad, f"migrated wrongly: {bad}"
    assert w.colours2["N"] == "#123456", w.colours2
    got = w.collect()
    stale = [k for k in ("second_uniform", "second_pt", "second_mm",
                         "second_colour", "second_noise", "second_stem")
             if k in got]
    assert not stale, f"old keys still saved: {stale}"
    # and Joe's own preset, read only, loads with nothing to complain of
    real = os.path.join(A.CONTENT_DIR, "presets", "cap_area_volume_b3.netgrow.json")
    if os.path.exists(real):
        import json as _j
        notes = w.apply_params(_j.load(open(real))["params"])
        assert not notes, notes
        assert abs(w.nv("second", "murray") - 14.0) < 1e-9
        assert abs(w.nv("second", "m_trunk_mm") - 13.8) < 1e-9
    print(f"  an old preset migrates: {len(want)} controls checked"
          + (", and Joe's cap_area_volume_b3 loads clean"
             if os.path.exists(real) else ""))


def s_parity_3d():
    """Artery and vein as the SECOND network, inside a mesh."""
    w.cb_kind_net.setCurrentText("Single trunk")
    w.grp_two.setChecked(True)
    w.cb_kind2.setCurrentText("Artery and vein")
    w.k2_terms.set_value(0.5)
    w.k_terms.set_value(700)
    w.cb_grow.setCurrentText("Filling the shape")
    w.load_shape(content("meshes/bean_trunk.obj"))
    assert w.is3d == "volume"


def s_parity_3d_grown():
    n2 = w.net2
    assert isinstance(n2, A.c2.JoinedNetwork), type(n2).__name__
    assert n2.pos.shape[1] == 3
    assert n2.outside_count() == 0, n2.outside_count()
    (rA, _a), (rV, _v) = w.second_roots()
    assert np.linalg.norm(np.asarray(rA) - np.asarray(rV)) > 0.1 * w._domain_W()
    w.cb_prev.setCurrentText("Wireframe, then shaded")
    w.redraw_only()
    w._build_shade()
    V, F, base = w._shade
    assert len(base) == len(F)
    print(f"  in the volume: {n2.n_joins} joins in the second network, "
          f"{len(F):,} triangles shaded")


def s_parity_off():
    w.grp_two.setChecked(False)
    assert w.net2 is None
    assert not w.grp2_boxes[0].isEnabled()
    w.cb_kind2.setCurrentText("Single trunk")
    print("  switched off again, and its boxes greyed")


steps.extend([s_parity_panel, s_parity_flat, s_parity_on, s_parity_tapered,
              s_parity_pair_on, s_parity_pair, s_parity_dragged,
              s_parity_pair_export, s_parity_old_preset,
              s_parity_3d, s_parity_3d_grown, s_parity_off])

# ----------------------------------------------------------------------
# version 7: the trunk exclusion zone, feature request 15, 15 Sep 2026.
# Joe: "It looks odd when we have a tree trunk that has branches
# penetrating it." Kept to the STEM, base to the top of the trunk handle.
# ----------------------------------------------------------------------
def _grow_now():
    """The main network's debounce has been seen to start; grow now. The
    idle loop waits for a worker and for the SECOND network's timer, not
    the first's, so without this the next step runs before the solve."""
    w.debounce.stop()
    w.net = None
    w.solve(final=False)


def _tips_in_stem(net, zone=1.0):
    """Leaves, not on the trunk, inside `zone` times the trunk's drawn
    half width, measured along the stem only (root to the handle's tip),
    with the width tapering by the drawing's own law. The overlap Joe saw."""
    P, par, flow = net.pos, net.parent, net.flow
    n = len(P)
    root = int(_np.where(par < 0)[0][0])
    kids = A.ng._kids_of(par, n)
    T, cur = [root], root
    while kids[cur]:
        cur = max(kids[cur], key=lambda c: flow[c])
        T.append(cur)
    T = _np.array(T)
    T = T[:int(_np.argmin(_np.linalg.norm(P[T] - w.wA.tip, axis=1))) + 1]
    a, b, f = net.segments()
    r = lambda q: _np.asarray(q, float) ** (1.0 / net.murray)
    tw, tp, upp = w.k_tw.value(), w.k_tp.value(), w.units_per_point()
    lw = tp + (tw - tp) * (r(flow[T[1:]]) - r(f.min())) / (r(f.max()) - r(f.min()))
    S, H = [], []
    for i in range(len(T) - 1):
        for u in _np.linspace(0.05, 0.95, 6):
            S.append(P[T[i]] + u * (P[T[i + 1]] - P[T[i]]))
            H.append(0.5 * zone * lw[i] * upp)
    S, H = _np.array(S), _np.array(H)
    from scipy.spatial import cKDTree
    on = _np.zeros(n, bool); on[T] = True
    leaf = _np.array([not k for k in kids]) & ~on
    d, i = cKDTree(S).query(P[leaf], k=1)
    return int((d < H[i]).sum())


def s_zone_start():
    # Factory settings first. The steps before these load one of Joe's
    # capillary-bed presets, whose 3D radii size the second network's
    # keep-out, and a second network grown after that found "all 842 of
    # its terminals sat inside the first one". These steps must not
    # depend on what ran before them.
    notes = w.apply_params(dict(A.DEFAULTS))
    assert not notes, notes
    w.grp_two.setChecked(False)
    w.cb_grow.setCurrentText("Filling the shape")
    w.cb_kind_net.setCurrentText("Single trunk")
    w.cb_tips.setCurrentText("Fill the shape")
    w.k_zone.set_value(0.0)
    w.k_slen.set_value(0.35)
    w.k_sbare.set_value(0.6)
    w.k_tw.set_value(20.0)
    w.k_tp.set_value(0.4)
    w.k_pad.set_value(3.0)
    w.k_draft.set_value(1500)
    w.net = None
    w.load_shape(LUNG)


def s_zone_off():
    """Off hands the engine nothing, and the widths only redraw."""
    assert w.is3d is False
    p = w.params_for(False)
    assert p.stem_clear == 0.0 and p.stem_clear_tip == 0.0, p
    assert not hasattr(w.net_solved, "n_refused")
    assert w.lbl_zone.text() == ""
    state["zone_off_in"] = _tips_in_stem(w.net_solved)
    assert state["zone_off_in"] > 0, (
        "this test shape has no tips inside the trunk to keep out, so it "
        "would pass whatever the zone did")
    # ONE size of a point: the PNG's, the view across PAGE_INCHES
    lo, hi = w.view_box()
    assert abs(w.units_per_point() - (hi[0] - lo[0]) / (A.PAGE_INCHES * 72)) < 1e-15
    w.k_tw.set_value(21.0); w.k_tw.changed.emit()
    w.k_pad.set_value(3.5); w.k_pad.changed.emit()
    assert not w.debounce.isActive() and w._pending is None, (
        "with the zone off, trunk width and padding must only redraw")
    w.k_tw.set_value(20.0); w.k_pad.set_value(3.0)
    w.k_zone.set_value(1.0); w.k_zone.changed.emit()
    assert w.debounce.isActive(), "turning the zone on did not regrow"
    _grow_now()


def s_zone_on():
    net = w.net_solved
    p = w.params_for(False)
    _, W = w.area_W()
    want = 0.5 * 1.0 * 20.0 * w.units_per_point() / W
    assert abs(p.stem_clear - want) < 1e-12, (p.stem_clear, want)
    assert abs(p.stem_clear_tip - want * 0.4 / 20.0) < 1e-12
    got = _tips_in_stem(net)
    assert net.n_refused > 0 and net.n_offered_zone == net.n_inlets
    assert "kept out of the trunk" in w.lbl_zone.text(), w.lbl_zone.text()
    assert got <= 1 and got < state["zone_off_in"], (
        f"tips inside the trunk: {state['zone_off_in']} off, {got} at zone 1")
    assert net.outside_count() == 0
    print(f"  zone 1: tips inside the trunk {state['zone_off_in']} -> {got}; "
          f"panel says {w.lbl_zone.text()!r}")
    # with the zone on, the widths and the padding size it, so they regrow
    w.k_tw.set_value(18.0); w.k_tw.changed.emit()
    assert w.debounce.isActive(), "trunk width did not regrow with the zone on"
    _grow_now()


def s_zone_pad():
    w.k_pad.set_value(4.0); w.k_pad.changed.emit()
    assert w.debounce.isActive(), "padding did not regrow with the zone on"
    _grow_now()


def s_zone_svg():
    """The SVG export draws the PNG's width, which is the zone's width.
    It used to write the points as pixels at 700 per unit, 2.2 times
    thinner against the shape on hexigon_1."""
    import re
    fn = tempfile.mktemp(suffix=".svg")
    A.QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (fn, ""))
    w.export_svg()
    widths = [float(x) for x in re.findall(r'stroke-width="([0-9.]+)"',
                                           open(fn).read())]
    want = w.k_tw.value() * w.units_per_point() * 700
    assert abs(max(widths) - want) < 0.006, (max(widths), want)
    print(f"  SVG trunk stroke {max(widths):.2f} px = {w.k_tw.value():g} pt "
          f"at the PNG's scale (was {w.k_tw.value():g} px)")
    os.unlink(fn)


def s_zone_preset():
    """A preset from before version 7 has no zone, and must load without
    one, whatever the slider says now."""
    p = w.collect()
    p.pop("trunk_zone"); p.pop("second_trunk_zone")
    notes = w.apply_params(p)
    assert not notes, notes
    assert w.k_zone.value() == 0.0, w.k_zone.value()
    assert w.W["second"]["trunk_zone"].value() == 0.0
    w.k_zone.set_value(1.0)
    q = w.collect()
    assert q["trunk_zone"] == 1.0 and "second_trunk_zone" in q
    w.apply_params(q)
    assert w.k_zone.value() == 1.0, "a preset WITH a zone lost it"
    _grow_now()


def s_zone_pair_on():
    w.cb_kind_net.setCurrentText("Artery and vein")
    _grow_now()


def s_zone_pair():
    net = w.net_solved
    assert isinstance(net, (A.c2.JoinedNetwork, A.c2.Cap2Network))
    assert hasattr(net, "n_refused"), "artery and vein ignored the zone"
    assert net.n_joins > 10 and net.outside_count() == 0
    assert "capillary beds kept out" in w.lbl_zone.text(), w.lbl_zone.text()
    print(f"  artery and vein: {net.n_joins} joins, {w.lbl_zone.text()}")
    w.cb_kind_net.setCurrentText("Single trunk")
    w.k_zone.set_value(0.0); w.k_zone.changed.emit()
    _grow_now()


def s_zone_second_on():
    WS = w.W["second"]
    WS["stem_len"].set_value(0.25)
    WS["trunk_pt"].set_value(12.0)
    WS["murray"].set_value(3.0)
    WS["trunk_zone"].set_value(1.0)
    w.grp_two.setChecked(True)


def s_zone_second():
    """Its own zone, round its own trunk, from its own widths, and the
    first network's zone left off."""
    assert w.params_for(False).stem_clear == 0.0
    p2 = w.net_params("second", 500)
    assert p2.stem_clear > 0, "the second network's zone never reached it"
    assert hasattr(w.net2_solved, "n_refused")
    assert "kept out of the trunk" in w.lbl_zone2.text(), w.lbl_zone2.text()
    assert w.lbl_zone.text() == ""
    print(f"  second network's own zone: {w.lbl_zone2.text()}")
    # its width regrows only the second network while its zone is on
    first = w.net_solved
    state["zone_first"] = first
    w.W["second"]["trunk_pt"].set_value(10.0)
    w.W["second"]["trunk_pt"].changed.emit()
    assert w.debounce2.isActive() and not w.debounce.isActive()


def s_zone_second_width():
    assert w.net_solved is state["zone_first"], (
        "the second network's width re-grew the first")
    w.grp_two.setChecked(False)
    w.W["second"]["trunk_zone"].set_value(0.0)
    w.k_tw.set_value(7.0)
    w.k_tp.set_value(0.16)


steps.extend([s_zone_start, s_zone_off, s_zone_on, s_zone_pad, s_zone_svg,
              s_zone_preset, s_zone_pair_on, s_zone_pair, s_zone_second_on,
              s_zone_second, s_zone_second_width])

# ---------------- where vessels cross (request 21, 18 September 2026)
def s_sep_start():
    """Factory settings, the flat lung, artery and vein, and Joe's own
    tube sizes, which are fat enough for the two trees' tubes to run
    through each other where they cross."""
    notes = w.apply_params(dict(A.DEFAULTS))
    assert not notes, notes
    w.grp_two.setChecked(False)
    w.cb_grow.setCurrentText("Filling the shape")
    w.cb_kind_net.setCurrentText("Artery and vein")
    w.k_draft.set_value(880)
    w.k_msize.set_value(1.99)
    w.k_mtrunk.set_value(24.0)
    w.k_mtip.set_value(0.63)
    w.k_mzr.set_value(0.0)
    w.net = None
    w.load_shape(LUNG)


def s_sep():
    """The Separate arteries and veins box on the 3D tab (25 September
    2026, replacing Where vessels cross): its rows as the panel shows
    them, what each menu entry hands the mesher, that off is off, that on
    puts the two trees on the two sides, and that it reaches the export
    and a preset, and that an old preset with the weave says so."""
    import dataclasses
    from PyQt6.QtWidgets import QGroupBox, QFormLayout
    titles = [g.title() for g in w.findChildren(QGroupBox)]
    assert "Where vessels cross" not in titles, "the old box is still there"
    box = [g for g in w.findChildren(QGroupBox)
           if g.title() == "Separate arteries and veins"]
    assert len(box) == 1, "no Separate arteries and veins box"
    lay = box[0].layout()
    labels = []
    for i in range(lay.rowCount()):
        it = lay.itemAt(i, QFormLayout.ItemRole.LabelRole)
        if it is not None and it.widget() is not None and it.widget().text():
            labels.append(it.widget().text())
    assert labels == ["Separate", "Outside", "Gap, mm", "Ease"], labels

    # off: greyed, the mesher is told nothing, and the tubes are exactly
    # what a MeshParams that never heard of separation builds
    w.cb_sep.setCurrentText("Off")
    assert not w.k_sep_gap.isEnabled() and not w.k_sep_ease.isEnabled()
    assert not w.cb_sep_out.isEnabled()
    mp = w.mesh_params()
    assert mp.separate == "off"
    m0 = nm.build(w.net, mp)
    assert m0.separate is None
    plain = nm.build(w.net, dataclasses.replace(
        mp, separate=nm.MeshParams().separate))
    assert np.array_equal(m0.V, plain.V)

    # every entry hands over the token it means, and took
    for text, token in A.SEPARATE.items():
        w.cb_sep.setCurrentText(text)
        assert w.cb_sep.currentText() == text, text
        assert w.mesh_params().separate == token, (text, token)
    w.cb_sep.setCurrentText("By trunk radius")
    assert w.k_sep_gap.isEnabled() and not w.k_sep_ease.isEnabled(), (
        "ease is for By branch radius only")
    w.cb_sep.setCurrentText("By branch radius")
    assert w.k_sep_gap.isEnabled() and w.k_sep_ease.isEnabled()
    for text, token in A.SEP_OUTSIDE.items():
        w.cb_sep_out.setCurrentText(text)
        assert w.cb_sep_out.currentText() == text, text
        assert w.mesh_params().separate_outside == token, (text, token)
    w.cb_sep_out.setCurrentText("Arteries")
    w.k_sep_gap.set_value(12.0)
    w.k_sep_ease.set_value(0.5)
    mp = w.mesh_params()
    assert (mp.separate_gap, mp.separate_ease) == (0.012, 0.5), mp
    # only the first network, for now
    assert w.second_mesh_params().separate == "off"

    # on: arteries on +z, veins on -z, and the gap is what was asked
    m = nm.build(w.net, mp)
    sp = m.separate
    assert sp is not None and sp["mode"] == "branch", sp
    gap = 0.012
    assert abs(sp["gap"] - gap) < 1e-9, (sp["gap"], gap)
    side = m.attr["side"]
    za, zv = m.V[side > 0.5, 2], m.V[side < -0.5, 2]
    assert np.median(za) > gap / 2 and np.median(zv) < -gap / 2, (
        np.median(za), np.median(zv))
    # veins outside: the same layers, the other way round
    mv = nm.build(w.net, dataclasses.replace(mp, separate_outside="veins"))
    sv = mv.attr["side"]
    va, vv = np.median(mv.V[sv > 0.5, 2]), np.median(mv.V[sv < -0.5, 2])
    assert va < -gap / 2 and vv > gap / 2, ("veins outside", va, vv)
    # the same layers turned over: the same spacing between them. Not the
    # same heights, because any relief lifts both trees the same way.
    d0, d1 = np.median(za) - np.median(zv), vv - va
    assert abs(d0 - d1) < 0.02 * d0, ("veins outside should be the same "
                                      "layers turned over", d0, d1)
    # separation strings the tubes by tree at a point both trees share,
    # so the ring count changes a little; the estimate must still agree
    est = nm.estimate(w.net, mp)[0]
    assert abs(est - len(m.V)) <= 0.01 * len(m.V), (est, len(m.V))
    print(f"  arteries median z {np.median(za)*1000:+.1f} mm, veins "
          f"{np.median(zv)*1000:+.1f} mm, gap {gap*1000:.2f} mm")

    # through the real export, and the box reports what it did
    base = tempfile.mktemp()
    w.cb_format.setCurrentText("LWO for LightWave")
    A.QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (base + ".lwo", ""))
    w.export_3d()
    d = A.lwo.read_lwo(base + ".lwo")
    assert len(d["points"]) == len(m.V), (len(d["points"]), len(m.V))
    assert w.lbl_sep.text().startswith("gap "), w.lbl_sep.text()
    print(f"  exported: {w.lbl_sep.text()}")
    for e in (".lwo", ".obj", ".mtl"):
        if os.path.exists(base + e):
            os.unlink(base + e)

    # a preset carries all three
    got = w.collect()
    assert (got["m_sep"], got["m_sep_gap_mm"], got["m_sep_ease"],
            got["m_sep_outside"]) == (
        "By branch radius", 12.0, 0.5, "Arteries"), got["m_sep"]
    assert not any(k.startswith("m_weave") for k in got), "weave in a preset"
    w.cb_sep.setCurrentText("Off")
    w.k_sep_gap.set_value(30.0)
    w.cb_sep_out.setCurrentText("Veins")
    notes = w.apply_params(got)
    assert not notes, notes
    assert w.cb_sep.currentText() == "By branch radius"
    assert abs(w.k_sep_gap.value() - 12.0) < 1e-9
    assert w.cb_sep_out.currentText() == "Arteries"

    # the gap was in TIP DIAMETERS for its first hour: a preset from then
    # converts by its own tip size instead of reading 10 as 10 mm
    hour = {k: v for k, v in got.items() if k != "m_sep_gap_mm"}
    hour.update(m_sep_gap=10.0, m_tip_mm=1.5)
    notes = w.apply_params(hour)
    assert abs(w.k_sep_gap.value() - 30.0) < 1e-9, w.k_sep_gap.value()
    assert abs(A.sep_gap_mm(hour) - 30.0) < 1e-9
    assert w.k_sep_ease.isEnabled(), "a preset left the box greyed"

    # a preset from before separation was exported with the trees
    # together: it loads as Off, not as whatever the box says now. One
    # that used the weave says the weave is gone.
    old = {k: v for k, v in got.items() if not k.startswith("m_sep")}
    notes = w.apply_params(old)
    assert not notes, notes
    assert w.cb_sep.currentText() == "Off", "an old preset kept separation"
    w.cb_sep.setCurrentText("By branch radius")
    notes = w.apply_params(dict(old, m_weave="Smaller in front"))
    assert w.cb_sep.currentText() == "Off"
    assert any("gone" in n for n in notes), notes
    w.cb_sep.setCurrentText("Off")


steps.extend([s_sep_start, s_sep])
# ----------------------------------------------------------------------
# The layers under the network: feature requests 10 to 13, 20 September
# 2026. The routing grid, the drawing's colour areas and the tufts, and
# the two layered exports.
#
# The claim worth testing is not that a layer draws: it is that the FOUR
# destinations agree. One list, `picture_layers`, feeds the screen, the
# PNG, the SVG and the PSD, so what is checked here is that a layer
# turned on reaches all of them, that a layer turned off is written
# hidden rather than dropped, and that the PSD composites back into the
# PNG. A registration fault would show as a large difference there and
# nowhere else.
# ----------------------------------------------------------------------
LAY = {}


def s_lay_start():
    LAY["dir"] = tempfile.mkdtemp(prefix="netgrow_layers_")
    w.cb_kind_net.setCurrentText("Single trunk")
    w.grp_two.setChecked(False)
    w.cb_tips.setCurrentText("Fill the shape")
    w.chk_draw_layers.setChecked(False)
    w.chk_grid.setChecked(False)
    w.load_shape(LAYERS)


def s_lay_colours():
    """Every colour chip in the Tips box is a layer, in ITS OWN colour,
    and the shape is the first of them."""
    assert w.cb_tips.currentText() == "The drawing's colours"
    got = [L["name"] for L in w.picture_layers()]
    assert got == ["shape_231f20", "colour_0071bc", "colour_ed1c24"], got
    assert all(not L["on"] for L in w.picture_layers()), (
        "the drawing must be off until the box is ticked")
    # the rings are traced from the drawing, so they must LAND on it
    lo, hi = w.domain.bounds()
    for L in w.layers:
        r = w._rings[("shape_" if L.role == "Shape" else "colour_")
                     + L.colour[1:]]
        assert r, f"{L.colour} traced to nothing"
        P = _np.vstack(r)
        assert (P[:, 0] >= lo[0] - 1e-9).all() and (P[:, 0] <= hi[0] + 1e-9).all()
        assert (P[:, 1] >= lo[1] - 1e-9).all() and (P[:, 1] <= hi[1] + 1e-9).all()
    print(f"  three colours traced: " + ", ".join(
        f"{L.colour} {len(w._rings[('shape_' if L.role == 'Shape' else 'colour_') + L.colour[1:]])} rings"
        for L in w.layers))
    w.chk_draw_layers.setChecked(True)
    assert all(L["on"] for L in w.picture_layers())
    # a colour set to Ignore is not in the picture, so it is not a layer
    w.colour_roles["#ed1c24"].setCurrentText("Ignore")


def s_lay_ignore():
    got = [L["name"] for L in w.picture_layers()]
    assert got == ["shape_231f20", "colour_0071bc"], got
    print(f"  a colour set to Ignore leaves the stack: {got}")
    w.colour_roles["#ed1c24"].setCurrentText("Target")


def s_lay_tufts():
    """The tufts are the region the tips can actually REACH, cut off at
    the shape. Drawn as whole circles they hang outside it."""
    w.cb_tips.setCurrentText("Scattered tufts")
    # Where the tufts LANDED is recorded by the solve, not by the combo,
    # so the solve has to have happened. The debounce is 350 ms and idle()
    # does not wait on it, so ask for it here, the way restyle does.
    w.net = None
    w.solve(final=False)


def s_lay_tufts_made():
    cent, rad = w._tuft_art
    assert len(cent) > 1 and rad > 0, (len(cent), rad)
    names = [L["name"] for L in w.picture_layers()]
    assert "tufts" in names, names
    rings = w._tuft_rings()
    assert rings, "the tufts traced to nothing"
    # Measured on the MASK, not on the traced rings. A contour runs
    # between an inside pixel and an outside one, so half its vertices
    # land on outside pixels by construction and testing them says
    # nothing. The region itself is the claim.
    mask = w.domain.mask_draw
    whole = A.ly.disc_mask(cent, rad, _np.ones_like(mask), w.domain.lo,
                           w.domain.scale)
    cut = A.ly.disc_mask(cent, rad, mask, w.domain.lo, w.domain.scale)
    assert not (cut & ~mask).any(), "a tuft escaped the shape"
    assert cut.sum() < whole.sum(), (
        "nothing was cut off: the discs are being drawn whole, and they "
        "then claim the tips go outside the shape")
    print(f"  {len(cent)} tufts at r={rad:.3f} -> {len(rings)} rings; "
          f"{whole.sum():,} px of discs cut to {cut.sum():,} px inside "
          f"the shape, {100 * (1 - cut.sum() / whole.sum()):.0f}% removed")
    w.cb_tips.setCurrentText("Fill the shape")
    w.net = None
    w.solve(final=False)


def s_lay_grid_off():
    """With the box off the engines keep nothing, which is what every
    version before this did."""
    assert not w.chk_grid.isChecked()
    assert w.lattice() is None, "the lattice was kept without being asked"
    assert not hasattr(w.net_solved, "lattice")
    assert "not being kept" in w.lbl_grid.text(), w.lbl_grid.text()
    LAY["before"] = w.net.pos.copy()
    w.chk_grid.setChecked(True)          # this re-grows


def s_lay_grid_on():
    got = w.lattice()
    assert got is not None, "the grid was asked for and not kept"
    P, E = got
    assert P.shape[1] == 2 and E.shape[1] == 2
    assert len(P) == w.net.n_points, (len(P), w.net.n_points)
    # Same settings, same seed: keeping the lattice must not have changed
    # the network by so much as a coordinate.
    assert _np.array_equal(LAY["before"], w.net.pos), (
        "asking for the routing grid changed the network")
    assert f"{len(P):,} points" in w.lbl_grid.text(), w.lbl_grid.text()
    # A status line printed just before a solve starts is printed over by
    # that solve within a second, so the reason for the re-grow has to
    # arrive at the END of it. That trap has been paid for once already.
    msg = w.status_text
    assert "grown again to keep the routing grid" in msg, msg
    print(f"  routing grid kept: {len(P):,} points, {len(E):,} edges, "
          f"and the network is unchanged; it said why: "
          f"{msg.split('·')[-1].strip()}")


def s_lay_svg():
    """A layered SVG: one named group per layer, in order, and a layer
    that is off arrives hidden rather than missing."""
    fn = os.path.join(LAY["dir"], "layers.svg")
    A.QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (fn, ""))
    w.export_svg()
    txt = open(fn).read()
    import re
    tops = re.findall(r'^<g (id="[^"]+"[^>]*)>$', txt, re.M)
    names = [t.split('"')[1] for t in tops]
    assert names == ["shape_231f20", "colour_0071bc", "colour_ed1c24",
                     "grid", "network"], names
    assert 'opacity="0.350"' in tops[0], tops[0]
    assert "display" not in tops[0], tops[0]
    print(f"  layered SVG: {names}, {os.path.getsize(fn)//1024} kB")
    # switch the drawing off: the layers stay, hidden
    w.chk_draw_layers.setChecked(False)
    fn2 = os.path.join(LAY["dir"], "hidden.svg")
    A.QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (fn2, ""))
    w.export_svg()
    t2 = open(fn2).read()
    tops2 = re.findall(r'^<g (id="[^"]+"[^>]*)>$', t2, re.M)
    assert [t.split('"')[1] for t in tops2] == names, tops2
    assert all('display="none"' in t for t in tops2[:3]), tops2[:3]
    assert 'display="none"' not in tops2[-1], tops2[-1]
    print("  with the drawing off, its layers are written hidden")
    w.chk_draw_layers.setChecked(True)


def s_lay_svg_colour_map():
    """Thickness and Depth reach the SVG now. Until today `to_svg` wrote
    one stroke on the group, so a shaded network exported flat."""
    w.cb_color.setCurrentText("Thickness")
    fn = os.path.join(LAY["dir"], "shaded.svg")
    A.QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (fn, ""))
    w.export_svg()
    txt = open(fn).read()
    import re
    cols = set(re.findall(r'<line[^>]*stroke="(#[0-9a-f]{6})"', txt))
    assert len(cols) > 20, f"the colour map did not reach the SVG: {cols}"
    print(f"  Thickness exports in {len(cols)} colours "
          f"({w.cb_cmap.currentText()})")
    w.cb_color.setCurrentText("Solid")


def _psd_bytes(path):
    """The structural facts of a PSD, read out of the file itself.

    `psd_tools` reading a file proves nothing about Photoshop: it read
    the broken one of 20 September 2026 perfectly while Photoshop said
    "the file is not compatible with this version of Photoshop". What
    was wrong was two fields psd_tools does not care about, so those two
    fields are read here, by hand, and asserted against what Photoshop
    itself writes.
    """
    import struct
    d = open(path, "rb").read()
    o = 26                                  # past the fixed header
    n = struct.unpack(">I", d[o:o + 4])[0]; o += 4 + n      # colour mode
    n = struct.unpack(">I", d[o:o + 4])[0]; o += 4 + n      # resources
    lm = o
    lm_len = struct.unpack(">I", d[o:o + 4])[0]
    o += 8
    count = struct.unpack(">h", d[o:o + 2])[0]; o += 2
    masks = []
    for _ in range(abs(count)):
        o += 16
        k = struct.unpack(">H", d[o:o + 2])[0]; o += 2 + 6 * k
        o += 12                              # blend, opacity, flags, filler
        ex = struct.unpack(">I", d[o:o + 4])[0]; o += 4
        masks.append(struct.unpack(">I", d[o:o + 4])[0])
        o += ex
    return dict(
        layer_channel_compression=struct.unpack(">H", d[o:o + 2])[0],
        merged_compression=struct.unpack(">H",
                                         d[lm + 4 + lm_len:
                                           lm + 6 + lm_len])[0],
        mask_lengths=masks)


def s_lay_psd():
    """A layered PSD, read back: names, order, opacity, visibility, the
    composite against the PNG of the same picture, and the two bytes
    that decide whether Photoshop will open it at all."""
    from psd_tools import PSDImage
    from PIL import Image
    d = LAY["dir"]
    A.ExportDialog.exec = lambda self: 1
    A.ExportDialog.width_px = lambda self: 700
    A.QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (os.path.join(d, "lay.png"), ""))
    w.export_png()
    A.QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (os.path.join(d, "lay.psd"), ""))
    w.export_psd()
    psd = PSDImage.open(os.path.join(d, "lay.psd"))
    got = [(l.name, l.visible, l.opacity) for l in psd]
    names = [g[0] for g in got]
    assert names == ["shape_231f20", "colour_0071bc", "colour_ed1c24",
                     "grid", "outline", "network"], names
    assert got[0][2] == round(w.k_layer_fill.value() / 100.0 * 255), got[0]
    assert got[3][2] == round(w.k_grid_fill.value() / 100.0 * 255), got[3]
    assert all(g[1] for g in got), got
    png = _np.asarray(Image.open(os.path.join(d, "lay.png")
                                 ).convert("RGB"), int)
    comp = _np.asarray(psd.composite().convert("RGB"), int)
    assert comp.shape[:2] == png.shape[:2], (comp.shape, png.shape)
    diff = _np.abs(png - comp)
    # The two are composited differently: the PNG draws every layer into
    # one buffer, the PSD stacks finished 8-bit layers. So they agree to
    # rounding and nothing more. A REGISTRATION fault would put a black
    # vessel over white paper and show up here as 255.
    assert diff.max() <= 24, (
        f"the PSD composite is not the picture: worst channel {diff.max()}")
    print(f"  PSD: {names}, {os.path.getsize(os.path.join(d, 'lay.psd'))//1024} kB, "
          f"composite differs from the PNG by at most {diff.max()} of 255 "
          f"(mean {diff.mean():.3f})")

    # WHAT PHOTOSHOP ACTUALLY CHECKS. The first version of this export
    # wrote every section ZIP-compressed, because pytoshop's RLE path
    # calls a `packbits` module that is not installed. psd_tools read
    # that file perfectly and so did this test; Photoshop refused it
    # outright. Measured one section at a time, it is the MERGED image
    # section that may not be ZIP. So both are asserted to be 1, RLE,
    # which is what Photoshop itself writes.
    b = _psd_bytes(os.path.join(d, "lay.psd"))
    assert b["merged_compression"] == 1, (
        f"the merged image section is compression "
        f"{b['merged_compression']}, and Photoshop will not open that. "
        f"1 is RLE, which is what Photoshop writes.")
    assert b["layer_channel_compression"] == 1, b
    # pytoshop always writes a 36-byte layer mask whose rectangle is
    # empty and whose default colour is 0, black: "mask the whole layer
    # away". Photoshop writes no mask record at all.
    assert set(b["mask_lengths"]) == {0}, (
        f"a layer carries a mask record ({b['mask_lengths']}); an empty "
        f"one reads as the whole layer masked out")
    print(f"  and the bytes Photoshop checks: compression "
          f"{b['layer_channel_compression']}/{b['merged_compression']} "
          f"(RLE, as Photoshop writes), no layer masks")

    # An INDEPENDENT reader, where there is one. macOS ImageIO is as
    # strict as Photoshop here: it read the broken file's format as psd
    # and then returned <nil> for its size, which is how the fault was
    # found without Photoshop on this machine.
    import shutil
    import subprocess
    if shutil.which("sips"):
        r = subprocess.run(
            ["sips", "-g", "pixelWidth", "-g", "pixelHeight",
             os.path.join(d, "lay.psd")], capture_output=True, text=True)
        vals = dict(
            line.strip().split(": ") for line in r.stdout.splitlines()
            if ": " in line)
        assert vals.get("pixelWidth") == str(png.shape[1]), (
            f"macOS cannot read the PSD's own size: {vals}. That is the "
            f"same refusal Photoshop gives.")
        print(f"  macOS ImageIO reads it too: "
              f"{vals.get('pixelWidth')} x {vals.get('pixelHeight')}")
    # A layer switched off is still IN the file, hidden. That is what
    # makes the PSD useful: Joe gets every piece and decides in Photoshop
    # which of them shows. Turning the box off does not throw the lattice
    # away either, so the layer has something in it.
    w.chk_grid.setChecked(False)
    A.QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (os.path.join(d, "hid.psd"), ""))
    w.export_psd()
    hid = {l.name: l.visible for l in PSDImage.open(os.path.join(d, "hid.psd"))}
    assert hid.get("grid") is False, hid
    assert hid.get("network") is True, hid
    print(f"  with the grid off it is still a layer, hidden: {hid}")
    w.chk_grid.setChecked(True)


def s_lay_preset():
    """The four new controls are in the preset table, and a preset from
    before them turns both layers OFF rather than leaving them as found."""
    got = w.collect()
    for k in ("draw_layers", "layer_fill", "show_grid", "grid_fill"):
        assert k in got, f"{k} is not in the preset"
    assert got["cap_colours"].get("T") and got["cap_colours"].get("G"), (
        got["cap_colours"])
    old = {k: v for k, v in got.items()
           if k not in ("draw_layers", "show_grid")}
    notes = w.apply_params(old)
    assert not notes, notes
    assert not w.chk_draw_layers.isChecked() and not w.chk_grid.isChecked(), (
        "an old preset must not inherit today's layers")
    notes = w.apply_params(got)
    assert not notes, notes
    assert w.chk_draw_layers.isChecked() and w.chk_grid.isChecked()
    print("  four layer settings round-trip; an old preset turns them off")
    w.chk_draw_layers.setChecked(False)
    w.chk_grid.setChecked(False)
    w.load_shape(LUNG)


def s_lay_one_colour():
    """A one-colour drawing has no chips in the Tips box at all, so the
    shape layer falls back to the domain's own mask and a neutral grey.
    Without that, every drawing Joe already has would export with no
    shape layer in it."""
    assert not w.layers, "the lung is a one-colour SVG"
    got = w.picture_layers()
    assert [L["name"] for L in got] == ["shape"], [L["name"] for L in got]
    assert not got[0]["on"], "both boxes are off here"
    rings = w._rings["shape"]
    assert rings and len(_np.vstack(rings)) > 100, rings
    print(f"  a one-colour drawing still gets a shape layer: "
          f"{len(rings)} rings, {len(_np.vstack(rings)):,} points")
    w.cb_grow.setCurrentText("Filling the shape")
    w.load_shape(content("meshes/bean_trunk.obj"))


def s_lay_3d_says_so():
    """A 3D shape has no drawing behind it and its view is drawn as one
    picture, so the Layers box can do nothing. It must SAY so: a control
    greyed out with no reason on screen reads as broken."""
    assert w.is3d == "volume", w.is3d
    assert not w.picture_layers(), "a mesh has no drawing to draw"
    assert w.lattice() is None, "no grid layer in 3D"
    why = w._layers_off()
    assert "flat shapes" in why.lower(), why
    assert w.lbl_grid.text() == why, (w.lbl_grid.text(), why)
    # and the PSD button refuses rather than writing one flat layer
    A.QMessageBox.information = staticmethod(lambda *a, **k: None)
    before = os.listdir(LAY["dir"])
    A.QFileDialog.getSaveFileName = staticmethod(
        lambda *a, **k: (os.path.join(LAY["dir"], "never.psd"), ""))
    w.export_psd()
    assert os.listdir(LAY["dir"]) == before, "a 3D PSD was written anyway"
    print(f"  on a mesh the box says: {why}")
    w.load_shape(LUNG)


steps.extend([s_lay_start, s_lay_colours, s_lay_ignore, s_lay_tufts,
              s_lay_tufts_made, s_lay_grid_off, s_lay_grid_on, s_lay_svg,
              s_lay_svg_colour_map, s_lay_psd, s_lay_preset,
              s_lay_one_colour, s_lay_3d_says_so])


# ----------------------------------------------------------------------
# Tips GROWN IN ROUNDS, feature request 36, 29 September 2026. Unticked
# is the network every version before it grew, exactly; ticked grows the
# tips in rounds; stop at % fed keeps a growth part way; and the box greys
# out, and says why, where the rounds cannot run yet.
# ----------------------------------------------------------------------
GR = {}


def s_grow_start():
    """Unticked, which is how it starts, asks for no growth at all."""
    w.cb_kind_net.setCurrentText("Single trunk")
    w.cb_tips.setCurrentText("Fill the shape")
    assert w.is3d is False, w.is3d
    assert not w.grp_grow.isChecked(), "Grow in rounds must start off"
    assert w.grp_grow.isEnabled(), w._grow_why()
    assert not w.params_for(False).grow, "unticked, yet it asks to grow"
    _grow_now()


def s_grow_on():
    GR["off"] = _fingerprint(w.net_solved)
    assert w.net_solved.grown is None, "scattered tips reported a growth"
    w.grp_grow.setChecked(True)
    assert w.k_gfront.isEnabled(), "ticking the box must wake its dials"
    assert not w.chk_guide.isEnabled(), (
        "follow the draft does nothing to a grown network: grey it")
    p = w.params_for(False)
    assert p.grow and p.grow_front == w.k_gfront.value(), p
    _grow_now()


def s_grow_grew():
    g = w.net_solved.grown
    assert g is not None, "ticked, yet the network was not grown"
    assert g["reason"] == "finished" and g["rounds"] > 3, g
    assert g["fed"] > 0.9, g
    msg = w.status_text
    assert "grown in" in msg and "rounds" in msg, msg
    assert "rounds" in w.lbl_rounds.text(), w.lbl_rounds.text()
    # and it is ON SCREEN. It was first called lbl_grow, which is the 3D
    # tab's "grow (for 3D networks only)" label: the new one replaced it on
    # the window, and the code that hides that label on a flat shape hid
    # this one instead (29 September 2026).
    assert w.lbl_rounds.isVisibleTo(w.grp_grow), "the growth line is hidden"
    assert w.lbl_grow.text() == "Grow", w.lbl_grow.text()
    # the count follows the draft terminals slider, as scattered tips do
    want = w.solve_terms(False)
    assert 0.7 * want < g["tips"] < 1.3 * want, (g["tips"], want)
    grown = _fingerprint(w.net_solved)
    assert grown.shape != GR["off"].shape or not np.array_equal(
        grown, GR["off"]), "ticking the box changed nothing"
    print(f"  grown draft: {g['tips']} tips ({want} asked) in "
          f"{g['rounds']} rounds, {100 * g['fed']:.0f}% fed")
    w.k_gstop.set_value(50.0)
    _grow_now()


def s_grow_part_way():
    """stop at % fed keeps the growth part way, and says so."""
    g = w.net_solved.grown
    assert g["reason"] == "stopped", g
    assert 0.4 < g["fed"] < 0.8, g
    assert "part way" in w.lbl_rounds.text(), w.lbl_rounds.text()
    print(f"  stopped at 50%: {g['tips']} tips, {100 * g['fed']:.0f}% fed")
    w.k_gstop.set_value(100.0)
    w.k_gfront.set_value(1.0)
    _grow_now()


def s_grow_fingered():
    g = w.net_solved.grown
    assert g["reason"] == "finished" and g["front"] == 1.0, g
    print(f"  fingered: {g['tips']} tips in {g['rounds']} rounds")
    w.k_gfront.set_value(0.0)
    w.grp_grow.setChecked(False)
    _grow_now()


def s_grow_off_again():
    """Unticked again gives back EXACTLY the network it gave before the box
    was ever ticked: off runs the code that ran before it existed."""
    now = _fingerprint(w.net_solved)
    assert now.shape == GR["off"].shape and np.array_equal(now, GR["off"]), (
        "unticking did not give back the scattered network")
    assert w.net_solved.grown is None
    assert w.chk_guide.isEnabled(), "unticked, follow the draft is back"
    print("  unticked: the scattered network back, bit for bit")


def s_grow_greys():
    """Where the rounds cannot run, the box greys out and SAYS why, and a
    solve asks for no growth, whatever the tick says."""
    w.grp_grow.setChecked(True)
    w.cb_kind_net.setCurrentText("Artery and vein")
    assert not w.grp_grow.isEnabled() and not w.grow_on()
    assert "one trunk" in w.lbl_rounds.text().lower(), w.lbl_rounds.text()
    w.cb_kind_net.setCurrentText("Single trunk")
    assert w.grp_grow.isEnabled() and w.grow_on()
    w.cb_tips.setCurrentText("The shape outline")
    assert not w.grp_grow.isEnabled() and not w.grow_on()
    assert "fill the shape" in w.lbl_rounds.text().lower(), w.lbl_rounds.text()
    assert not w.params_for(False).grow
    w.cb_tips.setCurrentText("Fill the shape")
    # 3D, without the cost of loading a mesh: the rule is the panel's
    was = w.is3d
    w.is3d = "volume"
    try:
        w._sync_grow()
        assert not w.grp_grow.isEnabled()
        assert "flat shapes" in w.lbl_rounds.text().lower(), w.lbl_rounds.text()
    finally:
        w.is3d = was
        w._sync_grow()
    assert w.grp_grow.isEnabled()
    print("  greys out, and says why, for artery and vein, a tips target "
          "and a 3D shape")
    w.grp_grow.setChecked(False)
    _grow_now()


def s_grow_preset():
    """A preset carries the box and its three dials; one from before the
    box existed loads with it OFF, which is how it was grown; and a preset
    that ticks it leaves the dials usable, though its tick was set with the
    signals blocked."""
    w.grp_grow.setChecked(True)
    w.k_gfront.set_value(0.7)
    w.k_gstep.set_value(3.0)
    d = w.collect()
    assert d["grow_rounds"] is True and abs(d["grow_front"] - 0.7) < 1e-9, d
    old = {k: v for k, v in d.items() if not k.startswith("grow_")}
    assert not w.apply_params(old)
    assert not w.grp_grow.isChecked(), "an old preset must load with it off"
    assert not w.apply_params(d)
    assert w.grp_grow.isChecked(), "the preset's tick did not load"
    assert abs(w.k_gfront.value() - 0.7) < 1e-9, w.k_gfront.value()
    assert abs(w.k_gstep.value() - 3.0) < 1e-9, w.k_gstep.value()
    assert w.k_gfront.isEnabled(), "loaded ticked, yet its dials are greyed"
    w.grp_grow.setChecked(False)
    w.k_gfront.set_value(0.0)
    w.k_gstep.set_value(2.0)
    print("  a preset carries it; an old one loads with it off")
    _grow_now()


steps.extend([s_grow_start, s_grow_on, s_grow_grew, s_grow_part_way,
              s_grow_fingered, s_grow_off_again, s_grow_greys,
              s_grow_preset])



# SMOKE_FROM=s_parity_panel starts the run at that step, for working on
# one part without waiting through the rest. A full run is still the one
# that counts: say which was run.
if os.environ.get("SMOKE_FROM"):
    names = [f.__name__ for f in steps]
    steps[:] = steps[names.index(os.environ["SMOKE_FROM"]):]
    print(f"(starting at {os.environ['SMOKE_FROM']}: {len(steps)} steps)")

t = QTimer(); t.timeout.connect(idle); t.start(200)
# A wall-clock cap, so a hung test fails rather than running for ever.
# It was 300_000, which is about what a complete run takes on an idle M4
# Pro, so it had no headroom at all: with Photoshop and a browser open the
# run truncated and reported it as a failure. 15 minutes still catches a
# hang and stops measuring the machine.
QTimer.singleShot(900_000, app.quit)
app.exec()
_slow = sorted(state["cost"], reverse=True)[:6]
print(f"\nran {state['i']} of {len(steps)} steps in "
      f"{time.time() - state['began']:.0f}s. Slowest: "
      + ", ".join(f"{n} {t:.0f}s" for t, n in _slow))
if state["failed"]:
    print(f"\nFAILED in {state['failed']}")
    sys.exit(1)
if state["i"] < len(steps):
    print(f"\nFAILED: only {state['i']} of {len(steps)} steps ran in "
          f"{time.time() - state['began']:.0f}s. NOTHING ASSERTED: this is "
          f"the wall-clock cap, so it measures the machine as well as the "
          f"code. Check the slowest steps below, and time the same test at "
          f"the previous commit before believing it is a regression.")
    sys.exit(1)
print("\nALL PASS")
