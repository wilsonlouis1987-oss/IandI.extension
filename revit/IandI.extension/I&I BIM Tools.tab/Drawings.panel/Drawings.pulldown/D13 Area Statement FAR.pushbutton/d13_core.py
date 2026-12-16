# -*- coding: utf-8 -*-
# =====================================================================
#  D13 AREA STATEMENT + FAR   (Revit 2026)   v1
#  Built-up area per floor from the SLABS (a floor counts where a slab / roof covers it - open terraces do not),
#  lift / stair / small shaft holes counted in built-up, big voids (atria, ramp wells) left out.
#  FAR deductions = rooms whose names hold a word of the BDA 2019 exclusion list (editable) + small slab holes
#  without a room (shafts / ducts).  Separate buildings (slab Mark / Comments: 1A, 1B, CUDDLES ..) never added together
#  except in the FAR total of the plot.  Areas in sq ft first, sqm in brackets.
#  Makes: area schemes SD BUILT-UP / SD FAR / SD COVERAGE with area plans per level, boundary lines and areas,
#         an area statement drafting view on a FAR sheet, and an Excel workbook.  Run again = all D13 content replaced.
#  pyRevit (IronPython 2.7) and Dynamo CPython3.
# =====================================================================
import os, re, math, datetime, sys

import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *                           # noqa
clr.AddReference('System')
from System.Collections.Generic import List

D13_TITLE = 'D13 Area Statement'
D13_LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'D13_area_log.txt')
MMF = 1.0 / 304.8
SQM = 0.09290304            # 1 sq ft in sqm (Revit areas are in sq ft)
SCHEMES = ('SD BUILT-UP', 'SD FAR', 'SD COVERAGE')
TAG = 'D13'
BDA_WORDS = ('PARKING, CAR PARK, DRIVEWAY, RAMP, STAIR, STAIRCASE, LIFT, ELEVATOR, MACHINE ROOM, ESCALATOR, SHAFT, DUCT, '
             'SUBSTATION, SUB STATION, TRANSFORMER, PANEL, ELECTRICAL, LT ROOM, HT ROOM, DG, GENERATOR, PUMP, AC PLANT, '
             'CHILLER, HVAC PLANT, SOLID WASTE, GARBAGE, FIRE CONTROL, FCC, SECURITY, CCTV, REFUGE, PUBLIC TOILET, '
             'SOCIETY ROOM, STP, OHT, WATER TANK, WATCHMAN, SWIMMING POOL')
CATEGORY = [   # (words, statement group) - first match wins
    (('PARKING', 'CAR PARK', 'DRIVEWAY', 'RAMP'), 'PARKING + RAMPS'),
    (('STAIR', 'STAIRCASE'), 'STAIRS'),
    (('LIFT', 'ELEVATOR', 'MACHINE ROOM', 'ESCALATOR'), 'LIFTS + ESCALATORS'),
    (('SHAFT', 'DUCT', 'GARBAGE'), 'SHAFTS + DUCTS'),
    (('REFUGE',), 'REFUGE'),
]
D13_DEFAULTS = {
    'plot_area': '',             # '20436.62 sqm' / '219980 sqft' / '5 acre' - a plain number = sqm (blank = no FAR / coverage %)
    'far_allowed': 3.0,          # permissible FAR
    'coverage_allowed': 45.0,    # permissible ground coverage %
    'deduct_words': BDA_WORDS,   # room name words deducted from FAR (whole words)
    'keep_words': 'LOBBY, CORRIDOR, WAITING, PASSAGE',   # a room name with one of these is never deducted
    'hole_fill_sqm': 100.0,      # slab openings up to this size without a room = stair / lift / duct openings:
                                 # built-up yes, DEDUCTED from FAR; bigger empty openings = atria / voids (neither)
    'coverage_level': '',        # '' = ground level (name GROUND / GF / G.F. / LEVEL 0, else the level nearest 0.00)
    'area_plans': True,
    'sheet': True,
    'excel': True,
    'sheet_number': 'FAR-01',
    'sheet_name': 'AREA STATEMENT + FAR',
}


# ----------------------------------------------------------------- small helpers
def log13(msg):
    try:
        d = os.path.dirname(D13_LOG)
        if not os.path.isdir(d):
            os.makedirs(d)
        with open(D13_LOG, 'a') as f:
            f.write(str(msg) + '\n')
    except Exception:
        pass


def idv(eid):
    try:
        return eid.Value
    except Exception:
        return eid.IntegerValue


def cat_val(bic):
    try:
        return int(bic)
    except Exception:
        return idv(ElementId(bic))


def tname(o):
    try:
        return o.GetType().Name
    except Exception:
        return type(o).__name__


def ename(e):
    try:
        p = e.get_Parameter(BuiltInParameter.ROOM_NAME)
        if p is not None and p.AsString():
            return p.AsString()
    except Exception:
        pass
    try:
        return Element.Name.GetValue(e)
    except Exception:
        try:
            return e.Name
        except Exception:
            return ''


def pstr(e, bip):
    try:
        p = e.get_Parameter(bip)
        if p is not None:
            return p.AsString() or ''
    except Exception:
        pass
    return ''


def pset(e, bip, val):
    try:
        p = e.get_Parameter(bip)
        if p is not None and not p.IsReadOnly:
            p.Set(val)
            return True
    except Exception:
        pass
    return False


def sqft_sqm(a_sqft):
    a_sqft = float(a_sqft)
    return '{0:,.0f} sq ft ({1:,.2f} sqm)'.format(a_sqft, a_sqft * SQM)


def d13_settings(s):
    r = dict(D13_DEFAULTS)
    if s:
        r.update(s)
    return r


def parse_area(txt):
    """'20436.62 sqm' / '2,19,980 sq ft' / '5 acre' / '2 ha' / plain number (sqm) -> sq ft, or None."""
    t = str(txt or '').strip().lower().replace(',', '')
    if not t:
        return None
    m = re.match(r'^([0-9.]+)\s*(.*)$', t)
    if not m:
        return None
    v = float(m.group(1))
    u = m.group(2).replace(' ', '').replace('.', '')
    if u in ('', 'sqm', 'm2', 'sqmt', 'sqmtr', 'squaremetre', 'squaremeter'):
        return v / SQM
    if u in ('sqft', 'ft2', 'sft', 'squarefeet', 'squarefoot'):
        return v
    if u in ('acre', 'acres', 'ac'):
        return v * 43560.0
    if u in ('ha', 'hectare', 'hectares'):
        return v * 10000.0 / SQM
    return v / SQM


