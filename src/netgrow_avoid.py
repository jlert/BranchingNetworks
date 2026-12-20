"""A SECOND network grown through a first one, without running into it.

Joe's case is collagen fibres woven through a capillary bed for a wound
healing illustration. The same facility answers bronchi through a lung's
vasculature, nerves beside vessels, or any two systems that share a space
and must not share a point.

Nothing here changes either engine. That is deliberate and it is the whole
design, so read this before reaching for netgrow.py:

    fld = (cost_image if isinstance(cost_image, ImageField)
           else ImageField(cost_image, domain))
    base = base * np.exp(cost_strength * (fld(mid) - 0.5))

Both `netgrow.build` and `netgrow_cap2.build_pair` reach their cost
function through exactly that, and an argument that is not an ImageField
is treated as a path to a PNG. So a SUBCLASS of ImageField is the one hook
that reaches both engines, in the plane and in space, with no edit to
either. `VesselField` is that subclass, and it answers from geometry with
a KD-tree instead of from pixels, which is why it works in a volume and on
a skin where a painting cannot go.

The value returned runs 0 to 1 like a grey level, so `cost_strength` keeps
its meaning everywhere: the cost ratio between "on a vessel" and "well
clear of one" is exp(cost_strength).

TWO THINGS ARE NEEDED, NOT ONE, and the second is the one that surprises.

`VesselField` prices TRAVEL. That is not enough on its own, and the reason
is the mirror of a fact already in the notes: naming where the tips go
does not say how they are to be reached, and pricing how you travel says
nothing about where you must ARRIVE. A terminal is a place the network is
obliged to reach, and terminals are scattered by the sampler with no
knowledge of the first network at all. Any that land inside a vessel drag
a fibre in there whatever the travel costs, and no price fixes it.

Measured on Joe's wound-healing volume, tube vertices lying inside a
vessel, out of about 11,000:

    no avoidance                                380
    the keep-out alone, at any price             62
    the keep-out plus vessel-free terminals       4

Every one of the 62 was a TIP: none on a chain, none at a junction, each
its own isolated point. `FreeSpace` is the second half, and it works on
the terminal set rather than on the cost.

WHAT THE LAST FEW ARE. Those 4 are tube SURFACES grazing, not centrelines
crossing, and three of the four sit on chain nodes. `smooth_chains` and
`straighten_mains` run after the solve and know nothing about the keep-out,
so they cut a corner the solver had paid to avoid. It is the same shape of
problem `netgrow.pull_inside` exists to fix for the domain wall, and the
same repair would work here. It is not done.
"""
import numpy as np
from scipy.spatial import cKDTree

from netgrow import ImageField, Network

try:
    from netgrow_cap2 import JoinedNetwork, Cap2Network
except Exception:                       # the two-trunk engine is optional
    JoinedNetwork = Cap2Network = ()


def segments_of(net):
    """(a0, a1, radius) for any network this project makes.

    Radius is RELATIVE, thinnest = 1.0, which is where both the 2D preview
    and the mesher start from, so a claim quoted against it means the same
    thing as a line width or a tube radius quoted against it.
    """
    if isinstance(net, Network):
        a, b, f = net.segments()
        r = np.asarray(f, float) ** (1.0 / net.murray)
    elif JoinedNetwork and isinstance(net, JoinedNetwork):
        a, b = net.segments()
        r = np.asarray(net.flow, float) ** (1.0 / net.murray)
    elif Cap2Network and isinstance(net, Cap2Network):
        # The Bed style is not one graph: an arterial tree, a venous tree,
        # and a list of loose bed polylines that only share coordinates.
        # The mesher has to weld those by position because it needs one
        # connected thing. A keep-out does not: it only asks WHERE the
        # vessel is, so the three can simply be stacked.
        aa, bb, ff = net.A.segments()
        va, vb, vf = net.V.segments()
        a = np.vstack([aa, va])
        b = np.vstack([bb, vb])
        r = np.concatenate([np.asarray(ff, float) ** (1.0 / net.murray),
                            np.asarray(vf, float) ** (1.0 / net.murray)])
        for arc in (getattr(net, "caps", None) or []):
            P = np.asarray(arc, float)
            if len(P) < 2:
                continue
            a = np.vstack([a, P[:-1]])
            b = np.vstack([b, P[1:]])
            r = np.concatenate([r, np.ones(len(P) - 1)])
    else:
        raise TypeError(
            "a keep-out wants a netgrow.Network, a netgrow_cap2."
            "JoinedNetwork or a netgrow_cap2.Cap2Network, not "
            f"{type(net).__name__}")
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    r = np.asarray(r, float)
    return a, b, r / max(float(r.min()), 1e-12)


