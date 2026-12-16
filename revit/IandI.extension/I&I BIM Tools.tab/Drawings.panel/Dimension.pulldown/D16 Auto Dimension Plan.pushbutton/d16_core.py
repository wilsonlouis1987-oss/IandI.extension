# -*- coding: utf-8 -*-
# =====================================================================
#  D16 AUTO DIMENSION   (Revit 2026)   v1
#  Automatic, tidy dimension strings in the open PLAN view:
#    GRID        grid-to-grid chain + overall grid dimension
#    WALL_WALL   wall faces: spans between walls on the outside + room widths / lengths inside + overall building
#    DOOR        wall face (or opening edge) -> door opening edges -> wall face, along each host wall
#    WINDOW      same for windows
#    THICK       thickness of the walls on the outside string
#  Every dimension string sits on its own parallel line, the same distance apart (paper mm), outside the building:
#    closest = openings (door / window), then wall string, then grid string, outermost = overall.
#  Every dimension made here carries a hidden tag (extensible storage)  D16 AUTO|<kind>.  Run again = the earlier D16 dimensions of
#  the ticked kinds in this view are replaced (no doubles).  Delete = removes only D16 dimensions.  One undo (Ctrl+Z).
#  Engine = pure Revit API, works in pyRevit (IronPython 2.7) and Dynamo CPython3.  No f-strings, no generator
#  expressions (they fail inside long functions on Revit 2026's IronPython).
# =====================================================================
import clr
import math
import traceback
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import (FilteredElementCollector, BuiltInCategory, BuiltInParameter, Wall, WallKind, Grid, Line, XYZ,
                               Reference, ReferenceArray, Dimension, DimensionType, DimensionStyleType, ElementTypeGroup,
                               HostObjectUtils, ShellLayerType, Options, ViewPlan, ViewType, Transaction, TransactionGroup,
                               FamilyInstance, FamilyInstanceReferenceType, SpatialElementBoundaryOptions,
                               SpatialElementBoundaryLocation, PlanarFace, Solid, IFailuresPreprocessor, FailureSeverity,
                               FailureProcessingResult, Curve, ElementId, ElementType, FormatOptions, UnitTypeId,
                               TransactionStatus)
from System.Collections.Generic import List
from System import Guid, String
from Autodesk.Revit.DB.ExtensibleStorage import Schema, SchemaBuilder, Entity, AccessLevel

D16_TITLE = 'D16 Auto Dimension'
D16_TAG = 'D16 AUTO'
MMF = 1.0 / 304.8

D16_DEFAULTS = {
    'grid': True,          # grid-to-grid chain + overall
    'wall_wall': True,     # wall faces: spans outside, room widths inside, overall building
    'door': True,          # wall -> door opening -> wall
    'window': True,        # wall -> window opening -> wall
    'thick': True,         # wall thickness
    'overall': True,       # overall dimension string (outermost)
    'rooms': True,         # internal room width / length (part of wall_wall)
    'scope': 'VIEW',       # VIEW = everything in the open view, SELECTED = only the selected elements
    'direction': 'BOTH',   # BOTH / HORIZONTAL / VERTICAL
    'side': 'BOTTOM-LEFT',  # side of the building for the grid / wall / overall strings: BOTTOM-LEFT or TOP-RIGHT
    'offset': 10.0,        # paper mm: building face -> first string
    'spacing': 7.0,        # paper mm between strings
    'dim_type': 'ISO',     # 'ISO' = ISO 129 / ISO 3098 style (made once from the project default), a style NAME, or '' = project default
    'text_mm': 2.5,        # ISO text height in paper mm
    'tidy_text': True,     # move dimension texts that would overlap (short spans) up / out so every number can be read
    'min_len': 30.0,       # model mm: shorter spans are not dimensioned
    'delete_only': False,  # only delete the D16 dimensions of this view
}

# Wall-to-Wall and Wall thickness share the wall string (run together = one continuous chain), so either one replaces the other's earlier output
KINDS_OF = {'grid': ['GRID', 'GRID_ALL'], 'wall_wall': ['WALL', 'ROOM', 'BUILDING', 'THICK'], 'door': ['DOOR'], 'window': ['WINDOW'],
            'thick': ['THICK', 'WALL']}
ORDER = ['OPEN', 'WOPEN', 'WALL', 'OVERALL', 'GRID', 'GOVERALL']      # outward from the building: doors, windows, walls, overall, grids, grid overall


def idv(eid):
    try:
        return int(eid.Value)
    except Exception:
        return int(eid.IntegerValue)


def tname(e):
    try:
        return e.GetType().Name
    except Exception:
        return ''


def type_name(t):
    if t is None:
        return ''
    for bip in (BuiltInParameter.SYMBOL_NAME_PARAM, BuiltInParameter.ALL_MODEL_TYPE_NAME):
        try:
            p = t.get_Parameter(bip)
            if p is not None and p.AsString():
                return p.AsString()
        except Exception:
            pass
    return ''


def comment_of(e):
    try:
        p = e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
        return (p.AsString() or '') if p is not None else ''
    except Exception:
        return ''


def set_comment(e, txt):
    try:
        p = e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
        if p is not None and not p.IsReadOnly:
            p.Set(txt)
    except Exception:
        pass


# ------------------------------------------------------------------ tag stored IN the dimension (Dimension has no Comments parameter)
_SCHEMA = [None]
_SCHEMA_GUID = Guid('6f8d2a3e-1c44-4b7e-9d10-5a2e7b8c9d16')


def get_schema():
    if _SCHEMA[0] is not None:
        return _SCHEMA[0]
    sc = Schema.Lookup(_SCHEMA_GUID)
    if sc is None:
        b = SchemaBuilder(_SCHEMA_GUID)
        b.SetSchemaName('SD_D16_AutoDim')
        b.SetReadAccessLevel(AccessLevel.Public)
        b.SetWriteAccessLevel(AccessLevel.Public)
        b.AddSimpleField('Tag', clr.GetClrType(String))
        sc = b.Finish()
    _SCHEMA[0] = sc
    return sc


