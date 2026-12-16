# =====================================================================
#  CAD2BIM - B08 ROOF FROM REVIT LINES OR CAD   (Revit 2026)   v2
#  Roof outline from ONE of:
#    a) a CAD file path (input 0)    -> the script links it (mm, origin) if it is not linked yet
#    b) a linked CAD                 -> selected in Revit, or part of its name in input 1
#    c) lines you draw in Revit      -> model / detail lines: select them, or set input 2 to the
#                                       line style (e.g. ROOF) to use those lines in the active view
#  Inputs (Dynamo Player / SD Tools button):
#    0  Roof from          LINES = lines you drew in the active view, CAD = a CAD, AUTO = lines if any, else CAD
#    1  CAD file to link   .dwg / .dxf path ('' = no new link)                          (CAD)
#    2  CAD name contains  '' = the CAD selected in Revit (or the only CAD linked)      (CAD)
#    3  Line style         '' = all lines in the active view, or e.g. ROOF; selected lines are used first  (LINES)
#    4  Layer contains     '' = the layer with the biggest closed roof outline          (CAD)
#    5  Level              '' = the level of the plan view you run from (else the top level) - the eaves sit on it
#    6  Ridge height mm    0 = not used (default) - the roof gets the SLOPE you give; >0 = slope worked out from it
#    7  Slope deg          the roof slope on every eave edge (default 25; 0 = flat). Change it in Revit any time
#    8  Roof type          '' = make 'S-RCC ROOF SLAB <thk>', or an existing roof type name
#    9  Thickness mm       for a new RCC roof type
#    10 Base offset mm
#    11 Mono high side     lean-to: N, S, E or W = the high side ('' = read the drawing)
#    12 Dry run            True = only report, nothing built
#  Run again = replaces the roofs it made before from the same source.  Dynamo CPython3 + IronPython.
# =====================================================================
import clr, math, os, traceback
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *
from collections import deque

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
    RAW = list(globals().get('ROOF_INPUTS', []))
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


SOURCE = str(_inp(0, 'AUTO')).strip().upper()[:1] or 'A'      # L / C / A
CAD_FILE = str(_inp(1, '')).strip().strip('"')
CAD_NAME_CONTAINS = str(_inp(2, '')).strip()
LINES_STYLE = str(_inp(3, '')).strip()
LAYER_CONTAINS = str(_inp(4, '')).strip()
LEVEL_NAME = str(_inp(5, '')).strip()
RIDGE_HEIGHT_MM = _num(6, 0)                              # 0 = not used: the slope input decides
SLOPE_DEG = _num(7, 25)
ROOF_TYPE_NAME = str(_inp(8, '')).strip()
THICKNESS_MM = _num(9, 150)
BASE_OFFSET_MM = _num(10, 0)
MONO_HIGH_SIDE = str(_inp(11, '')).strip()
DRY_RUN = _flag(12, False)


def tname_of(o):
    """.NET type name - isinstance() is unreliable in Dynamo CPython3"""
    try:
        return o.GetType().Name
    except Exception:
        return type(o).__name__


CURVE_TYPES = ('Arc', 'Ellipse', 'NurbSpline', 'HermiteSpline', 'CylindricalHelix')
_TX = {}


REVIT_MSGS = []
CAP_MODE = {'rollback': False}
try:
    class _Cap(IFailuresPreprocessor):                    # collects Revit's warnings / errors
        __namespace__ = 'CAD2BIM_B08'                     # needed for Dynamo CPython3 (pythonnet)
        def PreprocessFailures(self, fa):
            error = False
            for f in fa.GetFailureMessages():
                REVIT_MSGS.append('{0}: {1}'.format(f.GetSeverity(), f.GetDescriptionText()))
                try:
                    if f.GetSeverity() == FailureSeverity.Warning:
                        fa.DeleteWarning(f)               # harmless warnings (e.g. slightly off axis) never block the roof
                    else:
                        error = True
                except Exception:
                    pass
            if error and CAP_MODE['rollback']:
                return FailureProcessingResult.ProceedWithRollBack   # undo only the slope step, keep the flat roof
            return FailureProcessingResult.Continue
except Exception:
    _Cap = None


def tx_start():
    if DYNAMO:
        TransactionManager.Instance.EnsureInTransaction(doc)
    elif 't' not in _TX:
        _TX['t'] = Transaction(doc, 'CAD2BIM roof')
        if _Cap is not None:
            try:
                o = _TX['t'].GetFailureHandlingOptions()
                o.SetFailuresPreprocessor(_Cap())
                _TX['t'].SetFailureHandlingOptions(o)
            except Exception:
                pass
        _TX['t'].Start()


def tx_done():
    if DYNAMO:
        TransactionManager.Instance.TransactionTaskDone()
    elif 't' in _TX:
        _TX.pop('t').Commit()


def tx_abort():
    if DYNAMO:
        TransactionManager.Instance.ForceCloseTransaction()
    elif 't' in _TX:
        t = _TX.pop('t')
        if t.HasStarted():
            t.RollBack()


# -*- coding: utf-8 -*-
import math

# --------------------------------------------------------------------------
# small vector helpers
# --------------------------------------------------------------------------
def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1])


def _mul(a, s):
    return (a[0] * s, a[1] * s)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _len(a):
    return math.hypot(a[0], a[1])


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _rot(p, ang):
    c, s = math.cos(ang), math.sin(ang)
    return (p[0] * c - p[1] * s, p[0] * s + p[1] * c)


def seg_length(s):
    return _dist(s[0], s[1])


def explode_polyline(points, closed=False):
    """List of points -> list of segments."""
    segs = []
    for i in range(len(points) - 1):
        if _dist(points[i], points[i + 1]) > 1e-6:
            segs.append((points[i], points[i + 1]))
    if closed and len(points) > 2 and _dist(points[-1], points[0]) > 1e-6:
        segs.append((points[-1], points[0]))
    return segs


# --------------------------------------------------------------------------
# infinite-line frame for a segment
# --------------------------------------------------------------------------
class LineFrame(object):
    """theta in [-tol, pi - tol), u = direction, n = left normal,
    c = signed offset of the infinite line, t0 < t1 = extent along u."""
    __slots__ = ('theta', 'u', 'n', 'c', 't0', 't1')

    def __init__(self, theta, c, t0, t1):
        self.theta = theta
        self.u = (math.cos(theta), math.sin(theta))
        self.n = (-math.sin(theta), math.cos(theta))
        self.c = c
        self.t0, self.t1 = (t0, t1) if t0 <= t1 else (t1, t0)

    def point(self, t):
        return _add(_mul(self.u, t), _mul(self.n, self.c))

    def length(self):
        return self.t1 - self.t0

    def mid(self):
        return self.point(0.5 * (self.t0 + self.t1))

    def endpoints(self):
        return self.point(self.t0), self.point(self.t1)


def _canon_theta(dx, dy, ang_tol_rad):
    th = math.atan2(dy, dx) % math.pi
    if th >= math.pi - ang_tol_rad:
        th -= math.pi
    return th


def frame_of(seg, ang_tol_rad):
    p, q = seg
    th = _canon_theta(q[0] - p[0], q[1] - p[1], ang_tol_rad)
    u = (math.cos(th), math.sin(th))
    n = (-math.sin(th), math.cos(th))
    c = 0.5 * (_dot(p, n) + _dot(q, n))
    return LineFrame(th, c, _dot(p, u), _dot(q, u))


def _project_into(frame, seg):
    """Express another (parallel) segment in `frame` coordinates."""
    p, q = seg
    c = 0.5 * (_dot(p, frame.n) + _dot(q, frame.n))
    t0, t1 = _dot(p, frame.u), _dot(q, frame.u)
    return c, min(t0, t1), max(t0, t1)


def _ang_diff(a, b):
    d = abs(a - b) % math.pi
    return min(d, math.pi - d)


def merge_intervals(intervals, gap=0.0):
    out = []
    for a, b in sorted(intervals):
        if out and a <= out[-1][1] + gap:
            if b > out[-1][1]:
                out[-1][1] = b
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def subtract_intervals(base, cuts):
    """base=(a,b) minus list of (a,b) -> list of remaining (a,b)."""
    pieces = [base]
    for ca, cb in cuts:
        nxt = []
        for a, b in pieces:
            if cb <= a or ca >= b:
                nxt.append((a, b))
                continue
            if ca > a:
                nxt.append((a, ca))
            if cb < b:
                nxt.append((cb, b))
        pieces = nxt
    return pieces


def group_collinear(frames, ang_tol_rad, off_tol, key=None):
    """Group LineFrames lying on the same infinite line.
    key(frame) -> extra value that must also match (e.g. wall thickness)."""
    groups = []   # each: {'ref': frame, 'items': [(c, t0, t1, frame)], 'key': k}
    for f in sorted(frames, key=lambda fr: -fr.length()):
        k = key(f) if key else None
        placed = False
        for g in groups:
            ref = g['ref']
            if _ang_diff(ref.theta, f.theta) > ang_tol_rad:
                continue
            if key and abs(g['key'] - k) > off_tol:
                continue
            p, q = f.endpoints()
            c, t0, t1 = _project_into(ref, (p, q))
            if abs(c - ref.c) <= off_tol:
                g['items'].append((c, t0, t1, f))
                placed = True
                break
        if not placed:
            groups.append({'ref': f, 'items': [(f.c, f.t0, f.t1, f)], 'key': k})
    return groups


