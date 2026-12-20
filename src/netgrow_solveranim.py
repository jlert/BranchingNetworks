"""
netgrow_solveranim.py

The solver's own passes, as an animation. Feature request 32.

`netgrow_anim.py` animates a network that is already finished: it reveals
it in growth order and, since request 30, bends each branch into place as
it matures. This module animates something else entirely, and it happens
before any of that. The 24 reinforcement passes ARE the network finding
its form, from a starburst in which every terminal runs its own way home
to a tree in which they travel together, and that is what you watch here.

**Why it does not flicker.** Consecutive passes have different topology,
so branches jump, and animating the branches directly reads as noise.
The way through is that every terminal has a path home in EVERY pass. So
this morphs TERMINAL PATHS, not branches: each terminal's route to the
root is resampled to a fixed number of points by arc length, which makes
it the same object in every pass, and interpolating between passes then
slides the paths together. The bundling appears as paths gathering, which
is the optimisation itself made visible.

**Thickness is free.** Every path is drawn as one thin translucent line,
so where many of them coincide the ink accumulates, and the trunk is dark
simply because a thousand paths run along it. Nothing computes a width.

**The clock is not the pass number.** Measured on the lung, the first
pass-to-pass transition carries 52.7% of all the movement and the last
ten carry 0.4%, so an even clock is over in a second and then holds still
for twenty. `motion_clock` samples evenly along CUMULATIVE movement
instead, which gives constant apparent speed and spends the frames where
the solver is actually doing something. An artery and a vein need it far
less, because the two trees renegotiate for the whole run: there the
first transition carries only about 13%.

**Nothing here changes a network.** The engines are asked for their
per-pass arrays through callbacks that already existed (`on_iter` for a
single trunk) or that were added beside them without touching anything
(`on_pass` in netgrow_cap2). The animation is a picture of a solve, not a
different solve.

Flat shapes only, like netgrow_anim. The paths are drawn in x and y.
"""

import os

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.collections import LineCollection

# One way of making a small frame for both animations, for the same
# reason the figure size, the dpi and the hold are shared: two previews
# of one thing that disagree is a fault this project has paid for.
from netgrow_anim import frame_rgb

SAMPLES = 96          # points per terminal path, after arc-length resampling


# ----------------------------------------------------------------------
# capture: the per-pass arrays, from either engine
# ----------------------------------------------------------------------
class PassRecorder:
    """Collects what each reinforcement pass produced.

    One recorder serves both engines. For a single trunk it is handed to
    `netgrow.build` as `on_iter`, which has reported (it, parent, flow)
    since long before this existed. For an artery and a vein it is handed
    to `netgrow_cap2.build_pair` as `on_pass`, which reports both trees
    and the lobule tips.

    Either way the indices are into the ROUTING LATTICE, so the build
    must also run with `keep_lattice=True` or there is nothing to look
    the positions up in.
    """

    def __init__(self):
        # The PARENT array per pass is the animation; the flows are not.
        # Only the last pass's flows are ever read, to say which nodes
        # were terminals and which lobules ended up carrying anything, so
        # keeping all of them would be 24 float64 arrays to use two. On a
        # 320,000-point solve that is 123 MB of nothing.
        self.single = []      # [parent, ...]
        self.pair = []        # [(parA, parV), ...]
        self.flow = None      # the LAST pass's, single trunk
        self.flowA = None     # ... and for a pair
        self.flowV = None
        self.tipA = None
        self.tipV = None

    # netgrow.build(on_iter=...)
    def on_iter(self, it, parent, flow):
        self.single.append(np.asarray(parent).copy())
        self.flow = np.asarray(flow).copy()

    # netgrow_cap2.build_pair(on_pass=...)
    def on_pass(self, it, parA, flowA, parV, flowV, tipA, tipV):
        self.pair.append((np.asarray(parA).copy(), np.asarray(parV).copy()))
        self.flowA = np.asarray(flowA).copy()
        self.flowV = np.asarray(flowV).copy()
        self.tipA = np.asarray(tipA).copy()
        self.tipV = np.asarray(tipV).copy()

    @property
    def n_passes(self):
        return len(self.pair) if self.pair else len(self.single)

    def empty(self):
        return self.n_passes == 0