def set_tag(d, text):
    try:
        sc = get_schema()
        ent = Entity(sc)
        ent.Set[String](sc.GetField('Tag'), text)     # Dynamo CPython3 cannot use the name form
        d.SetEntity(ent)
        return True
    except Exception as ex:
        _ERR.append('tag: %s' % str(ex)[:120])
        return False


def get_tag(d):
    try:
        ent = d.GetEntity(get_schema())
        if ent is None or not ent.IsValid():
            return ''
        return ent.Get[String](get_schema().GetField('Tag')) or ''
    except Exception:
        return ''


# ------------------------------------------------------------------ failures: never a dialog
_ERR = []
try:
    import uuid as _uuid

    class _Quiet(IFailuresPreprocessor):
        __namespace__ = 'D16_' + _uuid.uuid4().hex[:10]

        def PreprocessFailures(self, fa):
            err = False
            try:
                for m in fa.GetFailureMessages():
                    if m.GetSeverity() == FailureSeverity.Warning:
                        fa.DeleteWarning(m)
                    else:
                        err = True
                        try:
                            _ERR.append(m.GetDescriptionText())
                        except Exception:
                            _ERR.append('Revit error')
            except Exception:
                pass
            if err:
                return FailureProcessingResult.ProceedWithRollBack
            return FailureProcessingResult.Continue
except Exception:
    _Quiet = None


def _tx(doc, name):
    t = Transaction(doc, name)
    try:
        if _Quiet is not None:
            o = t.GetFailureHandlingOptions()
            o.SetFailuresPreprocessor(_Quiet())
            t.SetFailureHandlingOptions(o)
    except Exception:
        pass
    return t


# ------------------------------------------------------------------ view / dimension type
def plan_view(doc, uidoc):
    v = None
    try:
        v = uidoc.ActiveView if uidoc is not None else doc.ActiveView
    except Exception:
        v = doc.ActiveView
    if v is None or not isinstance(v, ViewPlan) or v.IsTemplate:
        return None
    return v


def level_z(view):
    try:
        return view.GenLevel.Elevation
    except Exception:
        return 0.0


def linear_types(doc):
    out = []
    for t in FilteredElementCollector(doc).OfClass(DimensionType):
        try:
            if t.StyleType == DimensionStyleType.Linear:
                out.append(t)
        except Exception:
            pass
    return out


ISO_STYLE = 'SD ISO 129 Linear'


def iso_style(doc, text_mm):
    """ISO 129 / ISO 3098 drafting style: text 2.5 mm (paper) Arial, text offset 1 mm, witness line gap 2 mm / extension 2 mm,
    oblique tick, millimetres. Made once (duplicate of the project's default linear style); existing style reused."""
    types = linear_types(doc)
    name = '%s %.1f mm' % (ISO_STYLE, text_mm)
    for t in types:
        if type_name(t) == name:
            return t, 'ISO style "%s" (existing)' % name
    base = None
    try:
        base = doc.GetElement(doc.GetDefaultElementTypeId(ElementTypeGroup.LinearDimensionType))
    except Exception:
        base = None
    if base is None:
        if not types:
            return None, 'no linear dimension style to copy'
        base = types[0]
    dt = base.Duplicate(name)

    def sp(pname, val):
        try:
            p = dt.LookupParameter(pname)
            if p is not None and not p.IsReadOnly:
                p.Set(val)
        except Exception:
            pass
    sp('Text Size', text_mm * MMF)
    sp('Text Font', 'Arial')
    sp('Width Factor', 1.0)
    sp('Text Offset', 1.0 * MMF)
    sp('Witness Line Gap to Element', 2.0 * MMF)
    sp('Witness Line Extension', 2.0 * MMF)
    sp('Dimension Line Extension', 2.0 * MMF)
    try:
        ticks = []
        for a in FilteredElementCollector(doc).OfClass(ElementType):
            try:
                if a.Category is None and 'DIAGONAL' in type_name(a).upper():
                    ticks.append(a)
            except Exception:
                pass
        ticks.sort(key=lambda a: ('3MM' not in type_name(a).upper().replace(' ', ''), len(type_name(a))))
        if ticks:
            sp('Tick Mark', ticks[0].Id)
    except Exception:
        pass
    try:
        fo = FormatOptions(UnitTypeId.Millimeters)
        fo.UseDefault = False
        fo.Accuracy = 1.0
        dt.SetUnitsFormatOptions(fo)
    except Exception:
        pass
    return dt, 'ISO style "%s" made: text %.1f mm Arial, oblique tick, witness gap / extension 2 mm, millimetres' % (name, text_mm)


def pick_dim_type(doc, name, text_mm=2.5):
    """-> (DimensionType, message). A named type if it exists, else the project's default linear type."""
    types = linear_types(doc)
    key = (name or '').strip().lower()
    if key == 'iso':
        try:
            return iso_style(doc, text_mm)
        except Exception as ex:
            return None, 'ISO style could not be made (%s) - project default used' % str(ex)[:60]
    if key:
        for t in types:
            if type_name(t).lower() == key:
                return t, 'dimension style "%s"' % type_name(t)
        for t in types:
            if key in type_name(t).lower():
                return t, 'dimension style "%s" (closest to "%s")' % (type_name(t), name)
    try:
        tid = doc.GetDefaultElementTypeId(ElementTypeGroup.LinearDimensionType)
        t = doc.GetElement(tid)
        if t is not None:
            note = 'dimension style "%s" (project default)' % type_name(t)
            if key:
                note += ' - "%s" not found' % name
            return t, note
    except Exception:
        pass
    if types:
        return types[0], 'dimension style "%s" (first linear style)' % type_name(types[0])
    return None, 'no linear dimension style in the project'


def type_names(doc):
    return sorted(set([type_name(t) for t in linear_types(doc)]))


# ------------------------------------------------------------------ geometry helpers (all internal units = feet)
def wall_axis(w):
    """-> ('V'|'H', centre line coordinate, run start, run end) for an orthogonal straight wall, else None.
    'H' runs along X (centre = Y), 'V' runs along Y (centre = X)."""
    try:
        loc = w.Location
        c = loc.Curve
        if tname(c) != 'Line':
            return None
        p, q = c.GetEndPoint(0), c.GetEndPoint(1)
    except Exception:
        return None
    dx, dy = q.X - p.X, q.Y - p.Y
    L = math.sqrt(dx * dx + dy * dy)
    if L < 1e-6:
        return None
    if abs(dy) / L < 0.0005:
        return ('H', (p.Y + q.Y) / 2.0, min(p.X, q.X), max(p.X, q.X))
    if abs(dx) / L < 0.0005:
        return ('V', (p.X + q.X) / 2.0, min(p.Y, q.Y), max(p.Y, q.Y))
    return None


