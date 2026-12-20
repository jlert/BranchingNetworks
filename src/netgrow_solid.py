"""
netgrow_solid.py

Reading a 3D mesh, and growing a network inside it.

`netgrow_mesh.py` writes meshes OUT. This one reads them IN and turns
them into a shape the solver can fill, the same way `MaskDomain` turns a
PNG into a shape in the plane.

    import netgrow as ng, netgrow_solid as ns
    dom, trunks, rep = ns.load("meshes/bean.obj")
    print(rep)
    net = ng.build(dom, ng.Params(spacing=0.02, inlet_spacing=0.06),
                   root=trunks[0][0], stem_dir=trunks[0][1])

The design principle, which is the answer to almost every question about
what a mesh has to be like: **send whatever you have, and the program
says what it found.** Meshes out of a modeller are messy. Cleaning them
by hand is work nobody should have to do twice, so the reader does it and
`report()` says what it did.

WHAT THE MESH HAS TO BE LIKE

- **Density does not matter.** The mesh is used for two things only:
  telling inside from outside, and saying where the boundary is. Neither
  wants a low-poly cage. Decimating is more likely to hurt than help,
  because it can open holes that were not there. The network's own
  detail comes from `spacing` and `inlet_spacing`, which have nothing to
  do with the mesh.
- **Position and scale do not matter.** The shape keeps the coordinates
  it arrived with, and `spacing` is a fraction of its largest dimension,
  exactly as in the plane. A network grown in a mesh comes back in the
  same place and at the same size, so the two line up when both are
  loaded.
- **Concave is fine.** That is the whole point. The inside test is
  nearest-surface-point, which does not care about convexity: measured on
  a torus, which is hollow and concave, it agreed with the exact answer on
  199,968 of 200,000 queries, and every one of the 32 it missed sat within
  0.02 of a surface spacing of the skin, where inside and outside are not
  meaningfully different.
- **Any polygon count per face is fine.** Triangles, quads and n-gons are
  all triangulated on read. Collapsed faces, repeated points and
  zero-area slivers are dropped and counted.
- **Holes are survivable, and reported.** A hole is the one thing that
  really is a defect, because "inside" stops being well defined near it.
  Ray casting would fail badly: a ray through the hole gets the parity
  wrong, so a whole column of the shape reads as outside. The nearest
  surface method used here fails only LOCALLY, within about a hole's
  width of the hole itself, so a small hole costs a few misplaced tips
  and a big one costs a bite out of the network. `report()` counts the
  boundary edges so you know before you grow.

WHAT THE FILE CAN BE

OBJ or LWO, and layers are understood. **Two-point polygons are read as
trunks**, first point the root and the direction to the second point the
way the trunk sets off, which is exactly what `build` already takes. Put
the volume in one layer and the trunks in another and it needs no
convention beyond that; trunks in the same layer as the volume are found
just as well, since a two-point polygon is unmistakable.
"""
import os
from collections import deque

import numpy as np
from scipy.spatial import cKDTree
from scipy.ndimage import map_coordinates

import netgrow_lwo


# Below this many points a KD-tree query is faster on ONE thread. Asking
# for all of them spawns a thread pool per call, and the solver makes
# thousands of tiny calls: every relaxation sweep tests a handful of points
# per node. Measured on a final render of Joe's lung, 21,008 thread starts
# cost 14 of the 35 seconds, the largest single item in the profile.
THREAD_MIN = 20_000


def _workers(n):
    return -1 if n >= THREAD_MIN else 1


# ----------------------------------------------------------------------
# Reading
# ----------------------------------------------------------------------
class Layer:
    """One layer of a file: its points, its faces, and its two-point
    polygons, which are trunks rather than geometry."""

    def __init__(self, name, verts, faces, lines):
        self.name = name
        self.verts = np.asarray(verts, float).reshape(-1, 3)
        self.faces = faces
        self.lines = lines

    def __repr__(self):
        return (f"<Layer {self.name!r}: {len(self.verts)} points, "
                f"{len(self.faces)} faces, {len(self.lines)} two-point>")


def read_obj(path):
    """OBJ into layers. `g` and `o` start a layer, `f` is a face, `l` is a
    polyline which contributes one two-point polygon per segment.

    Face indices may be negative, which counts back from the current end
    of the vertex list, and may carry texture and normal indices after
    slashes. Both are in the spec and both turn up in real exports.
    """
    verts, layers = [], []
    cur = {"name": os.path.splitext(os.path.basename(path))[0],
           "faces": [], "lines": []}

    def flush():
        if cur["faces"] or cur["lines"]:
            layers.append(Layer(cur["name"], verts, cur["faces"],
                                cur["lines"]))

    with open(path, "r", errors="replace") as fh:
        for raw in fh:
            if not raw or raw[0] == "#":
                continue
            bit = raw.split()
            if not bit:
                continue
            k = bit[0]
            if k == "v":
                verts.append([float(x) for x in bit[1:4]])
            elif k in ("g", "o"):
                flush()
                cur = {"name": " ".join(bit[1:]) or "layer",
                       "faces": [], "lines": []}
            elif k == "f":
                idx = [int(t.split("/")[0]) for t in bit[1:]]
                cur["faces"].append(np.array(
                    [i - 1 if i > 0 else len(verts) + i for i in idx], int))
            elif k == "l":
                idx = [int(t.split("/")[0]) for t in bit[1:]]
                idx = [i - 1 if i > 0 else len(verts) + i for i in idx]
                for a, b in zip(idx[:-1], idx[1:]):
                    cur["lines"].append(np.array([a, b], int))
    flush()
    if not layers:                       # a file of points and nothing else
        layers = [Layer(cur["name"], verts, [], [])]
    # every layer shares the one vertex list, which is how OBJ works
    for L in layers:
        L.verts = np.asarray(verts, float).reshape(-1, 3)
    return layers


def read_lwo(path):
    """LWO into layers, through the parser in netgrow_lwo. That parser was
    written to prove our own writer round-trips; it turns out to be the
    import path as well."""
    d = netgrow_lwo.read_lwo(path)
    out = []
    for i, L in enumerate(d["layers"]):
        P = np.asarray(L["points"], float).reshape(-1, 3)
        faces = [np.asarray(p, int) for p in L["polys"] if len(p) >= 3]
        lines = [np.asarray(p, int) for p in L["polys"] if len(p) == 2]
        out.append(Layer(L.get("name") or f"layer{i + 1}", P, faces, lines))
    return out


