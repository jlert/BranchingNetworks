"""
netgrow.py

Volume-filling branching networks, 2D. The parameterized library version of
the method worked out in grow_2d_paths.py.

Method, in one paragraph: fill the shape with evenly spaced points, connect
them into a graph of short edges, then run Dijkstra from the root so every
point has a cheapest path home. Branches are the edges many paths share, and
the number of paths sharing an edge IS the flow, so vessel radius follows
for free (Murray: r = Q^(1/3)). Then make well-used edges cheaper and solve
again, repeatedly, so flow bundles into trunks. Finally split any 3- and
4-way node into Y forks and settle each junction at its Murray-weighted
balance point. This is Blender's "Shortest Edge Paths" / Houdini's "Find
Shortest Path" technique, married to the flow physics of Zhang & Lorente
(Sci Rep 2023), "The growth of capillary networks by branching for maximum
fluid access".

Everything stays strictly inside the shape:
  - The growth region is the drawn shape inset by a couple of pixels, so
    stroked vessels do not spill ink across the outline.
  - Inlets are guaranteed along the boundary, so the outermost tips conform
    to the edge the way the paper's figures do.
  - A root given outside the shape is snapped to the nearest inside point.

Getting a trunk: set stem_len > 0. A straight run of that length is laid
INSIDE the shape from the root (aimed at the domain's deep interior, or
along stem_dir), all flow is forced to leave the root through it, and its
edges are made cheap so the flow stays gathered along it. Side branches
join it along its length. The root can be on the edge or in the middle.
With stem_len = 0 the trunk comes only from the bundling behavior, which
works well when the root is on the edge (that is the paper's setup).

The two style knobs:
  bundle  1.0 = river/fan look (many parallel channels, no merging reward)
          0.67 = Murray's law, the vascular look
          lower = fewer, heavier trunks
  trunk   0.0 = bundling is uniform at every scale
          higher = big vessels merge harder than small ones, so the flow
          gathers into dominant channels near the root while the periphery
          stays feathery.

Shape and density are images:
  MaskDomain("organ.png")        fill anything you can draw
  cost_image="density.png"       dark paints cheap, so vessels crowd there

Outputs: matplotlib rendering (color by depth or thickness) and SVG for
Illustrator.

Dependencies: numpy, scipy, matplotlib, pillow.
"""

from dataclasses import dataclass

import numpy as np
from scipy.spatial import Delaunay, cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.colors import to_hex, to_rgba


# ----------------------------------------------------------------------
# Parameters
# ----------------------------------------------------------------------
@dataclass
class Params:
    # density
    spacing: float = 0.010        # routing-graph detail, in domain widths
    inlet_spacing: float = 0.030  # spacing of the points that draw flow

    # style
    bundle: float = 0.85          # 1.0 fan/river ... 0.5 heavy trunks
    trunk: float = 0.30           # 0 uniform ... 0.6 strong single trunk
    noise_amp: float = 1.0        # organic wander; 0 gives a radial fan
    murray: float = 3.0           # r = Q^(1/murray); 3 vessels, 2 trees

    # Terminal flow variability (Karch et al. 1999). Every terminal draws
    # the SAME unit of flow at 0, which is what every version until now
    # did. Above 0 the terminals are given log-normal weights with sigma
    # = this and mean exactly 1, so the total flow, and with it the trunk
    # radius and the bundling normaliser, are unchanged.
    #
    # It belongs here rather than in a post-pass because `source` feeds
    # `flow`, `flow` feeds `q`, and `q` is inside the cost that every one
    # of the 24 passes renegotiates. That is the same reason the rules
    # imposed AFTER the solve were all rejected: this one is not imposed,
    # it is bid for.
    #
    # What it buys is BRANCH ASYMMETRY, which is the one thing a network
    # of equal sinks cannot have. All measured on the lung at 4,762 tips
    # with the branch-order rule at 3.0, which is where the network
    # matches published anatomy. One condition for every column, because
    # both of these numbers move with the hierarchy setting too and
    # tables taken at different settings cannot be compared:
    #
    #   flow_var   median fork   under 0.15     Rb     Rl     Rd
    #       0.0       0.500        12.2%      2.98   1.56   1.56
    #       0.8       0.290        26.4%      2.77   1.48   1.53
    #       1.6       0.173        46.3%      2.79   1.45   1.62
    #
    # So the fork ratio nearly halves and halves again, which is the
    # point, while the Horton ratios drift slightly AWAY from published,
    # which is the price. Local lopsidedness and the order statistics are
    # close to independent, not free. What actually DRIVES the order
    # statistics is `join_strength`; see `morphometry`.
    flow_var: float = 0.0

    # trunk stem (inside the shape, starting at the root)
    stem_len: float = 0.0         # trunk length, in domain widths; 0 = off
    stem_pull: float = 0.35       # stem edge cost discount; lower = firmer
    stem_wiggle: float = 20.0     # trunk meander, in degrees; 0 = straight
    stem_bare: float = 0.30       # first fraction of trunk with no branches
    stem_join_penalty: float = 3.0  # toll for joining the trunk mid-course;
                                    # big limbs can pay it, tiny twigs cannot

    # Trunk exclusion zone, round the STEM only (see StemZone). Half widths
    # in domain widths: `stem_clear` where the trunk carries all the flow,
    # `stem_clear_tip` where a vessel carries one tip's worth, and between
    # them by the drawing's width law. 0 is off, and off runs exactly the
    # code that ran before it existed. The app works these out from the
    # trunk width and tip width it draws, times the zone slider.
    stem_clear: float = 0.0
    stem_clear_tip: float = 0.0
    stem_clear_price: float = 4.0   # travel inside costs 1 + this

    # branch-order hierarchy: a branch may join a vessel only if it is at
    # least 1/join_ratio of that vessel's flow. This is what stops twigs
    # sprouting off trunks and big limbs. 0 turns it off.
    # Flow ratio 8 is a radius ratio of 2x, ratio 27 is 3x, ratio 64 is 4x.
    join_ratio: float = 0.0
    join_strength: float = 1.6    # how hard the rule is enforced

    # Fractal wiggle. 0 leaves every vessel as wiggly as every other,
    # which is what versions up to now did. Above 0 a vessel is pulled
    # onto its OWN course, ignoring the side branches hanging off it, by
    # an amount that rises with its size: a trunk runs nearly straight
    # through its forks while a twig keeps wandering.
    #
    # Measured on the lung, turning per unit length relative to the
    # thinnest vessels:
    #                     off     1.0
    #     1.0-1.5x       1.00    1.00
    #     1.5-2.5x       1.40    0.73
    #     2.5-4.0x       0.92    0.43
    #     4.0-7.0x       0.86    0.25
    #     7x and up      0.24    0.14
    # Off, the wiggle is flat and the mid-size vessels are the worst.
    # On, every doubling of radius roughly halves it.
    #
    # There is no ceiling at 1. Above it the per-step strength is held and
    # the number of passes grows, so the big vessels keep straightening
    # while the taper is preserved and the twigs still never move.
    straighten: float = 0.0

    # How strongly a dense render follows a draft it was given. 0 ignores
    # the draft entirely, which is what every version until now did and is
    # why a final looked like a different network. 1 starts the fine solve
    # already believing the draft's traffic, so it refines that layout
    # instead of finding its own. It is a starting point, not a
    # constraint: every pass is free to renegotiate it.
    #
    # Measured on the lung, how far a dense render's big vessels sit from
    # the draft's, in draft tip spacings:
    #                    off     on
    #     4,500 tips    0.35   0.13
    #    45,000 tips    0.25   0.13
    # It costs no extra time.
    #
    # It does NOT work for the two-trunk networks in netgrow_cap2, where
    # it measured worse: 1.24 unguided against 2.25 guided at 20,000
    # terminals. Two trees competing for the same ground have many
    # near-equal arrangements, and biasing the start only tips the
    # competition into a different one. The app disables it there.
    guide_strength: float = 1.0

    # boundary conformance
    boundary_inlets: bool = True  # guarantee tips along the outline

    # solver
    iters: int = 24
    damp: float = 0.55
    binarize: bool = True         # split 3+ way nodes into Y forks

    # point scattering. False keeps the original Poisson-disk sampler and
    # reproduces every image made so far exactly. True uses the jittered
    # lattice below, which is far faster and gives a network that differs
    # about as much as a draft differs from its final.
    fast_sample: bool = False

    # lattice shape and how far each point is nudged off it. Only used when
    # fast_sample is on. jitter 0 leaves the lattice perfectly regular, so
    # the branches inherit its symmetry: hexagonal reads as a fern or
    # feather, square as weaving or hatching. 0.33 looks fully organic.
    lattice: str = "hex"          # "hex" or "square"
    jitter: float = 0.33

    # seeds
    seed: int = 3
    noise_seed: int = 11

    # Keep the routing lattice on the finished network, as
    # net.lattice = {"pts": ..., "edges": ...}. Off, the points and the
    # edges are dropped the moment the solve ends, which is what every
    # version until now did: the network kept only n_points, a count.
    #
    # It changes NOTHING about the network. It is memory, not behaviour,
    # and it is a flag rather than always-on because the lattice is the
    # biggest array in the room: 3D Delaunay gives each point 15.2
    # neighbours, so a 320,000-point solve is about 2.4 million edges,
    # around 40 MB, held for as long as the network is.
    keep_lattice: bool = False

    # Tips GROWN IN ROUNDS of demand (feature request 36, 29 September
    # 2026), instead of scattered before the solve. Off is what every
    # version until now did, and off runs exactly the code that ran before
    # this existed. On, the tissue calls for vessels and stops calling once
    # it is fed, one round at a time; see netgrow_demand. Flat shapes,
    # single trunk and no tips target only, for now: `build` says so on
    # the network (`grow_skipped`) rather than refusing.
    grow: bool = False
    grow_front: float = 0.0     # 0 an even front ... 1 a fingered one
    grow_step: float = 2.0      # how far a round sprouts past the fed
                                # edge, in feeding radii
    grow_stop: float = 100.0    # stop once this % of the shape is fed


# ----------------------------------------------------------------------
# Domains. The API: bounds, contains, inside_point, default_root,
# snap_inside, boundary_points, outline. `contains` tests the growth
# region, which is the drawn shape inset slightly so that stroked vessels
# stay visually inside the outline.
# ----------------------------------------------------------------------
class CircleDomain:
    def __init__(self, radius=1.0, center=(0.0, 0.0), inset=0.008):
        self.R = float(radius)
        self.c = np.asarray(center, float)
        self.Ri = self.R * (1.0 - inset)     # growth region radius

    def bounds(self):
        return self.c - self.R, self.c + self.R

    def contains(self, pts):
        # The tolerance is not fussiness. `boundary_points` builds each rim
        # point as Ri times a unit vector, and that lands one unit in the
        # last place of a float ABOVE Ri about as often as below: measured,
        # 9 of 116 rim points on the default circle, by 1.1e-16. Every one
        # of those counted as the network leaving the shape, so the circle
        # has always reported 9 to 13 segments outside while the lung
        # reported none, and nothing ever looked. Widening the test rather
        # than moving the points leaves every coordinate untouched.
        pts = np.atleast_2d(pts)
        return np.linalg.norm(pts - self.c, axis=1) <= self.Ri * (1 + 1e-12)

    def inside_point(self):
        return self.c.copy()

    def shape_bounds(self):
        return self.c - self.R, self.c + self.R

    def default_root(self):
        return self.c + np.array([0.0, self.Ri])     # on the top edge

    def snap_inside(self, p):
        p = np.asarray(p, float)
        v = p - self.c
        r = np.linalg.norm(v)
        if r <= self.Ri:
            return p
        return self.c + v * (self.Ri / r)

    def boundary_points(self, spacing):
        rb = self.Ri
        n = max(int(np.ceil(2 * np.pi * rb / spacing)), 8)
        t = np.linspace(0, 2 * np.pi, n, endpoint=False)
        return self.c + rb * np.stack([np.cos(t), np.sin(t)], axis=1)

    def outline(self, ax, **kw):
        t = np.linspace(0, 2 * np.pi, 240)
        ax.plot(self.c[0] + self.R * np.cos(t), self.c[1] + self.R * np.sin(t),
                **{"color": "0.78", "lw": 1.0, "ls": (0, (4, 3)),
                   "zorder": 0, **kw})


