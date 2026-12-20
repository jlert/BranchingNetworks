"""Where an artery and a vein cross, the smaller passes over or under the
larger. Request 21, Joe, 18 September 2026.

The solver never makes a crossing in the plane, but the smoothing after it
does, and on a skin the trees are free to cross; either way the TUBES then
run through each other, which is what shows in a render. This lifts a
stretch of the smaller vessel clear of the larger along "up": +z for a flat
network, the skin's outward normal on a surface. It works on the centreline
the mesher is about to sweep, after the meander and the relief, so it acts
on exactly what is exported.

It changes no topology. What it hands back is a lift for every node of the
network plus extra points INSIDE existing edges, where a bump needs more
points than the vessel had, so every other part of the mesher (strands,
radii, v, the weight maps) sees the network it always saw.

This is finest-scale decoration, the kind of after-the-solve change this
project tolerates (CLAUDE.md, "Controls must live INSIDE the cost
function"): it moves only vessels that already run through each other, and
only along up, so seen from above nothing moves at all.

HOW A CONTACT IS FOUND. Pairs of artery and vein segments whose tubes are
closer than the sum of their radii plus a clearance, measured between the
segments themselves, not their end points. Where the two trees MEET, at a
capillary join, they touch on purpose, so a pair is only a contact when
the way THROUGH the network between its two closest points is long
compared with the two vessels' size (`JOIN_REACH` times the sum of their
radii). Touching pairs that share a segment or a node form one contact.
A contact is a CROSSING when, seen from up, the two centrelines actually
cross; the rest are vessels lying side by side, which are a different
problem and are left alone unless asked for.

WHICH VESSEL MOVES. The smaller, by radius where they cross; a tie goes to
the vein. Only the smaller vessel itself: nothing more than `STIFF_RATIO`
times thicker than it moves, so a twig does not drag its trunk. If the
smaller one reaches its own capillary join within a clearance of the
crossing, it has no room to rise, and the LARGER one dips instead, the
other way, so "over" still means the smaller ends up in front.

THE SHAPE OF THE MOVE. At every point of the moving vessel near the other,
the height it must reach for the two tubes to clear, which over a round
tube is a semicircle; then that envelope spread along the moving vessel by
a smooth kernel whose reach is `stiffness` times the clearance. A low
stiffness hugs the crossed vessel, a high one lifts a long gentle arc. The
spread follows the network from the moving vessel, into its branches and
on through a capillary join into the twig on the other side, and comes
down smoothly to nothing where it meets the vessel being crossed or
anything thicker. No rise or fall is ever sharper than a tube can bend
without folding (`MIN_BEND`); where there is not room for that, the lift
rises less and the two are left touching rather than creased. Contacts on
one vessel close enough for their bumps to meet go the same way, so a
vessel does not go over one and under the next.

ORDER. Contacts are settled largest moving vessel first, each measured
against where everything already is, so a smaller vessel clears a larger
one wherever that one has been moved to. Then the contacts are found
again, because a lift can make a new one, up to `ROUNDS` times.

WHAT IT MEASURED, 18 September 2026, crossings found and left, with
Joe's own tube sizes (24 mm trunk, 0.63 mm tips, 1.99 m board):
  his sphere skin, 880 tips          106 found, 3 left
  a sphere skin, 4,000 tips          368 found, 7 left
  the flat lung, 880 tips, no relief  38 found, 1 left
  the flat lung, 4,000 tips           78 found, 12 left
  a sphere skin, 20,000 tips         808 found, 66 left
What is left is where the vessels are crowded: the lift would have to
fold a tube to clear them, and it does not.
"""
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix, csr_matrix
from scipy.sparse.csgraph import dijkstra, connected_components


# How many times the contacts are found again after lifting, since a lift
# can make a new one. On Joe's sphere at 880 tips the crossings left after
# each round went 106, 22, 5, 3; a fifth round changed nothing.
ROUNDS = 4
# Points per clearance along a bump. The lift is exact at its points and
# dips a little between them; at 2 per clearance 16 crossings were left
# on that sphere against 2 at 3.
DENSITY = 3.0
# A pair is at a capillary join, where the two trees touch on purpose,
# when the way through the network between its two closest points is
# shorter than this many times the sum of their radii. Every true crossing
# measured on the sphere at 880 tips was over 3.2.
JOIN_REACH = 3.0
# The tightest a lift may bend a vessel, in its own radii. A tube folds
# into itself on the inside of a bend tighter than its own radius; this
# leaves a margin. Measured on the flat lung at 4,000 tips, 1.0 left 5
# crossings and 21 severe folds, 2.5 left 11 and 2.
MIN_BEND = 2.5
# The smaller vessel moves unless it reaches its own capillary join
# within this many clearances of the crossing; then the larger dips
# instead, if it has more room. Measured from the crossing point itself
# this swapped 10 of 106 crossings on the sphere; measured from anywhere
# on the contact it had swapped 42.
SWAP_ROOM = 1.0
# A lift does not spread into a vessel more than this many times thicker
# than the one moving: the larger stays put, as Joe asked. Before this a
# twig's lift, spread over the twig's short reach, bent its trunk tighter
# than the trunk's own radius and the trunk's rings folded.
STIFF_RATIO = 1.5


