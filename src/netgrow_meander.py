"""Make a finished network WANDER, the way a capillary or a marsh creek
does instead of running in straight lines between its junctions.

NOTHING HERE TOUCHES EITHER ENGINE. It takes a solved `netgrow.Network`
and returns a new one, so with the control off exactly the code that ran
before this file existed still runs.

WHY NOT AN ITERATIVE RE-SOLVE. Joe's first proposal was to price the
outside of every bend cheap, solve again, and repeat. Measured, the rule
itself works: on a single channel it grows proper downstream-leaning
meanders. On a NETWORK it fights the solver, because Dijkstra rewires the
tree between iterations, so the bends the cost field was built for need
not exist next pass, and a meander is by definition the longer route that
shortest paths exist to avoid. Freezing the topology and moving only the
geometry gets the same look without the argument, and it is the one class
of post-hoc change this project has found to survive: geometry relaxation
that respects vessel size.

THE MECHANISM IS NOT THE RIVER ONE. A river meanders by eroding its outer
bank, which needs a floodplain, a downhill direction and an erodible bed.
A capillary is tortuous because angiogenesis lays down MORE VESSEL than
the straight-line gap needs and the surplus has to buckle into crowded
tissue; tumour vessels are the extreme case. That mechanism is the one
implemented here, because it is the right one for vessels, it works
identically in three dimensions where "meandering across a floodplain"
means nothing, and its control is a number that is actually measured in
real vessels: SINUOSITY, the vessel's length divided by the straight-line
distance between its ends.

WHAT MAKES IT LOOK SELF-SIMILAR, which is the thing that was wrong with
the first prototypes. A meander has a natural wavelength, and in rivers it
is about eleven channel WIDTHS whatever the size of the river, from a
creek to the Mississippi. The prototypes tied the wavelength to the
lattice's node spacing instead, so every vessel wandered at the same
physical scale and the result read as uniform crinkle rather than as a
hierarchy. Here both the wavelength and the amplitude are proportional to
the vessel's own radius, so blowing a twig up to the size of a trunk gives
you the same picture. Measured, vessel length goes as R^L_EXP in these
networks, so wiggles per vessel is nearly constant and the look is
genuinely fractal rather than merely scaled.

SUBDIVIDING REVEALS OLD SINS, it does not commit new ones. A network that
`outside_count` calls clean can report a segment outside the moment it is
subdivided, and nothing has moved: that test samples each edge at five
points, and cutting the edge into four tests twenty. Measured on Joe's
lung in the app, the solver's own artery-and-vein network reported 0 and
the subdivided-but-unbent one reported 1, with the meander adding none.
Before blaming a new stage for something outside the shape, subdivide the
OLD geometry and count again.

SUBTREES RIDE ALONG. When a vessel moves sideways everything hanging off
it moves too. Not doing that is exactly the rejected `branch_spread`,
which slid attachment points along a trunk while leaving branch geometry
pinned and gave Joe's "ugly zigzags". Here a strand inherits the whole
displacement of the node it attaches to and adds its own wander on top, so
a branch never slides along its parent and never doubles back.
"""
from dataclasses import dataclass, field
import numpy as np

from netgrow import Network


# ----------------------------------------------------------------------
# structure
# ----------------------------------------------------------------------
def kids_of(parent):
    k = [[] for _ in range(len(parent))]
    for i, p in enumerate(parent):
        if p >= 0:
            k[p].append(i)
    return k


def strands(parent, flow, minlen=3):
    """Runs of vessel that continue through each junction into the
    THICKEST child, which is the same decomposition `netgrow_mesh` builds
    tubes from and `straighten_mains` calls a vessel's own course.

    The run beginning at the ROOT is a strand too. A first version required
    a start node not to be its parent's thickest child, which the root's
    own child always is, so the top of the trunk was silently never
    touched. It cost an afternoon; the trunk simply did not move.
    """
    kids = kids_of(parent)
    main = {i: max(k, key=lambda j: flow[j]) for i, k in enumerate(kids) if k}
    starts = [s for s in range(len(parent))
              if parent[s] >= 0 and main.get(parent[s]) != s]
    starts += [main[r] for r in range(len(parent))
               if parent[r] < 0 and r in main]
    out = []
    for s in starts:
        run, cur = [parent[s], s], s
        while cur in main:
            cur = main[cur]
            run.append(cur)
        if len(run) >= minlen:
            out.append(np.array(run, dtype=int))
    return out


def subdivide(pos, parent, flow, k):
    """Cut every edge into k, so a short twig has vertices to bend with.

    `k` may be one number for the whole network, or an array giving the
    count for the edge that ENDS at each node, which is what lets a short
    vessel be cut harder than a long one.

    New nodes inherit the CHILD's flow, so the radius law, the branch
    order and every downstream measurement are untouched. Returns the
    arrays plus a boolean marking which nodes are the solver's own, which
    the caller needs because those are the only ones anything else in the
    project knows about.
    """
    kk = (np.full(len(pos), int(k)) if np.isscalar(k)
          else np.asarray(k, dtype=int))
    if kk.max() <= 1:
        return (np.asarray(pos, float), np.asarray(parent, int),
                np.asarray(flow, float), np.ones(len(pos), bool))
    P = [np.asarray(pos[i], float) for i in range(len(pos))]
    PA = list(np.asarray(parent, int))
    FL = list(np.asarray(flow, float))
    orig = [True] * len(pos)
    for i in range(len(pos)):
        p = parent[i]
        if p < 0:
            continue
        a, b, prev = pos[p], pos[i], p
        for t in range(1, int(kk[i])):
            P.append(a + (b - a) * (t / int(kk[i])))
            PA.append(prev)
            FL.append(flow[i])
            orig.append(False)
            prev = len(P) - 1
        PA[i] = prev
    return (np.array(P), np.array(PA, dtype=int), np.array(FL),
            np.array(orig, dtype=bool))


