# -*- coding: utf-8 -*-
# =====================================================================
#  B20 DOORS + WINDOWS CLEAR OF COLUMNS   (Revit 2026)   v1
#  Finds doors / windows whose opening (width + clearance) clashes with a column standing in the same wall at the same
#  height, and slides them along their wall to the nearest free place:
#    clear of every column (structural + architectural, any family), of the other openings in that wall and of the
#    wall ends, and not further than the max shift.  No free place -> not moved, listed as CHECK.
#  SCOPE  VIEW = doors / windows visible in the open plan,  ALL = the whole model.
#  Run again = nothing moves once it is clean.  One undo.  PREVIEW (make = False) lists the clashes, moves nothing.
#  Runs in pyRevit (IronPython 2.7) and Dynamo CPython3.
# =====================================================================
import math, os

import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *                           # noqa

MMF = 1.0 / 304.8
LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'B20_openings_log.txt')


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


def opening_width(fi):
    for bip in (BuiltInParameter.DOOR_WIDTH, BuiltInParameter.WINDOW_WIDTH, BuiltInParameter.FAMILY_WIDTH_PARAM,
                BuiltInParameter.FAMILY_ROUGH_WIDTH_PARAM):
        for src in (fi, fi.Symbol):
            try:
                p = src.get_Parameter(bip)
                if p is not None and p.AsDouble() > 0:
                    return p.AsDouble() / MMF
            except Exception:
                pass
    for nm in ('Rough Width', 'Width'):
        for src in (fi, fi.Symbol):
            try:
                p = src.LookupParameter(nm)
                if p is not None and p.AsDouble() > 0:
                    return p.AsDouble() / MMF
            except Exception:
                pass
    return 900.0


def label(fi):
    try:
        m = fi.get_Parameter(BuiltInParameter.ALL_MODEL_MARK).AsString()
    except Exception:
        m = ''
    try:
        lv = fi.Document.GetElement(fi.LevelId).Name
    except Exception:
        lv = ''
    kind = 'Door' if fi.Category is not None and idv(fi.Category.Id) == int(BuiltInCategory.OST_Doors) else 'Window'
    return '{0} {1}{2}'.format(kind, m or '#' + str(idv(fi.Id)), ' ({0})'.format(lv) if lv else '')


def columns(doc):
    """[(xmin, ymin, xmax, ymax, zmin, zmax)] mm of every column (structural + architectural)"""
    out = []
    for bic in (BuiltInCategory.OST_StructuralColumns, BuiltInCategory.OST_Columns):
        for e in FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType():
            try:
                bb = e.get_BoundingBox(None)
                if bb is not None:
                    out.append((bb.Min.X / MMF, bb.Min.Y / MMF, bb.Max.X / MMF, bb.Max.Y / MMF, bb.Min.Z / MMF, bb.Max.Z / MMF))
            except Exception:
                pass
    return out


def _merge(iv):
    iv = sorted(iv)
    out = []
    for a, b in iv:
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def wall_frame(w):
    c = w.Location.Curve
    if tname(c) != 'Line':
        return None
    a, b = c.GetEndPoint(0), c.GetEndPoint(1)
    a2, b2 = (a.X / MMF, a.Y / MMF), (b.X / MMF, b.Y / MMF)
    L = math.hypot(b2[0] - a2[0], b2[1] - a2[1])
    if L < 1.0:
        return None
    d = ((b2[0] - a2[0]) / L, (b2[1] - a2[1]) / L)
    return a2, d, L, w.Width / MMF


def blocked_on_wall(fr, cols, z0, z1):
    """intervals along the wall (mm) taken by columns standing in it between heights z0..z1"""
    a, d, L, t = fr
    nrm = (-d[1], d[0])
    out = []
    for x0, y0, x1, y1, c0, c1 in cols:
        if c1 <= z0 + 1 or c0 >= z1 - 1:
            continue
        corners = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
        ts = [(p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1] for p in corners]
        ns = [(p[0] - a[0]) * nrm[0] + (p[1] - a[1]) * nrm[1] for p in corners]
        if min(ns) > t / 2.0 + 25 or max(ns) < -t / 2.0 - 25:      # not in this wall
            continue
        if max(ts) < -t or min(ts) > L + t:
            continue
        out.append((min(ts), max(ts)))
    return out


