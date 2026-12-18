# =====================================================================
#  CAD2BIM - B12 WALLS + DOORS FROM REVIT LINES OR CAD   (Revit 2026)   v2
#  Lines -> walls (your thickness + height), gaps in the lines -> doors of the gap's width, anywhere.
#  Inputs (Dynamo Player / SD Tools button):
#    0  From               LINES = lines you drew in the plan, CAD = a CAD, AUTO = lines if any, else CAD
#    1  CAD file to link   .dwg / .dxf path ('' = no new link)
#    2  CAD name contains  '' = the CAD selected in Revit (or the only CAD linked)
#    3  Line style / layer '' = all lines in the view (selected lines first) / CAD: wall layers found automatically
#    4  Drawn as           CENTRE = one line per wall,  DOUBLE = two lines per wall,  AUTO = Revit lines centre, CAD double
#    5  Level              '' = the level of the plan view you run from (else the lowest level)
#    6  Wall thickness mm  230
#    7  Wall height mm     3000
#    8  Wall material      Brick  (type name A_WAL_BRK_230)
#    9  Doors in gaps      True
#    10 Door widths mm     '600, 4000' = gaps in this range become doors; smaller gaps are closed, bigger stay open
#    11 Door height mm     2100
#    12 Double door from   1300 mm wide
#    13 Keep CAD thickness True = DOUBLE lines keep their own thickness (snapped 100/115/150/200/230/300)
#    14 Dry run            True = only report
#    15 Closed rooms       True = every room without a door gets one (in its longest wall to a reachable room)
#    16 Auto door width    900 mm
#  Run again = replaces the walls + doors it made before from the same source.  Dynamo CPython3 + IronPython.
# =====================================================================
import clr, math, os, re, traceback
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *
from Autodesk.Revit.DB.Structure import StructuralType
clr.AddReference('System')
from System.Collections.Generic import List

LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'CAD2BIM_dynamo_log.txt')


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(str(msg) + '\n')
    except Exception:
        pass


try:
    IN                                                    # noqa - Dynamo
    DYNAMO = True
except NameError:
    DYNAMO = False
if DYNAMO:
    clr.AddReference('RevitServices')
    from RevitServices.Persistence import DocumentManager
    from RevitServices.Transactions import TransactionManager
    doc = DocumentManager.Instance.CurrentDBDocument
    try:
        uidoc = DocumentManager.Instance.CurrentUIApplication.ActiveUIDocument
    except Exception:
        uidoc = None
    RAW = list(IN)
else:
    RAW = list(globals().get('WALL_INPUTS', []))
    uidoc = globals().get('uidoc', None)


def _inp(i, default):
    try:
        v = RAW[i]
    except Exception:
        return default
    return default if v is None or (isinstance(v, str) and not v.strip()) else v


def _num(i, default):
    try:
        return float(str(_inp(i, default)).replace('mm', '').strip())
    except Exception:
        return float(default)


def _flag(i, default):
    v = _inp(i, default)
    if isinstance(v, str):
        return v.strip().upper() in ('TRUE', 'YES', '1', 'Y')
    return bool(v)


SOURCE = str(_inp(0, 'AUTO')).strip().upper()[:1] or 'A'
CAD_FILE = str(_inp(1, '')).strip().strip('"')
CAD_NAME = str(_inp(2, '')).strip()
STYLE = str(_inp(3, '')).strip()
DRAWN = str(_inp(4, 'AUTO')).strip().upper()[:1] or 'A'
LEVEL_NAME = str(_inp(5, '')).strip()
THK = _num(6, 230)
HEIGHT = _num(7, 3000)
MATERIAL = str(_inp(8, 'Brick')).strip() or 'Brick'
DOORS = _flag(9, True)
_dw = [float(x) for x in re.findall(r'\d+(?:\.\d+)?', str(_inp(10, '600, 4000')))]
DOOR_MIN, DOOR_MAX = (_dw + [600.0, 4000.0])[:2] if len(_dw) >= 2 else (600.0, 4000.0)
DOOR_H = _num(11, 2100)
DOUBLE_FROM = _num(12, 1300)
KEEP_CAD_THK = _flag(13, True)
DRY_RUN = _flag(14, False)
ROOM_DOORS = _flag(15, True)
AUTO_DOOR_W = _num(16, 900)
STD_THK = [100.0, 115.0, 150.0, 200.0, 230.0, 300.0]
MMF = 1.0 / 304.8
out = []


def tname_of(o):
    try:
        return o.GetType().Name
    except Exception:
        return type(o).__name__


def ename(e):
    for bip in (BuiltInParameter.SYMBOL_NAME_PARAM, BuiltInParameter.ALL_MODEL_TYPE_NAME):
        try:
            p = e.get_Parameter(bip)
            if p is not None and p.AsString():
                return p.AsString()
        except Exception:
            pass
    try:
        return e.Name
    except Exception:
        return ''


def idv(eid):
    try:
        return eid.Value
    except Exception:
        return eid.IntegerValue


def to_mm(v):
    return v / MMF


def pt(p):
    return (to_mm(p.X), to_mm(p.Y))


