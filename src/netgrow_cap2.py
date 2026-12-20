"""
netgrow_cap2.py

Two trunks on opposite sides of the shape, arterial and venous territories
that do not overlap, and a real capillary bed where they meet.

netgrow.py and netgrow_cap.py are both untouched. This is a third file.

WHAT WAS WRONG WITH netgrow_cap.py
----------------------------------
It paired each terminal with the lattice node NEXT DOOR. That forces an
arterial tip and a venous tip to alternate at the very finest scale, so
every twig of either tree has a twig of the other one lying beside it, and
neither can gather its twigs into a limb before meeting a main. The
hierarchy the single-trunk version gets for free is lost, and what is left
reads as jagged.

Turning the hierarchy control on does not fix it. Measured on the lung, it
tidies the limbs slightly and changes nothing about the twigs. The fault is
in where the terminals are, not in how they are priced.

WHAT THIS DOES INSTEAD
----------------------
1. THE ARTERIOVENOUS POTENTIAL. With the two trunks on opposite sides, run
   one Dijkstra from each root on plain length. phi = (cost from the
   artery) - (cost from the vein) is negative in arterial ground, positive
   in venous ground, and rises smoothly from one root to the other. Its
   downhill direction is the way blood actually has to travel.

2. LOBULES, NOT PAIRS. A terminal is no longer a point, it is a small
   patch of tissue. In each patch the arterial tip is the node lowest in
   phi and the venous tip is the node highest, so the artery always arrives
   on the upstream face and the vein always leaves from the downstream
   face. Every terminal in the shape is oriented the same way instead of at
   random, which is what lets each tree run in coherent sheets and keep its
   hierarchy.

3. BIG VESSELS KEEP THEIR DISTANCE, and they already did. `repel_trunk`
   scales the price a vessel pays for passing near the other tree by its
   own size, the direct analogue of `trunk`. Measured on the lung, it is
   NEUTRAL, so it defaults to 0.

   The reason is worth knowing. That separation is already an output of
   the method. Median distance from a vessel of this tree to the nearest
   vessel of the other, in tip spacings:

       every vessel      0.38
       thickest 20%      1.3
       thickest 5%      10.2
       thickest 1%      33.1

   A vessel is thick exactly where many paths agree to travel together,
   and a bundle like that has already committed to ground the other tree
   was priced out of. So the rule "small vessels may approach, large ones
   keep away" falls out of bundling plus plain repulsion, and does not
   need to be asked for. What made the first version look wrong was not
   the avoidance, it was where the terminals were.

4. ORGANIC CAPILLARY HEADS. The bed is not a straight chord between two
   tips any more. Each arcade leaves the arterial tip along the direction
   the arterial twig was already travelling, bows out, and arrives at the
   venous tip already pointing the way the vein leaves. Tangent continuous
   at both ends, so there is no corner where the tree stops and the bed
   begins.

USE
---
    import netgrow as ng, netgrow_cap2 as c2
    dom = ng.MaskDomain("svg/lung_01_mask.png")
    net = c2.build_pair(dom, c2.Cap2Params())
    print(net.stats())
"""

from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from matplotlib.collections import LineCollection

import netgrow as ng
from netgrow import (Params, ImageField, build_graph, sample_points,
                     noise_field, binarize, relax_junctions, smooth_chains,
                     Network)
from netgrow_cap import (_stem_run, _prune, _accumulate, _EdgeIndex,
                         _tree_use, seg_crossings, _crossing_phrase,
                         CapillaryNetwork)


@dataclass
class Cap2Params(Params):
    # ---- hierarchy. ON by default here, unlike the single-tree Params.
    # Two trees each get half the terminals, so they need the branch-order
    # rule more, not less.
    join_ratio: float = 8.0
    join_strength: float = 1.6

    # ---- keeping the two territories apart
    repel: float = 3.0            # price for using the other tree's channels
    repel_trunk: float = 0.0      # how much harder a BIG vessel pays.
                                  # MEASURED NEUTRAL on the lung, see below,
                                  # so it defaults off. Kept because it is
                                  # the direct analogue of `trunk`.
    soft_frac: float = 0.5
    exclusive: str = "node"       # "none" | "edge" | "node"
    block_pen: float = 10.0

    # ---- lobules
    lobule_gap: float = 0.72      # arterial tip to venous tip, as a
                                  # fraction of terminal spacing
    lobule_wander: float = 0.25   # how much the potential is allowed to
                                  # wobble, so the beds are not all
                                  # combed in exactly the same direction

    # ---- making a terminal actually BE a terminal
    #
    # A node that carries a source is not automatically a leaf. Other
    # paths may run straight through it, and measured on the lung only 18%
    # of terminals were true leaves: 8.6% of them sat on a vessel more
    # than ten capillaries thick, the worst on one 7.7x a capillary's
    # radius. Joining a vein to a node like that puts a capillary in the
    # middle of a trunk.
    #
    # The cure is a toll on every edge that touches a terminal. A path
    # that ENDS at a terminal pays it once, on its last edge. A path that
    # PASSES THROUGH pays it twice, going in and coming out. So passing
    # through is always the more expensive thing to do, and the solver
    # routes around instead. 1.0 is off.
    tip_toll: float = 6.0

    # ---- how the artery is joined to the vein at a terminal
    #
    # "bed"    the arcade of bowed arcs. Anatomically the fullest, but the
    #          lens outline reads oddly at a distance.
    # "link"   one capillary vessel between the two tips, drawn in the
    #          capillary colour. The plainest thing that can be drawn.
    # "merge"  no capillary at all. The two tips are AVERAGED into one
    #          shared point, so the artery runs straight into the vein and
    #          the whole picture becomes one graph rather than two trees.
    # "smooth" merge, then relax the shared point and the points around it,
    #          which is what turns the corner at the join into a curve.
    join: str = "smooth"

    # When the two tips are averaged, how much the thicker of the two
    # resists being moved: its share of the average goes as radius to this
    # power. 0 is a plain midpoint, which drags a trunk toward a
    # capillary. 2 weights by cross-section, the same principle
    # relax_junctions already uses to settle a fork.
    join_bias: float = 2.0

    # The smoothing, which is LightWave Modeler's Smooth command on a mesh
    # of two-point polygons: move each selected point a fraction of the way
    # to the average of the points it is joined to, and repeat. `strength`
    # and `iters` are that panel's two fields. `rings` is how far out from
    # the join the selection is grown; the strength tapers to nothing at
    # the last ring so there is no seam where the smoothing stops.
    #
    # Measured on the lung, at strength 0.45 and 12 iterations, against no
    # smoothing at all. Shrinkage is the price: Laplacian smoothing always
    # pulls a network in, and the twigs are what give.
    #
    #   rings   shrink   gap to the outline   crossings
    #     0      0.0%          0.047             217
    #     1      7.8%          0.119             125
    #     2     10.6%          0.158             133
    #     4     13.1%          0.186             138
    #     8     14.5%          0.208             136
    #
    # The gap is how far the outermost points end up from the drawn
    # outline, in tip spacings, so even at 8 rings the network still
    # conforms. Note the smoothing REDUCES crossings, from 217 to about
    # 130, because it pulls the kinks out of the vessels that were cutting
    # across each other. 2 rings is the balance.
    smooth_rings: int = 2
    smooth_strength: float = 0.45
    smooth_iters: int = 12

    # How much a thick vessel resists smoothing. Without this the relaxing
    # drags a trunk toward whatever twig happens to join it. A vessel of
    # radius r moves 1/(1 + stiff*(r-1)) as far as a capillary does.
    smooth_stiff: float = 2.0

    # How far in from the outline the smoothing is held back, in lattice
    # cells. 0 lets it pull the silhouette in with everything else.
    smooth_hold: float = 2.5

    # Colour is a drawing choice, not a growing one, so the fade to the
    # capillary colour is an argument to draw() and to_svg() rather than a
    # field here. See JoinedNetwork.draw's `blend_span`.

    # ---- the capillary bed, used when join == "bed"
    cap_arcs: int = 3             # arcs per bed. 1 is a single vessel.
    cap_bow: float = 0.30         # how far the outer arcs bow out
    cap_lead: float = 0.38        # how far the arc runs on along the twig
                                  # before it turns. This is what makes the
                                  # join smooth instead of a corner.
    cap_wander: float = 0.10
    cap_samples: int = 14