class BallDomain:
    """CircleDomain one dimension up: the inside of a sphere.

    Not the volume feature, which reads a real mesh. This is the fixture
    the plane has in CircleDomain, so that the widened solver can be run
    and measured in three dimensions without a file on disk, and so that
    the 3D samplers have something to be checked against.

    `outline` draws the silhouette circle, so a 3D network can be dropped
    onto a flat matplotlib axes by any projection and still read.
    """

    def __init__(self, radius=1.0, center=(0.0, 0.0, 0.0), inset=0.008):
        self.R = float(radius)
        self.c = np.asarray(center, float)
        self.Ri = self.R * (1.0 - inset)

    def bounds(self):
        return self.c - self.R, self.c + self.R

    def contains(self, pts):
        # see CircleDomain.contains for why the tolerance is here
        pts = np.atleast_2d(pts)
        return np.linalg.norm(pts - self.c, axis=1) <= self.Ri * (1 + 1e-12)

    def contains_one(self, x, y, z):
        d = np.array([x, y, z]) - self.c
        return float(d @ d) <= (self.Ri * (1 + 1e-12)) ** 2

    def inside_point(self):
        return self.c.copy()

    def shape_bounds(self):
        return self.c - self.R, self.c + self.R

    def default_root(self):
        return self.c + np.array([0.0, self.Ri, 0.0])

    def snap_inside(self, p):
        p = np.asarray(p, float)
        v = p - self.c
        r = np.linalg.norm(v)
        if r <= self.Ri:
            return p
        return self.c + v * (self.Ri / r)

    def boundary_points(self, spacing):
        """Roughly even points on the sphere, by the Fibonacci spiral. The
        circle can space its rim exactly; a sphere cannot, and the spiral
        is the standard answer that needs no iteration.

        A point built as Ri times a unit vector lands one unit in the last
        place of a float ABOVE Ri about as often as below. Measured on the
        ball at draft density, 25 of 333 terminals came out 1.1e-16
        outside their own shape and `outside_count` counted every one. The
        plane was not getting away with it either: the circle has always
        put 9 of its 116 rim points out by the same 1.1e-16. `contains`
        carries the tolerance for both now, so the points themselves are
        left exactly where the arithmetic puts them.
        """
        n = max(int(np.ceil(4 * np.pi * self.Ri ** 2 / spacing ** 2)), 12)
        i = np.arange(n) + 0.5
        z = 1.0 - 2.0 * i / n
        rho = np.sqrt(np.maximum(1.0 - z * z, 0.0))
        th = np.pi * (1.0 + 5.0 ** 0.5) * i
        return self.c + self.Ri * np.stack(
            [rho * np.cos(th), rho * np.sin(th), z], axis=1)

    def outline(self, ax, **kw):
        t = np.linspace(0, 2 * np.pi, 240)
        ax.plot(self.c[0] + self.R * np.cos(t), self.c[1] + self.R * np.sin(t),
                **{"color": "0.78", "lw": 1.0, "ls": (0, (4, 3)),
                   "zorder": 0, **kw})


def render_svg(svg_file, out_png, px_width):
    """Draw an SVG file into a PNG `px_width` pixels across, on white.

    With rsvg-convert (brew install librsvg) when it is installed, exactly
    as every network grown here before 20 December 2026 was read, so
    nothing changes where it is. Without it, with Qt's own SVG renderer,
    which comes with PyQt6: the downloadable Mac app has no Homebrew, and
    neither do most people. Measured on every shape that ships with the
    app, the two agree to within a pixel's antialiasing on the edge
    (`archive/demos_and_measurements/svg_reader/`).
    """
    import shutil
    import subprocess

    exe = shutil.which("rsvg-convert")
    if exe is not None:
        subprocess.run([exe, "-w", str(int(px_width)), "-b", "white",
                        "-o", str(out_png), str(svg_file)], check=True)
        return out_png
    try:
        from PyQt6.QtCore import QRectF
        from PyQt6.QtGui import QColor, QGuiApplication, QImage, QPainter
        from PyQt6.QtSvg import QSvgRenderer
    except ImportError:
        raise RuntimeError(
            "No way to read an SVG here: install PyQt6 (pip3 install "
            "PyQt6), or rsvg-convert (brew install librsvg).")
    if QGuiApplication.instance() is None:   # a script with no window
        render_svg._app = QGuiApplication(["netgrow", "-platform",
                                           "offscreen"])
    r = QSvgRenderer(str(svg_file))
    if not r.isValid():
        raise RuntimeError(f"Could not read the SVG {svg_file}")
    vb = r.viewBoxF()
    if vb.width() <= 0 or vb.height() <= 0:
        s = r.defaultSize()
        vb = QRectF(0, 0, s.width(), s.height())
    w = int(px_width)
    h = max(int(round(w * vb.height() / vb.width())), 1)   # as rsvg -w
    img = QImage(w, h, QImage.Format.Format_RGB32)
    img.fill(QColor("white"))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r.render(p, QRectF(0, 0, w, h))
    p.end()
    if not img.save(str(out_png), "PNG"):
        raise RuntimeError(f"Could not write {out_png}")
    return out_png


def svg_to_mask_png(svg_path, out_png, px_width=1600):
    """Rasterize an Illustrator SVG outline into a filled black-on-white
    mask. Illustrator exports shapes as unfilled strokes, so the fill and
    stroke are overridden before rendering. Rendered by `render_svg`.
    """
    import os
    import re
    import tempfile

    from PIL import Image

    src = open(svg_path).read()
    # make every drawn element a solid black fill with no stroke
    src = re.sub(r"fill\s*:\s*none", "fill:#000000", src)
    src = re.sub(r"stroke\s*:\s*(#[0-9a-fA-F]{3,8}|[a-zA-Z]+)", "stroke:none",
                 src)
    src = re.sub(r'fill\s*=\s*"none"', 'fill="#000000"', src)
    src = re.sub(r'stroke\s*=\s*"(#[0-9a-fA-F]{3,8}|[a-zA-Z]+)"',
                 'stroke="none"', src)

    # A real fill kept its OWN colour, and MaskDomain counts only pixels
    # darker than half grey as inside, so a light fill drew a shape that
    # read as empty: white, yellow, pale grey, even #00aeef. Those go
    # black. A fill that already reads as inside is left exactly as it is,
    # because repainting it black moves its antialiased edge by a fraction
    # of a pixel, and box, circle, donut and wiggle are red and would each
    # grow a different network. Fixed 14 September 2026.
    def reads_inside(c):
        c = c[1:] if len(c) == 7 else "".join(ch * 2 for ch in c[1:])
        rgb = tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
        grey = Image.new("RGB", (1, 1), rgb).convert("L").getpixel((0, 0))
        return grey / 255.0 < 0.5          # MaskDomain's own test

    def fill(m):
        return (m.group(0) if reads_inside(m.group(2))
                else m.group(1) + "#000000" + m.group(3))

    hexc = r"(#[0-9a-fA-F]{6}|#[0-9a-fA-F]{3})"
    src = re.sub(rf"(fill\s*:\s*){hexc}(\b)", fill, src)
    src = re.sub(rf'(fill\s*=\s*"){hexc}(")', fill, src)
    with tempfile.NamedTemporaryFile("w", suffix=".svg", delete=False) as fh:
        fh.write(src)
        tmp = fh.name
    try:
        render_svg(tmp, out_png, px_width)
    finally:
        os.unlink(tmp)       # it was left in the system temp on every load
    return out_png


class MaskDomain:
    """Fill any shape you can draw. Give it a PNG: dark pixels are inside.

    Export from Illustrator as a plain black shape on a white background,
    any resolution. Set invert=True if your shape is white on black.
    The image is fitted into a box `width` across, centered on the origin,
    aspect ratio preserved. Growth happens in the shape eroded by
    `inset_px` pixels, so stroked vessels stay inside the drawn outline.
    """

    def __init__(self, path, width=2.0, threshold=0.5, invert=False,
                 root=None, inset_px=2):
        from PIL import Image
        from scipy.ndimage import binary_erosion
        img = np.asarray(Image.open(path).convert("L"), dtype=float) / 255.0
        full = (img > threshold) if invert else (img < threshold)
        if not full.any():
            raise ValueError(f"{path}: no shape found. Try invert=True "
                             f"or a different threshold.")
        self.mask_draw = full                    # what the outline shows
        self.mask = (binary_erosion(full, iterations=int(inset_px))
                     if inset_px > 0 else full)  # where growth may go
        if not self.mask.any():
            self.mask = full
        h, w = full.shape
        self.width = float(width)
        self.scale = self.width / w              # world units per pixel
        self.h_world = h * self.scale
        self.lo = np.array([-self.width / 2, -self.h_world / 2])
        self._root = None if root is None else np.asarray(root, float)
        self._bpx = None                         # cached boundary pixels

    @classmethod
    def from_svg(cls, svg_path, px_width=1600, out_png=None, **kw):
        """Build a domain straight from an Illustrator SVG."""
        out_png = out_png or str(svg_path).rsplit(".", 1)[0] + "_mask.png"
        svg_to_mask_png(svg_path, out_png, px_width=px_width)
        return cls(out_png, **kw)

    def bounds(self):
        return self.lo.copy(), self.lo + np.array([self.width, self.h_world])

    def _to_world(self, row, col):
        return np.array([self.lo[0] + (col + 0.5) * self.scale,
                         self.lo[1] + self.h_world - (row + 0.5) * self.scale])

    def contains(self, pts):
        pts = np.atleast_2d(pts)
        col = np.floor((pts[:, 0] - self.lo[0]) / self.scale).astype(int)
        row = np.floor((self.lo[1] + self.h_world - pts[:, 1])
                       / self.scale).astype(int)
        h, w = self.mask.shape
        ok = (row >= 0) & (row < h) & (col >= 0) & (col < w)
        out = np.zeros(len(pts), dtype=bool)
        out[ok] = self.mask[row[ok], col[ok]]
        return out

    def contains_one(self, x, y):
        """Single-point containment, same arithmetic as contains() but
        without the array machinery. The sampler calls this millions of
        times, and the per-call numpy overhead dominated everything else."""
        col = int(np.floor((x - self.lo[0]) / self.scale))
        row = int(np.floor((self.lo[1] + self.h_world - y) / self.scale))
        h, w = self.mask.shape
        if 0 <= row < h and 0 <= col < w:
            return bool(self.mask[row, col])
        return False

    def _boundary_px(self):
        """World coordinates of the growth region's outermost inside
        pixels, cached."""
        if self._bpx is None:
            from scipy.ndimage import binary_erosion
            band = self.mask & ~binary_erosion(self.mask)
            rc = np.argwhere(band)
            self._bpx = np.stack(
                [self.lo[0] + (rc[:, 1] + 0.5) * self.scale,
                 self.lo[1] + self.h_world - (rc[:, 0] + 0.5) * self.scale],
                axis=1)
        return self._bpx

    def shape_bounds(self):
        """World box of the drawn shape itself.

        bounds() returns the whole image the shape sits on, which for an
        Illustrator export is the artboard and is usually much larger than
        the shape. Use this for framing a render.
        """
        rows = np.where(self.mask_draw.any(axis=1))[0]
        cols = np.where(self.mask_draw.any(axis=0))[0]
        if len(rows) == 0 or len(cols) == 0:
            return self.bounds()
        r0, r1 = int(rows[0]), int(rows[-1])
        c0, c1 = int(cols[0]), int(cols[-1])
        x0 = self.lo[0] + c0 * self.scale
        x1 = self.lo[0] + (c1 + 1) * self.scale
        y1 = self.lo[1] + self.h_world - r0 * self.scale
        y0 = self.lo[1] + self.h_world - (r1 + 1) * self.scale
        return np.array([x0, y0]), np.array([x1, y1])

    def inside_point(self):
        """The inside point farthest from the outline (the deep interior)."""
        from scipy.ndimage import distance_transform_edt
        d = distance_transform_edt(self.mask)
        r, c = np.unravel_index(np.argmax(d), d.shape)
        return self._to_world(r, c)

    def default_root(self):
        if self._root is not None:
            return self.snap_inside(self._root)
        rows = np.where(self.mask.any(axis=1))[0]
        r = rows[0]
        cols = np.where(self.mask[r])[0]
        return self._to_world(r, 0.5 * (cols[0] + cols[-1]))

    def snap_inside(self, p):
        """The nearest point of the growth region. A root clicked outside
        the shape (or in a notch) lands on the closest edge."""
        p = np.asarray(p, float)
        if self.contains(p)[0]:
            return p
        b = self._boundary_px()
        return b[cKDTree(b).query(p)[1]].copy()

    def boundary_points(self, spacing):
        """Evenly spaced points along the growth region's edge. These are
        guaranteed inlets: they are what makes the outermost branches
        conform to the outline."""
        cand = self._boundary_px()
        rng = np.random.default_rng(0)
        cand = cand[rng.permutation(len(cand))]
        kept = []
        for q in cand:
            if not kept or np.linalg.norm(
                    np.asarray(kept) - q, axis=1).min() >= spacing:
                kept.append(q)
        return np.asarray(kept)

    def outline(self, ax, **kw):
        # origin="upper" matches contains(): PNG row 0 is the TOP of the
        # shape. contour's default puts row 0 at the bottom, which drew the
        # outline vertically mirrored against the network. (Found by Joe,
        # by flipping the outline in Photoshop until it matched.)
        lo, hi = self.bounds()
        ax.contour(self.mask_draw.astype(float), levels=[0.5],
                   extent=(lo[0], hi[0], lo[1], hi[1]), origin="upper",
                   **{"colors": "0.78", "linewidths": 1.0, "zorder": 0, **kw})


class ImageField:
    """A grayscale painting sampled in world space. Dark is low value."""

    def __init__(self, path, domain, invert=False):
        from PIL import Image
        img = np.asarray(Image.open(path).convert("L"), dtype=float) / 255.0
        self.v = (1.0 - img) if invert else img
        self.lo, self.hi = domain.bounds()

    def __call__(self, pts):
        h, w = self.v.shape
        u = (pts[:, 0] - self.lo[0]) / (self.hi[0] - self.lo[0])
        t = (self.hi[1] - pts[:, 1]) / (self.hi[1] - self.lo[1])
        col = np.clip((u * w).astype(int), 0, w - 1)
        row = np.clip((t * h).astype(int), 0, h - 1)
        return self.v[row, col]