# ------------------------------------------------------------------ Revit failures: keep warnings out of the way
REVIT_MSGS = []
CAP_MODE = {'rollback': False}
try:
    class _Cap(IFailuresPreprocessor):
        __namespace__ = 'CAD2BIM_B12'
        def PreprocessFailures(self, fa):
            error = False
            for f in fa.GetFailureMessages():
                REVIT_MSGS.append('{0}: {1}'.format(f.GetSeverity(), f.GetDescriptionText()))
                try:
                    if f.GetSeverity() == FailureSeverity.Warning:
                        fa.DeleteWarning(f)
                    else:
                        error = True
                except Exception:
                    pass
            if error and CAP_MODE['rollback']:
                return FailureProcessingResult.ProceedWithRollBack
            return FailureProcessingResult.Continue
except Exception:
    _Cap = None


def run_tx(name, fn, rollback_on_error):
    CAP_MODE['rollback'] = rollback_on_error
    t = Transaction(doc, name)
    if _Cap is not None:
        try:
            o = t.GetFailureHandlingOptions()
            o.SetFailuresPreprocessor(_Cap())
            if rollback_on_error:
                o.SetClearAfterRollback(True)
            t.SetFailureHandlingOptions(o)
        except Exception:
            pass
    t.Start()
    try:
        fn()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    return str(t.Commit())


# ------------------------------------------------------------------ geometry (from B03, proven)
def _canon(p, q):
    a = math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])) % 180.0
    if a > 179.5:
        a -= 180.0
    t = math.radians(a)
    return a, (math.cos(t), math.sin(t))


def merge_runs(segs, gap, off_tol=2.0, ang_tol=0.3):
    groups = []
    for p, q in segs:
        if math.hypot(q[0] - p[0], q[1] - p[1]) < 1.0:
            continue
        a, d = _canon(p, q)
        n = (-d[1], d[0])
        off = p[0] * n[0] + p[1] * n[1]
        t0, t1 = p[0] * d[0] + p[1] * d[1], q[0] * d[0] + q[1] * d[1]
        for g in groups:
            da = abs(g['a'] - a)
            if min(da, 180.0 - da) <= ang_tol and abs(off - g['off']) <= off_tol:
                g['iv'].append((min(t0, t1), max(t0, t1)))
                break
        else:
            groups.append({'a': a, 'd': d, 'n': n, 'off': off, 'iv': [(min(t0, t1), max(t0, t1))]})
    runs = []
    for g in groups:
        iv = sorted(g['iv'])
        cur = list(iv[0])
        for a, b in iv[1:]:
            if a <= cur[1] + gap:
                cur[1] = max(cur[1], b)
            else:
                runs.append({'a': g['a'], 'd': g['d'], 'n': g['n'], 'off': g['off'], 't0': cur[0], 't1': cur[1]})
                cur = [a, b]
        runs.append({'a': g['a'], 'd': g['d'], 'n': g['n'], 'off': g['off'], 't0': cur[0], 't1': cur[1]})
    return runs


def pair_walls(runs, tmin, tmax, min_len):
    cand = []
    for i in range(len(runs)):
        A = runs[i]
        for j in range(i + 1, len(runs)):
            B = runs[j]
            da = abs(A['a'] - B['a'])
            if min(da, 180.0 - da) > 0.5:
                continue
            sgn = 1.0 if (A['d'][0] * B['d'][0] + A['d'][1] * B['d'][1]) > 0 else -1.0
            offB = B['off'] * sgn
            th = abs(offB - A['off'])
            if th < tmin or th > tmax:
                continue
            b0, b1 = (B['t0'], B['t1']) if sgn > 0 else (-B['t1'], -B['t0'])
            lo, hi = max(A['t0'], b0), min(A['t1'], b1)
            if hi - lo < min_len:
                continue
            cand.append((th, i, j, lo, hi, (A['off'] + offB) / 2.0))
    cand.sort(key=lambda c: c[0])
    used = {}
    walls = []
    for th, i, j, lo, hi, mid in cand:
        def covered(k):
            return sum(max(0.0, min(hi, b) - max(lo, a)) for a, b in used.get(k, []))
        if covered(i) > 0.5 * (hi - lo) or covered(j) > 0.5 * (hi - lo):
            continue
        used.setdefault(i, []).append((lo, hi))
        used.setdefault(j, []).append((lo, hi))
        A = runs[i]
        d, n = A['d'], A['n']
        p = (d[0] * lo + n[0] * mid, d[1] * lo + n[1] * mid)
        q = (d[0] * hi + n[0] * mid, d[1] * hi + n[1] * mid)
        walls.append({'p': p, 'q': q, 't': th})
    return walls


def _inter(p1, d1, p2, d2):
    den = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(den) < 1e-9:
        return None
    return ((p2[0] - p1[0]) * d2[1] - (p2[1] - p1[1]) * d2[0]) / den


def _dir(w):
    L = math.hypot(w['q'][0] - w['p'][0], w['q'][1] - w['p'][1]) or 1.0
    return ((w['q'][0] - w['p'][0]) / L, (w['q'][1] - w['p'][1]) / L), L