def read_layers(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".obj":
        return read_obj(path)
    if ext in (".lwo", ".lwo2", ".lwo3"):
        return read_lwo(path)
    raise ValueError(f"cannot read {ext}: give an .obj or an .lwo")


# ----------------------------------------------------------------------
# The mesh itself
# ----------------------------------------------------------------------
def _triangulate(verts, faces):
    """Every face to triangles, dropping what cannot be one.

    An n-gon is fanned from its first point. That is right for a convex
    face and can be wrong for a deeply concave one, which is worth knowing
    but is not worth a full ear-clip here: an n-gon of five or more points
    is rare in a modelled surface and almost always convex.
    """
    tri, dropped, fanned = [], 0, 0
    for f in faces:
        f = np.asarray(f, int)
        # a point repeated next to itself is a collapsed edge, not a corner
        keep = np.concatenate([[True], f[1:] != f[:-1]])
        if len(f) > 1 and f[0] == f[-1]:
            keep[-1] = False
        f = f[keep]
        if len(np.unique(f)) < 3:
            dropped += 1
            continue
        if len(f) > 3:
            fanned += 1
        for i in range(1, len(f) - 1):
            tri.append((f[0], f[i], f[i + 1]))
    if not tri:
        return np.zeros((0, 3), int), dropped, fanned, 0
    T = np.array(tri, int)
    a, b, c = verts[T[:, 0]], verts[T[:, 1]], verts[T[:, 2]]
    area2 = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    good = area2 > 1e-14 * max(float(area2.max()), 1e-30)
    return T[good], dropped, fanned, int((~good).sum())


class Mesh:
    """A triangulated surface, cleaned on the way in."""

    def __init__(self, verts, faces, name="mesh"):
        self.name = name
        self.verts = np.asarray(verts, float).reshape(-1, 3)
        (self.faces, self.n_dropped, self.n_fanned,
         self.n_sliver) = _triangulate(self.verts, faces)
        self.n_faces_in = len(faces)
        self.n_flipped = 0
        self.inconsistent = 0
        self._analyse()

    # ---------------- shape facts ----------------
    def _analyse(self):
        T = self.faces
        if not len(T):
            self.boundary_edges = self.nonmanifold_edges = 0
            self.volume = 0.0
            return
        # every directed edge of every triangle
        d = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
        lo = np.minimum(d[:, 0], d[:, 1])
        hi = np.maximum(d[:, 0], d[:, 1])
        key = lo.astype(np.int64) * len(self.verts) + hi
        ukey, counts = np.unique(key, return_counts=True)
        self.boundary_edges = int((counts == 1).sum())
        self.nonmanifold_edges = int((counts > 2).sum())
        # an edge traversed the SAME way by both its faces means the two
        # disagree about which side is out
        fkey = d[:, 0].astype(np.int64) * len(self.verts) + d[:, 1]
        fk, fc = np.unique(fkey, return_counts=True)
        self.inconsistent = int((fc > 1).sum())
        # The same, on ORDINARY edges only. At an edge with three or more
        # faces two of them must run it the same way, so a junction always
        # "disagrees" and says nothing about whether anything is wrong.
        nv = len(self.verts)
        und = np.minimum(fk // nv, fk % nv) * nv + np.maximum(fk // nv,
                                                               fk % nv)
        self.bad_winding = int(((fc > 1)
                                & np.isin(und, ukey[counts == 2])).sum())
        self.volume = self._signed_volume()

    def _signed_volume(self):
        a, b, c = (self.verts[self.faces[:, 0]], self.verts[self.faces[:, 1]],
                   self.verts[self.faces[:, 2]])
        return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)

    @property
    def watertight(self):
        return self.boundary_edges == 0 and self.nonmanifold_edges == 0

    def bounds(self):
        """The extent of the SURFACE, not of the point list.

        A file may carry points that belong to no face: the two ends of
        every trunk polygon, for a start, and those deliberately stick out
        through the wall. Measuring the shape by all its points then makes
        it bigger than it is, and every spacing here is a fraction of that
        size, so the lattice comes out too coarse for the shape it is
        meant to fill.

        Measured on Joe's box, 8 corners plus 4 trunk points: the shape
        read as 5.9 x 6.3 x 5.9 when it is 4.4 across, 42% too big, and
        the two-trunk solve then failed outright with "no lobules could be
        formed".
        """
        if not len(self.faces):
            return self.verts.min(axis=0), self.verts.max(axis=0)
        V = self.verts[np.unique(self.faces)]
        return V.min(axis=0), V.max(axis=0)

    # ---------------- repair ----------------
    def orient(self):
        """Make every face wind the same way, then make that way OUTWARD.

        Two separate problems and they need separate cures. Faces
        disagreeing with each other is fixed by walking the surface and
        flipping whatever disagrees with the face it was reached from.
        The whole thing being inside out is fixed by the sign of the
        enclosed volume, which is only meaningful once the first problem
        is gone.
        """
        T = self.faces
        if not len(T):
            return self
        if self.inconsistent:
            n = len(T)
            # edge -> the faces on it
            d = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
            fid = np.tile(np.arange(n), 3)
            lo = np.minimum(d[:, 0], d[:, 1])
            hi = np.maximum(d[:, 0], d[:, 1])
            key = lo.astype(np.int64) * len(self.verts) + hi
            order = np.argsort(key, kind="stable")
            key, fid, d = key[order], fid[order], d[order]
            start = np.searchsorted(key, key)
            flip = np.zeros(n, bool)
            seen = np.zeros(n, bool)
            for s in range(n):
                if seen[s]:
                    continue
                seen[s] = True
                q = deque([s])
                while q:
                    f = q.popleft()
                    for e in range(3):
                        u, v = T[f, e], T[f, (e + 1) % 3]
                        if flip[f]:
                            u, v = v, u
                        k = (min(u, v) * len(self.verts) + max(u, v))
                        i = np.searchsorted(key, k)
                        j = np.searchsorted(key, k, side="right")
                        # An edge with three or more faces, where sheets
                        # meet, has no right answer: two of its faces must
                        # run it the same way. So nothing is carried across
                        # one, and each sheet keeps the winding it was
                        # drawn with there. Joe's open test mesh, one sheet
                        # splitting into two, 18 September 2026.
                        if j - i > 2:
                            continue
                        while i < j:
                            g = fid[i]
                            i += 1
                            if g == f or seen[g]:
                                continue
                            # (u, v) is how f runs this edge as it will
                            # END UP, so g must run it the other way: flip g
                            # exactly when it runs it the same way. This
                            # read `flip[g] = (flip[f] == same)`, which
                            # counts f's flip twice, since (u, v) was
                            # already swapped for it: wrong whenever f was
                            # not flipped, starting with the first face.
                            # So every face but the first got turned, and
                            # a mesh that needed no repair came out with
                            # one face wrong; a sphere with 25 faces wound
                            # backwards came out with 27 inward. Found 18
                            # September 2026 on Joe's open test mesh.
                            gu, gv = d[i - 1]
                            flip[g] = bool(gu == u and gv == v)
                            seen[g] = True
                            q.append(g)
            self.faces = np.where(flip[:, None], T[:, [0, 2, 1]], T)
            self.n_flipped = int(flip.sum())
            self._analyse()
        if self.volume < 0:
            self.faces = self.faces[:, [0, 2, 1]]
            self.n_flipped += len(self.faces)
            self.volume = -self.volume
        return self

    # ---------------- sampling ----------------
    def sample(self, n, rng=None, faces=False):
        """`n` points scattered over the surface with the outward direction
        at each, picked so that a big triangle gets its fair share.

        `faces=True` also returns which triangle each point came from,
        which is what lets a point be pushed back ONTO the surface rather
        than merely near it: snap to the nearest sample's own triangle.
        """
        rng = rng if rng is not None else np.random.default_rng(0)
        a, b, c = (self.verts[self.faces[:, 0]], self.verts[self.faces[:, 1]],
                   self.verts[self.faces[:, 2]])
        nrm = np.cross(b - a, c - a)
        area = np.linalg.norm(nrm, axis=1)
        nrm = nrm / np.maximum(area, 1e-30)[:, None]
        j = rng.choice(len(area), size=int(n), p=area / area.sum())
        u = rng.random(int(n))
        v = rng.random(int(n))
        over = u + v > 1.0
        u[over], v[over] = 1.0 - u[over], 1.0 - v[over]
        P = a[j] + u[:, None] * (b[j] - a[j]) + v[:, None] * (c[j] - a[j])
        return (P, nrm[j], j) if faces else (P, nrm[j])

    def tri_tree(self):
        """A KD-tree over triangle centroids, built once. What it is for is
        the EXACT nearest point of the surface, which the sample cloud can
        only approximate."""
        if getattr(self, "_ttree", None) is None:
            self._ttree = cKDTree(self.verts[self.faces].mean(axis=1))
        return self._ttree

    def nearest(self, P, k=10, chunk=40_000):
        """Chunked, because the grid asks this about a million points at
        once and the working arrays are (points x k x 3): at k = 8 that is
        about a gigabyte for one call, which on a busy machine is where
        answers start coming back strange. Blocks of forty thousand keep
        it to a few tens of megabytes and cost nothing in speed."""
        P = np.atleast_2d(np.asarray(P, float))
        if len(P) <= chunk:
            return self._nearest_block(P, k)
        Q = np.empty_like(P)
        N = np.empty_like(P)
        D = np.empty(len(P))
        Amb = np.empty(len(P), bool)
        for i in range(0, len(P), chunk):
            j = min(i + chunk, len(P))
            Q[i:j], N[i:j], D[i:j], Amb[i:j] = self._nearest_block(P[i:j], k)
        return Q, N, D, Amb

    def _nearest_block(self, P, k=10):
        """The closest point of the surface to each query, and the way the
        surface faces there. Exact against the k nearest triangles.

        `k` is how many candidates are looked at, and it is not a speed
        dial: it decides whether the OPPOSING wall of a narrow place is
        among them. At 6 the hilum's far wall was often missed, the tie
        went undetected, the sign came out wrong, and the trunk stem
        stopped two steps in. At 8 it is right and at 10 there is margin.
        `dim_check.py` measures the stem, which is what caught it.

        The sign comes from the ANGLE-WEIGHTED normal of every candidate
        that ties for closest, not from one winning triangle. When the
        closest point falls on a shared edge or a vertex, a single face
        normal can point the wrong side of the surface; summing the tied
        faces is the standard cure and it is what makes this trustworthy
        in a crease.
        """
        k = int(min(k, len(self.faces)))
        _, idx = self.tri_tree().query(P, k=k,
                                     workers=_workers(len(P)))
        idx = idx.reshape(len(P), k)
        V, T = self.verts, self.faces
        best = np.full(len(P), np.inf)
        Q = np.zeros((len(P), 3))
        cand = np.empty((len(P), k, 3))
        dist = np.empty((len(P), k))
        for c in range(k):
            f = T[idx[:, c]]
            g = closest_on_triangle(P, V[f[:, 0]], V[f[:, 1]], V[f[:, 2]])
            cand[:, c] = g
            dist[:, c] = np.linalg.norm(g - P, axis=1)
        c0 = np.argmin(dist, axis=1)
        rows = np.arange(len(P))
        Q = cand[rows, c0]
        best = dist[rows, c0]
        # WHERE THE LOCAL ANSWER CANNOT BE TRUSTED. Near the medial axis
        # two walls are the same distance away and face opposite ways, so
        # which one is "nearest" is decided by the last digit and the sign
        # flips with it. Measured in the lung's hilum: two triangles at
        # 0.29404 and 0.29410, disagreeing. That is not a rounding error
        # to be tightened away, it is the shape being genuinely ambiguous
        # to any local test. Flag it and let the caller settle it.
        f0 = T[idx]
        a0 = V[f0[:, :, 0]]
        fn = np.cross(V[f0[:, :, 1]] - a0, V[f0[:, :, 2]] - a0)
        side = np.einsum("ijk,ijk->ij", P[:, None, :] - cand, fn)
        close = dist <= best[:, None] * 1.02 + 1e-9
        pos = (close & (side > 0)).any(axis=1)
        neg = (close & (side < 0)).any(axis=1)
        ambiguous = pos & neg
        # every candidate whose closest point is the same point, to a
        # millionth of the shape, votes on which way is out
        tol = 1e-6 * float(np.max(self.verts.max(0) - self.verts.min(0)))
        same = np.linalg.norm(cand - Q[:, None, :], axis=2) <= tol
        # `fn` above is that same cross product, and unnormalised it is the
        # AREA-weighted face normal, which is what this sum wants anyway
        N = (fn * same[:, :, None]).sum(axis=1)
        n = np.linalg.norm(N, axis=1)
        N = N / np.maximum(n, 1e-30)[:, None]
        return Q, N, best, ambiguous

    def inside_parity(self, P, chunk=400):
        """Inside or out, by counting the triangles a ray crosses.

        Exact on a closed mesh and completely unambiguous, which is
        precisely what the nearest-surface test cannot be near the medial
        axis. It is also far too slow to ask about every point, so it is
        asked only about the handful the local test cannot settle.

        The ray direction is deliberately odd, so it is very unlikely to
        graze an edge or pass through a vertex, where the count would be
        wrong.
        """
        P = np.atleast_2d(np.asarray(P, float))
        if not len(P):
            return np.zeros(0, bool)
        V, T = self.verts, self.faces
        A, B, C = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
        d = np.array([0.5773502691, 0.5773502692, 0.5773502693])
        d = d / np.linalg.norm(d)
        e1, e2 = B - A, C - A
        h = np.cross(d, e2)
        det = np.einsum("ij,ij->i", e1, h)
        live = np.abs(det) > 1e-14
        inv = np.where(live, 1.0 / np.where(live, det, 1.0), 0.0)
        out = np.zeros(len(P), bool)
        for i in range(0, len(P), chunk):
            S = P[i:i + chunk, None, :] - A[None, :, :]
            u = np.einsum("ijk,jk->ij", S, h) * inv
            qv = np.cross(S, e1[None, :, :])
            v = (qv @ d) * inv
            t = np.einsum("ijk,jk->ij", qv, e2) * inv
            hit = (live[None, :] & (u >= 0) & (u <= 1) & (v >= 0)
                   & (u + v <= 1) & (t > 1e-9))
            out[i:i + chunk] = (hit.sum(axis=1) % 2) == 1
        return out

    def area(self):
        if getattr(self, "_area", None) is None:
            a, b, c = (self.verts[self.faces[:, 0]],
                       self.verts[self.faces[:, 1]],
                       self.verts[self.faces[:, 2]])
            self._area = float(np.linalg.norm(np.cross(b - a, c - a),
                                              axis=1).sum() / 2.0)
        return self._area

    def boundary_loops(self):
        """The vertices on an open edge: edges with only one face on them.
        A closed surface has none, and that is the honest answer for it."""
        T = self.faces
        if not len(T):
            return np.zeros((0, 2), int)
        d = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
        lo = np.minimum(d[:, 0], d[:, 1])
        hi = np.maximum(d[:, 0], d[:, 1])
        key = lo.astype(np.int64) * len(self.verts) + hi
        u, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
        once = u[cnt == 1]
        return np.stack([once // len(self.verts),
                         once % len(self.verts)], axis=1)

    # ---------------- what happened ----------------
    def report(self):
        lo, hi = self.bounds()
        L = [f"{self.name}: {len(self.verts):,} points, "
             f"{self.n_faces_in:,} faces in, {len(self.faces):,} triangles out"]
        if self.n_fanned:
            L.append(f"  {self.n_fanned:,} faces had more than 3 points and "
                     f"were split into triangles")
        if self.n_dropped or self.n_sliver:
            L.append(f"  dropped {self.n_dropped:,} collapsed faces and "
                     f"{self.n_sliver:,} zero-area slivers")
        if self.n_flipped:
            L.append(f"  turned {self.n_flipped:,} faces the right way out")
        L.append(f"  size {np.round(hi - lo, 3)}, "
                 f"centred at {np.round((lo + hi) / 2, 3)}")
        if self.watertight:
            L.append(f"  CLOSED. Volume {self.volume:.4f}")
        else:
            if self.boundary_edges:
                L.append(f"  NOT CLOSED: {self.boundary_edges:,} open edges. "
                         f"Tips near a hole may sit outside the shape; "
                         f"everywhere else is unaffected.")
            if self.nonmanifold_edges:
                L.append(f"  {self.nonmanifold_edges:,} edges have more than "
                         f"two faces on them, so the surface crosses itself "
                         f"there.")
        return "\n".join(L)


