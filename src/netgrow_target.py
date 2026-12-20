"""
netgrow_target.py

Where the TIPS are allowed to be, as a thing separate from the shape.

Until now the terminals were scattered evenly through the whole shape, so
the network filled it. This file lets you name a smaller place for them:
a line, a curve, the rim of the shape, or a second smaller area. The
branches still travel anywhere inside the shape, because that is what the
shape is for. They just all have to arrive somewhere in particular.

Nothing here touches the solver. The engines gained one keyword,
`terminals=`, which defaults to None and reproduces every network made so
far exactly, checked by position checksum.

    import netgrow as ng, netgrow_target as tg
    box = tg.BoxDomain(1.4, 1.4)
    net = ng.build(box, p, root=(0, -0.68),
                   terminals=tg.LineTarget.edge_of(box, "top"))

Why it is nearly free. The algorithm already keeps two point sets apart:
the LATTICE, which is the web the branches may travel along, and the
TERMINALS, which are the places that draw flow. Only the second one moves
here. Dijkstra still reaches every lattice node, `prune` still keeps only
the edges that carry traffic, so the parts of the shape no terminal asks
for simply come out empty.
"""

import io
import os
import re

import numpy as np
from scipy.spatial import cKDTree

from netgrow import sample_points


# ----------------------------------------------------------------------
# A rectangle, so the box experiments need no mask PNG.
# Same API as CircleDomain and MaskDomain.
# ----------------------------------------------------------------------
class BoxDomain:
    def __init__(self, width=2.0, height=2.0, center=(0.0, 0.0), inset=0.008):
        self.w = float(width)
        self.h = float(height)
        self.c = np.asarray(center, float)
        d = inset * max(self.w, self.h)
        self.wi = self.w - 2 * d
        self.hi = self.h - 2 * d

    def _half(self, inner=True):
        return (np.array([self.wi, self.hi]) if inner
                else np.array([self.w, self.h])) / 2.0

    def bounds(self):
        e = self._half(False)
        return self.c - e, self.c + e

    def shape_bounds(self):
        return self.bounds()

    def contains(self, pts):
        pts = np.atleast_2d(pts)
        e = self._half()
        return (np.abs(pts[:, 0] - self.c[0]) <= e[0]) & \
               (np.abs(pts[:, 1] - self.c[1]) <= e[1])

    def contains_one(self, x, y):
        e = self._half()
        return bool(abs(x - self.c[0]) <= e[0] and abs(y - self.c[1]) <= e[1])

    def inside_point(self):
        return self.c.copy()

    def default_root(self):
        return self.c + np.array([0.0, -self._half()[1]])   # bottom middle

    def snap_inside(self, p):
        e = self._half()
        return np.clip(np.asarray(p, float), self.c - e, self.c + e)

    def corners(self, inner=True):
        e = self._half(inner)
        x0, y0 = self.c - e
        x1, y1 = self.c + e
        return np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]])

    def boundary_points(self, spacing):
        ring = np.vstack([self.corners(), self.corners()[:1]])
        return _resample(ring, spacing, closed=True)

    def outline(self, ax, **kw):
        r = np.vstack([self.corners(False), self.corners(False)[:1]])
        ax.plot(r[:, 0], r[:, 1],
                **{"color": "0.78", "lw": 1.0, "ls": (0, (4, 3)),
                   "zorder": 0, **kw})


# ----------------------------------------------------------------------
# Resampling a polyline at even spacing
# ----------------------------------------------------------------------
def _resample(poly, spacing, closed=False):
    """Points every `spacing` along a polyline, ends included.

    A line is one dimensional, so the count goes as length/spacing rather
    than as area/spacing^2. That is the one number to keep in mind when
    moving a target from an area onto a line: the same inlet_spacing gives
    far fewer terminals.
    """
    P = _pts(poly)
    if closed and not np.allclose(P[0], P[-1]):
        P = np.vstack([P, P[:1]])
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    total = s[-1]
    if total <= 0:
        return P[:1].copy()
    n = max(int(round(total / spacing)), 1)
    t = (np.arange(n, dtype=float) * (total / n) if closed
         else np.linspace(0.0, total, n + 1))
    return np.stack([np.interp(t, s, P[:, k]) for k in range(P.shape[1])],
                    axis=1)