def snap_thk(t):
    best = min(STD_THK, key=lambda s: abs(s - t))
    return float(best) if abs(best - t) <= max(8.0, 0.06 * best) else float(round(t / 5.0) * 5.0)


# ------------------------------------------------------------------ walls with door gaps
def build_walls(pieces):
    """pieces {p,q,t} -> continuous walls through door gaps; doors at gaps (world mm)"""
    groups = []
    for pc in pieces:
        a, d = _canon(pc['p'], pc['q'])
        n = (-d[1], d[0])
        off = pc['p'][0] * n[0] + pc['p'][1] * n[1]
        t0 = pc['p'][0] * d[0] + pc['p'][1] * d[1]
        t1 = pc['q'][0] * d[0] + pc['q'][1] * d[1]
        for g in groups:
            da = abs(g['a'] - a)
            if min(da, 180.0 - da) <= 0.5 and abs(off - g['off']) <= max(5.0, 0.25 * pc['t']) and abs(g['t'] - pc['t']) < 1.0:
                g['iv'].append((min(t0, t1), max(t0, t1)))
                break
        else:
            groups.append({'a': a, 'd': d, 'n': n, 'off': off, 't': pc['t'], 'iv': [(min(t0, t1), max(t0, t1))]})
    walls = []
    for g in groups:
        d, n, off = g['d'], g['n'], g['off']

        def P(t):
            return (d[0] * t + n[0] * off, d[1] * t + n[1] * off)
        iv = sorted(g['iv'])
        cur = list(iv[0])
        doors = []
        for a, b in iv[1:]:
            gap = a - cur[1]
            if gap <= 5.0:
                cur[1] = max(cur[1], b)
            elif gap < DOOR_MIN:                          # small gap: close it
                cur[1] = max(cur[1], b)
            elif gap <= DOOR_MAX and DOORS:               # door gap: wall runs through, door in it
                doors.append({'c': P((cur[1] + a) / 2.0), 'w': gap})
                cur[1] = max(cur[1], b)
            else:                                         # wide opening: separate walls
                walls.append({'p': P(cur[0]), 'q': P(cur[1]), 't': g['t'], 'doors': doors})
                cur, doors = [a, b], []
        walls.append({'p': P(cur[0]), 'q': P(cur[1]), 't': g['t'], 'doors': doors})
    return [w for w in walls if math.hypot(w['q'][0] - w['p'][0], w['q'][1] - w['p'][1]) > 50.0]


def join_and_end_doors(walls):
    """L / T corners: extend ends onto the wall they run into.  An end that stops DOOR_MIN..DOOR_MAX short of a
    wall gets extended too, with a door in that gap ("door anywhere")."""
    for w in walls:
        w['d'], w['L'] = _dir(w)
    for w in walls:
        for end in ('p', 'q'):
            E = w[end]
            dv = w['d'] if end == 'q' else (-w['d'][0], -w['d'][1])
            best = None
            for o in walls:
                if o is w:
                    continue
                if abs(w['d'][0] * o['d'][1] - w['d'][1] * o['d'][0]) < 0.17:
                    continue
                s = _inter(E, dv, o['p'], o['d'])         # distance along the wall to the other centre line
                if s is None:
                    continue
                X = (E[0] + dv[0] * s, E[1] + dv[1] * s)
                u = (X[0] - o['p'][0]) * o['d'][0] + (X[1] - o['p'][1]) * o['d'][1]
                if u < -o['t'] or u > o['L'] + o['t']:
                    continue
                face = s - o['t'] / 2.0                   # clear gap to the other wall's face
                lim_join = max(w['t'], o['t']) / 2.0 + 60.0
                if -lim_join <= s <= lim_join or (0 < face < DOOR_MIN):
                    kind = 'join'
                elif DOORS and DOOR_MIN <= face <= DOOR_MAX:
                    kind = 'door'
                else:
                    continue
                if best is None or abs(s) < abs(best[0]):
                    best = (s, X, kind, face)
            if best is not None:
                s, X, kind, face = best
                if kind == 'door':
                    c = (E[0] + dv[0] * face / 2.0, E[1] + dv[1] * face / 2.0)
                    w['doors'].append({'c': c, 'w': face})
                w[end] = X
        w['d'], w['L'] = _dir(w)
    return walls


# ------------------------------------------------------------------ reading lines / CAD
LINE_TYPES = ('ModelLine', 'DetailLine', 'ModelArc', 'DetailArc', 'ModelCurve', 'DetailCurve')
CURVE_TYPES = ('Arc', 'Ellipse', 'NurbSpline', 'HermiteSpline', 'CylindricalHelix')
DRAW_VIEWS = ('ViewPlan', 'ViewDrafting', 'ViewSection')
MAX_AUTO_LINES = 500


def active_view():
    v = globals().get('ACTIVE_VIEW')
    if v is None:
        v = doc.ActiveView
    if v is not None and tname_of(v) in DRAW_VIEWS and not v.IsTemplate:
        return v
    try:
        for uv in uidoc.GetOpenUIViews():
            ov = doc.GetElement(uv.ViewId)
            if ov is not None and tname_of(ov) == 'ViewPlan':
                return ov
    except Exception:
        pass
    return v


