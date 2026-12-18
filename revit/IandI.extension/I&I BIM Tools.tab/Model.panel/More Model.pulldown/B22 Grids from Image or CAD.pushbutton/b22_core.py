# -*- coding: utf-8 -*-
# =====================================================================
#  B22 IMAGE GRID  -  REVIT GRIDS FROM A PLAN PICTURE / PDF OR FROM A CAD   (Revit 2026)   v1 (2026-11-24)
#  IMAGE: long thin grid lines across the plan + the circle (bubble) at their ends; the text in each bubble is read
#         (Windows OCR) and becomes the grid name; size from the dimensions written between the grids, else from the
#         picture already placed in the plan, else from one grid spacing you type.
#  CAD  : long lines / arcs on a GRID / AXIS layer (or long lines ending in a circle) of the CAD in the open plan; names
#         from the text in the bubbles (read from the DWG with AutoCAD on this PC, or from a DXF you give).
#  Revit: real Grid elements, bubble on the same end(s) as the source, named as in the source.  Names that could not
#         be read are given in sequence and LISTED as guessed.  Run again = nothing doubled; a name already used by
#         another grid somewhere else is reported, never overwritten.
#  Picture reading, PDF and OCR are reused from B14 Plan To 3D (b14_core.py of the SD Tools extension).
#  Runs in pyRevit (IronPython 2.7) and Dynamo CPython3.
# =====================================================================
import math, os, re

try:
    import clr
    clr.AddReference('RevitAPI')
    from Autodesk.Revit.DB import *                       # noqa
    import System
    REVIT = True
except Exception:                                         # plain Python: tests of the detection
    REVIT = False

MMF = 1.0 / 304.8
LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'B22_grid_log.txt')
TAG = 'B22 GRID'
RUN1 = re.compile('1+')


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(str(msg) + '\n')
    except Exception:
        pass


# ------------------------------------------------------------------ names (pure Python)
ALPHA = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
ALPHA_NO_IO = ''.join(c for c in ALPHA if c not in 'IO')
TO_DIGIT = {'O': '0', 'Q': '0', 'D': '0', 'I': '1', 'L': '1', '|': '1', '!': '1', 'S': '5', 'B': '8', 'Z': '2', 'G': '6'}
TO_LETTER = {'0': 'O', '1': 'I', '5': 'S', '8': 'B', '2': 'Z', '6': 'G', '|': 'I', '!': 'I'}
VALID = re.compile(r"^([A-Z]{1,2}\d{0,2}|\d{1,3}[A-Z]?)(['\"]{0,2}|[./\-]\d{1,2})$")


def clean_label(t):
    t = (t or '').strip().upper().replace(' ', '')
    t = t.replace(u'\u2019', "'").replace('`', "'") if not isinstance(t, bytes) else t
    t = re.sub(r"[^A-Z0-9'\"./\-|!]", '', t)
    return t[:6]


def _letter_seq(alpha):
    return list(alpha) + [a + b for a in alpha for b in alpha]


def name_axis(reads, prefer='num', _retry=True):
    """reads [(text read or '', sure)] in order along the plan -> (names [(name, how, read)], kind)
    how = 'read' (as in the source) / 'guess' (given in sequence).  The sequence is fitted to what was read."""
    n = len(reads)
    labs = [clean_label(r[0]) for r in reads]
    raw = list(labs)
    if _retry and not any(t and r[1] for t, r in zip(labs, reads)):
        # nothing read for sure: reads count only when at least two of them fit one sequence
        trial, kind = name_axis(reads, prefer, False)
        if sum(1 for nm, how, rd in trial if how == 'read') >= 2:
            return trial, kind
        labs = [''] * n
    vote = [t for t, r in zip(labs, reads) if t and r[1]] or labs      # reads that are sure decide numbers / letters
    nd = sum(1 for t in vote if t and (t[0].isdigit() or (len(t) == 1 and t in '|!')))
    nl = sum(1 for t in vote if t and t[0].isalpha())
    kind = 'num' if nd > nl else ('let' if nl > nd else prefer)
    best = None
    if kind == 'num':
        fix = TO_DIGIT
        tables = [[str(i) for i in range(0, 1000)]]
    else:
        fix = TO_LETTER
        tables = [_letter_seq(ALPHA), _letter_seq(ALPHA_NO_IO)]
    fixed = [''.join(fix.get(c, c) for c in t) for t in labs]
    for rank, table in enumerate(tables):
        idx = dict((t, i) for i, t in enumerate(table))
        vals = [idx.get(t) if t else None for t in fixed]
        for step in (1, -1):
            for i, v in enumerate(vals):
                if v is None:
                    continue
                ids = [v - step * i + step * k for k in range(n)]
                if min(ids) < 0 or max(ids) >= len(table):
                    continue
                cand = (sum(1 for k in range(n) if vals[k] == ids[k]), step == 1, -rank, table, vals, step)
                if best is None or cand[:3] > best[:3]:
                    best = cand
    if best is None:
        table = tables[0]
        first = 1 if kind == 'num' else 0
        best = (0, True, 0, table, [None] * n, 1)
        seq = [table[first + k] for k in range(n)]
    else:
        table, vals, step = best[3], best[4], best[5]
        anchor = max(range(n), key=lambda i: (vals[i] is not None, 0))
        for i in range(n):                                 # the anchor = a read label that fits the best run
            if vals[i] is not None:
                ids = [vals[i] - step * i + step * k for k in range(n)]
                if min(ids) >= 0 and max(ids) < len(table) and sum(1 for k in range(n) if vals[k] == ids[k]) == best[0]:
                    anchor = i
                    break
        seq = [table[vals[anchor] - step * anchor + step * k] for k in range(n)]
    table, vals, step = best[3], best[4], best[5]
    out, seen = [], set()
    last = None                                            # (index in the table, position) of the last plain label kept
    for k in range(n):
        t, sure = labs[k], bool(reads[k][1])
        if t and (t == seq[k] or fixed[k] == seq[k]):
            name, how = seq[k], 'read'
        elif t and sure and VALID.match(t):
            name, how = t, 'read'                          # 2A, 1', B1 ... kept as written
        else:
            name, how = seq[k], 'guess'
            if last is not None and 0 <= last[0] + step < len(table) and table[last[0] + step] not in seen:
                name = table[last[0] + step]               # the next one after the last label read
        while name in seen:
            name, how = name + "'", 'guess'
        seen.add(name)
        if name in table:
            last = (table.index(name), k)
        out.append((name, how, raw[k]))
    return out, kind


def name_grids(vs, hs, custom_v='', custom_h=''):
    """vs / hs: grids in plan order (left -> right, top -> bottom), each with 'label' ('' = not read) and 'sure'.
    -> sets g['name'], g['how']"""
    def reads(gs):
        return [(g.get('label') or '', g.get('sure', True)) for g in gs]
    any_v = any(g.get('label') for g in vs)
    any_h = any(g.get('label') for g in hs)
    nh, kh = name_axis(reads(hs), 'let')
    nv, kv = name_axis(reads(vs), 'let' if (not any_v and any_h and kh == 'num') else 'num')
    if not any_h and any_v and kv == 'let':
        nh, kh = name_axis(reads(hs), 'num')
    for gs, names, custom in ((vs, nv, custom_v), (hs, nh, custom_h)):
        cust = [x.strip() for x in re.split(r'[,;]', str(custom or '')) if x.strip()]
        for i, g in enumerate(gs):
            g['name'], g['how'], g['read'] = names[i]
            if i < len(cust) and cust[i] != g['name']:
                g['name'], g['how'] = cust[i], 'typed'
    seen = {}
    for g in list(vs) + list(hs):                         # the same name in both directions: second one marked
        while g['name'] in seen:
            g['name'], g['how'] = g['name'] + "'", 'guess'
        seen[g['name']] = 1
    return vs, hs


# ------------------------------------------------------------------ picture: grid lines + bubbles (pure Python)
def _ints(lines):
    return [int(s, 2) for s in lines]


def _ring(rows, W, H, cx, cy, r):
    """share of a circle (cx, cy, r) that is drawn, share drawn at half the radius (text only), and - when the ring is
    there - the share drawn just outside it (a bubble stands free: only its grid line touches it)"""
    n = int(min(72, max(16, 2 * math.pi * r)))
    hit = inner = 0
    pts = []
    for k in range(n):
        a = 2 * math.pi * k / n
        ca, sa = math.cos(a), math.sin(a)
        pts.append((ca, sa))
        x, y = int(round(cx + r * ca)), int(round(cy + r * sa))
        ok = False
        for yy in (y - 1, y, y + 1):
            if 0 <= yy < H and '1' in rows[yy][max(0, x - 1):x + 2]:
                ok = True
                break
        hit += 1 if ok else 0
        x, y = int(round(cx + 0.5 * r * ca)), int(round(cy + 0.5 * r * sa))
        if 0 <= y < H and 0 <= x < W and rows[y][x] == '1':
            inner += 1
    return hit / float(n), inner / float(n)


def _has_label(trows, W, H, cx, cy, r, rows=None):
    """a grid bubble: its name inside (some drawn pixels in the middle, not none and not a filled disc) and it stands
    free on the paper - nothing but its own grid line in a band around it (circles inside walls / hatch are not bubbles)"""
    k = 0.68 * r
    r0, r1 = (r + 1.8) ** 2, (r + max(3.5, 0.45 * r)) ** 2
    R = int(math.sqrt(r1)) + 1
    n = area = band = ink = 0
    rows = rows or trows                                   # the band is checked in the map the circle was found in too
    for y in range(int(cy) - R, int(cy) + R + 2):
        if not 0 <= y < H:
            continue
        row = trows[y]
        row2 = rows[y]
        for x in range(int(cx) - R, int(cx) + R + 2):
            if not 0 <= x < W:
                continue
            d = (x - cx) ** 2 + (y - cy) ** 2
            if d <= k * k:
                area += 1
                if row[x] == '1':
                    n += 1
            elif r0 <= d <= r1:
                band += 1
                if row[x] == '1' or row2[x] == '1':
                    ink += 1
    return area > 0 and 0.02 * area <= n <= 0.55 * area and ink <= 0.12 * max(band, 1)


def _centre(rows, W, H, cx, cy, r):
    """centre of a found circle to a part of a pixel: middle of the drawn pixels of its ring"""
    sx = sy = n = 0
    r0, r1 = (r - 1.6) ** 2, (r + 1.6) ** 2
    for y in range(max(0, int(cy - r - 2)), min(H, int(cy + r + 3))):
        row = rows[y]
        for x in range(max(0, int(cx - r - 2)), min(W, int(cx + r + 3))):
            if row[x] == '1' and r0 <= (x - cx) ** 2 + (y - cy) ** 2 <= r1:
                sx += x
                sy += y
                n += 1
    return (sx / float(n), sy / float(n)) if n >= 8 else (cx, cy)


