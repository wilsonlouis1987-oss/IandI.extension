# -*- coding: utf-8 -*-
# =====================================================================
#  B21 LINTELS (HEADERS) + JAMB POSTS FOR DOORS AND WINDOWS   (Revit 2026)   v1
#  For every door / window in a straight wall:
#    LINTEL  concrete beam over the opening: width = wall thickness (or yours), depth (150), bearing into the wall each
#            side (150); its underside sits at the opening's head height
#    JAMBS   concrete post each side of the opening (width along the wall 150, thickness = wall), floor -> lintel underside;
#            a side that already has a column (B19 or any) gets none
#  SCOPE VIEW = openings in the open plan, ALL = whole model.  Rerun = its own lintels / jambs of those openings replaced.
#  One undo.  PREVIEW (make = False) counts, builds nothing.  Runs in pyRevit (IronPython 2.7) and Dynamo CPython3.
# =====================================================================
import math, os

import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *                           # noqa
from Autodesk.Revit.DB.Structure import StructuralType   # noqa

MMF = 1.0 / 304.8
LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'B21_lintels_log.txt')
TAG_L, TAG_J = 'B21 LINTEL', 'B21 JAMB'


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(str(msg) + '\n')
    except Exception:
        pass


def tname(o):
    try:
        return o.GetType().Name
    except Exception:
        return type(o).__name__


def idv(eid):
    try:
        return eid.Value
    except Exception:
        return eid.IntegerValue


def type_name(t):
    try:
        p = t.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM)
        if p is not None and p.AsString():
            return p.AsString()
    except Exception:
        pass
    try:
        return Element.Name.__get__(t)
    except Exception:
        return ''


def open_view(doc, uidoc):
    try:
        v = uidoc.ActiveView if uidoc is not None else doc.ActiveView
    except Exception:
        v = doc.ActiveView
    if v is not None and tname(v) == 'ViewPlan' and not v.IsTemplate:
        return v
    try:
        for uv in uidoc.GetOpenUIViews():
            ov = doc.GetElement(uv.ViewId)
            if ov is not None and tname(ov) == 'ViewPlan' and not ov.IsTemplate:
                return ov
    except Exception:
        pass
    return None


def _dbl(fi, bips, names):
    for src in (fi, fi.Symbol):
        for bip in bips:
            try:
                p = src.get_Parameter(bip)
                if p is not None and p.HasValue and p.AsDouble() > 0:
                    return p.AsDouble() / MMF
            except Exception:
                pass
        for nm in names:
            try:
                p = src.LookupParameter(nm)
                if p is not None and p.HasValue and p.AsDouble() > 0:
                    return p.AsDouble() / MMF
            except Exception:
                pass
    return None


def opening_width(fi):
    return _dbl(fi, (BuiltInParameter.DOOR_WIDTH, BuiltInParameter.WINDOW_WIDTH, BuiltInParameter.FAMILY_ROUGH_WIDTH_PARAM,
                     BuiltInParameter.FAMILY_WIDTH_PARAM), ('Rough Width', 'Width')) or 900.0


def head_height(fi, level):
    h = _dbl(fi, (BuiltInParameter.INSTANCE_HEAD_HEIGHT_PARAM,), ('Head Height',))
    if h:
        return h
    try:
        bb = fi.get_BoundingBox(None)
        return (bb.Max.Z - level.Elevation) / MMF
    except Exception:
        return 2100.0


def is_door(fi):
    try:
        return idv(fi.Category.Id) == int(BuiltInCategory.OST_Doors)
    except Exception:
        return False


def label(fi):
    try:
        m = fi.get_Parameter(BuiltInParameter.ALL_MODEL_MARK).AsString()
    except Exception:
        m = ''
    return '{0} {1}'.format('Door' if is_door(fi) else 'Window', m or '#' + str(idv(fi.Id)))


# ------------------------------------------------------------------ families + sized types
def pick_symbol(doc, bic, what):
    syms = [s for s in FilteredElementCollector(doc).OfCategory(bic).OfClass(FamilySymbol)]
    if not syms:
        raise Exception('No structural {0} family in this project - load one: Insert > Load Autodesk Family > Structural {1} > '
                        'Concrete > (M_)Concrete-Rectangular {2}'.format(what, 'Columns' if what == 'column' else 'Framing',
                                                                         'Column' if what == 'column' else 'Beam'))

    def score(s):
        fn = (s.Family.Name or '').upper()
        return (('CONCRETE' in fn) * 2 + ('RECT' in fn) * 2, fn)
    return sorted(syms, key=score, reverse=True)[0]


DIM_NAMES = {'column': (('b', 'h'), ('Width', 'Depth'), ('Width', 'Length')),
             'beam': (('b', 'h'), ('Width', 'Depth'), ('Width', 'Height'))}
_TYPES = {}