def face_pos(w, ref, axis):
    try:
        g = w.GetGeometryObjectFromReference(ref)
        if g is not None and hasattr(g, 'Origin'):
            return g.Origin.X if axis == 'X' else g.Origin.Y
    except Exception:
        pass
    return None


def side_faces(w, axis):
    """the two side faces of a wall -> [(pos, ref), (pos, ref)] sorted by position along `axis` ('X' or 'Y')"""
    res = []
    for shell in (ShellLayerType.Exterior, ShellLayerType.Interior):
        try:
            refs = HostObjectUtils.GetSideFaces(w, shell)
            refs = list(refs) if refs is not None else []     # Dynamo CPython3 gives a Python list (no .Count)
            if refs:
                r = refs[0]
                pos = face_pos(w, r, axis)
                if pos is not None:
                    res.append((pos, r))
        except Exception:
            pass
    if len(res) != 2 or abs(res[0][0] - res[1][0]) < 1e-6:
        return None
    res.sort(key=lambda x: x[0])
    return res


def end_face(w, axis, at_min):
    """reference of the wall END face (normal along `axis`) at the lower / higher end -> (pos, ref) or None"""
    try:
        o = Options()
        o.ComputeReferences = True
        o.IncludeNonVisibleObjects = False
        best = None
        for g in w.get_Geometry(o):
            solids = []
            if tname(g) == 'Solid':
                solids.append(g)
            else:
                try:
                    for gg in g.GetInstanceGeometry():
                        if tname(gg) == 'Solid':
                            solids.append(gg)
                except Exception:
                    pass
            for s in solids:
                for f in s.Faces:
                    if tname(f) != 'PlanarFace':
                        continue
                    n = f.FaceNormal
                    comp = n.X if axis == 'X' else n.Y
                    if abs(comp) < 0.999:
                        continue
                    pos = f.Origin.X if axis == 'X' else f.Origin.Y
                    if best is None or (at_min and pos < best[0]) or ((not at_min) and pos > best[0]):
                        if f.Reference is not None:
                            best = (pos, f.Reference)
        return best
    except Exception:
        return None


def opening_width(fi):
    names = ['DOOR_WIDTH', 'WINDOW_WIDTH', 'FAMILY_WIDTH_PARAM']
    for src in (fi, getattr(fi, 'Symbol', None)):
        if src is None:
            continue
        for n in names:
            try:
                bip = getattr(BuiltInParameter, n)
                p = src.get_Parameter(bip)
                if p is not None and p.AsDouble() > 1e-6:
                    return p.AsDouble()
            except Exception:
                pass
        for n in ('Width', 'Rough Width'):
            try:
                p = src.LookupParameter(n)
                if p is not None and p.AsDouble() > 1e-6:
                    return p.AsDouble()
            except Exception:
                pass
    return None


def wall_faces_along(w, axis):
    """all planar faces of the wall whose normal runs along `axis` -> [(pos, ref, ymin, ymax)] (pos along axis)"""
    res = []
    try:
        o = Options()
        o.ComputeReferences = True
        for g in w.get_Geometry(o):
            solids = []
            if tname(g) == 'Solid':
                solids.append(g)
            else:
                try:
                    for gg in g.GetInstanceGeometry():
                        if tname(gg) == 'Solid':
                            solids.append(gg)
                except Exception:
                    pass
            for sd in solids:
                for f in sd.Faces:
                    if tname(f) != 'PlanarFace' or f.Reference is None:
                        continue
                    n = f.FaceNormal
                    comp = n.X if axis == 'X' else n.Y
                    if abs(comp) < 0.999:
                        continue
                    pos = f.Origin.X if axis == 'X' else f.Origin.Y
                    res.append((pos, f.Reference))
    except Exception:
        pass
    return res


def opening_edges(fi, axis, host=None):
    """-> [(pos_low, ref_low), (pos_high, ref_high)] of the opening edges, or None.
    1st choice: the family's Left / Right references.  2nd: the faces of the host wall that form the opening."""
    try:
        w = opening_width(fi)
        if w is None:
            return None
        pt = fi.Location.Point
        bx = fi.GetTransform().BasisX
        comp = bx.X if axis == 'X' else bx.Y
        c = pt.X if axis == 'X' else pt.Y
        if abs(comp) < 0.5:
            return None
        lr = fi.GetReferences(FamilyInstanceReferenceType.Left)
        rr = fi.GetReferences(FamilyInstanceReferenceType.Right)
        lr = list(lr) if lr is not None else []
        rr = list(rr) if rr is not None else []
        if lr and rr:
            pair = [(c - comp * w / 2.0, lr[0]), (c + comp * w / 2.0, rr[0])]
            pair.sort(key=lambda x: x[0])
            return pair
        if host is None:
            return None
        faces = wall_faces_along(host, axis)
        tol = 120.0 * MMF
        lo_t, hi_t = c - w / 2.0, c + w / 2.0
        best_lo, best_hi = None, None
        for pos, ref in faces:
            if abs(pos - lo_t) <= tol and (best_lo is None or abs(pos - lo_t) < abs(best_lo[0] - lo_t)):
                best_lo = (pos, ref)
            if abs(pos - hi_t) <= tol and (best_hi is None or abs(pos - hi_t) < abs(best_hi[0] - hi_t)):
                best_hi = (pos, ref)
        if best_lo is None or best_hi is None or best_hi[0] - best_lo[0] < 1e-6:
            return None
        return [best_lo, best_hi]
    except Exception:
        return None


# ------------------------------------------------------------------ collecting
def selected_ids(uidoc):
    out = set()
    try:
        for i in uidoc.Selection.GetElementIds():
            out.add(idv(i))
    except Exception:
        pass
    return out