# ----------------------------------------------------------------------
# Targets. Each one answers `points(spacing, rng)` with the places the
# tips should go, `edge_cost(...)` with how they must be approached, and
# `outline(ax)` so the pictures can show it.
# ----------------------------------------------------------------------
class Target:
    """The approach rule, which is the same whatever shape the target is.

    Saying only WHERE the tips go is not enough. A row of collinear tips
    is served most cheaply by one pipe running ALONG the row with stubs
    hanging off it: a gutter, not a tree. Nothing in "the tips are here"
    forbids that, because travelling in the target was never priced.

    So the target also prices travel, in the cost function, where this
    solver insists such rules live:

    toll     every edge that TOUCHES a terminal costs this much more. A
             path that ends at a terminal pays it once, on its last edge.
             One that passes through pays it twice, in and out. The same
             mechanism as Cap2Params.tip_toll, and the same reasoning: a
             node carrying a source is not automatically a leaf.
    keepout  a band round the target, in DOMAIN WIDTHS, that costs
             `keepout_pen` to travel in, tapering to nothing at the band's
             edge. Crossing it to reach a tip is a fixed toll every
             terminal pays alike, so it does not decide WHICH tip gets
             served. Running along inside it is paid for by the metre,
             which is exactly the thing to discourage.

             The unit matters and it caught me out. Measured in terminal
             spacings the band shrinks as the tips get finer, so a rule
             that killed the gutter at 42 tips had evaporated by 162 and
             the pipe was back along the line. The band is a statement
             about the SHAPE, not about the tips: how deep below the
             target the last big branching is allowed to happen. So it
             scales with the shape, like `spacing` and `inlet_spacing`.

    Both default off, so a bare target reproduces the plain
    "tips here, nothing else said" network.
    """

    toll = 1.0
    keepout = 0.0                 # band half-width, in domain widths
    keepout_pen = 1.0

    # ---- combing the ends straight
    #
    # A different question from the keep-out, and the keep-out cannot
    # answer it. Two neighbouring tips sit one tip spacing apart, their
    # paths converge, and merging costs only that much lateral travel, so
    # they merge almost at once: measured, the branch point a tip hangs
    # off sits 1 to 2 TIP SPACINGS from the target no matter what the
    # canopy depth is (1.65 at 0.03, 1.49 at 0.12, 0.69 at 0.25, and a
    # thin fierce band only reaches 2.03). The result is a frill hugging
    # the target.
    #
    # What delays a merge is making SIDEWAYS travel near the target dear
    # while travel STRAIGHT AT it stays free. Then a stalk may run in
    # unpunished but two stalks cannot lean together to meet. So the price
    # here is anisotropic: an edge pays in proportion to how much of it
    # runs ALONG the target rather than toward it.
    #
    # Its band is measured in TIP SPACINGS, not in domain widths, and that
    # is deliberate and the opposite of the keep-out. The keep-out is a
    # statement about the SHAPE, how deep the canopy is. This one is a
    # statement about the TIPS, and the thing it has to outreach is the
    # tip spacing itself.
    # Measured on the box over three seeds, the stalk in tip spacings:
    #
    #     comb    1     2     4     8    12    16    20    25    40
    #     stalk  1.45  1.89  1.96  1.98  2.29  2.05  2.26  2.10  1.47
    #
    # So it is worth about 1.75x at its best and it GOES BACKWARDS past
    # about 25, where sideways travel is so dear that the paths stop
    # spreading at all. The panel caps it at 25 for that reason. Band 3
    # tip spacings measured best: 2 gives 2.18, 3 gives 2.55, 4 gives
    # 2.05, 6 gives 1.72, 10 gives 1.58.
    #
    # Be honest about the size of it. The TIP COUNT has a bigger grip on
    # how crowded the frill looks: halving the tips doubles the stalk in
    # absolute terms, measured 0.015, 0.009 and 0.003 of the box at 83,
    # 162 and 329 tips. What the comb changes that nothing else does is
    # the CHARACTER, twigs running straight and parallel into the target
    # instead of leaning together the moment they can.
    comb = 1.0                    # price for travelling ALONG the target
    comb_band = 3.0               # how far that reaches, in tip spacings

    # The keep-out is for ONE tree. With two it measures WORSE, and the
    # reason is that the gutter it exists to prevent cannot form there
    # anyway: the artery and the vein already price each other out of each
    # other's channels, so neither can lay a pipe along the shared target.
    # Adding a band on top of that gives them a reason to go ROUND the
    # target instead of into it. Measured on the box, arterial vessel that
    # has gone ABOVE the whole target (plus venous below it), as a share
    # of tree length:
    #
    #                    no keep-out    keep-out 0.04
    #     a disc              5.2%           14.6%
    #     a band across      12.7%           29.4%
    #
    # So it is off for two trunks unless asked for by name.
    keepout_pair = False

    # How coarse this target's own tips are relative to what the caller
    # asked for. 1.0 is the asked-for spacing. Only MultiTarget uses it,
    # and it is what makes a BACKGROUND FILL possible: the real target at
    # 1.0 and the whole shape at 3.0 gives tips everywhere, nine times
    # thinner away from the target, so the tree branches through the empty
    # part instead of crossing it as bare trunk.
    spacing_scale = 1.0

    # The keep-out is for a THIN target: a line, or a narrow band, where
    # "run along it" is a thing a vessel can do. A compact patch has
    # nothing to run along, and a band anywhere near as wide as the patch
    # simply forbids the middle of it, so the tree circles the target
    # instead of entering it. Measured on the lung, a patch of radius
    # 0.16, vessel length lying in the ring just outside it:
    #
    #     keep-out   0.00    0.02    0.04
    #     circling   5.4%   39.8%   45.1%
    #
    # So an AreaTarget defaults it to nothing and a line does not.
    keepout_default = 0.10

    def approach(self, toll=6.0, keepout=None, keepout_pen=8.0, comb=None,
                 comb_band=None):
        """Set the approach rule and return self, so it reads as one line
        at the call site. `keepout` of None takes the default for this
        kind of target, which is a band for a line and none for an area."""
        self.toll = float(toll)
        self.keepout = (self.keepout_default if keepout is None
                        else float(keepout))
        self.keepout_pen = float(keepout_pen)
        if comb is not None:
            self.comb = float(comb)
        if comb_band is not None:
            self.comb_band = float(comb_band)
        return self

    def toll_cost(self, n_nodes, edges, tid):
        """The toll on edges touching a terminal."""
        f = np.ones(len(edges))
        if self.toll > 1.0 and len(tid):
            is_t = np.zeros(n_nodes, bool)
            is_t[tid] = True
            f[is_t[edges[:, 0]] | is_t[edges[:, 1]]] *= self.toll
        return f

    def keepout_cost(self, mid, T, W):
        """The price of travelling in the band round the target. `T` is
        the target's own points, so the band means the same thing whether
        the tips ended up exactly on them or merely near them. `W` is the
        domain width, which is what the band is measured in."""
        f = np.ones(len(mid))
        T = _pts(T)
        if self.keepout <= 0 or self.keepout_pen <= 1.0 or len(T) < 2:
            return f
        d, _ = cKDTree(T).query(mid)
        u = np.clip(1.0 - d / (self.keepout * W), 0.0, 1.0)
        return 1.0 + (self.keepout_pen - 1.0) * u

    def comb_cost(self, a, b, mid, T):
        """Price the part of each edge that runs ALONG the target.

        `a` and `b` are the edge endpoints, so the edge has a direction;
        the keep-out works on midpoints alone and cannot see one. An edge
        pointing straight at the target pays nothing, one running parallel
        to it pays `comb` in full, and the rest scale between.
        """
        f = np.ones(len(mid))
        T = _pts(T)
        if self.comb <= 1.0 or self.comb_band <= 0 or len(T) < 2:
            return f
        tree = cKDTree(T)
        S = float(np.median(tree.query(T, k=2)[0][:, 1]))
        d, j = tree.query(mid)
        u = np.clip(1.0 - d / (self.comb_band * S), 0.0, 1.0)
        # "toward the target" is the direction from the nearest target
        # point out to the edge. On the target itself it is undefined, and
        # those edges are the arrivals, which should not be charged.
        n = mid - T[j]
        ln = np.linalg.norm(n, axis=1, keepdims=True)
        n = np.divide(n, np.maximum(ln, 1e-12))
        e = _pts(b) - _pts(a)
        e = np.divide(e, np.maximum(
            np.linalg.norm(e, axis=1, keepdims=True), 1e-12))
        toward = np.abs((e * n).sum(axis=1))     # 1 = straight at it
        toward = np.where(ln[:, 0] > 1e-12, toward, 1.0)
        # Charge the SIDEWAYS distance, which is the sine, not 1 minus the
        # cosine. That distinction is the whole strength of the control:
        # on a hex lattice an edge at 60 degrees moves sideways by half its
        # length, and 1-cos charges it 13% for that where the sine charges
        # 50%. With the weak form the paths simply zigzagged along the
        # target at a discount and the stalks barely grew.
        lateral = np.sqrt(np.clip(1.0 - toward * toward, 0.0, 1.0))
        return 1.0 + (self.comb - 1.0) * lateral * u

    def edge_cost(self, pts, edges, mid, tid, W):
        """All three at once. This is what the single-trunk engine calls;
        the two-trunk one has a terminal toll of its own."""
        if len(tid) < 2:
            return np.ones(len(edges))
        T = pts[tid]
        return (self.toll_cost(len(pts), edges, tid)
                * self.keepout_cost(mid, T, W)
                * self.comb_cost(pts[edges[:, 0]], pts[edges[:, 1]],
                                 mid, T))

    # ---------------- refining the lattice near the target ----------
    #
    # Filling a shape, the tips spread over an AREA, so the identity
    # routing points = tips x ratio^2 holds and the cost is linear in the
    # tip count. On a LINE the tips get finer along ONE dimension while
    # the lattice still has to cover TWO, so the routing points go as the
    # SQUARE of the tip count. Measured on the box, tips on the top edge:
    # 41 tips cost 4,312 routing points, 299 cost 238,337.
    #
    # The cure is to be fine only where fineness is needed. Coarse
    # everywhere, fine in a band round the target. The solver prices every
    # edge by its LENGTH, so mixing edge sizes costs it nothing: a run
    # subdivided finely pays the same as the same run subdivided coarsely.

    refine_ratio = 1.0            # how much finer the band is. 1 = off
    refine_band = 0.18            # band half-width, in domain widths

    def refine(self, ratio=3.0, band=0.18):
        """Make the lattice `ratio` times finer within `band` domain
        widths of the target. Same unit as the keep-out, and for the same
        reason: it has to hold the whole canopy, which is a feature of the
        shape rather than of the tip spacing. Returns self."""
        self.refine_ratio = float(ratio)
        self.refine_band = float(band)
        return self

    def lattice_points(self, pin, T, fixed, domain, sp, W, rng):
        T = _pts(T)
        if self.refine_ratio <= 1.0 or len(T) < 2:
            return pin
        tree = cKDTree(T)
        w = self.refine_band * W
        fine = sp / self.refine_ratio
        add = sample_points(_Band(domain, T, w), fine, rng, fast=True,
                            pattern="hex", jitter=0.33)
        if len(add):
            # keep the fine points clear of the nodes that were forced in
            d, _ = cKDTree(fixed).query(add)
            add = add[d > 0.6 * fine]
        # the coarse points give way inside the band, with half a coarse
        # spacing of clearance so the two lattices do not leave near
        # duplicate points for the Delaunay to make slivers out of
        if len(pin):
            d, _ = tree.query(pin)
            pin = pin[d > w + 0.5 * sp]
        return np.vstack([pin, add]) if len(add) else pin