# ----------------------------------------------------------------------
# frames
# ----------------------------------------------------------------------
def _frames(X):
    """Rotation-minimising normals along a polyline, in 2 or 3 dimensions.

    In the plane there is only one normal and it is the perpendicular. In
    space there are two, and they must be PARALLEL TRANSPORTED or the
    wander twists: a fixed up-vector makes the offset spin round the
    vessel on every bend, which is the same fault `netgrow_mesh` met when
    it framed its tubes and the same cure.
    """
    n, dim = X.shape
    T = np.zeros_like(X)
    T[:-1] = np.diff(X, axis=0)
    T[-1] = T[-2] if n > 1 else 1.0
    L = np.maximum(np.linalg.norm(T, axis=1), 1e-12)
    T = T / L[:, None]
    if dim == 2:
        return np.stack([-T[:, 1], T[:, 0]], axis=1)[:, None, :]
    N = np.zeros_like(X)
    seed = np.array([0.0, 0.0, 1.0])
    if abs(np.dot(seed, T[0])) > 0.9:
        seed = np.array([1.0, 0.0, 0.0])
    v = seed - np.dot(seed, T[0]) * T[0]
    N[0] = v / max(np.linalg.norm(v), 1e-12)
    for i in range(1, n):
        v = N[i - 1] - np.dot(N[i - 1], T[i]) * T[i]
        m = np.linalg.norm(v)
        N[i] = v / m if m > 1e-12 else N[i - 1]
    B = np.cross(T, N)
    return np.stack([N, B], axis=1)


def _fbm(s, periods, octaves, rough, rng, dim_out):
    """A band-limited fractal wander along a vessel's own arc length.

    `periods` is how many meander bends the vessel gets over its WHOLE
    length, which is what makes this self-similar: a twig and a trunk each
    get the same number, so blowing the twig up to trunk size reproduces
    the trunk's picture. Tying the wavelength to the lattice spacing
    instead, which the prototypes did, gives every vessel the same
    physical wavelength and reads as uniform crinkle.
    """
    t = s / max(s[-1], 1e-12)
    out = np.zeros((len(s), dim_out))
    amp, freq, norm = 1.0, float(periods), 0.0
    for _ in range(int(max(octaves, 1))):
        for d in range(dim_out):
            out[:, d] += amp * np.sin(2 * np.pi * freq * t
                                      + rng.uniform(0, 2 * np.pi))
        norm += amp
        amp *= rough
        freq *= 2.0
    return out / max(norm, 1e-12)


# ----------------------------------------------------------------------
# controls
# ----------------------------------------------------------------------
# A strand of five nodes cannot be made as sinuous as one of two hundred,
# so the search for its gain would otherwise inflate without limit: 18 of
# 187 strands ran to 12,089 before this cap, all of them 5 and 9 nodes
# long, reaching 1.09 where 1.30 was asked. Capping leaves them at the
# most they can do, which is the honest answer, and keeps the number
# printable.
_GAIN_MAX = 4.0