def curve_segs(cv):
    if tname_of(cv) == 'Line':
        return [(pt(cv.GetEndPoint(0)), pt(cv.GetEndPoint(1)))]
    ps = [pt(p) for p in cv.Tessellate()]
    return [(ps[i], ps[i + 1]) for i in range(len(ps) - 1) if ps[i] != ps[i + 1]]


def style_of(e):
    try:
        return e.LineStyle.Name
    except Exception:
        return ''


def read_revit_lines():
    picked = []
    try:
        for eid in uidoc.Selection.GetElementIds():
            e = doc.GetElement(eid)
            if e is not None and tname_of(e) in LINE_TYPES:
                picked.append(e)
    except Exception:
        pass
    how = 'selected lines'
    if not picked and SOURCE != 'C':
        av = active_view()
        pool = list(FilteredElementCollector(doc, av.Id).OfClass(CurveElement)) if av is not None else []
        want = STYLE.upper()
        picked = [e for e in pool if tname_of(e) in LINE_TYPES and (not want or want in style_of(e).upper())]
        how = '{0} lines in view "{1}"'.format(('"' + STYLE + '"') if STYLE else 'all', av.Name if av is not None else '?')
        if SOURCE == 'A' and not STYLE and len(picked) > MAX_AUTO_LINES:
            return [], how + ' - {0} lines, too many for AUTO: ignored (select the wall lines)'.format(len(picked)), 0
    segs = []
    for e in picked:
        try:
            if tname_of(e.GeometryCurve) == 'Line':      # walls: straight lines only (arcs = door swings)
                segs.extend(curve_segs(e.GeometryCurve))
        except Exception:
            pass
    return segs, how, len(picked)


def layer_name(g, inherited):
    name = None
    try:
        gs = doc.GetElement(g.GraphicsStyleId)
        if gs is not None and gs.GraphicsStyleCategory is not None:
            name = gs.GraphicsStyleCategory.Name
    except Exception:
        name = None
    if not name or name == '0':
        return inherited or name or '0'
    return name


def read_layers(cad):
    opt = Options()
    opt.ComputeReferences = False
    if cad.ViewSpecific:
        opt.View = doc.GetElement(cad.OwnerViewId)
    data = {}

    def add(ln, ps):
        for i in range(len(ps) - 1):
            if ps[i] != ps[i + 1]:
                data.setdefault(ln, []).append((ps[i], ps[i + 1]))

    def walk(geom, inherited):
        for g in geom:
            ln = layer_name(g, inherited)
            tn = tname_of(g)
            if tn == 'GeometryInstance':
                walk(g.GetInstanceGeometry(), ln)
            elif tn == 'Line':
                if g.IsBound:
                    add(ln, [pt(g.GetEndPoint(0)), pt(g.GetEndPoint(1))])
            elif tn == 'PolyLine':
                add(ln, [pt(p) for p in g.GetCoordinates()])
    for g in cad.get_Geometry(opt):
        if tname_of(g) == 'GeometryInstance':
            walk(g.GetInstanceGeometry(), None)
    return data


WALL_WORDS = ('WALL', 'WAL', 'BRICK', 'BLOCK', 'BLK', 'MASONRY', 'PARTITION', 'AAC')
SKIP_WORDS = ('HATCH', 'TEXT', 'DIM', 'ANNO', 'TITLE', 'DEFPOINTS', 'VIEWPORT', 'GRID', 'AXIS', 'DOOR', 'WIN', 'GLAZ',
              'FURN', 'SANIT', 'PLUMB', 'ELEC', 'LIGHT', 'CEIL', 'FLOOR', 'TILE', 'STAIR', 'COL', 'BEAM', 'ROOF',
              'TREE', 'SYMBOL', 'BORDER', 'FRAME', 'LEVEL')


def pick_layers(layers):
    if STYLE:
        use = [n for n in layers if STYLE.lower() in n.lower()]
        if not use:
            raise Exception('No CAD layer containing "{0}". Layers: {1}'.format(STYLE, ', '.join(sorted(layers))))
        return use
    use = [n for n in layers if any(w in n.upper() for w in WALL_WORDS) and not any(s in n.upper() for s in ('HATCH', 'TEXT', 'DIM'))]
    if use:
        return use
    return [n for n in layers if not any(s in n.upper() for s in SKIP_WORDS)]


def plan_view_for(level):
    av = active_view()
    if av is not None and tname_of(av) == 'ViewPlan' and not av.IsTemplate:
        return av
    for v in FilteredElementCollector(doc).OfClass(ViewPlan):
        try:
            if not v.IsTemplate and v.GenLevel is not None and v.GenLevel.Id == level.Id:
                return v
        except Exception:
            pass
    return None


