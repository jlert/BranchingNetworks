"""Separate arteries and veins: the two trees in two LAYERS, so their tubes
cannot run through each other. Joe, 25 September 2026, replacing request
21's weave, from his diagram `work/capillary_separation.png` and his own
hand-moved version in LightWave.

THE IDEA. Every artery rests on one side of a gap and every vein on the
other; the capillaries cross the gap. Nothing looks for a crossing: the
rule alone keeps the trees apart, whether they cross, lie side by side or
neither. The weave it replaces looked for each crossing and bent a vessel
over it, and Joe saw what that does: vessels looping up and down with no
visible reason.

Two modes:
  "branch"  every vessel RESTS on the gap: its centre sits half the gap
            plus its own radius from the midline, so a trunk rides high and
            a twig low. A branch starts at its parent's centre and settles
            onto its own height over `ease` of its length (panel 4 of the
            diagram). This is the one Joe picked, layer 7 of
            square_1_layers_comparison_v002.lwo.
  "trunk"   every artery at one height, every vein at another: half the
            gap plus that tree's largest radius (panel 2, and what Joe did
            by hand).

The CAPILLARIES run in a straight line, by distance along the capillary,
from the height of the artery they leave to the height of the vein they
enter. So both of their ends are attached by construction and they cross
the gap evenly. The capillary is exactly what `capillary_segments` says it
is, the same question `side_fade` asks.

HEIGHTS ARE PER TREE, not per point: `heights` returns (n, 2), an arterial
and a venous column, read per strand with `netgrow_mesh.v_along`, like v
and side_fade. A point can be on both trees at once, an artery running
straight through a point the vein runs through too, and one height there
would drag one vessel into the other.

FOUR THINGS THAT WENT WRONG ON THE WAY, 25 September 2026, all measured on
Joe's square_1 draft:
- A single height per point dragged a vein trunk up to meet an artery at a
  point both passed through.
- The mesher strings edges into tubes by flow alone, so at such a point it
  joined a thick artery and a thick vein into ONE tube, which then had to
  run from one layer to the other. With separation on, a vessel continues
  only into its own tree, except at a plain capillary join
  (`netgrow_mesh.strands(..., eside=)`).
- A capillary end was first labelled by the twig's own tree. Many
  capillaries are a vein twig ending on a point an ARTERY runs through, and
  that end is arterial: labelled by the twig, 512 of 686 capillary points
  saw two venous ends and jumped between layers half way.
- The first version, sent to Joe, stopped such twigs at the midline and
  let vessels near a capillary dip toward it. He saw both in LightWave:
  129 capillary ends floating free, 344 of 1,922 vessel points below the
  gap. A check that compared only tubes of the SAME tree found 1 loose end,
  so the check was rewritten to see what he saw first.

Which tree is outside is Joe's choice (MeshParams.separate_outside); the
gap is in millimetres like the tube sizes, scaled into a mesh's units the
same way. It was in tip diameters for its first hour.

MEASURED, square_1 draft, 600 tips, branch mode, gap 10 tip diameters:
artery through vein 183 flat, 0 separated; at 2,500 and 5,000 tips 845 and
1,232, both 0. What still touches is capillary crossing capillary in the
middle of the gap, which any straight crossing does.
"""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra

MODES = ("off", "branch", "trunk")
EASE_MIN = 3.0      # an ease is never shorter than this many times the
                    # drop it makes, so a short thick branch does not kink


def _smooth(u):
    u = np.clip(u, 0.0, 1.0)
    return u * u * (3.0 - 2.0 * u)


