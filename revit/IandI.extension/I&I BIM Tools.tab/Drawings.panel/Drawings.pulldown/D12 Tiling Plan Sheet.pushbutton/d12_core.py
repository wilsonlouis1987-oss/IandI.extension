# -*- coding: utf-8 -*-
# =====================================================================
#  D12 TILING PLAN   (Revit 2026)   v1
#  Annotates the tiling plan(s) placed on the ACTIVE SHEET (or the open plan):
#    room tags (name, number, area)  - rooms already tagged keep their tag
#    tile dimensions in every room, X and Y:  START (wall face -> first joint) + one TILE (module)
#    overall room size, X and Y (wall face to wall face)
#    FFL spot level on the finished floor of every room
#    tile note under the room tag (tile size, layout, material)
#  Tiles = a tile PATTERN on the floor (B17 paint or the floor's material) or SEPARATE tile elements
#  (parts / floors / generic models, one per tile).
#  Run again = the D12 dimensions, levels and notes of that view are replaced; tags are kept.  One Ctrl+Z undoes a run.
#  Needs d11_core.py in the same namespace first (room tags + helpers).  pyRevit (IronPython 2.7) and Dynamo CPython3.
# =====================================================================
import os, re, math, datetime

import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *                           # noqa
clr.AddReference('System')
from System.Collections.Generic import List

D12_TITLE = 'D12 Tiling Plan'
D12_LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'D12_tiling_log.txt')
D12_DEFAULTS = {
    'tags': True,          # room tags with name, number, area
    'tile_dims': True,     # START + one TILE, X and Y, in every room
    'overall': True,       # overall room size X and Y
    'ffl': True,           # FFL spot level in every room
    'notes': True,         # tile note under the room tag
    'ffl_prefix': 'FFL ',  # text in front of the level value
    'make_rooms': False,   # True = place rooms in closed wall areas that have none (changes the model - off by default)
}
D12_DIM, D12_SPOT, D12_NOTE = 'SD_TILE_DIM', 'SD_TILE_FFL', 'SD_TILE_NOTE'
TILE_MAX_MM = 1250.0       # an element smaller than this both ways counts as ONE tile
TILE_MIN_MM = 40.0
HATCH_REFS = True          # measure where the pattern joints really are (test dimension to the pattern lines, undone)


def log12(msg):
    try:
        d = os.path.dirname(D12_LOG)
        if not os.path.isdir(d):
            os.makedirs(d)
        with open(D12_LOG, 'a') as f:
            f.write(str(msg) + '\n')
    except Exception:
        pass


def d12_settings(s):
    r = dict(D12_DEFAULTS)
    if s:
        r.update(s)
    return r


def same_id(a, b):
    try:
        return idv(a) == idv(b)
    except Exception:
        return False


def d12_views(doc, uidoc):
    """-> (sheet or None, [plans]) : the plans on the active sheet, else the open plan."""
    try:
        v = uidoc.ActiveView if uidoc is not None else doc.ActiveView
    except Exception:
        v = doc.ActiveView
    if v is None:
        return None, []
    if tname_of(v) == 'ViewSheet':
        res = []
        for i in v.GetAllPlacedViews():
            pv = doc.GetElement(i)
            if pv is not None and is_plan(pv) and not vtype_is(pv, ('CeilingPlan',)):
                res.append(pv)
        return v, res
    if is_plan(v):
        return None, [v]
    return None, []


# ----------------------------------------------------------------- types used by D12 (made once, then reused)
def _type_named(doc, cls, name, style=None):
    for t in FilteredElementCollector(doc).OfClass(cls).ToElements():
        try:
            if ename(t) != name:
                continue
            if style is not None and t.StyleType != style:
                continue
            return t
        except Exception:
            continue
    return None


def _default_type(doc, group):
    try:
        tid = doc.GetDefaultElementTypeId(group)
        if tid is not None and idv(tid) > 0:
            return doc.GetElement(tid)
    except Exception:
        pass
    return None


def d12_types(doc, view, s, out):
    res = {'dim': None, 'spot': None, 'note': None}
    dt = _type_named(doc, DimensionType, D12_DIM, DimensionStyleType.Linear)
    if dt is None:
        src = user_dim_type(doc, view) or _default_type(doc, ElementTypeGroup.LinearDimensionType)
        if src is not None:
            dt = src.Duplicate(D12_DIM)
    res['dim'] = dt
    st = _type_named(doc, SpotDimensionType, D12_SPOT)
    if st is None:
        src = _default_type(doc, ElementTypeGroup.SpotElevationType)
        if src is None:
            for t in FilteredElementCollector(doc).OfClass(SpotDimensionType).ToElements():
                try:
                    if t.StyleType == DimensionStyleType.SpotElevation:
                        src = t
                        break
                except Exception:
                    pass
        if src is not None:
            st = src.Duplicate(D12_SPOT)
            try:
                fo = FormatOptions(UnitTypeId.Meters)
                fo.UseDefault = False
                fo.Accuracy = 0.001
                try:
                    fo.UsePlusPrefix = True
                except Exception:
                    pass
                st.SetUnitsFormatOptions(fo)
            except Exception as ex:
                log12('spot units: {0}'.format(ex))
    if st is not None:
        try:
            p = st.get_Parameter(BuiltInParameter.SPOT_ELEV_IND_ELEVATION)
            if p is not None and not p.IsReadOnly and (p.AsString() or '') != s['ffl_prefix']:
                p.Set(s['ffl_prefix'])
        except Exception as ex:
            log12('spot prefix: {0}'.format(ex))
    res['spot'] = st
    nt = _type_named(doc, TextNoteType, D12_NOTE)
    if nt is None:
        src = _default_type(doc, ElementTypeGroup.TextNoteType)
        if src is not None:
            nt = src.Duplicate(D12_NOTE)
    res['note'] = nt
    return res


