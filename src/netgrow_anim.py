"""
netgrow_anim.py

Growth animation for a finished network.

The old animation was a wipe: it revealed the finished network in order of
distance from the root, so every branch appeared at full adult thickness the
instant it showed up. Nothing grew. That is why it looked wrong.

This is an actual growth model. At any moment t:

  * A branch has only reached as far as t allows, and the branch currently
    extending is drawn part-way along, so tips creep forward instead of
    popping into existence.
  * A vessel's thickness is set by how many tips have ALREADY grown behind
    it, not by its final flow. So the whole network starts as a thin shoot
    and every vessel thickens as the territory beyond it fills in, with the
    trunk reaching full weight last. That is how a tree actually puts on
    wood, and it is the part the wipe was missing.

Since 20 September 2026 (feature request 30) there is a second frame
generator, `deflect_frames`, which adds the one thing the model above
still lacked: LATERAL motion. `growth_frames` gives every node its final
coordinate the moment it is born, so branches creep and thicken but never
move, and the result reads as a well-shaded reveal. `deflect_frames`
starts each vessel as a straight shoot continuing its parent, and rotates
it into its solved angle as the neighbourhood fills in.

netgrow.py is not touched by any of this, and neither is `growth_frames`:
with the effect off, `render_growth` calls the old generator, so an
animation made before this existed comes back frame for frame.
"""

import os

import numpy as np
from matplotlib import colormaps
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.collections import LineCollection


def growth_frames(net, n_frames=120, ease=1.0):
    """Yield (A, B, F, idx) per frame.

    A, B  segment endpoints as grown so far (the leading one is partial)
    F     flow at that moment, counting only tips already grown
    idx   index into net.segments(), so colours can stay stable
    """
    P = net.pos
    par = np.asarray(net.parent)
    n = len(P)
    kids = [[] for _ in range(n)]
    for w in range(n):
        if par[w] >= 0:
            kids[par[w]].append(w)
    depth = net.depth()

    # How much flow each node introduces on its own. Not every inlet ends
    # up as a leaf: about a third of them sit mid-branch as pass-through
    # points, so counting leaves alone leaves the finished animation
    # thinner than the real network. Subtracting each node's children from
    # its own flow recovers the true source exactly.
    src = np.asarray(net.flow, float).copy()
    for w in range(n):
        for c in kids[w]:
            src[w] -= net.flow[c]
    src = np.maximum(src, 0.0)
    givers = [i for i in range(n) if src[i] > 0 and par[i] >= 0]
    givers.sort(key=lambda i: depth[i])
    tmax = float(depth.max()) if len(depth) else 1.0

    seg = np.array([i for i in range(n) if par[i] >= 0])
    pa = par[seg]
    d_par, d_kid = depth[pa], depth[seg]
    span = np.maximum(d_kid - d_par, 1e-12)
    Ppar, Pkid = P[pa], P[seg]

    flow = np.zeros(n)
    ti = 0
    for k in range(n_frames):
        u = (k + 1) / n_frames
        t = (u ** ease) * tmax
        # every tip that has appeared by now adds one unit of flow to every
        # vessel on its way back to the root: that is what thickens them
        while ti < len(givers) and depth[givers[ti]] <= t:
            g = givers[ti]
            ti += 1
            add = src[g]
            v = g
            while v >= 0:
                flow[v] += add
                v = par[v]
        live = d_par <= t
        frac = np.clip((t - d_par) / span, 0.0, 1.0)[live, None]
        A = Ppar[live]
        B = Ppar[live] + frac * (Pkid[live] - Ppar[live])
        yield A, B, np.maximum(flow[seg][live], 1.0), seg[live]


def tail_frames(n_frames, settle):
    """How many extra frames `deflect_frames` adds after the last birth."""
    return max(1, int(round(n_frames * float(settle)))) if settle > 0 else 1


def _ease_back(m, s):
    """Ease to 1 with a small overshoot. Exactly 0 at 0 and 1 at 1."""
    u = m - 1.0
    return 1.0 + (s + 1.0) * u ** 3 + s * u ** 2


