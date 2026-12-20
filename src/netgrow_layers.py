"""The picture as LAYERS.

Until now a render was one flat thing: the network, drawn over a grey
outline, out to a PNG or to an SVG holding only vessels. Joe asked for
four things (feature requests 10 to 13) that are really one thing seen
four ways:

  10  draw the ROUTING GRID, the lattice the branches were allowed to
      travel on, so the solve can be looked at rather than guessed at
  11  draw the drawing's own COLOUR AREAS, and the scattered tufts,
      behind the network
  12  write all of that to an SVG as named groups, which Illustrator
      opens as layers
  13  write all of that to a PSD, which Photoshop opens as layers

So this file holds the three NEW things to draw, each with two ways out,
onto a matplotlib axes and into SVG elements, and the two writers that
assemble a layered file. The networks themselves are not here: they are
drawn by `Network.draw` and written by `Network.svg_body`, which is why
those two were split apart rather than copied. One geometry, four
destinations, is the whole rule of this file.

Nothing here is in the solver's path. It costs nothing unless a layer is
switched on.
"""
import numpy as np
from matplotlib.collections import LineCollection
from matplotlib.colors import to_hex, to_rgb
from matplotlib.patches import PathPatch
from matplotlib.path import Path


# ----------------------------------------------------------------------
# Tracing a drawn area
#
# A colour out of an Illustrator file arrives here as a boolean mask, one
# pixel per pixel of the rasterized drawing. Filling it with imshow would
# put a 1,600 px picture under a network exported at 8,000, and Joe would
# see the soft, stepped edge against crisp vessels. So it is TRACED once
# into closed rings, and those rings are what the screen, the PNG, the
# SVG and the PSD all draw: vector everywhere, sharp at any size, and one
# geometry rather than four.
# ----------------------------------------------------------------------
def mask_rings(mask, lo, scale):
    """Closed rings round a boolean mask, in world coordinates.

    `lo` and `scale` are a MaskDomain's own: world x of a pixel is
    lo[0] + (col + 0.5) * scale and world y is
    lo[1] + height - (row + 0.5) * scale, which is the mapping
    `MaskDomain.contains` uses, so a ring lands exactly where the solver
    thinks that pixel is.

    Holes come back as rings of their own, wound the opposite way from
    the outline that contains them. That is what makes them work in all
    four destinations without a rule anywhere: matplotlib fills a
    compound path by the nonzero winding rule, where opposite windings
    cancel, and the SVG below asks for fill-rule="evenodd", which does
    not care which way a ring goes.
    """
    import contourpy
    mask = np.asarray(mask)
    if mask.ndim != 2 or not mask.any():
        return []
    h_world = mask.shape[0] * float(scale)
    gen = contourpy.contour_generator(z=mask.astype(float),
                                      line_type="Separate")
    out = []
    for r in gen.lines(0.5):
        r = np.asarray(r, float)
        if len(r) < 3:
            continue
        out.append(np.stack([lo[0] + (r[:, 0] + 0.5) * scale,
                             lo[1] + h_world - (r[:, 1] + 0.5) * scale],
                            axis=1))
    return out


def rings_path(rings):
    """One matplotlib Path holding every ring as a closed subpath."""
    verts, codes = [], []
    for r in rings:
        verts.append(r)
        codes.append(np.concatenate([[Path.MOVETO],
                                     np.full(len(r) - 2, Path.LINETO),
                                     [Path.CLOSEPOLY]]))
    if not verts:
        return None
    return Path(np.vstack(verts), np.concatenate(codes).astype(np.uint8))


def draw_area(ax, rings, colour, alpha=1.0, zorder=-5):
    """Fill traced rings on an axes, holes and all."""
    P = rings_path(rings)
    if P is None:
        return None
    patch = PathPatch(P, facecolor=colour, edgecolor="none", alpha=alpha,
                      zorder=zorder)
    ax.add_patch(patch)
    return patch