class _Band(Target):
    """The part of `domain` within `w` of the point set `T`. Used only as
    a region to scatter the fine lattice into."""

    def __init__(self, domain, T, w):
        self.domain = domain
        self.T = _pts(T)
        self.tree = cKDTree(self.T)
        self.w = float(w)
        # On a SKIN, scatter over the surface itself. The box samplers
        # throw a lattice into space and keep what lands near the skin,
        # which is a smear rather than points on it (see
        # SurfaceDomain.scatter). Only a skin has `scatter`, so every flat
        # shape and every solid takes exactly the path it always did.
        if getattr(domain, "scatter", None) is not None:
            self.scatter = self._scatter_skin

    def _scatter_skin(self, r, rng, seed_at=None):
        """Evenly spaced points on the part of the skin in the band: dense
        random points on just the triangles near it, thinned to r. Only
        those triangles, so a small band on a big mesh is not starved by
        a candidate budget spent on the whole surface."""
        m = self.domain.mesh
        V, F = m.verts, m.faces
        a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
        reach = np.maximum.reduce([np.linalg.norm(b - a, axis=1),
                                   np.linalg.norm(c - b, axis=1),
                                   np.linalg.norm(a - c, axis=1)])
        d, _ = self.tree.query((a + b + c) / 3.0)
        sel = d <= self.w + reach
        if not sel.any():
            return np.zeros((0, 3))
        a, b, c = a[sel], b[sel], c[sel]
        area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
        want = max(int(0.7 * area.sum() / max(r * r, 1e-12)), 16)
        n = int(min(max(10 * want, 4000), 800_000))
        j = rng.choice(len(area), size=n, p=area / area.sum())
        u, v = rng.random(n), rng.random(n)
        over = u + v > 1.0
        u[over], v[over] = 1.0 - u[over], 1.0 - v[over]
        P = a[j] + u[:, None] * (b[j] - a[j]) + v[:, None] * (c[j] - a[j])
        P = P[self.contains(P)]
        return thin(P, r, rng)

    def bounds(self):
        lo, hi = self.domain.bounds()
        return (np.maximum(lo, self.T.min(axis=0) - self.w),
                np.minimum(hi, self.T.max(axis=0) + self.w))

    def contains(self, pts):
        pts = np.atleast_2d(pts)
        ok = self.domain.contains(pts)
        if ok.any():
            d, _ = self.tree.query(pts)
            ok = ok & (d <= self.w)
        return ok

    def inside_point(self):
        return self.T[len(self.T) // 2].copy()


class LineTarget(Target):
    """Tips along an open path or a closed loop."""

    def __init__(self, poly, closed=False, name="line"):
        self.poly = _pts(poly)
        self.closed = bool(closed)
        self.name = name

    @classmethod
    def edge_of(cls, box, side="top", frac=1.0):
        """One side of a BoxDomain. `frac` keeps the middle fraction of it,
        so a target can be a short line rather than the whole wall."""
        c = box.corners()
        i = {"bottom": (0, 1), "right": (1, 2), "top": (3, 2),
             "left": (0, 3)}[side]
        a, b = c[i[0]], c[i[1]]
        m = 0.5 * (a + b)
        a, b = m + (a - m) * frac, m + (b - m) * frac
        return cls(np.array([a, b]), name=side)

    @classmethod
    def rim_of(cls, domain, spacing=None):
        """The shape's own outline. On a circle this is the exact rim; on
        a mask it is the outermost inside pixels, already evenly thinned
        by the domain itself."""
        return _RimTarget(domain)

    def points(self, spacing, rng=None):
        return _resample(self.poly, spacing, closed=self.closed)

    def outline(self, ax, **kw):
        P = np.vstack([self.poly, self.poly[:1]]) if self.closed else self.poly
        ax.plot(P[:, 0], P[:, 1],
                **{"color": "#1f77b4", "lw": 1.4, "alpha": 0.55,
                   "zorder": 0, **kw})


class _RimTarget(Target):
    """The shape's own boundary, whatever the shape is."""

    def __init__(self, domain):
        self.domain = domain
        self.name = "rim"

    def points(self, spacing, rng=None):
        return np.asarray(self.domain.boundary_points(spacing), float)

    def outline(self, ax, **kw):
        self.domain.outline(ax, **{"color": "#1f77b4", "lw": 1.4,
                                   "alpha": 0.55, **kw})


class AreaTarget(Target):
    """Tips scattered inside a second, usually smaller, shape.

    `region` is any domain: a CircleDomain, a BoxDomain, or a MaskDomain
    read from a PNG, which is how a painted region would arrive.
    """

    keepout_default = 0.0         # see Target.keepout_default

    def __init__(self, region, fast=True, pattern="hex", jitter=0.33,
                 name="area"):
        self.region = region
        self.fast = fast
        self.pattern = pattern
        self.jitter = jitter
        self.name = name

    def points(self, spacing, rng=None):
        rng = rng if rng is not None else np.random.default_rng(0)
        return sample_points(self.region, spacing, rng, fast=self.fast,
                             pattern=self.pattern, jitter=self.jitter)

    def outline(self, ax, **kw):
        # a MaskDomain draws itself with contour, which spells the two
        # keywords differently from plot
        if hasattr(self.region, "mask_draw"):
            self.region.outline(ax, **{"colors": "#1f77b4",
                                       "linewidths": 1.2, **kw})
        else:
            self.region.outline(ax, **{"color": "#1f77b4", "lw": 1.2,
                                       "alpha": 0.55, **kw})


class MaskTarget(AreaTarget):
    """A target drawn the same way the shapes are: black on white, out of
    Illustrator, as an SVG or a PNG.

    Registration is the whole trick and it is not automatic in any deep
    sense: it works because a MaskDomain fits its image into a box `width`
    across, centred on the origin, aspect preserved. So the target lines
    up with the shape if and only if BOTH are exported from the SAME
    Illustrator artboard, and both are given the same `width`. Export the
    shape on one layer and the target on another, hide each in turn, and
    the two PNGs will have identical pixel dimensions and register exactly.

    Whether a drawn target is a LINE or an AREA is measured rather than
    asked for. The mask is eroded until it disappears; the number of steps
    is its half-width in pixels. A stroked path a few pixels across is a
    line, and takes the keep-out band. A filled blob is an area, and does
    not. See Target.keepout_default for why that distinction matters.
    """

    def __init__(self, path, width=2.0, threshold=0.5, invert=False,
                 thin=0.02, **kw):
        from netgrow import MaskDomain
        region = MaskDomain(path, width=width, threshold=threshold,
                            invert=invert, inset_px=0)
        super().__init__(region, **kw)
        self.half_width = _half_width(region)
        self.is_line = self.half_width < thin * width
        self.keepout_default = 0.10 if self.is_line else 0.0
        self.name = "drawn line" if self.is_line else "drawn area"

    @classmethod
    def from_svg(cls, svg_path, px_width=1600, out_png=None, **kw):
        from netgrow import svg_to_mask_png
        out_png = out_png or str(svg_path).rsplit(".", 1)[0] + "_target.png"
        svg_to_mask_png(svg_path, out_png, px_width=px_width)
        return cls(out_png, **kw)

    def _pixels(self):
        """World coordinates of every pixel of the drawn thing."""
        r = self.region
        rc = np.argwhere(r.mask)
        return np.stack(
            [r.lo[0] + (rc[:, 1] + 0.5) * r.scale,
             r.lo[1] + r.h_world - (rc[:, 0] + 0.5) * r.scale], axis=1)

    def points(self, spacing, rng=None):
        if not self.is_line:
            return super().points(spacing, rng)
        return thin(self._pixels(), spacing, rng)


def _half_width(region):
    """How thick the drawn thing is, in world units: erode until it is
    gone and count the steps."""
    from scipy.ndimage import binary_erosion
    m = region.mask.copy()
    n = 0
    while m.any() and n < 512:
        m = binary_erosion(m)
        n += 1
    return n * region.scale


class MultiTarget(Target):
    """Several targets at once: two lines, a line and a patch, a field of
    tufts. The points are pooled and then thinned so nothing stacks."""

    keepout_default = 0.0

    def __init__(self, parts, name="multi"):
        self.parts = list(parts)
        self.name = name

    def points(self, spacing, rng=None):
        rng = rng if rng is not None else np.random.default_rng(0)
        out = []
        for t in self.parts:
            q = _pts(t.points(spacing * t.spacing_scale, rng))
            out.append(q)
        P = np.vstack([o for o in out if len(o)])
        # A pooled set doubles up where two parts overlap, and the FIRST
        # part wins because thin() keeps what it reaches first in its own
        # order. Parts are thinned at the FINEST spacing asked for, so a
        # coarse background does not erase the fine target it surrounds.
        fine = spacing * min(t.spacing_scale for t in self.parts)
        return thin(P, 0.75 * fine, rng)

    def outline(self, ax, **kw):
        for t in self.parts:
            t.outline(ax, **kw)


class WithBackground(Target):
    """The target, plus a thin scattering of tips through the WHOLE shape.

    This is the answer to "the rest of the shape is bare". It is bare
    because nothing there draws flow: between the root and the target the
    tree is pure transport, and cheap transport means few thick trunks.
    That is the solver being right, not a defect. If vessels are wanted
    there, something there has to ask for blood.

    `share` is how many background tips there are as a fraction of the
    target's own, so 0.5 gives half as many again, spread over the whole
    shape. A fraction is the right dial and a spacing is not: a LINE gets
    its tips in one dimension and an AREA in two, so the same spacing that
    gives a line 162 tips gives the shape around it 1,800. Measured, and
    it swamped the target completely on the first try.

    The background spacing is therefore worked out from the share each
    time, by measuring the region's area and inverting the sampler's own
    packing density. The target's points are laid down FIRST and protected
    from thinning, so the target always wins where the two overlap.
    """

    def __init__(self, target, region, share=0.5, name="with background"):
        self.target = target
        self.region = region
        self.share = float(share)
        self.name = name
        for a in ("toll", "keepout", "keepout_pen", "keepout_pair",
                  "refine_ratio", "refine_band", "comb", "comb_band", "keepout_default"):
            setattr(self, a, getattr(target, a))

    def _area(self, rng):
        """How big the region is: an area in the plane, a volume in space.
        Sampled rather than computed, because a region can be any domain,
        including a painted mask that has no formula."""
        lo, hi = self.region.bounds()
        q = rng.uniform(lo, hi, (20000, len(lo)))
        return float(self.region.contains(q).mean()
                     * np.prod(np.asarray(hi) - np.asarray(lo)))

    def points(self, spacing, rng=None):
        rng = rng if rng is not None else np.random.default_rng(0)
        P = _pts(self.target.points(spacing, rng))
        n_want = int(round(self.share * len(P)))
        if n_want < 1:
            return P
        A = self._area(rng)
        # fast_sample packs about 0.67 points per r^2 in the plane (hex,
        # s = 1.313 r, row pitch 1.137 r) and 0.615 per r^3 in space (FCC,
        # s = 1.320 r, measured against the dart thrower). Invert whichever
        # applies to get the r this share of the tips needs.
        if len(np.asarray(self.region.bounds()[0])) == 2:
            r = float(np.sqrt(0.67 * A / n_want))
        else:
            r = float(np.cbrt(0.615 * A / n_want))
        B = sample_points(self.region, r, rng, fast=True, pattern="hex",
                          jitter=0.33)
        if not len(B):
            return P
        return thin(np.vstack([P, B]), 0.75 * spacing, rng, protect=len(P))

    def outline(self, ax, **kw):
        self.target.outline(ax, **kw)

    def lattice_points(self, pin, T, fixed, domain, sp, W, rng):
        # refine near the TARGET only, not near the background, or the
        # whole shape goes fine and the saving disappears
        Tt = _pts(self.target.points(
            0.5 * float(np.median(cKDTree(T).query(T, k=2)[0][:, 1])), rng)
            if len(T) > 1 else T)
        return Target.lattice_points(self, pin, Tt, fixed, domain, sp, W, rng)

    def keepout_cost(self, mid, T, W):
        return Target.keepout_cost(self, mid, T, W)


# ----------------------------------------------------------------------
# One Illustrator file, several colours: the shape and its targets
# together, in register by construction.
# ----------------------------------------------------------------------
def _pts(a):
    """Points as an (n, d) array, whatever d is.

    This used to be `reshape(-1, 2)` in eight places, which was the ONLY
    thing in the approach machinery that knew the world was flat. Nothing
    else here does: distances come from cKDTree, which works in any
    dimension, the toll is pure graph indexing, and resampling a polyline
    is the same arithmetic on any number of coordinates. Checked on a 3D
    cloud, a sphere and a helix.

    What remains two dimensional is the SHAPES, which is where it belongs:
    the samplers build a 2D lattice and the mask domains read a raster.
    A 3D domain replaces those and the rest of this file comes along.
    """
    return np.atleast_2d(np.asarray(a, float))


# Illustrator writes a colour as #rrggbb, or as #rgb when it can, which is
# how white comes out: "#fff". Until 14 September 2026 only the long form
# was read, so a white fill was invisible to the split and painted over
# whatever it covered.
_HEX = r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b"
# Pure black is SVG's DEFAULT fill, so Illustrator writes an object filled
# with it with no colour at all. It is still a colour and gets a layer.
_BLACK = "#000000"
# White is the paper. A white fill counts as no fill: never a layer of its
# own, and hidden like any other colour, so it cannot cut a hole. Treating
# it as a colour would have given Illustrator's default style, white fill
# and dark stroke, a target covering the whole shape.
_PAPER = "#ffffff"


def _hex6(c):
    """#RGB or #RRGGBB, as lowercase #rrggbb."""
    c = c.lower()
    return "#" + "".join(ch * 2 for ch in c[1:]) if len(c) == 4 else c


class SvgLayer:
    """One colour out of a multi-colour SVG, already rasterized.

    `kind` is measured, not asked for, because in an Illustrator export a
    shape and a line look the same: both are stroked paths. Three cases
    and two measurements tell them apart.

      CLOSED OUTLINE  filling its holes grows it enormously, so it is a
                      closed loop drawn as a stroke. Joe's shapes are
                      these: measured 6,527 drawn pixels becoming 608,000
                      filled, a growth of 93x.
      FILLED BLOB     filling changes nothing because it is already solid,
                      but eroding it takes many steps. Measured half-width
                      89 px against 4 px for a stroke.
      OPEN STROKE     filling changes nothing and eroding it takes two or
                      three steps. A line.

    The first two are regions, the third is a line, and that is the only
    distinction the rest of the code cares about.
    """

    def __init__(self, colour, png, kind, n_px, grew, half_px, scale):
        self.colour = colour
        self.png = png
        self.kind = kind
        self.n_px = int(n_px)
        self.grew = float(grew)
        self.half_px = int(half_px)
        self.half_width = half_px * scale
        self.area_px = 0
        self.role = "Ignore"          # what a caller has decided it is

    @property
    def is_region(self):
        return self.kind in ("closed outline", "filled blob")

    def domain(self, **kw):
        from netgrow import MaskDomain
        return MaskDomain(self.png, **kw)

    def target(self, **kw):
        return MaskTarget(self.png, **kw)

    def __repr__(self):
        return (f"<SvgLayer {self.colour} {self.kind}, "
                f"{self.n_px:,} px, half-width {self.half_px} px>")


def _render_colour(src, keep, px_width, out_png):
    """Render the SVG with only `keep` visible, in black on white.

    Every other colour is set to `none` rather than to white, so nothing
    can paint over the layer we want. `fill:none` on the kept colour is
    left alone, which is what preserves the difference between a stroked
    outline and a filled blob.

    An object with NO colour written is pure black by SVG's own default,
    and a regex over colours cannot reach it. So the whole drawing's
    inherited fill is set instead: black when black is the colour wanted,
    `none` otherwise. An object with a colour of its own ignores that,
    so a file where every object has one renders exactly as before.
    """
    import shutil
    import subprocess
    import tempfile

    exe = shutil.which("rsvg-convert")
    if exe is None:
        raise RuntimeError(
            "rsvg-convert not found. Install it with:  brew install librsvg")

    def css(m):
        return (f"{m.group(1)}:"
                f"{'#000000' if _hex6(m.group(2)) == keep else 'none'}")

    def attr(m):
        return (f'{m.group(1)}="'
                f'{"#000000" if _hex6(m.group(2)) == keep else "none"}"')

    out = re.sub(rf"(fill|stroke)\s*:\s*({_HEX})", css, src)
    out = re.sub(rf'(fill|stroke)\s*=\s*"({_HEX})"', attr, out)
    # after the substitutions, or they would rewrite this rule as well
    out = re.sub(r"(<svg\b[^>]*>)",
                 rf"\1<style>svg{{fill:{_BLACK if keep == _BLACK else 'none'}}}"
                 r"</style>", out, count=1)
    with tempfile.NamedTemporaryFile("w", suffix=".svg", delete=False) as fh:
        fh.write(out)
        tmp = fh.name
    subprocess.run([exe, "-w", str(int(px_width)), "-b", "white",
                    "-o", str(out_png), tmp], check=True)
    os.unlink(tmp)
    return out_png


def svg_layers(svg_path, px_width=1600, out_dir=None):
    """Split a multi-colour Illustrator SVG into one layer per colour.

    Draw the shape in one colour and each target in another, in the SAME
    file. Every layer is rendered from that one file at one width, so they
    all have identical pixel dimensions and register EXACTLY. That removes
    the one real trap of the two-file route, where a mismatched artboard
    misregisters silently and looks like the solver being wrong.

    Returns a list of SvgLayer, biggest region first.
    """
    from PIL import Image
    from scipy.ndimage import binary_fill_holes, binary_erosion

    svg_path = str(svg_path)
    src = io.open(svg_path, encoding="utf-8").read()
    stem = svg_path.rsplit(".", 1)[0]
    out_dir = out_dir or os.path.dirname(os.path.abspath(svg_path))
    # Black is always tried, because an object filled with it carries no
    # colour to find; if nothing is black the layer comes out empty and is
    # dropped below. A file drawn ONLY in black used to stop here with "no
    # hex colours found", blaming named colours. Nothing that draws can
    # leave this empty now, and a drawing with no layers at all goes the
    # one-colour way in the app.
    cols = sorted((set(_hex6(m.group(0)) for m in re.finditer(_HEX, src))
                   | {_BLACK}) - {_PAPER})

    out = []
    for c in cols:
        raw = os.path.join(out_dir, f"{os.path.basename(stem)}_{c[1:]}_raw.png")
        _render_colour(src, c, px_width, raw)
        img = np.asarray(Image.open(raw).convert("L"), float) / 255.0
        drawn = img < 0.5
        if not drawn.any():
            os.unlink(raw)
            continue
        filled = binary_fill_holes(drawn)
        grew = filled.sum() / max(drawn.sum(), 1)

        def _half(m):
            n = 0
            while m.any() and n < 512:
                m = binary_erosion(m)
                n += 1
            return n

        half = _half(drawn.copy())
        if grew > 1.5:
            kind, use = "closed outline", filled
        elif half > 8:
            kind, use = "filled blob", drawn
        else:
            kind, use = "open stroke", drawn
        png = os.path.join(out_dir, f"{os.path.basename(stem)}_{c[1:]}.png")
        Image.fromarray(np.where(use, 0, 255).astype(np.uint8)).save(png)
        os.unlink(raw)
        lay = SvgLayer(c, png, kind, drawn.sum(), grew, half,
                       2.0 / img.shape[1])
        lay.area_px = int(use.sum())
        out.append(lay)
    out.sort(key=lambda L: -L.area_px)
    return out


def from_svg(svg_path, px_width=1600, shape=None, roles=None, width=2.0,
             **kw):
    """The whole workflow in one call: a multi-colour Illustrator file in,
    a (domain, target) pair out.

    By default the layer covering the most area becomes the SHAPE and
    everything else becomes the target, which is what a shape outline with
    a line or a patch inside it gives. `shape` names a colour to override
    that. `roles` is a {colour: "shape" | "target" | "ignore"} dict for
    full control, which is what an app would build from a list of
    checkboxes.

    Returns (domain, target, layers) so a caller can report what it found.
    """
    lays = svg_layers(svg_path, px_width=px_width)
    if not lays:
        raise ValueError(f"{svg_path}: nothing is drawn in it in any colour "
                         f"but white, which is read as the paper")
    roles = dict(roles or {})
    if shape is not None:
        roles.setdefault(shape.lower(), "shape")
    if not any(v == "shape" for v in roles.values()):
        big = next((L for L in lays if L.is_region), lays[0])
        roles[big.colour] = "shape"
    dom_lay = next(L for L in lays if roles.get(L.colour) == "shape")
    tgt = [L for L in lays
           if L is not dom_lay and roles.get(L.colour, "target") == "target"]
    for L in lays:
        L.role = ("Shape" if roles.get(L.colour) == "shape"
                  else roles.get(L.colour, "target").capitalize())
    dom_lay.role = "Shape"
    dom = dom_lay.domain(width=width)
    if not tgt:
        return dom, None, lays
    parts = [L.target(width=width, **kw) for L in tgt]
    t = parts[0] if len(parts) == 1 else MultiTarget(parts)
    if len(parts) > 1:
        t.keepout_default = min(p.keepout_default for p in parts)
    return dom, t, lays


class ThickTarget(Target):
    """A target given DEPTH: everything within depth/2 of it that is still
    inside the shape.

    This is the exchange-zone dial for artery and vein. A line target puts
    every join on one line and the two trees meet in a seam; thickening it
    gives them a real organ to interdigitate in. Measured on the box, with
    the share of each tree's length that stays on its own side: a line
    gives 62 joins and 28%, a zone 14% of the box deep gives 357 and 86%,
    29% deep gives 772 and 90%.

    It works on ANY target, not just a drawn line, because the band is
    built from the target's own points rather than from its shape.
    """

    def __init__(self, target, domain, depth, name="thickened"):
        self.target = target
        self.domain = domain
        self.depth = float(depth)
        self.name = name
        for a in ("toll", "keepout", "keepout_pen", "keepout_pair",
                  "refine_ratio", "refine_band", "comb", "comb_band"):
            setattr(self, a, getattr(target, a))
        # a zone is a region, so it wants no keep-out band; see
        # Target.keepout_default
        self.keepout_default = 0.0

    def _W(self):
        lo, hi = self.domain.bounds()
        return float(max(np.asarray(hi) - np.asarray(lo)))

    def points(self, spacing, rng=None):
        rng = rng if rng is not None else np.random.default_rng(0)
        w = 0.5 * self.depth * self._W()
        if w <= 0:
            return _pts(self.target.points(spacing, rng))
        # the seed has to be finer than the band is wide, or the band
        # comes out as a string of discs rather than a zone
        seed = _pts(self.target.points(min(spacing, 0.5 * w), rng))
        if len(seed) < 2:
            return seed
        return sample_points(_Band(self.domain, seed, w), spacing, rng,
                             fast=True, pattern="hex", jitter=0.33)

    def outline(self, ax, **kw):
        self.target.outline(ax, **kw)

    def lattice_points(self, pin, T, fixed, domain, sp, W, rng):
        return Target.lattice_points(self, pin, T, fixed, domain, sp, W, rng)


def thicken(target, domain, depth):
    """Convenience wrapper. See ThickTarget."""
    return ThickTarget(target, domain, depth)


def tufts(region, count=12, radius=0.06, seed=0, min_gap=2.6):
    """`count` small round targets scattered through `region`.

    This is the terminal-tuft idea done as a target rather than as a
    post-process: a burst of very fine twigs at the end of a long stalk,
    the way a glomerulus or an alveolar sac sits at the end of its
    bronchiole. One tuft is what the lung patch picture already showed;
    this is many at once.

    `radius` is in the same world units as the region. `min_gap` is how
    far apart the centres must be, in tuft radii, so the tufts stay
    separate objects rather than merging into one blotchy area. Each tuft
    is a compact patch, so none of them takes a keep-out band: see
    Target.keepout_default.
    """
    rng = np.random.default_rng(seed)
    # Scatter candidate centres, then take the ones that fit. A shape only
    # holds so many tufts of a given size, and asking for more than fit
    # used to give you fewer with no word said: 24 asked for on the lung
    # at radius 0.05 quietly became 10. So the gap is squeezed until the
    # count is met or it reaches the floor, and what was actually placed
    # is recorded either way for the caller to report.
    cent = np.zeros((0, len(region.bounds()[0])))
    gap = float(min_gap)
    for _ in range(6):
        c = sample_points(region, gap * radius, rng, fast=True,
                          pattern="hex", jitter=0.33)
        if len(c) > len(cent):
            cent = c
        if len(c) >= count or gap <= 1.05:
            break
        gap = max(1.05, gap * 0.75)
    if len(cent) > count:
        cent = cent[rng.permutation(len(cent))[:count]]
    if cent.shape[1] == 3:
        # In SPACE a tuft is the part of the shape within `radius` of its
        # centre: a small ball inside a volume, a small patch on a skin.
        # Until 18 September 2026 each was made as a flat CircleDomain
        # whatever the shape, so in 3D there was nothing at a tuft to aim
        # for: measured on a sphere, 1 capillary join on the skin and 1
        # inside, where Fill the shape gave 789 and 1,282. All of them
        # together are one region, the union of those balls.
        out = AreaTarget(_Band(region, cent, radius),
                         name=f"{len(cent)} tufts")
        out.outline = lambda ax, **kw: None
        out.keepout_default = 0.0
        out.centres = cent
        out.asked = int(count)
        out.made = len(cent)
        out.gap = gap
        return out
    from netgrow import CircleDomain
    parts = [AreaTarget(CircleDomain(radius, center=c, inset=0.0))
             for c in cent]
    out = MultiTarget(parts, name=f"{len(parts)} tufts")
    out.keepout_default = 0.0
    out.centres = cent
    out.asked = int(count)
    out.made = len(parts)
    out.gap = gap
    return out


def with_background(target, region, share=0.5, **kw):
    """Convenience wrapper. See WithBackground."""
    return WithBackground(target, region, share=share, **kw)


def thin(P, r, rng=None, protect=0):
    """Pick a subset of P no two of which are closer than r: dart throwing
    on a set of candidates instead of on the plane.

    This is how a DRAWN line gets its tips. A stroked path rasterizes to a
    strip a few pixels wide, and a two dimensional scatterer cannot fill
    that: measured on a 5 pixel stroke it placed 2 points where 28 were
    asked for, because the lattice rows do not line up with the strip.
    Thinning the strip's own pixels has no such trouble, works for a
    branching path as well as a straight one, and needs no ordering.
    """
    P = _pts(P)
    if len(P) < 2:
        return P
    rng = rng if rng is not None else np.random.default_rng(0)
    tree = cKDTree(P)
    alive = np.ones(len(P), bool)
    kept = []
    # the first `protect` points are taken first and in order, so a target
    # is never thinned away by the background scattered around it
    order = np.concatenate([np.arange(protect),
                            protect + rng.permutation(len(P) - protect)])
    for i in order:
        if not alive[i]:
            continue
        kept.append(int(i))
        alive[tree.query_ball_point(P[i], r)] = False
    return P[np.array(kept, int)] if kept else P[:0]