def closest_on_triangle(P, A, B, C):
    """The nearest point of each triangle to each query point.

    Not the nearest point of its PLANE, which is what a barycentric clamp
    gives and is wrong whenever the foot of the perpendicular falls off the
    triangle: there the answer lies on an edge or at a corner. Since a
    network is pushed back onto the surface after every relaxation step,
    and steps land off the edge of a triangle constantly, that difference
    is the whole accuracy of the thing.

    Ericson's region test, done for every point at once.
    """
    ab, ac = B - A, C - A
    ap = P - A
    d1 = np.einsum("ij,ij->i", ab, ap)
    d2 = np.einsum("ij,ij->i", ac, ap)
    bp = P - B
    d3 = np.einsum("ij,ij->i", ab, bp)
    d4 = np.einsum("ij,ij->i", ac, bp)
    cp = P - C
    d5 = np.einsum("ij,ij->i", ab, cp)
    d6 = np.einsum("ij,ij->i", ac, cp)
    va = d3 * d6 - d5 * d4
    vb = d5 * d2 - d1 * d6
    vc = d1 * d4 - d3 * d2

    def over(x):
        return np.where(np.abs(x) > 1e-30, x, 1.0)

    out = A.copy()
    done = (d1 <= 0) & (d2 <= 0)                      # corner A
    m = (~done) & (d3 >= 0) & (d4 <= d3)              # corner B
    out[m] = B[m]
    done |= m
    m = (~done) & (d6 >= 0) & (d5 <= d6)              # corner C
    out[m] = C[m]
    done |= m
    m = (~done) & (vc <= 0) & (d1 >= 0) & (d3 <= 0)   # edge AB
    t = (d1 / over(d1 - d3))[:, None]
    out[m] = A[m] + t[m] * ab[m]
    done |= m
    m = (~done) & (vb <= 0) & (d2 >= 0) & (d6 <= 0)   # edge AC
    t = (d2 / over(d2 - d6))[:, None]
    out[m] = A[m] + t[m] * ac[m]
    done |= m
    m = (~done) & (va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0)   # edge BC
    t = ((d4 - d3) / over((d4 - d3) + (d5 - d6)))[:, None]
    out[m] = B[m] + t[m] * (C[m] - B[m])
    done |= m
    m = ~done                                          # inside the face
    dn = over(va + vb + vc)
    out[m] = (A[m] + (vb / dn)[m, None] * ab[m]
              + (vc / dn)[m, None] * ac[m])
    return out