# ----------------------------------------------------------------------
# small geometry
# ----------------------------------------------------------------------
def seg_closest(p0, p1, q0, q1):
    """Closest distance between segments p0p1 and q0q1, row by row, and
    where on each it falls (0 to 1)."""
    u, v, w0 = p1 - p0, q1 - q0, p0 - q0
    a, b, c = (u * u).sum(1), (u * v).sum(1), (v * v).sum(1)
    d, e = (u * w0).sum(1), (v * w0).sum(1)
    D = a * c - b * b
    ok = D > 1e-12 * np.maximum(a * c, 1e-300)
    s = np.clip(np.where(ok, (b * e - c * d) / np.where(ok, D, 1.0), 0.0),
                0.0, 1.0)
    t = np.clip((b * s + e) / np.maximum(c, 1e-300), 0.0, 1.0)
    s = np.clip((b * t - d) / np.maximum(a, 1e-300), 0.0, 1.0)
    dv = w0 + s[:, None] * u - t[:, None] * v
    return np.linalg.norm(dv, axis=1), s, t


def _smooth01(u):
    u = np.clip(u, 0.0, 1.0)
    return u * u * (3.0 - 2.0 * u)


def _kernel(u):
    """1 at 0, 0 at 1, flat at both ends, so a bump has no crease at its
    top or where it meets the vessel's own course."""
    u = np.clip(np.abs(u), 0.0, 1.0)
    return (1.0 - u * u) ** 2


def skin_up(dom, P):
    """A skin's outward normal at every point, averaged over a small patch
    as netgrow_solid._skin_normal does, since one facet of a coarse mesh
    can read ten degrees off."""
    P = np.asarray(P, float)
    idx = dom.tree.query_ball_point(P, 0.03 * dom.W)
    U = np.zeros((len(P), 3))
    for i, js in enumerate(idx):
        if len(js) < 3:
            _, js = dom.tree.query(P[i], k=8)
        U[i] = dom.N[np.asarray(js, int)].sum(0)
    return U / np.maximum(np.linalg.norm(U, axis=1, keepdims=True), 1e-12)


