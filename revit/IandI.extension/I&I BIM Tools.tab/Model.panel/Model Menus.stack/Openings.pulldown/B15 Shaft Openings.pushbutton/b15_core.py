# -*- coding: utf-8 -*-
# =====================================================================
#  B15 SHAFT OPENINGS FROM X BOXES - REVIT LINES OR CAD   (Revit 2026)   v1
#  Every box with an X (two lines corner to corner) in the open plan -> Revit Shaft Opening
#    - Revit lines: symbolic / detail / model lines (an X split at the middle into 4 pieces works too)
#    - CAD: lines / polylines of a DWG linked or imported in the plan
#  You set the height: base level + base offset, then top level + top offset, or an unconnected height.
#  The X is drawn as lines (style "B15 Shaft X") in every floor plan the shaft passes through.
#  Run again = the shafts in the same place get the new height (no doubles); the X lines are redrawn.
#  Runs in pyRevit (IronPython 2.7) and Dynamo CPython3.
# =====================================================================
import math, os

import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *                           # noqa

MMF = 1.0 / 304.8
LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'B15_shaft_log.txt')
STYLE = 'B15 Shaft X'


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(str(msg) + '\n')
    except Exception:
        pass


def tname_of(o):
    try:
        return o.GetType().Name
    except Exception:
        return type(o).__name__


def plan_view(doc, uidoc):
    try:
        v = uidoc.ActiveView if uidoc is not None else doc.ActiveView
    except Exception:
        v = doc.ActiveView
    if v is not None and tname_of(v) == 'ViewPlan' and not v.IsTemplate:
        return v
    try:
        for uv in uidoc.GetOpenUIViews():
            ov = doc.GetElement(uv.ViewId)
            if ov is not None and tname_of(ov) == 'ViewPlan' and not ov.IsTemplate:
                return ov
    except Exception:
        pass
    return None


def levels_of(doc):
    return sorted(FilteredElementCollector(doc).OfClass(Level), key=lambda l: l.Elevation)


def find_level(doc, name):
    if not name:
        return None
    lv = levels_of(doc)
    for l in lv:
        if l.Name.strip().upper() == str(name).strip().upper():
            return l
    for l in lv:
        if str(name).strip().upper() in l.Name.upper():
            return l
    raise Exception('No level "{0}". Levels: {1}'.format(name, ', '.join(l.Name for l in lv)))


# ------------------------------------------------------------------ lines in the plan (Revit + CAD) -> 2D segments
def _seg(p, q):
    return ((p.X, p.Y), (q.X, q.Y))


def revit_segments(doc, view, style=''):
    out = []
    for e in FilteredElementCollector(doc, view.Id).OfClass(CurveElement):
        try:
            if e.LineStyle is not None and e.LineStyle.Name == STYLE:
                continue                                  # our own X symbols
            if style and style.upper() not in (e.LineStyle.Name if e.LineStyle is not None else '').upper():
                continue
            c = e.GeometryCurve
            if c is not None and c.IsBound and tname_of(c) == 'Line':
                out.append(_seg(c.GetEndPoint(0), c.GetEndPoint(1)))
        except Exception:
            pass
    return out


def _walk(geo, tf, out, layer_word, doc):
    for g in geo:
        n = tname_of(g)
        if n == 'GeometryInstance':
            _walk(g.GetSymbolGeometry(), tf.Multiply(g.Transform), out, layer_word, doc)
            continue
        if layer_word:
            try:
                gs = doc.GetElement(g.GraphicsStyleId)
                nm = gs.GraphicsStyleCategory.Name if gs is not None else ''
                if layer_word.upper() not in nm.upper():
                    continue
            except Exception:
                continue
        if n == 'Line':
            out.append(_seg(tf.OfPoint(g.GetEndPoint(0)), tf.OfPoint(g.GetEndPoint(1))))
        elif n == 'PolyLine':
            pts = [tf.OfPoint(p) for p in g.GetCoordinates()]
            for a, b in zip(pts, pts[1:]):
                out.append(_seg(a, b))


def cad_segments(doc, view, layer=''):
    out = []
    opt = Options()
    opt.View = view
    for ii in FilteredElementCollector(doc, view.Id).OfClass(ImportInstance):
        try:
            _walk(ii.get_Geometry(opt), Transform.Identity, out, layer, doc)
        except Exception as ex:
            log('cad: ' + str(ex))
    return out