# ----------------------------------------------------------------------
# The shape to grow inside
# ----------------------------------------------------------------------
class VolumeDomain:
    """The inside of a closed mesh. `MaskDomain` one dimension up.

    The whole domain protocol is here: bounds, contains, inside_point,
    default_root, snap_inside, boundary_points, outline. Nothing else in
    the solver needs to know what kind of shape it is growing in.

    HOW INSIDE IS TOLD FROM OUTSIDE. Scatter a dense cloud of points over
    the surface, each carrying the direction its patch faces. For any
    query, find the nearest of those and ask which side of it the query
    sits on. One KD-tree, one lookup.

    Ray casting is the textbook alternative and is worse here. It is exact
    on a perfect mesh and catastrophic on an imperfect one, because a ray
    that slips through a hole gets the count wrong and a whole column of
    the shape reads as inside out. This degrades locally instead: a hole
    costs you the region around the hole and nothing else.

    Voxelising, which is what MaskDomain effectively does in the plane, was
    the other candidate. It works, but it is a hundred lines of scanline
    filling and it puts a resolution limit on thin features. This needs
    neither.

    The accuracy is set by how densely the surface is sampled, and the
    error is about half a sample spacing, always in the same direction:
    a point can read as inside when it is a hair outside. `inset` covers
    that by holding the growth region a little inside the surface, the
    same way every 2D domain here already does.
    """

    def __init__(self, mesh, n_samples=200_000, inset=0.004, seed=0,
                 grid_n=96, use_grid=True):
        self.mesh = mesh
        self.lo, self.hi = mesh.bounds()
        self.W = float(np.max(self.hi - self.lo))
        self.eps = float(inset) * self.W
        rng = np.random.default_rng(seed)
        n = int(min(max(n_samples, 20_000), 20 * max(len(mesh.faces), 1)))
        self.S, self.N = mesh.sample(n, rng)
        self.tree = cKDTree(self.S)
        self._deep = None
        self.grid_n = int(grid_n)
        self.use_grid = bool(use_grid)
        self._G = None
        self._n_grid = self._n_tree = 0

    # ---------------- the protocol ----------------
    def bounds(self):
        return self.lo.copy(), self.hi.copy()

    def shape_bounds(self):
        return self.lo.copy(), self.hi.copy()

    def signed(self, pts, workers=-1):
        """How far outside each point is. Negative is inside.

        Against the nearest TRIANGLE, not the nearest sample. The sample
        cloud is fast and it is wrong where it matters most: in a
        concavity the nearest sample can sit on a wall that faces the
        wrong way, so a point comfortably inside a dimple reads as
        outside. That is not academic. Measured on Joe's lung, it stopped
        the trunk stem dead two steps into the hilum, which is a dimple by
        definition, and `stem_len` was inoperative on any mesh as a
        result. The exact test says those points are inside, and so does
        ray parity.

        The sample cloud is still what `boundary_points`, `default_root`
        and `outline` use, where an approximate surface point is exactly
        what is wanted and speed matters more.
        """
        pts = np.atleast_2d(np.asarray(pts, float))
        if len(pts) == 0:
            return np.zeros(0)
        Q, N, dist, amb = self.mesh.nearest(pts)
        sgn = np.sign(np.einsum("ij,ij->i", pts - Q, N))
        sgn[sgn == 0] = 1.0
        if amb.any() and self.mesh.watertight:
            # only the ones the local test could not settle, which is a
            # small fraction: on the lung, well under one point in fifty
            inside = self.mesh.inside_parity(pts[amb])
            sgn[amb] = np.where(inside, -1.0, 1.0)
        return sgn * dist

    def _grid(self):
        """A coarse map of the same field, built once.

        The solver asks whether a point is inside millions of times: three
        samples along every edge of the routing graph, and several per node
        per sweep of every relaxation pass. Straight off the tree that is
        the whole cost of a build. Measured on the bean, 17.3 seconds for a
        draft of which 16.9 was this one question.

        So: sample the field on a grid once, and read it off with trilinear
        interpolation. That is only safe where the answer is not close, and
        it is easy to say where that is. The field changes by at most about
        1 for every 1 of distance, so an interpolated value further from
        zero than half a cell across cannot have the wrong sign. Points
        inside that band, which is a shell around the surface holding
        roughly a tenth of the shape, still go to the tree.

        Nothing is approximated, then: the grid decides only the cases that
        are not close, and every close case is answered exactly as before.
        """
        if self._G is not None:
            return self._G
        n = int(self.grid_n)
        pad = 1.5 * (self.hi - self.lo) / max(n - 3, 1)
        lo, hi = self.lo - pad, self.hi + pad
        ax = [np.linspace(lo[i], hi[i], n) for i in range(3)]
        X, Y, Z = np.meshgrid(*ax, indexing="ij")
        Q = np.stack([X.ravel(), Y.ravel(), Z.ravel()], axis=1)
        F = self.signed(Q).reshape(n, n, n)
        step = np.array([a[1] - a[0] for a in ax])
        self._G = (lo, step, F, float(np.linalg.norm(step)))
        return self._G

    def _interp(self, pts, lo, step, F, n):
        """Trilinear, in C. This was eight fancy-indexed corner terms in
        Python and it was then the single largest cost of a build, 8.5 s of
        14.9 on the lung, because the solver calls it thousands of times
        with a handful of points each. `map_coordinates` at order 1 is the
        same arithmetic without the Python."""
        c = ((pts - lo) / step).T
        return map_coordinates(F, c, order=1, mode="nearest")

    def contains(self, pts):
        pts = np.atleast_2d(np.asarray(pts, float))
        if len(pts) == 0:
            return np.zeros(0, bool)
        if not self.use_grid:
            return self.signed(pts) < -self.eps
        lo, step, F, diag = self._grid()
        n = F.shape[0]
        # anything outside the padded grid is outside the shape
        out = ((pts < lo).any(axis=1)
               | (pts > lo + step * (n - 1)).any(axis=1))
        v = np.full(len(pts), np.inf)
        q = ~out
        if q.any():
            v[q] = self._interp(pts[q], lo, step, F, n) + self.eps
        near = q & (np.abs(v) <= diag)
        if near.any():
            v[near] = self.signed(pts[near]) + self.eps
        self._n_grid += int(q.sum() - near.sum())
        self._n_tree += int(near.sum())
        return v < 0.0

    def contains_one(self, x, y, z):
        return bool(self.contains(np.array([[x, y, z]]))[0])

    def inside_point(self):
        """The deepest point in the shape, which for a bent organ is not
        the centre of its bounding box and may not even be inside it."""
        if self._deep is None:
            rng = np.random.default_rng(7)
            q = rng.uniform(self.lo, self.hi, (40_000, 3))
            s = self.signed(q)
            if not (s < 0).any():
                self._deep = 0.5 * (self.lo + self.hi)
            else:
                self._deep = q[int(np.argmin(s))]
        return self._deep.copy()

    def _step_in(self, P, j):
        """Take points sitting on the surface and put them properly inside.

        Stepping in along the surface normal is the obvious move and it is
        not enough on its own. In a concave dip it carries you TOWARD the
        centre of curvature, so the far wall gets nearer as you go and the
        measured depth grows more slowly than the step. Measured on the
        bean's notch, a step of twice the inset still came out at 0.7 of
        the inset deep, and one terminal in 12,963 sat in the shell where
        `contains` says no and `outside_count` counts it.

        So step, then CHECK, and step further where it did not take. Points
        that never make it are dropped: a tip that cannot be placed inside
        the shape has no business being a tip.
        """
        P = np.atleast_2d(np.asarray(P, float)).copy()
        j = np.atleast_1d(j)
        base, nrm = P.copy(), self.N[j]
        step = 2.0 * self.eps + 1e-9
        for _ in range(8):
            bad = ~self.contains(P)
            if not bad.any():
                break
            step *= 1.8
            P[bad] = base[bad] - nrm[bad] * step
        return P

    def default_root(self):
        """Top of the shape, just inside it. Y is up, which is what
        LightWave uses and what CircleDomain and BallDomain already do."""
        j = int(np.argmax(self.S[:, 1]))
        return self._step_in(self.S[j][None], [j])[0]

    def snap_inside(self, p):
        p = np.asarray(p, float).reshape(3)
        if self.contains(p[None])[0]:
            return p
        _, j = self.tree.query(p[None])
        return self._step_in(self.S[int(j[0])][None], [int(j[0])])[0]

    def boundary_points(self, spacing):
        """Roughly evenly spaced points just inside the surface.

        Stepped in off the skin deliberately. A point built exactly on a
        boundary lands outside it about half the time, by one unit in the
        last place of a float, and `outside_count` counts every one of
        those as the network leaving the shape. BallDomain met this and it
        cost real time.
        """
        import netgrow_target as tg
        area = float(np.linalg.norm(np.cross(
            self.mesh.verts[self.mesh.faces[:, 1]]
            - self.mesh.verts[self.mesh.faces[:, 0]],
            self.mesh.verts[self.mesh.faces[:, 2]]
            - self.mesh.verts[self.mesh.faces[:, 0]]), axis=1).sum() / 2.0)
        want = max(int(1.2 * area / max(spacing, 1e-9) ** 2), 12)
        rng = np.random.default_rng(11)
        P, N = self.mesh.sample(min(6 * want, 400_000), rng)
        keep = tg.thin(P, spacing, rng)
        _, j = self.tree.query(keep, workers=_workers(len(keep)))
        out = self._step_in(keep, j)
        return out[self.contains(out)]

    def outline(self, ax, **kw):
        """The shape's own extent, as a faint cloud of its surface. A true
        silhouette needs to know which way the picture is being looked at,
        and a Domain is not told; the preview draws its own."""
        rng = np.random.default_rng(5)
        P = self.S[rng.integers(0, len(self.S), min(4000, len(self.S)))]
        ax.plot(P[:, 0], P[:, 1], **{"color": "0.88", "marker": ".",
                                     "ls": "none", "ms": 0.6, "zorder": 0,
                                     **kw})


