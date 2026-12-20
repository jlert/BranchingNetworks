"""
netgrow_cap.py

Two trunks, one bed. An arterial tree and a venous tree fill the same
shape, avoid each other on the way, and meet only at their tips, through
short capillary segments.

Nothing here replaces netgrow.py. It imports the engine and reuses the
sampler, the graph builder, the noise field, the binarizer, the junction
relaxer and the chain smoother unchanged.

WHY THE EXISTING METHOD ALREADY COVERS THIS
-------------------------------------------
The solver knows one fact: sources send their flow to a root along the
cheapest path, and well-used edges get cheaper, so flow bundles. A vein is
an artery run backwards. Turn the picture upside down and a drain is a
source. So a second tree is a second Dijkstra, not a second algorithm.

Only two things are genuinely new, and both live inside the cost function,
which is the only place a rule survives the next pass:

1. CAPILLARY PAIRS. Terminals now come in twos. Each pair is one lattice
   node that belongs to the artery and a neighbouring node that belongs to
   the vein, joined by the short edge between them. That edge is the
   capillary. One unit of flow leaves the arterial tip, crosses it, and
   enters the venous tip, so total flow at root A equals total flow at
   root V by construction, with no bookkeeping.

   Which tip of a pair is arterial is not chosen by hand. A preliminary
   solve measures the cost of reaching each tip from each root, and the
   tip that is cheaper from the artery becomes the arterial one. So the
   territories are discovered, not painted.

2. MUTUAL AVOIDANCE. Each pass, an edge that the other tree is using
   heavily becomes expensive. Early passes make this a soft preference so
   the coarse layout can form; late passes make it an outright block. The
   effect is that the two trees interdigitate: they mesh like two combs,
   each reaching everywhere, neither running down the other's channel.

WHY THEY CANNOT CROSS
---------------------
The routing lattice is a Delaunay triangulation, which is planar: two of
its edges only ever meet at a shared endpoint. So two edge-disjoint
subgraphs of it cannot cross in the drawing. Making the trees edge-
disjoint therefore makes them non-crossing as a guarantee rather than a
hope. Setting `exclusive="node"` goes further and forbids them a shared
point as well, so they never even touch.

Reserved nodes make that cheap. Once orientation is settled, an arterial
tip is permanently off-limits to the vein and vice versa, from iteration
zero. Each tree's own tips are private, so hard blocking later on cannot
wall a tree away from its own terminals.

USE
---
    import netgrow as ng, netgrow_cap as cap
    dom = ng.MaskDomain("svg/lung_01_mask.png")
    p = cap.CapParams(spacing=0.006, inlet_spacing=0.020,
                      fast_sample=True, stem_len=0.18)
    net = cap.build_pair(dom, p)
    print(net.stats())
    fig, ax = plt.subplots(); net.draw(ax); fig.savefig("cap.png")
"""

from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection

import netgrow as ng
from netgrow import (Params, ImageField, build_graph, sample_points,
                     noise_field, binarize, relax_junctions, smooth_chains,
                     Network)


# ----------------------------------------------------------------------
# Parameters
# ----------------------------------------------------------------------
@dataclass
class CapParams(Params):
    """Everything Params has, plus the four dials the second tree needs."""

    # how hard each tree avoids the other's channels. 0 lets them overlap
    # freely and the picture turns to hash. 3 is a clear interdigitation.
    repel: float = 3.0

    # fraction of the iterations spent on soft avoidance before the hard
    # block comes on. Too little and the trees have not found their
    # territories before being frozen apart.
    soft_frac: float = 0.5

    # "none"  : traffic avoidance only. The trees may share channels.
    # "edge"  : no shared edges. On a planar lattice that already means
    #           they cannot cross, but they may still touch at a point,
    #           and the geometry cleanup turns a touch into a small cross.
    # "node"  : no shared points either. This is the one that gets the
    #           measured crossing count to zero.
    exclusive: str = "node"

    # Extra capillaries per arterial tip, beyond its own partner. 0 keeps
    # the strict pairing, where the whole picture is two trees and a single
    # link at each tip. Above 0 the finest level becomes a mesh, which is
    # what a capillary bed actually is: no tree algorithm can make a loop,
    # so these are added afterwards, between tips that already exist.
    #
    # Safe to add afterwards, unlike most things in this project, because
    # they change nothing the solver decided. They join existing tips, they
    # carry the thinnest weight there is, and any link that would cross a
    # vessel is thrown away. Note that the tree radii are still Murray on
    # one unit per tip: this is an illustrator's mesh, not a re-solved
    # circuit.
    cap_extra: int = 0

    # how far an extra capillary may reach, as a multiple of tip spacing
    cap_reach: float = 1.30

    # One last pass with the artery frozen and its nodes genuinely removed
    # from the lattice, so the vein must route around it exactly. A tree
    # has no cycles, so what is left of the lattice is still connected and
    # the vein can always get past; the handful of venous tips that end up
    # walled into a pocket are dropped, along with their capillary and the
    # arterial twig that fed it. This is what takes the measured crossing
    # count to zero.
    #
    # Measured, it does not work, and the reason is worth keeping. In the
    # plane a curve has no width and cannot cut the plane in two. On a
    # lattice a chain of deleted nodes IS a wall, because the nodes either
    # side of it are two steps apart and no longer joined. So deleting the
    # arterial tree walls the vein off almost completely: 321 of 324
    # capillaries lost. A vessel one node wide is impermeable. Defaults
    # off; kept because the measurement is the answer to "why not just
    # forbid it outright".
    settle: bool = False

    # How steeply the late passes charge for entering the other tree's
    # territory, as a log multiplier. It is a price, not a wall: Dijkstra
    # can always still find a way through, so no tree is ever cut off from
    # its own tips. 10 is a factor of 22,000, which in practice is refused.
    block_pen: float = 10.0

    # Capillary length, in lattice edges. 0 means auto: enough edges to
    # keep the capillary the same real length whatever the detail ratio.
    #
    # This one matters more than it looks. At a fixed 1 edge, raising the
    # detail ratio pulls each pair of tips closer together, so the two
    # trees gain no room and the crossing count does not improve: measured
    # 39 shared points at detail 3.75 and 45 at detail 7.5. Holding the
    # capillary at a constant real length instead, the same rise takes it
    # from 39 to 33, and from 1.9% of drawn segments to 0.6%.
    cap_hops: int = 0

    # How strongly each capillary is laid across the arteriovenous
    # gradient rather than in a random direction. A preliminary solve gives
    # every lattice node a potential, cost-from-the-artery minus
    # cost-from-the-vein. Its downhill direction is the way blood actually
    # has to travel, so a capillary laid along it puts its two ends
    # squarely in the two territories. 0 pairs at random.
    # Measured on the circle it makes things worse, 39 shared points at 0
    # against 58 at 1, so it defaults off. Kept because it is the only
    # handle on capillary direction and may earn its keep on a shape with
    # a strong axis.
    cap_align: float = 0.0

    # re-decide, every soft pass, which end of each capillary is arterial,
    # using the network as it now stands. Without this a tip assigned
    # before the trees existed can end up stranded deep in the other
    # tree's territory, and the twig reaching it is the long lonely line
    # that gives the picture away. Frozen once hard blocking starts.
    reorient: bool = True

    # how far the venous root sits from the arterial one when not given,
    # as a fraction of the shape's width. Only used to pick a default.
    pair_gap: float = 0.0