def svg_area(rings, tx, colour, alpha=1.0):
    """Traced rings as ONE SVG path. `fill-rule="evenodd"` is what makes
    a ring inside another ring a hole."""
    if not len(rings):
        return ""
    d = []
    for r in rings:
        x, y = tx(r)
        d.append("M" + " L".join(f"{x[i]:.2f},{y[i]:.2f}"
                                 for i in range(len(x))) + " Z")
    op = "" if alpha >= 1.0 else f' fill-opacity="{alpha:.3f}"'
    return (f'<path fill="{to_hex(colour)}" fill-rule="evenodd"'
            f'{op} d="{" ".join(d)}"/>\n')


# ----------------------------------------------------------------------
# Scattered tufts
#
# These are not drawn, they are generated, so there is no mask to trace
# until one is made. Drawn as plain circles they hang outside the shape,
# because `netgrow_target.tufts` scatters CENTRES inside it and each tuft
# is a whole circle round its centre; the solver then throws away every
# terminal that falls outside, so the circles say the tips go somewhere
# they can never go. Measured on target_layers.svg at 40 tufts: a third
# of them crossed the outline.
#
# So the tuft layer is the region the tips can ACTUALLY reach, the discs
# cut off at the shape, painted into the shape's own mask and traced like
# any other drawn area. It costs one boolean pass over that mask, and it
# makes a tuft layer the same kind of thing as a colour layer everywhere
# downstream.
# ----------------------------------------------------------------------
def disc_mask(centres, radius, inside, lo, scale):
    """The union of discs, cut off at `inside`, as a boolean mask on
    `inside`'s own pixel grid."""
    C = np.asarray(centres, float).reshape(-1, 2)
    inside = np.asarray(inside, bool)
    out = np.zeros(inside.shape, bool)
    if not len(C) or radius <= 0:
        return out
    h, w = inside.shape
    h_world = h * float(scale)
    rp = float(radius) / float(scale)
    for cx, cy in C:
        col = (cx - lo[0]) / scale - 0.5
        row = (lo[1] + h_world - cy) / scale - 0.5
        c0 = max(int(np.floor(col - rp)), 0)
        c1 = min(int(np.ceil(col + rp)) + 1, w)
        r0 = max(int(np.floor(row - rp)), 0)
        r1 = min(int(np.ceil(row + rp)) + 1, h)
        if c0 >= c1 or r0 >= r1:
            continue
        yy = np.arange(r0, r1)[:, None] - row
        xx = np.arange(c0, c1)[None, :] - col
        out[r0:r1, c0:c1] |= (xx * xx + yy * yy) <= rp * rp
    return out & inside


# ----------------------------------------------------------------------
# The routing grid
#
# The lattice as the solver used it: every edge Dijkstra was allowed to
# travel on. It is one line per edge and there are a great many of them,
# so both routines below draw it as ONE collection or ONE path rather
# than an element each.
# ----------------------------------------------------------------------
def draw_lattice(ax, pts, edges, colour="#7f7f7f", alpha=0.25, lw=0.3,
                 zorder=-3):
    P = np.asarray(pts, float)
    E = np.asarray(edges, int)
    if not len(E):
        return None
    segs = np.stack([P[E[:, 0], :2], P[E[:, 1], :2]], axis=1)
    lc = LineCollection(segs, colors=[to_rgb(colour)], linewidths=lw,
                        alpha=alpha, zorder=zorder)
    ax.add_collection(lc)
    return lc


def svg_lattice(pts, edges, tx, colour="#7f7f7f", alpha=0.25, wpt=0.3):
    P = np.asarray(pts, float)
    E = np.asarray(edges, int)
    if not len(E):
        return ""
    ax_, ay_ = tx(P[E[:, 0], :2])
    bx_, by_ = tx(P[E[:, 1], :2])
    # ONE path with a move and a line per edge. An element each would be
    # tens of thousands of <line> tags, which is exactly the file size
    # Illustrator struggles with.
    d = " ".join(f"M{ax_[i]:.2f},{ay_[i]:.2f} L{bx_[i]:.2f},{by_[i]:.2f}"
                 for i in range(len(ax_)))
    op = "" if alpha >= 1.0 else f' stroke-opacity="{alpha:.3f}"'
    return (f'<path fill="none" stroke="{to_hex(colour)}"{op} '
            f'stroke-width="{wpt:.2f}" d="{d}"/>\n')