class SurfaceDomain:
    """The SKIN of a mesh, rather than the inside of it.

    Same protocol as every other shape here, plus one method that only a
    surface needs.

    WHY `project` EXISTS, AND WHY IT IS NOT OPTIONAL. Every other domain
    only ever has to VETO: a relaxation moves a node, asks whether that was
    legal, and undoes it if not. On a flat shape the midpoint of two
    neighbours is still inside, so the veto rarely fires and the smoothing
    works. On a curved skin the midpoint of two neighbours is always UNDER
    the surface, by the sagitta of the chord, and on a sphere at working
    spacing that is 0.023 of a spacing: far too small for any tolerance to
    catch. So the moves are all accepted and they compound. Six smoothing
    passes and up to twenty-four straightening passes each pull the chain a
    little further toward its own chord, and the network ends up pressed
    against the inner wall of the tolerance band instead of lying on the
    mesh. Nothing errors. It just quietly sinks off the model.

    The cure is to move and then PUT IT BACK: snap to the nearest sample,
    then take the closest point of that sample's own triangle. That is the
    standard surface-constrained Laplacian, and the relaxations in
    netgrow.py call it only when the domain offers it, so every flat shape
    behaves exactly as it always did.

    WHY `edge_ok` EXISTS. 3D Delaunay over points on a surface connects
    anything near in SPACE, and on a folded sheet the far layer is near in
    space and far away along the skin. Measured on two sheets 0.6 spacings
    apart, 46% of the edges surviving the length filter jumped the gap.
    Requiring the two endpoints to FACE the same way removed all of them
    and left every legitimate edge standing.
    """

    def __init__(self, mesh, n_samples=200_000, tol=0.02, seed=0):
        self.mesh = mesh
        self.lo, self.hi = mesh.bounds()
        self.W = float(np.max(self.hi - self.lo))
        self.tol = float(tol) * self.W
        rng = np.random.default_rng(seed)
        n = int(min(max(n_samples, 20_000), 40 * max(len(mesh.faces), 1)))
        self.S, self.N, self.F = mesh.sample(n, rng, faces=True)
        self.tree = cKDTree(self.S)
        self._mid = None

    # ---------------- the surface-only pair ----------------
    def project(self, pts, passes=2):
        """Put points back ON the surface. Two passes, because the first
        may cross into a different triangle's territory and the second
        catches that; a third never moved anything measurable."""
        P = np.atleast_2d(np.asarray(pts, float))
        V, T = self.mesh.verts, self.mesh.faces
        for _ in range(int(passes)):
            _, j = self.tree.query(P, workers=_workers(len(P)))
            f = T[self.F[j]]
            P = closest_on_triangle(P, V[f[:, 0]], V[f[:, 1]], V[f[:, 2]])
        return P

    def project_exact(self, pts, k=24):
        """The closest point of the mesh itself, from the k triangles with
        the nearest centres, where `project` uses the one triangle of the
        nearest SAMPLE.

        `project` is right for what it was written for, nudging a relaxed
        point back, and it is wrong near a VERTEX of a coarse mesh: there
        the nearest sample can lie on a neighbouring triangle, whose
        closest point is the vertex itself. At the pole of Joe's 162-point
        sphere a trunk step of 0.013 came back exactly where it started,
        every time, so the trunk could not leave the pole. A first version
        of this took the 16 nearest samples instead, and was still wrong
        for 1 point in 107 on that sphere, which has only 40 samples per
        triangle. Against a brute force over every triangle of Joe's
        platelet mesh, which has long thin ones: right for 2,999 of 3,000
        points, and the last one off by 0.01% of the mesh's width. Only
        the trunk walk calls this, a dozen points, so the cost is nothing,
        and leaving `project` alone keeps every network grown on a skin as
        it was."""
        return self.mesh.nearest(np.atleast_2d(np.asarray(pts, float)),
                                 k=k)[0]

    def normals(self, pts):
        _, j = self.tree.query(np.atleast_2d(pts), workers=1)
        return self.N[j]

    def edge_ok(self, pts, edges):
        """Keep an edge only if its two ends face the same way. This is
        what stops the lattice stitching a fold shut."""
        na = self.normals(pts[edges[:, 0]])
        nb = self.normals(pts[edges[:, 1]])
        return np.einsum("ij,ij->i", na, nb) > 0.0

    def scatter(self, r, rng, seed_at=None):
        """Evenly spaced points ON the surface, at separation r.

        The box samplers cannot do this: a lattice filling the bounding
        box almost never lands on a two-dimensional skin, and clipping it
        to a tolerance band gives a smear, not a lattice. So the surface
        supplies its own, and `sample_points` asks the shape first.

        Dense random surface points, thinned to the asked separation. There
        is no regular lattice to lay on an arbitrary surface the way hex
        and FCC are laid in a box, so the scatter IS the equivalent and
        the jitter is inherent rather than a control. Thinning is cheap
        here, 0.05 s for 80,000 candidates, because it throws darts at a
        set of candidates rather than at the whole surface.
        """
        import netgrow_target as tg
        want = max(int(1.4 * self.mesh.area() / max(r * r, 1e-12)), 16)
        n = int(min(max(10 * want, 4000), 800_000))
        P, _N = self.mesh.sample(n, rng)
        K = tg.thin(P, r, rng)
        if seed_at is not None:
            p0 = self.project(np.asarray(seed_at, float).reshape(1, 3))[0]
            if len(K):
                K = K[np.linalg.norm(K - p0, axis=1) > 0.6 * r]
            K = np.vstack([p0[None, :], K])
        return K

    # ---------------- the ordinary protocol ----------------
    def bounds(self):
        return self.lo.copy(), self.hi.copy()

    def shape_bounds(self):
        return self.lo.copy(), self.hi.copy()

    def contains(self, pts):
        """On the surface, within a tolerance. Its job here is to throw
        away the chords 3D Delaunay draws straight through the middle of
        the shape; the length filter and `edge_ok` do the rest."""
        P = np.atleast_2d(np.asarray(pts, float))
        if len(P) == 0:
            return np.zeros(0, bool)
        return np.linalg.norm(P - self.project(P, passes=1),
                              axis=1) <= self.tol

    def inside_point(self):
        """Where a trunk aims when nothing says otherwise. On a solid that
        is the deepest point; on a skin there is no deep, so it is the
        middle of the shape put back onto the surface."""
        if self._mid is None:
            self._mid = self.project(
                (0.5 * (self.lo + self.hi))[None])[0]
        return self._mid.copy()

    def default_root(self):
        return self.S[int(np.argmax(self.S[:, 1]))].copy()

    def snap_inside(self, p):
        return self.project(np.asarray(p, float).reshape(1, 3))[0]

    def boundary_points(self, spacing):
        """The mesh's own open edge, resampled. An open surface has a rim
        and it is the exact analogue of the 2D shape's outline, so
        `boundary_inlets` and `LineTarget.rim_of` keep their meanings. A
        CLOSED surface has no rim and honestly returns none, which is
        worth knowing rather than discovering in the solve."""
        import netgrow_target as tg
        e = self.mesh.boundary_loops()
        if not len(e):
            return np.zeros((0, 3))
        A, B = self.mesh.verts[e[:, 0]], self.mesh.verts[e[:, 1]]
        L = np.linalg.norm(B - A, axis=1)
        k = np.maximum(np.ceil(L / max(spacing * 0.5, 1e-9)), 1).astype(int)
        pts = [A]
        for m in range(1, int(k.max()) + 1):
            sel = k >= m
            t = (m / k[sel])[:, None]
            pts.append(A[sel] + t * (B[sel] - A[sel]))
        P = np.vstack(pts)
        return tg.thin(P, spacing, np.random.default_rng(11))

    def outline(self, ax, **kw):
        rng = np.random.default_rng(5)
        P = self.S[rng.integers(0, len(self.S), min(4000, len(self.S)))]
        ax.plot(P[:, 0], P[:, 1], **{"color": "0.88", "marker": ".",
                                     "ls": "none", "ms": 0.6, "zorder": 0,
                                     **kw})


