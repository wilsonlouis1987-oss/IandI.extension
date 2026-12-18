# -*- coding: utf-8 -*-
# =====================================================================
#  B24 AUTOMATIC STAIR GENERATOR  (Revit 2022+ ; tested target Revit 2026)        v1
#  A stair GUIDE LINE, a stair SHAFT BOUNDARY (closed lines, Revit or CAD) or a ROOM / AREA  ->  a complete, connected,
#  editable native Revit stair: straight / L / U / dog-leg / multi-flight, intermediate landings made automatically,
#  floor to floor, ground to every floor above, selected levels, or one continuous multi-storey stair.
#  Built on the B18 engine (b18_core.py: lines / CAD / Area finding, StairsEditScope, runs, sketched landings,
#  railings, FIT riser/tread).  This file = layout maths + validation + update / delete + 3D preview.
#  Runs in pyRevit (IronPython 2.7) and in Dynamo CPython3.  Spiral stairs are NOT built (reported).
#  PART 1 = pure maths (no Revit calls), tested offline.
# =====================================================================
import math, os, json

MMF = 1.0 / 304.8
_APPD = os.environ.get('APPDATA', '')
LOG24 = os.path.join(_APPD, 'pyRevit', 'B24_stair_generator_log.txt')
SET24 = os.path.join(_APPD, 'pyRevit', 'B24_settings.json')
TAG24 = 'B24 STAIR'
OPEN24 = 'B24 OPENING'
TYPE24 = 'B24 Stair'

CONFIGS24 = ['AUTO', 'STRAIGHT', 'L', 'U', 'DOGLEG', 'MULTI']
MODES24 = ['FLOOR', 'ALL', 'SELECTED', 'CONTINUOUS']

DEFAULTS24 = {
    'source': 'AUTO',          # AUTO = picked / selected geometry, else Area / Room named STAIR, else lines in the plan
    'area_text': 'STAIR',
    'layer': '',
    'use_lines': True,         # drawn tread lines inside the boundary are used as they are (B18 engine)
    'pick_ids': [],
    'mode': 'FLOOR',
    'base': '',                # '' = level of the source
    'top': '',                 # '' = next storey / highest level
    'levels': [],              # SELECTED mode
    'config': 'AUTO',
    'width': 0.0,              # 0 = as wide as the shaft allows (max 'wmax')
    'wmin': 900.0,
    'wmax': 1500.0,
    'pref_riser': 150.0,
    'max_riser': 190.0,
    'pref_tread': 300.0,
    'min_tread': 250.0,
    'landing': 0.0,            # landing depth, 0 = as deep as the flight is wide
    'gap': 150.0,              # well between the flights of a U stair (dog-leg = 0)
    'max_per_flight': 12,
    'headroom': 2000.0,
    'flip': False,             # False = stair starts at the 'start' end (guide line start / low end of the shaft)
    'turn': 'LEFT',            # side the stair turns to
    'rails': True,
    'cut_opening': False,      # cut a shaft opening in the floor above where the headroom needs one
    'multistory': True,        # CONTINUOUS: try to join the storeys into one Revit multistory stair
}


def log24(msg):
    try:
        with open(LOG24, 'a') as f:
            f.write(str(msg) + '\n')
    except Exception:
        pass


def load_settings24():
    d = dict(DEFAULTS24)
    try:
        with open(SET24, 'r') as f:
            d.update(json.load(f))
    except Exception:
        pass
    d['pick_ids'] = []
    return d


def save_settings24(d):
    try:
        keep = dict(d)
        keep['pick_ids'] = []
        with open(SET24, 'w') as f:
            json.dump(keep, f, indent=1)
    except Exception:
        pass


# ------------------------------------------------------------------ small geometry
def poly_area24(pts):
    n = len(pts)
    return sum(pts[i - 1][0] * pts[i][1] - pts[i][0] * pts[i - 1][1] for i in range(n)) / 2.0


def ccw24(pts):
    pts = list(pts)
    if poly_area24(pts) < 0:
        pts.reverse()
    return pts


def _in_poly24(pt, poly):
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