def _bubble(rows, W, H, x, e, d, G, rmin, rmax):
    """circle on the axis column x just past the line end e (d = -1 up / +1 down) -> (cx, cy, r) or None"""
    xi = int(round(x))
    y0 = int(min(e - d * 2 * rmax, e + d * (G + 2 * rmax)))
    y1 = int(max(e - d * 2 * rmax, e + d * (G + 2 * rmax)))
    y0, y1 = max(0, y0), min(H - 1, y1)
    col = ''.join('1' if '1' in rows[y][max(0, xi - 1):xi + 2] else '0' for y in range(y0, y1 + 1))
    pts = []
    for m in RUN1.finditer(col):
        a, b = m.start() + y0, m.end() - 1 + y0
        if b - a <= 4:
            pts.append((a + b) / 2.0)
        else:
            pts += [a + 0.5, b - 0.5]
    best = None
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            r = (pts[j] - pts[i]) / 2.0
            if r < rmin or r > rmax:
                continue
            cy = (pts[i] + pts[j]) / 2.0
            near = cy - d * r                              # the side of the circle towards the line
            if d * (near - e) > G + 2 or d * (near - e) < -2 * rmax:
                continue
            for dx in (0.0, -1.0, 1.0):
                ring, inner = _ring(rows, W, H, x + dx, cy, r)
                if ring >= 0.82 and inner <= 0.6:
                    cand = (ring + 0.002 * r, x + dx, cy, r)
                    if best is None or cand > best:
                        best = cand
    return (best[1], best[2], best[3]) if best else None


def _axis_lines(rows, side=2, min_share=0.35, need_cover=0.3):
    """long thin vertical lines of a picture -> [{'c': x, 'a': top, 'b': bottom, 'ink': n}]  (dashed lines too)"""
    H = len(rows)
    W = len(rows[0]) if rows else 0
    if H < 20 or W < 20:
        return []
    cols = [''.join(c) for c in zip(*rows)]
    v = _ints(cols)
    thin = [0] * W
    for x in range(W):
        a = v[x - side] if x - side >= 0 else 0
        b = v[x + side] if x + side < W else 0
        thin[x] = v[x] & ~(a | b)
    Lmin = min_share * H
    gmax = max(14, int(0.03 * max(W, H)))
    cands = []
    for x in range(1, W - 1):
        band = thin[x - 1] | thin[x] | thin[x + 1]
        if not band:
            continue
        s = bin(band)[2:].rstrip('L')
        if s.count('1') < need_cover * Lmin:
            continue
        s = s.zfill(H)
        chains = []
        for m in RUN1.finditer(s):
            a, b = m.start(), m.end() - 1
            if chains and a - chains[-1][1] <= gmax:
                chains[-1][1] = b
                chains[-1][2] += b - a + 1
            else:
                chains.append([a, b, b - a + 1])
        chains = [c for c in chains if c[1] - c[0] + 1 >= 0.08 * H and c[2] >= need_cover * (c[1] - c[0] + 1)]
        if not chains:
            continue
        a, b = chains[0][0], chains[-1][1]
        ink = sum(c[2] for c in chains)
        if b - a + 1 >= Lmin and ink >= need_cover * (b - a + 1):
            cands.append((x, a, b, ink))
    out = []
    i = 0
    while i < len(cands):
        j = i
        while j + 1 < len(cands) and cands[j + 1][0] - cands[j][0] <= 1:
            j += 1
        grp = cands[i:j + 1]
        x, a, b, ink = max(grp, key=lambda c: c[3])
        if grp[-1][0] - grp[0][0] <= 2 * side + 3:          # a band wider than a line = hatch / fill edge
            wsum = sum(bin(thin[c[0]]).count('1') for c in grp) or 1
            cx = sum(c[0] * bin(thin[c[0]]).count('1') for c in grp) / float(wsum)
            out.append({'c': cx, 'a': a, 'b': b, 'ink': ink})
        i = j + 1
    return out