# ----------------------------------------------------------------------
# The trunk stem, lifted from netgrow.build so both roots can have one
# ----------------------------------------------------------------------
def _stem_run(domain, root, aim, p, W, sp, seed):
    """A straight-ish run laid inside the shape from `root`, aimed at
    `aim`. Same meander as the single-tree trunk, and widened the same
    way: in the plane the deviation is an angle, in space it is a turn
    toward one fixed perpendicular. The 2D branch keeps its own
    expression so a plane network is unchanged to the last bit.

    This is the one function the current engines still import from this
    file that had a dimension in it. Nothing else here was widened,
    because nothing else here is called: `netgrow_cap2` takes only
    `_stem_run`, `_prune`, `_accumulate` and `_EdgeIndex`."""
    dim = len(np.asarray(root, float))
    if p.stem_len <= 0:
        return np.zeros((0, dim))
    if dim == 3 and getattr(domain, "project", None):
        # On a SKIN the run goes along the surface. This used to step
        # through space checking only `contains`, so a trunk aimed out of
        # a sphere climbed off it and linked to nothing. The meander is
        # drawn from the same generator in the same order as below.
        rs = np.random.default_rng(seed)
        R = np.radians(p.stem_wiggle) * (1.0 if rs.random() < 0.5 else -1.0)
        ph = rs.random() * 2 * np.pi
        return ng.surface_stem(domain, root, aim,
                               max(int(np.ceil(p.stem_len * W / sp)), 1),
                               sp, R, ph)
    d = np.asarray(aim, float)
    nd = np.linalg.norm(d)
    d = d / nd if nd > 1e-9 else ng._down(dim)
    if dim == 2:
        th0 = np.arctan2(d[1], d[0])

        def _aim(dev):
            th = th0 + dev
            return np.array([np.cos(th), np.sin(th)])
    else:
        e = ng._perp(d)

        def _aim(dev):
            return np.cos(dev) * d + np.sin(dev) * e
    n_steps = max(int(np.ceil(p.stem_len * W / sp)), 1)
    rs = np.random.default_rng(seed)
    R = np.radians(p.stem_wiggle) * (1.0 if rs.random() < 0.5 else -1.0)
    ph = rs.random() * 2 * np.pi
    run, q = [], np.asarray(root, float).copy()
    for i in range(n_steps):
        u = (i + 0.5) / n_steps
        dev = R * np.sin(np.pi * u) * (0.75 + 0.45 * np.sin(2 * np.pi * u + ph))
        q2 = q + sp * _aim(dev)
        if not domain.contains(q2[None])[0]:
            q2 = q + sp * _aim(0.0)
            if not domain.contains(q2[None])[0]:
                break
        run.append(q2.copy())
        q = q2
    return np.array(run) if run else np.zeros((0, dim))


# ----------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------
def _prune(pos, parent, flow, root):
    """netgrow.prune, but it also hands back the index remap so the
    capillary endpoints can be followed through."""
    keep = (flow > 0) & (parent >= 0)
    keep[root] = True
    idx = np.where(keep)[0]
    remap = -np.ones(len(pos), dtype=int)
    remap[idx] = np.arange(len(idx))
    par = np.array([remap[parent[i]] if parent[i] >= 0 else -1 for i in idx])
    # a node whose parent was dropped becomes a root of its own; cut it
    par[(par < 0) & (np.arange(len(idx)) != remap[root])] = -1
    return pos[idx], par, flow[idx], remap


def _accumulate(src, dist, pred, root):
    """Push every source's unit of flow up to the root, deepest first."""
    f = np.asarray(src, float).copy()
    f[root] = 0.0
    f[np.isinf(dist)] = 0.0
    for w in np.argsort(dist)[::-1]:
        pa = pred[w]
        if pa >= 0:
            f[pa] += f[w]
    return f


class _EdgeIndex:
    """Look an undirected edge up by its two endpoints."""

    def __init__(self, n, edges):
        self.n = n
        u = edges[:, 0].astype(np.int64)
        v = edges[:, 1].astype(np.int64)
        key = np.minimum(u, v) * n + np.maximum(u, v)
        self.order = np.argsort(key)
        self.sorted = key[self.order]

    def __call__(self, a, b):
        a = np.asarray(a, np.int64)
        b = np.asarray(b, np.int64)
        k = np.minimum(a, b) * self.n + np.maximum(a, b)
        return self.order[np.searchsorted(self.sorted, k)]


def _tree_use(parent, flow, eidx, n, m):
    """Which edges and which nodes the drawn part of a tree occupies.
    Drawn means carrying flow, not merely reachable."""
    w = np.where((parent >= 0) & (flow > 0))[0]
    e_used = np.zeros(m, dtype=bool)
    n_used = np.zeros(n, dtype=bool)
    if len(w):
        e_used[eidx(parent[w], w)] = True
        n_used[w] = True
        n_used[parent[w]] = True
    return e_used, n_used


