"""
netgrow_mesh.py

Turn a finished 2D network into real 3D tube geometry, and write it out.

netgrow.py, netgrow_cap2.py and every app are untouched. This is a new file
that reads their output and produces polygons. Nothing here can change what
the solver does.

WHY WE BUILD THE TUBES OURSELVES
--------------------------------
LightWave's edge width applies to a whole object, so 2-point polygons cannot
carry a per-vessel radius. OBJ has no slot for a per-vertex float at all, so
it could not tell LightWave the widths even if LightWave could use them.
Blender can do it (curve control points have a per-point radius) but only via
a script or a format that carries vertex attributes. Sweeping the tubes here
works everywhere, needs no plugin, and is cheap: the drawn network is far
smaller than the routing lattice it came from, so a whole lung is a few
hundred thousand polygons.

HOW
---
1. STRANDS. Split the network into runs of vessel, continuing through each
   junction into the THICKEST branch. A junction is where a THINNER vessel
   begins, not where the main one stops, so the trunk comes out as one
   unbroken tube from its base to the deepest tip. Measured on an 8,014 node
   network this halves the tube count (3,445 -> 1,723) and the longest run
   goes from a few nodes to 178. This is the same "parent and thickest child"
   decomposition straighten_mains already uses.

2. PARALLEL TRANSPORT FRAMES. A ring of vertices needs a direction to call
   "up". Carrying a fixed up-vector makes the tube spin and pinch wherever
   the vessel turns. Instead we pick one perpendicular at the start of a
   strand and, at every step, rotate it by the smallest rotation that takes
   the old tangent to the new one. That is the minimum possible twist.

3. RINGS. Ring vertex count follows vessel size, so capillaries are cheap and
   trunks are round. Ring SPACING follows the local radius too: near the
   trunk the network's own nodes are closer together than the trunk is wide
   (6.3 mm apart on a 15 mm radius vessel), which is wasted geometry.

4. JUNCTIONS INTERPENETRATE, and a side branch starts at its parent's
   CENTRELINE node rather than just inside the parent's surface. Catmull-Clark
   pulls a cage in toward its limit surface, so a branch that only just
   reached inside the cage can end up outside the subdivided parent and float
   free. From the centreline it cannot: a child is never thicker than its
   parent, so its first ring is always within the parent's radius. This costs
   one extra ring and needs nothing tuned.

   Real joined all-quad junctions for the large vessels are a later phase.
   Measured, only 166 junctions sit on vessels at half the trunk radius or
   more, so that phase is small and bounded when we get to it.

5. Z. The network is flat. Lifting it in z does not change which vessel joins
   which, so it is not one of the after-the-fact rules that this solver
   punishes: it is the finished drawing laid over a bumpy surface. z can come
   from vessel radius (which reproduces in 3D the overlap the 2D render gets
   by drawing thick vessels last), from path length to the root, from smooth
   noise, or from a painted grey PNG.
"""

from dataclasses import dataclass
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra

import netgrow as ng


# ----------------------------------------------------------------------
# Parameters
# ----------------------------------------------------------------------
@dataclass
class MeshParams:
    # ---- scale, in metres. LightWave's default unit is the metre, so 1.0
    # in the file arrives as 1 m.
    size: float = 1.0             # larger dimension of the shape
    trunk_r: float = 0.015        # radius of the thickest vessel
    tip_r: float = 0.0011         # radius of the thinnest vessel

    # Radius uses the SAME linear map the 2D preview uses in _widths, with
    # metres where that has points, so the object matches the picture you
    # already tuned by eye instead of being a second, different width law.

    # ---- tessellation
    sides_tip: int = 4            # ring vertices on the thinnest vessel
    sides_trunk: int = 12         # ring vertices on the thickest
    ring_spacing: float = 1.0     # ring spacing, in local radii. 0 keeps
                                  # every node of the network.
    segments: int = 1             # each segment of the network becomes
                                  # this many segments of the mesh, on a
                                  # curve through the nodes the solver
                                  # found. 1 = off, and off is
                                  # byte-identical to every version before
                                  # it. See `_subdivided`.
    subdivide_tension: float = 0.5   # 0.5 is Catmull-Rom. 0 is straight
                                     # lines, which adds rings and
                                     # smooths nothing.
    taper_blend: float = 2.0      # round off the radius step at a junction,
                                  # over this many local radii. 0 = off.
    tip_taper: float = 0.35       # narrow a terminal tip to this fraction
                                  # of its radius. 0 = off, 0.5 = half.
    tip_taper_len: float = 6.0    # length of that narrowing, in tip radii
    # ---- ends
    cap: str = "one"              # how a vessel's ends are closed:
                                  #   "flat" a disc, cheapest
                                  #   "one"  a dome of one ring
                                  #   "two"  a dome of two rings, roundest
                                  #   "none" left open
                                  # This is the biggest single lever on
                                  # polygon count, because a network is
                                  # mostly ends: the lung is 1,499 vessels,
                                  # so 2,998 of them. Measured there against
                                  # two rings: one ring 82%, flat 59%.
                                  # Coarsening sides and ring spacing over
                                  # the whole network only reaches 89%.
    cap_rings: int = None         # override the ring count. None takes it
                                  # from `cap`, which is what you want.
    seam_dir: tuple = None        # world direction the UV seam faces.
                                  # None picks the axis the vessels travel
                                  # along LEAST, which is the one that stays
                                  # well defined for the most of them.

    # ---- where the v texture coordinate comes from
    v_mode: str = "auto"          # "auto"      one root: path length from it.
                                  #             two roots: the arteriovenous
                                  #             potential, below.
                                  # "root"      always path length from the
                                  #             NEAREST root. What this file
                                  #             used to do always, kept so an
                                  #             old object can be reproduced.
                                  #             With two roots it is wrong:
                                  #             the vein root is a root, so
                                  #             distance from it is zero and
                                  #             BOTH trunks are pinned at
                                  #             v = 0 with a ridge between.
                                  # "potential" a - b, the arteriovenous
                                  #             potential the solver already
                                  #             uses to orient every lobule.
                                  # "route"     a / (a + b). Same endpoints,
                                  #             but it saturates near 0.5 so
                                  #             the stripes bunch in the
                                  #             middle instead of keeping an
                                  #             even physical speed.
                                  # a and b are path length to the arterial
                                  # and to the venous root. With one root
                                  # every mode gives the same field.

    # ---- a mask marking where v hands over from artery to vein
    steady: bool = True           # write the "steady" weight map: 1 where
                                  # v moves at an ordinary rate, 0 on the
                                  # handful of capillary segments where it
                                  # hands over in one step. Multiply a
                                  # displacement by it and the handover
                                  # stops displacing anything.
    steady_blend: float = 4.0     # soften the mask along the vessel, in
                                  # local radii, so it fades rather than
                                  # switches. 0 = a hard mask.

    # ---- growth, for animating the network being built (request 33)
    grown: bool = False           # write the "grown" weight map: the depth
                                  # at which everything DOWNSTREAM of this
                                  # point has arrived, over dmax. Pairs
                                  # with the "depth" map, which is already
                                  # always written and is when this point
                                  # itself arrives. depth reveals the
                                  # vessel; grown is when it reaches full
                                  # thickness. Both kinds since 21 Sep
                                  # 2026, rolled up over each tree's own
                                  # edges. See grown_depth.
    tree_maps: bool = False       # write "tree_depth" and "tree_grown"
                                  # (request 48): the growth pair measured
                                  # along each tree from its OWN trunk,
                                  # where "depth" is from the NEAREST
                                  # trunk. On an artery and a vein the old
                                  # depth measures a far arterial twig
                                  # from the vein's trunk, so it appears
                                  # at the start. A single trunk has one
                                  # tree, and there the two come out equal
                                  # to depth and grown exactly. Additive:
                                  # depth and grown are untouched either
                                  # way. See tree_depth.

    # ---- side, faded the way the colours fade
    side_fade: bool = False       # write the "side_fade" weight map: +1 on
                                  # the arteries, -1 on the veins, falling
                                  # by size from `blend_span` capillary
                                  # radii down, then by distance along each
                                  # capillary to 0 at its MIDDLE. For one
                                  # surface driven by a gradient. Two-trunk
                                  # networks only. See side_fade.

    # ---- LightWave sketch colours, a per-polygon tag Modeler can select
    # by. Only the LWO carries them; OBJ has nowhere to put them.
    sketch: str = "none"          # "none", "depth", "depth_even", "limb",
                                  # "vessel", "side". See the note in
                                  # _sketch_bands for what each measures
                                  # and why size and flow are not offered.
    sketch_colors: int = 13       # how many colours to spread over.
                                  # LightWave has 13 plus "no colour",
                                  # which is index 0 and is left unused.

    # ---- a SECOND UV set: the branching tree laid out flat, one column of
    # u per vessel, v exactly as above. Off by default; the ordinary tube
    # unwrap is untouched either way. See netgrow_uv.py.
    uv_tree: bool = False         # write it
    tree_order: str = "centre"    # "centre" reads like a dendrogram,
                                  # "indent" puts the trunk hard left
    tree_width: float = 0.5       # how much of its column a vessel's
                                  # circumference uses. 0 collapses it to a
                                  # true line, which has no seam at all.
    tree_sides: bool = False      # prefer a parent of a strand's own side.
                                  # MEASURED NEUTRAL and kept only so the
                                  # idea is not tried twice: 103 strands
                                  # parented across sides became 100, and
                                  # artery and vein still spanned the whole
                                  # of u. See HISTORY.md, rejected ideas, for
                                  # why separating them is not this easy.
    uv_tree_alt: str = None       # a SECOND tree map carrying a different
                                  # v: any v_mode name, or None. The layout
                                  # is identical, only the motion differs,
                                  # so "potential" here keeps the older,
                                  # smoother-looking flow beside the
                                  # correct one in the same object.
    tree_link: bool = True        # put a branch's first ring on its PARENT's
                                  # column, so the map shows the join. That
                                  # first ring really does sit on the parent's
                                  # centreline, so this is where it belongs;
                                  # the cost is that the one row of polygons
                                  # between it and the second ring sweeps
                                  # across whatever columns lie between.

    # ---- junctions
    insert: float = 0.0           # extra depth for a branch's first ring,
                                  # in parent radii, past the centreline.
                                  # 0 is already safe under subdivision.

    # ---- z, as a fraction of `size`. Sign chooses the direction.
    z_radius: float = 0.0         # + puts trunks in front, - puts them back
    z_depth: float = 0.0          # by path length from the root
    z_noise: float = 0.0          # smooth undulation
    z_noise_scale: float = 0.6    # noise feature size, in shape widths
    z_image: str = None           # grey PNG: white high, black low
    z_image_amount: float = 0.0   # how far the PNG lifts, in `size`
    z_blend: float = 3.0          # smooth z along each vessel, over this
                                  # many local radii. This is what makes the
                                  # relief a surface rather than a bead
                                  # necklace, and it is separate from
                                  # taper_blend so rounding the depth does
                                  # not round the vessel's own taper.
    z_smooth: int = 0             # extra passes of plain graph smoothing

    # z_radius alone comes out as a staircase, because flow is constant
    # along a run and steps at a junction. The smoothing is what makes it
    # a surface rather than a flight of stairs. It moves z only.

    # ---- where an artery and a vein cross, the smaller passes over or
    # under the larger. Request 21, 18 September 2026. Off by default, and
    # off is byte for byte what this file built before it. The work is in
    # netgrow_weave.py; see its docstring for how a crossing is found and
    # the shape of the move.
    weave: str = "off"            # "off", "over", "under" or "random":
                                  # which way the SMALLER vessel goes. Over
                                  # is +z on a flat network, the same front
                                  # "trunks forward" means, and outward on
                                  # a skin. "random" decides per crossing,
                                  # from weave_seed, so it repeats, and the
                                  # vessels interleave like a weave.
    weave_stiffness: float = 2.0  # how far along the vessel the lift
                                  # reaches, in clearances (the two radii
                                  # plus the gap). Low hugs the vessel it
                                  # crosses; high lifts a long gentle arc.
    weave_gap: float = 0.25       # room left between the two tubes, in
                                  # the smaller one's radii
    weave_which: str = "crossings"  # "crossings": only where the two centre
                                  # lines cross, seen from above. "all":
                                  # vessels lying side by side as well,
                                  # which at a big trunk radius lifts long
                                  # stretches of vessel onto each other.
    weave_seed: int = 0

    # ---- separate arteries and veins: the two trees in two LAYERS either
    # side of a gap, so their tubes cannot run through each other. Joe, 25
    # September 2026, replacing the weave in the app. Off by default, and
    # off is byte for byte what this file built before it. The work is in
    # netgrow_separate.py. Flat networks along z, skins along the normal.
    separate: str = "off"         # "off", "branch": every vessel RESTS on
                                  # the gap, so a trunk rides high and a
                                  # twig low; "trunk": every artery at one
                                  # height and every vein at another.
    separate_gap: float = 0.030   # the gap between the layers, in
                                  # metres, scaled into a source mesh's
                                  # units exactly as trunk_r and tip_r are.
                                  # 30 mm is Joe's pick.
    separate_outside: str = "arteries"  # which tree goes OUTWARD on a
                                  # skin, +z on a flat network (toward
                                  # LightWave's default camera, once
                                  # write_lwo has mirrored it): "arteries"
                                  # or "veins"
    separate_ease: float = 0.3    # branch mode: share of a branch's length
                                  # over which it settles from its parent's
                                  # centre onto its own height

    # ---- vertex colours, written into LWO (OBJ has no slot for them)
    color_mode: str = "auto"      # "auto" uses the network's own colours:
                                  # artery/vein/capillary for a pair, flat
                                  # for a single trunk. "thickness" and
                                  # "depth" mirror the 2D colour maps.
                                  # "none" writes no colours.
    cmap: str = "viridis"
    colorA: str = "#c0392b"
    colorV: str = "#2b4c9b"
    colorC: str = "#d96b9a"
    color_solo: str = "#c0392b"   # single trunk, flat
    blend_span: float = 0.0       # size fade to the capillary colour

    # ---- the canvas rectangle
    canvas: bool = True           # write the artboard as a separate layer.
                                  # The mesh is already SCALED by the canvas,
                                  # not by the shape: `size` is the larger
                                  # side of the whole SVG or PNG, so the lung
                                  # comes out 0.77 x 1.00 m and the vessels
                                  # occupy 0.46 x 0.87 of it. Without the
                                  # rectangle there is nothing to see that
                                  # by, which is what it is for: line it up
                                  # with the same artboard in Illustrator or
                                  # Photoshop and any image you paint there
                                  # projects onto the network in register.

    # ---- surfaces
    # ---- endomorphs, for Morph Mixer in LightWave. 0 = not written.
    #
    # Both move every ring vertex ALONG ITS OWN RADIUS and nothing else, so
    # the centreline, the length, the UVs and the polygon list are all
    # untouched and only the thickness changes.
    morph_scale: float = 0.0      # per cent. 150 makes every vessel half
                                  # again as thick at 100% in Morph Mixer.
    morph_uniform: float = 0.0    # a radius in the same units as trunk_r.
                                  # At 100% every vessel is that thick, so
                                  # the taper is gone; at 50% it is half
                                  # way there, which is the useful part.
    # Whether Radius.uniform is written. None is the rule from before 28
    # September 2026, written when morph_uniform is not 0, which app 6
    # still relies on: it passes 0 to mean "off". True writes it whatever
    # morph_uniform is, so 0 becomes a real target, every vessel shrunk
    # onto its own centreline. Joe needs exactly that to grow a network in
    # LightWave from the depth and grown maps: typed 0, the morph was
    # silently left out of the file.
    morph_uniform_on: bool = None
    surface: str = None           # force every polygon of this mesh onto
                                  # ONE surface with this name, instead of
                                  # the artery / vein / capillary rule. It
                                  # is what lets a second network share a
                                  # file with the first and still be
                                  # selectable by surface in Modeler.
    cap_size: float = 1.5         # a vessel at or under this many tip radii
                                  # is called capillary, keyed to size the
                                  # way the 2D colour fade is
    seed: int = 0