def link_cad(path, level):
    base = os.path.basename(path).lower()
    for c in FilteredElementCollector(doc).OfClass(ImportInstance):
        if c.Category is not None and c.Category.Name.lower() == base:
            return c, 'already linked'
    if not os.path.isfile(path):
        raise Exception('CAD file not found: ' + path)
    if DRY_RUN:
        return None, 'would link ' + path
    view = plan_view_for(level)
    if view is None:
        raise Exception('No floor plan to link the CAD into - open a plan view')
    res = {}

    def do_link():
        o = DWGImportOptions()
        o.Unit = ImportUnit.Default                       # the units saved in the CAD file (mm, m, inch, feet ...)
        o.Placement = ImportPlacement.Origin
        o.ThisViewOnly = False
        try:
            r = doc.Link(path, o, view)
        except Exception:
            r = doc.Link(path, o, view, ElementId.InvalidElementId)
        res['id'] = r[-1] if isinstance(r, tuple) else r
    run_tx('CAD2BIM link CAD', do_link, False)
    c = doc.GetElement(res['id'])
    if c is None:
        raise Exception('Revit could not link ' + path)
    return c, 'linked now'


def pick_cad(level):
    if CAD_FILE:
        return link_cad(CAD_FILE, level)
    cads = list(FilteredElementCollector(doc).OfClass(ImportInstance))
    if CAD_NAME:
        m = [c for c in cads if c.Category is not None and CAD_NAME.lower() in c.Category.Name.lower()]
        if m:
            return m[0], 'by name'
        raise Exception('No linked CAD whose name contains "{0}"'.format(CAD_NAME))
    try:
        for eid in uidoc.Selection.GetElementIds():
            e = doc.GetElement(eid)
            if e is not None and tname_of(e) == 'ImportInstance':
                return e, 'selected'
    except Exception:
        pass
    if len(cads) == 1:
        return cads[0], 'the only CAD linked'
    if not cads:
        raise Exception('No wall lines used ({0}) and no CAD linked. Draw the walls with lines in the plan you run from '
                        '(or select them), or link / give a CAD file.'.format(LINE_HOW[0] if LINE_HOW else 'none'))
    raise Exception('Select the CAD in Revit first (or input 2 = part of its name). Linked: ' +
                    ', '.join(c.Category.Name for c in cads if c.Category is not None))


# ------------------------------------------------------------------ types
def mat_code(m):
    u = m.upper()
    for k, c in (('BRICK', 'BRK'), ('AAC', 'AAC'), ('BLOCK', 'BLK'), ('CONCRETE', 'RC'), ('RCC', 'RC'), ('STONE', 'STN'),
                 ('GYPSUM', 'GYP'), ('GLASS', 'GL')):
        if k in u:
            return c
    return re.sub(r'[^A-Z]', '', u)[:3] or 'GEN'


def material_id(name):
    mats = list(FilteredElementCollector(doc).OfClass(Material))
    for m in mats:
        if m.Name.upper() == name.upper():
            return m.Id
    for m in mats:
        if name.upper() in m.Name.upper():
            return m.Id
    return Material.Create(doc, name)


_WT = {}


def wall_type(t_mm):
    key = int(round(t_mm))
    if key in _WT:
        return _WT[key]
    name = 'A_WAL_{0}_{1}'.format(mat_code(MATERIAL), key)
    wt = next((t for t in FilteredElementCollector(doc).OfClass(WallType) if ename(t) == name), None)
    if wt is None:
        base = [t for t in FilteredElementCollector(doc).OfClass(WallType) if t.Kind == WallKind.Basic and t.GetCompoundStructure() is not None]
        if not base:
            raise Exception('no basic wall type in this project to copy')
        wt = base[0].Duplicate(name)
        cs = wt.GetCompoundStructure()
        lay = List[CompoundStructureLayer]()
        lay.Add(CompoundStructureLayer(key * MMF, MaterialFunctionAssignment.Structure, material_id(MATERIAL)))
        cs.SetLayers(lay)
        for side in (ShellLayerType.Exterior, ShellLayerType.Interior):
            try:
                cs.SetNumberOfShellLayers(side, 0)
            except Exception:
                pass
        try:
            cs.StructuralMaterialIndex = 0
        except Exception:
            pass
        wt.SetCompoundStructure(cs)
    _WT[key] = wt
    return wt


def door_symbols():
    return [s for s in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Doors).OfClass(FamilySymbol)]


def is_double(s):
    n = (s.Family.Name + ' ' + ename(s)).upper()
    return 'DOUBLE' in n or 'DBL' in n or 'PAIR' in n


def lib_door(kind):
    root = os.path.join(os.environ.get('ProgramData', r'C:\ProgramData'), 'Autodesk', 'RVT ' + doc.Application.VersionNumber, 'Libraries')
    want = ['Double-Flush', 'Double-Glass'] if kind == 'double' else ['Single-Flush', 'Single-Panel']
    for lg in ('English', 'English-Imperial'):
        base = os.path.join(root, lg)
        if not os.path.isdir(base):
            continue
        for dp, dn, fn in os.walk(base):
            for w in want:
                for f_ in fn:
                    if f_.lower().endswith('.rfa') and w.lower() in f_.lower() and 'vision' not in f_.lower():
                        try:
                            doc.LoadFamily(os.path.join(dp, f_))
                            return os.path.splitext(f_)[0]
                        except Exception as ex:
                            log('load door {0}: {1}'.format(f_, ex))
    return None


