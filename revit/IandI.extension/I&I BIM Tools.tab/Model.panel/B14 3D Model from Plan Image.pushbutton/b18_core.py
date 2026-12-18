# -*- coding: utf-8 -*-
# =====================================================================
#  B18 STAIRS FROM REVIT LINES OR CAD LINES   (Revit 2026)   v2
#  The stair drawn in the open floor plan -> real Revit stairs (runs + landings + railings)
#    - REVIT: model / detail lines in the plan (selected lines only, if lines are selected)
#    - CAD:   lines / polylines of a DWG linked or imported in the plan (optional layer filter)
#  A flight = 3+ parallel, equally long, evenly spaced tread (riser) lines.  Every line = one riser,
#  a longer landing / floor edge line just after the last tread line is the last riser.
#  Flights close to each other = one stair, joined by landings.  Walk line arrow -> the UP end.
#  Base = level of the plan, top = next level (or the top level / height you give).
#  Riser count + width + tread from the lines, riser height = level-to-level height / risers (checked).
#  Run again = the B18 stairs in the same place are replaced (no doubles).  One undo (Ctrl+Z).
#  v2: tread lines up to 600 mm apart; Risers = FIT keeps the drawn outline and takes riser ~150 / tread ~300; the
#      lines drawn too few for the storey are NOT built silently; source AREA = Area / Room named STAIR (lines inside
#      it, else automatic layout); repeat = the same stair on the floors above (floor to floor, per level).
#  PREVIEW (make = False) builds everything, reports, then rolls it back.
#  Runs in pyRevit (IronPython 2.7) and Dynamo CPython3.
# =====================================================================
import math, os

import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *                           # noqa
from Autodesk.Revit.DB.Architecture import Stairs, StairsRun, StairsLanding, StairsType, StairsRunJustification, \
    Railing, RailingType, RailingPlacementPosition       # noqa

MMF = 1.0 / 304.8
LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'B18_stairs_log.txt')
TAG = 'B18 STAIR'
TYPE_NAME = 'B18 Stair'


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
        try:
            return t.Name
        except Exception:
            return ''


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


# ------------------------------------------------------------------ lines in the plan (Revit + CAD) -> 2D segments in mm
def _seg(p, q):
    return ((p.X / MMF, p.Y / MMF), (q.X / MMF, q.Y / MMF))


LINE_KINDS = ('ModelLine', 'DetailLine', 'SymbolicCurve', 'ModelCurve', 'DetailCurve')


def selected_ids(uidoc):
    try:
        return [i for i in uidoc.Selection.GetElementIds()]
    except Exception:
        return []


def revit_segments(doc, view, style='', only=None):
    out = []
    src = [doc.GetElement(i) for i in only] if only else FilteredElementCollector(doc, view.Id).OfClass(CurveElement)
    for e in src:
        try:
            if e is None or tname_of(e) not in LINE_KINDS:
                continue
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


def cad_segments(doc, view, layer='', only=None):
    out = []
    opt = Options()
    opt.View = view
    src = [doc.GetElement(i) for i in only] if only else FilteredElementCollector(doc, view.Id).OfClass(ImportInstance)
    for ii in src:
        if ii is None or tname_of(ii) != 'ImportInstance':
            continue
        try:
            _walk(ii.get_Geometry(opt), Transform.Identity, out, layer, doc)
        except Exception as ex:
            log('cad: ' + str(ex))
    return out


# ------------------------------------------------------------------ stair finding (all in mm)
def _len(s):
    return math.hypot(s[1][0] - s[0][0], s[1][1] - s[0][1])


def _ang(s):
    (x0, y0), (x1, y1) = s
    return math.degrees(math.atan2(y1 - y0, x1 - x0)) % 180.0


def _adiff(a, b):
    return abs(((a - b + 90.0) % 180.0) - 90.0)


def _merge_collinear(segs, ang_tol=1.0, off_tol=15.0, gap=100.0):
    """join pieces of one tread line that a walk line / arrow / CAD export split; drop exact copies"""
    groups = {}
    for s in segs:
        if _len(s) < 1.0:
            continue
        a = round(_ang(s) / ang_tol) * ang_tol % 180.0
        t = math.radians(a)
        d = (math.cos(t), math.sin(t))
        n = (-d[1], d[0])
        off = s[0][0] * n[0] + s[0][1] * n[1]
        key = (a, int(round(off / off_tol)))
        t0 = s[0][0] * d[0] + s[0][1] * d[1]
        t1 = s[1][0] * d[0] + s[1][1] * d[1]
        groups.setdefault(key, []).append((min(t0, t1), max(t0, t1), off, d, n))
    out = []
    for key, iv in groups.items():
        iv.sort(key=lambda x: (x[0], x[1]))
        cur = list(iv[0])
        offs = [cur[2]]
        for a, b, off, d, n in iv[1:]:
            # pieces split by a walk line join; two full-width flights side by side (dog-leg) stay apart
            if a <= cur[1] + 1.0 or (a <= cur[1] + gap and max(cur[1] - cur[0], b - a) < 750.0):
                cur[1] = max(cur[1], b)
                offs.append(off)
            else:
                out.append((cur, sum(offs) / len(offs)))
                cur = [a, b, off, d, n]
                offs = [off]
        out.append((cur, sum(offs) / len(offs)))
    res = []
    for (a, b, _, d, n), off in out:
        res.append(((d[0] * a + n[0] * off, d[1] * a + n[1] * off), (d[0] * b + n[0] * off, d[1] * b + n[1] * off)))
    return res