# ----------------------------------------------------------------------
# The two layered writers
# ----------------------------------------------------------------------
def write_svg(path, lo, hi, px_per_unit, groups):
    """A layered SVG: one top-level <g id="..."> per layer.

    `groups` is a list of (name, body, opacity, visible) in BACK TO
    FRONT order, which is also the order an SVG paints in. Illustrator
    makes a layer of each top-level named group, so this is what lands
    in its Layers panel. Empty bodies are dropped rather than written as
    empty layers; an invisible one is written with display:none, so the
    file opens looking like the screen and the piece is still there.

    The opacity goes on the GROUP rather than into the paint, so that in
    Illustrator it arrives as a layer opacity that can go on being
    changed, which is what it is on screen too.

    The document is the same size and the same box `Network.to_svg`
    writes, so a layered file and a plain one register exactly.
    """
    W = (hi[0] - lo[0]) * px_per_unit
    H = (hi[1] - lo[1]) * px_per_unit
    with open(path, "w") as fh:
        fh.write(f'<svg xmlns="http://www.w3.org/2000/svg" '
                 f'width="{W:.0f}" height="{H:.0f}" '
                 f'viewBox="0 0 {W:.0f} {H:.0f}">\n')
        for g in groups:
            name, body = g[0], g[1]
            opacity = g[2] if len(g) > 2 else 1.0
            visible = g[3] if len(g) > 3 else True
            if not body:
                continue
            att = f'id="{name}"'
            if opacity < 1.0:
                att += f' opacity="{opacity:.3f}"'
            if not visible:
                att += ' display="none"'
            fh.write(f'<g {att}>\n{body}</g>\n')
        fh.write("</svg>\n")
    return path


def svg_transform(lo, hi, px_per_unit):
    """World points to file pixels, the one mapping every writer here
    uses. y is flipped, because an SVG counts down from the top."""
    def tx(P):
        P = np.asarray(P, float).reshape(-1, 2)
        return ((P[:, 0] - lo[0]) * px_per_unit,
                (hi[1] - P[:, 1]) * px_per_unit)
    return tx