# ----------------------------------------------------------------------
# the centreline as a graph that can be refined
# ----------------------------------------------------------------------
class Graph:
    """Nodes and edges, where every node added later knows which ORIGINAL
    edge it lies in and how far along (original nodes carry edge -1)."""

    def __init__(self, P, E, S, Re, U):
        self.n0 = len(P)
        self.P = np.asarray(P, float)
        self.U = np.asarray(U, float)
        self.E = np.asarray(E, np.int64).reshape(-1, 2)
        self.S = np.asarray(S, int)
        self.Re = np.asarray(Re, float).reshape(-1, 2)   # radius, each end
        m = len(self.E)
        self.oe = np.arange(m)
        self.ot = np.tile([0.0, 1.0], (m, 1))
        self.node_oe = np.full(len(self.P), -1)
        self.node_t = np.zeros(len(self.P))
        self._inc = None

    def lengths(self, P):
        return np.linalg.norm(P[self.E[:, 1]] - P[self.E[:, 0]], axis=1)

    def refine(self, pieces):
        """Cut edge i into pieces[i] equal parts. Returns, for each new
        node, the two nodes it lies between and how far along."""
        pieces = np.asarray(pieces, int)
        cut = np.where(pieces > 1)[0]
        if not len(cut):
            return np.zeros(0, int), np.zeros(0, int), np.zeros(0)
        k = pieces[cut]
        nnew = int((k - 1).sum())
        base = len(self.P)
        # every new node: which cut edge, and its step along it
        owner = np.repeat(np.arange(len(cut)), k - 1)
        step = np.arange(nnew) - np.repeat(np.r_[0, np.cumsum(k - 1)[:-1]], k - 1) + 1
        u = step / k[owner]
        e = cut[owner]
        a, b = self.E[e, 0], self.E[e, 1]
        newP = self.P[a] + u[:, None] * (self.P[b] - self.P[a])
        Ui = self.U[a] + u[:, None] * (self.U[b] - self.U[a])
        Ui /= np.maximum(np.linalg.norm(Ui, axis=1, keepdims=True), 1e-12)
        t0, t1 = self.ot[e, 0], self.ot[e, 1]
        ids = base + np.arange(nnew)
        # the chain of each cut edge: a, its new nodes, b
        first = np.r_[0, np.cumsum(k)[:-1]]            # first piece of each
        npieces = int(k.sum())
        powner = np.repeat(np.arange(len(cut)), k)
        pstep = np.arange(npieces) - np.repeat(first, k)
        # node at chain position j of cut edge c: j = 0 is a, j = k is b
        def chain(c, j):
            out = np.where(j == 0, self.E[cut[c], 0],
                           np.where(j == k[c], self.E[cut[c], 1], 0))
            mid = (j > 0) & (j < k[c])
            off = np.r_[0, np.cumsum(k - 1)[:-1]]
            out = np.where(mid, base + off[c] + j - 1, out)
            return out
        ea = chain(powner, pstep)
        eb = chain(powner, pstep + 1)
        u0 = pstep / k[powner]
        u1 = (pstep + 1) / k[powner]
        ec = cut[powner]
        r0, r1 = self.Re[ec, 0], self.Re[ec, 1]
        T0, T1 = self.ot[ec, 0], self.ot[ec, 1]
        keep = pieces <= 1
        self.P = np.vstack([self.P, newP])
        self.U = np.vstack([self.U, Ui])
        self.node_oe = np.r_[self.node_oe, self.oe[e]]
        self.node_t = np.r_[self.node_t, t0 + u * (t1 - t0)]
        self.E = np.vstack([self.E[keep], np.stack([ea, eb], 1)])
        self.S = np.r_[self.S[keep], self.S[ec]]
        self.Re = np.vstack([self.Re[keep],
                             np.stack([r0 + u0 * (r1 - r0),
                                       r0 + u1 * (r1 - r0)], 1)])
        self.oe = np.r_[self.oe[keep], self.oe[ec]]
        self.ot = np.vstack([self.ot[keep],
                             np.stack([T0 + u0 * (T1 - T0),
                                       T0 + u1 * (T1 - T0)], 1)])
        self._inc = None
        return a, b, u

    def adjacency(self, P, emask=None):
        E = self.E if emask is None else self.E[emask]
        n = len(P)
        L = np.maximum(np.linalg.norm(P[E[:, 1]] - P[E[:, 0]], axis=1), 1e-15)
        return coo_matrix((np.r_[L, L], (np.r_[E[:, 0], E[:, 1]],
                                         np.r_[E[:, 1], E[:, 0]])),
                          shape=(n, n)).tocsr()

    def incidence(self):
        """node -> the edges at it, as CSR."""
        if self._inc is None:
            m = len(self.E)
            self._inc = csr_matrix(
                (np.ones(2 * m, bool),
                 (np.r_[self.E[:, 0], self.E[:, 1]], np.r_[np.arange(m), np.arange(m)])),
                shape=(len(self.P), m))
        return self._inc

    def edges_at(self, nodes):
        inc = self.incidence()
        return np.unique(inc[np.asarray(nodes, np.int64)].indices)

    def current(self, oes):
        """The current edges that make up these original edges."""
        order = np.argsort(self.oe, kind="stable")
        so = self.oe[order]
        oes = np.asarray(sorted(oes), np.int64)
        lo = np.searchsorted(so, oes, "left")
        hi = np.searchsorted(so, oes, "right")
        return (np.concatenate([order[a:b] for a, b in zip(lo, hi)])
                if len(oes) else np.zeros(0, np.int64))


# ----------------------------------------------------------------------
# finding the contacts
# ----------------------------------------------------------------------
def _nearest_pin(g, P, pin, side, limit):
    """Distance along one side's own vessels to the nearest capillary
    join, and which join it is."""
    n = len(P)
    pins = np.where(pin)[0]
    if not len(pins):
        return np.full(n, np.inf), np.full(n, -1)
    A = g.adjacency(P, g.S == side)
    d, _pred, src = dijkstra(A, indices=pins, min_only=True,
                             return_predecessors=True, limit=limit)
    return d, src


