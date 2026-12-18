# -*- coding: utf-8 -*-
# =====================================================================
#  B19 COLUMNS + BEAMS FROM THE PLAN   (Revit 2026)   v1
#  Studies the open floor plan and places a structural frame:
#    GRIDS  a column at every grid crossing, beams along every grid line between its columns
#    WALLS  columns at wall corners / T / X junctions / wall ends + extra ones so no span is longer than the max,
#           kept out of door and window openings; beams along each wall between its columns
#    AUTO   GRIDS when 2+ crossing grids are in the plan, else WALLS
#  Columns: this level -> next level (or the top level you give), turned to the wall.  Beams: at the top level,
#  centred on the column line, so Revit joins them to the columns.  LEVELS = ALL repeats every storey above.
#  Checks: span report, beam depth >= span / 12 warning.  Rerun = its own columns + beams replaced.  One undo.
#  PREVIEW (make = False) studies + counts, builds nothing.  Runs in pyRevit (IronPython 2.7) and Dynamo CPython3.
# =====================================================================
import math, os

import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *                           # noqa
from Autodesk.Revit.DB.Structure import StructuralType   # noqa

MMF = 1.0 / 304.8
LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'B19_columns_log.txt')
TAG_C, TAG_B = 'B19 COL', 'B19 BEAM'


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


def plan_view(doc, uidoc):
    try:
        v = uidoc.ActiveView if uidoc is not None else doc.ActiveView
    except Exception:
        v = doc.ActiveView
    if v is not None and tname(v) == 'ViewPlan' and not v.IsTemplate and v.GenLevel is not None:
        return v
    try:
        for uv in uidoc.GetOpenUIViews():
            ov = doc.GetElement(uv.ViewId)
            if ov is not None and tname(ov) == 'ViewPlan' and not ov.IsTemplate and ov.GenLevel is not None:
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


def size_of(txt, default):
    """'230x450' / '230 X 450' / '300' -> (b, h) mm"""
    t = str(txt or '').strip().lower().replace('mm', '').replace('*', 'x').replace(' ', '')
    if not t:
        return default
    p = [x for x in t.split('x') if x]
    try:
        if len(p) == 1:
            return (float(p[0]), float(p[0]))
        return (float(p[0]), float(p[1]))
    except Exception:
        raise Exception('Size "{0}" - type it like 230x450 (mm)'.format(txt))


# ------------------------------------------------------------------ 2D helpers (mm)
def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _cluster(pts, tol):
    out = []
    for p in pts:
        for i, q in enumerate(out):
            if _d(p, q) <= tol:
                out[i] = ((q[0] + p[0]) / 2.0, (q[1] + p[1]) / 2.0)
                break
        else:
            out.append(p)
    return out


def _seg_x(a, b, c, d):
    """intersection point of segments ab, cd (mm) or None"""
    r = (b[0] - a[0], b[1] - a[1])
    s = (d[0] - c[0], d[1] - c[1])
    den = r[0] * s[1] - r[1] * s[0]
    if abs(den) < 1e-9:
        return None
    t = ((c[0] - a[0]) * s[1] - (c[1] - a[1]) * s[0]) / den
    u = ((c[0] - a[0]) * r[1] - (c[1] - a[1]) * r[0]) / den
    if -1e-6 <= t <= 1 + 1e-6 and -1e-6 <= u <= 1 + 1e-6:
        return (a[0] + t * r[0], a[1] + t * r[1])
    return None


# ------------------------------------------------------------------ study: grids
def grid_lines(doc, view):
    out = []
    for g in FilteredElementCollector(doc, view.Id).OfClass(Grid):
        try:
            c = g.Curve
            if tname(c) == 'Line':
                p, q = c.GetEndPoint(0), c.GetEndPoint(1)
                out.append((g.Name, (p.X / MMF, p.Y / MMF), (q.X / MMF, q.Y / MMF)))
        except Exception:
            pass
    return out