def _slerp(a, b, s):
    """Rotate the unit vectors a toward b by fraction s, per row.

    SLERP and not a lerp, because a lerp between two directions gives a
    SHORTER vector in the middle of the turn, so a vessel would visibly
    shorten as it swung and lengthen again as it arrived. s may leave
    [0, 1], which is what gives the overshoot.
    """
    dot = np.clip(np.einsum("ij,ij->i", a, b), -1.0, 1.0)
    th = np.arccos(dot)
    sn = np.sin(th)
    out = np.empty_like(a)
    near = sn < 1e-7             # parallel, or exactly doubled back
    if near.any():
        v = a[near] + s[near, None] * (b[near] - a[near])
        out[near] = v / np.maximum(
            np.linalg.norm(v, axis=1, keepdims=True), 1e-30)
    far = ~near
    if far.any():
        t, k, u = th[far], sn[far], s[far]
        out[far] = (np.sin((1.0 - u) * t)[:, None] * a[far]
                    + np.sin(u * t)[:, None] * b[far]) / k[:, None]
    return out


def _levels(par, n):
    """Node indices grouped by generation, roots first.

    Grouping by generation is what makes this cheap. Placing a node needs
    its parent placed first, so the whole tree cannot be done in one
    array operation, but every node in ONE generation can be; and a
    network is only a few dozen generations deep, so a frame costs a few
    dozen numpy calls rather than one per node.
    """
    kids = [[] for _ in range(n)]
    roots = []
    for w in range(n):
        if par[w] >= 0:
            kids[par[w]].append(w)
        else:
            roots.append(w)
    out, cur = [np.array(roots, dtype=int)], roots
    while cur:
        nxt = [c for w in cur for c in kids[w]]
        if not nxt:
            break
        out.append(np.array(nxt, dtype=int))
        cur = nxt
    return out


