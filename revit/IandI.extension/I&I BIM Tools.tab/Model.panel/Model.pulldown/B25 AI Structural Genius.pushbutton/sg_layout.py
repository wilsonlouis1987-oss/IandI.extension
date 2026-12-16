# -*- coding: utf-8 -*-
# =====================================================================
#  AI STRUCTURAL GENIUS - structural layout generation (pure Python, no Revit; needs sg_codes in the namespace)
#  Input  = plain geometry dict (see sg_geometry.py / tests): mm, plan x/y of ONE reference storey
#      walls   [{id,a:(x,y),b:(x,y),t,h,ext,openings:[(pos_from_a,width)]}]   rooms [{id,name,poly}]   floors [{poly}]
#      grids   [{name,a,b}]   stairs [{id,poly}]   openings [{id,poly,kind}]   existing_columns [(x,y)]
#  Output = columns (with the engineering REASON for each), beams (primary / secondary / stair), slab panels, tributary
#  areas, warnings and the junctions that were deliberately NOT turned into columns.
#
#  Method (all PROPOSAL / ASSUMPTION - there is no code clause for "where to put a column"):
#   1 rotate the plan to its dominant wall direction; walls >= min thickness become structural lines (X lines and Y lines)
#   2 mandatory columns: building corners, free wall ends, stair/lift core corners that coincide with a wall junction
#     (grid mode: every grid crossing inside the building)
#   3 junctions (T / X) are NOT columns by default; a junction becomes a column only when it is needed to cut a beam
#     span longer than the maximum span; if no junction fits, a column is added on the line at the ideal spacing
#     (kept out of door / window openings)
#   4 beams between consecutive supports on every structural line; a beam end that lands on another beam is a
#     beam-on-beam (secondary) connection
#   5 slab panels = cells enclosed by beams; short span > max slab span -> secondary beams; stair / lift openings get
#     trimmer beams where no beam exists
# =====================================================================

SG_DEFAULTS = {
    'min_wall_t': 150.0,        # ASSUMPTION: walls thinner than this are partitions (no structural line)
    'max_span': 4500.0,         # ASSUMPTION: maximum beam / column spacing in mm
    'slab_max_span': 4500.0,    # ASSUMPTION: maximum slab short span in mm before a secondary beam is proposed
    'core_min_area': 4.0,       # ASSUMPTION: stair / lift openings >= this (m2) get core-corner columns and trimmer beams
    'col_size': 300.0,          # nominal column size used to keep columns away from openings
    'source': 'AUTO',           # AUTO / WALLS / GRIDS
    'tol': 100.0,
}


def sg_rot(p, ang):
    c, s = math.cos(ang), math.sin(ang)
    return (p[0] * c - p[1] * s, p[0] * s + p[1] * c)


def sg_poly_area(poly):
    a = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return abs(a) / 2.0


def sg_in_poly(p, poly):
    x, y = p
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def sg_dominant_angle(walls):
    """dominant wall direction in radians, folded to (-45, 45] deg, length weighted histogram (1 deg bins)"""
    hist = {}
    for w in walls:
        dx, dy = w['b'][0] - w['a'][0], w['b'][1] - w['a'][1]
        L = math.hypot(dx, dy)
        if L < 1.0:
            continue
        a = math.degrees(math.atan2(dy, dx)) % 90.0
        if a > 45.0:
            a -= 90.0
        k = int(round(a))
        hist[k] = hist.get(k, 0.0) + L
    if not hist:
        return 0.0
    best = max(hist, key=lambda k: hist[k])
    # refine: weighted mean of angles within 2 deg of the best bin
    num = den = 0.0
    for w in walls:
        dx, dy = w['b'][0] - w['a'][0], w['b'][1] - w['a'][1]
        L = math.hypot(dx, dy)
        if L < 1.0:
            continue
        a = math.degrees(math.atan2(dy, dx)) % 90.0
        if a > 45.0:
            a -= 90.0
        if abs(a - best) <= 2.0:
            num += a * L
            den += L
    return math.radians(num / den) if den > 0 else math.radians(best)


def _sgl_cluster(vals, tol):
    """1-D clustering -> list of [mean, count]"""
    out = []
    for v in sorted(vals):
        if out and v - out[-1][-1] <= tol:
            out[-1].append(v)
        else:
            out.append([v])
    return [sum(c) / len(c) for c in out]