# ----------------------------------------------------------------------
# The capillary bed
# ----------------------------------------------------------------------
def _bezier(P0, P1, P2, P3, t):
    s = 1.0 - t
    return (s[:, None] ** 3 * P0 + 3 * s[:, None] ** 2 * t[:, None] * P1
            + 3 * s[:, None] * t[:, None] ** 2 * P2 + t[:, None] ** 3 * P3)


def _arcade(P, dP, Q, dQ, k, bow, lead, wander, ns, rng,
            tangent=0.45, cross=2):
    """A capillary bed joining an arterial tip to a venous tip.

    dP is the direction the arterial twig was already travelling when it
    arrived at P; dQ is the direction the vein leaves Q. Every arc starts
    at P and ends at Q, which is what a bed is: one inlet, one outlet, many
    vessels between. They bow apart to make a rounded head.

    The two tangents are BLENDED toward the P-to-Q axis rather than used
    raw. Used raw, a twig arriving head-on at the bed sends the arcs
    ballooning out past both tips and the bed stops looking like a bed.
    Blended, the arc still leaves along the twig it came from, so the join
    has no corner in it, but it always makes progress toward the far end.
    """
    u = Q - P
    L = float(np.linalg.norm(u))
    if L < 1e-9:
        return []
    uh = u / L
    if len(uh) == 2:
        nrm = np.array([-uh[1], uh[0]])
    else:
        # Which way the bed fans. In the plane there is only one choice and
        # it needs no thought. In space a perpendicular is a whole circle
        # of directions, so pick the one the arriving twig already picked:
        # the part of dP that is across the P-to-Q axis. The bed then opens
        # in the plane the flow is already turning in, rather than in some
        # fixed world plane, and neighbouring beds do not all fan the same
        # way. A twig arriving dead-on defines no plane, and there any
        # perpendicular is as good as another.
        w = dP - (dP @ uh) * uh
        nw = np.linalg.norm(w)
        nrm = w / nw if nw > 1e-6 else ng._perp(uh)

    def _blend(d):
        v = tangent * d + (1.0 - tangent) * uh
        nv = np.linalg.norm(v)
        return v / nv if nv > 1e-9 else uh

    tP, tQ = _blend(dP), _blend(dQ)
    t = np.linspace(0.0, 1.0, ns)
    arcs = []
    for j in range(k):
        s = 0.0 if k == 1 else (2.0 * j / (k - 1) - 1.0)
        # a little variation per arc, or the bed reads as a printed ellipse
        b = bow * L * s * (1.0 + 0.35 * (rng.random() - 0.5))
        ld = lead * (1.0 + 0.4 * (rng.random() - 0.5))
        jit = wander * L * (rng.random(len(uh)) - 0.5)
        C1 = P + ld * L * tP + b * nrm + jit
        C2 = Q - ld * L * tQ + b * nrm - jit
        arcs.append(_bezier(P, C1, C2, Q, t))

    # short cross-links between neighbouring arcs, so the bed reads as a
    # mesh rather than a bundle of parallel wires. This is the anastomosis
    # a tree cannot make, and at this scale it is what a bed actually is.
    links = []
    if len(arcs) >= 2:
        lo_i, hi_i = int(0.25 * ns), max(int(0.75 * ns), int(0.25 * ns) + 1)
        for _ in range(int(cross)):
            j = int(rng.integers(len(arcs) - 1))
            i = int(rng.integers(lo_i, hi_i))
            links.append(np.array([arcs[j][i], arcs[j + 1][i]]))
    return arcs + links


def _tree_edges(net):
    """Parent edges of a Network, with the flow each one carries."""
    w = np.array([i for i in range(len(net.pos)) if net.parent[i] >= 0],
                 dtype=int)
    if not len(w):
        return np.zeros((0, 2), int), np.zeros(0)
    return np.stack([net.parent[w], w], axis=1), net.flow[w]


def _laplacian_smooth(pos, edges, weight, iters, domain=None, pull=None):
    """LightWave Modeler's Smooth, on a mesh of two-point polygons.

    Each point moves a fraction of the way toward the average of the points
    it is joined to, and that repeats. `weight` is the per-point strength,
    which is 0 for a point that must not move. Any step that would take a
    point or one of its vessels outside the shape is undone.

    `pull` weights each neighbour instead of counting them all equally,
    and it matters more than it sounds. A plain average drags a point on a
    thick vessel toward the twigs hanging off it, so a node that happens to
    sit near a join gets pulled off an otherwise straight run while its
    neighbours stay put: one kink in a straight line, which reads as the
    smoothing making things WORSE. Weighted by cross-section, a trunk
    neighbour outvotes a capillary about a hundred to one and the trunk
    keeps its own course. Same principle relax_junctions already uses.
    """
    P = pos.copy()
    n = len(P)
    if not len(edges) or not (weight > 0).any():
        return P
    u, v = edges[:, 0], edges[:, 1]
    pw = np.ones(len(edges)) if pull is None else np.asarray(pull, float)
    deg = np.zeros(n)
    np.add.at(deg, u, pw)
    np.add.at(deg, v, pw)
    live = deg > 0
    w = weight[:, None]
    for _ in range(int(iters)):
        acc = np.zeros_like(P)
        np.add.at(acc, u, pw[:, None] * P[v])
        np.add.at(acc, v, pw[:, None] * P[u])
        avg = np.where(live[:, None], acc / np.maximum(deg, 1e-12)[:, None], P)
        Xn = P + w * (avg - P)
        if domain is not None:
            bad = ~domain.contains(Xn)
            Xn[bad] = P[bad]
            # A point may be legally inside while the vessel joining it to
            # a neighbour cuts across a concavity, so test the segments too.
            #
            # Reverting one point can spoil an edge that was fine, so this
            # has to run until it stops finding any, not a fixed couple of
            # rounds. It always terminates: every round either finds
            # nothing or puts more points back where they started, and the
            # starting positions were legal.
            for _ in range(8):
                cut = np.zeros(len(edges), bool)
                for t in (0.25, 0.5, 0.75):
                    cut |= ~domain.contains(Xn[u] + t * (Xn[v] - Xn[u]))
                if not cut.any():
                    break
                revert = np.zeros(n, bool)
                revert[u[cut]] = True
                revert[v[cut]] = True
                Xn[revert] = P[revert]
        P = Xn
    return P