def words(txt):
    return [w.strip().upper() for w in re.split(r'[,;\n]+', str(txt or '')) if w.strip()]


def deduct_word(name, s):
    """the deduction word found in a room name (whole word), or None."""
    n = ' ' + re.sub(r'[^A-Z0-9]+', ' ', (name or '').upper()) + ' '
    for w in words(s['keep_words']):
        if ' ' + w + ' ' in n:
            return None
    for w in words(s['deduct_words']):
        if ' ' + w + ' ' in n or ' ' + w + 'S ' in n:
            return w
    return None


def category_of(word):
    for ws, cat in CATEGORY:
        if word in ws:
            return cat
    return 'SERVICES + OTHER EXEMPT'


# ----------------------------------------------------------------- 2D geometry on z = 0
def flat_loop(cl, z=0.0):
    """CurveLoop moved to height z."""
    res = CurveLoop()
    for c in cl:
        dz = z - c.GetEndPoint(0).Z
        res.Append(c.CreateTransformed(Transform.CreateTranslation(XYZ(0, 0, dz))))
    return res


def loop_pts(cl):
    pts = []
    for c in cl:
        tp = list(c.Tessellate())
        pts.extend(tp[:-1] if len(tp) > 1 else tp)
    return pts


def loop_area(cl):
    pts = loop_pts(cl)
    a = 0.0
    for i in range(len(pts)):
        p, q = pts[i], pts[(i + 1) % len(pts)]
        a += p.X * q.Y - q.X * p.Y
    return abs(a) / 2.0


def pt_in_loop(cl, x, y):
    pts = loop_pts(cl)
    inside = False
    n = len(pts)
    j = n - 1
    for i in range(n):
        xi, yi, xj, yj = pts[i].X, pts[i].Y, pts[j].X, pts[j].Y
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def solid_of(loops):
    """prism 1 ft high on z = 0 from [outer, holes..] (orientation fixed)."""
    ll = List[CurveLoop]()
    for i, cl in enumerate(loops):
        f = flat_loop(cl, 0.0)
        ccw = f.IsCounterclockwise(XYZ.BasisZ)
        if (i == 0 and not ccw) or (i > 0 and ccw):
            f.Flip()
        ll.Add(f)
    return GeometryCreationUtilities.CreateExtrusionGeometry(ll, XYZ.BasisZ, 1.0)


def boolean(a, b, op):
    if a is None:
        return b if op == BooleanOperationsType.Union else None
    if b is None:
        return a if op != BooleanOperationsType.Intersect else None
    try:
        return BooleanOperationsUtils.ExecuteBooleanOperation(a, b, op)
    except Exception as ex:
        log13('boolean {0}: {1}'.format(op, ex))
        return None


def bottom_faces(sol):
    """[(area sq ft, [CurveLoop..])] for each bottom face of a prism (one per separate piece)."""
    res = []
    if sol is None:
        return res
    for f in sol.Faces:
        try:
            if tname(f) == 'PlanarFace' and f.FaceNormal.Z < -0.99:
                res.append((f.Area, list(f.GetEdgesAsCurveLoops()), f))
        except Exception:
            pass
    return res


def footprint_of(e):
    """outline of any element seen from above (ExtrusionAnalyzer on its solids) -> prism on z = 0, or None."""
    res = None
    try:
        opt = Options()
        geo = e.get_Geometry(opt)
    except Exception:
        return None
    sols = []
    for g in geo:
        if tname(g) == 'Solid' and g.Volume > 1e-6:
            sols.append(g)
        elif tname(g) == 'GeometryInstance':
            for gg in g.GetInstanceGeometry():
                if tname(gg) == 'Solid' and gg.Volume > 1e-6:
                    sols.append(gg)
    for sol in sols:
        try:
            ea = ExtrusionAnalyzer.Create(sol, Plane.CreateByNormalAndOrigin(XYZ.BasisZ, XYZ.Zero), XYZ.BasisZ)
            base = ea.GetExtrusionBase()
            loops = list(base.GetEdgesAsCurveLoops())
            loops.sort(key=lambda c: -loop_area(c))
            res = boolean(res, solid_of(loops[:1]), BooleanOperationsType.Union)
        except Exception as ex:
            log13('footprint {0}: {1}'.format(idv(e.Id), ex))
    return res


# ----------------------------------------------------------------- model reading
def floors_on(doc, levels):
    """{level id: [floor..]} for every floor slab (not foundations).  A slab belongs to the level at or just below its
    top face - a roof slab hosted on Level 1 with a +3 m offset counts on the level above, not on Level 1."""
    res = {}
    for f in FilteredElementCollector(doc).OfClass(Floor).WhereElementIsNotElementType():
        try:
            if f.Category is None or idv(f.Category.Id) != cat_val(BuiltInCategory.OST_Floors):
                continue
            top = f.get_BoundingBox(None).Max.Z
        except Exception:
            continue
        below = [l for l in levels if l.Elevation <= top + 0.3]
        lv = max(below, key=lambda l: l.Elevation) if below else (min(levels, key=lambda l: l.Elevation) if levels else None)
        if lv is not None:
            res.setdefault(idv(lv.Id), []).append(f)
    return res


def block_of(f):
    """building name: the slab's Mark, else its Comments (tool tags like 'B16 SLAB|L1' are ignored), else BUILDING."""
    v = pstr(f, BuiltInParameter.ALL_MODEL_MARK).strip()
    if v:
        return v.upper()
    v = pstr(f, BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).strip()
    if v and '|' not in v and not v.upper().startswith(TAG) and len(v) <= 20:
        return v.upper()
    return 'BUILDING'


def slab_loops(doc, f):
    """[(outer CurveLoop, [hole CurveLoop..])] of the slab's top face(s)."""
    res = []
    try:
        refs = list(HostObjectUtils.GetTopFaces(f))
    except Exception:
        refs = []
    for r in refs:
        try:
            face = f.GetGeometryObjectFromReference(r)
            loops = list(face.GetEdgesAsCurveLoops())
        except Exception:
            continue
        if not loops:
            continue
        loops.sort(key=lambda c: -loop_area(c))
        res.append((loops[0], loops[1:]))
    return res


def rooms_on(doc):
    res = {}
    for r in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Rooms).WhereElementIsNotElementType():
        try:
            if r.Area > 1e-6 and r.Location is not None:
                res.setdefault(idv(r.LevelId), []).append(r)
        except Exception:
            continue
    return res