def _sgl_nearest(vals, v):
    best, bi = None, -1
    for i, x in enumerate(vals):
        if best is None or abs(x - v) < best:
            best, bi = abs(x - v), i
    return bi, best


def sg_wall_lines(walls, ang, min_t, tol):
    """structural lines in the rotated frame. returns (X lines, Y lines, skew walls, thin count)
    each line = {'pos','fam','runs':[{'s0','s1','t','ext','h','open':[(s,w)],'wall_ids'}]}  X lines are x=const (walls running along y)."""
    vs, hs, skew, thin = [], [], [], 0
    for w in walls:
        a, b = sg_rot(w['a'], -ang), sg_rot(w['b'], -ang)
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        if L < 50.0:
            continue
        if w.get('t', 0) + 0.5 < min_t:
            thin += 1
            continue
        if abs(dx) <= 0.0875 * L:                      # within ~5 deg of the y axis
            vs.append((w, a, b))
        elif abs(dy) <= 0.0875 * L:
            hs.append((w, a, b))
        else:
            skew.append(w['id'])
    lines = {}
    for fam, items in (('X', vs), ('Y', hs)):
        poss = _sgl_cluster([(a[0] + b[0]) / 2.0 if fam == 'X' else (a[1] + b[1]) / 2.0 for w, a, b in items],
                            max(tol, 0.6 * max([w['t'] for w, a, b in items] or [0])))
        L_ = [{'pos': p, 'fam': fam, 'runs': []} for p in poss]
        for w, a, b in items:
            c = (a[0] + b[0]) / 2.0 if fam == 'X' else (a[1] + b[1]) / 2.0
            i, _d = _sgl_nearest(poss, c)
            s0, s1 = (a[1], b[1]) if fam == 'X' else (a[0], b[0])
            flip = s0 > s1
            if flip:
                s0, s1 = s1, s0
            op = []
            for (pos, wd) in w.get('openings', []):
                p0 = (s1 - pos - wd) if flip else s0 + pos          # position of the opening start along the line
                op.append((p0, wd))
            L_[i]['runs'].append({'s0': s0, 's1': s1, 't': w['t'], 'ext': bool(w.get('ext')), 'h': w.get('h', 3000.0),
                                  'open': op, 'wall_ids': [w['id']]})
        for ln in L_:                                      # merge overlapping runs
            ln['runs'].sort(key=lambda r: r['s0'])
            m = []
            for r in ln['runs']:
                if m and r['s0'] <= m[-1]['s1'] + tol:
                    q = m[-1]
                    q['s1'] = max(q['s1'], r['s1'])
                    q['t'] = max(q['t'], r['t'])
                    q['ext'] = q['ext'] or r['ext']
                    q['open'] += r['open']
                    q['wall_ids'] += r['wall_ids']
                else:
                    m.append(dict(r))
            ln['runs'] = m
        lines[fam] = L_
    return lines['X'], lines['Y'], skew, thin


def sg_grid_lines(grids, ang, extent_tol=0.0):
    """grids -> X / Y lines (rotated frame) with one run per grid"""
    X, Y = [], []
    for g in grids:
        a, b = sg_rot(g['a'], -ang), sg_rot(g['b'], -ang)
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        if L < 1.0:
            continue
        if abs(dx) <= 0.0875 * L:
            X.append({'pos': (a[0] + b[0]) / 2.0, 'fam': 'X', 'name': g.get('name', ''),
                      'runs': [{'s0': min(a[1], b[1]), 's1': max(a[1], b[1]), 't': 0.0, 'ext': False, 'h': 0.0, 'open': [], 'wall_ids': []}]})
        elif abs(dy) <= 0.0875 * L:
            Y.append({'pos': (a[1] + b[1]) / 2.0, 'fam': 'Y', 'name': g.get('name', ''),
                      'runs': [{'s0': min(a[0], b[0]), 's1': max(a[0], b[0]), 't': 0.0, 'ext': False, 'h': 0.0, 'open': [], 'wall_ids': []}]})
    return X, Y


def _sgl_pt(X, Y, fam, line, s):
    """local (x, y) of position s along a line"""
    return (line['pos'], s) if fam == 'X' else (s, line['pos'])