def find_flights(segs, tmin=100.0, tmax=600.0, wmin=600.0, wmax=3500.0, min_lines=3, max_lines=25):
    """flights = >= min_lines parallel, equally long, evenly spaced, overlapping lines (the risers)
    that are NOT crossed by many perpendicular lines (that would be a tile grid / hatch)"""
    merged = _merge_collinear(segs)
    lines = [s for s in merged if wmin <= _len(s) <= wmax]
    by_ang = {}
    for s in lines:
        by_ang.setdefault(int(round(_ang(s))) % 180, []).append(s)
    flights, used = [], set()
    for a, ss in by_ang.items():
        t = math.radians(a)
        v = (math.cos(t), math.sin(t))
        u = (-v[1], v[0])                                 # v along the tread, u = walking direction
        info = []
        for s in ss:
            s0 = s[0][0] * u[0] + s[0][1] * u[1]
            l0 = s[0][0] * v[0] + s[0][1] * v[1]
            l1 = s[1][0] * v[0] + s[1][1] * v[1]
            info.append((s0, min(l0, l1), max(l0, l1), s))
        info.sort(key=lambda i: i[0])
        perp = None
        for i0 in range(len(info)):
            if id(info[i0][3]) in used:
                continue
            chain = [info[i0]]
            for j in range(i0 + 1, len(info)):
                cand = info[j]
                if id(cand[3]) in used:
                    continue
                last = chain[-1]
                gap = cand[0] - last[0]
                if gap < tmin:
                    continue
                if gap > tmax:
                    break
                L1, L2 = last[2] - last[1], cand[2] - cand[1]
                ov = min(last[2], cand[2]) - max(last[1], cand[1])
                if abs(L1 - L2) > 0.1 * max(L1, L2) or ov < 0.85 * min(L1, L2):
                    continue
                if len(chain) >= 2:
                    sp = chain[1][0] - chain[0][0]
                    if abs(gap - sp) > max(10.0, 0.06 * sp):
                        continue
                chain.append(cand)
            if len(chain) > max_lines:                    # far too many = a hatch, not a stair
                for c in chain:
                    used.add(id(c[3]))
                continue
            if len(chain) < min_lines:
                continue
            pos = [c[0] for c in chain]
            lo = sorted(c[1] for c in chain)[len(chain) // 2]
            hi = sorted(c[2] for c in chain)[len(chain) // 2]
            if perp is None:                              # tile grid / hatch test
                perp = []
                for q in merged:
                    if _adiff(_ang(q), a) > 88.0:
                        q0 = q[0][0] * u[0] + q[0][1] * u[1]
                        q1 = q[1][0] * u[0] + q[1][1] * u[1]
                        lat = q[0][0] * v[0] + q[0][1] * v[1]
                        perp.append((min(q0, q1), max(q0, q1), lat))
            span = pos[-1] - pos[0]
            cross = sum(1 for q0, q1, lat in perp
                        if lo + 50 < lat < hi - 50 and min(q1, pos[-1]) - max(q0, pos[0]) > 0.5 * span)
            if cross > 2:
                continue
            for c in chain:
                used.add(id(c[3]))
            if any(abs(g['s'][0] - pos[0]) < 20 and abs(g['s'][-1] - pos[-1]) < 20 and
                   abs(g['lat'] - (lo + hi) / 2.0) < 20 and g['u'] == u for g in flights):
                continue
            flights.append({'u': u, 'v': v, 'a': a, 's': pos, 'lat': (lo + hi) / 2.0, 'w': hi - lo,
                            'spacing': span / (len(pos) - 1), 'ext': []})
    for f in flights:
        _extend_edges(f, merged)
    return flights


def _extend_edges(f, merged):
    """a longer landing / floor edge line one tread after the last (or before the first) line = also a riser"""
    u, v, sp = f['u'], f['v'], f['spacing']
    lo, hi = f['lat'] - f['w'] / 2.0, f['lat'] + f['w'] / 2.0
    for end in (0, -1):
        s_end = f['s'][end]
        sgn = -1.0 if end == 0 else 1.0
        want = s_end + sgn * sp
        for q in merged:
            if _adiff(_ang(q), f['a']) > 1.5 or _len(q) < f['w'] * 1.15:
                continue
            q0 = q[0][0] * u[0] + q[0][1] * u[1]
            if abs(q0 - want) > max(10.0, 0.06 * sp):
                continue
            l0 = q[0][0] * v[0] + q[0][1] * v[1]
            l1 = q[1][0] * v[0] + q[1][1] * v[1]
            if min(max(l0, l1), hi) - max(min(l0, l1), lo) >= 0.9 * f['w']:
                if end == 0:
                    f['s'].insert(0, q0)
                else:
                    f['s'].append(q0)
                f['ext'].append('start' if end == 0 else 'end')
                break


def _pt(f, s, lat=None):
    lat = f['lat'] if lat is None else lat
    return (f['u'][0] * s + f['v'][0] * lat, f['u'][1] * s + f['v'][1] * lat)


def group_stairs(flights, near=1.6):
    """flights close to each other belong to one stair"""
    n = len(flights)
    par = list(range(n))

    def fnd(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    ends = [[_pt(f, f['s'][0]), _pt(f, f['s'][-1])] for f in flights]
    for i in range(n):
        for j in range(i + 1, n):
            d = min(math.hypot(a[0] - b[0], a[1] - b[1]) for a in ends[i] for b in ends[j])
            if d < near * max(flights[i]['w'], flights[j]['w']):
                par[fnd(i)] = fnd(j)
    groups = {}
    for i in range(n):
        groups.setdefault(fnd(i), []).append(flights[i])
    return list(groups.values())


def _free_gap(f, end, segs):
    """free space in front of this flight end (to the next parallel line across the flight)"""
    u, v = f['u'], f['v']
    s_end = f['s'][end]
    sgn = 1.0 if (end == -1) == (f['s'][-1] > f['s'][0]) else -1.0
    best = 6000.0
    for q in segs:
        if _adiff(_ang(q), f['a']) > 5.0:
            continue
        l0 = q[0][0] * v[0] + q[0][1] * v[1]
        l1 = q[1][0] * v[0] + q[1][1] * v[1]
        ov = min(max(l0, l1), f['lat'] + f['w'] / 2.0) - max(min(l0, l1), f['lat'] - f['w'] / 2.0)
        if ov < 0.5 * f['w']:
            continue
        d = (q[0][0] * u[0] + q[0][1] * u[1] - s_end) * sgn
        if 30.0 < d < best:
            best = d
    return best


def _on_line(pt, q, tol=15.0):
    L = _len(q)
    d = (q[1][0] - q[0][0], q[1][1] - q[0][1])
    t = ((pt[0] - q[0][0]) * d[0] + (pt[1] - q[0][1]) * d[1]) / L
    off = abs((pt[0] - q[0][0]) * d[1] - (pt[1] - q[0][1]) * d[0]) / L
    return off < tol and -20.0 < t < L + 20.0


def _shared_edge(fi, ei, fj, ej, merged):
    """one line (landing edge) runs through the end riser of both flights -> they meet at that landing"""
    if _adiff(fi['a'], fj['a']) > 1.5:
        return False
    a, b = _pt(fi, fi['s'][ei]), _pt(fj, fj['s'][ej])
    for q in merged:
        if _adiff(_ang(q), fi['a']) <= 1.5 and _len(q) > fi['w'] * 1.15 and _on_line(a, q) and _on_line(b, q):
            return True
    return False


def _band_edges(fi, fj):
    """the lateral band of flight j seen along flight i's walking axis -> (lowest, highest) s of that band"""
    lo_j, hi_j = fj['lat'] - fj['w'] / 2.0, fj['lat'] + fj['w'] / 2.0
    xs = []
    for lat in (lo_j, hi_j):
        p = _pt(fj, fj['s'][0], lat)
        xs.append(p[0] * fi['u'][0] + p[1] * fi['u'][1])
    return min(xs), max(xs)


def _out_sgn(f, end):
    return 1.0 if (end == -1) == (f['s'][-1] > f['s'][0]) else -1.0


def _band_gap(fi, ei, fj):
    """mm that flight i must run on, out of its end ei, to reach flight j's band (0 = already there, 20000+ = band is behind)"""
    lo, hi = _band_edges(fi, fj)
    s_end = fi['s'][ei]
    sg = _out_sgn(fi, ei)
    if lo - 60.0 <= s_end <= hi + 60.0:
        return 0.0
    d = (lo - s_end) * sg if s_end < lo else (hi - s_end) * sg
    if d >= -60.0:
        return max(d, 0.0)
    return 20000.0 - d


def order_stair(flights, segs):
    """flights bottom -> top, each with 's' in walking order (first riser .. last riser)"""
    merged = _merge_collinear(segs)
    if len(flights) == 1:
        f = dict(flights[0])
        s = list(f['s'])
        if _free_gap(f, 0, segs) > _free_gap(f, -1, segs):     # bottom = the end with less free space in front
            s.reverse()
        f['s'] = s
        return [f]
    n = len(flights)
    cands = []
    for i in range(n):
        for j in range(i + 1, n):
            for ei in (0, -1):
                for ej in (0, -1):
                    a, b = _pt(flights[i], flights[i]['s'][ei]), _pt(flights[j], flights[j]['s'][ej])
                    # flights meet at the landing: the closest ends, and a landing is closed in (little free space
                    # beyond it), while the floor ends open onto the room
                    if abs(_adiff(flights[i]['a'], flights[j]['a']) - 90.0) < 6.0:
                        # L stair: the landing is where the two flights' bands cross - the ends that reach the other
                        # flight's band meet there (the far ends are closed in by the outline, which fooled free space)
                        score = _band_gap(flights[i], ei, flights[j]) + _band_gap(flights[j], ej, flights[i])
                    else:
                        score = math.hypot(a[0] - b[0], a[1] - b[1]) + 0.5 * (
                            min(_free_gap(flights[i], ei, segs), 3000.0) + min(_free_gap(flights[j], ej, segs), 3000.0))
                        if _shared_edge(flights[i], ei, flights[j], ej, merged):
                            score -= 100000.0
                    cands.append((score, i, ei, j, ej))
    cands.sort()
    deg = [0] * n
    used_end, links = set(), {}
    par = list(range(n))

    def fnd(a):
        while par[a] != a:
            a = par[a]
        return a
    for score, i, ei, j, ej in cands:
        if (i, ei) in used_end or (j, ej) in used_end or fnd(i) == fnd(j):
            continue
        used_end.add((i, ei))
        used_end.add((j, ej))
        links.setdefault(i, []).append((j, ei, ej))
        links.setdefault(j, []).append((i, ej, ei))
        par[fnd(i)] = fnd(j)
        deg[i] += 1
        deg[j] += 1
        if sum(deg) == 2 * (n - 1):
            break
    starts = [i for i in range(n) if deg[i] <= 1]
    starts.sort(key=lambda i: (flights[i]['lat'], flights[i]['s'][0]))
    cur = starts[0]
    order, prev, into_end = [], None, None
    while cur is not None:
        f = dict(flights[cur])
        s = list(f['s'])
        nxt = [l for l in links.get(cur, []) if l[0] != prev]
        if nxt:
            if nxt[0][1] == 0:                            # leaves through its first line -> reverse
                s.reverse()
        elif into_end == -1:
            s.reverse()
        f['s'] = s
        order.append(f)
        if nxt:
            prev, cur, into_end = cur, nxt[0][0], nxt[0][2]
        else:
            cur = None
    if len(order) != n:
        return None
    return order


def _reverse(order):
    out = []
    for f in reversed(order):
        g = dict(f)
        g['s'] = list(reversed(f['s']))
        out.append(g)
    return out


def arrow_tips(segs):
    """walk line arrow heads: 2 short lines (60-700 mm) meeting at a point at an angle 15-120 deg"""
    short = [s for s in segs if 60.0 <= _len(s) <= 700.0]
    tips = []
    for i in range(len(short)):
        for j in range(i + 1, len(short)):
            a, b = short[i], short[j]
            for pa in (0, 1):
                for pb in (0, 1):
                    if math.hypot(a[pa][0] - b[pb][0], a[pa][1] - b[pb][1]) < 5.0:
                        da = (a[1 - pa][0] - a[pa][0], a[1 - pa][1] - a[pa][1])
                        db = (b[1 - pb][0] - b[pb][0], b[1 - pb][1] - b[pb][1])
                        c = (da[0] * db[0] + da[1] * db[1]) / (_len(a) * _len(b))
                        ang = math.degrees(math.acos(max(-1.0, min(1.0, c))))
                        if 15.0 <= ang <= 120.0:
                            tips.append(a[pa])
    return tips


def orient(order, segs, tips, flip=False):
    """walking order: arrow tip near an end = top; flip turns it round"""
    how = 'free space'
    if tips:
        bot = _pt(order[0], order[0]['s'][0])
        top = _pt(order[-1], order[-1]['s'][-1])
        reach = 1.6 * max(f['w'] for f in order)
        db = min(math.hypot(t[0] - bot[0], t[1] - bot[1]) for t in tips)
        dt = min(math.hypot(t[0] - top[0], t[1] - top[1]) for t in tips)
        if min(db, dt) < reach:
            how = 'arrow'
            if db < dt:
                order = _reverse(order)
    if flip:
        order = _reverse(order)
        how += ' + flipped'
    return order, how


def footprint(order, pad=150.0):
    pts = []
    for f in order:
        for s in (f['s'][0], f['s'][-1]):
            for lat in (f['lat'] - f['w'] / 2.0, f['lat'] + f['w'] / 2.0):
                pts.append(_pt(f, s, lat))
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)


# ------------------------------------------------------------------ Revit
REVIT_ERRORS = []

try:
    import uuid as _uuid

    class _Quiet(IFailuresPreprocessor):
        __namespace__ = 'B18_' + _uuid.uuid4().hex[:10]

        def PreprocessFailures(self, fa):
            err = False
            try:
                for m in fa.GetFailureMessages():
                    if m.GetSeverity() == FailureSeverity.Warning:
                        fa.DeleteWarning(m)
                    else:
                        err = True
                        try:
                            REVIT_ERRORS.append(m.GetDescriptionText())
                        except Exception:
                            REVIT_ERRORS.append('Revit error')
            except Exception:
                pass
            if err:
                return FailureProcessingResult.ProceedWithRollBack
            return FailureProcessingResult.Continue
except Exception:
    _Quiet = None


def _pre():
    try:
        return _Quiet() if _Quiet is not None else None
    except Exception:
        return None


def in_tx(doc, name, fn):
    t = Transaction(doc, name)
    p = _pre()
    if p is not None:
        try:
            o = t.GetFailureHandlingOptions()
            o.SetFailuresPreprocessor(p)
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


def _comment(e):
    try:
        p = e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
        return (p.AsString() or '') if p is not None else ''
    except Exception:
        return ''


def old_stairs(doc, base, boxes):
    """B18 stairs on this base level whose plan box overlaps a new stair's footprint"""
    out = []
    for s in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Stairs).WhereElementIsNotElementType():
        if tname_of(s) != 'Stairs' or not _comment(s).startswith(TAG):
            continue
        try:
            p = s.get_Parameter(BuiltInParameter.STAIRS_BASE_LEVEL_PARAM)
            if p is not None and idv(p.AsElementId()) != idv(base.Id):
                continue
            bb = s.get_BoundingBox(None)
            x0, y0, x1, y1 = bb.Min.X / MMF, bb.Min.Y / MMF, bb.Max.X / MMF, bb.Max.Y / MMF
            if any(x0 < b[2] and b[0] < x1 and y0 < b[3] and b[1] < y1 for b in boxes):
                out.append(s.Id)
        except Exception:
            pass
    return out


def stair_type(doc, rh, tread, width):
    types = list(FilteredElementCollector(doc).OfClass(StairsType))
    if not types:
        raise Exception('No stair type in the project - load / make one first')
    st = [t for t in types if type_name(t) == TYPE_NAME]
    if st:
        st = st[0]
    else:
        pref = [t for t in types if any(k in type_name(t).upper() for k in ('CAST', 'MONOLITHIC', 'CONCRETE', 'RCC'))]
        st = (pref or types)[0].Duplicate(TYPE_NAME)
    for attr, val, fn in (('MaxRiserHeight', (rh + 1.0) * MMF, max), ('MinTreadDepth', (tread - 1.0) * MMF, min),
                          ('MinRunWidth', (width - 1.0) * MMF, min)):
        try:
            setattr(st, attr, fn(getattr(st, attr), val))
        except Exception as ex:
            log('type {0}: {1}'.format(attr, ex))
    return st


def railing_type(doc):
    rts = list(FilteredElementCollector(doc).OfClass(RailingType))
    for keys in (('HANDRAIL',), ('900',), ('1100',), ('GUARD',)):
        for t in rts:
            if any(k in type_name(t).upper() for k in keys):
                return t
    return rts[0] if rts else None


def risers_fit(order, H, maxr):
    """risers per flight so that riser <= maxr (spread like the drawn line counts)"""
    R = int(math.ceil(H / maxr - 1e-6))
    base = [len(f['s']) for f in order]
    tot = float(sum(base))
    rs = [max(2, int(round(R * b / tot))) for b in base]
    while sum(rs) > R:
        rs[rs.index(max(rs))] -= 1
    while sum(rs) < R:
        rs[rs.index(min(rs))] += 1
    return rs


def run_start(order, i, r, tread):
    """where run i starts (mm along its walking axis): the first flight of a multi-flight stair is anchored at its
    landing end, so the landing sits exactly where it is drawn; the other flights start at their first line"""
    f = order[i]
    sgn = 1.0 if f['s'][-1] > f['s'][0] else -1.0
    if i == 0 and len(order) > 1:
        return f['s'][-1] - sgn * (r - 1) * tread
    return f['s'][0]


def landing_rect(f1, r1, f2, tread, width_ovr=0.0, start1=None):
    """landing between flight 1 (its last riser) and flight 2 (its first riser) -> 4 corner points (mm)"""
    w1 = width_ovr if width_ovr > 0 else f1['w']
    w2 = width_ovr if width_ovr > 0 else f2['w']
    u1, v1 = f1['u'], f1['v']
    sgn = 1.0 if f1['s'][-1] > f1['s'][0] else -1.0
    e = (f1['s'][0] if start1 is None else start1) + sgn * (r1 - 1) * tread   # last riser of flight 1
    lat2 = f2['lat']
    p2 = [_pt(f2, f2['s'][0], lat2 - w2 / 2.0), _pt(f2, f2['s'][0], lat2 + w2 / 2.0)]   # first riser of flight 2
    pu = [(p[0] * u1[0] + p[1] * u1[1]) for p in p2]
    pv = [(p[0] * v1[0] + p[1] * v1[1]) for p in p2]
    D = max(sgn * (x - e) for x in pu)
    if D < 0.5 * min(w1, w2):                              # flight 2 starts level with the landing edge (U stair)
        D = max(w1, w2)
    v_lo = min([f1['lat'] - w1 / 2.0] + pv)
    v_hi = max([f1['lat'] + w1 / 2.0] + pv)

    def P(s_, l_):
        return (u1[0] * s_ + v1[0] * l_, u1[1] * s_ + v1[1] * l_)
    return [P(e, v_lo), P(e + sgn * D, v_lo), P(e + sgn * D, v_hi), P(e, v_hi)]


_Z_PREF = ['abs']


def _z_order(base, zrel):
    """z values to try for a run path: project elevation of the floor (+ run offset), or relative to the base level"""
    ab, rl = base.Elevation + zrel, zrel
    if base.Elevation < 1e-6:
        return [rl]
    return [ab, rl] if _Z_PREF[0] == 'abs' else [rl, ab]


def build_stair(doc, base, top, height_ft, order, rs, tread, width_ovr, stype, tag):
    """StairsEditScope -> straight runs (+ automatic landings). returns (stairs id, riser mm, notes)"""
    R = sum(rs)
    H = (top.Elevation - base.Elevation) if top is not None else height_ft
    rh = H / R
    scope = StairsEditScope(doc, 'B18 stair')
    sid = scope.Start(base.Id, top.Id if top is not None else base.Id)
    t = Transaction(doc, 'B18 stair runs')
    t.Start()
    notes = []
    try:
        st = doc.GetElement(sid)
        try:
            tp = st.get_Parameter(BuiltInParameter.ELEM_TYPE_PARAM)
            if tp is not None and not tp.IsReadOnly and idv(tp.AsElementId()) != idv(stype.Id):
                tp.Set(stype.Id)
        except Exception as ex:
            notes.append('type: {0}'.format(ex))
        if top is None:
            _setp(st, BuiltInParameter.STAIRS_TOP_LEVEL_PARAM, ElementId.InvalidElementId)
            if not _setp(st, BuiltInParameter.STAIRS_STAIRS_HEIGHT, H):
                notes.append('height not set - set "Desired Stair Height" by hand')
        st.DesiredRisersNumber = R
        st.ActualTreadDepth = tread * MMF
        runs, zrel, starts = [], 0.0, []
        for i_, (f, r) in enumerate(zip(order, rs)):
            s0 = run_start(order, i_, r, tread)
            starts.append(s0)
            sgn = 1.0 if f['s'][-1] > f['s'][0] else -1.0
            a = _pt(f, s0)
            b = _pt(f, s0 + sgn * (r - 1) * tread)
            run, zused = None, None
            for zc in _z_order(base, zrel):                  # project z of the level first, then relative to the base level
                try:
                    ln = Line.CreateBound(XYZ(a[0] * MMF, a[1] * MMF, zc), XYZ(b[0] * MMF, b[1] * MMF, zc))
                    run = StairsRun.CreateStraightRun(doc, sid, ln, StairsRunJustification.Center)
                    zused = zc
                    _Z_PREF[0] = 'abs' if abs(zc - zrel - base.Elevation) < 1e-6 and base.Elevation > 1e-6 else (
                        'rel' if base.Elevation > 1e-6 else _Z_PREF[0])
                    break
                except Exception as ex:
                    log('run path z={0:.4f} ft start=({1:.4f},{2:.4f}) end=({3:.4f},{4:.4f}) base {5} elev {6:.4f} ft zrel {7:.4f}: {8}'.format(
                        zc, a[0] * MMF, a[1] * MMF, b[0] * MMF, b[1] * MMF, base.Name, base.Elevation, zrel, ex))
                    run = None
            if run is None:
                raise Exception('Revit refused the run path line (location path not valid at z {0:.0f} / {1:.0f} mm)'.format(
                    (zrel + base.Elevation) / MMF, zrel / MMF))
            run.ActualRunWidth = (width_ovr if width_ovr > 0 else f['w']) * MMF
            try:
                zbase = zrel + base.Elevation if abs(zused - zrel) > 1e-6 else zrel
                if abs(run.BaseElevation - zbase) > 1e-4 and abs(run.BaseElevation - zrel) > 1e-4:
                    run.TopElevation = zbase + r * rh
                    run.BaseElevation = zbase
            except Exception as ex:
                notes.append('run elevation: {0}'.format(ex))
            runs.append(run)
            zrel += r * rh
        for i in range(len(runs) - 1):
            try:
                StairsLanding.CreateAutomaticLanding(doc, runs[i].Id, runs[i + 1].Id)
                continue
            except Exception as ex:
                log('auto landing {0}: {1}'.format(i + 1, ex))
            pts = landing_rect(order[i], rs[i], order[i + 1], tread, width_ovr, starts[i])
            made_l = False
            for lz in ([base.Elevation, 0.0] if (zused is not None and abs(zused) > 1e-6) else [0.0]):
                try:
                    loop = CurveLoop()
                    xyz = [XYZ(p[0] * MMF, p[1] * MMF, lz) for p in pts]
                    for k in range(4):
                        loop.Append(Line.CreateBound(xyz[k], xyz[(k + 1) % 4]))
                    StairsLanding.CreateSketchedLanding(doc, sid, loop, runs[i].TopElevation)
                    made_l = True
                    break
                except Exception as ex:
                    log('sketched landing {0} z={1}: {2}'.format(i + 1, lz, ex))
            if not made_l:
                notes.append('landing {0}-{1} not made - sketch it in Edit Stairs'.format(i + 1, i + 2))
        _setp(st, BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS, tag)
        t.Commit()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        scope.Cancel()
        raise
    scope.Commit(_pre())
    return sid, rh / MMF, notes


def collect_segments(doc, uidoc, view, source, layer):
    src = (source or 'AUTO').strip().upper()[:1]
    sel = selected_ids(uidoc)
    sel_lines = [i for i in sel if tname_of(doc.GetElement(i)) in LINE_KINDS]
    sel_cad = [i for i in sel if tname_of(doc.GetElement(i)) == 'ImportInstance']
    use_sel = bool(sel_lines or sel_cad)
    segs, how = [], []
    if src in ('A', 'R'):
        r = revit_segments(doc, view, layer, sel_lines if use_sel else None) if (sel_lines or not use_sel) else []
        segs += r
        how.append('{0} Revit lines{1}'.format(len(r), ' (selected)' if use_sel else ''))
    if src in ('A', 'C'):
        c = cad_segments(doc, view, layer, sel_cad if use_sel else None) if (sel_cad or not use_sel) else []
        segs += c
        how.append('{0} CAD lines{1}'.format(len(c), ' (selected CAD)' if use_sel else ''))
    return segs, how


def find_stairs(segs, flip=False):
    flights = find_flights(segs)
    tips = arrow_tips(segs)
    stairs = []
    for grp in group_stairs(flights):
        order = order_stair(grp, segs)
        if order is None:                                 # could not chain them: each flight its own stair
            for f in grp:
                o, how = orient(order_stair([f], segs), segs, tips, flip)
                stairs.append((o, how))
            continue
        o, how = orient(order, segs, tips, flip)
        stairs.append((o, how))
    stairs.sort(key=lambda sh: (round(_pt(sh[0][0], sh[0][0]['s'][0])[1] / 1000.0), _pt(sh[0][0], sh[0][0]['s'][0])[0]))
    return stairs


# ------------------------------------------------------------------ FIT: riser count / tread that fit the drawn footprint
MIN_TREAD = 250.0


def _closing(f, merged, end):
    """s of the line that closes the stair at its free end: the farthest parallel line across the whole flight that lies
    at (or within about one tread beyond) the last drawn tread line - the outline edge. Else the last drawn line."""
    s_end = f['s'][end]
    sg = _out_sgn(f, end)
    lo, hi = f['lat'] - f['w'] / 2.0, f['lat'] + f['w'] / 2.0
    best = 0.0
    reach = 1.15 * f['spacing']
    for q in merged:
        if _adiff(_ang(q), f['a']) > 2.0 or _len(q) < 0.85 * f['w']:
            continue
        l0 = q[0][0] * f['v'][0] + q[0][1] * f['v'][1]
        l1 = q[1][0] * f['v'][0] + q[1][1] * f['v'][1]
        if min(max(l0, l1), hi) - max(min(l0, l1), lo) < 0.85 * f['w']:
            continue
        d = (q[0][0] * f['u'][0] + q[0][1] * f['u'][1] - s_end) * sg
        if -20.0 <= d <= reach and d > best:
            best = d
    return s_end + sg * best


def _near_edge(f, other, drawn_s):
    """landing edge on flight f's axis, taken from the other flight's band (L stair) - the edge closest to the drawn line"""
    if abs(_adiff(f['a'], other['a']) - 90.0) < 6.0:
        lo, hi = _band_edges(f, other)
        return lo if abs(lo - drawn_s) <= abs(hi - drawn_s) else hi
    return drawn_s


def _alloc(R, weights, caps):
    n = len(weights)
    W = float(sum(weights)) or 1.0
    rs = [max(2, int(R * w / W + 0.5)) for w in weights]
    if caps is not None:
        rs = [min(r, max(2, c)) for r, c in zip(rs, caps)]
    guard = 0
    while sum(rs) > R and guard < 200:
        guard += 1
        k = max(range(n), key=lambda i: rs[i])
        if rs[k] <= 2:
            return None
        rs[k] -= 1
    while sum(rs) < R and guard < 400:
        guard += 1
        spare = [(((caps[i] - rs[i]) if caps is not None else 999), i) for i in range(n)]
        spare.sort(reverse=True)
        if spare[0][0] <= 0:
            return None
        rs[spare[0][1]] += 1
    return rs if sum(rs) == R else None


def fit_stair(order, segs, H, max_r, pref_r, pref_t, width_ovr=0.0):
    """new risers / tread for a drawn stair of storey height H (mm): the riser as near pref_r as possible (never over max_r),
    the tread as near pref_t as possible (never under 250), flights kept INSIDE the drawn footprint (outline edge ->
    landing edge). Cannot fit -> flights are extended past the drawing (reported). returns a dict"""
    merged = _merge_collinear(segs)
    n = len(order)
    max_r = float(max_r)
    pref_r = min(max(float(pref_r or 150.0), 100.0), max_r)
    pref_t = float(pref_t or 300.0)
    anchors, avail, weights = [], [], []
    for i, f in enumerate(order):
        sgn = 1.0 if f['s'][-1] > f['s'][0] else -1.0
        if n == 1:
            a_s = _closing(f, merged, 0)
            b_s = _closing(f, merged, -1)
            anchors.append(('start', a_s))
            avail.append(abs(b_s - a_s))
        elif i == 0:
            e0 = _near_edge(f, order[1], f['s'][-1])
            a_s = _closing(f, merged, 0)
            anchors.append(('end', e0))
            avail.append(max(0.0, (e0 - a_s) * sgn))
        else:
            g = _near_edge(f, order[i - 1], f['s'][0])
            b_s = _closing(f, merged, -1)
            anchors.append(('start', g))
            avail.append(max(0.0, (b_s - g) * sgn))
        weights.append(max(avail[-1], 500.0))
    R0 = int(math.ceil(H / pref_r - 1e-6))
    Rmin = max(2 * n, int(math.ceil(H / max_r - 1e-6)))
    R0 = max(R0, Rmin)
    ts = []
    t = pref_t
    while t >= MIN_TREAD - 1e-6:
        ts.append(t)
        t -= 5.0
    best = None
    for strict in (True, False):
        for R in range(R0, Rmin - 1, -1):
            for t in ts:
                caps = [int(math.floor(a / t + 1e-6)) + 1 for a in avail]
                rs = _alloc(R, weights, caps if strict else None)
                if rs is None:
                    continue
                over = sum(max(0.0, (r - 1) * t - a) for r, a in zip(rs, avail))
                cost = (H / R - H / R0) / 40.0 + (pref_t - t) / 50.0 + over / 40.0
                if best is None or cost < best[0] - 1e-9:
                    best = (cost, R, t, rs, over)
        if best is not None:
            break
    if best is None:
        return None
    _, R, t, rs, over = best
    out, notes = [], []
    for i, (f, r) in enumerate(zip(order, rs)):
        g = dict(f)
        sgn = 1.0 if f['s'][-1] > f['s'][0] else -1.0
        kind, a_s = anchors[i]
        if kind == 'end':
            last = a_s
            first = last - sgn * (r - 1) * t
        else:
            first = a_s
            last = first + sgn * (r - 1) * t
        g['s'] = [first, last]
        g['ext'] = []
        g['spacing'] = t
        out.append(g)
        ex = (r - 1) * t - avail[i]
        if ex > 20.0:
            notes.append('flight {0} is {1:.0f} mm longer than the drawn outline'.format(i + 1, ex))
    return {'order': out, 'rs': rs, 'tread': t, 'rh': H / R, 'over': over, 'notes': notes, 'avail': avail}


# ------------------------------------------------------------------ Area / Room named STAIR
def _in_poly(pt, poly):
    x, y = pt
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-9) + xi:
            inside = not inside
        j = i
    return inside