def room_loops(r):
    res = []
    try:
        for loop in r.GetBoundarySegments(SpatialElementBoundaryOptions()):
            cl = CurveLoop()
            for sg in loop:
                cl.Append(sg.GetCurve())
            res.append(cl)
    except Exception as ex:
        log13('room loops {0}: {1}'.format(idv(r.Id), ex))
    res.sort(key=lambda c: -loop_area(c))
    return res


def ground_level(doc, levels, s):
    want = str(s.get('coverage_level') or '').strip().upper()
    if want:
        for l in levels:
            if l.Name.upper() == want:
                return l
    for l in levels:
        n = re.sub(r'[^A-Z0-9 ]', ' ', l.Name.upper())
        if re.search(r'\b(GROUND|GF|LEVEL 0|L0|G F|00)\b', n):
            return l
    return min(levels, key=lambda l: abs(l.Elevation)) if levels else None


# ----------------------------------------------------------------- the area numbers
def compute(doc, s, out):
    """-> data dict: levels, per (level, block) built-up loops / areas, deductions, coverage."""
    levels = sorted(FilteredElementCollector(doc).OfClass(Level).ToElements(), key=lambda l: l.Elevation)
    fl = floors_on(doc, levels)
    rooms = rooms_on(doc)
    shafts = [e for e in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_ShaftOpening).WhereElementIsNotElementType()]
    use = [l for l in levels if fl.get(idv(l.Id))]
    if not use:
        out.append('FAILED no floor slabs in the model - D13 measures the built-up area from the slabs')
        return None
    # what covers each level: slabs of higher levels + roofs (all buildings)
    cov_items = []      # (height, block or None = any building, element)
    for l in use:
        for f in fl[idv(l.Id)]:
            try:
                ez = f.get_BoundingBox(None).Min.Z
            except Exception:
                ez = l.Elevation
            cov_items.append((max(ez, l.Elevation - 1.0), block_of(f), f))
    for rf in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Roofs).WhereElementIsNotElementType():
        try:
            bb = rf.get_BoundingBox(None)
            cov_items.append((bb.Min.Z, None, rf))
        except Exception:
            pass
    foot_cache = {}

    def foot(e):
        k = idv(e.Id)
        if k not in foot_cache:
            if tname(e) == 'Floor':
                sol = None
                for outer, _holes in slab_loops(doc, e):
                    sol = boolean(sol, solid_of([outer]), BooleanOperationsType.Union)
                foot_cache[k] = sol
            else:
                foot_cache[k] = footprint_of(e)
        return foot_cache[k]

    data = {'levels': [], 'rows': [], 'cover': [], 'checks': []}
    ground = ground_level(doc, use, s)
    fill = float(s.get('hole_fill_sqm') or 0) / SQM
    for l in use:
        z = l.Elevation
        lrooms = rooms.get(idv(l.Id), [])
        blocks = {}
        for f in fl[idv(l.Id)]:
            blocks.setdefault(block_of(f), []).append(f)
        for blk in sorted(blocks):
            cover = None
            for ez, eb, e in cov_items:
                if ez > z + 1.5 and (eb is None or eb == blk):   # this building's slabs / any roof, 450 mm+ above
                    cover = boolean(cover, foot(e), BooleanOperationsType.Union)
            region = None
            holes_core, holes_void, holes_duct = [], [], []
            for f in blocks[blk]:
                for outer, holes in slab_loops(doc, f):
                    keep = []
                    for h in holes:
                        ha = loop_area(h)
                        room_in = None
                        for r in lrooms:
                            p = r.Location.Point
                            if pt_in_loop(h, p.X, p.Y):
                                room_in = r
                                break
                        shaft_in = any(pt_in_loop(h, (sb.Min.X + sb.Max.X) / 2.0, (sb.Min.Y + sb.Max.Y) / 2.0)
                                       for sb in [x.get_BoundingBox(None) for x in shafts] if sb is not None)
                        if room_in is not None and deduct_word(ename(room_in), s):
                            holes_core.append(h)                 # lift / stair well: built-up yes (room deducts it)
                        elif room_in is None and (ha <= fill or shaft_in):
                            holes_duct.append(h)                 # opening / shaft: built-up yes, deducted from FAR
                        elif room_in is not None:
                            holes_core.append(h)                 # some other room in the hole: counted
                        else:
                            holes_void.append(h)                 # atrium / ramp well / void: neither
                            keep.append(h)
                    try:
                        region = boolean(region, solid_of([outer] + keep), BooleanOperationsType.Union)
                    except Exception as ex:
                        log13('slab {0}: {1}'.format(idv(f.Id), ex))
            if region is None:
                continue
            if cover is not None:
                built = boolean(region, cover, BooleanOperationsType.Intersect)
                if built is None:
                    built = region
                    data['checks'].append('CHECK {0} {1}: covered-area test failed - whole slab counted'.format(l.Name, blk))
            else:
                # nothing above: open terrace -> only the enclosed rooms on it (stair / lift headrooms) count
                rsol = None
                for r in lrooms:
                    rl = room_loops(r)
                    if rl:
                        try:
                            rsol = boolean(rsol, solid_of(rl[:1]), BooleanOperationsType.Union)
                        except Exception:
                            pass
                built = boolean(region, rsol, BooleanOperationsType.Intersect) if rsol is not None else None
                if lrooms:
                    data['checks'].append('CHECK {0} {1}: no slab / roof above - counted as terrace: only its rooms are built-up '
                                          '(if this is a real top floor, model its roof slab)'.format(l.Name, blk))
            pieces = bottom_faces(built)
            if not pieces:
                continue
            area = sum(p[0] for p in pieces)
            # deductions on this level / block: rooms by name + duct holes
            ded = []
            seen = []
            for r in lrooms:
                w = deduct_word(ename(r), s)
                p = r.Location.Point
                inside = any(face.IsInside(face.Project(XYZ(p.X, p.Y, 0)).UVPoint) for _a, _l, face in pieces
                             if face.Project(XYZ(p.X, p.Y, 0)) is not None)
                seen.append('{0}{1}'.format(ename(r) or '(no name)', ' = DEDUCT ' + w if (w and inside) else
                                            (' (outside the slab)' if not inside else '')))
                if not w or not inside:
                    continue
                ded.append({'kind': 'room', 'room': r, 'word': w, 'cat': category_of(w), 'area': r.Area,
                            'name': '{0} {1}'.format(pstr(r, BuiltInParameter.ROOM_NUMBER), ename(r)).strip(),
                            'loops': room_loops(r), 'pt': p})
            for h in holes_duct:
                pts = loop_pts(h)
                cx = sum(q.X for q in pts) / len(pts)
                cy = sum(q.Y for q in pts) / len(pts)
                # a stair / lift / shaft room in this opening on another floor names it (STAIR WELL, LIFT WELL ..)
                word, cat, nm = 'OPENING', 'SLAB OPENINGS', 'SLAB OPENING'
                for rl in rooms.values():
                    for r in rl:
                        w = deduct_word(ename(r), s)
                        if w and category_of(w) in ('STAIRS', 'LIFTS + ESCALATORS', 'SHAFTS + DUCTS') and                                 pt_in_loop(h, r.Location.Point.X, r.Location.Point.Y):
                            word, cat, nm = w, category_of(w), ename(r) + ' WELL'
                            break
                    if word != 'OPENING':
                        break
                ded.append({'kind': 'hole', 'room': None, 'word': word, 'cat': cat, 'area': loop_area(h),
                            'name': nm, 'loops': [h], 'pt': XYZ(cx, cy, 0)})
            data['checks'].append('ROOMS {0} {1}: {2}'.format(l.Name, blk, ', '.join(seen) if seen else
                                  'no rooms on this level - nothing to deduct (place rooms named STAIR, LIFT, PARKING ..)'))
            data['rows'].append({'level': l, 'block': blk, 'built': area, 'pieces': pieces,
                                 'ded': ded, 'ded_area': sum(d['area'] for d in ded),
                                 'voids': len(holes_void), 'cores': len(holes_core), 'ducts': len(holes_duct)})
        if ground is not None and idv(l.Id) == idv(ground.Id):
            for blk in sorted(blocks):
                cov = None
                for f in blocks[blk]:
                    for outer, _holes in slab_loops(doc, f):
                        cov = boolean(cov, solid_of([outer]), BooleanOperationsType.Union)
                pcs = bottom_faces(cov)
                if pcs:
                    data['cover'].append({'level': l, 'block': blk, 'area': sum(p[0] for p in pcs), 'pieces': pcs})
    data['ground'] = ground
    return data