# --------------------------------------------------------------------------
# GRIDS
# --------------------------------------------------------------------------
def _letters(skip=('I', 'O')):
    alpha = [ch for ch in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' if ch not in skip]
    for a in alpha:
        yield a
    for a in alpha:
        for b in alpha:
            yield a + b


def detect_grids(segs, min_len=2000.0, ang_tol_deg=1.0, off_tol=20.0,
                 min_piece=100.0, numbers_on='vertical', skip_letters=('I', 'O')):
    """Long straight lines on the grid layer -> named grid lines.
    Broken/duplicate pieces on the same line are merged into one grid."""
    tol = math.radians(ang_tol_deg)
    frames = [frame_of(s, tol) for s in segs if seg_length(s) >= min_piece]
    groups = group_collinear(frames, tol, off_tol)
    lines = []
    for g in groups:
        ref = g['ref']
        t0 = min(i[1] for i in g['items'])
        t1 = max(i[2] for i in g['items'])
        if t1 - t0 < min_len:
            continue
        c = sum(i[0] for i in g['items']) / len(g['items'])
        lines.append(LineFrame(ref.theta, c, t0, t1))

    # classify relative to the building's main grid direction (works for rotated plans)
    base = _dominant_angle([f.endpoints() for f in lines]) if lines else 0.0
    verticals, horizontals, angled = [], [], []
    for f in lines:
        deg = math.degrees(f.theta - base) % 180.0
        if abs(deg - 90.0) <= 5.0:
            verticals.append(f)
        elif deg <= 5.0 or deg >= 175.0:
            horizontals.append(f)
        else:
            angled.append(f)
    local = lambda f: _rot(f.mid(), -base)
    verticals.sort(key=lambda f: local(f)[0])
    horizontals.sort(key=lambda f: local(f)[1])
    angled.sort(key=lambda f: (local(f)[0], local(f)[1]))

    num_set, let_set = (verticals, horizontals) if numbers_on == 'vertical' else (horizontals, verticals)
    out = []
    for i, f in enumerate(num_set):
        out.append({'name': str(i + 1), 'p1': _ordered(f)[0], 'p2': _ordered(f)[1]})
    letters = _letters(skip_letters)
    for f in let_set:
        out.append({'name': next(letters), 'p1': _ordered(f)[0], 'p2': _ordered(f)[1]})
    for i, f in enumerate(angled):
        out.append({'name': 'X' + str(i + 1), 'p1': _ordered(f)[0], 'p2': _ordered(f)[1]})
    return out


def _ordered(f):
    """Start point bottom (for verticals) / left (for horizontals) so the
    grid bubbles end up on a consistent side."""
    a, b = f.endpoints()
    if abs(a[0] - b[0]) < abs(a[1] - b[1]):
        return (a, b) if a[1] <= b[1] else (b, a)
    return (a, b) if a[0] <= b[0] else (b, a)


# --------------------------------------------------------------------------
# COLUMNS (closed rectangles, polylines or 4 lines, with or without X / hatch)
# --------------------------------------------------------------------------
class _UF(object):
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, a):
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[ra] = rb


def _snap_nodes(points, snap):
    """Return node index per point; points within `snap` share a node."""
    cell = max(snap, 1e-3)
    grid = {}
    nodes = []
    ids = []
    for p in points:
        cx, cy = int(math.floor(p[0] / cell)), int(math.floor(p[1] / cell))
        found = None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for nid in grid.get((cx + dx, cy + dy), ()):
                    if _dist(nodes[nid], p) <= snap:
                        found = nid
                        break
                if found is not None:
                    break
            if found is not None:
                break
        if found is None:
            found = len(nodes)
            nodes.append(p)
            grid.setdefault((cx, cy), []).append(found)
        ids.append(found)
    return ids


def _dominant_angle(segs):
    """Angle (radians, in [-45deg, 45deg)) carrying the most line length mod 90deg."""
    bins = {}
    for s in segs:
        L = seg_length(s)
        if L < 1e-6:
            continue
        a = math.degrees(math.atan2(s[1][1] - s[0][1], s[1][0] - s[0][0])) % 90.0
        b = int(round(a * 2.0)) % 180       # 0.5 degree bins
        bins[b] = bins.get(b, 0.0) + L
    if not bins:
        return 0.0
    best = max(bins.items(), key=lambda kv: kv[1])[0]
    deg = best / 2.0
    if deg >= 45.0:
        deg -= 90.0
    return math.radians(deg)


def _round_to(v, step):
    return step * round(v / step) if step else v


def detect_columns(segs, snap=5.0, min_size=150.0, max_size=2000.0,
                   round_to=5.0, corner_tol=15.0, dedup_dist=50.0):
    """Connected line groups whose bounding rectangle has a vertex at each
    corner -> rectangular columns. Diagonals / hatch lines are tolerated."""
    pts = []
    for s in segs:
        pts.append(s[0])
        pts.append(s[1])
    if not pts:
        return [], {'components': 0, 'rejected': 0, 'duplicates': 0}
    node = _snap_nodes(pts, snap)
    uf = _UF(max(node) + 1)
    for i in range(len(segs)):
        uf.union(node[2 * i], node[2 * i + 1])
    comps = {}
    for i, s in enumerate(segs):
        comps.setdefault(uf.find(node[2 * i]), []).append(s)

    found, rejected = [], 0
    for csegs in comps.values():
        if len(csegs) < 2:
            rejected += 1
            continue
        ang = _dominant_angle(csegs)
        loc = []
        for s in csegs:
            loc.append(_rot(s[0], -ang))
            loc.append(_rot(s[1], -ang))
        xs = [p[0] for p in loc]
        ys = [p[1] for p in loc]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        w, d = x1 - x0, y1 - y0
        if not (min_size <= w <= max_size and min_size <= d <= max_size):
            rejected += 1
            continue
        corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        if not all(min(_dist(c, p) for p in loc) <= corner_tol for c in corners):
            rejected += 1
            continue
        centre = _rot(((x0 + x1) / 2.0, (y0 + y1) / 2.0), ang)
        found.append({'center': centre,
                      'w': _round_to(w, round_to),
                      'd': _round_to(d, round_to),
                      'angle': ang,
                      'raw_w': w, 'raw_d': d})

    # concentric outlines (e.g. column + plaster line): keep the smaller one
    found.sort(key=lambda c: c['w'] * c['d'])
    kept, dups = [], 0
    for c in found:
        if any(_dist(c['center'], k['center']) <= dedup_dist for k in kept):
            dups += 1
            continue
        kept.append(c)
    kept.sort(key=lambda c: (round(c['center'][1], -1), c['center'][0]))
    return kept, {'components': len(comps), 'rejected': rejected, 'duplicates': dups}


def point_in_column(p, col, grow=10.0):
    loc = _rot(_sub(p, col['center']), -col['angle'])
    return abs(loc[0]) <= col['raw_w'] / 2.0 + grow and abs(loc[1]) <= col['raw_d'] / 2.0 + grow


# --------------------------------------------------------------------------
# WALLS (pairs of parallel lines -> centre lines)
# --------------------------------------------------------------------------
def _clean_lines(segs, tol, min_len=5.0):
    """Merge duplicate / overlapping collinear lines (common in CAD)."""
    frames = [frame_of(s, tol) for s in segs if seg_length(s) >= min_len]
    out = []
    for g in group_collinear(frames, tol, 1.0):
        ref = g['ref']
        c = sum(i[0] for i in g['items']) / len(g['items'])
        for a, b in merge_intervals([(i[1], i[2]) for i in g['items']], gap=1.0):
            out.append(LineFrame(ref.theta, c, a, b))
    return out


def detect_wall_pieces(segs, min_t=75.0, max_t=400.0, ang_tol_deg=1.0,
                       min_overlap=100.0, thk_round=5.0):
    """Return raw wall centre-line pieces (LineFrame, thickness)."""
    tol = math.radians(ang_tol_deg)
    lines = _clean_lines(segs, tol)
    pieces = []
    paired = [False] * len(lines)
    for i, a in enumerate(lines):
        cands = {1: [], -1: []}
        for j, b in enumerate(lines):
            if i == j or _ang_diff(a.theta, b.theta) > tol:
                continue
            p, q = b.endpoints()
            c, t0, t1 = _project_into(a, (p, q))
            off = c - a.c
            dist = abs(off)
            if dist < min_t - 0.5 or dist > max_t + 0.5:
                continue
            lo, hi = max(a.t0, t0), min(a.t1, t1)
            if hi - lo < min_overlap:
                continue
            cands[1 if off > 0 else -1].append((dist, lo, hi, off, j))
        for side in (1, -1):
            covered = []
            for dist, lo, hi, off, j in sorted(cands[side]):
                for ra, rb in subtract_intervals((lo, hi), covered):
                    if rb - ra >= min_overlap:
                        thk = _round_to(dist, thk_round)
                        pieces.append((LineFrame(a.theta, a.c + off / 2.0, ra, rb), thk))
                        paired[i] = paired[j] = True
                covered.append((lo, hi))
    unpaired = [lines[k] for k in range(len(lines)) if not paired[k]]
    return pieces, unpaired