def find(g, P, pin, pairs=((0, 1),), gap=0.25, join_reach=JOIN_REACH):
    """Every contact between tubes of the sides in `pairs`, away from the
    joins. Returns a dict of the overlapping pairs, one row each, with the
    contact label of each, or None."""
    E, S, Re = g.E, g.S, g.Re
    P0, P1 = P[E[:, 0]], P[E[:, 1]]
    L = np.linalg.norm(P1 - P0, axis=1)
    mid = 0.5 * (P0 + P1)
    rmax = Re.max(1)
    I_all, J_all = [], []
    for sa, sb in pairs:
        ia, ib = np.where(S == sa)[0], np.where(S == sb)[0]
        if not len(ia) or not len(ib):
            continue
        # by size class, so the reach a trunk needs is not paid by every
        # pair of twigs
        def classes(ix):
            q = np.quantile(rmax[ix], [0.0, 0.6, 0.9, 0.98, 1.0])
            lab = np.clip(np.searchsorted(q, rmax[ix], "right") - 1, 0, 3)
            return [ix[lab == c] for c in range(4) if (lab == c).any()]
        for ca in classes(ia):
            ta = cKDTree(mid[ca])
            for cb in classes(ib):
                reach = (0.5 * (L[ca].max() + L[cb].max())
                         + (1.0 + gap) * (rmax[ca].max() + rmax[cb].max()))
                M = ta.sparse_distance_matrix(cKDTree(mid[cb]), reach,
                                              output_type="coo_matrix")
                i, j = ca[M.row], cb[M.col]
                ok = M.data < (0.5 * (L[i] + L[j])
                               + (1.0 + gap) * (rmax[i] + rmax[j]))
                I_all.append(i[ok]); J_all.append(j[ok])
    if not I_all:
        return None
    I, J = np.concatenate(I_all), np.concatenate(J_all)
    if not len(I):
        return None
    d, s, t = seg_closest(P0[I], P1[I], P0[J], P1[J])
    ri = Re[I, 0] + s * (Re[I, 1] - Re[I, 0])
    rj = Re[J, 0] + t * (Re[J, 1] - Re[J, 0])
    hit = d < ri + rj + gap * np.minimum(ri, rj)
    I, J, d, s, t, ri, rj = (x[hit] for x in (I, J, d, s, t, ri, rj))
    if not len(I):
        return None
    # Away from the joins. Two sides are connected only THROUGH a join,
    # so the way between a point on each runs through one; a pair is at a
    # join when both points lie close to the same one.
    lim = join_reach * float((ri + rj).max())
    near = np.zeros(len(I), bool)
    cache = {}
    # Measured along the vessels as they were GROWN, not as lifted: a lift
    # lengthens a vessel a little, and that alone must not turn a pair at
    # a join into a contact.
    for sd in np.unique(np.r_[S[I], S[J]]):
        cache[int(sd)] = _nearest_pin(g, g.P, pin, int(sd), lim)
    dI =np.stack([_lookup(cache, S[I], E[I, k]) for k in (0, 1)])
    dJ = np.stack([_lookup(cache, S[J], E[J, k]) for k in (0, 1)])
    L0 = g.lengths(g.P)
    offI = np.stack([s * L0[I], (1 - s) * L0[I]])
    offJ = np.stack([t * L0[J], (1 - t) * L0[J]])
    for a in (0, 1):
        for b in (0, 1):
            same = (dI[a, 1] == dJ[b, 1]) & (dI[a, 1] >= 0)
            tot = offI[a] + dI[a, 0] + offJ[b] + dJ[b, 0]
            near |= same & (tot < join_reach * (ri + rj))
    far = ~near
    I, J, d, s, t, ri, rj = (x[far] for x in (I, J, d, s, t, ri, rj))
    if not len(I):
        return None
    # contacts: overlapping pairs that share a segment or a node
    k = len(I)
    nn = len(P)
    rows = np.r_[np.arange(k), np.arange(k), np.arange(k), np.arange(k)]
    cols = np.r_[E[I, 0], E[I, 1], E[J, 0], E[J, 1]] + k
    A = coo_matrix((np.ones(len(rows), bool), (rows, cols)),
                   shape=(k + nn, k + nn))
    _nc, lab = connected_components(A, directed=False)
    _u, lab = np.unique(lab[:k], return_inverse=True)
    return dict(I=I, J=J, d=d, s=s, t=t, ri=ri, rj=rj, lab=lab)


def _lookup(cache, sides, nodes):
    """(distance, join id) to the nearest join along each row's own side."""
    out_d = np.full(len(nodes), np.inf)
    out_p = np.full(len(nodes), -1)
    for sd, (d, p) in cache.items():
        m = sides == sd
        out_d[m] = d[nodes[m]]
        out_p[m] = p[nodes[m]]
    return np.stack([out_d, out_p.astype(float)])


def crossing(g, P, c):
    """Which overlapping pairs have centrelines that CROSS, seen from up."""
    E, I, J = g.E, c["I"], c["J"]
    a0, a1, b0, b1 = P[E[I, 0]], P[E[I, 1]], P[E[J, 0]], P[E[J, 1]]
    up = g.U[E[I, 0]] + g.U[E[I, 1]] + g.U[E[J, 0]] + g.U[E[J, 1]]
    up /= np.maximum(np.linalg.norm(up, axis=1, keepdims=True), 1e-12)

    def fl(x):
        return x - (x * up).sum(1, keepdims=True) * up
    ua, ub = fl(a1 - a0), fl(b1 - b0)

    def side(p, q0, q):
        return (np.cross(q, fl(p - q0)) * up).sum(1)
    return ((side(b0, a0, ua) * side(b1, a0, ua) < 0)
            & (side(a0, b0, ub) * side(a1, b0, ub) < 0))


def count(g, P, pin, pairs=((0, 1),), gap=0.0, join_reach=JOIN_REACH):
    """(contacts, of which crossings, overlapping segment pairs)."""
    c = find(g, P, pin, pairs, gap, join_reach)
    if c is None:
        return 0, 0, 0
    x = np.zeros(c["lab"].max() + 1, bool)
    np.logical_or.at(x, c["lab"], crossing(g, P, c))
    return len(x), int(x.sum()), len(c["I"])