class CrowdField:
    """Where the grown network is, blurred, on a grid. Feature request 31.

    Crowding is a FIELD here and not a force between nodes, and the first
    reason is the one that decides it: a node's nearest neighbours are
    the other nodes on its OWN vessel, so a pairwise repulsion pushes
    every node off its own branch. In a field a straight vessel's own
    ridge is symmetric about it, so its contribution to the sideways
    gradient cancels and what is left is the pull of other structures
    nearby. The second reason is that it is one `gaussian_filter` per
    frame instead of a neighbour query per node.

    The OUTSIDE of the shape is filled in as well, at `wall`. Without
    that, the density near the outline is all on one side, so the
    gradient points OUT and the edge shoves branches through it:
    measured on the lung at crowd 2, 8.2% of the drawn picture was
    outside the shape and 14.9% at the worst frame. Filling the outside
    in turns the same mechanism round and the edge pushes inward exactly
    as another vessel would. At wall 4 that falls to 0.05%, for 1% of the
    movement.
    """

    def __init__(self, lo, hi, px=320, sigma_world=0.02, domain=None,
                 wall=0.0):
        self.lo = np.asarray(lo, float)[:2]
        span = np.asarray(hi, float)[:2] - self.lo
        self.scale = float(span.max()) / max(px, 16)
        self.shape = (int(np.ceil(span[1] / self.scale)) + 1,
                      int(np.ceil(span[0] / self.scale)) + 1)
        self.sigma = max(sigma_world / self.scale, 0.8)
        # Giving the wall its own, gentler blur was tried and does
        # nothing, which is worth writing down because it looks obvious:
        # calibrate() divides by the wall's OWN 95th-percentile gradient,
        # so softening the wall lowers that and raises its weight by the
        # same factor. The normalisation cancels it exactly. Measured,
        # the reversal figures moved by 0.2 of a percentage point.
        self.sigma_wall = self.sigma
        self.gx = np.zeros(self.shape)
        self.gy = np.zeros(self.shape)
        self.ref = 1.0
        self.wall = None
        self.wall_w = float(wall)
        # what one cell of network is worth, set by calibrate()
        self.wall_scale = 1.0
        if domain is not None and self.wall_w != 0:
            r, c = np.mgrid[0:self.shape[0], 0:self.shape[1]]
            q = np.stack([self.lo[0] + (c.ravel() + 0.5) * self.scale,
                          self.lo[1] + (r.ravel() + 0.5) * self.scale],
                         axis=1)
            try:
                self.wall = (~domain.contains(q)).reshape(
                    self.shape).astype(float)
            except Exception:
                # a domain that cannot answer for arbitrary points simply
                # gets no wall, rather than losing the whole effect
                self.wall = None

    def _rc(self, P):
        c = np.clip(((P[:, 0] - self.lo[0]) / self.scale).astype(int),
                    0, self.shape[1] - 1)
        r = np.clip(((P[:, 1] - self.lo[1]) / self.scale).astype(int),
                    0, self.shape[0] - 1)
        return r, c

    @staticmethod
    def _g95(G):
        """The 95th percentile gradient magnitude of a field."""
        gy, gx = np.gradient(G)
        m = np.hypot(gx, gy)
        return float(np.percentile(m[m > 0], 95)) if (m > 0).any() else 0.0

    def calibrate(self, P, w, fix_ref=False):
        """Fix the wall's weight, and optionally the reference, ONCE.

        The network deposits its FLOW per node per cell, so how crowded
        this grid looks depends on how many terminals there are. A wall
        weight in absolute units therefore means something different at
        every density: measured on the lung at the reference crowding, a
        wall of 4 left 0.04% of the drawn picture outside the shape at
        528 terminals and 5.4% at 4,487, and it took a wall near 600 to
        confine the denser one. Joe hit exactly that, having set the
        reference crowding and left the terminal count alone.

        The wall is therefore quoted against the network's own GRADIENT,
        not its density, because a gradient is what the push is made of:
        the weight is chosen so that `crowd_wall` of 1 makes the edge
        push about as hard as the network's own typical crowding does.
        That is a statement about this shape and this network, so it
        holds at any terminal count and on any outline.

        Density was tried first and is the wrong normaliser: it is not
        what the push reads, and it made the edge several times stronger
        than before at the density the look was tuned at.
        """
        G = np.zeros(self.shape)
        P = np.asarray(P, float)[:, :2]
        if len(P):
            r, c = self._rc(P)
            np.add.at(G, (r, c), w)
        from scipy.ndimage import gaussian_filter
        g_net = self._g95(gaussian_filter(G, self.sigma, mode="nearest"))
        if self.wall is not None:
            g_wall = self._g95(gaussian_filter(self.wall, self.sigma_wall,
                                               mode="nearest"))
            self.wall_scale = (g_net / g_wall) if g_wall > 0 else 1.0
        self.update(P, w, fix_ref=fix_ref)

    def update(self, P, w, fix_ref=False):
        """Rebuild from the live nodes P, each weighted by w (its flow).

        fix_ref keeps whatever reference is already set. With it, an
        empty early network gives a small gradient and so a small push,
        and the push GROWS as the region fills, which is the story: a
        branch is shoved by what arrives after it. Without it the
        reference is renormalised every frame, which divides that growth
        back out and leaves the push largest at the start.
        """
        from scipy.ndimage import gaussian_filter
        G = np.zeros(self.shape)
        if len(P):
            r, c = self._rc(np.asarray(P, float)[:, :2])
            np.add.at(G, (r, c), w)
        G = gaussian_filter(G, self.sigma, mode="nearest")
        if self.wall is not None:
            # blurred separately, at its own radius, then added: a
            # gaussian is linear, so this is the same field it would have
            # been with one blur, only with the edge softened on its own
            # scale
            G = G + self.wall_w * self.wall_scale * gaussian_filter(
                self.wall, self.sigma_wall, mode="nearest")
        self.gy, self.gx = np.gradient(G, self.scale)
        if not fix_ref:
            m = np.hypot(self.gx, self.gy)
            self.ref = max(float(np.percentile(m[m > 0], 95))
                           if (m > 0).any() else 1.0, 1e-30)

    def push(self, P):
        """A vector AWAY from crowding at each point, 0 to 1 long."""
        r, c = self._rc(np.asarray(P, float)[:, :2])
        v = np.stack([-self.gx[r, c], -self.gy[r, c]], axis=1)
        n = np.linalg.norm(v, axis=1, keepdims=True)
        return v / np.maximum(n, 1e-30) * np.minimum(n / self.ref, 1.0)