def _door_points(door_segs, door_arcs):
    pts = []
    for s in door_segs:
        pts.extend([s[0], s[1], _mul(_add(s[0], s[1]), 0.5)])
    for a in door_arcs:
        pts.extend([a['c'], a['pm']])
    return pts


def build_walls(pieces, columns=(), door_segs=(), door_arcs=(), window_segs=(),
                ang_tol_deg=1.0, merge_tol=10.0, small_gap=None,
                door_min=600.0, door_max=2400.0, window_max=4000.0):
    """Merge collinear pieces, bridge gaps (junctions, doors, windows),
    and return (walls, doors, stats).

    wall  = {'frame': LineFrame, 'thk': mm}
    door  = {'wall': index, 'point': (x,y), 'width': mm, 'side': (nx,ny) or None,
             'hinge': (x,y) or None, 'u': (ux,uy)}
    """
    tol = math.radians(ang_tol_deg)
    frames = []
    thk_of = {}
    for f, thk in pieces:
        frames.append(f)
        thk_of[id(f)] = thk
    groups = group_collinear(frames, tol, merge_tol, key=lambda f: thk_of[id(f)])
    door_pts = _door_points(door_segs, door_arcs)
    win_pts = _door_points(window_segs, ())
    used_door_pts = set()

    walls, doors_tmp = [], []
    stats = {'bridged_junction': 0, 'bridged_door': 0, 'bridged_window': 0,
             'open_gaps': 0, 'gaps_at_columns': 0}
    for g in groups:
        ref = g['ref']
        thk = g['key']
        sg = small_gap if small_gap is not None else 450.0
        c = sum(i[0] for i in g['items']) / len(g['items'])
        line = LineFrame(ref.theta, c, 0, 0)
        ivs = merge_intervals([(i[1], i[2]) for i in g['items']], gap=1.0)
        cur = [ivs[0][0], ivs[0][1]]
        segments = []
        for a, b in ivs[1:]:
            gap = a - cur[1]
            gc = line.point((a + cur[1]) / 2.0)
            bridge = False
            door = None
            if any(point_in_column(gc, col) for col in columns):
                stats['gaps_at_columns'] += 1
            elif gap <= sg:
                bridge = True
                stats['bridged_junction'] += 1
            else:
                ev = _evidence(line, cur[1], a, thk, door_pts) if door_min <= gap <= door_max else []
                if ev:
                    bridge = True
                    stats['bridged_door'] += 1
                    for k in ev:
                        used_door_pts.add(k)
                    door = _make_door(line, cur[1], a, thk, door_arcs)
                elif gap <= window_max and _evidence(line, cur[1], a, thk, win_pts, lateral_extra=50.0):
                    bridge = True
                    stats['bridged_window'] += 1
                else:
                    stats['open_gaps'] += 1
            if bridge:
                if door:
                    doors_tmp.append(door)
                cur[1] = b
            else:
                segments.append(tuple(cur))
                cur = [a, b]
        segments.append(tuple(cur))
        for a, b in segments:
            walls.append({'frame': LineFrame(ref.theta, c, a, b), 'thk': thk})
    # map doors to final wall indices (a wall may be a bridged run)
    doors = []
    for door in doors_tmp:
        for wi, w in enumerate(walls):
            f = w['frame']
            if _ang_diff(f.theta, math.atan2(door['u'][1], door['u'][0]) % math.pi) > tol:
                continue
            t = _dot(door['point'], f.u)
            if abs(_dot(door['point'], f.n) - f.c) < 1.0 and f.t0 - 1 <= t <= f.t1 + 1:
                door['wall'] = wi
                doors.append(door)
                break

    unmatched = [p for k, p in enumerate(door_pts) if k not in used_door_pts]
    stats['door_points_unmatched'] = len(unmatched)
    return walls, doors, stats


def _evidence(line, ta, tb, thk, pts, lateral_extra=None):
    gap = tb - ta
    lat = (lateral_extra if lateral_extra is not None else max(gap, 1000.0)) + thk / 2.0
    hits = []
    for k, p in enumerate(pts):
        t = _dot(p, line.u)
        if ta - 100.0 <= t <= tb + 100.0 and abs(_dot(p, line.n) - line.c) <= lat:
            hits.append(k)
    return hits


def _make_door(line, ta, tb, thk, arcs):
    centre = line.point((ta + tb) / 2.0)
    side, hinge = None, None
    best = None
    for a in arcs:
        t = _dot(a['c'], line.u)
        lat = _dot(a['c'], line.n) - line.c
        if ta - 150.0 <= t <= tb + 150.0 and abs(lat) <= thk / 2.0 + 150.0:
            score = min(abs(t - ta), abs(t - tb))
            if best is None or score < best[0]:
                best = (score, a)
    if best:
        a = best[1]
        hinge = a['c']
        s = _dot(a['pm'], line.n) - line.c
        if abs(s) > 1.0:
            side = line.n if s > 0 else _mul(line.n, -1.0)
    return {'point': centre, 'width': tb - ta, 'side': side, 'hinge': hinge,
            'u': line.u, 'n': line.n}


def _intersect(f, g):
    det = f.u[0] * g.u[1] - f.u[1] * g.u[0]
    if abs(det) < 1e-9:
        return None
    p, q = f.point(0), g.point(0)
    d = _sub(q, p)
    s = (d[0] * g.u[1] - d[1] * g.u[0]) / det
    return _add(p, _mul(f.u, s))


def snap_wall_ends(walls, factor=1.0, min_angle_deg=10.0):
    """Extend / trim wall ends to meet the centre line of the wall they touch
    (L-corners and T-junctions) so Revit can join them cleanly."""
    min_ang = math.radians(min_angle_deg)
    orig = [(w['frame'].theta, w['frame'].c, w['frame'].t0, w['frame'].t1) for w in walls]
    snapped = 0
    for i, w in enumerate(walls):
        f = w['frame']
        for end in (0, 1):
            e = f.point(orig[i][2] if end == 0 else orig[i][3])
            best = None
            for j, v in enumerate(walls):
                if i == j:
                    continue
                g = LineFrame(orig[j][0], orig[j][1], orig[j][2], orig[j][3])
                if _ang_diff(f.theta, g.theta) < min_ang:
                    continue
                P = _intersect(f, g)
                if P is None:
                    continue
                lim = max(w['thk'], v['thk']) * factor + 10.0
                dist = _dist(P, e)
                if dist > lim:
                    continue
                tg = _dot(P, g.u)
                if not (g.t0 - lim <= tg <= g.t1 + lim):
                    continue
                if best is None or dist < best[0]:
                    best = (dist, P)
            if best:
                t = _dot(best[1], f.u)
                if end == 0:
                    f.t0 = t
                else:
                    f.t1 = t
                snapped += 1
        if f.t0 > f.t1:
            f.t0, f.t1 = f.t1, f.t0
    return snapped


# --------------------------------------------------------------------------
# PLINTH BEAMS (column to column along grid lines / alignments)
# --------------------------------------------------------------------------
def detect_plinth_beams(columns, grids=(), walls=(), align_tol=150.0,
                        max_span=9000.0, require_wall=False):
    pairs = set()
    lines = []
    for gr in grids:
        lines.append(frame_of((gr['p1'], gr['p2']), math.radians(1.0)))
    if not lines:
        # no grids: use rows / columns of aligned centres
        for axis in (0, 1):
            vals = sorted(set(round(c['center'][axis] / align_tol) for c in columns))
            for v in vals:
                p = (v * align_tol, 0.0) if axis == 0 else (0.0, v * align_tol)
                q = (p[0], p[1] + 1.0) if axis == 0 else (p[0] + 1.0, p[1])
                f = frame_of((p, q), math.radians(1.0))
                f.t0, f.t1 = -1e12, 1e12
                lines.append(f)
    for f in lines:
        on = []
        for k, c in enumerate(columns):
            if abs(_dot(c['center'], f.n) - f.c) <= align_tol:
                t = _dot(c['center'], f.u)
                if f.t0 - 1000.0 <= t <= f.t1 + 1000.0:
                    on.append((t, k))
        on.sort()
        for (ta, ka), (tb, kb) in zip(on, on[1:]):
            if 0 < tb - ta <= max_span:
                if require_wall and not _wall_between(columns[ka], columns[kb], walls, align_tol):
                    continue
                pairs.add((min(ka, kb), max(ka, kb)))
    connected = set()
    for a, b in pairs:
        connected.add(a)
        connected.add(b)
    lonely = [k for k in range(len(columns)) if k not in connected]
    return sorted(pairs), lonely