CAP_RINGS = {"flat": 0, "none": 0, "one": 1, "two": 2, "round": 2}

# What the UV maps are called in the file. base_UV is the ordinary tube
# unwrap, u right round the vessel. tree1_UV and tree2_UV are the tree
# layout, one narrow column per vessel, differing only in which v they
# carry, so you can keep the correct flow and an older, prettier one side
# by side and choose per texture without exporting twice.
UV_NAMES = ("base_UV", "tree1_UV", "tree2_UV")

SURF_NAMES = {0: "artery", 1: "vein", 2: "capillary", 3: "vessel",
              4: "canvas", 5: "second"}
SIDE_WEIGHT = {0: 1.0, 1: -1.0, 2: 0.0, 3: 1.0}
SURF_COLOR = {"canvas": (0.30, 0.30, 0.32),
              "artery": (0.753, 0.227, 0.169),
              "vein": (0.169, 0.298, 0.608),
              "capillary": (0.851, 0.420, 0.604),
              "vessel": (0.75, 0.20, 0.18),
              "second": (0.72, 0.53, 0.11)}


# ----------------------------------------------------------------------
# Reading a network
# ----------------------------------------------------------------------
def _from_network(net):
    """netgrow.Network -> the common edge form. It is a strict tree: one
    parent per node, one segment per node, no duplicates."""
    par = np.asarray(net.parent)
    w = np.where(par >= 0)[0]
    edges = np.stack([par[w], w], axis=1).astype(np.int64)
    eflow = np.asarray(net.flow, float)[w]
    side = np.full(len(edges), 3, int)          # one surface: "vessel"
    root = int(np.argmax(par < 0))
    return (np.asarray(net.pos, float), edges, eflow, side,
            float(net.murray), net.domain, [root])


def _from_joined(jn):
    """netgrow_cap2.JoinedNetwork -> the common edge form. Not a tree: the
    two trees share their tip nodes, so there are cycles. Everything below
    works on the edge list and never assumes otherwise."""
    edges = np.asarray(jn.edges, np.int64)
    eflow = np.asarray(jn.flow, float)
    side = np.asarray(jn.side, int).copy()
    n = int(edges.max()) + 1
    deg = np.bincount(edges.ravel(), minlength=n)
    roots = []
    for s in (0, 1):
        m = side == s
        if not m.any():
            continue
        ei = int(np.argmax(np.where(m, eflow, -1.0)))
        a, b = int(edges[ei, 0]), int(edges[ei, 1])
        roots.append(a if deg[a] < deg[b] else b)
    return (np.asarray(jn.pos, float), edges, eflow, side,
            float(jn.murray), jn.domain, roots)


def _from_cap2(cn):
    """netgrow_cap2.Cap2Network -> the common edge form.

    This is the Bed join style, and it is a different animal from the other
    two. It is not one graph: it is an arterial TREE, a venous TREE, and a
    list of loose polylines, the bed arcades and the cross-links between
    them, which the 2D render simply draws on top. There are no indices
    joining them to anything, only coordinates that happen to coincide.

    So the three are welded here by POSITION. The bed arcs start and end
    exactly on the tip they belong to, and a cross-link's ends are points
    taken from the arcs it joins, so the coincidences are exact copies of
    the same floats and an exact match finds all of them. A tolerance is
    used anyway, at a millionth of the shape, because relying on float
    equality across a code path you do not own is a thing that works until
    it does not.

    Bed vessels are given the minimum flow, so they come out at tip radius
    and the surface rule calls them capillary, which is what they are.
    """
    A, V = cn.A, cn.V
    parA, parV = np.asarray(A.parent), np.asarray(V.parent)
    wA, wV = np.where(parA >= 0)[0], np.where(parV >= 0)[0]
    nA = len(A.pos)

    pieces = [np.asarray(A.pos, float), np.asarray(V.pos, float)]
    edges = [np.stack([parA[wA], wA], axis=1),
             np.stack([parV[wV], wV], axis=1) + nA]
    flow = [np.asarray(A.flow, float)[wA], np.asarray(V.flow, float)[wV]]
    side = [np.zeros(len(wA), int), np.ones(len(wV), int)]

    at = nA + len(V.pos)
    fmin = min(float(np.asarray(A.flow)[wA].min()) if len(wA) else 1.0,
               float(np.asarray(V.flow)[wV].min()) if len(wV) else 1.0)
    for poly in cn.caps:
        P = np.asarray(poly, float)
        k = len(P)
        if k < 2:
            continue
        pieces.append(P)
        i = at + np.arange(k)
        edges.append(np.stack([i[:-1], i[1:]], axis=1))
        flow.append(np.full(k - 1, fmin))
        side.append(np.full(k - 1, 2, int))
        at += k

    pos = np.vstack(pieces)
    edges = np.vstack(edges).astype(np.int64)
    eflow = np.concatenate(flow)
    eside = np.concatenate(side).astype(int)

    lo, hi = cn.domain.bounds()
    tol = 1e-6 * float(max(hi - lo))
    _u, first, inv = np.unique(np.round(pos / tol).astype(np.int64), axis=0,
                               return_index=True, return_inverse=True)
    pos = pos[first]
    edges = inv[edges]
    keep = edges[:, 0] != edges[:, 1]        # a weld can collapse an edge
    edges, eflow, eside = edges[keep], eflow[keep], eside[keep]

    roots = [int(inv[int(np.argmax(parA < 0))]),
             int(inv[nA + int(np.argmax(parV < 0))])]
    return (pos, edges, eflow, eside, float(cn.murray), cn.domain, roots)


def _subdivided(pos, edges, eflow, eside, murray, domain, mp):
    """Cut every segment of the network into `mp.segments`, on a smooth
    curve through the nodes it already has. The layout does not change:
    every original node stays exactly where it was, and only degree-2
    points are added between them.

    A PLAIN COUNT, and it used to be a spacing measured in vessel radii.
    That was the wrong unit and Joe caught it: the network's segments are
    all about the same LENGTH, because they are lattice edges, so tying
    the ring spacing to the local RADIUS put the most rings on the
    thinnest vessels, which is where they are least wanted. Measured on
    his block at ring spacing 1.0: eight points inserted into a typical
    tip segment against four into a trunk one, and 4% of the thinnest
    pinned at an internal cap. A count is also something you can predict
    from the panel, which the spacing was not: the mesh comes out at
    `segments` times the rings it had.

    WHY THE CURVE MATTERS AND LINEAR INSERTION IS USELESS. Putting extra
    points along the straight chord adds rings to exactly the same faceted
    polyline, so the silhouette is unchanged and only the file grows. The
    points have to leave the chord, which is what a Cardinal spline
    through the neighbouring nodes does. `subdivide_tension` 0 is the
    straight-line case and is kept only to show that difference.

    WHICH NEIGHBOURS. A chain node has one on each side and the answer is
    obvious. At a junction it is not, so the continuation is taken as the
    THICKEST other edge, which is the same strand rule the tubes already
    follow, so a trunk curves through its junctions and a side branch does
    not drag it off course. At a leaf the curve is clamped to the endpoint.

    LEGALITY. A spline leaves the straight line, so an inserted point can
    leave the SHAPE even though both its parents are inside it. Every new
    point is tested, and so is the segment either side of it, because this
    project has already paid six times over for testing a point and not the
    vessel that reaches it. An edge that fails falls back to its straight
    chord, which was legal by construction.
    """
    k_ins = int(mp.segments) - 1
    if k_ins <= 0 or not len(edges) or len(pos) < 2:
        return pos, edges, eflow, eside, None
    pos = np.asarray(pos, float)
    edges = np.asarray(edges, np.int64)
    eflow = np.asarray(eflow, float)

    n = len(pos)
    a_id, b_id = edges[:, 0], edges[:, 1]

    # the thickest OTHER edge at each end, which is the strand continuation
    at = [[] for _ in range(n)]
    for e in range(len(edges)):
        at[a_id[e]].append(e)
        at[b_id[e]].append(e)

    def outer(node, e):
        best, bq = -1, -np.inf
        for f in at[node]:
            if f == e:
                continue
            if eflow[f] > bq:
                bq, best = eflow[f], f
        if best < 0:
            return None
        return int(b_id[best] if a_id[best] == node else a_id[best])

    s = float(mp.subdivide_tension)
    t = np.linspace(0.0, 1.0, k_ins + 2)[1:-1][:, None]
    new_pts, new_edges, new_flow, new_side, emap = [], [], [], [], []
    keep_side = eside is not None
    for e in range(len(edges)):
        A, B = int(a_id[e]), int(b_id[e])
        i0, i3 = outer(A, e), outer(B, e)
        P1, P2 = pos[A], pos[B]
        P0 = pos[i0] if i0 is not None else P1
        P3 = pos[i3] if i3 is not None else P2
        # CENTRIPETAL parameterisation, then the tangents clamped to the
        # chord and damped at a corner. Uniform Catmull-Rom overshoots
        # where the neighbouring spacings are uneven, which is this network
        # exactly: measured on the flat lung it made the crease at the 99th
        # percentile WORSE, 9.0 degrees to 20.5, by bowing out past the
        # points it was meant to pass through.
        d01 = float(np.linalg.norm(P1 - P0)) ** 0.5
        d12 = float(np.linalg.norm(P2 - P1)) ** 0.5
        d23 = float(np.linalg.norm(P3 - P2)) ** 0.5
        chord = P2 - P1
        clen = float(np.linalg.norm(chord))
        m1 = (P2 - P0) * (d12 / max(d01 + d12, 1e-12))
        m2 = (P3 - P1) * (d12 / max(d12 + d23, 1e-12))

        def corner(u, v):
            """1 where the vessel runs straight through, falling to 0 at a
            right angle. A genuine hairpin should stay a hairpin: rounding
            one bows the curve out past both its endpoints, which on a tube
            is a bulge where a tip doubles back on itself."""
            nu, nv = float(np.linalg.norm(u)), float(np.linalg.norm(v))
            if nu < 1e-12 or nv < 1e-12:
                return 1.0
            return float(np.clip(u @ v / (nu * nv), 0.0, 1.0))

        m1 = m1 * corner(P1 - P0, chord) if i0 is not None else m1 * 0.0
        m2 = m2 * corner(chord, P3 - P2) if i3 is not None else m2 * 0.0
        for m in (m1, m2):
            ml = float(np.linalg.norm(m))
            if ml > clen > 0:
                m *= clen / ml
        m1, m2 = 2.0 * s * m1, 2.0 * s * m2
        t2, t3 = t * t, t * t * t
        Q = ((2 * t3 - 3 * t2 + 1) * P1 + (t3 - 2 * t2 + t) * m1
             + (-2 * t3 + 3 * t2) * P2 + (t3 - t2) * m2)
        chain = np.vstack([P1[None], Q, P2[None]])
        probe = [chain[1:-1]]
        for u in (0.2, 0.4, 0.6, 0.8):
            probe.append(chain[:-1] + u * (chain[1:] - chain[:-1]))
        if not bool(domain.contains(np.vstack(probe)).all()):
            Q = P1 + t * (P2 - P1)          # the chord, legal by birth
        ids = list(range(n + len(new_pts), n + len(new_pts) + k_ins))
        new_pts.extend(Q)
        run = [A] + ids + [B]
        for u, v in zip(run[:-1], run[1:]):
            new_edges.append((u, v))
            new_flow.append(eflow[e])
            emap.append(e)
            if keep_side:
                new_side.append(eside[e])
    return (np.vstack([pos, np.asarray(new_pts, float)]),
            np.asarray(new_edges, np.int64),
            np.asarray(new_flow, float),
            np.asarray(new_side) if keep_side else None,
            np.asarray(emap, np.int64))


def _place(pos, domain, mp):
    """Put a network into world units, and say what a radius is worth.

    IN THE PLANE the network is centred on the artboard and scaled so the
    artboard's larger side is `mp.size`, which is what `size` has always
    meant. Radii are then absolute metres on that 1 m board.

    GROWN IN A MESH it is already in world units, and those units are the
    MESH's own, so it is left exactly where it is: load the object and the
    source mesh into the same scene and they register with no fiddling.
    That is worth more than any choice of size, because the whole point of
    growing inside an organ is to put the network back into it.

    `mp.size` then stops being an output size and becomes only the
    reference the radii are quoted against, so the same MeshParams gives
    the same PROPORTIONS either way. Everything else in MeshParams is
    already in local radii and needs no adjustment.

    Returns (positions, W, radius scale, the artboard quad or None). A 3D
    network has no artboard: it is a thing in space, not a picture on a
    board, and writing one would put a stray metre-wide quad through the
    middle of the organ.
    """
    pos = np.asarray(pos, float)
    lo, hi = domain.bounds()
    W = float(np.max(hi - lo))
    if pos.shape[1] == 3:
        return pos, W, W / max(mp.size, 1e-12), None
    ctr = (lo + hi) / 2.0
    scale = mp.size / W
    hw, hh = (hi[0] - lo[0]) * scale / 2.0, (hi[1] - lo[1]) * scale / 2.0
    canvas = np.array([[-hw, -hh, 0.0], [hw, -hh, 0.0],
                       [hw, hh, 0.0], [-hw, hh, 0.0]])
    return (pos - ctr) * scale, W, 1.0, canvas


def read(net):
    """Any of the three kinds of network the app can grow."""
    if hasattr(net, "parent"):
        return _from_network(net)             # netgrow.Network
    if hasattr(net, "edges"):
        return _from_joined(net)              # cap2.JoinedNetwork
    if hasattr(net, "caps"):
        return _from_cap2(net)                # cap2.Cap2Network, Bed style
    raise TypeError(
        f"netgrow_mesh cannot read a {type(net).__name__}. It knows "
        "netgrow.Network, netgrow_cap2.JoinedNetwork and "
        "netgrow_cap2.Cap2Network.")