def grid_crossings(grids):
    pts = []
    for i in range(len(grids)):
        for j in range(i + 1, len(grids)):
            x = _seg_x(grids[i][1], grids[i][2], grids[j][1], grids[j][2])
            if x is not None:
                pts.append(x)
    return _cluster(pts, 50.0)


def _on_grid(a, b, pts):
    L = _d(a, b)
    d = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
    return d, sorted([((p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1], p) for p in pts
                      if abs((p[0] - a[0]) * d[1] - (p[1] - a[1]) * d[0]) < 50.0], key=lambda x: x[0])


def grid_max_gap(grids):
    """longest distance between neighbouring crossings on any grid (mm)"""
    pts, gap = grid_crossings(grids), 0.0
    for name, a, b in grids:
        d, mine = _on_grid(a, b, pts)
        for k in range(len(mine) - 1):
            gap = max(gap, mine[k + 1][0] - mine[k][0])
    return gap


def study_grids(grids, max_span=0.0):
    """columns at grid crossings + extra ones along a grid line where the span is longer than max_span;
    beams between neighbouring columns on each grid"""
    pts = grid_crossings(grids)
    cross = len(pts)
    extra, lines = [], []
    for name, a, b in grids:
        d, mine = _on_grid(a, b, pts)
        seq = []
        for k in range(len(mine)):
            if k and max_span > 0:
                t0, t1 = mine[k - 1][0], mine[k][0]
                n = int(math.ceil((t1 - t0) / max_span - 1e-6))
                for m in range(1, n):
                    t = t0 + (t1 - t0) * m / n
                    q = (a[0] + d[0] * t, a[1] + d[1] * t)
                    extra.append(q)
                    seq.append(q)
            seq.append(mine[k][1])
        lines.append(seq)
    allp = pts + extra
    cols = [(p, 0.0) for p in allp]
    beams = []
    for seq in lines:
        for k in range(len(seq) - 1):
            beams.append((seq[k], seq[k + 1]))
    return cols, beams, 'grids {0} -> {1} crossings{2}'.format(
        len(grids), cross, ' + {0} along long grid spans'.format(len(extra)) if extra else '')


# ------------------------------------------------------------------ study: walls
def wall_thk(w):
    try:
        return w.Width / MMF
    except Exception:
        try:
            return w.WallType.Width / MMF
        except Exception:
            return 0.0


def opening_width(fi):
    for bip in (BuiltInParameter.DOOR_WIDTH, BuiltInParameter.WINDOW_WIDTH, BuiltInParameter.FAMILY_WIDTH_PARAM):
        for src in (fi, fi.Symbol):
            try:
                p = src.get_Parameter(bip)
                if p is not None and p.AsDouble() > 0:
                    return p.AsDouble() / MMF
            except Exception:
                pass
    for nm in ('Width', 'Rough Width'):
        for src in (fi, fi.Symbol):
            try:
                p = src.LookupParameter(nm)
                if p is not None and p.AsDouble() > 0:
                    return p.AsDouble() / MMF
            except Exception:
                pass
    return 900.0


def plan_walls(doc, view, min_thk):
    lvl = view.GenLevel
    out, thin = [], 0
    for w in FilteredElementCollector(doc, view.Id).OfClass(Wall):
        try:
            if str(w.WallType.Kind) not in ('Basic', '0') and w.WallType.Kind != WallKind.Basic:
                continue
            p = w.get_Parameter(BuiltInParameter.WALL_BASE_CONSTRAINT)
            if p is not None and idv(p.AsElementId()) != idv(lvl.Id):
                continue
            c = w.Location.Curve
            if tname(c) != 'Line':
                continue
            t = wall_thk(w)
            if t + 0.5 < min_thk:
                thin += 1
                continue
            a, b = c.GetEndPoint(0), c.GetEndPoint(1)
            out.append({'w': w, 'a': (a.X / MMF, a.Y / MMF), 'b': (b.X / MMF, b.Y / MMF), 't': t})
        except Exception as ex:
            log('wall: ' + str(ex))
    return out, thin