# ----------------------------------------------------------------- Revit: schemes, area plans, boundary lines, areas
def _preprocess(self, fa):
    for f in list(fa.GetFailureMessages()):
        if f.GetSeverity() == FailureSeverity.Warning:
            fa.DeleteWarning(f)
    return FailureProcessingResult.Continue


def quiet_warnings(t):
    """let the transaction swallow warnings (overlapping area lines etc.)."""
    try:
        import uuid
        Q = type('Q', (IFailuresPreprocessor,), {
            '__namespace__': 'SDTools.D13.r' + uuid.uuid4().hex[:8],     # new name each run (Dynamo keeps old types)
            'PreprocessFailures': _preprocess})
        o = t.GetFailureHandlingOptions()
        o.SetFailuresPreprocessor(Q())
        t.SetFailureHandlingOptions(o)
    except Exception as ex:
        log13('quiet warnings: {0}'.format(ex))


def get_scheme(doc, name, out):
    for sc in FilteredElementCollector(doc).OfClass(AreaScheme):
        if sc.Name.upper() == name:
            return sc
    sc = None
    try:
        sc = AreaScheme.Create(doc)                              # Revit 2025+
    except Exception:
        src = list(FilteredElementCollector(doc).OfClass(AreaScheme))
        if src:
            ids = ElementTransformUtils.CopyElement(doc, src[0].Id, XYZ.Zero)
            sc = doc.GetElement(list(ids)[0])
    if sc is None:
        out.append('FAILED could not make the area scheme ' + name)
        return None
    try:
        sc.Name = name
    except Exception:
        pset(sc, BuiltInParameter.AREA_SCHEME_NAME, name)
    return sc


def area_plan(doc, scheme, level):
    name = '{0} - {1}'.format(scheme.Name, level.Name)
    for v in FilteredElementCollector(doc).OfClass(ViewPlan):
        try:
            if not v.IsTemplate and v.ViewType == ViewType.AreaPlan and idv(v.AreaScheme.Id) == idv(scheme.Id) \
                    and idv(v.GenLevel.Id) == idv(level.Id):
                return v
        except Exception:
            continue
    v = ViewPlan.CreateAreaPlan(doc, scheme.Id, level.Id)
    try:
        v.Name = name
    except Exception:
        pass
    return v


def clear_plan(doc, v):
    """delete the areas and area boundary lines of a D13 area plan."""
    ids = []
    for e in FilteredElementCollector(doc, v.Id).OfCategory(BuiltInCategory.OST_Areas).WhereElementIsNotElementType():
        ids.append(e.Id)
    for e in FilteredElementCollector(doc, v.Id).OfCategory(BuiltInCategory.OST_AreaSchemeLines).WhereElementIsNotElementType():
        ids.append(e.Id)
    for e in FilteredElementCollector(doc, v.Id).OfCategory(BuiltInCategory.OST_AreaTags).WhereElementIsNotElementType():
        ids.append(e.Id)
    if ids:
        doc.Delete(List[ElementId](ids))
    return len(ids)


def _seg_key(c):
    a, b = c.GetEndPoint(0), c.GetEndPoint(1)
    return (round(a.X, 3), round(a.Y, 3), round(b.X, 3), round(b.Y, 3))


def draw_loops(doc, v, sp, loops, z, done):
    """area boundary lines for the loops at height z; straight pieces already drawn (collinear overlap) are trimmed."""
    n = 0
    for cl in loops:
        for c in flat_loop(cl, z):
            pieces = [c]
            if tname(c) == 'Line':
                pieces = trim_line(c, done)
            for pc in pieces:
                if pc.Length < 5 * MMF:
                    continue
                try:
                    doc.Create.NewAreaBoundaryLine(sp, pc, v)
                    n += 1
                    if tname(pc) == 'Line':
                        done.append(pc)
                except Exception as ex:
                    log13('area line: {0}'.format(ex))
    return n


def trim_line(c, done):
    """parts of line c not already covered by a collinear drawn line."""
    a, b = c.GetEndPoint(0), c.GetEndPoint(1)
    d = b.Subtract(a)
    L = d.GetLength()
    if L < 1e-9:
        return []
    u = d.Divide(L)
    cut = []
    for e in done:
        p, q = e.GetEndPoint(0), e.GetEndPoint(1)
        dv = q.Subtract(p)
        if dv.GetLength() < 1e-9 or abs(abs(dv.Normalize().DotProduct(u)) - 1.0) > 1e-6:
            continue
        w = p.Subtract(a)
        if w.Subtract(u.Multiply(w.DotProduct(u))).GetLength() > 2 * MMF:   # not on the same line
            continue
        t0, t1 = sorted((p.Subtract(a).DotProduct(u), q.Subtract(a).DotProduct(u)))
        t0, t1 = max(t0, 0.0), min(t1, L)
        if t1 - t0 > 1 * MMF:
            cut.append((t0, t1))
    if not cut:
        return [c]
    cut.sort()
    res, t = [], 0.0
    for t0, t1 in cut:
        if t0 - t > 5 * MMF:
            res.append(Line.CreateBound(a.Add(u.Multiply(t)), a.Add(u.Multiply(t0))))
        t = max(t, t1)
    if L - t > 5 * MMF:
        res.append(Line.CreateBound(a.Add(u.Multiply(t)), b))
    return res