def invisible_style(doc):
    try:
        lines = doc.Settings.Categories.get_Item(BuiltInCategory.OST_Lines)
        for sc in lines.SubCategories:
            if sc.Name in ('<Invisible lines>', 'Invisible lines') or idv(sc.Id) == cat_val(BuiltInCategory.OST_InvisibleLines):
                return sc.GetGraphicsStyle(GraphicsStyleType.Projection)
    except Exception as ex:
        log12('invisible style: {0}'.format(ex))
    return None


def clear_previous(doc, view, types):
    """delete this view's D12 dimensions, FFL levels, notes (and the invisible joint lines they used)."""
    tids = set(idv(t.Id) for t in (types['dim'], types['spot']) if t is not None)
    dels, lines = [], {}
    for d in FilteredElementCollector(doc, view.Id).OfClass(Dimension).ToElements():
        try:
            if idv(d.GetTypeId()) not in tids:
                continue
        except Exception:
            continue
        dels.append(d.Id)
        try:
            for r in d.References:
                e = doc.GetElement(r.ElementId)
                if e is not None and tname_of(e) == 'DetailLine':
                    lines[idv(e.Id)] = e.Id
        except Exception:
            pass
    if types['note'] is not None:
        for tn in FilteredElementCollector(doc, view.Id).OfClass(TextNote).ToElements():
            if same_id(tn.GetTypeId(), types['note'].Id):
                dels.append(tn.Id)
    n = len(dels)
    dels += list(lines.values())
    if dels:
        doc.Delete(List[ElementId](dels))
    return n


# ----------------------------------------------------------------- room sides (wall faces towards the room)
def room_walls(doc, view, r):
    O, R, U = _v2(view)
    segs = []
    try:
        for loop in r.GetBoundarySegments(SpatialElementBoundaryOptions()):
            for sg in loop:
                w = doc.GetElement(sg.ElementId)
                if w is None or tname_of(w) != 'Wall':
                    continue
                cv = sg.GetCurve()
                a, b = _to2(cv.GetEndPoint(0), O, R, U), _to2(cv.GetEndPoint(1), O, R, U)
                L = math.hypot(b[0] - a[0], b[1] - a[1])
                if L > 1e-6:
                    segs.append((w, a, b, ((b[0] - a[0]) / L, (b[1] - a[1]) / L)))
    except Exception as ex:
        log12('room boundary {0}: {1}'.format(idv(r.Id), ex))
    return segs


def room_sides(doc, view, segs, c, m, line_o, faces_cache):
    """wall faces left/right (m=0) or bottom/top (m=1) of point c on the line o = line_o -> ((pos, ref), (pos, ref))"""
    o = 1 - m
    lo = hi = None
    for w, a, b, d in segs:
        if abs(d[m]) > 0.087:
            continue
        if (a[o] - line_o) * (b[o] - line_o) > 1e-9:
            continue
        pos = (a[m] + b[m]) / 2.0
        if pos < c[m] and (lo is None or pos > lo[0]):
            lo = (pos, w)
        if pos > c[m] and (hi is None or pos < hi[0]):
            hi = (pos, w)
    if lo is None or hi is None:
        return None
    res = []
    for side_pos, w, want in ((lo[0], lo[1], 1), (hi[0], hi[1], -1)):
        key = idv(w.Id)
        if key not in faces_cache:
            faces_cache[key] = wall_faces(doc, view, w)
        best = None
        for ref, p2, n2 in faces_cache[key]:
            if abs(n2[m]) < 0.996:
                continue
            dist = abs(p2[m] - side_pos)
            if want * (p2[m] - side_pos) >= -1.0 * MMF and (best is None or dist < best[0]):
                best = (dist, ref, p2[m])
        if best is None:
            return None
        res.append((best[2], best[1]))
    if res[1][0] - res[0][0] < 300 * MMF:
        return None
    return res[0], res[1]


# ----------------------------------------------------------------- floors / tiles under the room
def _geo_opts(view=None):
    opt = Options()
    opt.ComputeReferences = True
    opt.IncludeNonVisibleObjects = False
    if view is not None:
        opt.View = view
    return opt


def solid_faces(e, view=None):
    """[(face, transform or None)] of the element's solids; family geometry keeps its symbol references."""
    res = []
    try:
        geo = e.get_Geometry(_geo_opts(view))
    except Exception:
        geo = None
    if geo is None:
        return res
    for g in geo:
        n = tname_of(g)
        if n == 'Solid':
            for f in g.Faces:
                res.append((f, None))
        elif n == 'GeometryInstance':
            try:
                tr = g.Transform
                for gg in g.GetSymbolGeometry():
                    if tname_of(gg) == 'Solid':
                        for f in gg.Faces:
                            res.append((f, tr))
            except Exception:
                pass
    return res


def _tp(tr, p):
    return tr.OfPoint(p) if tr is not None else p


def _tv(tr, v):
    return tr.OfVector(v) if tr is not None else v


def top_face_at(e, p, faces=None):
    """(face, ref, z) of the element's upward face over point p (x, y), or None."""
    best = None
    for f, tr in (faces if faces is not None else solid_faces(e)):
        if tname_of(f) != 'PlanarFace' or f.Reference is None:
            continue
        nz = _tv(tr, f.FaceNormal).Z
        if nz < 0.95:
            continue
        try:
            q = p if tr is None else tr.Inverse.OfPoint(p)
            ir = f.Project(XYZ(q.X, q.Y, f.Origin.Z + 10.0))
            if ir is None or not f.IsInside(ir.UVPoint):
                continue
        except Exception:
            continue
        z = _tp(tr, f.Origin).Z
        if best is None or z > best[2]:
            best = (f, f.Reference, z)
    return best