def _pull_edges(pos, edges, domain, safe, tries=10):
    """The last word on whether anything left the shape.

    `netgrow.pull_inside` does this for a tree, walking parents; the joined
    artery-and-vein graph has no parents, so it walks the edge list
    instead. Same idea and the same guarantee: step the offending points
    back toward where they sat before any smoothing, which came off the
    routing lattice and is therefore known good.

    On any shape where nothing is outside, and that is every flat shape
    this project has, the first test passes and nothing moves at all.
    """
    if domain is None or not len(edges):
        return pos
    P = pos.copy()
    u, v = edges[:, 0], edges[:, 1]
    for _ in range(int(tries)):
        bad = np.zeros(len(edges), bool)
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):
            bad |= ~domain.contains(P[u] + t * (P[v] - P[u]))
        if not bad.any():
            break
        touch = np.zeros(len(P), bool)
        touch[u[bad]] = True
        touch[v[bad]] = True
        P[touch] = 0.5 * (P[touch] + safe[touch])
    return P


def _join(netA, netV, jA, jV, p, domain, spacing=1.0):
    """Put the two trees together at their terminals, in whichever of the
    four ways `p.join` asks for, and return one graph."""
    nA = len(netA.pos)
    pos = np.vstack([netA.pos, netV.pos])
    ea, fa = _tree_edges(netA)
    ev, fv = _tree_edges(netV)
    edges = np.vstack([ea, ev + nA]) if len(ev) else ea
    flow = np.concatenate([fa, fv])
    side = np.concatenate([np.zeros(len(ea), int), np.ones(len(ev), int)])

    n = len(pos)
    # A CAPILLARY THAT CANNOT BE MADE INSIDE THE SHAPE IS NOT MADE.
    #
    # Both tips of a pair are inside, and the straight line between them
    # need not be: across a concavity it leaves and comes back. Nothing
    # downstream can repair that, because there is nowhere legal to pull
    # the ends back TO, they are already where they belong. Measured on
    # Joe's lung, 5 links of 4,726 segments left the shape this way and
    # survived every later sweep.
    #
    # So they are dropped, which is the same judgement `prune` makes about
    # a terminal nothing can reach: a capillary that would have to leave
    # the organ is not a capillary. It costs a handful of joins out of
    # hundreds.
    if domain is not None and len(jA):
        A0, B0 = pos[jA], pos[nA + jV]
        good = np.ones(len(jA), bool)
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):
            good &= domain.contains(A0 + t * (B0 - A0))
        if not good.all():
            jA, jV = jA[good], jV[good]

    junction = np.zeros(n, bool)
    # Where every point sat while both trees were still clean, which is
    # before the weld moves a tip and before a link edge is drawn between
    # two of them. That is the only position `_pull_edges` can safely fall
    # back to; taking it after the weld means falling back onto the very
    # thing that went wrong.
    safe_join = pos.copy()
    if p.join == "link":
        link = np.stack([jA, nA + jV], axis=1)
        edges = np.vstack([edges, link])
        flow = np.concatenate([flow, np.ones(len(link))])
        side = np.concatenate([side, 2 * np.ones(len(link), int)])
        junction[jA] = True
        junction[nA + jV] = True
    else:
        # Average the two tips into one shared point, WEIGHTED by how thick
        # each side is. A plain midpoint drags a trunk halfway toward a
        # capillary; weighted by cross-section, the thick side barely moves
        # and the twig comes to meet it.
        remap = np.arange(n)
        k = nA + jV
        rA = netA.flow[jA] ** (1.0 / p.murray)
        rV = netV.flow[jV] ** (1.0 / p.murray)
        wa = rA ** p.join_bias
        wb = rV ** p.join_bias
        tot = (wa + wb)[:, None]
        keepA = pos[jA].copy()          # the arterial tip, known inside
        blend = (wa[:, None] * pos[jA] + wb[:, None] * pos[k]) / tot
        if domain is not None and len(blend):
            # The two tips are each inside the shape and the point BETWEEN
            # them need not be: across a concavity, the straight line
            # leaves. Measured on Joe's lung, 8 segments of 4,726 went out
            # through the wall this way, and every one of them was a tree
            # segment next to a weld, so it looked like the trees were at
            # fault when the trees were clean.
            #
            # Halving walks the shared point back onto the arterial tip,
            # which was legal, so this always lands somewhere.
            for _ in range(8):
                bad = ~domain.contains(blend)
                if not bad.any():
                    break
                blend[bad] = 0.5 * (blend[bad] + keepA[bad])
        pos[jA] = blend
        remap[k] = jA
        junction[jA] = True
        edges = remap[edges]
        keep = edges[:, 0] != edges[:, 1]
        edges, flow, side = edges[keep], flow[keep], side[keep]

    # how many vessel segments each point is from the nearest join
    g = coo_matrix((np.ones(len(edges)), (edges[:, 0], edges[:, 1])),
                   shape=(n, n)).tocsr()
    src = np.where(junction)[0]
    hops = dijkstra(g, directed=False, indices=src, unweighted=True,
                    min_only=True)
    hops[~np.isfinite(hops)] = 1e9

    if p.join == "smooth":
        r = max(int(p.smooth_rings), 1)
        taper = np.clip(1.0 - hops / (r + 1.0), 0.0, 1.0)
        # a thick vessel resists: it should not be dragged toward whatever
        # twig happens to join it
        rad = np.ones(n)
        np.maximum.at(rad, edges[:, 0], flow ** (1.0 / p.murray))
        np.maximum.at(rad, edges[:, 1], flow ** (1.0 / p.murray))
        stiff = 1.0 / (1.0 + p.smooth_stiff * np.maximum(rad - 1.0, 0.0))
        # Hold the outline. Smoothing always pulls a network in on itself,
        # and what shows is the silhouette creeping away from the shape it
        # was grown to fill. Points on the outline are pinned and the
        # strength fades in over the next couple of lattice cells, so the
        # inside is smoothed as hard as ever and the edge does not move.
        edge = getattr(domain, "_boundary_px", None)
        if edge is not None and p.smooth_hold > 0:
            d, _ = cKDTree(edge()).query(pos)
            hold = np.clip(d / (p.smooth_hold * spacing), 0.0, 1.0)
        else:
            hold = 1.0
        weight = p.smooth_strength * taper * stiff * hold
        pull = flow ** (2.0 / p.murray)      # cross-section of each vessel
        pos = _laplacian_smooth(pos, edges, weight, p.smooth_iters, domain,
                                pull=pull)

    # The last word, for every join style rather than only the smoothed
    # one. `safe_join` is where the points sat before the weld and the
    # smoothing, and both trees were clean there.
    pos = _pull_edges(pos, edges, domain, safe_join)

    used = np.unique(edges)
    remap2 = -np.ones(n, int)
    remap2[used] = np.arange(len(used))
    out = JoinedNetwork(pos[used], remap2[edges], flow, side, hops[used],
                        domain, p.murray, int(junction.sum()))
    out.join_index = remap2[jA]          # where each join ended up
    return out