def inner_point(face, avoid=()):
    """a point inside the face (z = 0), away from the avoid loops."""
    bb = face.GetBoundingBox()
    for n in (6, 12, 24):
        best = None
        cu, cv = (bb.Min.U + bb.Max.U) / 2.0, (bb.Min.V + bb.Max.V) / 2.0
        for i in range(n + 1):
            for j in range(n + 1):
                uv = UV(bb.Min.U + (bb.Max.U - bb.Min.U) * (0.02 + 0.96 * i / float(n)),
                        bb.Min.V + (bb.Max.V - bb.Min.V) * (0.02 + 0.96 * j / float(n)))
                if not face.IsInside(uv):
                    continue
                p = face.Evaluate(uv)
                if any(pt_in_loop(cl, p.X, p.Y) for cl in avoid):
                    continue
                d = (uv.U - cu) ** 2 + (uv.V - cv) ** 2
                if best is None or d < best[0]:
                    best = (d, p)
        if best is not None:
            return best[1]
    return None


def new_area(doc, v, p, name, number, comment):
    try:
        a = doc.Create.NewArea(v, UV(p.X, p.Y))
    except Exception as ex:
        log13('area {0}: {1}'.format(name, ex))
        return None
    pset(a, BuiltInParameter.ROOM_NAME, name)
    pset(a, BuiltInParameter.ROOM_NUMBER, number)
    pset(a, BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS, comment)
    return a


def build_area_plans(doc, data, s, out):
    """area plans per scheme and level, boundary lines, areas; reads the Revit areas back into data."""
    sch = dict((n, get_scheme(doc, n, out)) for n in SCHEMES)
    if not all(sch.values()):
        return False
    doc.Regenerate()
    made = {'plans': 0, 'lines': 0, 'areas': 0, 'cleared': 0}
    by_level = {}
    for row in data['rows']:
        by_level.setdefault(idv(row['level'].Id), []).append(row)
    plans = {}
    for lid, rows in by_level.items():
        lvl = rows[0]['level']
        for n in ('SD BUILT-UP', 'SD FAR'):
            v = area_plan(doc, sch[n], lvl)
            plans[(n, lid)] = v
            made['cleared'] += clear_plan(doc, v)
    for c in data['cover']:
        v = area_plan(doc, sch['SD COVERAGE'], c['level'])
        plans[('SD COVERAGE', idv(c['level'].Id))] = v
        made['cleared'] += clear_plan(doc, v)
    doc.Regenerate()
    made['plans'] = len(plans)
    sps = {}

    def sp_for(lvl):
        k = idv(lvl.Id)
        if k not in sps:
            sps[k] = SketchPlane.Create(doc, Plane.CreateByNormalAndOrigin(XYZ.BasisZ, XYZ(0, 0, lvl.Elevation)))
        return sps[k]

    pending = []   # (view, point, name, number, comment, setter)
    done_lines = {}
    for row in data['rows']:
        lvl, blk, lid = row['level'], row['block'], idv(row['level'].Id)
        z = lvl.Elevation
        sp = sp_for(lvl)
        for n in ('SD BUILT-UP', 'SD FAR'):
            v = plans[(n, lid)]
            dl = done_lines.setdefault((n, lid), [])
            for _a, loops, _f in row['pieces']:
                made['lines'] += draw_loops(doc, v, sp, loops, z, dl)
        vf = plans[('SD FAR', lid)]
        dl = done_lines[('SD FAR', lid)]
        for d in row['ded']:
            made['lines'] += draw_loops(doc, vf, sp, d['loops'][:1], z, dl)
        avoid = [d['loops'][0] for d in row['ded'] if d['loops']]
        for i, (_a, loops, face) in enumerate(row['pieces']):
            p = inner_point(face)
            if p is not None:
                pending.append((plans[('SD BUILT-UP', lid)], p, '{0} BUILT-UP'.format(blk), '{0}-{1}'.format(blk, i + 1),
                                '{0}|BUILT|{1}'.format(TAG, blk), row, 'built_rev'))
            p = inner_point(face, avoid)
            if p is not None:
                pending.append((vf, p, '{0} FAR'.format(blk), '{0}-F{1}'.format(blk, i + 1),
                                '{0}|FAR|{1}'.format(TAG, blk), row, 'far_rev'))
        for j, d in enumerate(row['ded']):
            short = (ename(d['room']) + ' ' + pstr(d['room'], BuiltInParameter.ROOM_NUMBER)).strip() if d['room'] is not None else d['name']
            pending.append((vf, d['pt'], 'DEDUCT - {0}'.format(short)[:60], '{0}-D{1}'.format(blk, j + 1),
                            '{0}|DED|{1}|{2}'.format(TAG, blk, d['cat']), d, 'rev'))
    for c in data['cover']:
        lvl = c['level']
        v = plans[('SD COVERAGE', idv(lvl.Id))]
        dl = done_lines.setdefault(('SD COVERAGE', idv(lvl.Id)), [])
        for i, (_a, loops, face) in enumerate(c['pieces']):
            made['lines'] += draw_loops(doc, v, sp_for(lvl), loops, lvl.Elevation, dl)
            p = inner_point(face)
            if p is not None:
                pending.append((v, p, '{0} GROUND COVERAGE'.format(c['block']), '{0}-C{1}'.format(c['block'], i + 1),
                                '{0}|COV|{1}'.format(TAG, c['block']), c, 'rev'))
    doc.Regenerate()
    tag_ok = any(True for _t in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_AreaTags).WhereElementIsElementType())
    made['tags'] = 0
    for v, p, name, num, com, holder, key in pending:
        a = new_area(doc, v, p, name, num, com)
        if a is None:
            continue
        made['areas'] += 1
        holder.setdefault('_areas_' + key, []).append(a)
        if tag_ok:
            try:                                             # area tag = name + area shown on the plan
                doc.Create.NewAreaTag(v, a, UV(p.X, p.Y))
                made['tags'] += 1
            except Exception as ex:
                log13('area tag {0}: {1}'.format(name, ex))
    if not tag_ok:
        data['checks'].append('CHECK no area tag family in the project - areas are made but not labelled (Insert > Load Family > Annotations > Area Tag)')
    doc.Regenerate()
    # read Revit's own areas back (the statement uses them; computed values only when Revit could not close an area)
    bad = 0
    for row in data['rows']:
        for key, comp in (('built_rev', row['built']), ('far_rev', None)):
            al = row.get('_areas_' + key, [])
            val = sum(a.Area for a in al)
            row[key] = val if val > 1e-6 else None
        for d in row['ded']:
            al = d.get('_areas_rev', [])
            val = sum(a.Area for a in al)
            # the statement keeps the ROOM's own area (Revit room calculation); the area plan only draws it
            if al and (val <= 1e-6 or abs(val - d['area']) > max(2.0, 0.02 * d['area'])):
                bad += 1
                data['checks'].append('CHECK SD FAR plan {0}: "{1}" drawn as {2:,.0f} sq ft, room is {3:,.0f} sq ft - its area lines '
                                      'merge with a neighbour; the statement uses the room area'.format(
                                          row['level'].Name, d['name'], val, d['area']))
        row['ded_area'] = sum(d['area'] for d in row['ded'])
        if row['built_rev'] is not None and abs(row['built_rev'] - row['built']) > 1.0:
            data['checks'].append('CHECK {0} {1}: Revit area {2:,.0f} sq ft vs slab {3:,.0f} sq ft - see the SD BUILT-UP plan'.format(
                row['level'].Name, row['block'], row['built_rev'], row['built']))
        if row['built_rev'] is not None:
            row['built'] = row['built_rev']
    for c in data['cover']:
        val = sum(a.Area for a in c.get('_areas_rev', []))
        if val > 1e-6:
            c['area'] = val

    out.append('Area plans: {0} (schemes {1}), {2} boundary lines, {3} areas, {5} area tags{4}'.format(
        made['plans'], ' / '.join(SCHEMES), made['lines'], made['areas'],
        ', old D13 content replaced: {0}'.format(made['cleared']) if made['cleared'] else '', made['tags']))
    return True