@dataclass
class MeanderParams:
    # THE control. Sinuosity is vessel length over the straight-line
    # distance between its ends, which is what gets measured in real
    # vessels: about 1.1 in quiet tissue, 1.2 to 1.5 in a healing wound,
    # and higher still in tumour vasculature. 1.0 is off and returns the
    # network untouched.
    amount: float = 1.0

    # WHAT SETS THE SCALE OF THE WIGGLE. Two answers, and they are not
    # the same picture.
    #
    # "length": the vessel gets `wiggles` bends over its own length,
    # whatever its size. This is what made the 1.12 / 2.0 lung picture
    # Joe liked, so it is kept and it is still the default.
    #
    # "radius": the WAVELENGTH is proportional to the vessel's radius, so
    # a thick vessel gets a few long slow bends and a twig gets many
    # short tight ones. This is what Joe asked for and what "length"
    # cannot deliver in a capillary bed: measured there, the correlation
    # between a vessel's length and its radius is -0.06, so scaling by
    # length scales by nothing at all and every vessel came out wiggling
    # at the same size.
    #
    # Sinuosity stays uniform either way, because the gain is solved per
    # vessel. What changes is whether the wiggle's SIZE follows the
    # vessel's size.
    scale_by: str = "length"          # "length" or "radius"

    # "length" mode: bends per vessel.
    wiggles: float = 2.5

    # "radius" mode: the wavelength of the trunk's own meander, as a
    # fraction of the whole shape. Every thinner vessel gets a
    # proportionally shorter one.
    wavelength: float = 0.35

    # Fractal detail: further bends at half the amplitude and twice the
    # frequency, which is the "meanders on meanders" real channels have.
    octaves: int = 3
    roughness: float = 0.5

    # Edges cut into this many before bending, so a short twig has the
    # vertices to bend WITH. Measured, twig strands average 5.8 nodes,
    # which cannot express a bend at all. The solver's own nodes are kept
    # and marked, they simply stop being the only ones.
    subdiv: int = 4

    # Every vessel is cut until it has at least this many nodes, so a
    # twig can draw a curve instead of a sawtooth. Measured, twig strands
    # average 5.8 nodes as solved, which cannot express a bend at all.
    min_nodes: int = 26
    subdiv_max: int = 12

    # How far into a vessel the wander takes hold, as a fraction of its
    # length. A vessel leaves its junction straight and picks up its
    # wander after, which is both what real ones do and what keeps a
    # branch exactly on its parent.
    taper: float = 0.15

    # Keep vessels off each other. 0 is off, AND OFF IS THE MEASURED
    # ANSWER IN THE PLANE. Kept, defaults 0, in the house pattern of
    # `repel_trunk` and `cap_align`: built, measured, not earning its
    # place, left in because the measurement may not hold in space.
    #
    # Measured on a 582-join artery and vein at amount 1.25, artery
    # against vein crossings: 47 as solved, 79 meandered, and 79 at
    # clearance 1.0 and 80 at 3.0. It does not help, and it took nodes
    # outside the shape, 0 then 1 then 2. The reason is that a CROSSING
    # IS BETWEEN SEGMENTS AND THIS PUSHES NODES: two segments cross
    # happily with all four of their endpoints well apart, so no amount
    # of node separation addresses it. The same shape of mistake as
    # pricing travel to keep a network out of somewhere it must arrive.
    #
    # THE UNIT IS THE NETWORK'S OWN SEGMENT LENGTH, not a radius and not a
    # domain width, and getting that wrong did not merely misbehave: the
    # first version multiplied a radius NORMALISED to 1.0, so in a shape
    # two units across it asked the KD-tree for every pair within 4.0,
    # which is a billion pairs on a meandered capillary bed and never
    # returned. A separation is a statement about the GAPS between
    # vessels, and the gaps here are a segment long, so that is the unit.
    # Third time this project has been caught by the same question: ask
    # what scale a control acts at before choosing its unit.
    clearance: float = 0.0

    # The most a vessel may be displaced, as a fraction of its own
    # length. Only bites on vessels too short to reach `amount`, which
    # would otherwise be flung across the picture by a gain that ran to
    # its cap.
    swing_cap: float = 0.6

    seed: int = 11


# ----------------------------------------------------------------------
# the pass
# ----------------------------------------------------------------------
def _sinuosity(P, runs):
    v = []
    for r in runs:
        X = P[r]
        arc = np.linalg.norm(np.diff(X, axis=0), axis=1).sum()
        ch = np.linalg.norm(X[-1] - X[0])
        if ch > 1e-12:
            v.append(arc / ch)
    return np.array(v) if v else np.array([1.0])


def _strand_sin(X):
    arc = np.linalg.norm(np.diff(X, axis=0), axis=1).sum()
    ch = np.linalg.norm(X[-1] - X[0])
    return arc / ch if ch > 1e-12 else 1.0


def _offsets(P, runs, mp, R=None, world=1.0):
    """Unit-amplitude lateral wander per strand, in world vectors.

    The amplitude is proportional to the STRAND'S OWN LENGTH, which is the
    whole of why this comes out self-similar. Write the curve as
    (s, k*L*f(s/L)) and factor out L: the shape depends on k alone, so one
    number gives every vessel in the network the same sinuosity whatever
    its size, and the picture at a twig is the picture at the trunk.
    """
    D = np.zeros_like(P)
    dim = P.shape[1]
    for j, r in enumerate(runs):
        X = P[r]
        seg = np.linalg.norm(np.diff(X, axis=0), axis=1)
        s = np.r_[0.0, np.cumsum(seg)]
        L = s[-1]
        if L <= 1e-12 or len(r) < 3:
            continue
        rng = np.random.default_rng(mp.seed * 1000003 + j)
        room = len(r) / 4.0
        if mp.scale_by == "radius" and R is not None:
            lam = max(mp.wavelength * float(R[r].mean()) * world, 1e-9)
            # CLAMP THE FUNDAMENTAL, not merely the octaves. A thin vessel
            # asks for a short wavelength, so `periods` can exceed what its
            # own vertices can represent, and an aliased sine puts wildly
            # different offsets on neighbouring nodes. Measured, that
            # stretched two single edges to 26 times their length, 0.234
            # against a median edge of 0.0056, and they drew as long
            # straight lines cutting across everything else. Joe spotted
            # them in the picture before any check here did.
            periods = float(np.clip(L / lam, 0.5, max(room, 0.5)))
            # AND THE AMPLITUDE MAY NOT EXCEED THE VESSEL'S OWN LENGTH.
            # A short thin vessel asks for a wavelength LONGER than
            # itself, so it sees a fraction of one bend, which is nearly a
            # straight ramp, and the gain solve then runs to its cap
            # trying to make a straight ramp sinuous. Measured on a strand
            # of 5 nodes and length 0.0359 whose radius asked for 0.147,
            # 4.1x its own length: gain hit the cap of 4, amplitude came
            # out 0.59, and the far end was flung 0.39 across the picture
            # as one long straight line through everything else. Third
            # time this project has met the same fact, so state it plainly:
            # A VESSEL CANNOT CARRY A WIGGLE LONGER THAN ITSELF.
            base = min(lam, L)
        else:                     # sinuosity is uniform and size follows R
            periods = mp.wiggles
            base = L
        # BAND-LIMIT to what this vessel has vertices for. Asking three
        # octaves of a strand of thirteen nodes aliases: the top octave
        # runs at ten periods and needs twenty samples, so a short vessel
        # silently rendered a different, flatter shape than a long one and
        # came out at 1.24 sinuosity where the mains hit 1.58. Measured,
        # 73% of strands were under-sampled at the default.
        oct_ok = 1
        while (oct_ok < mp.octaves
               and periods * 2 ** oct_ok <= room):
            oct_ok += 1
        f = _fbm(s, periods, oct_ok, mp.roughness, rng, dim - 1)
        N = _frames(X)                       # (n, dim-1, dim)
        w = np.clip(s / max(mp.taper * L, 1e-12), 0.0, 1.0)
        w = w * w * (3 - 2 * w)              # smooth in from the junction
        off = np.einsum('nk,nkd->nd', f, N) * (w * base)[:, None]
        off = off - off[0]                   # the base does not move
        D[r] += off
    return D