def _dseg24(pt, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 < 1e-9 else max(0.0, min(1.0, ((pt[0] - a[0]) * dx + (pt[1] - a[1]) * dy) / L2))
    return math.hypot(pt[0] - (a[0] + t * dx), pt[1] - (a[1] + t * dy))


def _near_poly24(pt, poly, tol):
    return _in_poly24(pt, poly) or any(_dseg24(pt, poly[i - 1], poly[i]) <= tol for i in range(len(poly)))


def chain_polygons24(segs, tol=30.0):
    """closed outlines made by line segments (mm): [(area, [pts])] biggest first. Lines not on a closed outline are ignored"""
    nodes = []

    def node_of(p):
        for i, q in enumerate(nodes):
            if abs(q[0] - p[0]) <= tol and abs(q[1] - p[1]) <= tol:
                return i
        nodes.append(p)
        return len(nodes) - 1
    edges = []
    for s in segs:
        a, b = node_of(s[0]), node_of(s[1])
        if a != b and (min(a, b), max(a, b)) not in [(min(e), max(e)) for e in edges]:
            edges.append((a, b))
    adj = {}
    for a, b in edges:
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    # drop dangling lines until every node has degree >= 2
    changed = True
    while changed:
        changed = False
        for n in list(adj.keys()):
            if len(adj[n]) < 2:
                for m in adj[n]:
                    adj[m].remove(n)
                del adj[n]
                changed = True
    seen, out = set(), []
    for start in list(adj.keys()):
        if start in seen:
            continue
        comp, stack = [], [start]
        while stack:
            n = stack.pop()
            if n in seen:
                continue
            seen.add(n)
            comp.append(n)
            stack.extend(adj[n])
        if any(len(adj[n]) != 2 for n in comp):             # branches: not a simple outline
            continue
        order = [comp[0]]
        prev, cur = None, comp[0]
        while True:
            nxt = [m for m in adj[cur] if m != prev]
            nxt = nxt[0] if nxt else None
            if nxt is None or nxt == order[0]:
                break
            order.append(nxt)
            prev, cur = cur, nxt
            if len(order) > len(comp):
                break
        if len(order) == len(comp) and len(order) >= 3:
            pts = [nodes[i] for i in order]
            out.append((abs(poly_area24(pts)), pts))
    out.sort(key=lambda r: -r[0])
    return out


def oriented_rect24(pts):
    """smallest rectangle aligned with a long edge -> (angle, u0, u1, v0, v1)  (u = long side)"""
    best = None
    n = len(pts)
    edges = sorted(((math.hypot(pts[(i + 1) % n][0] - pts[i][0], pts[(i + 1) % n][1] - pts[i][1]), i)
                    for i in range(n)), reverse=True)
    for _, i in edges[:6]:
        a = math.atan2(pts[(i + 1) % n][1] - pts[i][1], pts[(i + 1) % n][0] - pts[i][0])
        c, s = math.cos(a), math.sin(a)
        us = [p[0] * c + p[1] * s for p in pts]
        vs = [-p[0] * s + p[1] * c for p in pts]
        r = (max(us) - min(us)) * (max(vs) - min(vs))
        if best is None or r < best[0] - 1e-6:
            best = (r, a, min(us), max(us), min(vs), max(vs))
    _, a, u0, u1, v0, v1 = best
    if (v1 - v0) > (u1 - u0):
        a += math.pi / 2
        c, s = math.cos(a), math.sin(a)
        us = [p[0] * c + p[1] * s for p in pts]
        vs = [-p[0] * s + p[1] * c for p in pts]
        u0, u1, v0, v1 = min(us), max(us), min(vs), max(vs)
    return a, u0, u1, v0, v1


def _rect_in_poly(poly, a, u0, u1, v0, v1, step=100.0):
    c, s = math.cos(a), math.sin(a)

    def W(u, v):
        return (u * c - v * s, u * s + v * c)
    if u1 - u0 < 1 or v1 - v0 < 1:
        return False
    nu = max(2, int((u1 - u0) / step) + 1)
    nv = max(2, int((v1 - v0) / step) + 1)
    for i in range(nu + 1):
        for j in (0, nv):
            if not _near_poly24(W(u0 + (u1 - u0) * i / float(nu), v0 + (v1 - v0) * j / float(nv)), poly, 2.0):
                return False
    for j in range(nv + 1):
        for i in (0, nu):
            if not _near_poly24(W(u0 + (u1 - u0) * i / float(nu), v0 + (v1 - v0) * j / float(nv)), poly, 2.0):
                return False
    for p in poly:                                           # a corner of a concave outline sticking into the rectangle
        pu = p[0] * c + p[1] * s
        pv = -p[0] * s + p[1] * c
        if u0 + 2.0 < pu < u1 - 2.0 and v0 + 2.0 < pv < v1 - 2.0:
            return False
    return True


def best_rect24(poly):
    """the stair rectangle of a shaft outline -> (angle, u0, u1, v0, v1, fill_ratio, note).
    A rectangle outline is used as it is; an L / T / polygon outline -> the biggest rectangle inside it"""
    a, u0, u1, v0, v1 = oriented_rect24(poly)
    area = abs(poly_area24(poly))
    full = (u1 - u0) * (v1 - v0)
    if full > 0 and area >= 0.985 * full:
        return a, u0, u1, v0, v1, area / full, 'rectangular shaft'
    c, s = math.cos(a), math.sin(a)
    us = sorted(set(int(round(p[0] * c + p[1] * s)) for p in poly))
    vs = sorted(set(int(round(-p[0] * s + p[1] * c)) for p in poly))
    best = None
    if len(us) <= 14 and len(vs) <= 14:                      # rectilinear outline: exact search on the corner coordinates
        for i in range(len(us)):
            for j in range(i + 1, len(us)):
                for k in range(len(vs)):
                    for m in range(k + 1, len(vs)):
                        ar = (us[j] - us[i]) * (vs[m] - vs[k])
                        if best is not None and ar <= best[0]:
                            continue
                        if _rect_in_poly(poly, a, us[i], us[j], vs[k], vs[m]):
                            best = (ar, us[i], us[j], vs[k], vs[m])
    if best is None:                                         # free-form outline: shrink the bounding rectangle
        cu, cv = (u0 + u1) / 2.0, (v0 + v1) / 2.0
        sc = 1.0
        while sc > 0.2:
            hu, hv = (u1 - u0) * sc / 2.0, (v1 - v0) * sc / 2.0
            if _rect_in_poly(poly, a, cu - hu, cu + hu, cv - hv, cv + hv):
                best = (hu * hv * 4.0, cu - hu, cu + hu, cv - hv, cv + hv)
                break
            sc -= 0.02
    if best is None:
        return a, u0, u1, v0, v1, area / full if full else 0.0, 'outline too irregular - bounding rectangle used'
    _, bu0, bu1, bv0, bv1 = best
    if (bv1 - bv0) > (bu1 - bu0):                            # keep u = the long side
        a2 = a + math.pi / 2.0
        c2, s2 = math.cos(a2), math.sin(a2)
        pts = [(bu0, bv0), (bu1, bv0), (bu1, bv1), (bu0, bv1)]
        w = [(p[0] * c - p[1] * s, p[0] * s + p[1] * c) for p in pts]
        us2 = [p[0] * c2 + p[1] * s2 for p in w]
        vs2 = [-p[0] * s2 + p[1] * c2 for p in w]
        a, bu0, bu1, bv0, bv1 = a2, min(us2), max(us2), min(vs2), max(vs2)
    return a, bu0, bu1, bv0, bv1, area / full if full else 0.0, 'irregular shaft: biggest rectangle inside the outline'


# ------------------------------------------------------------------ frames: canonical (x along flight 1, y to the turn side) -> world
def _rot(v, left):
    return (-v[1], v[0]) if left else (v[1], -v[0])


def rect_frames24(rect, flip, turn, hint=None, allow_swap=True):
    """canonical frames of a shaft rectangle (angle, u0, u1, v0, v1): [dict(O, ex, ey, L, W, lane0=0)] best first.
    hint = (dx, dy) direction the stair should start towards (a guide line inside the boundary)"""
    a, u0, u1, v0, v1 = rect
    U = (math.cos(a), math.sin(a))
    V = (-math.sin(a), math.cos(a))
    left = str(turn or 'LEFT').upper().startswith('L')
    cand = []
    for axis in (0, 1):
        for sg in (1, -1):
            if axis == 0:
                ex = (U[0] * sg, U[1] * sg)
                L, W = u1 - u0, v1 - v0
            else:
                ex = (V[0] * sg, V[1] * sg)
                L, W = v1 - v0, u1 - u0
            ey = _rot(ex, left)
            # origin = the corner where x = 0, y = 0: x start of ex, y start of ey
            def start_of(vec):
                du = vec[0] * U[0] + vec[1] * U[1]
                dv = vec[0] * V[0] + vec[1] * V[1]
                if abs(du) > abs(dv):
                    return ('u', u0 if du > 0 else u1)
                return ('v', v0 if dv > 0 else v1)
            kx, vx = start_of(ex)
            ky, vy = start_of(ey)
            ou = vx if kx == 'u' else vy
            ov = vx if kx == 'v' else vy
            O = (U[0] * ou + V[0] * ov, U[1] * ou + V[1] * ov)
            cand.append({'O': O, 'ex': ex, 'ey': ey, 'L': L, 'W': W, 'axis': axis, 'sg': sg, 'yk': 0.0, 'center': True})
    if hint is not None:
        hl = math.hypot(hint[0], hint[1]) or 1.0
        hh = (hint[0] / hl, hint[1] / hl)
        cand.sort(key=lambda f: -(f['ex'][0] * hh[0] + f['ex'][1] * hh[1]))
        first = cand[0]
        out = [first]
        if allow_swap:
            out += [f for f in cand if f['axis'] != first['axis'] and f['sg'] == 1][:1]
        return out
    want = -1 if flip else 1
    main = [f for f in cand if f['axis'] == 0 and f['sg'] == want]
    other = [f for f in cand if f['axis'] == 1 and f['sg'] == want] if allow_swap else []
    return main + other


def guide_frame24(a, b, turn, big=20000.0):
    """a guide line a -> b (mm): x along the line from a, the first flight's centre line on the line, turn side left / right"""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    ex = (dx / L, dy / L)
    ey = _rot(ex, str(turn or 'LEFT').upper().startswith('L'))
    return {'O': (a[0], a[1]), 'ex': ex, 'ey': ey, 'L': L, 'W': big, 'axis': 0, 'sg': 1, 'yk': -0.5, 'center': False}


def to_world24(fr, x, y, w):
    yy = y + fr['yk'] * w
    return (fr['O'][0] + x * fr['ex'][0] + yy * fr['ey'][0], fr['O'][1] + x * fr['ex'][1] + yy * fr['ey'][1])


# ------------------------------------------------------------------ layout generators (canonical x, y in mm)
def _rc(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


_COMPS = {}


def _comps(R, N, lo, hi, limit=400):
    key = (R, N, lo, hi, limit)
    if key in _COMPS:
        return list(_COMPS[key])
    out = []

    def rec(prefix, left, k):
        if k == 1:
            if lo <= left <= hi:
                out.append(tuple(prefix + [left]))
            return
        for r in range(lo, hi + 1):
            rest = left - r
            if rest < lo * (k - 1) or rest > hi * (k - 1):
                continue
            rec(prefix + [r], rest, k - 1)
    rec([], R, N)
    mean = R / float(N)
    out.sort(key=lambda c: (sum(abs(x - mean) for x in c), c))
    _COMPS[key] = out[:limit]
    return list(_COMPS[key])


def gen_straight(rs, t, w, d, L, W, center=True):
    N = len(rs)
    yc = W / 2.0 if center else w / 2.0
    x = 0.0
    fl, ld = [], []
    for i, r in enumerate(rs):
        xe = x + (r - 1) * t
        fl.append({'a': (x, yc), 'b': (xe, yc), 'r': r, 'w': w})
        if i < N - 1:
            ld.append(_rc(xe, yc - w / 2.0, xe + d, yc + w / 2.0))
            x = xe + d
        else:
            x = xe
    if x > L + 1.0 or w > W + 1.0:
        return None
    return fl, ld


def gen_serp(rs, t, w, g, d, L, W, center=True):
    """flights side by side, alternate directions, landings at the two ends of the shaft (dog-leg N=2 gap 0, U N=2 gap>0,
    multi-flight N>=3).  Landings sit at the end of the flights and reach the shaft end."""
    N = len(rs)
    need = N * w + (N - 1) * g
    if need > W + 1.0:
        return None
    y0 = (W - need) / 2.0 if center else 0.0
    yc = [y0 + w / 2.0 + i * (w + g) for i in range(N)]
    xF = L - d
    xs0 = xF - (rs[0] - 1) * t
    if xs0 < -1.0:
        return None
    fl = [{'a': (xs0, yc[0]), 'b': (xF, yc[0]), 'r': rs[0], 'w': w}]
    ld = []
    x_cur, going = xF, 1
    for i in range(1, N):
        if going == 1:
            if L - x_cur < d - 1.0:
                return None
            ld.append(_rc(x_cur, yc[i - 1] - w / 2.0, L, yc[i] + w / 2.0))
        else:
            if x_cur < d - 1.0:
                return None
            ld.append(_rc(0.0, yc[i - 1] - w / 2.0, x_cur, yc[i] + w / 2.0))
        dirn = -going
        xe = x_cur + dirn * (rs[i] - 1) * t
        last = (i == N - 1)
        if dirn < 0 and xe < (-1.0 if last else d - 1.0):
            return None
        if dirn > 0 and xe > (L + 1.0 if last else L - d + 1.0):
            return None
        fl.append({'a': (x_cur, yc[i]), 'b': (xe, yc[i]), 'r': rs[i], 'w': w})
        x_cur, going = xe, dirn
    return fl, ld


def gen_L(rs, t, w, d, L, W):
    """quarter turn: flight 1 along x, square landing in the corner, flight 2 along y"""
    if len(rs) != 2:
        return None
    Dl = max(d, w)
    xe0 = L - Dl
    xs0 = xe0 - (rs[0] - 1) * t
    if xs0 < -1.0 or w > W + 1.0:
        return None
    ye1 = Dl + (rs[1] - 1) * t
    if ye1 > W + 1.0:
        return None
    xc2 = xe0 + Dl - w / 2.0
    fl = [{'a': (xs0, w / 2.0), 'b': (xe0, w / 2.0), 'r': rs[0], 'w': w},
          {'a': (xc2, Dl), 'b': (xc2, ye1), 'r': rs[1], 'w': w, 'turn': True}]
    ld = [_rc(xe0, 0.0, xe0 + Dl, Dl)]
    return fl, ld


KIND_RANK = {'STRAIGHT': 0, 'DOGLEG': 1, 'U': 2, 'L': 3, 'MULTI': 4}


def _variants(config, R, P):
    """[(kind, N)] to try for a config and riser count"""
    maxpf = int(P['max_per_flight'])
    nmin = max(1, int(math.ceil(R / float(maxpf))))
    cfg = (config or 'AUTO').upper()
    v = []
    if cfg in ('AUTO', 'STRAIGHT'):
        v += [('STRAIGHT', n) for n in (nmin, nmin + 1) if n <= 4]
    if cfg in ('AUTO', 'DOGLEG') and nmin <= 2:
        v.append(('DOGLEG', 2))
    if cfg in ('AUTO', 'U') and nmin <= 2:
        v.append(('U', 2))
    if cfg in ('AUTO', 'L') and nmin <= 2:
        v.append(('L', 2))
    if cfg in ('AUTO', 'MULTI'):
        v += [('MULTI', n) for n in (max(3, nmin), max(3, nmin) + 1) if n <= 4]
    return v


def _try_variant(kind, N, R, t, L, W, P, center):
    """first layout that fits for this kind -> dict; the width goes down from the wanted width to wmin (100 mm steps) when
    the shaft is too short"""
    wreq = float(P['width'] or 0.0)
    wmin, wmax = float(P['wmin']), float(P['wmax'])
    want = wreq if wreq > 0 else (wmax if center else min(wmax, 1200.0))
    gap = 60.0 if kind == 'DOGLEG' else float(P['gap'])
    if kind in ('DOGLEG', 'U', 'MULTI'):
        w0 = min(want, (W - (N - 1) * gap) / float(N))
    else:
        w0 = min(want, W)
    if w0 < wmin - 0.5:
        return None
    ws = [w0]
    w = w0 - 100.0
    while w >= wmin - 0.5:
        ws.append(w)
        w -= 100.0
    if ws[-1] > wmin + 0.5 and w0 > wmin:
        ws.append(wmin)
    combos = _comps(R, N, 2, int(P['max_per_flight']))
    if not center:                                           # guide line: longest flight first (it starts at the line start)
        mean = R / float(N)
        combos.sort(key=lambda c: (round(sum(abs(x - mean) for x in c), 6), -c[0]))
    for w in ws:
        d = max(float(P['landing'] or 0.0), w)
        for rs in combos:
            if kind == 'STRAIGHT':
                g = gen_straight(rs, t, w, d, L, W, center)
            else:
                g = None
                Ls = [L]
                if not center:                              # guide line: the first riser sits at the start of the line
                    dd = max(d, w) if kind == 'L' else d
                    Ls = [(rs[0] - 1) * t + dd, max((x - 1) * t for x in rs) + dd, L]
                for Le in Ls:
                    if Le > L + 1.0:
                        continue
                    if kind == 'L':
                        g = gen_L(rs, t, w, d, Le, W)
                    else:
                        g = gen_serp(rs, t, w, gap, d, Le, W, center)
                    if g is not None:
                        break
            if g is not None:
                return {'kind': kind, 'N': N, 'rs': list(rs), 't': t, 'w': w, 'd': d, 'gap': gap, 'flights': g[0],
                        'landings': g[1], 'w_wanted': w0}
    return None


def solve24(config, L, W, H, P, center=True):
    """best layout in a canonical L x W (mm) box for a storey of H mm  ->  dict (kind, rs, t, rh, w, d, flights,
    landings, cost, relaxed) or None.  Riser as near pref_riser, tread as near pref_tread (never over max / under min)."""
    pr = max(float(P['pref_riser']), 100.0)
    mr = max(float(P['max_riser']), pr)
    pt = float(P['pref_tread'])
    mt = min(float(P['min_tread']), pt)
    R0 = int(math.ceil(H / pr - 1e-6))
    Rmin = max(3, int(math.ceil(H / mr - 1e-6)))
    R0 = max(R0, Rmin)
    ts = []
    t = pt
    while t >= mt - 1e-6:
        ts.append(t)
        t -= 5.0
    if not ts or ts[-1] > mt + 1e-6:
        ts.append(mt)
    pairs = []
    for R in range(R0, Rmin - 1, -1):
        for t in ts:
            c = (H / float(R) - H / float(R0)) / 30.0 + (pt - t) / 50.0
            pairs.append((c, R, t))
    pairs.sort()
    best = None
    for c, R, t in pairs:
        if best is not None and c > best['cost'] + 0.30:
            break
        for kind, N in _variants(config, R, P):
            cand = _try_variant(kind, N, R, t, L, W, P, center)
            if cand is None:
                continue
            wreq = float(P['width'] or 0.0)
            cost = c + 0.15 * KIND_RANK[kind] + (cand['w_wanted'] - cand['w']) / 500.0 + 0.05 * (N - 1)
            if best is None or cost < best['cost'] - 1e-9:
                cand['cost'] = cost
                cand['R'] = R
                cand['rh'] = H / float(R)
                cand['relaxed'] = (abs(H / float(R) - pr) > 12.0) or (abs(t - pt) > 1e-6)
                best = cand
    return best


def map_plan24(cand, fr):
    """canonical layout -> world mm: flights [{'a','b','r','w'}], landings [[pts CCW]]"""
    w = cand['w']
    fl = []
    for f in cand['flights']:
        fl.append({'a': to_world24(fr, f['a'][0], f['a'][1], w), 'b': to_world24(fr, f['b'][0], f['b'][1], w), 'r': f['r'],
                   'w': f['w']})
    ld = [ccw24([to_world24(fr, p[0], p[1], w) for p in poly]) for poly in cand['landings']]
    out = dict(cand)
    out['flights'] = fl
    out['landings'] = ld
    out['frame'] = fr
    return out


def min_need24(kind, H, P):
    """smallest box (length, width) in mm a layout needs with the MOST relaxed riser / tread -> (L, W, risers) or None"""
    mr = max(float(P['max_riser']), float(P['pref_riser']))
    R = max(3, int(math.ceil(H / mr - 1e-6)))
    t = min(float(P['min_tread']), float(P['pref_tread']))
    w = float(P['width'] or 0.0) or float(P['wmin'])
    w = max(w, float(P['wmin']))
    d = max(float(P['landing'] or 0.0), w)
    maxpf = int(P['max_per_flight'])
    nmin = max(1, int(math.ceil(R / float(maxpf))))
    if kind == 'STRAIGHT':
        n = nmin
        rs = _comps(R, n, 2, maxpf)
        if not rs:
            return None
        return sum((r - 1) * t for r in rs[0]) + (n - 1) * d, w, R
    if kind in ('DOGLEG', 'U'):
        if nmin > 2:
            return None
        r0 = int(math.ceil(R / 2.0))
        g = 60.0 if kind == 'DOGLEG' else float(P['gap'])
        return (r0 - 1) * t + d, 2 * w + g, R
    if kind == 'L':
        if nmin > 2:
            return None
        r0 = int(math.ceil(R / 2.0))
        r1 = R - r0
        return (r0 - 1) * t + d, d + (r1 - 1) * t, R
    if kind == 'MULTI':
        n = max(3, nmin)
        rs = _comps(R, n, 2, maxpf)
        if not rs:
            return None
        return max((r - 1) * t for r in rs[0]) * 1.0 + 2 * d, n * w + (n - 1) * float(P['gap']), R
    return None


# ------------------------------------------------------------------ checks on a finished plan (pure)
def check_plan24(plan, H, P):
    """-> (errors, warnings, infos) about riser / tread / width / landings"""
    err, warn, info = [], [], []
    rh, t, w = plan['rh'], plan['t'], plan['w']
    if rh > float(P['max_riser']) + 0.5:
        err.append('riser {0:.1f} mm is over the maximum {1:.0f} mm'.format(rh, float(P['max_riser'])))
    if rh < 100.0:
        warn.append('riser only {0:.1f} mm - too many risers for a {1:.0f} mm storey'.format(rh, H))
    if t < float(P['min_tread']) - 0.5:
        err.append('tread {0:.0f} mm is under the minimum {1:.0f} mm'.format(t, float(P['min_tread'])))
    bl = 2.0 * rh + t
    if not 550.0 <= bl <= 700.0:
        warn.append('2 x riser + tread = {0:.0f} mm (comfortable 550-700 mm)'.format(bl))
    if w < 1000.0:
        warn.append('stair width {0:.0f} mm is under 1000 mm'.format(w))
    wreq = float(P['width'] or 0.0)
    if wreq > 0 and w < wreq - 0.5:
        warn.append('width reduced from {0:.0f} to {1:.0f} mm to fit the shaft'.format(wreq, w))
    for i, r in enumerate(plan['rs']):
        if r > int(P['max_per_flight']):
            warn.append('flight {0} has {1} risers (maximum per flight {2})'.format(i + 1, r, P['max_per_flight']))
    if plan['d'] < w - 0.5:
        err.append('landing depth {0:.0f} mm is less than the stair width {1:.0f} mm'.format(plan['d'], w))
    info.append('{0}: {1} flight(s) {2} risers, riser {3:.1f} x tread {4:.0f}, width {5:.0f}, landing depth {6:.0f}, {7} landing(s)'.format(
        plan['kind'], len(plan['rs']), '+'.join(str(r) for r in plan['rs']), rh, t, w, plan['d'], len(plan['landings'])))
    return err, warn, info


def zone_points24(plan, H, clear, slab_t, step=150.0):
    """world points (x, y, z_walking_surface) of the stair where the clear height to the underside of the upper slab
    (H - slab_t - z) is under 'clear' mm: these must lie inside a floor opening.  Flights + landings."""
    rh, t = plan['rh'], plan['t']
    lim = H - slab_t - clear
    pts = []
    cum = 0
    for fi, f in enumerate(plan['flights']):
        r = f['r']
        ax, ay = f['a']
        bx, by = f['b']
        ln = math.hypot(bx - ax, by - ay)
        ux, uy = ((bx - ax) / ln, (by - ay) / ln) if ln > 1e-6 else (1.0, 0.0)
        nx, ny = -uy, ux
        w = f['w']
        n = max(1, int(ln / step) + 1)
        for k in range(n + 1):
            s = ln * k / float(n)
            j = min(r - 1, int(s / t + 1e-6))
            z = (cum + j + 1) * rh
            if z > lim:
                for off in (-w / 2.0 + 60.0, 0.0, w / 2.0 - 60.0):
                    pts.append((ax + ux * s + nx * off, ay + uy * s + ny * off, z))
        cum += r
        if fi < len(plan['landings']):
            poly = plan['landings'][fi]
            if cum * rh > lim:
                xs = [p[0] for p in poly]
                ys = [p[1] for p in poly]
                cx, cy = sum(xs) / 4.0, sum(ys) / 4.0
                pts.append((cx, cy, cum * rh))
                for p in poly:                                  # inset corners
                    pts.append((p[0] + (cx - p[0]) * 0.1, p[1] + (cy - p[1]) * 0.1, cum * rh))
    return pts


def tread_boxes24(plan, shrink=25.0, group=3):
    """world rectangles of the flights (every 'group' treads) and landings, for clash / headroom tests:
    [(poly4 CCW, z_bottom_mm, z_top_mm, label)] z relative to the base level"""
    rh, t = plan['rh'], plan['t']
    out = []
    cum = 0
    for fi, f in enumerate(plan['flights']):
        r = f['r']
        ax, ay = f['a']
        bx, by = f['b']
        ln = math.hypot(bx - ax, by - ay)
        ux, uy = ((bx - ax) / ln, (by - ay) / ln) if ln > 1e-6 else (1.0, 0.0)
        nx, ny = -uy, ux
        hw = f['w'] / 2.0 - shrink
        j = 0
        while j < r:
            j2 = min(r, j + group)
            s0 = j * t
            s1 = min(ln, (j2 - 1) * t + t) if j2 - 1 < r - 1 else ln
            if s1 - s0 < 5.0:
                s1 = s0 + 5.0
            p = [(ax + ux * s0 + nx * -hw, ay + uy * s0 + ny * -hw), (ax + ux * s1 + nx * -hw, ay + uy * s1 + ny * -hw),
                 (ax + ux * s1 + nx * hw, ay + uy * s1 + ny * hw), (ax + ux * s0 + nx * hw, ay + uy * s0 + ny * hw)]
            out.append((ccw24(p), (cum + j) * rh, (cum + j2) * rh, 'flight {0}'.format(fi + 1)))
            j = j2
        cum += r
        if fi < len(plan['landings']):
            poly = plan['landings'][fi]
            cx = sum(p[0] for p in poly) / 4.0
            cy = sum(p[1] for p in poly) / 4.0
            sh = []
            for p in poly:
                dx, dy = cx - p[0], cy - p[1]
                dl = math.hypot(dx, dy) or 1.0
                sh.append((p[0] + dx / dl * shrink * 1.4, p[1] + dy / dl * shrink * 1.4))
            out.append((ccw24(sh), cum * rh - rh, cum * rh, 'landing {0}'.format(fi + 1)))
    return out



# =====================================================================
#  PART 2 = Revit side (needs the B18 engine: its names are used directly)
# =====================================================================
_B18_NS = [None]


def _mkid(n):
    """ElementId from a plain number. Revit 2026 (IronPython on .NET 8): ElementId(int) is ambiguous ("Multiple targets could
    match"), so the Int64 form is used first; the int form is the fall-back for older Revit."""
    import System
    try:
        return ElementId(System.Int64(int(n)))
    except Exception:
        return ElementId(int(n))


def _ensure_b18():
    """B18 engine names (Revit API names, find_spaces, build helpers ...) into this namespace. In the Dynamo graph the B18
    code is in front of this code already; in the pyRevit button b18_core.py (same folder) is loaded."""
    g = globals()
    if 'List' not in g:
        from System.Collections.Generic import List as _List
        g['List'] = _List
    if 'find_stairs' in g and 'next_storey' in g and 'Transaction' in g:
        return
    path = os.path.join(os.path.dirname(os.path.abspath(g['__file__'])), 'b18_core.py')
    ns = {'__name__': 'b18_core', '__file__': path}
    with open(path) as fh:
        code = fh.read()
    exec(compile(code, path, 'exec'), ns)
    _B18_NS[0] = ns
    for k, v in ns.items():
        if not k.startswith('__') and k not in ('os', 'math', 'json') and k not in g:
            g[k] = v


def _setb18(name, val):
    g = _B18_NS[0] if _B18_NS[0] is not None else globals()
    g[name] = val


def _opt(opt):
    d = dict(DEFAULTS24)
    d.update(opt or {})
    for k in ('width', 'wmin', 'wmax', 'pref_riser', 'max_riser', 'pref_tread', 'min_tread', 'landing', 'gap', 'headroom'):
        try:
            d[k] = float(d[k] or 0.0)
        except Exception:
            d[k] = float(DEFAULTS24[k])
    try:
        d['max_per_flight'] = int(float(d['max_per_flight']))
    except Exception:
        d['max_per_flight'] = 12
    d['config'] = str(d['config'] or 'AUTO').strip().upper().replace('-', '').replace(' ', '')
    d['config'] = {'DOGLEGGED': 'DOGLEG', 'DOG': 'DOGLEG', 'LSHAPED': 'L', 'USHAPED': 'U', 'MULTIFLIGHT': 'MULTI'}.get(d['config'], d['config'])
    d['mode'] = str(d['mode'] or 'FLOOR').strip().upper().replace('-', '').replace(' ', '')
    d['mode'] = {'FLOORTOFLOOR': 'FLOOR', 'ALLLEVELS': 'ALL', 'GROUNDTOALL': 'ALL', 'SELECTEDLEVELS': 'SELECTED',
                 'CONTINUOUSMULTISTOREY': 'CONTINUOUS'}.get(d['mode'], d['mode'])
    return d


# ------------------------------------------------------------------ source geometry
def _elements_of(doc, uidoc, opt):
    out = []
    ids = opt.get('pick_ids') or []
    if ids:
        for i in ids:
            try:
                e = doc.GetElement(_mkid(i))
                if e is not None:
                    out.append(e)
            except Exception:
                pass
    else:
        for i in selected_ids(uidoc):
            e = doc.GetElement(i)
            if e is not None:
                out.append(e)
    return out


def _space_job(doc, sp, label_kind):
    pts = boundary_pts(sp)
    lv = doc.GetElement(sp.LevelId)
    if pts is None or lv is None:
        return None
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    return {'sp': sp, 'kind': label_kind, 'name': space_name(sp), 'lv': lv, 'pts': pts, 'c': (cx, cy)}


def _far_from_poly(s, poly, tol=40.0):
    mid = ((s[0][0] + s[1][0]) / 2.0, (s[0][1] + s[1][1]) / 2.0)
    return min(_dseg24(mid, poly[i - 1], poly[i]) for i in range(len(poly))) > tol


def analyse_segments24(segs, notes, label, level):
    """lines -> ('BOUNDARY', poly, hint) / ('GUIDE', (a, b)) / ('LINES', None) / None"""
    segs = [s for s in segs if _len(s) > 1.0]
    if not segs:
        return None
    loops = chain_polygons24(segs)
    if loops:
        poly = loops[0][1]
        rest = [s for s in segs if _far_from_poly(s, poly)]
        hint = None
        flights = find_flights(rest) if len(rest) >= 3 else []
        if rest and not flights:
            lg = max(rest, key=_len)
            hint = (lg[1][0] - lg[0][0], lg[1][1] - lg[0][1])
        return ('BOUNDARY', poly, hint, flights, rest)
    flights = find_flights(segs)
    if flights:
        return ('LINES', None, None, flights, segs)
    g = collinear_guide24(segs)
    if g is not None:
        return ('GUIDE', g, None, [], segs)
    return None


def collinear_guide24(segs):
    """all segments on one straight line (within 0.5 deg / 30 mm) -> (a, b) the two extreme end points in the direction of the
    longest segment, else None"""
    lg = max(segs, key=_len)
    dx, dy = lg[1][0] - lg[0][0], lg[1][1] - lg[0][1]
    L = math.hypot(dx, dy)
    if L < 300.0:
        return None
    ux, uy = dx / L, dy / L
    ts = []
    for s in segs:
        for p in s:
            off = abs((p[0] - lg[0][0]) * -uy + (p[1] - lg[0][1]) * ux)
            if off > 30.0 + 0.0087 * L:
                return None
            ts.append((p[0] - lg[0][0]) * ux + (p[1] - lg[0][1]) * uy)
    t0, t1 = min(ts), max(ts)
    return ((lg[0][0] + ux * t0, lg[0][1] + uy * t0), (lg[0][0] + ux * t1, lg[0][1] + uy * t1))


def read_sources24(doc, uidoc, view, opt, notes):
    """-> jobs [{'label','kind':GUIDE|BOUNDARY|LINES,'poly','guide','hint','level','via'}]  + messages in notes"""
    jobs = []
    els = _elements_of(doc, uidoc, opt)
    spaces = [e for e in els if tname_of(e) in ('Room', 'Area')]
    lines = [e for e in els if tname_of(e) in LINE_KINDS]
    cads = [e for e in els if tname_of(e) == 'ImportInstance']
    src = str(opt.get('source') or 'AUTO').upper()
    layer = (opt.get('layer') or '').strip()
    plan_lv = view.GenLevel if view is not None and view.GenLevel is not None else None
    for sp in spaces:
        j = _space_job(doc, sp, tname_of(sp))
        if j is not None:
            spaces_jobs_add(jobs, j, doc, uidoc, view, opt, layer, notes)
    if lines or cads:
        if view is None:
            notes.append('Open a floor plan view to use selected lines / CAD.')
        else:
            ids = [e.Id for e in lines] + [e.Id for e in cads]
            segs = revit_segments(doc, view, layer, [e.Id for e in lines]) if lines else []
            if cads:
                segs += cad_segments(doc, view, layer, [e.Id for e in cads])
            r = analyse_segments24(segs, notes, 'selected lines', plan_lv)
            if r is None:
                notes.append('The {0} selected line(s) are not ONE guide line, a CLOSED boundary (rectangle / polygon) or drawn '
                             'tread lines - select a single line, or all the lines of the shaft outline.'.format(len(segs)))
            else:
                kind, geo, hint, flights, rest = r
                lab = 'selected lines'
                if kind == 'GUIDE':
                    jobs.append({'label': 'guide line', 'kind': 'GUIDE', 'guide': geo, 'level': plan_lv, 'via': 'AUTO'})
                elif kind == 'BOUNDARY':
                    if flights and opt.get('use_lines'):
                        jobs.append({'label': 'drawn stair', 'kind': 'LINES', 'level': plan_lv, 'via': 'AUTO'})
                    else:
                        jobs.append({'label': 'shaft boundary', 'kind': 'BOUNDARY', 'poly': geo, 'hint': hint, 'level': plan_lv,
                                     'via': 'AUTO'})
                else:
                    jobs.append({'label': 'drawn stair', 'kind': 'LINES', 'level': plan_lv, 'via': 'AUTO'})
    if jobs or spaces or lines or cads:
        return jobs
    if src in ('AUTO', 'AREA', 'SMART', 'STAIR'):
        found = find_spaces(doc, opt.get('area_text') or 'STAIR')
        found.sort(key=lambda s: s['lv'].Elevation)
        kept = []
        for s in found:                                        # the same stair footprint on several levels = one stair job
            if any(abs(k['c'][0] - s['c'][0]) < 1500.0 and abs(k['c'][1] - s['c'][1]) < 1500.0 for k in kept):
                continue
            kept.append(s)
        for s in kept:
            spaces_jobs_add(jobs, s, doc, uidoc, view, opt, layer, notes)
        if jobs:
            return jobs
    if src in ('AUTO', 'LINES') and view is not None:
        segs = revit_segments(doc, view, layer, None) + cad_segments(doc, view, layer, None)
        r = analyse_segments24(segs, notes, 'plan lines', plan_lv) if segs else None
        if r is not None and r[0] == 'LINES':
            jobs.append({'label': 'drawn stair', 'kind': 'LINES', 'level': plan_lv, 'via': 'AUTO'})
    return jobs


def spaces_jobs_add(jobs, s, doc, uidoc, view, opt, layer, notes):
    """an Area / Room job: drawn tread lines inside it (use_lines) -> LINES, else the outline is the shaft"""
    lab = '{0} "{1}" ({2})'.format(s['kind'], s['name'], s['lv'].Name)
    if opt.get('use_lines', True):
        try:
            v = plan_for_level(doc, s['lv'], view)
            if v is not None:
                same = view is not None and idv(v.Id) == idv(view.Id)
                allsegs, _h = collect_segments(doc, uidoc if same else None, v, 'AUTO', layer)
                ins = segs_in_poly(allsegs, s['pts'])
                if ins and find_stairs(ins, False):
                    jobs.append({'label': lab, 'kind': 'LINES', 'level': s['lv'], 'via': 'AREA', 'poly': s['pts']})
                    return
        except Exception as ex:
            log24('area lines: ' + str(ex))
    jobs.append({'label': lab, 'kind': 'BOUNDARY', 'poly': s['pts'], 'hint': None, 'level': s['lv'], 'via': 'AREA',
                 'src': {'t': 'ROOM', 'id': idv(s['sp'].Id)}, 'lvname': s['lv'].Name})


# ------------------------------------------------------------------ levels
def pairs_for24(doc, base0, opt, notes):
    """[(base, top)] by elevation, storeys under MIN_STOREY_MM are skipped (noted)"""
    _setb18('MIN_STOREY_MM', 2000.0)
    mode = opt['mode']
    lv = levels_of(doc)
    top_opt = find_level(doc, opt['top']) if opt.get('top') else None
    base = find_level(doc, opt['base']) if opt.get('base') else base0
    if base is None:
        base = lv[0]
    pairs = []
    if mode == 'FLOOR':
        if top_opt is not None:
            if top_opt.Elevation <= base.Elevation + 1e-6:
                raise Exception('Top level "{0}" is not above base level "{1}".'.format(top_opt.Name, base.Name))
            if (top_opt.Elevation - base.Elevation) / MMF < 2000.0:
                raise Exception('"{0}" is only {1:.0f} mm above "{2}" - too short for a stair (min 2000 mm).'.format(
                    top_opt.Name, (top_opt.Elevation - base.Elevation) / MMF, base.Name))
            pairs.append((base, top_opt))
        else:
            nx = next_storey(doc, base, notes)
            if nx is None:
                raise Exception('No level at least 2000 mm above "{0}".'.format(base.Name))
            pairs.append((base, nx))
    elif mode in ('ALL', 'CONTINUOUS'):
        cur = base
        while True:
            nx = next_storey(doc, cur, notes, top_opt)
            if nx is None:
                break
            pairs.append((cur, nx))
            cur = nx
        if not pairs:
            raise Exception('No storey above "{0}" (levels closer than 2000 mm are skipped).'.format(base.Name))
    elif mode == 'SELECTED':
        names = list(opt.get('levels') or [])
        if not names:
            raise Exception('Mode SELECTED LEVELS: tick the levels the stair starts from.')
        for n in names:
            b = find_level(doc, n)
            nx = next_storey(doc, b, notes)
            if nx is None:
                notes.append('{0}: no level 2000 mm or more above - skipped'.format(b.Name))
                continue
            if not any(idv(p[0].Id) == idv(b.Id) for p in pairs):
                pairs.append((b, nx))
        pairs.sort(key=lambda p: p[0].Elevation)
    else:
        raise Exception('Unknown mode ' + mode)
    return pairs


# ------------------------------------------------------------------ planning (layout for every storey of a job)
def frames_for24(job, opt):
    turn = opt['turn']
    if job['kind'] == 'GUIDE':
        a, b = job['guide']
        if opt['flip']:
            a, b = b, a
        return [guide_frame24(a, b, turn)], 'guide line {0:.0f} mm'.format(math.hypot(b[0] - a[0], b[1] - a[1]))
    poly = job['poly']
    rect = best_rect24(poly)
    a, u0, u1, v0, v1, fill, why = rect
    hint = job.get('hint')
    if hint is not None and opt['flip']:
        hint = (-hint[0], -hint[1])
    fr = rect_frames24((a, u0, u1, v0, v1), opt['flip'], turn, hint, True)
    return fr, '{0}: {1:.0f} x {2:.0f} mm'.format(why, u1 - u0, v1 - v0)


# ------------------------------------------------------------------ doors: a person needs floor to stand on at the stair foot
ENTRY_MIN24 = 900.0      # mm of flat floor kept free at the door end of a shaft (= minimum stair width)


def door_frames24(job, opt, frames):
    '''shorten every frame at its start end (x = 0, where the stair starts and a dog-leg arrives) so the floor in front of
    the shaft doors stays free; a stair in line (STRAIGHT) loses the same length once more at its far end'''
    doors = job.get('doors') or []
    if not doors or job.get('kind') == 'GUIDE':
        return frames
    both = rect_frames24(best_rect24(job['poly'])[:5], not opt['flip'], opt['turn'], None, True)
    out = []
    for f in list(frames) + both:
        keep = ENTRY_MIN24
        for d in doors:
            x = (d['p'][0] - f['O'][0]) * f['ex'][0] + (d['p'][1] - f['O'][1]) * f['ex'][1]
            if x < 350.0:                                                   # door in the end wall: its swing
                keep = max(keep, d['w'])
            keep = max(keep, min(f['L'], max(0.0, x) + d['w'] / 2.0))
        g = dict(f)
        g['O'] = (f['O'][0] + f['ex'][0] * keep, f['O'][1] + f['ex'][1] * keep)
        g['L'] = f['L'] - keep
        g['keep'] = keep
        g['full'] = f['L']
        out.append(g)
    out.sort(key=lambda g: g['keep'])
    return out


def door_note24(job, frames, h, opt):
    '''why nothing fits once the door floor is kept free -> one line, or None without doors'''
    if not job.get('doors') or job.get('kind') == 'GUIDE' or not frames or 'keep' not in frames[0]:
        return None
    long_ = max(g['full'] for g in frames)
    wide = min(g['full'] for g in frames)
    n = len(job['doors'])
    t = ('{0} door(s) open into this space ({1:.0f} x {2:.0f} mm). With floor kept free in front of every door there is '
         'no room for the stair.'.format(n, long_, wide))
    need = min_need24('DOGLEG', float(h), opt)
    if need:
        t += (' Keep ONE door, at one end of the long side; a dog-leg then needs a space of about {0:.0f} x {1:.0f} mm.'
              .format(need[0] + ENTRY_MIN24, need[1]))
    return t


def doors24(doc, job, level):
    '''doors of the base level that sit on the shaft outline -> [{'p': (x, y) mm, 'w': mm, 'id': int}]'''
    out = []
    poly = job.get('poly')
    if not poly or level is None:
        return out
    try:
        col = FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Doors).WhereElementIsNotElementType()
        for e in col.ToElements():
            if idv(e.LevelId) != idv(level.Id):
                continue
            loc = getattr(e.Location, 'Point', None)
            if loc is None:
                continue
            p = (loc.X / MMF, loc.Y / MMF)
            if min(_dseg24(p, poly[i - 1], poly[i]) for i in range(len(poly))) > 350.0:
                continue
            w = 0.0
            for el in (doc.GetElement(e.GetTypeId()), e):
                pa = el.get_Parameter(BuiltInParameter.DOOR_WIDTH) if el is not None else None
                if pa is not None and pa.AsDouble() > 0:
                    w = pa.AsDouble() / MMF
                    break
            out.append({'p': p, 'w': w or 900.0, 'id': idv(e.Id)})
    except Exception as ex:
        log24('doors: {0}'.format(ex))
    return out


def plan_job24(job, storeys, opt):
    """storeys = [(base, top, H)] -> (plans {idx: plan}, lines, failed [msgs]).  The same layout KIND on every storey."""
    frames, desc = frames_for24(job, opt)
    frames = door_frames24(job, opt, frames)
    cfgs = [opt['config']] if opt['config'] != 'AUTO' else ['STRAIGHT', 'DOGLEG', 'U', 'L', 'MULTI']
    Hs = sorted(set(int(round(h)) for _, _, h in storeys))
    best = None
    for fr in frames:
        for cfg in cfgs:
            sol, tot = {}, 0.0
            for h in Hs:
                c = solve24(cfg, fr['L'], fr['W'], float(h), opt, fr['center'])
                if c is not None and c['kind'] == 'STRAIGHT' and fr.get('keep'):     # the top end needs floor too
                    c = solve24(cfg, fr['L'] - fr['keep'], fr['W'], float(h), opt, fr['center'])
                if c is None:
                    sol = None
                    break
                sol[h] = c
                tot += c['cost']
            if sol is not None and (best is None or tot < best[0] - 1e-9):
                best = (tot, fr, cfg, sol)
    fails = []
    plans = {}
    note = []
    if best is None:                                         # no common layout: try every storey alone (AUTO)
        for h in Hs:
            ok = None
            for fr in frames:
                for cfg in cfgs:
                    c = solve24(cfg, fr['L'], fr['W'], float(h), opt, fr['center'])
                    if c is not None and c['kind'] == 'STRAIGHT' and fr.get('keep'):
                        c = solve24(cfg, fr['L'] - fr['keep'], fr['W'], float(h), opt, fr['center'])
                    if c is not None and (ok is None or c['cost'] < ok[0]['cost']):
                        ok = (c, fr)
            if ok is None:
                fails.append(h)
            else:
                plans[h] = map_plan24(ok[0], ok[1])
        if plans and not fails:
            note.append('different layouts per storey (no common layout fits every storey height)')
    else:
        _, fr, cfg, sol = best
        for h in Hs:
            plans[h] = map_plan24(sol[h], fr)
    return plans, desc, fails, note


def alternatives24(job, h, opt, frames_desc):
    """clear message when nothing fits + what would work"""
    try:
        frames, _ = frames_for24(job, opt)
        fr = frames[0]
        L, W = fr['L'], fr['W']
    except Exception:
        L, W = 0.0, 0.0
    lines = ['the space is {0:.0f} x {1:.0f} mm; a stair for {2:.0f} mm storey height does not fit with config {3}, '
             'riser {4:.0f}..{5:.0f}, tread {6:.0f}..{7:.0f}, width >= {8:.0f}.'.format(
                 L, min(W, 99999.0) if W < 19000 else 0.0, h, opt['config'], opt['pref_riser'], opt['max_riser'],
                 opt['min_tread'], opt['pref_tread'], opt['wmin'])]
    needs = []
    for kind in ('STRAIGHT', 'DOGLEG', 'U', 'L', 'MULTI'):
        n = min_need24(kind, h, opt)
        if n is not None:
            needs.append('{0}: at least {1:.0f} x {2:.0f} mm'.format(kind, n[0], n[1]))
    lines.append('  Smallest space each layout needs (riser {0:.0f}, tread {1:.0f}, width {2:.0f}): {3}.'.format(
        opt['max_riser'], opt['min_tread'], max(opt['wmin'], opt['width']), '; '.join(needs)))
    lines.append('  Try: a longer / wider shaft (or a longer guide line), a higher Max riser (up to 190 mm), a lower Min tread '
                 '(not under 250 mm), a narrower stair width, or a second staircase.')
    if opt['config'] != 'AUTO':
        lines.append('  Config {0} was chosen: set the configuration to AUTO to let the tool pick the layout that fits.'.format(opt['config']))
    return lines


# ------------------------------------------------------------------ checks in the model
def _floors_at(doc, top):
    out = []
    for f in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Floors).WhereElementIsNotElementType():
        try:
            bb = f.get_BoundingBox(None)
            if bb is None:
                continue
            if bb.Min.Z - 0.3 <= top.Elevation <= bb.Max.Z + 0.6 and (bb.Max.Z - bb.Min.Z) < 3.0:
                out.append((f, bb))
        except Exception:
            pass
    return out