def terminals_from(parent, flow):
    """Which nodes introduced flow of their own, from one pass's arrays.

    A terminal is a node carrying more than its children bring it. That
    is the same recovery `netgrow_anim.growth_frames` makes, and it is
    used here so a single-trunk capture needs nothing from the engine
    beyond the callback that was already there. Not every terminal is a
    leaf: about a third sit mid-branch as pass-through points, and
    counting leaves instead loses them.
    """
    parent = np.asarray(parent)
    flow = np.asarray(flow, float)
    src = flow.copy()
    w = np.where(parent >= 0)[0]
    np.subtract.at(src, parent[w], flow[w])
    return np.where((src > 1e-9) & (parent >= 0))[0]


# ----------------------------------------------------------------------
# paths
# ----------------------------------------------------------------------
def _resample(path, k):
    """A polyline at k points evenly spaced along its own length."""
    d = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    if d[-1] <= 0:
        return np.repeat(path[:1], k, axis=0)
    s = np.linspace(0.0, d[-1], k)
    return np.stack([np.interp(s, d, path[:, j]) for j in range(2)], axis=1)


def paths_for(pts, parent, terms, k=SAMPLES):
    """Every terminal's route home, each resampled to k points.

    Returns (len(terms), k, 2). Resampling by arc length is what makes a
    path the SAME object from pass to pass even though the number of
    lattice nodes on it changes, and that is the whole reason this can be
    interpolated at all.
    """
    pts = np.asarray(pts, float)[:, :2]
    parent = np.asarray(parent)
    out = np.empty((len(terms), k, 2))
    for i, t in enumerate(terms):
        chain, v = [], int(t)
        while v >= 0:
            chain.append(v)
            v = int(parent[v])
        out[i] = (_resample(pts[np.array(chain)], k) if len(chain) > 1
                  else np.repeat(pts[int(t):int(t) + 1], k, axis=0))
    return out


class PathSource:
    """Terminal paths per pass, built on demand and cached a few at a time.

    Materialising every pass at once is what the prototype did, and it
    does not scale: the array is passes x terminals x samples x 2, so a
    24-pass solve at 20,000 tips is 737 MB in float64, and an artery and
    a vein is twice that. This builds a pass when it is asked for and
    keeps only the last few, which bounds the memory at a couple of
    passes however long the solve was. float32 halves what is left; the
    paths are drawn at a few hundred pixels per unit, so the seventh
    decimal place was never going to show.

    One source serves both engines. `groups` is one entry per tree, so a
    single trunk has one and an artery and a vein have two, and
    everything downstream walks that list rather than asking which kind
    of network this is.
    """

    CACHE = 3

    def __init__(self, pts, rec, k=SAMPLES):
        self.pts = np.asarray(pts, float)[:, :2]
        self.k = k
        self.pair = bool(rec.pair)
        self._cache = {}
        self._order = []
        if rec.pair:
            # A lobule whose tip never drew flow is dropped: with the
            # trunk exclusion zone on, a lobule can be refused part way
            # through the run, and drawing its path anyway would show a
            # route nothing travels.
            self.groups = [
                ([a for a, _v in rec.pair],
                 rec.tipA[rec.flowA[rec.tipA] > 0]),
                ([v for _a, v in rec.pair],
                 rec.tipV[rec.flowV[rec.tipV] > 0]),
            ]
        else:
            self.groups = [(list(rec.single),
                            terminals_from(rec.single[-1], rec.flow))]
        self.n_pass = len(self.groups[0][0])
        self.n_paths = [len(terms) for _, terms in self.groups]

    def at(self, i):
        """The path set of every tree at pass i, as a list of arrays."""
        i = int(np.clip(i, 0, self.n_pass - 1))
        hit = self._cache.get(i)
        if hit is None:
            hit = [paths_for(self.pts, pars[i], terms,
                             self.k).astype(np.float32)
                   for pars, terms in self.groups]
            self._cache[i] = hit
            self._order.append(i)
            while len(self._order) > self.CACHE:
                self._cache.pop(self._order.pop(0), None)
        return hit

    def lerp(self, u):
        """Every tree's paths at fractional pass index u."""
        if self.n_pass < 2:
            return self.at(0)
        j = int(min(max(int(np.floor(u)), 0), self.n_pass - 2))
        f = float(u) - j
        if f <= 0.0:
            return self.at(j)
        a, b = self.at(j), self.at(j + 1)
        return [x * (1.0 - f) + y * f for x, y in zip(a, b)]

    def empty(self):
        return all(n == 0 for n in self.n_paths)