def wall_openings(doc, wl):
    """(param along the wall mm, width mm) of doors / windows hosted in the wall"""
    out = []
    a, b = wl['a'], wl['b']
    L = _d(a, b)
    d = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
    try:
        ids = wl['w'].FindInserts(True, False, False, False)
    except Exception:
        ids = []
    for i in ids:
        fi = doc.GetElement(i)
        try:
            lp = fi.Location.Point
            t0 = (lp.X / MMF - a[0]) * d[0] + (lp.Y / MMF - a[1]) * d[1]
            out.append((t0, opening_width(fi)))
        except Exception:
            pass
    return out


def study_walls(doc, walls, max_span, col_size, avoid):
    """columns at wall nodes + span splits, kept out of openings; beams along walls"""
    tol = max(300.0, max([w['t'] for w in walls] or [0]) * 1.2)
    raw = []
    for w in walls:
        raw += [w['a'], w['b']]
    for i in range(len(walls)):
        for j in range(i + 1, len(walls)):
            x = _seg_x(walls[i]['a'], walls[i]['b'], walls[j]['a'], walls[j]['b'])
            if x is not None:
                raw.append(x)
    nodes = _cluster(raw, tol)
    cols, beams, half = {}, [], max(col_size) / 2.0 + 100.0     # + 100 mm clear of door / window frames
    moved = 0
    for w in walls:
        a, b = w['a'], w['b']
        L = _d(a, b)
        if L < 1.0:
            continue
        d = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        ang = math.atan2(d[1], d[0])
        ts = sorted(set(round(max(0.0, min(L, (p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1])), 1) for p in nodes
                        if abs((p[0] - a[0]) * d[1] - (p[1] - a[1]) * d[0]) <= tol and
                        -tol <= (p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1] <= L + tol))
        if not ts or ts[0] > tol:
            ts.insert(0, 0.0)
        if ts[-1] < L - tol:
            ts.append(L)
        full = [ts[0]]
        for k in range(1, len(ts)):                        # split long spans evenly
            gap = ts[k] - ts[k - 1]
            n = int(math.ceil(gap / max_span - 1e-6)) if max_span > 0 else 1
            for m in range(1, n):
                full.append(ts[k - 1] + gap * m / n)
            full.append(ts[k])
        if avoid:                                          # keep columns out of door / window openings
            ops = wall_openings(doc, w)
            fixed = []
            for t in full:
                for t0, wd in ops:
                    if abs(t - t0) < wd / 2.0 + half:
                        lo, hi = t0 - wd / 2.0 - half, t0 + wd / 2.0 + half
                        t = lo if (abs(t - lo) <= abs(t - hi) and lo >= 0) or hi > L else hi
                        moved += 1
                fixed.append(max(0.0, min(L, t)))
            full = sorted(set(round(t, 1) for t in fixed))
        pts = [(a[0] + d[0] * t, a[1] + d[1] * t) for t in full]
        snapped = []
        for p in pts:
            key = None
            for q in cols:
                if _d(p, q) <= tol * 0.6:
                    key = q
                    break
            if key is None:
                cols[p] = ang
                key = p
            snapped.append(key)
        for k in range(len(snapped) - 1):
            if _d(snapped[k], snapped[k + 1]) > 300.0:
                beams.append((snapped[k], snapped[k + 1]))
    info = 'walls {0} -> {1} nodes, {2} columns{3}'.format(len(walls), len(nodes), len(cols),
                                                           ', {0} moved out of openings'.format(moved) if moved else '')
    return [(p, a) for p, a in cols.items()], beams, info


def _seg_dist(p, a, b):
    L2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
    if L2 < 1e-9:
        return _d(p, a)
    t = max(0.0, min(1.0, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L2))
    return _d(p, (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))


def inside_building(doc, level, p, walls):
    """on / near a wall, or inside a room of this level"""
    for w in walls:
        if _seg_dist(p, w['a'], w['b']) <= max(600.0, w['t']):
            return True
    try:
        r = doc.GetRoomAtPoint(XYZ(p[0] * MMF, p[1] * MMF, level.Elevation + 1.0))
        return r is not None
    except Exception:
        return False