# ----------------------------------------------------------------------
# the lift
# ----------------------------------------------------------------------
def _records(g, c, use, P, pin, gap, xing):
    """One record per contact: the side that moves, its edges and the
    other's (as ORIGINAL edge ids, which survive refinement), the
    clearance R it needs, and where it is."""
    lim = 2.0 * (1.0 + gap) * float((c["ri"] + c["rj"]).max())
    dpin = {sd: _nearest_pin(g, g.P, pin, sd, lim)[0] for sd in (0, 1)}
    out = []
    for q in np.where(use)[0]:
        ps = np.where(c["lab"] == q)[0]
        # Which is smaller is judged WHERE THEY CROSS, when they do: a
        # contact can run past a junction, and at its deepest point the
        # smaller vessel's thicker parent can be the one in the way.
        px = ps[xing[ps]] if xing[ps].any() else ps
        deep = px[np.argmin(c["d"][px] / (c["ri"][px] + c["rj"][px]))]
        ri, rj = c["ri"][deep], c["rj"][deep]
        si, sj = int(g.S[c["I"][deep]]), int(g.S[c["J"][deep]])
        small_i = ri < rj or (ri == rj and si == 1)
        R = ri + rj + gap * min(ri, rj)
        es = c["I"][ps] if small_i else c["J"][ps]
        eb = c["J"][ps] if small_i else c["I"][ps]
        ss, sb = (si, sj) if small_i else (sj, si)
        # how far each vessel runs from the deepest point of the contact
        # to its own nearest join, along itself
        L = g.lengths(g.P)

        def room(e, t, sd):
            d = dpin.get(sd)
            if d is None:
                return np.inf
            a, b = g.E[e]
            return min(t * L[e] + d[a], (1.0 - t) * L[e] + d[b])
        ei, ej = c["I"][deep], c["J"][deep]
        ti, tj = c["s"][deep], c["t"][deep]
        r_small = room(ei, ti, si) if small_i else room(ej, tj, sj)
        r_big = room(ej, tj, sj) if small_i else room(ei, ti, si)
        swapped = bool(r_small < SWAP_ROOM * R and r_big > r_small)
        if swapped:
            es, eb, ss = eb, es, sb
        r_mov = max(ri, rj) if swapped else min(ri, rj)
        # The vessel that moves is the one that crosses, not every edge of
        # its side the contact happens to touch: a twig crossing beside
        # its junction brought its parent's edges into the contact too,
        # and the parent was then bent at the twig's scale and folded.
        es = np.unique(es)
        es = es[g.Re[es].max(1) <= STIFF_RATIO * r_mov]
        if not len(es):
            continue
        out.append(dict(side=ss, swapped=swapped,
                        mov=set(g.oe[es].tolist()), fix=set(g.oe[eb].tolist()),
                        R=R, r=r_mov, ctr=P[g.E[c["I"][deep]]].mean(0)))
    return out


def _groups(recs, stiffness):
    """Contacts on one vessel close enough for their bumps to meet, which
    must go the same way."""
    k = len(recs)
    par = np.arange(k)

    def root(x):
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    if not k:
        return {}
    ctr = np.array([r["ctr"] for r in recs])
    R = np.array([r["R"] for r in recs])
    for a, b in cKDTree(ctr).query_pairs(float((2 * stiffness + 3) * R.max())):
        ra, rb = recs[a], recs[b]
        if (ra["side"] == rb["side"] and ra["swapped"] == rb["swapped"]
                and np.linalg.norm(ctr[a] - ctr[b])
                < (stiffness + 1.5) * (R[a] + R[b])):
            par[root(a)] = root(b)
    out = {}
    for i in range(k):
        out.setdefault(int(root(i)), []).append(i)
    return out


def _reach(rc, stiffness):
    """How far along the moving vessel a contact's lift spreads: stiffness
    times the clearance, but never so short that the tube folds."""
    return max(float(stiffness) * rc["R"], MIN_BEND * rc["r"], 1e-12)