# ----------------------------------------------------------------- statement: numbers, drafting view, sheet, Excel
def statement(data, s):
    plot = parse_area(s.get('plot_area'))
    blocks = sorted(set(r['block'] for r in data['rows']))
    tab = []
    tot = {'built': 0.0, 'ded': 0.0, 'far': 0.0}
    for blk in blocks:
        rows = [r for r in data['rows'] if r['block'] == blk]
        rows.sort(key=lambda r: r['level'].Elevation)
        bt = {'built': 0.0, 'ded': 0.0, 'far': 0.0}
        lines = []
        for r in rows:
            far = float(r['built']) - float(r['ded_area'])
            lines.append((r['level'].Name, float(r['built']), float(r['ded_area']), far))
            bt['built'] += float(r['built'])
            bt['ded'] += float(r['ded_area'])
            bt['far'] += far
        cats = {}
        for r in rows:
            for d in r['ded']:
                cats[d['cat']] = cats.get(d['cat'], 0.0) + float(d['area'])
        tab.append({'block': blk, 'lines': lines, 'tot': bt, 'cats': cats})
        for k in tot:
            tot[k] += bt[k]
    cov = sum(c['area'] for c in data['cover'])
    summ = {'plot': plot, 'far_allowed': float(s['far_allowed'] or 0), 'cov_allowed': float(s['coverage_allowed'] or 0),
            'built': tot['built'], 'ded': tot['ded'], 'far_area': tot['far'], 'coverage': cov,
            'far': (tot['far'] / plot) if plot else None, 'cov_pct': (cov * 100.0 / plot) if plot else None,
            'ground': data['ground'].Name if data.get('ground') is not None else '-'}
    return tab, summ


def summary_lines(tab, summ):
    L = []
    for t in tab:
        L.append('{0}: built-up {1}, deductions {2}, FAR area {3}'.format(
            t['block'], sqft_sqm(t['tot']['built']), sqft_sqm(t['tot']['ded']), sqft_sqm(t['tot']['far'])))
    if summ['plot']:
        L.append('PLOT {0} | FAR {1:.3f} (allowed {2:.2f} = {3}) | FAR area {4} | construction built-up {5}'.format(
            sqft_sqm(summ['plot']), summ['far'], summ['far_allowed'], sqft_sqm(summ['plot'] * summ['far_allowed']),
            sqft_sqm(summ['far_area']), sqft_sqm(summ['built'])))
        L.append('GROUND COVERAGE ({0}) {1} = {2:.1f} % (allowed {3:.0f} %){4}'.format(
            summ['ground'], sqft_sqm(summ['coverage']), summ['cov_pct'], summ['cov_allowed'],
            '' if summ['cov_pct'] <= summ['cov_allowed'] + 1e-6 else '  - OVER'))
        if summ['far'] > summ['far_allowed'] + 1e-6:
            L.append('CHECK FAR {0:.3f} is over the allowed {1:.2f} by {2}'.format(
                summ['far'], summ['far_allowed'], sqft_sqm(summ['far_area'] - summ['plot'] * summ['far_allowed'])))
    if not any(t['cats'] for t in tab):
        L.append('CHECK no deductions: no room is named STAIR, LIFT, PARKING, RAMP, SHAFT, DUCT, DG, PUMP .. - see the ROOMS lines')
    if not summ['plot']:
        L.append('FAR area {0} | construction built-up {1} | coverage {2}  (no plot area given - FAR and coverage % not worked out)'.format(
            sqft_sqm(summ['far_area']), sqft_sqm(summ['built']), sqft_sqm(summ['coverage'])))
    return L


def drafting_view(doc, name):
    for v in FilteredElementCollector(doc).OfClass(ViewDrafting):
        if not v.IsTemplate and v.Name == name:
            ids = [e.Id for e in FilteredElementCollector(doc, v.Id).WhereElementIsNotElementType()
                   if e.Category is not None and idv(e.Category.Id) in (cat_val(BuiltInCategory.OST_TextNotes),
                                                                        cat_val(BuiltInCategory.OST_Lines))]
            if ids:
                doc.Delete(List[ElementId](ids))
            return v
    vft = [x for x in FilteredElementCollector(doc).OfClass(ViewFamilyType) if x.ViewFamily == ViewFamily.Drafting][0]
    v = ViewDrafting.Create(doc, vft.Id)
    v.Name = name
    v.Scale = 1
    return v