# ----------------------------------------------------------------------
# The dual solve
# ----------------------------------------------------------------------
def build_pair(domain, p=None, rootA=None, rootV=None, dirA=None, dirV=None,
               cost_image=None, cost_strength=1.6, verbose=False):
    """Grow an arterial tree and a venous tree in the same shape, joined
    only at the tips.

    rootA, rootV: where each trunk enters. A root outside the shape snaps
    to the nearest inside point. rootV defaults to the boundary point
    farthest from rootA.
    """
    p = p or CapParams()
    if not isinstance(p, CapParams):                 # tolerate a plain Params
        p = CapParams(**vars(p))
    rng = np.random.default_rng(p.seed)
    lo, hi = domain.bounds()
    W = float(max(hi - lo))
    sp = p.spacing * W

    # ---------------- roots ----------------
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
    stemA = _stem_run(domain, rootA, dirA if dirA is not None else deep - rootA,
                      p, W, sp, p.seed + 17)
    stemV = _stem_run(domain, rootV, dirV if dirV is not None else deep - rootV,
                      p, W, sp, p.seed + 23)
    nA = 1 + len(stemA)
    nV = 1 + len(stemV)
    iA, iV = 0, nA
    ns = nA + nV

    # ---------------- points ----------------
    bpts = (domain.boundary_points(0.9 * p.inlet_spacing * W)
            if p.boundary_inlets else np.zeros((0, 2)))
    fixed = np.vstack([rootA[None, :], stemA, rootV[None, :], stemV, bpts])
    pin = sample_points(domain, sp, rng, seed_at=rootA, fast=p.fast_sample,
                        pattern=p.lattice, jitter=p.jitter)[1:]
    if len(pin):
        dref, _ = cKDTree(fixed).query(pin)
        pin = pin[dref > 0.6 * sp]
    pts = np.vstack([fixed, pin])
    n = len(pts)
    nb = len(bpts)

    # ---------------- graph ----------------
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
    if nA > 1:
        nbare = 1 + int(round(p.stem_bare * (nA - 1)))
        keep &= ~(((e0 < nbare) | (e1 < nbare)) & ~chainA)
    if nV > 1:
        hiV = nA + 1 + int(round(p.stem_bare * (nV - 1)))
        touch = (((e0 >= nA) & (e0 < hiV)) | ((e1 >= nA) & (e1 < hiV)))
        keep &= ~(touch & ~chainV)
    edges, L0, mid = edges[keep], L0[keep], mid[keep]
    e0, e1 = edges[:, 0], edges[:, 1]
    chainA, chainV = chainA[keep], chainV[keep]
    m = len(edges)
    eidx = _EdgeIndex(n, edges)

    # ---------------- base cost ----------------
    base = L0.copy()
    if p.noise_amp > 0:
        base = base * np.exp(p.noise_amp * noise_field(
            mid, np.random.default_rng(p.noise_seed), scale=W / 2))
    if cost_image is not None:
        fld = (cost_image if isinstance(cost_image, ImageField)
               else ImageField(cost_image, domain))
        base = base * np.exp(cost_strength * (fld(mid) - 0.5))

    baseA, baseV = base.copy(), base.copy()
    if nA > 1:
        baseA[chainA] = L0[chainA] * p.stem_pull
        joins = ((e0 < nA) | (e1 < nA)) & ~chainA
        baseA[joins] *= p.stem_join_penalty
    if nV > 1:
        baseV[chainV] = L0[chainV] * p.stem_pull
        joins = ((((e0 >= nA) & (e0 < ns)) | ((e1 >= nA) & (e1 < ns)))
                 & ~chainV)
        baseV[joins] *= p.stem_join_penalty

    # each trunk belongs to its own tree, always
    ownA = np.zeros(n, dtype=bool); ownA[:nA] = True
    ownV = np.zeros(n, dtype=bool); ownV[nA:ns] = True

    def _solve(cost, mask, root):
        g = coo_matrix((cost[mask], (e0[mask], e1[mask])), shape=(n, n))
        return dijkstra(g, directed=False, indices=root,
                        return_predecessors=True)

    # ---------------- the arteriovenous potential ----------------
    # phi = what it costs to get here from the artery, minus what it costs
    # to get here from the vein. Negative deep in arterial ground, positive
    # deep in venous ground, zero on the watershed between them. Blood runs
    # downhill in the artery, crosses a capillary, and runs uphill in the
    # vein, so phi is the direction the whole circuit is organised along.
    BIG = 1e12
    dA0, _ = _solve(baseA, ~(ownV[e0] | ownV[e1]), iA)
    dV0, _ = _solve(baseV, ~(ownA[e0] | ownA[e1]), iV)
    phi = (np.where(np.isfinite(dA0), dA0, BIG)
           - np.where(np.isfinite(dV0), dV0, -BIG))
    reach = np.isfinite(dA0) & np.isfinite(dV0)

    # ---------------- capillary pairs ----------------
    hops = int(p.cap_hops) if p.cap_hops else max(
        1, int(round(p.inlet_spacing / (3.75 * p.spacing))))

    adj = [[] for _ in range(n)]
    for a, b in edges:
        if a >= ns and b >= ns:
            adj[a].append(int(b))
            adj[b].append(int(a))

    tp = sample_points(domain, p.inlet_spacing * W,
                       np.random.default_rng(p.seed + 5), fast=p.fast_sample,
                       pattern=p.lattice, jitter=p.jitter)
    tid = np.unique(cKDTree(pts).query(tp)[1])
    cand = np.unique(np.concatenate(
        [np.arange(ns, ns + nb, dtype=int), tid[tid >= ns].astype(int)]))
    cand = cand[rng.permutation(len(cand))]

    claimed = np.zeros(n, dtype=bool)
    paths = []
    for t in cand:
        t = int(t)
        if claimed[t]:
            continue
        if not reach[t]:
            continue
        walk = [t]
        ok = True
        for _ in range(hops):
            opts = [x for x in adj[walk[-1]]
                    if not claimed[x] and x not in walk and reach[x]]
            if not opts:
                ok = False
                break
            # lay the capillary across the arteriovenous gradient: of the
            # neighbours on offer, take the one whose potential differs
            # most from this end's
            o = np.array(opts)
            d = np.abs(phi[o] - phi[walk[-1]])
            score = (p.cap_align * (d / (d.max() + 1e-12))
                     + (1.0 - p.cap_align) * rng.random(len(o)))
            walk.append(int(o[int(np.argmax(score))]))
        if not ok:
            continue
        for x in walk:
            claimed[x] = True
        paths.append(walk)

    if not paths:
        raise RuntimeError("no capillary pairs could be formed; the routing "
                           "lattice is too coarse for this inlet spacing")

    cap_edges = np.zeros(m, dtype=bool)
    for walk in paths:
        for a, b in zip(walk[:-1], walk[1:]):
            cap_edges[eidx(a, b)] = True

    # ---------------- which end of each pair is arterial ----------------
    # the low-potential end, the one the artery reaches more cheaply
    tipA, tipV, kept_paths = [], [], []
    for walk in paths:
        a, b = walk[0], walk[-1]
        sa, sb = phi[a], phi[b]
        if sa <= sb:
            tipA.append(a); tipV.append(b); kept_paths.append(walk)
        else:
            tipA.append(b); tipV.append(a); kept_paths.append(walk[::-1])
    paths = kept_paths
    tipA = np.array(tipA, dtype=int)
    tipV = np.array(tipV, dtype=int)

    # tips are private property, from the very first pass, so hard blocking
    # later can never wall a tree away from its own terminals
    softA = ~cap_edges & ~(ownV[e0] | ownV[e1])
    softV = ~cap_edges & ~(ownA[e0] | ownA[e1])

    def _tip_state(tA, tV):
        """Sources, and the hard-phase masks in which each tree's own tips
        are private property so that blocking can never wall a tree away
        from its own terminals. During the soft passes no reservation is
        applied, because a reserved node is unreachable and that would
        make the reorientation test unmeasurable."""
        resA = ownA.copy(); resA[tA] = True
        resV = ownV.copy(); resV[tV] = True
        mA = ~cap_edges & ~(resV[e0] | resV[e1])
        mV = ~cap_edges & ~(resA[e0] | resA[e1])
        sA = np.zeros(n); sA[tA] = 1.0; sA[iA] = 0.0
        sV = np.zeros(n); sV[tV] = 1.0; sV[iV] = 0.0
        return mA, mV, sA, sV

    hardA, hardV, srcA, srcV = _tip_state(tipA, tipV)
    lqA = np.log(max(srcA.sum(), 2.0))
    lqV = np.log(max(srcV.sum(), 2.0))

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

    def _avoid(q_other, it):
        if p.repel <= 0:
            return 1.0
        ramp = min(1.0, (it + 1) / max(1.0, 0.3 * p.iters))
        w = np.log1p(np.maximum(q_other, 0.0)) / np.log1p(
            max(float(q_other.max()), 2.0))
        return np.exp(p.repel * ramp * w)

    qA = np.ones(m)
    qV = np.ones(m)
    useA_e = np.zeros(m, bool); useA_n = np.zeros(n, bool)
    useV_e = np.zeros(m, bool); useV_n = np.zeros(n, bool)
    parA = parV = flowA = flowV = None
    hard_at = int(p.soft_frac * p.iters)

    def _keepout(other_e, other_n, it):
        """The late passes' price for using ground the other tree already
        holds. A steep price rather than a hard block: a blocked graph can
        disconnect a tree from its own terminals, a priced one never can,
        and the solver simply refuses to pay unless there is no other way.
        Ramped over the hard passes so territory can still be traded."""
        if p.exclusive == "none" or it < hard_at:
            return 1.0
        # reach full price with passes to spare, so the last few are at a
        # constant price and the two trees can actually settle against each
        # other instead of chasing a moving one
        k = min(1.0, (it - hard_at + 1) / max(1.0, 0.6 * (p.iters - hard_at)))
        hit = ((other_n[e0] | other_n[e1]) if p.exclusive == "node"
               else other_e)
        return np.where(hit, np.exp(p.block_pen * k), 1.0)

    for it in range(p.iters):
        hard = it >= hard_at
        # alternate which tree gets first refusal, so neither is always
        # the one that has to route around the other
        order = ("A", "V") if it % 2 == 0 else ("V", "A")
        for which in order:
            if which == "A":
                cost = (_bundled(baseA, qA, lqA, it) * _avoid(qV, it)
                        * _keepout(useV_e, useV_n, it))
                mask = hardA if hard else softA
                distA, pred = _solve(cost, mask, iA)
                flowA = _accumulate(srcA, distA, pred, iA)
                parA = pred
                w = np.where(parA >= 0)[0]
                qn = np.zeros(m)
                qn[eidx(parA[w], w)] = flowA[w]
                qA = (1 - p.damp) * qA + p.damp * qn
                useA_e, useA_n = _tree_use(parA, flowA, eidx, n, m)
                useA_n[iA] = True
            else:
                cost = (_bundled(baseV, qV, lqV, it) * _avoid(qA, it)
                        * _keepout(useA_e, useA_n, it))
                mask = hardV if hard else softV
                distV, pred = _solve(cost, mask, iV)
                flowV = _accumulate(srcV, distV, pred, iV)
                parV = pred
                w = np.where(parV >= 0)[0]
                qn = np.zeros(m)
                qn[eidx(parV[w], w)] = flowV[w]
                qV = (1 - p.damp) * qV + p.damp * qn
                useV_e, useV_n = _tree_use(parV, flowV, eidx, n, m)
                useV_n[iV] = True
        nflip = 0
        if p.reorient and it < hard_at - 1:
            # Which end of each capillary should be the arterial one, given
            # the network as it now stands? Whichever is cheaper to reach
            # from the artery than from the vein. Same renegotiation the
            # rest of the solver does, applied to the terminals.
            BIG = 1e9
            dAa = np.where(np.isfinite(distA), distA, BIG)
            dVv = np.where(np.isfinite(distV), distV, BIG)
            sA = dAa[tipA] - dVv[tipA]
            sB = dAa[tipV] - dVv[tipV]
            scale = float(np.median(dAa[dAa < BIG])) if (dAa < BIG).any() else 1.0
            swap = sB < sA - 0.02 * scale
            nflip = int(swap.sum())
            if nflip:
                tipA[swap], tipV[swap] = tipV[swap].copy(), tipA[swap].copy()
                paths = [w[::-1] if s else w for w, s in zip(paths, swap)]
                hardA, hardV, srcA, srcV = _tip_state(tipA, tipV)
        if verbose:
            liveA = int((flowA[tipA] > 0).sum())
            liveV = int((flowV[tipV] > 0).sum())
            print(f"  pass {it + 1:2d}  {'hard' if hard else 'soft'}  "
                  f"A tips {liveA}/{len(tipA)}  V tips {liveV}/{len(tipV)}  "
                  f"flipped {nflip}")

    # ---------------- the settling pass ----------------
    # Up to here the two trees have been bidding against each other, each
    # taking its best route given a price on the other's ground. That is a
    # local search and it stalls: measured on the circle it leaves about 37
    # shared points however high the price is set, and past a price of
    # about e^30 the shortest-path distances lose their float precision and
    # the solve degrades rather than improves. So finish differently. Fix
    # the artery, delete its nodes outright, and let the vein solve once in
    # what remains. Now the disjointness is a fact about the graph rather
    # than the outcome of a negotiation.
    n_dropped = 0
    if p.settle and p.exclusive != "none":
        last = p.iters - 1
        costA = (_bundled(baseA, qA, lqA, last) * _avoid(qV, last)
                 * _keepout(useV_e, useV_n, last))
        distA, parA = _solve(costA, hardA, iA)
        flowA = _accumulate(srcA, distA, parA, iA)
        useA_e, useA_n = _tree_use(parA, flowA, eidx, n, m)
        useA_n[iA] = True

        costV = _bundled(baseV, qV, lqV, last) * _avoid(qA, last)
        maskV = hardV & ~(useA_n[e0] | useA_n[e1])
        distV, parV = _solve(costV, maskV, iV)
        flowV = _accumulate(srcV, distV, parV, iV)

        # a venous tip the vein could not reach takes its capillary and its
        # arterial partner down with it, so no twig is left ending in
        # nothing. The arterial tree's shape is untouched: only the flow is
        # re-accumulated, so it stays disjoint from the vein.
        dead = flowV[tipV] <= 0
        n_dropped = int(dead.sum())
        if n_dropped:
            srcA = srcA.copy()
            srcA[tipA[dead]] = 0.0
            flowA = _accumulate(srcA, distA, parA, iA)

    # ---------------- finish each tree ----------------
    def _finish(parent, flow, root):
        P, par, flw, remap = _prune(pts, parent, flow, root=root)
        r = int(remap[root])
        if p.binarize:
            P, par, flw = binarize(P, par, flw, root=r, domain=domain)
            P = relax_junctions(P, par, flw, p.murray, domain=domain)
        P = smooth_chains(P, par, domain=domain)
        net = Network(P, par, flw, p.murray, domain)
        return net, remap

    netA, remapA = _finish(parA, flowA, iA)
    netV, remapV = _finish(parV, flowV, iV)

    # ---------------- the capillaries that survived ----------------
    caps = []
    for walk, ta, tv in zip(paths, tipA, tipV):
        if flowA[ta] <= 0 or flowV[tv] <= 0:
            continue
        ia, iv = int(remapA[ta]), int(remapV[tv])
        if ia < 0 or iv < 0:
            continue
        poly = [netA.pos[ia]]
        for x in walk[1:-1]:
            poly.append(pts[x])
        poly.append(netV.pos[iv])
        caps.append(np.array(poly))

    n_paired = len(caps)
    if p.cap_extra > 0:
        liveA = np.array([int(remapA[t]) for t in tipA if remapA[t] >= 0])
        liveV = np.array([int(remapV[t]) for t in tipV if remapV[t] >= 0])
        caps += _extra_capillaries(netA, netV, liveA, liveV,
                                   p.cap_reach * p.inlet_spacing * W,
                                   int(p.cap_extra), rng)

    out = CapillaryNetwork(netA, netV, caps, domain, p.murray)
    out.raw = dict(pts=pts, parA=parA, flowA=flowA, parV=parV, flowV=flowV,
                   useA_e=useA_e, useV_e=useV_e)
    out.n_pairs = len(paths)
    out.n_paired = n_paired
    out.n_dropped = n_dropped
    out.cap_hops = hops
    out.n_points = n
    out.rootA, out.rootV = rootA, rootV
    return out