def sized_type(doc, base, what, b, h, prefix):
    name = '{0} {1:.0f}x{2:.0f}'.format(prefix, float(b), float(h))
    if name in _TYPES:
        return _TYPES[name]
    for s in base.Family.GetFamilySymbolIds():
        e = doc.GetElement(s)
        if type_name(e) == name:
            _TYPES[name] = e
            return e
    pair = None
    for pb, ph in DIM_NAMES[what]:
        if base.LookupParameter(pb) is not None and base.LookupParameter(ph) is not None:
            pair = (pb, ph)
            break
    if pair is None:
        _TYPES[name] = base
        return base
    t = base.Duplicate(name)
    for pn, v in zip(pair, (b, h)):
        p = t.LookupParameter(pn)
        if p is not None and not p.IsReadOnly:
            p.Set(v * MMF)
    if not t.IsActive:
        t.Activate()
    _TYPES[name] = t
    return t


# ------------------------------------------------------------------ Revit helpers
try:
    import uuid as _uuid

    class _Quiet(IFailuresPreprocessor):
        __namespace__ = 'B21_' + _uuid.uuid4().hex[:10]

        def PreprocessFailures(self, fa):
            try:
                for m in fa.GetFailureMessages():
                    if m.GetSeverity() == FailureSeverity.Warning:
                        fa.DeleteWarning(m)
            except Exception:
                pass
            return FailureProcessingResult.Continue
except Exception:
    _Quiet = None


def in_tx(doc, name, fn):
    t = Transaction(doc, name)
    if _Quiet is not None:
        try:
            o = t.GetFailureHandlingOptions()
            o.SetFailuresPreprocessor(_Quiet())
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


def _comment(e):
    try:
        p = e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
        return (p.AsString() or '') if p is not None else ''
    except Exception:
        return ''


def _setc(e, txt):
    try:
        e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(txt)
    except Exception:
        pass


def column_boxes(doc):
    """(xmin, ymin, xmax, ymax, zmin, zmax) mm of every column that is not a B21 jamb"""
    out = []
    for bic in (BuiltInCategory.OST_StructuralColumns, BuiltInCategory.OST_Columns):
        for e in FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType():
            if _comment(e).startswith(TAG_J):
                continue
            try:
                bb = e.get_BoundingBox(None)
                out.append((bb.Min.X / MMF, bb.Min.Y / MMF, bb.Max.X / MMF, bb.Max.Y / MMF, bb.Min.Z / MMF, bb.Max.Z / MMF))
            except Exception:
                pass
    return out


def column_there(boxes, p, z0, z1, r=60.0):
    for x0, y0, x1, y1, c0, c1 in boxes:
        if x0 - r <= p[0] <= x1 + r and y0 - r <= p[1] <= y1 + r and c1 > z0 + 1 and c0 < z1 - 1:
            return True
    return False