def image_grids(rows, need_bubble=True, trows=None):
    """-> (V grids, H grids, notes).  grid = {'o', 'c' (px across), 'a', 'b' (px ends), 'bub': [circle at a, circle at b]}
    circle = (x, y, r) in px.  V sorted left -> right, H sorted top -> bottom."""
    H = len(rows)
    W = len(rows[0]) if rows else 0
    big = max(W, H)
    side = 2 if big <= 1500 else 3
    G = max(14, int(0.03 * big))
    rmin, rmax = max(5.0, 0.005 * big), max(12.0, 0.045 * big)
    res = {}
    notes = []
    trows = trows or rows                                  # the map the bubble text is looked for in
    for o in ('V', 'H'):
        rr = rows if o == 'V' else [''.join(c) for c in zip(*rows)]
        h, w = len(rr), len(rr[0])
        found = []
        for l in _axis_lines(rr, side):
            ba = _bubble(rr, w, h, l['c'], l['a'], -1, G, rmin, rmax)
            bb = _bubble(rr, w, h, l['c'], l['b'], 1, G, rmin, rmax)
            g = {'o': o, 'c': l['c'], 'a': float(l['a']), 'b': float(l['b']), 'bub': [None, None], 'ink': l['ink']}
            if ba:
                g['a'] = ba[1] + ba[2]                     # the line ends on the circle
            if bb:
                g['b'] = bb[1] - bb[2]
            if o == 'V':
                g['bub'] = [ba, bb]
            else:                                          # back to picture directions: (x, y, r)
                g['bub'] = [(ba[1], ba[0], ba[2]) if ba else None, (bb[1], bb[0], bb[2]) if bb else None]
            g['bub'] = [c if (c and _has_label(trows, W, H, c[0], c[1], c[2], rows)) else None for c in g['bub']]
            found.append(g)
        res[o] = found
    with_b = [g for o in 'VH' for g in res[o] if g['bub'][0] or g['bub'][1]]
    if with_b:
        rs = sorted(c[2] for g in with_b for c in g['bub'] if c)
        rmed = rs[len(rs) // 2]
        for o in 'VH':
            k = 1 if o == 'V' else 0                       # bubbles of one side stand in a row: their y (V) / x (H)
            rr = rows if o == 'V' else None
            for g in res[o]:
                g['bub'] = [c if (c and 0.75 * rmed <= c[2] <= 1.35 * rmed) else None for c in g['bub']]
            for e in (0, 1):
                have = [g['bub'][e] for g in res[o] if g['bub'][e]]
                if len(have) >= 3:
                    ok = [c for c in have if sum(1 for d in have if abs(d[k] - c[k]) <= 1.5 * rmed) >= 2]
                    if 2 * len(ok) >= len(have):
                        for g in res[o]:
                            if g['bub'][e] and g['bub'][e] not in ok:
                                g['bub'][e] = None
                        have = ok
                # a line cut short by a dark room / text: look for its bubble in the row of the other bubbles
                rowsk = sorted(set(int(round(c[k])) for c in have))
                for g in res[o]:
                    if g['bub'][e] or not (g['bub'][1 - e] or len(have) >= 2):
                        continue
                    best = None
                    for pos in rowsk:
                        for dr in (0.0, -0.5, 0.5, -1.0, 1.0):
                            for dc in (0.0, -1.0, 1.0):
                                for dp in (0.0, -1.0, 1.0):
                                    cx, cy = (g['c'] + dc, pos + dp) if o == 'V' else (pos + dp, g['c'] + dc)
                                    ring, inner = _ring(rows, W, H, cx, cy, rmed + dr)
                                    if ring >= 0.82 and inner <= 0.6 and (best is None or ring > best[0]) and \
                                            _has_label(trows, W, H, cx, cy, rmed + dr, rows):
                                        best = (ring, (cx, cy, rmed + dr))
                    if best:
                        c = best[1]
                        g['bub'][e] = c
                        if e == 0:
                            g['a'] = min(g['a'], c[k] + c[2])
                        else:
                            g['b'] = max(g['b'], c[k] - c[2])
        for o in 'VH':                                     # bubbles in the row of the others whose line is hidden by a wall
            k = 1 if o == 'V' else 0
            size = W if o == 'V' else H
            pt = (lambda t, pos: (t, pos)) if o == 'V' else (lambda t, pos: (pos, t))
            extra = []
            for e in (0, 1):
                have = [g['bub'][e] for g in res[o] if g['bub'][e]]
                if len(have) < 2:
                    continue
                d = 1 if e == 0 else -1                    # from the bubble towards the plan
                for pos in sorted(set(int(round(c[k])) for c in have)):
                    hits = []
                    for t in range(int(rmed) + 1, size - int(rmed) - 1):
                        if any(abs(g['c'] - t) <= rmed for g in res[o]):
                            continue
                        cx, cy = pt(t, pos)
                        ok = True
                        for ax, ay in ((rmed, 0), (-rmed, 0), (0, rmed), (0, -rmed)):
                            x, y = int(round(cx + ax)), int(round(cy + ay))
                            if not any(0 <= yy < H and '1' in rows[yy][max(0, x - 1):x + 2] for yy in (y - 1, y, y + 1)):
                                ok = False
                                break
                        if not ok:
                            continue
                        ring, inner = _ring(rows, W, H, cx, cy, rmed)
                        if ring >= 0.85 and inner <= 0.6 and _has_label(trows, W, H, cx, cy, rmed, rows):
                            hits.append((ring, t))
                    hits.sort(reverse=True)
                    taken = []
                    for ring, t in hits:
                        if any(abs(t - u) <= 2 * rmed for u in taken):
                            continue
                        taken.append(t)
                        cx, cy = pt(t, pos)
                        m = _centre(rows, W, H, cx, cy, rmed)
                        tc = m[0] if o == 'V' else m[1]
                        n_ink = 0                          # a line must leave the bubble towards the plan
                        L = int(max(6, rmed))
                        for i in range(L):
                            x, y = pt(int(round(tc)), int(round(pos + d * (rmed + 2 + i))))
                            if 0 <= y < H and 0 <= x < W:
                                if o == 'V' and '1' in rows[y][max(0, x - 1):x + 2]:
                                    n_ink += 1
                                elif o == 'H' and any(0 <= yy < H and rows[yy][x] == '1' for yy in (y - 1, y, y + 1)):
                                    n_ink += 1
                        if n_ink >= 0.6 * L:
                            extra.append((e, tc, (m[0], m[1], rmed)))
            if len(set(int(round(x[1])) for x in extra)) > len(res[o]):
                extra = []                                 # more hidden than seen: not a grid pattern
            for e, tc, c in extra:
                g = next((x for x in res[o] if x.get('weak') and abs(x['c'] - tc) <= 2.0), None)
                others = [x for x in res[o] if not x.get('weak')]
                if g is None:
                    aa = sorted(x['a'] for x in others)[len(others) // 2]
                    bb = sorted(x['b'] for x in others)[len(others) // 2]
                    g = {'o': o, 'c': tc, 'a': aa, 'b': bb, 'bub': [None, None], 'ink': 0, 'weak': True}
                    res[o].append(g)
                g['bub'][e] = c
                if e == 0:
                    g['a'] = c[k] + c[2]
                else:
                    g['b'] = c[k] - c[2]
            nweak = sum(1 for x in res[o] if x.get('weak'))
            if nweak:
                notes.append('{0} {1} grids were found from their bubble only (the line is hidden by a wall) - CHECK'.format(
                    nweak, 'vertical' if o == 'V' else 'horizontal'))
        for o in 'VH':                                     # the grid line runs through the middle of its bubbles
            k = 0 if o == 'V' else 1
            for g in res[o]:
                cs = []
                for e in (0, 1):
                    c = g['bub'][e]
                    if c:
                        m = _centre(rows, W, H, c[0], c[1], c[2])
                        g['bub'][e] = (m[0], m[1], c[2])
                        cs.append(m[k])
                if cs and max(cs) - min(cs) <= 2.0 and abs(sum(cs) / len(cs) - g['c']) <= 3.0:
                    g['c'] = sum(cs) / len(cs)
        for o in 'VH':
            keep = [g for g in res[o] if g['bub'][0] or g['bub'][1]]
            dropped = len(res[o]) - len(keep)
            if dropped:
                notes.append('{0} long {1} lines without a bubble were not taken as grids'.format(
                    dropped, 'vertical' if o == 'V' else 'horizontal'))
            res[o] = keep
    elif not need_bubble:
        notes.append('No grid bubbles (circles) found: every long thin line is taken as a grid - CHECK')
    else:
        res = {'V': [], 'H': []}
    if with_b:                                             # a grid system: bubbles of one side stand in a row
        rs = sorted(c[2] for o in 'VH' for g in res[o] for c in g['bub'] if c)
        rm = rs[len(rs) // 2] if rs else 0.0
        good = {}
        for o in 'VH':
            k = 1 if o == 'V' else 0
            good[o] = False
            for e in (0, 1):
                have = [g['bub'][e][k] for g in res[o] if g['bub'][e]]
                if any(sum(1 for u in have if abs(u - t) <= 1.5 * rm) >= 2 for t in have):
                    good[o] = True
        for o, other in (('V', 'H'), ('H', 'V')):
            if not good[o] and not (len(res[o]) == 1 and good[other]):
                if res[o]:
                    notes.append('{0} {1} line(s) ending in a lone circle were not taken as grids'.format(
                        len(res[o]), 'vertical' if o == 'V' else 'horizontal'))
                res[o] = []
    for o in 'VH':
        res[o].sort(key=lambda g: g['c'])
        keep = []
        for g in res[o]:                                   # the same line found twice
            if keep and g['c'] - keep[-1]['c'] < 4:
                if g['ink'] > keep[-1]['ink']:
                    keep[-1] = g
            else:
                keep.append(g)
        res[o] = keep
    return res['V'], res['H'], notes


PS_LABELS = r'''param([string]$path, [string]$boxes, [string]$heights = '40,64', [string]$left = 'GRID', [string]$right = 'END')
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
foreach ($l in [IO.File]::ReadAllLines($boxes)) { $p = $l.Split('|'); if ($p.Length -ge 4) { $items += ,@([int]$p[0], [double]$p[1], [double]$p[2], [double]$p[3]) } }
$v = 0
foreach ($hs in $heights.Split(',')) {
  $th = [int]$hs
  $rowH = [int]($th * 1.9); $perSheet = [Math]::Max(1, [int](5000 / $rowH))
  for ($s0 = 0; $s0 -lt $items.Count; $s0 += $perSheet) {
    $n = [Math]::Min($perSheet, $items.Count - $s0)
    $SW = [int]($th * 14); $SH = $rowH * $n + $th
    $sheet = New-Object System.Drawing.Bitmap $SW, $SH
    $g = [System.Drawing.Graphics]::FromImage($sheet); $g.Clear([System.Drawing.Color]::White)
    $g.InterpolationMode = 'HighQualityBicubic'; $g.PixelOffsetMode = 'Half'; $g.TextRenderingHint = 'AntiAlias'; $g.SmoothingMode = 'AntiAlias'
    $font = New-Object System.Drawing.Font('Arial', [single]($th * 0.62), [System.Drawing.FontStyle]::Regular, [System.Drawing.GraphicsUnit]::Pixel)
    $rowsY = @()
    for ($k = 0; $k -lt $n; $k++) {
      $it = $items[$s0 + $k]; $cx = $it[1]; $cy = $it[2]; $r = $it[3]
      $y = [int]($th * 0.5 + $k * $rowH)
      $z = $th / (2.0 * $r)
      $g.DrawString($left, $font, [System.Drawing.Brushes]::Black, [single]($th * 0.4), [single]($y + $th * 0.16))
      $x = [single]($th * 3.6)
      $dst = New-Object System.Drawing.RectangleF $x, $y, $th, $th
      $srcR = New-Object System.Drawing.RectangleF ([single]($cx - $r)), ([single]($cy - $r)), ([single](2 * $r)), ([single](2 * $r))
      $g.DrawImage($src, $dst, $srcR, [System.Drawing.GraphicsUnit]::Pixel)
      $gp = New-Object System.Drawing.Drawing2D.GraphicsPath
      $gp.AddRectangle((New-Object System.Drawing.RectangleF ($x - 2), ($y - 2), ($th + 4), ($th + 4)))
      $k2 = 0.84 * $th / 2
      $gp.AddEllipse([single]($x + $th / 2 - $k2), [single]($y + $th / 2 - $k2), [single](2 * $k2), [single](2 * $k2))
      $g.FillPath([System.Drawing.Brushes]::White, $gp); $gp.Dispose()
      $g.DrawString($right, $font, [System.Drawing.Brushes]::Black, [single]($th * 5.4), [single]($y + $th * 0.16))
      $rowsY += ,@($it[0], $y)
    }
    $g.Dispose()
    $tmp = [IO.Path]::Combine($env:TEMP, ('B22_labels_{0}_{1}.png' -f $v, $s0))
    $sheet.Save($tmp, [System.Drawing.Imaging.ImageFormat]::Png); $sheet.Dispose()
    $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($tmp)) ([Windows.Storage.StorageFile])
    $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $dec = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bmp = Await ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $res = Await ($eng.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
    $stream.Dispose()
    foreach ($l in $res.Lines) { foreach ($w in $l.Words) {
      $rc = $w.BoundingRect; $wx = $rc.X + $rc.Width / 2; $wy = $rc.Y + $rc.Height / 2
      if ($wx -lt $th * 3.3 -or $wx -gt $th * 4.9) { continue }
      foreach ($ry in $rowsY) { if ($wy -ge $ry[1] - $th * 0.2 -and $wy -le $ry[1] + $th * 1.2) { "T|{0}|{1}|{2}|{3}" -f $ry[0], $v, [int]$rc.X, $w.Text; break } }
    } }
  }
  $v++
}
$src.Dispose()
'DONE'
'''


def ocr_labels(path, circles, C=None):
    """circles [(x, y, r)] in picture px -> {index: [text read, ...]}: each bubble is read 4 times (2 sizes, between
    2 pairs of printed words) - the same text twice = sure"""
    res = {}
    if not circles:
        return res
    C = C or load_b14()
    tmp = C['_tmpdir']()
    ps = os.path.join(tmp, 'b22_labels.ps1')
    with open(ps, 'w') as f:
        f.write(PS_LABELS)
    lst = os.path.join(tmp, 'b22_labels.txt')
    with open(lst, 'w') as f:
        for i, c in enumerate(circles):
            f.write('{0}|{1:.2f}|{2:.2f}|{3:.2f}\n'.format(i, c[0], c[1], c[2]))
    for left, right in (('GRID', 'END'), ('No', 'ok')):
        try:
            o, e = C['_ps'](['-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ps, path, lst, '40,64', left, right])
            if 'DONE' not in o:
                log('label ocr: ' + (e.strip().splitlines() or [o.strip()[:200]])[-1][:300])
            got = {}
            for l in o.splitlines():
                q = l.strip().split('|', 4)
                if len(q) == 5 and q[0] == 'T':
                    got.setdefault((int(q[1]), int(q[2])), []).append((int(q[3]), q[4]))
            for (i, v), ws in got.items():
                res.setdefault(i, []).append(''.join(t for x, t in sorted(ws)))
        except Exception as ex:
            log('label ocr: ' + str(ex))
    return res


def label_boxes(grids, f=1.0):
    """cut-outs for the text reader: the inside of every bubble -> (boxes in picture px, [(grid, end)])"""
    boxes, owner = [], []
    for g in grids:
        for e in (0, 1):
            c = g['bub'][e]
            if c:
                k = 0.74 * c[2]
                boxes.append(((c[0] - k) / f, (c[1] - k) / f, 2 * k / f + 1, 2 * k / f + 1, 0))
                owner.append((g, e))
    return boxes, owner


def set_labels(owner, texts, boxes, min_text=5.0):
    """texts {box index: [text at each size]} -> g['label'], g['sure'] (the 2 sizes, or the 2 ends, agree)"""
    per = {}
    for i, (g, e) in enumerate(owner):
        tx = [clean_label(t) for t in (texts.get(i) or []) if t]
        tx = [t for t in tx if t]
        per.setdefault(id(g), [g, []])[1].append(tx)
    for g, lst in per.values():
        allr = [t for tx in lst for t in tx]
        g['label'], g['sure'] = '', False
        if not allr:
            continue
        cnt = {}
        for t in allr:
            cnt[t] = cnt.get(t, 0) + 1
        t, n = max(cnt.items(), key=lambda kv: (kv[1], len(kv[0])))
        g['label'] = t
        g['sure'] = n >= 2
    return owner


def axis_mm(gs, s, dims, o, typed=None):
    """positions of parallel grids in mm from the first one.  Spacing = the dimension written between two grids when it
    was read for sure; else picture px x scale, set equal to a known spacing when within 1.2 px, else rounded.
    -> (positions, [(mm, how)])"""
    step = 5.0 if s < 5 else (10.0 if s < 12 else (25.0 if s < 30 else 50.0))
    known = [float(typed)] if typed else []
    pairs = []
    for g0, g1 in zip(gs, gs[1:]):
        exact = None
        for d in dims or []:
            if d.get('o') != o or not d.get('ok') or not d.get('mm'):
                continue
            if abs(d['a'] - g0['c']) <= 3.0 and abs(d['b'] - g1['c']) <= 3.0:
                if abs(d['mm'] - (g1['c'] - g0['c']) * s) <= max(0.03 * d['mm'], 1.5 * s):
                    exact = float(d['mm'])
                    break
        pairs.append(exact)
        if exact:
            known.append(exact)
    pos, how = [0.0], []
    for (g0, g1), exact in zip(zip(gs, gs[1:]), pairs):
        raw = (g1['c'] - g0['c']) * s
        if exact:
            mm, h = exact, 'dimension'
        else:
            near = [k for k in known if abs(k - raw) <= 1.2 * s]
            if near:
                mm, h = min(near, key=lambda k: abs(k - raw)), 'equal'
            else:
                mm, h = round(raw / step) * step, 'measured'
        pos.append(pos[-1] + mm)
        how.append((mm, h))
    return pos, how


def parse_scale(text):
    """'AUTO' | '8850' / 'SPACING 8850' (first two grids) | '1:100' (PDF) | 'PX 93.5' (mm per picture px)"""
    t = str(text or '').strip().upper().replace('MM', '').replace(',', '.')
    if t in ('', 'AUTO', 'DIMS', 'DIMENSIONS'):
        return 'AUTO', None
    m = re.match(r'^1\s*:\s*([\d.]+)$', t)
    if m:
        return 'SCALE', float(m.group(1))
    m = re.match(r'^PX\s*([\d.]+)$', t)
    if m:
        return 'PX', float(m.group(1))
    m = re.match(r'^(?:SPACING|GRID|DIM)?\s*([\d.]+)$', t)
    if m and float(m.group(1)) > 0:
        return 'SPACING', float(m.group(1))
    raise Exception('Scale "{0}" not understood. Use AUTO, a grid spacing in mm (8850), 1:100 (PDF) or PX 93.5'.format(text))


# ------------------------------------------------------------------ CAD: grid lines + bubbles (pure Python, mm)
GRID_WORDS = ('GRID', 'AXIS', 'AXES', 'A-AX', '_AX', 'AX-', 'GRD', 'COLUMN LINE', 'C-LINE', 'CENTER', 'CENTRE', 'CLINE')
SKIP = ('HATCH', 'TEXT', 'DIM', 'ANNO', 'TITLE', 'DEFPOINTS', 'VIEWPORT', 'LEGEND', 'NPLT', 'BOUNDARY', 'PLOT', 'TTLB')


def _ang(s):
    (x0, y0), (x1, y1) = s
    return math.degrees(math.atan2(y1 - y0, x1 - x0)) % 180.0


def merge_lines(segs, ang_tol=0.5, off_tol=30.0, gap=2500.0):
    """collinear pieces (dashed / phantom lines) -> one line each: [(p, q)]"""
    groups = {}
    for s in segs:
        a = _ang(s)
        t = math.radians(a)
        d = (math.cos(t), math.sin(t))
        n = (-d[1], d[0])
        off = s[0][0] * n[0] + s[0][1] * n[1]
        t0 = s[0][0] * d[0] + s[0][1] * d[1]
        t1 = s[1][0] * d[0] + s[1][1] * d[1]
        hit = None
        ka = int(round(a / ang_tol))
        for kk in (ka - 1, ka, ka + 1, ka - int(round(180.0 / ang_tol)), ka + int(round(180.0 / ang_tol))):
            for g in groups.get(kk, []):
                da = abs(g['a'] - a) % 180.0
                if min(da, 180.0 - da) <= ang_tol:
                    off2 = s[0][0] * g['n'][0] + s[0][1] * g['n'][1]
                    if abs(off2 - g['off']) <= off_tol:
                        hit = g
                        break
            if hit:
                break
        if hit:
            u0 = s[0][0] * hit['d'][0] + s[0][1] * hit['d'][1]
            u1 = s[1][0] * hit['d'][0] + s[1][1] * hit['d'][1]
            hit['iv'].append((min(u0, u1), max(u0, u1)))
        else:
            groups.setdefault(ka, []).append({'a': a, 'd': d, 'n': n, 'off': off, 'iv': [(min(t0, t1), max(t0, t1))]})
    out = []
    for lst in groups.values():
        for g in lst:
            iv = sorted(g['iv'])
            runs = [list(iv[0])]
            for a, b in iv[1:]:
                if a <= runs[-1][1] + gap:
                    runs[-1][1] = max(runs[-1][1], b)
                else:
                    runs.append([a, b])
            d, n, off = g['d'], g['n'], g['off']
            for a, b in runs:
                out.append(((d[0] * a + n[0] * off, d[1] * a + n[1] * off), (d[0] * b + n[0] * off, d[1] * b + n[1] * off)))
    return out


def bubble_at(line, circles):
    """circles at the ends of a line: {end index: circle} - centre on the line's extension, touching the end"""
    (x0, y0), (x1, y1) = line
    L = math.hypot(x1 - x0, y1 - y0)
    d = ((x1 - x0) / L, (y1 - y0) / L)
    res = {}
    for c in circles:
        cx, cy, r = c[0], c[1], c[2]
        t = (cx - x0) * d[0] + (cy - y0) * d[1]
        perp = abs(-(cx - x0) * d[1] + (cy - y0) * d[0])
        if perp > 0.3 * r:
            continue
        if -2.5 * r <= t <= 0.5 * r:
            res[0] = (cx, cy, r)
        elif L - 0.5 * r <= t <= L + 2.5 * r:
            res[1] = (cx, cy, r)
    return res


def merge_arcs(arcs, tol=30.0):
    """pieces of one dashed arc -> one arc: [(cx, cy, r, a0, a1)] angles in radians, a1 > a0, counter-clockwise"""
    groups = []
    for cx, cy, r, a0, a1 in arcs:
        for g in groups:
            if abs(g[0] - cx) <= tol and abs(g[1] - cy) <= tol and abs(g[2] - r) <= tol:
                g[3].append((a0, a1))
                break
        else:
            groups.append([cx, cy, r, [(a0, a1)]])
    out = []
    for cx, cy, r, iv in groups:
        ref = iv[0][0]
        norm = []
        for a0, a1 in iv:
            sweep = (a1 - a0) % (2 * math.pi)
            s = (a0 - ref + math.pi) % (2 * math.pi) - math.pi
            norm.append((s, s + sweep))
        lo, hi = min(a for a, b in norm), max(b for a, b in norm)
        if hi - lo < 1.95 * math.pi:
            out.append((cx, cy, r, ref + lo, ref + hi))
    return out


def cad_grids(layers, arcs, circles, layer_text='AUTO'):
    """layers {name: [((x, y), (x, y))]}, arcs {name: [(cx, cy, r, a0, a1)]}, circles [(x, y, r)]  (mm)
    -> (grids, how, layers used).  grid = {'kind': 'line' / 'arc', 'p', 'q' [, 'arc'], 'bub': {end: circle}}"""
    names = sorted(set(list(layers) + list(arcs)))
    t = str(layer_text or '').strip()
    auto = t.upper() in ('', 'AUTO', '*', 'ALL')
    if auto:
        use = [n for n in names if any(k in n.upper() for k in GRID_WORDS) and not any(k in n.upper() for k in ('IDEN', 'TEXT', 'BUBB'))]
        use = use or [n for n in names if any(k in n.upper() for k in GRID_WORDS)]
        how, need_b = 'grid layers', False
        if not use:
            use = [n for n in names if not any(k in n.upper() for k in SKIP)]
            how, need_b = 'all layers (long line ending in a bubble)', True
    else:
        keys = [k.strip().upper() for k in re.split(r'[,;]', t) if k.strip()]
        use = [n for n in names if any(k in n.upper() for k in keys)]
        how, need_b = 'chosen layers', False
        if not use:
            raise Exception('No CAD layer matching "{0}". Layers: {1}'.format(t, ', '.join(names)))
    circles = [c for c in circles if 50.0 <= c[2] <= 5000.0]

    def find(use_layers, need):
        segs = [s for n in use_layers for s in layers.get(n, [])]
        ar = [a for n in use_layers for a in arcs.get(n, [])]
        xs = [p[0] for s in segs for p in s] or [0.0]
        ys = [p[1] for s in segs for p in s] or [0.0]
        ext = min(max(xs) - min(xs), max(ys) - min(ys))
        min_len = 3000.0 if need else max(1500.0, 0.2 * ext)
        out = []
        for ln in merge_lines(segs):
            L = math.hypot(ln[1][0] - ln[0][0], ln[1][1] - ln[0][1])
            if L < min_len:
                continue
            b = bubble_at(ln, circles)
            if need and not b:
                continue
            out.append({'kind': 'line', 'p': ln[0], 'q': ln[1], 'bub': b})
        for cx, cy, r, a0, a1 in merge_arcs(ar):
            if r * (a1 - a0) < min_len or r < 1000.0:
                continue
            p = (cx + r * math.cos(a0), cy + r * math.sin(a0))
            q = (cx + r * math.cos(a1), cy + r * math.sin(a1))
            b = {}
            for e, pt in ((0, p), (1, q)):
                for c in circles:
                    if abs(math.hypot(c[0] - pt[0], c[1] - pt[1]) - c[2]) <= 0.6 * c[2] and c[2] < 0.3 * r:
                        b[e] = (c[0], c[1], c[2])
            if need and not b:
                continue
            out.append({'kind': 'arc', 'p': p, 'q': q, 'arc': (cx, cy, r, a0, a1), 'bub': b})
        return out

    grids = find(use, need_b)
    if not grids and not need_b:
        use = [n for n in names if not any(k in n.upper() for k in SKIP)]
        grids = find(use, True)
        how = 'all layers (long line ending in a bubble)'
    return grids, how, use


def split_axes(grids):
    """-> (V, H, other): V = across the main direction sorted left -> right, H sorted top -> bottom, the rest (slanted,
    arcs) sorted left -> right.  Rotated plans: the main direction is the commonest line angle."""
    lines = [g for g in grids if g['kind'] == 'line']
    votes = {}
    for g in lines:
        a = int(round(_ang((g['p'], g['q'])))) % 90
        votes[a] = votes.get(a, 0) + 1
    base = max(votes, key=votes.get) if votes else 0
    if base > 45:
        base -= 90
    c, s = math.cos(math.radians(base)), math.sin(math.radians(base))
    loc = lambda p: (p[0] * c + p[1] * s, -p[0] * s + p[1] * c)
    V, Hh, other = [], [], []
    for g in grids:
        mid = loc(((g['p'][0] + g['q'][0]) / 2.0, (g['p'][1] + g['q'][1]) / 2.0))
        if g['kind'] != 'line':
            other.append((mid[0], g))
            continue
        a = (_ang((g['p'], g['q'])) - base) % 180.0
        if abs(a - 90.0) <= 5.0:
            V.append((mid[0], g))
        elif a <= 5.0 or a >= 175.0:
            Hh.append((-mid[1], g))
        else:
            other.append((mid[0], g))
    key = lambda t: t[0]
    return [g for _, g in sorted(V, key=key)], [g for _, g in sorted(Hh, key=key)], [g for _, g in sorted(other, key=key)]


# ------------------------------------------------------------------ DXF text / circle / line reader (grid bubble names)
def _pairs(path):
    with _open_text(path) as fh:
        while True:
            c = fh.readline()
            if not c:
                return
            v = fh.readline()
            try:
                yield int(c.strip()), v.rstrip('\r\n')
            except ValueError:
                continue


def _clean_mtext(t):
    t = re.sub(r'\\[A-Za-z][^;\\]*;', '', t)              # \fArial|b0;  \H2.5;  \C1; ...
    t = re.sub(r'\\[PpNn~]', ' ', t)
    return t.replace('{', '').replace('}', '').strip()


def read_dxf(path):
    """-> (texts [(x, y, text, height)], circles [(x, y, r)], line ends [(x, y)]) in drawing units; blocks expanded"""
    blocks, ents = {}, []
    state = {'section': None, 'block': None, 'cur': None}

    def flush():
        cur = state['cur']
        if cur is None or cur['t'] == 'BLOCK':
            return
        if state['section'] == 'BLOCKS' and state['block'] is not None:
            blocks[state['block']].append(cur)
        elif state['section'] == 'ENTITIES':
            ents.append(cur)

    it = _pairs(path)
    for code, val in it:
        if code == 0:
            flush()
            state['cur'] = None
            val = val.strip()
            if val == 'SECTION':
                try:
                    c2, v2 = next(it)
                except StopIteration:
                    break
                state['section'] = v2.strip()
                continue
            if val == 'ENDSEC':
                state['section'] = None
                continue
            if state['section'] == 'BLOCKS' and val == 'BLOCK':
                state['cur'] = {'t': 'BLOCK'}
                continue
            if state['section'] == 'BLOCKS' and val == 'ENDBLK':
                state['block'] = None
                continue
            if state['section'] in ('ENTITIES', 'BLOCKS') and val in ('TEXT', 'MTEXT', 'ATTRIB', 'CIRCLE', 'INSERT', 'LINE'):
                state['cur'] = {'t': val, 'x': 0.0, 'y': 0.0, 'txt': '', 'sx': 1.0, 'sy': 1.0, 'rot': 0.0, 'r': 0.0,
                                'b': '', 'h': 0.0}
            continue
        cur = state['cur']
        if cur is None:
            continue
        try:
            if cur['t'] == 'BLOCK':
                if code == 2:
                    state['block'] = val.strip()
                    blocks.setdefault(state['block'], [])
                    state['cur'] = None
                continue
            t = cur['t']
            if code == 10:
                cur['x'] = float(val)
            elif code == 20:
                cur['y'] = float(val)
            elif code == 11 and t in ('TEXT', 'ATTRIB', 'LINE'):
                cur['ax'] = float(val)                    # alignment point (centred text) / line end
            elif code == 21 and t in ('TEXT', 'ATTRIB', 'LINE'):
                cur['ay'] = float(val)
            elif code == 1:
                cur['txt'] += val
            elif code == 3 and t == 'MTEXT':
                cur['txt'] += val
            elif code == 40 and t == 'CIRCLE':
                cur['r'] = float(val)
            elif code == 40 and t in ('TEXT', 'ATTRIB', 'MTEXT'):
                cur['h'] = float(val)
            elif code == 2 and t == 'INSERT':
                cur['b'] = val.strip()
            elif code == 41 and t == 'INSERT':
                cur['sx'] = float(val)
            elif code == 42 and t == 'INSERT':
                cur['sy'] = float(val)
            elif code == 50 and t == 'INSERT':
                cur['rot'] = float(val)
        except ValueError:
            pass
    flush()
    texts, circles, ends = [], [], []

    def pos(e):
        if e['t'] != 'LINE' and 'ax' in e and 'ay' in e and (abs(e['ax']) + abs(e['ay'])) > 0:
            return e['ax'], e['ay']
        return e['x'], e['y']

    def emit(ents_, xf, scale, depth):
        for e in ents_:
            t = e['t']
            if t in ('TEXT', 'MTEXT', 'ATTRIB'):
                s = _clean_mtext(e['txt']) if t == 'MTEXT' else e['txt'].strip()
                if s:
                    x, y = xf(*pos(e))
                    texts.append((x, y, s, e['h'] * scale))
            elif t == 'CIRCLE':
                x, y = xf(e['x'], e['y'])
                circles.append((x, y, e['r'] * scale))
            elif t == 'LINE' and 'ax' in e and 'ay' in e:
                ends.append(xf(e['x'], e['y']))
                ends.append(xf(e['ax'], e['ay']))
            elif t == 'INSERT' and depth < 4 and e['b'] in blocks:
                c, s_ = math.cos(math.radians(e['rot'])), math.sin(math.radians(e['rot']))
                ix, iy, sx, sy = e['x'], e['y'], e['sx'], e['sy']

                def xf2(px, py, xf=xf, c=c, s_=s_, ix=ix, iy=iy, sx=sx, sy=sy):
                    qx, qy = px * sx, py * sy
                    return xf(ix + qx * c - qy * s_, iy + qx * s_ + qy * c)
                emit(blocks[e['b']], xf2, scale * abs(sx), depth + 1)

    emit(ents, lambda x, y: (x, y), 1.0, 0)
    return texts, circles, ends


UNIT_MM = (1.0, 10.0, 1000.0, 25.4, 304.8)


def fit_points(src, dst, angle, ks=UNIT_MM, cell=20.0, limit=300):
    """drawing coordinates -> model mm: rotation = the CAD's angle, scale = one of the drawing units, shift = the one
    that puts most src points on dst points.  -> function f(x, y) with f.k, f.n (points matched) or None"""
    if not src or not dst:
        return None
    ca, sa = math.cos(angle), math.sin(angle)
    src, dst = src[:limit], dst[:limit]
    best = None
    for k in ks:
        votes = {}
        for a in src:
            ax, ay = (a[0] * ca - a[1] * sa) * k, (a[0] * sa + a[1] * ca) * k
            for b in dst:
                key = (int(round((b[0] - ax) / cell)), int(round((b[1] - ay) / cell)))
                votes[key] = votes.get(key, 0) + 1
        (tx, ty), n = max(votes.items(), key=lambda t: t[1])
        if best is None or n > best[0]:
            best = (n, k, tx * cell, ty * cell)
    n, k, tx, ty = best
    if n < max(3, 0.3 * min(len(src), len(dst))):
        return None
    # refine the shift with the matched points
    sx = sy = m = 0.0
    for a in src:
        ax, ay = (a[0] * ca - a[1] * sa) * k, (a[0] * sa + a[1] * ca) * k
        for b in dst:
            if abs(b[0] - ax - tx) <= 1.5 * cell and abs(b[1] - ay - ty) <= 1.5 * cell:
                sx += b[0] - ax
                sy += b[1] - ay
                m += 1
    if m:
        tx, ty = sx / m, sy / m

    def f(x, y):
        return (x * ca - y * sa) * k + tx, (x * sa + y * ca) * k + ty
    f.k, f.n = k, n
    return f


def label_cad(grids, texts):
    """texts [(x, y, text, height)] in model mm: the text in a grid's bubble (or just past a bare line end) = its name"""
    pts = [(x, y, t.strip(), h) for x, y, t, h in texts if 0 < len(t.strip()) <= 6]
    n = 0
    for g in grids:
        g['label'], g['sure'] = '', True
        best = None
        for e in (0, 1):
            c = g['bub'].get(e)
            if c:
                for x, y, t, h in pts:
                    d = math.hypot(x - c[0], y - c[1])
                    if d <= 1.25 * c[2] and (best is None or d < best[0]):
                        best = (d, t)
        if best is None and not g['bub'] and g['kind'] == 'line':
            (x0, y0), (x1, y1) = g['p'], g['q']
            L = math.hypot(x1 - x0, y1 - y0)
            dx, dy = (x1 - x0) / L, (y1 - y0) / L
            for x, y, t, h in pts:
                hh = max(h, 100.0)
                u = (x - x0) * dx + (y - y0) * dy
                perp = abs(-(x - x0) * dy + (y - y0) * dx)
                past = -u if u < 0 else (u - L if u > L else None)
                if past is not None and past <= 5.0 * hh and perp <= 1.5 * hh and (best is None or past < best[0]):
                    best = (past, t)
        if best:
            g['label'] = clean_label(best[1])
            n += 1
    return n


def grid_specs(vs, hs, other):
    """-> list of grids to make: {'name', 'how', 'kind', 'p', 'q', 'arc', 'bub': (end p, end q) or None}"""
    out = []
    for g in list(vs) + list(hs) + list(other):
        b = g.get('bub') or {}
        has = (bool(b.get(0)), bool(b.get(1))) if isinstance(b, dict) else (bool(b[0]), bool(b[1]))
        out.append({'name': g['name'], 'how': g['how'], 'kind': g.get('kind', 'line'), 'p': g['p'], 'q': g['q'],
                    'arc': g.get('arc'), 'bub': has if (has[0] or has[1]) else None, 'read': g.get('read', '')})
    return out


def report_names(specs):
    read = [s['name'] for s in specs if s['how'] == 'read']
    typed = [s['name'] for s in specs if s['how'] == 'typed']
    guess = [s['name'] for s in specs if s['how'] == 'guess']
    out = []
    if read:
        out.append('Names READ from the source ({0}): {1}'.format(len(read), ', '.join(read)))
    if typed:
        out.append('Names you typed ({0}): {1}'.format(len(typed), ', '.join(typed)))
    if guess:
        out.append('Names GUESSED in sequence - CHECK ({0}): {1}'.format(len(guess), ', '.join(guess)))
    return out


# ------------------------------------------------------------------ B14 Plan To 3D engine (picture, PDF, OCR, dimensions)
_B14 = {}


def b14_paths():
    here = os.path.dirname(os.path.abspath(globals().get('__file__') or '.'))
    ext = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'Extensions', 'SD_Tools.extension', 'SD Tools.tab',
                       'Model.panel', 'B14 Plan To 3D.pushbutton', 'b14_core.py')
    return [os.path.join(os.path.dirname(here), 'B14 Plan To 3D.pushbutton', 'b14_core.py'),
            os.path.join(here, 'b14_core.py'), ext, os.environ.get('SD_B14_CORE', '')]


def _open_text(path):
    if str is bytes:                                      # IronPython 2.7
        return open(path, 'r')
    import io
    return io.open(path, 'r', encoding='utf-8', errors='ignore')


def _read_code(path):
    with _open_text(path) as fh:
        return fh.read()


def load_b14():
    """the picture / PDF / OCR / dimension reader of B14 Plan To 3D (one copy of that code for both tools)"""
    if _B14:
        return _B14['ns']
    for p in b14_paths():
        if p and os.path.isfile(p):
            ns = {'__name__': 'b14_core', '__file__': p}
            exec(compile(_read_code(p), p, 'exec'), ns)
            _B14['ns'] = ns
            return ns
    raise Exception('Grids from a picture need the SD Tools button "B14 Plan To 3D" on this PC (b14_core.py not found). '
                    'Grids from CAD work without it.')


def analyse_image(path, page=1, ocr=None):
    """picture / PDF -> {'img', 'W', 'H', 'F', 'V', 'H_', 'dims', 'paper', 'notes'}  (working px)"""
    C = load_b14()
    img, paper, how = C['raster'](path, int(page))
    notes = [how] if how else []
    rows, W, H, orows, F = C['load_ink'](img)
    try:
        dm = C['find_dims'](img, rows, F)
    except Exception as ex:
        log('dims: ' + str(ex))
        dm = {'dims': [], 'sc': None}
    score = lambda r: sum(1 for g in r[0] + r[1] for c in g['bub'] if c)
    best = image_grids(rows)
    for thr in (110, 200):                                # very dark lines only / light grey grid lines too
        if W * H > 1500000 and len(best[0]) + len(best[1]) >= 4:
            break                                          # big picture, grids already found: no second reading
        try:
            b2 = image_grids(C['load_ink'](img, 2600, thr)[0], True, rows)
            if score(b2) > score(best):
                best = b2
        except Exception as ex:
            log('ink {0}: {1}'.format(thr, ex))
    V, Hh, n2 = best
    notes += n2
    boxes, owner = label_boxes(V + Hh, F)
    texts = {}
    if owner:
        try:
            circ = [(g['bub'][e][0] / F, g['bub'][e][1] / F, g['bub'][e][2] / F) for g, e in owner]
            texts = (ocr or ocr_labels)(img, circ)
        except Exception as ex:
            log('ocr: ' + str(ex))
    set_labels(owner, texts, boxes)
    rs = [c[2] for g in V + Hh for c in g['bub'] if c]
    if rs and sorted(rs)[len(rs) // 2] / F < 9:
        for g in V + Hh:
            g['sure'] = False
        notes.append('The bubbles are only {0:.0f} px across in this picture: the text in them is too small to read '
                     'safely - names are checked against the sequence'.format(2 * sorted(rs)[len(rs) // 2] / F))
    return {'img': img, 'W': W, 'H': H, 'F': F, 'V': V, 'H_': Hh, 'dm': dm, 'paper': paper, 'notes': notes}


def image_scale(an, scale_text='AUTO', underlay_s=None):
    """-> (mm per working px, how, typed spacing or None).  Raises when nothing gives the size."""
    mode, val = parse_scale(scale_text)
    sc = (an.get('dm') or {}).get('sc')
    if mode == 'SPACING':
        gs = an['V'] if len(an['V']) >= 2 else an['H_']
        if len(gs) < 2:
            raise Exception('A grid spacing needs two parallel grids in the picture.')
        px = gs[1]['c'] - gs[0]['c']
        same = sorted(b['c'] - a['c'] for lst in (an['V'], an['H_']) for a, b in zip(lst, lst[1:])
                      if abs(b['c'] - a['c'] - px) <= max(2.5, 0.03 * px))
        pxm = same[len(same) // 2] if len(same) % 2 else (same[len(same) // 2 - 1] + same[len(same) // 2]) / 2.0
        return val / pxm, 'spacing {0:g} mm between the first two {1} grids, as typed{2}'.format(
            val, 'vertical' if gs is an['V'] else 'horizontal',
            ' ({0} spacings of that size in the picture, middle one used)'.format(len(same)) if len(same) > 2 else ''), val
    if mode == 'PX':
        return val / an['F'], 'typed: 1 picture px = {0:g} mm'.format(val), None
    if mode == 'SCALE':
        if not an.get('paper'):
            raise Exception('A scale 1:{0:g} only works for a PDF (its paper size is known).'.format(val))
        return an['paper'] * val / an['F'], 'PDF drawn at 1:{0:g}'.format(val), None
    if sc and sc.get('sure'):
        return float(sc['s']), 'dimensions written on the plan ({0} read)'.format(len(sc.get('used') or [])), None
    if underlay_s:
        return underlay_s, 'the size the picture has in this plan', None
    raise Exception('SCALE NEEDED: the dimensions on the picture could not be read for sure. Give the distance between '
                    'the first two grids in mm (e.g. 8850).')


def spacing_hint(an):
    """(grid a, grid b, px, suggested mm or None) for the question 'distance between the first two grids'"""
    gs = an['V'] if len(an['V']) >= 2 else an['H_']
    if len(gs) < 2:
        return None
    o = 'H' if gs is an['V'] else 'V'
    px = gs[1]['c'] - gs[0]['c']
    sc = (an.get('dm') or {}).get('sc')
    mm = None
    if sc:
        for d in sc.get('used') or []:
            if d.get('o') == o and d.get('mm') and abs(d['a'] - gs[0]['c']) <= 3 and abs(d['b'] - gs[1]['c']) <= 3:
                mm = d['mm']
        if mm is None and sc.get('s'):
            mm = round(px * sc['s'] / 50.0) * 50.0
    return gs[0], gs[1], px, mm


def _typed_spacings(text, pos, how):
    """'8850, 8850, 6050' typed by the user replaces the spacings found (blank / missing entries stay)"""
    vals = [x.strip() for x in re.split(r'[,;]', str(text or ''))]
    if not any(vals) or not how:
        return pos, how
    how = list(how)
    for i, v in enumerate(vals[:len(how)]):
        try:
            mm = float(v.lower().replace('mm', ''))
        except Exception:
            continue
        if mm > 0 and abs(mm - how[i][0]) > 1e-6:
            how[i] = (mm, 'typed')
    pos = [0.0]
    for mm, h in how:
        pos.append(pos[-1] + mm)
    return pos, how


def spacing_text(an):
    """the spacings found, as the text the user can correct: (across 'a, b, c', up-down 'a, b, c')"""
    lay = an.get('layout') or ([], [])
    return ', '.join('{0:g}'.format(mm) for mm, h in lay[0]), ', '.join('{0:g}'.format(mm) for mm, h in lay[1])


def image_layout(an, s, typed=None, anchor=None, sp_v='', sp_h=''):
    """grids of the picture in model mm.  anchor = (x of the first vertical grid, y of the lowest horizontal grid) or
    None = that crossing sits on the project origin.  -> (V, H, lines for the report)"""
    V, Hh = an['V'], an['H_']
    dims = [d for d in ((an.get('dm') or {}).get('sc') or {}).get('used', [])] if (an.get('dm') or {}).get('sc') else []
    ax, ay = anchor or (0.0, 0.0)
    px_x0 = V[0]['c'] if V else 0.0
    px_y0 = Hh[-1]['c'] if Hh else float(an['H'])
    xs, hx = axis_mm(V, s, dims, 'H', typed) if V else ([], [])
    ys, hy = axis_mm(Hh, s, dims, 'V', typed) if Hh else ([], [])
    xs, hx = _typed_spacings(sp_v, xs, hx)
    ys, hy = _typed_spacings(sp_h, ys, hy)
    an['layout'] = (hx, hy)
    X = lambda px: ax + (px - px_x0) * s
    Y = lambda px: ay + (px_y0 - px) * s
    for g, x in zip(V, xs):
        g['kind'] = 'line'
        g['p'], g['q'] = (ax + x, Y(g['a'])), (ax + x, Y(g['b']))
    total = ys[-1] if ys else 0.0
    for g, y in zip(Hh, ys):
        g['kind'] = 'line'
        g['p'], g['q'] = (X(g['a']), ay + total - y), (X(g['b']), ay + total - y)
    rep = []
    for gs, how, word in ((V, hx, 'Across'), (Hh, hy, 'Up-down')):
        if how:
            rep.append('{0}: '.format(word) + ', '.join('{0}-{1} {2:g}{3}'.format(
                a.get('name', '?'), b.get('name', '?'), mm, {'dimension': '', 'measured': '~', 'typed': ' (typed)'}.get(h, '='))
                for (a, b), (mm, h) in zip(zip(gs, gs[1:]), how)))
    n_meas = sum(1 for mm, h in hx + hy if h == 'measured')
    n_dim = sum(1 for mm, h in hx + hy if h == 'dimension')
    n_typ = sum(1 for mm, h in hx + hy if h == 'typed')
    if hx or hy:
        rep.append('Spacings (mm): {0} from a written dimension, {1} equal to a known spacing (=), {2} typed, {3} measured '
                   'on the picture (~, 1 px = {4:.0f} mm){5}'.format(
                       n_dim, len(hx) + len(hy) - n_dim - n_meas - n_typ, n_typ, n_meas, s,
                       ' - CHECK the ~ ones against the drawing' if n_meas else ''))
    return V, Hh, rep


# ------------------------------------------------------------------ Revit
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


def in_tx(doc, name, fn):
    t = Transaction(doc, name)
    t.Start()
    try:
        r = fn()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    t.Commit()
    return r


def cad_name(doc, cad):
    try:
        if cad.Category is not None:
            return cad.Category.Name
    except Exception:
        pass
    return 'CAD'


def cads_in(doc, view):
    out = []
    try:
        out = [c for c in FilteredElementCollector(doc, view.Id).OfClass(ImportInstance)]
    except Exception:
        pass
    return out


def pick_cad(doc, uidoc, view, name_part=''):
    cads = cads_in(doc, view)
    if name_part:
        m = [c for c in cads if name_part.lower() in cad_name(doc, c).lower()]
        if not m:
            raise Exception('No CAD in this plan whose name contains "{0}". CADs here: {1}'.format(
                name_part, ', '.join(cad_name(doc, c) for c in cads) or 'none'))
        return m[0]
    try:
        for eid in uidoc.Selection.GetElementIds():
            e = doc.GetElement(eid)
            if e is not None and tname_of(e) == 'ImportInstance':
                return e
    except Exception:
        pass
    if not cads:
        raise Exception('No linked / imported CAD in the plan "{0}".'.format(view.Name))
    return cads[0]


def _layer(doc, g, inherited):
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


def read_cad(doc, cad):
    """-> (layers {name: [segments]}, arcs {name: [(cx, cy, r, a0, a1)]}, circles [(x, y, r)]) in model mm"""
    opt = Options()
    opt.ComputeReferences = False
    try:
        if cad.ViewSpecific:
            opt.View = doc.GetElement(cad.OwnerViewId)
    except Exception:
        pass
    layers, arcs, circles = {}, {}, []
    mm = lambda p: (p.X / MMF, p.Y / MMF)

    def add(ln, ps):
        for i in range(len(ps) - 1):
            if abs(ps[i][0] - ps[i + 1][0]) + abs(ps[i][1] - ps[i + 1][1]) > 1e-6:
                layers.setdefault(ln, []).append((ps[i], ps[i + 1]))

    def walk(geom, inherited):
        for g in geom:
            ln = _layer(doc, g, inherited)
            tn = tname_of(g)
            if tn == 'GeometryInstance':
                walk(g.GetInstanceGeometry(), ln)
            elif tn == 'Arc':
                c = g.Center
                if (not g.IsBound) or abs(g.Length - 2 * math.pi * g.Radius) < 1e-3:
                    circles.append((c.X / MMF, c.Y / MMF, g.Radius / MMF))
                else:
                    p0, p1, pm = g.GetEndPoint(0), g.GetEndPoint(1), g.Evaluate(0.5, True)
                    a0 = math.atan2(p0.Y - c.Y, p0.X - c.X)
                    am = math.atan2(pm.Y - c.Y, pm.X - c.X)
                    a1 = math.atan2(p1.Y - c.Y, p1.X - c.X)
                    if (am - a0) % (2 * math.pi) > (a1 - a0) % (2 * math.pi):
                        a0, a1 = a1, a0                    # clockwise in the model: store counter-clockwise
                    arcs.setdefault(ln, []).append((c.X / MMF, c.Y / MMF, g.Radius / MMF, a0,
                                                    a0 + (a1 - a0) % (2 * math.pi)))
            elif tn == 'Line':
                if g.IsBound:
                    add(ln, [mm(g.GetEndPoint(0)), mm(g.GetEndPoint(1))])
            elif tn == 'PolyLine':
                add(ln, [mm(p) for p in g.GetCoordinates()])
    top = cad.get_Geometry(opt)
    if top is not None:
        for g in top:
            if tname_of(g) == 'GeometryInstance':
                walk(g.GetInstanceGeometry(), None)
    return layers, arcs, circles


def cad_path(doc, cad):
    try:
        t = doc.GetElement(cad.GetTypeId())
        ref = ExternalFileUtils.GetExternalFileReference(doc, t.Id)
        p = ModelPathUtils.ConvertModelPathToUserVisiblePath(ref.GetAbsolutePath())
        return p if p and os.path.isfile(p) else None
    except Exception:
        return None


def accore():
    import glob
    c = sorted(glob.glob(r'C:\Program Files\Autodesk\AutoCAD 20*\accoreconsole.exe'))
    return c[-1] if c else None


def _run(exe, args, timeout_s=240):
    if REVIT:
        psi = System.Diagnostics.ProcessStartInfo(exe, ' '.join('"' + a + '"' if ' ' in a else a for a in args))
        psi.UseShellExecute = False
        psi.CreateNoWindow = True
        pr = System.Diagnostics.Process.Start(psi)
        if not pr.WaitForExit(int(timeout_s * 1000)):
            try:
                pr.Kill()
            except Exception:
                pass
        return
    import subprocess
    p = subprocess.Popen([exe] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    p.communicate()


def dwg_to_dxf(dwg):
    """DXF copy of a DWG made by AutoCAD's console on this PC (kept in %TEMP%, reused while the DWG is unchanged)"""
    tmp = os.path.join(os.environ.get('TEMP', os.environ.get('APPDATA', '')), 'CAD2BIM_dxf')
    if not os.path.isdir(tmp):
        os.makedirs(tmp)
    base = re.sub(r'[^\w\-]+', '_', os.path.splitext(os.path.basename(dwg))[0])[:60]
    dxf = os.path.join(tmp, '{0}_{1}.dxf'.format(base, int(os.path.getmtime(dwg))))
    if os.path.exists(dxf) and os.path.getsize(dxf) > 1000:
        return dxf, 'DWG read with AutoCAD'
    exe = accore()
    if exe is None:
        raise Exception('AutoCAD is not on this PC - save the CAD as DXF and give that file')
    scr = os.path.join(tmp, 'b22_dxfout.scr')
    with open(scr, 'w') as fh:
        fh.write('FILEDIA\n0\n_.DXFOUT\n"{0}"\n16\n_.QUIT\n_N\n'.format(dxf))
    _run(exe, ['/i', dwg, '/s', scr, '/l', 'en-US'])
    if not os.path.exists(dxf):
        raise Exception('AutoCAD did not write the DXF copy of ' + os.path.basename(dwg))
    return dxf, 'DWG read with AutoCAD'


def cad_texts(doc, cad, layers, circles, text_file=''):
    """-> (texts in model mm, note).  The CAD's text is not in Revit: it is read from the DWG / DXF file itself."""
    src = str(text_file or '').strip().strip('"')
    if src.upper() in ('NONE', 'NO', 'OFF'):
        return [], 'CAD text not used'
    if not src:
        src = cad_path(doc, cad) or ''
        if not src:
            return [], 'this CAD is imported, not linked, so its file is not known - give the DWG / DXF to read the names'
    if not os.path.isfile(src):
        return [], 'file not found: ' + src
    if src.lower().endswith('.dxf'):
        dxf, how = src, 'DXF file'
    else:
        dxf, how = dwg_to_dxf(src)
    texts, dcirc, dends = read_dxf(dxf)
    T = cad.GetTotalTransform()
    ang = math.atan2(T.BasisX.Y, T.BasisX.X)
    f = None
    if len(dcirc) >= 3 and len(circles) >= 3:
        f = fit_points([(c[0], c[1]) for c in dcirc], [(c[0], c[1]) for c in circles], ang)
    if f is None:
        ends = [p for segs in layers.values() for s in segs for p in s]
        f = fit_points(dends, ends, ang)
    if f is None:
        return [], 'the text file does not match the CAD in this plan (is it the same drawing?)'
    return [(f(x, y)[0], f(x, y)[1], t, h * f.k) for x, y, t, h in texts], '{0}, 1 unit = {1:g} mm'.format(how, f.k)


# ---- existing grids
def _grid_curve(g):
    try:
        return g.Curve
    except Exception:
        return None


def _is_line(cv):
    return cv is not None and tname_of(cv) == 'Line'


def _on_line(cv, p, q, tol_mm=20.0):
    """existing straight grid on the same line as p-q (mm)?  -> perpendicular distance in mm, or None if not parallel"""
    a, b = cv.GetEndPoint(0), cv.GetEndPoint(1)
    d1 = (b.X - a.X, b.Y - a.Y)
    L1 = math.hypot(d1[0], d1[1])
    d2 = (q[0] - p[0], q[1] - p[1])
    L2 = math.hypot(d2[0], d2[1])
    if L1 < 1e-9 or L2 < 1e-9:
        return None
    if abs(d1[0] * d2[1] - d1[1] * d2[0]) / (L1 * L2) > 0.004:
        return None
    px, py = p[0] * MMF - a.X, p[1] * MMF - a.Y
    return (px * d1[1] - py * d1[0]) / L1 / MMF           # signed, mm


def _same_arc(cv, arc, tol_mm=20.0):
    if cv is None or tname_of(cv) != 'Arc':
        return False
    c = cv.Center
    return (abs(c.X / MMF - arc[0]) <= tol_mm and abs(c.Y / MMF - arc[1]) <= tol_mm and
            abs(cv.Radius / MMF - arc[2]) <= tol_mm)


def _tag(g):
    try:
        p = g.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
        return (p.AsString() or '') if p is not None else None
    except Exception:
        return None


def _set_tag(g, text):
    try:
        p = g.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
        if p is not None and not p.IsReadOnly:
            p.Set(text)
    except Exception:
        pass


def _curve_for(spec):
    if spec['kind'] == 'arc':
        cx, cy, r, a0, a1 = spec['arc']
        return Arc.Create(XYZ(cx * MMF, cy * MMF, 0), r * MMF, a0, a1, XYZ.BasisX, XYZ.BasisY)
    p, q = spec['p'], spec['q']
    return Line.CreateBound(XYZ(p[0] * MMF, p[1] * MMF, 0), XYZ(q[0] * MMF, q[1] * MMF, 0))


def _plan_views(doc):
    out = []
    for v in FilteredElementCollector(doc).OfClass(ViewPlan):
        try:
            if not v.IsTemplate:
                out.append(v)
        except Exception:
            pass
    return out


def _bubbles(g, spec, views):
    """bubble on the same end(s) as the source, in every plan view.  -> True when set in at least one view"""
    if not spec.get('bub'):
        return False
    cv = _grid_curve(g)
    want = list(spec['bub'])
    try:
        e0 = cv.GetEndPoint(0)
        d0 = math.hypot(e0.X / MMF - spec['p'][0], e0.Y / MMF - spec['p'][1])
        d1 = math.hypot(e0.X / MMF - spec['q'][0], e0.Y / MMF - spec['q'][1])
        if d1 < d0:
            want = [want[1], want[0]]                      # the existing grid runs the other way
    except Exception:
        pass
    ok = False
    for v in views:
        for end, w in ((DatumEnds.End0, want[0]), (DatumEnds.End1, want[1])):
            try:
                if w:
                    g.ShowBubbleInView(end, v)
                else:
                    g.HideBubbleInView(end, v)
                ok = True
            except Exception:
                pass
    return ok


def make_grids(doc, specs, make=True):
    """create / update the Revit grids.  -> report lines.  Rules for a rerun:
       same name on the same line          -> already there (bubbles set again)
       same name, made by B22, moved source -> the grid is moved onto the source line
       same name on another grid elsewhere  -> REPORTED, nothing changed, the source grid is not made
       another name already on this line    -> made by B22: renamed like the source; else REPORTED, kept"""
    existing = [g for g in FilteredElementCollector(doc).OfClass(Grid)]
    by_name = {}
    for g in existing:
        try:
            by_name[g.Name] = g
        except Exception:
            pass
    plan = {'new': [], 'same': [], 'move': [], 'rename': [], 'clash': [], 'online': []}
    taken = set()
    for s in specs:
        same = by_name.get(s['name'])
        on = None
        for g in existing:
            if idv(g.Id) in taken:
                continue
            cv = _grid_curve(g)
            if s['kind'] == 'arc':
                if _same_arc(cv, s['arc']):
                    on = g
                    break
            elif _is_line(cv):
                off = _on_line(cv, s['p'], s['q'])
                if off is not None and abs(off) <= 20.0:
                    on = g
                    break
        if same is not None and on is not None and idv(same.Id) == idv(on.Id):
            plan['same'].append((s, same))
            taken.add(idv(same.Id))
        elif same is not None:
            cv = _grid_curve(same)
            off = _on_line(cv, s['p'], s['q']) if (s['kind'] == 'line' and _is_line(cv)) else None
            mine = (_tag(same) or '').startswith(TAG)
            if off is not None and on is None and (mine or abs(off) <= 1000.0):
                plan['move'].append((s, same, off))
                taken.add(idv(same.Id))
            else:
                plan['clash'].append((s, same, off))
        elif on is not None:
            if (_tag(on) or '').startswith(TAG):
                plan['rename'].append((s, on))
            else:
                plan['online'].append((s, on))
            taken.add(idv(on.Id))
        else:
            plan['new'].append(s)
    out = []
    if not make:
        out.append('PREVIEW - nothing made yet: {0} new grids, {1} already there, {2} to move, {3} to rename'.format(
            len(plan['new']), len(plan['same']), len(plan['move']), len(plan['rename'])))
    else:
        views = _plan_views(doc)
        stats = {'bub': 0, 'fail': []}

        def work():
            for s in plan['new']:
                try:
                    cv = _curve_for(s)
                    g = Grid.Create(doc, cv) if s['kind'] == 'line' else Grid.Create(doc, cv)
                    g.Name = s['name']
                    _set_tag(g, TAG + '|' + s['how'])
                    s['el'] = g
                except Exception as ex:
                    stats['fail'].append('{0}: {1}'.format(s['name'], str(ex).split('\n')[0][:120]))
            for s, g, off in plan['move']:
                try:
                    cv = _grid_curve(g)
                    a, b = cv.GetEndPoint(0), cv.GetEndPoint(1)
                    L = math.hypot(b.X - a.X, b.Y - a.Y)
                    n = XYZ(-(b.Y - a.Y) / L, (b.X - a.X) / L, 0)
                    ElementTransformUtils.MoveElement(doc, g.Id, n.Multiply(-off * MMF))
                    s['el'] = g
                except Exception as ex:
                    stats['fail'].append('{0}: {1}'.format(s['name'], str(ex).split('\n')[0][:120]))
            for s, g in plan['rename']:
                try:
                    s['old'] = g.Name
                    g.Name = s['name']
                    s['el'] = g
                except Exception as ex:
                    stats['fail'].append('{0}: {1}'.format(s['name'], str(ex).split('\n')[0][:120]))
            for s, g in plan['same']:
                s['el'] = g
            doc.Regenerate()
            for s in specs:
                if s.get('el') is not None and _bubbles(s['el'], s, views):
                    stats['bub'] += 1
        in_tx(doc, 'B22 Image Grid', work)
        made = [s['name'] for s in plan['new'] if s.get('el') is not None]
        out.append('GRIDS MADE: {0}{1}'.format(len(made), ' (' + ', '.join(made) + ')' if made else ''))
        if stats['fail']:
            out.append('FAILED: ' + '; '.join(stats['fail'][:8]))
        if stats['bub']:
            n1 = sum(1 for s in specs if s.get('bub') and s['bub'][0] != s['bub'][1])
            n2 = sum(1 for s in specs if s.get('bub') and s['bub'][0] and s['bub'][1])
            out.append('Bubbles as in the source: {0} grids with a bubble at both ends, {1} at one end (set in all {2} plan '
                       'views)'.format(n2, n1, len(views)))
    if plan['same']:
        out.append('Already there, not changed ({0}): {1}'.format(len(plan['same']), ', '.join(s['name'] for s, g in plan['same'])))
    if plan['move']:
        out.append(('Moved onto the source line: ' if make else 'To move onto the source line: ') + ', '.join(
            '{0} ({1:.0f} mm)'.format(s['name'], abs(off)) for s, g, off in plan['move']))
    if plan['rename']:
        out.append(('Renamed like the source: ' if make else 'To rename like the source: ') + ', '.join(
            '{0} -> {1}'.format(s.get('old') or g.Name, s['name']) for s, g in plan['rename']))
    if plan['clash']:
        out.append('NOT MADE - the name is already used by another grid in this project (not changed): ' + ', '.join(
            '{0}{1}'.format(s['name'], ' ({0:.0f} mm away)'.format(abs(off)) if off is not None else '')
            for s, g, off in plan['clash']))
    if plan['online']:
        out.append('NOT RENAMED - another grid already lies on this line (kept as it is): ' + ', '.join(
            'source {0} = Revit grid {1}'.format(s['name'], g.Name) for s, g in plan['online']))
    no_b = [s['name'] for s in specs if not s.get('bub')]
    if no_b:
        out.append('No bubble found in the source for: {0} (Revit default left)'.format(', '.join(no_b[:20])))
    return out


def cad_summary(doc, uidoc, view=None):
    """for the button: CADs in the plan and the layers of the first / selected one that hold long lines"""
    view = view or plan_view(doc, uidoc)
    return [(c, cad_name(doc, c)) for c in cads_in(doc, view)] if view is not None else []


def run_cad(doc, uidoc, cad_part='', layer_text='AUTO', text_file='', custom_v='', custom_h='', make=True, cad=None):
    view = plan_view(doc, uidoc)
    if view is None:
        raise Exception('Open the floor plan with the CAD first.')
    cad = cad or pick_cad(doc, uidoc, view, cad_part)
    layers, arcs, circles = read_cad(doc, cad)
    grids, how, used = cad_grids(layers, arcs, circles, layer_text)
    names = sorted(set(list(layers) + list(arcs)))
    if not grids:
        raise Exception('No grid lines found in "{0}" ({1}). Layers: {2}'.format(cad_name(doc, cad), how, ', '.join(names)))
    try:
        texts, note = cad_texts(doc, cad, layers, circles, text_file)
    except Exception as ex:
        texts, note = [], str(ex).split('\n')[0]
    label_cad(grids, texts)
    V, Hh, other = split_axes(grids)
    name_grids(V, Hh, custom_v, custom_h)
    for i, g in enumerate(other):
        g['name'], g['how'], g['read'] = (g['label'], 'read', g['label']) if g.get('label') else ('X{0}'.format(i + 1), 'guess', '')
    specs = grid_specs(V, Hh, other)
    out = ['B22 IMAGE GRID  -  CAD "{0}" in plan "{1}"'.format(cad_name(doc, cad), view.Name),
           'Found {0} grid lines on {1}: {2}{3}'.format(len(specs), how, ', '.join(used[:5]), ' ...' if len(used) > 5 else ''),
           'Scale: the CAD as it sits in the plan (grids lie on the CAD lines)',
           'Names: ' + (note if texts else 'CAD TEXT NOT READ - ' + note)]
    n_arc = sum(1 for s in specs if s['kind'] == 'arc')
    if n_arc:
        out.append('Curved grids: {0}'.format(n_arc))
    out += report_names(specs)
    out += make_grids(doc, specs, make)
    return out, {'specs': specs, 'layers': names, 'used': used, 'V': V, 'H': Hh}


def find_underlay(doc, view, img):
    C = load_b14()
    try:
        return C['find_underlay'](doc, view, img)
    except Exception:
        return None


def preview_image(an, out_path):
    """the picture with the grids found: red line, green bubble, name"""
    C = load_b14()
    SD = C['SD']
    f = an['F']
    src = SD.Bitmap(an['img'])
    try:
        bmp = SD.Bitmap(src.Width, src.Height)
        g = SD.Graphics.FromImage(bmp)
        g.DrawImage(src, 0, 0, src.Width, src.Height)
    finally:
        src.Dispose()
    try:
        w = max(1.5, bmp.Width / 700.0)
        red = SD.Pen(SD.Color.FromArgb(255, 230, 0, 0), w)
        green = SD.Pen(SD.Color.FromArgb(255, 0, 160, 0), w * 1.4)
        font = SD.Font('Arial', max(9.0, bmp.Height / 55.0), SD.FontStyle.Bold)
        for gr in an['V'] + an['H_']:
            if gr['o'] == 'V':
                g.DrawLine(red, float(gr['c'] / f), float(gr['a'] / f), float(gr['c'] / f), float(gr['b'] / f))
            else:
                g.DrawLine(red, float(gr['a'] / f), float(gr['c'] / f), float(gr['b'] / f), float(gr['c'] / f))
            for c in gr['bub']:
                if c:
                    r = c[2] / f
                    g.DrawEllipse(green, float(c[0] / f - r), float(c[1] / f - r), float(2 * r), float(2 * r))
                    br = SD.Brushes.Blue if gr.get('how') != 'guess' else SD.Brushes.OrangeRed
                    g.DrawString(str(gr.get('name', '')), font, br, float(c[0] / f + r), float(c[1] / f - 2.2 * r))
        g.Dispose()
        bmp.Save(out_path, C['SDI'].ImageFormat.Png)
    finally:
        bmp.Dispose()
    return out_path


def run_image(doc, uidoc, path, page=1, scale_text='AUTO', custom_v='', custom_h='', underlay=True, make=True, an=None,
              sp_v='', sp_h=''):
    view = plan_view(doc, uidoc)
    if view is None:
        raise Exception('Open the floor plan where the grids should go first.')
    C = load_b14()
    an = an or analyse_image(path, page)
    V, Hh = an['V'], an['H_']
    if not V and not Hh:
        raise Exception('No grid lines with a bubble (circle) at the end found in this picture. Grids must be long thin '
                        'lines across the plan, straight on the page, ending in a round bubble.')
    name_grids(V, Hh, custom_v, custom_h)
    inst = find_underlay(doc, view, an['img'])
    us = None
    anchor = None
    if inst is not None:
        O, width_mm = C['underlay_geom'](inst)
        us = width_mm / float(an['W'])
    s, how, typed = image_scale(an, scale_text, us)
    px_x0 = V[0]['c'] if V else 0.0
    px_y0 = Hh[-1]['c'] if Hh else float(an['H'])
    if inst is not None:
        anchor = (O.X / MMF + px_x0 * us, O.Y / MMF + (an['H'] - px_y0) * us)
    V, Hh, rep = image_layout(an, s, typed, anchor, sp_v, sp_h)
    specs = grid_specs(V, Hh, [])
    out = ['B22 IMAGE GRID  -  picture "{0}" in plan "{1}"'.format(os.path.basename(path), view.Name),
           'Found {0} grid lines with bubbles: {1} across the page, {2} up-down'.format(len(specs), len(Hh), len(V)),
           'Scale: {0}  (1 px = {1:.1f} mm, picture {2:.1f} x {3:.1f} m)'.format(
               how, s * an['F'], an['W'] * s / 1000.0, an['H'] * s / 1000.0)]
    if inst is not None and abs(us - s) > 0.02 * s:
        out.append('CHECK: the picture in this plan is placed at another size ({0:.1f} mm per px) - the grids follow the '
                   'scale above, starting on the first grid of the picture'.format(us * an['F']))
    out += rep
    out += [n for n in an['notes'] if n]
    out += report_names(specs)
    if make and underlay and inst is None:
        try:
            lvl = view.GenLevel
            z = lvl.Elevation if lvl is not None else 0.0
            org = XYZ(-px_x0 * s * MMF, -(an['H'] - px_y0) * s * MMF, z)
            in_tx(doc, 'B22 plan picture', lambda: C['place_underlay'](doc, view, an['img'], an['W'] * s, org))
            out.append('Picture placed under the grids at this scale (first grid crossing = project origin)')
        except Exception as ex:
            out.append('Picture not placed: ' + str(ex).split('\n')[0][:150])
    elif inst is None:
        out.append('Position: the crossing of the first vertical and the lowest horizontal grid sits on the project origin')
    out += make_grids(doc, specs, make)
    try:
        tmp = C['_tmpdir']()
        pv = preview_image(an, os.path.join(tmp, 'B22_grids_' + re.sub(r'[^\w\-]+', '_', os.path.basename(path))[:50] + '.png'))
        an['preview'] = pv
    except Exception as ex:
        log('preview: ' + str(ex))
    return out, {'specs': specs, 'an': an, 'V': V, 'H': Hh}


def run(doc, uidoc, source='AUTO', path='', page=1, scale_text='AUTO', names_v='', names_h='', sp_v='', sp_h='',
        underlay=True, cad_part='', layer_text='AUTO', text_file='', make=True):
    """one call for Dynamo: source AUTO = the picture when a file is given, else the CAD in the open plan"""
    src = str(source or 'AUTO').strip().upper()
    path = str(path or '').strip().strip('"')
    if path.lower() in ('no file selected.', 'none'):
        path = ''
    if src not in ('CAD', 'IMAGE'):
        src = 'IMAGE' if path else 'CAD'
    if src == 'IMAGE':
        if not path or not os.path.isfile(path):
            raise Exception('Picture / PDF not found: "{0}"'.format(path))
        return run_image(doc, uidoc, path, page, scale_text, names_v, names_h, underlay, make, None, sp_v, sp_h)[0]
    view = plan_view(doc, uidoc)
    if view is None:
        raise Exception('Open the floor plan first.')
    if not cads_in(doc, view):
        raise Exception('No CAD in the plan "{0}" and no picture given. Link the CAD into this plan, or give the '
                        'picture / PDF with the grids.'.format(view.Name))
    return run_cad(doc, uidoc, cad_part, layer_text, text_file, names_v, names_h, make)[0]

