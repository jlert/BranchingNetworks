"""
netgrow_usd.py

Write a Mesh from netgrow_mesh.py as USD, in the text flavour (.usda).

WHY THIS FORMAT AND NOT ANOTHER
-------------------------------
The problem: OBJ carries geometry, UVs and normals and nothing else, so
every weight map and the vertex colours are lost on the way to Blender,
Maya, Houdini or C4D. LWO2 carries all of it but only LightWave reads LWO.

Four candidates were considered.

* **USD** is the one. It carries quads (no triangulation), any number of UV
  sets, vertex colours, and ARBITRARY named per-point float arrays, which is
  exactly what a weight map is. Blender, Maya, Houdini, Unreal, C4D and
  Katana all import it. The decisive practical point is that .usda is a
  TEXT format, so this file is plain Python with no dependency and nothing
  to compile, exactly like the LWO writer.
* **glTF 2.0** is the other modern interchange format and would also carry
  the custom attributes, but it is TRIANGLES ONLY. This mesher's whole
  point is quad tubes that subdivide cleanly, so triangulating on the way
  out throws away the thing being exported.
* **PLY** does have arbitrary per-vertex properties and does allow quads,
  but importers routinely drop the custom properties, and it has no notion
  of multiple UV sets or of groups.
* **Alembic** would carry everything, but writing it needs the Alembic C++
  library. A pure-Python writer is not realistic.

FBX was considered and rejected in an earlier round: binary FBX is
reverse-engineered and version-sensitive. Anything that reads USD reads it
better, and Blender will convert USD to FBX for free if it is ever needed.

WHAT GOES IN
------------
One Mesh prim holding every vessel, with a GeomSubset per surface so
artery, vein and capillary can take different materials; `primvars:st` and
`primvars:tree` as the two UV sets, face-varying with indices, which is the
same shape the mesh already stores them in; `primvars:displayColor` per
point; one float primvar per weight map; and `primvars:sketch` per FACE,
which is where LightWave's sketch colour lands in a format that has no such
idea. Two-point polygons cannot be faces of a USD Mesh, so they become a
BasisCurves prim beside it. The artboard is a second Mesh prim.

Nothing here flips z or reverses winding. Those two exist in the LWO writer
only because LightWave's OBJ importer negates z, and this file matches the
OBJ, which is the orientation Joe verified.
"""

import numpy as np

from netgrow_mesh import SURF_NAMES, SURF_COLOR, UV_NAMES


def _fmt(a, per=3, dec=6):
    """A USD array literal. Numbers only, so plain formatting is enough and
    far quicker than anything general."""
    a = np.asarray(a)
    if a.ndim == 1:
        if a.dtype.kind in "iu":
            return "[" + ", ".join(str(int(x)) for x in a) + "]"
        return "[" + ", ".join(f"{x:.{dec}g}" for x in a) + "]"
    rows = ["(" + ", ".join(f"{x:.{dec}g}" for x in r) + ")" for r in a]
    return "[" + ", ".join(rows) + "]"