def sg_nodes(X, Y, tol):
    """crossings of X and Y lines where both lines have a run + free line ends. returns list of node dicts"""
    nodes = []
    for i, lx in enumerate(X):
        for j, ly in enumerate(Y):
            x, y = lx['pos'], ly['pos']
            rx = [r for r in lx['runs'] if r['s0'] - tol <= y <= r['s1'] + tol]
            ry = [r for r in ly['runs'] if r['s0'] - tol <= x <= r['s1'] + tol]
            if not rx or not ry:
                continue
            arms = {'+y': any(r['s1'] > y + tol for r in rx), '-y': any(r['s0'] < y - tol for r in rx),
                    '+x': any(r['s1'] > x + tol for r in ry), '-x': any(r['s0'] < x - tol for r in ry)}
            n = sum(1 for v in arms.values() if v)
            if n >= 3:
                t = 'T' if n == 3 else 'X'
            elif n == 2:
                t = 'through' if (arms['+y'] and arms['-y']) or (arms['+x'] and arms['-x']) else 'corner'
            else:
                t = 'end'
            ext = any(r['ext'] for r in rx + ry)
            nodes.append({'key': ('C', i, j), 'x': x, 'y': y, 'type': t, 'arms': n, 'ext': ext, 'xi': i, 'yj': j})
    # free ends: a run end that is not at any crossing
    for fam, lines, others in (('X', X, Y), ('Y', Y, X)):
        for i, ln in enumerate(lines):
            for ri, r in enumerate(ln['runs']):
                for s in (r['s0'], r['s1']):
                    p = _sgl_pt(X, Y, fam, ln, s)
                    if not any(abs(nd['x'] - p[0]) <= tol and abs(nd['y'] - p[1]) <= tol for nd in nodes):
                        nodes.append({'key': ('E', fam, i, ri, s), 'x': p[0], 'y': p[1], 'type': 'end', 'arms': 1, 'ext': r['ext'], 'xi': None, 'yj': None})
    return nodes


def _sgl_in_opening(run, s, half):
    for (p0, wd) in run['open']:
        if p0 - half <= s <= p0 + wd + half:
            return True
    return False


def sg_select_columns(X, Y, nodes, opt, core_pts, grid_mode, inside_fn):
    """choose columns. returns dict key -> {'x','y','type','reason','mandatory'} plus 'span' columns keyed ('S',..)"""
    tol = opt['tol']
    max_span = opt['max_span']
    half = opt['col_size'] / 2.0 + 100.0
    sel = {}
    for nd in nodes:
        why = None
        if grid_mode:
            if inside_fn((nd['x'], nd['y'])):
                why = 'grid crossing inside the building (engineer-defined grid)'
        elif nd['type'] == 'corner':
            why = 'wall corner' + (' on the building perimeter' if nd['ext'] else '')
        elif nd['type'] == 'end':
            why = 'free wall end (a beam end needs a support)'
        if why is None and not grid_mode:
            for cp in core_pts:
                if abs(cp[0] - nd['x']) <= max(tol, 250.0) and abs(cp[1] - nd['y']) <= max(tol, 250.0):
                    why = 'stair / lift core corner'
                    break
        if why:
            sel[nd['key']] = {'x': nd['x'], 'y': nd['y'], 'type': nd['type'] if not grid_mode else 'grid', 'reason': why, 'mandatory': True, 'ext': nd['ext']}
    bynode = dict((nd['key'], nd) for nd in nodes)
    # span splitting, repeated because a column chosen on one line also cuts the crossing line
    for _pass in range(12):
        added = 0
        for fam, lines in (('X', X), ('Y', Y)):
            for li, ln in enumerate(lines):
                for ri, r in enumerate(ln['runs']):
                    pts = []         # (s, key or None) of every support on this run
                    for nd in nodes:
                        s = nd['y'] if fam == 'X' else nd['x']
                        c = nd['x'] if fam == 'X' else nd['y']
                        if abs(c - ln['pos']) <= tol and r['s0'] - tol <= s <= r['s1'] + tol:
                            pts.append((s, nd))
                    for k, v in list(sel.items()):                       # span columns that live on this line only
                        if k[0] == 'S' and k[1] == fam and k[2] == li and k[3] == ri:
                            pts.append((v['s'], None))
                    sup = [r['s0'], r['s1']]
                    for s, nd in pts:
                        if nd is None or nd['key'] in sel:
                            sup.append(s)
                    sup = sorted(set(round(s, 1) for s in sup))
                    for a, b in zip(sup[:-1], sup[1:]):
                        gap = b - a
                        if gap <= max_span + 1.0:
                            continue
                        n = int(math.ceil(gap / max_span - 1e-9))
                        for k in range(1, n):
                            ideal = a + gap * k / float(n)
                            cand = [(abs(s - ideal), s, nd) for s, nd in pts if nd is not None and nd['key'] not in sel
                                    and nd['type'] in ('T', 'X') and a + tol < s < b - tol and abs(s - ideal) <= 0.3 * (gap / n)
                                    and not _sgl_in_opening(r, s, half)]
                            if cand:
                                cand.sort(key=lambda c: c[0])
                                _d, s, nd = cand[0]
                                sel[nd['key']] = {'x': nd['x'], 'y': nd['y'], 'type': nd['type'], 'mandatory': False, 'ext': nd['ext'],
                                                  'reason': 'junction used as intermediate support: beam span %.1f m > %.1f m max' % (gap / 1000.0, max_span / 1000.0)}
                                added += 1
                                continue
                            s = ideal
                            moved = ''
                            if _sgl_in_opening(r, s, half):
                                for off in range(100, int(0.4 * gap / n), 100):
                                    for sg in (1, -1):
                                        t = ideal + sg * off
                                        if a + half < t < b - half and not _sgl_in_opening(r, t, half):
                                            s, moved = t, ' (moved %d mm off a door / window)' % off
                                            break
                                    if moved:
                                        break
                                if not moved:
                                    moved = ' (WARNING: inside an opening zone - check by hand)'
                            xy = _sgl_pt(X, Y, fam, ln, s)
                            sel[('S', fam, li, ri, int(s))] = {'x': xy[0], 'y': xy[1], 'type': 'span', 's': s, 'mandatory': False, 'ext': r['ext'],
                                                              'reason': 'added on the line to cut a %.1f m span (> %.1f m max)%s' % (gap / 1000.0, max_span / 1000.0, moved)}
                            added += 1
        if not added:
            break
    return sel, bynode