def _top_faces(fl):
    faces = []
    try:
        opt = Options()
        for g in fl.get_Geometry(opt):
            if tname_of(g) == 'Solid':
                for fc in g.Faces:
                    if tname_of(fc) == 'PlanarFace' and fc.FaceNormal.Z > 0.9:
                        faces.append(fc)
    except Exception as ex:
        log24('floor faces: ' + str(ex))
    return faces


def opening_check24(doc, top, plan, H, opt):
    """points of the stair that need an opening in the floor at the top level but meet slab -> (uncovered pts, n_zone,
    slab_mm, n_floors, msg)"""
    fls = _floors_at(doc, top)
    slab = 0.0
    for f, bb in fls:
        slab = max(slab, (bb.Max.Z - bb.Min.Z) / MMF)
    slab = min(max(slab, 0.0), 600.0) if fls else 200.0
    zone = zone_points24(plan, H, opt['headroom'], slab if slab > 0 else 200.0)
    if not fls:
        return [], len(zone), slab, 0, 'no floor slab found at {0} - nothing above the stair to check'.format(top.Name)
    faces = []
    for f, bb in fls:
        faces += _top_faces(f)
    if not faces:
        return [], len(zone), slab, len(fls), 'floor geometry at {0} could not be read - opening check skipped'.format(top.Name)
    bad = []
    for (x, y, z) in zone:
        covered = False
        for fc in faces:
            try:
                p = XYZ(x * MMF, y * MMF, fc.Origin.Z)
                res = fc.Project(p)
                if res is not None and res.Distance < 0.004:
                    covered = True
                    break
            except Exception:
                pass
        if covered:
            bad.append((x, y, z))
    return bad, len(zone), slab, len(fls), ''