class VesselField(ImageField):
    """Dear near an existing network, free away from it.

    tip_r / trunk_r  the first network's own tube radius, in DOMAIN
                WIDTHS, mapped between the two the way netgrow_mesh maps
                it: LINEARLY in the relative radius, not proportionally.
                Quoting the same two numbers the mesher is given makes the
                keep-out the size of the tube that actually gets exported,
                instead of a guess that is generous at one end and mean at
                the other.
    margin      the SECOND network's own tube radius, also in widths, plus
                whatever clearance is wanted. Two tubes clear each other
                when their centrelines are further apart than the sum of
                their radii, so this is the term that turns "kept away"
                into "provably does not interpenetrate".
    band        how far past all that the price fades to nothing.

    Every distance here is in DOMAIN WIDTHS, the same unit `spacing` and
    `inlet_spacing` use, because a rule about how much room a vessel keeps
    is a statement about the SHAPE. Measured in tip spacings it would
    evaporate as the network got finer, and it would do it silently.
    """

    def __init__(self, net, domain, tip_r=0.004, trunk_r=None, margin=0.0,
                 band=0.020, max_samples=400_000):
        a, b, r = segments_of(net)
        lo, hi = domain.bounds()
        self.W = float(max(np.asarray(hi) - np.asarray(lo)))
        trunk_r = tip_r if trunk_r is None else trunk_r
        self.band_w = max(float(band) * self.W, 1e-9)
        span = float(np.ptp(r))
        t = (r - r.min()) / (span if span > 1e-12 else 1.0)
        claim = (float(tip_r) + (float(trunk_r) - float(tip_r)) * t
                 + float(margin)) * self.W

        # Sample each segment finely enough that the distance to the
        # nearest sample stands in for the distance to the segment. The
        # step is set by the SMALLER of the claim and the band, because
        # both are distances the answer has to resolve.
        step = max(0.25 * min(float(claim.min()), self.band_w), 1e-9)
        L = np.linalg.norm(b - a, axis=1)
        n = np.clip(np.ceil(L / step).astype(int) + 1, 2, 64)
        if n.sum() > max_samples:                  # keep the tree bounded
            n = np.maximum((n * (max_samples / n.sum())).astype(int), 2)
        P, C = [], []
        for k in range(len(a)):
            u = np.linspace(0.0, 1.0, n[k])[:, None]
            P.append(a[k] + u * (b[k] - a[k]))
            C.append(np.full(n[k], claim[k]))
        self.P = np.vstack(P)
        self.C = np.concatenate(C)
        self.tree = cKDTree(self.P)
        self.n_seg, self.n_samples = len(a), len(self.P)

    def __call__(self, pts):
        pts = np.atleast_2d(np.asarray(pts, float))
        # workers=-1 spawns a pool PER CALL and this is called with a
        # handful of points thousands of times over a build, so threads
        # are asked for only when there are enough to pay for them.
        d, j = self.tree.query(pts, workers=(-1 if len(pts) > 20_000 else 1))
        clear = np.maximum(d - self.C[j], 0.0)      # distance past the tube
        return np.exp(-clear / self.band_w)

    def occupied(self, pts, clearance=1.0):
        """True where a point lies inside a vessel's claim."""
        pts = np.atleast_2d(np.asarray(pts, float))
        if not len(pts):
            return np.zeros(0, bool)
        d, j = self.tree.query(pts, workers=(-1 if len(pts) > 20_000 else 1))
        return d <= clearance * self.C[j]

    def describe(self):
        return (f"{self.n_seg:,} vessels sampled at {self.n_samples:,} "
                f"points, claim {self.C.min() / self.W:.4f} to "
                f"{self.C.max() / self.W:.4f} widths, band "
                f"{self.band_w / self.W:.4f}")