def existing_columns(doc, level):
    """plan points (mm) of columns already on this level that are not B19's own"""
    out = []
    for bic in (BuiltInCategory.OST_StructuralColumns, BuiltInCategory.OST_Columns):
        for e in FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType():
            try:
                if _comment(e).startswith(TAG_C):
                    continue
                if idv(e.LevelId) != idv(level.Id):
                    p = e.get_Parameter(BuiltInParameter.FAMILY_BASE_LEVEL_PARAM)
                    if p is None or idv(p.AsElementId()) != idv(level.Id):
                        continue
                lp = e.Location.Point
                out.append((lp.X / MMF, lp.Y / MMF))
            except Exception:
                pass
    return out


# ------------------------------------------------------------------ families + types
def _symbols(doc, bic):
    return [s for s in FilteredElementCollector(doc).OfCategory(bic).OfClass(FamilySymbol)]


def pick_symbol(doc, bic, what):
    syms = _symbols(doc, bic)
    if not syms:
        raise Exception('No {0} family in this project - load one: Insert > Load Autodesk Family > Structural {1} > '
                        'Concrete > (M_)Concrete-Rectangular {2}'.format(what, 'Columns' if what == 'column' else 'Framing',
                                                                         'Column' if what == 'column' else 'Beam'))

    def score(s):
        fn = (s.Family.Name or '').upper()
        return (('CONCRETE' in fn) * 2 + ('RECT' in fn) * 2 + ('B19' in type_name(s).upper()), fn)
    return sorted(syms, key=score, reverse=True)[0]


DIM_NAMES = {'column': (('b', 'h'), ('Width', 'Depth'), ('Width', 'Length')),
             'beam': (('b', 'h'), ('Width', 'Depth'), ('Width', 'Height'))}


def sized_type(doc, base, what, size):
    """a type 'B19 <what> BxH' of the base family with b x h set (or the base when the family has no size params)"""
    b, h = size
    name = 'B19 {0} {1:.0f}x{2:.0f}'.format('C' if what == 'column' else 'B', float(b), float(h))
    for s in base.Family.GetFamilySymbolIds():
        e = doc.GetElement(s)
        if type_name(e) == name:
            return e, name
    pair = None
    for pb, ph in DIM_NAMES[what]:
        if base.LookupParameter(pb) is not None and base.LookupParameter(ph) is not None:
            pair = (pb, ph)
            break
    if pair is None:
        return base, type_name(base) + ' (family has no b x h - size as loaded)'
    t = base.Duplicate(name)
    for pn, v in zip(pair, (b, h)):
        p = t.LookupParameter(pn)
        if p is not None and not p.IsReadOnly:
            p.Set(v * MMF)
    return t, name


# ------------------------------------------------------------------ Revit
try:
    import uuid as _uuid

    class _Quiet(IFailuresPreprocessor):
        __namespace__ = 'B19_' + _uuid.uuid4().hex[:10]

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


def old_frame(doc, level_names):
    """own columns / beams of these storeys (by Comments)"""
    out = []
    for bic in (BuiltInCategory.OST_StructuralColumns, BuiltInCategory.OST_StructuralFraming):
        for e in FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType():
            c = _comment(e)
            if (c.startswith(TAG_C) or c.startswith(TAG_B)) and c.split('|')[-1] in level_names:
                out.append(e.Id)
    return out


def place_column(doc, sym, p, ang, base, top, tag):
    fi = doc.Create.NewFamilyInstance(XYZ(p[0] * MMF, p[1] * MMF, base.Elevation), sym, base, StructuralType.Column)
    for bip, val in ((BuiltInParameter.FAMILY_BASE_LEVEL_PARAM, base.Id), (BuiltInParameter.FAMILY_TOP_LEVEL_PARAM, top.Id)):
        try:
            fi.get_Parameter(bip).Set(val)
        except Exception:
            pass
    for bip in (BuiltInParameter.FAMILY_BASE_LEVEL_OFFSET_PARAM, BuiltInParameter.FAMILY_TOP_LEVEL_OFFSET_PARAM):
        try:
            fi.get_Parameter(bip).Set(0.0)
        except Exception:
            pass
    rot = ang - math.pi / 2.0                              # family depth (h, local Y) along the wall
    if abs(math.sin(rot)) > 1e-6:
        ax = Line.CreateBound(XYZ(p[0] * MMF, p[1] * MMF, base.Elevation), XYZ(p[0] * MMF, p[1] * MMF, base.Elevation + 1))
        ElementTransformUtils.RotateElement(doc, fi.Id, ax, rot)
    _setc(fi, tag)
    return fi