def _wall_between(ca, cb, walls, tol):
    m = _mul(_add(ca['center'], cb['center']), 0.5)
    for w in walls:
        f = w['frame']
        t = _dot(m, f.u)
        if abs(_dot(m, f.n) - f.c) <= w['thk'] / 2.0 + tol and f.t0 <= t <= f.t1:
            return True
    return False


# --------------------------------------------------------------------------
# one-call pipeline
# --------------------------------------------------------------------------
def recognise(layers, cfg):
    """layers = {'grid': {'segs':[], 'arcs':[]}, 'column':..., 'wall':..., 'door':..., 'window':...}
    cfg = the 'recognition' section of the config. Returns a result dict."""
    r = cfg
    grids = detect_grids(layers['grid']['segs'], min_len=r['grid_min_length_mm'],
                         numbers_on=r.get('grid_numbers_on', 'vertical'),
                         skip_letters=tuple(r.get('grid_skip_letters', ['I', 'O'])))
    columns, col_stats = detect_columns(layers['column']['segs'],
                                        min_size=r['column_min_mm'], max_size=r['column_max_mm'],
                                        round_to=r['column_round_mm'])
    pieces, unpaired = detect_wall_pieces(layers['wall']['segs'], min_t=r['wall_min_thk_mm'],
                                          max_t=r['wall_max_thk_mm'], min_overlap=r['wall_min_overlap_mm'])
    walls, doors, wall_stats = build_walls(pieces, columns, layers['door']['segs'], layers['door']['arcs'],
                                           layers['window']['segs'],
                                           small_gap=r['wall_junction_gap_mm'],
                                           door_min=r['door_min_width_mm'], door_max=r['door_max_width_mm'])
    snapped = snap_wall_ends(walls)
    beams, lonely = detect_plinth_beams(columns, grids, walls, align_tol=r['beam_align_tol_mm'],
                                        max_span=r['beam_max_span_mm'],
                                        require_wall=r.get('beam_only_under_walls', False))
    # drop tiny slivers and re-index doors onto the surviving walls
    keep, remap = [], {}
    for k, w in enumerate(walls):
        if w['frame'].length() >= r.get('wall_min_length_mm', 100.0):
            remap[k] = len(keep)
            keep.append(w)
    walls = keep
    doors = [d for d in doors if d.get('wall') in remap]
    for d in doors:
        d['wall'] = remap[d['wall']]
    stats = dict(wall_stats)
    stats.update(col_stats)
    stats['unpaired_wall_lines'] = len(unpaired)
    stats['wall_ends_snapped'] = snapped
    stats['columns_without_beam'] = len(lonely)
    return {'grids': grids, 'columns': columns, 'walls': walls, 'doors': doors,
            'beams': beams, 'lonely_columns': lonely, 'stats': stats}


# --------------------------------------------------------------------------
# GRID helpers: column marks (B-2) and outer grid outline (slab fallback)
# --------------------------------------------------------------------------
def _grid_frames(grids):
    return [(g['name'], frame_of((g['p1'], g['p2']), math.radians(1.0))) for g in grids]


def column_marks(columns, grids, tol=300.0):
    """Mark each column by the grid intersection it sits on, e.g. 'B-2'.
    Columns off-grid get 'C<n>'."""
    frames = _grid_frames(grids)
    marks, used, n = [], {}, 0
    for c in columns:
        near = []
        for name, f in frames:
            d = abs(_dot(c['center'], f.n) - f.c)
            if d <= tol:
                near.append((d, name, f))
        letter = [x for x in near if not x[1].isdigit()]
        number = [x for x in near if x[1].isdigit()]
        if letter and number:
            m = '{0}-{1}'.format(min(letter)[1], min(number)[1])
        else:
            n += 1
            m = 'C{0}'.format(n)
        used[m] = used.get(m, 0) + 1
        if used[m] > 1:
            m = '{0}({1})'.format(m, used[m])
        marks.append(m)
    return marks


def grid_outline(grids, offset=0.0):
    """Rectangle on the outermost grids (in the grids' own rotation),
    grown by `offset` mm. Returns 4 points or None."""
    if not grids:
        return None
    segs = [(g['p1'], g['p2']) for g in grids]
    base = _dominant_angle(segs)
    xs, ys = [], []
    for g in grids:
        a, b = _rot(g['p1'], -base), _rot(g['p2'], -base)
        if abs(a[0] - b[0]) < abs(a[1] - b[1]):      # vertical in local frame
            xs.append((a[0] + b[0]) / 2.0)
        else:
            ys.append((a[1] + b[1]) / 2.0)
    if len(xs) < 2 or len(ys) < 2:
        return None
    x0, x1, y0, y1 = min(xs) - offset, max(xs) + offset, min(ys) - offset, max(ys) + offset
    return [_rot(p, base) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]


def polygon_area(pts):
    a = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % len(pts)]
        a += x1 * y2 - x2 * y1
    return abs(a) / 2.0


# --------------------------------------------------------------------------
# ROOF: eaves outline loops + which edges define slope (from ridge/hip lines)
# --------------------------------------------------------------------------
def chain_loops(segs, snap=10.0):
    """Join outline segments into closed loops of points (no repeated end)."""
    pts = []
    for s in segs:
        pts.append(s[0])
        pts.append(s[1])
    if not pts:
        return []
    node = _snap_nodes(pts, snap)
    coords = {}
    for i, n in enumerate(node):
        coords.setdefault(n, pts[i])
    adj = {}
    edges = []
    for i in range(len(segs)):
        a, b = node[2 * i], node[2 * i + 1]
        if a == b:
            continue
        k = len(edges)
        edges.append((a, b))
        adj.setdefault(a, []).append(k)
        adj.setdefault(b, []).append(k)
    used = [False] * len(edges)
    loops = []
    for k0 in range(len(edges)):
        if used[k0]:
            continue
        start, cur = edges[k0]
        used[k0] = True
        path = [start, cur]
        closed = False
        while True:
            nxt = None
            for k in adj.get(cur, []):
                if not used[k]:
                    nxt = k
                    break
            if nxt is None:
                break
            used[nxt] = True
            a, b = edges[nxt]
            cur = b if a == cur else a
            if cur == start:
                closed = True
                break
            path.append(cur)
        if closed and len(path) >= 3:
            loops.append([coords[n] for n in path])
    return loops


def simplify_loop(pts, ang_tol_deg=0.5, min_edge=5.0):
    out = list(pts)
    changed = True
    while changed and len(out) > 3:
        changed = False
        for i in range(len(out)):
            a, b, c = out[i - 1], out[i], out[(i + 1) % len(out)]
            if _dist(a, b) < min_edge:
                del out[i]
                changed = True
                break
            u, v = _sub(b, a), _sub(c, b)
            cr = abs(u[0] * v[1] - u[1] * v[0])
            if cr <= math.sin(math.radians(ang_tol_deg)) * _len(u) * _len(v) and _dot(u, v) > 0:
                del out[i]
                changed = True
                break
    return out


def _edge_defines_slope(e0, e1, ridges, tol):
    L = _dist(e0, e1)
    if L < 1e-6:
        return False
    u = _mul(_sub(e1, e0), 1.0 / L)
    for r0, r1 in ridges:
        rl = _dist(r0, r1)
        if rl < 1e-6:
            continue
        ru = _mul(_sub(r1, r0), 1.0 / rl)
        par = abs(u[0] * ru[1] - u[1] * ru[0]) < math.sin(math.radians(2.0))
        if par:
            # ridge lying on this edge = the high edge of a mono-pitch roof -> no slope
            d = abs((r0[0] - e0[0]) * u[1] - (r0[1] - e0[1]) * u[0])
            t0, t1 = sorted((_dot(_sub(r0, e0), u), _dot(_sub(r1, e0), u)))
            if d <= tol and min(t1, L) - max(t0, 0.0) > 0.5 * min(rl, L):
                return False
            continue
        if abs(_dot(u, ru)) > math.cos(math.radians(30.0)):
            continue
        for p in (r0, r1):
            t = _dot(_sub(p, e0), u)
            d = abs((p[0] - e0[0]) * u[1] - (p[1] - e0[1]) * u[0])
            if d <= tol and tol < t < L - tol:
                return False           # ridge ends in the middle of this edge -> gable end
    return True


def _unit_of(e):
    L = _dist(e[0], e[1])
    return _mul(_sub(e[1], e[0]), 1.0 / L) if L > 1e-9 else (1.0, 0.0)


def _is_high_edge(e, ridges, tol):
    e0, e1 = e
    L = _dist(e0, e1)
    u = _unit_of(e)
    for r0, r1 in ridges:
        rl = _dist(r0, r1)
        if rl < 1e-6 or abs(u[0] * (r1[1] - r0[1]) / rl - u[1] * (r1[0] - r0[0]) / rl) >= math.sin(math.radians(2.0)):
            continue
        d = abs((r0[0] - e0[0]) * u[1] - (r0[1] - e0[1]) * u[0])
        t0, t1 = sorted((_dot(_sub(r0, e0), u), _dot(_sub(r1, e0), u)))
        if d <= tol and min(t1, L) - max(t0, 0.0) > 0.5 * min(rl, L):
            return True
    return False