def _profile(g, h, recs, mem, sg, stiffness, gap, tree):
    """How far one group's moving vessel has to go at every node, as a
    (nodes, amounts) pair covering only the nodes it reaches."""
    side = recs[mem[0]]["side"]
    Pc = g.P + h[:, None] * g.U
    rs_node = np.zeros(len(g.P))
    srcs, amts, reach, rmov, own, fixed = [], [], [], [], [], []
    for i in mem:
        rc = recs[i]
        mov = rc["cur_mov"]
        fix = rc["cur_fix"]
        if not len(mov) or not len(fix):
            continue
        snodes = np.unique(g.E[mov].ravel())
        snodes = snodes[~np.isin(snodes, g.E[fix].ravel())]
        if not len(snodes):
            continue
        # the other vessel, one segment wider on each side, so a node near
        # the end of the list still sees the segment nearest to it
        big = g.edges_at(np.unique(g.E[fix].ravel()))
        big = big[g.S[big] != side]
        x = Pc[snodes]
        B0, B1 = Pc[g.E[big, 0]], Pc[g.E[big, 1]]
        nb = len(big)
        xx = np.repeat(x, nb, 0)
        dd, _s, tt = seg_closest(xx, xx, np.tile(B0, (len(x), 1)),
                                 np.tile(B1, (len(x), 1)))
        j = np.argmin(dd.reshape(len(x), nb), 1)
        tj = tt.reshape(len(x), nb)[np.arange(len(x)), j]
        y = B0[j] + tj[:, None] * (B1[j] - B0[j])
        rb = g.Re[big[j], 0] + tj * (g.Re[big[j], 1] - g.Re[big[j], 0])
        # the moving vessel's own radius at each node: the largest of its
        # edges there, so a junction is measured at the thicker vessel
        es = g.edges_at(snodes)
        es = es[g.S[es] == side]
        rs_node[g.E[es, 0]] = np.maximum(rs_node[g.E[es, 0]], g.Re[es, 0])
        rs_node[g.E[es, 1]] = np.maximum(rs_node[g.E[es, 1]], g.Re[es, 1])
        rs = rs_node[snodes]
        w = x - y
        u = g.U[snodes]
        dz = (w * u).sum(1)
        dp = np.linalg.norm(w - dz[:, None] * u, axis=1)
        Rq = rb + rs + gap * np.minimum(rb, rs)
        need = np.sqrt(np.maximum(Rq * Rq - dp * dp, 0.0))
        a = np.where(dp < Rq, np.maximum(0.0, need - sg * dz), 0.0)
        on = a > 0
        srcs.append(snodes[on]); amts.append(a[on])
        reach.append(np.full(on.sum(), _reach(rc, stiffness)))
        rmov.append(np.full(on.sum(), rc["r"]))
        own.append(snodes)
        fixed.append(np.unique(g.E[fix].ravel()))
    if not srcs or not sum(len(x) for x in srcs):
        return np.zeros(0, np.int64), np.zeros(0)
    src = np.concatenate(srcs)
    a = np.concatenate(amts)
    rm = np.concatenate(rmov)
    # Never bend the tube tighter than MIN_BEND of its own radii. A rise
    # of height a over a length L bends it to about L*L / (6a), so the
    # length a lift takes to rise, or to come down to a join, has a floor
    # that grows with the height. Without it, a lift that met a join one
    # node away dropped to nothing in one step: measured on the flat lung
    # at 4,000 tips, 281 of 327 new folds were exactly that.
    Lmin = np.sqrt(6.0 * a * MIN_BEND * rm)
    Ec = np.maximum(np.concatenate(reach), Lmin)
    # Only the part of the network the lift can reach, so the cost goes
    # with the size of the bump and not the size of the network. A way
    # along the vessels is never shorter than the straight line, so a ball
    # of the largest reach, twice over for the joins, holds all of it.
    ball = tree.query_ball_point(g.P[src], 2.0 * float(Ec.max()))
    loc = np.unique(np.concatenate([np.asarray(b, np.int64) for b in ball]))
    # every side: a lift carries on through a capillary join into the twig
    # beyond it, which is one small vessel with the one that crossed.
    # Measured, that left fewer crossings on every network tried: 66 of
    # 808 on a sphere at 20,000 tips against 104 with the joins fixed.
    le = g.edges_at(loc)
    inl = np.zeros(len(g.P), bool)
    inl[loc] = True
    le = le[inl[g.E[le, 0]] & inl[g.E[le, 1]]]
    idx = np.full(len(g.P), -1)
    idx[loc] = np.arange(len(loc))
    El = idx[g.E[le]]
    Ll = np.maximum(np.linalg.norm(Pc[g.E[le, 1]] - Pc[g.E[le, 0]], axis=1), 1e-15)
    nl = len(loc)

    def csr(mask):
        e, w = El[mask], Ll[mask]
        return coo_matrix((np.r_[w, w], (np.r_[e[:, 0], e[:, 1]],
                                         np.r_[e[:, 1], e[:, 0]])),
                          shape=(nl, nl)).tocsr()
    # A vessel much THICKER than the one moving stays put, as a join does:
    # the lift of a twig must not spread back into its trunk. Spread over
    # the twig's short reach, it bent the trunk tighter than the trunk's
    # own radius, and its rings folded into each other.
    rmax_e = g.Re[le].max(1)
    stiff = np.zeros(nl, bool)
    big_e = rmax_e > STIFF_RATIO * float(rm.max())
    stiff[El[big_e, 0]] = True
    stiff[El[big_e, 1]] = True
    stiff[idx[np.unique(np.concatenate(own))]] = False
    # and the vessel being crossed never moves for this one
    fx = idx[np.unique(np.concatenate(fixed))]
    stiff[fx[fx >= 0]] = True
    pl = stiff
    free = ~pl[El[:, 0]] & ~pl[El[:, 1]]
    # The lift each source asks for, spread along the vessel's own tree
    # by the kernel, and not through a join or a thicker vessel.
    D = dijkstra(csr(free), indices=idx[src], limit=float(Ec.max()))
    prof = (a[:, None] * _kernel(D / Ec[:, None])).max(0)
    # Then brought down to nothing at every join and thicker vessel it
    # reaches, each over the length that coming down from the height
    # there takes without folding the tube, and those tapers MULTIPLIED.
    # The first version tapered by the distance to the NEAREST join, which
    # between two joins rises to a sharp ridge half way, and the ridge
    # came through into the lift as a peak: measured on the flat lung at
    # 4,000 tips, a 21 mm vein dipping in a straight-sided tent 47 mm
    # each way, bent five times tighter than its own radius.
    on = prof > 0
    if on.any():
        rmg = float(rm.max())
        Lcap = float(np.sqrt(6.0 * prof.max() * MIN_BEND * rmg))
        # only the joins at the edge of the free vessel matter; a whole
        # thicker vessel of stiff nodes would otherwise count every node
        edge_pin = np.zeros(nl, bool)
        touch = ~free & (on[El[:, 0]] | on[El[:, 1]])
        edge_pin[El[touch, 0]] = pl[El[touch, 0]]
        edge_pin[El[touch, 1]] = pl[El[touch, 1]]
        pj = np.where(edge_pin)[0]
        if len(pj):
            Dj = dijkstra(csr(np.ones(len(El), bool)), indices=pj, limit=Lcap)
            near = Dj < Lcap
            H = np.where(near, prof[None, :], 0.0).max(1)
            Lj = np.sqrt(6.0 * H * MIN_BEND * rmg)
            T = np.where(Lj[:, None] > 0,
                         _smooth01(Dj / np.maximum(Lj[:, None], 1e-300)), 1.0)
            prof = prof * T.prod(0)
    on = prof > 0
    return loc[on], prof[on]