# ----------------------------------------------------------------------
# Strands
# ----------------------------------------------------------------------
def strands(edges, eflow, n, eside=None):
    """Maximal runs of vessel, continuing through every node into the two
    thickest edges that meet there.

    With `eside`, used when the trees are separated into layers: at a point
    where both trees meet, a vessel continues only into its OWN tree,
    unless the point is a plain capillary join (one arterial edge, one
    venous, nothing else). Without it, the thickest two are paired whatever
    tree they are on, which can make one tube of a thick artery and a thick
    vein; harmless in one plane, a tube running from layer to layer once
    they are apart. None is exactly the old pairing.

    Uniform over every case: at a degree-2 node the only two edges pair, so
    the run continues; at a Y the parent pairs with the thicker child and
    the thinner child starts a new run; at a tip nothing pairs and the run
    ends. Returns a list of (node indices, edge indices), each oriented
    thick end first.
    """
    inc = [[] for _ in range(n)]
    for ei in range(len(edges)):
        inc[edges[ei, 0]].append(ei)
        inc[edges[ei, 1]].append(ei)

    mate = np.full((n, 2), -1, np.int64)
    for v in range(n):
        L = inc[v]
        if len(L) >= 2:
            L = sorted(L, key=lambda e: -eflow[e])
            if (eside is not None and len(L) > 2
                    and eside[L[0]] != eside[L[1]]):
                same = [e for e in L[1:] if eside[e] == eside[L[0]]]
                if not same:
                    continue
                L = [L[0], same[0]]
            mate[v, 0], mate[v, 1] = L[0], L[1]

    def nxt(v, ei):
        a, b = mate[v]
        if a == ei:
            return int(b)
        if b == ei:
            return int(a)
        return -1

    used = np.zeros(len(edges), bool)
    out = []
    for e0 in range(len(edges)):
        if used[e0]:
            continue
        used[e0] = True
        a, b = int(edges[e0, 0]), int(edges[e0, 1])
        nodes, eids = [a, b], [e0]

        v, e = b, e0
        while True:                       # forward
            e2 = nxt(v, e)
            if e2 < 0 or used[e2]:
                break
            used[e2] = True
            w = int(edges[e2, 0]) + int(edges[e2, 1]) - v
            nodes.append(w)
            eids.append(e2)
            v, e = w, e2

        v, e = a, e0
        head_n, head_e = [], []
        while True:                       # backward
            e2 = nxt(v, e)
            if e2 < 0 or used[e2]:
                break
            used[e2] = True
            w = int(edges[e2, 0]) + int(edges[e2, 1]) - v
            head_n.append(w)
            head_e.append(e2)
            v, e = w, e2
        if head_n:
            nodes = head_n[::-1] + nodes
            eids = head_e[::-1] + eids

        # thick end first, so caps and the v coordinate run root to tip
        if eflow[eids[-1]] > eflow[eids[0]]:
            nodes, eids = nodes[::-1], eids[::-1]
        out.append((np.array(nodes, np.int64), np.array(eids, np.int64)))
    return out


# ----------------------------------------------------------------------
# Geometry helpers
# ----------------------------------------------------------------------
def _unit(v, axis=-1):
    n = np.linalg.norm(v, axis=axis, keepdims=True)
    return v / np.maximum(n, 1e-12)


def tangents(P):
    """Per-node tangent: central difference inside, one-sided at the ends."""
    k = len(P)
    if k < 2:
        return np.tile(np.array([0.0, 0.0, 1.0]), (k, 1))
    T = np.empty_like(P)
    T[1:-1] = P[2:] - P[:-2]
    T[0] = P[1] - P[0]
    T[-1] = P[-1] - P[-2]
    bad = np.linalg.norm(T, axis=1) < 1e-12
    T[bad] = P[-1] - P[0] if np.linalg.norm(P[-1] - P[0]) > 1e-12 else [0, 0, 1]
    return _unit(T)


def transport(T, seam=(0.0, 0.0, -1.0)):
    """Rotation-minimising frame. Start with a vector perpendicular to T[0],
    then at each step rotate it by the smallest rotation that carries T[i-1]
    onto T[i] (Rodrigues about their cross product). Without this the ring
    spins as the vessel turns and the tube pinches on every bend.

    `seam` is where the ring's first vertex, and so the UV seam, is aimed.
    Aiming every strand at the same world direction is what stops the seam
    facing +X on one vessel and +Z on the next: the seam is simply wherever
    the frame happened to start, so giving every frame the same intention
    makes it consistent. The default points away from a viewer looking down
    -Z, so the seam hides round the back. The fallback only fires when a
    vessel runs almost exactly along `seam`, which in a near-planar network
    is almost never."""
    k = len(T)
    N = np.empty_like(T)
    seed = np.asarray(seam, float)
    if abs(T[0] @ seed) > 0.999:
        alt = np.array([1.0, 0.0, 0.0])
        seed = alt if abs(T[0] @ alt) < 0.9 else np.array([0.0, 1.0, 0.0])
    N[0] = _unit(seed - (seed @ T[0]) * T[0])
    for i in range(1, k):
        a, b = T[i - 1], T[i]
        ax = np.cross(a, b)
        s = np.linalg.norm(ax)
        if s < 1e-9:                       # straight on, or a reversal
            N[i] = N[i - 1] - (N[i - 1] @ b) * b
        else:
            ax = ax / s
            c = float(np.clip(a @ b, -1.0, 1.0))
            th = np.arctan2(s, c)
            v = N[i - 1]
            N[i] = (v * np.cos(th) + np.cross(ax, v) * np.sin(th)
                    + ax * (ax @ v) * (1.0 - np.cos(th)))
        N[i] = N[i] - (N[i] @ T[i]) * T[i]
        nn = np.linalg.norm(N[i])
        N[i] = N[i] / nn if nn > 1e-12 else N[i - 1]
    return N