def _carry(D, parent, runs, n):
    """Every strand inherits the whole displacement of the node it hangs
    from, ONCE, then adds its own wander on top. That is what makes a
    subtree ride along instead of being left behind, which is the
    difference between this and the rejected `branch_spread`: there the
    attachment slid along the parent while the branch stayed put, and the
    branches doubled back.

    Note it inherits from the strand's BASE, not from each node's parent.
    Adding the parent's displacement at every node instead compounds it
    along the strand and blows the far end of the trunk across the shape.
    """
    sbase = np.full(n, -1, dtype=int)
    for r in runs:
        sbase[r[1:]] = r[0]
    kids = kids_of(parent)
    order, stack = [], [i for i in range(n) if parent[i] < 0]
    while stack:
        i = stack.pop()
        order.append(i)
        stack.extend(kids[i])
    T = np.zeros_like(D)
    for i in order:
        b = sbase[i]
        T[i] = D[i] + (T[b] if b >= 0 else 0.0)
    return T


def _pull_inside(P, parent, domain, safe, tries=12):
    """Step any vessel that now crosses the wall back toward where it was.

    Sampling the SEGMENT and not just the node is the point. This project
    has been caught by that six separate times, and the note in netgrow.py
    is blunt about it: a point being inside the shape says nothing about
    the vessel that reaches it. `safe` is the pre-meander geometry, whose
    every edge the solver had already tested, so halving toward it is
    always a way out.
    """
    if domain is None:
        return P
    P = P.copy()
    w = np.array([i for i in range(len(P)) if parent[i] >= 0], dtype=int)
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
        P[touch] = 0.5 * (P[touch] + safe[touch])
    # Halving alone does not finish. Measured, 24 tips were still out by
    # up to 3.7e-5, which is exactly a displacement of 0.15 halved twelve
    # times: the loop was converging and simply ran out. Anything still
    # outside goes all the way back to where the solver had it, which is
    # known good, so the guarantee is absolute rather than asymptotic.
    if len(w):
        still = np.zeros(len(P), dtype=bool)
        bad = np.zeros(len(w), dtype=bool)
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):
            bad |= ~domain.contains(P[pw] + t * (P[w] - P[pw]))
        still[w[bad]] = True
        still[pw[bad]] = True
        P[still] = safe[still]
    return P


def _relieve(P, parent, radius, clearance, ds, passes=4):
    """Push apart vessels that the wander has driven into each other.

    Only nodes far apart IN THE TREE count as a collision: a node is
    always close to its own neighbours, and to the other side of its own
    bend, and neither is an overlap.
    """
    from scipy.spatial import cKDTree
    if clearance <= 0:
        return P
    P = P.copy()
    n = len(P)
    depth = np.zeros(n, dtype=int)
    kids = kids_of(parent)
    stack = [(i, 0) for i in range(n) if parent[i] < 0]
    while stack:
        i, d = stack.pop()
        depth[i] = d
        stack.extend((k, d + 1) for k in kids[i])
    for _ in range(int(passes)):
        rad = clearance * ds * radius
        tree = cKDTree(P)
        pairs = tree.query_pairs(float(rad.max() * 2), output_type='ndarray')
        if not len(pairs):
            break
        a, b = pairs[:, 0], pairs[:, 1]
        near = (parent[a] == b) | (parent[b] == a) | \
               (np.abs(depth[a] - depth[b]) < 6)
        a, b = a[~near], b[~near]
        if not len(a):
            break
        d = P[b] - P[a]
        L = np.maximum(np.linalg.norm(d, axis=1), 1e-12)
        want = rad[a] + rad[b]
        hit = L < want
        a, b, d, L, want = a[hit], b[hit], d[hit], L[hit], want[hit]
        if not len(a):
            break
        push = (0.5 * (want - L) / L)[:, None] * d
        np.add.at(P, a, -push)
        np.add.at(P, b, push)
    return P