class FreeSpace:
    """The whole shape as a terminal target, MINUS what a first network
    already occupies. See the module docstring for why this is needed as
    well as the pricing and not instead of it.

    It reproduces the default fill, the boundary points and the interior
    sprinkle both, so the second network still fills the shape. It only
    declines the occupied sites.

    It also settles a smaller thing. Both networks call
    `domain.boundary_points` with the same spacing and get IDENTICAL
    points, so a fill and a fill share nodes exactly however hard the
    travel is priced. Dropping the occupied ones removes that too.
    """

    # The approach rules netgrow_target.Target carries, all off, so this
    # behaves exactly like "fill the shape" apart from the sites it
    # declines. `toll` is read by the engine; the rest are not asked for
    # unless the corresponding hook exists, which here it does not.
    toll = 1.0

    def __init__(self, domain, field, clearance=1.0, boundary=True):
        self.domain, self.field = domain, field
        self.clearance = float(clearance)
        self.boundary = bool(boundary)
        self.n_offered = self.n_kept = 0
        self._cache = None

    def points(self, spacing, rng=None):
        """Memoised on the spacing.

        A caller that wants to know whether anything survived has to ask
        for the points to find out, and then the engine asks again. The
        sampling is the expensive half of this, and dart throwing costs
        about 9x the lattice samplers, so the second ask is worth avoiding.
        It also makes the answer reproducible rather than depending on
        which rng arrived first.
        """
        if self._cache is not None and self._cache[0] == float(spacing):
            return self._cache[1]
        from netgrow import sample_points
        rng = np.random.default_rng(0) if rng is None else rng
        P = sample_points(self.domain, spacing, rng)
        if self.boundary:
            B = self.domain.boundary_points(0.9 * spacing)
            if len(B):
                P = np.vstack([B, P])
        self.n_offered = len(P)
        if len(P):
            P = P[~self.field.occupied(P, self.clearance)]
        self.n_kept = len(P)
        self._cache = (float(spacing), P)
        return P

    def outline(self, ax, **kw):
        self.domain.outline(ax, **kw)

    def describe(self):
        return (f"{self.n_kept:,} terminals of {self.n_offered:,}, "
                f"{self.n_offered - self.n_kept:,} dropped for sitting in "
                f"the first network")


def keepout(net, domain, tip_r=0.004, trunk_r=None, margin=0.0, band=0.020,
            clearance=1.0, boundary=True):
    """Both halves at once: the price and the free terminals.

    Returns (field, target). Hand the field to `cost_image=` and the
    target to `terminals=`, with `cost_strength=` as the price.
    """
    fld = VesselField(net, domain, tip_r=tip_r, trunk_r=trunk_r,
                      margin=margin, band=band)
    return fld, FreeSpace(domain, fld, clearance=clearance, boundary=boundary)


def overlap(net_a, net_b, tip_r, trunk_r, domain, samples_b=None):
    """How much of net_b lies INSIDE net_a's tubes. The acceptance test.

    Returns (how many of the sampled b points are inside, how many were
    tested, the deepest penetration in world units). Sampling b's
    CENTRELINE understates what the tubes do, so pass the exported mesh's
    own vertices as `samples_b` when the question is about geometry.
    """
    fld = VesselField(net_a, domain, tip_r=tip_r, trunk_r=trunk_r, margin=0.0,
                      band=0.02)
    if samples_b is None:
        b0, b1, _ = segments_of(net_b)
        samples_b = np.vstack([b0, 0.5 * (b0 + b1), b1])
    samples_b = np.atleast_2d(np.asarray(samples_b, float))
    d, j = fld.tree.query(samples_b)
    inside = d < fld.C[j]
    worst = float((fld.C[j] - d)[inside].max()) if inside.any() else 0.0
    return int(inside.sum()), len(samples_b), worst
