"""
netgrow_lwo.py

Write a Mesh from netgrow_mesh.py as a LightWave LWO2 object.

WHY, IN ONE PARAGRAPH
---------------------
OBJ has no slot for a per-vertex float, so it can carry the geometry, the
UVs and the normals and nothing else. Everything Joe asked for beyond the
shape (vertex colours matching the 2D render, and weight maps for flow,
depth, radius, artery/vein and the fade between them) needs a format with
vertex maps. LWO2 has
them natively, and LightWave reads it without an import step.

THE FORMAT, IN ONE PARAGRAPH
----------------------------
LWO2 is IFF: big-endian, a FORM header, then tagged chunks. Every chunk is
a 4-byte tag, a 4-byte length, then that many bytes, padded to an even
length with a byte that the length does NOT count. Sub-chunks inside SURF
use a 2-byte length instead. The one part that bites is VX, the variable
index: below 0xFF00 it is a plain 2-byte integer, at or above it a 4-byte
integer with 0xFF in the top byte. Any network past about 65,000 points
uses both forms in the same array, so the packing has to be per element.

TWO CONVENTIONS THAT DIFFER FROM OBJ, AND ONE ROOT CAUSE
--------------------------------------------------------
The first LWO came out of LightWave both mirrored in z AND inside out.
Those look like two bugs and are one: LightWave's OBJ importer negates z on
the way in, and, being a sane importer, reverses the winding to match,
because mirroring one axis flips a polygon's orientation. So the pair that
is correct in LightWave's own space is (z-negated points, reversed winding),
and the OBJ Joe verified had been through exactly that. Writing unmirrored
points with reversed winding gives mirrored geometry carrying the winding
for its mirror image, which is precisely both symptoms.

So the file negates z as well, and the LWO is then geometrically identical
to what the OBJ import produces. Both remain flags (`flip_z`,
`flip_winding`) because neither is something I can test from here.

LightWave computes its own vertex normals from the smoothing angle in the
surface, so the exact normals the OBJ carries are not written here. SMAN is
set wide enough that the tubes come out smooth.
"""

import struct
import numpy as np

from netgrow_mesh import SURF_NAMES, SURF_COLOR, UV_NAMES


# ----------------------------------------------------------------------
# IFF plumbing
# ----------------------------------------------------------------------
def _pad(b):
    """IFF pads a chunk to an even length, and the length does not count it."""
    return b + b"\x00" if len(b) & 1 else b


def _s0(txt):
    return _pad(txt.encode("ascii", "replace") + b"\x00")


def _chunk(tag, data):
    return tag + struct.pack(">I", len(data)) + _pad(data)


def _sub(tag, data):
    return tag + struct.pack(">H", len(data)) + _pad(data)


def _pack_ints(vals, plain):
    """Big-endian integers, each 2 bytes or 4. `plain` marks entries that are
    ordinary U2 counts rather than VX indices; a VX at or above 0xFF00 goes
    to 4 bytes with 0xFF in the top byte."""
    vals = np.asarray(vals, np.int64).ravel()
    plain = np.asarray(plain, bool).ravel()
    small = plain | (vals < 0xFF00)
    if small.all():
        return vals.astype(">u2").tobytes()
    lens = np.where(small, 2, 4)
    offs = np.concatenate([[0], np.cumsum(lens)])
    buf = np.zeros(int(offs[-1]), np.uint8)
    at = offs[:-1]
    sb = vals[small].astype(">u2").view(np.uint8).reshape(-1, 2)
    so = at[small]
    for i in range(2):
        buf[so + i] = sb[:, i]
    lb = (vals[~small] | 0xFF000000).astype(">u4").view(np.uint8).reshape(-1, 4)
    lo = at[~small]
    for i in range(4):
        buf[lo + i] = lb[:, i]
    return buf.tobytes()