# ----------------------------------------------------------------------
# Point sampling and graph construction
# ----------------------------------------------------------------------
def poisson_disk(domain, r, rng, k=30, seed_at=None):
    """Evenly spaced random points inside `domain`, min separation r.

    Three dimensions hand off to `_poisson_disk_3d`, which is the same
    dart throwing in space. The plane keeps its own body, byte for byte,
    because the two draw their random numbers differently and sharing one
    routine would move every network ever made on the default sampler.
    """
    lo, hi = domain.bounds()
    if len(lo) == 3:
        return _poisson_disk_3d(domain, r, rng, k=k, seed_at=seed_at)
    span = hi - lo
    cell = r / np.sqrt(2)
    nx = int(np.ceil(span[0] / cell)) + 1
    ny = int(np.ceil(span[1] / cell)) + 1
    grid = -np.ones((nx, ny), dtype=int)

    fast = getattr(domain, "contains_one", None)
    p0 = domain.inside_point() if seed_at is None else np.asarray(seed_at,
                                                                  float)
    cap = 4 * nx * ny + 16
    pts = np.empty((cap, 2))
    pts[0] = p0
    npt = 1
    g0 = ((p0 - lo) / cell).astype(int)
    grid[int(np.clip(g0[0], 0, nx - 1)), int(np.clip(g0[1], 0, ny - 1))] = 0
    active = [0]
    while active:
        ai = rng.integers(len(active))
        base = pts[active[ai]]
        placed = False
        for _ in range(k):
            ang = rng.random() * 2 * np.pi
            rad = r * (1.0 + rng.random())
            qx = base[0] + rad * np.cos(ang)
            qy = base[1] + rad * np.sin(ang)
            if fast is not None:
                if not fast(qx, qy):
                    continue
                q = np.array([qx, qy])
            else:
                q = np.array([qx, qy])
                if not domain.contains(q)[0]:
                    continue
            g = ((q - lo) / cell).astype(int)
            gi, gj = int(g[0]), int(g[1])
            if not (0 <= gi < nx and 0 <= gj < ny):
                continue
            i0, i1 = max(gi - 2, 0), min(gi + 3, nx)
            j0, j1 = max(gj - 2, 0), min(gj + 3, ny)
            neigh = grid[i0:i1, j0:j1]
            neigh = neigh[neigh >= 0]
            if len(neigh) and np.linalg.norm(pts[neigh] - q, axis=1).min() < r:
                continue
            if npt >= cap:
                break
            pts[npt] = q
            grid[gi, gj] = npt
            active.append(npt)
            npt += 1
            placed = True
            break
        if not placed:
            active.pop(ai)
    return pts[:npt]


def _poisson_disk_3d(domain, r, rng, k=30, seed_at=None):
    """Dart throwing in space. The background grid holds at most one point
    per cell, so the cell is r/sqrt(3) rather than r/sqrt(2), and the
    neighbour window is 5x5x5 rather than 5x5.

    It is expensive, and more so than in the plane: the grid is a cube and
    the neighbour window holds 125 cells instead of 25. Poisson-disk
    already costs about 9x the lattice sampler in 2D. Prefer
    `fast_sample=True` for anything three-dimensional and dense; this is
    here so that the default parameters work at all, and so the lattice
    sampler has something to have its spacing matched against.
    """
    lo, hi = domain.bounds()
    span = hi - lo
    cell = r / np.sqrt(3.0)
    nx, ny, nz = (np.ceil(span / cell).astype(int) + 1)
    grid = -np.ones((nx, ny, nz), dtype=np.int32)

    fast = getattr(domain, "contains_one", None)
    p0 = domain.inside_point() if seed_at is None else np.asarray(seed_at,
                                                                  float)
    cap = max(int(1.6 * float(np.prod(span)) / r ** 3) + 16, 64)
    pts = np.empty((cap, 3))
    pts[0] = p0
    npt = 1
    g0 = ((p0 - lo) / cell).astype(int)
    grid[int(np.clip(g0[0], 0, nx - 1)),
         int(np.clip(g0[1], 0, ny - 1)),
         int(np.clip(g0[2], 0, nz - 1))] = 0
    active = [0]
    while active:
        ai = rng.integers(len(active))
        base = pts[active[ai]]
        placed = False
        for _ in range(k):
            # a direction uniform on the sphere, and a radius in [r, 2r),
            # which is what the 2D routine does with an angle
            z = 2.0 * rng.random() - 1.0
            ang = rng.random() * 2 * np.pi
            rho = np.sqrt(max(1.0 - z * z, 0.0))
            rad = r * (1.0 + rng.random())
            qx = base[0] + rad * rho * np.cos(ang)
            qy = base[1] + rad * rho * np.sin(ang)
            qz = base[2] + rad * z
            if fast is not None:
                if not fast(qx, qy, qz):
                    continue
                q = np.array([qx, qy, qz])
            else:
                q = np.array([qx, qy, qz])
                if not domain.contains(q)[0]:
                    continue
            g = ((q - lo) / cell).astype(int)
            gi, gj, gk = int(g[0]), int(g[1]), int(g[2])
            if not (0 <= gi < nx and 0 <= gj < ny and 0 <= gk < nz):
                continue
            i0, i1 = max(gi - 2, 0), min(gi + 3, nx)
            j0, j1 = max(gj - 2, 0), min(gj + 3, ny)
            k0, k1 = max(gk - 2, 0), min(gk + 3, nz)
            neigh = grid[i0:i1, j0:j1, k0:k1]
            neigh = neigh[neigh >= 0]
            if len(neigh) and np.linalg.norm(pts[neigh] - q, axis=1).min() < r:
                continue
            if npt >= cap:
                # the 2D routine stops here. Growing instead means a shape
                # that packs tighter than the estimate is not silently
                # truncated, which in space is easy to do by accident.
                cap *= 2
                grown = np.empty((cap, 3))
                grown[:npt] = pts[:npt]
                pts = grown
            pts[npt] = q
            grid[gi, gj, gk] = npt
            active.append(npt)
            npt += 1
            placed = True
            break
        if not placed:
            active.pop(ai)
    return pts[:npt]


def fast_sample(domain, r, rng, seed_at=None, pattern="hex", jitter=0.33):
    """Evenly spaced points on a lattice, clipped to the shape. Fully
    vectorized, so it takes milliseconds where the Poisson-disk sampler
    takes tens of seconds.

    Spacing is chosen so the point count matches what the Poisson sampler
    gives for the same r, then every point is nudged by up to `jitter` of
    the spacing.

    The jitter is the interesting control. At 0.33 the lattice is invisible
    and the result looks scattered. At 0 the lattice survives into the
    branching, because it decides which directions a branch may travel:
    "hex" then gives sixfold combs, like a fern or a feather, and "square"
    gives right-angled hatching, like weaving. Measured direction bias runs
    from about 1.8x jittered to 5.9x for a regular hex lattice.

    In space the two patterns are FCC and cubic, and "hex" and "square"
    are accepted as their names so an existing Params works unchanged.
    FCC is the right partner for hex: both are the densest packing their
    dimension has, and the spacing constants come out almost the same,
    1.313 against 1.320.
    """
    lo, hi = domain.bounds()
    if len(lo) == 3:
        return _fast_sample_3d(domain, r, rng, seed_at=seed_at,
                               pattern=pattern, jitter=jitter)
    if pattern == "square":
        s = 1.222 * r                   # matched to Poisson-disk density
        nx = int(np.ceil((hi[0] - lo[0]) / s)) + 2
        ny = int(np.ceil((hi[1] - lo[1]) / s)) + 2
        iy, ix = np.meshgrid(np.arange(ny), np.arange(nx), indexing="ij")
        x = lo[0] - s + ix * s
        y = lo[1] - s + iy * s
    else:
        s = 1.313 * r
        dy = s * np.sqrt(3.0) / 2.0
        nx = int(np.ceil((hi[0] - lo[0]) / s)) + 2
        ny = int(np.ceil((hi[1] - lo[1]) / dy)) + 2
        iy, ix = np.meshgrid(np.arange(ny), np.arange(nx), indexing="ij")
        x = lo[0] - s + ix * s + (iy % 2) * (s / 2.0)
        y = lo[1] - dy + iy * dy
    pts = np.stack([x.ravel(), y.ravel()], axis=1)

    if jitter > 0:
        n = len(pts)
        ang = rng.random(n) * 2.0 * np.pi
        rad = jitter * s * np.sqrt(rng.random(n))
        pts[:, 0] += rad * np.cos(ang)
        pts[:, 1] += rad * np.sin(ang)

    pts = pts[domain.contains(pts)]
    if seed_at is not None:
        p0 = np.asarray(seed_at, float)
        if len(pts):
            pts = pts[np.linalg.norm(pts - p0, axis=1) > 0.6 * s]
        pts = np.vstack([p0[None, :], pts])
    return pts


def _fast_sample_3d(domain, r, rng, seed_at=None, pattern="hex",
                    jitter=0.33):
    """The jittered lattice in space. FCC for "hex" or "fcc", simple cubic
    for "square" or "cubic".

    The spacing constants are matched to the density the 3D dart thrower
    reaches, exactly as the 2D ones were. Measured in the ball at two
    radii, `_poisson_disk_3d` settles at 0.615 points per r cubed, so FCC,
    whose density is sqrt(2)/s^3, wants s = 1.320 r, and simple cubic,
    whose density is 1/s^3, wants s = 1.176 r.

    FCC is every integer triple whose coordinates sum to an even number,
    on a grid of half the cube edge. Its nearest-neighbour distance is
    that half-step times sqrt(2), which is the s above.
    """
    lo, hi = domain.bounds()
    span = hi - lo
    if pattern in ("square", "cubic"):
        s = 1.176 * r
        n = np.ceil(span / s).astype(int) + 2
        ii, jj, kk = np.meshgrid(np.arange(n[0]), np.arange(n[1]),
                                 np.arange(n[2]), indexing="ij")
        pts = np.stack([(lo[0] - s + ii * s).ravel(),
                        (lo[1] - s + jj * s).ravel(),
                        (lo[2] - s + kk * s).ravel()], axis=1)
    else:
        s = 1.320 * r
        h = s / np.sqrt(2.0)            # half the cube edge
        n = np.ceil(span / h).astype(int) + 3
        ii, jj, kk = np.meshgrid(np.arange(n[0]), np.arange(n[1]),
                                 np.arange(n[2]), indexing="ij")
        keep = ((ii + jj + kk) & 1) == 0
        pts = np.stack([(lo[0] - h + ii[keep] * h),
                        (lo[1] - h + jj[keep] * h),
                        (lo[2] - h + kk[keep] * h)], axis=1)

    if jitter > 0:
        m = len(pts)
        z = 2.0 * rng.random(m) - 1.0
        ang = rng.random(m) * 2.0 * np.pi
        rho = np.sqrt(np.maximum(1.0 - z * z, 0.0))
        # cube root, so the nudge is uniform through the ball rather than
        # crowding its centre. The plane uses a square root for the disc.
        rad = jitter * s * np.cbrt(rng.random(m))
        pts[:, 0] += rad * rho * np.cos(ang)
        pts[:, 1] += rad * rho * np.sin(ang)
        pts[:, 2] += rad * z

    pts = pts[domain.contains(pts)]
    if seed_at is not None:
        p0 = np.asarray(seed_at, float)
        if len(pts):
            pts = pts[np.linalg.norm(pts - p0, axis=1) > 0.6 * s]
        pts = np.vstack([p0[None, :], pts])
    return pts


def sample_points(domain, r, rng, seed_at=None, fast=False,
                  pattern="hex", jitter=0.33):
    """Whichever scatterer the parameters ask for.

    A shape is asked first, because a shape may be the only thing that
    can scatter points over itself. A SURFACE is: both samplers below fill
    a bounding BOX and keep what lands inside the shape, and almost
    nothing thrown into a box lands on a two-dimensional skin. No flat or
    solid domain offers `scatter`, so they take the samplers as always.
    """
    own = getattr(domain, "scatter", None)
    if own is not None:
        return own(r, rng, seed_at=seed_at)
    if fast:
        return fast_sample(domain, r, rng, seed_at=seed_at,
                           pattern=pattern, jitter=jitter)
    return poisson_disk(domain, r, rng, seed_at=seed_at)


def noise_field(P, rng, octaves=4, base_freq=1.2, waves=3, scale=1.0):
    """Smooth isotropic field in roughly [-0.6, 0.6], as random plane waves.

    A plane wave needs a direction, and that is the only thing here that
    knew how many dimensions there are. In the plane it is an angle; in
    space it is a normalised Gaussian, which is uniform on the sphere and
    works for any number of dimensions.

    The 2D branch is left exactly as it was, down to the order the random
    numbers are drawn in, because changing that would move every network
    ever made with noise_amp above 0, which is the default.
    """
    P = np.asarray(P, float)
    dim = P.shape[1]
    val = np.zeros(len(P))
    a, f, tot = 1.0, base_freq / max(scale, 1e-9), 0.0
    for _ in range(octaves):
        for _ in range(waves):
            if dim == 2:
                th = rng.random() * 2 * np.pi
                u = np.array([np.cos(th), np.sin(th)])
            else:
                u = rng.normal(size=dim)
                u = u / max(np.linalg.norm(u), 1e-12)
            k = f * np.pi * u
            val += a * np.sin(P @ k + rng.random() * 2 * np.pi)
            tot += a
        a *= 0.5
        f *= 2.0
    return val / tot


def keep_first_of_coincident(pts, protect=()):
    """Which of `pts` to keep, so that no two kept points sit at exactly
    the same place. Ties go to `protect` first, then to the lowest index.

    Two points at identical coordinates are ONE point to qhull. It keeps
    one of them and drops the other from the triangulation, and WHICH one
    it keeps is arbitrary: measured over 200 random sets, the first was
    the one dropped 102 times. A dropped point gets no edges at all, so
    when the one dropped is a ROOT, Dijkstra leaves it immediately and
    the whole network comes back as a single node, with nothing in the
    shape or in any control to explain it.

    That is what happened to Joe's star_2 on 20 September 2026. He had
    dragged the trunk onto the point of a star's spike, so `snap_inside`
    put its root exactly on a boundary pixel of the mask, and the
    terminals are drawn from those same boundary pixels: one of them
    landed exactly on top of the root. Whether a draft grew at all was
    then a coin toss inside qhull, re-tossed by every slider he moved,
    which is why it looked like the density and was not. Measured at his
    own settings, drafts of 1,585, 2,000, 2,500 and 3,500 tips came back
    empty while 3,000 and 4,000 grew.

    Exact equality only. Points a whisker apart triangulate perfectly
    well, and a tolerance here would throw away terminals that were
    meant.
    """
    pts = np.asarray(pts, float)
    if len(pts) < 2:
        return np.ones(len(pts), dtype=bool)
    _, first, inv = np.unique(pts, axis=0, return_index=True,
                              return_inverse=True)
    inv = np.asarray(inv).reshape(-1)   # numpy 2 returns a column here
    keep = np.zeros(len(pts), dtype=bool)
    keep[first] = True
    for i in protect:                   # a root outranks whatever shares it
        if not keep[i]:
            keep[first[inv[i]]] = False
            keep[i] = True
    return keep