def roof_footprints(outline_segs, ridge_segs, snap=10.0, tol=75.0, min_area_m2=1.0):
    """[{'points': [...], 'slopes': [bool per edge i->i+1]}] - edges with
    slopes=False are gables / high edges, exactly as drawn in CAD."""
    out = []
    for loop in chain_loops(outline_segs, snap):
        pts = simplify_loop(loop)
        if len(pts) < 3 or polygon_area(pts) < min_area_m2 * 1e6:
            continue
        n = len(pts)
        edges = [(pts[i], pts[(i + 1) % n]) for i in range(n)]
        slopes = [_edge_defines_slope(a, b, ridge_segs, tol) for a, b in edges]
        high = [i for i in range(n) if _is_high_edge(edges[i], ridge_segs, tol)]
        if high:
            # mono-pitch: only the edges parallel to the high edge (the low eaves) slope
            hu = [_unit_of(edges[i]) for i in high]
            slopes = [(i not in high) and any(abs(_dot(_unit_of(edges[i]), h)) > math.cos(math.radians(2.0))
                                              for h in hu) for i in range(n)]
        out.append({'points': pts, 'slopes': slopes})
    out.sort(key=lambda f: -polygon_area(f['points']))
    return out


# --------------------------------------------------------------------------
# ROOF: outline and ridge/hip/valley lines on the SAME layer
# --------------------------------------------------------------------------
def _split_at_t_junctions(segs, snap):
    """Split segments where another segment's endpoint lies on their interior."""
    ends = []
    for s in segs:
        ends.append(s[0])
        ends.append(s[1])
    out = []
    for a, b in segs:
        L = _dist(a, b)
        if L < 1e-6:
            continue
        u = _mul(_sub(b, a), 1.0 / L)
        cuts = []
        for p in ends:
            t = _dot(_sub(p, a), u)
            if snap < t < L - snap and abs((p[0] - a[0]) * u[1] - (p[1] - a[1]) * u[0]) <= snap:
                cuts.append(t)
        prev = 0.0
        for t in sorted(set(round(c, 3) for c in cuts)) + [L]:
            if t - prev > snap:
                out.append((_add(a, _mul(u, prev)), _add(a, _mul(u, t))))
                prev = t
    return out


def _signed_area(pts):
    a = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % len(pts)]
        a += x1 * y2 - x2 * y1
    return a / 2.0


def point_in_polygon(p, poly):
    x, y = p
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xi = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if xi > x:
                inside = not inside
    return inside


def split_outline_and_ridges(segs, snap=10.0, min_area_m2=1.0):
    """One drawing with eaves + ridges + hips + valleys -> (outline_segs, ridge_segs).
    The outline is the outer face of each connected line group (planar face
    tracing); everything else is treated as ridge / hip / valley lines.
    Outlines nested inside another outline (fascia, gutter lines) are dropped."""
    segs = _split_at_t_junctions(segs, snap)
    pts = []
    for s in segs:
        pts.append(s[0])
        pts.append(s[1])
    if not pts:
        return [], []
    node = _snap_nodes(pts, snap)
    coords = {}
    for i, n in enumerate(node):
        coords.setdefault(n, pts[i])
    nbrs = {}
    for i in range(len(segs)):
        a, b = node[2 * i], node[2 * i + 1]
        if a != b:
            nbrs.setdefault(a, set()).add(b)
            nbrs.setdefault(b, set()).add(a)
    order = {}
    for v, ns in nbrs.items():
        cv = coords[v]
        order[v] = sorted(ns, key=lambda w: math.atan2(coords[w][1] - cv[1], coords[w][0] - cv[0]))
    used = set()
    faces = []
    for u in nbrs:
        for v in nbrs[u]:
            if (u, v) in used:
                continue
            face, a, b = [], u, v
            for _ in range(10000):
                used.add((a, b))
                face.append(a)
                lst = order[b]
                k = lst.index(a)
                c = lst[(k - 1) % len(lst)]          # next edge clockwise from (b -> a)
                a, b = b, c
                if (a, b) == (u, v):
                    break
            faces.append(face)
    # outer face of each component = the face with the largest |area| among faces of that component
    uf = _UF(max(nbrs) + 1)
    for u in nbrs:
        for v in nbrs[u]:
            uf.union(u, v)
    best = {}
    for f in faces:
        poly = [coords[n] for n in f]
        ar = abs(_signed_area(poly))
        r = uf.find(f[0])
        if r not in best or ar > best[r][0]:
            best[r] = (ar, f)
    loops = [(ar, f) for ar, f in best.values() if ar >= min_area_m2 * 1e6]
    loops.sort(key=lambda x: -x[0])
    kept = []
    for ar, f in loops:
        poly = [coords[n] for n in f]
        if any(point_in_polygon(poly[0], [coords[n] for n in k]) for k in kept):
            continue                                  # nested outline (fascia / gutter)
        kept.append(f)
    outline_edges = set()
    outline = []
    for f in kept:
        for i in range(len(f)):
            a, b = f[i], f[(i + 1) % len(f)]
            if a != b and (a, b) not in outline_edges and (b, a) not in outline_edges:
                outline_edges.add((a, b))
                outline.append((coords[a], coords[b]))
    ridges = []
    for i in range(len(segs)):
        a, b = node[2 * i], node[2 * i + 1]
        if a != b and (a, b) not in outline_edges and (b, a) not in outline_edges:
            ridges.append(segs[i])
    return outline, ridges


# --------------------------------------------------------------------------
# ROOF: robust eaves outline for messy drawings (double lines, small gaps,
# gutters, hatching). Rasterise -> flood fill outside -> trace -> snap the
# traced edges back onto the real CAD lines so the result follows the CAD.
# --------------------------------------------------------------------------
def _douglas_peucker(pts, tol):
    if len(pts) < 3:
        return pts
    a, b = pts[0], pts[-1]
    L = _dist(a, b)
    best, idx = -1.0, 0
    for i in range(1, len(pts) - 1):
        p = pts[i]
        if L < 1e-9:
            d = _dist(p, a)
        else:
            d = abs((b[0] - a[0]) * (a[1] - p[1]) - (a[0] - p[0]) * (b[1] - a[1])) / L
        if d > best:
            best, idx = d, i
    if best <= tol:
        return [a, b]
    left = _douglas_peucker(pts[:idx + 1], tol)
    right = _douglas_peucker(pts[idx:], tol)
    return left[:-1] + right


def _line_intersection(p1, u1, p2, u2):
    det = u1[0] * u2[1] - u1[1] * u2[0]
    if abs(det) < 1e-9:
        return None
    d = _sub(p2, p1)
    s = (d[0] * u2[1] - d[1] * u2[0]) / det
    return _add(p1, _mul(u1, s))


