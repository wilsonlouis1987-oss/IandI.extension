# -*- coding: utf-8 -*-
# =====================================================================
#  PLAN2BIM - B14 3D WALLS FROM A PLAN PICTURE OR PDF   (Revit 2026)   v3 (2026-11-24)
#  JPG / PNG / PDF of a floor plan  ->
#    1. the plan goes into your plan view as an underlay at TRUE SCALE
#    2. scale from:  LINE  = a dimension or scale bar you mark on the picture + its real length (most exact)
#                    SCALE = PDF drawn at 1:100 / 1:50 ...      WALL = outer wall thickness (e.g. 230)
#                    WIDTH = overall building width
#    3. walls found in the picture (filled, hatched or double-line walls), wall thickness per wall,
#       gaps -> doors, gaps with glass lines -> windows, then a 3D view
#  v2: grey / coloured floor fills -> read again with dark lines only (INK_THR, plan_walls_best);
#      thin inner walls kept (tmin 30 mm); hollow outlines (door leaves, cupboards, porch edges) are not walls (solid_only)
#  v3: DIMENSIONS written on the plan are read first (dimension lines + Windows OCR): they give the scale, and walls
#      standing on a dimension point are set exactly at the written distance; DIM 8850 = you type what the marked
#      dimension D1 says (small text); "... ONLY" behind the scale = do not use the dimensions
#  v4: the whole picture is read first and reported (walls, doors with their SWING, COLUMNS with size, ROOM NAMES,
#      STAIRS, grids, dimensions), then built: doors hung and opening as drawn, concrete structural columns, Revit
#      rooms named from the picture + room tags, real stairs (tread 300, riser 150, B18 engine); no furniture
#  Not found: curved walls, slanted walls shorter than 3 m, walls hidden by furniture -> draw them on the underlay.
#  Runs in pyRevit (IronPython 2.7) and Dynamo CPython3.
# =====================================================================
import bisect, math, os, re, subprocess

try:
    import clr
    clr.AddReference('RevitAPI')
    clr.AddReference('System.Drawing')
    from Autodesk.Revit.DB import *                       # noqa
    from Autodesk.Revit.DB.Structure import StructuralType
    import System
    import System.Drawing as SD
    import System.Drawing.Imaging as SDI
    import System.Drawing.Drawing2D as SD2
    from System.Collections.Generic import List
    REVIT = True
except Exception:                                         # plain Python: tests of the detection
    REVIT = False

MMF = 1.0 / 304.8
LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'PLAN2BIM_log.txt')
TAG = 'B14 PLAN|'


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(str(msg) + '\n')
    except Exception:
        pass

# ------------------------------------------------------------------ plan picture -> wall centre lines (pure Python)

RUN = re.compile('1+')
NET_MM = 2500.0
SLANT_MM = 3000.0                                         # slanted walls shorter than this are ignored
MIN_WALL_MM = 25.0
MIN_WALL_RATIO = 0.28
STD_THK = [100.0, 115.0, 150.0, 200.0, 230.0, 250.0, 300.0, 350.0, 400.0]


def ink_row(r, g, b, thr=150, sat=70):
    """one row of channel byte values -> '1' ink (dark, not coloured) / '0' paper"""
    out = []
    for i in range(len(r)):
        R, G, B = r[i], g[i], b[i]
        mx = R if R > G else G
        mx = mx if mx > B else B
        mn = R if R < G else G
        mn = mn if mn < B else B
        out.append('1' if (R * 299 + G * 587 + B * 114) < thr * 1000 and mx - mn < sat else '0')
    return ''.join(out)


def transpose(rows):
    if not rows:
        return []
    return [''.join(c) for c in zip(*rows)]


def closed_runs(s, gmax):
    out = []
    for m in RUN.finditer(s):
        a, b = m.start(), m.end() - 1
        if out and a - out[-1][1] - 1 <= gmax:
            out[-1][1] = b
        else:
            out.append([a, b])
    return out


def track(lines, gmax, tmin, tmax, tol=1, cmax=0):
    """runs of ink (gaps <= gmax closed) with stable edges along the lines -> wall tracks.
    A track also carries on (up to cmax lines) where its band is covered by a wider run: furniture against
    the wall, or the wall it runs into at a corner / T."""
    opened = {}                                           # x0 -> list of tracks
    done = []
    for y, s in enumerate(lines):
        nxt = {}
        used = set()
        runs = closed_runs(s, gmax)
        for a, b in runs:
            L = b - a + 1
            if L < tmin or L > tmax:
                continue
            hit = None
            for k in range(a - tol, a + tol + 1):
                for t in opened.get(k, ()):
                    if id(t) not in used and abs(t['x1'] - b) <= tol:
                        hit = t
                        break
                if hit:
                    break
            if hit is None:
                hit = {'y0': y, 'c0': (a + b + 1) / 2.0, 'sL': 0.0, 'n': 0, 'pts': [], 'ink': 0}
            used.add(id(hit))
            hit['x0'], hit['x1'], hit['yl'], hit['ylr'] = a, b, y, y
            hit['sL'] += L
            hit['ink'] += s.count('1', a, b + 1)          # solid wall ~1.0, outline of a door leaf ~0.5
            hit['n'] += 1
            hit['pts'].append((y, (a + b + 1) / 2.0))
            nxt.setdefault(a, []).append(hit)
        starts = [r[0] for r in runs]
        for lst in opened.values():
            for t in lst:
                if id(t) in used:
                    continue
                if cmax and y - t['ylr'] <= cmax:        # band covered by a wider run: carry on
                    i = bisect.bisect_right(starts, t['x0'] + tol) - 1
                    if i >= 0 and runs[i][0] <= t['x0'] + tol and runs[i][1] >= t['x1'] - tol:
                        t['yl'] = y
                        nxt.setdefault(t['x0'], []).append(t)
                        continue
                if y - t['yl'] <= 2:                      # allow a 1-2 px break (JPEG noise)
                    nxt.setdefault(t['x0'], []).append(t)
                else:
                    done.append(t)
        opened = nxt
    for lst in opened.values():
        done.extend(lst)
    for t in done:                                        # do not run on past the wall it met
        t['yl'] = min(t['yl'], t['ylr'] + tmax)
    return done


def _fit(pts):
    """least squares x = m*y + c over the track centres"""
    n = float(len(pts))
    sy = sum(p[0] for p in pts)
    sx = sum(p[1] for p in pts)
    syy = sum(p[0] * p[0] for p in pts)
    sxy = sum(p[0] * p[1] for p in pts)
    den = n * syy - sy * sy
    m = (n * sxy - sy * sx) / den if abs(den) > 1e-9 else 0.0
    return m, (sx - m * sy) / n


def pieces_from(tracks, vertical, min_len, slant_min=0):
    out = []
    for t in tracks:
        if t['n'] < 2:
            continue
        L = t['sL'] / t['n']                              # run width across the lines
        span = t['yl'] - t['y0'] + 1
        if t['n'] < max(min_len, 2.0 * L) or t['n'] < 0.5 * span:
            continue
        m, c = _fit(t['pts'])
        if abs(m) < 0.06:                                 # straight: snap to exactly vertical / horizontal
            m, c = 0.0, sum(p[1] for p in t['pts']) / len(t['pts'])
        elif span < slant_min:                            # short slanted bits are furniture / hatch
            continue
        thk = L / math.sqrt(1.0 + m * m)                  # true thickness of a slanted wall
        y0, y1 = t['y0'], t['yl'] + 1
        a, b = (m * y0 + c, y0), (m * y1 + c, y1)
        if not vertical:
            a, b = (a[1], a[0]), (b[1], b[0])
        out.append({'p': a, 'q': b, 't': thk, 'len': span * math.sqrt(1.0 + m * m), 'v': vertical,
                    'fill': t['ink'] / t['sL'] if t['sL'] else 1.0})
    return out


def _dedupe(pcs):
    """45 deg walls show in both scans: keep the longer copy"""
    pcs = sorted(pcs, key=lambda p: -p['len'])
    keep = []
    for p in pcs:
        dx, dy = p['q'][0] - p['p'][0], p['q'][1] - p['p'][1]
        if abs(dx) > 1e-6 and abs(dy) > 1e-6:             # slanted only
            mid = ((p['p'][0] + p['q'][0]) / 2.0, (p['p'][1] + p['q'][1]) / 2.0)
            dup = False
            for k in keep:
                kx, ky = k['q'][0] - k['p'][0], k['q'][1] - k['p'][1]
                kl = math.hypot(kx, ky) or 1.0
                cross = abs((mid[0] - k['p'][0]) * ky - (mid[1] - k['p'][1]) * kx) / kl
                u = ((mid[0] - k['p'][0]) * kx + (mid[1] - k['p'][1]) * ky) / kl
                ang = abs(dx * ky - dy * kx) / ((math.hypot(dx, dy) or 1.0) * kl)
                if cross < max(p['t'], k['t']) and -2 <= u <= kl + 2 and ang < 0.2:
                    dup = True
                    break
            if dup:
                continue
        keep.append(p)
    return keep


def _axis(p):
    """vertical / horizontal piece -> (orientation, offset, t0, t1); None for slanted"""
    (x0, y0), (x1, y1) = p['p'], p['q']
    if abs(x1 - x0) < 1e-6:
        return 'V', x0, min(y0, y1), max(y0, y1)
    if abs(y1 - y0) < 1e-6:
        return 'H', y0, min(x0, x1), max(x0, x1)
    return None


def _contained(pcs):
    """a thin piece lying inside a thicker wall (e.g. the double face line of an outer wall) is dropped"""
    ax = [_axis(p) for p in pcs]
    order = sorted(range(len(pcs)), key=lambda i: -pcs[i]['t'])
    keep = []
    for i in order:
        a = ax[i]
        p = pcs[i]
        inside = False
        if a is not None:
            for j in keep:
                b = ax[j]
                q = pcs[j]
                if b is None or b[0] != a[0] or q['t'] < p['t'] * 1.15:
                    continue
                if abs(a[1] - b[1]) + p['t'] / 2.0 > q['t'] / 2.0 + 1.5:
                    continue
                ov = min(a[3], b[3]) - max(a[2], b[2])
                if ov > 0.6 * (a[3] - a[2]):
                    inside = True
                    break
        if not inside:
            keep.append(i)
    return [pcs[i] for i in sorted(keep)]


def _same(pcs):
    """the same wall found by two passes: keep one copy per overlap"""
    ax = [_axis(p) for p in pcs]
    order = sorted(range(len(pcs)), key=lambda i: -pcs[i]['len'])
    keep = []
    for i in order:
        a = ax[i]
        dup = False
        if a is not None:
            for j in keep:
                b = ax[j]
                if b is None or b[0] != a[0] or abs(a[1] - b[1]) > 1.5 or abs(pcs[i]['t'] - pcs[j]['t']) > 1.6:
                    continue
                ov = min(a[3], b[3]) - max(a[2], b[2])
                if ov > 0.6 * (a[3] - a[2]):
                    dup = True
                    break
        if not dup:
            keep.append(i)
    return [pcs[i] for i in sorted(keep)]


def thickness_classes(pcs, ratio=1.3):
    """[(px thickness, total length)] biggest first: groups of similar thickness"""
    items = sorted((p['t'], p['len']) for p in pcs)
    cls = []
    for t, L in items:
        if cls and t <= cls[-1]['lo'] * ratio:
            c = cls[-1]
            c['w'] += L
            c['s'] += t * L
        else:
            cls.append({'lo': t, 'w': L, 's': t * L})
    res = [(c['s'] / c['w'], c['w']) for c in cls]
    return sorted(res, key=lambda c: -c[0])


def line_width(rows):
    """most common width of thin ink runs = the pen width of the drawing"""
    h = {}
    for s in rows[::3]:
        for m in RUN.finditer(s):
            L = m.end() - m.start()
            if L <= 6:
                h[L] = h.get(L, 0) + 1
    return float(max(h, key=h.get)) if h else 1.0