def meander(net, mp=None):
    """Return a NEW Network whose vessels wander. The original is not
    touched, and `amount <= 1` returns it unchanged."""
    mp = mp or MeanderParams()
    if mp.amount <= 1.0 or net.empty:
        return net
    # SUBDIVIDE SHORT VESSELS HARDER. A uniform cut leaves a five-node
    # twig with twenty nodes, and asking it for 2.5 bends then draws a
    # sawtooth rather than a curve: it is the same shortage of vertices
    # that made the first prototypes coil. Every vessel is brought up to
    # `min_nodes` so the curve is resolved wherever it is drawn, and the
    # long vessels, which are already fine, are not paid for twice.
    pre = strands(net.parent, net.flow)
    need = np.full(len(net.pos), int(mp.subdiv))
    for r in pre:
        want = int(np.ceil(mp.min_nodes / max(len(r) - 1, 1)))
        need[r[1:]] = max(int(mp.subdiv), min(want, int(mp.subdiv_max)))
    P, PA, FL, orig = subdivide(net.pos, net.parent, net.flow, need)
    runs = strands(PA, FL)
    if not runs:
        return net
    Rn = np.maximum(FL, 1.0) ** (1.0 / net.murray)
    Rn = Rn / Rn.max()
    lo_b, hi_b = net.domain.bounds() if net.domain is not None else (
        P.min(0), P.max(0))
    world = float(np.linalg.norm(np.asarray(hi_b) - np.asarray(lo_b)))
    D = _offsets(P, runs, mp, Rn, world)

    # Solve the amplitude PER STRAND, not once for the whole network.
    # One global gain gives each vessel the same SHAPE but not the same
    # sinuosity, because a short strand carries fewer octaves and so less
    # arc length: measured, twigs came out at 1.24 while the mains hit
    # 1.58 from the identical setting. Joe's requirement is that a twig
    # blown up to trunk size looks like the trunk, and that is a statement
    # about sinuosity, which is scale free. So each vessel gets its own
    # gain and they all land on the number asked for.
    gains = np.zeros(len(runs))
    for j, r in enumerate(runs):
        X, Xd = P[r], D[r]
        if not np.any(Xd):
            continue
        lo, hi = 0.0, 1.0
        for _ in range(40):
            if _strand_sin(X + hi * Xd) >= mp.amount or hi > _GAIN_MAX:
                break
            hi *= 1.6
        for _ in range(30):
            mid = 0.5 * (lo + hi)
            if _strand_sin(X + mid * Xd) < mp.amount:
                lo = mid
            else:
                hi = mid
        gains[j] = 0.5 * (lo + hi)
        step = Xd * gains[j]
        # A HARD LIMIT ON HOW FAR A VESSEL MAY BE THROWN, as a fraction of
        # its own length. The gain search runs to its cap on any vessel too
        # short to reach the sinuosity asked for, and a gain of 4 bends it
        # into a loop four times its own length: that is what drew as long
        # straight lines crossing everything. Reaching the target matters
        # less than not wrecking the picture, so the geometry wins.
        vlen = float(np.linalg.norm(np.diff(X, axis=0), axis=1).sum())
        big = float(np.abs(step).max())
        if big > mp.swing_cap * vlen and big > 0:
            step *= (mp.swing_cap * vlen) / big
        D[r] = step

    # FIT IT INTO THE SHAPE BY SHRINKING WHOLE VESSELS, not by yanking
    # single nodes. Snapping one node back to where the solver had it
    # while its neighbours stay displaced does not straighten the vessel,
    # it puts a spike in it: measured, that took the biggest vessels from
    # the 1.300 they had just been solved to, up to 1.871, because a spike
    # is extra arc length. Scaling a strand's own gain down instead keeps
    # its shape and simply makes the wander smaller until it fits.
    T = _carry(D, PA, runs, len(P))
    if net.domain is not None:
        scale = np.ones(len(runs))
        for _ in range(14):
            Pm = P + T
            outside = ~net.domain.contains(Pm)
            for t in (0.25, 0.5, 0.75):
                w = np.array([i for i in range(len(P)) if PA[i] >= 0], dtype=int)
                mixed = Pm[PA[w]] + t * (Pm[w] - Pm[PA[w]])
                bad = ~net.domain.contains(mixed)
                outside[w[bad]] = True
                outside[PA[w[bad]]] = True
            if not outside.any():
                break
            hit = False
            for j, r in enumerate(runs):
                if outside[r].any() and scale[j] > 1e-4:
                    scale[j] *= 0.6
                    D[r] *= 0.6
                    hit = True
            if not hit:
                break
            T = _carry(D, PA, runs, len(P))
    Pm = P + T
    R = np.maximum(FL, 1.0) ** (1.0 / net.murray)
    R = R / R.max()
    if mp.clearance > 0:
        ds_med = np.median(np.linalg.norm(
            Pm[PA[PA >= 0]] - Pm[np.where(PA >= 0)[0]], axis=1))
        Pm = _relieve(Pm, PA, R, mp.clearance, ds_med)
    Pm = _pull_inside(Pm, PA, net.domain, P)

    out = Network(Pm, PA, FL, net.murray, net.domain)
    out.orig_node = orig
    out.meander_gain = gains
    out.sinuosity = _sinuosity(Pm, runs)
    return out