def raster_outlines(segs, res=None, close_mm=150.0, opening_mm=350.0, min_area_m2=4.0):
    """Outer eaves polygons of a line drawing, snapped to the CAD lines."""
    from collections import deque
    segs = [s for s in segs if seg_length(s) > 1.0]
    if not segs:
        return []
    xs = [p[0] for s in segs for p in s]
    ys = [p[1] for s in segs for p in s]
    W, H = max(xs) - min(xs), max(ys) - min(ys)
    if res is None:
        res = max(20.0, min(100.0, max(W, H) / 500.0))
    k = max(1, int(math.ceil(close_mm / 2.0 / res)))          # dilation closes gaps up to close_mm
    pad = k + 3
    x0, y0 = min(xs) - pad * res, min(ys) - pad * res
    nx, ny = int(W / res) + 2 * pad + 2, int(H / res) + 2 * pad + 2
    grid = bytearray(nx * ny)                                  # 1 = line
    for (ax, ay), (bx, by) in segs:
        L = math.hypot(bx - ax, by - ay)
        n = max(1, int(L / (res * 0.5)))
        for i in range(n + 1):
            t = float(i) / n
            cx = int((ax + (bx - ax) * t - x0) / res)
            cy = int((ay + (by - ay) * t - y0) / res)
            for dx in range(-k, k + 1):
                for dy in range(-k, k + 1):
                    xx, yy = cx + dx, cy + dy
                    if 0 <= xx < nx and 0 <= yy < ny:
                        grid[yy * nx + xx] = 1
    outside = bytearray(nx * ny)
    q = deque([0])
    outside[0] = 1
    while q:
        c = q.popleft()
        cx, cy = c % nx, c // nx
        for xx, yy in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
            if 0 <= xx < nx and 0 <= yy < ny:
                j = yy * nx + xx
                if not outside[j] and not grid[j]:
                    outside[j] = 1
                    q.append(j)
    inside = bytearray(1 if not outside[i] else 0 for i in range(nx * ny))
    # opening (erode then dilate) removes gutters, downpipes and other thin attachments
    r = k + int(math.ceil(opening_mm / res))

    def run1d(src, horizontal, erode):
        out = bytearray(nx * ny)
        outer, inner = (ny, nx) if horizontal else (nx, ny)
        for a in range(outer):
            idx = [(a * nx + b) if horizontal else (b * nx + a) for b in range(inner)]
            pre = [0] * (inner + 1)
            for b in range(inner):
                pre[b + 1] = pre[b] + src[idx[b]]
            for b in range(inner):
                lo, hi = b - r, b + r + 1
                if erode:
                    if lo >= 0 and hi <= inner and pre[hi] - pre[lo] == 2 * r + 1:
                        out[idx[b]] = 1
                else:
                    if pre[min(hi, inner)] - pre[max(lo, 0)] > 0:
                        out[idx[b]] = 1
        return out
    inside = run1d(run1d(inside, True, True), False, True)
    inside = run1d(run1d(inside, True, False), False, False)
    # boundary edges between inside and outside cells, as directed unit edges (inside on the left)
    # rebuild as multimap to be safe at pinch points
    nxt = {}
    for yy in range(ny):
        for xx in range(nx):
            if not inside[yy * nx + xx]:
                continue
            if yy == 0 or not inside[(yy - 1) * nx + xx]:
                nxt.setdefault((xx, yy), []).append((xx + 1, yy))
            if xx == nx - 1 or not inside[yy * nx + xx + 1]:
                nxt.setdefault((xx + 1, yy), []).append((xx + 1, yy + 1))
            if yy == ny - 1 or not inside[(yy + 1) * nx + xx]:
                nxt.setdefault((xx + 1, yy + 1), []).append((xx, yy + 1))
            if xx == 0 or not inside[yy * nx + xx - 1]:
                nxt.setdefault((xx, yy + 1), []).append((xx, yy))
    loops = []
    while nxt:
        start = next(iter(nxt))
        loop, cur = [start], start
        for _ in range(4 * nx * ny):
            lst = nxt.get(cur)
            if not lst:
                break
            n2 = lst.pop()
            if not lst:
                del nxt[cur]
            cur = n2
            if cur == start:
                break
            loop.append(cur)
        if len(loop) >= 4:
            loops.append([(x0 + px * res, y0 + py * res) for px, py in loop])
    polys = []
    for lp in loops:
        if _signed_area(lp) <= 0 or abs(_signed_area(lp)) < min_area_m2 * 1e6:
            continue                                   # holes / slivers
        # simplify the staircase: split at the extreme point so DP works on an open chain
        i0 = min(range(len(lp)), key=lambda i: (lp[i][0], lp[i][1]))
        ring = lp[i0:] + lp[:i0] + [lp[i0]]
        simp = _douglas_peucker(ring, 1.5 * res)[:-1]
        polys.append(_snap_polygon(simplify_loop(simp, 3.0, res), segs, (k + 4) * res, res * 0.5))
    return [p for p in polys if len(p) >= 3]


def _snap_polygon(poly, segs, tol, outside_allow=0.0):
    """Move every polygon edge onto the outermost CAD line that runs along it."""
    n = len(poly)
    ccw = _signed_area(poly) > 0
    lines = []
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        L = _dist(a, b)
        u = _mul(_sub(b, a), 1.0 / L) if L > 1e-9 else (1.0, 0.0)
        out_n = (u[1], -u[0]) if ccw else (-u[1], u[0])      # outward normal
        best = None
        for s in segs:
            sl = seg_length(s)
            if sl < 0.2 * L:
                continue
            su = _mul(_sub(s[1], s[0]), 1.0 / sl)
            if abs(u[0] * su[1] - u[1] * su[0]) > math.sin(math.radians(3.0)):
                continue
            off = _dot(_sub(s[0], a), out_n)
            if off < -tol or off > outside_allow:      # traced edge sits just outside the eaves line
                continue
            t0, t1 = sorted((_dot(_sub(s[0], a), u), _dot(_sub(s[1], a), u)))
            if min(t1, L) - max(t0, 0.0) < 0.3 * min(sl, L):
                continue
            if best is None or off > best[0]:
                best = (off, s[0])
        lines.append((best[1] if best else a, u))
    out = []
    for i in range(n):
        p1, u1 = lines[i - 1]
        p2, u2 = lines[i]
        x = _line_intersection(p1, u1, p2, u2)
        out.append(x if x is not None else poly[i])
    return simplify_loop(out, 0.5, 5.0)


def _vertices_from_lines(lines):
    out = []
    n = len(lines)
    for j in range(n):
        p1, u1 = lines[j - 1]
        p2, u2 = lines[j]
        x = _line_intersection(p1, u1, p2, u2)
        out.append(x if x is not None else p2)
    return out


def remove_small_steps(poly, max_mm=300.0):
    """Drop gutter / downpipe bumps and small steps (<= max_mm) from an eaves outline,
    keeping the main eaves line."""
    cos2 = math.cos(math.radians(2.0))
    for mode in ('bump', 'step'):
        changed = True
        while changed and len(poly) > 4:
            changed = False
            n = len(poly)
            E = [(poly[i], poly[(i + 1) % n]) for i in range(n)]
            L = [_dist(a, b) for a, b in E]
            U = [_unit_of(e) for e in E]
            for i in range(n):
                if L[i] > max_mm:
                    continue
                ip, i1, i2, i3 = (i - 1) % n, (i + 1) % n, (i + 2) % n, (i + 3) % n
                if mode == 'bump':
                    if L[i2] <= max_mm and _dot(U[i], U[i2]) < -cos2 and _dot(U[ip], U[i3]) > cos2:
                        a = E[ip][0]
                        off = abs((E[i3][0][0] - a[0]) * U[ip][1] - (E[i3][0][1] - a[1]) * U[ip][0])
                        if off < 20.0 and n - 3 >= 3:
                            lines = [(E[j][0], U[j]) for j in range(n) if j not in (i, i1, i2, i3)]
                            # i-1 and i+3 are one line now: keep i-1 only
                            poly = _vertices_from_lines(lines)
                            changed = True
                            break
                else:
                    if _dot(U[ip], U[i1]) > cos2:
                        keep = ip if L[ip] >= L[i1] else i1
                        lines = []
                        for j in range(n):
                            if j in (i, i1):
                                continue
                            lines.append((E[keep][0], U[keep]) if j == ip else (E[j][0], U[j]))
                        poly = _vertices_from_lines(lines)
                        changed = True
                        break
    return simplify_loop(poly, 0.5, 5.0)


def roof_footprints_auto(segs, tol=75.0, step_mm=300.0):
    """Clean drawings: exact planar outline. Messy drawings: raster fallback."""
    outline, ridges = split_outline_and_ridges(segs)
    fps = roof_footprints(outline, ridges, tol=tol)
    if fps:
        return fps, 'exact'
    out = []
    for poly in raster_outlines(segs):
        poly = remove_small_steps(poly, step_mm)
        on_edge = []
        n = len(poly)
        for s in segs:
            hit = False
            for i in range(n):
                a, b = poly[i], poly[(i + 1) % n]
                L = _dist(a, b)
                if L < 1e-6:
                    continue
                u = _mul(_sub(b, a), 1.0 / L)
                d0 = abs((s[0][0] - a[0]) * u[1] - (s[0][1] - a[1]) * u[0])
                d1 = abs((s[1][0] - a[0]) * u[1] - (s[1][1] - a[1]) * u[0])
                if d0 < 300 and d1 < 300:
                    hit = True
                    break
            if not hit:
                on_edge.append(s)
        slopes = [_edge_defines_slope(poly[i], poly[(i + 1) % n], on_edge, tol) for i in range(n)]
        out.append({'points': poly, 'slopes': slopes})
    out.sort(key=lambda f: -polygon_area(f['points']))
    return out, 'traced'

def ridge_half_span(poly):
    """Ridge height of a one-slope hip roof = tan(slope) x the half-size of the largest
    square (aligned with the building axes) that fits inside the eaves outline."""
    ang = _dominant_angle([(poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly))])
    P = [_rot(q, -ang) for q in poly]
    n = len(P)
    edges = [(P[i], P[(i + 1) % n]) for i in range(n)]

    def cheb(p, a, b):
        ux, uy = b[0] - a[0], b[1] - a[1]
        rx, ry = p[0] - a[0], p[1] - a[1]
        ts = [0.0, 1.0]
        for sgn in (1.0, -1.0):
            den = ux - sgn * uy
            if abs(den) > 1e-12:
                t = (rx - sgn * ry) / den
                if 0.0 < t < 1.0:
                    ts.append(t)
        return min(max(abs(rx - t * ux), abs(ry - t * uy)) for t in ts)

    def depth(p):
        return min(cheb(p, a, b) for a, b in edges)
    xs = [q[0] for q in P]
    ys = [q[1] for q in P]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    best, bp = 0.0, None
    step = max(x1 - x0, y1 - y0) / 120.0
    y = y0 + step / 2
    while y < y1:
        x = x0 + step / 2
        while x < x1:
            if point_in_polygon((x, y), P):
                dd = depth((x, y))
                if dd > best:
                    best, bp = dd, (x, y)
            x += step
        y += step
    if bp is not None:
        s = step / 10.0
        for i in range(-10, 11):
            for j in range(-10, 11):
                q = (bp[0] + i * s, bp[1] + j * s)
                if point_in_polygon(q, P):
                    best = max(best, depth(q))
    return best