def heights(P, edges, eside, roots, prepared, gap, mode="branch", ease=0.3,
            ease_min=EASE_MIN):
    """Signed distance from the midline for every node, (n, 2): column 0 is
    what an arterial strand sees there, column 1 a venous one. Positive is
    the arterial side.

    P         node positions, any dimension (only distances are used)
    edges     (m, 2), eside (m,) 0 arterial, 1 venous
    roots     the two roots, for `capillary_segments`
    prepared  netgrow_mesh's strands with their shaped radii, as
              (nodes, eids, Rw, rmax, index)
    gap       the whole gap between the layers, world units
    Arteries come out positive; the mesher flips the sign when the veins
    are asked to go outside.
    """
    import netgrow_mesh as nm
    P = np.asarray(P, float)
    n = len(P)
    f = 0.5 * float(gap)
    incap = nm.capillary_segments(edges, eside, roots, n)
    Z = np.full((n, 2), np.nan)
    sgn = (1.0, -1.0)

    # ---- the vessels
    if mode == "trunk":
        for c in (0, 1):
            R = [float(Rw.max()) for _nd, e, Rw, _r, _s in prepared
                 if (eside[e] == c).any()]
            if not R:
                continue
            m = (eside == c) & ~incap
            Z[edges[m].ravel(), c] = sgn[c] * (f + max(R))
    else:
        # thickest first, so a branch finds its parent already placed
        for nodes, eids, Rw, _rmx, _si in sorted(prepared,
                                                  key=lambda q: -q[3]):
            ves = ~incap[eids]
            if not ves[0]:
                continue
            # the vessel part is a leading run: a strand goes thick to thin
            # and a capillary is its thin end
            k = len(eids) if ves.all() else int(np.argmin(ves))
            nd = nodes[:k + 1]
            c = 0 if eside[eids[0]] == 0 else 1
            s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(P[nd], axis=0),
                                                    axis=1))]
            h = f + Rw[:k + 1]                  # resting on the gap
            z0 = Z[nd[0], c]
            if not np.isnan(z0):
                E = sgn[c] * z0 - h[0]          # parent's centre, above
                if E > 0:                       # settle slowly from above
                    Le = max(ease * s[-1], ease_min * E, 1e-12)
                else:                           # never ride below the gap
                    Le = max(ease_min * -E, 1e-12)
                h = h + E * (1.0 - _smooth(s / Le))
            free = np.isnan(Z[nd, c])
            Z[nd[free], c] = sgn[c] * h[free]
    # a vessel point on one tree only reads the same from both columns
    for c in (0, 1):
        m = np.isnan(Z[:, c])
        Z[m, c] = Z[m, 1 - c]

    # ---- the capillaries
    cap = np.where(incap)[0]
    if len(cap):
        L = np.linalg.norm(P[edges[cap, 0]] - P[edges[cap, 1]], axis=1)
        onv = np.zeros(n, bool)
        onv[edges[~incap].ravel()] = True
        # which tree's VESSEL is at a point: an end is arterial or venous by
        # what it lands on, not by which tree the twig belongs to
        vat = np.zeros((n, 2), bool)
        for c in (0, 1):
            vat[edges[~incap & (eside == c)].ravel(), c] = True
        # every end gets its own copy of the vessel point, as in side_fade,
        # so a path cannot run out along one capillary and back along the
        # next one
        ab = edges[cap].copy()
        stub_z, stub_side = [], []
        nxt = n
        for col in (0, 1):
            k = np.where(onv[ab[:, col]])[0]
            x = ab[k, col]
            sd = eside[cap[k]]
            sd = np.where(vat[x, 0] & ~vat[x, 1], 0,
                          np.where(vat[x, 1] & ~vat[x, 0], 1, sd))
            stub_z.append(np.where(sd == 1, Z[x, 1], Z[x, 0]))
            stub_side.append(sd)
            ab[k, col] = nxt + np.arange(len(k))
            nxt += len(k)
        stub_z = np.concatenate(stub_z)
        stub_side = np.concatenate(stub_side)
        G = coo_matrix((np.r_[L, L], (np.r_[ab[:, 0], ab[:, 1]],
                                      np.r_[ab[:, 1], ab[:, 0]])),
                       shape=(nxt, nxt)).tocsr()
        inner = np.zeros(n, bool)
        inner[edges[cap].ravel()] = True
        fi = np.where(inner & ~onv)[0]
        g, hz = [], []
        for sd in (0, 1):
            d = np.full(len(fi), np.inf)
            zz = np.zeros(len(fi))
            src = n + np.where(stub_side == sd)[0]
            if len(src) and len(fi):
                dd, _p, which = dijkstra(G, indices=src, min_only=True,
                                         return_predecessors=True)
                d = dd[fi]
                ok = which[fi] >= 0
                zz[ok] = stub_z[which[fi][ok] - n]
            g.append(d)
            hz.append(zz)
        (gA, gV), (hA, hV) = g, hz
        out = np.zeros(len(fi))
        both = np.isfinite(gA) & np.isfinite(gV)
        t = gA[both] / np.maximum(gA[both] + gV[both], 1e-300)
        out[both] = hA[both] * (1.0 - t) + hV[both] * t
        a = np.isfinite(gA) & ~np.isfinite(gV)
        v = ~np.isfinite(gA) & np.isfinite(gV)
        out[a], out[v] = hA[a], hV[v]
        Z[fi, 0] = Z[fi, 1] = out
    Z[np.isnan(Z)] = 0.0
    return Z


def up(P, flat, domain=None):
    """Which way is "away from the midline": +z for a flat network, the
    skin's own outward normal, averaged over a small patch, on a surface.
    The same "up" the weave used (`netgrow_weave.skin_up`)."""
    P = np.asarray(P, float)
    if flat:
        U = np.zeros((len(P), 3))
        U[:, 2] = 1.0
        return U
    import netgrow_weave as nw
    return nw.skin_up(domain, P)


def loose_ends(strands, tol=1e-6):
    """How many tube ENDS, at a point other tubes pass, meet none of them:
    the capillary ends Joe saw floating free. `strands` is a list of each
    tube's swept centreline and node ids, as (P, nodes)."""
    at = {}
    for P, nodes in strands:
        k = len(nodes)
        for i, v in enumerate(nodes):
            at.setdefault(int(v), []).append((i in (0, k - 1), P[i]))
    bad = 0
    for L in at.values():
        if len(L) < 2:
            continue
        for j, (is_end, p) in enumerate(L):
            if is_end and min(np.linalg.norm(p - q)
                              for i, (_e, q) in enumerate(L) if i != j) > tol:
                bad += 1
    return bad