def collect(doc, uidoc, view, S, skipped):
    sel = selected_ids(uidoc) if S['scope'] == 'SELECTED' else set()
    use_sel = (S['scope'] == 'SELECTED') and len(sel) > 0

    def ok(e):
        return (not use_sel) or (idv(e.Id) in sel)

    D = {'walls': [], 'grids': [], 'doors': [], 'windows': [], 'rooms': []}
    for w in FilteredElementCollector(doc, view.Id).OfClass(Wall):
        if not ok(w):
            continue
        try:
            if w.WallType.Kind != WallKind.Basic:
                skipped.append('Wall id %d: curtain or stacked wall - not dimensioned' % idv(w.Id))
                continue
        except Exception:
            pass
        ax = wall_axis(w)
        if ax is None:
            skipped.append('Wall id %d: curved or not parallel to the axes - not dimensioned' % idv(w.Id))
            continue
        kind, c, a0, a1 = ax
        measure = 'X' if kind == 'V' else 'Y'
        faces = side_faces(w, measure)
        if faces is None:
            skipped.append('Wall id %d: side faces not available' % idv(w.Id))
            continue
        D['walls'].append({'w': w, 'id': idv(w.Id), 'run': kind, 'm': measure, 'c': c, 'a0': a0, 'a1': a1,
                           'lo': faces[0], 'hi': faces[1], 't': faces[1][0] - faces[0][0]})
    for g in FilteredElementCollector(doc, view.Id).OfClass(Grid):
        if not ok(g):
            continue
        try:
            c = g.Curve
            if tname(c) != 'Line':
                skipped.append('Grid "%s": curved grid - not dimensioned' % g.Name)
                continue
            p, q = c.GetEndPoint(0), c.GetEndPoint(1)
            dx, dy = q.X - p.X, q.Y - p.Y
            L = math.sqrt(dx * dx + dy * dy)
            if abs(dx) / L < 0.0005:
                D['grids'].append({'g': g, 'm': 'X', 'pos': (p.X + q.X) / 2.0, 'ref': Reference(g), 'name': g.Name,
                                   'a0': min(p.Y, q.Y), 'a1': max(p.Y, q.Y)})
            elif abs(dy) / L < 0.0005:
                D['grids'].append({'g': g, 'm': 'Y', 'pos': (p.Y + q.Y) / 2.0, 'ref': Reference(g), 'name': g.Name,
                                   'a0': min(p.X, q.X), 'a1': max(p.X, q.X)})
            else:
                skipped.append('Grid "%s": not parallel to the axes - not dimensioned' % g.Name)
        except Exception as ex:
            skipped.append('Grid id %d: %s' % (idv(g.Id), str(ex)[:60]))
    for cat, key in ((BuiltInCategory.OST_Doors, 'doors'), (BuiltInCategory.OST_Windows, 'windows')):
        for fi in FilteredElementCollector(doc, view.Id).OfCategory(cat).WhereElementIsNotElementType():
            if not isinstance(fi, FamilyInstance) or not ok(fi):
                continue
            D[key].append(fi)
    if S['rooms']:
        for r in FilteredElementCollector(doc, view.Id).OfCategory(BuiltInCategory.OST_Rooms).WhereElementIsNotElementType():
            try:
                if r.Area > 1e-6 and ok(r):
                    D['rooms'].append(r)
            except Exception:
                pass
    return D


def extents(D):
    """-> (walls extent, extent of walls + grids).  Either may be None."""
    xs, ys = [], []
    for e in D['walls']:
        if e['run'] == 'V':
            xs += [e['lo'][0], e['hi'][0]]
            ys += [e['a0'], e['a1']]
        else:
            ys += [e['lo'][0], e['hi'][0]]
            xs += [e['a0'], e['a1']]
    ew = None
    if xs and ys:
        ew = {'xmin': min(xs), 'xmax': max(xs), 'ymin': min(ys), 'ymax': max(ys)}
    for g in D['grids']:
        if g['m'] == 'X':
            xs.append(g['pos'])
        else:
            ys.append(g['pos'])
    eu = None
    if xs and ys:
        eu = {'xmin': min(xs), 'xmax': max(xs), 'ymin': min(ys), 'ymax': max(ys)}
    return ew, eu


# ------------------------------------------------------------------ jobs (planned dimension strings)
class Job(object):
    def __init__(self, kind, m, refs, line, slot=None, side=None, label=''):
        self.kind = kind          # GRID, GRID_ALL, WALL, THICK, ROOM, BUILDING, DOOR, WINDOW
        self.m = m                # 'X' = measured along X (horizontal dimension), 'Y' = along Y
        self.refs = refs          # [(pos, Reference)] sorted
        self.line = line          # None (slot) or a fixed coordinate (ft) of the dimension line
        self.slot = slot          # OPEN / WALL / GRID / OVERALL
        self.side = side          # S / N / W / E
        self.label = label


def uniq(refs, tol):
    refs = sorted(refs, key=lambda x: x[0])
    out = []
    for p in refs:
        if out and abs(p[0] - out[-1][0]) < tol:
            continue
        out.append(p)
    return out


def want_dir(S, m):
    d = S['direction']
    if d == 'HORIZONTAL':
        return m == 'X'
    if d == 'VERTICAL':
        return m == 'Y'
    return True