def plan(P, E, S, Re, U, mode="random", gap=0.25, stiffness=2.0, seed=0,
         which="crossings", rounds=ROUNDS, join_reach=JOIN_REACH,
         density=DENSITY, pairs=((0, 1),), log=None):
    """Work out the lift. P (n,3) the centreline as it will be swept, E
    its edges, S the side of each (0 artery, 1 vein, 2 capillary), Re the
    tube radius at each end of each edge, U 'up' at every node.

    mode      "over", "under" or "random" (seeded, so it repeats): which
              way the SMALLER vessel goes.
    gap       clearance between the two tubes, in the smaller one's radii.
    stiffness how far the lift reaches along the moving vessel, in
              clearances (r_big + r_small + gap).
    which     "crossings" moves only vessels whose centrelines cross;
              "all" moves side-by-side contacts too.

    Returns a Weave."""
    g = Graph(P, E, S, Re, U)
    n = len(P)
    # The capillary joins, where two sides meet, and anything on a
    # capillary: where the two trees touch ON PURPOSE. A contact is only
    # counted away from them, and the room a vessel has to rise is
    # measured to them. They are free to move with a lift.
    both = np.zeros((n, 4), bool)
    for sd in range(4):
        m = g.S == sd
        both[g.E[m, 0], sd] = True
        both[g.E[m, 1], sd] = True
    pin = (both.sum(1) > 1) | both[:, 2]
    h = np.zeros(n)
    rng = np.random.default_rng(int(seed) + 2101)
    w = Weave()
    for rnd in range(int(rounds)):
        Pc = g.P + h[:, None] * g.U
        # the first round finds everything inside the clearance; after it,
        # only what really still overlaps, because a contact lifted to
        # exactly the clearance at its points dips a hair under it between
        # them, and chasing that only adds points
        c = find(g, Pc, pin, pairs, gap if rnd == 0 else 0.0, join_reach)
        if c is None:
            w.rounds.append((0, 0))
            break
        xing = crossing(g, Pc, c)
        x = np.zeros(c["lab"].max() + 1, bool)
        np.logical_or.at(x, c["lab"], xing)
        w.rounds.append((len(x), int(x.sum())))
        if log:
            log(f"round {rnd}: {len(x)} contacts, {x.sum()} crossings")
        use = x if which == "crossings" else np.ones(len(x), bool)
        if rnd == 0:
            w.found, w.found_crossings = len(x), int(x.sum())
            # the graph is still the original one here, so these edge ids
            # are the network's own, for anything that wants to look back
            w.first = dict(c, crossing=xing)
            w.E0, w.S0 = g.E.copy(), g.S.copy()
        if not use.any():
            break
        recs = _records(g, c, use, Pc, pin, gap, xing)
        if not recs:
            # every contact left was a thick vessel's edges and nothing
            # thin enough to move; an empty round, not an error
            break
        w.swapped += sum(r["swapped"] for r in recs) if rnd == 0 else 0
        for r in recs:
            r["spacing"] = min(r["R"], _reach(r, stiffness)) / density

        def refine(want):
            nonlocal h, pin
            a, b, u = g.refine(want)
            h = np.r_[h, h[a] + u * (h[b] - h[a])]
            pin = np.r_[pin, np.zeros(len(a), bool)]

        def remap():
            for r in recs:
                cm = g.current(r["mov"])
                cf = g.current(r["fix"])
                r["cur_mov"] = cm[g.S[cm] == r["side"]]
                r["cur_fix"] = cf[g.S[cf] != r["side"]]

        # 1. the moving vessel's own edges at each contact, so the height
        # it needs can be measured at enough points
        remap()
        L = g.lengths(g.P + h[:, None] * g.U)
        want = np.ones(len(g.E), int)
        for r in recs:
            e = r["cur_mov"]
            want[e] = np.maximum(want[e], np.minimum(
                np.ceil(L[e] / r["spacing"]).astype(int), 48))
        refine(want)
        remap()
        groups = _groups(recs, stiffness)
        order = sorted(groups, key=lambda q: -max(recs[i]["r"] for i in groups[q]))
        sigma = {}
        for q in sorted(groups):
            if mode == "over":
                sg = 1.0
            elif mode == "under":
                sg = -1.0
            else:
                sg = 1.0 if rng.random() < 0.5 else -1.0
            # "over" is about the SMALLER vessel; a larger one moving for
            # it goes the other way
            if recs[groups[q][0]]["swapped"]:
                sg = -sg
            # and a vessel already moved keeps going the way it went
            nodes = np.unique(np.concatenate(
                [g.E[recs[i]["cur_mov"]].ravel() for i in groups[q]]))
            hh = h[nodes] if len(nodes) else np.zeros(0)
            if len(hh) and np.abs(hh).max() > 0:
                sg = float(np.sign(hh[np.argmax(np.abs(hh))]))
            sigma[q] = sg
        # 2. everywhere each lift reaches, so the bump is drawn with
        # enough points and only there
        tree = cKDTree(g.P)
        L = g.lengths(g.P + h[:, None] * g.U)
        want = np.ones(len(g.E), int)
        for q in order:
            nodes, _v = _profile(g, h, recs, groups[q], sigma[q],
                                 stiffness, gap, tree)
            if not len(nodes):
                continue
            sp = min(recs[i]["spacing"] for i in groups[q])
            side = recs[groups[q][0]]["side"]
            e = g.edges_at(nodes)
            want[e] = np.maximum(want[e], np.minimum(
                np.ceil(L[e] / sp).astype(int), 48))
        refine(want)
        remap()
        # 3. the lift, largest moving vessel first, each against where
        # everything already is
        tree = cKDTree(g.P)
        for q in order:
            # Decided again now, not only at the start of the round: a
            # larger vessel's lift, applied a moment ago, can have carried
            # this one some way already, and pushing it back the other way
            # drove a narrow spike through where it had just been put.
            nodes = np.unique(np.concatenate(
                [g.E[recs[i]["cur_mov"]].ravel() for i in groups[q]]))
            if len(nodes):
                hh = h[nodes]
                big = np.abs(hh).max()
                if big > 0.25 * min(recs[i]["R"] for i in groups[q]):
                    sigma[q] = float(np.sign(hh[np.argmax(np.abs(hh))]))
            nodes, v = _profile(g, h, recs, groups[q], sigma[q],
                                stiffness, gap, tree)
            h[nodes] += sigma[q] * v
        w.moved += len(recs) if rnd == 0 else 0
    w.g, w.h, w.pin = g, h, pin
    Pc = g.P + h[:, None] * g.U
    w.left = count(g, Pc, pin, pairs, 0.0, join_reach)
    return w