def deflect_frames(net, n_frames=120, ease=1.0, settle=0.16, stiff=1.0,
                   overshoot=1.7, bend=1.0,
                   crowd=0.0, crowd_reach=6.0, crowd_yield=0.25,
                   crowd_when="swell", crowd_release=0.45, crowd_wall=4.0,
                   domain=None, spacing=None):
    """Yield (A, B, F, idx) per frame, same contract as growth_frames.

    A vessel is born as a straight continuation of its parent and rotates
    into its solved angle as it matures. The rotation is HIERARCHICAL: a
    node is placed relative to where its parent is now, so a fork that
    swings carries its whole subtree with it and the tree never comes
    apart at a joint.

    Yields n_frames + tail_frames(n_frames, settle) frames. The first
    n_frames are on growth_frames' own clock, frame for frame, so the two
    can be compared side by side and any difference is the deflection and
    nothing else. The tail runs the clock on past the last birth, because
    the youngest tips are still mid-swing when the front arrives and
    without it the last frame would not be the network that was solved.

    bend       how far a vessel is deflected at birth, 0 to 1. This is
               the amount dial. At 0 it draws the old animation's
               geometry to within about 1e-16, which is float round-off
               and NOT bit-identical, because the old code writes a
               segment as Ppar + frac * (Pkid - Ppar) and this rebuilds
               it from a direction and a length. For an exactly identical
               animation call growth_frames, which is what render_growth
               does when the effect is off.
    settle     how long a vessel takes to swing into place, as a fraction
               of the whole growth. NOT an off switch: at 0 a vessel snaps
               to its solved angle the instant it lands, but it still
               EXTENDS along its birth direction, so the growing tip is
               straighter than the old animation's. Use bend for off.
    stiff      how sharply the deflection falls off as a vessel carries
               more flow. Higher is stiffer: only the finest twigs move.
    overshoot  how far past the final angle the swing carries before it
               comes back. 0 is a plain settle with no spring.

    crowd      feature request 31, and a DIFFERENT kind of motion from
               bend. Bend is each branch against its own parent and is
               uncorrelated between neighbours; crowding is a field, so
               neighbouring branches lean away from a busy region
               together, and correlated motion is what reads as pressure
               rather than as wobble. Measured at the halfway frame,
               direction agreement with a nearby vessel is 0.336 for
               bend and 0.895 for crowding. 0 is off and runs exactly
               the code that ran before request 31.
    crowd_reach  the blur radius, in terminal spacings. Small is local
               jostling; large is whole limbs leaning apart.
    crowd_yield  which vessels are shoved, by the same thick-pushes-thin
               rule as `stiff` but on its own dial: higher spares the
               big vessels, 0 moves every size alike.
    crowd_when "swell", the push follows the density really present and
               is released over the last of the run, or "fade", it is
               largest at the start and decays. Swell is the story a
               branch being shoved by later arrivals tells; fade makes
               the network start splayed and tighten, which is backwards.
    crowd_release  for swell, the fraction of the run over which the push
               is let go. It still reaches exactly 0 at the last frame.
    crowd_wall  how hard the OUTSIDE of the shape crowds. See CrowdField:
               without it the outline pushes branches out rather than in.
               Needs `domain`; with no domain there is no wall.
    domain, spacing  the shape, and the terminal spacing in world units,
               which is what crowd_reach is measured in. Both optional:
               without them the field falls back to the network's own
               bounding box and a spacing guessed from it, and there is
               no wall.

    The finished frame is net.pos EXACTLY, with crowding on or off,
    because the push reaches exactly 0 at the last frame. That is a shade
    better than growth_frames manages: its last frame is about 1e-18 away
    from the solved network, for the reason given under `bend`.
    """
    P = np.asarray(net.pos, float)
    par = np.asarray(net.parent)
    n = len(P)
    depth = net.depth()
    tmax = float(depth.max()) if n else 1.0

    # --- the flow that thickens a vessel. Taken from growth_frames
    # unchanged: a vessel's width is set by the tips already grown behind
    # it, which is the part of the old animation that was already right.
    kids = [[] for _ in range(n)]
    for w in range(n):
        if par[w] >= 0:
            kids[par[w]].append(w)
    src = np.asarray(net.flow, float).copy()
    for w in range(n):
        for c in kids[w]:
            src[w] -= net.flow[c]
    src = np.maximum(src, 0.0)
    givers = [i for i in range(n) if src[i] > 0 and par[i] >= 0]
    givers.sort(key=lambda i: depth[i])

    # --- geometry, once
    seg = np.array([i for i in range(n) if par[i] >= 0], dtype=int)
    pa = par[seg]
    d_par, d_kid = depth[pa], depth[seg]
    span = np.maximum(d_kid - d_par, 1e-12)

    off = np.zeros_like(P)                     # solved offset from parent
    off[seg] = P[seg] - P[pa]
    L = np.linalg.norm(off, axis=1)
    dhat = off / np.maximum(L, 1e-30)[:, None]

    # How willing a vessel is to be pushed about. A tip carries one unit
    # of flow and swings the whole way; the trunk carries all of it and
    # does not move at all. This is not a refinement: without it the main
    # bifurcation waves around, which is both wrong and ugly, and it is
    # the same thick-pushes-thin rule netgrow_weave.py already measures.
    fmax = float(np.max(net.flow)) if n else 1.0
    lf = np.log(np.maximum(net.flow, 1.0)) / max(np.log(max(fmax, 2.0)), 1e-9)
    give0 = np.clip(1.0 - lf, 0.0, 1.0)
    # Joe asked to be able to type past the ends of every slider and see
    # what happens, so the amounts are NOT clipped to their slider range
    # here. What IS guarded is the one thing that would produce a nan
    # rather than a picture: give0 reaches 0 at the trunk, and 0 to a
    # negative power is inf, which a negative stiffness or yield would
    # otherwise hand straight to _slerp.
    # ... and the guard is applied ONLY where it is needed. give0 is
    # exactly 0 at the trunk, so raising a floored copy of it to a
    # POSITIVE power would give 1e-6 where the old code gave 0: too small
    # to see and still not bit-identical, which is the promise that
    # matters. A negative exponent is the only case that needs the floor.
    give = (give0 if stiff >= 0 else np.maximum(give0, 1e-6)) ** stiff
    give = give * float(bend)
    # crowding yields by the same thick-pushes-thin rule, on its own dial
    cgive = (give0 if crowd_yield >= 0
             else np.maximum(give0, 1e-6)) ** crowd_yield * float(crowd)

    levels = _levels(par, n)
    settle_t = max(settle * tmax, 1e-12)
    tail = tail_frames(n_frames, settle)
    t_end = tmax + settle_t

    # --- the crowding field, built once. Everything below is behind
    # `field is not None`, so crowd 0 runs exactly the code that ran
    # before request 31 existed.
    field = None
    if crowd != 0 and n:
        flo = np.asarray(P[:, :2].min(axis=0), float)
        fhi = np.asarray(P[:, :2].max(axis=0), float)
        if domain is not None:
            try:
                flo, fhi = domain.bounds()
                flo, fhi = np.asarray(flo)[:2], np.asarray(fhi)[:2]
            except Exception:
                pass
        sp = spacing
        if not sp or sp <= 0:
            sp = float(np.max(fhi - flo)) / 40.0
        field = CrowdField(flo, fhi, sigma_world=abs(crowd_reach) * sp,
                           domain=domain, wall=crowd_wall)
        # Always calibrated from the FINISHED network: that is what sets
        # the wall's weight against the network's own density, and for
        # swell it is also the one reference the push is measured
        # against, so it is how crowded this network ever gets.
        field.calibrate(P, np.maximum(net.flow, 1.0),
                        fix_ref=(crowd_when == "swell"))

    flow = np.zeros(n)
    ti = 0
    for k in range(n_frames + tail):
        if k < n_frames:
            u = (k + 1) / n_frames
            t = (u ** ease) * tmax
        else:
            t = tmax + settle_t * (k - n_frames + 1) / tail
        while ti < len(givers) and depth[givers[ti]] <= t:
            g = givers[ti]
            ti += 1
            add = src[g]
            v = g
            while v >= 0:
                flow[v] += add
                v = par[v]

        # How much crowding is still in force. GLOBAL, not per node,
        # because the story is that LATER arrivals shove aside what is
        # already there, so a mature vessel must still be able to move.
        # It reaches exactly 0 on the last frame, which is what keeps the
        # finished animation the network that was solved.
        if field is None:
            decay = 0.0
        elif crowd_when == "swell":
            u_s = t / t_end
            decay = min(1.0, max(0.0, (1.0 - u_s) / max(crowd_release, 1e-9)))
        else:
            decay = max(0.0, 1.0 - t / t_end)
        if field is not None and decay > 0:
            # From the SOLVED positions of what has arrived, not from the
            # last frame's displaced ones. Reading the previous frame back
            # in makes this a feedback loop with no damping: a push moves
            # the nodes, the moved nodes move the field, and the field
            # pushes back. Measured on the lung, that oscillated at any
            # strong setting, worst 98.7% of moving nodes reversing
            # direction every single frame, which is the shaking Joe
            # reported. Built from P the field is a function of TIME
            # alone, so nothing can ring; and it is a good approximation
            # of the same thing, because the displacements are a fraction
            # of the blur radius the field is measured over.
            liveN = np.where(depth <= t)[0]
            field.update(P[liveN], np.maximum(flow[liveN], 1.0),
                         fix_ref=(crowd_when == "swell"))

        # --- place the tree, one generation at a time
        Q = P.copy()
        D = dhat.copy()
        for gi in range(1, len(levels)):
            W = levels[gi]
            Pa = par[W]
            if gi == 1:
                # a root has no incoming direction to carry on, so its
                # own children are never deflected
                u_in = dhat[W]
            else:
                v = Q[Pa] - Q[par[Pa]]
                u_in = v / np.maximum(
                    np.linalg.norm(v, axis=1, keepdims=True), 1e-30)

            m = np.clip((t - depth[W]) / settle_t, 0.0, 1.0)
            grown = m >= 1.0
            # birth direction: part way from its solved angle toward
            # simply carrying straight on, by how much this vessel gives
            start = _slerp(dhat[W], u_in, give[W])
            D0 = _slerp(start, dhat[W], _ease_back(m, overshoot))
            if field is not None and decay > 0:
                # sample the field where this node would have gone, then
                # turn it. One iteration is enough: the field is blurred
                # over several terminal spacings and the move is a
                # fraction of one segment.
                Q0 = Q[Pa] + L[W][:, None] * D0
                pv = field.push(Q0)
                # only the part ACROSS the vessel. A push along it would
                # stretch or shorten the branch instead of bending it,
                # and a vessel that changes length is not being crowded.
                perp = pv - np.einsum("ij,ij->i", pv, D0)[:, None] * D0
                mag = np.linalg.norm(perp, axis=1)
                ok = mag > 1e-12
                if ok.any():
                    b = perp[ok] / mag[ok, None]
                    # perp is at right angles to D0, so a full _slerp
                    # would be a quarter turn: scale the fraction by that
                    frac_t = np.clip(cgive[W][ok] * decay * mag[ok]
                                     / (np.pi / 2), 0.0, 0.9)
                    D0[ok] = _slerp(D0[ok], b, frac_t)
            D[W] = D0
            Q[W] = Q[Pa] + L[W][:, None] * D[W]
            if grown.any() and decay <= 0:
                # A settled node takes its solved position itself, not its
                # parent's plus an offset that only rounds to it. A node
                # cannot settle before its parent does, so this is always
                # a node whose whole line of ancestors has settled too,
                # and it is what makes the finished animation the network
                # that was solved rather than 1e-17 away from it.
                #
                # It waits for `decay <= 0` because crowding can still be
                # moving a node that has finished SWINGING, and snapping
                # it home while a push is still on it would be a visible
                # pop. With crowding off, decay is 0 on every frame, so
                # this is exactly the condition that was here before.
                g = W[grown]
                D[g] = dhat[g]
                Q[g] = P[g]

        live = d_par <= t
        frac = np.clip((t - d_par) / span, 0.0, 1.0)[live, None]
        A = Q[pa][live]
        B = A + frac * (L[seg][live][:, None] * D[seg][live])
        full = (frac[:, 0] >= 1.0)
        if full.any():
            # a fully extended vessel takes its settled endpoint straight,
            # not a length times a unit vector that rounds to the same place
            B[full] = Q[seg][live][full]
        yield A, B, np.maximum(flow[seg][live], 1.0), seg[live]