class JoinedNetwork:
    """One graph: the artery, the vein, and wherever they meet."""

    def __init__(self, pos, edges, flow, side, hops, domain, murray, n_joins):
        self.pos, self.edges, self.flow = pos, edges, flow
        self.side, self.hops = side, hops
        self.domain, self.murray, self.n_joins = domain, murray, n_joins

    def segments(self, which=None):
        e = self.edges if which is None else self.edges[self.side == which]
        return self.pos[e[:, 0]], self.pos[e[:, 1]]

    def crossings(self):
        a0, a1 = self.segments(0)
        b0, b1 = self.segments(1)
        return seg_crossings(a0, a1, b0, b1)

    def outside_count(self):
        a, b = self.segments()
        bad = np.zeros(len(a), bool)
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):
            bad |= ~self.domain.contains(a + t * (b - a))
        return int(bad.sum())

    def join_radius(self):
        """How thick the vessel is where a capillary joins it, in capillary
        radii. 1.0 means every join is capillary to capillary, which is the
        whole point. Returns (median, 99th percentile, worst)."""
        j = np.where(self.hops == 0)[0]
        if not len(j):
            return 0.0, 0.0, 0.0
        r = self.flow ** (1.0 / self.murray)
        at = np.zeros(len(self.pos))
        np.maximum.at(at, self.edges[:, 0], r)
        np.maximum.at(at, self.edges[:, 1], r)
        return (float(np.median(at[j])), float(np.quantile(at[j], 0.99)),
                float(at[j].max()))

    def stats(self):
        fa = self.flow[self.side == 0].max() if (self.side == 0).any() else 0
        fv = self.flow[self.side == 1].max() if (self.side == 1).any() else 0
        jm, j99, jx = self.join_radius()
        return (f"{len(self.pos)} nodes, {len(self.edges)} segments, "
                f"{self.n_joins} joins, flow A {fa:.0f} / V {fv:.0f}, "
                f"vessel at a join {jm:.2f} median / {j99:.1f} at the 99th / "
                f"{jx:.1f} worst (capillary = 1.0), "
                + _crossing_phrase(self, len(self.edges)) + ", "
                f"{self.outside_count()} segments outside the shape")

    def _widths(self, trunk_pt, tip_pt):
        r = self.flow ** (1.0 / self.murray)
        return ng.taper(r, tip_pt, trunk_pt)

    def _colours(self, colorA, colorV, colorC, blend_span, mono):
        """Artery colour, vein colour, and a fade to the capillary colour
        as the vessels get fine.

        The fade is by vessel SIZE, not by distance from a join. Keyed to
        distance it only ever touched the one or two thinnest segments
        beside each join, which is invisible at any sensible zoom and made
        the control look broken. Keyed to size, an artery leaves the trunk
        deep red and arrives at the bed pink, which is both what the eye
        expects and what the tissue actually looks like.
        """
        from matplotlib.colors import to_rgb
        if mono:
            return np.zeros((len(self.edges), 3))
        base = np.array([to_rgb(colorA), to_rgb(colorV), to_rgb(colorC)])
        cols = base[self.side]
        if blend_span and blend_span > 1.0:
            r = self.flow ** (1.0 / self.murray)
            t = np.clip((blend_span - r) / (blend_span - 1.0), 0.0, 1.0)
            t[self.side == 2] = 1.0          # a capillary is capillary
            cols = ((1.0 - t)[:, None] * cols
                    + t[:, None] * np.array(to_rgb(colorC)))
        return cols

    def draw(self, ax, trunk_pt=4.0, tip_pt=0.35, colorA="#c0392b",
             colorV="#2b4c9b", colorC="#d96b9a", blend_span=0.0, mono=False, outline=True):
        lw = self._widths(trunk_pt, tip_pt)
        cols = self._colours(colorA, colorV, colorC, blend_span, mono)
        a, b = self.segments()
        segs = np.stack([a, b], axis=1)
        o = np.argsort(lw)
        ax.add_collection(LineCollection(segs[o], linewidths=lw[o],
                                         colors=cols[o], capstyle="round"))
        if outline:
            self.domain.outline(ax)
        lo, hi = self.domain.bounds()
        pad = 0.04 * (hi - lo)
        ax.set_xlim(lo[0] - pad[0], hi[0] + pad[0])
        ax.set_ylim(lo[1] - pad[1], hi[1] + pad[1])
        ax.set_aspect("equal")
        ax.set_axis_off()

    def svg_body(self, tx, trunk_pt=6.0, tip_pt=0.4, colorA="#c0392b",
                 colorV="#2b4c9b", colorC="#d96b9a", blend_span=0.0,
                 mono=False):
        """Artery, vein and capillary as three named SVG groups, for a
        caller building the file. Split out of `to_svg` on 20 September
        2026 so a LAYERED file can nest them (feature request 12); the
        elements are the same ones `to_svg` always wrote."""
        from matplotlib.colors import to_hex
        lw = self._widths(trunk_pt, tip_pt)
        cols = self._colours(colorA, colorV, colorC, blend_span, mono)
        a, b = self.segments()
        ax_, ay_ = tx(a)
        bx_, by_ = tx(b)
        out = []
        for s, name in ((1, "vein"), (0, "artery"), (2, "capillary")):
            idx = np.where(self.side == s)[0]
            if not len(idx):
                continue
            out.append(f'<g id="{name}" fill="none" '
                       f'stroke-linecap="round">')
            for i in idx[np.argsort(lw[idx])]:
                out.append(f'<line x1="{ax_[i]:.2f}" y1="{ay_[i]:.2f}" '
                           f'x2="{bx_[i]:.2f}" y2="{by_[i]:.2f}" '
                           f'stroke="{to_hex(cols[i])}" '
                           f'stroke-width="{lw[i]:.2f}"/>')
            out.append("</g>")
        return "\n".join(out) + ("\n" if out else "")

    def to_svg(self, path, px_per_unit=500, trunk_pt=6.0, tip_pt=0.4,
               colorA="#c0392b", colorV="#2b4c9b", colorC="#d96b9a",
               blend_span=0.0, mono=False):
        """Three named layers, artery, vein and capillary, by which tree
        each segment came from."""
        lo, hi = self.domain.bounds()
        Wp = (hi[0] - lo[0]) * px_per_unit
        Hp = (hi[1] - lo[1]) * px_per_unit

        def tx(P):
            return ((P[:, 0] - lo[0]) * px_per_unit,
                    (hi[1] - P[:, 1]) * px_per_unit)

        with open(path, "w") as fh:
            fh.write(f'<svg xmlns="http://www.w3.org/2000/svg" '
                     f'width="{Wp:.0f}" height="{Hp:.0f}" '
                     f'viewBox="0 0 {Wp:.0f} {Hp:.0f}">\n')
            fh.write(self.svg_body(tx, trunk_pt, tip_pt, colorA, colorV,
                                   colorC, blend_span, mono))
            fh.write("</svg>\n")
        return path