def conflicts_check24(doc, base, top, plan, H, opt):
    """walls / beams / columns inside the stair body or its headroom volume -> list of text (touching a shaft wall is ignored)"""
    found = {}
    try:
        cats = List[BuiltInCategory]()
        for c in (BuiltInCategory.OST_Walls, BuiltInCategory.OST_StructuralFraming, BuiltInCategory.OST_StructuralColumns,
                  BuiltInCategory.OST_Columns):
            cats.Add(c)
        cf = ElementMulticategoryFilter(cats)
        for poly, zb, zt, lab in tread_boxes24(plan, 25.0, 3):
            z0 = base.Elevation + zb * MMF + 0.05
            z1 = base.Elevation + min(zt + opt['headroom'], H - 20.0) * MMF
            if z1 - z0 < 0.1:
                continue
            loop = CurveLoop()
            for k in range(4):
                p = poly[k]
                q = poly[(k + 1) % 4]
                loop.Append(Line.CreateBound(XYZ(p[0] * MMF, p[1] * MMF, z0), XYZ(q[0] * MMF, q[1] * MMF, z0)))
            ls = List[CurveLoop]()
            ls.Add(loop)
            solid = GeometryCreationUtilities.CreateExtrusionGeometry(ls, XYZ.BasisZ, z1 - z0)
            col = FilteredElementCollector(doc).WherePasses(cf).WherePasses(ElementIntersectsSolidFilter(solid))
            for e in col.ToElements():
                found.setdefault(idv(e.Id), (e, lab))
    except Exception as ex:
        log24('conflicts: {0}'.format(ex))
        return None
    out = []
    for k, (e, lab) in found.items():
        try:
            nm = e.Category.Name if e.Category is not None else tname_of(e)
            out.append('{0} id {1} ({2}) near {3}'.format(nm, k, type_name(doc.GetElement(e.GetTypeId())), lab))
        except Exception:
            out.append('element id {0}'.format(k))
    return out