def floor_top_at(doc, e, p):
    """host floor: (face, ref, z) of its top face over p."""
    try:
        refs = list(HostObjectUtils.GetTopFaces(e))
    except Exception:
        refs = []
    for ref in refs:
        try:
            f = e.GetGeometryObjectFromReference(ref)
            if f is None:
                continue
            ir = f.Project(XYZ(p.X, p.Y, f.Origin.Z + 10.0 if tname_of(f) == 'PlanarFace' else p.Z + 10.0))
            if ir is None or not f.IsInside(ir.UVPoint):
                continue
            z = ir.XYZPoint.Z
            return (f, ref, z)
        except Exception:
            continue
    return top_face_at(e, p)


def bb_xy(e):
    try:
        bb = e.get_BoundingBox(None)
        return bb
    except Exception:
        return None


def is_tile_size(bb):
    if bb is None:
        return False
    dx, dy = (bb.Max.X - bb.Min.X) / MMF, (bb.Max.Y - bb.Min.Y) / MMF
    return TILE_MIN_MM <= dx <= TILE_MAX_MM and TILE_MIN_MM <= dy <= TILE_MAX_MM


def view_tiles(doc, view):
    """elements of the plan that are single tiles (parts / floors / generic models, small both ways)."""
    res = []
    for bic in (BuiltInCategory.OST_Parts, BuiltInCategory.OST_Floors, BuiltInCategory.OST_GenericModel):
        for e in in_view(doc, view, bic):
            bb = bb_xy(e)
            if is_tile_size(bb):
                res.append((e, bb))
    return res


def material_of_face(doc, e, f):
    try:
        if doc.IsPainted(e.Id, f):
            return doc.GetElement(doc.GetPaintedMaterial(e.Id, f))
    except Exception:
        pass
    try:
        return doc.GetElement(f.MaterialElementId)
    except Exception:
        return None


def model_pattern(doc, mat):
    """FillPattern (model) on the material's surface, or None."""
    if mat is None:
        return None, None
    for getter in (lambda: mat.SurfaceForegroundPatternId, lambda: mat.SurfacePatternId):
        try:
            pid = getter()
            if pid is None or idv(pid) <= 0:
                continue
            fpe = doc.GetElement(pid)
            fp = fpe.GetFillPattern()
            if fp.Target == FillPatternTarget.Model and not fp.IsSolidFill:
                return fp, fpe
        except Exception:
            continue
    return None, None


def pattern_info(fp, mat):
    """-> dict(grids=[(angle, offset, shift, origin_u, origin_v, index)], text=..)"""
    grids = []
    try:
        for i, g in enumerate(fp.GetFillGrids()):
            grids.append((g.Angle, g.Offset, g.Shift, g.Origin.U, g.Origin.V, i, len(list(g.GetSegments()))))
    except Exception as ex:
        log12('fill grids: {0}'.format(ex))
    ang = set(round(math.degrees(a) % 180.0) for a, _o, _s, _u, _v, _i, _n in grids)
    straight = all(a % 90 == 0 for a in ang)
    shifted = any(abs(s) > 1e-6 for _a, _o, s, _u, _v, _i, _n in grids)
    layout = 'GRID'
    if len(grids) > 2:
        layout = 'HERRINGBONE'
    elif shifted:
        layout = 'BRICK'
    if not straight:
        layout += ' 45 DEG' if 45 in ang or 135 in ang else ' DIAGONAL'
    size = ''
    w = [o for a, o, _s, _u, _v, _i, _n in grids if round(math.degrees(a) % 180.0) == 90]
    h = [o for a, o, _s, _u, _v, _i, _n in grids if round(math.degrees(a) % 180.0) == 0]
    if w and h:
        size = '{0:.0f} x {1:.0f}'.format(min(w) / MMF, min(h) / MMF)
    name = ename(mat) if mat is not None else ''
    if name.upper().startswith('TILE_'):
        text = name.replace('_', ' ')
    else:
        text = ' '.join(x for x in ('TILE', size, layout, '-', name) if x).replace(' - ', ' - ', 1)
    return {'grids': grids, 'layout': layout, 'size': size, 'text': text, 'straight': straight}


# ----------------------------------------------------------------- joints along one direction
def element_joints(doc, view, tiles, m, line_o, lo, hi):
    """tile elements crossed by the line o = line_o -> sorted [(pos, ref)] of their edges between lo and hi."""
    O, R, U = _v2(view)
    axis = (R, U)[m]
    o = 1 - m
    pts = []
    for e, bb in tiles:
        a2 = _to2(bb.Min, O, R, U)
        b2 = _to2(bb.Max, O, R, U)
        if not (min(a2[o], b2[o]) - 1e-6 <= line_o <= max(a2[o], b2[o]) + 1e-6):
            continue
        for f, tr in solid_faces(e):
            if tname_of(f) != 'PlanarFace' or f.Reference is None:
                continue
            n = _tv(tr, f.FaceNormal)
            if abs(n.DotProduct(axis)) < 0.996:
                continue
            pos = _to2(_tp(tr, f.Origin), O, R, U)[m]
            if lo + 3 * MMF < pos < hi - 3 * MMF:
                pts.append((pos, f.Reference))
    pts.sort(key=lambda x: x[0])
    res = []
    for p, r in pts:
        if not res or p - res[-1][0] > 1.0 * MMF:
            res.append((p, r))
    return res