def place_beam(doc, sym, a, b, top, tag):
    z = top.Elevation
    ln = Line.CreateBound(XYZ(a[0] * MMF, a[1] * MMF, z), XYZ(b[0] * MMF, b[1] * MMF, z))
    fi = doc.Create.NewFamilyInstance(ln, sym, top, StructuralType.Beam)
    _setc(fi, tag)
    return fi


def run(doc, uidoc, source='AUTO', min_thk=200.0, max_span=4500.0, col_size='230x450', beam_size='230x450',
        top_name='', levels='CURRENT', beams_on=True, avoid=True, make=True):
    view = plan_view(doc, uidoc)
    if view is None:
        raise Exception('Open a floor plan first.')
    base0 = view.GenLevel
    csz, bsz = size_of(col_size, (230.0, 450.0)), size_of(beam_size, (230.0, 450.0))
    max_span = float(max_span or 4500.0)
    min_thk = float(min_thk or 0.0)
    src = str(source or 'AUTO').strip().upper()[:1]
    grids = grid_lines(doc, view)
    crossing = sum(1 for i in range(len(grids)) for j in range(i + 1, len(grids))
                   if _seg_x(grids[i][1], grids[i][2], grids[j][1], grids[j][2]) is not None)
    use = 'GRIDS' if src == 'G' or (src == 'A' and crossing >= 1 and len(grids) >= 2) else 'WALLS'
    sparse = ''
    if src == 'A' and use == 'GRIDS' and grid_max_gap(grids) > 2 * max_span and plan_walls(doc, view, min_thk)[0]:
        use = 'WALLS'                                       # grids too far apart: the walls give a real frame
        sparse = 'grids are {0:.0f} mm apart (> 2 x max spacing) - used the walls'.format(grid_max_gap(grids))
    out = []
    if use == 'GRIDS':
        if crossing < 1:
            raise Exception('No crossing grids in "{0}" - draw grids or use WALLS'.format(view.Name))
        cols, bms, info = study_grids(grids, max_span)
        thin = 0
    else:
        walls, thin = plan_walls(doc, view, min_thk)
        if not walls:
            raise Exception('No walls >= {0:.0f} mm on level "{1}" in this plan ({2} thinner skipped) - lower the minimum '
                            'wall thickness, or draw grids'.format(min_thk, base0.Name, thin))
        cols, bms, info = study_walls(doc, walls, max_span, csz, avoid)
    allw, _t = plan_walls(doc, view, 0.0)
    dropped = 0
    if use == 'GRIDS' and (allw or True):
        keep = [(p, a) for p, a in cols if inside_building(doc, base0, p, allw)]
        dropped = len(cols) - len(keep)
        kp = [p for p, a in keep]
        cols = keep
        bms = [(a, b) for a, b in bms if a in kp and b in kp and
               inside_building(doc, base0, ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0), allw)]
    have = existing_columns(doc, base0)
    skip = [p for p, a in cols if any(_d(p, q) <= 300.0 for q in have)]
    cols = [(p, a) for p, a in cols if p not in skip]
    if not beams_on:
        bms = []
    # storeys
    lv = levels_of(doc)
    top0 = find_level(doc, top_name)
    above = [l for l in lv if l.Elevation > base0.Elevation + 1e-6]
    if top0 is None:
        if not above:
            raise Exception('No level above "{0}" - add one or give the top level'.format(base0.Name))
        top0 = above[0]
    storeys = [(base0, top0)]
    if str(levels or '').strip().upper().startswith('A'):
        chain = [base0] + [l for l in above]
        storeys = [(chain[i], chain[i + 1]) for i in range(len(chain) - 1)]
    spans = [_d(a, b) for a, b in bms]
    out.append('Studied "{0}": {1} ({2})'.format(view.Name, info, 'source ' + use))
    if sparse:
        out.append('  ' + sparse)
    if thin:
        out.append('  {0} wall(s) thinner than {1:.0f} mm skipped (partitions)'.format(thin, min_thk))
    if dropped:
        out.append('  {0} grid crossing(s) outside the building - no column'.format(dropped))
    if skip:
        out.append('  {0} place(s) already have a column - kept, no new one'.format(len(skip)))
    if spans:
        need = int(math.ceil(max(spans) / 12.0 / 25.0) * 25)
        out.append('  spans: {0} beams, longest {1:.0f} mm, shortest {2:.0f} mm'.format(len(spans), max(spans), min(spans)))
        if bsz[1] + 0.5 < max(spans) / 12.0:
            out.append('CHECK beam depth {0:.0f} mm < span / 12 for the longest span - use about {1} mm, or more columns '
                       '(smaller max spacing)'.format(bsz[1], need))
    if not make:
        out.insert(0, 'PREVIEW (RUN = False): studied only - nothing built')
        out.append('Would build: {0} columns {1:.0f}x{2:.0f} + {3} beams {4:.0f}x{5:.0f} on {6} storey(s): {7}'.format(
            len(cols), csz[0], csz[1], len(bms), bsz[0], bsz[1], len(storeys),
            ', '.join('{0}->{1}'.format(b.Name, t.Name) for b, t in storeys)))
        log('\n'.join(out))
        return out
    st = {'c': 0, 'b': 0, 'del': 0, 'fail': [], 'ctype': '', 'btype': ''}
    tg = TransactionGroup(doc, 'B19 Columns + beams')
    tg.Start()
    try:
        def prep():
            old = old_frame(doc, set(t.Name for b, t in storeys) | set(b.Name for b, t in storeys))
            for i in old:
                try:
                    doc.Delete(i)
                    st['del'] += 1
                except Exception:
                    pass
            cs, st['ctype'] = sized_type(doc, pick_symbol(doc, BuiltInCategory.OST_StructuralColumns, 'column'), 'column', csz)
            bs, st['btype'] = (None, '')
            if bms:
                bs, st['btype'] = sized_type(doc, pick_symbol(doc, BuiltInCategory.OST_StructuralFraming, 'beam'), 'beam', bsz)
            for s in (cs, bs):
                if s is not None and not s.IsActive:
                    s.Activate()
            doc.Regenerate()
            return cs, bs
        csym, bsym = in_tx(doc, 'B19 types', prep)

        def build():
            for base, top in storeys:
                for p, ang in cols:
                    try:
                        place_column(doc, csym, p, ang, base, top, '{0}|{1}'.format(TAG_C, base.Name))
                        st['c'] += 1
                    except Exception as ex:
                        st['fail'].append('column: ' + str(ex).splitlines()[0][:90])
                for a, b in bms:
                    try:
                        place_beam(doc, bsym, a, b, top, '{0}|{1}'.format(TAG_B, top.Name))
                        st['b'] += 1
                    except Exception as ex:
                        st['fail'].append('beam: ' + str(ex).splitlines()[0][:90])
        in_tx(doc, 'B19 place', build)
    except Exception:
        tg.RollBack()
        raise
    tg.Assimilate()
    out.append('Built: {0} columns ({1}) + {2} beams ({3}) on {4} storey(s): {5}; {6} old B19 element(s) replaced'.format(
        st['c'], st['ctype'], st['b'], st['btype'] or 'none', len(storeys),
        ', '.join('{0}->{1}'.format(b.Name, t.Name) for b, t in storeys), st['del']))
    for f_ in st['fail'][:6]:
        out.append('FAILED ' + f_)
    out.append('Run again = replaced (no doubles).  Ctrl+Z undoes the whole run.')
    log('\n'.join(out))
    return out