def frame_rgb(fig, px):
    """A small RGB picture of what `fig` is holding right now.

    This is what a live preview is made of, and how it is made decides
    what watching an export costs. It drops the figure's dpi, draws once
    more and puts the dpi back. The artists are built already by then,
    so the second draw pays for rasterising alone, and rasterising 480
    px is cheap.

    The obvious alternative, for the GIF path, is to SHRINK the
    full-resolution buffer it has already drawn, and that was the first
    version of this: no second render at all, so surely free. Measured,
    it is the more expensive one. A 1600 x 2071 buffer is 3.3 million
    pixels and resampling it costs 41 ms with Lanczos, 30 ms with a box
    filter, against 12 ms to draw the figure again at 480 px. There is no
    reason to keep two ways of doing it when the simpler one is also the
    quicker.

    What watching costs depends on WHICH animation, because a small
    canvas only saves pixels. A growth frame is one LineCollection and
    mostly pixels, so the second draw is about 2 percent of the 237 ms
    it takes to write that frame at 1600 px. A solver frame is hundreds
    of thousands of separate paths and mostly per-path work, which a
    smaller canvas does not avoid: 290 ms on top of 1.74 s, about a
    sixth. That is why watching is a tick box and not always on.
    """
    was = fig.get_dpi()
    try:
        fig.set_dpi(max(float(px), 40.0) / float(fig.get_size_inches()[0]))
        fig.canvas.draw()
        return np.asarray(fig.canvas.buffer_rgba())[..., :3].copy()
    finally:
        fig.set_dpi(was)


