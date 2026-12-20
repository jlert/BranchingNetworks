"""
netgrow_demand.py

Tips GROWN IN ROUNDS of demand. Feature request 36, prototyped on 28
September 2026 and brought into the app on the 29th.

Everywhere else in this project the tips are a fixed set, scattered
before the solve. Here the tissue CALLS for vessels and stops calling
once it is fed:

  1. Every point of the routing lattice is also a piece of tissue.
     Tissue within one feeding radius of any vessel is fed; the rest is
     hungry.
  2. A round sprouts new tips into the hungry ground, but only as far as
     `grow_step` feeding radii past the fed edge, so the network advances
     as a FRONT.
  3. Where to sprout: every spot in that band is scored by how much
     hungry tissue lies within `sense` of it, which is how loudly the
     tissue there calls (VEGF, in the body). The loudest takes a tip, the
     ground that tip will feed stops calling, and the next loudest is
     taken, until the round's share of the front is used.
  4. The ordinary solve runs on every tip so far, starting from the
     vessels the last round left, so new tips sprout off old vessels and
     the history is kept. Then what is still hungry is worked out again.

HISTORY IS THE WHOLE EFFECT. Measured on the prototype, the same final
tips solved once look like scattered tips, and so does growing with every
round solved from scratch. The vessels that led the growth become the
trunks. Crossings and the Horton ratios are as for scattered tips; the
price is that paths home run longer (19% against 12 to 14% with an even
front, up to 47% fingered). The full account is in feature_requests.md,
item 36, and the prototype is in archive/demos_and_measurements/demand/.

`netgrow.build` calls `grow_rounds` in place of its one `path_tree` when
`Params.grow` is on. Nothing else in the engine changes, so the lattice,
the noise, the trunk and every cleanup step are the ones it always uses.

THE ONE DIAL FOR THE FRONT. The prototype had two controls, `share` (how
much of the front sprouts in a round) and `sense` (how far the call
carries), and both push the same way: all of the front and a short call
give an even ring, a few spots and a long call give fingers. Two
controls aimed at one look argue, so the app has ONE, `grow_front`, from
0 (even: share 1, sense 3) to 1 (fingered: share 0.1, sense 8), the two
settings of the pictures Joe chose from.
"""

import numpy as np
from dataclasses import replace
from scipy.spatial import cKDTree

import netgrow as ng

# The feeding radius over the tip spacing the terminals slider asks for,
# measured so a grown network lands on the slider's count. At 0.76 the
# lung at the app's defaults grew 1.19 to 1.31 times the scattered count
# (450 and 4,500 terminals, fronts 0, 0.5 and 1), steady at about 1.26,
# and a count goes as one over the radius squared: 0.76 x sqrt(1.26).
SERVE_OVER_SPACING = 0.85
MIN_GAIN = 0.3        # a tip must feed this share of a full disc of hunger
# Solver passes per round. The memory rides the FIRST pass, which starts
# from the last round's vessels, so more passes change little: 2, 8 and 24
# gave the same character on the disc (demand_sheet_3_vessels.png), and 2
# and 4 on Joe's lung at his own settings, where 2 took a fingered draft
# from 6.0 s to 4.0 s.
ROUND_PASSES = 2
MAX_ROUNDS = 5000
# The TISSUE is the routing lattice thinned to what a detail ratio of 3
# would give, whatever the detail ratio really is. Hunger is a question at
# the scale of the tips, not of the lattice, and counting it on every
# point made the rounds' own bookkeeping grow with the detail ratio: at
# Joe's 6 it was a fifth of an 11.7 s draft. Tips still land on lattice
# points, so the solve is untouched.
TISSUE_DETAIL = 3.0


def front_setting(front):
    """(share, sense) for the one front dial. 0 is the even front, 1 the
    fingered one, and the dial goes on past 1: the share falls by ten
    for every whole step and the call carries five feeding radii
    further."""
    f = max(float(front), 0.0)
    return 10.0 ** (-f), 3.0 + 5.0 * f


def serve_radius(p, W):
    """How far a vessel feeds tissue, in world units."""
    return SERVE_OVER_SPACING * p.inlet_spacing * W


def _count_within(tree, P, r):
    """How many of the tree's points lie within r of each of P."""
    if len(P) == 0:
        return np.zeros(0)
    return np.asarray(tree.query_ball_point(P, r, return_length=True),
                      float)