def plan_jobs(doc, view, D, S, ext, skipped):
    jobs = []
    tol_edge = 450.0 * MMF
    tolp = 0.5 * MMF
    sd = S['side']
    low = (sd != 'TOP-RIGHT')       # strings on S / W (bottom-left) or N / E
    # ---------- grids
    if S['grid']:
        for m in ('X', 'Y'):
            if not want_dir(S, m):
                continue
            gs = [(g['pos'], g['ref']) for g in D['grids'] if g['m'] == m]
            gs = uniq(gs, tolp)
            if len(gs) < 2:
                if len(gs) == 1:
                    skipped.append('Grids: only one %s grid line - nothing to dimension' % ('vertical' if m == 'X' else 'horizontal'))
                continue
            side = ('S' if low else 'N') if m == 'X' else ('W' if low else 'E')
            jobs.append(Job('GRID', m, gs, None, 'GRID', side, 'grid chain'))
            if S['overall'] and len(gs) > 2:
                jobs.append(Job('GRID_ALL', m, [gs[0], gs[-1]], None, 'GOVERALL', side, 'overall grid'))
    # ---------- walls
    walls = D['walls']
    want_chain = S['wall_wall'] or S['thick'] or (S['overall'] and not (S['grid'] or S['door'] or S['window']))
    if want_chain and walls and ext is not None:
        for m, run in (('X', 'V'), ('Y', 'H')):
            if not want_dir(S, m):
                continue
            side = ('S' if low else 'N') if m == 'X' else ('W' if low else 'E')
            sel = []
            for e in walls:
                if e['run'] != run:
                    continue
                if m == 'X':
                    touch = (e['a0'] <= ext['ymin'] + tol_edge) if low else (e['a1'] >= ext['ymax'] - tol_edge)
                else:
                    touch = (e['a0'] <= ext['xmin'] + tol_edge) if low else (e['a1'] >= ext['xmax'] - tol_edge)
                if touch:
                    sel.append(e)
            # one wall per centre line (the longest)
            sel.sort(key=lambda e: e['c'])
            keep = []
            for e in sel:
                if keep and abs(e['c'] - keep[-1]['c']) < 2.0 * MMF:
                    if (e['a1'] - e['a0']) > (keep[-1]['a1'] - keep[-1]['a0']):
                        keep[-1] = e
                    continue
                keep.append(e)
            if len(keep) < 2:
                if keep and S['thick']:
                    pass
                else:
                    if S['wall_wall']:
                        skipped.append('Walls: fewer than two %s wall lines touch the %s edge - outside string skipped' % (
                            'vertical' if m == 'X' else 'horizontal', 'bottom/left' if low else 'top/right'))
                    continue
            chain = []
            for e in keep:
                chain.append(e['lo'])
                chain.append(e['hi'])
            chain = uniq(chain, tolp)
            if S['wall_wall'] and S['thick'] and len(chain) >= 2:
                jobs.append(Job('WALL', m, chain, None, 'WALL', side, 'wall faces + thickness'))
            elif S['wall_wall']:
                for i in range(len(keep) - 1):
                    a, b = keep[i]['hi'], keep[i + 1]['lo']
                    if b[0] - a[0] >= S['min_len'] * MMF:
                        jobs.append(Job('WALL', m, [a, b], None, 'WALL', side, 'span'))
            elif S['thick']:
                for e in keep:
                    jobs.append(Job('THICK', m, [e['lo'], e['hi']], None, 'WALL', side, 'thickness'))
            if S['overall'] and (S['wall_wall'] or not (S['grid'] or S['thick'] or S['door'] or S['window'])) and len(keep) >= 2:
                jobs.append(Job('BUILDING', m, [keep[0]['lo'], keep[-1]['hi']], None, 'OVERALL', side, 'overall building'))
    # ---------- rooms (internal)
    if S['wall_wall'] and S['rooms'] and D['rooms']:
        bymap = {}
        for e in walls:
            bymap[e['id']] = e
        so = SpatialElementBoundaryOptions()
        try:
            so.SpatialElementBoundaryLocation = SpatialElementBoundaryLocation.Finish
        except Exception:
            pass
        for r in D['rooms']:
            try:
                loops = r.GetBoundarySegments(so)
                loops = list(loops) if loops is not None else []
                if not loops:
                    continue
                segs = []
                for s in loops[0]:
                    c = s.GetCurve()
                    if tname(c) != 'Line':
                        continue
                    p, q = c.GetEndPoint(0), c.GetEndPoint(1)
                    wid = idv(s.ElementId)
                    segs.append((p, q, wid))
                if not segs:
                    continue
                xs = []
                ys = []
                for p, q, wid in segs:
                    xs += [p.X, q.X]
                    ys += [p.Y, q.Y]
                xc, yc = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0
                xc -= 0.22 * (max(xs) - min(xs))          # width line a little below the centre, length line a little left of it:
                yc -= 0.22 * (max(ys) - min(ys))          # the two numbers never sit on top of each other
                for m in ('X', 'Y'):
                    if not want_dir(S, m):
                        continue
                    cands = []
                    for p, q, wid in segs:
                        if wid not in bymap:
                            continue                  # door / window / room separation line segments: not a wall face
                        if m == 'X' and abs(p.X - q.X) < 1e-4 and min(p.Y, q.Y) - 1e-4 <= yc <= max(p.Y, q.Y) + 1e-4:
                            cands.append((p.X, wid))
                        if m == 'Y' and abs(p.Y - q.Y) < 1e-4 and min(p.X, q.X) - 1e-4 <= xc <= max(p.X, q.X) + 1e-4:
                            cands.append((p.Y, wid))
                    if len(cands) < 2:
                        skipped.append('Room %s: no two facing straight walls across its centre line (%s) - room dimension skipped' % (
                            r.get_Parameter(BuiltInParameter.ROOM_NUMBER).AsString(), 'width' if m == 'X' else 'length'))
                        continue
                    cands.sort(key=lambda x: x[0])
                    a, b = cands[0], cands[-1]
                    pair = []
                    for pos, wid in (a, b):
                        e = bymap.get(wid)
                        if e is None or e['m'] != m:
                            pair = []
                            break
                        f = e['lo'] if abs(e['lo'][0] - pos) <= abs(e['hi'][0] - pos) else e['hi']
                        pair.append(f)
                    if len(pair) == 2 and pair[1][0] - pair[0][0] >= S['min_len'] * MMF:
                        jobs.append(Job('ROOM', m, pair, yc if m == 'X' else xc, None, None, 'room'))
                    elif len(pair) == 0:
                        skipped.append('Room %s: bounding walls are not straight / orthogonal in %s' % (
                            r.get_Parameter(BuiltInParameter.ROOM_NUMBER).AsString(), 'X' if m == 'X' else 'Y'))
            except Exception as ex:
                skipped.append('Room id %d: %s' % (idv(r.Id), str(ex)[:60]))
    # ---------- doors and windows
    for key, kind in (('doors', 'DOOR'), ('windows', 'WINDOW')):
        if not S[key[:-1]]:
            continue
        slot_o = 'OPEN' if kind == 'DOOR' else 'WOPEN'
        groups = {}
        for fi in D[key]:
            host = fi.Host
            e = None
            for we in walls:
                if host is not None and we['id'] == idv(host.Id):
                    e = we
                    break
            if e is None:
                skipped.append('%s id %d: host wall missing or not dimensionable' % (kind.title(), idv(fi.Id)))
                continue
            m = 'Y' if e['run'] == 'V' else 'X'     # opening chain runs ALONG the wall
            if not want_dir(S, m):
                continue
            ed = opening_edges(fi, m, e['w'])
            if ed is None:
                skipped.append('%s id %d: opening edges not found (no Left / Right references and no matching opening faces in the wall)' % (kind.title(), idv(fi.Id)))
                continue
            groups.setdefault(e['id'], []).append((e, fi, m, ed))
        for hid, items in groups.items():
            e, fi0, m, ed0 = items[0]
            perp = []
            for we in walls:
                if we['m'] != m:
                    continue
                if we['a0'] - tol_edge <= e['c'] <= we['a1'] + tol_edge:
                    perp.append(we)
            faces = []
            for we in perp:
                faces.append(we['lo'])
                faces.append(we['hi'])
            faces = uniq(faces, tolp)
            items.sort(key=lambda it: it[3][0][0])
            # sub-chains: openings with the same nearest left / right faces
            subs = []
            for (we, fi, mm, ed) in items:
                a, b = ed[0][0], ed[1][0]
                left = None
                right = None
                for f in faces:
                    if f[0] <= a - 1.0 * MMF:
                        left = f
                    if f[0] >= b + 1.0 * MMF and right is None:
                        right = f
                lk = None if left is None else left[0]
                rk = None if right is None else right[0]
                if subs and subs[-1]['lk'] == lk and subs[-1]['rk'] == rk:
                    subs[-1]['ed'].append(ed)
                else:
                    subs.append({'lk': lk, 'rk': rk, 'left': left, 'right': right, 'ed': [ed]})
            # wall end faces when no perpendicular wall bounds the opening
            lend = end_face(e['w'], m, True)
            rend = end_face(e['w'], m, False)
            for sc in subs:
                refs = []
                if sc['left'] is not None:
                    refs.append(sc['left'])
                elif lend is not None and lend[0] <= sc['ed'][0][0][0] - 1.0 * MMF:
                    refs.append(lend)
                for ed in sc['ed']:
                    refs.append(ed[0])
                    refs.append(ed[1])
                if sc['right'] is not None:
                    refs.append(sc['right'])
                elif rend is not None and rend[0] >= sc['ed'][-1][1][0] + 1.0 * MMF:
                    refs.append(rend)
                refs = uniq(refs, tolp)
                if len(refs) < 2:
                    continue
                # where does the string go? outside of an outer wall, else on the + side of the wall
                tt = e['t']
                if e['run'] == 'H':
                    if ext is not None and abs(e['c'] - ext['ymin']) < tol_edge + tt:
                        jobs.append(Job(kind, m, refs, None, slot_o, 'S', 'on wall %d' % hid))
                    elif ext is not None and abs(e['c'] - ext['ymax']) < tol_edge + tt:
                        jobs.append(Job(kind, m, refs, None, slot_o, 'N', 'on wall %d' % hid))
                    else:
                        jobs.append(Job(kind, m, refs, e['c'] + tt / 2.0 + S['offset'] * view.Scale * MMF * (0.6 if kind == 'DOOR' else 0.6 + S['spacing'] / S['offset']), None, None, 'inner wall %d' % hid))
                else:
                    if ext is not None and abs(e['c'] - ext['xmin']) < tol_edge + tt:
                        jobs.append(Job(kind, m, refs, None, slot_o, 'W', 'on wall %d' % hid))
                    elif ext is not None and abs(e['c'] - ext['xmax']) < tol_edge + tt:
                        jobs.append(Job(kind, m, refs, None, slot_o, 'E', 'on wall %d' % hid))
                    else:
                        jobs.append(Job(kind, m, refs, e['c'] + tt / 2.0 + S['offset'] * view.Scale * MMF * (0.6 if kind == 'DOOR' else 0.6 + S['spacing'] / S['offset']), None, None, 'inner wall %d' % hid))
    return jobs