def write_usd(mesh, path, name="network", subdivision="none",
              weights=("radius", "flow", "depth", "side", "side_fade",
                       "steady", "grown", "tree_depth", "tree_grown"),
              uv=True, colors=True, sketch=True, meters_per_unit=1.0,
              extra=None):
    """Write a Mesh as .usda.

    subdivision: "none" leaves the polygons as written, "catmullClark" asks
        the renderer to subdivide, which is how these tubes are meant to be
        looked at. "none" is the default so the file matches what the OBJ
        and the LWO give you, and you turn subdivision on yourself.
    extra: further meshes, as [(name, mesh), ...], each written as its own
        Mesh prim beside the first inside the same Xform. USD has no
        layers in the LightWave sense; sibling prims are the equivalent.
    """
    # A USD prim name must be a C identifier, and this one usually comes
    # from a file name, which need not be.
    import re as _re
    name = _re.sub(r"\W", "_", str(name)) or "network"
    if not name[0].isalpha() and name[0] != "_":
        name = "_" + name

    def _prim(m, mesh_prim, curve_prim, out):
        """One mesh, as a Mesh prim plus a BasisCurves prim for any
        two-point polygons. Called once per network, so a second network
        arrives as a sibling prim in the same file rather than in a file
        of its own."""
        V = np.asarray(m.V, float)
        quads, tris = m.quads, m.tris
        lines = getattr(m, "lines", np.zeros((0, 2), np.int64))
        nq, nt = len(quads), len(tris)
        counts = np.concatenate([np.full(nq, 4, np.int64),
                                 np.full(nt, 3, np.int64)])
        idx = (np.concatenate([quads.ravel(), tris.ravel()]) if nq + nt
               else np.zeros(0, np.int64))
        surf = (np.concatenate([m.quad_surf, m.tri_surf]) if nq + nt
                else np.zeros(0, np.int64))
        own = getattr(m, "surf_names", None) or {}
        if nq + nt:
            out += [f'    def Mesh "{mesh_prim}"',
                    '    {',
                    f'        int[] faceVertexCounts = {_fmt(counts)}',
                    f'        int[] faceVertexIndices = {_fmt(idx)}',
                    f'        point3f[] points = {_fmt(V)}',
                    f'        uniform token subdivisionScheme = '
                    f'"{subdivision}"']
            if subdivision == "none" and len(m.N):
                out.append(f'        normal3f[] normals = {_fmt(m.N)} '
                           '(\n            interpolation = "vertex"\n'
                           '        )')
            if uv and len(m.T):
                corners = np.concatenate([m.qs.ravel(), m.ts.ravel()])
                # The first map is also written as "st", which is the name
                # USD importers look for when they want a default UV set.
                sets = [("st", m.T)]
                for nm_, TT in zip(UV_NAMES[1:], (getattr(m, "T2", None),
                                                  getattr(m, "T3", None))):
                    if TT is not None:
                        sets.append((nm_, TT))
                for nm_, TT in sets:
                    out += [f'        texCoord2f[] primvars:{nm_} = '
                            f'{_fmt(TT)} (',
                            '            interpolation = "faceVarying"',
                            '        )',
                            f'        int[] primvars:{nm_}:indices = '
                            f'{_fmt(corners)}']
            if colors and "rgb" in m.attr:
                rgb = np.asarray(m.attr["rgb"], float)[:, :3]
                out += [f'        color3f[] primvars:displayColor = '
                        f'{_fmt(rgb)} (',
                        '            interpolation = "vertex"',
                        '        )']
            for w in weights:
                if w in m.attr:
                    arr = np.asarray(m.attr[w], float).ravel()
                    out += [f'        float[] primvars:{w} = {_fmt(arr)} (',
                            '            interpolation = "vertex"',
                            '        )']
            if sketch and "sketch" in m.attr and len(idx):
                firsts = np.concatenate([x[:, 0] for x in (quads, tris)
                                         if len(x)])
                sk = np.rint(np.asarray(m.attr["sketch"], float)[firsts])
                out += [f'        int[] primvars:sketch = '
                        f'{_fmt(sk.astype(np.int64))} (',
                        '            interpolation = "uniform"',
                        '        )']
            for sv in np.unique(surf):
                nm = own.get(int(sv), SURF_NAMES.get(int(sv), f"surf{int(sv)}"))
                faces = np.where(surf == sv)[0]
                c = SURF_COLOR.get(nm, (0.7, 0.7, 0.7))
                out += [f'        def GeomSubset "{nm}"',
                        '        {',
                        '            uniform token elementType = "face"',
                        '            uniform token familyName = '
                        '"materialBind"',
                        f'            int[] indices = {_fmt(faces)}',
                        f'            color3f[] primvars:displayColor = '
                        f'[({c[0]:.3f}, {c[1]:.3f}, {c[2]:.3f})]',
                        '        }']
            out.append('    }')

        # ---- two-point polygons. A USD Mesh face needs three corners, so
        # these become linear curves instead, which is what they are.
        if len(lines):
            pts = V[lines.ravel()]
            out += [f'    def BasisCurves "{curve_prim}"',
                    '    {',
                    '        uniform token type = "linear"',
                    f'        int[] curveVertexCounts = '
                    f'{_fmt(np.full(len(lines), 2, np.int64))}',
                    f'        point3f[] points = {_fmt(pts)}',
                    f'        float[] widths = '
                    f'{_fmt(np.zeros(len(pts)))} (',
                    '            interpolation = "vertex"',
                    '        )']
            for w in weights:
                if w in m.attr:
                    arr = np.asarray(m.attr[w], float).ravel()[lines.ravel()]
                    out += [f'        float[] primvars:{w} = {_fmt(arr)} (',
                            '            interpolation = "vertex"',
                            '        )']
            out.append('    }')

    out = ['#usda 1.0',
           '(',
           f'    defaultPrim = "{name}"',
           f'    metersPerUnit = {meters_per_unit}',
           '    upAxis = "Z"',
           '    doc = "netgrow_mesh"',
           ')',
           '',
           f'def Xform "{name}"',
           '{']
    _prim(mesh, "vessels", "twoPoint", out)
    for i, (n_, m_) in enumerate(extra or []):
        safe = _re.sub(r"\W", "_", str(n_)) or f"second{i}"
        if not safe[0].isalpha() and safe[0] != "_":
            safe = "_" + safe
        _prim(m_, safe, safe + "_twoPoint", out)

    rect = getattr(mesh, "canvas", None)
    if rect is not None:
        R = np.asarray(rect, float)
        out += ['    def Mesh "artboard"',
                '    {',
                '        int[] faceVertexCounts = [4]',
                '        int[] faceVertexIndices = [0, 1, 2, 3]',
                f'        point3f[] points = {_fmt(R)}',
                '        uniform token subdivisionScheme = "none"',
                '        texCoord2f[] primvars:st = '
                '[(0, 0), (1, 0), (1, 1), (0, 1)] (',
                '            interpolation = "faceVarying"',
                '        )',
                '        int[] primvars:st:indices = [0, 1, 2, 3]',
                '        uniform bool doubleSided = 1',
                '    }']

    out += ['}', '']
    with open(path, "w") as fh:
        fh.write("\n".join(out))
    return path