# ----------------------------------------------------------------------
# Trunks, and the one call that does everything
# ----------------------------------------------------------------------
def trunks_of(layers):
    """Every two-point polygon in the file, as the pair of points it joins.

    A two-point polygon is unmistakable, so trunks can share a layer with
    the volume or sit in their own. Their order in the file is their order
    here: first arterial, second venous.
    """
    out = []
    for L in layers:
        for e in L.lines:
            a, b = L.verts[int(e[0])], L.verts[int(e[1])]
            if np.linalg.norm(b - a) > 1e-12:
                out.append((a.copy(), b.copy()))
    return out


def _entry(dom, a, b, tries=40):
    """Where a segment from a to b first gets inside the shape, or None if
    it never does. Coarse sweep to bracket it, then bisection."""
    t = np.linspace(0.0, 1.0, 65)
    inside = dom.contains(a[None] + t[:, None] * (b - a)[None])
    if not inside.any():
        return None
    k = int(np.argmax(inside))
    if k == 0:
        return a.copy()
    lo, hi = t[k - 1], t[k]
    for _ in range(int(tries)):
        m = 0.5 * (lo + hi)
        if dom.contains((a + m * (b - a))[None])[0]:
            hi = m
        else:
            lo = m
    return a + hi * (b - a)


def orient_trunk(dom, a, b):
    """Which end of a two-point polygon is the base, and which way the
    trunk sets off. Returns (root, direction, what was decided and why).

    THE PROBLEM. A two-point polygon has a point order in the file, and
    that order decides everything, but you cannot SEE it in Modeller. Joe
    raised this before drawing a second one, which was the right moment:
    a convention you cannot check is a convention you will get wrong.

    THE RULE, and it needs nothing to be remembered. **Draw the polygon so
    that the base end sticks out through the surface.** A vessel enters an
    organ from outside, so that is what anyone would draw anyway, and it
    is visible: you can see which end is poking out. Point order is then
    irrelevant, and flipping the polygon changes nothing.

    Everything else is a fallback, and each one says out loud what it
    assumed so a wrong guess is caught by reading the report rather than
    by wondering why the picture looks odd:

    - **One end out, one end in.** The out end is the base. The root is
      placed where the polygon actually crosses the surface, not at the
      nearest bit of surface, so the trunk enters where it was drawn to.
    - **Both ends inside.** Nothing sticks out, so the end NEARER the
      surface is taken as the base, on the grounds that a trunk still
      comes from outside even when it was drawn short. Point order breaks
      an exact tie.
    - **Both ends outside, but the line passes through.** The polygon is a
      chord. The root goes where it enters and the direction is along it.
    - **Both ends outside and it misses entirely.** There is nothing to
      infer, so the nearer end is snapped to the shape and the direction
      is kept. This one is worth reading in the report, because it usually
      means the polygon was drawn beside the organ rather than into it.
    """
    d = b - a
    n = float(np.linalg.norm(d))
    if n < 1e-12:
        return a.copy(), np.array([0.0, -1.0, 0.0]), "a trunk of no length"
    if dom is None:
        return a.copy(), d.copy(), "no shape to check against, so point order"
    sa, sb = (float(x) for x in dom.signed(np.stack([a, b])))

    if (sa < 0) != (sb < 0):
        out, inn, so = (b, a, sb) if sa < 0 else (a, b, sa)
        root = _entry(dom, out, inn)
        root = inn.copy() if root is None else root
        return (root, inn - out,
                f"the end {so:.2f} outside the shape is the base, and the "
                f"trunk enters where the polygon crosses the surface")

    if sa < 0 and sb < 0:
        first, second = (a, b) if sa >= sb else (b, a)
        return (first.copy(), second - first,
                f"both ends are inside ({sa:.2f} and {sb:.2f} deep), so the "
                f"end nearer the surface is taken as the base")

    root = _entry(dom, a, b)
    if root is not None:
        return (root, d.copy(),
                "both ends are outside but the line passes through, so the "
                "trunk enters where it crosses")
    near = a if sa <= sb else b
    return (dom.snap_inside(near), d.copy(),
            f"BOTH ENDS ARE OUTSIDE THE SHAPE and the line misses it "
            f"({sa:.2f} and {sb:.2f} out). The nearer end has been pulled "
            f"onto the surface and the direction kept. Check this is what "
            f"you meant.")