def assign_lines(jobs, ext, extu, S, scale):
    """stack the strings of every side outward: OPEN, WALL, OVERALL (building), GRID, GOVERALL (grid overall), same spacing.
    When the grids reach far beyond the walls on a side, the grid strings stack beyond the grids instead."""
    off = S['offset'] * scale * MMF
    sp = S['spacing'] * scale * MMF
    key_of = {'S': 'ymin', 'W': 'xmin', 'N': 'ymax', 'E': 'xmax'}
    sepa = {}
    for side, k in key_of.items():
        sepa[side] = abs(extu[k] - ext[k]) > 2.0 * (off + sp)
    gset = ('GRID', 'GOVERALL')
    used = {}
    for j in jobs:
        if j.slot is not None:
            stack = 'G' if (j.slot in gset and sepa[j.side]) else 'W'
            used.setdefault((j.side, stack), set()).add(j.slot)
    idx = {}
    for (side, stack), slots in used.items():
        k = 0
        for sl in ORDER:
            if sl in slots:
                idx[(side, stack, sl)] = k
                k += 1
    for j in jobs:
        if j.slot is None:
            continue
        stack = 'G' if (j.slot in gset and sepa[j.side]) else 'W'
        k = idx[(j.side, stack, j.slot)]
        base = extu if stack == 'G' else ext
        d = off + k * sp
        if j.side == 'S':
            j.line = base['ymin'] - d
        elif j.side == 'N':
            j.line = base['ymax'] + d
        elif j.side == 'W':
            j.line = base['xmin'] - d
        else:
            j.line = base['xmax'] + d


# ------------------------------------------------------------------ making dimensions
def existing_d16(doc, view):
    out = []
    for d in FilteredElementCollector(doc, view.Id).OfClass(Dimension):
        try:
            if get_tag(d).startswith(D16_TAG):
                out.append(d)
        except Exception:
            pass
    return out


def delete_d16(doc, view, kinds):
    ids = []
    for d in existing_d16(doc, view):
        c = get_tag(d)
        k = c.split('|')[1] if '|' in c else ''
        if kinds is None or k in kinds:
            ids.append(d.Id)
    if ids:
        doc.Delete(List[ElementId](ids))
    return len(ids)