class Weave:
    """What plan() decided, and what it found."""

    def __init__(self):
        self.g = self.h = self.pin = None
        self.rounds = []          # (contacts, crossings) found each round
        self.found = self.found_crossings = 0
        self.moved = self.swapped = 0
        self.left = (0, 0, 0)     # (contacts, crossings, pairs) after
        self.first = None         # the first round's contacts, on the
        self.E0 = self.S0 = None  # network's own edges and sides

    def node_lift(self):
        """The lift at each ORIGINAL node, and up there."""
        n = self.g.n0
        return self.h[:n], self.g.U[:n]

    def inserted(self, edges):
        """{original edge: [(t along it from its first node, lift, up)]},
        leaving out any point with no lift between two with none, which
        would add a ring to a straight stretch and change nothing."""
        g, h = self.g, self.h
        extra = np.arange(g.n0, len(g.P))
        out = {}
        if not len(extra):
            return out
        oe, t = g.node_oe[extra], g.node_t[extra]
        order = np.lexsort((t, oe))
        extra, oe, t = extra[order], oe[order], t[order]
        cuts = np.r_[0, np.where(np.diff(oe) != 0)[0] + 1, len(oe)]
        for a, b in zip(cuts[:-1], cuts[1:]):
            e = int(oe[a])
            ids = extra[a:b]
            hs = np.r_[h[edges[e, 0]], h[ids], h[edges[e, 1]]]
            keep = (hs[1:-1] != 0) | (hs[:-2] != 0) | (hs[2:] != 0)
            if keep.any():
                out[e] = [(float(t[a + j]), float(h[ids[j]]), g.U[ids[j]])
                          for j in np.where(keep)[0]]
        return out