def run(doc, uidoc, scope='VIEW', doors=True, windows=True, depth=150.0, bearing=150.0, width=0.0, jambs='DOORS',
        jamb_w=150.0, make=True):
    depth, bearing, width, jamb_w = float(depth or 150), float(bearing or 0), float(width or 0), float(jamb_w or 150)
    jm = str(jambs or 'NONE').strip().upper()
    jamb_for = (lambda fi: False) if jm.startswith('N') else ((lambda fi: is_door(fi)) if jm.startswith('D') else (lambda fi: True))
    view = open_view(doc, uidoc)
    use_view = str(scope or 'VIEW').strip().upper().startswith('V') and view is not None
    cats = ([BuiltInCategory.OST_Doors] if doors else []) + ([BuiltInCategory.OST_Windows] if windows else [])
    if not cats:
        raise Exception('Pick doors and / or windows.')
    inserts = []
    for bic in cats:
        col = FilteredElementCollector(doc, view.Id) if use_view else FilteredElementCollector(doc)
        for fi in col.OfCategory(bic).WhereElementIsNotElementType():
            try:
                if tname(fi) == 'FamilyInstance' and fi.Host is not None and tname(fi.Host) == 'Wall' and \
                        tname(fi.Host.Location.Curve) == 'Line':
                    inserts.append(fi)
            except Exception:
                pass
    boxes = column_boxes(doc)
    plans = []                                            # (fi, level, a, b, z_line, lintel w, jamb points)
    for fi in inserts:
        try:
            w = fi.Host
            lvl = doc.GetElement(fi.LevelId)
            c = w.Location.Curve
            p0, p1 = c.GetEndPoint(0), c.GetEndPoint(1)
            d = ((p1.X - p0.X), (p1.Y - p0.Y))
            L = math.hypot(*d)
            d = (d[0] / L, d[1] / L)
            lp = fi.Location.Point
            cx, cy = lp.X / MMF, lp.Y / MMF
            wd = opening_width(fi)
            thk = w.Width / MMF
            hh = head_height(fi, lvl)
            half = wd / 2.0 + bearing
            a = (cx - d[0] * half, cy - d[1] * half)
            b = (cx + d[0] * half, cy + d[1] * half)
            z_top = lvl.Elevation / MMF + hh + depth
            js = []
            if jamb_for(fi):
                off = wd / 2.0 + jamb_w / 2.0
                z0, z1 = lvl.Elevation / MMF, lvl.Elevation / MMF + hh
                for sgn in (-1, 1):
                    q = (cx + sgn * d[0] * off, cy + sgn * d[1] * off)
                    if not column_there(boxes, q, z0, z1):
                        js.append(q)
            plans.append((fi, lvl, a, b, z_top, width if width > 0 else thk, hh, js, math.atan2(d[1], d[0]), thk))
        except Exception as ex:
            log('opening {0}: {1}'.format(idv(fi.Id), ex))
    nl, nj = len(plans), sum(len(p[7]) for p in plans)
    out = ['{0} door(s) / window(s) in {1}: {2} lintel(s) {3:.0f} deep, bearing {4:.0f} mm each side, {5} jamb post(s) '
           '{6:.0f} mm wide ({7})'.format(len(inserts), '"{0}"'.format(view.Name) if use_view else 'the whole model', nl,
                                          depth, bearing, nj, jamb_w,
                                          'no jambs' if jm.startswith('N') else ('doors only' if jm.startswith('D') else 'doors + windows'))]
    if not make:
        out.insert(0, 'PREVIEW (RUN = False): nothing built')
        log('\n'.join(out))
        return out
    st = {'l': 0, 'j': 0, 'del': 0, 'fail': []}
    ids = set(str(idv(p[0].Id)) for p in plans)
    tg = TransactionGroup(doc, 'B21 Lintels + jambs')
    tg.Start()
    try:
        def clean():
            old = []
            for bic in (BuiltInCategory.OST_StructuralFraming, BuiltInCategory.OST_StructuralColumns):
                for e in FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType():
                    c_ = _comment(e)
                    if (c_.startswith(TAG_L) or c_.startswith(TAG_J)) and c_.split('|')[-1] in ids:
                        old.append(e.Id)
            for i in old:
                try:
                    doc.Delete(i)
                    st['del'] += 1
                except Exception:
                    pass
        in_tx(doc, 'B21 remove old', clean)
        bsym = pick_symbol(doc, BuiltInCategory.OST_StructuralFraming, 'beam')
        csym = pick_symbol(doc, BuiltInCategory.OST_StructuralColumns, 'column') if nj else None

        def build():
            for fi, lvl, a, b, z_top, lw, hh, js, ang, thk in plans:
                key = str(idv(fi.Id))
                try:
                    sym = sized_type(doc, bsym, 'beam', lw, depth, 'B21 L')
                    if not sym.IsActive:
                        sym.Activate()
                    ln = Line.CreateBound(XYZ(a[0] * MMF, a[1] * MMF, z_top * MMF), XYZ(b[0] * MMF, b[1] * MMF, z_top * MMF))
                    bm = doc.Create.NewFamilyInstance(ln, sym, lvl, StructuralType.Beam)
                    _setc(bm, '{0}|{1}'.format(TAG_L, key))
                    st['l'] += 1
                except Exception as ex:
                    st['fail'].append('lintel {0}: {1}'.format(label(fi), str(ex).splitlines()[0][:80]))
                for q in js:
                    try:
                        sym = sized_type(doc, csym, 'column', thk, jamb_w, 'B21 J')
                        if not sym.IsActive:
                            sym.Activate()
                        col = doc.Create.NewFamilyInstance(XYZ(q[0] * MMF, q[1] * MMF, lvl.Elevation), sym, lvl,
                                                           StructuralType.Column)
                        for bip, val in ((BuiltInParameter.FAMILY_BASE_LEVEL_PARAM, lvl.Id),
                                         (BuiltInParameter.FAMILY_TOP_LEVEL_PARAM, lvl.Id)):
                            try:
                                col.get_Parameter(bip).Set(val)
                            except Exception:
                                pass
                        try:
                            col.get_Parameter(BuiltInParameter.FAMILY_BASE_LEVEL_OFFSET_PARAM).Set(0.0)
                            col.get_Parameter(BuiltInParameter.FAMILY_TOP_LEVEL_OFFSET_PARAM).Set(hh * MMF)
                        except Exception:
                            pass
                        rot = ang - math.pi / 2.0                 # h (jamb width) along the wall
                        if abs(math.sin(rot)) > 1e-6:
                            ax = Line.CreateBound(XYZ(q[0] * MMF, q[1] * MMF, lvl.Elevation),
                                                  XYZ(q[0] * MMF, q[1] * MMF, lvl.Elevation + 1))
                            ElementTransformUtils.RotateElement(doc, col.Id, ax, rot)
                        _setc(col, '{0}|{1}'.format(TAG_J, key))
                        st['j'] += 1
                    except Exception as ex:
                        st['fail'].append('jamb {0}: {1}'.format(label(fi), str(ex).splitlines()[0][:80]))
        in_tx(doc, 'B21 place', build)
    except Exception:
        tg.RollBack()
        raise
    tg.Assimilate()
    out.insert(0, 'Built: {0} lintel(s) + {1} jamb post(s); {2} old B21 element(s) replaced'.format(st['l'], st['j'], st['del']))
    for f_ in st['fail'][:8]:
        out.append('FAILED ' + f_)
    out.append('Run again = replaced (no doubles).  Ctrl+Z undoes the whole run.')
    log('\n'.join(out))
    return out