def write_table(doc, v, tab, summ, s):
    """the statement as a table of text notes + lines in a drafting view (paper mm at scale 1:1)."""
    tt = doc.GetDefaultElementTypeId(ElementTypeGroup.TextNoteType)
    cols = [0, 95, 160, 225, 290]          # mm
    rowh = 7.0
    y = [0.0]

    def text(x_mm, txt, bold=False):
        try:
            TextNote.Create(doc, v.Id, XYZ(x_mm * MMF, y[0] * MMF, 0), txt, tt)
        except Exception as ex:
            log13('table text: {0}'.format(ex))

    def hline(x0=0, x1=355):
        try:
            doc.Create.NewDetailCurve(v, Line.CreateBound(XYZ(x0 * MMF, (y[0] + 1.8) * MMF, 0), XYZ(x1 * MMF, (y[0] + 1.8) * MMF, 0)))
        except Exception:
            pass

    def row(cells, line=False):
        for x, c in zip(cols, cells):
            text(x + 1, c)
        y[0] -= rowh
        if line:
            hline()

    text(0, 'AREA STATEMENT + FAR  (areas in sq ft, sqm in brackets)   -   {0}'.format(datetime.datetime.now().strftime('%d/%m/%Y')))
    y[0] -= rowh * 1.5
    if summ['plot']:
        for a, b in (('PLOT AREA', sqft_sqm(summ['plot'])),
                     ('PERMISSIBLE FAR {0:.2f}'.format(summ['far_allowed']), sqft_sqm(summ['plot'] * summ['far_allowed'])),
                     ('PROPOSED FAR AREA', '{0}   =  FAR {1:.3f}'.format(sqft_sqm(summ['far_area']), summ['far'])),
                     ('CONSTRUCTION BUILT-UP (incl. basements)', sqft_sqm(summ['built'])),
                     ('GROUND COVERAGE ({0})'.format(summ['ground']), '{0}   =  {1:.1f} %  (permissible {2:.0f} %)'.format(
                         sqft_sqm(summ['coverage']), summ['cov_pct'], summ['cov_allowed']))):
            text(1, a)
            text(cols[2] - 30, b)
            y[0] -= rowh
    else:
        text(1, 'PROPOSED FAR AREA  {0}      CONSTRUCTION BUILT-UP  {1}'.format(sqft_sqm(summ['far_area']), sqft_sqm(summ['built'])))
        y[0] -= rowh
    y[0] -= rowh
    for t in tab:
        text(0, t['block'] if t['block'] == 'BUILDING' else 'BUILDING  {0}'.format(t['block']))
        y[0] -= rowh
        hline()
        row(['LEVEL', 'BUILT-UP', 'DEDUCTIONS', 'FAR AREA'], line=True)
        for lv, b, d, f in t['lines']:
            row([lv, '{0:,.0f} ({1:,.1f})'.format(b, b * SQM), '{0:,.0f} ({1:,.1f})'.format(d, d * SQM),
                 '{0:,.0f} ({1:,.1f})'.format(f, f * SQM)])
        hline()
        row(['TOTAL {0}'.format(t['block']), '{0:,.0f} ({1:,.1f})'.format(t['tot']['built'], t['tot']['built'] * SQM),
             '{0:,.0f} ({1:,.1f})'.format(t['tot']['ded'], t['tot']['ded'] * SQM),
             '{0:,.0f} ({1:,.1f})'.format(t['tot']['far'], t['tot']['far'] * SQM)])
        if t['cats']:
            text(1, 'Deductions: ' + ',  '.join('{0} {1:,.0f}'.format(k, val) for k, val in sorted(t['cats'].items())))
        else:
            text(1, 'Deductions: NONE FOUND - no room on these floors is named STAIR, LIFT, PARKING, RAMP, SHAFT, DUCT, '
                    'DG, PUMP, SUBSTATION, FIRE CONTROL, REFUGE, STP ..  (name the rooms, then run again)')
        y[0] -= rowh
        y[0] -= rowh


def place_on_sheet(doc, s, views, out):
    sheet = None
    for sh in FilteredElementCollector(doc).OfClass(ViewSheet):
        if sh.SheetNumber == s['sheet_number']:
            sheet = sh
            break
    if sheet is None:
        tbs = list(FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_TitleBlocks).WhereElementIsElementType())
        sheet = ViewSheet.Create(doc, tbs[0].Id if tbs else ElementId.InvalidElementId)
        sheet.SheetNumber = s['sheet_number']
        sheet.Name = s['sheet_name']
        doc.Regenerate()
    placed = set(idv(i) for i in sheet.GetAllPlacedViews())
    ol = sheet.Outline
    for v in views:
        if idv(v.Id) in placed:
            continue
        try:
            if Viewport.CanAddViewToSheet(doc, sheet.Id, v.Id):
                Viewport.Create(doc, sheet.Id, v.Id, XYZ((ol.Min.U + ol.Max.U) / 2.0, (ol.Min.V + ol.Max.V) / 2.0, 0))
        except Exception as ex:
            log13('place {0}: {1}'.format(v.Name, ex))
    out.append('Sheet {0} - {1}: statement placed'.format(sheet.SheetNumber, sheet.Name))
    return sheet


def excel_path(doc):
    p = doc.PathName or ''
    base = re.sub(r'[\\/:*?"<>|]+', '_', doc.Title)
    if p and os.path.isdir(os.path.dirname(p)) and not p.lower().startswith(('bim 360', 'autodesk docs')):
        return os.path.join(os.path.dirname(p), base + '_AREA_STATEMENT.xlsx')
    d = os.path.join(os.path.expanduser('~'), 'Documents', 'SD_Tools_Area')
    if not os.path.isdir(d):
        os.makedirs(d)
    return os.path.join(d, base + '_AREA_STATEMENT.xlsx')