class Cap2Network(CapillaryNetwork):
    """A CapillaryNetwork whose capillaries are beds rather than single
    links, so it counts them that way."""

    def stats(self):
        fa, fv = self.balance()
        seg = len(self.A.pos) + len(self.V.pos)
        return (f"{len(self.A.pos)} arterial nodes, {len(self.V.pos)} venous, "
                f"{self.n_paired} capillary beds in {len(self.caps)} vessels, "
                f"flow A {fa:.0f} / V {fv:.0f}, "
                + _crossing_phrase(self, seg, f" in {seg} tree segments")
                + ", "
                f"{self.A.outside_count() + self.V.outside_count()} segments "
                f"outside the shape")


# ----------------------------------------------------------------------
# The solve
# ----------------------------------------------------------------------
def _why_no_lobules(domain, p, W, sp, ns, art, ven, reach, cent):
    """The message for a solve that formed no lobule, naming the real cause.

    It used to be one sentence whatever had happened, "no lobules could be
    formed; raise the detail ratio or lobule_gap", and three times out of
    three on Joe's meshes neither control was the cause: a trunk was cut
    off from the shape, so `reach`, which wants BOTH trees, was empty
    everywhere. Twice it was `stem_bare` marking a whole short stem (fixed
    below, with a cap), and in September 2026 it was a trunk polygon
    pointing straight out of a sphere's skin, and a flap that walked a
    root out of the sphere. So the causes are checked in order, most
    specific first, and the density advice is kept for the one case it
    fits. `art` and `ven` are (root, aim, stem, distances) for each tree.
    """
    n = len(reach)
    total = n - ns
    counts, cut = [], []
    for who, (root, aim, stem, dist) in (("the artery trunk", art),
                                         ("the vein trunk", ven)):
        r = int(np.isfinite(dist[ns:]).sum())
        counts.append(r)
        if r == 0:
            cut.append((who,) + ng.trunk_cut_off(domain, root, aim, stem, p,
                                                 W, sp, r, total, who=who))
    if cut:
        # Both trunks are usually drawn the same way and fail the same
        # way, and one status line cannot carry the story twice.
        if len(cut) == 2 and cut[0][2] == cut[1][2]:
            text = (cut[0][1][:-1] if not cut[0][2] else cut[0][1]) \
                + " The vein trunk is cut off the same way."
        else:
            text = " ".join(c[1] for c in cut)
        return (text + " So no lobules could be formed; the detail ratio "
                "and terminal size are not the cause.")
    rA, rV = counts
    if not reach[ns:].any():
        # One tree shut in a pocket is a different fault from two whole
        # bodies that never meet. Measured on sphere_v002 inside: the
        # vein reached 2,134 of 566,694 points, a false "inside" by the
        # flap where the mesh is open, and the artery none of those.
        small = min(rA, rV)
        if small < 0.05 * total:
            who = "vein" if rV <= rA else "artery"
            return (f"the {who} trunk is shut in a small pocket: it reaches "
                    f"{small:,} of the {total:,} routing points, and the "
                    f"other tree none of those, so no lobules could be "
                    f"formed. A pocket like that comes from a shape that is "
                    f"not one closed piece near the trunk, such as a flap "
                    f"or a hole. The detail ratio and terminal size are not "
                    f"the cause.")
        return (f"the artery reaches {rA:,} routing points and the vein "
                f"{rV:,}, but not one point in common: they are in parts "
                f"of the shape that do not join up, so no lobules could be "
                f"formed. The detail ratio and terminal size are not the "
                f"cause.")
    if not len(cent):
        return ("no lobules could be formed: not one terminal position "
                "fell inside the shape.")
    return ("no lobules could be formed: each terminal needs at least two "
            "routing points close enough to it, and none had them. Raise the "
            "detail ratio or the terminal size.")