def _pack_records(idx_cols, floats):
    """Per record: one or more VX indices, then float32 values."""
    idx_cols = [np.asarray(c, np.int64).ravel() for c in idx_cols]
    nrec = len(idx_cols[0])
    d = 0 if floats is None else floats.shape[1]
    widths = [np.where(c < 0xFF00, 2, 4) for c in idx_cols]
    lens = sum(widths) + 4 * d
    offs = np.concatenate([[0], np.cumsum(lens)])
    buf = np.zeros(int(offs[-1]), np.uint8)
    at = offs[:-1].copy()
    for c, w in zip(idx_cols, widths):
        small = c < 0xFF00
        sb = c[small].astype(">u2").view(np.uint8).reshape(-1, 2)
        so = at[small]
        for i in range(2):
            buf[so + i] = sb[:, i]
        lb = (c[~small] | 0xFF000000).astype(">u4").view(np.uint8).reshape(-1, 4)
        lo = at[~small]
        for i in range(4):
            buf[lo + i] = lb[:, i]
        at = at + w
    if d:
        fb = np.ascontiguousarray(floats, ">f4").view(np.uint8).reshape(nrec, 4 * d)
        for i in range(4 * d):
            buf[at + i] = fb[:, i]
    return buf.tobytes()


# ----------------------------------------------------------------------
# Chunks
# ----------------------------------------------------------------------
def _pols(polys, counts):
    """POLS FACE. Each polygon is a U2 vertex count then that many VX."""
    parts = [b"FACE"]
    for P, c in zip(polys, counts):
        if not len(P):
            continue
        vals = np.empty((len(P), c + 1), np.int64)
        vals[:, 0] = c
        vals[:, 1:] = P
        plain = np.zeros((len(P), c + 1), bool)
        plain[:, 0] = True
        parts.append(_pack_ints(vals, plain))
    return _chunk(b"POLS", b"".join(parts))


def _ptag(surf_ids, tag_of_surf):
    """PTAG SURF. Per polygon: VX polygon index, U2 tag index."""
    vals = np.empty((len(surf_ids), 2), np.int64)
    vals[:, 0] = np.arange(len(surf_ids))
    vals[:, 1] = [tag_of_surf[int(s)] for s in surf_ids]
    plain = np.zeros((len(surf_ids), 2), bool)
    plain[:, 1] = True
    return _chunk(b"PTAG", b"SURF" + _pack_ints(vals, plain))


def _ptag_raw(kind, values, polys=None):
    """PTAG of any type: per polygon, a VX index then a U2 TAGS index.

    COLR is LightWave's sketch colour. Its value is an index into TAGS,
    the same as SURF's is, and the tag it points at is the colour's name.
    `polys` names which polygons get an entry; the rest are left out and
    show as no colour."""
    values = np.asarray(values, np.int64).ravel()
    polys = (np.arange(len(values)) if polys is None
             else np.asarray(polys, np.int64).ravel())
    vals = np.empty((len(values), 2), np.int64)
    vals[:, 0] = polys
    vals[:, 1] = values
    plain = np.zeros((len(values), 2), bool)
    plain[:, 1] = True
    return _chunk(b"PTAG", kind + _pack_ints(vals, plain))


def _vmap(kind, name, idx, values):
    d = values.shape[1]
    head = kind + struct.pack(">H", d) + _s0(name)
    return _chunk(b"VMAP", head + _pack_records([idx], values))


def _vmad(kind, name, pt, poly, values):
    d = values.shape[1]
    head = kind + struct.pack(">H", d) + _s0(name)
    return _chunk(b"VMAD", head + _pack_records([pt, poly], values))