def free_spot(t0, half, blocked, lo, hi, max_shift):
    """nearest centre position to t0 where [c-half, c+half] misses every blocked interval, inside [lo, hi]"""
    bad = _merge([(a - half, b + half) for a, b in blocked])
    def ok(c):
        return lo - 1e-6 <= c <= hi + 1e-6 and all(not (a + 1e-6 < c < b - 1e-6) for a, b in bad)
    if ok(t0):
        return t0
    cands = [lo, hi] + [x for a, b in bad for x in (a, b)]
    cands = sorted([c for c in cands if ok(c) and abs(c - t0) <= max_shift + 1e-6], key=lambda c: abs(c - t0))
    return cands[0] if cands else None


def run(doc, uidoc, scope='VIEW', clearance=100.0, max_shift=1200.0, doors=True, windows=True, make=True):
    clearance, max_shift = float(clearance or 0.0), float(max_shift or 1200.0)
    view = open_view(doc, uidoc)
    use_view = str(scope or 'VIEW').strip().upper().startswith('V') and view is not None
    cats = []
    if doors:
        cats.append(BuiltInCategory.OST_Doors)
    if windows:
        cats.append(BuiltInCategory.OST_Windows)
    if not cats:
        raise Exception('Pick doors and / or windows.')
    inserts = []
    for bic in cats:
        col = FilteredElementCollector(doc, view.Id) if use_view else FilteredElementCollector(doc)
        for fi in col.OfCategory(bic).WhereElementIsNotElementType():
            if tname(fi) == 'FamilyInstance' and fi.Host is not None and tname(fi.Host) == 'Wall':
                inserts.append(fi)
    cols = columns(doc)
    out = ['{0} door(s) / window(s) checked in {1} against {2} column(s)'.format(
        len(inserts), '"{0}"'.format(view.Name) if use_view else 'the whole model', len(cols))]
    by_wall = {}
    for fi in inserts:
        by_wall.setdefault(idv(fi.Host.Id), []).append(fi)
    plan, clash, stuck = [], 0, []
    for wid, group in by_wall.items():
        w = group[0].Host
        fr = wall_frame(w)
        if fr is None:
            continue
        a, d, L, t = fr
        info = []
        for fi in group:
            try:
                lp = fi.Location.Point
                bb = fi.get_BoundingBox(None)
                info.append([fi, (lp.X / MMF - a[0]) * d[0] + (lp.Y / MMF - a[1]) * d[1], opening_width(fi),
                             bb.Min.Z / MMF if bb else 0.0, bb.Max.Z / MMF if bb else 1e9])
            except Exception as ex:
                log('insert: ' + str(ex))
        for k, (fi, t0, wd, z0, z1) in enumerate(info):
            colb = blocked_on_wall(fr, cols, z0, z1)
            half = wd / 2.0 + clearance
            hit = any(a_ - half < t0 < b_ + half for a_, b_ in colb)
            if not hit:
                continue
            clash += 1
            others = [(o[1] - o[2] / 2.0 - clearance, o[1] + o[2] / 2.0 + clearance) for j, o in enumerate(info) if j != k]
            c = free_spot(t0, half, colb + others, half, L - half, max_shift)
            if c is None:
                stuck.append(label(fi))
                continue
            plan.append((fi, c - t0, d))
            info[k][1] = c                                  # later openings in this wall see the new place
    out.append('  {0} clash(es) with a column'.format(clash))
    if not make:
        out.insert(0, 'PREVIEW (RUN = False): nothing moved')
        for fi, dt, d in plan:
            out.append('  would move {0} by {1:+.0f} mm'.format(label(fi), dt))
    else:
        moved = []

        def work():
            for fi, dt, d in plan:
                try:
                    fi.Location.Move(XYZ(d[0] * dt * MMF, d[1] * dt * MMF, 0))
                    moved.append('  moved {0} by {1:+.0f} mm'.format(label(fi), dt))
                except Exception as ex:
                    stuck.append('{0} ({1})'.format(label(fi), str(ex).splitlines()[0][:60]))
        t = Transaction(doc, 'B20 Doors + windows clear of columns')
        t.Start()
        try:
            work()
        except Exception:
            t.RollBack()
            raise
        t.Commit()
        out.insert(0, 'Doors + windows moved clear of columns: {0}'.format(len(moved)))
        out += moved[:25]
        if len(moved) > 25:
            out.append('  ... and {0} more'.format(len(moved) - 25))
    for s in stuck[:15]:
        out.append('CHECK no room to move {0} (within {1:.0f} mm) - move the column or the opening by hand'.format(s, max_shift))
    if not clash:
        out.append('All clear - no door or window touches a column.')
    log('\n'.join(out))
    return out