SKIP_LAYER_WORDS = ('HATCH', 'TEXT', 'DIM', 'ANNO', 'TITLE', 'GRID', 'DEFPOINTS', 'VIEWPORT')
MMF = 1.0 / 304.8
out = []
MADE = []


def to_mm(v):
    return v / MMF


def pt(p):
    return (to_mm(p.X), to_mm(p.Y))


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
    """{layer: [segments]} in mm; arcs and splines are split into short straight pieces."""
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
            elif tn in CURVE_TYPES:
                try:
                    add(ln, [pt(p) for p in g.Tessellate()])
                except Exception:
                    pass
    top = cad.get_Geometry(opt)
    for g in top:
        if tname_of(g) == 'GeometryInstance':
            walk(g.GetInstanceGeometry(), None)
    return data


def type_name(t):
    p = t.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM)
    return p.AsString() if p else ''


DRAW_VIEWS = ('ViewPlan', 'ViewDrafting', 'ViewSection')


def active_view():
    """the plan the user works in - also when the Project Browser has the focus"""
    v = globals().get('ACTIVE_VIEW')                     # set by the SD Tools button / tests
    if v is None:
        v = doc.ActiveView
    if v is not None and tname_of(v) in DRAW_VIEWS and not v.IsTemplate:
        return v
    try:                                                  # an open plan window
        for uv in uidoc.GetOpenUIViews():
            ov = doc.GetElement(uv.ViewId)
            if ov is not None and tname_of(ov) == 'ViewPlan':
                return ov
    except Exception:
        pass
    for p in FilteredElementCollector(doc).OfClass(ViewPlan):   # the plan that holds lines
        try:
            if not p.IsTemplate and FilteredElementCollector(doc, p.Id).OfClass(CurveElement).GetElementCount():
                return p
        except Exception:
            pass
    return v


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
    """link the CAD file (mm, origin to origin) unless a CAD with that name is already linked"""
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
    o = DWGImportOptions()
    o.Unit = ImportUnit.Millimeter
    o.Placement = ImportPlacement.Origin
    o.ThisViewOnly = False
    tx_start()
    try:
        r = doc.Link(path, o, view)                       # IronPython: (ok, id)
    except Exception:
        r = doc.Link(path, o, view, ElementId.InvalidElementId)   # pythonnet: out parameter
    eid = r[-1] if isinstance(r, tuple) else r
    doc.Regenerate()
    c = doc.GetElement(eid)
    if c is None:
        raise Exception('Revit could not link ' + path)
    return c, 'linked now'


def pick_cad(level):
    if CAD_FILE:
        return link_cad(CAD_FILE, level)
    cads = list(FilteredElementCollector(doc).OfClass(ImportInstance))
    if CAD_NAME_CONTAINS:
        m = [c for c in cads if c.Category is not None and CAD_NAME_CONTAINS.lower() in c.Category.Name.lower()]
        if m:
            return m[0], 'by name'
        raise Exception('No linked CAD whose name contains "{0}". Linked: {1}'.format(
            CAD_NAME_CONTAINS, ', '.join(c.Category.Name for c in cads if c.Category is not None) or 'none'))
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
        raise Exception('No roof lines used ({0}) and no CAD linked. Draw the roof outline with lines in the '
                        'plan view you run from (or select them), or link a CAD / give a CAD file (input 1).'.format(LINE_HOW[0] if LINE_HOW else 'none'))
    raise Exception('Select the roof CAD in Revit first (or input 2 = part of its name). Linked CADs: ' +
                    ', '.join(c.Category.Name for c in cads if c.Category is not None))


LINE_HOW = []
MAX_VIEW_LINES = 200                                      # AUTO / LINES without selection: more lines = not a roof sketch
LINE_TYPES = ('ModelLine', 'DetailLine', 'ModelArc', 'DetailArc', 'ModelCurve', 'DetailCurve',
              'ModelNurbSpline', 'DetailNurbSpline', 'ModelEllipse', 'DetailEllipse', 'ModelHermiteSpline')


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
    """roof outline drawn with Revit lines: selected lines first, else lines of input-2 style in the active view"""
    picked = []
    try:
        for eid in uidoc.Selection.GetElementIds():
            e = doc.GetElement(eid)
            if e is not None and tname_of(e) in LINE_TYPES:
                picked.append(e)
    except Exception:
        pass
    how = 'selected lines'
    if not picked and SOURCE != 'C':                     # LINES and AUTO: the lines in the view
        av = active_view()
        pool = list(FilteredElementCollector(doc, av.Id).OfClass(CurveElement)) if av is not None else []
        want = LINES_STYLE.upper()
        picked = [e for e in pool if tname_of(e) in LINE_TYPES and (not want or want == 'ALL' or want in style_of(e).upper())]
        how = '{0} lines in view "{1}"'.format(('"' + LINES_STYLE + '"') if LINES_STYLE else 'all', av.Name if av is not None else '?')
    if how != 'selected lines' and not LINES_STYLE and len(picked) > MAX_VIEW_LINES:
        # a busy drawing view (CAD traced, annotation ...) - never turn all of it into a roof
        if SOURCE == 'L':
            raise Exception('This view has {0} lines - too many to be one roof outline. Select only the roof lines '
                            '(or give their line style, e.g. ROOF) and run again.'.format(len(picked)))
        return [], how + ' - {0} lines, too many: ignored (select the roof lines)'.format(len(picked)), 0
    segs = []
    for e in picked:
        try:
            segs.extend(curve_segs(e.GeometryCurve))
        except Exception:
            pass
    return segs, how, len(picked)


def pick_layers(layers):
    if LAYER_CONTAINS.strip():
        use = [n for n in layers if LAYER_CONTAINS.lower() in n.lower()]
        if not use:
            raise Exception('No layer containing "{0}". Layers: {1}'.format(LAYER_CONTAINS, ', '.join(sorted(layers))))
        return use
    # automatic: the layer whose drawing gives the biggest closed roof outline (prefer names with ROOF)
    best, best_score = None, 0.0
    for n, segs in layers.items():
        if len(segs) < 3 or any(w in n.upper() for w in SKIP_LAYER_WORDS):
            continue
        try:
            fps, _ = roof_footprints_auto(segs)
        except Exception:
            continue
        if not fps:
            continue
        score = sum(polygon_area(f['points']) for f in fps) * (3.0 if 'ROOF' in n.upper() else 1.0)
        if score > best_score:
            best, best_score = n, score
    if best is None:
        raise Exception('No layer with a closed roof outline. Layers: ' + ', '.join(sorted(layers)))
    return [best]