def sg_build_beams(X, Y, nodes, sel, opt):
    """beam segments between consecutive supports on each run. a support is a selected column, or a run end (beam-on-beam)."""
    tol = opt['tol']
    beams = []
    n = 0
    for fam, lines in (('X', X), ('Y', Y)):
        for li, ln in enumerate(lines):
            for ri, r in enumerate(ln['runs']):
                sup = {}
                sup[round(r['s0'], 1)] = None
                sup[round(r['s1'], 1)] = None
                for k, v in sel.items():
                    s = v['y'] if fam == 'X' else v['x']
                    c = v['x'] if fam == 'X' else v['y']
                    if abs(c - ln['pos']) <= tol and r['s0'] - tol <= s <= r['s1'] + tol:
                        sup[round(s, 1)] = k
                keys = sorted(sup)
                for a, b in zip(keys[:-1], keys[1:]):
                    if b - a < 200.0:
                        continue
                    pa, pb = _sgl_pt(X, Y, fam, ln, a), _sgl_pt(X, Y, fam, ln, b)
                    ea = 'COL' if sup[a] is not None else 'BEAM'
                    eb = 'COL' if sup[b] is not None else 'BEAM'
                    op = sum(max(0.0, min(b, p0 + wd) - max(a, p0)) for (p0, wd) in r['open'])
                    n += 1
                    beams.append({'id': 'BM%03d' % n, 'a': pa, 'b': pb, 'len': b - a, 'fam': fam, 'line': li, 'end_a': ea, 'end_b': eb,
                                  'kind': 'primary' if (ea == 'COL' and eb == 'COL') else 'secondary', 'wall_t': r['t'], 'wall_h': r['h'],
                                  'open_frac': min(1.0, op / (b - a)), 'ext': r['ext'], 'ka': sup[a], 'kb': sup[b]})
    return beams


def _sgl_covered(beams, fam, pos, s0, s1, tol):
    """is [s0,s1] on line (fam,pos) covered by beams? (fam X: x=pos)"""
    segs = []
    for b in beams:
        if b['fam'] == fam:
            c = b['a'][0] if fam == 'X' else b['a'][1]
            if abs(c - pos) <= tol:
                u0, u1 = (b['a'][1], b['b'][1]) if fam == 'X' else (b['a'][0], b['b'][0])
                segs.append((min(u0, u1), max(u0, u1)))
    segs.sort()
    cur = s0
    for u0, u1 in segs:
        if u0 <= cur + tol:
            cur = max(cur, u1)
    return cur >= s1 - tol