# ------------------------------------------------------------------ type + build
def stair_type24(doc, rh, tread, width):
    types = list(FilteredElementCollector(doc).OfClass(StairsType))
    if not types:
        raise Exception('No stair type in the project - load / make one first')
    st = [t for t in types if type_name(t) == TYPE24]
    if st:
        st = st[0]
    else:
        pref = [t for t in types if any(k in type_name(t).upper() for k in ('CAST', 'MONOLITHIC', 'CONCRETE', 'RCC'))]
        st = (pref or types)[0].Duplicate(TYPE24)
    for attr, val, fn in (('MaxRiserHeight', (rh + 1.0) * MMF, max), ('MinTreadDepth', (tread - 1.0) * MMF, min),
                          ('MinRunWidth', (width - 1.0) * MMF, min)):
        try:
            setattr(st, attr, fn(getattr(st, attr), val))
        except Exception as ex:
            log24('type {0}: {1}'.format(attr, ex))
    return st


def build24(doc, base, top, H_mm, plan, stype, tag):
    """StairsEditScope -> straight runs from plan['flights'] + sketched landings from plan['landings'].
    returns (stairs id, riser mm, notes)"""
    R = sum(plan['rs'])
    H = H_mm * MMF
    rh = H / R
    tread = plan['t']
    scope = StairsEditScope(doc, 'B24 stair')
    sid = scope.Start(base.Id, top.Id if top is not None else base.Id)
    t = Transaction(doc, 'B24 stair runs')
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
        runs, zrel = [], 0.0
        zused = None
        for i_, f in enumerate(plan['flights']):
            r = f['r']
            a, b = f['a'], f['b']
            run = None
            for zc in _z_order(base, zrel):
                try:
                    ln = Line.CreateBound(XYZ(a[0] * MMF, a[1] * MMF, zc), XYZ(b[0] * MMF, b[1] * MMF, zc))
                    run = StairsRun.CreateStraightRun(doc, sid, ln, StairsRunJustification.Center)
                    zused = zc
                    _Z_PREF[0] = 'abs' if abs(zc - zrel - base.Elevation) < 1e-6 and base.Elevation > 1e-6 else (
                        'rel' if base.Elevation > 1e-6 else _Z_PREF[0])
                    break
                except Exception as ex:
                    log24('run path z={0:.4f} ft ({1:.4f},{2:.4f})->({3:.4f},{4:.4f}) base {5} {6:.4f} ft zrel {7:.4f}: {8}'.format(
                        zc, a[0] * MMF, a[1] * MMF, b[0] * MMF, b[1] * MMF, base.Name, base.Elevation, zrel, ex))
                    run = None
            if run is None:
                raise Exception('Revit refused the run path line of flight {0} (location path not valid at z {1:.0f} / {2:.0f} mm)'.format(
                    i_ + 1, (zrel + base.Elevation) / MMF, zrel / MMF))
            run.ActualRunWidth = f['w'] * MMF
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
            pts = plan['landings'][i] if i < len(plan['landings']) else None
            made_l = False
            if pts is not None:
                for lz in ([base.Elevation, 0.0] if (zused is not None and abs(zused) > 1e-6) else [0.0]):
                    try:
                        loop = CurveLoop()
                        xyz = [XYZ(p[0] * MMF, p[1] * MMF, lz) for p in pts]
                        for k in range(len(xyz)):
                            loop.Append(Line.CreateBound(xyz[k], xyz[(k + 1) % len(xyz)]))
                        StairsLanding.CreateSketchedLanding(doc, sid, loop, runs[i].TopElevation)
                        made_l = True
                        break
                    except Exception as ex:
                        log24('sketched landing {0} z={1}: {2}'.format(i + 1, lz, ex))
            if not made_l:
                try:
                    StairsLanding.CreateAutomaticLanding(doc, runs[i].Id, runs[i + 1].Id)
                    made_l = True
                    notes.append('landing {0}-{1}: Revit automatic landing (own sketch was refused)'.format(i + 1, i + 2))
                except Exception as ex:
                    log24('auto landing {0}: {1}'.format(i + 1, ex))
            if not made_l:
                notes.append('landing {0}-{1} NOT made - sketch it in Edit Stairs'.format(i + 1, i + 2))
        _setp(st, BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS, tag)
        t.Commit()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        scope.Cancel()
        raise
    scope.Commit(_pre())
    return sid, rh / MMF, notes