try:
    log('--- B08 roof v2 (DRY_RUN={0}) file "{1}" cad "{2}" lines "{3}" level "{4}" ridge {5} slope {6}'.format(
        DRY_RUN, CAD_FILE, CAD_NAME_CONTAINS, LINES_STYLE, LEVEL_NAME, RIDGE_HEIGHT_MM, SLOPE_DEG))
    all_lv = sorted(FilteredElementCollector(doc).OfClass(Level), key=lambda l: l.Elevation)
    if LEVEL_NAME:
        lv = [l for l in all_lv if l.Name.lower() == LEVEL_NAME.lower()] or \
             [l for l in all_lv if LEVEL_NAME.lower() in l.Name.lower()]
        if not lv:
            raise Exception('No level named "{0}". Levels: {1}'.format(LEVEL_NAME, ', '.join(l.Name for l in all_lv)))
        level = lv[0]
    else:                                                 # blank = the level of the plan you work in, else the top level
        level = None
        try:
            gl = active_view().GenLevel
            level = doc.GetElement(gl.Id) if gl is not None else None
        except Exception:
            level = None
        if level is None:
            level = all_lv[-1]
    line_segs, line_how, n_lines = ([], '', 0) if SOURCE == 'C' else read_revit_lines()
    LINE_HOW.append(line_how)
    if SOURCE == 'L' and not line_segs:
        raise Exception('Roof from LINES: no lines found ({0}). Draw the roof outline with model / detail lines '
                        'in this plan view (select them, or set the line style), or set Roof from = CAD.'.format(line_how))
    if line_segs:
        cad_name = 'REVIT LINES'
        use = [line_how]
        segs = line_segs
        src = '{0} Revit line(s) ({1})'.format(n_lines, line_how)
    else:
        cad, cad_how = pick_cad(level)
        if cad is None:                                   # dry run of a link
            raise Exception('Dry run: ' + cad_how + ' - set Dry run = False to link it and build the roof')
        cad_name = cad.Category.Name
        layers = read_layers(cad)
        use = pick_layers(layers)
        segs = []
        for n in use:
            segs.extend(layers[n])
        src = 'CAD "{0}" ({1}), layer(s) {2}'.format(cad_name, cad_how, ', '.join(use))
    fps, how = roof_footprints_auto(segs)
    if not fps:
        raise Exception('No closed roof outline found in ' + src + ' - the outline lines must meet / close')
    mono = {'N': (0.0, 1.0), 'S': (0.0, -1.0), 'E': (1.0, 0.0), 'W': (-1.0, 0.0)}.get(MONO_HIGH_SIDE.strip().upper()[:1])
    if mono:
        for f in fps:
            P = f['points']
            ccw = _signed_area(P) > 0
            sl = []
            for i in range(len(P)):
                a, b = P[i], P[(i + 1) % len(P)]
                L = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
                u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
                nrm = (u[1], -u[0]) if ccw else (-u[1], u[0])          # outward normal
                sl.append(nrm[0] * mono[0] + nrm[1] * mono[1] < -0.7)  # only the low eaves slope
            f['slopes'] = sl
    if RIDGE_HEIGHT_MM and RIDGE_HEIGHT_MM > 0:
        if mono:
            ext = max(max(p[0] * mono[0] + p[1] * mono[1] for p in f['points']) -
                      min(p[0] * mono[0] + p[1] * mono[1] for p in f['points']) for f in fps)
            tan = RIDGE_HEIGHT_MM / ext
        else:
            half = max(ridge_half_span(f['points']) for f in fps)
            tan = RIDGE_HEIGHT_MM / half
    else:
        tan = math.tan(math.radians(SLOPE_DEG or 0))
    flat = tan <= 1e-6
    if RIDGE_HEIGHT_MM and RIDGE_HEIGHT_MM > 0 and math.degrees(math.atan(tan)) > 60:
        out.append('CHECK: {0:.0f} deg is very steep - is the drawing at real size (mm)? '
                   'Use a smaller ridge height, or ridge 0 + a slope.'.format(math.degrees(math.atan(tan))))
    deg = math.degrees(math.atan(tan))
    summary = '{0}: {1} roof(s), outline {2}, {3}'.format(
        src, len(fps), how, 'FLAT' if flat else '{0:.2f} deg'.format(deg))
    for k, f in enumerate(fps):
        if flat:
            out.append('Roof {0}: {1} edges, flat, {2:.1f} m2'.format(k + 1, len(f['points']), polygon_area(f['points']) / 1e6))
        else:
            out.append('Roof {0}: {1} edges, {2} sloping at {3:.1f} deg, {4} gable/high, {5:.1f} m2'.format(
                k + 1, len(f['points']), sum(f['slopes']), deg, len(f['slopes']) - sum(f['slopes']),
                polygon_area(f['points']) / 1e6))
    if DRY_RUN:
        tx_done()                                         # a CAD linked just now stays (nothing else changed)
        out.insert(0, 'DRY RUN (nothing built): ' + summary)
    else:
        tag = 'CAD2BIM-ROOF|' + cad_name
        # own transactions in Dynamo too: step 1 (flat roof on the outline) must survive step 2 (slopes)
        if DYNAMO:
            TransactionManager.Instance.ForceCloseTransaction()
        else:
            tx_done()                                     # a CAD linked just now stays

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

        state = {}

        def step1():                                      # remove the old roof, make the type, flat roofs on the outline
            for r in list(FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Roofs).WhereElementIsNotElementType()):
                c = r.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
                if c is not None and (c.AsString() or '') == tag:
                    doc.Delete(r.Id)
            rtype = None
            want = ROOF_TYPE_NAME.strip() or 'S-RCC ROOF SLAB {0:.0f}'.format(THICKNESS_MM)
            for rt in FilteredElementCollector(doc).OfClass(RoofType):
                if type_name(rt).lower() == want.lower():
                    rtype = rt
            if rtype is None:
                base = [rt for rt in FilteredElementCollector(doc).OfClass(RoofType) if rt.GetCompoundStructure() is not None][0]
                rtype = base.Duplicate(want)
                mat = None
                for m in FilteredElementCollector(doc).OfClass(Material):
                    if m.Name == 'Concrete - Cast-in-Place Concrete':
                        mat = m.Id
                if mat is None:
                    mat = Material.Create(doc, 'Concrete - Cast-in-Place Concrete')
                rtype.SetCompoundStructure(CompoundStructure.CreateSingleLayerCompoundStructure(
                    MaterialFunctionAssignment.Structure, THICKNESS_MM * MMF, mat))
            state['rtype'] = rtype
            z = level.Elevation
            ws = None
            if doc.IsWorkshared:
                for w in FilteredWorksetCollector(doc).OfKind(WorksetKind.UserWorkset):
                    if w.Name == 'S-ZZ-Roof':
                        ws = w
                if ws is None and WorksetTable.IsWorksetNameUnique(doc, 'S-ZZ-Roof'):
                    ws = Workset.Create(doc, 'S-ZZ-Roof')
            state['roofs'] = []
            for fp in fps:
                P = fp['points']
                n = len(P)
                ca = CurveArray()
                mids = []
                for i in range(n):
                    a, b = P[i], P[(i + 1) % n]
                    ca.Append(Line.CreateBound(XYZ(a[0] * MMF, a[1] * MMF, z), XYZ(b[0] * MMF, b[1] * MMF, z)))
                    mids.append(((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0))
                try:                                      # Dynamo CPython3 (pythonnet): out parameter as a value
                    res = doc.Create.NewFootPrintRoof(ca, level, rtype, ModelCurveArray())
                except Exception:                         # IronPython (pyRevit button): out parameter by reference
                    res = doc.Create.NewFootPrintRoof(ca, level, rtype, clr.Reference[ModelCurveArray](ModelCurveArray()))
                roof = res[0] if isinstance(res, tuple) else res
                doc.Regenerate()
                for arr in roof.GetProfiles():
                    for mc in arr:
                        roof.set_DefinesSlope(mc, False)  # flat first - always buildable
                roof.get_Parameter(BuiltInParameter.ROOF_LEVEL_OFFSET_PARAM).Set(BASE_OFFSET_MM * MMF)
                roof.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(tag)
                if ws is not None:
                    try:
                        roof.get_Parameter(BuiltInParameter.ELEM_PARTITION_PARAM).Set(ws.Id.IntegerValue)
                    except Exception:
                        pass
                state['roofs'].append((roof.Id, fp, mids))

        REVIT_MSGS[:] = []
        st1 = run_tx('CAD2BIM roof - outline', step1, False)
        kept = [x for x in state.get('roofs', []) if doc.GetElement(x[0]) is not None]
        if not kept:
            raise Exception('Revit could not make a roof on this outline ({0}): {1}'.format(
                st1, '; '.join(REVIT_MSGS) or 'check that the outline lines meet and do not cross'))
        flat_ones = 0
        if not flat:
            for rid, fp, mids in kept:
                def step2(rid=rid, fp=fp, mids=mids):
                    roof = doc.GetElement(rid)
                    n = len(mids)
                    for arr in roof.GetProfiles():
                        for mc in arr:
                            cv = mc.GeometryCurve
                            m = ((to_mm(cv.GetEndPoint(0).X) + to_mm(cv.GetEndPoint(1).X)) / 2.0,
                                 (to_mm(cv.GetEndPoint(0).Y) + to_mm(cv.GetEndPoint(1).Y)) / 2.0)
                            k = min(range(n), key=lambda i: (mids[i][0] - m[0]) ** 2 + (mids[i][1] - m[1]) ** 2)
                            if fp['slopes'][k]:
                                roof.set_DefinesSlope(mc, True)
                                roof.set_SlopeAngle(mc, tan)
                    doc.Regenerate()
                REVIT_MSGS[:] = []
                try:
                    st2 = run_tx('CAD2BIM roof - slope', step2, True)
                except Exception as ex:
                    st2 = 'error ' + str(ex)
                r = doc.GetElement(rid)
                sloped = False
                try:
                    sloped = any(r.get_DefinesSlope(mc) for arr in r.GetProfiles() for mc in arr)
                except Exception:
                    pass
                if not sloped:
                    flat_ones += 1
                    log('slope rolled back ({0}): {1}'.format(st2, '; '.join(REVIT_MSGS)))
        rtype = state['rtype']
        out.insert(0, 'OK: ' + summary + ', type ' + type_name(rtype) + ', level ' + level.Name)
        if flat_ones:
            out.insert(1, 'NOTE: {0} roof(s) built FLAT on the outline - Revit could not slope them at {1:.0f} deg. '
                          'Set the slopes in Revit (select roof > Edit Footprint).'.format(flat_ones, deg))
except Exception as ex:
    try:
        tx_abort()
    except Exception:
        pass
    out.append('FAILED: ' + str(ex))
    log(traceback.format_exc())
log('\n'.join(out))
if DYNAMO:
    try:
        clr.AddReference('RevitAPIUI')
        from Autodesk.Revit.UI import TaskDialog
        td = TaskDialog('CAD2BIM - B08 Roof')
        td.MainInstruction = 'Roof failed' if any(l.startswith('FAILED') for l in out) else \
            ('Dry run - nothing built' if DRY_RUN else 'Roof built')
        td.MainContent = '\n'.join(out)[:1900]
        td.Show()
    except Exception:
        pass
OUT = out