def gauss_along(P, y, sigma):
    """Blur y against arc length along a polyline, with a per-point width."""
    k = len(y)
    if k < 3:
        return y
    s = np.concatenate([[0.0],
                        np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    sig = np.maximum(sigma, 1e-12)
    w = np.exp(-0.5 * ((s[None, :] - s[:, None]) / sig[:, None]) ** 2)
    return (w @ y) / w.sum(1)


def blend_radius(P, R, amount):
    """Round off the step in radius where a branch leaves.

    Flow is constant along a run and drops the moment a branch leaves, so
    raw Murray radius comes out of the solver as a machined collar rather
    than a vessel. Real vessels make that transition over roughly their own
    width. This is a Gaussian along arc length whose width follows the local
    radius, so a trunk blends over a trunk's width and a twig over a twig's.
    """
    if amount <= 0:
        return R
    return gauss_along(P, R, amount * R)


def taper_tip(P, R, frac, length):
    """Narrow the last stretch of a terminal vessel. Flow is constant along a
    twig so Murray makes it a perfectly uniform cylinder, which is the least
    lifelike thing in the render. An arteriole actually narrows into its
    capillary. Decoration at the finest scale, which is the one kind of
    after-the-fact change this method tolerates."""
    if frac <= 0 or len(R) < 2:
        return R
    s = np.concatenate([[0.0],
                        np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    back = s[-1] - s
    t = np.clip(back / max(length * R[-1], 1e-12), 0.0, 1.0)
    return R * (1.0 - frac * (1.0 - t))


def _ring_gap(mp):
    """The spacing the DECIMATOR works to.

    ZERO, meaning keep every node, when `segments` is above 1. Smoothing has
    already placed the rings at the target, so decimating to that same
    target is a second opinion about one number, and the two argue.

    It showed up as a broken size estimate. `estimate` spaces rings along
    the FLAT network and `build` along the one z relief has lifted, a
    difference that is negligible at -0.1% with smoothing off and stops
    being negligible when there are eight times as many nodes near the
    threshold for it to act on: measured, the estimate came out 5.1% below
    what was built, past the 2% the checks allow.

    Three settings were measured on the lung with relief on. Decimating at
    the full target gives 24,084 points and the 5.1% error, and it is also
    quietly undoing about a quarter of the rings smoothing has just been
    asked to add. Half the target gives 32,729 and a 1.1% error. Keeping
    everything gives 32,749 and no error at all. Half saves 0.06% of the
    points for a percent of accuracy, so it is not a trade worth making.
    """
    return 0.0 if int(mp.segments) > 1 else mp.ring_spacing


def _decimate(P, keep, spacing):
    """Drop nodes that are closer together than the tube is wide. Junction
    nodes are never dropped: a side branch starts on one, so removing it
    would leave that branch attached to a point the tube no longer visits."""
    k = len(P)
    if k <= 2 or not np.any(spacing > 0):
        return np.arange(k)
    out = [0]
    run = 0.0
    for i in range(1, k - 1):
        run += float(np.linalg.norm(P[i] - P[i - 1]))
        if keep[i] or run >= spacing[i]:
            out.append(i)
            run = 0.0
    out.append(k - 1)
    return np.array(out, np.int64)


# ----------------------------------------------------------------------
# Strand preparation, shared by build() and estimate()
# ----------------------------------------------------------------------
def _prepare(XY, edges, eflow, er, world_r, deg, n, mp, eside=None):
    """Strands, and the shaped radius along each.

    The shaping happens BEFORE z, and z is then read off the shaped radius
    rather than the raw one. Raw Murray radius is constant along a run and
    steps at every junction, so z taken from it is a staircase, and the
    obvious cure of smoothing z afterwards is the shrinkage trap this
    project already met with Taubin at the capillary joins: measured, it
    took 300 Laplacian passes to get the wobble under control and they cost
    70% of the z range. Shaping first means there is no staircase to remove.

    build() and estimate() both come through here, so the polygon count the
    app shows cannot drift away from the mesh the export writes.
    """
    runs = strands(edges, eflow, n, eside)
    node_rw = np.zeros(n)
    prepared = []
    for si, (nodes, eids) in enumerate(runs):
        k = len(nodes)
        re = er[eids]
        rn = np.empty(k)
        rn[0], rn[-1] = re[0], re[-1]
        if k > 2:
            rn[1:-1] = np.maximum(re[:-1], re[1:])
        Rw = blend_radius(XY[nodes], world_r(rn), mp.taper_blend)
        if deg[nodes[-1]] == 1:
            Rw = taper_tip(XY[nodes], Rw, mp.tip_taper, mp.tip_taper_len)
        np.maximum.at(node_rw, nodes, Rw)
        prepared.append((nodes, eids, Rw, float(rn.max()), si))
    return runs, prepared, node_rw


def _sides_for(mp, rmx, rmin, span):
    """Ring vertex count for a strand.

    Three or more is a TUBE, and the count is held even, which is left over
    from the all-quad junction work. Two is a RIBBON, one flat strip of
    quads with no thickness. One is a POLYLINE, a chain of two-point
    polygons with no surface at all, which is what LightWave draws as an
    edge. Both of those are for the fine end of a dense network, where a
    tube's polygons are spent on something a pixel wide.

    The count used to be forced EVEN above 3, so asking for 3 gave you 4.
    That was there so an all-quad junction template would have something to
    line up with, and those junctions were built and rejected, so the reason
    went with them. Removed at Joe's word: what you ask for is now what you
    get, at both ends and in between.
    """
    t = (rmx - rmin) / span
    s = int(round(mp.sides_tip + (mp.sides_trunk - mp.sides_tip) * t))
    lo = max(1, min(int(mp.sides_tip), int(mp.sides_trunk)))
    hi = max(1, max(int(mp.sides_tip), int(mp.sides_trunk)))
    return int(min(hi, max(lo, s)))


def estimate(net, mp=None):
    """About how many points and polygons an export would come to.

    APPROXIMATE, and only in one way: the rings are spaced along the FLAT
    network, so relief in z, which lengthens a vessel slightly, is not
    counted. Everything else is the real code. Measured against real builds
    it is within a fraction of a percent; uv_check.py checks that, so if
    this ever drifts from build() the check says so.

    Returns (points, polygons).
    """
    mp = mp or MeshParams()
    pos2, edges, eflow, eside, murray, domain, roots = read(net)
    pos2, edges, eflow, eside, _emap = _subdivided(pos2, edges, eflow, eside,
                                                   murray, domain, mp)
    n = len(pos2)
    XY, W, rscale, _canvas = _place(pos2, domain, mp)
    er = eflow ** (1.0 / murray)
    rmin, rmax = float(er.min()), float(er.max())
    span = max(rmax - rmin, 1e-12)

    def world_r(r):
        return (mp.tip_r + (mp.trunk_r - mp.tip_r)
                * (r - rmin) / span) * rscale

    deg = np.bincount(edges.ravel(), minlength=n)
    junction = deg >= 3
    _runs, prepared, _rw = _prepare(XY, edges, eflow, er, world_r, deg, n,
                                    mp, eside if (_separating(mp, eside) and (
                                        XY.shape[1] == 2
                                        or hasattr(domain, "project")))
                                    else None)

    cap_rings = (mp.cap_rings if mp.cap_rings is not None
                 else CAP_RINGS.get(mp.cap, 1))
    pts = polys = 0
    for nodes, eids, Rw, rmx, _si in prepared:
        idx = _decimate(XY[nodes], junction[nodes],
                        _ring_gap(mp) * Rw)
        k = len(idx)
        if k < 2:
            continue
        sides = _sides_for(mp, rmx, rmin, span)
        if sides <= 2:
            # a ribbon or a polyline: no caps, and one strip of faces
            pts += k * sides
            polys += (k - 1)
            continue
        rings = k + 2 * cap_rings
        pts += rings * sides
        polys += (rings - 1) * sides
        if cap_rings > 0:
            pts += 2                      # the two apexes
            polys += 2 * sides            # the two fans
        elif mp.cap == "flat":
            polys += 2 * (sides - 2)      # two discs, as triangles
    if getattr(mp, "canvas", False):
        pts += 4
        polys += 1
    return int(pts), int(polys)


def _sketch_bands(mp, runs, eflow, n, depth, dmax, eside):
    """Which sketch colour each thing gets, 1 to sketch_colors.

    Returns (per_node, per_strand); exactly one of them is not None.
    Colour 0 is LightWave's "no colour" and is left unused, so a band index
    is always 1 or more.

    WHY NOT SIZE OR FLOW, which look like the obvious choices. A branching
    network is overwhelmingly twigs, so banding by vessel size puts almost
    everything in one colour. Measured over 13 bands on the test circle:
    radius left 5 of the 13 EMPTY and put 63.3% of the geometry in one, and
    log flow left 2 empty with 42.8% in one. Depth is the good one, which
    was Joe's suggestion: no empty bands, and the biggest holds 12.6%.

    | mode | biggest band | smallest | empty | ratio |
    |---|---|---|---|---|
    | depth | 12.6% | 2.3% | 0 | 5.5 |
    | depth_even | 13.1% | 5.3% | 0 | 2.5 |
    | limb | 11.2% | 5.7% | 0 | 2.0 |
    | vessel | 10.2% | 5.9% | 0 | 1.7 |
    """
    mode = mp.sketch
    ncol = max(1, int(mp.sketch_colors))
    if mode == "none":
        return None, None

    if mode in ("depth", "depth_even"):
        t = depth / max(dmax, 1e-12)
        if mode == "depth_even":
            # equal SHARE rather than equal width: every colour selects
            # about the same amount of model, at the cost of the bands no
            # longer being equal distances.
            q = np.quantile(t, np.linspace(0.0, 1.0, ncol + 1))
            b = np.clip(np.searchsorted(q, t, side="right") - 1, 0, ncol - 1)
        else:
            b = np.clip((t * ncol).astype(int), 0, ncol - 1)
        return b + 1, None

    S = len(runs)
    if mode == "vessel":
        return None, (np.arange(S) % ncol) + 1
    if mode == "side":
        # artery 1, vein 2, capillary 3. Three colours, but on a two-trunk
        # network it is the selection you actually want.
        out = np.empty(S, np.int64)
        for si, (_nd, e) in enumerate(runs):
            sf = int(np.bincount(eside[e], minlength=4).argmax())
            out[si] = {0: 1, 1: 2, 2: 3, 3: 1}.get(sf, 1)
        return None, out
    if mode == "limb":
        # contiguous slices of the branching tree, taken from the same
        # dendrogram order the tree UV uses, so a colour is a spatially
        # coherent set of limbs rather than a distance ring.
        import netgrow_uv as nu
        u, _par, _at = nu.columns(runs, eflow, n, "centre")
        return None, np.clip((u * ncol).astype(np.int64), 0, ncol - 1) + 1
    raise ValueError(f"unknown sketch mode {mode!r}")


# ----------------------------------------------------------------------
# Depth and v
# ----------------------------------------------------------------------
def _subtree_max(order, parent, seed):
    """Bottom-up maximum over each node's own subtree, in one pass. `order`
    lists nodes deepest first, so a child is always finished before its
    parent is reached."""
    out = seed.copy()
    par = parent.tolist()
    o = order.tolist()
    val = out.tolist()
    for x in o:
        p = par[x]
        if p >= 0 and val[x] > val[p]:
            val[p] = val[x]
    return np.array(val)


def _flow_v(P, edges, eside, roots, n, gap=0.02, even=True):
    """v that runs the way the blood does, along every vessel, everywhere.

    Returns an (n, 2) array: column 0 is the value a vessel uses on its
    ARTERIAL or capillary side, column 1 on its VENOUS side. Most nodes have
    the same number in both. The ones that do not are the capillary joins,
    and they are the whole problem.

    WHY ONE NUMBER PER NODE CANNOT WORK, which took two wrong answers to
    see. All v has to do is climb along every edge in the direction the
    blood moves, and it is tempting to say the flow graph is a DAG, out
    along the artery, across the capillary, in along the vein, no way back,
    and every DAG admits such a potential. But the two trees SHARE their tip
    nodes: 642 of 5,306 on the test network sit on both. A shared node is
    one point that is simultaneously a place in the artery and a place in
    the vein, and orienting every edge by flow then really does close loops
    (measured: one, of three nodes). No single value per node can climb
    along every edge of a graph with a loop in it. That is the obstruction,
    and it is not about depths failing to agree, which is what an earlier
    round claimed.

    A join can also land in the MIDDLE of a vessel rather than at a tip,
    which `tip_toll` reduces but does not abolish, and on either tree.
    Measured, 41 venous edges ran the wrong way under a scheme that treated
    every shared node as arterial.

    THE FIX. Split each shared node in two, an arterial copy and a venous
    copy, which the geometry costs nothing for because every strand already
    builds its own vertices and two tubes meeting at a join do not share a
    single one. Then the graph really is acyclic and the bands work:

        arterial   v = da
        capillary  v = Da + a slice of the gap, ordered by potential
        venous     v = Da + gap + (Dv - dv)

    da is distance from the arterial root ALONG ARTERIAL EDGES ONLY, dv the
    same venously. Each is a tree distance, so it grows by exactly the edge
    length, and both trees keep real distance: a stripe travels at constant
    physical speed everywhere. The one place anything is stretched is the
    handover itself, where a shallow join hands a low arterial v to a high
    venous one across a single capillary. That is at the very tips, on the
    shortest and finest vessels there are, which is the least visible place
    in a network for it to happen.

    WHERE THE UNEVENNESS GOES, which is a choice and not a fact. Constant
    speed everywhere AND no jump at the capillary cannot both hold: constant
    speed means v at a join is set by arterial depth alone from one side and
    by venous depth alone from the other, so the two agree only if every
    artery-to-vein route is the same length, which geometry does not oblige.
    Something has to give, and the only question is where you put it.

      even=False   real distance everywhere, and the whole discrepancy
                   lands on ONE segment at each join. Measured, arterial
                   depth at the joins runs from 0.07 to 1.00 of the
                   deepest, so a shallow join jumps by nearly half the
                   range in one step. Joe reports that as very visible,
                   and it is worse under displacement, where the jump is
                   geometry rather than colour.

      even=True    each path is normalised so that EVERY join sits at the
                   midpoint, `v = half * da / DA` with DA the arterial
                   depth of the deepest join below this vessel. 93% of
                   joins are true tips of both trees, and at those the jump
                   is now exactly zero. What is left is a smooth change of
                   SPEED from branch to branch, spread along whole vessels
                   where nothing steps, rather than concentrated in one
                   segment. This is the default.

    Even so, v still climbs: da grows downstream while DA can only shrink,
    so the ratio grows. The residual jumps are the 7% of joins that land in
    the MIDDLE of a vessel rather than at a tip, where the vessel running
    through pins v and the capillary cannot have it.

    With one root there is no vein and this is path length from it.
    """
    L = np.maximum(np.linalg.norm(P[edges[:, 0]] - P[edges[:, 1]], axis=1),
                   1e-12)

    def dist(mask, src):
        if not np.any(mask):
            return np.full(n, np.inf)
        e = edges[mask]
        g = coo_matrix((L[mask], (e[:, 0], e[:, 1])), shape=(n, n)).tocsr()
        return np.asarray(dijkstra(g, directed=False, indices=src), float)

    if len(roots) < 2:
        d = dist(np.ones(len(edges), bool), roots[0])
        d = np.where(np.isfinite(d), d, 0.0)
        d = d / max(float(d.max()), 1e-12)
        return np.stack([d, d], axis=1)

    da = dist(eside == 0, roots[0])
    dv = dist(eside == 1, roots[1])
    onA, onV = np.isfinite(da), np.isfinite(dv)
    Da = float(da[onA].max()) if onA.any() else 0.0
    Dv = float(dv[onV].max()) if onV.any() else 0.0
    G = max(gap * (Da + Dv), 1e-9)

    # anything on neither tree is a bed arcade or a capillary link. Order
    # those by the arteriovenous potential, which climbs from the arterial
    # end of an arc to the venous one, and squeeze them inside the gap so
    # they stay between the two trees.
    mid = np.full(n, Da + 0.5 * G)
    rest = ~onA & ~onV
    if rest.any():
        # How far along its own arc is this node? Distance to the nearest
        # ARTERIAL node against distance to the nearest VENOUS one, both
        # measured through the beds only. That is local to the arc, unlike
        # the potential taken from the two roots, which can route out
        # through a cross-link and come back non-monotone.
        g = coo_matrix((L, (edges[:, 0], edges[:, 1])), shape=(n, n)).tocsr()
        srcA = np.where(onA)[0]
        srcV = np.where(onV)[0]
        dA = dijkstra(g, directed=False, indices=srcA, min_only=True)
        dV = dijkstra(g, directed=False, indices=srcV, min_only=True)
        dA = np.where(np.isfinite(dA), dA, 0.0)
        dV = np.where(np.isfinite(dV), dV, 0.0)
        t = dA[rest] / np.maximum(dA[rest] + dV[rest], 1e-12)
        mid[rest] = Da + G * (0.05 + 0.90 * np.clip(t, 0.0, 1.0))

    if not even:
        art = np.where(onA, da, np.where(onV, Da + G + (Dv - dv), mid))
        ven = np.where(onV, Da + G + (Dv - dv), np.where(onA, da, mid))
        total = max(Da + G + Dv, 1e-12)
        return np.stack([art / total, ven / total], axis=1)

    # ---- evened: every join at the midpoint.
    # The gap is only needed when there are capillary VESSELS to put in it.
    # Where the two tips are welded into one point there is nothing to
    # span, and a gap there would be a jump for no reason.
    g2 = (gap if np.any(eside == 2) else 0.0) * 0.5
    half = 0.5 - g2

    def band(d, on, leaves):
        """half * d / D, with D the depth of the deepest LEAF below each
        node: the deepest place blood actually leaves this tree."""
        par = np.full(n, -1, np.int64)
        m = (eside == 0) if on is onA else (eside == 1)
        e = edges[m]
        deep = np.where(d[e[:, 0]] >= d[e[:, 1]], e[:, 0], e[:, 1])
        shal = np.where(d[e[:, 0]] >= d[e[:, 1]], e[:, 1], e[:, 0])
        par[deep] = shal
        dd = np.where(np.isfinite(d), d, -1.0)
        order = np.argsort(-dd)
        D = _subtree_max(order, par, np.where(leaves, dd, -1.0))
        # a branch with nowhere for blood to leave falls back to its own
        # deepest point, so it still runs the full band
        Dm = _subtree_max(order, par, dd)
        D = np.where(D > 0, D, Dm)
        return half * np.clip(dd / np.maximum(D, 1e-12), 0.0, 1.0)

    nonA = np.bincount(edges[eside != 0].ravel(), minlength=n)
    nonV = np.bincount(edges[eside != 1].ravel(), minlength=n)
    vA = band(da, onA, onA & (nonA > 0))
    vV = 1.0 - band(dv, onV, onV & (nonV > 0))

    midv = np.full(n, 0.5)
    if rest.any():
        midv[rest] = half + 2.0 * g2 * ((mid[rest] - (Da + G * 0.05))
                                        / max(G * 0.90, 1e-12))
    art = np.where(onA, vA, np.where(onV, vV, midv))
    ven = np.where(onV, vV, np.where(onA, vA, midv))
    return np.stack([np.clip(art, 0, 1), np.clip(ven, 0, 1)], axis=1)


def steady_mask(vv, seg_len, ref, lo=2.0, hi=6.0):
    """Per node: 1 where v moves at an ordinary rate, 0 where it jumps.

    WHAT THIS IS FOR. v climbs at real speed along both trees and hands over
    from artery to vein at each capillary in one step. That handover is
    forced: measured on the test network, the route from the arterial trunk
    through a join and out to the venous trunk varies from 2.20 to 4.51 in
    length, so a pulse arriving by a short route has to wait for one
    arriving by a long one, and a single number per vertex has nowhere to
    put that wait except in one step. It is not a defect in the field, it is
    the network having routes of different lengths.

    What CAN be done is say exactly where it happens, so a texture can be
    told to ignore it. Measured, outside the handovers the biggest step
    anywhere is 0.008 of the range, and 95.7% of the handovers sit on
    vessels under 2% of trunk radius. So the mask is 0 on a handful of
    capillary segments and 1 over essentially the whole network.

    Multiply a displacement by this and the jump stops displacing anything,
    while every vessel you can actually see is untouched. It works for
    colour too, as a mix.

    `ref` is the ordinary rate, the median of |dv|/length over the network.
    """
    rate = np.abs(np.diff(vv)) / np.maximum(seg_len, 1e-12)
    x = rate / max(ref, 1e-12)
    w = np.clip((hi - x) / max(hi - lo, 1e-12), 0.0, 1.0)
    out = np.ones(len(vv))
    out[:-1] = np.minimum(out[:-1], w)
    out[1:] = np.minimum(out[1:], w)
    return out


def v_along(vtex, nodes, eids, eside):
    """The v of each node of one strand, taking the arterial or the venous
    value at a capillary join.

    A node uses the VENOUS value only when every edge of the strand meeting
    it is venous. So a strand running artery, join, vein keeps the arterial
    value at the join itself and steps up on the venous edge just after it:
    the handover happens on the capillary, which is where it belongs.
    """
    if np.ndim(vtex) == 1:
        return vtex[nodes]
    if len(nodes) < 2 or not len(eids):
        return vtex[nodes, 0]
    sd = np.asarray(eside)[eids]
    left = np.concatenate([[-1], sd])
    right = np.concatenate([sd, [-1]])
    ven = ((left == 1) | (left == -1)) & ((right == 1) | (right == -1))
    return np.where(ven, vtex[nodes, 1], vtex[nodes, 0])


def depth_and_v(P, edges, roots, n, mode="auto", eside=None):
    """Path length from the nearest root, and the v texture coordinate.

    These are NOT the same question, and with two roots they part company.
    depth is "how far from the nearest root", which is what relief and the
    depth weight map want. v is "how far along the journey", and the journey
    runs artery, capillary, vein, so it ENDS at the venous root, where the
    distance to the nearest root is zero. Take v from depth with two roots
    and BOTH trunks sit at v = 0 with a ridge between them, so a texture
    animated along v converges and diverges in the middle of a vessel
    instead of at its tips. Joe found that in LightWave.

    The cure is the arteriovenous potential a - b, which is the same
    quantity the solver already uses to decide which way every lobule
    faces. Measured on 624 strands: v from depth turns round inside 357 of
    them, worst fall-back 0.674 of the range; from the potential, 65 and
    0.156, and the venous trunk lands at exactly 1.000. uv_check.py
    measures this, and it is what the "route" alternative is compared
    against.

    depth is returned in the units of P; v is always 0 to 1.
    """
    L = np.linalg.norm(P[edges[:, 0]] - P[edges[:, 1]], axis=1)
    g = coo_matrix((L, (edges[:, 0], edges[:, 1])), shape=(n, n)).tocsr()
    depth = dijkstra(g, directed=False, indices=roots, min_only=True)
    depth = np.where(np.isfinite(depth), depth, 0.0)

    if mode == "auto":
        # constant speed, NOT the evened variant. Measured, evening the
        # arrival moves the big steps off the capillaries and onto vessels
        # up to 38% of trunk size, where they are far more visible; with
        # constant speed 95.7% of them are on vessels under 2% and the
        # biggest step anywhere else is 0.008 of the range.
        mode = "flow" if len(roots) >= 2 else "root"
    if mode in ("pulse", "flow"):
        if eside is None:
            eside = np.full(len(edges), 3, int)
        return depth, _flow_v(P, edges, eside, roots, n,
                              even=(mode == "pulse"))
    if mode == "root" or len(roots) < 2:
        return depth, depth / max(float(depth.max()), 1e-12)

    ab = dijkstra(g, directed=False, indices=roots[:2])
    ab = np.where(np.isfinite(ab), ab, 0.0)
    a, b = ab[0], ab[1]
    if mode == "route":
        return depth, a / np.maximum(a + b, 1e-12)
    phi = a - b
    return depth, (phi - phi.min()) / max(float(np.ptp(phi)), 1e-12)


def grown_depth(P, edges, roots, n, eside=None, depth=None):
    """When every vessel DOWNSTREAM of each node has arrived.

    `depth` says when a point appears. This says when it has finished
    growing, which is a different question and the one a thickness needs:
    in the growth animation a vessel's radius follows the tips that have
    already grown BEHIND it, so it reaches full weight only once the last
    of them has landed. That moment is the largest depth anywhere below
    it, which is what this returns.

    The two together are the whole growth: reveal by `depth`, thicken
    between `depth` and this. At a tip the two are equal, because a tip
    carries its one unit of flow from the moment it exists; at the root
    this is dmax, because the trunk is not finished until the last twig
    is. Both are measured on the SAME graph and the same Dijkstra tree,
    so they cannot drift apart.

    ON ONE ROOT the shortest-path tree IS the flow tree, so "everything
    below" is exactly the vessels this one carries, and one walk does it.
    Returns a plain (n,) array.

    WITH AN ARTERY AND A VEIN it is not, and the obvious walk is wrong in
    a way that is worth writing down because it looks right. The
    capillaries join the two trees, so the graph has cycles, and the
    shortest route to the nearest root runs through a capillary into the
    OTHER tree wherever that is geometrically shorter. Measured on the
    circle at 624 strands, that walk told 703 of the thinnest 1% of
    vertices, nearly all of them capillaries, that they went on
    thickening for up to 0.81 of the animation, when a capillary is full
    size the moment it exists. Stopping at nodes where two sides meet got
    it to 0.57: better, and still a map that lies about most of its own
    capillaries.

    THE HONEST VERSION follows the FLOW and not the distance, one tree at
    a time. The roll-up runs over the ARTERIAL edges alone, rooted at the
    arterial root, and then over the VENOUS edges alone, rooted at the
    venous one. Each tree's capillary joins are then leaves of that tree,
    so they roll nothing up and come out at exactly their own depth,
    which is zero lag, which is the truth about a capillary.

    Measured on the circle at 194 lobules, in the bed join style where
    the capillary arcades are vessels of their own: the 6,984 arcade
    nodes are on NEITHER tree, and one walk over the whole graph lagged
    them by up to 0.943 of the animation where this lags them by exactly
    0. Every leaf of either tree, and every node not on a given tree,
    comes out at exactly 0 in that tree's column, which holds by
    construction rather than to a tolerance. uv_check.grown_tree_walk
    measures all of it, on BOTH kinds of two-tree network.

    What does NOT go to zero is the thinnest 1% of nodes by flow, which
    was the headline the item was written around: 0.936 by the old walk
    and 0.156 by this one. It should not go to zero. A join can land in
    the MIDDLE of a vessel rather than at its tip, which tip_toll
    reduces and does not abolish, so some thin nodes really do have
    vessel below them and a lag there is the truth and not a lie.

    The VALUE rolled up is `depth`, the reveal clock, not the per-tree
    distance. The pair is only usable if both halves are on one clock:
    "the last thing below me appears at the largest depth below me" is
    the statement a thickness needs, and it stays true even where that
    largest depth was reached from the other root.

    A node can be on both trees, so two trees return an (n, 2) array,
    column 0 arterial and column 1 venous, exactly like `_flow_v`. The
    caller picks per strand through `v_along`, which already knows that a
    node uses the venous value only when every edge of the strand meeting
    it is venous. That is the rule for a node on both, and it is not a new
    one: it is the rule the whole mesher already uses at a join.

    Returned in the units of P, like depth, so the caller divides by the
    same dmax and both maps share one clock.
    """
    L = np.linalg.norm(P[edges[:, 0]] - P[edges[:, 1]], axis=1)
    g = coo_matrix((L, (edges[:, 0], edges[:, 1])), shape=(n, n)).tocsr()
    if depth is None:
        depth = dijkstra(g, directed=False, indices=roots, min_only=True)
    depth = np.where(np.isfinite(np.asarray(depth, float)), depth, 0.0)

    def roll(mask, src):
        """Largest depth anywhere below each node, over one tree.

        Deepest first, so a node is only ever read after every one of its
        children has pushed its own answer up. That ordering is what makes
        one pass enough, and it is why this walks the PREDECESSORS rather
        than the edges: a shortest-path tree has no cycles even where the
        graph it came from does.
        """
        out = depth.copy()
        if not np.any(mask):
            return out
        e = edges[mask]
        sub = coo_matrix((L[mask], (e[:, 0], e[:, 1])), shape=(n, n)).tocsr()
        d, pred = dijkstra(sub, directed=False, indices=src,
                           return_predecessors=True)
        on = np.isfinite(d)
        # anything this tree does not reach keeps its own depth, which is
        # no lag: a bed arcade is full size as soon as it is there
        order = np.argsort(-np.where(on, d, -np.inf))[:int(on.sum())]
        for i in order:
            j = pred[i]
            if j >= 0 and out[i] > out[j]:
                out[j] = out[i]
        return out

    if len(roots) < 2 or eside is None:
        return roll(np.ones(len(edges), bool), roots[0])
    eside = np.asarray(eside)
    return np.stack([roll(eside == 0, roots[0]),
                     roll(eside == 1, roots[1])], axis=1)


def tree_depth(P, edges, roots, n, eside):
    """Path length along each tree from its OWN root, (n, 2): column 0
    arterial, column 1 venous, read per strand with `v_along` like `grown`.
    Feature request 48, 28 September 2026.

    WHY. `depth` is path length from the NEAREST root over the whole
    graph, capillaries included. On Joe's spiral_1_v009 that measured 91%
    of the arterial nodes from the VEIN's trunk, so the furthest tenth of
    the arteries came out at 0.20 and appeared at the start of his
    LightWave animation, while arteries half way out came out at 0.74. He
    asked for each tree to run from its own trunk to its own furthest
    tips, and to keep the old map as well, so this is a second map and not
    a change to the first.

    THE CAPILLARIES, by his rule. Each side of a capillary takes its own
    tree's value. A JOIN, a node where exactly one arterial and one venous
    edge meet and nothing else, takes the lower of the two, so a
    capillary closes from whichever side reaches it first. In the Bed
    style the arcades are on NEITHER tree; each arcade node takes the
    earliest arrival along the arcade from either end, which is the same
    rule carried along a path: a super source joined to every arcade end
    at that end's own depth, and one Dijkstra over the arcade edges.

    One clock for both trees, at Joe's choice: the caller divides both
    columns by the larger of the two trees' furthest routes, so the trees
    grow at the same speed and the shorter one finishes early.
    """
    P = np.asarray(P, float)
    edges = np.asarray(edges, np.int64)
    eside = np.asarray(eside)
    L = np.linalg.norm(P[edges[:, 0]] - P[edges[:, 1]], axis=1)
    out = np.full((n, 2), np.inf)
    for s in (0, 1):
        m = eside == s
        if m.any():
            g = coo_matrix((L[m], (edges[m, 0], edges[m, 1])),
                           shape=(n, n)).tocsr()
            out[:, s] = dijkstra(g, directed=False, indices=roots[s])
    fin = np.isfinite(out)
    degA = np.bincount(edges[eside == 0].ravel(), minlength=n)
    degV = np.bincount(edges[eside == 1].ravel(), minlength=n)
    cap = (eside != 0) & (eside != 1)
    degC = np.bincount(edges[cap].ravel(), minlength=n)
    join = (degA == 1) & (degV == 1) & (degC == 0) & fin.all(axis=1)
    if join.any():
        low = out[join].min(axis=1)
        out[join, 0] = low
        out[join, 1] = low
    if cap.any():
        seed = np.where(fin, out, np.inf).min(axis=1)
        ends = np.unique(edges[cap].ravel())
        ends = ends[np.isfinite(seed[ends])]
        if len(ends):
            # node n is the super source. A weight of exactly 0 would be
            # a missing edge to a sparse matrix, hence the floor.
            rows = np.concatenate([edges[cap, 0], np.full(len(ends), n)])
            cols = np.concatenate([edges[cap, 1], ends])
            wts = np.concatenate([L[cap], np.maximum(seed[ends], 1e-12)])
            g = coo_matrix((wts, (rows, cols)),
                           shape=(n + 1, n + 1)).tocsr()
            dc = dijkstra(g, directed=False, indices=n)[:n]
            neither = ~fin.any(axis=1) & np.isfinite(dc)
            out[neither, 0] = dc[neither]
            out[neither, 1] = dc[neither]
    return np.where(np.isfinite(out), out, 0.0)


def node_v(net, mp=None):
    """The v the mesher will give every node of `net`. One line, so nothing
    else has to reimplement it and drift."""
    mp = mp or MeshParams()
    pos2, edges, eflow, eside, murray, domain, roots = read(net)
    v = depth_and_v(pos2, edges, roots, len(pos2), mp.v_mode, eside)[1]
    # one number per node, for drawing and for checks. At a capillary join
    # this is the ARTERIAL of the two; the mesh itself keeps both.
    return v[:, 0] if np.ndim(v) == 2 else v


# ----------------------------------------------------------------------
# The mesh
# ----------------------------------------------------------------------
class Mesh:
    """Positions, normals, UVs, quads and triangles, tagged by surface, plus
    a named scalar or colour per point. OBJ can only use the positions,
    normals and UVs; the rest is what the LWO writer turns into vertex maps
    and vertex colours."""

    def __init__(self):
        # True when the points are in a SOURCE MESH's own world units
        # rather than centred on an artboard. The LWO writer needs to know:
        # it negates z by default so a network with no external reference
        # matches what LightWave's OBJ importer produces, and doing that to
        # a network grown inside a LightWave mesh mirrors it away from the
        # organ it was fitted to. Joe found exactly that in Modeller.
        self.world = False
        self.V, self.N, self.T = [], [], []
        self.T2 = []                      # optional second UV set, same
                                          # indexing as T. None when unused.
        self.T3 = []                      # optional third, the alternate
                                          # tree map. Same indexing again.
        self.quads, self.qs = [], []      # (q,4) vertex ids, (q,4) uv ids
        self.tris, self.ts = [], []
        self.lines, self.ls = [], []      # two-point polygons, from sides=1
        self.quad_surf, self.tri_surf, self.line_surf = [], [], []
        self.ribbons = 0                  # strands drawn as flat strips
        self.morphs = {}                  # endomorph name -> (n,3) delta
        self.surf_names = None            # overrides SURF_NAMES when a
                                          # mesh was forced onto one named
                                          # surface by MeshParams.surface
        self.attr = {}
        self.nv, self.nt = 0, 0

    def add(self, V, N, T, quads, quv, tris, tuv, vattr, T2=None, T3=None,
            lines=None, luv=None, surf=0):
        self.V.append(V)
        self.N.append(N)
        self.T.append(T)
        if T2 is not None:
            self.T2.append(T2)
        if T3 is not None:
            self.T3.append(T3)
        for k, v in vattr.items():
            self.attr.setdefault(k, []).append(v)
        if len(quads):
            self.quads.append(quads + self.nv)
            self.qs.append(quv + self.nt)
            self.quad_surf.append(np.full(len(quads), surf, np.int64))
        if len(tris):
            self.tris.append(tris + self.nv)
            self.ts.append(tuv + self.nt)
            self.tri_surf.append(np.full(len(tris), surf, np.int64))
        if lines is not None and len(lines):
            self.lines.append(lines + self.nv)
            self.ls.append(luv + self.nt)
            self.line_surf.append(np.full(len(lines), surf, np.int64))
        self.nv += len(V)
        self.nt += len(T)

    def finish(self):
        def cat(a, w):
            return np.concatenate(a) if a else np.zeros((0, w))
        self.V = cat(self.V, 3)
        self.N = cat(self.N, 3)
        self.T = cat(self.T, 2)
        # A second UV set has to index exactly the same UV vertices as the
        # first, so a partly filled list is dropped rather than silently
        # misindexed.
        self.T2 = np.concatenate(self.T2) if self.T2 else None
        if self.T2 is not None and len(self.T2) != len(self.T):
            self.T2 = None
        self.T3 = np.concatenate(self.T3) if self.T3 else None
        if self.T3 is not None and len(self.T3) != len(self.T):
            self.T3 = None
        self.quads = cat(self.quads, 4).astype(np.int64)
        self.qs = cat(self.qs, 4).astype(np.int64)
        self.tris = cat(self.tris, 3).astype(np.int64)
        self.ts = cat(self.ts, 3).astype(np.int64)
        self.lines = cat(self.lines, 2).astype(np.int64)
        self.ls = cat(self.ls, 2).astype(np.int64)
        self.quad_surf = (np.concatenate(self.quad_surf) if self.quad_surf
                          else np.zeros(0, np.int64))
        self.tri_surf = (np.concatenate(self.tri_surf) if self.tri_surf
                         else np.zeros(0, np.int64))
        self.line_surf = (np.concatenate(self.line_surf) if self.line_surf
                          else np.zeros(0, np.int64))
        self.attr = {k: np.concatenate(v) for k, v in self.attr.items()}
        return self

    def surfaces(self):
        both = [a for a in (self.quad_surf, self.tri_surf, self.line_surf)
                if len(a)]
        return np.unique(np.concatenate(both)) if both else np.zeros(0, np.int64)

    def stats(self):
        extra = ""
        if len(self.lines):
            extra += f", {len(self.lines):,} two-point"
        if self.ribbons:
            extra += f", {self.ribbons:,} ribbons"
        return (f"{len(self.V):,} points, {len(self.quads):,} quads, "
                f"{len(self.tris):,} triangles{extra}, "
                f"{len(self.surfaces())} surfaces")


def _tube(P, R, sides, attrs, cap, cap_rings, seam, band=None):
    """One strand. P (k,3) centres, R (k,) radii, attrs a dict of per-node
    values carried out to every ring vertex; attrs["v"] is also the v texture
    coordinate. Returns arrays ready for Mesh.add.

    `band`, if given, is a (k,2) low and high u per node for a SECOND UV set:
    the whole circumference is squeezed into that span instead of running
    0 to 1, which is what puts a vessel on its own column in the tree
    layout. v is the same in both."""
    T = tangents(P)
    N = transport(T, seam)
    B = np.cross(T, N)
    if sides <= 2:
        return _strip(P, R, sides, attrs, T, N, B, band)
    rounded = cap_rings > 0

    def ext(a):
        """Carry a per-node value over the cap rings at each end."""
        if not rounded:
            return a
        return np.concatenate([np.repeat(a[:1], cap_rings, axis=0), a,
                               np.repeat(a[-1:], cap_rings, axis=0)])

    head_apex = tail_apex = None
    if rounded:
        th = (np.arange(1, cap_rings + 1) / (cap_rings + 1.0)) * (np.pi / 2)
        C = np.concatenate([P[0] - np.sin(th[::-1])[:, None] * R[0] * T[0],
                            P,
                            P[-1] + np.sin(th)[:, None] * R[-1] * T[-1]])
        Rr = np.concatenate([R[0] * np.cos(th[::-1]), R, R[-1] * np.cos(th)])
        head_apex = P[0] - R[0] * T[0]
        tail_apex = P[-1] + R[-1] * T[-1]
    else:
        C, Rr = P, R
    Nn, Bb, Tt = ext(N), ext(B), ext(T)
    A = {k: ext(v) for k, v in attrs.items()}
    k, n = len(C), sides

    a = 2 * np.pi * np.arange(n) / n
    radial = (np.cos(a)[None, :, None] * Nn[:, None, :]
              + np.sin(a)[None, :, None] * Bb[:, None, :])
    V = (C[:, None, :] + Rr[:, None, None] * radial).reshape(-1, 3)

    # A cap ring's surface leans toward the axis, so its normal is the radial
    # direction tilted along the tangent by the cap angle.
    lean = np.zeros(k)
    if rounded:
        th = (np.arange(1, cap_rings + 1) / (cap_rings + 1.0)) * (np.pi / 2)
        lean[:cap_rings] = -th[::-1]
        lean[k - cap_rings:] = th
    Nv = (np.cos(lean)[:, None, None] * radial
          + np.sin(lean)[:, None, None] * Tt[:, None, :])
    Nv = (Nv / np.maximum(np.linalg.norm(Nv, axis=2, keepdims=True), 1e-12)
          ).reshape(-1, 3)

    va = {key: np.repeat(v, n, axis=0) for key, v in A.items()}

    # UVs carry one extra column so the seam has u = 1 as well as u = 0
    uu = np.arange(n + 1) / n
    UV = np.stack(np.broadcast_arrays(uu[None, :], A["v"][:, None]),
                  axis=-1).reshape(-1, 2)

    UV2 = UV3 = None
    if band is not None:
        bb = ext(np.asarray(band, float))
        u2 = bb[:, 0][:, None] + (bb[:, 1] - bb[:, 0])[:, None] * uu[None, :]
        UV2 = np.stack(np.broadcast_arrays(u2, A["v"][:, None]),
                       axis=-1).reshape(-1, 2)
        if "v_alt" in A:
            UV3 = np.stack(np.broadcast_arrays(u2, A["v_alt"][:, None]),
                           axis=-1).reshape(-1, 2)

    j = np.arange(n)
    j1 = (j + 1) % n
    i = np.arange(k - 1)
    q = np.stack([(i[:, None] * n + j[None, :]),
                  (i[:, None] * n + j1[None, :]),
                  ((i[:, None] + 1) * n + j1[None, :]),
                  ((i[:, None] + 1) * n + j[None, :])], axis=-1).reshape(-1, 4)
    m = n + 1
    qt = np.stack([(i[:, None] * m + j[None, :]),
                   (i[:, None] * m + j[None, :] + 1),
                   ((i[:, None] + 1) * m + j[None, :] + 1),
                   ((i[:, None] + 1) * m + j[None, :])], axis=-1).reshape(-1, 4)

    tris = np.zeros((0, 3), np.int64)
    tt = np.zeros((0, 3), np.int64)
    if rounded:
        hi, ti_ = len(V), len(UV)
        V = np.vstack([V, head_apex, tail_apex])
        Nv = np.vstack([Nv, -Tt[0], Tt[-1]])
        UV = np.vstack([UV, [0.5, A["v"][0]], [0.5, A["v"][-1]]])
        if UV2 is not None:
            UV2 = np.vstack([UV2, [bb[0].mean(), A["v"][0]],
                             [bb[-1].mean(), A["v"][-1]]])
        if UV3 is not None:
            UV3 = np.vstack([UV3, [bb[0].mean(), A["v_alt"][0]],
                             [bb[-1].mean(), A["v_alt"][-1]]])
        for key, v in A.items():
            va[key] = np.concatenate([va[key], v[:1], v[-1:]])
        # each fan is the ring quad with one edge collapsed onto the apex, so
        # the winding is the same and the normals stay outward
        head = np.stack([np.full(n, hi), j1, j], axis=-1)
        headt = np.stack([np.full(n, ti_), j + 1, j], axis=-1)
        base, baset = (k - 1) * n, (k - 1) * m
        tail = np.stack([base + j, base + j1, np.full(n, hi + 1)], axis=-1)
        tailt = np.stack([baset + j, baset + j + 1, np.full(n, ti_ + 1)],
                         axis=-1)
        tris = np.vstack([head, tail]).astype(np.int64)
        tt = np.vstack([headt, tailt]).astype(np.int64)
    elif cap == "flat":
        r0, rk = np.arange(n), (k - 1) * n + np.arange(n)
        r0t, rkt = np.arange(n), (k - 1) * m + np.arange(n)
        tris = np.vstack([
            np.stack([np.full(n - 2, r0[0]), r0[2:], r0[1:-1]], axis=-1),
            np.stack([np.full(n - 2, rk[0]), rk[1:-1], rk[2:]], axis=-1)]
        ).astype(np.int64)
        tt = np.vstack([
            np.stack([np.full(n - 2, r0t[0]), r0t[2:], r0t[1:-1]], axis=-1),
            np.stack([np.full(n - 2, rkt[0]), rkt[1:-1], rkt[2:]], axis=-1)]
        ).astype(np.int64)

    return (V, Nv, UV, q.astype(np.int64), qt.astype(np.int64), tris, tt,
            va, UV2, UV3, np.zeros((0, 2), np.int64),
            np.zeros((0, 2), np.int64))


def _strip(P, R, sides, attrs, T, N, B, band):
    """A vessel with no tube: sides = 2 gives a flat RIBBON, one strip of
    quads across the vessel's own width, and sides = 1 gives a POLYLINE of
    two-point polygons down its centre.

    Neither is a closed surface, so neither is capped: there is nothing to
    close. A ribbon has no inside, so the surfaces it lands on are written
    double sided; a polyline has no surface at all and takes its width from
    LightWave's per-object edge setting, which is exactly why the mesher
    builds tubes for everything else.

    The frame is the same rotation-minimising frame a tube uses, so a
    ribbon does not spin along the vessel and a network mixing tubes,
    ribbons and lines has them all seeded the same way.
    """
    k = len(P)
    A = attrs
    if sides == 1:
        V = P.copy()
        Nv = B.copy()
        va = {key: np.asarray(v).copy() for key, v in A.items()}
        u = 0.5 if band is None else 0.5 * (band[:, 0] + band[:, 1])
        UV = np.stack(np.broadcast_arrays(np.full(k, 0.5), A["v"]), axis=-1)
        UV2 = (None if band is None else
               np.stack(np.broadcast_arrays(u, A["v"]), axis=-1))
        i = np.arange(k - 1)
        seg = np.stack([i, i + 1], axis=-1).astype(np.int64)
        empty4 = np.zeros((0, 4), np.int64)
        empty3 = np.zeros((0, 3), np.int64)
        UV3 = (None if (band is None or "v_alt" not in A) else
               np.stack(np.broadcast_arrays(u, A["v_alt"]), axis=-1))
        return (V, Nv, UV, empty4, empty4, empty3, empty3, va, UV2, UV3,
                seg, seg.copy())

    # ---- sides == 2, a ribbon. Vertex 0 is at +N, vertex 1 at -N, which
    # is where a tube's first two of an even ring would sit, so the seam
    # side agrees with the tubes around it.
    off = R[:, None] * N
    V = np.empty((2 * k, 3))
    V[0::2] = P + off
    V[1::2] = P - off
    Nv = np.repeat(B, 2, axis=0)
    va = {key: np.repeat(np.asarray(v), 2, axis=0) for key, v in A.items()}
    uu = np.array([0.0, 1.0])
    UV = np.stack(np.broadcast_arrays(uu[None, :], A["v"][:, None]),
                  axis=-1).reshape(-1, 2)
    UV2 = UV3 = None
    if band is not None:
        u2 = band[:, 0][:, None] + (band[:, 1] - band[:, 0])[:, None] * uu[None, :]
        UV2 = np.stack(np.broadcast_arrays(u2, A["v"][:, None]),
                       axis=-1).reshape(-1, 2)
        if "v_alt" in A:
            UV3 = np.stack(np.broadcast_arrays(u2, A["v_alt"][:, None]),
                           axis=-1).reshape(-1, 2)
    i = np.arange(k - 1)
    q = np.stack([2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2],
                 axis=-1).astype(np.int64)
    empty3 = np.zeros((0, 3), np.int64)
    empty2 = np.zeros((0, 2), np.int64)
    return (V, Nv, UV, q, q.copy(), empty3, empty3, va, UV2, UV3,
            empty2, empty2)


# ----------------------------------------------------------------------
# Top level
# ----------------------------------------------------------------------
def build(net, mp=None):
    """Network or JoinedNetwork -> Mesh."""
    mp = mp or MeshParams()
    pos2, edges, eflow, eside, murray, domain, roots = read(net)
    # More rings along each vessel, on a smooth curve through the nodes the
    # solver found. Off by default and then this returns its arguments
    # unchanged, so every existing export is byte for byte what it was.
    pos2, edges, eflow, eside, emap = _subdivided(pos2, edges, eflow, eside,
                                                  murray, domain, mp)
    n = len(pos2)

    # ---- world scale
    XY, W, rscale, canvas_rect = _place(pos2, domain, mp)
    flat = XY.shape[1] == 2

    if not len(edges):
        # Those two controls are usually NOT the cause, and this line sent
        # Joe to them anyway. The engine already works out why a trunk
        # reached nothing (`netgrow.trunk_cut_off`, and since 20 September
        # 2026 a root pinched on a point or in a crack as well) and leaves
        # the sentence on the network as `why_empty`, which is what the
        # app's own status line quotes. Quote it here too, and fall back to
        # naming the density only when there is nothing better to say.
        why = getattr(net, "why_empty", "")
        raise ValueError(
            "there is nothing to mesh: the network came out with a root "
            "and no branches. " + (
                f"The reason is that {why}" if why else
                "Raise the terminal count, or lower the detail ratio, so "
                "the routing lattice has points to reach."))

    want_morph = bool(mp.morph_scale) or uniform_morph_on(mp)

    # ---- radius, by the same linear map the 2D preview uses
    er = eflow ** (1.0 / murray)
    rmin, rmax = float(er.min()), float(er.max())
    span = max(rmax - rmin, 1e-12)

    def world_r(r):
        return (mp.tip_r + (mp.trunk_r - mp.tip_r)
                * (r - rmin) / span) * rscale

    # ---- path length from the root, in metres, and the v coordinate
    depth, vtex = depth_and_v(XY, edges, roots, n, mp.v_mode, eside)
    vtex_alt = None
    if mp.uv_tree and mp.uv_tree_alt:
        vtex_alt = depth_and_v(XY, edges, roots, n, mp.uv_tree_alt, eside)[1]
    dmax = max(float(depth.max()), 1e-12)
    # Both kinds now, since 21 September 2026. With two trees the roll-up
    # runs over each tree's own edges, so the capillary joins are leaves
    # of both and come out at no lag; see grown_depth. It is handed the
    # SAME depth array the reveal uses, because the pair is only usable
    # if both halves share one clock.
    grown = (grown_depth(XY, edges, roots, n, eside=eside, depth=depth)
             if mp.grown else None)
    # Request 48: the same pair measured along each tree from its OWN
    # trunk. A second pair of maps and not a change to the first, at Joe's
    # word, so depth and grown above are computed exactly as before. With
    # one root there is one tree and these ARE depth and grown, taken
    # from the same arrays so they agree to the last bit.
    tree_d = tree_g = None
    tmax = dmax
    if getattr(mp, "tree_maps", False):
        if len(roots) >= 2 and eside is not None:
            tree_d = tree_depth(XY, edges, roots, n, eside)
            # each column rolled over its own tree, from its own depth,
            # so the pair shares one clock exactly as depth and grown do
            tree_g = np.stack(
                [grown_depth(XY, edges, roots, n, eside=eside,
                             depth=tree_d[:, s])[:, s] for s in (0, 1)],
                axis=1)
            # one clock for both trees: they grow at the same speed
            tmax = max(float(tree_d.max()), 1e-12)
        else:
            tree_d = depth
            tree_g = (grown if grown is not None else
                      grown_depth(XY, edges, roots, n, eside=eside,
                                  depth=depth))

    node_flow = np.zeros(n)
    np.maximum.at(node_flow, edges[:, 0], eflow)
    np.maximum.at(node_flow, edges[:, 1], eflow)

    deg = np.bincount(edges.ravel(), minlength=n)
    junction = deg >= 3
    two_sided = len(np.unique(eside)) > 1

    # ---- strands, and the shaped radius along each
    #
    # The shaping happens BEFORE z, and z is then read off the shaped radius
    # rather than the raw one. Raw Murray radius is constant along a run and
    # steps at every junction, so z taken from it is a staircase, and the
    # obvious cure of smoothing z afterwards is the shrinkage trap this
    # project already met with Taubin at the capillary joins: measured, it
    # took 300 Laplacian passes to get the wobble under control and they cost
    # 70% of the z range. Shaping first means there is no staircase to remove.
    separating = _separating(mp, eside) and (flat or hasattr(domain,
                                                             "project"))
    runs, prepared, node_rw = _prepare(XY, edges, eflow, er, world_r, deg,
                                       n, mp, eside if separating else None)

    # ---- z
    #
    # Only for a flat network. `z_radius` and the rest exist to fake depth
    # in a picture that has none: they reproduce in 3D the overlap the 2D
    # render gets by drawing thick vessels last. A network grown in a mesh
    # HAS depth, the real kind, and adding any of this on top would shove
    # it out through the wall of the organ it was just fitted to.
    if not flat:
        P3 = XY
    else:
        P3 = None
        z = np.zeros(n)
        rspan = max(mp.trunk_r - mp.tip_r, 1e-12)
        if mp.z_radius:
            z += mp.z_radius * mp.size * ((node_rw - mp.tip_r) / rspan)
        if mp.z_depth:
            z += mp.z_depth * mp.size * (depth / dmax)
        if mp.z_noise:
            rng = np.random.default_rng(mp.seed + 991)
            z += mp.z_noise * mp.size * ng.noise_field(
                pos2, rng, scale=mp.z_noise_scale * W)
        if mp.z_image:
            h = _sample_image(mp.z_image, pos2, domain)
            z += mp.z_image_amount * mp.size * (h - h.mean())
        if mp.z_blend > 0 and z.any():
            # Thickest strand wins, and that is the whole trick. A junction node
            # sits on two strands: the vessel running through it, and the branch
            # starting there. Averaging the two puts the junction back where the
            # raw stepped z was, because a side branch is short (median 3 nodes)
            # and smooths to nothing, so the limb comes out as beads with a pinch
            # at every attachment. Writing in order of size lets the vessel that
            # actually runs through the node set its depth.
            zb = z.copy()
            for nodes, _e, Rw, _r, _s in sorted(prepared, key=lambda q: q[3]):
                zb[nodes] = gauss_along(XY[nodes], z[nodes], mp.z_blend * Rw)
            z = zb
        if mp.z_smooth > 0 and z.any():
            d = deg.astype(float)
            d[d == 0] = 1.0
            for _ in range(int(mp.z_smooth)):
                acc = np.zeros(n)
                np.add.at(acc, edges[:, 0], z[edges[:, 1]])
                np.add.at(acc, edges[:, 1], z[edges[:, 0]])
                z = 0.5 * z + 0.5 * (acc / d)

        P3 = np.column_stack([XY, z])

    # ---- where an artery and a vein cross, the smaller passes over or
    # under the larger (request 21). AFTER the relief, so it measures the
    # vessels where they will really be and a crossing the relief already
    # cleared is left alone. Only where there is an "up" to move along: the
    # plane, or a skin. A network grown INSIDE a volume has none, and its
    # vessels can already pass each other in depth.
    P3u = P3
    lift = None
    if (mp.weave != "off" and two_sided
            and (flat or hasattr(domain, "project"))):
        lift = _weave(P3, edges, eside, prepared, flat, domain, mp)
        P3 = lift["P3"]

    # ---- separate arteries and veins into two layers (netgrow_separate).
    # A height per node PER TREE, read per strand as the tubes are swept,
    # because a point can be on an artery and a vein at once. Only where
    # there is an "up": the plane, or a skin. AFTER the relief, which it
    # adds to, and never with the weave, which it replaces.
    sep_z = sep_up = None
    if separating and lift is None:
        import netgrow_separate as ns
        sep_z = ns.heights(P3, edges, eside, roots, prepared,
                           mp.separate_gap * rscale,
                           mode=mp.separate, ease=mp.separate_ease)
        if mp.separate_outside == "veins":
            sep_z = -sep_z
        sep_up = ns.up(P3, flat, domain)

    # ---- where the UV seam goes
    #
    # A tube's seam has to lie somewhere on its circumference, and it ends up
    # wherever the frame started. Seeding every frame from one world axis
    # makes them agree, but only if the vessels do not RUN along that axis,
    # because there the projection collapses. Which axis is safe depends on
    # the network: flat, no vessel travels in z, so z is perfect; with depth
    # by size, 86% of strands start out steeper than 30 degrees out of plane,
    # because a side branch plunges from its parent's depth to its own, and z
    # becomes the worst choice of the three. Measured agreement between
    # strand seams, flat then with relief: z 1.00 / 0.50, x 0.59 / 0.90,
    # y 0.68 / 0.91. So the axis is picked from the network instead of fixed.
    seam = mp.seam_dir
    if seam is None:
        # Judge the axis on each strand's FIRST direction, not on every edge.
        # The seam is set where the frame starts and nowhere else, and it is
        # exactly the opening segments that are steep, so averaging over all
        # edges hides them in the long in-plane runs and picks z again.
        # (From the centreline BEFORE any crossing is lifted, so turning
        # the weave on does not move every seam in the object.)
        d = np.array([P3u[nd[1]] - P3u[nd[0]] for nd, _e in runs if len(nd) > 1])
        d = d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-12)
        seam = -np.eye(3)[int(np.argmin(np.abs(d).mean(0)))]

    # ---- the second, tree shaped UV set. One column of u per strand, v
    # unchanged. netgrow_uv is imported only when it is asked for, so the
    # mesher has no new dependency when it is off.
    ucol = upar = None
    half = 0.0
    if mp.uv_tree:
        import netgrow_uv as nu
        ucol, upar, _uat = nu.columns(runs, eflow, n, mp.tree_order,
                                      eside if mp.tree_sides else None)
        half = 0.5 * mp.tree_width / max(len(runs), 1)

    sk_node, sk_strand = _sketch_bands(mp, runs, eflow, n, depth, dmax,
                                       eside)

    # the ordinary rate at which v moves, for the steady mask below
    XY3 = XY
    rates = []
    for nodes, eids, _Rw, _rmx, _si in prepared:
        vv = v_along(vtex, nodes, eids, eside)
        sl = np.linalg.norm(np.diff(XY3[nodes], axis=0), axis=1)
        rates.append(np.abs(np.diff(vv)) / np.maximum(sl, 1e-12))
    v_ref = float(np.median(np.concatenate(rates))) if rates else 1.0

    # ---- vertex colours, reusing the 2D logic so the object matches the
    # picture rather than approximating it
    rgb_e = _edge_colours(net, mp, eflow, murray, depth, edges, n, eside,
                          emap)
    # Only where there are two trees; on a single trunk it would be the
    # same 100% everywhere that "side" was.
    fade_n = (side_fade(XY, edges, eflow, eside, murray, mp.blend_span,
                        roots)
              if mp.side_fade and two_sided else None)

    # ---- tubes
    cap_rings = (mp.cap_rings if mp.cap_rings is not None
                 else CAP_RINGS.get(mp.cap, 1))
    cap_r = world_r(rmin * mp.cap_size)
    mesh = Mesh()
    for nodes, eids, Rw, rmx, si in prepared:
        Pw = P3[nodes].copy()
        if sep_z is not None:
            Pw += (v_along(sep_z, nodes, eids, eside)[:, None]
                   * sep_up[nodes])
        if mp.insert and junction[nodes[0]]:
            d = Pw[1] - Pw[0]
            nd = np.linalg.norm(d)
            if nd > 1e-12:
                Pw[0] = Pw[0] + (d / nd) * mp.insert * node_rw[nodes[0]]

        # A lifted vessel keeps every node it has, so a bump is not thinned
        # away by the decimator, and a strand can take the lift's extra
        # points between two neighbours that are both still there.
        keep = junction[nodes] if lift is None else (junction[nodes]
                                                     | lift["keep"][nodes])
        idx = _decimate(Pw, keep, _ring_gap(mp) * Rw)
        Pq, Rq = Pw[idx], Rw[idx]
        if len(Pq) < 2:
            continue

        sides = _sides_for(mp, rmx, rmin, span)

        # surface: capillary by size, the way the 2D colour fade is keyed
        sf = int(np.bincount(eside[eids], minlength=4).argmax())
        if Rw.max() <= cap_r and sf in (0, 1, 2):
            sf = 2
        if mp.surface:
            sf = 5                # one named surface for the whole mesh

        # Weight maps are read in LightWave as percentages, so they are
        # written as 0 to 1 and not in metres: radius in metres showed up as
        # 1.5% on a trunk, which is true and useless. side is the exception,
        # and is Joe's suggestion: +1 arterial, -1 venous, 0 capillary. That
        # is better than 0/1/2 because it is a signed axis rather than three
        # labels, so a gradient reads straight off it, and it happens to be
        # the sign of the arteriovenous potential the solver already uses.
        # "size" used to be here as well, (R - tip_r) / (trunk_r - tip_r)
        # clipped to 0..1. It was dropped: it is the same map as "radius"
        # put through a straight line, measured departure 4e-13, and the
        # clip threw information away on 49.4% of the points, every one of
        # the tapered tips, where radius still varies. Two names for one
        # thing, and the worse of the two was the one that lost data.
        vfull = v_along(vtex, nodes, eids, eside)
        attrs = {"v": vfull[idx],
                 # against the trunk's radius IN THE SAME UNITS. A network
                 # grown in a mesh keeps that mesh's world units, so the
                 # radii were scaled by rscale on the way in and the thing
                 # they are quoted against has to be scaled too, or this
                 # map runs to 20 instead of to 1. Every weight map here is
                 # a fraction, because LightWave shows them as percentages.
                 "radius": Rq / max(mp.trunk_r * rscale, 1e-12),
                 "flow": node_flow[nodes][idx] / max(float(eflow.max()), 1e-12),
                 "depth": depth[nodes][idx] / dmax}
        if grown is not None:
            # the same dmax as depth on purpose: the pair is only usable
            # if both are on one clock. Through v_along, because with two
            # trees grown is (n, 2) and a node on both takes its answer
            # from the side the strand is actually on. On one trunk it is
            # a plain (n,) array and v_along passes it straight through.
            attrs["grown"] = v_along(grown, nodes, eids, eside)[idx] / dmax
        if tree_d is not None:
            # per strand, like grown: a node on both trees takes its value
            # from the side the strand is on
            attrs["tree_depth"] = (v_along(tree_d, nodes, eids, eside)[idx]
                                   / tmax)
            attrs["tree_grown"] = (v_along(tree_g, nodes, eids, eside)[idx]
                                   / tmax)
        # side is only worth writing when there IS a side. On a single
        # trunk every vessel is "vessel", so the map came out 1.0
        # everywhere: a whole vertex map reading 100% and meaning nothing.
        if two_sided:
            attrs["side"] = np.full(len(idx), SIDE_WEIGHT.get(sf, 0.0))
        # Per NODE, so every strand through a node agrees there and the map
        # has no step at a junction or a join, except where a node is on an
        # artery and a vein at once and each strand takes its own side.
        if fade_n is not None:
            attrs["side_fade"] = v_along(fade_n, nodes, eids, eside)[idx]
        # Only worth writing when there IS a handover. On a single trunk
        # v moves at one rate from end to end, so the mask is 1 everywhere
        # and would be another map reading 100% and meaning nothing, the
        # same trap "side" fell into.
        if vtex_alt is not None:
            attrs["v_alt"] = v_along(vtex_alt, nodes, eids, eside)[idx]
        if mp.steady and len(roots) >= 2:
            sl = np.linalg.norm(np.diff(XY3[nodes], axis=0), axis=1)
            sm = steady_mask(vfull, sl, v_ref)
            if mp.steady_blend > 0:
                sm = gauss_along(XY3[nodes], sm, mp.steady_blend * Rw)
            attrs["steady"] = np.clip(sm, 0.0, 1.0)[idx]
        if sk_node is not None:
            attrs["sketch"] = sk_node[nodes][idx].astype(float)
        elif sk_strand is not None:
            attrs["sketch"] = np.full(len(idx), float(sk_strand[si]))
        if rgb_e is not None:
            ce = rgb_e[eids]
            cn = np.empty((len(nodes), 3))
            cn[0], cn[-1] = ce[0], ce[-1]
            if len(nodes) > 2:
                cn[1:-1] = 0.5 * (ce[:-1] + ce[1:])
            attrs["rgb"] = cn[idx]

        band = None
        if ucol is not None:
            c = np.full(len(idx), ucol[si])
            if mp.tree_link and upar[si] >= 0:
                c[0] = ucol[upar[si]]
            band = np.stack([c - half, c + half], axis=1)

        if lift is not None:
            Pq, Rq, attrs, band = _lift_points(Pq, Rq, attrs, band, idx,
                                               nodes, eids, edges, P3u, lift)
        if sides == 2:
            mesh.ribbons += 1
        if want_morph:
            # The centreline node each vertex belongs to, and its radius
            # there. `_tube` carries any attr out to every ring vertex and
            # repeats the end values over the cap rings and the apexes,
            # which is EXACTLY the anchor wanted: a vertex on a dome then
            # measures its offset from the tip node, so scaling that offset
            # scales the dome's depth along with its width instead of
            # flattening it.
            attrs["_anch"] = Pq
            attrs["_r0"] = Rq
        mesh.add(*_tube(Pq, Rq, sides, attrs, mp.cap, cap_rings,
                        seam, band), surf=sf)

    out = mesh.finish()
    if want_morph:
        out.morphs = _morphs(out, mp, rscale)
        for k in ("_anch", "_r0"):
            out.attr.pop(k, None)
    out.canvas = (canvas_rect if (mp.canvas and canvas_rect
                                  is not None) else None)
    out.world = not flat
    # What the weave found and did, for the app to report. None when it
    # was off or had nothing to act on.
    out.weave = lift["weave"] if lift is not None else None
    # How far apart the layers came out, for the app to report. None when
    # separation was off or had nothing to act on.
    out.separate = None
    if sep_z is not None:
        out.separate = dict(mode=mp.separate,
                            gap=mp.separate_gap * rscale,
                            outside=mp.separate_outside,
                            top=float(sep_z.max()), bottom=float(sep_z.min()))
    if mp.surface:
        # Every polygon went onto surface 5 above; this is what it is
        # called. Carried on the mesh rather than written into SURF_NAMES
        # so that two meshes in one file can be named differently.
        out.surf_names = {5: str(mp.surface)}
    return out


def _separating(mp, eside):
    """Separation is asked for and there are two trees to separate."""
    return (getattr(mp, "separate", "off") != "off"
            and len(np.unique(eside)) > 1)


def _weave(P3, edges, eside, prepared, flat, domain, mp):
    """Plan the lift where an artery and a vein cross (netgrow_weave.py)
    and say where the tube sweep must put it.

    The tube radius at each end of every edge is taken from the strands,
    shaped exactly as the tubes will be, so a contact is measured against
    the tubes that are actually built. "Up" is +z on a flat network and
    the skin's own outward normal, averaged over a small patch, on a
    surface. Imported only when the weave is on, so the mesher has no new
    dependency while it is off."""
    import netgrow_weave as nw
    n = len(P3)
    Re = np.zeros((len(edges), 2))
    for nodes, eids, Rw, _r, _s in prepared:
        nodes = np.asarray(nodes)
        fwd = edges[eids, 0] == nodes[:-1]
        Re[eids, 0] = np.where(fwd, Rw[:-1], Rw[1:])
        Re[eids, 1] = np.where(fwd, Rw[1:], Rw[:-1])
    if flat:
        U = np.zeros((n, 3))
        U[:, 2] = 1.0
    else:
        U = nw.skin_up(domain, P3)
    wv = nw.plan(P3, edges, eside, Re, U, mode=mp.weave, gap=mp.weave_gap,
                 stiffness=mp.weave_stiffness, seed=mp.weave_seed,
                 which=mp.weave_which)
    h, Un = wv.node_lift()
    ins = wv.inserted(edges)
    keep = h != 0
    for e in ins:
        keep[edges[e]] = True
    return dict(P3=P3 + h[:, None] * Un, ins=ins, keep=keep, weave=wv)


def _lift_points(Pq, Rq, attrs, band, idx, nodes, eids, edges, P3u, lift):
    """Put the weave's extra points into one strand, between the two nodes
    of each edge they belong to, with every per-point attribute taken
    part way between those two nodes' values.

    Only between neighbours that are both still in the strand, which the
    decimator guarantees by keeping every node the lift touches. Each
    extra point is the straight line between its two nodes, where the
    tube already ran, lifted along its own up. The sketch colour is a band
    number and is not blended: a point takes the nearer node's."""
    ins = lift["ins"]
    k = len(idx)
    P, R, B = [], [], []
    A = {key: [] for key in attrs}
    for j in range(k):
        P.append(Pq[j])
        R.append(Rq[j])
        for key in attrs:
            A[key].append(attrs[key][j])
        if band is not None:
            B.append(band[j])
        if j == k - 1 or idx[j + 1] != idx[j] + 1:
            continue
        e = int(eids[idx[j]])
        pts = ins.get(e)
        if not pts:
            continue
        a, b = int(edges[e, 0]), int(edges[e, 1])
        if a != nodes[idx[j]]:                    # the strand runs b to a
            a, b = b, a
            pts = [(1.0 - t, hh, u) for t, hh, u in reversed(pts)]
        for f, hh, u in pts:
            P.append(P3u[a] + f * (P3u[b] - P3u[a]) + hh * np.asarray(u))
            R.append(Rq[j] + f * (Rq[j + 1] - Rq[j]))
            for key in attrs:
                v0, v1 = attrs[key][j], attrs[key][j + 1]
                if key == "sketch":
                    A[key].append(v0 if f < 0.5 else v1)
                else:
                    A[key].append(v0 + f * (v1 - v0))
            if band is not None:
                B.append(band[j + 1])
    A = {key: np.asarray(v) for key, v in A.items()}
    return (np.asarray(P), np.asarray(R), A,
            np.asarray(B) if band is not None else None)


def uniform_morph_on(mp):
    """Whether Radius.uniform is written. See MeshParams.morph_uniform_on:
    None keeps the old rule, written when the target is not 0."""
    on = getattr(mp, "morph_uniform_on", None)
    return bool(mp.morph_uniform) if on is None else bool(on)


def _morphs(m, mp, rscale):
    """Endomorph targets, as a DELTA per point.

    Every ring vertex is a centreline node plus an offset, so a change of
    radius is that offset scaled and nothing else. The centreline does not
    move, the length does not change, the UVs and the polygon list are
    untouched, and a vessel drawn as a POLYLINE has no offset at all so it
    correctly does not move.

    `scale` multiplies every radius by the same number. `uniform` takes
    every vessel to ONE radius, which is the interesting one: Morph Mixer
    reads a target at any percentage, so half of it is half way between
    the network's own taper and no taper at all. That is a control over
    how much difference there is between trunk and twig, after export.

    Returned as offsets because that is what an LWO endomorph holds, and
    because a point that does not move can then be left out of the file
    entirely.
    """
    V = np.asarray(m.V, float)
    anch = np.asarray(m.attr.get("_anch"), float)
    r0 = np.asarray(m.attr.get("_r0"), float).ravel()
    if anch.shape != V.shape or len(r0) != len(V):
        return {}
    off = V - anch
    out = {}
    if mp.morph_scale:
        out["Radius.expand"] = (float(mp.morph_scale) / 100.0 - 1.0) * off
    if uniform_morph_on(mp):
        # At a target of 0, k is 0 and every ring vertex moves onto its
        # anchor: the vessel shrinks into its centreline and renders
        # nothing, which is what a growth driven by the maps starts from.
        target = float(mp.morph_uniform) * rscale
        k = np.divide(target, r0, out=np.ones_like(r0),
                      where=r0 > 1e-12)
        out["Radius.uniform"] = (k - 1.0)[:, None] * off
    return out


def _edge_colours(net, mp, eflow, murray, depth, edges, n, eside=None,
                  emap=None):
    """One RGB per vessel segment, from the same code the 2D render uses so
    the two agree. None means no vertex colours."""
    from matplotlib.colors import to_rgb
    if mp.color_mode == "none":
        return None
    if mp.color_mode in ("thickness", "depth"):
        import matplotlib.pyplot as plt
        if mp.color_mode == "thickness":
            val = np.log(np.maximum(eflow, 1e-12))
        else:
            val = 0.5 * (depth[edges[:, 0]] + depth[edges[:, 1]])
        t = (val - val.min()) / (np.ptp(val) + 1e-12)
        return plt.get_cmap(mp.cmap)(t)[:, :3]
    if hasattr(net, "_colours"):          # a JoinedNetwork knows its own
        cols = net._colours(mp.colorA, mp.colorV, mp.colorC,
                            mp.blend_span, False)
        # It answers one row per edge of ITS OWN list. After subdivision
        # this edge list is longer, so each new edge takes the colour of
        # the one it was cut from.
        return cols if emap is None else np.asarray(cols)[emap]
    # A Cap2Network, the Bed style, does NOT know its own: it is two trees
    # and a pile of loose polylines, and the 2D render colours them as it
    # draws. Its edge list here is one this file built, so there is nothing
    # to ask. Colour by the side label instead, which is the same three
    # colours the picture uses. A single-trunk network is all one side and
    # comes out solid, exactly as before.
    if eside is not None and len(np.unique(eside)) > 1:
        table = {0: to_rgb(mp.colorA), 1: to_rgb(mp.colorV),
                 2: to_rgb(mp.colorC), 3: to_rgb(mp.color_solo)}
        return np.array([table.get(int(s), table[3]) for s in eside])
    return np.tile(np.array(to_rgb(mp.color_solo)), (len(edges), 1))


def capillary_segments(edges, eside, roots, n=None):
    """Which segments are CAPILLARY: True from the last arterial branch
    point to the first venous one, through the join, and every bed or link
    segment between.

    Walks up each tree from every tip that meets something else, through
    nodes with one way on, and stops at the first branch point. Kept apart
    from `side_fade` so that a check can ask the same question the map
    asked, rather than a similar one.
    """
    edges = np.asarray(edges, np.int64)
    eside = np.asarray(eside, int)
    n = int(edges.max()) + 1 if n is None else int(n)
    ne = len(edges)
    rootset = set(int(x) for x in roots)
    incap = eside == 2
    for s in (0, 1):
        m = np.where(eside == s)[0]
        if not len(m):
            continue
        ends = np.concatenate([edges[m, 0], edges[m, 1]])
        eids = np.concatenate([m, m])
        o = np.argsort(ends, kind="stable")
        ends, eids = ends[o], eids[o]
        start = np.searchsorted(ends, np.arange(n + 1))
        degS = np.diff(start)
        other = np.bincount(edges[eside != s].ravel(), minlength=n) > 0
        for tip in np.where((degS == 1) & other)[0]:
            if int(tip) in rootset:
                continue
            cur, came = int(tip), -1
            for _ in range(ne + 1):
                nxt = [int(e) for e in eids[start[cur]:start[cur + 1]]
                       if e != came]
                if len(nxt) != 1:
                    break
                e = nxt[0]
                incap[e] = True
                a, b = edges[e]
                cur, came = (int(b) if a == cur else int(a)), e
                # A branch point ends the capillary, and so does ANOTHER
                # join: a terminal is not always a leaf, and walking on
                # through one merged two capillaries into one and put the
                # zero of both in the wrong place.
                if degS[cur] != 2 or cur in rootset or other[cur]:
                    break
    return incap


def side_fade(P, edges, eflow, eside, murray, span, roots):
    """A signed number per NODE: +1 on the arteries, -1 on the veins, and
    0 in the MIDDLE of every capillary, falling steadily between. Returned
    as (n, 2), arterial and venous, like v; pick per strand with `v_along`.

    Built so that one surface can carry artery, capillary and vein, with
    this map driving the colour and any other channel. That wants two
    things of it: no step anywhere, and no flat stretch.

    THE FIRST VERSION HAD A FLAT STRETCH, and Joe saw it from the picture.
    It was the colours' own rule per segment, and that rule is already
    fully capillary at capillary size, so a whole tip vessel read 0 from
    its last branch to the join and a long capillary was one grey line.
    Size alone cannot fix it: a tip vessel is one size from end to end.
    So the map is two rules that meet.

    1. ON A VESSEL: the node's radius as a share of the fade size, so 100%
       at `span` capillary radii and above, which is where the colour fade
       starts, and falling in proportion below it. Per node, taking the
       thickest vessel at the node, so a junction carries its parent's
       value and the branch falls from there: no steps.
    2. ON A CAPILLARY: by distance. The capillary is everything between
       the last arterial branch point and the first venous one: the two
       tip vessels, and the link or bed between them in those styles. It
       falls in a straight line from its arterial end's value to 0 at the
       halfway point, and on to its venous end's value.

    Because rule 1 never reaches 0 on a vessel, the two meet with no jump.
    With the fade off, span 1 or less, every vessel is 100% and the whole
    change from artery to vein happens along the capillary.

    Joe asked for it as a SECOND map beside `side`, which stays a plain
    +1 / 0 / -1 label per vessel.
    """
    P = np.asarray(P, float)
    edges = np.asarray(edges, np.int64)
    eside = np.asarray(eside, int)
    n = len(P)
    L = np.maximum(np.linalg.norm(P[edges[:, 0]] - P[edges[:, 1]], axis=1),
                   1e-12)
    S = max(float(span or 0.0), 1.0)
    r = np.asarray(eflow, float) ** (1.0 / murray)
    incap = capillary_segments(edges, eside, roots, n)

    # ---- rule 1, on every node that sits on a vessel: the thickest vessel
    # there, as a share of the fade size, with that vessel's sign.
    #
    # TWO COLUMNS, arterial and venous, for the same reason v has two. A
    # join can land where an arterial tip and a venous tip both sit partway
    # along a vessel, so one node is on an artery carrying 24 tips and a
    # vein carrying 3 at once, and no single number is +100% for one and
    # -100% for the other: measured on the test circle, the vein strand
    # through it swung the whole way, -1 to +1, in one segment. Column 0 is
    # what an arterial strand sees there and column 1 a venous one, and
    # `v_along` picks per strand. Everywhere else the two are equal.
    tree = np.where(~incap)[0]
    onvessel = np.zeros(n, bool)
    onvessel[edges[tree].ravel()] = True

    def thickest(ids):
        big = np.zeros(n)
        np.maximum.at(big, edges[ids, 0], r[ids])
        np.maximum.at(big, edges[ids, 1], r[ids])
        return np.clip(big / S, 0.0, 1.0)

    art = tree[eside[tree] == 0]
    ven = tree[eside[tree] == 1]
    fa, fv = thickest(art), thickest(ven)
    has_a = np.zeros(n, bool)
    has_a[edges[art].ravel()] = True
    has_v = np.zeros(n, bool)
    has_v[edges[ven].ravel()] = True
    general = np.where(fa >= fv, fa, -fv)      # the thicker of the two
    w = np.zeros((n, 2))
    w[:, 0] = np.where(has_a, fa, general)
    w[:, 1] = np.where(has_v, -fv, general)

    # ---- rule 2. A capillary node takes its distance to the nearest
    # arterial end and to the nearest venous end. Each end is given its own
    # copy of the node for every capillary segment leaving it, so a path
    # cannot run out along one capillary and back in along its neighbour.
    # The copy carries the value THAT capillary's side sees at the end.
    cap = np.where(incap)[0]
    capn = np.zeros(n, bool)
    capn[edges[cap].ravel()] = True
    free = capn & ~onvessel
    if free.any():
        ab = edges[cap].copy()
        stub_node, stub_w = [], []
        for c in (0, 1):
            k = np.where(onvessel[ab[:, c]])[0]
            x = ab[k, c]
            sd = eside[cap[k]]
            stub_w.append(np.where(sd == 0, w[x, 0],
                                   np.where(sd == 1, w[x, 1], general[x])))
            ab[k, c] = n + sum(len(q) for q in stub_node) + np.arange(len(k))
            stub_node.append(x)
        stub_w = np.concatenate(stub_w)
        N = n + len(stub_w)
        G = coo_matrix((np.r_[L[cap], L[cap]],
                        (np.r_[ab[:, 0], ab[:, 1]], np.r_[ab[:, 1], ab[:, 0]])),
                       shape=(N, N)).tocsr()
        f = np.where(free)[0]
        g, end_w = [], []
        for positive in (True, False):
            src = n + np.where(stub_w > 0 if positive else stub_w < 0)[0]
            dist = np.full(len(f), np.inf)
            ew = np.zeros(len(f))
            if len(src):
                d, _p, which = dijkstra(G, indices=src, min_only=True,
                                        return_predecessors=True)
                dist = d[f]
                ok = which[f] >= 0
                ew[ok] = np.abs(stub_w[which[f][ok] - n])
            g.append(dist)
            end_w.append(ew)
        (gA, gV), (eA, eV) = g, end_w
        fA, fV = np.isfinite(gA), np.isfinite(gV)
        out = np.zeros(len(f))
        both = fA & fV
        tot = np.maximum(gA[both] + gV[both], 1e-300)
        out[both] = np.where(gA[both] <= gV[both],
                             eA[both] * (gV[both] - gA[both]) / tot,
                             -eV[both] * (gA[both] - gV[both]) / tot)
        out[fA & ~fV] = eA[fA & ~fV]
        out[~fA & fV] = -eV[~fA & fV]
        w[f, 0] = w[f, 1] = out
    return w


def _sample_image(path, pos2, domain):
    """Grey PNG as a height field. White is high."""
    from PIL import Image
    im = np.asarray(Image.open(path).convert("L"), float) / 255.0
    lo, hi = domain.bounds()
    u = (pos2[:, 0] - lo[0]) / max(hi[0] - lo[0], 1e-12)
    v = (hi[1] - pos2[:, 1]) / max(hi[1] - lo[1], 1e-12)
    r = np.clip((v * (im.shape[0] - 1)).astype(int), 0, im.shape[0] - 1)
    c = np.clip((u * (im.shape[1] - 1)).astype(int), 0, im.shape[1] - 1)
    return im[r, c]


# ----------------------------------------------------------------------
# OBJ
# ----------------------------------------------------------------------
def write_obj(mesh, path, mtl=True, uv="base", extra=None):
    """Quads where possible, triangles only at the tips. Vertex normals are
    exact for a tube (the radial direction), so nothing depends on the
    importer's smoothing angle. OBJ cannot carry vertex colours or weight
    maps; that is what the LWO writer is for.

    uv: which set to write. "base" is the tube unwrap, "tree" the tree
    layout, "tree2" the alternate tree layout. OBJ has room for one set
    only, so this chooses; the LWO and the USD carry them all at once.
    "main" is still accepted as an old name for "base".

    extra: further meshes, as [(name, mesh), ...]. OBJ has no layers, so
    they arrive as their own GROUPS in the same file, which is the nearest
    thing it has and is what the artboard already used.
    """
    import os
    base = os.path.splitext(os.path.basename(path))[0]
    parts = [(None, mesh)] + [(str(n), m) for n, m in (extra or [])]

    def uvset(m):
        pick = {"tree": getattr(m, "T2", None),
                "tree2": getattr(m, "T3", None)}.get(uv)
        return m.T if pick is None else pick

    # One vertex, uv and normal block for the whole file, with each mesh
    # offset into it. OBJ indices are global and 1-based, so the offsets
    # are the entire trick.
    Vs, Ts, Ns, off = [], [], [], []
    nv = nt = 0
    for _n, m in parts:
        off.append((nv, nt))
        Vs.append(np.asarray(m.V, float))
        Ts.append(np.asarray(uvset(m), float))
        Ns.append(np.asarray(m.N, float))
        nv += len(Vs[-1])
        nt += len(Ts[-1])
    cv = ct = None
    if getattr(mesh, "canvas", None) is not None:
        cv, ct = nv, nt
        Vs.append(np.asarray(mesh.canvas, float))
        Ts.append(np.array([[0., 0.], [1., 0.], [1., 1.], [0., 1.]]))
        Ns.append(np.tile([0.0, 0.0, 1.0], (4, 1)))
    V, T, N = np.vstack(Vs), np.vstack(Ts), np.vstack(Ns)

    used, seen = [], set()
    with open(path, "w") as fh:
        fh.write(f"# netgrow_mesh: {mesh.stats()}\n")
        for n_, m in parts[1:]:
            fh.write(f"# plus {n_}: {m.stats()}\n")
        if mtl:
            fh.write(f"mtllib {base}.mtl\n")
        np.savetxt(fh, V, fmt="v %.6f %.6f %.6f")
        np.savetxt(fh, T, fmt="vt %.6f %.6f")
        np.savetxt(fh, N, fmt="vn %.6f %.6f %.6f")
        for (lname, m), (dv, dt) in zip(parts, off):
            surfs = (np.unique(np.concatenate([m.quad_surf, m.tri_surf]))
                     if (len(m.quads) + len(m.tris)) else [])
            own = getattr(m, "surf_names", None) or {}
            for s in surfs:
                name = own.get(int(s), SURF_NAMES.get(int(s), f"surf{int(s)}"))
                if name not in used:
                    used.append(name)
                # The group name carries the layer only when it would
                # otherwise COLLIDE with one already written, so a second
                # network with its own surface stays "collagen" rather
                # than becoming "collagen_collagen", and two networks that
                # share the surface "vessel" still come apart.
                g = name
                if lname is not None and g in seen:
                    g = f"{lname}_{name}"
                seen.add(g)
                fh.write(f"g {g}\nusemtl {name}\n")
                q = m.quad_surf == s
                if q.any():
                    a = np.empty((int(q.sum()), 12), np.int64)
                    a[:, 0::3] = m.quads[q] + 1 + dv
                    a[:, 1::3] = m.qs[q] + 1 + dt
                    a[:, 2::3] = m.quads[q] + 1 + dv
                    np.savetxt(fh, a,
                               fmt="f %d/%d/%d %d/%d/%d %d/%d/%d %d/%d/%d")
                t = m.tri_surf == s
                if t.any():
                    a = np.empty((int(t.sum()), 9), np.int64)
                    a[:, 0::3] = m.tris[t] + 1 + dv
                    a[:, 1::3] = m.ts[t] + 1 + dt
                    a[:, 2::3] = m.tris[t] + 1 + dv
                    np.savetxt(fh, a, fmt="f %d/%d/%d %d/%d/%d %d/%d/%d")
                # OBJ has no two-point FACE, but it does have a line
                # element, and that is what a chain of them is. No normal:
                # OBJ line elements take a vertex and a texture index only.
                ln = getattr(m, "line_surf", np.zeros(0, np.int64)) == s
                if len(getattr(m, "lines", [])) and np.any(ln):
                    a = np.empty((int(ln.sum()), 4), np.int64)
                    a[:, 0::2] = m.lines[ln] + 1 + dv
                    a[:, 1::2] = m.ls[ln] + 1 + dt
                    np.savetxt(fh, a, fmt="l %d/%d %d/%d")
        if cv is not None:
            fh.write("g canvas\nusemtl canvas\n")
            fh.write("f " + " ".join(f"{cv+i+1}/{ct+i+1}/{cv+i+1}"
                                     for i in range(4)) + "\n")

    if mtl:
        with open(os.path.join(os.path.dirname(path) or ".",
                               base + ".mtl"), "w") as fh:
            names = list(used) + (["canvas"] if cv is not None else [])
            for name in names:
                c = SURF_COLOR.get(name, (0.7, 0.7, 0.7))
                fh.write(f"newmtl {name}\nKd {c[0]:.3f} {c[1]:.3f} {c[2]:.3f}\n"
                         f"Ka 0 0 0\nKs 0.2 0.2 0.2\nNs 40\nd 1\nillum 2\n\n")
    return path


def export(net, path, mp=None):
    """Network -> OBJ in one call."""
    mesh = build(net, mp)
    write_obj(mesh, path)
    return mesh
