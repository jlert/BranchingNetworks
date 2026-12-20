"""
netgrow_uv.py

A SECOND UV layout for a meshed network: the branching tree drawn flat, one
vertical line per vessel, arranged so no two vessels overlap in u.

netgrow_mesh.py's own UV is the ordinary tube unwrap: u runs right round the
circumference from 0 to 1, v is path length from the root. That is what makes
a stripe travel out from the trunk into every twig, and it stays exactly as
it is. This file adds an alternative for the same mesh.

WHAT IT IS FOR
--------------
Two things the tube unwrap cannot do.

1. It has a SEAM. Every tube carries a line where u jumps from 1 back to 0,
   and any texture that varies in u shows it. Give a whole vessel one single
   u and there is nothing to jump: the seam stops existing.

2. It does not SHOW you anything. Unwrapped, 1,700 vessels lie on top of each
   other in the same unit square, so the UV editor is a solid block. Laid out
   as a dendrogram the map is a picture of the network's own branching: the
   trunk is one line, each branch is its own line beside it, and you can see
   which is which and paint or number them individually.

v is untouched. It is the same path length from the root the tube unwrap
uses, so a texture that reads only v behaves identically in both maps.

HOW THE COLUMNS ARE CHOSEN
--------------------------
The mesh is already cut into STRANDS: runs of vessel that continue through a
junction into the thickest branch, so the trunk is one unbroken strand from
its base to the deepest tip and a strand only ever begins where a THINNER
vessel leaves a thicker one. That is exactly a tree of strands, and it is the
tree this map draws.

Each strand gets one column of u, and every ring of that strand sits on it.
Subtrees are kept contiguous, so a limb and everything on it occupy one
unbroken band of u and never interleave with a different limb. Within a
band the strand's own column can sit first ("indent", trunk hard left, reads
like an indented outline) or in the middle of its subtree ("centre", reads
like a dendrogram).

Parents are assigned thickest-first, so a strand can only ever hang off one
already placed. That makes the result a tree by construction rather than by
hoping the flows never tie.
"""

import numpy as np


# ----------------------------------------------------------------------
# The tree of strands
# ----------------------------------------------------------------------
def _dominant_side(runs, eside):
    """One side label per strand, whichever its edges mostly are."""
    return np.array([int(np.bincount(eside[e], minlength=4).argmax())
                     if len(e) else 3 for _n, e in runs])


def strand_tree(runs, eflow, n, sides=None):
    """Which strand each strand hangs off, and where along it.

    A strand is stored thick end first, so its node 0 is its base. If another
    strand passes through that node, that is its parent. Returns

        par  (S,)  parent strand, -1 for a strand that starts at a root
        at   (S,)  index of the attachment node WITHIN the parent, -1 if none
        flow (S,)  the strand's own flow, its thickest edge

    Strands are considered thickest first and may only attach to one already
    considered, so `par` cannot contain a cycle even when two edges at a
    junction carry exactly equal flow.

    `sides`, if given, is one side label per strand and a strand then PREFERS
    a parent of its own side. Without it an artery-and-vein network comes out
    as one tangled tree rather than two: a capillary join is a node where a
    thin arterial vessel meets a thin venous one, and 304 of 342 strands on
    the test network straddle such a join, so the venous tree ends up hung
    off the arterial one through those bridges. Measured, the arterial root
    then owned 75% of the columns. With `sides` the two trees stay separate
    and each reads on its own.
    """
    S = len(runs)
    sflow = np.array([float(eflow[e].max()) if len(e) else 0.0
                      for _, e in runs])
    order = np.argsort(-sflow, kind="stable")
    rank = np.empty(S, np.int64)
    rank[order] = np.arange(S)

    # node -> [(strand, index within it), ...]
    owner = [[] for _ in range(n)]
    for si, (nodes, _e) in enumerate(runs):
        for i, v in enumerate(nodes):
            owner[int(v)].append((si, i))

    par = np.full(S, -1, np.int64)
    at = np.full(S, -1, np.int64)
    for si in order:
        v0 = int(runs[si][0][0])
        best, besti, bestk = -1, -1, (-1, -1.0)
        for sj, i in owner[v0]:
            if sj == si or rank[sj] >= rank[si]:
                continue                      # only an already placed strand
            # same side first, then thickest. Ranking on the pair rather
            # than filtering means a strand with no same-side candidate
            # still finds a parent instead of becoming a stray root.
            k = (1 if (sides is not None and sides[sj] == sides[si]) else 0,
                 sflow[sj])
            if k > bestk:
                best, besti, bestk = sj, i, k
        par[si], at[si] = best, besti
    return par, at, sflow