def detect_plan(rows, mm_px=None, tmin_mm=30.0, tmax_mm=500.0):
    """rows = ink strings ('1'/'0').  mm_px known -> wall range from mm, else from the picture size.
    returns pieces (px, y down), classes"""
    H = len(rows)
    W = len(rows[0]) if rows else 0
    if mm_px:
        tmin = max(3, int(round(tmin_mm / mm_px)))
        tmax = max(tmin + 2, int(math.ceil(tmax_mm / mm_px)))
    else:
        tmin = 3
        tmax = max(8, int(min(W, H) / 22.0))
    cols = transpose(rows)
    min_len = max(4, int((300.0 / mm_px) if mm_px else tmax * 0.6))
    pcs = []
    cmax = int(1200.0 / mm_px) if mm_px else tmax * 3
    slant_min = (SLANT_MM / mm_px) if mm_px else tmax * 10
    gaps = sorted(set([2, max(2, tmax // 3), tmax - 2]))
    for gmax in gaps:                                     # small gaps: thin double-line walls near doors / text;
        pcs += pieces_from(track(rows, gmax, tmin, tmax, 1, cmax), True, min_len, slant_min)     # big gaps: thick hollow / hatched walls
        pcs += pieces_from(track(cols, gmax, tmin, tmax, 1, cmax), False, min_len, slant_min)
    pcs = _dedupe(_contained(_same(pcs)))
    lw = line_width(rows)
    for p in pcs:                                         # faces are drawn lines: thickness = line centre to centre
        p['t'] = max(1.0, p['t'] - lw)
    return {'lw': lw, 'pieces': pcs, 'classes': thickness_classes(pcs), 'W': W, 'H': H, 'tmin': tmin, 'tmax': tmax, 'gmax': gaps}


# ------------------------------------------------------------------ keep the wall network, drop furniture / text / cars
def _seg_dist(a, b, p):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    u = 0.0 if L2 < 1e-9 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return math.hypot(a[0] + dx * u - p[0], a[1] + dy * u - p[1])


def _pdist(P, Q):
    return min(_seg_dist(P['p'], P['q'], Q['p']), _seg_dist(P['p'], P['q'], Q['q']),
               _seg_dist(Q['p'], Q['q'], P['p']), _seg_dist(Q['p'], Q['q'], P['q']))


def network(pcs, min_total, near=2.5, gap=0.0):
    """pieces touching (corner / T, within near px) or in line across a door gap (<= gap px) form one network;
    small separate networks (furniture, cars, text) are dropped"""
    n = len(pcs)
    ax = [_axis(p) for p in pcs]
    par = list(range(n))

    def f(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for i in range(n):
        for j in range(i + 1, n):
            lim = (pcs[i]['t'] + pcs[j]['t']) / 2.0 + near
            a, b = ax[i], ax[j]
            if a and b and a[0] == b[0] and abs(a[1] - b[1]) <= max(pcs[i]['t'], pcs[j]['t']) / 2.0:
                lim = max(lim, gap)                       # same line: across a door gap
            if _pdist(pcs[i], pcs[j]) <= lim:
                par[f(i)] = f(j)
    tot = {}
    for i in range(n):
        tot[f(i)] = tot.get(f(i), 0.0) + pcs[i]['len']
    big = max(tot.values()) if tot else 0.0
    keep = [pcs[i] for i in range(n) if tot[f(i)] >= max(min_total, 0.2 * big)]
    return keep, n - len(keep)


def solid_only(pcs):
    """walls drawn solid (most of the length): a hollow piece (two lines with paper between: porch / garage edge,
    cupboard, door leaf) only counts when it is as thick as a solid wall kind (an outer wall with window lines)"""
    tl = sum(p['len'] for p in pcs) or 1.0
    sol = [p for p in pcs if p.get('fill', 1.0) >= 0.6]
    if sum(p['len'] for p in sol) < 0.5 * tl:
        return pcs                                        # hatched / double-line walls: keep everything
    scls = strong_classes(thickness_classes(sol))
    return [p for p in pcs if p.get('fill', 1.0) >= 0.6 or snap_class(p['t'], scls) is not None]


def strong_classes(classes, share=0.06):
    tot = sum(w for t, w in classes) or 1.0
    return [c for c in classes if c[1] >= share * tot] or classes[:1]


def snap_class(t, strong):
    if not strong:
        return t
    best = min(strong, key=lambda c: abs(math.log(c[0] / t)))
    return best[0] if abs(math.log(best[0] / t)) < math.log(1.7) else None


# ------------------------------------------------------------------ walls through door / window gaps (from B12, in px)
def _canon(p, q):
    a = math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])) % 180.0
    if a > 179.5:
        a -= 180.0
    t = math.radians(a)
    return a, (math.cos(t), math.sin(t))


def _lines_along(rows, d, n, off, t, u0, u1):
    """count straight ink lines running along the gap inside the wall band (window glass / sill lines)"""
    H = len(rows)
    W = len(rows[0]) if rows else 0
    hits = []
    v = -t / 2.0 + 0.5
    while v <= t / 2.0:
        k = tot = 0
        u = u0 + 1.0
        while u < u1 - 1.0:
            x = int(d[0] * u + n[0] * (off + v))
            y = int(d[1] * u + n[1] * (off + v))
            if 0 <= x < W and 0 <= y < H:
                tot += 1
                if rows[y][x] == '1':
                    k += 1
            u += 1.0
        hits.append(tot > 2 and k >= 0.7 * tot)
        v += 1.0
    groups, prev = 0, False
    for h in hits:
        if h and not prev:
            groups += 1
        prev = h
    return groups


def _swing(orows, d, n, off, t, u0, u1):
    """door leaf: a straight line standing out from one end of the gap, about as long as the gap -> True"""
    if not orows:
        return False
    H = len(orows)
    W = len(orows[0])
    gap = u1 - u0
    for side in (1.0, -1.0):
        for ue in (u0, u1):
            for du in (-2.0, -1.0, 0.0, 1.0, 2.0):
                u = ue + du
                run = best = 0
                v = t / 2.0 + 1.0
                while v <= t / 2.0 + 1.2 * gap:
                    x = int(d[0] * u + n[0] * (off + side * v))
                    y = int(d[1] * u + n[1] * (off + side * v))
                    if 0 <= x < W and 0 <= y < H and orows[y][x] == '1':
                        run += 1
                        best = max(best, run)
                    else:
                        run = 0
                    v += 1.0
                if best >= 0.6 * gap:
                    return True
    return False


def build_walls(pcs, rows, door_min, door_max, win_max, orows=None, outer_t=None):
    """pieces (px, class thickness) -> walls running through door / window gaps, with the openings"""
    groups = []
    for pc in sorted(pcs, key=lambda p: -p['t']):
        a, d = _canon(pc['p'], pc['q'])
        n = (-d[1], d[0])
        off = pc['p'][0] * n[0] + pc['p'][1] * n[1]
        t0 = pc['p'][0] * d[0] + pc['p'][1] * d[1]
        t1 = pc['q'][0] * d[0] + pc['q'][1] * d[1]
        iv = (min(t0, t1), max(t0, t1))
        for g in groups:
            da = abs(g['a'] - a)
            if min(da, 180.0 - da) <= 1.0 and abs(g['t'] - pc['t']) < 0.01 and abs(off - g['off']) <= max(1.5, 0.3 * pc['t']):
                g['iv'].append(iv)
                break
        else:
            groups.append({'a': a, 'd': d, 'n': n, 'off': off, 't': pc['t'], 'iv': [iv], 'fill': []})
    for g in groups:                                      # thinner bits inside a gap of a thicker wall = window
        iv = sorted(g['iv'])
        g['holes'] = [(iv[k][1], iv[k + 1][0]) for k in range(len(iv) - 1) if iv[k + 1][0] - iv[k][1] <= win_max]
    for g in sorted(groups, key=lambda g: g['t']):
        if not g['iv']:
            continue
        for o in groups:
            da = abs(g['a'] - o['a'])
            if o['t'] <= g['t'] or min(da, 180.0 - da) > 1.0 or abs(g['off'] - o['off']) + g['t'] / 2.0 > o['t'] / 2.0 + 1.5:
                continue
            rest = []
            for a0, a1 in g['iv']:
                if any(min(a1, h1) - max(a0, h0) >= 0.6 * (a1 - a0) for h0, h1 in o['holes']):
                    o['fill'].append((a0, a1))
                else:
                    rest.append((a0, a1))
            g['iv'] = rest
    groups = [g for g in groups if g['iv']]
    walls = []
    for g in groups:
        d, n, off = g['d'], g['n'], g['off']

        def P(t):
            return (d[0] * t + n[0] * off, d[1] * t + n[1] * off)
        iv = sorted(g['iv'])
        cur = list(iv[0])
        ops = []
        for a, b in iv[1:]:
            gap = a - cur[1]
            if gap <= door_min:                           # tiny break: close it
                cur[1] = max(cur[1], b)
                continue
            filled = sum(max(0.0, min(a, f1) - max(cur[1], f0)) for f0, f1 in g['fill'])
            lines = _lines_along(rows, d, n, off, g['t'], cur[1], a)
            outer = outer_t is not None and g['t'] >= 0.8 * outer_t
            if ((filled >= 0.4 * gap or lines >= 1) or (outer and not _swing(orows, d, n, off, g['t'], cur[1], a))) \
                    and gap <= win_max:
                ops.append({'c': P((cur[1] + a) / 2.0), 'w': gap, 'kind': 'window'})
                cur[1] = max(cur[1], b)
            elif gap <= door_max:
                ops.append({'c': P((cur[1] + a) / 2.0), 'w': gap, 'kind': 'door'})
                cur[1] = max(cur[1], b)
            else:
                walls.append({'p': P(cur[0]), 'q': P(cur[1]), 't': g['t'], 'ops': ops})
                cur, ops = [a, b], []
        walls.append({'p': P(cur[0]), 'q': P(cur[1]), 't': g['t'], 'ops': ops})
    return walls


def _inter(p1, d1, p2, d2):
    den = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(den) < 1e-9:
        return None
    return ((p2[0] - p1[0]) * d2[1] - (p2[1] - p1[1]) * d2[0]) / den


def _dir(w):
    L = math.hypot(w['q'][0] - w['p'][0], w['q'][1] - w['p'][1]) or 1.0
    return ((w['q'][0] - w['p'][0]) / L, (w['q'][1] - w['p'][1]) / L), L


def _runs_along(walls, w, E, dv, s):
    """would extending w from E by s run over another wall lying in the same line?"""
    for o in walls:
        if o is w or abs(w['d'][0] * o['d'][1] - w['d'][1] * o['d'][0]) > 0.05:
            continue
        n = (-w['d'][1], w['d'][0])
        if abs((o['p'][0] - E[0]) * n[0] + (o['p'][1] - E[1]) * n[1]) > max(w['t'], o['t']) / 2.0:
            continue
        u0 = (o['p'][0] - E[0]) * dv[0] + (o['p'][1] - E[1]) * dv[1]
        u1 = (o['q'][0] - E[0]) * dv[0] + (o['q'][1] - E[1]) * dv[1]
        if min(max(u0, u1), s) - max(min(u0, u1), 0.0) > 0.25 * s:
            return True
    return False


def join_walls(walls, door_min, door_max, slack):
    """L / T corners: ends run onto the wall they meet; an end stopping a door width short gets a door"""
    for w in walls:
        w['d'], w['L'] = _dir(w)
    for w in walls:
        for end in ('p', 'q'):
            E = w[end]
            dv = w['d'] if end == 'q' else (-w['d'][0], -w['d'][1])
            best = None
            for o in walls:
                if o is w or abs(w['d'][0] * o['d'][1] - w['d'][1] * o['d'][0]) < 0.17:
                    continue
                s = _inter(E, dv, o['p'], o['d'])
                if s is None:
                    continue
                X = (E[0] + dv[0] * s, E[1] + dv[1] * s)
                u = (X[0] - o['p'][0]) * o['d'][0] + (X[1] - o['p'][1]) * o['d'][1]
                if u < -o['t'] or u > o['L'] + o['t']:
                    continue
                face = s - o['t'] / 2.0
                lim = max(w['t'], o['t']) / 2.0 + slack
                if -lim <= s <= lim or (0 < face < door_min):
                    kind = 'join'
                elif door_min <= face <= door_max and not _runs_along(walls, w, E, dv, s):
                    kind = 'door'
                else:
                    continue
                if best is None or abs(s) < abs(best[0]):
                    best = (s, X, kind, face)
            if best is not None:
                s, X, kind, face = best
                if kind == 'door':
                    c = (E[0] + dv[0] * face / 2.0, E[1] + dv[1] * face / 2.0)
                    w['ops'].append({'c': c, 'w': face, 'kind': 'door'})
                w[end] = X
        w['d'], w['L'] = _dir(w)
    return walls


def walls_from_plan(rows, mm_px, door_min_mm=600.0, door_max_mm=2400.0, win_max_mm=6000.0, orows=None):
    """everything in px; mm only for limits"""
    res = detect_plan(rows, mm_px)
    pcs, dropped = network(solid_only(res["pieces"]), NET_MM / mm_px, 300.0 / mm_px, door_max_mm / mm_px) if NET_MM > 0 else (res["pieces"], 0)
    strong = strong_classes(thickness_classes(pcs))
    top = max(c[0] for c in strong) if strong else 0.0
    # thinner than ~1/4 of the outer walls = furniture / window lines (relative, so a wrong scale guess keeps the walls)
    strong = [c for c in strong if c[0] >= MIN_WALL_RATIO * top and c[0] * mm_px >= MIN_WALL_MM]
    use = []
    for p in pcs:
        t = snap_class(p['t'], strong)
        if t is not None:
            q = dict(p)
            q['t'] = t
            use.append(q)
    tot_w = sum(c[1] for c in strong) or 1.0
    big = [c for c in strong if c[1] >= 0.15 * tot_w] or strong
    outer_t = max(c[0] for c in big) if big else None        # the outer walls: thickest kind with a real share
    thin = [p for p in use if outer_t and p['t'] < 0.6 * outer_t]
    tl = sum(p['len'] for p in thin) or 1.0
    if thin and sum(p['len'] for p in thin if p.get('fill', 1.0) >= 0.85) >= 0.6 * tl:
        # inner walls drawn solid: thin hollow outlines are door leaves / cupboards (hatched plans keep them)
        use = [p for p in use if p.get('fill', 1.0) >= 0.7 or p['t'] >= 0.6 * outer_t]
    walls = build_walls(use, rows, door_min_mm / mm_px, door_max_mm / mm_px, win_max_mm / mm_px, orows, outer_t)
    walls = join_walls(walls, door_min_mm / mm_px, door_max_mm / mm_px, 60.0 / mm_px)
    walls = [w for w in walls if w['L'] * mm_px >= 150.0]
    res.update({'walls': walls, 'strong': strong, 'dropped': dropped, 'used': use})
    return res


# ------------------------------------------------------------------ furniture / sanitary / steps (pure Python)
def obj_row(r, g, b, lum_max=172, col_sat=60, col_lum=235):
    """'1' = something drawn on the floor: dark or mid grey, or coloured (furniture renders, sanitary)"""
    out = []
    for i in range(len(r)):
        R, G, B = r[i], g[i], b[i]
        mx = max(R, G, B)
        mn = min(R, G, B)
        lum = (R * 299 + G * 587 + B * 114) / 1000.0
        out.append('1' if lum < lum_max or (mx - mn >= col_sat and lum < col_lum) else '0')
    return ''.join(out)


def _bits(rows):
    return [int(s, 2) if '1' in s else 0 for s in rows]


def _dilate(v, W, r):
    full = (1 << W) - 1
    for _ in range(r):
        h = [(x | (x << 1) | (x >> 1)) & full for x in v]
        v = [h[y] | (h[y - 1] if y else 0) | (h[y + 1] if y + 1 < len(h) else 0) for y in range(len(h))]
    return v


def _wall_mask(walls, W, H, grow):
    m = [0] * H
    for w in walls:
        xs = [w['p'][0], w['q'][0]]
        ys = [w['p'][1], w['q'][1]]
        h = w['t'] / 2.0 + grow
        x0, x1 = int(max(0, min(xs) - h)), int(min(W - 1, max(xs) + h))
        y0, y1 = int(max(0, min(ys) - h)), int(min(H - 1, max(ys) + h))
        if x1 < x0:
            continue
        rm = ((1 << (x1 - x0 + 1)) - 1) << (W - 1 - x1)
        for y in range(y0, y1 + 1):
            m[y] |= rm
    return m


def _to_rows(v, W):
    return [bin(x)[2:].rstrip('L').zfill(W) if x else '0' * W for x in v]


def components(rows):
    """8-connected blobs from run lengths -> [{'x0','y0','x1','y1','n'}]"""
    par = {}

    def f(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    prev = []
    runs = []
    k = 0
    for y, s in enumerate(rows):
        cur = []
        j = 0
        for m in RUN.finditer(s):
            a, b = m.start(), m.end() - 1
            par[k] = k
            while j < len(prev) and prev[j][1] < a - 1:
                j += 1
            jj = j
            while jj < len(prev) and prev[jj][0] <= b + 1:
                ra, rb = f(prev[jj][2]), f(k)
                if ra != rb:
                    par[ra] = rb
                jj += 1
            cur.append((a, b, k))
            runs.append((y, a, b, k))
            k += 1
        prev = cur
    comp = {}
    for y, a, b, i in runs:
        c = comp.setdefault(f(i), {'x0': a, 'x1': b, 'y0': y, 'y1': y, 'n': 0})
        c['x0'] = min(c['x0'], a)
        c['x1'] = max(c['x1'], b)
        c['y1'] = y
        c['n'] += b - a + 1
    return list(comp.values())


def _filled(rows, c):
    """share of the blob's box that is the blob or closed in by it (outline of a bed = full, a door swing = low)"""
    x0, x1, y0, y1 = c['x0'], c['x1'], c['y0'], c['y1']
    w, h = x1 - x0 + 3, y1 - y0 + 3
    seen = bytearray(w * h)
    for yy in range(h):
        y = y0 - 1 + yy
        if 0 <= y < len(rows):
            s = rows[y]
            for xx in range(w):
                x = x0 - 1 + xx
                if 0 <= x < len(s) and s[x] == '1':
                    seen[yy * w + xx] = 2                 # blob
    stack = [0]
    seen[0] = 1
    out = 0
    while stack:
        i = stack.pop()
        out += 1
        yy, xx = divmod(i, w)
        for j in ((i - 1) if xx else -1, (i + 1) if xx + 1 < w else -1, i - w, i + w):
            if 0 <= j < w * h and not seen[j]:
                seen[j] = 1
                stack.append(j)
    return 1.0 - float(out - (2 * w + 2 * h - 4)) / max(1.0, float((w - 2) * (h - 2)))


def _tread_lines(ink, c, along_x):
    """evenly spaced straight lines across the blob = stair treads -> count, spacing px"""
    x0, x1, y0, y1 = c['x0'], c['x1'], c['y0'], c['y1']
    lines = []
    if along_x:                                           # treads run left-right: look at rows
        for y in range(y0, y1 + 1):
            seg = ink[y][x0:x1 + 1]
            if seg.count('1') >= 0.75 * len(seg):
                lines.append(y)
    else:
        for x in range(x0, x1 + 1):
            col = ''.join(ink[y][x] for y in range(y0, y1 + 1))
            if col.count('1') >= 0.75 * len(col):
                lines.append(x)
    grp = []
    for v in lines:
        if grp and v - grp[-1][-1] <= 1:
            grp[-1].append(v)
        else:
            grp.append([v])
    cs = [sum(g) / float(len(g)) for g in grp]
    if len(cs) < 5:
        return 0, 0.0
    gaps = [b - a for a, b in zip(cs, cs[1:])]
    m = sum(gaps) / len(gaps)
    if m <= 0 or max(abs(g - m) for g in gaps) > 0.3 * m:
        return 0, 0.0
    return len(cs), m


# name, category, height mm, test(L, W) with L >= W in mm
KINDS_3D = [
    ('Car', 'generic', 1500, lambda L, W: 3500 <= L <= 5500 and 1500 <= W <= 2300),
    ('Bed', 'furniture', 550, lambda L, W: 1800 <= L <= 2400 and 850 <= W <= 2200),
    ('Bathtub', 'plumbing', 550, lambda L, W: 1350 <= L <= 1900 and 650 <= W <= 900),
    ('Shower', 'plumbing', 60, lambda L, W: 700 <= W and L <= 1300 and L / W < 1.4),
    ('WC', 'plumbing', 400, lambda L, W: 500 <= L <= 800 and 330 <= W <= 520),
    ('Basin', 'plumbing', 850, lambda L, W: 380 <= L <= 700 and 280 <= W < 560),
    ('Chair', 'furniture', 450, lambda L, W: 350 <= W and L <= 650),
    ('Counter / wardrobe', 'furniture', 900, lambda L, W: 450 <= W <= 750 and L >= 1000),
    ('Sofa', 'furniture', 800, lambda L, W: 1400 <= L <= 3200 and 700 <= W <= 1100),
    ('Table', 'furniture', 750, lambda L, W: 700 <= W <= 1300 and 700 <= L <= 2800),
]


def _is_text(orows, c, mm_px):
    """room names / sizes: letters side by side on a line - similar heights, not nested, line much wider than tall"""
    sub = [r[c['x0']:c['x1'] + 1] for r in orows[c['y0']:c['y1'] + 1]]
    parts = [p for p in components(sub) if p['n'] > 2]
    if len(parts) < 3:
        return False
    hs = sorted(p['y1'] - p['y0'] + 1 for p in parts)
    hmed = hs[len(hs) // 2]
    big = max(max(p['x1'] - p['x0'] + 1, p['y1'] - p['y0'] + 1) for p in parts)
    if big > 3.5 * hmed:                                  # a long line or a big shape: not lettering
        return False
    letters = [p for p in parts if 0.5 * hmed <= p['y1'] - p['y0'] + 1 <= 1.6 * hmed]
    if len(letters) < 0.7 * len(parts):
        return False
    letters.sort(key=lambda p: p['x0'])
    nested = 0
    for i, p in enumerate(letters):
        for q in letters[i + 1:]:
            if q['x0'] > p['x1']:
                break
            ov_y = min(p['y1'], q['y1']) - max(p['y0'], q['y0'])
            if ov_y > 0.5 * hmed and min(p['x1'], q['x1']) - q['x0'] > 2:
                nested += 1
    return nested <= len(letters) // 4


def _is_shaft(orows, x0, y0, x1, y1):
    """a box with both diagonals drawn (the plan symbol for a shaft / duct)"""
    W, H = len(orows[0]), len(orows)
    w, h = x1 - x0, y1 - y0
    if min(w, h) < 8:
        return False

    def hit(x, y):
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                xx, yy = int(round(x)) + dx, int(round(y)) + dy
                if 0 <= xx < W and 0 <= yy < H and orows[yy][xx] == '1':
                    return True
        return False

    def frac(pts):
        pts = list(pts)
        return sum(1 for p in pts if hit(*p)) / float(max(1, len(pts)))
    n = int(max(w, h))
    t = [0.1 + 0.8 * i / float(n) for i in range(n + 1)]   # leave the corners out (any box has those)
    d1 = frac((x0 + w * k, y0 + h * k) for k in t)
    d2 = frac((x1 - w * k, y0 + h * k) for k in t)
    mid = frac([(x0 + w * k, y0 + h * 0.5) for k in t[::3]] + [(x0 + w * 0.5, y0 + h * k) for k in t[::3]])
    return d1 >= 0.75 and d2 >= 0.75 and mid < 0.6     # both diagonals, not a filled / hatched block


def find_objects(orows, ink, walls, mm_px, W, H, min_mm=300.0, max_m2=14.0):
    """furniture / sanitary / steps drawn in the plan -> [{'x0','y0','x1','y1','kind','cat','h', 'steps'}] (px)"""
    v = _bits(orows)
    wm = _wall_mask(walls, W, H, 2.0)
    full = (1 << W) - 1
    v = [x & ~m & full for x, m in zip(v, wm)]
    grow = max(1, int(round(60.0 / mm_px)))               # join an object's own parts (outline + pattern)
    d = _dilate(v, W, grow)
    d = [x & ~m & full for x, m in zip(d, wm)]
    drow = _to_rows(d, W)
    res = []
    for c in components(drow):
        wpx, hpx = c['x1'] - c['x0'] + 1, c['y1'] - c['y0'] + 1
        Lmm, Wmm = max(wpx, hpx) * mm_px, min(wpx, hpx) * mm_px
        if Wmm < min_mm or Lmm * Wmm / 1e6 > max_m2 or Lmm / max(Wmm, 1.0) > 8.0 or max(wpx, hpx) < 14:
            continue                                      # text, dimension lines, whole rooms
        g0 = grow
        if Wmm >= 400.0 and _is_shaft(ink, c['x0'] + g0, c['y0'] + g0, c['x1'] - g0, c['y1'] - g0):   # black X only
            res.append(dict(c, x0=c['x0'] + g0, y0=c['y0'] + g0, x1=c['x1'] - g0, y1=c['y1'] - g0,
                            kind='Shaft', cat='generic', h=None, steps=0))
            continue
        st_x = _tread_lines(ink, c, True)
        st_y = _tread_lines(ink, c, False)
        st = st_x if st_x[0] >= st_y[0] else st_y
        if st[0] >= 5 and 180.0 <= st[1] * mm_px <= 380.0:
            res.append(dict(c, kind='Stair', cat='generic', h=None, steps=st[0] + 1, along_y=(st is st_x)))
            continue
        if _filled(drow, c) < 0.55:
            continue                                      # door swings, loose lines
        if _is_text(orows, c, mm_px) or (min(wpx, hpx) <= 15 and max(wpx, hpx) >= 2.5 * min(wpx, hpx) and Wmm < 450):
            continue                                      # room names, areas, a line of text
        kind = ('Object', 'furniture', 750)
        for name, cat, hmm, test in KINDS_3D:
            if test(Lmm, Wmm):
                kind = (name, cat, hmm)
                break
        res.append(dict(c, kind=kind[0], cat=kind[1], h=float(kind[2]), steps=0))
    keep = []
    for o in res:                                         # a box around other objects is a room outline, not furniture
        inside = [p for p in res if p is not o and o['x0'] <= (p['x0'] + p['x1']) / 2.0 <= o['x1']
                  and o['y0'] <= (p['y0'] + p['y1']) / 2.0 <= o['y1'] and (p['x1'] - p['x0']) < (o['x1'] - o['x0'])]
        if not inside:
            keep.append(o)
    return keep


# ------------------------------------------------------------------ scale
STD_MM = [75.0, 100.0, 115.0, 125.0, 150.0, 200.0, 230.0, 250.0, 300.0, 350.0, 400.0, 450.0]


def snap_mm(t):
    best = min(STD_MM, key=lambda s: abs(s - t))
    return float(best) if abs(best - t) <= 0.08 * best else float(int(round(t / 5.0)) * 5)


def parse_scale(text, default=('WALL', 230.0)):
    """'LINE 2000' / 'WALL 230' / 'WIDTH 12000' / '1:100' / 'SCALE 1:50' / 'MMPX 25' / '230' -> (mode, number)"""
    t = str(text or '').strip().upper().replace(',', '.')
    if not t:
        return default
    t = t.replace('ONLY', '').strip()
    if t.startswith('DIM'):                               # what the marked dimension D1 says: 8850, 8.85 m, 27'10"
        raw = re.sub('(?i)only', '', str(text).strip()[3:]).strip(' =:')
        vs = dim_values(raw)
        if vs:
            v, kind = vs[0]
            return 'DIM', v * (1000.0 if kind.startswith('dec') and v < 100 else 1.0)
    if not t or t.startswith('AUTO'):
        return default
    m = re.search(r'1\s*:\s*([\d.]+)', t)
    if m:
        return 'SCALE', float(m.group(1))
    m = re.search(r'([\d.]+)', t)
    if not m:
        return default
    v = float(m.group(1))
    for key in ('LINE', 'LEN', 'BAR'):
        if t.startswith(key):
            return 'LINE', v
    if t.startswith('WID') or t.startswith('OVER'):
        return 'WIDTH', v
    if t.startswith('MMPX') or t.startswith('PX'):
        return 'MMPX', v
    if t.startswith('SCALE'):
        return 'SCALE', v
    return 'WALL', v


def _unscaled(rows):
    res = detect_plan(rows, None)
    keep, _ = network(solid_only(res['pieces']), 0.0, 3.0, res['tmax'] * 4.0) if res['pieces'] else ([], 0)
    return keep, res


def ref_wall_px(rows):
    """thickness (px) of the outer walls: the thickest wall kind that makes up a good part of the walls"""
    keep, res = _unscaled(rows)
    cls = strong_classes(thickness_classes(keep))
    if not cls:
        return None
    tot = sum(w for t, w in cls) or 1.0
    big = [c for c in cls if c[1] >= 0.15 * tot] or cls
    return max(big)[0]


def width_px(rows):
    keep, res = _unscaled(rows)
    if not keep:
        return None
    xs = []
    for p in keep:
        for e in (p['p'], p['q']):
            xs.extend([e[0] - p['t'] / 2.0, e[0] + p['t'] / 2.0])
    return max(xs) - min(xs)


def plan_walls(rows, mode, value, line_px=None, paper_mm_px=None, orows=None, dim_s=None):
    """-> dict(s = mm per px, walls (px) each with 'mm' thickness, msgs).  dim_s = scale from the written dimensions"""
    msgs = []
    s = None
    if dim_s:
        s, mode = dim_s, 'DIMS'
    elif mode == 'MMPX':
        s = value
    elif mode == 'SCALE':
        if paper_mm_px:
            s = paper_mm_px * value
            msgs.append('Scale 1:{0:g} from the PDF page size'.format(value))
        else:
            msgs.append('CHECK 1:{0:g} works for PDFs only (a picture has no paper size) - used the wall thickness 230 instead'.format(value))
            mode, value = 'WALL', 230.0
    elif mode == 'LINE':
        if line_px:
            s = value / line_px
            msgs.append('Scale from your {0:g} mm line ({1:.0f} px on the picture)'.format(value, line_px))
        else:
            msgs.append('CHECK no line to scale from - used the wall thickness 230 instead')
            mode, value = 'WALL', 230.0
    if mode == 'WIDTH':
        w = width_px(rows)
        if w:
            s = value / w
            msgs.append('Scale from the overall width {0:g} mm ({1:.0f} px)'.format(value, w))
        else:
            mode, value = 'WALL', 230.0
    if s is None:                                         # WALL
        r = ref_wall_px(rows)
        if not r:
            raise Exception('no walls found in the picture to scale from - use LINE (a dimension) or SCALE 1:100')
        s = value / r
        msgs.append('Scale from the outer walls = {0:g} mm ({1:.1f} px thick)'.format(value, r))
    res = walls_from_plan(rows, s, orows=orows)
    strong = res['strong']
    cmap = {}
    for i, (t, w) in enumerate(strong):
        cmap[t] = float(value) if (mode == 'WALL' and i == 0) else snap_mm(t * s)
    for w in res['walls']:
        w['mm'] = cmap.get(w['t']) or snap_mm(w['t'] * s)
    res['s'] = s
    res['msgs'] = msgs
    res['mode'] = mode
    return res


INK_THR = (150, 100, 70)                                  # ink = darker than this; 100 / 70 skip grey floor fills
LAST_INK = {}                                             # load_ink keeps the darker ink maps here: thr -> rows


def plan_walls_best(cands, mode, value, line_px=None, paper_mm_px=None, orows=None, dim_s=None):
    """cands = [(thr, rows)] lightest first.  Plans with grey / coloured floor fills melt the rooms into the walls at
    the normal ink level: read with each level and keep the one that finds clearly more wall -> (res, thr, rows)"""
    got = []
    err = None
    for thr, rows in cands:
        try:
            res = plan_walls(rows, mode, value, line_px, paper_mm_px, orows, dim_s)
        except Exception as ex:
            err = ex
            continue
        got.append((sum(w['L'] for w in res['walls']), res, thr, rows))    # wall length in px (same picture)
    if not got:
        raise err or Exception('no walls found in the picture')
    base = got[0] if got[0][2] == cands[0][0] else (0.0, None, None, None)
    best = max(got, key=lambda g: g[0])
    if base[1] is not None and best[0] <= 2.0 * base[0]:   # only when clearly better: a darker level can lose walls
        best = base
    score, res, thr, rows = best
    if thr != cands[0][0]:
        res['msgs'].append('Walls read from the dark lines only (darker than {0}): grey / coloured floor fills ignored'.format(thr))
    return res, thr, rows

def summary(res):
    ws = res['walls']
    nd = sum(1 for w in ws for o in w['ops'] if o['kind'] == 'door')
    nw = sum(1 for w in ws for o in w['ops'] if o['kind'] == 'window')
    by = {}
    for w in ws:
        by[w['mm']] = by.get(w['mm'], 0.0) + w['L'] * res['s'] / 1000.0
    kinds = ', '.join('{0:.0f} mm: {1:.1f} m'.format(k, v) for k, v in sorted(by.items(), reverse=True))
    ob = res.get('objects') or []
    kinds_o = {}
    for o in ob:
        kinds_o[o['kind']] = kinds_o.get(o['kind'], 0) + 1
    extra = ('; objects: ' + ', '.join('{0} {1}'.format(v, k) for k, v in sorted(kinds_o.items()))) if ob else ''
    return '{0} walls ({1}), {2} doors, {3} windows{7}; 1 px = {4:.1f} mm, picture {5:.1f} x {6:.1f} m'.format(
        len(ws), kinds, nd, nw, res['s'], res['W'] * res['s'] / 1000.0, res['H'] * res['s'] / 1000.0, extra)


# ------------------------------------------------------------------ dimensions written on the plan (pure Python + Windows OCR)
#  1. thin straight lines with cross marks (extension lines, ticks, arrows) and a small text next to the middle of each
#     span = dimension lines;  2. every text is cut out, enlarged and read by Windows OCR;  3. number / pixel length of
#     the dimensions that agree = the scale;  4. the dimension points become fixed coordinates the walls are set on.
DIM_TOL = 0.03                                            # written and measured more apart than this: reported, not used
DIM_MIN_TEXT = 9.0                                        # text lower than this (picture px) is not trusted without a check
LAST_MARK = []                                            # load_ink keeps every drawn mark here (light lines too)

PS_DIMS = r'''param([string]$path, [string]$boxes, [string]$heights = '44,64', [string]$prefix = '')
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, [Type]$t) { $task = $asTask.MakeGenericMethod($t).Invoke($null, @($op)); $task.Wait() | Out-Null; $task.Result }
$eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($eng -eq $null) { 'NOENGINE'; exit }
$src = New-Object System.Drawing.Bitmap $path
$items = @()
foreach ($l in [IO.File]::ReadAllLines($boxes)) { $p = $l.Split('|'); if ($p.Length -ge 6) { $items += ,@([int]$p[0], [int]$p[1], [int]$p[2], [int]$p[3], [int]$p[4], [int]$p[5]) } }
$sheetNo = 0
function ReadSheet($sheet, $cells, $v) {
  $script:sheetNo++
  $tmp = [IO.Path]::Combine($env:TEMP, ('PLAN2BIM_dims{0}.png' -f $script:sheetNo))
  $sheet.Save($tmp, [System.Drawing.Imaging.ImageFormat]::Png)
  $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($tmp)) ([Windows.Storage.StorageFile])
  $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
  $dec = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
  $bmp = Await ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
  $res = Await ($eng.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
  $stream.Dispose()
  foreach ($l in $res.Lines) { foreach ($w in $l.Words) { $r = $w.BoundingRect
    $cx = $r.X + $r.Width / 2; $cy = $r.Y + $r.Height / 2
    if ($prefix -and $w.Text -eq $prefix) { continue }
    foreach ($c in $cells) { if (($prefix -or ($cx -ge $c[1] -and $cx -le $c[1] + $c[3])) -and $cy -ge $c[2] -and $cy -le $c[2] + $c[4]) {
      "T|{0}|{1}|{2}|{3}" -f $c[0], $v, [int]$r.X, $w.Text; break } } } }
}
$v = 0
foreach ($hs in $heights.Split(',')) {
  $th = [int]$hs
  $SW = 3400; $SH = 8000; $gap = 70
  $sheet = New-Object System.Drawing.Bitmap $SW, $SH
  $g = [System.Drawing.Graphics]::FromImage($sheet); $g.Clear([System.Drawing.Color]::White)
  $g.InterpolationMode = 'HighQualityBicubic'; $g.PixelOffsetMode = 'Half'
  $cells = @(); $x = $gap; $y = $gap
  foreach ($it in $items) {
    $rx = [Math]::Max(0, $it[1]); $ry = [Math]::Max(0, $it[2])
    $rw = [Math]::Min($src.Width - $rx, $it[3]); $rh = [Math]::Min($src.Height - $ry, $it[4])
    if ($rw -lt 2 -or $rh -lt 2) { continue }
    $crop = $src.Clone((New-Object System.Drawing.Rectangle $rx, $ry, $rw, $rh), [System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
    if ($it[5] -eq 90) { $crop.RotateFlip([System.Drawing.RotateFlipType]::Rotate90FlipNone) }
    if ($it[5] -eq 270) { $crop.RotateFlip([System.Drawing.RotateFlipType]::Rotate270FlipNone) }
    $z = [Math]::Min(14.0, $th / $crop.Height)
    $tw = [int]($crop.Width * $z); $thh = [int]($crop.Height * $z)
    if ($tw -gt $SW - 2 * $gap) { $crop.Dispose(); continue }
    if ($y + $th + $gap -gt $SH) {
      $g.Dispose(); ReadSheet $sheet $cells $v
      $sheet.Dispose(); $sheet = New-Object System.Drawing.Bitmap $SW, $SH
      $g = [System.Drawing.Graphics]::FromImage($sheet); $g.Clear([System.Drawing.Color]::White)
      $g.InterpolationMode = 'HighQualityBicubic'; $g.PixelOffsetMode = 'Half'
      $cells = @(); $x = $gap; $y = $gap }
    if ($prefix) {
      # single letters are only read when they stand in a line of text: a printed word goes in front of each cut-out
      $font = New-Object System.Drawing.Font 'Arial', ([single]($th * 0.8)), ([System.Drawing.FontStyle]::Regular), ([System.Drawing.GraphicsUnit]::Pixel)
      $g.DrawString($prefix, $font, [System.Drawing.Brushes]::Black, [single]$gap, [single]($y + $th * 0.05))
      $x = $gap + [int]$g.MeasureString($prefix, $font).Width + [int]($th * 0.3); $font.Dispose()
    } elseif ($x + $tw + $gap -gt $SW) { $x = $gap; $y += $th + $gap }
    $g.DrawImage($crop, $x, $y, $tw, $thh); $crop.Dispose()
    $cells += ,@($it[0], ($x - 20), ($y - 20), ($tw + 40), ($thh + 40))
    if ($prefix) { $x = $gap; $y += $th + $gap } else { $x += $tw + $gap }
  }
  $g.Dispose()
  if ($cells.Count -gt 0) { ReadSheet $sheet $cells $v }
  $sheet.Dispose()
  $v++
}
$src.Dispose()
'DONE'
'''


def ocr_tiles(path, boxes, heights='44,64', prefix=''):
    """boxes [(x, y, w, h, rot)] in picture px -> {index: [text read at each size]} (Windows OCR, one text per cut-out)"""
    res = {}
    if not boxes:
        return res
    try:
        tmp = _tmpdir()
        ps = os.path.join(tmp, 'dims.ps1')
        with open(ps, 'w') as f:
            f.write(PS_DIMS)
        lst = os.path.join(tmp, 'dims_boxes.txt')
        with open(lst, 'w') as f:
            for i, b in enumerate(boxes):
                f.write('{0}|{1}|{2}|{3}|{4}|{5}\n'.format(i, int(b[0]), int(b[1]), int(b[2]), int(b[3]), int(b[4])))
        o, e = _ps(['-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ps, path, lst, heights] + ([prefix] if prefix else []))
        if 'DONE' not in o:
            log('dims ocr: ' + (e.strip().splitlines() or [o.strip()[:200]])[-1][:300])
        nv = len(heights.split(','))
        got = {}
        for l in o.splitlines():
            p = l.strip().split('|', 4)
            if len(p) == 5 and p[0] == 'T':
                got.setdefault((int(p[1]), int(p[2])), []).append((int(p[3]), p[4]))
        for (i, v), ws in got.items():
            res.setdefault(i, [''] * nv)[v] = ''.join(t for x, t in sorted(ws))
    except Exception as ex:
        log('dims ocr: ' + str(ex))
    return res


_DIGITISH = {'O': '0', 'o': '0', 'D': '0', 'S': '5', 's': '5', 'l': '1', 'I': '1', '|': '1', 'B': '8', 'Z': '2', 'z': '2'}


def dim_values(text):
    """text of a dimension -> [(number, kind)], best first.  kind 'mm' = length known (feet-inches or a unit written),
    'int' / 'dec' = plain number (unit worked out later from all dimensions), a '?' behind = OCR had to be mended"""
    t = (text or '').strip()
    for a, b in ((u'’', "'"), (u'‘', "'"), (u'′', "'"), (u'´', "'"), ('`', "'"), (u'”', '"'),
                 (u'“', '"'), (u'″', '"'), ("''", '"'), (' ', ''), (u'−', '-'), (u'–', '-')):
        t = t.replace(a, b)
    t = t.strip('-_~.,:;')
    if not t or len(t) > 12:
        return []
    out = []
    mend = ''
    if not re.match(r'^[\d\'".,/\-]+(MM|CM|M|mm|cm|m)?$', t):
        t2 = ''.join(_DIGITISH.get(c, c) for c in t)
        if t2 == t or not re.match(r'^[\d\'".,/\-]+$', t2) or sum(1 for c in t if c.isdigit()) * 2 < len(t):
            return []
        t, mend = t2, '?'
    u = t.upper()
    m = re.match(r'^(\d+)\'-?(\d+(?:\.\d+)?)?(?:-?(\d+)/(\d+))?"?$', u)
    if m:
        inch = float(m.group(2) or 0)
        if m.group(3) and float(m.group(4)):
            inch += float(m.group(3)) / float(m.group(4))
        return [((float(m.group(1)) * 12.0 + inch) * 25.4, 'mm' + mend)]
    m = re.match(r'^(\d+(?:[.,]\d+)?)(MM|CM|M)$', u)
    if m:
        v = float(m.group(1).replace(',', '.'))
        return [(v * {'MM': 1.0, 'CM': 10.0, 'M': 1000.0}[m.group(2)], 'mm' + mend)]
    m = re.match(r'^(\d+)"$', u)
    if m:
        d = m.group(1)
        out.append((float(d) * 25.4, 'mm' + mend))
        for i in range(1, len(d) - 1):                    # 12'6" read as 1216": the 1 is the feet mark
            if d[i] == '1' and float(d[i + 1:]) < 12:
                out.append(((float(d[:i]) * 12.0 + float(d[i + 1:])) * 25.4, 'mm?'))
        return out
    m = re.match(r'^(\d+)[.,](\d+)$', u)
    if m:
        v = float(m.group(1) + '.' + m.group(2))
        if len(m.group(2)) == 3:                          # 8,850 = 8850 mm = 8.850 m
            return [(v * 1000.0, 'mm' + mend)]
        return [(v, 'dec' + mend)]
    if re.match(r'^[1-9]\d{1,5}$', u):                   # a leading 0 is an OCR slip
        return [(float(u), 'int' + mend)]
    return []


def _dim_lines(rows, lmin, gapmax, seg_min, tmax=3, solid=0.5, pmin=6):
    """thin straight lines along the rows (a text may break them) -> [{'y0', 'y1', 'a', 'b', 'segs': [(a, b)]}]"""
    live, done = [], []
    for y, s in enumerate(rows):
        cur = []
        if '1' in s:
            grp = []
            for a, b in closed_runs(s, 1):
                if b - a + 1 < pmin:
                    continue
                if grp and a - grp[-1][-1][1] <= gapmax:
                    grp[-1].append((a, b))
                else:
                    grp.append([(a, b)])
            for g in grp:
                ink = sum(b - a + 1 for a, b in g)
                if ink >= lmin and ink >= len(g) * seg_min and ink >= solid * (g[-1][1] - g[0][0] + 1):
                    cur.append({'y0': y, 'y1': y, 'segs': g, 'a': g[0][0], 'b': g[-1][1]})
        nxt = []
        for c in cur:
            for l in live:
                if l['y1'] == y - 1 and min(c['b'], l['b']) - max(c['a'], l['a']) >= 0.9 * max(c['b'] - c['a'], l['b'] - l['a']):
                    l['y1'] = y                           # the same line, more than 1 px thick
                    c = l
                    break
            nxt.append(c)
        keep = set(id(l) for l in nxt)
        done.extend(l for l in live if id(l) not in keep)
        live = nxt
    done.extend(live)
    return [l for l in done if l['y1'] - l['y0'] < tmax]


def _dim_marks(rows, l, k):
    """points where something crosses the line (extension line, tick, arrow) + its ends -> sorted [(x, strong)]"""
    H, W = len(rows), len(rows[0])
    yt, yb = l['y0'], l['y1']

    def reach(x, step, y):
        n = 0
        for j in range(k):
            r = y + step * (j + 1)
            if r < 0 or r >= H or rows[r].find('1', max(0, x - j - 1), min(W, x + j + 2)) < 0:
                break
            n += 1
        return n

    def strict(x, step, y):
        n = 0
        for j in range(1, 3 * k + 1):
            r = y + step * j
            if r < 0 or r >= H or not 0 <= x < W or rows[r][x] != '1':
                break
            n += 1
        return n
    groups = []
    for a, b in l['segs']:
        for x in range(a, b + 1):
            u, d = reach(x, -1, yt), reach(x, 1, yb)
            if (u >= k and d >= 2) or (d >= k and u >= 2):
                if groups and x - groups[-1][-1] <= 1:
                    groups[-1].append(x)
                else:
                    groups.append([x])
    alen = max(14, int(0.012 * max(W, H)))                # longest arrow head
    found = []                                            # [pos, kind x = line across / a = arrow / t = tick, lo, hi, tip side]
    for g in groups:
        if g[-1] - g[0] > 12 * k:                         # a hatch / a wall along the line, not a mark
            continue
        us = [strict(x, -1, yt) for x in g]
        ds = [strict(x, 1, yb) for x in g]
        vs = [u + d for u, d in zip(us, ds)]
        m = max(vs)
        both = sum(1 for u, d in zip(us, ds) if u and d)
        if m >= k + 2 and any(u >= k or d >= k for u, d in zip(us, ds)) and both < 0.6 * len(g) + 2:
            best = [x for x, v in zip(g, vs) if v == m]   # extension line straight across
            found.append([(best[0] + best[-1]) / 2.0 + 0.5, 'x', g[0], g[-1], 0])
        elif len(g) >= 3 and both >= 0.6 * len(g):        # arrow head: the dimension ends at its tip
            ink = [x for x, v in zip(g, vs) if v]
            lo_out = strict(ink[0] - 1, -1, yt) + strict(ink[0] - 1, 1, yb)
            hi_out = strict(ink[-1] + 1, -1, yt) + strict(ink[-1] + 1, 1, yb)
            if bool(lo_out) != bool(hi_out):              # the head thins out towards its tip, its back ends at once
                step = -1 if lo_out else 1
            else:
                cen = sum(i * v for i, v in enumerate(vs)) / float(sum(vs))
                step = 1 if cen < (len(g) - 1) / 2.0 else -1
            x = ink[0] if step < 0 else ink[-1]
            for j in range(alen):
                if not (strict(x + step, -1, yt) or strict(x + step, 1, yb)):
                    break
                x += step
            found.append([x + 0.5 + step, 'a', min(g[0], x), max(g[-1], x), step])
        else:                                             # tick
            found.append([(g[0] + g[-1]) / 2.0 + 0.5, 't', g[0], g[-1], 0])
    marks = []
    for i, m in enumerate(found):
        if m[1] == 'a':
            j = i + m[4]
            edge = m[2] if m[4] < 0 else m[3]
            if 0 <= j < len(found) and found[j][1] != 'a' and abs(found[j][0] - edge) <= alen:
                found[j][2], found[j][3] = min(found[j][2], m[2]), max(found[j][3], m[3])
                continue                                  # the arrow points at this extension line
            end = l['a'] if m[4] < 0 else l['b'] + 1
            if abs(end - edge) <= alen:
                m[0] = float(end)
    for m in found:
        if m[1] == 'a' and any(o is not m and o[1] != 'a' and o[2] <= m[2] and m[3] <= o[3] for o in found):
            continue
        marks.append((m[0], True, m[2], m[3], m[1] == 'x'))
    if not marks or marks[0][0] > l['a'] + 3:
        marks.insert(0, (float(l['a']), False, l['a'], l['a'], False))
    if marks[-1][0] < l['b'] - 2:
        marks.append((l['b'] + 1.0, False, l['b'], l['b'], False))
    return marks


def _text_cluster(rows, xa, xb, r0, r1, cx):
    """ink between rows r0..r1, columns xa..xb -> the group of letters nearest cx: (x0, y0, x1, y1) or None"""
    hb = r1 - r0 + 1
    iv = []
    for r in range(r0, r1 + 1):
        for m in RUN.finditer(rows[r][xa:xb]):
            iv.append((xa + m.start(), xa + m.end() - 1))
    if not iv:
        return None
    iv.sort()
    gap = max(2.0, 0.8 * hb)
    cl = [list(iv[0])]
    for a, b in iv[1:]:
        if a - cl[-1][1] - 1 <= gap:
            cl[-1][1] = max(cl[-1][1], b)
        else:
            cl.append([a, b])
    x0, x1 = min(cl, key=lambda c: abs((c[0] + c[1]) / 2.0 - cx))
    w = x1 - x0 + 1
    if w < 0.4 * hb or w > 14 * hb:
        return None
    y0 = y1 = None
    for r in range(r0, r1 + 1):
        seg = rows[r][x0:x1 + 1]
        if '1' in seg:
            if y0 is None:
                y0 = r
            y1 = r
            if w > 3 * hb and max(len(q) for q in RUN.findall(seg)) >= 0.8 * w:
                return None                               # a line, not lettering
    if y0 is None or y1 - y0 + 1 < 5:
        return None
    return (x0, y0, x1, y1)


def _span_text(rows, l, m0, m1, k, hmax, x_lo=None, x_hi=None):
    """the text of one dimension span: in a break of the line, or just above / below its middle"""
    H = len(rows)
    L = m1 - m0
    cx = (m0 + m1) / 2.0
    for i in range(len(l['segs']) - 1):                   # text sitting in the line
        g0, g1 = l['segs'][i][1] + 1, l['segs'][i + 1][0] - 1
        if g0 < m0 or g1 > m1 or g1 - g0 < 4:
            continue
        r0 = l['y0']
        while r0 > 0 and l['y0'] - r0 < hmax and '1' in rows[r0 - 1][g0 + 1:g1]:
            r0 -= 1
        r1 = l['y1']
        while r1 + 1 < H and r1 - l['y1'] < hmax and '1' in rows[r1 + 1][g0 + 1:g1]:
            r1 += 1
        if l['y0'] - r0 >= hmax or r1 - l['y1'] >= hmax:
            continue
        box = _text_cluster(rows, g0 + 1, g1, r0, r1, (g0 + g1) / 2.0)
        if box is not None and abs((box[0] + box[2]) / 2.0 - cx) <= max(0.3 * L, 4.0):
            return box
    inset = int(min(k + 2, L / 5.0))
    xa, xb = int(m0) + inset + 1, int(m1) - inset
    if x_lo is not None:                                  # clear of the ticks / arrows at both ends
        xa, xb = max(xa, x_lo), min(xb, x_hi)
    if xb - xa < 4:
        return None
    ca, cb = max(xa, int(cx - 0.3 * L)), min(xb, int(cx + 0.3 * L) + 1)    # the text sits over the middle of the span
    best = None
    for step, ys in ((-1, l['y0'] - 1), (1, l['y1'] + 1)):
        r = ys
        skipped = 0
        while 0 <= r < H and '1' not in rows[r][ca:cb]:
            skipped += 1
            r += step
            if skipped > max(6, hmax // 2):
                break
        if skipped < 1 or skipped > max(6, hmax // 2) or not 0 <= r < H:
            continue
        ra = r
        n = 0
        while 0 <= r < H and '1' in rows[r][ca:cb] and n <= hmax:
            n += 1
            r += step
        if n > hmax or n < 5 or skipped > 1.2 * n + 3:
            continue
        box = _text_cluster(rows, xa, xb, min(ra, r - step), max(ra, r - step), cx)
        if box is None or abs((box[0] + box[2]) / 2.0 - cx) > max(0.3 * L, 4.0):
            continue
        if best is None or skipped < best[0]:
            best = (skipped, box)
    return best[1] if best else None


def dim_candidates(rows, vertical=False, limit=160):
    """dimension spans along the rows -> [{'o', 'a', 'b' (points, px), 'c' (line), 'box' (text), 'strong'}]"""
    H = len(rows)
    W = len(rows[0]) if rows else 0
    big = max(W, H)
    hmax = max(12, int(0.035 * big))
    out = []
    for n, l in enumerate(_dim_lines(rows, max(24, int(0.02 * big)), max(30, int(0.09 * big)), max(10, int(0.012 * big)))):
        marks = _dim_marks(rows, l, 3)
        if len(marks) > 60:
            continue
        for (m0, s0, lo0, hi0, e0), (m1, s1, lo1, hi1, e1) in zip(marks, marks[1:]):
            if m1 - m0 < 10 or (not (s0 and s1) and m1 - m0 < max(24, 0.02 * big)):
                continue                                  # too short / the bit of line past the last tick
            xa, xb = int(hi0) + 3, int(lo1) - 2
            if xb - xa >= 6 and any(0 <= r < H and rows[r].count('1', xa, xb) > 0.25 * (xb - xa)
                                    for r in (l['y0'] - 2, l['y1'] + 2)):
                continue                                  # the face of a wall / a hatch, not a line on its own
            box = _span_text(rows, l, m0, m1, 3, hmax, hi0 + 3, lo1 - 2)
            if box is None:
                continue
            out.append({'o': 'V' if vertical else 'H', 'a': m0, 'b': m1, 'c': (l['y0'] + l['y1'] + 1) / 2.0,
                        'box': box, 'strong': bool(s0 and s1), 'chain': ('V' if vertical else 'H', n)})
    out.sort(key=lambda d: (not d['strong'], -(d['b'] - d['a'])))
    keep = []
    for d in out:                                         # a thick line gives the same dimension on 2 rows
        bx = d['box']
        if not any(abs(bx[0] - k['box'][0]) <= 3 and abs(bx[2] - k['box'][2]) <= 3 and abs(bx[1] - k['box'][1]) <= 3
                   and abs(d['a'] - k['a']) <= 3 and abs(d['b'] - k['b']) <= 3 for k in keep):
            keep.append(d)
    return keep[:limit]


def read_dims(path, mark_rows, f=1.0, wall_px=None, ocr=None):
    """every dimension found on the picture, read -> list of dims: + 'txt' (as read), 'vals' [(number, kind)], 'sure',
    'th' (text height, picture px).  f = working px per picture px.  ocr = reader for tests"""
    if not mark_rows:
        return []
    dims = dim_candidates(mark_rows, False)
    cols = transpose(mark_rows)
    for d in dim_candidates(cols, True):
        x0, y0, x1, y1 = d['box']
        d['box'] = (y0, x0, y1, x1)                       # back to picture directions
        dims.append(d)
    boxes = []
    for d in dims:
        x0, y0, x1, y1 = d['box']
        pad = 2
        bx = ((x0 - pad) / f, (y0 - pad) / f, (x1 - x0 + 1 + 2 * pad) / f, (y1 - y0 + 1 + 2 * pad) / f)
        d['th'] = ((x1 - x0 + 1) if d['o'] == 'V' else (y1 - y0 + 1)) / f
        boxes.append((bx[0], bx[1], bx[2] + 1, bx[3] + 1, 90 if d['o'] == 'V' else 0))
    texts = (ocr or ocr_tiles)(path, boxes)
    out = []
    for i, d in enumerate(dims):
        tx = [t for t in (texts.get(i) or []) if t]
        vs = [dim_values(t) for t in tx]
        vs = [v for v in vs if v]
        if not vs:
            if tx:
                d['txt'] = tx[0]
            d['vals'], d['sure'] = [], False
            out.append(d)
            continue
        d['txt'] = [t for t in tx if dim_values(t)][0]
        same = len(vs) >= 2 and all(abs(v[0][0] - vs[0][0][0]) < 1e-6 and v[0][1] == vs[0][0][1] for v in vs)
        vals = []
        for v in vs:
            for q in v:
                if not any(abs(q[0] - p[0]) < 1e-6 and q[1].rstrip('?') == p[1].rstrip('?') for p in vals):
                    vals.append(q)
        d['vals'] = vals
        d['sure'] = bool(same and d['th'] >= DIM_MIN_TEXT and not vals[0][1].endswith('?'))
        out.append(d)
    return out


DIM_UNITS = [('mm', {'int': 1.0}), ('m', {'dec': 1000.0, 'int': 1000.0}), ('cm', {'int': 10.0, 'dec': 10.0}),
             ('feet', {'dec': 304.8, 'int': 304.8}), ('inch', {'int': 25.4, 'dec': 25.4})]


def _dim_mm(q, mult):
    kind = q[1].rstrip('?')
    if kind == 'mm':
        return q[0]
    return q[0] * mult[kind] if kind in mult else None


def dim_scale(dims, wall_px=None, fixed_s=None):
    """-> {'s' mm per working px, 'unit', 'used': dims with 'mm', 'off': dims that disagree, 'sure'} or None"""
    best = None
    for rank, (unit, mult) in enumerate(DIM_UNITS):
        items = []
        for d in dims:
            L = d['b'] - d['a']
            for q in d.get('vals') or []:
                mm = _dim_mm(q, mult)
                if mm and mm > 0:
                    items.append((d, mm, mm / L, bool(d.get('sure')) and q is d['vals'][0], q))
        if not items:
            continue
        cands = [fixed_s] if fixed_s else sorted(set(it[2] for it in items if it[3]) or set(it[2] for it in items))
        top = None
        for sc in cands:
            inl = {}
            for d, mm, si, ok, q in items:
                L = d['b'] - d['a']
                if abs(mm - L * sc) <= max(DIM_TOL * mm, 2.0 * sc):
                    if id(d) not in inl or abs(mm - L * sc) < abs(inl[id(d)][1] - L * sc):
                        inl[id(d)] = (d, mm, ok, q)
            key = (sum(1 for v in inl.values() if v[2]), len(inl), sum(v[0]['b'] - v[0]['a'] for v in inl.values()))
            if top is None or key > top[0]:
                top = (key, sc, inl)
        key, sc, inl = top
        if not inl:
            continue
        used = list(inl.values())
        s = fixed_s or sum(v[1] for v in used) / sum(v[0]['b'] - v[0]['a'] for v in used)
        ok_wall = wall_px is None or 45.0 <= wall_px * s <= 900.0
        score = (ok_wall, key[0], key[1], -rank)
        if best is None or score > best[0]:
            best = (score, s, unit, mult, used)
    if best is None:
        return None
    score, s, unit, mult, used = best
    if not score[0] and not fixed_s:
        return None
    ids = set(id(v[0]) for v in used)
    res_used = []
    for d, mm, ok, q in used:
        d['mm'] = mm
        d['ok'] = ok                                      # read clearly: may fix wall positions
        d['mended'] = q[1].endswith('?')
        res_used.append(d)
    off = []
    for d in dims:
        if id(d) in ids or not d.get('vals'):
            continue
        mm = _dim_mm(d['vals'][0], mult)
        if mm:
            d['mm'] = mm
            off.append(d)
    n_sure = sum(1 for d in res_used if d.get('ok'))
    sure = n_sure >= 2 or (n_sure == 1 and wall_px is not None and (len(res_used) >= 2 or res_used[0].get('strong')))
    return {'s': s, 'unit': unit, 'used': res_used, 'off': off, 'sure': bool(sure or fixed_s)}


def dim_first(dims, sc=None):
    """the dimension the user is asked about (D1): the longest one used; nothing read for sure -> the first span of the
    dimension line with the most numbers on it (None when no text next to a line reads as a number)"""
    if sc and sc.get('sure') and sc.get('used'):
        return max(sc['used'], key=lambda d: d['b'] - d['a'])
    ch = {}
    for d in dims:
        if d.get('vals') and d.get('strong'):
            c = ch.setdefault(d['chain'], [0, 0.0])
            c[0] += 1
            c[1] = max(c[1], d['b'] - d['a'])
    if not ch:
        return None
    best = max(ch, key=lambda k: tuple(ch[k]))
    return min((d for d in dims if d['chain'] == best and d.get('strong')), key=lambda d: d['a'])


def dim_text(mm, unit='mm'):
    if unit in ('feet', 'inch'):
        tot = int(round(mm / 25.4))
        return '{0}\'{1}"'.format(tot // 12, tot % 12)
    return '{0:.0f}'.format(mm)


def dim_report(dims, sc, unit=None):
    """lines for the result"""
    out = []
    if sc:
        cnt = {}
        for d in sc['used']:
            if d.get('typed'):
                k = '{0:g}'.format(d['mm'])
            elif d.get('mended'):                         # OCR slip mended (12'6" read as 1216"): show what was used
                k = dim_text(d['mm'], 'feet' if '"' in str(d.get('txt')) else 'mm')
            else:
                k = str(d.get('txt') or dim_text(d['mm']))
            cnt[k] = cnt.get(k, 0) + 1
        txt = ', '.join(k + (' (x{0})'.format(n) if n > 1 else '') for k, n in sorted(cnt.items(), key=lambda c: -c[1])[:12])
        plain = any(q[1].rstrip('?') in ('int', 'dec') for d in sc['used'] for q in d.get('vals') or [])
        out.append('Dimensions read on the plan ({0} used{1}): {2}'.format(
            len(sc['used']), ', numbers taken as ' + sc['unit'] if plain else '', txt))
        for d in sc['off'][:5]:
            out.append('CHECK dimension "{0}" = {1:.0f} mm but it measures {2:.0f} mm on the picture - not used'.format(
                d.get('txt', '?'), d['mm'], (d['b'] - d['a']) * sc['s']))
        if len(sc['off']) > 5:
            out.append('CHECK {0} more dimensions do not fit the picture - not used'.format(len(sc['off']) - 5))
    return out


def _dim_axis(used, o, s):
    """dimension points of one direction -> sorted [(px, mm)] fixed coordinates, messages"""
    tol = 1.6
    pts = []
    for d in used:
        if d['o'] == o:
            pts.extend([d['a'], d['b']])
    pts.sort()
    nodes = []
    for p in pts:
        if nodes and p - nodes[-1][-1] <= tol:
            nodes[-1].append(p)
        else:
            nodes.append([p])
    px = [sum(n) / len(n) for n in nodes]

    def node(p):
        return min(range(len(px)), key=lambda i: abs(px[i] - p))
    par = list(range(len(px)))
    pos = [p * s for p in px]
    members = dict((i, [i]) for i in range(len(px)))

    def find(a):
        while par[a] != a:
            a = par[a]
        return a
    msgs = []
    for d in sorted((d for d in used if d['o'] == o), key=lambda d: d['b'] - d['a']):
        i, j = node(d['a']), node(d['b'])
        if i == j:
            continue
        ri, rj = find(i), find(j)
        if ri == rj:
            gap = pos[j] - pos[i] - d['mm']
            if abs(gap) > max(30.0, 0.003 * d['mm']):
                msgs.append('CHECK dimension {0:.0f} is {1:.0f} mm {2} than the dimensions inside it add up to'.format(
                    d['mm'], abs(gap), 'smaller' if gap > 0 else 'bigger'))
            continue
        shift = pos[i] + d['mm'] - pos[j]
        for m in members[rj]:
            pos[m] += shift
        members[ri].extend(members[rj])
        par[rj] = ri
    for r in set(find(i) for i in range(len(px))):        # each chain stays where it is on the picture
        ms = members[r]
        off = sum(pos[m] - px[m] * s for m in ms) / len(ms)
        for m in ms:
            pos[m] -= off
    anchors = []
    for p, q in sorted(zip(px, pos)):
        if anchors and q <= anchors[-1][1]:
            continue
        anchors.append((p, q))
    return anchors, msgs


def _dim_map(anchors, s):
    """px -> mm along one direction: exact on the dimension points, the plan scale elsewhere"""
    xs = [a[0] for a in anchors]

    def fn(p):
        if not anchors:
            return p * s
        if p <= xs[0]:
            return anchors[0][1] + (p - xs[0]) * s
        if p >= xs[-1]:
            return anchors[-1][1] + (p - xs[-1]) * s
        i = bisect.bisect_right(xs, p)
        (p0, q0), (p1, q1) = anchors[i - 1], anchors[i]
        return q0 + (q1 - q0) * (p - p0) / (p1 - p0)
    return fn


def dim_fit(res, sc):
    """walls set on the dimension points: res['mx'], res['my'] (px -> mm), each wall 'pm', 'qm' (mm; y down) -> messages"""
    s = res['s']
    used = [d for d in (sc['used'] if sc else []) if d.get('ok') or d.get('typed')]
    ax, msgs = _dim_axis(used, 'H', s)
    ay, m2 = _dim_axis(used, 'V', s)
    msgs += m2
    mx, my = _dim_map(ax, s), _dim_map(ay, s)
    res['mx'], res['my'] = mx, my
    res['ax'], res['ay'] = ax, ay
    snapped = [0]

    def line_mm(c, t_px, t_mm, anchors, fn):
        """centre line coordinate of a wall: a face or the centre on a dimension point -> exactly there"""
        best = None
        for p, q in anchors:
            for dp, dq in ((0.0, 0.0), (-t_px / 2.0, -t_mm / 2.0), (t_px / 2.0, t_mm / 2.0)):
                e = abs(c + dp - p)
                if e <= max(2.0, 0.2 * t_px) and (best is None or e < best[0]):
                    best = (e, q - dq)
        if best is None:
            return fn(c)
        snapped[0] += 1
        return best[1]
    vs, hs = [], []
    for w in res['walls']:
        (x0, y0), (x1, y1) = w['p'], w['q']
        w['ax'] = 'V' if abs(x1 - x0) < 1e-6 else ('H' if abs(y1 - y0) < 1e-6 else None)
        if w['ax'] == 'V':
            w['cm'] = line_mm(x0, w['t'], w['mm'], ax, mx)
            vs.append(w)
        elif w['ax'] == 'H':
            w['cm'] = line_mm(y0, w['t'], w['mm'], ay, my)
            hs.append(w)

    def end_mm(v, lo, hi, others, k, fn):
        """end of a wall: on the centre line of the wall it meets, else by the map"""
        best = None
        for o in others:
            c = o['p'][k]
            a, b = sorted((o['p'][1 - k], o['q'][1 - k]))
            if abs(c - v) <= 1.0 and a - o['t'] <= lo and hi <= b + o['t'] and (best is None or abs(c - v) < best[0]):
                best = (abs(c - v), o['cm'])
        return best[1] if best else fn(v)
    for w in res['walls']:
        (x0, y0), (x1, y1) = w['p'], w['q']
        if w['ax'] == 'V':
            w['pm'] = (w['cm'], end_mm(y0, x0, x0, hs, 1, my))
            w['qm'] = (w['cm'], end_mm(y1, x0, x0, hs, 1, my))
        elif w['ax'] == 'H':
            w['pm'] = (end_mm(x0, y0, y0, vs, 0, mx), w['cm'])
            w['qm'] = (end_mm(x1, y0, y0, vs, 0, mx), w['cm'])
        else:
            w['pm'], w['qm'] = (mx(x0), my(y0)), (mx(x1), my(y1))
    if ax or ay:
        msgs.insert(0, 'Walls set on the dimension points: {0} wall lines sit exactly on a written dimension '
                       '({1} points across, {2} up-down)'.format(snapped[0], len(ax), len(ay)))
    return msgs


# ------------------------------------------------------------------ grid lines with bubbles drawn on the plan (pure Python)
def _ink_near(rows, x, y):
    H, W = len(rows), len(rows[0])
    for yy in (y - 1, y, y + 1):
        if 0 <= yy < H and rows[yy].find('1', max(0, x - 1), min(W, x + 2)) >= 0:
            return True
    return False


def _ring(rows, cx, yc, r):
    """a circle of radius r drawn around (cx, yc), on its own (clear just inside and outside) -> hits of 24, 0 = no"""
    H, W = len(rows), len(rows[0])
    hits = inner = outer = core = 0
    for i in range(24):
        ca, sa = math.cos(math.pi * i / 12.0), math.sin(math.pi * i / 12.0)
        if _ink_near(rows, int(round(cx + r * ca)), int(round(yc + r * sa))):
            hits += 1
        for rr, which in ((r - 3.0, 0), (r + 3.5, 1)):
            px_, py_ = int(round(cx + rr * ca)), int(round(yc + rr * sa))
            if 0 <= py_ < H and 0 <= px_ < W and rows[py_][px_] == '1':
                if which:
                    outer += 1
                else:
                    inner += 1
        if _ink_near(rows, int(round(cx + 0.45 * r * ca)), int(round(yc + 0.45 * r * sa))):
            core += 1
    # a ring on its own: clear just outside; inside only a label (a filled blob or a busy corner of the plan is no bubble)
    return hits if (hits >= 20 and outer <= 6 and (inner <= 8 or r < 10) and core <= 17) else 0


def _bubble(rows, yc, e, step, rmin, rmax):
    """circle standing on the end e of a line along row yc (step = which way is out) -> (centre x, radius) or None"""
    H, W = len(rows), len(rows[0])
    best = None
    tried = set()
    x = e + step * int(2 * rmin)
    lim = e + step * int(2 * rmax + 3)
    while 0 <= x < W and (x - lim) * step <= 0:
        if any(0 <= yy < H and rows[yy][x] == '1' for yy in (yc - 1, yc, yc + 1)):      # far side of the ring?
            for e0 in (e, e + step, e + 2 * step, e - step):
                r = abs(x - e0) / 2.0
                key = int(r * 2)
                if r < rmin or r > rmax or key in tried:
                    continue
                tried.add(key)
                cx = (x + e0) / 2.0
                hits = _ring(rows, cx, yc, r)
                if hits and (best is None or hits > best[0] or (hits == best[0] and r > best[2])):
                    best = (hits, cx, r)
        x += step
    return (best[1], best[2]) if best else None


def grid_candidates(rows, vertical=False):
    """long thin lines (dash-dot or solid) with a bubble on an end -> [{'o', 'c', 'a', 'b', 'bub': [(centre, r)]}]
    rows = the picture's rows for lines running left-right; pass the transposed picture for up-down lines"""
    H = len(rows)
    W = len(rows[0]) if rows else 0
    big = max(W, H)
    rmin, rmax = max(5.0, 0.005 * big), max(12.0, 0.045 * big)
    out = []
    for l in _dim_lines(rows, int(0.35 * W), max(8, int(0.02 * big)), 3, 3, 0.35, 3):
        yc = (l['y0'] + l['y1']) // 2
        bubs = []
        ends = [(sg[0], -1) for sg in l['segs'][:4]] + [(sg[1], 1) for sg in l['segs'][-4:][::-1]]
        for step in (-1, 1):                              # the label inside a bubble can look like a bit of the line
            for e in [e_ for e_, s_ in ends if s_ == step]:
                b = _bubble(rows, yc, e, step, rmin, rmax)
                if b is not None:
                    bubs.append(b)
                    break
        if bubs:
            out.append({'o': 'V' if vertical else 'H', 'c': (l['y0'] + l['y1'] + 1) / 2.0, 'a': float(l['a']),
                        'b': l['b'] + 1.0, 'bub': bubs})
    # the bubbles of one direction stand in a row: keep that row, look along it for bubbles whose line was missed
    rails = {}
    for g in out:
        for cx, r in g['bub']:
            k = [k for k in rails if abs(k[0] - cx) <= 3 and abs(k[1] - r) <= 2]
            rails.setdefault(k[0] if k else (cx, r), []).append(g)
    rails = dict((k, v) for k, v in rails.items() if len(v) >= 3)        # 3 bubbles in a row: a real grid
    if not rails:
        return []
    out = [g for g in out if any(any(g is x for x in v) for v in rails.values())]
    for g in out:
        g['bub'] = [b_ for b_ in g['bub'] if any(abs(k[0] - b_[0]) <= 3 and abs(k[1] - b_[1]) <= 2 for k in rails)]
    a_med = sorted(g['a'] for g in out)[len(out) // 2]
    b_med = sorted(g['b'] for g in out)[len(out) // 2]
    for (cx, r), v in sorted(rails.items(), key=lambda kv: -len(kv[1]))[:1]:
        run = []
        for y in range(H):
            ok = _ring(rows, cx, y, r) or _ring(rows, cx + 1, y, r)
            if ok:
                run.append(y)
            if (not ok or y == H - 1) and run:
                yc = (run[0] + run[-1]) / 2.0 + 0.5
                if not any(abs(g['c'] - yc) <= 3.0 for g in out):
                    out.append({'o': 'V' if vertical else 'H', 'c': yc, 'a': a_med, 'b': b_med, 'bub': [(cx, r)], 'rail': True})
                run = []
    out.sort(key=lambda g: g['c'])
    keep = []
    for g in out:                                         # a line 2 px thick shows twice
        if keep and g['c'] - keep[-1]['c'] <= 3.0:
            if g['b'] - g['a'] > keep[-1]['b'] - keep[-1]['a']:
                keep[-1] = g
            continue
        keep.append(g)
    rad = max(r for g in keep for c_, r in g['bub'])
    if any(b['c'] - a['c'] < 4.0 * rad for a, b in zip(keep, keep[1:])):
        return []                                         # bubbles would sit on top of each other: not a grid
    return keep


_LETTERS = [c for c in 'ABCDEFGHJKLMNPQRSTUVWXYZ']         # I and O are not used for grids


def _grid_seq(kind, n, start=0):
    if kind == 'num':
        return [str(start + i + 1) for i in range(n)]
    out = []
    for i in range(start, start + n):
        out.append(_LETTERS[i] if i < len(_LETTERS) else _LETTERS[i // len(_LETTERS) - 1] + _LETTERS[i % len(_LETTERS)])
    return out


def _grid_label(t):
    t = re.sub(r'[^A-Za-z0-9]', '', t or '').upper()
    if re.match(r'^\d{1,3}$', t) or re.match(r'^[A-Z]{1,2}$', t):
        return t
    return ''


def name_grids(lines, default_kind):
    """lines of one direction in order, each with 'read' (OCR of its bubble, may be '') -> 'name', 'guessed' set;
    names follow one run (1, 2, 3 ... or A, B, C ...) fitted to the labels that could be read -> kind used"""
    reads = [_grid_label(g.get('read')) for g in lines]
    nums = sum(1 for r in reads if r.isdigit())
    lets = sum(1 for r in reads if r and not r.isdigit())
    kind = 'num' if nums > lets else ('let' if lets > nums else default_kind)
    n = len(lines)
    best = (0, 0, False)
    for rev in (False, True):
        for start in range(0, 40):
            seq = _grid_seq(kind, n, start)
            if rev:
                seq = seq[::-1]
            hit = sum(1 for r, s in zip(reads, seq) if r == s)
            if hit > best[0]:
                best = (hit, start, rev)
    seq = _grid_seq(kind, n, best[1])
    if best[2]:
        seq = seq[::-1]
    for g, r, s in zip(lines, reads, seq):
        g['name'] = s
        g['guessed'] = r != s
    return kind


def find_grids(path, mark_rows, f=1.0, ocr=None):
    """grid lines of the picture with names -> {'v': up-down lines left to right, 'h': left-right lines top to bottom}"""
    res = {'v': [], 'h': []}
    if not mark_rows:
        return res
    try:
        h = grid_candidates(mark_rows, False)
        v = grid_candidates(transpose(mark_rows), True)
    except Exception as ex:
        log('grids: ' + str(ex))
        return res
    if len(h) + len(v) < 2:
        return res
    boxes = []
    for g in v + h:
        cx, r = g['bub'][0]
        k = 0.58 * r
        if g['o'] == 'V':                                 # line runs up-down: 'c' is x, the bubble centre is a y
            boxes.append(((g['c'] - k) / f, (cx - k) / f, 2 * k / f + 1, 2 * k / f + 1, 0))
        else:
            boxes.append(((cx - k) / f, (g['c'] - k) / f, 2 * k / f + 1, 2 * k / f + 1, 0))
    texts = (ocr or ocr_tiles)(path, boxes, '48,72', 'Grid') if boxes else {}
    for i, g in enumerate(v + h):
        tx = [_grid_label(re.sub('(?i)^grid', '', t.strip())) for t in (texts.get(i) or [])]
        tx = sorted(set(t for t in tx if t))
        g['read'] = tx[0] if len(tx) == 1 else ''              # the run of names (1, 2, 3 ...) then has to agree with it
    kv = name_grids(v, 'num') if v else None
    kh = name_grids(h, 'let' if kv != 'let' else 'num') if h else None
    if v and h and kv == kh:                              # both directions must not share names
        name_grids(h, 'let' if kv == 'num' else 'num')
        for g in h:
            g['guessed'] = True
    res['v'], res['h'] = v, h
    return res


def _mask_updown(rows, lines, lw):
    H, W = len(rows), len(rows[0])
    rows = list(rows)
    for g in lines:
        x = int(g['c'])
        if not 0 <= x < W:
            continue
        for y in range(max(0, int(g['a'])), min(H, int(g['b']))):
            s = rows[y]
            if '1' not in s[max(0, x - 1):x + 2]:
                continue
            k = x if s[x] == '1' else (x - 1 if x > 0 and s[x - 1] == '1' else x + 1)
            a = b = k
            while a > 0 and s[a - 1] == '1':
                a -= 1
            while b + 1 < W and s[b + 1] == '1':
                b += 1
            if b - a + 1 <= lw:                           # thin here: the grid line alone, not a wall on it
                rows[y] = s[:a] + '0' * (b - a + 1) + s[b + 1:]
        for cy, r in g['bub']:
            x0, x1 = max(0, int(g['c'] - r - 2)), min(W, int(g['c'] + r + 3))
            for yy in range(max(0, int(cy - r - 2)), min(H, int(cy + r + 3))):
                rows[yy] = rows[yy][:x0] + '0' * (x1 - x0) + rows[yy][x1:]
    return rows


def mask_grids(rows, gr, lw=3):
    """grid lines and bubbles rubbed out, so they are not read as walls / furniture (a wall on a grid line stays)"""
    if not rows or not gr or not (gr['v'] or gr['h']):
        return rows
    if gr['v']:
        rows = _mask_updown(rows, gr['v'], lw)
    if gr['h']:
        rows = transpose(_mask_updown(transpose(rows), gr['h'], lw))
    return rows


def grid_report(gr):
    out = []
    n = len(gr['v']) + len(gr['h'])
    if not n:
        return out
    for key, word in (('v', 'up-down'), ('h', 'left-right')):
        ls = gr[key]
        if ls:
            rd = [g['name'] for g in ls if not g['guessed']]
            out.append('Grid lines {0}: {1} ({2} .. {3}); names read from the bubbles: {4}; the others follow in order'.format(
                word, len(ls), ls[0]['name'], ls[-1]['name'], ', '.join(rd) if rd else 'none (text too small) - named in order'))
    return out


def find_dims(path, rows, f=1.0):
    """dimensions of the picture -> {'dims', 'sc' (scale from them or None), 'd1' (the one the user is asked about),
    'wall_px'}.  Needs load_ink(path) run just before (LAST_MARK)"""
    try:
        wall_px = ref_wall_px(rows)
    except Exception:
        wall_px = None
    try:
        dl = read_dims(path, LAST_MARK, f, wall_px)
        sc = dim_scale(dl, wall_px)
    except Exception as ex:
        log('dims: ' + str(ex))
        dl, sc = [], None
    return {'dims': dl, 'sc': sc, 'd1': dim_first(dl, sc), 'wall_px': wall_px}


def dim_typed(dm, value):
    """the user says dimension D1 = value mm -> scale (equal spans on the same line counted in), message"""
    d1 = dm['d1']
    L1 = d1['b'] - d1['a']
    same = [d for d in dm['dims'] if d is d1 or (abs(d['b'] - d['a'] - L1) <= 1.0 and d.get('strong') and not d.get('sure'))]
    s = value * len(same) / sum(d['b'] - d['a'] for d in same)
    sc = dim_scale(dm['dims'], None, s) or {'s': s, 'unit': 'mm', 'used': [], 'off': [], 'sure': True}
    for d in same:                                        # spans as long as D1 whose text is too small: the same number
        d['typed'], d['mm'] = True, float(value)
    sc['used'] = [d for d in sc['used'] if d.get('ok') and not d.get('typed')] + same
    sc['off'] = [d for d in sc['off'] if d is not d1 and d.get('sure')]
    dm['sc'] = sc
    return s, 'SCALE 1 px = {3:.2f} mm - from dimension D1 = {0:g} mm as you typed ({1:.0f} px on the picture{2})'.format(
        value, L1, '; {0} dimension spans of the same length are taken as {1:g} too'.format(len(same) - 1, value) if len(same) > 1 else '', s)


# ------------------------------------------------------------------ the scale is decided and checked before anything is placed
class NotPlaced(Exception):
    """the picture cannot be placed at a scale that can be trusted; .lines = what was read and why"""
    def __init__(self, lines):
        Exception.__init__(self, lines[0] if lines else 'not placed')
        self.lines = list(lines)


def plan_facts(res):
    """-> dict of what the building would be at this scale: walls, total m, size m, thickest wall mm, doors"""
    s = res['s']
    ws = res['walls']
    xs = [p[0] for w in ws for p in (w['p'], w['q'])]
    ys = [p[1] for w in ws for p in (w['p'], w['q'])]
    doors = sorted(o['w'] * s for w in ws for o in w['ops'] if o['kind'] == 'door')
    strong = res.get('strong') or []
    return {'n': len(ws), 'tot': sum(w['L'] for w in ws) * s / 1000.0,
            'bw': (max(xs) - min(xs)) * s / 1000.0 if xs else 0.0, 'bh': (max(ys) - min(ys)) * s / 1000.0 if ys else 0.0,
            'top': max(c[0] for c in strong) * s if strong else 0.0, 'top_px': max(c[0] for c in strong) if strong else 0.0,
            'doors': doors, 'door': doors[len(doors) // 2] if doors else None}


def plan_check(res):
    """is this a believable building? -> (reason it is not, or '', one line of facts)"""
    k = plan_facts(res)
    facts = '{0} walls, the thickest {1:.0f} mm; {2}; building {3:.1f} x {4:.1f} m'.format(
        k['n'], k['top'], 'doors about {0:.0f} mm wide'.format(k['door']) if k['door'] else 'no door openings found', k['bw'], k['bh'])
    if k['n'] < 3 or k['tot'] < 6.0:
        return 'only {0} wall(s), {1:.1f} m in all, could be read - this does not look like a floor plan the tool can use'.format(
            k['n'], k['tot']), facts
    big = max(k['bw'], k['bh'])
    if big < 2.5 or big > 500.0:
        return 'the building would be {0:.1f} x {1:.1f} m'.format(k['bw'], k['bh']), facts
    hi = 450.0 if k['top_px'] >= 5.0 else 650.0           # a wall only 3-4 px thick cannot be measured well
    if not 55.0 <= k['top'] <= hi:
        return 'the walls would be {0:.0f} mm thick'.format(k['top']), facts
    if len(k['doors']) >= 3 and not 550.0 <= k['door'] <= 1600.0:
        return 'the doors would be about {0:.0f} mm wide'.format(k['door']), facts
    return '', facts


def _door_score(res):
    """how far the usual door opening is from a normal door (850 mm); openings over 1.6 m are not doors -> mm, less is better"""
    d = [w for w in plan_facts(res)['doors'] if w < 1600.0]
    return abs(d[len(d) // 2] - 850.0) if d else 400.0


def decide(cands, dm, scale_text, line_px=None, paper=None, orows=None):
    """scale first, then the walls, then the checks -> (res, ink level, rows); res['how'] = lines saying what was decided.
    Raises NotPlaced when no scale can be trusted (nothing may be put into Revit then).
    Order: what the user typed for D1 / an exact scale the user gave  >  dimensions read on the picture  >
    no dimension: standard wall thickness 200 or 150 mm.  A scale the user typed is kept even when a check fails."""
    txt = str(scale_text or '').strip()
    up = txt.upper()
    only = 'ONLY' in up
    auto = not up or up.startswith('AUTO')
    mode, value = parse_scale(txt)
    sc, d1, dims = dm.get('sc'), dm.get('d1'), dm.get('dims') or []
    how = []
    dim_s = None
    source = 'input'
    n_sure = sum(1 for d in dims if d.get('sure'))
    exact_input = mode == 'MMPX' or (mode == 'LINE' and line_px) or (mode == 'SCALE' and paper)
    if mode == 'DIM':
        if d1 is None:
            raise NotPlaced(['DIM {0:g} was given but no dimension line was found on this picture - give the scale another way '
                             '(WALL 200, WIDTH 12000, 1:100 for a PDF, or LINE)'.format(value)])
        dim_s, m_ = dim_typed(dm, value)
        sc = dm['sc']
        how.append(m_)
        source = 'typed'
    elif only or exact_input:
        if sc and sc['sure']:
            how.append('(the dimensions on the picture would give 1 px = {0:.2f} mm - your own scale was used)'.format(sc['s']))
    elif sc and sc['sure']:
        dim_s, source = sc['s'], 'dims'
        how.append('SCALE 1 px = {0:.2f} mm - from the dimensions written on the plan'.format(dim_s))
        how.extend(dim_report(dims, sc))
    elif sc and len(sc['used']) >= 3:
        dim_s, source = sc['s'], 'approx'
        th = min(d['th'] for d in sc['used'])
        how.append('SCALE 1 px = {0:.1f} mm - from {1} dimensions on the plan read with difficulty (text only {2:.0f} px high)'.format(
            dim_s, len(sc['used']), th))
        how.append('CHECK the scale can be off by about 1 % because single digits may be misread. For the exact size type what '
                   'the dimension marked D1 says as the scale: DIM 3500 (or DIM 11\'6")')
    elif auto and n_sure >= 2:
        raise NotPlaced(['The dimensions read on the picture do not agree with each other, so no scale can be trusted: ' +
                         ', '.join('"{0}" over {1:.0f} px'.format(d.get('txt'), d['b'] - d['a']) for d in dims if d.get('sure'))[:400],
                         'Give the scale yourself: DIM <what the dimension marked D1 says>, WALL 200, WIDTH 12000 or LINE'])
    elif auto and d1 is not None:
        raise NotPlaced(['Dimension lines were found on the picture but their text could not be read'
                         '{0}'.format(' (text only {0:.0f} px high)'.format(d1['th']) if d1.get('th') else ''),
                         'Type what the dimension marked D1 (thick green line on the marked picture) says as the scale: '
                         'DIM 3500 (or DIM 11\'6") - or use a sharper picture / the PDF'])
    try:
        if dim_s or not auto:
            res, thr, rows = plan_walls_best(cands, mode, value, line_px, paper, orows, dim_s)
            if not dim_s:
                how.extend(res['msgs'])
        else:                                             # no dimension on the picture: standard wall thickness
            source = 'wall'
            tries = []
            for t in (200.0, 150.0):
                r3 = plan_walls_best(cands, 'WALL', t, None, None, orows, None)
                bad, facts = plan_check(r3[0])
                tries.append((not bad, _door_score(r3[0]), t, r3, facts, bad))
            tries.sort(key=lambda q: (q[0], -q[1], q[2]), reverse=True)
            ok, score, t, (res, thr, rows), facts, bad = tries[0]
            o = tries[1]
            how.append('SCALE 1 px = {0:.1f} mm - no dimension on the picture, so the thickest walls ({1:.1f} px) are taken as '
                       'standard {2:.0f} mm walls'.format(res['s'], t / res['s'], t))
            how.append('({0:.0f} mm fits better than {1:.0f} mm: {2})'.format(
                t, o[2], 'with {0:.0f} mm {1}'.format(o[2], o[5]) if o[5] else
                'the door openings then come within {0:.0f} mm of a normal 850 mm door, against {1:.0f} mm'.format(score, o[1])
                if score != o[1] else 'no door openings to judge by, the thicker standard wall is used'))
    except NotPlaced:
        raise
    except Exception as ex:
        raise NotPlaced(['No walls could be read in this picture ({0}) - it does not look like a floor plan the tool can use'.format(
            (str(ex).splitlines() or ['?'])[0][:160])] + how)
    res['msgs'] = [m for m in res['msgs'] if m.startswith('Walls read from')]
    bad, facts = plan_check(res)
    if bad and source != 'input' and source != 'typed':
        raise NotPlaced(['With this scale {0} - that cannot be right, so nothing is placed'.format(bad)] + how +
                        ['Give the scale yourself: DIM <what the dimension marked D1 says>, WALL 200, WIDTH 12000 or LINE'])
    how.append(('CHECK with your scale {0} - placed because you gave the scale; '.format(bad) if bad else 'Checks passed: ') + facts)
    how.extend(res['msgs'])
    res['how'] = how
    res['source'] = source
    res['dim_s'] = dim_s
    return res, thr, rows


def picture_check(rows):
    """a photo, a rendering or a dark / empty picture is not a line drawing -> the reason, or ''"""
    n = float(len(rows) * len(rows[0])) if rows else 0.0
    if not n:
        return 'The picture is empty'
    share = sum(r.count('1') for r in rows) / n
    if share > 0.30:
        return ('{0:.0f} % of the picture is dark - it looks like a photo, a rendering or a drawing on a dark background, '
                'not a floor plan drawn with lines on light paper'.format(100 * share))
    if share < 0.002:
        return 'Almost nothing is drawn on the picture (no dark lines found)'
    return ''


def grid_fit(gr, res):
    """grid lines -> ends in mm (x right, y down from the picture's top left): each line gets 'p0', 'p1'.
    A grid standing on a dimension point sits exactly on it"""
    mx, my = res['mx'], res['my']

    def snap(c, anchors, fn):
        best = None
        for p, q in anchors:
            if abs(p - c) <= 2.0 and (best is None or abs(p - c) < best[0]):
                best = (abs(p - c), q)
        return best[1] if best else fn(c)
    n = 0
    for g in gr['v'] + gr['h']:
        a, b = g['a'], g['b']
        for c_, r in g['bub']:                            # the Revit grid runs to the far side of the drawn bubbles
            a, b = min(a, c_ - r), max(b, c_ + r)
        if g['o'] == 'V':
            x = snap(g['c'], res.get('ax') or [], mx)
            g['p0'], g['p1'] = (x, my(a)), (x, my(b))
        else:
            y = snap(g['c'], res.get('ay') or [], my)
            g['p0'], g['p1'] = (mx(a), y), (mx(b), y)
        n += 1
    for key, k in (('v', 0), ('h', 1)):                   # grids closer than 0.6 m are no grids: leave that direction out
        ls = gr[key]
        if any(abs(b['p0'][k] - a['p0'][k]) < 600.0 for a, b in zip(ls, ls[1:])):
            n -= len(ls)
            gr[key] = []
    return n


GRID_FILE = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'PLAN2BIM_grids.txt')


def _grid_store(key, uids=None):
    """the grids this tool made, per project + picture (so a second run replaces them and makes no doubles)"""
    lines = []
    try:
        with open(GRID_FILE) as f:
            lines = [l.rstrip('\n') for l in f if l.strip()]
    except Exception:
        pass
    old, rest = [], []
    for l in lines:
        if l.startswith(key + '|'):
            old = [u for u in l[len(key) + 1:].split(';') if u]
        else:
            rest.append(l)
    if uids is not None:
        try:
            with open(GRID_FILE, 'w') as f:
                f.write('\n'.join(rest + [key + '|' + ';'.join(uids)]) + '\n')
        except Exception as ex:
            log('grid list: ' + str(ex))
    return old


def grid_name(g):
    try:
        p = g.get_Parameter(BuiltInParameter.DATUM_TEXT)
        return str(p.AsString() or '') if p is not None else ''
    except Exception:
        return ''


def make_grids(doc, gr, MM, tag):
    """Revit grids from the picture's grid lines -> (names made, names kept because the project has them, failures).
    Grids made by an earlier run for the same picture are replaced; a grid of the same name made by somebody else stays"""
    key = str(doc.Title) + '|' + tag
    made, kept, fail = [], [], []
    for uid in _grid_store(key):
        try:
            e = doc.GetElement(uid)
            if e is not None:
                doc.Delete(e.Id)
        except Exception:
            pass
    names = set(grid_name(g) for g in FilteredElementCollector(doc).OfClass(Grid))
    uids = []
    for g in gr['v'] + gr['h']:
        if g['name'] in names:
            kept.append(g['name'])
            continue
        try:
            e = Grid.Create(doc, Line.CreateBound(MM(g['p0']), MM(g['p1'])))
            try:
                e.get_Parameter(BuiltInParameter.DATUM_TEXT).Set(g['name'])
            except Exception:
                e.Name = g['name']
            uids.append(str(e.UniqueId))
            made.append(g['name'])
            names.add(g['name'])
        except Exception as ex:
            fail.append('grid {0}: {1}'.format(g['name'], (str(ex).splitlines() or ['?'])[0][:90]))
    _grid_store(key, uids)
    return made, kept, fail


# ------------------------------------------------------------------ door swings, columns, room names, stair lines (pure Python)
def _leaf_run(orows, x0, y0, dx, dy, n):
    """longest unbroken run of ink along a ray (1 px breaks and 1 px sideways slack allowed) -> px"""
    H, W = len(orows), len(orows[0])
    best = run = miss = 0
    for i in range(int(n)):
        x, y = int(round(x0 + dx * i)), int(round(y0 + dy * i))
        hit = False
        for ax, ay in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            xx, yy = x + ax, y + ay
            if 0 <= xx < W and 0 <= yy < H and orows[yy][xx] == '1':
                hit = True
                break
        if hit:
            run += 1 + miss if run else 1
            miss = 0
            best = max(best, run)
        else:
            miss += 1
            if miss > 1:
                run = miss = 0
    return best


def read_swings(walls, orows):
    """every door: where its leaf is drawn in the picture -> op['hinge'] (px point: the jamb the leaf hangs on),
    op['side'] (px point on the side it opens to), op['swing'] = 'read' / 'guess' (only more ink on one side) / ''
    -> (read, guessed, doors)"""
    if not orows:
        return 0, 0, 0
    H, W = len(orows), len(orows[0])
    n_read = n_guess = n_all = 0
    for w in walls:
        d = w['d']
        n = (-d[1], d[0])
        for o in w['ops']:
            if o['kind'] != 'door':
                continue
            n_all += 1
            g = o['w']
            c = o['c']
            ends = [(c[0] - d[0] * g / 2.0, c[1] - d[1] * g / 2.0), (c[0] + d[0] * g / 2.0, c[1] + d[1] * g / 2.0)]
            best = None
            for ei, e in enumerate(ends):
                inward = (d[0], d[1]) if ei == 0 else (-d[0], -d[1])        # from this jamb towards the other one
                for side in (1.0, -1.0):
                    for ang in (90.0, 75.0, 60.0, 45.0, 30.0):
                        ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
                        dx = inward[0] * ca + n[0] * side * sa
                        dy = inward[1] * ca + n[1] * side * sa
                        for du in (-2.0, -1.0, 0.0, 1.0, 2.0):
                            st = w['t'] / 2.0 + 1.0
                            x0 = e[0] - inward[0] * du + n[0] * side * st
                            y0 = e[1] - inward[1] * du + n[1] * side * st
                            r = _leaf_run(orows, x0, y0, dx, dy, 1.25 * g)
                            if best is None or r > best[0]:
                                best = (r, ei, side)
            o['swing'] = ''
            if best is not None and best[0] >= 0.6 * g:
                o['swing'] = 'read'
                ei, side = best[1], best[2]
                n_read += 1
            else:                                         # no clear leaf line: the side with the arc has more ink
                ink = {}
                for side in (1.0, -1.0):
                    for ei in (0, 1):
                        k = 0
                        for iu in range(int(g / 2.0)):
                            u = (iu if ei == 0 else g - 1 - iu)
                            for iv in range(int(g)):
                                x = int(ends[0][0] + d[0] * u + n[0] * side * (w['t'] / 2.0 + 1.0 + iv))
                                y = int(ends[0][1] + d[1] * u + n[1] * side * (w['t'] / 2.0 + 1.0 + iv))
                                if 0 <= x < W and 0 <= y < H and orows[y][x] == '1':
                                    k += 1
                        ink[(side, ei)] = k
                tot = {1.0: ink[(1.0, 0)] + ink[(1.0, 1)], -1.0: ink[(-1.0, 0)] + ink[(-1.0, 1)]}
                side = 1.0 if tot[1.0] >= tot[-1.0] else -1.0
                if tot[side] < 0.5 * g or tot[side] < 2.0 * tot[-side] + 2:
                    continue                              # nothing to go by: Revit's own placing stays
                ei = 0 if ink[(side, 0)] >= ink[(side, 1)] else 1
                o['swing'] = 'guess'
                n_guess += 1
            o['hinge'] = ends[ei]
            o['side'] = (c[0] + n[0] * side * g, c[1] + n[1] * side * g)
    return n_read, n_guess, n_all


def swing_flips(act_hinge, act_side, want_hinge, want_side):
    """signs (+1 / -1) of where the placed door's hinge is along the wall and which side it opens to, and where the
    picture has them -> (flip hand, flip facing)"""
    return (act_hinge * want_hinge < 0), (act_side * want_side < 0)


def _erode(v, W, r):
    full = (1 << W) - 1
    for _ in range(r):
        h = [x & (x << 1) & (x >> 1) & full for x in v]
        v = [h[y] & (h[y - 1] if y else 0) & (h[y + 1] if y + 1 < len(h) else 0) for y in range(len(h))]
    return v


def _col_mm(v):
    """column sizes come in 50 mm steps (and 230, the brick size)"""
    if abs(v - 230.0) <= 12.0:
        return 230.0
    return max(150.0, round(v / 50.0) * 50.0)


def find_columns(rows, wall_px, mm_px, walls=None, gr=None):
    """solid dark blocks thicker than the walls (square, rectangular or round) -> columns
    [{'cx', 'cy' (px), 'w', 'd' (mm across / up-down), 'round'}].  rows = dark ink of the picture.
    A solid block counts as a column when the same size is drawn at least twice, or it stands in a wall line or on a
    grid crossing - one odd dark block on its own is furniture"""
    if not rows:
        return []
    H, W = len(rows), len(rows[0])
    r = max(2, int(wall_px / 2.0) + 1)                    # only what is thicker than a wall survives
    core = _to_rows(_erode(_bits(rows), W, r), W)
    out = []
    for c in components(core):
        x0, x1, y0, y1 = c['x0'], c['x1'], c['y0'], c['y1']   # the core; now its real edges
        ym, xm = (y0 + y1) // 2, (x0 + x1) // 2
        cap = 2 * r + 2

        def walk(x, y, dx, dy, lo, hi, across):
            """steps of ink from the core edge outwards: along the middle line (true size of a free or round column);
            if that runs on without end the column stands in a wall - then while most of the core's width is ink"""
            n = 0
            while n < cap and 0 <= x + dx * (n + 1) < W and 0 <= y + dy * (n + 1) < H and rows[y + dy * (n + 1)][x + dx * (n + 1)] == '1':
                n += 1
            if n < cap:
                return n
            n = 0
            while n < r + 1:
                xx, yy = x + dx * (n + 1), y + dy * (n + 1)
                if not (0 <= xx < W and 0 <= yy < H):
                    break
                k = sum(rows[v][xx] == '1' for v in range(lo, hi + 1)) if across == 'y' else rows[yy].count('1', lo, hi + 1)
                if k * 2 <= hi - lo + 1:
                    break
                n += 1
            return n
        gx0 = walk(x0, ym, -1, 0, y0, y1, 'y')
        gx1 = walk(x1, ym, 1, 0, y0, y1, 'y')
        gy0 = walk(xm, y0, 0, -1, x0, x1, 'x')
        gy1 = walk(xm, y1, 0, 1, x0, x1, 'x')
        x0, x1, y0, y1 = x0 - gx0, x1 + gx1, y0 - gy0, y1 + gy1
        wpx, hpx = x1 - x0 + 1, y1 - y0 + 1
        wmm, dmm = (wpx - 0.5) * mm_px, (hpx - 0.5) * mm_px   # a drawn edge covers its pixel: half a pixel too wide
        if not (150.0 <= wmm <= 1250.0 and 150.0 <= dmm <= 1250.0) or max(wmm, dmm) > 2.5 * min(wmm, dmm):
            continue
        ink = sum(rows[y][max(0, x0):x1 + 1].count('1') for y in range(max(0, y0), min(H, y1 + 1)))
        fill = ink / float(wpx * hpx)
        if fill < 0.66:
            continue
        # a column stands on its own or in a wall: around it there must be paper or thin walls, not more solid black
        ring = tot = 0
        for y in range(max(0, y0 - r - 1), min(H, y1 + r + 2)):
            for x in (x0 - r - 1, x1 + r + 1):
                if 0 <= x < W:
                    tot += 1
                    ring += rows[y][x] == '1'
        for x in range(max(0, x0 - r - 1), min(W, x1 + r + 2)):
            for y in (y0 - r - 1, y1 + r + 1):
                if 0 <= y < H:
                    tot += 1
                    ring += rows[y][x] == '1'
        if tot and ring > 0.6 * tot:
            continue
        rnd = fill < 0.86 and abs(wpx - hpx) <= max(2, 0.15 * wpx) and wpx >= 8
        out.append({'cx': (x0 + x1 + 1) / 2.0, 'cy': (y0 + y1 + 1) / 2.0, 'px': (x0, y0, x1, y1),
                    'w': _col_mm(wmm), 'd': _col_mm(dmm), 'round': bool(rnd)})
    # sizes drawn the same within a pixel are the same column size
    sizes = {}
    for c in out:
        k = [k for k in sizes if abs(k[0] - c['w']) <= 1.2 * mm_px and abs(k[1] - c['d']) <= 1.2 * mm_px and k[2] == c['round']]
        sizes.setdefault(k[0] if k else (c['w'], c['d'], c['round']), []).append(c)
    for k, cs in sizes.items():
        w_ = _col_mm(sum(c['w'] for c in cs) / len(cs))
        d_ = _col_mm(sum(c['d'] for c in cs) / len(cs))
        for c in cs:
            c['w'], c['d'] = w_, (w_ if c['round'] else d_)
    cnt = {}
    for c in out:
        cnt[(c['w'], c['d'], c['round'])] = cnt.get((c['w'], c['d'], c['round']), 0) + 1

    def placed(c):
        for w in walls or []:                             # its middle lies in a wall line
            if _seg_dist(w['p'], w['q'], (c['cx'], c['cy'])) <= w['t'] / 2.0 + 1.0:
                return True
        if gr and any(abs(g['c'] - c['cx']) <= 3.0 for g in gr['v']) and any(abs(g['c'] - c['cy']) <= 3.0 for g in gr['h']):
            return True
        return False
    return [c for c in out if cnt[(c['w'], c['d'], c['round'])] >= 2 or placed(c)]


def column_report(cols):
    if not cols:
        return []
    cnt = {}
    for c in cols:
        k = ('{0:.0f} round'.format(c['w']) if c['round'] else '{0:.0f} x {1:.0f}'.format(c['w'], c['d']))
        cnt[k] = cnt.get(k, 0) + 1
    return ['Columns in the picture: {0} ({1}) - concrete columns'.format(
        len(cols), ', '.join('{0} of {1}'.format(n, k) for k, n in sorted(cnt.items(), key=lambda q: -q[1])[:8]))]


_NOT_NAME = set(['X', 'FT', 'SQ', 'SQFT', 'SQM', 'M2', 'MM', 'CM', 'M', 'UP', 'DN', 'DOWN', 'NORTH', 'N'])


def room_labels(words):
    """OCR words (x, y, w, h, text) -> room names as written: words on one line joined, a line right below joined too
    -> [(centre x, centre y, text)] in picture px.  Sizes, areas and dimensions are left out"""
    toks = []
    for x, y, w, h, t in words:
        t = (t or '').strip().strip('.,;:()[]')
        if not t or h < 9:                                # smaller text is not read reliably (same rule as the dimensions)
            continue
        up = t.upper()
        letters = sum(1 for ch in t if ch.isalpha())
        digits = sum(1 for ch in t if ch.isdigit())
        if up in _NOT_NAME or re.search(r'[\'"=]', t):
            continue
        if letters >= 2 and digits <= 1 and letters >= 0.6 * len(t):
            toks.append([x, y, w, h, t, 'name'])
        elif digits and letters == 0 and len(t) <= 2:
            toks.append([x, y, w, h, t, 'no'])            # BEDROOM 2
    toks.sort(key=lambda k: (k[1], k[0]))
    lines = []
    for k in sorted(toks, key=lambda k: k[0]):
        hit = None
        for ln in lines:
            last = ln[-1]
            if abs((last[1] + last[3] / 2.0) - (k[1] + k[3] / 2.0)) <= 0.5 * max(last[3], k[3]) and \
                    0 <= k[0] - (last[0] + last[2]) <= 1.3 * max(last[3], k[3]):
                hit = ln
                break
        if hit is not None:
            hit.append(k)
        elif k[5] == 'name':
            lines.append([k])
    boxes = []
    for ln in lines:
        x0, y0 = min(k[0] for k in ln), min(k[1] for k in ln)
        x1, y1 = max(k[0] + k[2] for k in ln), max(k[1] + k[3] for k in ln)
        boxes.append([x0, y0, x1, y1, ' '.join(k[4] for k in ln)])
    boxes.sort(key=lambda b: b[1])
    out = []
    used = set()
    for i, b in enumerate(boxes):
        if i in used:
            continue
        cur = list(b)
        for j in range(i + 1, len(boxes)):
            o = boxes[j]
            hh = cur[3] - cur[1]
            if j not in used and 0 <= o[1] - cur[3] <= 0.9 * (o[3] - o[1]) and min(cur[2], o[2]) - max(cur[0], o[0]) > 0 \
                    and 0.6 <= (o[3] - o[1]) / float(max(1, min(hh, b[3] - b[1]))) <= 1.7:
                cur = [min(cur[0], o[0]), cur[1], max(cur[2], o[2]), o[3], cur[4] + ' ' + o[4]]
                used.add(j)
        out.append(((cur[0] + cur[2]) / 2.0, (cur[1] + cur[3]) / 2.0, cur[4]))
    return out


def stair_segments(rows, box, mm_px, pad_mm=250.0):
    """straight thin lines inside a stair's box -> [((x0, y0), (x1, y1))] in px, for the stair engine (B18)"""
    H, W = len(rows), len(rows[0])
    pad = int(pad_mm / mm_px)
    x0, y0 = max(0, int(box[0]) - pad), max(0, int(box[1]) - pad)
    x1, y1 = min(W, int(box[2]) + pad + 1), min(H, int(box[3]) + pad + 1)
    sub = [r[x0:x1] for r in rows[y0:y1]]
    lmin = max(8, int(500.0 / mm_px))
    segs = []
    for l in _dim_lines(sub, lmin, 2, 4, 4, 0.8, 4):
        c = y0 + (l['y0'] + l['y1'] + 1) / 2.0
        segs.append(((x0 + l['a'], c), (x0 + l['b'] + 1.0, c)))
    for l in _dim_lines(transpose(sub), lmin, 2, 4, 4, 0.8, 4):
        c = x0 + (l['y0'] + l['y1'] + 1) / 2.0
        segs.append(((c, y0 + l['a']), (c, y0 + l['b'] + 1.0)))
    return segs


# ------------------------------------------------------------------ picture / PDF -> ink strings (.NET)
PS_PDF = r'''param([string]$pdf, [string]$png, [int]$page = 1, [int]$width = 2400)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Data.Pdf.PdfDocument, Windows.Data.Pdf, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]
$m = [System.WindowsRuntimeSystemExtensions].GetMethods()
$asTask = ($m | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
$asTaskA = ($m | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction' })[0]
function Await($op, [Type]$t) { $task = $asTask.MakeGenericMethod($t).Invoke($null, @($op)); $task.Wait(-1) | Out-Null; $task.Result }
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($pdf)) ([Windows.Storage.StorageFile])
$doc = Await ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($file)) ([Windows.Data.Pdf.PdfDocument])
$n = $doc.PageCount
if ($page -lt 1 -or $page -gt $n) { $page = 1 }
$p = $doc.GetPage($page - 1)
$opt = New-Object Windows.Data.Pdf.PdfPageRenderOptions
$opt.DestinationWidth = [uint32]$width
$opt.DestinationHeight = [uint32]([Math]::Round($width * $p.Size.Height / $p.Size.Width))
$opt.BackgroundColor = [Windows.UI.Color]::FromArgb(255,255,255,255)
$ms = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
$t = $asTaskA.Invoke($null, @($p.RenderToStreamAsync($ms, $opt))); $t.Wait(-1) | Out-Null
$s = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($ms.GetInputStreamAt(0))
$fs = [IO.File]::Create($png); $s.CopyTo($fs); $fs.Close()
"OK|$n|$page|$($p.Size.Width)|$($p.Size.Height)"
'''


def _q(a):
    return '"' + a.replace('"', '') + '"' if (' ' in a or not a) else a


def _ps(args):
    """run powershell hidden -> (stdout, stderr)"""
    if REVIT:
        psi = System.Diagnostics.ProcessStartInfo('powershell.exe', ' '.join(_q(a) for a in args))
        psi.UseShellExecute = False
        psi.CreateNoWindow = True
        psi.RedirectStandardOutput = True
        psi.RedirectStandardError = True
        pr = System.Diagnostics.Process.Start(psi)
        o = pr.StandardOutput.ReadToEnd()
        e = pr.StandardError.ReadToEnd()
        pr.WaitForExit(120000)
        return str(o), str(e)
    p = subprocess.Popen(['powershell.exe'] + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    o, e = p.communicate()
    return o.decode('utf-8', 'ignore'), e.decode('utf-8', 'ignore')


PS_IMG = r'''param([string]$src, [string]$png)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName PresentationCore
$fs = [IO.File]::OpenRead($src)
$dec = [System.Windows.Media.Imaging.BitmapDecoder]::Create($fs, [System.Windows.Media.Imaging.BitmapCreateOptions]::PreservePixelFormat, [System.Windows.Media.Imaging.BitmapCacheOption]::OnLoad)
$enc = New-Object System.Windows.Media.Imaging.PngBitmapEncoder
$enc.Frames.Add([System.Windows.Media.Imaging.BitmapFrame]::Create($dec.Frames[0]))
$fs.Close()
$out = [IO.File]::Create($png); $enc.Save($out); $out.Close()
"OK|$($dec.Frames[0].PixelWidth)|$($dec.Frames[0].PixelHeight)"
'''
PS_OCR = r'''param([string]$path, [double]$zoom = 3)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$src = New-Object System.Drawing.Bitmap $path
$z = [Math]::Max(1.0, [Math]::Min($zoom, 4000.0 / [Math]::Max($src.Width, $src.Height)))
$big = New-Object System.Drawing.Bitmap ([int]($src.Width * $z)), ([int]($src.Height * $z))
$g = [System.Drawing.Graphics]::FromImage($big); $g.Clear([System.Drawing.Color]::White)
$g.InterpolationMode = 'HighQualityBicubic'; $g.DrawImage($src, 0, 0, $big.Width, $big.Height); $g.Dispose(); $src.Dispose()
$tmp = [IO.Path]::Combine($env:TEMP, 'PLAN2BIM_ocr.png'); $big.Save($tmp, [System.Drawing.Imaging.ImageFormat]::Png); $big.Dispose()
$path = $tmp
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, [Type]$t) { $task = $asTask.MakeGenericMethod($t).Invoke($null, @($op)); $task.Wait() | Out-Null; $task.Result }
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$dec = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bmp = Await ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($eng -eq $null) { 'NOENGINE'; exit }
$res = Await ($eng.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
foreach ($l in $res.Lines) { foreach ($w in $l.Words) { $r = $w.BoundingRect
  "W|{0}|{1}|{2}|{3}|{4}" -f [int]($r.X / $z), [int]($r.Y / $z), [int][Math]::Ceiling($r.Width / $z), [int][Math]::Ceiling($r.Height / $z), $w.Text } }
'''


def _tmpdir():
    tmp = os.path.join(os.environ.get('TEMP', os.path.expanduser('~')), 'PLAN2BIM')
    if not os.path.isdir(tmp):
        os.makedirs(tmp)
    return tmp


def ocr_words(path):
    """Windows' own text reader -> word boxes [(x, y, w, h, text)] in picture px ([] if it is not available)"""
    try:
        ps = os.path.join(_tmpdir(), 'ocr.ps1')
        with open(ps, 'w') as f:
            f.write(PS_OCR)
        o, e = _ps(['-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ps, path, '3'])
        res = []
        for l in o.splitlines():
            p = l.strip().split('|', 5)
            if len(p) == 6 and p[0] == 'W':
                res.append((int(p[1]), int(p[2]), int(p[3]), int(p[4]), p[5]))
        return res
    except Exception as ex:
        log('ocr: ' + str(ex))
        return []


def text_zone(words):
    """room labels: the line of each word read, widened, plus a line above and below (sizes OCR could not read)"""
    z = []
    for x, y, w, h, t in words:
        z.append((x - 2 * h, y - int(1.4 * h), w + 4 * h, int(3.8 * h), t))
    return z


def mask_words(rows, words, f=1.0, pad=1):
    """blank the text so letters are not read as walls / furniture"""
    if not rows:
        return rows
    W, H = len(rows[0]), len(rows)
    rows = list(rows)
    for x, y, w, h, t in words:
        x0, y0 = max(0, int(x * f) - pad), max(0, int(y * f) - pad)
        x1, y1 = min(W - 1, int((x + w) * f) + pad), min(H - 1, int((y + h) * f) + pad)
        for yy in range(y0, y1 + 1):
            r = rows[yy]
            rows[yy] = r[:x0] + '0' * (x1 - x0 + 1) + r[x1 + 1:]
    return rows


def raster(path, page=1, width=2400):
    """PDF -> PNG of one page (Windows' own PDF reader); WebP / other formats -> PNG.
    -> (picture path, paper mm per px or None, report)"""
    ext = os.path.splitext(path)[1].lower()
    if ext in ('.jpg', '.jpeg', '.png', '.bmp', '.gif', '.tif', '.tiff'):
        return path, None, ''
    if ext != '.pdf':
        ps = os.path.join(_tmpdir(), 'img2png.ps1')
        with open(ps, 'w') as f:
            f.write(PS_IMG)
        png = os.path.join(_tmpdir(), re.sub(r'[^\w\-]+', '_', os.path.splitext(os.path.basename(path))[0])[:60] + '.png')
        o, e = _ps(['-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ps, path, png])
        if 'OK|' not in o or not os.path.isfile(png):
            raise Exception('could not read this picture type ({0}): {1}'.format(ext, (e.strip().splitlines() or ['?'])[-1][:200]))
        return png, None, 'Picture {0} converted to PNG'.format(ext)
    tmp = os.path.join(os.environ.get('TEMP', os.path.expanduser('~')), 'PLAN2BIM')
    if not os.path.isdir(tmp):
        os.makedirs(tmp)
    ps = os.path.join(tmp, 'pdf2png.ps1')
    with open(ps, 'w') as f:
        f.write(PS_PDF)
    base = re.sub(r'[^\w\-]+', '_', os.path.splitext(os.path.basename(path))[0])[:60]
    png = os.path.join(tmp, '{0}_p{1}.png'.format(base, int(page)))
    o, e = _ps(['-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ps, path, png, str(int(page)), str(int(width))])
    line = [l for l in o.splitlines() if l.startswith('OK|')]
    if not line or not os.path.isfile(png):
        raise Exception('could not open the PDF: ' + (e.strip().splitlines() or ['?'])[-1][:200])
    _, n, pg, wd, ht = line[0].split('|')
    paper_w_mm = float(wd.replace(',', '.')) * 25.4 / 96.0
    return png, paper_w_mm / float(width), 'PDF page {0} of {1} ({2:.0f} x {3:.0f} mm paper)'.format(
        pg, n, paper_w_mm, float(ht.replace(',', '.')) * 25.4 / 96.0)


def _table(fn):
    return dict((i, '1' if fn(i) else '0') for i in range(256))


def load_ink(path, max_px=2600, thr=150, sat=70):
    """-> ink rows ('1' dark grey/black, '0' paper or colour), W, H, object rows (dark / mid grey / coloured),
    picture-to-working scale factor.  Native speed: ColorMatrix + translate"""
    from System.Runtime.InteropServices import Marshal
    src = SD.Bitmap(path)
    try:
        W0, H0 = src.Width, src.Height
        f = min(1.0, float(max_px) / max(W0, H0))
        W, H = max(1, int(round(W0 * f))), max(1, int(round(H0 * f)))
        bmp = SD.Bitmap(W, H, SDI.PixelFormat.Format24bppRgb)
        g = SD.Graphics.FromImage(bmp)
        try:
            g.Clear(SD.Color.White)
            g.InterpolationMode = SD2.InterpolationMode.HighQualityBicubic if f < 1.0 else SD2.InterpolationMode.NearestNeighbor
            g.PixelOffsetMode = SD2.PixelOffsetMode.Half
            cm = SDI.ColorMatrix()                        # memory B,G,R  =  grey, (R-G)/2+.5, (G-B)/2+.5
            cm.Matrix00, cm.Matrix10, cm.Matrix20 = 0.0, 0.5, -0.5
            cm.Matrix40 = 0.5
            cm.Matrix01, cm.Matrix11, cm.Matrix21 = 0.5, -0.5, 0.0
            cm.Matrix41 = 0.5
            cm.Matrix02, cm.Matrix12, cm.Matrix22 = 0.299, 0.587, 0.114
            cm.Matrix33 = 1.0
            ia = SDI.ImageAttributes()
            ia.SetColorMatrix(cm)
            g.DrawImage(src, SD.Rectangle(0, 0, W, H), 0, 0, W0, H0, SD.GraphicsUnit.Pixel, ia)
        finally:
            g.Dispose()
    finally:
        src.Dispose()
    data = bmp.LockBits(SD.Rectangle(0, 0, W, H), SDI.ImageLockMode.ReadOnly, SDI.PixelFormat.Format24bppRgb)
    try:
        stride = abs(data.Stride)
        arr = System.Array.CreateInstance(System.Byte, stride * H)
        Marshal.Copy(data.Scan0, arr, 0, stride * H)
    finally:
        bmp.UnlockBits(data)
        bmp.Dispose()
    s = System.Text.Encoding.GetEncoding(28591).GetString(arr)
    s = str(s)
    dark = _table(lambda v: v < thr)
    darker = [(t, _table(lambda v, t=t: v < t), []) for t in INK_THR if t < thr]
    grey = _table(lambda v: abs(v - 128) < sat / 2.0)
    mid = _table(lambda v: v < 172)
    light = _table(lambda v: v < 235)
    neutral = _table(lambda v: abs(v - 128) < 30)
    anym = _table(lambda v: v < 215)
    full = (1 << W) - 1
    rows, orows = [], []
    del LAST_MARK[:]
    for y in range(H):
        r = s[y * stride: y * stride + 3 * W]
        b0, b1, b2 = r[0::3], r[1::3], r[2::3]
        a = int(b0.translate(dark), 2) & int(b1.translate(grey), 2) & int(b2.translate(grey), 2)
        rows.append(bin(a)[2:].rstrip('L').zfill(W) if a else '0' * W)
        gg = int(b1.translate(grey), 2) & int(b2.translate(grey), 2)
        for t_, tab, lst in darker:
            a = int(b0.translate(tab), 2) & gg
            lst.append(bin(a)[2:].rstrip('L').zfill(W) if a else '0' * W)
        col = full & ~(int(b1.translate(neutral), 2) & int(b2.translate(neutral), 2))
        o = int(b0.translate(mid), 2) | (col & int(b0.translate(light), 2))
        orows.append(bin(o)[2:].rstrip('L').zfill(W) if o else '0' * W)
        LAST_MARK.append(str(b0.translate(anym)))         # every drawn mark, light lines too: dimension lines
    LAST_INK.clear()
    for t_, tab, lst in darker:
        LAST_INK[t_] = lst
    return rows, W, H, orows, f


def _draw_dims(g, dm, H):
    """dimensions on the marked plan: green = used, orange = does not fit the picture, thick + 'D1' = the one asked about"""
    if not dm:
        return
    sc = dm.get('sc')
    if sc and not sc.get('sure'):
        sc = None                                         # nothing read for sure: only D1 is shown
    used = set(id(d) for d in (sc['used'] if sc else []))
    off = set(id(d) for d in (sc['off'] if sc else []))
    f = SD.Font('Arial', max(8.0, H / 90.0), SD.FontStyle.Bold)
    for d in dm['dims']:
        first = d is dm.get('d1')
        if id(d) in used or first:
            col = SD.Color.FromArgb(255, 0, 150, 0)
        elif id(d) in off:
            col = SD.Color.FromArgb(255, 235, 120, 0)
        else:
            continue
        pen = SD.Pen(col, 5.0 if first else 2.0)
        a, b, c = float(d['a']), float(d['b']), float(d['c'])
        if d['o'] == 'H':
            g.DrawLine(pen, a, c, b, c)
            tx, ty = (a + b) / 2.0, c + 3.0
        else:
            g.DrawLine(pen, c, a, c, b)
            tx, ty = c + 4.0, (a + b) / 2.0
        if d.get('typed'):
            label = '{0:g}'.format(d['mm'])
        elif d.get('mended') and id(d) in used:
            label = dim_text(d['mm'], 'feet' if '"' in str(d.get('txt')) else 'mm')
        elif id(d) in used or id(d) in off:
            label = str(d.get('txt', ''))
        else:
            label = '?'
        g.DrawString(('D1 ' if first else '') + label, f, SD.SolidBrush(col), float(tx), float(ty))


def _draw_grids(g, gr, H):
    """grid lines found on the picture, with the names they get"""
    if not gr:
        return
    col = SD.Color.FromArgb(255, 150, 0, 200)
    pen = SD.Pen(col, 1.5)
    f = SD.Font('Arial', max(8.0, H / 90.0), SD.FontStyle.Bold)
    for ln in gr['v'] + gr['h']:
        a, b, c = float(ln['a']), float(ln['b']), float(ln['c'])
        if ln['o'] == 'V':
            g.DrawLine(pen, c, a, c, b)
            g.DrawString(str(ln.get('name', '')), f, SD.SolidBrush(col), c + 3.0, a + 16.0)
        else:
            g.DrawLine(pen, a, c, b, c)
            g.DrawString(str(ln.get('name', '')), f, SD.SolidBrush(col), a + 16.0, c + 2.0)


def dims_preview(path, dm, out_path, W, H):
    """the plan with the dimensions found (shown before the walls are read)"""
    src = SD.Bitmap(path)
    bmp = SD.Bitmap(W, H, SDI.PixelFormat.Format24bppRgb)
    g = SD.Graphics.FromImage(bmp)
    try:
        g.Clear(SD.Color.White)
        g.DrawImage(src, SD.Rectangle(0, 0, W, H))
        g.FillRectangle(SD.SolidBrush(SD.Color.FromArgb(110, 255, 255, 255)), 0, 0, W, H)
        _draw_dims(g, dm, H)
    finally:
        g.Dispose()
        src.Dispose()
    bmp.Save(out_path, SDI.ImageFormat.Png)
    bmp.Dispose()
    return out_path


def preview(path, res, out_path, W, H):
    """the walls found, drawn over the plan (red walls, black doors, blue windows)"""
    src = SD.Bitmap(path)
    bmp = SD.Bitmap(W, H, SDI.PixelFormat.Format24bppRgb)
    g = SD.Graphics.FromImage(bmp)
    try:
        g.Clear(SD.Color.White)
        g.DrawImage(src, SD.Rectangle(0, 0, W, H))
        g.FillRectangle(SD.SolidBrush(SD.Color.FromArgb(150, 255, 255, 255)), 0, 0, W, H)
        g.SmoothingMode = SD2.SmoothingMode.AntiAlias
        cols = [SD.Color.FromArgb(200, 220, 0, 0), SD.Color.FromArgb(200, 0, 90, 230), SD.Color.FromArgb(200, 0, 150, 0),
                SD.Color.FromArgb(200, 200, 0, 200), SD.Color.FromArgb(200, 230, 140, 0)]
        kinds = sorted(set(w['mm'] for w in res['walls']), reverse=True)
        for w in res['walls']:
            pen = SD.Pen(cols[kinds.index(w['mm']) % len(cols)], max(2.0, float(w['t'])))
            pen.StartCap = pen.EndCap = SD2.LineCap.Square
            g.DrawLine(pen, float(w['p'][0]), float(w['p'][1]), float(w['q'][0]), float(w['q'][1]))
            for o in w['ops']:
                c = SD.Color.Black if o['kind'] == 'door' else SD.Color.FromArgb(255, 0, 190, 230)
                op = SD.Pen(c, max(2.0, float(w['t']) + 2.0))
                dx, dy = w['d'][0] * o['w'] / 2.0, w['d'][1] * o['w'] / 2.0
                g.DrawLine(op, float(o['c'][0] - dx), float(o['c'][1] - dy), float(o['c'][0] + dx), float(o['c'][1] + dy))
        for o in res.get('objects') or []:
            c = SD.Color.FromArgb(220, 150, 0, 160) if o['kind'] == 'Stair' else SD.Color.FromArgb(220, 0, 140, 60)
            g.DrawRectangle(SD.Pen(c, 2.0), float(o['x0']), float(o['y0']), float(o['x1'] - o['x0'] + 1), float(o['y1'] - o['y0'] + 1))
            g.DrawString(o['kind'], SD.Font('Arial', 7.0), SD.SolidBrush(c), float(o['x0']) + 1.0, float(o['y0']) + 1.0)
        _draw_grids(g, res.get('gr'), H)
        for c_ in res.get('columns') or []:               # columns: filled orange; door leaves: thin black line from the hinge
            x0_, y0_, x1_, y1_ = c_['px']
            g.FillRectangle(SD.SolidBrush(SD.Color.FromArgb(230, 255, 140, 0)), float(x0_), float(y0_), float(x1_ - x0_ + 1), float(y1_ - y0_ + 1))
        for w_ in res['walls']:
            for o_ in w_['ops']:
                if o_.get('swing'):
                    hx, hy = o_['hinge']
                    sx, sy = o_['side']
                    cx_, cy_ = o_['c']
                    g.DrawLine(SD.Pen(SD.Color.Black, 2.0), float(hx), float(hy), float(hx + sx - cx_), float(hy + sy - cy_))
        _draw_dims(g, res.get('dm'), H)
        f = SD.Font('Arial', max(9.0, H / 70.0), SD.FontStyle.Bold)
        y = 4.0
        for k in kinds:
            g.DrawString('{0:.0f} mm walls'.format(k), f, SD.SolidBrush(cols[kinds.index(k) % len(cols)]), 4.0, y)
            y += f.Height
        g.DrawString('black = door (line = leaf), blue = window, orange = column, green = dimension used, purple = stair / grid', f, SD.Brushes.Black, 4.0, y)
    finally:
        g.Dispose()
        src.Dispose()
    bmp.Save(out_path, SDI.ImageFormat.Png)
    bmp.Dispose()
    return out_path


# ------------------------------------------------------------------ Revit helpers
def ename(e):
    for bip in (BuiltInParameter.SYMBOL_NAME_PARAM, BuiltInParameter.ALL_MODEL_TYPE_NAME):
        try:
            p = e.get_Parameter(bip)
            if p is not None and p.AsString():
                return p.AsString()
        except Exception:
            pass
    try:
        return Element.Name.GetValue(e)
    except Exception:
        return ''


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


def plan_view(doc, uidoc):
    """the open floor plan (active view first)"""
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
    plans = [p for p in FilteredElementCollector(doc).OfClass(ViewPlan) if not p.IsTemplate and p.ViewType == ViewType.FloorPlan]
    return plans[0] if plans else None


def pick_level(doc, view, name=''):
    levels = sorted(FilteredElementCollector(doc).OfClass(Level), key=lambda l: l.Elevation)
    if not levels:
        raise Exception('No levels in this project.')
    if name:
        for l in levels:
            if l.Name.strip().upper() == str(name).strip().upper():
                return l
        for l in levels:
            if str(name).strip().upper() in l.Name.upper():
                return l
    try:
        if view is not None and view.GenLevel is not None:
            return view.GenLevel
    except Exception:
        pass
    return levels[0]


def _same_path(a, b):
    try:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))
    except Exception:
        return False


def find_underlay(doc, view, path):
    if view is None:
        return None
    for inst in FilteredElementCollector(doc, view.Id).OfClass(ImageInstance):
        try:
            if _same_path(doc.GetElement(inst.GetTypeId()).Path, path):
                return inst
        except Exception:
            pass
    return None


def underlay_geom(inst):
    """-> (bottom-left XYZ, width mm)"""
    return inst.GetLocation(BoxPlacement.BottomLeft), inst.Width / MMF


def place_underlay(doc, view, path, width_mm, origin, inst=None):
    if inst is None:
        it = None
        for t in FilteredElementCollector(doc).OfClass(ImageType):
            try:
                if _same_path(t.Path, path):
                    it = t
                    break
            except Exception:
                pass
        if it is None:
            it = ImageType.Create(doc, ImageTypeOptions(path, False, ImageTypeSource.Import))
        inst = ImageInstance.Create(doc, view, it.Id, ImagePlacementOptions(origin, BoxPlacement.BottomLeft))
    try:
        inst.LockProportions = True
    except Exception:
        pass
    inst.Width = width_mm * MMF
    inst.SetLocation(origin, BoxPlacement.BottomLeft)
    try:
        inst.DrawLayer = DrawLayer.Background
    except Exception:
        pass
    return inst


try:
    class _Cap(IFailuresPreprocessor):
        __namespace__ = 'PLAN2BIM_B14'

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


# ------------------------------------------------------------------ types (same names as B12: A_WAL_BRK_230 ...)
def mat_code(m):
    u = m.upper()
    for k, c in (('BRICK', 'BRK'), ('AAC', 'AAC'), ('BLOCK', 'BLK'), ('CONCRETE', 'RC'), ('RCC', 'RC'), ('STONE', 'STN'),
                 ('GYPSUM', 'GYP'), ('GLASS', 'GL')):
        if k in u:
            return c
    return re.sub(r'[^A-Z]', '', u)[:3] or 'GEN'


def material_id(doc, name):
    mats = list(FilteredElementCollector(doc).OfClass(Material))
    for m in mats:
        if m.Name.upper() == name.upper():
            return m.Id
    for m in mats:
        if name.upper() in m.Name.upper():
            return m.Id
    return Material.Create(doc, name)


def wall_type(doc, t_mm, material, cache):
    key = int(round(t_mm))
    if key in cache:
        return cache[key]
    name = 'A_WAL_{0}_{1}'.format(mat_code(material), key)
    wt = next((t for t in FilteredElementCollector(doc).OfClass(WallType) if ename(t) == name), None)
    if wt is None:
        base = [t for t in FilteredElementCollector(doc).OfClass(WallType) if t.Kind == WallKind.Basic and t.GetCompoundStructure() is not None]
        if not base:
            raise Exception('no basic wall type in this project to copy')
        wt = base[0].Duplicate(name)
        cs = wt.GetCompoundStructure()
        lay = List[CompoundStructureLayer]()
        lay.Add(CompoundStructureLayer(key * MMF, MaterialFunctionAssignment.Structure, material_id(doc, material)))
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
    cache[key] = wt
    return wt


def _symbols(doc, bic):
    return list(FilteredElementCollector(doc).OfCategory(bic).OfClass(FamilySymbol))


def _lib_family(doc, words):
    root = os.path.join(os.environ.get('ProgramData', r'C:\ProgramData'), 'Autodesk', 'RVT ' + doc.Application.VersionNumber, 'Libraries')
    for lg in ('English', 'English-Imperial', 'English_I'):
        base = os.path.join(root, lg)
        if not os.path.isdir(base):
            continue
        for w in words:
            for dp, dn, fn in os.walk(base):
                for f_ in fn:
                    if f_.lower().endswith('.rfa') and w.lower() in f_.lower():
                        try:
                            if doc.LoadFamily(os.path.join(dp, f_)):
                                return os.path.splitext(f_)[0]
                        except Exception as ex:
                            log('load {0}: {1}'.format(f_, ex))
    return None


def _set_len(s, names, mm):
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


def _is_double(s):
    n = (s.Family.Name + ' ' + ename(s)).upper()
    return 'DOUBLE' in n or 'DBL' in n or 'PAIR' in n


def _base_symbol(doc, bic, prefer, lib_words, double=None):
    def ok(s):
        return double is None or _is_double(s) == double
    cand = [s for s in _symbols(doc, bic) if ok(s)]
    pref = [s for s in cand if any(p in s.Family.Name.upper() for p in prefer)]
    if pref or cand:
        return (pref or cand)[0]
    fam = _lib_family(doc, lib_words)
    if fam:
        cand = [s for s in _symbols(doc, bic) if s.Family.Name == fam]
        if cand:
            return cand[0]
    if double:
        return _base_symbol(doc, bic, prefer, lib_words, False)
    return None


def opening_type(doc, kind, w_mm, h_mm, cache, double_from=1300.0):
    """door / window type of this size (copy of a family type in the project, or loaded from the Revit library)"""
    dbl = kind == 'door' and w_mm > double_from
    key = (kind, dbl, int(round(w_mm / 10.0) * 10), int(round(h_mm)))
    if key in cache:
        return cache[key]
    if kind == 'door':
        base = _base_symbol(doc, BuiltInCategory.OST_Doors, ['FLUSH'],
                            ['Double-Flush', 'Double-Glass'] if dbl else ['Single-Flush', 'Single-Panel'], dbl)
        name = 'A_DR_{0}_{1:04d}x{2:04d}'.format('DBL' if base is not None and _is_double(base) else 'SGL', key[2], key[3])
        wn, hn = ['DOOR_WIDTH', 'FAMILY_WIDTH_PARAM', 'Width', 'Rough Width'], ['DOOR_HEIGHT', 'FAMILY_HEIGHT_PARAM', 'Height', 'Rough Height']
    else:
        base = _base_symbol(doc, BuiltInCategory.OST_Windows, ['FIXED', 'CASEMENT', 'SLIDING'], ['Window-Fixed', 'Fixed', 'Casement', 'Sliding'])
        name = 'A_WIN_{0:04d}x{1:04d}'.format(key[2], key[3])
        wn, hn = ['WINDOW_WIDTH', 'FAMILY_WIDTH_PARAM', 'Width', 'Rough Width'], ['WINDOW_HEIGHT', 'FAMILY_HEIGHT_PARAM', 'Height', 'Rough Height']
    if base is None:
        raise Exception('no {0} family in the project or the Revit library - load one (Insert > Load Family)'.format(kind))
    s = None
    for sid in base.Family.GetFamilySymbolIds():
        e = doc.GetElement(sid)
        if ename(e) == name:
            s = e
            break
    if s is None:
        s = base.Duplicate(name)
    _set_len(s, wn, key[2])
    _set_len(s, hn, key[3])
    if not s.IsActive:
        s.Activate()
    cache[key] = s
    return s


def tagged(doc, bic, tag):
    res = []
    for e in FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType():
        try:
            c = e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
            if c is not None and (c.AsString() or '') == tag:
                res.append(e.Id)
        except Exception:
            pass
    return res


def view_3d(doc, name):
    for v in FilteredElementCollector(doc).OfClass(View3D):
        if not v.IsTemplate and v.Name == name:
            return v
    vft = next(t for t in FilteredElementCollector(doc).OfClass(ViewFamilyType) if t.ViewFamily == ViewFamily.ThreeDimensional)
    v = View3D.CreateIsometric(doc, vft.Id)
    try:
        v.Name = name
    except Exception:
        pass
    try:
        v.DetailLevel = ViewDetailLevel.Medium
        v.DisplayStyle = DisplayStyle.ShadingWithEdges
    except Exception:
        pass
    return v


def selected_line_mm(doc, uidoc):
    """length (mm) of the line selected in Revit - the dimension / scale bar the user traced on the picture"""
    try:
        for i in uidoc.Selection.GetElementIds():
            e = doc.GetElement(i)
            c = getattr(e, 'GeometryCurve', None)
            if c is not None and c.IsBound:
                return c.Length / MMF
    except Exception:
        pass
    return None


def room_floors(doc, level, tag, min_m2=1.0):
    """a floor slab in every closed room on the level (temporary Revit rooms find the closed spaces) -> (floors, rooms)"""
    try:
        phase = list(doc.Phases)[-1]
        rids = list(doc.Create.NewRooms2(level, phase))
    except Exception as ex:
        log('rooms: ' + str(ex))
        return 0, 0
    doc.Regenerate()
    ft = doc.GetDefaultElementTypeId(ElementTypeGroup.FloorType)
    if ft is None or ft == ElementId.InvalidElementId:
        fts = list(FilteredElementCollector(doc).OfClass(FloorType))
        ft = fts[0].Id if fts else None
    opt = SpatialElementBoundaryOptions()
    opt.SpatialElementBoundaryLocation = SpatialElementBoundaryLocation.Center     # slab runs under the walls
    n = 0
    for rid in rids:
        r = doc.GetElement(rid)
        if r is None or ft is None:
            continue
        try:
            loops = List[CurveLoop]()
            for seg_loop in r.GetBoundarySegments(opt):
                cl = CurveLoop()
                for sg in seg_loop:
                    cl.Append(sg.GetCurve())
                loops.Add(cl)
            if loops.Count == 0:
                continue
            area = 0.0
            for cl in loops:                              # shoelace over the boundary points (sq ft)
                P = [c.GetEndPoint(0) for c in cl]
                a = sum(P[i].X * P[(i + 1) % len(P)].Y - P[(i + 1) % len(P)].X * P[i].Y for i in range(len(P))) / 2.0
                area = max(area, abs(a))
            if area * 0.092903 < min_m2:
                continue
            f = Floor.Create(doc, loops, ft, level.Id)
            f.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(tag)
            n += 1
        except Exception as ex:
            log('floor: ' + str(ex))
    for rid in rids:                                      # the temporary rooms go again
        try:
            if doc.GetElement(rid) is not None:
                doc.Delete(rid)
        except Exception:
            pass
    return n, len(rids)


CAT_3D = {'furniture': 'OST_Furniture', 'plumbing': 'OST_PlumbingFixtures', 'generic': 'OST_GenericModel'}


def _box(x0, y0, x1, y1, z0, h):
    pts = [XYZ(x0, y0, z0), XYZ(x1, y0, z0), XYZ(x1, y1, z0), XYZ(x0, y1, z0)]
    cl = CurveLoop()
    for i in range(4):
        cl.Append(Line.CreateBound(pts[i], pts[(i + 1) % 4]))
    loops = List[CurveLoop]()
    loops.Add(cl)
    return GeometryCreationUtilities.CreateExtrusionGeometry(loops, XYZ.BasisZ, h)


def shape_3d(doc, cat, solids, name, tag):
    """one DirectShape (Furniture / Plumbing Fixtures / Generic Model) made of boxes"""
    bic = getattr(BuiltInCategory, CAT_3D.get(cat, 'OST_GenericModel'))
    cid = ElementId(bic)
    if not DirectShape.IsValidCategoryId(cid, doc):
        cid = ElementId(BuiltInCategory.OST_GenericModel)
    ds = DirectShape.CreateElement(doc, cid)
    geo = List[GeometryObject]()
    for so in solids:
        geo.Add(so)
    ds.SetShape(geo)
    try:
        ds.Name = name
    except Exception:
        pass
    for bip, val in ((BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS, tag), (BuiltInParameter.ALL_MODEL_MARK, name)):
        try:
            ds.get_Parameter(bip).Set(val)
        except Exception:
            pass
    return ds


def tagged_shapes(doc, tag):
    res = []
    for e in FilteredElementCollector(doc).OfClass(DirectShape):
        try:
            c = e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
            if c is not None and (c.AsString() or '') == tag:
                res.append(e.Id)
        except Exception:
            pass
    return res


def build_objects(doc, objs, M, s, H, z0, height_mm, tag):
    """objects (px boxes) -> 3D blocks at their size; stairs -> steps up to the wall height. -> counts by kind"""
    made = {}
    for o in objs:
        a, b = M((o['x0'], o['y1'] + 1)), M((o['x1'] + 1, o['y0']))
        x0, x1, y0, y1 = min(a.X, b.X), max(a.X, b.X), min(a.Y, b.Y), max(a.Y, b.Y)
        try:
            if o['kind'] == 'Stair':
                n = max(2, int(o['steps']))
                rise = height_mm * MMF / n
                solids = []
                for i in range(n):                        # treads across the run, each one riser higher
                    if o.get('along_y'):
                        t0 = y0 + (y1 - y0) * i / float(n)
                        t1 = y0 + (y1 - y0) * (i + 1) / float(n)
                        solids.append(_box(x0, t0, x1, t1, z0, rise * (i + 1)))
                    else:
                        t0 = x0 + (x1 - x0) * i / float(n)
                        t1 = x0 + (x1 - x0) * (i + 1) / float(n)
                        solids.append(_box(t0, y0, t1, y1, z0, rise * (i + 1)))
                shape_3d(doc, 'generic', solids, 'Stair {0} steps'.format(n), tag)
            else:
                shape_3d(doc, o['cat'], [_box(x0, y0, x1, y1, z0, o['h'] * MMF)], o['kind'], tag)
            made[o['kind']] = made.get(o['kind'], 0) + 1
        except Exception as ex:
            log('object {0}: {1}'.format(o['kind'], ex))
    return made


# ------------------------------------------------------------------ Revit: door swing as drawn, concrete columns, rooms, stairs
def _swing_arcs(e, view):
    """the swing arcs of a placed door as the plan view draws it -> [(centre XYZ = hinge, a point half way along the arc)]"""
    out = []
    try:
        opt = Options()
        opt.View = view
        todo = [e.get_Geometry(opt)]
        while todo:
            geo = todo.pop()
            if geo is None:
                continue
            for g in geo:
                tn = g.GetType().Name
                if tn == 'GeometryInstance':
                    todo.append(g.GetInstanceGeometry())
                elif tn == 'Arc':
                    try:
                        out.append((g.Center, g.Evaluate(0.5, True)))
                    except Exception:
                        pass
    except Exception as ex:
        log('swing: ' + str(ex))
    return out


def fix_swing(doc, e, view, hinge, side):
    """turn the placed door so that it hangs and opens as in the picture (hinge, side = model points) ->
    'ok' = matches the picture, 'facing' = opens to the right side (hinge side could not be checked), '' = not checked"""
    try:
        loc = e.Location.Point
        hd = e.HandOrientation                            # along the wall
        fd = e.FacingOrientation                          # across the wall

        def sg(v):
            return 1.0 if v >= 0 else -1.0
        want_h = sg((hinge.X - loc.X) * hd.X + (hinge.Y - loc.Y) * hd.Y)
        want_s = sg((side.X - loc.X) * fd.X + (side.Y - loc.Y) * fd.Y)
        for attempt in range(2):
            arcs = _swing_arcs(e, view)
            if not arcs:
                return ''
            act_s = sg(sum((m.X - loc.X) * fd.X + (m.Y - loc.Y) * fd.Y for c, m in arcs))
            single = len(arcs) == 1
            act_h = sg((arcs[0][0].X - loc.X) * hd.X + (arcs[0][0].Y - loc.Y) * hd.Y) if single else want_h
            fh, ff = swing_flips(act_h, act_s, want_h, want_s)
            if not fh and not ff:
                return 'ok' if single else 'facing'
            if attempt:
                return ''
            if ff and e.CanFlipFacing:
                e.flipFacing()
            if fh and e.CanFlipHand:
                e.flipHand()
            doc.Regenerate()
    except Exception as ex:
        log('swing: ' + str(ex))
    return ''


def column_type(doc, w, d, rnd, cache):
    """concrete structural column type C_<w>x<d>_CONC (round: C_D<w>_CONC) -> FamilySymbol or None"""
    key = (int(w), int(d), bool(rnd))
    if key in cache:
        return cache[key]
    name = 'C_D{0}_CONC'.format(key[0]) if rnd else 'C_{0}x{1}_CONC'.format(key[0], key[1])
    words = ['ROUND'] if rnd else ['RECT', 'SQUARE']

    def pick():
        syms = _symbols(doc, BuiltInCategory.OST_StructuralColumns)
        conc = [s for s in syms if 'CONC' in s.Family.Name.upper()]
        good = [s for s in conc if any(k in s.Family.Name.upper() for k in words)]
        return (good or ([] if rnd else conc) or [None])[0]
    base = pick()
    if base is None:
        _lib_family(doc, ['Concrete-Round-Column'] if rnd else ['Concrete-Rectangular-Column', 'Concrete-Square-Column'])
        base = pick()
    if base is None and rnd:                              # no round family: a square one of the same size
        s = column_type(doc, w, w, False, cache)
        cache[key] = s
        return s
    if base is None:
        cache[key] = None
        return None
    s = None
    for sid in base.Family.GetFamilySymbolIds():
        e = doc.GetElement(sid)
        if ename(e) == name:
            s = e
            break
    if s is None:
        s = base.Duplicate(name)
    if rnd:
        _set_len(s, ['b', 'Diameter', 'd', 'D'], key[0])
    else:
        _set_len(s, ['b', 'Width', 'B'], key[0])
        _set_len(s, ['h', 'Depth', 'H', 'd'], key[1])
    try:
        mp = s.get_Parameter(BuiltInParameter.STRUCTURAL_MATERIAL_PARAM)
        if mp is not None and not mp.IsReadOnly:
            mp.Set(material_id(doc, 'Concrete'))
    except Exception:
        pass
    if not s.IsActive:
        s.Activate()
    cache[key] = s
    return s


def make_columns(doc, cols, M, level, top, height_mm, tag):
    """concrete structural columns at the places and sizes read from the picture -> (made, as plain blocks, failures)"""
    cache = {}
    made = blocks = 0
    fail = []
    for c in cols:
        pt = M((c['cx'], c['cy']))
        try:
            sym = column_type(doc, c['w'], c['d'], c['round'], cache)
            if sym is None:                               # no concrete column family to be had: a plain concrete block
                hw, hd = c['w'] * MMF / 2.0, c['d'] * MMF / 2.0
                ds = DirectShape.CreateElement(doc, ElementId(BuiltInCategory.OST_StructuralColumns))
                geo = List[GeometryObject]()
                geo.Add(_box(pt.X - hw, pt.Y - hd, pt.X + hw, pt.Y + hd, level.Elevation, height_mm * MMF))
                ds.SetShape(geo)
                ds.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(tag)
                blocks += 1
                continue
            e = doc.Create.NewFamilyInstance(pt, sym, level, StructuralType.Column)
            for bip, val in ((BuiltInParameter.FAMILY_BASE_LEVEL_PARAM, level.Id), (BuiltInParameter.FAMILY_BASE_LEVEL_OFFSET_PARAM, 0.0),
                             (BuiltInParameter.FAMILY_TOP_LEVEL_PARAM, (top or level).Id),
                             (BuiltInParameter.FAMILY_TOP_LEVEL_OFFSET_PARAM, 0.0 if top is not None else height_mm * MMF)):
                try:
                    p = e.get_Parameter(bip)
                    if p is not None and not p.IsReadOnly:
                        p.Set(val)
                except Exception:
                    pass
            try:
                mp = e.get_Parameter(BuiltInParameter.STRUCTURAL_MATERIAL_PARAM)
                if mp is not None and not mp.IsReadOnly:
                    mp.Set(material_id(doc, 'Concrete'))
            except Exception:
                pass
            e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(tag)
            made += 1
        except Exception as ex:
            fail.append('column {0:.0f} x {1:.0f}: {2}'.format(c['w'], c['d'], (str(ex).splitlines() or ['?'])[0][:90]))
    return made, blocks, fail[:4]


def level_above(doc, level):
    ls = sorted((l for l in FilteredElementCollector(doc).OfClass(Level) if l.Elevation > level.Elevation + 1e-6),
                key=lambda l: l.Elevation)
    return ls[0] if ls else None


def rooms_floors(doc, level, tag, view, floors=True, keep=True, labels=None, min_m2=1.0):
    """Revit rooms in every closed space of the level; floors under them; rooms named from the names written in the
    picture (labels = [(XYZ, text)]) and tagged -> dict(floors, rooms, named, unnamed [numbers], tags, note)"""
    res = {'floors': 0, 'rooms': 0, 'named': [], 'unnamed': [], 'tags': 0, 'note': ''}
    try:
        phase = list(doc.Phases)[-1]
        rids = list(doc.Create.NewRooms2(level, phase))
    except Exception as ex:
        log('rooms: ' + str(ex))
        res['note'] = 'rooms could not be made: ' + (str(ex).splitlines() or ['?'])[0][:90]
        return res
    doc.Regenerate()
    ft = None
    if floors:
        ft = doc.GetDefaultElementTypeId(ElementTypeGroup.FloorType)
        if ft is None or ft == ElementId.InvalidElementId:
            fts = list(FilteredElementCollector(doc).OfClass(FloorType))
            ft = fts[0].Id if fts else None
    opt = SpatialElementBoundaryOptions()
    opt.SpatialElementBoundaryLocation = SpatialElementBoundaryLocation.Center     # slab runs under the walls
    good = []
    for rid in rids:
        r = doc.GetElement(rid)
        if r is None:
            continue
        try:
            loops = List[CurveLoop]()
            for seg_loop in r.GetBoundarySegments(opt):
                cl = CurveLoop()
                for sg in seg_loop:
                    cl.Append(sg.GetCurve())
                loops.Add(cl)
            if loops.Count == 0:
                continue
            area = 0.0
            for cl in loops:                              # shoelace over the boundary points (sq ft)
                P = [c.GetEndPoint(0) for c in cl]
                a = sum(P[i].X * P[(i + 1) % len(P)].Y - P[(i + 1) % len(P)].X * P[i].Y for i in range(len(P))) / 2.0
                area = max(area, abs(a))
            if area * 0.092903 < min_m2:
                continue
            good.append(r)
            if ft is not None:
                f = Floor.Create(doc, loops, ft, level.Id)
                f.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(tag)
                res['floors'] += 1
        except Exception as ex:
            log('floor: ' + str(ex))
    res['rooms'] = len(good)
    keep_ids = set()
    if keep:
        z = level.Elevation + 1.0
        for r in good:
            names = []
            spot = None
            for pt, text in labels or []:
                try:
                    if r.IsPointInRoom(XYZ(pt.X, pt.Y, z)):
                        names.append((round(-pt.Y, 1), pt.X, text))
                        spot = spot or pt
                except Exception:
                    pass
            try:
                r.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(tag)
                if names:
                    nm = ' '.join(t for y_, x_, t in sorted(names))[:120]
                    r.get_Parameter(BuiltInParameter.ROOM_NAME).Set(nm)
                    res['named'].append(nm)
                else:
                    res['unnamed'].append(str(r.get_Parameter(BuiltInParameter.ROOM_NUMBER).AsString() or '?'))
                keep_ids.add(idv(r.Id))
            except Exception as ex:
                log('room name: ' + str(ex))
                continue
            try:
                p = spot if spot is not None else r.Location.Point
                doc.Create.NewRoomTag(LinkElementId(r.Id), UV(p.X, p.Y), view.Id)
                res['tags'] += 1
            except Exception as ex:
                if not res['note']:
                    res['note'] = 'room tags: ' + (str(ex).splitlines() or ['?'])[0][:90]
    for rid in rids:                                      # rooms that are not kept (tiny spaces, or rooms not wanted) go again
        try:
            if idv(rid) not in keep_ids and doc.GetElement(rid) is not None:
                doc.Delete(rid)
        except Exception:
            pass
    return res


B18_NS = {}


def find_in_tab(here, button, name):
    """file `name` of another SD Tools button: beside this button, else in another panel of the same tab"""
    first = os.path.join(os.path.dirname(here), button, name)
    if os.path.isfile(first):
        return first
    tab = os.path.dirname(os.path.dirname(here))
    try:
        for panel in sorted(os.listdir(tab)):
            p = os.path.join(tab, panel, button, name)
            if os.path.isfile(p):
                return p
    except Exception:
        pass
    return first


def stair_engine():
    """the B18 stair engine (b18_core.py: flights from tread lines, landings, railings) -> its namespace, or None"""
    if B18_NS:
        return B18_NS
    src = globals().get('B18_SRC')
    path = ''
    if not src:
        here = os.path.dirname(globals().get('__file__', '') or '')
        for p in (os.path.join(here, 'b18_core.py'), find_in_tab(here, 'B18 Stairs.pushbutton', 'b18_core.py')):
            if os.path.isfile(p):
                path = p
                with open(p) as f:
                    src = f.read()
                break
    if not src:
        return None
    ns = {'__name__': 'b18_core', '__file__': path}
    exec(compile(src, path or 'b18_core', 'exec'), ns)
    B18_NS.update(ns)
    return B18_NS


def make_stairs(doc, level, top, height_mm, seg_sets, tread=300.0, riser=150.0, rails=True):
    """real Revit stairs where the picture shows them: seg_sets = per stair its straight lines in model mm.
    Tread 300, riser <= 150: the number of risers comes from the floor-to-floor height. Uses its own transactions
    (call it outside any open transaction) -> report lines"""
    B = stair_engine()
    if B is None:
        return ['CHECK stairs not made: the stair engine b18_core.py was not found next to this tool']
    out = []
    H_mm = (top.Elevation - level.Elevation) / MMF if top is not None else float(height_mm)
    plans = []
    for segs in seg_sets:
        try:
            for order, how_dir in B['find_stairs'](segs):
                rs = B['risers_fit'](order, H_mm, riser)
                plans.append((order, rs, how_dir))
        except Exception as ex:
            log('stair lines: ' + str(ex))
    if not plans:
        return ['CHECK stairs: the tread lines in the picture could not be made into a flight (3 or more equal, evenly spaced lines needed)']
    made = old_n = 0
    tg = TransactionGroup(doc, 'B14 stairs')
    tg.Start()
    try:
        old = B['old_stairs'](doc, level, [B['footprint'](p[0]) for p in plans])
        if old:
            def kill():
                for i in old:
                    try:
                        doc.Delete(i)
                    except Exception:
                        pass
            B['in_tx'](doc, 'B14 remove old stairs', kill)
            old_n = len(old)
        stype = B['in_tx'](doc, 'B14 stair type', lambda: B['stair_type'](doc, riser, tread, min(min(f['w'] for f in p[0]) for p in plans)))
        rtype = B['railing_type'](doc) if rails else None
        for k, (order, rs, how_dir) in enumerate(plans):
            try:
                del B['REVIT_ERRORS'][:]
                sid, rh, notes = B['build_stair'](doc, level, top, H_mm * MMF, order, rs, tread, 0.0, stype,
                                                  '{0}|B14|{1}|{2}'.format(B['TAG'], level.Name, k + 1))
                made += 1
                run_mm = sum((r - 1) * tread for r in rs)
                drawn = sum(abs(f['s'][-1] - f['s'][0]) for f in order)
                out.append('Stair {0}: {1} flight(s), {2} risers of {3:.0f} mm, tread {4:.0f} mm, width {5:.0f} mm, up by {6}{7}'.format(
                    k + 1, len(order), sum(rs), H_mm / sum(rs), float(tread), min(f['w'] for f in order), how_dir,
                    '; CHECK the flights are {0:.1f} m long, in the picture {1:.1f} m (the picture has fewer / other treads)'.format(
                        run_mm / 1000.0, drawn / 1000.0) if abs(run_mm - drawn) > 2.0 * tread else ''))
                if rtype is not None:
                    try:
                        if not list(doc.GetElement(sid).GetAssociatedRailings()):
                            B['in_tx'](doc, 'B14 stair railings', lambda: B['Railing'].Create(
                                doc, sid, rtype.Id, B['RailingPlacementPosition'].Treads))
                    except Exception as ex:
                        log('railing: ' + str(ex))
            except Exception as ex:
                why = B['REVIT_ERRORS'][-1] if B['REVIT_ERRORS'] else (str(ex).splitlines() or ['?'])[0]
                out.append('CHECK stair {0}: Revit could not make it - {1}'.format(k + 1, str(why)[:140]))
        tg.Assimilate()
    except Exception as ex:
        tg.RollBack()
        return ['CHECK stairs not made: ' + (str(ex).splitlines() or ['?'])[0][:140]]
    out.insert(0, 'Stairs: {0} real Revit stair(s) made (tread {1:.0f}, riser not over {2:.0f}, floor to floor {3:.0f} mm){4}'.format(
        made, float(tread), float(riser), H_mm, ', {0} old one(s) replaced'.format(old_n) if old_n else ''))
    return out


SHAFT_TAG = 'B14 SHAFT|'


def line_xs(doc, view, tol_mm=30.0):
    """two straight lines crossing corner to corner (an X: equal length, same middle) in the plan view
       -> [[4 corner XYZ]]  - symbolic / detail / model lines"""
    segs = []
    if view is None:
        return []
    for e in FilteredElementCollector(doc, view.Id).OfClass(CurveElement):
        try:
            c = e.GeometryCurve
            if c is None or not c.IsBound or tname_of(c) != 'Line':
                continue
            p, q = c.GetEndPoint(0), c.GetEndPoint(1)
            L = p.DistanceTo(q)
            if L * 304.8 >= 300.0:
                segs.append((p, q, L, XYZ((p.X + q.X) / 2.0, (p.Y + q.Y) / 2.0, 0.0)))
        except Exception:
            pass
        if len(segs) > 4000:
            break
    tol = tol_mm * MMF
    out, used = [], set()
    for i in range(len(segs)):
        if i in used:
            continue
        p1, q1, L1, m1 = segs[i]
        for j in range(i + 1, len(segs)):
            if j in used:
                continue
            p2, q2, L2, m2 = segs[j]
            if abs(L1 - L2) > tol or m1.DistanceTo(m2) > tol:
                continue
            d1 = (q1 - p1).Normalize()
            d2 = (q2 - p2).Normalize()
            if abs(d1.X * d2.Y - d1.Y * d2.X) < 0.2:          # parallel: not an X
                continue
            used.add(i)
            used.add(j)
            out.append([p1, p2, q1, q2])                     # corners in turn around the box
            break
    return out


def make_shaft(doc, level, corners, height_mm, tag, below_mm=500.0):
    """Revit shaft opening through the floors: from below this level's slab up to the next level (or the height)"""
    xs_, ys_ = [p.X for p in corners], [p.Y for p in corners]
    tol = 30.0 * MMF
    for o in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_ShaftOpening).WhereElementIsNotElementType():
        try:                                              # same place already has a shaft: keep it (run again = no doubles)
            bb = o.get_BoundingBox(None)
            if abs(bb.Min.X - min(xs_)) < tol and abs(bb.Max.X - max(xs_)) < tol and                     abs(bb.Min.Y - min(ys_)) < tol and abs(bb.Max.Y - max(ys_)) < tol:
                return o
        except Exception:
            pass
    levels = sorted(FilteredElementCollector(doc).OfClass(Level), key=lambda l: l.Elevation)
    up = next((l for l in levels if l.Elevation > level.Elevation + 1e-6), None)
    z = level.Elevation
    pts = [XYZ(p.X, p.Y, z) for p in corners]
    ca = CurveArray()
    for i in range(len(pts)):
        ca.Append(Line.CreateBound(pts[i], pts[(i + 1) % len(pts)]))
    op = doc.Create.NewOpening(level, up if up is not None else level, ca)
    for bip, val in ((BuiltInParameter.WALL_BASE_OFFSET, -below_mm * MMF),):
        try:
            op.get_Parameter(bip).Set(val)
        except Exception:
            pass
    if up is None:
        try:
            op.get_Parameter(BuiltInParameter.WALL_HEIGHT_TYPE).Set(ElementId.InvalidElementId)
            op.get_Parameter(BuiltInParameter.WALL_USER_HEIGHT_PARAM).Set((height_mm + below_mm) * MMF)
        except Exception:
            pass
    try:
        op.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(tag)
    except Exception:
        pass
    return op


def shafts_from_lines(doc, uidoc, level_name='', height_mm=3000.0):
    """no picture needed: every X drawn with lines in the open plan -> shaft opening.  Run again = replaced."""
    view = plan_view(doc, uidoc)
    if view is None:
        raise Exception('Open a floor plan first.')
    level = pick_level(doc, view, level_name)
    xs = line_xs(doc, view)
    tag = SHAFT_TAG + 'lines|' + view.Name
    st = {'n': 0, 'fail': []}

    def work():
        for i in tagged(doc, BuiltInCategory.OST_ShaftOpening, tag):
            try:
                doc.Delete(i)
            except Exception:
                pass
        for cs in xs:
            try:
                make_shaft(doc, level, cs, height_mm, tag)
                st['n'] += 1
            except Exception as ex:
                st['fail'].append((str(ex).splitlines() or ['?'])[0][:90])
    in_tx(doc, 'B14 shaft openings from lines', work)
    out = ['{0} shaft opening(s) from X lines in "{1}" (level {2}) - a shaft already in the same place is kept, not doubled'.format(st['n'], view.Name, level.Name)]
    if not xs:
        out.append('CHECK no X found: draw the shaft box with two lines corner to corner (symbolic / detail / model lines)')
    for f_ in st['fail'][:5]:
        out.append('CHECK shaft: ' + f_)
    log('\n'.join(out))
    return out


# ------------------------------------------------------------------ the whole job
def run(doc, uidoc, path, scale_text='WALL 230', page=1, height=3000.0, level_name='', material='Brick',
        openings=True, door_h=2100.0, win_h=1200.0, sill=900.0, underlay=True, make=True, line_px=None,
        before_build=None, open_3d=True, floors=True, objects=False, shafts=True, dims=None, grids=True, columns=True, rooms=True, stairs=True):
    """-> (report lines, info).  line_px = length in picture px of the user's LINE (pyRevit picks it);
       otherwise LINE uses the line selected in Revit over the picture already placed by a first run."""
    out = []
    info = {}
    img, paper, how = raster(path, page)
    if how:
        out.append(how)
    rows, W, H, orows, f = load_ink(img)
    cands = [(INK_THR[0], rows)] + sorted(LAST_INK.items(), reverse=True)
    words = ocr_words(img)
    name_words = list(words)                              # for the room names
    only = 'ONLY' in str(scale_text).upper()
    bad_pic = picture_check(rows)
    gr = find_grids(img, LAST_MARK, f) if (grids and not bad_pic) else {'v': [], 'h': []}
    dm = dims if dims is not None else ({'dims': [], 'sc': None, 'd1': None} if (only or bad_pic) else find_dims(img, rows, f))
    words = words + [(int(d['box'][0] / f), int(d['box'][1] / f), int((d['box'][2] - d['box'][0] + 1) / f) + 1,
                      int((d['box'][3] - d['box'][1] + 1) / f) + 1, d.get('txt', '')) for d in dm['dims'] if d.get('vals')]
    if gr['v'] or gr['h']:                                # grid lines and bubbles are not walls / furniture
        cands = [(t_, mask_grids(r_, gr)) for t_, r_ in cands]
        rows = cands[0][1]
        orows = mask_grids(orows, gr)
    raw_ink = dict(cands)                                 # before the text is rubbed out (OCR also "reads" round columns)
    if words:                                             # letters are not walls / furniture
        cands = [(t_, mask_words(r_, words, f)) for t_, r_ in cands]
        rows = cands[0][1]
        orows_walls = mask_words(orows, words, f)
        orows = mask_words(orows, text_zone(words), f)
        out.append('Text read and left out: ' + ' '.join(w[4] for w in words[:14]) + (' ...' if len(words) > 14 else ''))
    info.update({'image': img, 'W': W, 'H': H, 'words': words, 'dims': dm, 'grids': gr})
    view = plan_view(doc, uidoc)
    if view is None:
        raise Exception('Open a floor plan first.')
    level = pick_level(doc, view, level_name)
    inst = find_underlay(doc, view, img)
    mode, value = parse_scale(scale_text)
    if mode == 'LINE' and not line_px:
        L = selected_line_mm(doc, uidoc)
        if L and inst is not None:
            line_px = L / (underlay_geom(inst)[1] / W)
        elif inst is None:
            out.append('CHECK LINE: run once to place the picture, draw a detail line over a dimension on it, select the line, run again')
        else:
            out.append('CHECK LINE: select the line you drew over the dimension / scale bar, then run again')
    try:
        if bad_pic:
            raise NotPlaced([bad_pic])
        res, thr, rows = decide(cands, dm, scale_text, line_px, paper, orows_walls if words else orows)
    except NotPlaced as ex:                               # no scale that can be trusted: nothing goes into Revit
        out = ['NOT PLACED - nothing was put into Revit'] + ex.lines + out
        info['not_placed'] = True
        try:
            if dm.get('d1') is not None:
                info['preview'] = dims_preview(img, dm, os.path.join(_tmpdir(), 'B14_dims_' + os.path.splitext(os.path.basename(img))[0] + '.png'), W, H)
                out.append('Picture with dimension D1 marked: ' + info['preview'])
        except Exception as ex2:
            log('dims preview: ' + str(ex2))
        log('\n'.join(out))
        return out, info
    out = res['how'] + out
    s = res['s']
    out.extend(dim_fit(res, dm.get('sc') if res.get('dim_s') else None))
    res['dm'] = dm
    res['gr'] = gr
    mx, my = res['mx'], res['my']
    my_h = my(H)
    if gr['v'] or gr['h']:
        grid_fit(gr, res)
        out.extend(grid_report(gr))
    res['objects'] = []
    if objects or stairs or shafts:                       # objects = furniture blocks (off: the user does not want them)
        try:
            res['objects'] = [o for o in find_objects(orows, rows, res['walls'], s, W, H)
                              if (o['kind'] == 'Stair' and stairs) or (o['kind'] == 'Shaft' and shafts) or
                              (o['kind'] not in ('Stair', 'Shaft') and objects)]
        except Exception as ex:
            out.append('CHECK stairs / shafts not read: ' + str(ex))
    # ---- the rest of the picture is read before anything is built
    found = []
    res['columns'] = []
    if columns:
        try:
            res['columns'] = find_columns(raw_ink.get(thr, rows), plan_facts(res)['top_px'], s, res['walls'], gr)
            found.extend(column_report(res['columns']))
        except Exception as ex:
            out.append('CHECK columns not read: ' + str(ex))
    if openings:
        try:
            n_read, n_guess, n_doors = read_swings(res['walls'], orows_walls if words else orows)
            if n_doors:
                found.append('Door swings: {0} of {1} doors have their leaf read from the picture{2}{3}'.format(
                    n_read, n_doors, ', {0} more from the side the arc is on'.format(n_guess) if n_guess else '',
                    '; the other {0} are left as Revit places them'.format(n_doors - n_read - n_guess)
                    if n_doors - n_read - n_guess else ''))
        except Exception as ex:
            out.append('CHECK door swings not read: ' + str(ex))
    res['labels'] = []
    if rooms:
        try:
            res['labels'] = [(x * f, y * f, t) for x, y, t in room_labels(name_words)]
            found.append('Room names read in the picture: ' + (', '.join(t for x, y, t in res['labels'][:30]) or
                                                               'none (no names, or text under 9 px high)'))
        except Exception as ex:
            out.append('CHECK room names not read: ' + str(ex))
    res['stair_segs'] = []
    if stairs:
        for o in res['objects']:
            if o['kind'] == 'Stair':
                try:
                    res['stair_segs'].append(stair_segments(rows, (o['x0'], o['y0'], o['x1'], o['y1']), s))
                except Exception as ex:
                    log('stair lines: ' + str(ex))
        if res['stair_segs']:
            found.append('Stairs in the picture: {0} (real stairs, tread 300, riser 150)'.format(len(res['stair_segs'])))
    out.extend(found)
    info['res'] = res
    try:
        tmp = os.path.join(os.environ.get('TEMP', ''), 'PLAN2BIM')
        if not os.path.isdir(tmp):
            os.makedirs(tmp)
        info['preview'] = preview(img, res, os.path.join(tmp, 'B14_preview_' + os.path.splitext(os.path.basename(img))[0] + '.png'), W, H)
        out.append('Walls marked on the plan: ' + info['preview'])
    except Exception as ex:
        log('preview: ' + str(ex))
    out.insert(0, summary(res))
    if not make:
        out.insert(0, 'ONLY READ (Make it = False): nothing built')
        return out, info
    if before_build is not None and not before_build(out, info):
        out.insert(0, 'Cancelled: nothing built')
        return out, info
    tag = TAG + os.path.basename(path)
    origin = underlay_geom(inst)[0] if inst is not None else XYZ(0, 0, level.Elevation)
    ox, oy = origin.X / MMF, origin.Y / MMF

    def M(p):                                             # picture px -> model (exact on the dimension points)
        return XYZ((ox + mx(p[0])) * MMF, (oy + my_h - my(p[1])) * MMF, level.Elevation)

    def MM(p):                                            # mm from the picture's top left corner -> model
        return XYZ((ox + p[0]) * MMF, (oy + my_h - p[1]) * MMF, level.Elevation)
    st = {'walls': [], 'skip': [], 'ops': 0, 'fail': [], 'nops': 0, 'sw': [], 'swres': {}}
    top_level = level_above(doc, level)
    ltag = SHAFT_TAG + 'lines|' + view.Name
    xs_lines = line_xs(doc, view) if shafts else []
    wt_cache, op_cache = {}, {}

    def work():
        if underlay:
            try:
                place_underlay(doc, view, img, W * s, origin, inst)
            except Exception as ex:
                out.append('CHECK picture not placed: ' + (str(ex).splitlines() or ['?'])[0])
        for i in tagged(doc, BuiltInCategory.OST_Rooms, tag) + tagged(doc, BuiltInCategory.OST_StructuralColumns, tag) + \
                tagged(doc, BuiltInCategory.OST_Doors, tag) + tagged(doc, BuiltInCategory.OST_Windows, tag) + \
                tagged(doc, BuiltInCategory.OST_Floors, tag) + tagged_shapes(doc, tag) + tagged(doc, BuiltInCategory.OST_Walls, tag) + \
                tagged(doc, BuiltInCategory.OST_ShaftOpening, tag) + tagged(doc, BuiltInCategory.OST_ShaftOpening, ltag):
            try:
                doc.Delete(i)
            except Exception:
                pass
        if gr['v'] or gr['h']:
            st['grids'] = make_grids(doc, gr, MM, tag)
        if res['columns']:
            st['cols'] = make_columns(doc, res['columns'], M, level, top_level, height, tag)
        for w in res['walls']:
            try:
                wl = Wall.Create(doc, Line.CreateBound(MM(w['pm']), MM(w['qm'])), wall_type(doc, w['mm'], material, wt_cache).Id,
                                 level.Id, height * MMF, 0.0, False, False)
            except Exception as ex:
                st['skip'].append((str(ex).splitlines() or ['?'])[0][:80])
                continue
            try:
                wl.get_Parameter(BuiltInParameter.WALL_KEY_REF_PARAM).Set(0)
            except Exception:
                pass
            wl.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(tag)
            st['walls'].append((wl, w))
        doc.Regenerate()
        if openings:
            put_openings()
            if st['sw']:                                  # doors hung and opening as drawn in the picture
                doc.Regenerate()
                for e_, o_ in st['sw']:
                    r_ = fix_swing(doc, e_, view, M(o_['hinge']), M(o_['side']))
                    st['swres'][r_] = st['swres'].get(r_, 0) + 1
        if floors or rooms:
            doc.Regenerate()
            st['rr'] = rooms_floors(doc, level, tag, view, floors, rooms, [(M((x, y)), t) for x, y, t in res['labels']])
            st['floors'], st['rooms'] = st['rr']['floors'], st['rr']['rooms']
        objs = [o for o in res['objects'] if o['kind'] not in ('Shaft', 'Stair')]
        if objs:
            st['objs'] = build_objects(doc, objs, M, s, H, level.Elevation, height, tag)
        if shafts:
            st['sh_img'] = st['sh_lin'] = 0
            for o in res['objects']:
                if o['kind'] != 'Shaft':
                    continue
                try:
                    make_shaft(doc, level, [M((o['x0'], o['y1'] + 1)), M((o['x1'] + 1, o['y1'] + 1)),
                                            M((o['x1'] + 1, o['y0'])), M((o['x0'], o['y0']))], height, tag)
                    st['sh_img'] += 1
                except Exception as ex:
                    st['fail'].append('shaft: ' + (str(ex).splitlines() or ['?'])[0][:90])
            for cs in xs_lines:
                try:
                    make_shaft(doc, level, cs, height, ltag)
                    st['sh_lin'] += 1
                except Exception as ex:
                    st['fail'].append('shaft (lines): ' + (str(ex).splitlines() or ['?'])[0][:90])

    def put_openings():
        for wl, w in st['walls']:
            for o in w['ops']:
                st['nops'] += 1
                wmm = max(600.0, round(o['w'] * s / 10.0) * 10.0)
                try:
                    sym = opening_type(doc, o['kind'], wmm, door_h if o['kind'] == 'door' else win_h, op_cache)
                    e = doc.Create.NewFamilyInstance(M(o['c']), sym, wl, level, StructuralType.NonStructural)
                    if o['kind'] == 'window':
                        p = e.get_Parameter(BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM)
                        if p is not None and not p.IsReadOnly:
                            p.Set(sill * MMF)
                    e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(tag)
                    st['ops'] += 1
                    if o['kind'] == 'door' and o.get('swing'):
                        st['sw'].append((e, o))
                except Exception as ex:
                    st['fail'].append('{0} {1:.0f}: {2}'.format(o['kind'], wmm, (str(ex).splitlines() or ['?'])[0][:90]))

    in_tx(doc, 'B14 3D walls from plan', work)
    stair_lines = []
    if stairs and res['stair_segs']:                      # real stairs: the stair engine works in its own transactions
        try:
            sets = [[((ox + mx(a[0]), oy + my_h - my(a[1])), (ox + mx(b[0]), oy + my_h - my(b[1]))) for a, b in sg]
                    for sg in res['stair_segs']]
            stair_lines = make_stairs(doc, level, top_level, height, sets)
        except Exception as ex:
            stair_lines = ['CHECK stairs not made: ' + (str(ex).splitlines() or ['?'])[0][:140]]
    out.append('Built on level "{0}", height {1:.0f} mm: {2} walls{3}{4}'.format(
        level.Name, float(height), len(st['walls']), ', {0} of {1} doors / windows'.format(st['ops'], st['nops']) if openings else '',
        ', floors in {0} of {1} closed rooms'.format(st.get('floors', 0), st.get('rooms', 0)) if floors else ''))
    if st.get('cols'):
        cm, cb, cf = st['cols']
        out.append('Columns: {0} concrete structural columns made{1} (level "{2}" to {3})'.format(
            cm, ', {0} as plain concrete blocks because no concrete column family could be loaded'.format(cb) if cb else '',
            level.Name, '"{0}"'.format(top_level.Name) if top_level is not None else '{0:.0f} mm high'.format(float(height))))
        st['fail'].extend(cf)
    if st['sw']:
        sw = st['swres']
        out.append('Door swings: {0} doors checked against the picture - {1} hang and open as drawn{2}{3}'.format(
            len(st['sw']), sw.get('ok', 0),
            ', {0} double doors open to the drawn side'.format(sw.get('facing', 0)) if sw.get('facing') else '',
            '; CHECK {0} could not be checked (no swing arc in the door family as this view shows it)'.format(sw.get('', 0))
            if sw.get('') else ''))
    if rooms and st.get('rr'):
        rr = st['rr']
        out.append('Rooms: {0} made, {1} named from the picture ({2}), {3} room tags{4}{5}'.format(
            len(rr['named']) + len(rr['unnamed']), len(rr['named']), ', '.join(rr['named'][:20]) or '-', rr['tags'],
            '; no name could be read for room number(s) {0}'.format(', '.join(rr['unnamed'][:20])) if rr['unnamed'] else '',
            '; CHECK ' + rr['note'] if rr['note'] else ''))
    out.extend(stair_lines)
    if shafts and (st.get('sh_img') or st.get('sh_lin')):
        out.append('Shaft openings: {0} from X boxes in the picture, {1} from X lines in the plan'.format(
            st.get('sh_img', 0), st.get('sh_lin', 0)))
    if st.get('grids'):
        made, kept, gfail = st['grids']
        out.append('Grids: {0} made{1}{2}'.format(
            len(made), ' (' + ', '.join(made[:40]) + ')' if made else '',
            '; {0} not made because the project already has a grid of that name: {1}'.format(len(kept), ', '.join(kept[:40])) if kept else ''))
        st['fail'].extend(gfail)
    if st.get('objs'):
        out.append('3D blocks from the picture: ' + ', '.join('{0} {1}'.format(v, k) for k, v in sorted(st['objs'].items())) +
                   ' (sizes from the picture; Furniture / Plumbing Fixtures / Generic Model, Mark = what it looks like)')
    if underlay:
        out.append('Plan picture under the walls in "{0}" at true scale ({1:.1f} x {2:.1f} m) - check it lines up'.format(
            view.Name, W * s / 1000.0, H * s / 1000.0))
    if st['skip']:
        out.append('CHECK {0} wall(s) Revit refused: {1}'.format(len(st['skip']), '; '.join(st['skip'][:3])))
    for f_ in st['fail'][:6]:
        out.append('CHECK ' + f_)
    out.append('Wall types: ' + ', '.join(sorted(set(ename(t) for t in wt_cache.values()))))
    out.append('Run again = walls / doors / windows from this plan are replaced (Comments = "{0}")'.format(tag))
    if open_3d:
        try:
            v3 = in_tx(doc, 'B14 3D view', lambda: view_3d(doc, 'B14 3D - ' + os.path.splitext(os.path.basename(path))[0][:60]))
            info['view3d'] = v3
            out.append('3D view: "{0}"'.format(v3.Name))
        except Exception as ex:
            out.append('CHECK 3D view: ' + (str(ex).splitlines() or ['?'])[0])
    log('\n'.join(out))
    return out, info