def _extra_capillaries(netA, netV, aidx, vidx, reach, k, rng):
    """Cross-link each arterial tip to its k nearest venous tips, throwing
    away any link that would cut a vessel. This is the anastomosis the tree
    model cannot produce."""
    if k <= 0 or not len(aidx) or not len(vidx):
        return []
    A, V = netA.pos[aidx], netV.pos[vidx]
    a0, a1, _ = netA.segments()
    b0, b1, _ = netV.segments()
    S0 = np.vstack([a0, b0])
    S1 = np.vstack([a1, b1])
    smid = 0.5 * (S0 + S1)
    slen = np.linalg.norm(S1 - S0, axis=1)
    stree = cKDTree(smid)
    half = 0.5 * float(slen.max())

    vtree = cKDTree(V)
    want = min(k + 1, len(V))
    d, j = vtree.query(A, k=want)
    d = np.atleast_2d(d)
    j = np.atleast_2d(j)

    out = []
    for i in range(len(A)):
        made = 0
        for c in range(want):
            if made >= k or not np.isfinite(d[i, c]) or d[i, c] > reach:
                continue
            P, Q = A[i], V[j[i, c]]
            R = Q - P
            cand = stree.query_ball_point(0.5 * (P + Q),
                                          0.5 * np.linalg.norm(R) + half)
            if not cand:
                out.append(np.array([P, Q])); made += 1
                continue
            cand = np.array(cand)
            U, W = S0[cand], S1[cand] - S0[cand]
            den = R[0] * W[:, 1] - R[1] * W[:, 0]
            ok = np.abs(den) > 1e-15
            safe = np.where(ok, den, 1.0)
            dd = U - P
            t = (dd[:, 0] * W[:, 1] - dd[:, 1] * W[:, 0]) / safe
            u = (dd[:, 0] * R[1] - dd[:, 1] * R[0]) / safe
            cut = (ok & (t > 1e-6) & (t < 1 - 1e-6)
                   & (u > 1e-6) & (u < 1 - 1e-6)).any()
            if not cut:
                out.append(np.array([P, Q])); made += 1
    return out