def _trunk_name(i, n):
    """What the app calls the i-th of n trunk polygons in a file."""
    if n == 1:
        return "trunk"
    return "artery" if i == 0 else "vein" if i == 1 else f"trunk {i + 1}"


def _mesh_warnings(m, meshes, closed_needed):
    """What about a mesh is worth telling Joe before he grows anything.

    Short, plain sentences for the Shape tab. The report says all of this
    too, but only in a tooltip over the shape's name, and it was not read:
    sphere_v002 reported "NOT CLOSED: 8 open edges" and a trunk polygon
    missing the shape, and the solve's own message then blamed the
    density. An open mesh is only a warning INSIDE one, because the inside
    test needs a closed surface; a skin may be open, and its rim is its
    outline.
    """
    w = []
    if len(meshes) > 1:
        w.append(f"{len(meshes) - 1} other layer(s) with faces are ignored; "
                 f"only the layer with the most faces, {m.name}, is the "
                 f"shape")
    if closed_needed and m.boundary_edges:
        w.append(f"the mesh is not closed: {m.boundary_edges:,} open edges")
    # Sheets meeting along an edge are a fault INSIDE a volume, where the
    # inside test needs one closed surface, and not on a skin, where the
    # network crosses from sheet to sheet like any other bend: Joe's open
    # test mesh, one sheet splitting into two, grew along both. So on a
    # skin it is said in grey by `_skin_notes`, not here.
    if closed_needed and m.nonmanifold_edges:
        w.append(f"{m.nonmanifold_edges:,} edges have more than two faces "
                 f"on them")
    # Only ORDINARY edges count. A junction always "disagrees", so counting
    # it put a red line on a mesh drawn perfectly.
    if m.bad_winding:
        w.append(f"on {m.bad_winding:,} edges the faces still disagree "
                 f"about which side is out, and the network cannot cross "
                 f"them")
    return w


def _skin_notes(m):
    """Grey lines for the Shape tab about a skin: things worth knowing that
    are not faults."""
    if not m.nonmanifold_edges:
        return []
    return [f"{m.nonmanifold_edges:,} edges are shared by more than two "
            f"faces, where sheets meet. That is fine on a surface: the "
            f"network crosses from one sheet to the next wherever they bend "
            f"less than 90 degrees from each other."]


# How far from the surface normal a skin polygon may lean and still count
# as standing straight up. Above the facet noise of a coarse sphere, where
# a polygon drawn exactly along the pole's axis reads 10 degrees off by the
# nearest facet alone, and well short of anything drawn leaning on purpose.
SKIN_STANDING_DEG = 20.0


def _skin_normal(dom, p):
    """The surface's outward direction at p, averaged over a small patch so
    one facet of a coarse mesh does not decide it."""
    idx = dom.tree.query_ball_point(np.asarray(p, float), 0.03 * dom.W)
    if len(idx) < 3:
        _, idx = dom.tree.query(np.asarray(p, float)[None], k=8)
        idx = np.atleast_1d(idx[0])
    n = dom.N[np.asarray(idx, int)].sum(axis=0)
    ln = np.linalg.norm(n)
    return n / ln if ln > 1e-12 else dom.normals(np.asarray(p)[None])[0]