# ----------------------------------------------------------------------
# artery and vein
# ----------------------------------------------------------------------
def _chains(pos_n, edges, minlen=3):
    """Maximal runs of vessel between one junction and the next.

    A `JoinedNetwork` is NOT a tree and has no parent array, deliberately:
    the artery and the vein are welded at every capillary join, so the
    graph has real loops and no node can be called the parent of another.
    The tree code above cannot be pointed at it. What survives is the
    weaker and sufficient notion of a chain: a run of degree-two nodes
    between two junctions, which is well defined on any graph, and which
    is what the eye reads as one vessel anyway.

    Both ends of a chain are shared with other vessels, so unlike a strand
    it is pinned at BOTH, and nothing rides along behind it.
    """
    deg = np.zeros(pos_n, dtype=int)
    np.add.at(deg, edges[:, 0], 1)
    np.add.at(deg, edges[:, 1], 1)
    adj = [[] for _ in range(pos_n)]
    for a, b in edges:
        adj[a].append(b)
        adj[b].append(a)
    seen, out = set(), []
    for s in range(pos_n):
        if deg[s] == 2:
            continue
        for nb in adj[s]:
            if (s, nb) in seen:
                continue
            run, prev, cur = [s, nb], s, nb
            while deg[cur] == 2:
                nxt = [x for x in adj[cur] if x != prev]
                if not nxt or nxt[0] in run:
                    break            # a ring closing on itself
                run.append(nxt[0])
                prev, cur = cur, nxt[0]
            for a, b in zip(run[:-1], run[1:]):
                seen.add((a, b))
                seen.add((b, a))
            if len(run) >= minlen:
                out.append(np.array(run, dtype=int))
    return out


def _subdivide_edges(pos, edges, k, node_attr, *attrs):
    """Cut every edge into k on an edge graph.

    Note which arrays are which: on a `JoinedNetwork`, `flow` and `side`
    are per EDGE and `hops` is per NODE. Feeding a node array in as an
    edge attribute indexes it with an edge number and walks off the end,
    which is how this was found.

    A node inserted into an edge takes the LARGER hop count of the two
    ends, and never zero: `hops == 0` is what marks a capillary join, and
    a node in the middle of a capillary is not one. Taking the larger
    alone was not enough, because both ends of a capillary ARE joins, and
    that put the count up from 582 to 868 and quietly moved the join
    radius that `join_radius` reports.
    """
    P = [np.asarray(p, float) for p in pos]
    NA = list(np.asarray(node_attr))
    E, A = [], [[] for _ in attrs]
    for e, (a, b) in enumerate(edges):
        kk = int(k[e]) if not np.isscalar(k) else int(k)
        prev = a
        for t in range(1, max(kk, 1)):
            P.append(pos[a] + (pos[b] - pos[a]) * (t / kk))
            NA.append(max(int(max(node_attr[a], node_attr[b])), 1))
            E.append((prev, len(P) - 1))
            for j, at in enumerate(attrs):
                A[j].append(at[e])
            prev = len(P) - 1
        E.append((prev, b))
        for j, at in enumerate(attrs):
            A[j].append(at[e])
    return (np.array(P), np.array(E, dtype=int), np.array(NA),
            [np.array(a) for a in A])