def pattern_positions(view, info, m, lo, hi, base=None):
    """joint positions along m from the pattern grid that runs across m.
    base = one known joint position (measured in the view); None = pattern origin at the project internal origin."""
    O, R, U = _v2(view)
    axis = (R, U)[m]
    for a, off, _s, ou, ov, idx, _n in info['grids']:
        d = XYZ(math.cos(a), math.sin(a), 0)
        if abs(d.DotProduct(axis)) > 0.02 or off <= 1e-6:
            continue
        if base is None:
            base = XYZ(ou, ov, 0).Subtract(XYZ(O.X, O.Y, 0)).DotProduct(axis)
        k = math.ceil((lo + 3 * MMF - base) / off)
        res = []
        while len(res) < 400:
            p = base + k * off
            if p >= hi - 3 * MMF:
                break
            res.append(p)
            k += 1
        return res, idx, off
    return [], None, None


def pattern_offset(info, view, m):
    O, R, U = _v2(view)
    axis = (R, U)[m]
    for a, off, _s, _u, _v, _i, _n in info['grids']:
        if abs(XYZ(math.cos(a), math.sin(a), 0).DotProduct(axis)) <= 0.02 and off > 1e-6:
            return off
    return None


def measure_joint(doc, view, face_ref, lo, m, line_o):
    """Where is a real joint line of the floor's tile pattern?  Revit can dimension to pattern lines
    (<face>/<n> references): a test dimension from the wall / edge to one of them gives a joint position.
    The test dimensions are undone.  -> joint position along m, or None."""
    O, R, U = _v2(view)
    o = 1 - m
    try:
        fst = face_ref.ConvertToStableRepresentation(doc)
    except Exception:
        return None
    found = None
    st = SubTransaction(doc)
    st.Start()
    try:
        for n in range(0, 13):
            try:
                h = Reference.ParseFromStableRepresentation(doc, '{0}/{1}'.format(fst, n))
                ra = ReferenceArray()
                ra.Append(lo[1])
                ra.Append(h)
                a, b = [0.0, 0.0], [0.0, 0.0]
                a[m], b[m] = lo[0], lo[0] + 2000 * MMF
                a[o] = b[o] = line_o
                d = doc.Create.NewDimension(view, Line.CreateBound(_to3(a[0], a[1], O, R, U), _to3(b[0], b[1], O, R, U)), ra)
                doc.Regenerate()
                val = d.Value
                if val is not None and val > 0.5 * MMF:
                    found = (n, val)
                    break
            except Exception:
                continue
    finally:
        st.RollBack()
    log12('measure joint m={0}: {1}'.format(m, 'pattern line /{0} at {1:.1f} mm from the edge'.format(found[0], found[1] / MMF)
                                            if found else 'no pattern line reference'))
    return lo[0] + found[1] if found else None


def joint_line_ref(doc, view, m, pos, line_o, k, style):
    """fallback: a short invisible detail line on the joint, to dimension to."""
    O, R, U = _v2(view)
    o = 1 - m
    a, b = [0.0, 0.0], [0.0, 0.0]
    a[m] = b[m] = pos
    a[o], b[o] = line_o - 1.5 * k, line_o + 1.5 * k
    dc = doc.Create.NewDetailCurve(view, Line.CreateBound(_to3(a[0], a[1], O, R, U), _to3(b[0], b[1], O, R, U)))
    if style is not None:
        try:
            dc.LineStyle = style
        except Exception:
            pass
    return dc.GeometryCurve.Reference


# ----------------------------------------------------------------- per room
def chain_dim(doc, view, m, line_o, refs, dtype):
    O, R, U = _v2(view)
    o = 1 - m
    p0, p1 = [0.0, 0.0], [0.0, 0.0]
    p0[m], p1[m] = refs[0][0], refs[-1][0]
    p0[o] = p1[o] = line_o
    ra = ReferenceArray()
    for _p, r in refs:
        ra.Append(r)
    return new_dim(doc, view, Line.CreateBound(_to3(p0[0], p0[1], O, R, U), _to3(p1[0], p1[1], O, R, U)), ra, dtype)


def floor_edges(doc, view, e):
    """vertical faces of a floor (outer edge + holes) -> [(m, pos, omin, omax, ref)] in view 2D."""
    O, R, U = _v2(view)
    res = []
    for f, tr in solid_faces(e):
        if tname_of(f) != 'PlanarFace' or f.Reference is None:
            continue
        n = _tv(tr, f.FaceNormal)
        if abs(n.Z) > 0.05:
            continue
        m = None
        if abs(n.DotProduct(R)) > 0.996:
            m = 0
        elif abs(n.DotProduct(U)) > 0.996:
            m = 1
        if m is None:
            continue
        pts = []
        try:
            for loop in f.EdgeLoops:
                for ed in loop:
                    for q in ed.Tessellate():
                        pts.append(_to2(_tp(tr, q), O, R, U))
        except Exception:
            continue
        if not pts:
            continue
        o = 1 - m
        res.append((m, sum(p[m] for p in pts) / len(pts), min(p[o] for p in pts), max(p[o] for p in pts), f.Reference))
    return res