def _surf(name, rgb, smooth_deg=89.0, sided=1):
    body = _s0(name) + _s0("")
    body += _sub(b"COLR", struct.pack(">fffH", *rgb, 0))
    body += _sub(b"DIFF", struct.pack(">fH", 0.9, 0))
    body += _sub(b"SPEC", struct.pack(">fH", 0.2, 0))
    body += _sub(b"GLOS", struct.pack(">fH", 0.4, 0))
    body += _sub(b"SMAN", struct.pack(">f", np.radians(smooth_deg)))
    body += _sub(b"SIDE", struct.pack(">H", sided))
    return _chunk(b"SURF", body)


# ----------------------------------------------------------------------
# Top level
# ----------------------------------------------------------------------
# "size" was here and is gone: measured, it was "radius" through a
# straight line, and its clip flattened 49.4% of the points to zero.
# "side" is written only when the network has two, which the mesher
# decides by not putting it in mesh.attr at all.
# "grown" is request 33 and is written only when asked for, which the
# mesher decides by not putting it in mesh.attr at all, the same way
# "side" is handled.
WEIGHTS = ("radius", "flow", "depth", "side", "side_fade", "steady",
           "grown", "tree_depth", "tree_grown")

# LightWave's 13 sketch colours, in its own order, taken from the strings
# in libgcore and confirmed against LightWave's own gizmo objects.
#
# THE THING TO KNOW, and it cost a wrong export: a sketch colour is NOT a
# number. PTAG COLR holds an index into the TAGS chunk exactly the way
# PTAG SURF does, and the tag it points at is the colour's NAME. Writing
# the colour number straight into the PTAG produces a file Modeler opens
# happily and shows no sketch colours in at all, which is what Joe saw.
# LightWave's own axes.lwo has TAGS ['Blue','Green','Red','Blue','Green',
# 'Red'], the first three being colours and the last three surfaces that
# happen to share the words, and its COLR entries point at 0, 1 and 2.
#
# The order runs dark to light, so a depth banding comes out as a natural
# gradient from the trunk outward.
SKETCH_NAMES = ("Black", "DkBlu", "DkGrn", "DkRed", "Purple", "Brown",
                "Gray", "Blue", "Green", "Red", "Magen", "Orang", "White")


def _prep(mesh, flip_z, flip_winding):
    """One mesh's arrays, mirrored and rewound if this file is mirroring."""
    V = np.asarray(mesh.V, float).copy()
    if flip_z:
        V[:, 2] = -V[:, 2]
    q = mesh.quads[:, ::-1] if flip_winding else mesh.quads
    t = mesh.tris[:, ::-1] if flip_winding else mesh.tris
    qs = mesh.qs[:, ::-1] if flip_winding else mesh.qs
    ts = mesh.ts[:, ::-1] if flip_winding else mesh.ts
    # A two-point polygon has no facing, so the z flip does not reverse it
    # and neither does the winding flip. Leaving it alone keeps its two
    # ends, and so the direction of any texture along it, the right way up.
    ln = getattr(mesh, "lines", np.zeros((0, 2), np.int64))
    ls = getattr(mesh, "ls", np.zeros((0, 2), np.int64))
    lsurf = getattr(mesh, "line_surf", np.zeros(0, np.int64))
    names = getattr(mesh, "surf_names", None) or {}
    return dict(mesh=mesh, V=V, quads=q, tris=t, qs=qs, ts=ts, lines=ln,
                ls=ls, line_surf=lsurf,
                surfs=[int(s) for s in mesh.surfaces()],
                names={int(k): str(v) for k, v in names.items()})