def text_size_paper(dtype, default_mm):
    """paper text height (ft) of the dimension style"""
    try:
        p = dtype.LookupParameter('Text Size')
        if p is not None and p.AsDouble() > 1e-6:
            return p.AsDouble()
    except Exception:
        pass
    return default_mm * MMF


def tidy_text(d, j, dtype, scale, S):
    """Segments whose number does not fit are lifted OUTWARD (away from the building) one or two text rows, and slid
    along the line when the row is taken - so no two numbers overlap. Returns the number of texts moved."""
    try:
        n = d.NumberOfSegments
    except Exception:
        return 0
    if n < 2:
        return 0
    th = text_size_paper(dtype, S['text_mm']) * scale          # text height in model feet
    segs = []
    for sg in d.Segments:
        try:
            org = sg.Origin
            pos = org.X if j.m == 'X' else org.Y
            txt = sg.ValueString
            if txt is None or txt == '':
                txt = '%d' % int(round(sg.Value * 304.8))
            w = len(txt) * 0.62 * th + 0.5 * th
            segs.append({'sg': sg, 'pos': pos, 'len': sg.Value, 'w': w, 'org': org})
        except Exception:
            pass
    segs.sort(key=lambda x: x['pos'])
    sign = 1.0
    if j.side in ('S', 'W'):
        sign = -1.0
    lift = 1.15 * th
    rows = {0: [], 1: [], 2: []}            # occupied [left, right] per row (row 0 = on the line)
    moved = 0
    for e in segs:
        c = e['pos']
        fits = e['len'] >= e['w']
        if fits:
            rows[0].append((c - e['w'] / 2.0, c + e['w'] / 2.0))
    for e in segs:
        c = e['pos']
        if e['len'] >= e['w']:
            continue
        placed = False
        cands = []
        for r in (1, 2):
            cands.append((r, 0.0))
        for r in (1, 2):
            for k in (1, 2, 3):
                cands.append((r, k * 0.9 * e['w']))
                cands.append((r, -k * 0.9 * e['w']))
        for r, dx in cands:
            a, b = c + dx - e['w'] / 2.0, c + dx + e['w'] / 2.0
            clash = False
            for (l, rr) in rows[r]:
                if a < rr + 0.15 * th and b > l - 0.15 * th:
                    clash = True
                    break
            if clash:
                continue
            rows[r].append((a, b))
            try:
                org = e['org']
                if j.m == 'X':
                    e['sg'].TextPosition = XYZ(c + dx, org.Y + sign * r * lift, org.Z)
                else:
                    e['sg'].TextPosition = XYZ(org.X + sign * r * lift, c + dx, org.Z)
                moved += 1
            except Exception:
                pass
            placed = True
            break
        if not placed:
            pass
    return moved


def tidy_singles(items, dtype, scale, S):
    """one-segment dimensions (rooms, overall strings, thickness ...): if their number would sit on another number, slide it
    along its line inside the span, else lift it one row. items = [(dimension, job)]. Returns the number of texts moved."""
    th = text_size_paper(dtype, S['text_mm']) * scale
    placed = []
    singles = []
    for dm, jj in items:
        try:
            n = dm.NumberOfSegments
        except Exception:
            n = 0
        if n >= 2:
            for sg in dm.Segments:
                try:
                    txt = sg.ValueString or ''
                    p = sg.TextPosition
                    w = len(txt) * 0.62 * th
                    placed.append((p.X, p.Y, w if jj.m == 'X' else th, th if jj.m == 'X' else w))
                except Exception:
                    pass
        else:
            singles.append((dm, jj))
    moved = 0
    for dm, jj in singles:
        try:
            txt = dm.ValueString or ''
            p = dm.TextPosition
            w = len(txt) * 0.62 * th
            a, b = jj.refs[0][0], jj.refs[-1][0]
            L = abs(b - a)
            bw, bh = (w, th) if jj.m == 'X' else (th, w)
            cands = [(0.0, 0.0)]
            for k in (0.18, 0.3, 0.42):
                cands.append((k * L, 0.0))
                cands.append((-k * L, 0.0))
            for row in (1.0, -1.0):
                cands.append((0.0, row * 1.15 * th))
            best = None
            for dx, dy in cands:
                if jj.m == 'X':
                    cx, cy = p.X + dx, p.Y + dy
                    if abs(dx) > 0 and (cx - w / 2.0 < min(a, b) or cx + w / 2.0 > max(a, b)):
                        continue
                else:
                    cx, cy = p.X + dy, p.Y + dx
                    if abs(dx) > 0 and (cy - w / 2.0 < min(a, b) or cy + w / 2.0 > max(a, b)):
                        continue
                clash = False
                for (x, y, ww, hh) in placed:
                    if abs(cx - x) < (bw + ww) / 2.0 + 0.1 * th and abs(cy - y) < (bh + hh) / 2.0 + 0.1 * th:
                        clash = True
                        break
                if not clash:
                    best = (cx, cy, dx, dy)
                    break
            if best is None:
                best = (p.X, p.Y, 0.0, 0.0)
            elif best[2] != 0.0 or best[3] != 0.0:
                dm.TextPosition = XYZ(best[0], best[1], p.Z)
                moved += 1
            placed.append((best[0], best[1], bw, bh))
        except Exception:
            pass
    return moved


def make_dim(doc, view, j, z, dtype, made_keys):
    refs = ReferenceArray()
    for pos, r in j.refs:
        refs.Append(r)
    if j.m == 'X':
        p0, p1 = XYZ(j.refs[0][0], j.line, z), XYZ(j.refs[-1][0], j.line, z)
    else:
        p0, p1 = XYZ(j.line, j.refs[0][0], z), XYZ(j.line, j.refs[-1][0], z)
    key = (j.kind, j.m, round(j.line, 3), tuple([round(p[0], 3) for p in j.refs]))
    if key in made_keys:
        return None
    made_keys.add(key)
    ln = Line.CreateBound(p0, p1)
    if dtype is not None:
        d = doc.Create.NewDimension(view, ln, refs, dtype)
    else:
        d = doc.Create.NewDimension(view, ln, refs)
    if not set_tag(d, '%s|%s|%s' % (D16_TAG, j.kind, j.m)):
        why = _ERR[-1] if _ERR else 'unknown reason'
        doc.Delete(d.Id)                              # never leave a dimension that cannot be replaced / removed later
        raise Exception('not kept, could not be tagged (%s)' % why)
    return d