def meander_joined(jn, mp=None):
    """The same wander, on an artery-and-vein network."""
    mp = mp or MeanderParams()
    if mp.amount <= 1.0:
        return jn
    pre = _chains(len(jn.pos), jn.edges)
    if not pre:
        return jn
    # bring every chain up to min_nodes, as in the tree case
    need = np.full(len(jn.edges), int(mp.subdiv))
    inchain = {}
    for r in pre:
        want = int(np.ceil(mp.min_nodes / max(len(r) - 1, 1)))
        for a, b in zip(r[:-1], r[1:]):
            inchain[(min(a, b), max(a, b))] = min(max(int(mp.subdiv), want),
                                                  int(mp.subdiv_max))
    for e, (a, b) in enumerate(jn.edges):
        need[e] = inchain.get((min(a, b), max(a, b)), mp.subdiv)

    P, E, HP, (FL, SD) = _subdivide_edges(
        jn.pos, jn.edges, need, jn.hops, jn.flow, jn.side)
    # "radius" mode needs vessels that run THROUGH junctions, or there is
    # no length in the picture longer than the junction spacing and the
    # wavelength has nothing to be proportional to. "length" mode keeps
    # the junction-to-junction chains it was measured and liked with.
    runs = (_paths(len(P), E, FL) if mp.scale_by == "radius"
            else _chains(len(P), E))
    D = np.zeros_like(P)
    hits = np.zeros(len(P))
    dim = P.shape[1]
    # Radius per NODE, from the thickest edge touching it. On a
    # JoinedNetwork `flow` is per EDGE, so this cannot be read off a node
    # array the way the tree path does it.
    Rn = np.zeros(len(P))
    r_edge = np.maximum(FL, 1.0) ** (1.0 / jn.murray)
    np.maximum.at(Rn, E[:, 0], r_edge)
    np.maximum.at(Rn, E[:, 1], r_edge)
    Rn = Rn / max(Rn.max(), 1e-12)
    lo_b, hi_b = (jn.domain.bounds() if jn.domain is not None
                  else (P.min(0), P.max(0)))
    world = float(np.linalg.norm(np.asarray(hi_b) - np.asarray(lo_b)))
    for j, r in enumerate(runs):
        X = P[r]
        s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(X, axis=0), axis=1))]
        L = s[-1]
        if L <= 1e-12 or len(r) < 3:
            continue
        rng = np.random.default_rng(mp.seed * 7919 + j)
        room = len(r) / 4.0
        if mp.scale_by == "radius":
            lam = max(mp.wavelength * float(Rn[r].mean()) * world, 1e-9)
            # clamp the fundamental to what this vessel can sample, as in
            # the tree path: an aliased sine tears single edges apart
            periods = float(np.clip(L / lam, 0.5, max(room, 0.5)))
            base = min(lam, L)    # never longer a bend than the vessel
        else:
            periods = mp.wiggles
            base = L
        o = 1
        while o < mp.octaves and periods * 2 ** o <= room:
            o += 1
        f = _fbm(s, periods, o, mp.roughness, rng, dim - 1)
        N = _frames(X)
        # pinned at BOTH ends, because both are shared with other vessels
        t = s / L
        w = np.minimum(t, 1 - t) / max(mp.taper, 1e-9)
        w = np.clip(w, 0, 1)
        w = w * w * (3 - 2 * w)
        # ACCUMULATE and average, do not assign. With vessels that run
        # through junctions a node belongs to more than one of them, and
        # a node has exactly one position, so the last writer would
        # silently decide the shape for every vessel meeting there.
        # Averaging keeps the graph connected by construction, which is
        # the graph's answer to what `_carry` does in a tree.
        D[r] += np.einsum('nk,nkd->nd', f, N) * (w * base)[:, None]
        hits[r] += 1.0

    D /= np.maximum(hits, 1.0)[:, None]

    for j, r in enumerate(runs):
        X, Xd = P[r], D[r]
        if not np.any(Xd):
            continue
        lo, hi = 0.0, 1.0
        for _ in range(40):
            if _strand_sin(X + hi * Xd) >= mp.amount or hi > _GAIN_MAX:
                break
            hi *= 1.6
        for _ in range(30):
            mid = 0.5 * (lo + hi)
            if _strand_sin(X + mid * Xd) < mp.amount:
                lo = mid
            else:
                hi = mid
        step = Xd * (0.5 * (lo + hi))
        vlen = float(np.linalg.norm(np.diff(X, axis=0), axis=1).sum())
        big = float(np.abs(step).max())
        if big > mp.swing_cap * vlen and big > 0:
            step *= (mp.swing_cap * vlen) / big
        D[r] = step

    Pm = P + D
    if jn.domain is not None:
        for _ in range(14):
            a, b = Pm[E[:, 0]], Pm[E[:, 1]]
            bad = np.zeros(len(E), dtype=bool)
            for t in (0.0, 0.25, 0.5, 0.75, 1.0):
                bad |= ~jn.domain.contains(a + t * (b - a))
            if not bad.any():
                break
            out_node = np.zeros(len(P), dtype=bool)
            out_node[E[bad][:, 0]] = True
            out_node[E[bad][:, 1]] = True
            hit = False
            for r in runs:
                if out_node[r].any():
                    D[r] *= 0.6
                    hit = True
            if not hit:
                break
            Pm = P + D

    if mp.clearance > 0:
        ds_med = float(np.median(np.linalg.norm(
            Pm[E[:, 0]] - Pm[E[:, 1]], axis=1)))
        Pm = _relieve_graph(Pm, E, FL, jn.murray, runs, mp.clearance, ds_med)

    # THE WALL HAS THE LAST WORD, and this runs whatever else was asked
    # for. It sat inside the clearance branch to begin with, so with
    # clearance off, which is the default, nothing repaired the wall at
    # all and the shrink loop's fourteen rounds were the only guard.
    # Measured, that left one node outside on an artery-and-vein network
    # in the app. A guard that only runs when an unrelated option is on
    # is not a guard.
    if jn.domain is not None:
        for _ in range(12):
            a, b = Pm[E[:, 0]], Pm[E[:, 1]]
            bad = np.zeros(len(E), dtype=bool)
            for t in (0.0, 0.25, 0.5, 0.75, 1.0):
                bad |= ~jn.domain.contains(a + t * (b - a))
            if not bad.any():
                break
            touch = np.zeros(len(Pm), dtype=bool)
            touch[E[bad][:, 0]] = True
            touch[E[bad][:, 1]] = True
            Pm[touch] = 0.5 * (Pm[touch] + P[touch])
        else:
            # still out after halving twelve times: put those back where
            # the solver had them, which is known good
            a, b = Pm[E[:, 0]], Pm[E[:, 1]]
            bad = np.zeros(len(E), dtype=bool)
            for t in (0.0, 0.25, 0.5, 0.75, 1.0):
                bad |= ~jn.domain.contains(a + t * (b - a))
            if bad.any():
                touch = np.zeros(len(Pm), dtype=bool)
                touch[E[bad][:, 0]] = True
                touch[E[bad][:, 1]] = True
                Pm[touch] = P[touch]

    out = type(jn)(Pm, E, FL, SD, HP, jn.domain, jn.murray, jn.n_joins)
    return out