def write_lwo(mesh, path, name="network", flip_z=None, flip_winding=None,
              weights=WEIGHTS, uv=True, colors=True, color_type="RGBA",
              smooth_deg=89.0, uv_names=UV_NAMES, sketch=True, extra=None):
    """Write a Mesh as LWO2.

    extra: further meshes, as [(layer name, mesh), ...], each written as
           its own LAYER of the same file. This is how a second network
           travels with the first instead of in a file beside it: Joe asked
           for exactly that, because two files are two things to keep
           together and line up. Give each mesh its own MeshParams.surface
           and the layers also carry different surface names, so they can
           be selected apart inside a layer as well as between layers.
    weights: which of the mesh's per-point values become weight maps. All
             run 0 to 1, which LightWave shows as 0 to 100%, except side,
             which is +1 arterial, -1 venous, 0 capillary, and side_fade,
             which runs +1 on the arteries through 0 in the middle of each
             capillary to -1 on the veins, for one surface and a gradient.
    color_type: "RGBA" or "RGB". Modeler lists both, but Layout's Vertex
             Colour node did not offer the RGB map, and RGBA is the form
             LightWave's own tools write, so it is the default.
    uv, colors, weights: each can be turned off to keep the file small.
             Measured on the lung, the UV maps are the expensive ones.
    sketch: write per-polygon sketch colours when the mesher supplied them.
             MeshParams.sketch decides whether it did.
    Endomorphs are written whenever the mesher supplied any, as MORF vmaps
             named "Group.Name" so Morph Mixer groups them. Only the points
             that actually move are stored, which is why a network full of
             polylines costs almost nothing for one.
    uv_names: what the UV maps are called in the file, in order: the tube
             unwrap, the tree layout, and the alternate tree layout. LWO2
             holds any number of TXUV maps side by side, so they all arrive
             in LightWave and you pick one per texture.
    """
    # Whether to mirror. LightWave's OBJ importer negates z on the way in
    # and reverses the winding to match, so for a network with no external
    # reference the file negates z too and the LWO then lands exactly
    # where the OBJ import would.
    #
    # A network grown INSIDE a mesh is the case that breaks. Its points are
    # already in that mesh's own LightWave coordinates, read straight out
    # of an LWO, so mirroring them puts the network beside the organ
    # instead of in it. Joe brought one into Modeller and found it flipped
    # across z; mirroring it back made it fit exactly. So a mesh that says
    # it carries world coordinates is written as it stands.
    #
    # The two flags move together on purpose. Negating one axis reverses
    # every polygon's orientation, so a z flip without a winding flip gives
    # geometry that is mirrored AND inside out, which is how this was first
    # found. Either pass both or pass neither.
    #
    # It is decided ONCE, from the first mesh, and applied to every layer.
    # Deciding per layer would mirror one network and not the other, which
    # is the one way to get this wrong that leaves each layer looking
    # individually correct.
    world = bool(getattr(mesh, "world", False))
    if flip_z is None:
        flip_z = not world
    if flip_winding is None:
        flip_winding = not world

    layers = [(name, mesh)] + [(str(n), m) for n, m in (extra or [])]
    preps = [_prep(m, flip_z, flip_winding) for _n, m in layers]

    # ---- sketch colours have to be worked out BEFORE the TAGS chunk,
    # because their names live in it alongside the surface names and push
    # every surface index along. Only the colours actually used are
    # listed, which is what LightWave's own files do. The bands are
    # gathered across EVERY layer first, so one shared list serves them
    # all and no layer's COLR points at the wrong name.
    bands, used = [], set()
    for P in preps:
        b = None
        m = P["mesh"]
        if sketch and "sketch" in m.attr and (len(P["quads"]) or len(P["tris"])
                                              or len(P["lines"])):
            sk = np.asarray(m.attr["sketch"], float)
            firsts = np.concatenate([a[:, 0] for a in
                                     (P["quads"], P["tris"], P["lines"])
                                     if len(a)])
            b = np.clip(np.rint(sk[firsts]), 0, len(SKETCH_NAMES)).astype(int)
            used |= {int(x) for x in np.unique(b) if 1 <= x <= len(SKETCH_NAMES)}
        bands.append(b)
    used = sorted(used)
    color_tags = [SKETCH_NAMES[b - 1] for b in used]
    where = {b: i for i, b in enumerate(used)}

    # TAGS is ONE list shared by COLR and SURF, so the colour names sit in
    # front of the surface names and shift every surface index along. Keep
    # the surface names separately: zipping `surfs` against the combined
    # list writes the SURF chunks under colour names, which is a bug this
    # code had for about ten minutes.
    #
    # A surface id means the same thing in every layer unless a mesh
    # renamed it, so the pairs are (id, name) and two layers that both use
    # "vessel" share one surface while a renamed one gets its own.
    surf_pairs, tag_of = [], []
    for P in preps:
        m = {}
        for s in P["surfs"]:
            nm_ = P["names"].get(s, SURF_NAMES.get(s, f"surf{s}"))
            key = (s, nm_)
            if key not in surf_pairs:
                surf_pairs.append(key)
            m[s] = key
        tag_of.append(m)
    surf_names = [n for _s, n in surf_pairs]
    names = list(color_tags) + surf_names
    idx_of_pair = {k: len(color_tags) + i for i, k in enumerate(surf_pairs)}
    rect = getattr(mesh, "canvas", None)
    canvas_tag = None
    if rect is not None:
        canvas_tag = len(names)
        names = names + ["canvas"]

    out = [b"LWO2"]
    out.append(_chunk(b"TAGS", b"".join(_s0(n) for n in names)))

    for li, ((lname, _m), P, band) in enumerate(zip(layers, preps, bands)):
        m = P["mesh"]
        V, quads, tris = P["V"], P["quads"], P["tris"]
        qs, ts, lines, ls = P["qs"], P["ts"], P["lines"], P["ls"]
        seams = []
        out.append(_chunk(b"LAYR", struct.pack(">HH", li, 0)
                          + struct.pack(">fff", 0, 0, 0) + _s0(lname)))
        out.append(_chunk(b"PNTS", np.ascontiguousarray(V, ">f4").tobytes()))
        lo, hi = V.min(0), V.max(0)
        out.append(_chunk(b"BBOX", np.ascontiguousarray(
            np.concatenate([lo, hi]), ">f4").tobytes()))

        # ---- UVs. A tube has a seam, where the same point needs u = 0 on
        # one side and u = 1 on the other. LWO says that with a base VMAP
        # plus a VMAD for the corners that disagree, which is only the seam
        # column. The tree layout squeezes a vessel into one narrow column
        # and at width 0 has no seam at all, so its VMAD comes out empty
        # and is simply not written.
        if uv and len(m.T):
            cv = np.concatenate([quads.ravel(), tris.ravel(), lines.ravel()])
            ct = np.concatenate([qs.ravel(), ts.ravel(), ls.ravel()])
            cp = np.concatenate([
                np.repeat(np.arange(len(quads)), 4),
                len(quads) + np.repeat(np.arange(len(tris)), 3),
                len(quads) + len(tris) + np.repeat(np.arange(len(lines)), 2)])
            uniq, first = np.unique(cv, return_index=True)
            sets = [m.T, getattr(m, "T2", None), getattr(m, "T3", None)]
            for nm_, TT in zip(uv_names, sets):
                if TT is None:
                    continue
                pt_uv = np.zeros((len(V), 2))
                pt_uv[uniq] = TT[ct[first]]
                out.append(_vmap(b"TXUV", nm_, np.arange(len(V)), pt_uv))
                bad = np.any(np.abs(TT[ct] - pt_uv[cv]) > 1e-9, axis=1)
                if bad.any():
                    seams.append(_vmad(b"TXUV", nm_, cv[bad], cp[bad],
                                       TT[ct][bad]))

        if colors and "rgb" in m.attr:
            rgb = np.asarray(m.attr["rgb"], float)[:, :3]
            if color_type.upper() == "RGBA":
                rgb = np.column_stack([rgb, np.ones(len(rgb))])
                out.append(_vmap(b"RGBA", "Color", np.arange(len(V)), rgb))
            else:
                out.append(_vmap(b"RGB ", "Color", np.arange(len(V)), rgb))

        for w in weights:
            if w in m.attr:
                out.append(_vmap(b"WGHT", w, np.arange(len(V)),
                                 np.asarray(m.attr[w], float).reshape(-1, 1)))

        # ---- endomorphs, which LightWave's Morph Mixer reads.
        #
        # A MORF vmap holds an OFFSET per point, so only the points that
        # actually move need to be in the file. On a network that matters:
        # a vessel drawn as a polyline has no radius to change and does not
        # move at all, and neither does anything at a node of zero radius.
        #
        # The z flip has to be applied to the offsets too. They are
        # displacements in the same space as the points, so mirroring the
        # points and not the morph would send every vertex the wrong way
        # in z the moment the slider left zero.
        for nm_, delta in (getattr(m, "morphs", None) or {}).items():
            d = np.asarray(delta, float)
            if d.shape != V.shape:
                continue
            d = d.copy()
            if flip_z:
                d[:, 2] = -d[:, 2]
            moved = np.where(np.abs(d).max(axis=1) > 1e-9)[0]
            if len(moved):
                out.append(_vmap(b"MORF", nm_, moved, d[moved]))

        out.append(_pols([quads, tris, lines], [4, 3, 2]))
        # COLR before SURF, which is the order LightWave writes them in.
        # The band is taken from the FIRST corner of each polygon, so on a
        # depth banding the colour changes exactly at a ring rather than
        # smearing.
        if band is not None:
            keep = np.where(band > 0)[0]
            if len(keep):
                out.append(_ptag_raw(b"COLR",
                                     [where[int(b)] for b in band[keep]],
                                     keep))
        out.append(_ptag(np.concatenate([m.quad_surf, m.tri_surf,
                                         P["line_surf"]]),
                         {s: idx_of_pair[k] for s, k in tag_of[li].items()}))
        out.extend(seams)

    # ---- the artboard, as its own layer, so LightWave loads it as a
    # second object you can line up with the same artboard in Illustrator
    if rect is not None:
        R = np.asarray(rect, float).copy()
        if flip_z:
            R[:, 2] = -R[:, 2]
        q = np.array([[3, 2, 1, 0]]) if flip_winding else np.array([[0, 1, 2, 3]])
        out.append(_chunk(b"LAYR", struct.pack(">HH", len(layers), 0)
                          + struct.pack(">fff", 0, 0, 0) + _s0("canvas")))
        out.append(_chunk(b"PNTS", np.ascontiguousarray(R, ">f4").tobytes()))
        out.append(_pols([q], [4]))
        out.append(_chunk(b"PTAG", b"SURF"
                          + _pack_ints([[0, canvas_tag]], [[False, True]])))

    # A ribbon is one strip of quads with no inside, so it disappears when
    # seen from behind unless its surface is double sided. Tubes do not
    # care, so when ANY mesh in the file contains a ribbon every vessel
    # surface is written double sided rather than trying to split them
    # apart.
    vessel_sided = 3 if any(getattr(P["mesh"], "ribbons", 0)
                            for P in preps) else 1
    for _s, nm_ in surf_pairs:
        out.append(_surf(nm_, SURF_COLOR.get(nm_, (0.7, 0.7, 0.7)), smooth_deg,
                         sided=vessel_sided))
    if canvas_tag is not None:
        # double sided, so the reference plane shows from either side
        out.append(_surf("canvas", SURF_COLOR["canvas"], smooth_deg, sided=3))

    body = b"".join(out)
    with open(path, "wb") as fh:
        fh.write(b"FORM" + struct.pack(">I", len(body)) + body)
    return path