def figure_rgba(fig):
    """A matplotlib figure as an (H, W, 4) uint8 array, transparent
    wherever nothing was drawn. Agg, so no window and no backend."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    canvas = FigureCanvasAgg(fig)
    canvas.draw()
    return np.asarray(canvas.buffer_rgba()).copy()


def trim(rgba):
    """(rgba, top, left) with the fully transparent border cut off.

    A PSD layer carries its own rectangle, so a layer holding a few tufts
    need not store a whole page of nothing. Returns None when the layer
    is empty.
    """
    a = rgba[:, :, 3]
    rows = np.where(a.any(axis=1))[0]
    cols = np.where(a.any(axis=0))[0]
    if not len(rows) or not len(cols):
        return None
    r0, r1 = int(rows[0]), int(rows[-1]) + 1
    c0, c1 = int(cols[0]), int(cols[-1]) + 1
    return rgba[r0:r1, c0:c1], r0, c0


# ----------------------------------------------------------------------
# PackBits, because Photoshop will not read what pytoshop could write
#
# A PSD channel may be stored raw, PackBits (RLE), or one of two ZIP
# flavours. pytoshop can write all four, but its RLE path calls
# `packbits.encode`, an optional C extension that is not installed, and
# dies at the last step with a bare NameError. So the first version of
# this file wrote everything ZIP.
#
# **Photoshop refused the file**, and so did macOS: `sips` reads the
# format as psd and then returns <nil> for its size. Joe reported it on
# 20 September 2026 as "the file is not compatible with this version of
# Photoshop".
#
# Measured, one section at a time, on a 260 x 200 file:
#
#     layer channels   merged image   sips reads it
#     ZIP              ZIP            no
#     ZIP              raw            YES
#     raw              ZIP            no
#     raw              raw            YES
#
# So it is the MERGED IMAGE section that may not be ZIP, whatever the
# layers are. A real Photoshop file (Joe's stripes-01.psd) uses RLE for
# both, and raw would be 171 MB where ZIP was 15. So PackBits is written
# here and handed to pytoshop, and both sections use it.
#
# The encoder works on RUNS, not on bytes: a byte-at-a-time Python loop
# over a 4,000 x 4,000 channel is minutes. Measured per channel of that
# size: 0.1 s flat, 1.6 s on pure noise, which no picture here is.
# ----------------------------------------------------------------------
def packbits_encode(row):
    """One row as PackBits, the run-length coding a PSD wants.

    A packet is a header byte n: 0..127 means copy the next n + 1 bytes
    as they are, and 129..255 means repeat the next byte 257 - n times
    (that is, -(n - 256) + 1, two to 128 of them). 128 is a no-op and is
    never written.
    """
    data = row.tobytes() if hasattr(row, "tobytes") else bytes(row)
    n = len(data)
    if n == 0:
        return b""
    a = np.frombuffer(data, np.uint8)
    starts = np.concatenate(([0], np.flatnonzero(a[1:] != a[:-1]) + 1))
    lens = np.diff(np.concatenate((starts, [n])))
    if (lens > 128).any():
        # a repeat packet holds at most 128, so long runs are split
        s, L = [], []
        for st, ln in zip(starts.tolist(), lens.tolist()):
            while ln > 128:
                s.append(st); L.append(128); st += 128; ln -= 128
            s.append(st); L.append(ln)
        starts, lens = np.array(s), np.array(L)
    out = bytearray()
    lit = bytearray()

    def flush():
        while lit:
            take = lit[:128]
            del lit[:128]
            out.append(len(take) - 1)
            out.extend(take)

    for st, ln in zip(starts.tolist(), lens.tolist()):
        if ln >= 3:
            # A run of two is left in the literal: coding it as a repeat
            # costs the same two bytes and breaks the literal in half,
            # which costs another header.
            flush()
            out.append(257 - ln)
            out.append(int(a[st]))
        else:
            lit.extend(data[st:st + ln])
            while len(lit) >= 128:
                take = lit[:128]
                del lit[:128]
                out.append(127)
                out.extend(take)
    flush()
    return bytes(out)


def packbits_decode(data, *args):
    """The inverse, for checking the encoder. The extra arguments are
    pytoshop's (rows, columns, depth, version); nothing here needs them,
    and they are accepted so this object can stand in for the module
    pytoshop expects."""
    out = bytearray()
    i, n = 0, len(data)
    while i < n:
        h = data[i]
        i += 1
        if h < 128:
            out.extend(data[i:i + h + 1])
            i += h + 1
        elif h > 128:
            out.extend(bytes([data[i]]) * (257 - h))
            i += 1
    return bytes(out)


_NO_MASK = None


def _no_mask():
    """A layer mask record that says there is no mask.

    pytoshop's `LayerMask` always writes 36 bytes: an empty rectangle,
    default colour 0, flags 0. Per the PSD spec the default colour
    applies OUTSIDE the mask rectangle, and 0 is black, which is "mask
    it out"; with an empty rectangle that reads as the whole layer
    masked away. Nothing here wants a mask at all, and a real Photoshop
    file writes a length of 0 (measured on Joe's stripes-01.psd), so
    that is what this writes.

    It is not what made Photoshop refuse the file on 20 September 2026 -
    the merged image section's compression was - but it is the one other
    place our records differed from Photoshop's own, and a layer that
    opens invisible is a bug Joe would have had to report a second time.

    It subclasses pytoshop's own LayerMask because `LayerRecord.mask`
    type-checks what it is given, and it is built lazily because
    pytoshop is imported where it is used and not at the top of this
    file.
    """
    global _NO_MASK
    if _NO_MASK is None:
        from pytoshop import layers as pl

        class NoMask(pl.LayerMask):
            def total_length(self, header):
                return 4

            def length(self, header):
                return 0

            def write(self, fd, header):
                fd.write(b"\x00\x00\x00\x00")

        _NO_MASK = NoMask
    return _NO_MASK()


def _install_packbits():
    """Give pytoshop the `packbits` module it imports and may not have.

    `pytoshop.codecs` does `from . import packbits` inside a try, so on
    an install without the C extension the name is simply missing and
    `compress_rle` raises NameError at the last step, after the whole
    file has been assembled. Setting the module global is enough,
    because that is where `compress_rle` looks it up.
    """
    import types
    from pytoshop import codecs
    if getattr(codecs, "packbits", None) is None:
        mod = types.SimpleNamespace(encode=packbits_encode,
                                    decode=packbits_decode)
        codecs.packbits = mod
    return codecs


def write_psd(path, layers, flat=None, size=None):
    """A layered PSD.

    `layers` is a list of (name, opacity, visible, rgba) in BACK TO
    FRONT order, which is the order a PSD stores its records in, so the
    first one here is the bottom of Photoshop's Layers panel. `flat` is
    the whole picture as (H, W, 3), the composite every other program
    shows; without one the file opens white in anything but Photoshop.

    The opacity goes on the LAYER rather than into its pixels, so that
    in Photoshop it arrives as an opacity slider that can go on being
    changed, which is what it is on screen too. A layer switched off on
    screen is written hidden rather than left out, so the file opens
    looking like the preview and every piece is still in it.

    Compression is RLE, which is what Photoshop itself writes. It was
    ZIP until 20 September 2026 and Photoshop would not open the file;
    see the note above `packbits_encode` for the measurement that
    settled which section was at fault.
    """
    import pytoshop
    from pytoshop import layers as pl
    from pytoshop.enums import ColorMode, Compression

    _install_packbits()
    # one name, so the layers and the merged image cannot drift
    # apart: it was the MERGED one that Photoshop refused
    COMP = Compression.rle

    if size is None:
        if flat is not None:
            size = (flat.shape[0], flat.shape[1])
        elif layers:
            size = (layers[0][3].shape[0], layers[0][3].shape[1])
        else:
            raise ValueError("a PSD needs a size, a layer or a composite")
    H, W = int(size[0]), int(size[1])
    if max(H, W) > 30000:
        raise ValueError(
            f"a PSD cannot be more than 30,000 px on a side, and this "
            f"would be {W:,} x {H:,}. Lower the pixel width.")

    recs = []
    for name, opacity, visible, rgba in layers:
        got = trim(np.asarray(rgba))
        if got is None:
            continue            # nothing was drawn on it
        img, top, left = got
        ch = {-1: pl.ChannelImageData(image=img[:, :, 3],
                                      compression=COMP)}
        for i in (0, 1, 2):
            ch[i] = pl.ChannelImageData(image=img[:, :, i],
                                        compression=COMP)
        rec = pl.LayerRecord(
            top=top, left=left, bottom=top + img.shape[0],
            right=left + img.shape[1], name=name, channels=ch,
            opacity=int(round(max(0.0, min(1.0, opacity)) * 255)),
            visible=bool(visible))
        rec.mask = _no_mask()
        recs.append(rec)

    if flat is None:
        flat = np.full((H, W, 3), 255, np.uint8)
    comp = np.ascontiguousarray(
        np.asarray(flat)[:, :, :3].transpose(2, 0, 1))
    psd = pytoshop.PsdFile(
        num_channels=3, height=H, width=W, color_mode=ColorMode.rgb,
        layer_and_mask_info=pl.LayerAndMaskInfo(
            layer_info=pl.LayerInfo(layer_records=recs,
                                    use_alpha_channel=False)),
        image_data=pytoshop.image_data.ImageData(
            channels=comp, compression=COMP))
    with open(path, "wb") as fh:
        psd.write(fh)
    return path


def over(base, rgba):
    """`rgba` composited over `base`, both uint8, base opaque RGB.

    Used to build the flattened composite out of the very layers the file
    carries, rather than rendering the picture a second time: what
    Photoshop shows with every layer on is then the same pixels, by
    construction.
    """
    a = rgba[:, :, 3:4].astype(np.float32) / 255.0
    return (rgba[:, :, :3].astype(np.float32) * a
            + base.astype(np.float32) * (1.0 - a)).round().astype(np.uint8)