# ----------------------------------------------------------------------
# the clock
# ----------------------------------------------------------------------
def motion_clock(source, n_frames, even=False, sample=600, rng_seed=0):
    """Fractional pass index per frame, paced by how much actually moves.

    Measured on the lung, an even clock spends most of its frames on
    passes where nothing changes: the first transition alone carries
    52.7% of all the movement and the last ten carry 0.4%. Sampling
    evenly along CUMULATIVE movement gives constant apparent speed
    instead. An artery and a vein need it much less, because the two
    trees renegotiate for the whole run and the first transition carries
    about 13%, but it does no harm there.

    Both trees are paced TOGETHER, or one would be followed and the
    other dragged along.

    sample caps how many paths per tree the movement is measured on. A
    mean over a few hundred is the same number as a mean over twenty
    thousand, and it is what keeps measuring the pacing from costing as
    much as the render.

    even=True gives the plain pass-number clock, which is the honest
    thing to offer as an option: it is what "pass 7 of 24" really means.
    """
    n_pass = source.n_pass
    if n_frames < 2 or n_pass < 2:
        return np.zeros(max(n_frames, 1))
    if even:
        return np.linspace(0.0, n_pass - 1, n_frames)

    rng = np.random.default_rng(rng_seed)
    pick = [None if n <= sample else rng.choice(n, size=sample, replace=False)
            for n in source.n_paths]

    def take(i):
        return [P if q is None else P[q] for P, q in zip(source.at(i), pick)]

    step = np.zeros(n_pass - 1)
    prev = take(0)
    for i in range(1, n_pass):
        cur = take(i)
        tot = 0.0
        for a, b in zip(prev, cur):
            if len(a):
                tot += float(np.linalg.norm(b - a, axis=2).mean())
        step[i - 1] = tot
        prev = cur
    if step.sum() <= 0:
        return np.linspace(0.0, n_pass - 1, n_frames)
    cum = np.r_[0.0, np.cumsum(step)]
    return np.interp(np.linspace(0.0, cum[-1], n_frames), cum,
                     np.arange(n_pass))


def as_segments(P):
    """A path set as the (n, 2, 2) LineCollection wants it."""
    if len(P) == 0:
        return np.zeros((0, 2, 2))
    return np.concatenate([np.stack([q[:-1], q[1:]], axis=1) for q in P])