def grow_rounds(pts, ns, edges, cost, p, W, on_iter=None, zone=None):
    """Grow the tips in rounds. Returns (parent, flow, info).

    pts, ns, edges, cost: the routing lattice exactly as `build` made it,
    root at 0 and the trunk at 1 .. ns-1. info says how it went: rounds,
    tips, the share of the shape fed, why it stopped, and when each tip
    was born, by round.

    on_iter is called once per ROUND, as (it, parent, flow), where `it`
    counts from 0 to p.iters - 1 as the shape fills, so a progress bar
    built for the passes of one solve reads true; raising from it stops
    the growth, which is how the app cancels.
    """
    n = len(pts)
    rng = np.random.default_rng(int(p.seed) + 36)
    share, sense = front_setting(p.grow_front)
    serve = serve_radius(p, W)
    reach = max(float(p.grow_step), 0.05) * serve
    call = sense * serve
    stop = min(max(float(p.grow_stop), 0.0), 100.0) / 100.0
    # the tissue: lattice points past the trunk, thinned at random to a
    # detail ratio of TISSUE_DETAIL when the lattice is finer than that
    detail = p.inlet_spacing / max(p.spacing, 1e-12)
    keep = min(1.0, (TISSUE_DETAIL / max(detail, 1e-9)) ** 2)
    T = np.arange(ns, n)
    if keep < 1.0:
        T = T[np.random.default_rng(int(p.seed) + 37).random(len(T)) < keep]
    PT = pts[T]
    tree = cKDTree(PT)
    probe = PT[rng.choice(len(PT), size=min(len(PT), 2000), replace=False)]
    full = float(np.median(_count_within(tree, probe, serve)))
    # uneven demand, one weight per POINT drawn once, so a tip keeps its
    # weight from the round it is born in; drawn per round it would be
    # handed a new one every time the tip count changed
    weight = (ng.flow_weights(n, p.flow_var, p.seed)
              if p.flow_var > 0 else None)

    vessel = np.zeros(n, bool)
    vessel[:ns] = True                     # the root and the trunk exist
    source = np.zeros(n)
    born = np.full(n, -1, int)
    q = None
    parent = -np.ones(n, dtype=int)
    flow = np.zeros(n)
    fed_frac, best = 0.0, 0.0
    reason = "finished"
    passes = replace(p, iters=min(ROUND_PASSES, p.iters))
    rounds = 0
    for r in range(MAX_ROUNDS):
        d = cKDTree(pts[vessel]).query(PT)[0]
        hungry = d > serve
        fed_frac = float(1.0 - hungry.mean())
        if r > 0 and fed_frac >= stop and stop < 1.0:
            reason = "stopped"
            break
        ci = np.where(hungry & (d <= serve + reach) & (source[T] == 0))[0]
        new = T[_sprout(PT, ci, hungry, tree, serve, call, share, full,
                        rng)]
        if not len(new):
            break
        source[new] = 1.0
        born[new] = r
        rounds += 1
        src = source if weight is None else source * weight
        parent, flow = ng.path_tree(n, edges, cost, 0, src,
                                    passes if q is not None else p,
                                    q0=q, zone=zone)
        q = _edge_traffic(n, edges, parent, flow)
        vessel = flow > 0
        vessel[:ns] = True
        best = max(best, fed_frac)
        if on_iter is not None:
            on_iter(min(p.iters - 1, int(best * p.iters)), parent, flow)
    else:
        reason = "round limit"
    if q is not None:
        # one full solve from the vessels the last round left
        src = source if weight is None else source * weight
        parent, flow = ng.path_tree(n, edges, cost, 0, src, p, q0=q,
                                    zone=zone)
        if on_iter is not None:
            on_iter(p.iters - 1, parent, flow)
        # the share fed by the vessels as FINISHED, not as they stood
        # when the last round began
        vessel = flow > 0
        vessel[:ns] = True
        fed_frac = float((cKDTree(pts[vessel]).query(PT)[0]
                          <= serve).mean())
    info = dict(rounds=rounds, tips=int((source > 0).sum()), fed=fed_frac,
                reason=reason, born=born, front=float(p.grow_front))
    return parent, flow, info


def _sprout(pts, ci, hungry, tree, serve, call, share, full, rng):
    """One round's new tips, loudest first. `pts` is the tissue and every
    index in and out is into it; the caller maps them to the lattice.

    Every candidate is scored by the hungry tissue within `call` of it
    (the loudness) and within `serve` (what a tip there would feed). Both
    are counted once, and after each pick only the candidates near it are
    brought up to date, by subtracting the tissue that pick has just
    claimed. The prototype kept a table of every point's neighbours
    instead, which at the fingered setting is about a thousand per point:
    600 MB at 4,500 tips. This is the same arithmetic without the table.
    """
    if len(ci) == 0:
        return []
    htree = cKDTree(pts[hungry])
    C = pts[ci]
    loud = _count_within(htree, C, call)
    gain = _count_within(htree, C, serve)
    # Many spots are EXACTLY as loud as each other; without a tie-break
    # argmax takes the lowest index and the growth leans the way the
    # lattice happens to be numbered.
    loud = loud + rng.random(len(ci)) * 1e-3
    cap = max(1, int(round(share * len(ci) / max(full, 1.0))))
    ctree = cKDTree(C)
    h = hungry.copy()
    alive = np.ones(len(ci), bool)
    new = []
    need = MIN_GAIN * full
    while len(new) < cap:
        ok = alive & (gain >= need)
        if not ok.any():
            break
        k = int(np.argmax(np.where(ok, loud, -np.inf)))
        i = int(ci[k])
        new.append(i)
        alive[k] = False
        # the tissue this tip will feed stops calling
        z = np.asarray(tree.query_ball_point(pts[i], serve), int)
        z = z[h[z]]
        if len(z) == 0:
            continue
        h[z] = False
        zt = cKDTree(pts[z])
        near = np.asarray(ctree.query_ball_point(pts[i], call + serve), int)
        near = near[alive[near]]
        if len(near):
            loud[near] -= _count_within(zt, C[near], call)
            gain[near] -= _count_within(zt, C[near], serve)
    return new


def _edge_traffic(n, edges, parent, flow):
    """Per-edge flow of a solved tree, in path_tree's own edge order: the
    traffic a round hands the next one as its starting point."""
    u, v = edges[:, 0].astype(np.int64), edges[:, 1].astype(np.int64)
    key = np.minimum(u, v) * n + np.maximum(u, v)
    korder = np.argsort(key)
    ks = key[korder]
    w = np.where(parent >= 0)[0]
    pw = parent[w].astype(np.int64)
    kk = np.minimum(pw, w) * n + np.maximum(pw, w)
    q = np.zeros(len(edges))
    q[korder[np.searchsorted(ks, kk)]] = flow[w]
    return q