def myj(d, k):
    return d.get(k, 0) + 1


def d16_run(doc, uidoc, S, preview=False):
    """-> list of report lines"""
    out = []
    s = dict(D16_DEFAULTS)
    s.update(S or {})
    S = s
    view = plan_view(doc, uidoc)
    if view is None:
        return [D16_TITLE + ': open a floor / ceiling / structural plan first (the active view is not a plan).']
    del _ERR[:]
    skipped = []
    scale = float(view.Scale)
    out.append('%s  -  %s  -  view "%s" 1:%d%s' % (D16_TITLE, doc.Title, view.Name, int(scale), '   (PREVIEW - nothing kept)' if preview else ''))
    tg = TransactionGroup(doc, D16_TITLE)
    tg.Start()
    try:
        # delete only
        if S['delete_only']:
            t = _tx(doc, 'D16 delete')
            t.Start()
            n = delete_d16(doc, view, None)
            t.Commit()
            out.append('Deleted %d D16 dimension(s) in this view.' % n)
            if preview:
                tg.RollBack()
            else:
                tg.Assimilate()
            return out
        t = _tx(doc, 'D16 dimension style')
        t.Start()
        dtype, msg = pick_dim_type(doc, S['dim_type'], S['text_mm'])
        t.Commit()
        if dtype is None:
            dtype, msg2 = pick_dim_type(doc, '')
            msg = msg + '; ' + msg2
        out.append('Using ' + msg + '; offset %.1f mm, spacing %.1f mm (paper), side %s, direction %s' % (
            S['offset'], S['spacing'], S['side'], S['direction']))
        D = collect(doc, uidoc, view, S, skipped)
        out.append('Found in the view: %d wall(s), %d grid(s), %d door(s), %d window(s), %d room(s)' % (
            len(D['walls']), len(D['grids']), len(D['doors']), len(D['windows']), len(D['rooms'])))
        ext, extu = extents(D)
        if extu is None:
            out.append('Nothing to dimension: no usable walls / grids in this view.')
            tg.RollBack()
            return out
        if ext is None:
            ext = extu
        jobs = plan_jobs(doc, view, D, S, ext, skipped)
        assign_lines(jobs, ext, extu, S, scale)
        # replace the earlier D16 dimensions of the ticked kinds
        kinds = []
        for key in ('grid', 'wall_wall', 'door', 'window', 'thick'):
            if S[key]:
                kinds += KINDS_OF[key]
        t = _tx(doc, 'D16 replace')
        t.Start()
        nold = delete_d16(doc, view, set(kinds))
        t.Commit()
        z = level_z(view)
        made = {}
        failed = 0
        keys = set()
        new_dims = []
        t = _tx(doc, 'D16 dimensions')
        t.Start()
        for j in jobs:
            try:
                st = None
                st = make_dim(doc, view, j, z, dtype, keys)
                if st is not None:
                    made[j.kind] = myj(made, j.kind)
                    new_dims.append((st, j))
            except Exception as ex:
                failed += 1
                skipped.append('%s (%s, %s): Revit refused the dimension - %s' % (j.kind, j.label, j.m, str(ex).split('\n')[0][:70]))
        st = t.Commit()
        if st != TransactionStatus.Committed:
            out.append('Revit rolled the dimensions back: %s' % (_ERR[-1] if _ERR else 'unknown reason'))
            made = {}
        moved = 0
        if S['tidy_text'] and new_dims and made:
            t = _tx(doc, 'D16 tidy text')
            t.Start()
            try:
                doc.Regenerate()
                for dm, jj in new_dims:
                    moved += tidy_text(dm, jj, dtype, scale, S)
                moved += tidy_singles(new_dims, dtype, scale, S)
                t.Commit()
            except Exception as ex:
                try:
                    t.RollBack()
                except Exception:
                    pass
                skipped.append('Text tidy skipped: %s' % str(ex)[:70])
        total = 0
        for k in ('GRID', 'GRID_ALL', 'WALL', 'THICK', 'ROOM', 'BUILDING', 'DOOR', 'WINDOW'):
            if k in made:
                total += made[k]
        names = {'GRID': 'grid chains', 'GRID_ALL': 'overall grid', 'WALL': 'wall strings / spans', 'THICK': 'wall thickness',
                 'ROOM': 'room widths / lengths (inside)', 'BUILDING': 'overall building', 'DOOR': 'wall-to-door strings',
                 'WINDOW': 'wall-to-window strings'}
        out.append('MADE %d dimension string(s)%s' % (total, '; %d earlier D16 dimension(s) replaced' % nold if nold else ''))
        for k in ('GRID', 'GRID_ALL', 'WALL', 'THICK', 'ROOM', 'BUILDING', 'DOOR', 'WINDOW'):
            if k in made:
                out.append('   %-34s %d' % (names[k], made[k]))
        if not total and not failed:
            out.append('   nothing matched the ticked options (check direction / scope / that the view shows walls, grids, doors).')
        if S['tidy_text']:
            out.append('Text tidy: %d dimension number(s) moved so no two overlap' % moved)
        out.append('Tag: every dimension made here is marked "%s|<kind>" (hidden data in the dimension); "Delete generated dimensions" removes only those.' % D16_TAG)
        if skipped:
            skipped.sort(key=lambda x: x.startswith('Wall id'))     # refusals / door / room reasons before the long wall list
            out.append('NOT DIMENSIONED (%d):' % len(skipped))
            for x in skipped[:25]:
                out.append('   - ' + x)
            if len(skipped) > 25:
                out.append('   ... %d more' % (len(skipped) - 25))
        if preview:
            tg.RollBack()
        else:
            tg.Assimilate()
    except Exception as ex:
        try:
            tg.RollBack()
        except Exception:
            pass
        out.append('FAILED: %s' % str(ex))
        out.append(traceback.format_exc())
    return out