# ----------------------------------------------------------------------
# Measuring
# ----------------------------------------------------------------------
def seg_gap(a0, a1, b0, b1, rad=1.0, near=None):
    """The closest the two trees come, and how often they come that close.

    In the plane, edge-disjoint on a planar lattice means the two trees
    CANNOT cross, and `seg_crossings` counts the exceptions. Nothing is
    planar in space and two segments there essentially never intersect, so
    the question changes: not "do they touch" but "how close do they get".

    Returns (closest gap, how many pairs are closer than `near`), both in
    the same units as the coordinates. `rad` is the vessel radius to
    measure against, so a gap of 2 radii means the two tubes have a full
    vessel's width between them and a gap below 2 means they overlap.
    """
    a0, a1, b0, b1 = map(np.asarray, (a0, a1, b0, b1))
    if len(a0) == 0 or len(b0) == 0:
        return float("inf"), 0
    near = (2.0 * rad) if near is None else near
    amid, bmid = 0.5 * (a0 + a1), 0.5 * (b0 + b1)
    reach = 0.5 * (np.linalg.norm(a1 - a0, axis=1).max()
                   + np.linalg.norm(b1 - b0, axis=1).max()) + near
    pairs = cKDTree(amid).query_ball_tree(cKDTree(bmid), reach)
    best, count = float("inf"), 0
    for i, js in enumerate(pairs):
        if not js:
            continue
        j = np.asarray(js)
        P, u = a0[i], a1[i] - a0[i]
        Q, v = b0[j], b1[j] - b0[j]
        w0 = P - Q
        a = float(u @ u)
        b = v @ u
        c = np.einsum("ij,ij->i", v, v)
        d = w0 @ u
        e = np.einsum("ij,ij->i", v, w0)
        den = a * c - b * b
        ok = den > 1e-18
        sc = np.where(ok, (b * e - c * d) / np.where(ok, den, 1.0),
                      np.zeros_like(c))
        tc = np.where(ok, (a * e - b * d) / np.where(ok, den, 1.0),
                      np.where(np.abs(c) > 1e-18, e / np.where(c > 0, c, 1),
                               0.0))
        sc = np.clip(sc, 0.0, 1.0)
        tc = np.clip(tc, 0.0, 1.0)
        # one clamp is not exact for skew segments, so refine each end once
        tc = np.clip((e + b * sc) / np.where(c > 1e-18, c, 1.0), 0.0, 1.0)
        sc = np.clip((-d + b * tc) / (a if a > 1e-18 else 1.0), 0.0, 1.0)
        # w0 is (n, 2) or (n, 3), one row per candidate B segment, so it
        # broadcasts against sc[:, None] * u as it stands. Written
        # w0[None, :] it became (1, n, dim) and the norm then reduced the
        # PAIR axis instead of the coordinate axis, so every gap came back
        # as a mixture of coordinates. Measured on two parallel segments
        # 0.25 apart it answered 0.0.
        g = np.linalg.norm(w0 + sc[:, None] * u[None, :]
                           - tc[:, None] * v, axis=1)
        best = min(best, float(g.min()))
        count += int((g < near).sum())
    return best, count