# ------------------------------------------------------------------ X boxes
def _merge_split(segs, tol):
    """an X drawn as 4 half lines (corner to middle) -> 2 full diagonals"""
    segs = [s for s in segs if math.hypot(s[1][0] - s[0][0], s[1][1] - s[0][1]) > tol]
    changed = True
    while changed:
        changed = False
        for i in range(len(segs)):
            a = segs[i]
            da = (a[1][0] - a[0][0], a[1][1] - a[0][1])
            la = math.hypot(*da)
            for j in range(i + 1, len(segs)):
                b = segs[j]
                db = (b[1][0] - b[0][0], b[1][1] - b[0][1])
                lb = math.hypot(*db)
                if abs(da[0] * db[1] - da[1] * db[0]) > 0.01 * la * lb:
                    continue
                for pa in (0, 1):
                    for pb in (0, 1):
                        if math.hypot(a[pa][0] - b[pb][0], a[pa][1] - b[pb][1]) <= tol:
                            segs[i] = (a[1 - pa], b[1 - pb])
                            del segs[j]
                            changed = True
                            break
                    if changed:
                        break
                if changed:
                    break
            if changed:
                break
    return segs


def x_boxes(segs, min_mm=150.0, tol_mm=25.0):
    """two lines of equal length crossing at their middles -> box corners [(x, y) * 4] (feet)"""
    tol = tol_mm * MMF
    segs = _merge_split(segs, tol)
    info = []
    for p, q in segs:
        L = math.hypot(q[0] - p[0], q[1] - p[1])
        if L >= min_mm * MMF:
            info.append((p, q, L, ((p[0] + q[0]) / 2.0, (p[1] + q[1]) / 2.0)))
    info.sort(key=lambda s: (round(s[3][0] / tol), round(s[3][1] / tol)))
    out, used = [], set()
    for i in range(len(info)):
        if i in used:
            continue
        p1, q1, L1, m1 = info[i]
        for j in range(i + 1, len(info)):
            if j in used:
                continue
            p2, q2, L2, m2 = info[j]
            if abs(L1 - L2) > max(tol, 0.02 * L1) or math.hypot(m1[0] - m2[0], m1[1] - m2[1]) > tol:
                continue
            d1 = ((q1[0] - p1[0]) / L1, (q1[1] - p1[1]) / L1)
            d2 = ((q2[0] - p2[0]) / L2, (q2[1] - p2[1]) / L2)
            if abs(d1[0] * d2[1] - d1[1] * d2[0]) < 0.2:
                continue
            used.update((i, j))
            out.append([p1, p2, q1, q2])                  # around the box
            break
    uniq = []
    for b in out:                                         # same X in Revit and CAD: once
        c = (sum(p[0] for p in b) / 4.0, sum(p[1] for p in b) / 4.0)
        if all(math.hypot(c[0] - u[1][0], c[1] - u[1][1]) > tol for u in uniq):
            uniq.append((b, c))
    return [b for b, c in uniq]


# ------------------------------------------------------------------ Revit
try:
    class _Cap(IFailuresPreprocessor):
        __namespace__ = 'B15_SHAFTS'

        def PreprocessFailures(self, fa):
            for f in fa.GetFailureMessages():
                try:
                    if f.GetSeverity() == FailureSeverity.Warning:
                        fa.DeleteWarning(f)
                except Exception:
                    pass
            return FailureProcessingResult.Continue
except Exception:
    _Cap = None


def in_tx(doc, name, fn):
    t = Transaction(doc, name)
    if _Cap is not None:
        try:
            o = t.GetFailureHandlingOptions()
            o.SetFailuresPreprocessor(_Cap())
            t.SetFailureHandlingOptions(o)
        except Exception:
            pass
    t.Start()
    try:
        r = fn()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    t.Commit()
    return r


def _setp(e, bip, val):
    try:
        p = e.get_Parameter(bip)
        if p is not None and not p.IsReadOnly:
            p.Set(val)
            return True
    except Exception:
        pass
    return False


def existing_shaft(doc, box, tol_mm=30.0):
    tol = tol_mm * MMF
    xs, ys = [p[0] for p in box], [p[1] for p in box]
    for o in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_ShaftOpening).WhereElementIsNotElementType():
        try:
            bb = o.get_BoundingBox(None)
            if abs(bb.Min.X - min(xs)) < tol and abs(bb.Max.X - max(xs)) < tol and \
                    abs(bb.Min.Y - min(ys)) < tol and abs(bb.Max.Y - max(ys)) < tol:
                return o
        except Exception:
            pass
    return None


def set_height(op, base, base_off, top, top_off, height):
    _setp(op, BuiltInParameter.WALL_BASE_CONSTRAINT, base.Id)
    _setp(op, BuiltInParameter.WALL_BASE_OFFSET, base_off * MMF)
    if top is not None:
        _setp(op, BuiltInParameter.WALL_HEIGHT_TYPE, top.Id)
        _setp(op, BuiltInParameter.WALL_TOP_OFFSET, top_off * MMF)
    else:
        _setp(op, BuiltInParameter.WALL_HEIGHT_TYPE, ElementId.InvalidElementId)
        _setp(op, BuiltInParameter.WALL_USER_HEIGHT_PARAM, height * MMF)


def shaft_range(doc, op):
    """(bottom, top) elevation in feet of a shaft opening"""
    bb = op.get_BoundingBox(None)
    return bb.Min.Z, bb.Max.Z