def read_usd(path):
    """Parse our own output far enough to prove it round-trips, the same way
    read_lwo does for the LWO. Not a general USD reader: it finds the array
    literals by name and checks their lengths and values."""
    import re
    txt = open(path).read()
    out = {"prims": re.findall(r'def (\w+) "(\w+)"', txt), "arrays": {}}
    # An array line ends either at the bracket or at " (" when an
    # interpolation block follows, and the same name appears in more than
    # one prim, so the FIRST is kept: that is the vessels, not the artboard.
    for m in re.finditer(
            r'^\s*(?:uniform\s+)?(\w+)\[\] ([\w:]+) = \[(.*?)\]\s*\(?$',
            txt, re.M):
        kind, nm, body = m.group(1), m.group(2), m.group(3)
        if nm in out["arrays"]:
            continue
        if not body.strip():
            out["arrays"][nm] = np.zeros(0)
            continue
        if "(" in body:
            rows = re.findall(r'\(([^)]*)\)', body)
            vals = np.array([[float(x) for x in r.split(",")] for r in rows])
        else:
            vals = np.array([float(x) for x in body.split(",")])
        out["arrays"][nm] = vals
    for m in re.finditer(r'uniform token (\w+) = "([^"]*)"', txt):
        out[m.group(1)] = m.group(2)
    return out