def _relieve_graph(P, edges, eflow, murray, runs, clearance, ds, passes=6):
    """Push apart vessels the wander has driven into each other, on a
    graph rather than a tree.

    The tree version excludes pairs close together in TREE depth. There is
    no depth here, so what is excluded instead is any pair on the same
    CHAIN, plus direct neighbours: a node is always near the other side of
    its own bend, and that is not an overlap. Two nodes on different
    chains that are touching is exactly what this is for, and on an
    artery-and-vein network it is usually an artery touching a vein.
    """
    from scipy.spatial import cKDTree
    n = len(P)
    R = np.zeros(n)
    r_edge = np.maximum(eflow, 1.0) ** (1.0 / murray)
    np.maximum.at(R, edges[:, 0], r_edge)
    np.maximum.at(R, edges[:, 1], r_edge)
    R = R / max(R.max(), 1e-12)
    chain = np.full(n, -1, dtype=int)
    for j, r in enumerate(runs):
        chain[r] = j
    # neighbour pairs as one int64 key each, so the exclusion is a sorted
    # lookup rather than a Python set test per candidate pair. With 31,000
    # nodes the set version did not finish in two minutes; this is the
    # same packing `build_graph` uses to de-duplicate its own edges.
    lo = np.minimum(edges[:, 0], edges[:, 1]).astype(np.int64)
    hi = np.maximum(edges[:, 0], edges[:, 1]).astype(np.int64)
    nb_keys = np.unique(lo * np.int64(n) + hi)
    P = P.copy()
    for _ in range(int(passes)):
        rad = clearance * ds * R
        tree = cKDTree(P)
        pairs = tree.query_pairs(float(rad.max() * 2), output_type='ndarray')
        if not len(pairs):
            break
        a, b = pairs[:, 0], pairs[:, 1]
        same = (chain[a] == chain[b]) & (chain[a] >= 0)
        k = (np.minimum(a, b).astype(np.int64) * np.int64(n)
             + np.maximum(a, b).astype(np.int64))
        adj = np.isin(k, nb_keys, assume_unique=False)
        keep = ~(same | adj)
        a, b = a[keep], b[keep]
        if not len(a):
            break
        d = P[b] - P[a]
        L = np.maximum(np.linalg.norm(d, axis=1), 1e-12)
        want = rad[a] + rad[b]
        hit = L < want
        a, b, d, L, want = a[hit], b[hit], d[hit], L[hit], want[hit]
        if not len(a):
            break
        push = (0.5 * (want - L) / L)[:, None] * d
        np.add.at(P, a, -push)
        np.add.at(P, b, push)
    return P


_meander_tree = meander


def meander(net, mp=None):
    """Wander a network of either kind. Dispatches on what it is given
    rather than asking the caller, because the two engines return
    different objects and both are things Joe meanders."""
    if hasattr(net, "edges") and not hasattr(net, "parent"):
        return meander_joined(net, mp)
    return _meander_tree(net, mp)


def _paths(pos_n, edges, flow, minlen=4):
    """Long vessels through an artery-and-vein graph, continuing THROUGH
    junctions instead of stopping at each one.

    Why this exists. `_chains` cuts at every junction, and in a capillary
    bed that leaves vessels a median of three nodes long. A vessel cannot
    carry a wiggle longer than itself, so every one of them came out as a
    single gentle bow whose size was set by its own length, and chain
    length in a bed correlates with radius at -0.06. That is precisely
    the complaint that the big vessels wiggled no differently from the
    small ones: there was no length scale in the picture except the
    junction spacing, which is the same everywhere.

    Continuing into the edge of most similar flow gives an arterial run
    that stays arterial and thick for its whole length, which is the same
    idea `strands` uses in a tree and for the same reason.
    """
    adj = [[] for _ in range(pos_n)]
    for e, (a, b) in enumerate(edges):
        adj[a].append((b, e))
        adj[b].append((a, e))
    used = np.zeros(len(edges), dtype=bool)
    deg = np.array([len(x) for x in adj])
    order = np.argsort(-np.asarray(flow))       # thickest vessels first
    out = []
    for e0 in order:
        if used[e0]:
            continue
        a0, b0 = edges[e0]
        run = [int(a0), int(b0)]
        used[e0] = True
        for end in (1, 0):                      # extend forward then back
            cur = run[-1] if end else run[0]
            prev_f = flow[e0]
            while True:
                cand = [(nb, e) for nb, e in adj[cur]
                        if not used[e] and nb not in run]
                if not cand:
                    break
                nb, e = min(cand, key=lambda t: abs(flow[t[1]] - prev_f))
                used[e] = True
                prev_f = flow[e]
                if end:
                    run.append(int(nb))
                else:
                    run.insert(0, int(nb))
                cur = nb
        if len(run) >= minlen:
            out.append(np.array(run, dtype=int))
    return out