# ----------------------------------------------------------------------
# Laying the tree out
# ----------------------------------------------------------------------
def layout(par, at, mode="centre"):
    """Give every strand its own slot, 0 .. S-1, with each subtree occupying
    one contiguous run of slots.

    mode "indent": the strand takes the first slot of its own band, then the
                   children follow in order of where they attach. The trunk
                   ends up hard left and the picture reads like an indented
                   list of parts.
    mode "centre": the children are split into two groups of roughly equal
                   width and the strand sits between them, so a limb's own
                   line runs up the middle of everything hanging off it.

    Iterative, not recursive: the trunk of a lung is 178 nodes but a chain of
    strands can be far deeper than Python's stack.
    """
    S = len(par)
    kids = [[] for _ in range(S)]
    roots = []
    for si in range(S):
        p = int(par[si])
        if p < 0:
            roots.append(si)
        else:
            kids[p].append(si)
    for k in kids:
        k.sort(key=lambda c: (int(at[c]), c))

    # ---- subtree widths, post-order
    width = np.ones(S, np.int64)
    seen = np.zeros(S, bool)
    for r in roots:
        stack = [(r, False)]
        while stack:
            s, done = stack.pop()
            if done:
                width[s] = 1 + sum(int(width[c]) for c in kids[s])
                continue
            if seen[s]:
                continue
            seen[s] = True
            stack.append((s, True))
            for c in kids[s]:
                stack.append((c, False))

    # ---- place, pre-order
    slot = np.full(S, -1, np.int64)
    base = 0
    for r in roots:
        stack = [(r, base)]
        base += int(width[r])
        while stack:
            s, lo = stack.pop()
            ch = kids[s]
            if mode == "indent" or not ch:
                slot[s] = lo
                x = lo + 1
                left, right = [], ch
            else:
                # split the children so the two sides are as near equal as
                # the whole-strand widths allow
                tot = sum(int(width[c]) for c in ch)
                acc, cut = 0, 0
                for i, c in enumerate(ch):
                    if acc >= tot / 2.0:
                        break
                    acc += int(width[c])
                    cut = i + 1
                left, right = ch[:cut], ch[cut:]
                x = lo
            for c in left:
                stack.append((c, x))
                x += int(width[c])
            if mode != "indent" and ch:
                slot[s] = x
                x += 1
            for c in right:
                stack.append((c, x))
                x += int(width[c])
    return slot


def columns(runs, eflow, n, mode="centre", eside=None):
    """One u per strand, spread evenly over 0 to 1, plus the parent table.

    `eside` is the per-edge artery/vein label. Pass it for a two-trunk
    network and the arterial and venous trees are laid out as two trees
    side by side instead of one tangled one.

    Returns (u, par, at). u[s] is the centre of strand s's column.
    """
    sides = None if eside is None else _dominant_side(runs, eside)
    par, at, _f = strand_tree(runs, eflow, n, sides)
    slot = layout(par, at, mode)
    S = max(len(runs), 1)
    return (slot + 0.5) / S, par, at


# ----------------------------------------------------------------------
# Looking at it
# ----------------------------------------------------------------------
def dendrogram(runs, u, par, at, vnode, link=True):
    """The layout as plain line segments, for drawing. Returns a list of
    (u0, v0, u1, v1): one vertical segment per strand, and if `link` one
    horizontal segment from each strand's base to its parent's column."""
    segs = []
    for si, (nodes, _e) in enumerate(runs):
        v0, v1 = float(vnode[nodes[0]]), float(vnode[nodes[-1]])
        segs.append((u[si], v0, u[si], v1))
        p = int(par[si])
        if link and p >= 0:
            segs.append((u[p], v0, u[si], v0))
    return segs


def plot(runs, u, par, at, vnode, ax=None, link=True, lw=0.35, **kw):
    """Draw the dendrogram. Matplotlib only, nothing here is imported by the
    mesher."""
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    if ax is None:
        _f, ax = plt.subplots(figsize=(6, 6))
    segs = dendrogram(runs, u, par, at, vnode, link)
    lines = [[(a, b), (c, d)] for a, b, c, d in segs]
    ax.add_collection(LineCollection(lines, linewidths=lw,
                                     colors=kw.pop("color", "k"), **kw))
    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(-0.02, 1.02)
    ax.set_aspect("equal")
    ax.set_xlabel("u")
    ax.set_ylabel("v")
    return ax