def render_growth(net, domain, view_box, dest, kind="png_seq", n_frames=120,
                  width_px=1600, trunk_pt=7.0, tip_pt=0.16, outline=True,
                  fps=24, hold=12, ease=1.0, color="black",
                  color_by=None, cmap="inferno",
                  bend=0.0, settle=0.16, stiff=1.0, overshoot=1.7,
                  crowd=0.0, crowd_reach=6.0, crowd_yield=0.25,
                  crowd_when="swell", crowd_release=0.45, crowd_wall=4.0,
                  spacing=None,
                  preview=None, preview_px=0,
                  progress=None, cancel=None):
    """Write the animation. kind is 'png_seq', 'gif' or 'preview'.

    png_seq: dest is a folder; frames land in it as frame_0001.png onwards.
    gif:     dest is a .gif file, written a frame at a time so a long
             sequence does not have to fit in memory.
    preview: nothing is written at all. `dest` is ignored, the figure is
             built at `preview_px` instead of `width_px`, and every frame
             goes to `preview` as a small RGB array. That is the cheap
             half of feature request 38: at 480 px a frame costs about a
             quarter of what writing it at 1600 px costs, so a preview
             comes back about four times faster than the export it
             stands for.

    preview: a callable taking (frame number, total, RGB array), or None.
             Given one alongside png_seq or gif, the export is written
             exactly as before AND each frame is handed over small, so
             the animation can be watched while it is made. Measured,
             that costs about 2 percent of a growth export; the
             solver animation's larger bill is in frame_rgb.
    preview_px: how wide those small frames are.

    bend above 0 turns on feature request 30, branches born straight and
    bent into place, and crowd above 0 turns on feature request 31,
    branches shoved aside by what grows up around them; see
    deflect_frames for both. With BOTH at 0, which is the default, this
    calls the ORIGINAL generator rather than the new one at a setting
    that merely rounds to the same place, so an animation made before
    either of them existed comes back frame for frame. That also means
    the frame count changes when either is on: deflect_frames adds a
    settling tail.
    """
    lo, hi = view_box
    aspect = float((hi[1] - lo[1]) / (hi[0] - lo[0]))
    base_in = 8.0
    # In preview mode the figure IS the small picture, so there is one
    # draw per frame and no file. Everything else about the frame, the
    # generator, the clock and the settling tail, is the export's own.
    watching = kind == "preview"
    if watching:
        width_px = max(int(preview_px or width_px), 120)
    dpi = width_px / base_in
    live = preview is not None and (watching or preview_px > 0)
    murray = net.murray
    r_max = float(net.flow.max()) ** (1.0 / murray)

    # colour setup. Thickness shades by the flow a vessel carries AT THAT
    # MOMENT, scaled against the finished network, so a young thin branch
    # reads as thin and darkens as it fills. Depth is fixed per segment.
    cm = colormaps[cmap] if color_by else None
    lf_max = float(np.log(max(net.flow.max(), 2.0)))
    node_depth = net.depth()

    if bend != 0 or crowd != 0:
        gen = deflect_frames(net, n_frames, ease, settle, stiff, overshoot,
                             bend, crowd=crowd, crowd_reach=crowd_reach,
                             crowd_yield=crowd_yield, crowd_when=crowd_when,
                             crowd_release=crowd_release,
                             crowd_wall=crowd_wall, domain=domain,
                             spacing=spacing)
        n_grow = n_frames + tail_frames(n_frames, settle)
    else:
        gen = growth_frames(net, n_frames, ease)
        n_grow = n_frames

    gif_frames, gif_durs = [], []
    if kind == "png_seq":
        os.makedirs(dest, exist_ok=True)

    fig = Figure(figsize=(base_in, base_in * aspect), dpi=dpi)
    FigureCanvasAgg(fig)        # needed for buffer_rgba() when writing GIF
    ax = fig.add_axes([0, 0, 1, 1])
    # A preview holds no frames of its own at the end: the player repeats
    # the last one for as long as the hold asks, which is what a GIF
    # viewer does anyway and what keeps a long preview out of memory.
    total = n_grow + (0 if watching else hold)
    last = None
    written = 0
    try:
        for i, (A, B, F, _idx) in enumerate(gen):
            if cancel is not None and cancel():
                break
            ax.clear()
            if len(A):
                r = F ** (1.0 / murray)
                lw = tip_pt + (trunk_pt - tip_pt) * (r - 1.0) / max(
                    r_max - 1.0, 1e-9)
                o = np.argsort(lw)
                if color_by == "thickness":
                    v = np.log(np.maximum(F, 1.0)) / max(lf_max, 1e-9)
                    cols = cm(np.clip(v, 0.0, 1.0))[o]
                elif color_by == "depth":
                    d = node_depth[_idx]
                    v = d / max(float(node_depth.max()), 1e-9)
                    cols = cm(np.clip(v, 0.0, 1.0))[o]
                else:
                    cols = color
                ax.add_collection(LineCollection(
                    np.stack([A, B], axis=1)[o], linewidths=lw[o],
                    colors=cols, capstyle="round", joinstyle="round"))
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
                # palette form is one byte per pixel instead of three, which
                # keeps a long sequence in memory without trouble
                gif_frames.append(Image.fromarray(buf).convert(
                    "P", palette=Image.Palette.ADAPTIVE, colors=128))
                gif_durs.append(int(round(1000.0 / max(fps, 1))))
                # AFTER the frame is taken, and that is not a detail:
                # `buf` is a VIEW of the canvas and frame_rgb draws the
                # figure again, so reading it afterwards would be reading
                # whatever that second draw left behind.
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

        # Hold on the finished network before it loops. A PNG sequence needs
        # real duplicate frames for an editor; a GIF just gets a longer last
        # frame, which viewers honour and which keeps the file small. A
        # preview gets neither: the player holds its own last frame, so
        # nothing is drawn or kept twice.
        if watching:
            pass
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
                fig.savefig(os.path.join(dest,
                                         f"frame_{(last or 0) + h + 1:04d}.png"),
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