# ----------------------------------------------------------------------
# render
# ----------------------------------------------------------------------
def render_passes(rec, pts, domain, view_box, dest, kind="png_seq",
                  n_frames=90, width_px=1600, fps=18, hold=12,
                  even_clock=False, ink=0.10, line_pt=0.5, outline=True,
                  color="black", colorA="#c0392b", colorV="#2471a3",
                  preview=None, preview_px=0,
                  progress=None, cancel=None):
    """Write the solver animation. kind is 'png_seq', 'gif' or 'preview'.

    The same contract as netgrow_anim.render_growth, and deliberately the
    same conventions down to the figure size, the dpi, the palette and
    how the hold is done, because two exports of one thing that disagree
    is a fault this project has paid for before.

    png_seq: dest is a folder; frames land in it as frame_0001.png onwards.
    gif:     dest is a .gif file.
    preview: nothing is written; the figure is built at `preview_px` and
             each frame goes to `preview` instead. Feature request 38,
             and the same contract as netgrow_anim.render_growth down to
             the argument names.

    preview   a callable taking (frame number, total, RGB array), or
              None. Given one with png_seq or gif, the file is written
              as before and the frames are handed over small as well, so
              the animation can be watched while it is made.
    preview_px  how wide those small frames are.

    ink       how dark ONE path is drawn. The picture is built by
              accumulation, so this and the terminal count together set
              the contrast: a denser network wants less ink per path.
    line_pt   how wide one path is, in points.
    even_clock  pace by pass NUMBER instead of by how much moves. See
              motion_clock for why the default is not that.

    Returns the number of frames written.
    """
    lo, hi = view_box
    aspect = float((hi[1] - lo[1]) / (hi[0] - lo[0]))
    base_in = 8.0
    watching = kind == "preview"
    if watching:
        width_px = max(int(preview_px or width_px), 120)
    dpi = width_px / base_in
    live = preview is not None and (watching or preview_px > 0)

    source = PathSource(pts, rec)
    if source.empty():
        raise ValueError("the solve produced no terminal paths to animate")
    colours = [colorA, colorV] if source.pair else [color]

    # The clock is measured first, over a sample, so the frames can then
    # be walked in order and the path cache never has to hold more than
    # the two passes a frame sits between.
    clock = motion_clock(source, n_frames, even=even_clock)
    alpha = float(np.clip(ink, 0.01, 1.0))

    gif_frames, gif_durs = [], []
    if kind == "png_seq":
        os.makedirs(dest, exist_ok=True)

    fig = Figure(figsize=(base_in, base_in * aspect), dpi=dpi)
    FigureCanvasAgg(fig)
    ax = fig.add_axes([0, 0, 1, 1])
    total = len(clock) + (0 if watching else hold)
    last = None
    written = 0
    try:
        for i, u in enumerate(clock):
            if cancel is not None and cancel():
                break
            ax.clear()
            for P, col in zip(source.lerp(u), colours):
                if len(P) == 0:
                    continue
                ax.add_collection(LineCollection(
                    as_segments(P), colors=col, linewidths=line_pt,
                    alpha=alpha, capstyle="round", joinstyle="round"))
            if outline:
                domain.outline(ax)
            ax.set_xlim(lo[0], hi[0])
            ax.set_ylim(lo[1], hi[1])
            ax.set_aspect("equal")
            ax.set_axis_off()

            if watching:
                fig.canvas.draw()
                preview(i + 1, total,
                        np.asarray(fig.canvas.buffer_rgba())[..., :3].copy())
            elif kind == "gif":
                from PIL import Image
                fig.canvas.draw()
                buf = np.asarray(fig.canvas.buffer_rgba())[..., :3]
                gif_frames.append(Image.fromarray(buf).convert(
                    "P", palette=Image.Palette.ADAPTIVE, colors=128))
                gif_durs.append(int(round(1000.0 / max(fps, 1))))
                # after the frame is taken: `buf` is a view of the canvas
                # and frame_rgb draws the figure again over it
                if live:
                    preview(i + 1, total, frame_rgb(fig, preview_px))
            else:
                if live:
                    preview(i + 1, total, frame_rgb(fig, preview_px))
                fig.savefig(os.path.join(dest, f"frame_{i + 1:04d}.png"),
                            dpi=dpi, facecolor="white")
                last = i + 1
            written += 1
            if progress is not None:
                progress(written, total)

        if watching:
            pass            # the player holds its own last frame
        elif kind == "gif":
            if gif_durs and hold:
                gif_durs[-1] += int(round(1000.0 * hold / max(fps, 1)))
                written += hold
                if progress is not None:
                    progress(written, total)
        else:
            for h in range(hold):
                if cancel is not None and cancel():
                    break
                fig.savefig(
                    os.path.join(dest, f"frame_{(last or 0) + h + 1:04d}.png"),
                    dpi=dpi, facecolor="white")
                written += 1
                if progress is not None:
                    progress(written, total)
    finally:
        if kind == "gif" and gif_frames:
            gif_frames[0].save(dest, save_all=True,
                               append_images=gif_frames[1:],
                               duration=gif_durs, loop=0, disposal=2,
                               optimize=True)
    return written


def describe(rec, n_frames):
    """One line for the status bar: what the clock had to correct."""
    n = rec.n_passes
    if n < 2:
        return f"{n} pass captured"
    kind = "artery and vein" if rec.pair else "single trunk"
    return f"{n} solver passes, {kind}, over {n_frames} frames"