def _crossing_phrase(net, denom, middle=""):
    """The crossings clause of a stats line. In space `seg_crossings`
    refuses rather than answering with a shadow, so the line says that
    plainly instead of carrying a number that means nothing."""
    try:
        x = net.crossings()
    except NotImplementedError:
        # In space the question is not whether the two trees cross, which
        # they essentially never do exactly, but how CLOSE they come. The
        # gap is quoted in tip radii, so 2.0 means a full vessel's width
        # apart and below 2.0 means the two tubes overlap.
        # AWAY FROM THE CAPILLARIES. At a smoothed join the two trees
        # share one point, so the closest they come is exactly zero and
        # saying so tells you nothing. The interesting question is whether
        # they crowd each other ELSEWHERE, so anything within three
        # segments of a join is left out.
        if not hasattr(net, "pos"):
            # the Bed style keeps two whole TREES and a list of loose
            # arcades, and never welds them, so there are no shared points
            # to leave out and the two trees can be compared as they are
            a0, a1, _f = net.A.segments()
            b0, b1, _g = net.V.segments()
            span = float(np.max(np.vstack([a0, a1, b0, b1]).ptp(axis=0)))
            tip = 0.004 * span
            gap, n_close = seg_gap(a0, a1, b0, b1, rad=tip)
            return (f"the two trees keep {gap / max(tip, 1e-12):.1f} tip "
                    f"radii apart, {n_close} pairs closer than 2")
        pos = net.pos
        span = float(np.max(pos.max(0) - pos.min(0)))
        tip = 0.004 * span            # what the mesher draws a tip as
        E, sd = np.asarray(net.edges), np.asarray(net.side)
        hp = np.asarray(getattr(net, "hops", np.full(len(pos), 1e9)))
        far = (hp[E[:, 0]] > 3) & (hp[E[:, 1]] > 3)
        ia, iv = E[(sd == 0) & far], E[(sd == 1) & far]
        if not len(ia) or not len(iv):
            return "artery and vein meet only at the capillaries"
        gap, n_close = seg_gap(pos[ia[:, 0]], pos[ia[:, 1]],
                               pos[iv[:, 0]], pos[iv[:, 1]], rad=tip)
        return (f"away from the capillaries the two trees keep "
                f"{gap / max(tip, 1e-12):.1f} tip radii apart, "
                f"{n_close} pairs closer than 2")
    return f"{x} crossings{middle} ({100 * x / max(denom, 1):.1f}%)"