def base_symbol(kind):
    cand = [s for s in door_symbols() if (is_double(s) if kind == 'double' else not is_double(s))]
    pref = [s for s in cand if 'FLUSH' in s.Family.Name.upper()]
    if pref or cand:
        return (pref or cand)[0]
    fam = lib_door(kind)
    if fam:
        cand = [s for s in door_symbols() if s.Family.Name == fam]
        if cand:
            return cand[0]
    if kind == 'double':
        return base_symbol('single')
    return None


def set_len(s, names, mm):
    for n in names:
        bip = getattr(BuiltInParameter, n, None)
        p = s.get_Parameter(bip) if bip is not None else None
        if p is None:
            p = s.LookupParameter(n)
        if p is not None and not p.IsReadOnly:
            try:
                p.Set(mm * MMF)
                return True
            except Exception:
                pass
    return False


_DT = {}


def door_type(w_mm):
    kind = 'double' if w_mm > DOUBLE_FROM else 'single'
    key = (kind, int(round(w_mm / 10.0) * 10), int(round(DOOR_H)))
    if key in _DT:
        return _DT[key]
    base = base_symbol(kind)
    if base is None:
        raise Exception('no door family in the project or the Revit library - load one (Insert > Load Family)')
    name = 'A_DR_{0}_{1:04d}x{2:04d}'.format('DBL' if is_double(base) else 'SGL', key[1], key[2])
    s = None
    for sid in base.Family.GetFamilySymbolIds():
        e = doc.GetElement(sid)
        if ename(e) == name:
            s = e
            break
    if s is None:
        s = base.Duplicate(name)
    set_len(s, ['DOOR_WIDTH', 'FAMILY_WIDTH_PARAM', 'Width', 'Rough Width'], key[1])
    set_len(s, ['DOOR_HEIGHT', 'FAMILY_HEIGHT_PARAM', 'Height', 'Rough Height'], key[2])
    if not s.IsActive:
        s.Activate()
    _DT[key] = s
    return s