def x_style(doc):
    cat = doc.Settings.Categories.get_Item(BuiltInCategory.OST_Lines)
    sub = None
    for c in cat.SubCategories:
        if c.Name == STYLE:
            sub = c
            break
    if sub is None:
        sub = doc.Settings.Categories.NewSubcategory(cat, STYLE)
        try:
            sub.LineColor = Color(255, 0, 0)
        except Exception:
            pass
    return sub.GetGraphicsStyle(GraphicsStyleType.Projection)


def draw_x(doc, view, box, gs):
    z = 0.0
    pts = [XYZ(p[0], p[1], z) for p in box]
    for a, b in ((0, 1), (1, 2), (2, 3), (3, 0), (0, 2), (1, 3)):
        dc = doc.Create.NewDetailCurve(view, Line.CreateBound(pts[a], pts[b]))
        dc.LineStyle = gs


def run(doc, uidoc, source='AUTO', style='', base_name='', base_off=-300.0, top_name='', top_off=0.0,
        height=3000.0, symbol=True, make=True):
    view = plan_view(doc, uidoc)
    if view is None:
        raise Exception('Open the floor plan with the shaft boxes first.')
    src = (source or 'AUTO').strip().upper()[:1]
    segs, how = [], []
    if src in ('A', 'R'):
        r = revit_segments(doc, view, style)
        segs += r
        how.append('{0} Revit lines'.format(len(r)))
    if src in ('A', 'C'):
        c = cad_segments(doc, view, style)
        segs += c
        how.append('{0} CAD lines'.format(len(c)))
    boxes = x_boxes(segs)
    base = find_level(doc, base_name) or (view.GenLevel if view.GenLevel is not None else levels_of(doc)[0])
    top = find_level(doc, top_name)
    if top is not None and top.Elevation + top_off * MMF <= base.Elevation + base_off * MMF:
        raise Exception('Top level "{0}" is not above the base "{1}"'.format(top.Name, base.Name))
    hdesc = 'to "{0}" {1:+.0f} mm'.format(top.Name, float(top_off)) if top is not None else 'height {0:.0f} mm'.format(float(height))
    out = ['{0} X box(es) found in "{1}" ({2})'.format(len(boxes), view.Name, ', '.join(how))]
    if not make:
        out.insert(0, 'ONLY COUNT (Make it = False): nothing built')
        return out
    st = {'new': 0, 'upd': 0, 'fail': [], 'views': set(), 'ops': []}

    def work():
        for b in boxes:
            try:
                op = existing_shaft(doc, b)
                if op is None:
                    ca = CurveArray()
                    pts = [XYZ(p[0], p[1], base.Elevation) for p in b]
                    for i in range(4):
                        ca.Append(Line.CreateBound(pts[i], pts[(i + 1) % 4]))
                    op = doc.Create.NewOpening(base, top if top is not None else base, ca)
                    st['new'] += 1
                else:
                    st['upd'] += 1
                set_height(op, base, base_off, top, top_off, height)
                st['ops'].append((op, b))
            except Exception as ex:
                st['fail'].append((str(ex).splitlines() or ['?'])[0][:100])
        if not symbol:
            return
        gs = x_style(doc)
        old = []
        for e in FilteredElementCollector(doc).OfClass(CurveElement):     # old X symbols go (list first, then delete)
            try:
                if e.LineStyle is not None and e.LineStyle.Name == STYLE:
                    old.append(e.Id)
            except Exception:
                pass
        for i in old:
            try:
                doc.Delete(i)
            except Exception:
                pass
        doc.Regenerate()
        plans = [v for v in FilteredElementCollector(doc).OfClass(ViewPlan)
                 if not v.IsTemplate and v.ViewType == ViewType.FloorPlan and v.GenLevel is not None]
        for op, b in st['ops']:
            try:
                z0, z1 = shaft_range(doc, op)
            except Exception:
                continue
            for v in plans:
                ze = v.GenLevel.Elevation
                if z0 - 1e-6 <= ze <= z1 + 1e-6:
                    try:
                        draw_x(doc, v, b, gs)
                        st['views'].add(v.Name)
                    except Exception as ex:
                        log('x in {0}: {1}'.format(v.Name, ex))

    in_tx(doc, 'B15 Shaft openings', work)
    out.append('Shaft openings: {0} new, {1} updated - base "{2}" {3:+.0f} mm, {4}'.format(
        st['new'], st['upd'], base.Name, float(base_off), hdesc))
    if symbol:
        out.append('X symbol lines ("{0}") in {1} plan(s): {2}'.format(STYLE, len(st['views']), ', '.join(sorted(st['views']))[:400]))
    if not boxes:
        out.append('CHECK no X found: each shaft needs two lines corner to corner (Revit lines, or CAD lines in this plan)')
    for f_ in st['fail'][:6]:
        out.append('CHECK ' + f_)
    out.append('Run again with another height = same shafts updated (no doubles)')
    log('\n'.join(out))
    return out