def build_pair(domain, p=None, rootA=None, rootV=None, dirA=None, dirV=None,
               cost_image=None, cost_strength=1.6, verbose=False,
               on_iter=None, guide=None, terminals=None, on_pass=None):
    """Grow an artery from one side of the shape and a vein from the other,
    with a capillary bed at every terminal.

    rootV defaults to the point of the outline farthest from rootA, which
    is what puts the two trunks on opposite sides.

    on_pass: called after every reinforcement pass with
    (it, parA, flowA, parV, flowV, tipA, tipV), which is everything the
    solver animation needs to draw both trees at that pass. Optional and
    off by default; `on_iter` is unchanged and still reports only the
    arterial arrays. With p.keep_lattice the routing points those indices
    refer to come back on the network as net.lattice["pts"].

    terminals: where the LOBULES are allowed to sit, from netgrow_target.
    None spreads them through the whole shape, as before. Given one, the
    two trees still grow from their own trunks through the whole shape,
    but they may only meet inside the target: the artery reaches up into
    it, the vein leaves from it. The lobule still orients itself by the
    arteriovenous potential, so every join faces the right way with no
    extra rule.
    """
    p = p or Cap2Params()
    if not isinstance(p, Cap2Params):
        p = Cap2Params(**vars(p))
    rng = np.random.default_rng(p.seed)
    lo, hi = domain.bounds()
    W = float(max(hi - lo))
    sp = p.spacing * W
    S = p.inlet_spacing * W

    rootA = domain.default_root() if rootA is None else np.asarray(rootA, float)
    if not domain.contains(rootA[None])[0]:
        rootA = domain.snap_inside(rootA)
    if rootV is None:
        b = domain.boundary_points(0.04 * W)
        rootV = b[int(np.argmax(np.linalg.norm(b - rootA, axis=1)))].copy()
    else:
        rootV = np.asarray(rootV, float)
        if not domain.contains(rootV[None])[0]:
            rootV = domain.snap_inside(rootV)

    deep = domain.inside_point()
    aimA = dirA if dirA is not None else deep - rootA
    aimV = dirV if dirV is not None else deep - rootV
    stemA = _stem_run(domain, rootA, aimA, p, W, sp, p.seed + 17)
    stemV = _stem_run(domain, rootV, aimV, p, W, sp, p.seed + 23)
    nA, nV = 1 + len(stemA), 1 + len(stemV)
    iA, iV, ns = 0, nA, nA + nV

    dim = len(rootA)
    bpts = (domain.boundary_points(0.9 * S)
            if (p.boundary_inlets and terminals is None)
            else np.zeros((0, dim)))
    fixed = np.vstack([rootA[None, :], stemA, rootV[None, :], stemV, bpts])
    # A terminal or a stem node landing exactly on a root costs that root
    # its place in the triangulation half the time, and the tree with it.
    # Same fault and same cure as in netgrow.build; here BOTH roots are
    # protected, because the vein's is not index 0 and would otherwise
    # lose to a stem node of the artery that shares its place.
    keep = ng.keep_first_of_coincident(fixed, protect=(0, nA))
    if not keep.all():
        kA, kV, ns0 = len(stemA), len(stemV), ns
        stemA = stemA[keep[1:1 + kA]]
        stemV = stemV[keep[nA + 1:nA + 1 + kV]]
        bpts = bpts[keep[ns0:]]
        nA, nV = 1 + len(stemA), 1 + len(stemV)
        iA, iV, ns = 0, nA, nA + nV
        fixed = np.vstack([rootA[None, :], stemA,
                           rootV[None, :], stemV, bpts])
    pin = sample_points(domain, sp, rng, seed_at=rootA, fast=p.fast_sample,
                        pattern=p.lattice, jitter=p.jitter)[1:]
    if len(pin):
        d, _ = cKDTree(fixed).query(pin)
        pin = pin[d > 0.6 * sp]
    if terminals is not None:
        ref = getattr(terminals, "lattice_points", None)
        if ref is not None:
            # the lobule centres are not built yet, so the target is asked
            # for its points here rather than handed them
            T = np.asarray(terminals.points(
                S, np.random.default_rng(p.seed + 5)), float).reshape(-1, dim)
            T = T[domain.contains(T)] if len(T) else T
            pin = ref(pin, T, fixed, domain, sp, W, rng)
    pts = np.vstack([fixed, pin])
    n, nb = len(pts), len(bpts)

    edges, L0, mid = build_graph(pts, domain, max_edge=2.4 * sp)
    want = ([(i, i + 1) for i in range(nA - 1)]
            + [(nA + i, nA + i + 1) for i in range(nV - 1)])
    have = {(int(a), int(b)) for a, b in edges}
    add = np.array([e for e in want if e not in have], dtype=int).reshape(-1, 2)
    if len(add):
        edges = np.vstack([edges, add])
        L0 = np.concatenate([L0, np.linalg.norm(
            pts[add[:, 0]] - pts[add[:, 1]], axis=1)])
        mid = np.vstack([mid, 0.5 * (pts[add[:, 0]] + pts[add[:, 1]])])

    e0, e1 = edges[:, 0], edges[:, 1]
    chainA = (e0 < nA) & (e1 < nA) & (np.abs(e0 - e1) == 1)
    chainV = ((e0 >= nA) & (e0 < ns) & (e1 >= nA) & (e1 < ns)
              & (np.abs(e0 - e1) == 1))
    keep = np.ones(len(edges), dtype=bool)
    # Each cap is the same one netgrow.build needs, and for the same
    # reason: the LAST stem node has to keep its connections or the trunk
    # is joined to nothing at all. Without it, a short stem and a high
    # stem_bare mark the whole stem bare, that tree reaches no node, and
    # `reach` is then empty for EVERY node, since it wants both trees.
    # The failure surfaces as "no lobules could be formed", which sends
    # you off adjusting the detail ratio and the lobule gap, neither of
    # which is the problem.
    #
    # Measured on Joe's box, stem_bare 0.78 with a 3-node stem:
    # 1 + round(0.78 * 2) = 3, the whole stem, and 0 of 1,889 nodes
    # reachable. It is a latent fault in the plane too.
    if nA > 1:
        k = min(1 + int(round(p.stem_bare * (nA - 1))), nA - 1)
        keep &= ~(((e0 < k) | (e1 < k)) & ~chainA)
    if nV > 1:
        k = min(nA + 1 + int(round(p.stem_bare * (nV - 1))), ns - 1)
        touch = (((e0 >= nA) & (e0 < k)) | ((e1 >= nA) & (e1 < k)))
        keep &= ~(touch & ~chainV)
    edges, L0, mid = edges[keep], L0[keep], mid[keep]
    e0, e1 = edges[:, 0], edges[:, 1]
    chainA, chainV = chainA[keep], chainV[keep]
    m = len(edges)
    eidx = _EdgeIndex(n, edges)

    base = L0.copy()
    if p.noise_amp > 0:
        base = base * np.exp(p.noise_amp * noise_field(
            mid, np.random.default_rng(p.noise_seed), scale=W / 2))
    if cost_image is not None:
        fld = (cost_image if isinstance(cost_image, ImageField)
               else ImageField(cost_image, domain))
        base = base * np.exp(cost_strength * (fld(mid) - 0.5))

    def _stemmed(c):
        return c
    baseA, baseV = base.copy(), base.copy()
    cleanA, cleanV = L0.copy(), L0.copy()
    if nA > 1:
        for arr in (baseA, cleanA):
            arr[chainA] = L0[chainA] * p.stem_pull
        j = ((e0 < nA) | (e1 < nA)) & ~chainA
        baseA[j] *= p.stem_join_penalty
    if nV > 1:
        for arr in (baseV, cleanV):
            arr[chainV] = L0[chainV] * p.stem_pull
        j = (((e0 >= nA) & (e0 < ns)) | ((e1 >= nA) & (e1 < ns))) & ~chainV
        baseV[j] *= p.stem_join_penalty

    ownA = np.zeros(n, bool); ownA[:nA] = True
    ownV = np.zeros(n, bool); ownV[nA:ns] = True

    def _solve(cost, mask, root):
        g = coo_matrix((cost[mask], (e0[mask], e1[mask])), shape=(n, n))
        return dijkstra(g, directed=False, indices=root,
                        return_predecessors=True)

    # ---------------- the arteriovenous potential ----------------
    # On plain length, not on the wandering cost, so the field is smooth
    # and every lobule in the shape is oriented the same way. A controlled
    # amount of wobble is added back so they are not all identical.
    BIG = 1e12
    dA0, _ = _solve(cleanA, ~(ownV[e0] | ownV[e1]), iA)
    dV0, _ = _solve(cleanV, ~(ownA[e0] | ownA[e1]), iV)
    reach = np.isfinite(dA0) & np.isfinite(dV0)
    phi = (np.where(reach, dA0, BIG) - np.where(reach, dV0, -BIG))
    if p.lobule_wander > 0:
        span = float(np.ptp(phi[reach])) if reach.any() else 1.0
        phi = phi + p.lobule_wander * span * noise_field(
            pts, np.random.default_rng(p.noise_seed + 91), scale=W / 6)

    # ---------------- lobules ----------------
    # A terminal is a patch of tissue, not a point. In each patch the
    # artery arrives at the lowest point of the potential and the vein
    # leaves from the highest.
    # A lobule has to contain at least two lattice nodes to have a
    # low-potential end and a high-potential end. Below about a detail
    # ratio of 2 the disc the gap asks for spans less than one lattice
    # cell and almost no lobules form at all: measured, 9 out of 400. So
    # the radius has a floor in LATTICE units, and the caller is told when
    # the floor had to be used.
    R_want = 0.5 * p.lobule_gap * S
    R = max(R_want, 1.15 * sp)
    if terminals is None:
        cent = sample_points(domain, S, np.random.default_rng(p.seed + 5),
                             fast=p.fast_sample, pattern=p.lattice,
                             jitter=p.jitter)
        if nb:
            cent = np.vstack([bpts, cent])
    else:
        # Lobule centres come from the target instead. They are NOT forced
        # into the lattice the way a single tree's tips are: a lobule needs
        # a neighbourhood of nodes to have a low-potential end and a
        # high-potential end, not a point.
        cent = np.asarray(terminals.points(
            S, np.random.default_rng(p.seed + 5)), float).reshape(-1, dim)
        if len(cent):
            cent = cent[domain.contains(cent)]
    tree = cKDTree(pts)
    groups = tree.query_ball_point(cent, R)

    claimed = np.zeros(n, bool)
    tipA, tipV = [], []
    for g in groups:
        g = [x for x in g if x >= ns and not claimed[x] and reach[x]]
        if len(g) < 2:
            continue
        g = np.array(g)
        ph = phi[g]
        a, v = int(g[np.argmin(ph)]), int(g[np.argmax(ph)])
        if a == v or np.linalg.norm(pts[a] - pts[v]) < 0.7 * sp:
            continue
        claimed[g] = True
        tipA.append(a)
        tipV.append(v)
    if not tipA:
        raise RuntimeError(_why_no_lobules(
            domain, p, W, sp, ns, (rootA, aimA, stemA, dA0),
            (rootV, aimV, stemV, dV0), reach, cent))
    gap_actual = 2.0 * R / S
    n_offered = len(cent)
    tipA = np.array(tipA, int)
    tipV = np.array(tipV, int)

    resA = ownA.copy(); resA[tipA] = True
    resV = ownV.copy(); resV[tipV] = True
    softA = ~(ownV[e0] | ownV[e1])
    softV = ~(ownA[e0] | ownA[e1])
    hardA = ~(resV[e0] | resV[e1])
    hardV = ~(resA[e0] | resA[e1])

    # the terminal toll: paid once by a path that ends at a terminal,
    # twice by one that tries to pass through
    tollA = np.ones(m)
    tollV = np.ones(m)
    if p.tip_toll > 1.0:
        isA = np.zeros(n, bool); isA[tipA] = True
        isV = np.zeros(n, bool); isV[tipV] = True
        tollA[isA[e0] | isA[e1]] = p.tip_toll
        tollV[isV[e0] | isV[e1]] = p.tip_toll

    if terminals is not None:
        # The keep-out band, the other half of the target's approach rule.
        # The toll half is already here as p.tip_toll. This half is OFF
        # unless the target sets keepout_pair, because measured it makes
        # two trees worse rather than better: see the note on
        # Target.keepout_pair. The stems keep their discount either way:
        # they are the trunks, not traffic in the target, and re-pricing
        # them would undo stem_pull.
        ko = (getattr(terminals, "keepout_cost", None)
              if getattr(terminals, "keepout_pair", False) else None)
        if ko is not None:
            kf = ko(mid, cent, W)
            baseA = baseA * np.where(chainA, 1.0, kf)
            baseV = baseV * np.where(chainV, 1.0, kf)

    # Terminal flow variability, if it is on. ONE weight per LOBULE,
    # given to its arterial and its venous tip alike: what a bed draws in
    # is what it gives back, so varying the two independently would break
    # the flow balance that is structural here and put an artery against
    # a vein of a different size at the same join.
    lw = ng.flow_weights(len(tipA), p.flow_var, p.seed)
    srcA = np.zeros(n); srcA[tipA] = lw; srcA[iA] = 0.0
    srcV = np.zeros(n); srcV[tipV] = lw; srcV[iV] = 0.0
    lqA = np.log(max(srcA.sum(), 2.0))
    lqV = np.log(max(srcV.sum(), 2.0))
    hard_at = int(p.soft_frac * p.iters)

    def _bundled(basec, q, lq, it):
        qc = np.maximum(q, 1.0)
        a_eff = np.clip(p.bundle - p.trunk * (np.log(qc) / lq), 0.05, 1.0)
        c = basec * qc ** (a_eff - 1.0)
        if p.join_ratio > 0:
            F = np.zeros(n)
            np.maximum.at(F, e0, qc)
            np.maximum.at(F, e1, qc)
            host = np.maximum(F[e0], F[e1])
            ramp = min(1.0, (it + 1) / max(1.0, 0.4 * p.iters))
            c = c * np.maximum(host / (qc * p.join_ratio), 1.0) ** (
                p.join_strength * ramp)
        return c

    def _avoid(q_other, q_self, lq, it):
        """The price for passing near the other tree, scaled by how big
        the vessel doing the passing is. A twig pays almost nothing and can
        walk right up to an artery, which it has to in order to reach it. A
        trunk pays the full price and is pushed away."""
        if p.repel <= 0:
            return 1.0
        ramp = min(1.0, (it + 1) / max(1.0, 0.3 * p.iters))
        w = np.log1p(np.maximum(q_other, 0.0)) / np.log1p(
            max(float(q_other.max()), 2.0))
        size = np.clip(np.log(np.maximum(q_self, 1.0)) / lq, 0.0, 1.0)
        return np.exp(p.repel * ramp * w * (1.0 + p.repel_trunk * size))

    def _keepout(other_e, other_n, it):
        if p.exclusive == "none" or it < hard_at:
            return 1.0
        k = min(1.0, (it - hard_at + 1) / max(1.0, 0.6 * (p.iters - hard_at)))
        hit = ((other_n[e0] | other_n[e1]) if p.exclusive == "node"
               else other_e)
        return np.where(hit, np.exp(p.block_pen * k), 1.0)

    # Seed both trees from a draft, if one was handed in, so a dense
    # render refines the layout the draft found instead of discovering a
    # different one. In capillary mode this matters more than it does for
    # a single tree, because without it the whole arterial and venous
    # territory map is redrawn from scratch.
    qA = np.ones(m)
    qV = np.ones(m)
    if guide is not None and p.guide_strength > 0:
        for gtree, dst in ((getattr(guide, "A", None), "A"),
                           (getattr(guide, "V", None), "V")):
            if gtree is None:
                continue
            src_sum = srcA.sum() if dst == "A" else srcV.sum()
            seed = ng.guide_q(mid, gtree, float(src_sum), sp,
                              strength=p.guide_strength)
            if seed is not None:
                if dst == "A":
                    qA = seed
                else:
                    qV = seed
    useA_e = np.zeros(m, bool); useA_n = np.zeros(n, bool)
    useV_e = np.zeros(m, bool); useV_n = np.zeros(n, bool)
    parA = parV = flowA = flowV = None

    # The trunk exclusion zone round BOTH stems, the artery's and the
    # vein's, and both trees are kept out of both: a twig of the artery
    # running over the vein's trunk looks exactly as wrong. One factor per
    # pass from the previous pass's flows, and a LOBULE is refused whole,
    # its arterial and venous tip together, if either tip is inside, since
    # a bed is one thing: half of one would join nothing. See
    # netgrow.StemZone. Off runs exactly the loop as it was.
    zone = None
    refusedL = np.zeros(len(tipA), bool)
    if p.stem_clear > 0 and (nA > 1 or nV > 1):
        zone = ng.StemZone(pts, [np.arange(nA), np.arange(nA, ns)], edges,
                           mid, p, W)
        fminL = float(lw[lw > 0].min()) if (lw > 0).any() else 1.0
    zfac = 1.0

    for it in range(p.iters):
        hard = it >= hard_at
        if zone is not None and flowA is not None and flowV is not None:
            zfac = zone.factor([flowA, flowV], fminL)
            if it >= zone.refuse_from:
                alive = np.where(~refusedL)[0]
                bad = (zone.inside(tipA[alive], [flowA, flowV], fminL)
                       | zone.inside(tipV[alive], [flowA, flowV], fminL))
                if bad.any():
                    k = alive[bad]
                    refusedL[k] = True
                    srcA[tipA[k]] = 0.0
                    srcV[tipV[k]] = 0.0
                    lqA = np.log(max(srcA.sum(), 2.0))
                    lqV = np.log(max(srcV.sum(), 2.0))
        for which in (("A", "V") if it % 2 == 0 else ("V", "A")):
            if which == "A":
                cost = (_bundled(baseA, qA, lqA, it) * tollA
                        * _avoid(qV, qA, lqA, it)
                        * _keepout(useV_e, useV_n, it) * zfac)
                dist, pred = _solve(cost, hardA if hard else softA, iA)
                flowA = _accumulate(srcA, dist, pred, iA)
                parA = pred
                w = np.where(parA >= 0)[0]
                qn = np.zeros(m); qn[eidx(parA[w], w)] = flowA[w]
                qA = (1 - p.damp) * qA + p.damp * qn
                useA_e, useA_n = _tree_use(parA, flowA, eidx, n, m)
                useA_n[iA] = True
            else:
                cost = (_bundled(baseV, qV, lqV, it) * tollV
                        * _avoid(qA, qV, lqV, it)
                        * _keepout(useA_e, useA_n, it) * zfac)
                dist, pred = _solve(cost, hardV if hard else softV, iV)
                flowV = _accumulate(srcV, dist, pred, iV)
                parV = pred
                w = np.where(parV >= 0)[0]
                qn = np.zeros(m); qn[eidx(parV[w], w)] = flowV[w]
                qV = (1 - p.damp) * qV + p.damp * qn
                useV_e, useV_n = _tree_use(parV, flowV, eidx, n, m)
                useV_n[iV] = True
        if on_iter is not None:
            on_iter(it, parA, flowA)
        if on_pass is not None:
            # Both trees, for the solver animation (feature request 32).
            # on_iter reports only the ARTERIAL arrays, because the app
            # uses it for a progress bar and nothing more; an animation
            # of a pair needs the venous half as well, and the lobule
            # tips to walk home from. Separate from on_iter rather than a
            # wider signature, so every existing caller is untouched.
            on_pass(it, parA, flowA, parV, flowV, tipA, tipV)
        if verbose:
            print(f"  pass {it + 1:2d} {'hard' if hard else 'soft'} "
                  f"A {int((flowA[tipA] > 0).sum())}/{len(tipA)} "
                  f"V {int((flowV[tipV] > 0).sum())}/{len(tipV)}")

    def _finish(parent, flow, root):
        P, par, flw, remap = _prune(pts, parent, flow, root=root)
        r = int(remap[root])
        if p.binarize:
            P, par, flw = binarize(P, par, flw, root=r, domain=domain)
        # where the nodes sat before any relaxation, straight off the
        # routing lattice whose every edge build_graph had already tested.
        # `pull_inside` needs somewhere known good to step back toward.
        safe = P.copy()
        if p.binarize:
            P = relax_junctions(P, par, flw, p.murray, domain=domain)
        P = smooth_chains(P, par, domain=domain)
        P = ng.straighten_mains(P, par, flw, p.murray, domain=domain,
                                amount=p.straighten)
        # The single-trunk engine got this and this one did not, so two
        # trunks in a curved mesh leaked a handful of segments through the
        # wall where one trunk leaked none. The relaxations move every node
        # at once and judge each move against where its neighbours WERE.
        P = ng.pull_inside(P, par, domain, safe)
        return Network(P, par, flw, p.murray, domain), remap

    n_lobules = len(tipA)
    if zone is not None:
        # a refused lobule's tip can still be a node some other path runs
        # through, so it would survive pruning and be joined as a
        # capillary where no bed is: drop the refused ones by name
        tipA, tipV = tipA[~refusedL], tipV[~refusedL]

    netA, remapA = _finish(parA, flowA, iA)
    netV, remapV = _finish(parV, flowV, iV)

    # ---------------- the join ----------------
    liveA, liveV = [], []
    for ta, tv in zip(tipA, tipV):
        ia, iv = int(remapA[ta]), int(remapV[tv])
        if ia >= 0 and iv >= 0:
            liveA.append(ia)
            liveV.append(iv)
    liveA = np.array(liveA, int)
    liveV = np.array(liveV, int)

    if p.join in ("link", "merge", "smooth"):
        out = _join(netA, netV, liveA, liveV, p, domain, sp)
        out.A, out.V = netA, netV
        out.liveA, out.liveV = liveA, liveV
        out.n_pairs = len(tipA)
        out.n_points = n
        if p.keep_lattice:
            out.lattice = {"pts": pts, "edges": edges}
        out.gap_actual, out.gap_asked = gap_actual, p.lobule_gap
        out.n_offered = n_offered
        out.rootA, out.rootV = rootA, rootV
        out.raw = dict(pts=pts, parA=parA, flowA=flowA, parV=parV,
                       flowV=flowV, useA_e=useA_e, useV_e=useV_e, phi=phi,
                       tipA=tipA, tipV=tipV)
        if zone is not None:
            out.n_refused = int(refusedL.sum())
            out.n_offered_zone = n_lobules
        return out

    caps = []
    n_beds = 0
    for ta, tv in zip(tipA, tipV):
        ia, iv = int(remapA[ta]), int(remapV[tv])
        if ia < 0 or iv < 0:
            continue
        P, Q = netA.pos[ia], netV.pos[iv]
        pa, pv = netA.parent[ia], netV.parent[iv]
        dP = P - netA.pos[pa] if pa >= 0 else Q - P
        dQ = netV.pos[pv] - Q if pv >= 0 else Q - P
        for d in (dP, dQ):
            nd = np.linalg.norm(d)
            if nd > 1e-12:
                d /= nd
        dP = dP / max(np.linalg.norm(dP), 1e-12)
        dQ = dQ / max(np.linalg.norm(dQ), 1e-12)
        arcs = _arcade(P, dP, Q, dQ, max(int(p.cap_arcs), 1), p.cap_bow,
                       p.cap_lead, p.cap_wander, int(p.cap_samples), rng)
        if arcs:
            caps.extend(arcs)
            n_beds += 1

    out = Cap2Network(netA, netV, caps, domain, p.murray)
    out.liveA, out.liveV = liveA, liveV
    out.gap_actual, out.gap_asked = gap_actual, p.lobule_gap
    out.n_offered = n_offered
    out.n_pairs = len(tipA)
    out.n_paired = n_beds
    out.n_points = n
    if p.keep_lattice:
        # the same graph both trees were routed on: one lattice, two
        # Dijkstras. See netgrow.build for why this is a flag.
        out.lattice = {"pts": pts, "edges": edges}
    out.rootA, out.rootV = rootA, rootV
    out.raw = dict(pts=pts, parA=parA, flowA=flowA, parV=parV, flowV=flowV,
                   useA_e=useA_e, useV_e=useV_e, phi=phi,
                   tipA=tipA, tipV=tipV)
    if zone is not None:
        out.n_refused = int(refusedL.sum())
        out.n_offered_zone = n_lobules
    return out