# ------------------------------------------------------------------ closed rooms get a door
def room_doors(made, level, existing):
    """temporary rooms on the level -> rooms without access get a door; returns ([(wall id, centre mm, width)], rooms)"""
    phase = list(doc.Phases)[-1]
    try:
        rids = list(doc.Create.NewRooms2(level, phase))
    except Exception as ex:
        log('rooms: ' + str(ex))
        return [], 0
    doc.Regenerate()
    made_rooms = [doc.GetElement(i) for i in rids]
    opt = SpatialElementBoundaryOptions()

    def loop_area(r):                                     # Room.Area reads 0 inside the transaction: use the boundary
        best = 0.0
        try:
            for loop in r.GetBoundarySegments(opt):
                P = [pt(sg.GetCurve().GetEndPoint(0)) for sg in loop]
                a = 0.0
                for i in range(len(P)):
                    a += P[i][0] * P[(i + 1) % len(P)][1] - P[(i + 1) % len(P)][0] * P[i][1]
                best = max(best, abs(a) / 2.0)
        except Exception:
            pass
        return best
    sized = [(r, loop_area(r)) for r in made_rooms if r is not None]
    log('rooms made: {0}, areas m2: {1}'.format(len(sized), [round(a / 1e6, 1) for r, a in sized]))
    rooms = [r for r, a in sized if a > 1e6]              # > 1 m2
    area = dict((idv(r.Id), a) for r, a in sized)
    wall_by_id = dict((idv(i), (i, w)) for i, w in made)
    z = level.Elevation + 1000 * MMF

    def room_at(x, y):
        p = XYZ(x * MMF, y * MMF, z)
        for k, r in enumerate(rooms):
            try:
                if r.IsPointInRoom(p):
                    return k
            except Exception:
                pass
        return None
    parent = list(range(len(rooms)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        parent[find(a)] = find(b)

    def sides(w, c):
        n = (-w['d'][1], w['d'][0])
        off = w['t'] / 2.0 + 300.0
        return room_at(c[0] + n[0] * off, c[1] + n[1] * off), room_at(c[0] - n[0] * off, c[1] - n[1] * off)
    for wid, c, wd in existing:                           # doors already placed join the rooms on both sides
        if idv(wid) in wall_by_id:
            a, b = sides(wall_by_id[idv(wid)][1], c)
            if a is not None and b is not None:
                union(a, b)
    edges = []
    for k, r in enumerate(rooms):
        for loop in r.GetBoundarySegments(opt):
            for sg in loop:
                eid = sg.ElementId
                if eid is None or idv(eid) not in wall_by_id:
                    continue
                cv = sg.GetCurve()
                a, b = pt(cv.GetEndPoint(0)), pt(cv.GetEndPoint(1))
                L = math.hypot(b[0] - a[0], b[1] - a[1])
                if L < AUTO_DOOR_W + 400.0:
                    continue
                w = wall_by_id[idv(eid)][1]
                m = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
                t = (m[0] - w['p'][0]) * w['d'][0] + (m[1] - w['p'][1]) * w['d'][1]
                c = (w['p'][0] + w['d'][0] * t, w['p'][1] + w['d'][1] * t)
                o1, o2 = sides(w, c)
                other = o2 if o1 == k else (o1 if o2 == k else None)
                if other is None or other == k:
                    continue
                edges.append((L, k, other, eid, c))
    new = []
    if rooms:
        root = max(range(len(rooms)), key=lambda i: area.get(idv(rooms[i].Id), 0.0))
        while True:
            rc = find(root)
            best = None
            for L, a, b, eid, c in edges:
                if (find(a) == rc) != (find(b) == rc):
                    # like an architect: a door straight onto the main space (largest room / corridor) first
                    key = (1 if root in (a, b) else 0, L)
                    if best is None or key > best[0]:
                        best = (key, a, b, eid, c)
            if best is None:
                break
            key, a, b, eid, c = best
            union(a, b)
            new.append((eid, c, AUTO_DOOR_W))
    n = len(rooms)
    for i in rids:                                        # remove every temporary room
        try:
            if doc.GetElement(i) is not None:
                doc.Delete(i)
        except Exception:
            pass
    return new, n


# ------------------------------------------------------------------ run
LINE_HOW = []
try:
    log('--- B12 walls+doors v2 (DRY_RUN={0}) src {1} drawn {2} style "{3}" thk {4} h {5} doors {6} {7}-{8}'.format(
        DRY_RUN, SOURCE, DRAWN, STYLE, THK, HEIGHT, DOORS, DOOR_MIN, DOOR_MAX))
    all_lv = sorted(FilteredElementCollector(doc).OfClass(Level), key=lambda l: l.Elevation)
    if LEVEL_NAME:
        lv = [l for l in all_lv if l.Name.lower() == LEVEL_NAME.lower()] or [l for l in all_lv if LEVEL_NAME.lower() in l.Name.lower()]
        if not lv:
            raise Exception('No level named "{0}". Levels: {1}'.format(LEVEL_NAME, ', '.join(l.Name for l in all_lv)))
        level = lv[0]
    else:
        level = None
        try:
            gl = active_view().GenLevel
            level = doc.GetElement(gl.Id) if gl is not None else None
        except Exception:
            level = None
        if level is None:
            level = all_lv[0]
    segs, how, n_lines = ([], '', 0) if SOURCE == 'C' else read_revit_lines()
    LINE_HOW.append(how)
    if SOURCE == 'L' and not segs:
        raise Exception('From LINES: no straight lines found ({0}). Draw the walls with model / detail lines in this plan, '
                        'or select them.'.format(how))
    if segs:
        src_name, src = 'REVIT LINES', '{0} Revit line(s) ({1})'.format(n_lines, how)
        double = DRAWN == 'D'
    else:
        cad, cad_how = pick_cad(level)
        if cad is None:
            raise Exception('Dry run: ' + cad_how)
        layers = read_layers(cad)
        use = pick_layers(layers)
        for n in use:
            segs.extend(layers[n])
        src_name = cad.Category.Name
        src = 'CAD "{0}" ({1}), layer(s) {2}'.format(src_name, cad_how, ', '.join(use[:6]) + (' ...' if len(use) > 6 else ''))
        double = DRAWN != 'C'
    if not segs:
        raise Exception('No lines to make walls from in ' + src)
    # ---- pieces
    if double:
        runs = merge_runs(segs, 5.0)
        pieces = pair_walls(runs, 75.0, 450.0, 50.0)
        for pc in pieces:
            pc['t'] = snap_thk(pc['t']) if KEEP_CAD_THK else THK
        if not pieces:                                    # no parallel pairs: the lines are centre lines
            double = False
    if not double:
        pieces = [{'p': (r['d'][0] * r['t0'] + r['n'][0] * r['off'], r['d'][1] * r['t0'] + r['n'][1] * r['off']),
                   'q': (r['d'][0] * r['t1'] + r['n'][0] * r['off'], r['d'][1] * r['t1'] + r['n'][1] * r['off']),
                   't': THK} for r in merge_runs(segs, 5.0)]
    pieces = [p for p in pieces if math.hypot(p['q'][0] - p['p'][0], p['q'][1] - p['p'][1]) >= 100.0]
    walls = join_and_end_doors(build_walls(pieces))
    walls = [w for w in walls if math.hypot(w['q'][0] - w['p'][0], w['q'][1] - w['p'][1]) >= 100.0]   # no slivers
    n_doors = sum(len(w['doors']) for w in walls)
    widths = sorted(int(round(d['w'] / 10.0) * 10) for w in walls for d in w['doors'])
    summary = '{0}: {1} wall(s) ({2} lines, {3}), {4} door(s){5}, height {6:.0f} mm, level {7}'.format(
        src, len(walls), 'double' if double else 'centre', ', '.join(sorted(set('{0:.0f}'.format(float(w['t'])) for w in walls))) + ' mm',
        n_doors, (' ' + ', '.join(str(x) for x in widths[:12]) + (' ...' if len(widths) > 12 else '') + ' mm wide') if widths else '',
        HEIGHT, level.Name)
    if DRY_RUN:
        out.insert(0, 'DRY RUN (nothing built): ' + summary)
    else:
        if DYNAMO:
            TransactionManager.Instance.ForceCloseTransaction()
        wtag, dtag = 'CAD2BIM-WALL|' + src_name, 'CAD2BIM-DOOR|' + src_name
        state = {'walls': []}

        def tagged(bic, tag):
            res = []
            for e in FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType():
                c = e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
                if c is not None and (c.AsString() or '') == tag:
                    res.append(e.Id)
            return res

        def step_walls():
            for i in tagged(BuiltInCategory.OST_Doors, dtag) + tagged(BuiltInCategory.OST_Walls, wtag):
                try:
                    doc.Delete(i)
                except Exception:
                    pass
            z = level.Elevation
            for w in walls:
                try:                                      # one wall Revit refuses never stops the others
                    ln = Line.CreateBound(XYZ(w['p'][0] * MMF, w['p'][1] * MMF, z), XYZ(w['q'][0] * MMF, w['q'][1] * MMF, z))
                    wl = Wall.Create(doc, ln, wall_type(w['t']).Id, level.Id, HEIGHT * MMF, 0.0, False, False)
                except Exception as ex:
                    state.setdefault('skip', []).append('{0:.0f} mm long: {1}'.format(
                        math.hypot(w['q'][0] - w['p'][0], w['q'][1] - w['p'][1]), str(ex).splitlines()[0][:80] if str(ex) else ''))
                    continue
                for bip, val in ((BuiltInParameter.WALL_KEY_REF_PARAM, 0), (BuiltInParameter.WALL_HEIGHT_TYPE, ElementId.InvalidElementId)):
                    try:
                        p = wl.get_Parameter(bip)
                        if p is not None and not p.IsReadOnly:
                            p.Set(val)
                    except Exception:
                        pass
                try:
                    wl.get_Parameter(BuiltInParameter.WALL_USER_HEIGHT_PARAM).Set(HEIGHT * MMF)
                except Exception:
                    pass
                wl.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(wtag)
                state['walls'].append((wl.Id, w))

        REVIT_MSGS[:] = []
        run_tx('CAD2BIM walls', step_walls, False)
        made = [(i, w) for i, w in state['walls'] if doc.GetElement(i) is not None]
        if not made:
            raise Exception('Revit could not make the walls: ' + ('; '.join(REVIT_MSGS) or 'no reason given'))
        placed = {'n': 0, 'fail': []}

        def put_door(host, c, wd):
            try:
                sym = door_type(wd)
                e = doc.Create.NewFamilyInstance(XYZ(c[0] * MMF, c[1] * MMF, level.Elevation), sym, host, level,
                                                 StructuralType.NonStructural)
                e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(dtag)
                return True
            except Exception as ex:
                placed['fail'].append('{0:.0f} mm: {1}'.format(wd, ex))
                return False

        def step_doors():
            done = []
            for wid, w in made:
                host = doc.GetElement(wid)
                for d in w['doors']:
                    if put_door(host, d['c'], d['w']):
                        placed['n'] += 1
                        done.append((wid, d['c'], d['w']))
            doc.Regenerate()
            if ROOM_DOORS:
                extra, nrooms = room_doors(made, level, done)
                placed['rooms'] = nrooms
                for eid, c, wd in extra:
                    if put_door(doc.GetElement(eid), c, wd):
                        placed['auto'] += 1
            doc.Regenerate()

        placed['auto'] = 0
        placed['rooms'] = 0
        if n_doors or ROOM_DOORS:
            REVIT_MSGS[:] = []
            try:
                st = run_tx('CAD2BIM doors', step_doors, True)
            except Exception as ex:
                st = 'error ' + str(ex)
            if not st.startswith('Committed'):
                placed['n'] = 0
                placed['fail'].append('Revit undid the doors ({0}): {1}'.format(st, '; '.join(REVIT_MSGS)))
        out.insert(0, 'OK: ' + summary)
        if state.get('skip'):
            out.append('CHECK {0} wall(s) skipped (too short / bad shape): {1}'.format(len(state['skip']), '; '.join(state['skip'][:5])))
        if n_doors:
            out.append('Doors in your gaps: {0} of {1}'.format(placed['n'], n_doors))
        if ROOM_DOORS:
            out.append('Rooms found: {0}; closed rooms given a {1:.0f} mm door: {2}'.format(
                placed['rooms'], AUTO_DOOR_W, placed['auto']))
        for f_ in placed['fail'][:8]:
            out.append('CHECK door ' + f_)
        out.append('Walls: ' + ', '.join(sorted(set(ename(wall_type(w['t'])) for i, w in made))))
except Exception as ex:
    out.append('FAILED: ' + str(ex))
    log(traceback.format_exc())
log('\n'.join(out))
if DYNAMO:
    try:
        clr.AddReference('RevitAPIUI')
        from Autodesk.Revit.UI import TaskDialog
        td = TaskDialog('CAD2BIM - B12 Walls + Doors')
        td.MainInstruction = 'Failed' if any(l.startswith('FAILED') for l in out) else ('Dry run' if DRY_RUN else 'Walls + doors built')
        td.MainContent = '\n'.join(out)[:1900]
        td.Show()
    except Exception:
        pass
OUT = out