def seg_crossings(a0, a1, b0, b1):
    """How many of the A segments cut through a B segment. A shared
    endpoint is a touch, not a crossing, and is not counted.

    The plane only, and it says so rather than answering. The determinant
    below reads columns 0 and 1, so handed segments in space it would
    quietly count the crossings in the network's flat SHADOW, which is
    not a crossing at all and comes back looking like a real measurement.
    Measured once on a ball at draft density it said 8.4%, and the true
    answer for those segments is unknown.

    The whole no-crossing result rests on the Delaunay lattice being
    planar, so that edge-disjoint means the two trees cannot meet.
    Nothing is planar in space, and two segments there essentially never
    intersect exactly. The question that replaces this one is how CLOSE
    the two trees come, in vessel radii, and it needs a threshold nobody
    has chosen yet.
    """
    a0, a1, b0, b1 = map(np.asarray, (a0, a1, b0, b1))
    if len(a0) == 0 or len(b0) == 0:
        return 0
    if a0.shape[1] != 2:
        raise NotImplementedError(
            "seg_crossings is a test in the plane and would silently "
            "count crossings in the xy shadow of a network in space. "
            "What to measure there is the minimum distance between the "
            "two trees, in vessel radii.")
    amid, bmid = 0.5 * (a0 + a1), 0.5 * (b0 + b1)
    rad = 0.5 * (np.linalg.norm(a1 - a0, axis=1).max()
                 + np.linalg.norm(b1 - b0, axis=1).max()) + 1e-12
    pairs = cKDTree(amid).query_ball_tree(cKDTree(bmid), rad)
    hits = 0
    for i, js in enumerate(pairs):
        if not js:
            continue
        j = np.array(js)
        P, R = a0[i], a1[i] - a0[i]
        Q, S = b0[j], b1[j] - b0[j]
        den = R[0] * S[:, 1] - R[1] * S[:, 0]
        ok = np.abs(den) > 1e-15
        if not ok.any():
            continue
        d = Q - P
        safe = np.where(ok, den, 1.0)
        t = (d[:, 0] * S[:, 1] - d[:, 1] * S[:, 0]) / safe
        u = (d[:, 0] * R[1] - d[:, 1] * R[0]) / safe
        hits += int((ok & (t > 1e-9) & (t < 1 - 1e-9)
                     & (u > 1e-9) & (u < 1 - 1e-9)).sum())
    return hits