def zone_sides(doc, view, segs, p, m, line_o, faces_cache, edges):
    """nearest boundary each side of p along m on the line o = line_o: a wall face towards the room or a floor edge.
    -> ((pos, ref), (pos, ref)) or None"""
    o = 1 - m
    cands = []
    for w, a, b, d in segs:
        if abs(d[m]) > 0.087 or (a[o] - line_o) * (b[o] - line_o) > 1e-9:
            continue
        key = idv(w.Id)
        if key not in faces_cache:
            faces_cache[key] = wall_faces(doc, view, w)
        wpos = (a[m] + b[m]) / 2.0
        for ref, p2, n2 in faces_cache[key]:
            if abs(n2[m]) < 0.996:
                continue
            # the face towards p:  wall on the low side -> its face with the higher position, and the other way round
            if (wpos < p[m] and p2[m] >= wpos - 1 * MMF) or (wpos > p[m] and p2[m] <= wpos + 1 * MMF):
                cands.append((p2[m], ref, 0))
    for mm, pos, omin, omax, ref in edges:
        if mm == m and omin - 1 * MMF <= line_o <= omax + 1 * MMF:
            cands.append((pos, ref, 1))
    lo = hi = None
    for pos, ref, kind in cands:
        if pos < p[m] - 1 * MMF and (lo is None or pos > lo[0] + 1 * MMF or (abs(pos - lo[0]) <= 1 * MMF and kind < lo[2])):
            lo = (pos, ref, kind)
        if pos > p[m] + 1 * MMF and (hi is None or pos < hi[0] - 1 * MMF or (abs(pos - hi[0]) <= 1 * MMF and kind < hi[2])):
            hi = (pos, ref, kind)
    if lo is None or hi is None or hi[0] - lo[0] < 150 * MMF:
        return None
    return (lo[0], lo[1]), (hi[0], hi[1])


LABEL_RE = re.compile(r'^\s*(TILE\s*[A-Z0-9]{1,3})\b', re.I)


def user_tile_labels(doc, view, types, floors):
    """your own "TILE A (1200 x 600)" texts in the plan -> {floor id: 'TILE A'} (the floor the text sits on)."""
    res = {}
    try:
        top_z = view.GenLevel.Elevation + 1.0
    except Exception:
        top_z = None
    for tn in FilteredElementCollector(doc, view.Id).OfClass(TextNote).ToElements():
        if types['note'] is not None and same_id(tn.GetTypeId(), types['note'].Id):
            continue
        m = LABEL_RE.match(tn.Text or '')
        if not m:
            continue
        code = 'TILE ' + re.sub(r'^TILE\s*', '', m.group(1).upper())
        p = tn.Coord
        best = None
        for e in floors:
            ft = floor_top_at(doc, e, p)
            if ft is None or (top_z is not None and ft[2] > top_z):
                continue
            if best is None or ft[2] > best[1]:
                best = (e, ft[2])
        if best is not None:
            res[idv(best[0].Id)] = code
    return res


def tile_code(ctx, key, floor_id):
    """-> (code, already labelled by you).  Your own label wins; same tile kind = same letter; else the next free letter."""
    if floor_id in ctx['labels']:
        code = ctx['labels'][floor_id]
        ctx['codes'].setdefault(key, code)
        return code, True
    if key in ctx['codes']:
        return ctx['codes'][key], False
    used = set(ctx['labels'].values()) | set(ctx['codes'].values())
    n = 0
    while 'TILE ' + (chr(65 + n) if n < 26 else str(n + 1)) in used:
        n += 1
    ctx['codes'][key] = 'TILE ' + (chr(65 + n) if n < 26 else str(n + 1))
    return ctx['codes'][key], False


def room_zones(doc, view, r, ctx, c3):
    """tile areas of a room: [dict(kind, elem, info, key, ref, z, p3)] - one per patterned floor (inner tiles, border..),
    or one for the room's tile elements, or the plain floor under the room (FFL only)."""
    zr = c3.Z + 0.5
    try:
        rb = r.get_BoundingBox(None)
    except Exception:
        rb = None
    zones = []
    tiles = []
    for e, bb in ctx['tiles']:
        mid = bb.Min.Add(bb.Max).Multiply(0.5)
        try:
            if r.IsPointInRoom(XYZ(mid.X, mid.Y, zr)):
                tiles.append((e, bb))
        except Exception:
            pass
    if tiles:
        ft, fe = None, None
        for e, bb in tiles:
            ft = top_face_at(e, c3)
            if ft is not None:
                fe = e
                break
        if ft is None:
            fe = tiles[0][0]
            ft = top_face_at(fe, tiles[0][1].Min.Add(tiles[0][1].Max).Multiply(0.5))
        tt = doc.GetElement(fe.GetTypeId())
        zones.append({'kind': 'TILES', 'elem': fe, 'tiles': tiles, 'info': None, 'p3': c3,
                      'key': 'type:' + str(idv(fe.GetTypeId())) if tt is not None else 'tiles',
                      'ref': ft[1] if ft else None, 'z': ft[2] if ft else c3.Z})
        return zones
    if rb is None:
        return zones
    n = 14
    cand = []
    for e in ctx['floors']:
        bb = bb_xy(e)
        if bb is None or bb.Max.X < rb.Min.X or bb.Min.X > rb.Max.X or bb.Max.Y < rb.Min.Y or bb.Min.Y > rb.Max.Y:
            continue
        cand.append(e)
    # every sample point of the room belongs to the TOP floor there (tile finish over the structural slab)
    per = {}
    for i in range(n + 1):
        for j in range(n + 1):
            x = rb.Min.X + (rb.Max.X - rb.Min.X) * (0.03 + 0.94 * i / float(n))
            y = rb.Min.Y + (rb.Max.Y - rb.Min.Y) * (0.03 + 0.94 * j / float(n))
            try:
                if not r.IsPointInRoom(XYZ(x, y, zr)):
                    continue
            except Exception:
                continue
            top = None
            for e in cand:
                ft = floor_top_at(doc, e, XYZ(x, y, c3.Z))
                if ft is not None and ft[2] <= zr + 1.0 and (top is None or ft[2] > top[1][2] + 1 * MMF):
                    top = (e, ft)
            if top is not None:
                per.setdefault(idv(top[0].Id), (top[0], []))[1].append((x, y, top[1]))
    m3 = 300 * MMF
    for _key, (e, pts) in per.items():
        mx = sum(q[0] for q in pts) / len(pts)
        my = sum(q[1] for q in pts) / len(pts)
        best = None
        for clear in (True, False):
            for x, y, ft in pts:
                if clear and not all(floor_top_at(doc, e, XYZ(x + ox, y + oy, c3.Z)) is not None
                                     for ox, oy in ((m3, 0), (-m3, 0), (0, m3), (0, -m3))):
                    continue
                d = (x - mx) ** 2 + (y - my) ** 2
                if best is None or d < best[0]:
                    best = (d, x, y, ft)
            if best is not None:
                break
        _d, x, y, ft = best
        mat = material_of_face(doc, e, ft[0])
        fp, _fpe = model_pattern(doc, mat)
        info = pattern_info(fp, mat) if fp is not None else None
        zones.append({'kind': 'PATTERN' if info else 'PLAIN', 'elem': e, 'info': info, 'tiles': None,
                      'key': 'mat:' + (str(idv(mat.Id)) if mat is not None else '-'), 'ref': ft[1], 'z': ft[2],
                      'p3': XYZ(x, y, c3.Z), 'samples': len(pts), 'mat_name': ename(mat) if mat is not None else ''})
    pat = [z for z in zones if z['kind'] == 'PATTERN']
    if pat:
        return sorted(pat, key=lambda z: -z['samples'])
    if zones:   # no tiles: only the biggest plain floor, for the FFL level
        return [max(zones, key=lambda z: z['samples'])]
    return zones