def old_b24(doc, boxes, include_b18=False):
    """B24 stairs (+ B24 floor openings) whose plan box overlaps any box (mm) - boxes None = all of them"""
    out = []
    keys = (TAG24, 'B18 STAIR') if include_b18 else (TAG24,)
    for bic in (BuiltInCategory.OST_Stairs, BuiltInCategory.OST_ShaftOpening):
        for s in FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType():
            try:
                cm = _comment(s)
                if not (cm.startswith(OPEN24) if bic == BuiltInCategory.OST_ShaftOpening else any(cm.startswith(k) for k in keys)):
                    continue
                if tname_of(s) == 'StairsRun' or tname_of(s) == 'StairsLanding':
                    continue
                if boxes is not None:
                    bb = s.get_BoundingBox(None)
                    x0, y0, x1, y1 = bb.Min.X / MMF, bb.Min.Y / MMF, bb.Max.X / MMF, bb.Max.Y / MMF
                    if not any(x0 < b[2] and b[0] < x1 and y0 < b[3] and b[1] < y1 for b in boxes):
                        continue
                out.append(s.Id)
            except Exception:
                pass
    return out


def cut_opening24(doc, top, pts_zone, plan, slab_mm, tag):
    """shaft opening through the floor at the top level covering the points that need one"""
    fr = plan['frame']
    ex, ey = fr['ex'], fr['ey']
    xs = [p[0] * ex[0] + p[1] * ex[1] for p in pts_zone]
    ys = [p[0] * ey[0] + p[1] * ey[1] for p in pts_zone]
    pad = 60.0
    x0, x1, y0, y1 = min(xs) - pad, max(xs) + pad, min(ys) - pad, max(ys) + pad
    rect = [(ex[0] * x + ey[0] * y, ex[1] * x + ey[1] * y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    cx = sum(p[0] for p in rect) / 4.0
    cy = sum(p[1] for p in rect) / 4.0
    for sh in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_ShaftOpening).WhereElementIsNotElementType():
        try:
            bb = sh.get_BoundingBox(None)
            if (bb.Min.X / MMF <= min(q[0] for q in rect) + 100 and bb.Max.X / MMF >= max(q[0] for q in rect) - 100 and
                    bb.Min.Y / MMF <= min(q[1] for q in rect) + 100 and bb.Max.Y / MMF >= max(q[1] for q in rect) - 100 and
                    bb.Min.Z <= top.Elevation <= bb.Max.Z):
                return sh.Id                                   # a shaft opening already covers it
        except Exception:
            pass
    ca = CurveArray()
    z = top.Elevation
    for k in range(4):
        p, q = rect[k], rect[(k + 1) % 4]
        ca.Append(Line.CreateBound(XYZ(p[0] * MMF, p[1] * MMF, z), XYZ(q[0] * MMF, q[1] * MMF, z)))
    op = doc.Create.NewOpening(top, top, ca)
    _setp(op, BuiltInParameter.WALL_BASE_CONSTRAINT, top.Id)
    _setp(op, BuiltInParameter.WALL_BASE_OFFSET, -(slab_mm + 150.0) * MMF)
    _setp(op, BuiltInParameter.WALL_HEIGHT_TYPE, top.Id)
    _setp(op, BuiltInParameter.WALL_TOP_OFFSET, 100.0 * MMF)
    _setp(op, BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS, '{0}|{1}'.format(OPEN24, tag))
    return op.Id


def show3d24(doc, uidoc, sids):
    """3D view 'B24 3D Stair Preview' with a section box around the stairs, made active"""
    vft = None
    for t in FilteredElementCollector(doc).OfClass(ViewFamilyType):
        if t.ViewFamily == ViewFamily.ThreeDimensional:
            vft = t
            break
    if vft is None:
        return 'no 3D view type in the project'
    els = [doc.GetElement(i) for i in sids]
    els = [e for e in els if e is not None]
    if not els:
        return 'nothing to show'
    xs0, ys0, zs0, xs1, ys1, zs1 = [], [], [], [], [], []
    for e in els:
        bb = e.get_BoundingBox(None)
        if bb is None:
            continue
        xs0.append(bb.Min.X)
        ys0.append(bb.Min.Y)
        zs0.append(bb.Min.Z)
        xs1.append(bb.Max.X)
        ys1.append(bb.Max.Y)
        zs1.append(bb.Max.Z)
    pad = 3.0

    def work():
        view = None
        for v in FilteredElementCollector(doc).OfClass(View3D):
            if not v.IsTemplate and v.Name == 'B24 3D Stair Preview':
                view = v
        if view is None:
            view = View3D.CreateIsometric(doc, vft.Id)
            view.Name = 'B24 3D Stair Preview'
        box = BoundingBoxXYZ()
        box.Min = XYZ(min(xs0) - pad, min(ys0) - pad, min(zs0) - pad)
        box.Max = XYZ(max(xs1) + pad, max(ys1) + pad, max(zs1) + pad)
        view.SetSectionBox(box)
        try:
            view.IsSectionBoxActive = True
        except Exception:
            pass
        try:
            view.DisplayStyle = DisplayStyle.Shaded
        except Exception:
            pass
        return view
    view = in_tx(doc, 'B24 3D preview view', work)
    try:
        uidoc.ActiveView = view
        from System.Collections.Generic import List as _L
        ids = _L[ElementId]()
        for i in sids:
            ids.Add(i)
        uidoc.Selection.SetElementIds(ids)
        uidoc.ShowElements(ids)
    except Exception as ex:
        return 'view made, not opened: {0}'.format(ex)
    return ''



# =====================================================================
#  PART 3 = the run: sources -> levels -> layout -> validation -> build / preview / update / delete
# =====================================================================
STORED_KEYS = ('mode', 'base', 'top', 'config', 'width', 'wmin', 'wmax', 'pref_riser', 'max_riser', 'pref_tread', 'min_tread',
               'landing', 'gap', 'max_per_flight', 'headroom', 'flip', 'turn', 'rails', 'cut_opening', 'multistory')


def _src_of(job):
    s = job.get('src')
    if s is not None:
        return s
    if job['kind'] == 'GUIDE':
        a, b = job['guide']
        return {'t': 'GUIDE', 'a': [int(round(a[0])), int(round(a[1]))], 'b': [int(round(b[0])), int(round(b[1]))]}
    if job['kind'] == 'BOUNDARY':
        d = {'t': 'POLY', 'p': [[int(round(p[0])), int(round(p[1]))] for p in job['poly']]}
        if job.get('hint') is not None:
            d['h'] = [int(round(job['hint'][0])), int(round(job['hint'][1]))]
        if job.get('lvname'):
            d['lv'] = job['lvname']
        return d
    return None


def _tag24(base, n, job, opt):
    d = {'src': _src_of(job)}
    for k in STORED_KEYS:
        d[k] = opt.get(k)
    try:
        js = json.dumps(d, separators=(',', ':'))
    except Exception:
        js = '{}'
    return '{0}|{1}|{2}|{3}'.format(TAG24, base.Name, n, js)


def _parse_tag24(txt):
    try:
        parts = txt.split('|', 3)
        return json.loads(parts[3]), parts[1]
    except Exception:
        return None, None


def _job_from_src(doc, src, lvname):
    if not src:
        return None
    t = src.get('t')
    if t == 'GUIDE':
        return {'label': 'guide line', 'kind': 'GUIDE', 'guide': (tuple(src['a']), tuple(src['b'])), 'level': None,
                'src': src, 'lvname': lvname}
    if t == 'POLY':
        return {'label': 'shaft boundary', 'kind': 'BOUNDARY', 'poly': [tuple(p) for p in src['p']],
                'hint': tuple(src['h']) if src.get('h') else None, 'level': None, 'src': src, 'lvname': lvname}
    if t == 'ROOM':
        sp = doc.GetElement(_mkid(src['id']))
        if sp is None:
            raise Exception('The Room / Area (id {0}) of this stair no longer exists.'.format(src['id']))
        j = _space_job(doc, sp, tname_of(sp))
        if j is None:
            raise Exception('The Room / Area (id {0}) has no boundary now.'.format(src['id']))
        return {'label': '{0} "{1}"'.format(j['kind'], j['name']), 'kind': 'BOUNDARY', 'poly': j['pts'], 'hint': None,
                'level': j['lv'], 'src': src, 'lvname': lvname}
    return None


def _job_box(job, plans=None, pad=400.0):
    xs, ys = [], []
    if plans:
        for p in plans:
            for f in p['flights']:
                for q in (f['a'], f['b']):
                    xs.append(q[0] - f['w'])
                    xs.append(q[0] + f['w'])
                    ys.append(q[1] - f['w'])
                    ys.append(q[1] + f['w'])
            for poly in p['landings']:
                for q in poly:
                    xs.append(q[0])
                    ys.append(q[1])
    if not xs:
        if job['kind'] == 'GUIDE':
            pts = list(job['guide'])
            pad = 3500.0
        else:
            pts = job['poly']
        xs = [q[0] for q in pts]
        ys = [q[1] for q in pts]
    return (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)


def group_msgs24(msgs):
    """[(tag, where, text)] -> lines; the same text on several storeys is printed once with the storey range"""
    order, seen = [], {}
    for tag, where, text in msgs:
        k = (tag, text)
        if k not in seen:
            seen[k] = []
            order.append(k)
        seen[k].append(where)
    out = []
    for tag, text in order:
        w = seen[(tag, text)]
        if len(w) == 1:
            ws = w[0]
        elif len(w) <= 3:
            ws = ', '.join(w)
        else:
            ws = '{0} .. {1} ({2} storeys)'.format(w[0], w[-1], len(w))
        out.append('{0}{1}{2}'.format((tag + ' ') if tag else '  ', (ws + ': ') if ws else '', text))
    return out


def _stairs_picked(doc, uidoc, opt):
    out = []
    for e in _elements_of(doc, uidoc, opt):
        if tname_of(e) == 'Stairs' and _comment(e).startswith(TAG24):
            out.append(e)
    return out


def _reach24(doc, sid, H):
    st = doc.GetElement(sid)
    try:
        n = st.ActualRisersNumber
        rh = st.ActualRiserHeight / MMF
        return n, rh, abs(n * rh - H) < 1.0
    except Exception:
        return None, None, None


def try_multistory24(doc, sids, top):
    """join the storey stairs into ONE Revit multistory stair (same storey heights only). True if Revit accepted"""
    st = doc.GetElement(sids[0])

    def work():
        done = False
        try:
            st.MultistoryTopLevelId = top.Id
            done = True
        except Exception:
            pass
        if not done:
            for bip in ('STAIRS_MULTISTORY_TOP_LEVEL_PARAM', 'STAIRS_MULTI_STORY_TOP_LEVEL_PARAM'):
                try:
                    done = _setp(st, getattr(BuiltInParameter, bip), top.Id)
                except Exception:
                    done = False
                if done:
                    break
        if not done:
            raise Exception('no multistory property in this Revit version')
        return True
    t = Transaction(doc, 'B24 multistory join')
    t.Start()
    try:
        work()
        t.Commit()
        return True, ''
    except Exception as ex:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        return False, str(ex).splitlines()[0][:100]


def delete_ids24(doc, ids):
    """delete elements (list of ElementId), one group = one undo"""
    n = 0
    tg = TransactionGroup(doc, 'B24 delete')
    tg.Start()
    try:
        def kill():
            c = 0
            for i in ids:
                try:
                    if doc.GetElement(i) is not None:
                        doc.Delete(i)
                        c += 1
                except Exception:
                    pass
            return c
        n = in_tx(doc, 'B24 delete stairs', kill)
        tg.Assimilate()
    except Exception:
        tg.RollBack()
        raise
    return n


def delete24(doc, uidoc, opt, jobs, picked_stairs):
    out = []
    if opt.get('delete_all'):
        ids = old_b24(doc, None, bool(opt.get('include_b18')))
    else:
        boxes = []
        for e in picked_stairs:
            try:
                bb = e.get_BoundingBox(None)
                boxes.append((bb.Min.X / MMF - 50, bb.Min.Y / MMF - 50, bb.Max.X / MMF + 50, bb.Max.Y / MMF + 50))
            except Exception:
                pass
        for j in jobs:
            if j['kind'] != 'LINES':
                boxes.append(_job_box(j))
        if not boxes:
            return ['Nothing to delete: select the stair, its shaft / room / guide line - or use "Delete ALL generated stairs".']
        ids = old_b24(doc, boxes, bool(opt.get('include_b18')))
    if not ids:
        return ['No generated stairs (Comments "{0}...") found there.'.format(TAG24)]
    nst = len([i for i in ids if tname_of(doc.GetElement(i)) == 'Stairs'])
    n = delete_ids24(doc, ids)
    out.append('Deleted {0} generated stair(s) and {1} floor opening(s) made by this tool (railings go with their stairs). Ctrl+Z undoes.'.format(
        nst, max(0, n - nst)))
    return out


def run24(doc, uidoc, opt, action='GENERATE'):
    """action: VALIDATE (checks only) | PREVIEW (build, report, roll back) | GENERATE | UPDATE | DELETE
    -> {'lines': [...], 'ok': bool, 'ids': [stair ids as ints], 'built': n}"""
    _ensure_b18()
    opt = _opt(opt)
    action = str(action or 'GENERATE').upper()
    res = {'lines': [], 'ok': False, 'ids': [], 'built': 0}
    out = res['lines']
    if opt['config'] == 'SPIRAL':
        out.append('Spiral stairs are not built by this version (straight / L / U / dog-leg / multi-flight only). Choose another configuration.')
        return res
    view = plan_view(doc, uidoc)
    notes = []
    picked_stairs = _stairs_picked(doc, uidoc, opt)
    if action == 'UPDATE' and picked_stairs:                      # regenerate from the data stored in the selected stairs
        groups = {}
        for e in picked_stairs:
            d, bname = _parse_tag24(_comment(e))
            if d is None:
                out.append('Stair id {0}: its tag has no stored data (made by an older version) - select the shaft and use Generate.'.format(idv(e.Id)))
                continue
            key = json.dumps(d.get('src'), sort_keys=True) + '|' + json.dumps([d.get(k) for k in STORED_KEYS], sort_keys=True, default=str)
            g = groups.setdefault(key, {'d': d, 'bases': []})
            g['bases'].append(bname)
        for key, g in groups.items():
            d = g['d']
            o2 = dict(opt)
            for k in STORED_KEYS:
                if d.get(k) is not None:
                    o2[k] = d[k]
            lowest = None
            for bn in g['bases']:
                try:
                    lv = find_level(doc, bn)
                    if lowest is None or lv.Elevation < lowest.Elevation:
                        lowest = lv
                except Exception:
                    out.append('Base level "{0}" of the stair no longer exists - skipped.'.format(bn))
            if lowest is None:
                continue
            o2['base'] = lowest.Name
            o2['pick_ids'] = []
            try:
                job = _job_from_src(doc, d.get('src'), lowest.Name)
            except Exception as ex:
                out.append('UPDATE failed: ' + str(ex))
                continue
            if job is None:
                out.append('UPDATE: stored source not understood - skipped.')
                continue
            if job['level'] is None:
                job['level'] = lowest
            sub = _core24(doc, uidoc, _opt(o2), 'GENERATE', [job], view, notes, [])
            out.extend(sub['lines'])
            res['ids'] += sub['ids']
            res['built'] += sub['built']
        res['ok'] = res['built'] > 0
        return res
    jobs = read_sources24(doc, uidoc, view, opt, notes)
    if action == 'DELETE':
        res['lines'] = delete24(doc, uidoc, opt, jobs, picked_stairs)
        res['ok'] = True
        return res
    if not jobs:
        out.append('No stair source found. Do ONE of:')
        out.append('  - draw / select a single LINE (guide line: direction + run length of the stair)')
        out.append('  - select ALL the lines of a closed shaft outline (rectangle / polygon, Revit lines or CAD)')
        out.append('  - select a Room or Area (or name one "STAIR")')
        out.append('  - or open the floor plan with drawn stair tread lines.')
        out += notes
        return res
    sub = _core24(doc, uidoc, opt, action, jobs, view, notes, picked_stairs)
    res.update({'lines': sub['lines'], 'ok': sub['ok'], 'ids': sub['ids'], 'built': sub['built']})
    return res


def _core24(doc, uidoc, opt, action, jobs, view, notes, picked_stairs):
    res = {'lines': [], 'ok': False, 'ids': [], 'built': 0}
    out = res['lines']
    make = action in ('GENERATE', 'UPDATE')
    build = action in ('GENERATE', 'UPDATE', 'PREVIEW')
    line_jobs = [j for j in jobs if j['kind'] == 'LINES']
    new_jobs = [j for j in jobs if j['kind'] != 'LINES']
    # ---------------- drawn tread lines: the B18 drawn-stair engine
    if line_jobs:
        repeat = {'FLOOR': '', 'ALL': opt['top'] or 'ALL', 'CONTINUOUS': opt['top'] or 'ALL'}.get(opt['mode'], 'ALL')
        if opt['mode'] == 'SELECTED':
            out.append('NOTE selected-levels mode is not available for drawn tread lines - every level above is used.')
        src = 'AREA' if any(j['via'] == 'AREA' for j in line_jobs) else 'AUTO'
        out.append('Drawn stair (tread lines) found: built with the B18 drawn-stair engine (FIT riser/tread inside the drawing).')
        if action == 'VALIDATE':
            out.append('VALIDATE: drawn tread lines are checked by B18 - use Preview.')
        else:
            try:
                if opt.get('pick_ids'):
                    try:
                        l_ = List[ElementId]()
                        for i in opt['pick_ids']:
                            l_.Add(_mkid(i))
                        uidoc.Selection.SetElementIds(l_)
                    except Exception:
                        pass
                lines = run(doc, uidoc, src, opt['layer'], opt['top'] if opt['mode'] == 'FLOOR' else '', 0.0, opt['max_riser'],
                            'FIT', 0.0, opt['width'], opt['flip'], opt['rails'], make, opt['area_text'], repeat,
                            opt['pref_riser'], opt['pref_tread'])
                out.extend(lines)
                res['ok'] = not any(l.startswith('FAILED') for l in lines)
            except Exception as ex:
                out.append('FAILED (drawn stair): ' + str(ex))
        if not new_jobs:
            return res
    if not new_jobs:
        return res
    # ---------------- layouts
    items = []                                              # one per storey stair
    blocked = []
    for ji, job in enumerate(new_jobs):
        try:
            base0 = job.get('level')
            if base0 is None and job.get('lvname'):
                base0 = find_level(doc, job['lvname'])
            if base0 is None and view is not None:
                base0 = view.GenLevel
            pairs = pairs_for24(doc, base0, opt, notes)
        except Exception as ex:
            blocked.append('{0}: {1}'.format(job['label'], ex))
            continue
        storeys = [(b, t, (t.Elevation - b.Elevation) / MMF) for b, t in pairs]
        job['doors'] = doors24(doc, job, pairs[0][0]) if pairs else []
        plans, desc, fails, pnote = plan_job24(job, storeys, opt)
        out.append('Source {0}: {1}'.format(job['label'], desc))
        out.append('Storeys ({0}, mode {1}): {2}'.format(len(storeys), opt['mode'], ' | '.join(
            '{0}->{1} {2:.0f} mm'.format(b.Name, t.Name, h) for b, t, h in storeys)))
        for n in pnote:
            out.append('NOTE ' + n)
        for h in fails:
            why = door_note24(job, door_frames24(job, opt, frames_for24(job, opt)[0]), h, opt)
            if why:
                blocked.append('{0}: {1}'.format(job['label'], why))
                break
            for l_ in alternatives24(job, float(h), opt, desc):
                blocked.append(l_ if l_.startswith(' ') else '{0}: {1}'.format(job['label'], l_))
            break
        for b, t, h in storeys:
            p = plans.get(int(round(h)))
            if p is None:
                continue
            items.append({'job': job, 'ji': ji, 'base': b, 'top': t, 'H': h, 'plan': p})
    # ---------------- validation per storey (identical messages of several storeys are printed once)
    n_err = 0
    allmsgs = []                                            # (tag, where, text)
    for it in items:
        p, b, t, h = it['plan'], it['base'], it['top'], it['H']
        where = '{0}->{1}'.format(b.Name, t.Name)
        er, wa, inf = check_plan24(p, h, opt)
        it['err'] = er
        for x in inf:
            allmsgs.append(('', where, x))
        for x in er:
            allmsgs.append(('ERROR', where, x))
            n_err += 1
        for x in wa:
            allmsgs.append(('CHECK', where, x))
        # floor opening + headroom
        try:
            bad, nz, slab, nf, why = opening_check24(doc, t, p, h, opt)
            if why:
                allmsgs.append(('NOTE', where, why))
            elif bad:
                it['bad_zone'] = bad
                it['slab'] = slab
                msg = ('{0} of {1} checked points of the stair have less than {2:.0f} mm clear height under the floor above '
                       '(slab {3:.0f} mm) - there is NO floor opening over them.'.format(len(bad), nz, opt['headroom'], slab))
                if opt['cut_opening']:
                    msg += ' A shaft opening will be cut (option "Cut opening").'
                else:
                    msg += ' Cut a floor opening there, or tick "Cut floor opening".'
                allmsgs.append(('HEADROOM', where, msg))
            else:
                allmsgs.append(('', where, 'headroom OK: {0} checked points under the floor above are all inside an opening '
                                           '(>= {1:.0f} mm clear)'.format(nz, opt['headroom'])))
        except Exception as ex:
            allmsgs.append(('NOTE', where, 'opening check failed ({0})'.format(str(ex).splitlines()[0][:80])))
            log24('opening check: {0}'.format(ex))
        cf = conflicts_check24(doc, b, t, p, h, opt)
        if cf is None:
            allmsgs.append(('NOTE', where, 'wall / beam / column clash check could not run'))
        elif cf:
            allmsgs.append(('CLASH', where, '{0} element(s) inside the stair or its headroom: {1}{2}'.format(
                len(cf), '; '.join(cf[:4]), ' ...' if len(cf) > 4 else '')))
        else:
            allmsgs.append(('', where, 'no wall / beam / column inside the stair or its {0:.0f} mm headroom volume'.format(
                opt['headroom'])))
    out.extend(group_msgs24(allmsgs))
    for x in blocked:
        out.append(('NOT BUILT ' + x) if not x.startswith(' ') else x)
    for x in notes:
        out.append('NOTE ' + x)
    if n_err:
        out.append('{0} error(s) above: storeys with an ERROR are not built.'.format(n_err))
    todo = [it for it in items if not it['err']]
    if not build:
        res['ok'] = bool(items) and not n_err and not blocked
        out.append('VALIDATE only: nothing was built. {0} storey stair(s) can be built.'.format(len(todo)))
        return res
    if not todo:
        return res
    # ---------------- build (one undo)
    st = {'new': 0, 'del': 0, 'rail': 0, 'rows': [], 'fail': [], 'notes': [], 'ids': [], 'open': 0, 'by_job': {}}

    def work():
        boxes = [_job_box(j, [it['plan'] for it in todo if it['job'] is j]) for j in new_jobs]
        old = old_b24(doc, boxes)
        if old:
            def kill():
                for i in old:
                    try:
                        doc.Delete(i)
                        st['del'] += 1
                    except Exception:
                        pass
            in_tx(doc, 'B24 remove old stairs', kill)
        rhs = [it['plan']['rh'] for it in todo]
        stype = in_tx(doc, 'B24 stair type', lambda: stair_type24(
            doc, max(rhs), min(it['plan']['t'] for it in todo), min(it['plan']['w'] for it in todo)))
        rtype = railing_type(doc) if opt['rails'] else None
        counter = {}
        for it in sorted(todo, key=lambda q: (q['ji'], q['base'].Elevation)):
            base, top, p, h = it['base'], it['top'], it['plan'], it['H']
            counter[idv(base.Id)] = counter.get(idv(base.Id), 0) + 1
            tag = _tag24(base, counter[idv(base.Id)], it['job'], opt)
            where = '{0}->{1}'.format(base.Name, top.Name)
            del REVIT_ERRORS[:]
            try:
                sid, rh_real, bn = build24(doc, base, top, h, p, stype, tag)
                st['new'] += 1
                st['ids'].append((it['ji'], sid, base, top, h))
                s_el = doc.GetElement(sid)
                n_act, rh_act, reach = _reach24(doc, sid, h)
                row = '{0} | {1} flight(s) {2} risers | riser {3:.1f} x tread {4:.0f} | width {5:.0f} | {6} landing(s) | {7}'.format(
                    p['kind'], len(p['rs']), '+'.join(str(r) for r in p['rs']),
                    rh_act if rh_act else rh_real, p['t'], p['w'], len(p['landings']),
                    'reaches the top level exactly ({0} risers)'.format(n_act) if reach else
                    ('CHECK reach: {0} risers x {1:.1f} mm vs {2:.0f} mm'.format(n_act, rh_act or 0.0, h) if n_act else 'reach not read'))
                st['rows'].append(('', where, row))
                st['notes'] += [('NOTE', where, x) for x in bn]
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
                                st['notes'].append(('NOTE', where, 'railing: {0}'.format(str(ex)[:80])))
                    in_tx(doc, 'B24 railings', rail)
                elif rtype is None and have:
                    def unrail(have=have):
                        for r_ in have:
                            doc.Delete(r_)
                    in_tx(doc, 'B24 no railings', unrail)
                else:
                    st['rail'] += len(have)
                if opt['cut_opening'] and it.get('bad_zone'):
                    try:
                        in_tx(doc, 'B24 floor opening', lambda: cut_opening24(doc, top, it['bad_zone'], p, it.get('slab', 200.0), tag))
                        st['open'] += 1
                    except Exception as ex:
                        st['notes'].append(('NOTE', where, 'floor opening NOT cut ({0})'.format(str(ex).splitlines()[0][:90])))
            except Exception as ex:
                why = REVIT_ERRORS[-1] if REVIT_ERRORS else (str(ex).splitlines() or ['?'])[0]
                st['fail'].append(('FAILED', where, 'Revit could not make it - {0}'.format(why[:160])))
                log24('build {0}: {1}'.format(where, ex))
        if opt['mode'] == 'CONTINUOUS' and opt['multistory'] and make:
            for ji in sorted(set(x[0] for x in st['ids'])):
                grp = sorted([x for x in st['ids'] if x[0] == ji], key=lambda x: x[2].Elevation)
                if len(grp) < 2:
                    continue
                if max(x[4] for x in grp) - min(x[4] for x in grp) > 1.0:
                    st['notes'].append(('NOTE', '', 'Continuous: storey heights differ - kept as separate stairs with identical geometry '
                                       '(Revit multistory needs equal heights).'))
                    continue
                ok, why = try_multistory24(doc, [x[1] for x in grp], grp[-1][3])
                if ok:
                    for x in grp[1:]:
                        try:
                            doc.Delete(x[1])
                        except Exception:
                            pass
                    st['ids'] = [x for x in st['ids'] if not (x[0] == ji and x not in grp[:1])]
                    st['notes'].append(('NOTE', '', 'Continuous: the {0} storeys were joined into ONE Revit multistory stair up to {1}.'.format(
                        len(grp), grp[-1][3].Name)))
                else:
                    st['notes'].append(('NOTE', '', 'Continuous: kept as separate connected stairs ({0}).'.format(why)))
    tg = TransactionGroup(doc, 'B24 Stair Generator')
    tg.Start()
    try:
        work()
    except Exception:
        tg.RollBack()
        raise
    if make:
        tg.Assimilate()
        res['ids'] = [idv(x[1]) for x in st['ids']]
        res['built'] = st['new']
    else:
        tg.RollBack()
        out.insert(0, 'PREVIEW: built to test, then rolled back - nothing changed in the model.')
    out.append('Stairs: {0} {1}, {2} old B24 stair/opening(s) replaced, {3} railing(s), {4} floor opening(s) cut, type "{5}"'.format(
        st['new'], 'made' if make else 'would be made', st['del'], st['rail'], st['open'], TYPE24))
    out.extend(group_msgs24(st['rows']))
    out.extend(group_msgs24(st['fail']))
    out.extend(group_msgs24(st['notes'])[:12])
    res['ok'] = st['new'] > 0 and not st['fail'] and not blocked
    out.append('Run again / Update = the generated stairs are replaced (no doubles). Ctrl+Z undoes. Select a generated stair and '
               'press Update to rebuild it from its stored shaft / room and settings.')
    log24('\n'.join(out))
    return res