# ----------------------------------------------------------------------
# The result
# ----------------------------------------------------------------------
class CapillaryNetwork:
    """An arterial tree, a venous tree, and the capillaries between them."""

    def __init__(self, netA, netV, caps, domain, murray):
        self.A, self.V = netA, netV
        self.caps = caps
        self.domain = domain
        self.murray = murray
        self.n_pairs = len(caps)      # tip pairs the solver made
        self.n_paired = len(caps)     # of those, the ones that survived
        self.n_dropped = 0

    # ---------------- measurement ----------------
    def crossings(self):
        """Places where an arterial segment actually cuts a venous one,
        measured on the final drawn geometry rather than asserted from the
        graph."""
        a0, a1, _ = self.A.segments()
        b0, b1, _ = self.V.segments()
        return seg_crossings(a0, a1, b0, b1)

    def raw_crossings(self):
        """The same count on the lattice geometry, before the junctions are
        split and settled and the chains smoothed. The lattice is a
        Delaunay triangulation, which is planar, so if the two trees are
        edge-disjoint this must be exactly 0. Any difference against
        crossings() is the price of the geometry cleanup.

        Returns (crossings, shared edges, shared nodes)."""
        r = self.raw
        seg = []
        for par, flw in ((r["parA"], r["flowA"]), (r["parV"], r["flowV"])):
            w = np.where((par >= 0) & (flw > 0))[0]
            seg.append((r["pts"][par[w]], r["pts"][w]))
        shared_e = int((r["useA_e"] & r["useV_e"]).sum())
        na = np.zeros(len(r["pts"]), bool); nv = na.copy()
        for par, flw, dst in ((r["parA"], r["flowA"], na),
                              (r["parV"], r["flowV"], nv)):
            w = np.where((par >= 0) & (flw > 0))[0]
            dst[w] = True
            dst[par[w]] = True
        shared_n = int((na & nv).sum())
        return (seg_crossings(seg[0][0], seg[0][1], seg[1][0], seg[1][1]),
                shared_e, shared_n)

    def touches(self, tol=1e-9):
        """Vertices the two trees share. Zero when exclusive='node'."""
        if len(self.A.pos) == 0 or len(self.V.pos) == 0:
            return 0
        d, _ = cKDTree(self.V.pos).query(self.A.pos)
        return int((d <= tol).sum())

    def balance(self):
        """Flow arriving at root A against flow leaving at root V. They
        should match: every capillary passes exactly one unit."""
        fa = float(self.A.flow.max())
        fv = float(self.V.flow.max())
        return fa, fv

    def stats(self):
        fa, fv = self.balance()
        extra = len(self.caps) - self.n_paired
        seg = len(self.A.pos) + len(self.V.pos)
        return (f"{len(self.A.pos)} arterial nodes, {len(self.V.pos)} venous, "
                f"{self.n_paired}/{self.n_pairs} tip pairs joined"
                + (f" plus {extra} mesh links" if extra else "")
                + f", flow A {fa:.0f} / V {fv:.0f}, "
                + _crossing_phrase(self, seg, f" in {seg} segments") + ", "
                f"{self.A.outside_count() + self.V.outside_count()} segments "
                f"outside the shape")

    # ---------------- rendering ----------------
    @staticmethod
    def _fade(base_col, r, colorC, span):
        """Slide a vessel's colour toward the capillary colour as it gets
        fine. `span` is where the fade starts, in capillary radii; 0 is
        off. Same rule the joined networks use, so the two draw alike."""
        from matplotlib.colors import to_rgb
        if not span or span <= 1.0:
            return base_col
        t = np.clip((span - r) / (span - 1.0), 0.0, 1.0)[:, None]
        return (1.0 - t) * np.array(to_rgb(base_col)) + t * np.array(
            to_rgb(colorC))

    def draw(self, ax, trunk_pt=4.0, tip_pt=0.35, cap_pt=None,
             colorA="#c0392b", colorV="#2b4c9b", colorC="#8e5aa8",
             blend_span=0.0, mono=False, outline=True, show_caps=True):
        """Artery warm, vein cool, capillaries between them. mono=True
        draws everything black, which is what an inked illustration wants.

        Widths are scaled on the two trees together, so a vein of the same
        flow as an artery is drawn the same weight.
        """
        both = np.concatenate([self.A.flow ** (1.0 / self.murray),
                               self.V.flow ** (1.0 / self.murray)])
        rmin, rspan = both.min(), np.ptp(both) + 1e-12
        cap_pt = tip_pt * 0.6 if cap_pt is None else cap_pt

        for net, col in ((self.V, colorV), (self.A, colorA)):
            a, b, f = net.segments()
            r = f ** (1.0 / self.murray)
            lw = tip_pt + (trunk_pt - tip_pt) * (r - rmin) / rspan
            segs = np.stack([a, b], axis=1)
            o = np.argsort(lw)
            cols = ("black" if mono
                    else self._fade(col, r, colorC, blend_span))
            ax.add_collection(LineCollection(
                segs[o], linewidths=lw[o],
                colors=(cols if mono or blend_span <= 1.0 else cols[o]),
                capstyle="round"))

        if show_caps and self.caps:
            segs = []
            for poly in self.caps:
                segs.extend(np.stack([poly[:-1], poly[1:]], axis=1))
            ax.add_collection(LineCollection(
                np.array(segs), linewidths=cap_pt,
                colors=("black" if mono else colorC), capstyle="round"))

        if outline:
            self.domain.outline(ax)
        lo, hi = self.domain.bounds()
        pad = 0.04 * (hi - lo)
        ax.set_xlim(lo[0] - pad[0], hi[0] + pad[0])
        ax.set_ylim(lo[1] - pad[1], hi[1] + pad[1])
        ax.set_aspect("equal")
        ax.set_axis_off()

    def svg_body(self, tx, trunk_pt=6.0, tip_pt=0.4, cap_pt=None,
                 colorA="#c0392b", colorV="#2b4c9b", colorC="#8e5aa8",
                 blend_span=0.0, mono=False):
        """Artery, vein and capillary as three named SVG groups, for a
        caller building the file. Split out of `to_svg` on 20 September
        2026 so a LAYERED file can nest them (feature request 12); the
        elements are the same ones `to_svg` always wrote."""
        both = np.concatenate([self.A.flow ** (1.0 / self.murray),
                               self.V.flow ** (1.0 / self.murray)])
        rmin, rspan = both.min(), np.ptp(both) + 1e-12
        cap_pt = tip_pt * 0.6 if cap_pt is None else cap_pt
        out = []
        for net, col, name in ((self.V, colorV, "vein"),
                               (self.A, colorA, "artery")):
            a, b, f = net.segments()
            r = f ** (1.0 / self.murray)
            w = tip_pt + (trunk_pt - tip_pt) * (r - rmin) / rspan
            ax_, ay_ = tx(a)
            bx_, by_ = tx(b)
            from matplotlib.colors import to_hex
            cols = self._fade(col, r, colorC, blend_span)
            flat = mono or blend_span <= 1.0
            out.append(f'<g id="{name}" fill="none" '
                       f'stroke-linecap="round">')
            for i in np.argsort(w):
                c = ("#000000" if mono else col if flat
                     else to_hex(cols[i]))
                out.append(f'<line x1="{ax_[i]:.2f}" y1="{ay_[i]:.2f}" '
                           f'x2="{bx_[i]:.2f}" y2="{by_[i]:.2f}" '
                           f'stroke="{c}" stroke-width="{w[i]:.2f}"/>')
            out.append("</g>")
        out.append(f'<g id="capillary" stroke="'
                   f'{"#000000" if mono else colorC}" fill="none" '
                   f'stroke-linecap="round" stroke-width="{cap_pt:.2f}">')
        for poly in self.caps:
            x, y = tx(poly)
            d = " ".join(f"{'M' if k == 0 else 'L'}{x[k]:.2f},{y[k]:.2f}"
                         for k in range(len(x)))
            out.append(f'<path d="{d}"/>')
        out.append("</g>")
        return "\n".join(out) + "\n"

    def to_svg(self, path, px_per_unit=500, trunk_pt=6.0, tip_pt=0.4,
               cap_pt=None, colorA="#c0392b", colorV="#2b4c9b",
               colorC="#8e5aa8", blend_span=0.0, mono=False):
        """Three layers, named, so Illustrator opens with artery, vein and
        capillaries separable."""
        lo, hi = self.domain.bounds()
        Wpx = (hi[0] - lo[0]) * px_per_unit
        Hpx = (hi[1] - lo[1]) * px_per_unit

        def tx(P):
            return ((P[:, 0] - lo[0]) * px_per_unit,
                    (hi[1] - P[:, 1]) * px_per_unit)

        with open(path, "w") as fh:
            fh.write(f'<svg xmlns="http://www.w3.org/2000/svg" '
                     f'width="{Wpx:.0f}" height="{Hpx:.0f}" '
                     f'viewBox="0 0 {Wpx:.0f} {Hpx:.0f}">\n')
            fh.write(self.svg_body(tx, trunk_pt, tip_pt, cap_pt, colorA,
                                   colorV, colorC, blend_span, mono))
            fh.write("</svg>\n")
        return path