def d12_room(doc, view, r, ctx, s, cnt, vout):
    O, R, U = _v2(view)
    k = view.Scale * MMF
    c3 = room_point(r)
    if c3 is None:
        return
    c = _to2(c3, O, R, U)
    rname = '{0} {1}'.format(pstr(r, BuiltInParameter.ROOM_NUMBER), pstr(r, BuiltInParameter.ROOM_NAME)).strip()
    segs = room_walls(doc, view, r)
    zr = c3.Z + 0.5

    def inside(x, y):
        q = _to3(x, y, O, R, U)
        try:
            return r.IsPointInRoom(XYZ(q.X, q.Y, zr))
        except Exception:
            return False

    zones = room_zones(doc, view, r, ctx, c3)
    if not zones:
        cnt['nofloor'] += 1
        vout.append('  CHECK room {0}: no floor under it - nothing to dimension, no FFL level'.format(rname))
        return
    if all(z['kind'] == 'PLAIN' for z in zones):
        vout.append('  CHECK room {0}: its floor has no tile pattern and no tile elements - FFL level only'.format(rname))
    for zi, z in enumerate(zones):
        if not in_crop(view, z['p3']):
            cnt['outside'] += 1
            continue
        cnt['src_' + z['kind']] = cnt.get('src_' + z['kind'], 0) + 1
        p = _to2(z['p3'], O, R, U)
        if z['kind'] == 'TILES':
            p = c
        edges = floor_edges(doc, view, z['elem']) if z['kind'] == 'PATTERN' else []
        # where the strings go: 6 / 13 mm (paper) inside the low edge of the tile area
        ext = {}
        for m in (0, 1):
            ext[m] = zone_sides(doc, view, segs, p, m, p[1 - m], ctx['faces'], edges)
        for m in (0, 1):
            o = 1 - m
            if ext[m] is None or ext[o] is None:
                cnt['notsq'] += 1
                continue
            span_o = ext[o][1][0] - ext[o][0][0]
            lines = [('tile', ext[o][0][0] + min(6 * k, 0.25 * span_o)), ('all', ext[o][0][0] + min(13 * k, 0.5 * span_o))]
            for what, line_o in lines:
                if what == 'tile' and (not s['tile_dims'] or z['kind'] == 'PLAIN'):
                    continue
                if what == 'all' and not s['overall']:
                    continue
                pt = [0.0, 0.0]
                pt[m], pt[o] = p[m], line_o
                if not inside(pt[0], pt[1]):
                    line_o = p[o] + (-1 if what == 'tile' else 1) * 3 * k
                sd = zone_sides(doc, view, segs, p, m, line_o, ctx['faces'], edges) or ext[m]
                lo, hi = sd
                try:
                    if what == 'all':
                        chain_dim(doc, view, m, line_o, [lo, hi], ctx['types']['dim'])
                        cnt['overall'] += 1
                        continue
                    joints = []
                    if z['kind'] == 'TILES':
                        joints = element_joints(doc, view, z['tiles'], m, line_o, lo[0], hi[0])[:2]
                    else:
                        if pattern_offset(z['info'], view, m) is None:
                            cnt['angled'] += 1
                            continue
                        key = (idv(z['elem'].Id), m)
                        if key not in ctx['bases']:
                            ctx['bases'][key] = measure_joint(doc, view, z['ref'], lo, m, line_o) if (
                                ctx['hatch'] and z['ref'] is not None) else None
                            if ctx['bases'][key] is None:
                                cnt['assumed'] += 1
                        pos, gidx, off = pattern_positions(view, z['info'], m, lo[0], hi[0], ctx['bases'][key])
                        for pp in pos[:2]:
                            joints.append((pp, joint_line_ref(doc, view, m, pp, line_o, k, ctx['invisible'])))
                    if not joints:
                        cnt['nojoint'] += 1
                        continue
                    chain_dim(doc, view, m, line_o, [lo] + joints, ctx['types']['dim'])
                    cnt['tile'] += 1
                except Exception as ex:
                    cnt['dimfail'] += 1
                    log12('dim {0} zone {1} m={2} {3}: {4}'.format(rname, zi, m, what, ex))

        # note + FFL in the middle of the area, kept clear of the room tags
        base = [p[0], p[1]]
        for hx, hy in ctx['tagheads']:
            if abs(base[0] - hx) < 25 * k and abs(base[1] - hy) < 9 * k:
                base[1] = hy - 9 * k
        note_made = False
        if s['notes'] and z['kind'] != 'PLAIN' and ctx['types']['note'] is not None:
            code, labelled = tile_code(ctx, z['key'], idv(z['elem'].Id))
            if labelled:
                cnt['labelled'] += 1
            else:
                if z['kind'] == 'TILES':
                    tl = z['tiles']
                    ws = sorted((bb.Max.X - bb.Min.X) / MMF for _e, bb in tl)
                    hs = sorted((bb.Max.Y - bb.Min.Y) / MMF for _e, bb in tl)
                    tt = doc.GetElement(z['elem'].GetTypeId())
                    line1 = '{0:.0f} x {1:.0f}'.format(ws[len(ws) // 2], hs[len(hs) // 2])
                    line2 = ename(tt) if tt is not None else ''
                else:
                    inf = z['info']
                    line1 = ' '.join(x for x in (inf['size'], inf['layout']) if x)
                    line2 = z.get('mat_name', '')
                txt = '{0} - {1}'.format(code, line1) + ('\n' + line2 if line2 else '')
                try:
                    opts = TextNoteOptions(ctx['types']['note'].Id)
                    opts.HorizontalAlignment = HorizontalTextAlignment.Center
                    TextNote.Create(doc, view.Id, _to3(base[0], base[1], O, R, U), txt, opts)
                    cnt['notes'] += 1
                    note_made = True
                except Exception as ex:
                    log12('note {0}: {1}'.format(rname, ex))
        if s['ffl'] and ctx['types']['spot'] is not None and z['ref'] is not None:
            q2 = (base[0], base[1] - (11 if note_made else 0) * k)
            q = _to3(q2[0], q2[1], O, R, U)
            ft = top_face_at(z['elem'], q) if z['kind'] == 'TILES' else floor_top_at(doc, z['elem'], q)
            if ft is None:
                q, zz = z['p3'], z['z']
            else:
                zz = ft[2]
            pz = XYZ(q.X, q.Y, zz)
            try:
                sp = doc.Create.NewSpotElevation(view, z['ref'], pz, pz, pz, pz, False)
                if sp is not None and not same_id(sp.GetTypeId(), ctx['types']['spot'].Id):
                    set_type(sp, ctx['types']['spot'].Id)
                cnt['ffl'] += 1
            except Exception as ex:
                cnt['fflfail'] += 1
                log12('ffl {0}: {1}'.format(rname, ex))


def in_crop(view, p, margin=0.0):
    """is the model point inside the view's crop box (always True when the crop is off)?"""
    try:
        if not view.CropBoxActive:
            return True
        cb = view.CropBox
        q = cb.Transform.Inverse.OfPoint(p)
        return (cb.Min.X - margin <= q.X <= cb.Max.X + margin) and (cb.Min.Y - margin <= q.Y <= cb.Max.Y + margin)
    except Exception:
        return True


def view_room_tags(doc, view):
    """every room tag drawn in this view - also the ones outside the crop (a view filter would miss those)."""
    res = []
    for t in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_RoomTags).WhereElementIsNotElementType().ToElements():
        try:
            if same_id(t.OwnerViewId, view.Id):
                res.append(t)
        except Exception:
            pass
    return res


def d12_tag_rooms(doc, view, sym, out):
    """tag the rooms of the plan that have no tag yet; existing tags are left exactly as they are."""
    have = set()
    for t in view_room_tags(doc, view):
        for getter in (lambda: t.Room.Id, lambda: t.TaggedLocalRoomId):
            try:
                have.add(idv(getter()))
                break
            except Exception:
                pass
    made = skip = 0
    for r in in_view(doc, view, BuiltInCategory.OST_Rooms):
        try:
            if r.Area <= 1e-6:
                continue
        except Exception:
            continue
        if idv(r.Id) in have:
            skip += 1
            continue
        p = room_point(r)
        if p is None or not in_crop(view, p):
            continue
        try:
            tg = doc.Create.NewRoomTag(LinkElementId(r.Id), UV(p.X, p.Y), view.Id)
            if tg is not None and sym is not None and idv(tg.GetTypeId()) != idv(sym.Id):
                if not sym.IsActive:
                    sym.Activate()
                set_type(tg, sym.Id)
            made += 1
        except Exception as ex:
            log12('room tag {0}: {1}'.format(idv(r.Id), ex))
    out.append('  Room tags: {0} new{1}'.format(made, ', {0} rooms already tagged (kept as they are)'.format(skip) if skip else ''))
    return made


def d12_view(doc, view, s, tags, vout, preview_counts):
    if tname_of(view) != 'ViewPlan':
        vout.append('  SKIPPED - not a floor plan')
        return
    types = d12_types(doc, view, s, vout)
    if types['dim'] is None:
        vout.append('  CHECK no linear dimension type in the project')
    removed = clear_previous(doc, view, types)
    doc.Regenerate()
    if s.get('make_rooms') and s.get('tags'):
        make_rooms(doc, view, vout, tags.get('rooms', (None, None))[0] if tags else None)
        doc.Regenerate()
    rooms = [r for r in in_view(doc, view, BuiltInCategory.OST_Rooms) if r.Area > 1e-6]
    if not rooms:
        vout.append('  CHECK NO rooms in this plan - D12 works room by room (place rooms, or close the walls)')
        return
    if s.get('tags') and tags and 'rooms' in tags:
        d12_tag_rooms(doc, view, tags['rooms'][0], vout)
    ctx = {'types': types, 'faces': {}, 'tiles': view_tiles(doc, view),
           'floors': [e for e in in_view(doc, view, BuiltInCategory.OST_Floors) if not is_tile_size(bb_xy(e))],
           'hatch': HATCH_REFS, 'invisible': invisible_style(doc), 'codes': {}, 'bases': {}, 'tagheads': []}
    ctx['labels'] = user_tile_labels(doc, view, types, ctx['floors'])
    O, R, U = _v2(view)
    for t in view_room_tags(doc, view):
        try:
            ctx['tagheads'].append(_to2(t.TagHeadPosition, O, R, U))
        except Exception:
            try:
                ctx['tagheads'].append(_to2(t.Location.Point, O, R, U))
            except Exception:
                pass
    cnt = {'tile': 0, 'overall': 0, 'ffl': 0, 'notes': 0, 'notsq': 0, 'angled': 0, 'nojoint': 0, 'dimfail': 0,
           'nofloor': 0, 'fflfail': 0, 'assumed': 0, 'labelled': 0, 'outside': 0}
    for r in sorted(rooms, key=lambda x: pstr(x, BuiltInParameter.ROOM_NUMBER)):
        d12_room(doc, view, r, ctx, s, cnt, vout)
    vout.append('  Tile dimensions (start + one tile): {0}   overall room sizes: {1}   FFL levels: {2}   tile notes: {3}'.format(
        cnt['tile'], cnt['overall'], cnt['ffl'], cnt['notes']))
    vout.append('  Tile areas: {0} PATTERN floors, {1} rooms with TILE elements, {2} floors without tiles{3}'.format(
        cnt.get('src_PATTERN', 0), cnt.get('src_TILES', 0), cnt.get('src_PLAIN', 0),
        ', old D12 items replaced: {0}'.format(removed) if removed else ''))
    if cnt['angled']:
        vout.append('  CHECK {0} directions with a 45 deg / diagonal pattern: no straight joint to dimension (note shows the tile)'.format(cnt['angled']))
    if cnt['outside']:
        vout.append('  {0} tile areas lie outside the view crop - left alone'.format(cnt['outside']))
    if cnt['labelled']:
        vout.append('  {0} tile areas already have your TILE label - kept, no second note'.format(cnt['labelled']))
    if cnt['assumed']:
        vout.append('  CHECK {0} tile directions: joint position could not be measured in the view - taken from the pattern origin; check the start dimension against the tile lines'.format(cnt['assumed']))
    if cnt['notsq']:
        vout.append('  CHECK {0} directions skipped: no parallel walls on both sides (slanted / open room)'.format(cnt['notsq']))
    if cnt['nojoint'] or cnt['dimfail'] or cnt['fflfail']:
        vout.append('  CHECK not made: {0} tile dims without a joint, {1} dimensions failed, {2} FFL levels failed (see {3})'.format(
            cnt['nojoint'], cnt['dimfail'], cnt['fflfail'], D12_LOG))
    for key in ('tile', 'overall', 'ffl', 'notes'):
        preview_counts[key] = preview_counts.get(key, 0) + cnt[key]


def d12_run(doc, uidoc, views=None, settings=None, preview=False):
    """Main entry for the button and the Dynamo graph.  Returns the report lines."""
    s = d12_settings(settings)
    head = ['{0}  -  {1}  -  {2}'.format(D12_TITLE, doc.Title, datetime.datetime.now().strftime('%Y-%m-%d %H:%M'))]
    sheet = None
    if views is None:
        sheet, views = d12_views(doc, uidoc)
    views = [v for v in views if v is not None and is_plan(v)]
    if sheet is not None:
        head.append('Sheet {0} - {1}: {2} plan(s) on it'.format(sheet.SheetNumber, sheet.Name, len(views)))
    if not views:
        return head + ['FAILED open the SHEET with the tiling plan on it (or the tiling plan itself), then run again']
    pre = []
    tags = {}
    if s['tags']:
        s11 = get_settings({'rooms': True, 'doors': False, 'windows': False, 'walls': False})
        if not tag_symbols(doc, BuiltInCategory.OST_RoomTags):     # only when the project has no room tag at all
            ensure_tag_families(doc, s11, pre)
        tags = choose_tags(doc, views, s11, [])
    out = []
    counts = {}
    tg = TransactionGroup(doc, D12_TITLE)
    tg.Start()
    try:
        for v in views:
            vout = ['VIEW "{0}"  (1:{1})'.format(vname(v), v.Scale)]
            t = Transaction(doc, 'D12 tiling ' + vname(v))
            t.Start()
            try:
                d12_view(doc, v, s, tags, vout, counts)
                st = t.Commit()
                if st != TransactionStatus.Committed:
                    vout.append('  FAILED: Revit rolled this view back (a warning was cancelled) - nothing kept here')
            except Exception as ex:
                t.RollBack()
                vout.append('  FAILED: {0}'.format(ex))
                import traceback
                log12(traceback.format_exc())
            out += vout
        if preview:
            tg.RollBack()
            head.append('PREVIEW ONLY - nothing kept (RUN = True to annotate)')
        else:
            tg.Assimilate()
        head.append('{0} tile dims, {1} overall dims, {2} FFL levels, {3} tile notes in {4} view(s)'.format(
            counts.get('tile', 0), counts.get('overall', 0), counts.get('ffl', 0), counts.get('notes', 0), len(views)))
    except Exception:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        raise
    lines = head + [''] + pre + out
    log12('\n=== ' + datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S') + '\n' + '\n'.join(lines))
    return lines