def orient_trunk_skin(dom, a, b):
    """Where a trunk starts on a SKIN and which way it runs along it.
    Returns (root, direction, what was decided and why); a direction of
    zero length means the trunk has no run.

    The rule, from Joe's sphere of 17 September 2026, is the one anybody
    draws without being told: a vessel arriving at a membrane from
    outside. **The end nearer the surface is where the trunk touches down**,
    so point order does not matter, as it already does not inside a
    volume. **The way the polygon leans is the way the trunk runs** along
    the skin, taken as the part of it lying along the surface. **A polygon
    standing straight up says where and not which way**, so that trunk
    starts where it meets the surface with no run of its own. **At the
    edge of an open sheet, one pointing off the sheet** is a vessel coming
    in from beyond the edge, and the trunk runs the other way, into it.

    Before this, the base was the FIRST point, invisible in Modeler, and
    the direction was used as drawn, so a polygon standing out of the
    skin sent the trunk off the surface and cut it off from everything.

    A polygon lying flat along the surface is also read, as the fully
    leaned case. Both its ends are on the surface, so nothing says which is
    the base, and the first point is taken; lift the far end a little to
    make it plain.
    """
    ends = np.stack([a, b]).astype(float)
    on = dom.project(ends)
    off = np.linalg.norm(ends - on, axis=1)
    if abs(off[0] - off[1]) <= 0.01 * dom.W:
        base, far, how = 0, 1, ("both ends are on the surface, so the first "
                                "point is the base")
    else:
        base = int(np.argmin(off))
        far = 1 - base
        how = "the end nearer the surface is the base"
    root = on[base]
    d = ends[far] - ends[base]
    if np.linalg.norm(d) < 1e-12:
        return root, np.zeros(3), "a trunk of no length, so it has no run"
    n = _skin_normal(dom, root)
    t = d - (d @ n) * n
    lean = np.degrees(np.arcsin(min(np.linalg.norm(t) / np.linalg.norm(d),
                                    1.0)))
    if lean < SKIN_STANDING_DEG:
        return (root, np.zeros(3),
                f"{how}; it stands {lean:.0f} degrees off straight out, so "
                f"the trunk starts there with no run along the skin")
    t = t / np.linalg.norm(t)
    # AT THE EDGE of an open sheet, a polygon pointing OFF it is a vessel
    # arriving from beyond the edge, the way a 2D trunk comes in from
    # outside the outline, and the trunk runs the other way, into the
    # sheet. Without this it ran off the edge, took none of its steps and
    # ignored the length control: Joe's open test mesh, 18 September 2026.
    # Which way has surface is asked by a short step each way; where both
    # do, which is anywhere but an edge, it runs the way it leans.
    def surface_goes(u):
        h = 0.02 * dom.W
        c = dom.project_exact((root + h * u)[None])[0]
        return np.linalg.norm(c - root) > 0.5 * h
    if not surface_goes(t) and surface_goes(-t):
        return (root, -t,
                f"{how}; it sits at an edge of the surface and points off "
                f"it, so the trunk runs the other way, into the surface")
    return (root, t,
            f"{how}; the trunk runs along the skin the way it leans, "
            f"{lean:.0f} degrees from straight out")


def load_surface(path, n_samples=200_000, tol=0.02, verbose=False):
    """Read a file and hand back its SKIN to grow on, plus any trunks.

    Same shape of answer as `load`, which gives you the inside instead.
    A surface may be open, and an open one is the good case: its rim is
    the exact analogue of a 2D shape's outline.
    """
    layers = read_layers(path)
    solid = [L for L in layers if len(L.faces)]
    if not solid:
        raise ValueError(f"{path} has no faces in it, so there is no "
                         f"surface to grow on. Layers found: {layers}")
    meshes = [Mesh(L.verts, L.faces, name=L.name).orient() for L in solid]
    m = max(meshes, key=lambda q: len(q.faces))
    dom = SurfaceDomain(m, n_samples=n_samples, tol=tol)
    rim = m.boundary_loops()
    lines = [f"{os.path.basename(path)}: {len(layers)} layer"
             f"{'s' if len(layers) != 1 else ''}", m.report(),
             f"  growing on the SKIN"
             + (f", which is open: {len(rim)} edges make its rim"
                if len(rim) else ", which is closed, so it has no rim and "
                                 "terminals must come from the interior "
                                 "sprinkle or a target")]
    warn = _mesh_warnings(m, meshes, closed_needed=False)
    lines += [f"  CHECK: {w}" for w in warn if "other layer" in w]
    tk, notes = [], _skin_notes(m)
    raw = trunks_of(layers)
    for i, (a, b) in enumerate(raw):
        root, aim, why = orient_trunk_skin(dom, a, b)
        tk.append((root, aim))
        name = _trunk_name(i, len(raw))
        head = (f"heading {np.round(aim / np.linalg.norm(aim), 2)}"
                if np.linalg.norm(aim) > 0 else "with no run")
        lines.append(f"  {name}: starts at {np.round(root, 2)} {head}")
        lines.append(f"    {why}")
        if np.linalg.norm(aim) == 0:
            # not a fault, but the trunk length control does nothing for
            # this trunk, and that is worth seeing on the panel
            notes.append(f"the {name} polygon stands straight out, so that "
                         f"trunk starts where it meets the surface, with no "
                         f"run. Lean it to give it one.")
    dom.warnings = warn
    dom.notes = notes
    rep = "\n".join(lines)
    if verbose:
        print(rep)
    return dom, tk, rep


def load(path, n_samples=200_000, inset=0.004, verbose=False):
    """Read a file and hand back what the solver needs.

    Returns (VolumeDomain, trunks, report). The biggest closed thing in
    the file is taken as the volume, because a file may carry trunks, a
    reference plane, or an old draft alongside it, and the volume is the
    one with the faces.
    """
    layers = read_layers(path)
    solid = [L for L in layers if len(L.faces)]
    if not solid:
        raise ValueError(f"{path} has no faces in it, so there is no volume "
                         f"to fill. Layers found: {layers}")
    meshes = [Mesh(L.verts, L.faces, name=L.name).orient() for L in solid]
    m = max(meshes, key=lambda q: len(q.faces))
    # A flat mesh has no inside, and filling one ended in "float division
    # by zero" from the inside test's grid. Say what it is instead.
    V = m.verts[np.unique(m.faces)]
    sv = np.linalg.svd(V - V.mean(axis=0), compute_uv=False)
    if len(sv) < 3 or sv[2] <= 1e-9 * max(sv[0], 1e-300):
        raise ValueError(
            f"{os.path.basename(path)} is flat, so it has no inside to "
            f"fill. Set grow to On its surface to grow a network on it.")
    lines = [f"{os.path.basename(path)}: {len(layers)} layer"
             f"{'s' if len(layers) != 1 else ''}", m.report()]
    if len(meshes) > 1:
        lines.append(f"  ({len(meshes) - 1} other layer(s) with faces were "
                     f"ignored; the biggest is the volume)")
    dom = VolumeDomain(m, n_samples=n_samples, inset=inset)
    raw = trunks_of(layers)
    if not raw:
        lines.append("  no two-point polygons, so the root defaults to the "
                     "top of the shape")
    warn = _mesh_warnings(m, meshes, closed_needed=True)
    tk = []
    for i, (a, b) in enumerate(raw):
        root, aim, why = orient_trunk(dom, a, b)
        tk.append((root, aim))
        name = _trunk_name(i, len(raw))
        lines.append(f"  {name}: enters at {np.round(root, 2)} heading "
                     f"{np.round(aim / np.linalg.norm(aim), 2)}")
        lines.append(f"    {why}")
        # Checked on the ANSWER, not the drawing. On Joe's sphere_v002 the
        # nearest surface to the polygon was a flap facing sideways, so
        # stepping "in" from it walked sideways off the flap and the root
        # came out 2.4 from the centre of a sphere of radius 1. Nothing
        # said so, and the solve then failed as "no lobules".
        if not dom.contains(np.asarray(root, float)[None])[0]:
            w = (f"the {name} polygon's root could not be placed inside "
                 f"the shape: it came out at "
                 f"({', '.join(f'{x:.2f}' for x in root)}), outside it")
            warn.append(w)
            lines.append(f"    CHECK: {w}")
        elif why.startswith("BOTH ENDS ARE OUTSIDE"):
            warn.append(f"the {name} polygon does not cross the surface, so "
                        f"its nearer end was pulled onto it and its "
                        f"direction kept, which may point out of the shape")
    dom.warnings = warn
    rep = "\n".join(lines)
    if verbose:
        print(rep)
    return dom, tk, rep