def _delaunay(pts):
    """Delaunay simplices, and what to do when there is no volume to
    tetrahedralize.

    A perfectly FLAT mesh grown on its skin crashed here: every point has
    the same height, and 3D Delaunay stops with "initial simplex is flat".
    Found 17 September 2026 on two panels meeting at no angle at all, and a
    plane is the first thing anyone models. The points of a flat skin are a
    2D problem wearing a third coordinate, so they are triangulated in
    their own plane, which gives exactly the lattice the plane would. The
    fallback runs only where the plain call failed, so every shape that
    triangulated before still takes exactly the call it always did."""
    from scipy.spatial import QhullError
    try:
        return Delaunay(pts).simplices
    except QhullError:
        if pts.shape[1] != 3 or len(pts) < 4:
            raise
    c = pts - pts.mean(axis=0)
    _, sv, vt = np.linalg.svd(c, full_matrices=False)
    if sv[2] <= 1e-9 * max(sv[0], 1e-300):
        return Delaunay(c @ vt[:2].T).simplices     # flat: its own plane
    # nearly flat or otherwise degenerate: let qhull joggle the input
    return Delaunay(pts, qhull_options="QJ").simplices


def build_graph(pts, domain, max_edge):
    """Delaunay edges, minus any that are too long or that leave the shape.
    Sampling each edge at three interior points is what stops a link from
    cutting the corner across a concave outline.

    This is the whole of what makes the routing lattice three-dimensional.
    scipy's Delaunay already tetrahedralizes when it is handed three
    columns; all that was 2D here was pulling the edges out, which used
    to be written as the three sides of a triangle. A tetrahedron has six
    edges, so the pairs are generated from the simplex width instead.

    The de-duplication packs each edge into one int64 key, `low * n +
    high`, so it is a sort rather than a Python loop over every simplex.
    The keys come back ascending, which is the same (low, high) order the
    old set-of-tuples version produced, so the answer is unchanged.
    `path_tree` has always packed edge keys this way. Measured on 540,000
    points in space, where there are eight times as many edges to sift:
    10.3 s becomes 1.2 s.
    """
    n = len(pts)
    s = _delaunay(pts)
    d = s.shape[1] - 1                  # 2 in the plane, 3 in space
    ii, jj = np.triu_indices(d + 1, k=1)
    u = s[:, ii].ravel().astype(np.int64)
    v = s[:, jj].ravel().astype(np.int64)
    key = np.unique(np.minimum(u, v) * n + np.maximum(u, v))
    del u, v
    edges = np.stack([key // n, key % n], axis=1)
    a, b = pts[edges[:, 0]], pts[edges[:, 1]]
    L = np.linalg.norm(a - b, axis=1)
    keep = L <= max_edge
    edges, a, b, L = edges[keep], a[keep], b[keep], L[keep]
    inside = np.ones(len(edges), dtype=bool)
    for t in (0.25, 0.5, 0.75):
        inside &= domain.contains(a + t * (b - a))
    # A shape may have a reason of its own to refuse an edge. The only one
    # that does is a SURFACE: 3D Delaunay joins whatever is near in space,
    # and on a folded sheet the far layer is near in space and a long way
    # off along the skin. Measured on two sheets 0.6 spacings apart, 46% of
    # the edges surviving the length filter jumped the gap. No flat or
    # solid domain offers this, so nothing else sees any change.
    veto = getattr(domain, "edge_ok", None)
    if veto is not None and len(edges):
        inside &= np.asarray(veto(pts, edges), dtype=bool)
    return edges[inside], L[inside], (0.5 * (a + b))[inside]


# ----------------------------------------------------------------------
# The solve
# ----------------------------------------------------------------------
def flow_weights(k, sigma, seed):
    """`k` terminal weights, log-normal with the given sigma and a mean of
    exactly 1. Returns all ones when sigma is 0.

    One function rather than one per engine, because the two-trunk engine
    needs the same weights shaped per LOBULE rather than per node, and
    two hand-written copies of a distribution would drift the first time
    either was touched.

    Scaled to the realised mean, not the theoretical one. A log-normal
    keeps its mean in its upper tail and a few hundred draws do not reach
    it: measured over 600 terminals the realised mean came out 0.998 at
    sigma 0.8 but 0.920 at 1.6 and 0.716 at 2.4, which would have quietly
    thinned the trunk as the control was raised.
    """
    k = int(k)
    if sigma <= 0 or k <= 0:
        return np.ones(max(k, 0))
    w = np.random.default_rng(int(seed) + 9109).lognormal(
        -0.5 * sigma ** 2, sigma, k)
    return w * (k / w.sum())


def vary_flow(source, sigma, seed):
    """Give every terminal its own share of the flow instead of one unit
    each. Log-normal with the given sigma, scaled so the MEAN is exactly
    1, which is what keeps the total flow, the trunk radius and the
    bundling normaliser where they were.

    Returns the array unchanged when sigma is 0, so the caller does not
    have to branch and the no-variation path is bit-identical.

    The seed is offset from the point seed rather than shared with it, or
    changing the scatter would also reshuffle the weights and the two
    could never be varied independently.
    """
    src = np.asarray(source, float)
    if sigma <= 0:
        return src
    live = src > 0
    k = int(live.sum())
    if k == 0:
        return src
    out = src.copy()
    out[live] = flow_weights(k, sigma, seed)
    return out


def _subtree_sums(pred, src):
    """How much source drains through each node, summed up the tree.

    The obvious way is to walk the nodes in order of decreasing distance
    and add each one's total into its parent, and that is what this used
    to be: a Python loop over every node, run once per pass, 24 times a
    solve. At the point counts a three-dimensional lattice reaches that
    is a large part of the whole solve, because the plane needs about 9
    routing points per tip and space needs about 27.

    Instead, peel the tree by LEVELS. Everything at one level can be
    added into its parents at once, and there are about a hundred levels
    where there are half a million nodes. Both the level peeling and the
    adding touch each node exactly once, so the total work is the same;
    what changes is that it is a hundred numpy calls instead of half a
    million Python steps.

    The answer is identical, not merely close, and for a reason worth
    stating: `source` is only ever 0.0 or 1.0, so every sum here is a
    whole number, and a float64 holds whole numbers exactly up to 9e15.
    Adding them in a different order cannot round differently. If a
    fractional source is ever introduced, that guarantee goes with it.
    """
    n = len(pred)
    flow = np.asarray(src, float).copy()

    # children of every node, as one sort: `order` lists the nodes grouped
    # by their parent, and start/end say where each parent's group is.
    order = np.argsort(pred, kind="stable")
    pv = pred[order]
    who = np.arange(n)
    start = np.searchsorted(pv, who, side="left")
    end = np.searchsorted(pv, who, side="right")

    levels = []
    front = np.where(pred < 0)[0]           # roots, and anything unreached
    while len(front):
        cnt = (end[front] - start[front]).astype(np.int64)
        tot = int(cnt.sum())
        if tot == 0:
            break
        # gather every child of every node in the frontier, without a loop
        base = np.repeat(start[front], cnt)
        off = np.arange(tot) - np.repeat(np.cumsum(cnt) - cnt, cnt)
        front = order[base + off]
        levels.append(front)

    for lv in reversed(levels):
        np.add.at(flow, pred[lv], flow[lv])
    return flow


# ----------------------------------------------------------------------
# The trunk exclusion zone (feature request 15, version 7 of the app)
# ----------------------------------------------------------------------
class StemZone:
    """A keep-out band round the STEM, which is the trunk from its root to
    the top of the trunk handle: `ns` fixed lattice nodes laid in a chain
    before anything grows.

    Joe's words: "when the trunk becomes very thick branches overlap the
    trunk ... It looks odd when we have a tree trunk that has branches
    penetrating it." The network is grown as centrelines and the width is
    drawn on afterwards, so nothing stopped a twig running beside the trunk,
    or a tip landing, where the trunk's width would later be painted.

    Only the stem, at Joe's word. The first prototype kept clear the whole
    strand from the root to the deepest tip, following the thickest child
    at every fork, and he saw at once what that cost: past the stem the
    strand is a major branch, and it lost all the little branches it had
    carried. The overlap that looks wrong is at the base, where medium
    branches reach back into the trunk.

    Two halves, as `netgrow_avoid` found for a second network: travel inside
    the band costs 1 + price times as much, so twigs stop running along
    beside the trunk, and terminals inside it are refused, because a tip is
    a place the network must reach and no price talks it out of arriving.
    Measured on Joe's hexigon_1 at 40,597 tips, trunk width 25: tips inside
    the stem's drawn width 299 at 0, 0 at 1 and 2, with 689 and 1,458 tips
    refused. A branch leaving the trunk crosses the band and pays for it;
    that is unavoidable, so it changes nothing about which branch leaves,
    only that twigs gather outside the band first.

    The band's half width follows the DRAWING's width law, linear in
    flow^(1/murray) between tip width and trunk width, so where the trunk
    gives off branches near its top and thins, the band thins with it.
    That needs the flow, so the price starts on the second pass and tips
    are refused from a third of the way through, both from the previous
    pass's flow. Once refused a tip stays refused.

    Nothing here knows the dimension. In a volume the band is a tube and in
    a skin a strip, and neither is a wall: it is priced, not blocked.
    """

    def __init__(self, pts, stems, edges, mid, p, W):
        self.pts = pts
        self.stems = [np.asarray(s, int) for s in stems if len(s) > 1]
        self.T = float(p.stem_clear) * W
        self.t = float(p.stem_clear_tip) * W
        self.price = float(p.stem_clear_price)
        self.murray = float(p.murray)
        self.refuse_from = int(p.iters // 3)
        e0, e1 = edges[:, 0], edges[:, 1]
        chain = np.zeros(len(edges), bool)
        for s in self.stems:
            lo_, hi_ = int(s[0]), int(s[-1])
            chain |= ((e0 >= lo_) & (e0 <= hi_) & (e1 >= lo_) & (e1 <= hi_)
                      & (np.abs(e0 - e1) == 1))
        self.chain = chain
        self.m = len(edges)
        self.mid = mid
        self.mid_tree = cKDTree(mid)
        self.n_refused = 0

    def _samples(self, flows, fmin):
        """Points along every stem, with the band's half width at each."""
        S, H = [], []
        r = lambda q: np.maximum(np.asarray(q, float), 1e-12) ** (
            1.0 / self.murray)
        for s, flow in zip(self.stems, flows):
            fmax = float(flow[s[0]])
            rmin, rmax = r(fmin), r(max(fmax, fmin))
            span = max(float(rmax - rmin), 1e-12)
            a, b = self.pts[s[:-1]], self.pts[s[1:]]
            q = flow[s[1:]]
            h = self.t + (self.T - self.t) * np.clip(
                (r(q) - rmin) / span, 0.0, 1.0)
            Ls = np.linalg.norm(b - a, axis=1)
            step = max(float(np.median(Ls)) / 4.0, 1e-12)
            for i in range(len(a)):
                k = max(int(np.ceil(Ls[i] / step)), 1)
                u = (np.arange(k) + 0.5) / k
                S.append(a[i] + u[:, None] * (b[i] - a[i]))
                H.append(np.full(k, h[i]))
        if not S:
            return None, None
        return np.vstack(S), np.concatenate(H)

    def factor(self, flows, fmin):
        """Per edge, 1 outside the band and 1 + price inside it, the stems'
        own chain edges excepted. `flows` is one flow array per stem."""
        S, H = self._samples(flows, fmin)
        out = np.ones(self.m)
        if S is None or H.max() <= 0:
            return out
        cand = self.mid_tree.query_ball_point(S, float(H.max()))
        cand = [c for c in cand if c]
        if not cand:
            return out
        idx = np.unique(np.concatenate([np.asarray(c, int) for c in cand]))
        d, i = cKDTree(S).query(self.mid[idx], k=1)
        inside = idx[d < H[i]]
        inside = inside[~self.chain[inside]]
        out[inside] = 1.0 + self.price
        return out

    def inside(self, nodes, flows, fmin):
        """Which of `nodes` lie inside the band."""
        nodes = np.asarray(nodes, int)
        S, H = self._samples(flows, fmin)
        if S is None or not len(nodes):
            return np.zeros(len(nodes), bool)
        d, i = cKDTree(S).query(self.pts[nodes], k=1)
        return d < H[i]


def path_tree(n, edges, cost_len, root, source, p, on_iter=None, q0=None,
              zone=None):
    """Iteratively reweighted shortest-path tree. Returns (parent, flow).

    q0 seeds the edge traffic instead of starting everything at 1. That is
    what lets a dense render begin from the layout a draft already found,
    rather than rediscovering a different one from scratch.

    zone is a StemZone or None. None runs exactly the loop as it was.
    """
    m = len(edges)
    u, v = edges[:, 0].astype(np.int64), edges[:, 1].astype(np.int64)
    ekey = np.minimum(u, v) * n + np.maximum(u, v)
    korder = np.argsort(ekey)
    ksorted = ekey[korder]

    q = np.ones(m) if q0 is None else np.maximum(np.asarray(q0, float), 1.0)
    src = np.asarray(source, float).copy()
    src[root] = 0.0
    lq = np.log(max(src.sum(), 2.0))
    allw = np.arange(n)
    if zone is not None:
        # the thinnest a vessel is drawn: one tip's worth of flow
        fmin = float(src[src > 0].min()) if (src > 0).any() else 1.0

    parent = flow = None
    for it in range(p.iters):
        qc = np.maximum(q, 1.0)
        # bundling exponent, optionally scaled by vessel size so that big
        # vessels merge harder than small ones (the trunk control)
        a_eff = np.clip(p.bundle - p.trunk * (np.log(qc) / lq), 0.05, 1.0)
        cost = cost_len * qc ** (a_eff - 1.0)

        if p.join_ratio > 0:
            # Branch-order rule. F[n] is how thick the vessel is where it
            # passes through node n. An edge joining a much thicker vessel
            # is charged steeply, so a twig cannot sprout off a trunk: it
            # must run alongside, gather other twigs, and attach only once
            # it has grown to a comparable size. Ramped in over the early
            # passes so the coarse layout can form first.
            F = np.zeros(n)
            np.maximum.at(F, u, qc)
            np.maximum.at(F, v, qc)
            host = np.maximum(F[u], F[v])
            ramp = min(1.0, (it + 1) / max(1.0, 0.4 * p.iters))
            cost = cost * np.maximum(host / (qc * p.join_ratio), 1.0) ** (
                p.join_strength * ramp)
        if zone is not None and flow is not None:
            cost = cost * zone.factor([flow], fmin)
            if it >= zone.refuse_from:
                live = np.where(src > 0)[0]
                gone = live[zone.inside(live, [flow], fmin)]
                if len(gone):
                    src[gone] = 0.0
                    zone.n_refused += int(len(gone))
                    lq = np.log(max(src.sum(), 2.0))
        g = coo_matrix((cost, (u, v)), shape=(n, n))
        dist, pred = dijkstra(g, directed=False, indices=root,
                              return_predecessors=True)
        src_it = src.copy()
        src_it[np.isinf(dist)] = 0.0        # unreachable points carry nothing
        flow = _subtree_sums(pred, src_it)
        parent = pred

        w = allw[parent >= 0]
        pw = parent[w].astype(np.int64)
        kk = np.minimum(pw, w) * n + np.maximum(pw, w)
        eidx = korder[np.searchsorted(ksorted, kk)]
        qn = np.zeros(m)
        qn[eidx] = flow[w]
        q = (1 - p.damp) * q + p.damp * qn

        if on_iter is not None:
            on_iter(it, parent, flow)
    return parent, flow


# ----------------------------------------------------------------------
# Cleanup: prune, binarize, settle, smooth
# ----------------------------------------------------------------------
def prune(pos, parent, flow, root=0):
    """Drop everything no flow passes through, including inlets that never
    reached the root. Only carrying vessels survive."""
    keep = (flow > 0) & (parent >= 0)
    keep[root] = True
    idx = np.where(keep)[0]
    remap = -np.ones(len(pos), dtype=int)
    remap[idx] = np.arange(len(idx))
    par = np.array([remap[parent[i]] if parent[i] >= 0 else -1 for i in idx])
    return pos[idx], par, flow[idx]


def binarize(pos, parent, flow, frac=0.5, root=0, domain=None):
    """Real vessels bifurcate. Merge children pairwise, closest directions
    first, so a 4-way node becomes a cascade of Y forks. Each new fork is
    set back from its node by a fraction of the branch lengths involved,
    and never through the outline."""
    pos = [np.asarray(x, float) for x in pos]
    par = [int(x) for x in parent]
    flw = [float(x) for x in flow]
    n0 = len(pos)
    kids = [[] for _ in range(n0)]
    for w in range(n0):
        if par[w] >= 0:
            kids[par[w]].append(w)
    for X in range(n0):
        limit = 1 if X == root else 2      # the root sends out one trunk
        ch = kids[X]
        if len(ch) <= limit:
            continue
        items = []
        for c in ch:
            d = pos[c] - pos[X]
            nd = np.linalg.norm(d)
            items.append([c, d / nd if nd > 1e-12 else _down(len(d)),
                          flw[c], nd])
        while len(items) > limit:
            best = None
            for i in range(len(items)):
                for j in range(i + 1, len(items)):
                    s = float(items[i][1] @ items[j][1])
                    if best is None or s > best[0]:
                        best = (s, i, j)
            _, i, j = best
            a, b = items[i], items[j]
            bis = a[1] + b[1]
            nb = np.linalg.norm(bis)
            bis = bis / nb if nb > 1e-9 else a[1]
            delta = frac * min(a[3], b[3])
            newp = _snap(domain, (pos[X] + delta * bis)[None])[0]
            if domain is not None and domain.contains(pos[X][None])[0]:
                # The new fork has to be inside, and so do the two vessels
                # that now hang off it. Testing only the point was enough
                # in the plane and is not enough inside a curved mesh: a
                # fork set back from a node near the wall can sit inside
                # while the run from it to a child cuts out through the
                # skin. Measured on the bean, one such segment in 12,962,
                # and it was the only one the later repair pass could not
                # undo, because it was there before any relaxation.
                #
                # Shrinking delta walks the fork back toward X, and the
                # runs from X to those children came off the routing
                # lattice, where build_graph had already tested them. So
                # this always has somewhere to land.
                # the fork point, the two vessels hanging off it, AND the
                # short run from the node down to it. Leaving that last one
                # out was worth one bad segment in 3,015 on the Zygote
                # lung, in a concavity where a straight run between two
                # points that are both inside still cuts out through the
                # wall.
                ends = np.stack([pos[a[0]], pos[b[0]], pos[X]])
                for _ in range(6):
                    probe = [newp[None]]
                    for t in (0.25, 0.5, 0.75):
                        probe.append(newp[None] + t * (ends - newp[None]))
                    if domain.contains(np.vstack(probe)).all():
                        break
                    delta *= 0.5
                    newp = _snap(domain, (pos[X] + delta * bis)[None])[0]
                else:
                    newp = _snap(domain,
                                 (pos[X] + 1e-3 * delta * bis)[None])[0]
            pos.append(newp)
            N = len(pos) - 1
            par.append(X)
            flw.append(a[2] + b[2])
            par[a[0]] = N
            par[b[0]] = N
            items = [it for k, it in enumerate(items) if k not in (i, j)]
            items.append([N, bis, a[2] + b[2], delta])
    return np.array(pos), np.array(par), np.array(flw)


def _snap(domain, P):
    """Put points back on the shape, if the shape is a surface.

    A skin is the only domain that can answer this, and it is the only one
    that needs to: on a curved surface every relaxation step lands a
    little UNDER the skin, by too little for any tolerance to veto, and
    thirty such steps sink the network off the model. Every flat and every
    solid domain has no `project`, so this returns what it was given and
    nothing changes.
    """
    pr = getattr(domain, "project", None) if domain is not None else None
    return P if pr is None else pr(P)


def surface_stem(domain, root, aim, n_steps, sp, R, ph):
    """A trunk's run on a SKIN: along the surface, bending with it.

    Both engines laid the stem as a straight run in space. The single
    trunk then snapped each step back onto the skin, which follows a
    gentle surface but steers by a direction fixed in the world, so on a
    curve the heading tips toward the surface normal and the steps
    shorten. The two-trunk engine did not snap at all, and its stem left
    the skin: on Joe's sphere, 17 September 2026, with the trunk polygon
    pointing straight out, it climbed 0.04 into the air and the artery
    reached 4 of 42,100 routing points.

    Here the heading lives in the surface. Each step takes the part of it
    lying along the skin at the current point, bows it by the same meander
    as the plane (a turn toward the in-surface perpendicular), steps, and
    puts the point back on the skin. The heading is carried to the new
    point by the same projection, which is the usual discrete stand-in for
    carrying a direction along a surface without twisting it.

    An `aim` of zero length means the trunk has NO run: it starts at its
    root. That is what a trunk polygon standing straight out of the skin
    asks for, since it says where and not which way. `R` and `ph` are the
    meander's size and phase, drawn by the caller exactly as before.
    """
    root = np.asarray(root, float)
    run = []
    d = np.asarray(aim, float)
    if np.linalg.norm(d) < 1e-12 or n_steps < 1:
        return np.zeros((0, len(root)))
    d = d / np.linalg.norm(d)
    q = root.copy()
    for i in range(n_steps):
        u = (i + 0.5) / n_steps
        dev = R * np.sin(np.pi * u) * (0.75 + 0.45 * np.sin(2 * np.pi * u
                                                             + ph))
        n = domain.normals(q[None])[0]
        t = d - (d @ n) * n
        if np.linalg.norm(t) < 1e-6:
            break                      # the heading has no part along the skin
        t = t / np.linalg.norm(t)
        e = np.cross(n, t)
        q2 = None
        put_back = getattr(domain, "project_exact", domain.project)
        for dv in (dev, 0.0):
            c = put_back((q + sp * (np.cos(dv) * t
                                    + np.sin(dv) * e))[None])[0]
            # a legal step moves, stays on the skin the whole way, and does
            # not jump a fold (the same test edge_ok puts on every link)
            probe = np.vstack([q + s * (c - q) for s in (0.25, 0.5, 0.75)])
            if (np.linalg.norm(c - q) > 0.3 * sp
                    and domain.contains(probe).all()
                    and float(domain.normals(c[None])[0] @ n) > 0.0):
                q2 = c
                break
        if q2 is None:
            break
        run.append(q2.copy())
        d = t
        q = q2
    return np.array(run) if run else np.zeros((0, len(root)))


def _perp(d):
    """Some unit vector at right angles to d. Which one it is does not
    matter: it only decides which way the trunk's meander bows, and the
    plane makes exactly the same arbitrary choice by measuring its
    deviation from one fixed sense of rotation."""
    a = np.zeros(len(d))
    a[int(np.argmin(np.abs(d)))] = 1.0
    e = a - (a @ d) * d
    n = np.linalg.norm(e)
    return e / n if n > 1e-9 else a


def _down(dim):
    """The fallback direction when a direction is asked for and there is
    none: straight down, in however many dimensions."""
    v = np.zeros(dim)
    v[-1] = -1.0
    return v


def trunk_cut_off(domain, root, aim, stem, p, W, sp, reached, total,
                  who="the trunk"):
    """Why a trunk that reaches none of the shape does not, in words.

    Both engines used to report this as a fault of the DENSITY. The
    two-trunk one said "no lobules could be formed; raise the detail
    ratio or lobule_gap", and the single-trunk app said "nothing drew
    flow. Raise the terminals, or lower the detail ratio". Neither control
    was the cause. Measured on Joe's sphere_v001 skin, 17 September 2026,
    with his own settings: the artery reached 4 of 42,100 routing points,
    its own trunk and nothing else, because the trunk polygon pointed
    straight OUT of the surface. Raising the detail ratio made it worse,
    not better, since a finer lattice lets the trunk climb more steps off
    the skin before it stops. So this says what actually happened, from
    the facts the engine already has, and nothing here runs unless the
    solve has already failed.

    `reached` counts the routing points the trunk can get to, not counting
    its own stem; `total` is how many there were to reach. The caller says
    which controls are NOT the cause, because only it knows which controls
    there are.
    """
    kinds, why = _trunk_facts(domain, root, aim, stem, p, W, sp)
    msg = (f"{who} is connected to nothing: it reaches {reached:,} of the "
           f"{total:,} routing points")
    if why:
        msg += ", because " + "; ".join(why)
    msg += "."
    fix = _trunk_fix(kinds)
    return msg + (f" To fix: {fix}." if fix else ""), kinds


def _root_openness(domain, root, sp, n=128):
    """Of `n` directions around the root, the fraction in which a whole
    lattice step of `sp` stays inside the shape.

    A root on the point of a spike or down a crack can still be inside
    the shape, and can still see a long way in ONE direction, so neither
    containment nor a clearance answers for it. What decides whether the
    lattice can reach it is how much of the way round is open, because
    its Delaunay neighbours are spread all round and only the ones in the
    open sliver survive the edge test. Measured on Joe's star_2: a root
    on the spike's point is open in 14% of directions and gets at most
    ONE legal edge, and a root anywhere on a plain outline is open in
    46% to 52%.

    Only `domain.contains` is used, so a drawing, a volume and a skin all
    answer the same way. Nothing calls this unless the solve has already
    failed.
    """
    root = np.asarray(root, float)
    dim = len(root)
    if dim == 2:
        th = np.arange(n) * (2 * np.pi / n)
        D = np.stack([np.cos(th), np.sin(th)], axis=1)
    else:
        # an even spread over the sphere, the usual golden-angle spiral
        i = np.arange(n) + 0.5
        z = 1.0 - 2.0 * i / n
        rr = np.sqrt(np.maximum(1.0 - z * z, 0.0))
        ph = np.pi * (1.0 + 5.0 ** 0.5) * i
        D = np.stack([rr * np.cos(ph), rr * np.sin(ph), z], axis=1)
    ok = np.ones(len(D), dtype=bool)
    for t in (0.25, 0.5, 0.75, 1.0):
        ok &= domain.contains(root[None, :] + (t * sp) * D)
    return float(ok.mean())


def _trunk_facts(domain, root, aim, stem, p, W, sp):
    """The reasons a trunk can be cut off, as (kinds, sentences)."""
    root = np.asarray(root, float)
    dim = len(root)
    stem = np.asarray(stem, float).reshape(-1, dim)
    kinds, why = [], []
    if not domain.contains(root[None])[0]:
        kinds.append("outside")
        why.append("its root is outside the shape, at ("
                   + ", ".join(f"{x:.2f}" for x in root) + ")")
    # A trunk pointing straight out of a SKIN was the case that started
    # this, and it is not listed: since `surface_stem` a heading with no
    # part along the surface means the trunk starts at its root, which
    # links like any other point.
    asked = p.stem_len * W
    got = float(np.linalg.norm(stem - root, axis=1).max()) if len(stem) else 0.0
    if asked > 0 and got < 0.5 * asked:
        kinds.append("short")
        why.append(f"it ran {got:.3f} of the {asked:.3f} asked for")
    nn = 1 + len(stem)
    # bare only matters when the stem went somewhere: a stem piled up on
    # its own root is cut off whatever is marked bare
    if nn > 1 and p.stem_bare > 0 and got > 0.25 * sp:
        nb = min(1 + int(round(p.stem_bare * (nn - 1))), nn - 1)
        kinds.append("bare")
        free = nn - nb
        why.append(f"bare fraction {p.stem_bare:.2f} leaves only its last "
                   + ("point" if free == 1 else f"{free} points")
                   + " free to link")
    if "outside" not in kinds and "bare" not in kinds:
        # Inside the shape and nothing marked bare. Two different things
        # look like this, and until 20 September 2026 both were reported
        # as the second: a root PINCHED on a point or in a crack, where
        # the shape is narrower than the lattice step, and a root in a
        # piece that genuinely joins nothing. The first is the one Joe
        # met, dragging the trunk onto the tip of a star's spike, and
        # "a small separate piece or a pocket" would have sent him
        # looking for a hole in a star that has none.
        openness = _root_openness(domain, root, sp)
        if openness < 0.30:
            kinds.append("pinched")
            why.append(f"the shape is too narrow where its root sits: a "
                       f"lattice step of {sp:.3f} stays inside in only "
                       f"{openness:.0%} of the directions round it, "
                       f"against about half for a root anywhere on a "
                       f"plain edge, so almost nothing in the lattice is "
                       f"both near enough and in sight of it")
        else:
            kinds.append("isolated")
            why.append("its root is in a part of the shape that joins "
                       "nothing else, such as a small separate piece or "
                       "a pocket")
    return kinds, why


def _trunk_fix(kinds):
    """One line of what to do, for the reasons found."""
    fix, zero = [], []
    if "outside" in kinds:
        fix.append("start the trunk inside the shape, or where it crosses "
                   "the surface")
    if "isolated" in kinds:
        fix.append("start the trunk in the main body of the shape")
    if "pinched" in kinds:
        fix.append("move the trunk in off the point or crack it sits on, "
                   "into the wider part of the shape")
    if "bare" in kinds:
        zero += ["trunk length", "bare fraction"]
    if zero:
        fix.append("set " + " or ".join(zero) + " to 0")
    return ", or ".join(fix)


def _kids_of(parent, n):
    kids = [[] for _ in range(n)]
    for w in range(n):
        if parent[w] >= 0:
            kids[parent[w]].append(w)
    return kids


def _move_ok(domain, Xn, neighbours):
    """True where a node may sit at Xn: the node is inside the shape and so
    is every segment joining it to its neighbours. Testing the segments,
    not just the node, is what stops a vessel cutting across a concavity
    while both of its endpoints stay legally inside."""
    ok = domain.contains(Xn)
    for V in neighbours:
        for t in (0.25, 0.5, 0.75):
            ok &= domain.contains(Xn + t * (V - Xn))
    return ok


def relax_junctions(pos, parent, flow, murray, domain=None, sweeps=14,
                    damp=0.6):
    """Settle every Y at its Murray-weighted balance point: thick branches
    pull hard, thin twigs pull gently. Chain vertices are left alone, or
    every branch would straighten into a long bare line. Any move that
    would leave the shape is undone."""
    P = pos.copy()
    n = len(P)
    kids = _kids_of(parent, n)
    j = np.array([i for i in range(n)
                  if parent[i] >= 0 and len(kids[i]) == 2])
    if len(j) == 0:
        return P
    c1 = np.array([kids[i][0] for i in j])
    c2 = np.array([kids[i][1] for i in j])
    pa = parent[j]
    e = 2.0 / murray
    wA, wB, wC = flow[j] ** e, flow[c1] ** e, flow[c2] ** e
    for _ in range(sweeps):
        X, A, B, C = P[j], P[pa], P[c1], P[c2]
        dA = np.maximum(np.linalg.norm(X - A, axis=1), 1e-9)
        dB = np.maximum(np.linalg.norm(X - B, axis=1), 1e-9)
        dC = np.maximum(np.linalg.norm(X - C, axis=1), 1e-9)
        num = ((wA / dA)[:, None] * A + (wB / dB)[:, None] * B
               + (wC / dC)[:, None] * C)
        den = (wA / dA + wB / dB + wC / dC)[:, None]
        Xn = _snap(domain, X + damp * (num / den - X))
        if domain is not None:
            bad = ~_move_ok(domain, Xn, (A, B, C))
            Xn[bad] = X[bad]
        P[j] = Xn
    return P

def smooth_chains(pos, parent, domain=None, iters=6, strength=0.5):
    P = pos.copy()
    n = len(P)
    kids = _kids_of(parent, n)
    mov = np.array([w for w in range(n)
                    if parent[w] >= 0 and len(kids[w]) == 1])
    if len(mov) == 0:
        return P
    pa = parent[mov]
    kid = np.array([kids[w][0] for w in mov])
    for _ in range(iters):
        X = P[mov]
        Xn = _snap(domain, X + strength * (0.5 * (P[pa] + P[kid]) - X))
        if domain is not None:
            bad = ~_move_ok(domain, Xn, (P[pa], P[kid]))
            Xn[bad] = X[bad]
        P[mov] = Xn
    return P


def straighten_mains(pos, parent, flow, murray, domain=None, amount=0.0,
                    iters=24, power=1.0):
    """Give the network a fractal wiggle: big vessels straight, small ones
    not.

    Why this and not more smoothing. The wiggle in a LARGE vessel does not
    live in its chain vertices, which `smooth_chains` already relaxes. It
    lives at its junctions, which are deliberately left where
    `relax_junctions` settled them, and a trunk with fifty side branches
    gets deflected a little at every one. Smoothing harder only straightens
    the twigs, which is backwards: measured, uniform extra smoothing took
    the thinnest vessels from 11.8 to 5.3 and the mid-size ones only from
    20.9 to 16.9.

    So instead each node is pulled toward the midpoint of its parent and
    its THICKEST child, ignoring the side branches. That is the vessel's
    own course. The strength rises with the vessel's size, so a trunk runs
    straight through its own forks and a capillary is left to wander.

    Any step that would take a node, or one of the vessels joining it,
    outside the shape is undone.
    """
    if amount <= 0:
        return pos
    P = pos.copy()
    n = len(P)
    kids = _kids_of(parent, n)
    s = np.log(np.maximum(flow, 1.0)) / max(np.log(max(flow.max(), 2.0)), 1e-9)
    mov, pa, ch = [], [], []
    for i in range(n):
        if parent[i] >= 0 and kids[i]:
            mov.append(i)
            pa.append(parent[i])
            ch.append(max(kids[i], key=lambda k: flow[k]))
    if not mov:
        return P
    mov = np.array(mov)
    pa = np.array(pa)
    ch = np.array(ch)
    # Every OTHER child, as flat pairs. The node is pulled onto the course
    # of its parent and its THICKEST child, which is the point of this
    # routine, but the legality check has to cover the side branches too:
    # moving the node moves their first segment as well, and nothing else
    # ever checks it. Measured inside a curved mesh, that let 1 to 4
    # segments bulge out through the wall. relax_junctions and
    # smooth_chains do not have the gap, because the neighbours they
    # already check are all the neighbours there are.
    side_m, side_k = [], []
    for m, i in enumerate(mov):
        for k in kids[i]:
            if k != ch[m]:
                side_m.append(m)
                side_k.append(k)
    side_m = np.array(side_m, int)
    side_k = np.array(side_k, int)
    # Past 1.0 the per-step strength is held and the number of passes
    # grows instead. Raising the strength further would only push every
    # size toward the same ceiling and flatten the taper back out; more
    # passes at the same size-graded strength straightens the big vessels
    # further while a twig, whose strength is near zero, still never moves.
    w = np.clip(0.7 * min(amount, 1.0) * s[mov] ** power, 0.0, 0.95)[:, None]
    iters = int(round(iters * max(amount, 1.0)))
    for _ in range(int(iters)):
        Xn = _snap(domain, P[mov] + w * (0.5 * (P[pa] + P[ch]) - P[mov]))
        if domain is not None:
            bad = ~_move_ok(domain, Xn, (P[pa], P[ch]))
            if len(side_m):
                A, V = Xn[side_m], P[side_k]
                good = np.ones(len(A), dtype=bool)
                for t in (0.25, 0.5, 0.75):
                    good &= domain.contains(A + t * (V - A))
                bad[side_m[~good]] = True
            Xn[bad] = P[mov][bad]
        P[mov] = Xn
    return P


def pull_inside(pos, parent, domain, safe, tries=10):
    """Pull back any vessel that ended up crossing the shape's wall.

    The relaxations move every node at once, and each move is checked
    against where its neighbours WERE, not where they are about to be. So
    two neighbours can each move legally and still leave the segment
    between them poking through the wall. In the plane, with outlines as
    gentle as a circle or a lung, this never fired. Inside a curved mesh
    it does: measured on the bean, 1 to 7 segments of a few thousand.

    `safe` is where the nodes sat before any relaxation, which came off the
    routing lattice whose every edge `build_graph` had already tested. So
    stepping back toward it is always a way out, and halving gets there in
    a few tries while giving up as little of the smoothing as possible.

    On any shape where nothing is outside, and that is every 2D shape this
    project has, the first test passes and not a single coordinate moves.
    """
    if domain is None:
        return pos
    P = pos.copy()
    w = np.array([i for i in range(len(P)) if parent[i] >= 0])
    if not len(w):
        return P
    pw = np.asarray(parent)[w]
    for _ in range(int(tries)):
        bad = np.zeros(len(w), dtype=bool)
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):
            bad |= ~domain.contains(P[pw] + t * (P[w] - P[pw]))
        if not bad.any():
            break
        touch = np.zeros(len(P), dtype=bool)
        touch[w[bad]] = True
        touch[pw[bad]] = True
        # the midpoint of two points ON a surface is not on it, so this
        # step needs putting back like every other one
        P[touch] = _snap(domain, 0.5 * (P[touch] + safe[touch]))
    return P


def taper(r, tip_pt, trunk_pt):
    """Line widths from Murray radii: `tip_pt` at the thinnest vessel,
    `trunk_pt` at the thickest, straight-line between.

    This was written out in six places, and every one of them threw on
    `r.min()` when the solve came back with a root and no branches:
    numpy's "zero-size array to reduction operation minimum which has no
    identity". Out of a Qt slot that meant Joe was shown a numpy error
    instead of the engine's own account of why his trunk reached nothing,
    and then every later redraw threw the same way, so moving any slider
    raised it again. The 3D preview had already been given its own guard;
    the flat one had not. An empty network has no widths, so say so and
    let the caller draw nothing.
    """
    r = np.asarray(r, float)
    if r.size == 0:
        return r
    return tip_pt + (trunk_pt - tip_pt) * (r - r.min()) / (np.ptp(r) + 1e-12)


# ----------------------------------------------------------------------
# Network object
# ----------------------------------------------------------------------
class Network:
    def __init__(self, pos, parent, flow, murray, domain):
        self.pos, self.parent, self.flow = pos, parent, flow
        self.murray, self.domain = murray, domain

    @property
    def radius(self):
        return self.flow ** (1.0 / self.murray)

    def segments(self):
        # dtype=int matters when the list is EMPTY: np.array([]) is float,
        # and indexing with it raises "arrays used as indices must be of
        # integer type" rather than returning nothing. A network can come
        # out with a root and no branches, and when it does, every redraw
        # and every mesh build then threw for as long as it was in hand.
        w = np.array([i for i in range(len(self.pos))
                      if self.parent[i] >= 0], dtype=int)
        return self.pos[self.parent[w]], self.pos[w], self.flow[w]

    @property
    def empty(self):
        """True when the solve produced a root and nothing else. Worth
        asking before drawing or meshing: there is no radius range, no
        extent and nothing to say."""
        return not np.any(np.asarray(self.parent) >= 0)

    def depth(self):
        """Path length from the root, for growth animation."""
        n = len(self.pos)
        kids = _kids_of(self.parent, n)
        root = int(np.argmax(np.asarray(self.parent) < 0))
        d = np.zeros(n)
        stack = [root]
        while stack:
            w = stack.pop()
            for c in kids[w]:
                d[c] = d[w] + np.linalg.norm(self.pos[c] - self.pos[w])
                stack.append(c)
        return d

    def bifurcation_angles(self):
        kids = _kids_of(self.parent, len(self.pos))
        out = []
        for i in range(len(self.pos)):
            if len(kids[i]) == 2:
                u = self.pos[kids[i][0]] - self.pos[i]
                v = self.pos[kids[i][1]] - self.pos[i]
                nu, nv = np.linalg.norm(u), np.linalg.norm(v)
                if nu > 1e-12 and nv > 1e-12:
                    out.append(np.degrees(np.arccos(
                        np.clip(u @ v / (nu * nv), -1, 1))))
        return np.array(out)

    def outside_count(self):
        """Vessel segments leaving the growth region. Must be 0: the whole
        network, trunk included, lives inside the shape."""
        a, b, _ = self.segments()
        bad = np.zeros(len(a), dtype=bool)
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):
            bad |= ~self.domain.contains(a + t * (b - a))
        return int(bad.sum())

    def stats(self):
        ang = self.bifurcation_angles()
        return (f"{len(self.pos)} nodes, trunk/twig radius "
                f"{self.flow.max() ** (1 / self.murray):.1f}x, "
                f"bifurcation angle mean {ang.mean():.0f} deg, "
                f"{self.outside_count()} segments outside the shape")

    # ---------------- rendering ----------------
    def seg_colors(self, color="black", color_by=None, cmap="viridis"):
        """One RGBA colour per segment, in segment order.

        The ONE place the colour of a vessel is decided, so the screen,
        the PNG and the SVG cannot drift apart. Until 20 September 2026
        the shading lived inside `draw` and `to_svg` wrote a single
        stroke, so a network coloured by Thickness or Depth exported in
        one flat colour (feature request 12).

        color_by: None, 'thickness', or 'depth'.
        """
        _, _, f = self.segments()
        if color_by == "thickness":
            val = np.log(f)
        elif color_by == "depth":
            d = self.depth()
            val = d[[i for i in range(len(self.pos)) if self.parent[i] >= 0]]
        else:
            val = None
        # `len(val)` for the same reason as `taper`: a root and no
        # branches leaves nothing to take a minimum of.
        if val is None or len(val) == 0:
            return np.tile(np.array(to_rgba(color), float), (len(f), 1))
        return plt.get_cmap(cmap)((val - val.min())
                                  / (np.ptp(val) + 1e-12))

    def draw(self, ax, trunk_pt=4.0, tip_pt=0.35, color="black",
             color_by=None, cmap="viridis", outline=True):
        """color_by: None, 'thickness', or 'depth'."""
        a, b, f = self.segments()
        r = f ** (1.0 / self.murray)
        lw = taper(r, tip_pt, trunk_pt)
        segs = np.stack([a, b], axis=1)
        order = np.argsort(lw)
        cols = self.seg_colors(color, color_by, cmap)[order]
        ax.add_collection(LineCollection(segs[order], linewidths=lw[order],
                                         colors=cols, capstyle="round"))
        if outline:
            self.domain.outline(ax)
        lo, hi = self.domain.bounds()
        pad = 0.04 * (hi - lo)
        ax.set_xlim(lo[0] - pad[0], hi[0] + pad[0])
        ax.set_ylim(lo[1] - pad[1], hi[1] + pad[1])
        ax.set_aspect("equal")
        ax.set_axis_off()

    def svg_body(self, tx, trunk_pt=6.0, tip_pt=0.4, stroke="#000000",
                 color_by=None, cmap="viridis"):
        """The vessel segments as SVG elements, for a caller that is
        building the file: `tx` maps world points to file pixels.

        Split out of `to_svg` on 20 September 2026 so that the same lines
        can go into a LAYERED file beside the drawing and the routing
        grid (feature request 12). A colour per segment rather than one
        stroke on the group, because Thickness and Depth have to arrive
        in Illustrator looking like the screen.
        """
        a, b, f = self.segments()
        r = f ** (1.0 / self.murray)
        wpt = taper(r, tip_pt, trunk_pt)
        ax_, ay_ = tx(a)
        bx_, by_ = tx(b)
        # One stroke on the GROUP when the whole network is one colour,
        # which is every file this wrote before today: byte for byte the
        # same lines, so an old export and a new one of the same network
        # are the same file.
        cols = (None if color_by is None else
                self.seg_colors(stroke, color_by, cmap))
        out = [f'<g stroke="{stroke}" fill="none" stroke-linecap="round">'
               if cols is None else
               '<g fill="none" stroke-linecap="round">']
        for i in np.argsort(wpt):
            col = "" if cols is None else f' stroke="{to_hex(cols[i])}"'
            out.append(f'<line x1="{ax_[i]:.2f}" y1="{ay_[i]:.2f}" '
                       f'x2="{bx_[i]:.2f}" y2="{by_[i]:.2f}"{col} '
                       f'stroke-width="{wpt[i]:.2f}"/>')
        out.append("</g>")
        return "\n".join(out) + "\n"

    def to_svg(self, path, px_per_unit=500, trunk_pt=6.0, tip_pt=0.4,
               stroke="#000000", color_by=None, cmap="viridis"):
        """Write an SVG for Illustrator. One line per vessel segment, with
        stroke width set from the Murray radius."""
        lo, hi = self.domain.bounds()
        W = (hi[0] - lo[0]) * px_per_unit
        H = (hi[1] - lo[1]) * px_per_unit

        def tx(p):
            return ((p[:, 0] - lo[0]) * px_per_unit,
                    (hi[1] - p[:, 1]) * px_per_unit)
        with open(path, "w") as fh:
            fh.write(f'<svg xmlns="http://www.w3.org/2000/svg" '
                     f'width="{W:.0f}" height="{H:.0f}" '
                     f'viewBox="0 0 {W:.0f} {H:.0f}">\n')
            fh.write(self.svg_body(tx, trunk_pt, tip_pt, stroke,
                                   color_by, cmap))
            fh.write("</svg>\n")
        return path


# ----------------------------------------------------------------------
# Morphometry. Nothing in the solver uses any of this: it exists to
# MEASURE a finished network against published anatomy, which is the one
# objective test of plausibility this project has. Costs nothing unless
# called.
# ----------------------------------------------------------------------
def strahler_order(parent):
    """Horton-Strahler order per NODE, where a node's order is the order
    of the vessel arriving at it. Leaves are 1; a node whose two thickest
    children tie at k is k + 1, otherwise it takes its largest child's.

    Order is the stable way to say how far down the tree a vessel is.
    Depth-from-root is not, because on a lopsided tree two vessels of the
    same calibre can sit at very different depths, and lopsided is
    exactly what `Params.flow_var` makes.
    """
    parent = np.asarray(parent)
    n = len(parent)
    kids = [[] for _ in range(n)]
    for i in range(n):
        if parent[i] >= 0:
            kids[parent[i]].append(i)
    # deepest first, iteratively: a tree of 300,000 nodes overflows
    # Python's recursion limit long before it troubles memory
    order, stack = [], [i for i in range(n) if parent[i] < 0]
    while stack:
        x = stack.pop()
        order.append(x)
        stack.extend(kids[x])
    s = np.ones(n, dtype=int)
    for x in reversed(order):
        k = kids[x]
        if not k:
            continue
        o = sorted(s[c] for c in k)
        s[x] = o[-1] + 1 if len(o) > 1 and o[-2] == o[-1] else o[-1]
    return s


def vessels_by_order(net):
    """Split the network into VESSELS, a vessel being a maximal run of
    edges of one Strahler order, and return (order, length, radius) per
    vessel.

    Per vessel and not per edge, and the difference is not cosmetic. This
    solver's edges are lattice edges, so they are all about the same
    length by construction; measuring length per edge gives a Horton
    length ratio of 1.03 whatever the network looks like, which is a
    statement about the lattice and not about the tree.
    """
    parent, pos = np.asarray(net.parent), np.asarray(net.pos)
    n = len(parent)
    s = strahler_order(parent)
    kids = [[] for _ in range(n)]
    for i in range(n):
        if parent[i] >= 0:
            kids[parent[i]].append(i)
    elen = np.linalg.norm(pos - pos[np.maximum(parent, 0)], axis=1)
    r = np.maximum(np.asarray(net.flow, float), 0.0) ** (1.0 / net.murray)

    out = []
    for start in range(n):
        pa = parent[start]
        if pa < 0:
            continue
        # the head of a run: anything whose parent continues straight on
        # at the same order is in the middle of one, not at its start
        if parent[pa] >= 0 and len(kids[pa]) == 1 and s[pa] == s[start]:
            continue
        L, R, x = 0.0, [], start
        while True:
            L += elen[x]
            R.append(r[x])
            k = kids[x]
            if len(k) == 1 and s[k[0]] == s[x]:
                x = k[0]
            else:
                break
        out.append((int(s[start]), float(L), float(np.mean(R))))
    return np.array(out, float).reshape(-1, 3)


def morphometry(net, min_per_order=2):
    """The Horton ratios, and the per-order table they come from.

    Rb, Rl and Rd are the fitted factors by which the vessel COUNT falls
    and the mean LENGTH and mean DIAMETER rise with each step of Strahler
    order. They are how the hepatic and pulmonary morphometry literature
    compares a synthetic tree with a real one.

    **The BRANCH-ORDER RULE is what drives these, and the app ships with
    it off.** Measured on the lung at 4,762 tips over five seeds,
    everything else at the app's defaults:

        join_strength      Rb            Rl            Rd
            0.0 (app)   1.96 +- 0.17  1.06 +- 0.03  1.63 +- 0.04
            0.7         2.80 +- 0.20  1.33 +- 0.01  1.58 +- 0.03
            1.6         2.79 +- 0.05  1.45 +- 0.03  1.55 +- 0.01
            3.0         2.82 +- 0.08  1.51 +- 0.04  1.52 +- 0.03
        published            3.0           1.6           1.6

    The gain from 0 to about 0.7 is large and held on all six flat shapes
    tried. Above 0.7 the differences sit inside the seed noise. Rl of 1.06
    at 0 says why the default is wrong: with twigs free to sprout straight
    off trunks, vessel length stops growing with order altogether.

    **QUOTE A TIP COUNT WITH ANY FIGURE FROM THIS.** The ratios climb with
    density and do not plateau: same lung and hierarchy, Rb 2.36 at 440
    tips rising to 2.88 at 18,000, Rl 1.19 to 1.39. Orders present go 5.2
    to 7.8, against about 17 in a real lung, so this is always a
    comparison against a truncated tree. Two networks of different tip
    counts cannot be compared at all.

    Orders with fewer than `min_per_order` vessels are dropped from the
    fit: the top two or three orders of any network hold a handful of
    vessels each and would otherwise swing the slope on their own. Read
    the ratios with that in mind, and read the table rather than only the
    three numbers.
    """
    V = vessels_by_order(net)
    rows = []
    if len(V):
        for k in range(1, int(V[:, 0].max()) + 1):
            m = V[:, 0] == k
            if m.sum() < min_per_order:
                continue
            rows.append((k, int(m.sum()), float(V[m, 1].mean()),
                         float(V[m, 2].mean())))

    def ratio(col):
        if len(rows) < 2:
            return float("nan")
        v = np.array([r[col] for r in rows], float)
        if not np.all(v > 0):
            return float("nan")
        g = np.polyfit(np.arange(len(v)), np.log(v), 1)[0]
        return float(np.exp(abs(g)))

    return dict(orders=rows, n_vessels=len(V),
                Rb=ratio(1), Rl=ratio(2), Rd=ratio(3))


def morphometry_report(net, min_per_order=2):
    """`morphometry` as text, for reading in a terminal."""
    m = morphometry(net, min_per_order)
    out = [f"{'order':>6} {'vessels':>8} {'mean len':>10} {'mean rad':>10}"]
    for k, c, L, R in m["orders"]:
        out.append(f"{k:>6} {c:>8,d} {L:>10.4f} {R:>10.3f}")
    out.append(f"  Rb {m['Rb']:.2f}   Rl {m['Rl']:.2f}   Rd {m['Rd']:.2f}"
               f"   ({m['n_vessels']:,} vessels)")
    out.append("  published human pulmonary arterial: "
               "Rb ~3.0  Rl ~1.6  Rd ~1.6")
    return "\n".join(out)


# ----------------------------------------------------------------------
# Top level
# ----------------------------------------------------------------------
def guide_q(mid, guide, n_terminals, spacing, strength=1.0, floor=0.004):
    """Seed edge traffic from a network already grown at lower density.

    Every edge of the new, finer graph looks for the nearest vessel of the
    guide. If it finds one within a corridor and that vessel was carrying a
    real share of the flow, the edge starts out already believing that
    share of traffic runs along it. The solver then refines rather than
    starting again, so a dense render keeps the layout the draft found.

    It is a starting point, not a constraint. Every pass renegotiates it,
    which is the only kind of rule this solver does not eventually undo.
    """
    a, b, f = guide.segments()
    frac = f / max(float(guide.flow.max()), 1.0)
    keep = frac >= floor
    if not keep.any():
        return None
    gm = 0.5 * (a[keep] + b[keep])
    gf = frac[keep]
    # The corridor is set by the GUIDE's own resolution, not the new
    # graph's. Scaled to the fine spacing it collapses to nothing as the
    # density rises, and the guide silently stops working: measured, it
    # halved the drift at 4,500 terminals and did nothing at 45,000.
    glen = np.linalg.norm(b - a, axis=1)
    rad = max(1.5 * float(np.median(glen)), 0.9 * spacing)
    d, j = cKDTree(gm).query(mid, distance_upper_bound=rad)
    hit = np.isfinite(d)
    q = np.ones(len(mid))
    if hit.any():
        w = np.exp(-(d[hit] / rad) ** 2)
        q[hit] = 1.0 + strength * w * gf[j[hit]] * n_terminals
    return q


def build(domain, p=None, cost_image=None, cost_strength=1.6, root=None,
          stem_dir=None, on_iter=None, guide=None, terminals=None):
    """Grow a network filling `domain`. Everything stays inside the shape.

    root: where the supply enters, on the edge or in the interior. A point
    given outside the shape snaps to the nearest inside point.
    stem_dir: direction of the trunk stem (only used when p.stem_len > 0);
    default is toward the shape's deep interior.
    cost_image: path to a grayscale PNG, or an ImageField. Dark paints
    cheap travel, so vessels crowd into dark areas.
    terminals: where the TIPS are allowed to be, from netgrow_target.
    None scatters them evenly through the whole shape, which is what
    every version until now did. Given one, the shape still says
    where the branches may TRAVEL and the target says where they
    must ARRIVE, so the network reaches for a place instead of
    filling the shape. p.boundary_inlets is then ignored.
    """
    p = p or Params()
    rng = np.random.default_rng(p.seed)
    lo, hi = domain.bounds()
    W = float(max(hi - lo))
    sp = p.spacing * W

    root = domain.default_root() if root is None else np.asarray(root, float)
    if not domain.contains(root)[0]:
        root = domain.snap_inside(root)

    # the trunk stem: a straight run laid INSIDE the shape from the root
    dim = len(root)
    stem = np.zeros((0, dim))
    if p.stem_len > 0 and dim == 3 and getattr(domain, "project", None):
        # on a skin the run goes ALONG the surface; see surface_stem
        rs = np.random.default_rng(p.seed + 17)
        R = np.radians(p.stem_wiggle) * (1.0 if rs.random() < 0.5 else -1.0)
        ph = rs.random() * 2 * np.pi
        stem = surface_stem(
            domain, root, (np.asarray(stem_dir, float) if stem_dir is not None
                           else domain.inside_point() - root),
            max(int(np.ceil(p.stem_len * W / sp)), 1), sp, R, ph)
    elif p.stem_len > 0:
        d = (np.asarray(stem_dir, float) if stem_dir is not None
             else domain.inside_point() - root)
        nd = np.linalg.norm(d)
        d = d / nd if nd > 1e-9 else _down(dim)
        # Where the stem is pointing after a deviation of `dev`. The plane
        # turns an angle, which is the only thing it can do. In space the
        # meander runs in the plane the aimed direction and one fixed
        # perpendicular span, which is the same bow with the same control,
        # free to lie anywhere. The 2D branch is kept as its own
        # expression rather than written as a rotation, because
        # cos(th0 + dev) and cos(dev)cos(th0) - sin(dev)sin(th0) agree in
        # algebra and not in the last bit of a float.
        if dim == 2:
            th0 = np.arctan2(d[1], d[0])

            def aim(dev):
                th = th0 + dev
                return np.array([np.cos(th), np.sin(th)])
        else:
            e = _perp(d)

            def aim(dev):
                return np.cos(dev) * d + np.sin(dev) * e
        n_steps = max(int(np.ceil(p.stem_len * W / sp)), 1)
        # organic meander: a smooth bow plus a subtle S-curve, fading to
        # zero at both ends so the trunk leaves the root and arrives on
        # its aimed course. A step that would exit falls back to straight.
        rs = np.random.default_rng(p.seed + 17)
        R = np.radians(p.stem_wiggle) * (1.0 if rs.random() < 0.5 else -1.0)
        ph = rs.random() * 2 * np.pi
        def step_ok(p, q2):
            """The whole step, not just where it lands. The stem chain is
            forced into the routing graph without going through
            build_graph, so nothing else ever looks at these segments, and
            a straight step between two points that are both inside can
            still cut out through a curved wall. Measured on the Zygote
            lung, two segments of 3,015 did exactly that, right at the
            hilum where the trunk enters along the surface."""
            probe = [q2[None]] + [(p + t * (q2 - p))[None]
                                  for t in (0.25, 0.5, 0.75)]
            return bool(domain.contains(np.vstack(probe)).all())

        run, q = [], root.copy()
        for i in range(n_steps):
            u = (i + 0.5) / n_steps
            dev = R * np.sin(np.pi * u) * (0.75
                                           + 0.45 * np.sin(2 * np.pi * u + ph))
            q2 = _snap(domain, (q + sp * aim(dev))[None])[0]
            if not step_ok(q, q2):
                q2 = _snap(domain, (q + sp * aim(0.0))[None])[0]
                if not step_ok(q, q2):
                    break
            run.append(q2.copy())
            q = q2
        if run:
            stem = np.array(run)
    ns = 1 + len(stem)                  # root + stem nodes

    # Tips grown in rounds (feature request 36) replace the scattered tips
    # altogether: no outline inlets, no sprinkle, and the rounds in place
    # of the one solve below. Only where the rounds are known to work; a
    # request anywhere else is noted on the network and the tips are
    # scattered as always.
    grows = bool(p.grow) and terminals is None and dim == 2
    if terminals is None:
        bpts = (domain.boundary_points(0.9 * p.inlet_spacing * W)
                if p.boundary_inlets and not grows else np.zeros((0, dim)))
    else:
        # The tips were asked for by name, so they are forced into the
        # lattice as fixed nodes and land exactly where they were asked
        # for. They are then the ONLY sources: both the outline inlets
        # and the interior sprinkle are skipped.
        bpts = np.asarray(terminals.points(p.inlet_spacing * W, rng),
                          float).reshape(-1, dim)
        if len(bpts):
            bpts = bpts[domain.contains(bpts)]
        if len(bpts) < 2:
            raise RuntimeError(
                "the terminal target holds fewer than two points inside "
                "the shape. Widen it, or lower inlet_spacing.")
    fixed = np.vstack([root[None, :], stem, bpts])
    # A terminal landing exactly on the root, or on a stem node, costs
    # that node its place in the triangulation half the time and the
    # whole network with it. See keep_first_of_coincident. Nothing else
    # weeds these out: the lattice points below are held off every fixed
    # point by 0.6 spacings, but the fixed points were never compared
    # with each other.
    keep = keep_first_of_coincident(fixed, protect=(0,))
    n_merged = int((~keep).sum())
    if n_merged:
        k_stem = len(stem)
        stem = stem[keep[1:1 + k_stem]]
        bpts = bpts[keep[1 + k_stem:]]
        ns = 1 + len(stem)
        fixed = np.vstack([root[None, :], stem, bpts])

    pin = sample_points(domain, sp, rng, seed_at=root,
                        fast=p.fast_sample, pattern=p.lattice,
                        jitter=p.jitter)[1:]
    if len(pin):
        dref, _ = cKDTree(fixed).query(pin)
        pin = pin[dref > 0.6 * sp]
    if terminals is not None:
        # A target may also refine the lattice near itself. Confining the
        # tips to a line makes the routing points grow as the SQUARE of
        # the tip count, because the tips get finer along one dimension
        # while the lattice still has to cover two. Fine only where it is
        # needed puts that back to nearly linear.
        ref = getattr(terminals, "lattice_points", None)
        if ref is not None:
            pin = ref(pin, bpts, fixed, domain, sp, W, rng)
    pts = np.vstack([fixed, pin])

    edges, L0, mid = build_graph(pts, domain, max_edge=2.4 * sp)
    if ns > 1:
        # make sure the stem chain itself is present
        eset = {(int(a), int(b)) for a, b in edges}
        add = np.array([[i, i + 1] for i in range(ns - 1)
                        if (i, i + 1) not in eset])
        if len(add):
            edges = np.vstack([edges, add])
            L0 = np.concatenate([L0, np.linalg.norm(
                pts[add[:, 0]] - pts[add[:, 1]], axis=1)])
            mid = np.vstack([mid, 0.5 * (pts[add[:, 0]] + pts[add[:, 1]])])
        # all flow must leave the root through the stem, and the first
        # stretch of the trunk is bare: no side connections near the entry
        #
        # Capped at ns - 1, so the LAST stem node always keeps its
        # connections. Without the cap a short stem and a high stem_bare
        # mark every stem node bare, and then the trunk is joined to
        # nothing at all: Dijkstra leaves the root, walks the chain, and
        # stops. The whole network comes back as a single node.
        #
        # Measured on Joe's lung with his own settings, stem_bare 0.8 and
        # a stem that managed 3 nodes: 1 + round(0.8 * 2) = 3, which is
        # the whole stem. It is a latent fault in the plane too, and only
        # showed up here because a stem in a mesh is short.
        n_bare = min(1 + int(round(p.stem_bare * (ns - 1))), ns - 1)
        e0, e1 = edges[:, 0], edges[:, 1]
        is_chain = (e0 < ns) & (e1 < ns) & (np.abs(e0 - e1) == 1)
        keep = ~(((e0 < n_bare) | (e1 < n_bare)) & ~is_chain)
        edges, L0, mid = edges[keep], L0[keep], mid[keep]

    cost = L0.copy()
    if p.noise_amp > 0:
        cost = cost * np.exp(p.noise_amp * noise_field(
            mid, np.random.default_rng(p.noise_seed), scale=W / 2))
    if cost_image is not None:
        fld = (cost_image if isinstance(cost_image, ImageField)
               else ImageField(cost_image, domain))
        cost = cost * np.exp(cost_strength * (fld(mid) - 0.5))
    if terminals is not None:
        # A target may also say how the branches are to ARRIVE, not just
        # where. Without this a row of collinear tips is served most
        # cheaply by one pipe running ALONG the row, which is a gutter,
        # not a tree. The hook hands the target the whole graph and the
        # terminal node indices and takes a per-edge multiplier back, so
        # all of that thinking lives in netgrow_target.
        shape = getattr(terminals, "edge_cost", None)
        if shape is not None:
            cost = cost * shape(pts, edges, mid,
                                np.arange(ns, ns + len(bpts)), W)
    if ns > 1:
        # the stem is cheap so the trunk gathers along it, and joining it
        # mid-course costs extra: a thick limb amortizes the toll over its
        # whole flow, a single-inlet twig cannot, so the trunk collects a
        # few substantial branches instead of a fuzz of small ones
        e0, e1 = edges[:, 0], edges[:, 1]
        on_stem = (e0 < ns) & (e1 < ns) & (np.abs(e0 - e1) == 1)
        cost[on_stem] = L0[on_stem] * p.stem_pull
        joins = ((e0 < ns) | (e1 < ns)) & ~on_stem
        cost[joins] *= p.stem_join_penalty

    # inlets: every boundary point, plus an even interior sprinkling.
    # With a target the boundary slot holds the target's own points and
    # the sprinkle does not happen.
    source = np.zeros(len(pts))
    source[ns:ns + len(bpts)] = 1.0
    if terminals is None and not grows:
        tp = sample_points(domain, p.inlet_spacing * W,
                           np.random.default_rng(p.seed + 5),
                           fast=p.fast_sample, pattern=p.lattice,
                           jitter=p.jitter)
        tid = np.unique(cKDTree(pts).query(tp)[1])
        source[tid[tid >= ns]] = 1.0
    source[0] = 0.0
    # Count the inlets BEFORE the weights vary. n_inlets used to be
    # source.sum(), which is the same number only while every terminal
    # carries exactly 1.0, and the panel reports it as a tip count.
    n_inlets = int((source > 0).sum())
    source = vary_flow(source, p.flow_var, p.seed)

    q0 = None
    # Not for grown tips: a draft grown in rounds is a preview of the LOOK
    # of the growth, and its vessels are where ITS rounds put them, so
    # there is no layout for a final to follow.
    if guide is not None and p.guide_strength > 0 and not grows:
        q0 = guide_q(mid, guide, float(source.sum()), sp,
                     strength=p.guide_strength)
    zone = None
    if p.stem_clear > 0 and ns > 1:
        zone = StemZone(pts, [np.arange(ns)], edges, mid, p, W)
    grown = None
    if grows:
        import netgrow_demand
        parent, flow, grown = netgrow_demand.grow_rounds(
            pts, ns, edges, cost, p, W, on_iter=on_iter, zone=zone)
        n_inlets = grown["tips"]
    else:
        parent, flow = path_tree(len(pts), edges, cost, 0, source, p,
                                 on_iter=on_iter, q0=q0, zone=zone)
    P, par, flw = prune(pts, parent, flow)
    if p.binarize:
        P, par, flw = binarize(P, par, flw, domain=domain)
    safe = P.copy()          # off the lattice, every edge already tested
    if p.binarize:
        P = relax_junctions(P, par, flw, p.murray, domain=domain)
    P = smooth_chains(P, par, domain=domain)
    P = straighten_mains(P, par, flw, p.murray, domain=domain,
                         amount=p.straighten)
    P = pull_inside(P, par, domain, safe)

    net = Network(P, par, flw, p.murray, domain)
    net.n_merged = n_merged
    net.n_inlets = n_inlets
    net.n_points = len(pts)
    net.n_stem = ns
    # How the rounds went, or None for scattered tips; and, when rounds
    # were asked for where they cannot run yet, why not.
    net.grown = grown
    net.grow_skipped = None
    if p.grow and not grows:
        net.grow_skipped = (
            "a 3D shape" if dim == 3 else
            "a tips target" if terminals is not None else "this shape")
    if p.keep_lattice:
        # The routing graph as the solver actually used it: after the
        # stem chain was forced in and after the bare stretch of trunk
        # had its side connections cut, so what is kept is what Dijkstra
        # was allowed to travel on and not an idealised version of it.
        net.lattice = {"pts": pts, "edges": edges}
    if zone is not None:
        net.n_refused = zone.n_refused
        net.n_offered_zone = n_inlets
    if net.empty:
        # Nothing drew flow. Say why when the reason is the trunk, which
        # is the case that sent Joe to the wrong controls. Only a failed
        # solve pays for this, so every network that grows is untouched.
        from scipy.sparse.csgraph import breadth_first_order
        g = coo_matrix((np.ones(len(edges)), (edges[:, 0], edges[:, 1])),
                       shape=(len(pts), len(pts)))
        seen = breadth_first_order(g, 0, directed=False,
                                   return_predecessors=False)
        reached = int((seen >= ns).sum())
        if reached == 0:
            net.why_empty, _ = trunk_cut_off(
                domain, root, None if p.stem_len <= 0 else
                (np.asarray(stem_dir, float) if stem_dir is not None
                 else domain.inside_point() - root),
                stem, p, W, sp, reached, len(pts) - ns)
    return net