def _dist_seg(pt, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 < 1e-9 else max(0.0, min(1.0, ((pt[0] - a[0]) * dx + (pt[1] - a[1]) * dy) / L2))
    return math.hypot(pt[0] - (a[0] + t * dx), pt[1] - (a[1] + t * dy))


def _near_poly(pt, poly, tol):
    return _in_poly(pt, poly) or any(_dist_seg(pt, poly[i - 1], poly[i]) <= tol for i in range(len(poly)))


def segs_in_poly(segs, poly, tol=250.0):
    """lines inside or touching the area outline (both ends inside / on it, or the middle inside)"""
    out = []
    for s in segs:
        mid = ((s[0][0] + s[1][0]) / 2.0, (s[0][1] + s[1][1]) / 2.0)
        a, b = _near_poly(s[0], poly, tol), _near_poly(s[1], poly, tol)
        if (a and b) or _in_poly(mid, poly):
            out.append(s)
    return out


def boundary_pts(sp):
    """outer boundary of a Room / Area as mm points"""
    loops = sp.GetBoundarySegments(SpatialElementBoundaryOptions())
    best, best_a = None, -1.0
    for loop in loops:
        pts = []
        for seg in loop:
            for p in seg.GetCurve().Tessellate():
                q = (p.X / MMF, p.Y / MMF)
                if not pts or abs(pts[-1][0] - q[0]) + abs(pts[-1][1] - q[1]) > 1:
                    pts.append(q)
        if len(pts) >= 3:
            a = abs(sum(pts[i - 1][0] * pts[i][1] - pts[i][0] * pts[i - 1][1] for i in range(len(pts)))) / 2.0
            if a > best_a:
                best, best_a = pts, a
    return best


def space_name(sp):
    try:
        p = sp.get_Parameter(BuiltInParameter.ROOM_NAME)
        return (p.AsString() if p is not None else '') or ''
    except Exception:
        return ''


def find_spaces(doc, text):
    """Areas (every area plan) and Rooms whose name contains the text (comma = several) -> dicts with level + outline"""
    keys = [k.strip().upper() for k in str(text or 'STAIR').split(',') if k.strip()] or ['STAIR']
    found = []
    for bic, kind in ((BuiltInCategory.OST_Areas, 'Area'), (BuiltInCategory.OST_Rooms, 'Room')):
        for sp in FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType():
            try:
                nm = space_name(sp)
                if sp.Area <= 0 or not any(k in nm.upper() for k in keys):
                    continue
                lv = doc.GetElement(sp.LevelId)
                pts = boundary_pts(sp)
                if lv is None or not pts:
                    continue
                cx = sum(p[0] for p in pts) / len(pts)
                cy = sum(p[1] for p in pts) / len(pts)
                if any(idv(o['lv'].Id) == idv(lv.Id) and abs(o['c'][0] - cx) < 500 and abs(o['c'][1] - cy) < 500 for o in found):
                    continue                              # an Area on the same footprint as a Room = the same stair
                found.append({'sp': sp, 'kind': kind, 'name': nm, 'lv': lv, 'pts': pts, 'c': (cx, cy)})
            except Exception as ex:
                log('space: ' + str(ex))
    return found


def plan_for_level(doc, level, prefer):
    """the floor plan whose lines are read for this level (the open plan if it is that level)"""
    try:
        if prefer is not None and prefer.GenLevel is not None and idv(prefer.GenLevel.Id) == idv(level.Id):
            return prefer
    except Exception:
        pass
    cands = []
    for v in FilteredElementCollector(doc).OfClass(ViewPlan):
        try:
            if v.IsTemplate or v.GenLevel is None or idv(v.GenLevel.Id) != idv(level.Id):
                continue
            if 'FLOOR' not in str(v.ViewType).upper() and str(v.ViewType) not in ('1', '2'):
                continue
            cands.append(v)
        except Exception:
            pass
    cands.sort(key=lambda v: (0 if 'ARCH' in v.Name.upper() else 1, v.Name))
    return cands[0] if cands else None


# ------------------------------------------------------------------ no lines inside the area: automatic layout (as B10)
def oriented_rect(pts):
    """smallest rectangle aligned with a long wall -> (angle, u0, u1, v0, v1)  (u = long side)"""
    best = None
    n = len(pts)
    edges = sorted(((math.hypot(pts[(i + 1) % n][0] - pts[i][0], pts[(i + 1) % n][1] - pts[i][1]), i)
                    for i in range(n)), reverse=True)
    for _, i in edges[:4]:
        a = math.atan2(pts[(i + 1) % n][1] - pts[i][1], pts[(i + 1) % n][0] - pts[i][0])
        c, s = math.cos(a), math.sin(a)
        us = [p[0] * c + p[1] * s for p in pts]
        vs = [-p[0] * s + p[1] * c for p in pts]
        r = (max(us) - min(us)) * (max(vs) - min(vs))
        if best is None or r < best[0]:
            best = (r, a, min(us), max(us), min(vs), max(vs))
    _, a, u0, u1, v0, v1 = best
    if (v1 - v0) > (u1 - u0):
        a += math.pi / 2
        c, s = math.cos(a), math.sin(a)
        us = [p[0] * c + p[1] * s for p in pts]
        vs = [-p[0] * s + p[1] * c for p in pts]
        u0, u1, v0, v1 = min(us), max(us), min(vs), max(vs)
    return a, u0, u1, v0, v1


def plan_layout(rect, H, maxr, tread, gap, width_req, flip=False, wmax=2000.0):
    """dog-leg (2 flights + half landing) if it fits, else a straight flight -> (kind, flights, risers, info)"""
    a, u0, u1, v0, v1 = rect
    L, W = u1 - u0, v1 - v0
    c, s = math.cos(a), math.sin(a)
    U = (c, s)
    Vv = (-s, c)
    R = int(math.ceil(H / maxr - 1e-6))
    r1 = int(math.ceil(R / 2.0))
    r2 = R - r1
    du, dv = -1.0, -1.0
    if flip:
        dv = -dv
    sgn_u = 1.0 if du < 0 else -1.0
    far = u1 if du < 0 else u0
    wf = (W - gap) / 2.0
    if width_req > 0:
        wf = min(wf, width_req)
    wf = min(wf, wmax)
    need = (r1 - 1) * tread + wf
    if wf >= 750 and r2 >= 2 and need <= L + 1:
        s_top = far - sgn_u * wf
        s_bot = s_top - sgn_u * (r1 - 1) * tread
        side1 = (v0 + wf / 2.0) if dv < 0 else (v1 - wf / 2.0)
        side2 = (v1 - wf / 2.0) if dv < 0 else (v0 + wf / 2.0)
        f1 = {'u': U, 'v': Vv, 'a': 0.0, 's': [s_bot, s_top], 'lat': side1, 'w': wf, 'ext': [], 'spacing': tread}
        f2 = {'u': U, 'v': Vv, 'a': 0.0, 's': [s_top, s_top - sgn_u * (r2 - 1) * tread], 'lat': side2, 'w': wf, 'ext': [],
              'spacing': tread}
        return 'dog-leg', [f1, f2], [r1, r2], {'R': R, 'rh': H / R, 'w': wf, 'need': need, 'L': L, 'W': W}
    ws = min(W, width_req if width_req > 0 else W, wmax)
    need_s = (R - 1) * tread
    if ws >= 750 and need_s <= L + 1:
        s_top = far
        s_bot = s_top - sgn_u * need_s
        f = {'u': U, 'v': Vv, 'a': 0.0, 's': [s_bot, s_top], 'lat': (v0 + v1) / 2.0, 'w': ws, 'ext': [], 'spacing': tread}
        return 'straight', [f], [R], {'R': R, 'rh': H / R, 'w': ws, 'need': need_s, 'L': L, 'W': W}
    return None, [], [], {'R': R, 'rh': H / R, 'need': need, 'L': L, 'W': W, 'wf': wf}


def fit_layout(rect, H, pref_r, max_r, tread, min_t, gap, width_req, flip=False):
    """plan_layout with the preferred riser / tread; room too short -> the gentlest riser (up to max_r) / tread (down to
    min_t) that fits. info['tread'] = tread used, info['auto'] = changed"""
    kind, fl, rs, info = plan_layout(rect, H, pref_r, tread, gap, width_req, flip)
    info['tread'] = tread
    info['auto'] = False
    info['rmax'] = max_r
    info['tmin'] = min(tread, min_t)
    if kind is not None:
        return kind, fl, rs, info
    R0 = info['R']
    Rmin = max(2, int(math.ceil(H / max_r - 1e-6)))
    best = None
    for R in range(R0, Rmin - 1, -1):
        t = tread
        while t >= info['tmin'] - 1e-6:
            cost = (H / R - H / R0) / 40.0 + (tread - t) / 50.0
            if best is not None and cost >= best[0] - 1e-9:
                break
            k2, f2, r2, i2 = plan_layout(rect, H, H / R + 1e-6, t, gap, width_req, flip)
            if k2 is not None:
                best = (cost, k2, f2, r2, i2, t)
                break
            t -= 5.0
    if best is None:
        return kind, fl, rs, info
    _, k2, f2, r2, i2, t = best
    i2['tread'] = t
    i2['auto'] = True
    i2['rmax'] = max_r
    i2['tmin'] = info['tmin']
    return k2, f2, r2, i2


# ------------------------------------------------------------------ levels: repeat the stair on the floors above
def repeat_stop(doc, base, text):
    """'' / THIS / NONE -> None;  ALL -> the top level;  a level name -> that level (stairs reach it)"""
    t = str(text or '').strip()
    if not t or t.upper() in ('THIS', 'NONE', 'NO', 'FALSE', 'THIS LEVEL ONLY', 'THIS LEVEL'):
        return None
    lv = levels_of(doc)
    if t.upper() in ('ALL', 'ALL ABOVE', 'ALL LEVELS ABOVE', 'YES', 'TRUE'):
        return lv[-1] if lv[-1].Elevation > base.Elevation + 1e-6 else None
    if t.upper().startswith('UP TO'):
        t = t[5:].strip()
    return find_level(doc, t)


MIN_STOREY_MM = 2000.0        # a level less than this above the one below gets NO stair of its own - the stair bridges it


def next_storey(doc, cur, notes, limit=None):
    """the next level above cur that is at least MIN_STOREY_MM higher (by ELEVATION, not by name); skipped ones go to notes"""
    for l in levels_of(doc):
        if l.Elevation <= cur.Elevation + 1e-6 or (limit is not None and l.Elevation > limit.Elevation + 1e-6):
            continue
        d = (l.Elevation - cur.Elevation) / MMF
        if d >= MIN_STOREY_MM:
            return l
        msg = '{0} is only {1:.0f} mm above {2} - skipped (no stair for that storey)'.format(l.Name, d, cur.Name)
        if msg not in notes:
            notes.append(msg)
    return None


def floors_for(doc, base, top, stop, notes=None):
    """[(base, top)] floor to floor: the first floor, then every level above up to the stop level (by elevation)"""
    notes = notes if notes is not None else []
    res = [(base, top)]
    if stop is None or top is None:
        return res
    cur = top
    while cur.Elevation < stop.Elevation - 1e-6:
        nxt = next_storey(doc, cur, notes, stop)
        if nxt is None:
            break
        res.append((cur, nxt))
        cur = nxt
    return res


def copy_stair(doc, src_sid, dz, base, top, tag, maxr):
    """a floor that could not be built from the lines: copy the first floor's stair (+ railings) up by dz and give it
    this floor's base / top level -> new stairs id"""
    from System.Collections.Generic import List
    src = doc.GetElement(src_sid)
    ids = List[ElementId]()
    ids.Add(src_sid)
    try:
        for r_ in src.GetAssociatedRailings():
            ids.Add(r_)
    except Exception:
        pass
    new = ElementTransformUtils.CopyElements(doc, ids, XYZ(0.0, 0.0, dz))
    sid = None
    for i in new:
        e = doc.GetElement(i)
        if e is not None and tname_of(e) == 'Stairs':
            sid = i
    if sid is None:
        raise Exception('copy gave no stair')
    st = doc.GetElement(sid)
    _setp(st, BuiltInParameter.STAIRS_BASE_LEVEL_PARAM, base.Id)
    _setp(st, BuiltInParameter.STAIRS_TOP_LEVEL_PARAM, top.Id)
    _setp(st, BuiltInParameter.STAIRS_BASE_OFFSET, 0.0)
    _setp(st, BuiltInParameter.STAIRS_TOP_OFFSET, 0.0)
    _setp(st, BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS, tag)
    return sid


def _lvl_names(pairs):
    return ', '.join('{0}->{1}'.format(b.Name, t.Name) if t is not None else b.Name for b, t in pairs)


def plan_floor(job, base, top, H, o):
    """one stair on one floor -> plan dict (order, rs, tread, rh ...) or skip = why it is not built"""
    p = {'job': job, 'base': base, 'top': top, 'H': H, 'skip': None, 'notes': [], 'warn': []}
    maxr, pref_r = o['max_riser'], o['pref_riser']
    pref_t = o['tread'] if o['tread'] > 0 else o['pref_tread']
    lab = job['label']
    if job.get('poly') is not None:                                  # no lines inside the area: automatic layout
        kind, fl, rs, info = fit_layout(oriented_rect(job['poly']), H, pref_r, maxr, pref_t, MIN_TREAD, 150.0, o['width'], o['flip'])
        if kind is None:
            p['skip'] = ('{0}: NOT BUILT - the area is {1:.0f} x {2:.0f} mm, a stair for {3:.0f} mm needs about {4:.0f} mm '
                         'of length even with riser up to {5:.0f} / tread down to {6:.0f}. Make the area longer, or draw the '
                         'stair lines in it.'.format(lab, info['L'], info['W'], H, info['need'], maxr, info['tmin']))
            return p
        p.update({'order': fl, 'rs': rs, 'tread': info['tread'], 'rh': H / float(sum(rs)), 'how': 'auto layout ' + kind})
        if info['auto']:
            p['warn'].append('CHECK {0}: area too short for riser {1:.0f} / tread {2:.0f} - built riser {3:.1f} x tread {4:.0f}'.format(
                lab, pref_r, pref_t, p['rh'], info['tread']))
        return p
    order = job['order']
    if o['fit']:
        fr = fit_stair(order, job['segs'], H, maxr, pref_r, pref_t, o['width'])
        if fr is None:
            p['skip'] = '{0}: NOT BUILT - no riser count fits {1:.0f} mm with these flights'.format(lab, H)
            return p
        p.update({'order': fr['order'], 'rs': fr['rs'], 'tread': fr['tread'], 'rh': fr['rh'], 'how': job['how']})
        drawn = sum(len(f['s']) for f in order)
        p['fit_note'] = 'FIT: drawn {0} risers -> {1} ({2} mm storey)'.format(drawn, sum(fr['rs']), int(round(H)))
        if fr['notes']:
            p['warn'].append('CHECK {0}: {1} - the drawing is too short for {2} risers at tread >= {3:.0f}; flights were '
                             'extended (or give a bigger Max riser / lower floor height)'.format(
                                 lab, '; '.join(fr['notes']), sum(fr['rs']), MIN_TREAD))
    else:
        rs = [len(f['s']) for f in order]
        tr = o['tread'] if o['tread'] > 0 else round(sum(f['spacing'] for f in order) / len(order))
        rh = H / float(sum(rs))
        if rh > maxr + 0.5:
            fr = fit_stair(order, job['segs'], H, maxr, pref_r, pref_t, o['width'])
            alt = ('Risers = FIT would make {0} risers of {1:.1f} mm with tread {2:.0f} ({3})'.format(
                sum(fr['rs']), fr['rh'], fr['tread'], 'inside the drawn outline' if not fr['notes'] else
                'flights extended past the drawing')) if fr is not None else 'Risers = FIT'
            p['skip'] = ('{0}: NOT BUILT - the drawing has {1} risers = {2:.1f} mm each for {3:.0f} mm floor to floor '
                         '(max {4:.0f}; {5} needed). Choose: (1) {6}; (2) a bigger Max riser; (3) draw more tread lines.'.format(
                             lab, sum(rs), rh, H, maxr, int(math.ceil(H / maxr - 1e-6)), alt))
            return p
        p.update({'order': order, 'rs': rs, 'tread': tr, 'rh': rh, 'how': job['how']})
    if p['rh'] < 100.0:
        p['warn'].append('CHECK {0}: riser only {1:.1f} mm - too many risers for {2:.0f} mm'.format(lab, p['rh'], H))
    bl = 2 * p['rh'] + p['tread']
    if not 550.0 <= bl <= 700.0:
        p['warn'].append('CHECK {0}: 2 x riser + tread = {1:.0f} mm (comfortable 550-700)'.format(lab, bl))
    return p


def run(doc, uidoc, source='AUTO', layer='', top_name='', height=0.0, max_riser=190.0, riser_mode='FIT',
        tread=0.0, width=0.0, flip=False, rails=True, make=True, area_text='STAIR', repeat='', pref_riser=150.0,
        pref_tread=300.0):
    """source: AUTO / REVIT / CAD = the lines of the open plan;  AREA = the Area / Room named area_text (lines inside it,
    else an automatic layout).  repeat: '' / THIS = this floor only, ALL = every floor above, a level name = up to it"""
    view = plan_view(doc, uidoc)
    height = float(height or 0.0)
    o = {'max_riser': float(max_riser or 190.0), 'tread': float(tread or 0.0), 'width': float(width or 0.0), 'flip': bool(flip),
         'pref_riser': float(pref_riser or 150.0), 'pref_tread': float(pref_tread or 300.0),
         'fit': str(riser_mode or 'FIT').strip().upper().startswith('F')}
    src_txt = (source or 'AUTO').strip().upper()
    if src_txt.startswith('SMART'):                       # Area / Room named STAIR if there is one, else the lines of the plan
        area_mode = bool(find_spaces(doc, area_text))
        source = 'AUTO'
    else:
        area_mode = src_txt.startswith('AREA') or src_txt.startswith('STAIR')
    out, jobs = [], []
    if not area_mode:
        if view is None:
            raise Exception('Open the floor plan with the stair lines first.')
        base0 = view.GenLevel if view.GenLevel is not None else levels_of(doc)[0]
        segs, how = collect_segments(doc, uidoc, view, source, (layer or '').strip())
        stairs = find_stairs(segs, flip)
        out.append('{0} stair(s) found in "{1}" ({2})'.format(len(stairs), view.Name, ', '.join(how)))
        if not stairs:
            out.append('CHECK no stair found: a flight = 3+ parallel tread lines, same length (600-3500 mm), evenly spaced '
                       '100-600 mm. Use the layer / line style filter, select the stair lines first, or use the source '
                       '"From Area / Room named STAIR".')
            return out
        for k, (order, how_dir) in enumerate(stairs):
            jobs.append({'label': 'stair {0}'.format(k + 1), 'base': base0, 'order': order, 'how': how_dir, 'segs': segs,
                         'poly': None})
    else:
        spaces = find_spaces(doc, area_text)
        if not spaces:
            out.append('CHECK no Area or Room named "{0}" (Areas in Area Plans are searched too). Name the stair area / room, '
                       'or change the name text.'.format(area_text))
            return out
        out.append('{0} Area / Room named "{1}": {2}'.format(len(spaces), area_text, ', '.join(
            '{0} "{1}" on {2}'.format(s['kind'], s['name'], s['lv'].Name) for s in spaces)))
        for sp in spaces:
            v = plan_for_level(doc, sp['lv'], view)
            segs = []
            if v is not None:
                same = view is not None and idv(v.Id) == idv(view.Id)
                allsegs, _h = collect_segments(doc, uidoc if same else None, v, 'AUTO', (layer or '').strip())
                segs = segs_in_poly(allsegs, sp['pts'])
            stairs = find_stairs(segs, flip) if segs else []
            lab = '{0} "{1}"'.format(sp['kind'], sp['name'])
            if stairs:
                out.append('  {0} ({1}, plan "{2}"): {3} line(s) inside -> {4} stair drawing(s)'.format(
                    lab, sp['lv'].Name, v.Name if v is not None else '-', len(segs), len(stairs)))
                for k, (order, how_dir) in enumerate(stairs):
                    jobs.append({'label': lab if len(stairs) == 1 else '{0} #{1}'.format(lab, k + 1), 'base': sp['lv'],
                                 'order': order, 'how': how_dir, 'segs': segs, 'poly': None})
            else:
                out.append('  {0} ({1}, plan "{2}"): {3} line(s) inside, no stair flights in them -> automatic layout '
                           'inside the area'.format(lab, sp['lv'].Name, v.Name if v is not None else 'no plan view', len(segs)))
                jobs.append({'label': lab, 'base': sp['lv'], 'order': None, 'how': 'auto', 'segs': [], 'poly': sp['pts']})
    # ---------------- floors for every stair
    plans, skipped, lvl_notes = [], [], []
    for job in jobs:
        if job.get('poly') is not None:
            job['c'] = (sum(q[0] for q in job['poly']) / len(job['poly']), sum(q[1] for q in job['poly']) / len(job['poly']))
        else:
            bx = footprint(job['order'])
            job['c'] = ((bx[0] + bx[2]) / 2.0, (bx[1] + bx[3]) / 2.0)
    for job in jobs:
        base = job['base']
        if top_name:
            top = find_level(doc, top_name)
        elif height > 0:
            top = None
        else:
            top = next_storey(doc, base, lvl_notes)
            if top is None:
                skipped.append('{0}: no level at least {2:.0f} mm above "{1}" - give a stair height'.format(
                    job['label'], base.Name, MIN_STOREY_MM))
                continue
        if top is not None and top.Elevation <= base.Elevation + 1e-6:
            skipped.append('{0}: top level "{1}" is not above "{2}"'.format(job['label'], top.Name, base.Name))
            continue
        stop = repeat_stop(doc, base, repeat)
        if stop is not None and top is None:
            out.append('NOTE repeat above needs a top level - with a typed height only this floor is made')
        if stop is not None and stop.Elevation <= base.Elevation + 1e-6:
            skipped.append('{0}: repeat level "{1}" is not above "{2}"'.format(job['label'], stop.Name, base.Name))
            stop = None
        floors = floors_for(doc, base, top, stop, lvl_notes)
        keep = [floors[0]]
        for b_, t_ in floors[1:]:                                   # a floor with its own drawing / Area keeps it
            if any(j2 is not job and idv(j2['base'].Id) == idv(b_.Id) and abs(j2['c'][0] - job['c'][0]) < 1500.0 and
                   abs(j2['c'][1] - job['c'][1]) < 1500.0 for j2 in jobs):
                skipped.append('{0} on {1}: that floor has its own stair drawing / Area - kept'.format(job['label'], b_.Name))
            else:
                keep.append((b_, t_))
        floors = keep
        job['floors'] = floors
        for b_, t_ in floors:
            H = (t_.Elevation - b_.Elevation) / MMF if t_ is not None else height
            p = plan_floor(job, b_, t_, H, o)
            if p['skip']:
                skipped.append('{0} on {1}: {2}'.format(job['label'], b_.Name, p['skip']) if b_ is not base else p['skip'])
            else:
                plans.append(p)
    out.append('Floors: ' + ' | '.join('{0}: {1}'.format(j['label'], _lvl_names(j['floors'])) for j in jobs if 'floors' in j)[:300])
    out.append('Risers: {0}   max riser {1:.0f} mm{2}'.format(
        'FIT (riser near {0:.0f}, tread near {1:.0f}, inside the drawn outline)'.format(
            o['pref_riser'], o['tread'] if o['tread'] > 0 else o['pref_tread']) if o['fit'] else 'as many as drawn lines',
        o['max_riser'], ''))
    st = {'new': 0, 'del': 0, 'rail': 0, 'rows': [], 'fail': [], 'notes': [], 'levels': [], 'src': {}}
    warn = []
    for p in plans:
        warn += p['warn']

    def work():
        if not plans:
            return
        bases = {}
        for p in plans:
            bases.setdefault(idv(p['base'].Id), (p['base'], []))[1].append(p)
        for key in sorted(bases, key=lambda k: bases[k][0].Elevation):
            b_, ps = bases[key]
            old = old_stairs(doc, b_, [footprint(p['order']) for p in ps])
            if old:
                def kill(old=old):
                    for i in old:
                        try:
                            doc.Delete(i)
                            st['del'] += 1
                        except Exception:
                            pass
                in_tx(doc, 'B18 remove old stairs', kill)
        stype = in_tx(doc, 'B18 stair type', lambda: stair_type(
            doc, max(p['rh'] for p in plans), min(p['tread'] for p in plans),
            min(o['width'] if o['width'] > 0 else min(f['w'] for f in p['order']) for p in plans)))
        rtype = railing_type(doc) if rails else None
        counter = {}
        for p in sorted(plans, key=lambda q: (q['base'].Elevation, q['job']['label'])):
            base, top, order, rs, tr = p['base'], p['top'], p['order'], p['rs'], p['tread']
            counter[idv(base.Id)] = counter.get(idv(base.Id), 0) + 1
            n = counter[idv(base.Id)]
            tag = '{0}|{1}|{2}'.format(TAG, base.Name, n)
            where = '{0}->{1}'.format(base.Name, top.Name if top is not None else '{0:.0f} mm'.format(p['H']))
            del REVIT_ERRORS[:]
            try:
                method = 'from the lines'
                try:
                    sid, rh_real, notes = build_stair(doc, base, top, p['H'] * MMF, order, rs, tr, o['width'], stype, tag)
                    st['src'].setdefault(id(p['job']), (sid, base.Elevation, base.Name))
                except Exception as ex1:
                    src = st['src'].get(id(p['job']))
                    if src is None or top is None:
                        raise
                    why1 = REVIT_ERRORS[-1] if REVIT_ERRORS else (str(ex1).splitlines() or ['?'])[0]
                    log('lines failed on {0}: {1} -> copying the stair of {2}'.format(where, why1, src[2]))
                    del REVIT_ERRORS[:]
                    sid = in_tx(doc, 'B18 copy stair', lambda: copy_stair(
                        doc, src[0], base.Elevation - src[1], base, top, tag, o['max_riser']))
                    rh_real, notes = 0.0, []
                    method = 'COPIED from {0} (lines failed: {1})'.format(src[2], why1[:70])
                st['new'] += 1
                if base.Name not in st['levels']:
                    st['levels'].append(base.Name)
                s_el = doc.GetElement(sid)
                try:
                    act = s_el.ActualRisersNumber
                    rh_real = s_el.ActualRiserHeight / MMF
                except Exception:
                    act = sum(rs)
                if method.startswith('COPIED') and rh_real > o['max_riser'] + 0.5:
                    st['notes'].append('{0}: the copy has riser {1:.0f} mm (storey height differs) - check it'.format(where, rh_real))
                ws = '/'.join('{0:.0f}'.format(o['width'] if o['width'] > 0 else f['w']) for f in order)
                st['rows'].append('  {0}  {1}: {2} flight(s) {3} risers ({4} built) | riser {5:.1f} x tread {6:.0f} | width {7} | '
                                  'up by {8} | {10}{9}'.format(
                                      where, p['job']['label'], len(order), '+'.join(str(r) for r in rs), act, rh_real,
                                      float(tr), ws, p['how'],
                                      ' | ' + p['fit_note'] if p.get('fit_note') and p['base'] is p['job']['base'] else '', method))
                st['notes'] += ['{0} {1}: {2}'.format(where, p['job']['label'], x) for x in notes]
                try:
                    have = list(s_el.GetAssociatedRailings())
                except Exception:
                    have = []
                if rtype is not None and not have:
                    def rail(sid=sid):
                        try:
                            ids = Railing.Create(doc, sid, rtype.Id, RailingPlacementPosition.Treads)
                            st['rail'] += len(list(ids))
                        except Exception as ex:
                            if 'already has associated railings' not in str(ex):
                                st['notes'].append('{0} railing: {1}'.format(where, str(ex)[:80]))
                    in_tx(doc, 'B18 railings', rail)
                elif rtype is None and have:
                    def unrail(have=have):
                        for r_ in have:
                            doc.Delete(r_)
                    in_tx(doc, 'B18 no railings', unrail)
                else:
                    st['rail'] += len(have)
            except Exception as ex:
                why = REVIT_ERRORS[-1] if REVIT_ERRORS else (str(ex).splitlines() or ['?'])[0]
                st['fail'].append('{0} {1}: Revit could not make it - {2}'.format(where, p['job']['label'], why[:140]))

    tg = TransactionGroup(doc, 'B18 Stairs')
    tg.Start()
    try:
        work()
    except Exception:
        tg.RollBack()
        raise
    if make:
        tg.Assimilate()
    else:
        tg.RollBack()
        out.insert(0, 'PREVIEW (Make it = False): built to test, then rolled back - nothing changed')
    out.append('Stairs: {0} {1}, {2} old B18 stair(s) replaced, {3} railing(s), type "{4}"'.format(
        st['new'], 'made' if make else 'would be made', st['del'], st['rail'], TYPE_NAME))
    if st['levels']:
        out.append('{0} on: {1}'.format('Built' if make else 'Would be built', ', '.join(st['levels'])))
    expected = sum(len(j['floors']) for j in jobs if 'floors' in j)
    out.append('Storeys: {0} expected, {1} {2}{3}'.format(expected, st['new'], 'built' if make else 'would be built',
                                                         '' if st['new'] == expected else '  <-- NOT ALL BUILT, see below'))
    out += st['rows']
    out += lvl_notes
    out += warn
    for s_ in skipped[:8]:
        out.append('SKIPPED ' + s_)
    for f_ in st['fail'][:6]:
        out.append('FAILED ' + f_)
    for n_ in st['notes'][:6]:
        out.append('NOTE ' + n_)
    out.append('Run again = these stairs are replaced (no doubles).  Wrong way up? Run with Flip.')
    log('\n'.join(out))
    return out