def write_excel(doc, data, tab, summ, out):
    path = excel_path(doc)
    try:
        import xlsxwriter                                   # pyRevit's bundled copy
    except Exception:
        for sp in (os.path.join(os.environ.get('APPDATA', ''), 'pyRevit-Master', 'site-packages'),
                   os.path.join(os.path.expanduser('~'), 'Downloads', 'pyRevit-Master', 'site-packages')):
            if os.path.isdir(sp) and sp not in sys.path:
                sys.path.append(sp)
        try:
            import xlsxwriter
        except Exception:
            xlsxwriter = None
    if xlsxwriter is None:
        path = path[:-5] + '.csv'
        with open(path, 'w') as f:
            f.write('BUILDING,LEVEL,BUILT-UP sq ft,BUILT-UP sqm,DEDUCTIONS sq ft,DEDUCTIONS sqm,FAR sq ft,FAR sqm\n')
            for t in tab:
                for lv, b, d, fa in t['lines']:
                    f.write('{0},{1},{2:.0f},{3:.2f},{4:.0f},{5:.2f},{6:.0f},{7:.2f}\n'.format(t['block'], lv, b, b * SQM, d, d * SQM, fa, fa * SQM))
        out.append('Excel (CSV, no xlsxwriter): ' + path)
        return path
    try:
        wb = xlsxwriter.Workbook(path)
    except Exception as ex:
        out.append('CHECK Excel not written (is it open in WPS / Excel?): {0}'.format(ex))
        return None
    b = wb.add_format({'bold': True})
    n0 = wb.add_format({'num_format': '#,##0'})
    n2 = wb.add_format({'num_format': '#,##0.00'})
    ws = wb.add_worksheet('STATEMENT')
    ws.set_column(0, 0, 34)
    ws.set_column(1, 8, 16)
    r = 0
    ws.write(r, 0, 'AREA STATEMENT + FAR - {0} - {1}'.format(doc.Title, datetime.datetime.now().strftime('%d/%m/%Y %H:%M')), b)
    r += 2
    if summ['plot']:
        for a, v1, v2 in (('PLOT AREA', summ['plot'], summ['plot'] * SQM),
                          ('PERMISSIBLE FAR AREA (FAR {0:.2f})'.format(summ['far_allowed']), summ['plot'] * summ['far_allowed'],
                           summ['plot'] * summ['far_allowed'] * SQM),
                          ('PROPOSED FAR AREA', summ['far_area'], summ['far_area'] * SQM),
                          ('CONSTRUCTION BUILT-UP', summ['built'], summ['built'] * SQM),
                          ('GROUND COVERAGE ({0})'.format(summ['ground']), summ['coverage'], summ['coverage'] * SQM)):
            ws.write(r, 0, a, b)
            ws.write(r, 1, v1, n0)
            ws.write(r, 2, v2, n2)
            r += 1
        ws.write(r, 0, 'PROPOSED FAR', b)
        ws.write(r, 1, summ['far'], wb.add_format({'num_format': '0.000'}))
        r += 1
        ws.write(r, 0, 'GROUND COVERAGE %', b)
        ws.write(r, 1, summ['cov_pct'], wb.add_format({'num_format': '0.0'}))
        r += 2
    ws.write_row(r, 0, ['BUILDING / LEVEL', 'BUILT-UP sq ft', 'BUILT-UP sqm', 'DEDUCTIONS sq ft', 'DEDUCTIONS sqm',
                        'FAR AREA sq ft', 'FAR AREA sqm'], b)
    r += 1
    for t in tab:
        ws.write(r, 0, 'BUILDING ' + t['block'], b)
        r += 1
        for lv, bu, de, fa in t['lines']:
            ws.write(r, 0, lv)
            for c, val in enumerate((bu, bu * SQM, de, de * SQM, fa, fa * SQM)):
                ws.write(r, 1 + c, val, n0 if c % 2 == 0 else n2)
            r += 1
        ws.write(r, 0, 'TOTAL ' + t['block'], b)
        tt = t['tot']
        for c, val in enumerate((tt['built'], tt['built'] * SQM, tt['ded'], tt['ded'] * SQM, tt['far'], tt['far'] * SQM)):
            ws.write(r, 1 + c, val, n0 if c % 2 == 0 else n2)
        r += 2
    wd = wb.add_worksheet('DEDUCTIONS')
    wd.set_column(0, 3, 22)
    wd.set_column(4, 4, 40)
    wd.write_row(0, 0, ['BUILDING', 'LEVEL', 'GROUP', 'WORD FOUND', 'ROOM / ITEM', 'sq ft', 'sqm'], b)
    rr = 1
    for row in sorted(data['rows'], key=lambda x: (x['block'], x['level'].Elevation)):
        for d in row['ded']:
            wd.write_row(rr, 0, [row['block'], row['level'].Name, d['cat'], d['word'], d['name']])
            wd.write(rr, 5, d['area'], n0)
            wd.write(rr, 6, d['area'] * SQM, n2)
            rr += 1
    try:
        wb.close()
    except Exception as ex:
        out.append('CHECK Excel not written (is it open in WPS / Excel?): {0}'.format(ex))
        return None
    out.append('Excel: ' + path)
    return path


# ----------------------------------------------------------------- main
def d13_run(doc, uidoc=None, settings=None, preview=False):
    s = d13_settings(settings)
    head = ['{0}  -  {1}  -  {2}'.format(D13_TITLE, doc.Title, datetime.datetime.now().strftime('%Y-%m-%d %H:%M'))]
    out = []
    tg = TransactionGroup(doc, D13_TITLE)
    tg.Start()
    try:
        t = Transaction(doc, 'D13 area statement')
        t.Start()
        quiet_warnings(t)
        data = None
        try:
            data = compute(doc, s, out)
            if data is not None:
                if s['area_plans']:
                    build_area_plans(doc, data, s, out)
                tab, summ = statement(data, s)
                if s['sheet']:
                    dv = drafting_view(doc, 'SD AREA STATEMENT')
                    write_table(doc, dv, tab, summ, s)
                    place_on_sheet(doc, s, [dv], out)
            st = t.Commit()
            if st != TransactionStatus.Committed:
                out.append('FAILED: Revit rolled the run back (a warning was cancelled)')
                data = None
        except Exception:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
            raise
        if data is not None:
            tab, summ = statement(data, s)
            head += summary_lines(tab, summ)
            for row in sorted(data['rows'], key=lambda x: (x['block'], x['level'].Elevation)):
                out.append('  {0:<10} {1:<28} built-up {2:>12,.0f}  deduct {3:>10,.0f}  FAR {4:>12,.0f} sq ft  ({5} deductions, {6} room wells, {7} slab openings, {8} voids)'.format(
                    row['block'], row['level'].Name[:28], float(row['built']), float(row['ded_area']), float(row['built']) - float(row['ded_area']),
                    len(row['ded']), row['cores'], row['ducts'], row['voids']))
            out += data['checks']
            if s['excel'] and not preview:
                write_excel(doc, data, tab, summ, out)
        if preview:
            tg.RollBack()
            head.append('PREVIEW ONLY - nothing kept (RUN = True to make it)')
        else:
            tg.Assimilate()
    except Exception:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        raise
    lines = head + [''] + out
    log13('\n=== ' + datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S') + '\n' + '\n'.join(lines))
    return lines