# ----------------------------------------------------------------------
def read_lwo(path):
    """Parse our own output far enough to prove it round-trips. This is the
    only check available without LightWave, so it is worth having: it catches
    wrong chunk lengths, missing pad bytes and bad VX packing, which are the
    three ways an IFF writer goes wrong."""
    raw = open(path, "rb").read()
    assert raw[:4] == b"FORM", "not an IFF file"
    total = struct.unpack(">I", raw[4:8])[0]
    assert 8 + total == len(raw), f"FORM length {total} but {len(raw) - 8} bytes"
    # LightWave 2025 saves LWO3. The chunks this parser cares about, PNTS,
    # POLS, PTAG and the vertex maps, are unchanged and still at the top
    # level; LWO3 adds a VMPA before each map and wraps SURF in a FORM,
    # both of which the walker below skips like any other unknown chunk.
    assert raw[8:12] in (b"LWO2", b"LWO3"), f"not LWO2 or LWO3: {raw[8:12]}"
    pos, out = 12, {"tags": [], "chunks": [], "layers": [],
                    "form": raw[8:12].decode()}
    cur = None

    def vx(b, i):
        if b[i] == 0xFF:
            return struct.unpack(">I", b[i:i + 4])[0] & 0x00FFFFFF, i + 4
        return struct.unpack(">H", b[i:i + 2])[0], i + 2

    while pos < len(raw):
        tag = raw[pos:pos + 4]
        n = struct.unpack(">I", raw[pos + 4:pos + 8])[0]
        data = raw[pos + 8:pos + 8 + n]
        assert len(data) == n, f"{tag} truncated"
        out["chunks"].append(tag.decode())
        if tag == b"LAYR":
            # number, flags, pivot, then the name. Reading the NAME is what
            # lets a check assert that a second network really landed in
            # its own layer rather than being welded into the first, which
            # a point count alone cannot tell you.
            nm_ = data[16:].split(b"\x00")[0].decode("ascii", "replace")
            cur = {"name": nm_,
                   "index": int(struct.unpack(">H", data[0:2])[0])}
            out["layers"].append(cur)
        if tag == b"TAGS":
            out["tags"] = [x.decode() for x in data.split(b"\x00") if x]
        elif tag == b"PNTS":
            v = np.frombuffer(data, ">f4").reshape(-1, 3)
            cur["points"] = v
            out.setdefault("points", v)
        elif tag == b"POLS":
            i, polys = 4, []
            while i < len(data):
                c = struct.unpack(">H", data[i:i + 2])[0] & 0x03FF
                i += 2
                v = []
                for _ in range(c):
                    k, i = vx(data, i)
                    v.append(k)
                polys.append(v)
            cur["polys"] = polys
            out.setdefault("polys", polys)
        elif tag == b"PTAG":
            i, tags = 4, []
            while i < len(data):
                p, i = vx(data, i)
                t = struct.unpack(">H", data[i:i + 2])[0]
                i += 2
                tags.append((p, t))
            cur["ptag"] = tags
            cur.setdefault("ptags", {})[data[:4].decode()] = tags
            out.setdefault("ptag", tags)
            out.setdefault("ptags", {}).setdefault(data[:4].decode(), tags)
        elif tag in (b"VMAP", b"VMAD"):
            kind = data[:4].decode()
            d = struct.unpack(">H", data[4:6])[0]
            e = data.index(b"\x00", 6)
            nm = data[6:e].decode()
            i = e + 1 + ((e + 1) & 1)
            nidx = 2 if tag == b"VMAD" else 1
            idx, vals = [], []
            while i < len(data):
                row = []
                for _ in range(nidx):
                    k, i = vx(data, i)
                    row.append(k)
                idx.append(row)
                vals.append(np.frombuffer(data[i:i + 4 * d], ">f4"))
                i += 4 * d
            out.setdefault("vmaps", []).append(
                (tag.decode(), kind, nm, d, np.array(idx),
                 np.array(vals) if vals else np.zeros((0, d))))
        elif tag == b"SURF":
            e = data.index(b"\x00")
            out.setdefault("surfs", []).append(data[:e].decode())
        pos += 8 + n + (n & 1)
    return out