def sg_panels(beams, cells_ext, plate_fn, hole_polys, tol):
    """slab panels from the beam network (orthogonal frame). returns list of panel dicts (rotated-frame coordinates)
    plate_fn(p) -> bool (point is slab area); hole_polys: stair / shaft polygons (excluded)"""
    xs, ys = set(), set()
    for b in beams:
        xs.update([b['a'][0], b['b'][0]])
        ys.update([b['a'][1], b['b'][1]])
    for poly in hole_polys:
        xs.update([p[0] for p in poly])
        ys.update([p[1] for p in poly])
    X = _sgl_cluster(list(xs), tol)
    Y = _sgl_cluster(list(ys), tol)
    if len(X) < 2 or len(Y) < 2:
        return []
    cell = {}
    for i in range(len(X) - 1):
        for j in range(len(Y) - 1):
            c = ((X[i] + X[i + 1]) / 2.0, (Y[j] + Y[j + 1]) / 2.0)
            if not plate_fn(c):
                continue
            if any(sg_in_poly(c, hp) for hp in hole_polys):
                continue
            cell[(i, j)] = 1
    parent = dict((k, k) for k in cell)

    def find(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k
    for (i, j) in list(cell):
        if (i + 1, j) in cell and not _sgl_covered(beams, 'X', X[i + 1], Y[j], Y[j + 1], tol):
            parent[find((i, j))] = find((i + 1, j))
        if (i, j + 1) in cell and not _sgl_covered(beams, 'Y', Y[j + 1], X[i], X[i + 1], tol):
            parent[find((i, j))] = find((i, j + 1))
    groups = {}
    for k in cell:
        groups.setdefault(find(k), []).append(k)
    out = []
    for gi, (root, ks) in enumerate(sorted(groups.items())):
        x0 = min(X[i] for i, j in ks)
        x1 = max(X[i + 1] for i, j in ks)
        y0 = min(Y[j] for i, j in ks)
        y1 = max(Y[j + 1] for i, j in ks)
        area = sum((X[i + 1] - X[i]) * (Y[j + 1] - Y[j]) for i, j in ks) / 1e6
        bb = (x1 - x0) * (y1 - y0) / 1e6
        out.append({'id': 'P%02d' % (gi + 1), 'x0': x0, 'x1': x1, 'y0': y0, 'y1': y1, 'area_m2': area, 'fill': area / bb if bb > 0 else 0.0,
                    'lx': min(x1 - x0, y1 - y0), 'ly': max(x1 - x0, y1 - y0), 'cells': len(ks)})
    return out


def sg_add_secondary(layout_beams, panels, opt, start_n):
    """secondary beams for panels whose short span exceeds the slab limit. Two ways to cut a panel are tried:
       A = beams parallel to the LONG side (beam span = long side, cuts the short span)
       B = beams parallel to the SHORT side (beam span = short side, cuts the long side so the short span is the old long / (k+1))
    the smallest number of beams that brings the short span within the limit wins; ties -> the shorter beam span. returns (new beams, notes)"""
    new, notes = [], []
    n = start_n
    lim = opt['slab_max_span']
    for p in panels:
        if p['fill'] < 0.9 or p['lx'] <= lim + 1.0:
            continue
        wx, wy = p['x1'] - p['x0'], p['y1'] - p['y0']
        short_is_x = wx <= wy
        lx_, ly_ = p['lx'], p['ly']
        pick = None
        for k in range(1, 5):
            optA = (min(lx_ / (k + 1), ly_), ly_)                 # (resulting short span, beam span)
            optB = (min(lx_, ly_ / (k + 1)), lx_)
            ok = [(o[1], nm, o) for nm, o in (('A', optA), ('B', optB)) if o[0] <= lim + 1.0]
            if ok:
                ok.sort()
                pick = (k, ok[0][1], ok[0][2])
                break
        if pick is None:
            notes.append('Panel %s (%.1f x %.1f m): short span exceeds %.1f m and 4 secondary beams do not cure it - revise the layout / use a different system' % (
                p['id'], lx_ / 1000.0, ly_ / 1000.0, lim / 1000.0))
            continue
        k, way, res = pick
        for q in range(1, k + 1):
            f = q / float(k + 1)
            # A: beam runs along the long side, placed across the short side;  B: beam runs along the short side, placed along the long side
            runs_along_y = (short_is_x and way == 'A') or ((not short_is_x) and way == 'B')
            if runs_along_y:
                xx = p['x0'] + wx * f
                a_, b_, fam = (xx, p['y0']), (xx, p['y1']), 'X'
            else:
                yy = p['y0'] + wy * f
                a_, b_, fam = (p['x0'], yy), (p['x1'], yy), 'Y'
            n += 1
            ln = math.hypot(b_[0] - a_[0], b_[1] - a_[1])
            new.append({'id': 'BM%03d' % n, 'a': a_, 'b': b_, 'len': ln, 'fam': fam, 'line': -1, 'end_a': 'BEAM', 'end_b': 'BEAM',
                        'kind': 'secondary', 'wall_t': 0.0, 'wall_h': 0.0, 'open_frac': 0.0, 'ext': False, 'ka': None, 'kb': None,
                        'why': 'slab panel %s short span %.1f m > %.1f m: secondary beam gives a short span of %.1f m' % (
                            p['id'], lx_ / 1000.0, lim / 1000.0, res[0] / 1000.0)})
        notes.append('Panel %s (%.1f x %.1f m): %d secondary beam(s) of %.1f m span proposed, slab short span becomes %.1f m' % (
            p['id'], lx_ / 1000.0, ly_ / 1000.0, k, res[1] / 1000.0, res[0] / 1000.0))
    return new, notes


def sg_trimmer_beams(opens, beams, opt, start_n, tol):
    """trimmer beams around stair / lift openings (rotated frame) where the edge has no beam. returns (beams, notes)"""
    new, notes = [], []
    n = start_n
    for o in opens:
        poly = o['poly']
        x0, x1 = min(p[0] for p in poly), max(p[0] for p in poly)
        y0, y1 = min(p[1] for p in poly), max(p[1] for p in poly)
        for fam, pos, s0, s1 in (('Y', y0, x0, x1), ('Y', y1, x0, x1), ('X', x0, y0, y1), ('X', x1, y0, y1)):
            if _sgl_covered(beams + new, fam, pos, s0, s1, tol + 50.0):
                continue
            # extend to the nearest perpendicular beams on both sides
            lo, hi = None, None
            for b in beams + new:
                if b['fam'] == fam:
                    continue
                c = b['a'][0] if b['fam'] == 'X' else b['a'][1]
                u0, u1 = (b['a'][1], b['b'][1]) if b['fam'] == 'X' else (b['a'][0], b['b'][0])
                if min(u0, u1) - tol <= pos <= max(u0, u1) + tol:
                    if c <= s0 + tol and (lo is None or c > lo):
                        lo = c
                    if c >= s1 - tol and (hi is None or c < hi):
                        hi = c
            if lo is None or hi is None:
                notes.append('Opening %s: edge at %.0f has no supporting beam on one side - NO trimmer beam proposed, support it by hand' % (o.get('id', ''), pos))
                continue
            n += 1
            a, b = ((lo, pos), (hi, pos)) if fam == 'Y' else ((pos, lo), (pos, hi))
            new.append({'id': 'BM%03d' % n, 'a': a, 'b': b, 'len': hi - lo, 'fam': fam, 'line': -1, 'end_a': 'BEAM', 'end_b': 'BEAM', 'kind': 'stair',
                        'wall_t': 0.0, 'wall_h': 0.0, 'open_frac': 0.0, 'ext': False, 'ka': None, 'kb': None,
                        'why': 'trimmer beam on the edge of %s opening %s (no beam existed there)' % (o.get('kind', 'stair'), o.get('id', ''))})
    return new, notes


def sg_tributary(cols_xy, plate_pts, hole_polys, step_mm):
    """Thiessen (nearest-column) tributary area in m2 per column index: samples the slab plate. APPROXIMATION (ASSUMPTION)
    used only as a cross-check of the beam-reaction method.  plate_pts = list of sample points already inside the plate"""
    if not cols_xy:
        return []
    area = [0.0] * len(cols_xy)
    a = (step_mm / 1000.0) ** 2
    for p in plate_pts:
        if any(sg_in_poly(p, h) for h in hole_polys):
            continue
        best, bi = None, 0
        for i, c in enumerate(cols_xy):
            d = (c[0] - p[0]) ** 2 + (c[1] - p[1]) ** 2
            if best is None or d < best:
                best, bi = d, i
        area[bi] += a
    return area


def sg_generate_layout(geo, opt=None):
    """MAIN entry of the layout engine. geo: geometry dict (mm, world plan coordinates). returns layout dict (world coordinates)"""
    o = dict(SG_DEFAULTS)
    if opt:
        o.update(opt)
    tol = o['tol']
    warn, notes = [], []
    walls = geo.get('walls', [])
    ang = sg_dominant_angle(walls) if walls else 0.0
    if abs(ang) > 1e-6:
        notes.append('Plan rotated by %.1f deg to the dominant wall direction for the layout; results are rotated back.' % math.degrees(ang))
    # plate (slab area) test in the rotated frame
    fl = [[sg_rot(p, -ang) for p in f['poly']] for f in geo.get('floors', []) if f.get('poly')]
    rm = [[sg_rot(p, -ang) for p in r['poly']] for r in geo.get('rooms', []) if r.get('poly')]
    plate_polys = fl or rm
    if not plate_polys:
        warn.append('No floor or room outlines: slab area approximated by the wall bounding box.')
        pts = [sg_rot(w[k], -ang) for w in walls for k in ('a', 'b')]
        if pts:
            plate_polys = [[(min(p[0] for p in pts), min(p[1] for p in pts)), (max(p[0] for p in pts), min(p[1] for p in pts)),
                            (max(p[0] for p in pts), max(p[1] for p in pts)), (min(p[0] for p in pts), max(p[1] for p in pts))]]

    def plate_fn(p):
        return any(sg_in_poly(p, pl) for pl in plate_polys)

    def near_building(p):
        if plate_fn(p):
            return True
        for w in walls:
            a, b = sg_rot(w['a'], -ang), sg_rot(w['b'], -ang)
            L2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 or 1.0
            t = max(0.0, min(1.0, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L2))
            if math.hypot(p[0] - (a[0] + t * (b[0] - a[0])), p[1] - (a[1] + t * (b[1] - a[1]))) <= max(600.0, w.get('t', 0)):
                return True
        return False
    holes = []
    for o_ in list(geo.get('stairs', [])) + list(geo.get('openings', [])):
        if o_.get('poly'):
            hp = [sg_rot(p, -ang) for p in o_['poly']]
            ar = sg_poly_area(hp) / 1e6
            holes.append({'id': o_.get('id', ''), 'poly': hp, 'kind': o_.get('kind', 'stair' if o_ in geo.get('stairs', []) else 'shaft'), 'area': ar})
    cores = [h for h in holes if h['area'] >= o['core_min_area']]
    core_pts = []
    for h in cores:
        xs, ys = [p[0] for p in h['poly']], [p[1] for p in h['poly']]
        core_pts += [(min(xs), min(ys)), (max(xs), min(ys)), (max(xs), max(ys)), (min(xs), max(ys))]
    # lines
    src = str(o['source']).upper()[:1]
    gX, gY = sg_grid_lines(geo.get('grids', []), ang)
    wX, wY, skew, thin = sg_wall_lines(walls, ang, o['min_wall_t'], tol)
    gx_ = [(a['pos']) for a in gX]
    use_grid = (src == 'G') or (src == 'A' and len(gX) >= 2 and len(gY) >= 2)
    if use_grid and src == 'A':
        # grids too sparse to frame the building -> walls
        gp = sorted(a['pos'] for a in gX)
        gq = sorted(a['pos'] for a in gY)
        gaps = [b - a for a, b in zip(gp[:-1], gp[1:])] + [b - a for a, b in zip(gq[:-1], gq[1:])]
        if gaps and max(gaps) > 2.0 * o['max_span'] and (wX or wY):
            use_grid = False
            notes.append('Grids are up to %.1f m apart (> 2 x max span): the walls were used instead.' % (max(gaps) / 1000.0))
    if use_grid:
        X, Y = gX, gY
        # grid lines run across the whole drawing - trim every run to the building
        if not (X and Y):
            warn.append('GRIDS selected but fewer than 2 crossing directions.')
    else:
        X, Y = wX, wY
    if skew:
        warn.append('%d wall(s) are not parallel to the dominant direction (skew): no structural line for them - %s' % (len(skew), ', '.join(str(s) for s in skew[:8])))
    if thin:
        notes.append('%d wall(s) thinner than %.0f mm treated as partitions (no columns / beams; their weight is an allowance).' % (thin, o['min_wall_t']))
    if not X or not Y:
        return {'ok': False, 'cols': [], 'beams': [], 'warnings': warn + ['Not enough structural lines (need walls / grids in both directions).'], 'notes': notes,
                'angle': ang, 'panels': [], 'unused': [], 'source': 'GRIDS' if use_grid else 'WALLS'}
    nodes = sg_nodes(X, Y, tol)
    if use_grid:
        nodes = [nd for nd in nodes if near_building((nd['x'], nd['y']))]
    sel, bynode = sg_select_columns(X, Y, nodes, o, core_pts, use_grid, near_building)
    if use_grid:                                           # trim grid runs to the building extent
        for ln in X + Y:
            for r in ln['runs']:
                ss = [nd['y'] if ln['fam'] == 'X' else nd['x'] for nd in nodes
                      if abs((nd['x'] if ln['fam'] == 'X' else nd['y']) - ln['pos']) <= tol]
                if ss:
                    r['s0'], r['s1'] = min(ss), max(ss)
        # re-run span logic with trimmed runs
        sel, bynode = sg_select_columns(X, Y, nodes, o, core_pts, True, near_building)
    beams = sg_build_beams(X, Y, nodes, sel, o)
    # existing columns: those within 300 mm of a proposed column are reported (B19 / user columns)
    # panels, secondary + trimmer beams
    panels = sg_panels(beams, None, plate_fn, [h['poly'] for h in holes], tol)
    extra, nts = sg_add_secondary(beams, panels, o, len(beams))
    notes += nts
    beams += extra
    tb, nts = sg_trimmer_beams([h for h in cores], beams, o, len(beams), tol)
    notes += nts
    beams += tb
    if extra or tb:
        panels = sg_panels(beams, None, plate_fn, [h['poly'] for h in holes], tol)
    # unused junctions
    used = set(sel)
    unused = []
    for nd in nodes:
        if nd['key'] in used or nd['type'] in ('through',):
            continue
        unused.append({'x': nd['x'], 'y': nd['y'], 'type': nd['type'],
                       'reason': 'no column: %s junction; the beams on every arm are <= %.1f m long and can be carried by the beams they frame into (beam-on-beam)' % (
                           nd['type'], o['max_span'] / 1000.0)})
    cols = []
    for i, (k, v) in enumerate(sorted(sel.items(), key=lambda kv: (round(kv[1]['x'] / 50.0), round(kv[1]['y'] / 50.0)))):
        cols.append({'id': 'C%03d' % (i + 1), 'lx': v['x'], 'ly': v['y'], 'type': v['type'], 'reason': v['reason'], 'mandatory': v['mandatory'],
                     'perimeter': bool(v.get('ext')), 'key': k})
    kmap = dict((c['key'], c['id']) for c in cols)
    for b in beams:
        b['ca'] = kmap.get(b.get('ka'))
        b['cb'] = kmap.get(b.get('kb'))
        # carry the line direction of the beam into the world frame (angle)
    # rotate back to the world frame
    def back(p):
        return sg_rot(p, ang)
    ex_cols = geo.get('existing_columns', [])
    for c in cols:
        c['x'], c['y'] = back((c['lx'], c['ly']))
        c['existing'] = any(math.hypot(c['x'] - p[0], c['y'] - p[1]) <= 300.0 for p in ex_cols)      # a column of another tool stands here
    for b in beams:
        b['wa'], b['wb'] = back(b['a']), back(b['b'])
    for u in unused:
        u['wx'], u['wy'] = back((u['x'], u['y']))
    for p in panels:
        p['poly_w'] = [back(q) for q in ((p['x0'], p['y0']), (p['x1'], p['y0']), (p['x1'], p['y1']), (p['x0'], p['y1']))]
    plate_area = sum(sg_poly_area(pl) for pl in plate_polys) / 1e6
    panel_area = sum(p['area_m2'] for p in panels)
    hole_area = sum(h['area'] for h in holes)
    overhang = max(0.0, plate_area - hole_area - panel_area)
    if overhang > 0.5:
        notes.append('%.1f m2 of floor lies outside the beam frame (balcony / cantilever / uncovered corridor): NOT analysed, check by hand.' % overhang)
    return {'ok': True, 'angle': ang, 'source': 'GRIDS' if use_grid else 'WALLS', 'cols': cols, 'beams': beams, 'panels': panels, 'unused': unused,
            'warnings': warn, 'notes': notes, 'plate_area': plate_area, 'panel_area': panel_area, 'overhang': overhang,
            'holes': holes, 'plate_polys': plate_polys, 'options': o}
