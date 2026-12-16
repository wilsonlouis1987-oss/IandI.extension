# -*- coding: utf-8 -*-
# B27 FAMILY GENERATOR - the family described as numbers (no Revit here, so it can be tested anywhere):
# parameters + formulas, reference planes that hang from each other, and boxes between those planes.
# Also: reading a CAD elevation (DXF segments), flex check, preview polygons, design checks.
# Runs in IronPython 2.7 and CPython 3.
from __future__ import division
import math, os, re

CATEGORIES = [
    ('WINDOW', 'Window (wall hosted, cuts the wall)'),
    ('PANEL', 'Face-based panel / screen (wall, ceiling, floor, facade face)'),
    ('CEILING', 'Ceiling based - diagonal wood lattice coffer'),
]
TEMPLATES = {'WINDOW': 'Metric Window.rft', 'PANEL': 'Metric Generic Model face based.rft',
             'CEILING': 'Metric Generic Model ceiling based.rft'}
INFILLS = ['GLASS', 'SOLID', 'NONE']

# name -> (red, green, blue, transparency %)
MATERIALS = [
    ('Aluminium - Anodised', 168, 172, 176, 0),
    ('Aluminium - Black', 40, 40, 42, 0),
    ('uPVC - White', 235, 235, 232, 0),
    ('Timber - Teak', 150, 96, 48, 0),
    ('Timber - Oak', 188, 150, 100, 0),
    ('Steel - Painted Grey', 110, 112, 116, 0),
    ('Glass - Clear', 170, 205, 220, 70),
    ('Glass - Tinted', 90, 140, 150, 55),
    ('Glass - Frosted', 215, 225, 228, 30),
    ('GRC - Off White', 220, 214, 200, 0),
    ('Stone - Sandstone', 196, 160, 120, 0),
    ('Gypsum - White', 240, 240, 238, 0),
    ('Corten Steel', 150, 80, 48, 0),
    ('Timber - Walnut', 112, 64, 36, 0),
    ('Light - Warm White', 255, 214, 150, 0),
]


def material_rgb(name):
    for m in MATERIALS:
        if m[0] == name:
            return m[1:]
    return (180, 180, 180, 0)


def default_settings(category='WINDOW'):
    s = {'category': category, 'name': '', 'width': 1500.0, 'height': 1200.0, 'frame_w': 60.0, 'frame_d': 100.0,
         'mullion_w': 50.0, 'mullion_d': 80.0, 'infill': 'GLASS', 'infill_t': 12.0, 'setback': 60.0, 'sill': 900.0,
         'bays_x': '2', 'bays_y': '1', 'mat_frame': 'Aluminium - Anodised', 'mat_mullion': 'Aluminium - Anodised',
         'mat_infill': 'Glass - Clear'}
    if category == 'PANEL':
        s.update({'width': 1200.0, 'height': 2400.0, 'frame_w': 50.0, 'frame_d': 50.0, 'mullion_w': 40.0,
                  'mullion_d': 40.0, 'infill': 'NONE', 'bays_x': '8', 'bays_y': '1', 'mat_frame': 'Timber - Teak',
                  'mat_mullion': 'Timber - Teak', 'mat_infill': 'Gypsum - White'})
    if category == 'CEILING':            # assumed sizes (not measured from any photo), all editable
        s.update({'width': 4500.0, 'height': 3600.0, 'frame_w': 300.0, 'frame_d': 150.0, 'mullion_w': 100.0,
                  'mullion_d': 75.0, 'bays_x': '750', 'bays_y': '1', 'sill': 45.0, 'infill': 'SOLID',
                  'infill_t': 12.0, 'setback': 60.0, 'mat_frame': 'Gypsum - White',
                  'mat_mullion': 'Timber - Teak', 'mat_infill': 'Gypsum - White'})
    return s


# ------------------------------------------------------------------ divisions
def parse_bays(text):
    """'3' -> [1, 1, 1] (3 equal bays); '600, 900, 600' -> those proportions; '' -> [1]"""
    t = str(text or '').strip()
    if not t:
        return [1.0]
    parts = [p for p in re.split(r'[,;+/\s]+', t) if p]
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        raise ValueError('Divisions: give a number of equal bays (3) or the bay sizes (600, 900, 600) - got "%s"' % t)
    if len(nums) == 1:
        n = nums[0]
        if n != int(n) or n < 1 or n > 60:
            raise ValueError('Number of equal bays must be a whole number from 1 to 60 - got "%s"' % t)
        return [1.0] * int(n)
    if any(v <= 0 for v in nums):
        raise ValueError('Bay sizes must be more than zero - got "%s"' % t)
    if len(nums) > 60:
        raise ValueError('Too many bays (max 60)')
    return nums


def _equal(bays):
    return max(bays) - min(bays) <= 0.005 * max(bays)


# ------------------------------------------------------------------ the family spec
def _num(s, key, label, low, high):
    try:
        v = float(s[key])
    except (ValueError, TypeError, KeyError):
        raise ValueError('%s: type a number in mm' % label)
    if not (low <= v <= high):
        raise ValueError('%s must be between %g and %g mm (got %g)' % (label, low, high, v))
    return v


def build_spec(settings):
    """-> {'params': [..], 'planes': [..], 'solids': [..], 'category', 'values'}.  Raises ValueError with plain text."""
    s = dict(settings)
    cat = s.get('category')
    if cat not in TEMPLATES:
        raise ValueError('Unknown family category: %s' % cat)
    if cat == 'CEILING':
        return build_ceiling(s)
    win = cat == 'WINDOW'
    infill = s.get('infill', 'GLASS')
    if infill not in INFILLS:
        raise ValueError('Infill must be GLASS, SOLID or NONE')
    W = _num(s, 'width', 'Width', 100, 30000)
    H = _num(s, 'height', 'Height', 100, 30000)
    FW = _num(s, 'frame_w', 'Frame width', 5, 1000)
    FD = _num(s, 'frame_d', 'Frame depth', 5, 1000)
    bx = parse_bays(s.get('bays_x'))
    by = parse_bays(s.get('bays_y'))
    nx, ny = len(bx) - 1, len(by) - 1
    div = nx + ny > 0
    MW = _num(s, 'mullion_w', 'Mullion / member width', 3, 1000) if div else float(s.get('mullion_w') or 50)
    MD = _num(s, 'mullion_d', 'Mullion / member depth', 3, 1000) if div else float(s.get('mullion_d') or 50)
    IT = _num(s, 'infill_t', 'Infill thickness', 1, 500) if infill != 'NONE' else 0.0
    SB = _num(s, 'setback', 'Setback from outside face', 1, 600) if win else 0.0
    if W - 2 * FW - nx * MW < (nx + 1) * 10:
        raise ValueError('The frame and %d vertical members do not fit in a width of %g mm' % (nx, W))
    if H - 2 * FW - ny * MW < (ny + 1) * 10:
        raise ValueError('The frame and %d horizontal members do not fit in a height of %g mm' % (ny, H))
    if infill != 'NONE' and IT > FD:
        raise ValueError('Infill thickness (%g) is more than the frame depth (%g)' % (IT, FD))

    params, planes, solids = [], [], []

    def P(name, value=None, formula=None, kind='length', group='geometry', builtin=False):
        params.append({'name': name, 'value': value, 'formula': formula, 'kind': kind, 'group': group,
                       'builtin': builtin})

    def PL(pid, axis, kind, ref=None, param=None, sign=1, template=False):
        planes.append({'id': pid, 'axis': axis, 'kind': kind, 'ref': ref, 'param': param, 'sign': sign,
                       'template': template})

    P('Width', W, builtin=win)
    P('Height', H, builtin=win)
    P('Frame Width', FW)
    P('Frame Depth', FD)
    if div:
        P('Mullion Width' if win else 'Member Width', MW)
        P('Mullion Depth' if win else 'Member Depth', MD)
    mw_name = 'Mullion Width' if win else 'Member Width'
    md_name = 'Mullion Depth' if win else 'Member Depth'
    infill_word = 'Glass' if infill == 'GLASS' else 'Infill'
    if infill != 'NONE':
        P(infill_word + ' Thickness', IT)
    if win:
        P('Setback From Outside', SB)
    P('Half Frame Depth', formula='Frame Depth / 2', group='other')
    P('Clear Width', formula='Width - 2 * Frame Width', group='other')
    P('Clear Height', formula='Height - 2 * Frame Width', group='other')

    def bay_params(bays, n, clear, word):
        names = []
        if n == 0:
            return names
        free = '(%s - %d * %s)' % (clear, n, mw_name)
        if _equal(bays):
            nm = word
            P(nm, formula='%s / %d' % (free, n + 1), group='other')
            return [nm] * (n + 1)
        total = sum(bays)
        for i, b in enumerate(bays[:-1]):
            nm = '%s %d' % (word, i + 1)
            P(nm, formula='%s * %.6f' % (free, b / total), group='other')
            names.append(nm)
        return names

    xnames = bay_params(bx, nx, 'Clear Width', 'Bay Width')
    ynames = bay_params(by, ny, 'Clear Height', 'Row Height')

    P('Frame Material', s.get('mat_frame'), kind='material', group='materials')
    if div:
        P(('Mullion' if win else 'Member') + ' Material', s.get('mat_mullion'), kind='material', group='materials')
    if infill != 'NONE':
        P(infill_word + ' Material', s.get('mat_infill'), kind='material', group='materials')
    mat_div = ('Mullion' if win else 'Member') + ' Material'

    # width: centre -> left / right
    PL('U0', 'u', 'origin', template=True)
    PL('L', 'u', 'sym', 'U0', 'Width', -1, template=True)
    PL('R', 'u', 'sym', 'U0', 'Width', 1, template=True)
    PL('FL', 'u', 'offset', 'L', 'Frame Width', 1)
    PL('FR', 'u', 'offset', 'R', 'Frame Width', -1)
    # height: window = sill + height; panel = centred
    if win:
        PL('B', 'v', 'origin', template=True)
        PL('T', 'v', 'offset', 'B', 'Height', 1, template=True)
    else:
        PL('V0', 'v', 'origin', template=True)
        PL('B', 'v', 'sym', 'V0', 'Height', -1)
        PL('T', 'v', 'sym', 'V0', 'Height', 1)
    PL('FB', 'v', 'offset', 'B', 'Frame Width', 1)
    PL('FT', 'v', 'offset', 'T', 'Frame Width', -1)
    # depth: window = outside wall face -> set back; panel = host face
    PL('W0', 'w', 'origin', template=True)
    if win:
        PL('D0', 'w', 'offset', 'W0', 'Setback From Outside', 1)
    else:
        planes.append({'id': 'D0', 'axis': 'w', 'kind': 'same', 'ref': 'W0', 'param': None, 'sign': 1,
                       'template': True})
    PL('D1', 'w', 'offset', 'D0', 'Frame Depth', 1)
    if div or infill != 'NONE':
        PL('DC', 'w', 'offset', 'D0', 'Half Frame Depth', 1)
    if div:
        PL('M0', 'w', 'sym', 'DC', md_name, -1)
        PL('M1', 'w', 'sym', 'DC', md_name, 1)
    if infill != 'NONE':
        PL('G0', 'w', 'sym', 'DC', infill_word + ' Thickness', -1)
        PL('G1', 'w', 'sym', 'DC', infill_word + ' Thickness', 1)

    def chain(start, axis, names, n, tag):
        edges, prev = [], start
        for i in range(n):
            a, b = '%s%da' % (tag, i + 1), '%s%db' % (tag, i + 1)
            PL(a, axis, 'offset', prev, names[i], 1)
            PL(b, axis, 'offset', a, mw_name, 1)
            edges.append((a, b))
            prev = b
        return edges

    xe = chain('FL', 'u', xnames, nx, 'X')
    ye = chain('FB', 'v', ynames, ny, 'Y')
    xcells = list(zip(['FL'] + [e[1] for e in xe], [e[0] for e in xe] + ['FR']))
    ycells = list(zip(['FB'] + [e[1] for e in ye], [e[0] for e in ye] + ['FT']))

    def S(name, u, v, w, mat, sub):
        solids.append({'name': name, 'u': u, 'v': v, 'w': w, 'mat': mat, 'sub': sub})

    S('Jamb Left', ('L', 'FL'), ('B', 'T'), ('D0', 'D1'), 'Frame Material', 'Frame')
    S('Jamb Right', ('FR', 'R'), ('B', 'T'), ('D0', 'D1'), 'Frame Material', 'Frame')
    S('Frame Bottom', ('FL', 'FR'), ('B', 'FB'), ('D0', 'D1'), 'Frame Material', 'Frame')
    S('Frame Top', ('FL', 'FR'), ('FT', 'T'), ('D0', 'D1'), 'Frame Material', 'Frame')
    mword = 'Mullion' if win else 'Member'
    for i, (a, b) in enumerate(xe):
        S('%s V%d' % (mword, i + 1), (a, b), ('FB', 'FT'), ('M0', 'M1'), mat_div, mword)
    for j, (a, b) in enumerate(ye):
        for i, (c0, c1) in enumerate(xcells):          # cut between the verticals: no overlapping solids
            S('%s H%d-%d' % (mword, j + 1, i + 1), (c0, c1), (a, b), ('M0', 'M1'), mat_div, mword)
    if infill != 'NONE':
        for i, (c0, c1) in enumerate(xcells):
            for j, (r0, r1) in enumerate(ycells):
                S('%s %d-%d' % (infill_word, i + 1, j + 1), (c0, c1), (r0, r1), ('G0', 'G1'),
                  infill_word + ' Material', infill_word)
    if len(solids) > 400:
        raise ValueError('%d separate pieces is too heavy for one family - use fewer bays / rows' % len(solids))

    spec = {'category': cat, 'params': params, 'planes': planes, 'solids': solids, 'settings': s,
            'infill': infill}
    spec['values'] = evaluate(spec)
    return spec


# ------------------------------------------------------------------ ceiling: diagonal timber lattice in a tray
# settings reused: width, height (= length), frame_w (= border), frame_d (= tray drop), mullion_w / mullion_d
# (= beam width / depth), bays_x (= beam spacing, square to the beams), sill (= beam angle), infill_t (= panel
# thickness), setback (= light ledge each side of a beam, 0 = none)
LIGHT_T = 10.0


def _clip(poly, nx, ny, c):
    """part of a convex polygon where nx*x + ny*y <= c"""
    out = []
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        da, db = nx * a[0] + ny * a[1] - c, nx * b[0] + ny * b[1] - c
        if da <= 1e-9:
            out.append(a)
        if (da < -1e-9 and db > 1e-9) or (da > 1e-9 and db < -1e-9):
            t = da / (da - db)
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def poly_area(p):
    return abs(sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p)))) / 2.0


def _tidy(p):
    """drop corners closer than 2 mm (Revit cannot draw such short lines) and slivers"""
    out = []
    for q in p:
        if not out or abs(q[0] - out[-1][0]) + abs(q[1] - out[-1][1]) > 2.0:
            out.append(q)
    while len(out) > 2 and abs(out[0][0] - out[-1][0]) + abs(out[0][1] - out[-1][1]) <= 2.0:
        out.pop()
    return out if len(out) >= 3 and poly_area(out) > 1500.0 else None


def lattice(inner_u, inner_v, spacing, angle, width):
    """two families of strips at +angle and -angle, clipped to the inner rectangle; the second family is cut where it
    crosses the first, so no two pieces overlap -> (first, second) lists of polygons, centred on 0,0"""
    hu, hv = inner_u / 2.0, inner_v / 2.0
    rect = [(-hu, -hv), (hu, -hv), (hu, hv), (-hu, hv)]
    a = math.radians(angle)
    normals = [(-math.sin(a), math.cos(a)), (math.sin(a), math.cos(a))]
    half = width / 2.0
    offsets = []
    for nx, ny in normals:
        reach = abs(nx) * hu + abs(ny) * hv
        k = int(reach / spacing) + 1
        offsets.append([i * spacing for i in range(-k, k + 1) if abs(i * spacing) < reach + half])

    def strip(poly, n, c):
        poly = _clip(poly, n[0], n[1], c + half)
        return _clip(poly, -n[0], -n[1], -(c - half)) if poly else poly

    first, second = [], []
    for c in offsets[0]:
        p = _tidy(strip(rect, normals[0], c))
        if p:
            first.append(p)
    n0 = normals[0]
    for c in offsets[1]:
        base = strip(rect, normals[1], c)
        if not base:
            continue
        edges = [None] + offsets[0] + [None]
        for lo, hi in zip(edges[:-1], edges[1:]):       # the gaps between the strips of the first family
            p = base
            if lo is not None:
                p = _clip(p, -n0[0], -n0[1], -(lo + half))
            if p and hi is not None:
                p = _clip(p, n0[0], n0[1], hi - half)
            p = _tidy(p) if p else None
            if p:
                second.append(p)
    return first, second


def build_ceiling(s):
    W = _num(s, 'width', 'Width', 600, 30000)
    L = _num(s, 'height', 'Length', 600, 30000)
    B = _num(s, 'frame_w', 'Border width', 20, 3000)
    DROP = _num(s, 'frame_d', 'Tray drop', 20, 1000)
    BW = _num(s, 'mullion_w', 'Beam width', 10, 600)
    BD = _num(s, 'mullion_d', 'Beam depth', 5, 600)
    SP = _num(s, 'bays_x', 'Beam spacing', 100, 10000)
    ANG = _num(s, 'sill', 'Beam angle (degrees)', 20, 70)
    PT = _num(s, 'infill_t', 'Panel thickness', 1, 100)
    LEDGE = _num(s, 'setback', 'Light ledge each side', 0, 300)
    if min(W, L) - 2 * B < 300:
        raise ValueError('The border leaves less than 300 mm for the lattice')
    if SP < BW + 2 * LEDGE + 50:
        raise ValueError('Beam spacing must be at least beam width + light ledges + 50 mm (= %g)'
                         % (BW + 2 * LEDGE + 50))
    light = LIGHT_T if LEDGE > 0 else 0.0
    if DROP - PT - BD - light < 1:
        raise ValueError('Tray drop %g is too small for panel %g + beam %g + light strip %g' % (DROP, PT, BD, light))

    params, planes, solids = [], [], []

    def P(name, value, kind='length', group='geometry'):
        params.append({'name': name, 'value': value, 'formula': None, 'kind': kind, 'group': group, 'builtin': False})

    def PL(pid, kind, ref=None, param=None, sign=1):
        planes.append({'id': pid, 'axis': 'w', 'kind': kind, 'ref': ref, 'param': param, 'sign': sign,
                       'template': kind == 'origin'})

    P('Tray Drop', DROP)
    P('Beam Depth', BD)
    P('Panel Thickness', PT)
    if light:
        P('Light Strip Thickness', light)
    P('Border Material', s.get('mat_frame'), 'material', 'materials')
    P('Beam Material', s.get('mat_mullion'), 'material', 'materials')
    P('Panel Material', s.get('mat_infill'), 'material', 'materials')
    if light:
        P('Light Material', 'Light - Warm White', 'material', 'materials')

    # w = distance DOWN from the underside of the host ceiling
    PL('W0', 'origin')
    PL('P1', 'offset', 'W0', 'Panel Thickness')
    PL('D1', 'offset', 'W0', 'Tray Drop')
    PL('BT', 'offset', 'D1', 'Beam Depth', -1)
    if light:
        PL('LT', 'offset', 'BT', 'Light Strip Thickness', -1)

    def S(name, poly, w, mat, sub):
        solids.append({'name': name, 'poly': poly, 'u': None, 'v': None, 'w': w, 'mat': mat, 'sub': sub})

    def box(u0, v0, u1, v1):
        return [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]

    hu, hv, iu, iv = W / 2.0, L / 2.0, W / 2.0 - B, L / 2.0 - B
    S('Border Left', box(-hu, -hv, -iu, hv), ('W0', 'D1'), 'Border Material', 'Border')
    S('Border Right', box(iu, -hv, hu, hv), ('W0', 'D1'), 'Border Material', 'Border')
    S('Border Bottom', box(-iu, -hv, iu, -iv), ('W0', 'D1'), 'Border Material', 'Border')
    S('Border Top', box(-iu, iv, iu, hv), ('W0', 'D1'), 'Border Material', 'Border')
    S('Back Panel', box(-iu, -iv, iu, iv), ('W0', 'P1'), 'Panel Material', 'Panel')
    first, second = lattice(2 * iu, 2 * iv, SP, ANG, BW)
    for i, p in enumerate(first):
        S('Beam A%d' % (i + 1), p, ('BT', 'D1'), 'Beam Material', 'Beam')
    for i, p in enumerate(second):
        S('Beam B%d' % (i + 1), p, ('BT', 'D1'), 'Beam Material', 'Beam')
    if light:
        la, lb = lattice(2 * iu, 2 * iv, SP, ANG, BW + 2 * LEDGE)
        for i, p in enumerate(la):
            S('Light A%d' % (i + 1), p, ('LT', 'BT'), 'Light Material', 'Light')
        for i, p in enumerate(lb):
            S('Light B%d' % (i + 1), p, ('LT', 'BT'), 'Light Material', 'Light')
    if len(solids) > 600:
        raise ValueError('%d separate pieces is too heavy for one family - use a wider beam spacing' % len(solids))
    spec = {'category': 'CEILING', 'params': params, 'planes': planes, 'solids': solids, 'settings': s,
            'infill': 'SOLID', 'plan': (W, L)}
    spec['values'] = evaluate(spec)
    return spec


# ------------------------------------------------------------------ numbers from the spec (used by preview and flex)
def evaluate(spec, changes=None):
    """parameter values in mm after the formulas, with some inputs changed"""
    vals = {}
    for p in spec['params']:
        if p['kind'] == 'length' and p['formula'] is None:
            vals[p['name']] = float(p['value'])
    vals.update(changes or {})
    names = sorted([p['name'] for p in spec['params'] if p['kind'] == 'length'], key=len, reverse=True)
    keys = dict((n, '_p%d_' % i) for i, n in enumerate(names))
    for p in spec['params']:
        if p['kind'] != 'length' or p['formula'] is None:
            continue
        expr = p['formula']
        for n in names:
            expr = expr.replace(n, keys[n])
        env = dict((keys[n], vals[n]) for n in vals)
        vals[p['name']] = eval(expr, {'__builtins__': {}}, env)
    return vals


def positions(spec, vals):
    pos = {}
    for pl in spec['planes']:
        if pl['kind'] == 'origin':
            pos[pl['id']] = 0.0
        elif pl['kind'] == 'same':
            pos[pl['id']] = pos[pl['ref']]
        elif pl['kind'] == 'offset':
            pos[pl['id']] = pos[pl['ref']] + pl['sign'] * vals[pl['param']]
        else:
            pos[pl['id']] = pos[pl['ref']] + pl['sign'] * vals[pl['param']] / 2.0
    return pos


def boxes(spec, changes=None):
    """-> [(name, (u0, u1), (v0, v1), (w0, w1), material param, subcategory)] in mm, low value first"""
    pos = positions(spec, evaluate(spec, changes))
    out = []
    for s in spec['solids']:
        b = []
        for k, ax in enumerate(('u', 'v', 'w')):
            if s.get('poly') and ax != 'w':
                a, c = min(q[k] for q in s['poly']), max(q[k] for q in s['poly'])
            else:
                a, c = pos[s[ax][0]], pos[s[ax][1]]
            b.append((min(a, c), max(a, c)))
        out.append((s['name'], b[0], b[1], b[2], s['mat'], s['sub']))
    return out


def problems(spec, changes=None):
    """geometry that would break for these sizes (empty list = fine)"""
    vals = evaluate(spec, changes)
    bad = []
    for p in spec['params']:
        if p['kind'] == 'length' and vals[p['name']] < 0.9:
            bad.append('%s would become %.1f mm' % (p['name'], vals[p['name']]))
    pos = positions(spec, vals)
    for s in spec['solids']:
        for ax in (('w',) if s.get('poly') else ('u', 'v', 'w')):
            if pos[s[ax][1]] - pos[s[ax][0]] < 0.9:
                bad.append('%s would have no size' % s['name'])
                break
    return bad


def flex_cases(spec):
    """[(title, {param: new value})] - each one is applied alone on top of the original values"""
    v = spec['values']
    if spec['category'] == 'CEILING':      # the plan layout is not parametric: only depths are flexed
        cases = [('Tray Drop + 80', {'Tray Drop': v['Tray Drop'] + 80}),
                 ('Beam Depth + 25', {'Tray Drop': v['Tray Drop'] + 40, 'Beam Depth': v['Beam Depth'] + 25}),
                 ('Beam Depth - 20', {'Beam Depth': max(5.0, v['Beam Depth'] - 20)}),
                 ('Panel Thickness + 6', {'Panel Thickness': v['Panel Thickness'] + 6})]
        return [c for c in cases if not problems(spec, c[1])]
    cases = [('Width x 1.5', {'Width': round(v['Width'] * 1.5)}),
             ('Height x 1.4', {'Height': round(v['Height'] * 1.4)}),
             ('Width x 0.8 + Height x 0.8', {'Width': round(v['Width'] * 0.8), 'Height': round(v['Height'] * 0.8)}),
             ('Frame Depth + 40', {'Frame Depth': v['Frame Depth'] + 40}),
             ('Frame Width + 15', {'Frame Width': v['Frame Width'] + 15})]
    extra = [('Mullion Width', 10), ('Member Width', 8), ('Mullion Depth', -15), ('Member Depth', 12),
             ('Glass Thickness', 6), ('Infill Thickness', 6), ('Setback From Outside', 30)]
    for n, d in extra:
        if n in v:
            cases.append(('%s %+d' % (n, d), {n: max(2.0, v[n] + d)}))
    return [c for c in cases if not problems(spec, c[1])]


# ------------------------------------------------------------------ preview: flat polygons (front view and 3D view)
def preview(spec, mode='front'):
    """-> ([(points [(x, y)], (r, g, b, a))] in drawing order, y upwards, mm)"""
    mats = dict((p['name'], p['value']) for p in spec['params'] if p['kind'] == 'material')
    if spec['category'] == 'CEILING':
        return _preview_ceiling(spec, mats, mode)
    k = 0.0 if mode == 'front' else 0.5
    ang = math.radians(35)
    dx, dy = k * math.cos(ang), k * math.sin(ang)
    win = spec['category'] == 'WINDOW'
    front_low = win                              # window: small w = outside face = towards the viewer
    items = boxes(spec)
    wmax = max(b[3][1] for b in items)
    wmin = min(b[3][0] for b in items)
    polys = []

    def depth(w):                                # how far behind the front of the family
        return (w - wmin) if front_low else (wmax - w)

    def pr(u, v, w):
        d = depth(w)
        return (u + d * dx, v + d * dy)

    def key(b):
        d = max(depth(b[3][0]), depth(b[3][1]))
        near = min(depth(b[3][0]), depth(b[3][1]))
        return (-near, -d, b[1][0] + b[2][0])

    for name, u, v, w, mat, sub in sorted(items, key=key):
        r, g, bl, tr = material_rgb(mats.get(mat))
        a = int(255 * (100 - tr) / 100.0)
        wf, wb = (w[0], w[1]) if front_low else (w[1], w[0])
        if mode != 'front':
            polys.append(([pr(u[0], v[1], wf), pr(u[1], v[1], wf), pr(u[1], v[1], wb), pr(u[0], v[1], wb)],
                          (min(255, r + 30), min(255, g + 30), min(255, bl + 30), a)))
            polys.append(([pr(u[1], v[0], wf), pr(u[1], v[1], wf), pr(u[1], v[1], wb), pr(u[1], v[0], wb)],
                          (int(r * 0.7), int(g * 0.7), int(bl * 0.7), a)))
        polys.append(([pr(u[0], v[0], wf), pr(u[1], v[0], wf), pr(u[1], v[1], wf), pr(u[0], v[1], wf)],
                      (r, g, bl, a)))
    return polys


def _preview_ceiling(spec, mats, mode):
    """front = looking straight up; 3d = tilted view from below"""
    pos = positions(spec, spec['values'])
    flat = mode == 'front'

    def pr(u, v, w):
        return (u, v) if flat else (u + 0.30 * v, 0.65 * v - 1.0 * w)

    def shade(rgb, k, a):
        return (min(255, int(rgb[0] * k)), min(255, int(rgb[1] * k)), min(255, int(rgb[2] * k)), a)

    polys = []
    order = sorted(spec['solids'], key=lambda s: (pos[s['w'][1]], pos[s['w'][0]],
                                                  -sum(q[1] for q in s['poly']) / len(s['poly'])))
    for s in order:
        rgb = material_rgb(mats.get(s['mat']))[:3]
        w0, w1 = pos[s['w'][0]], pos[s['w'][1]]
        pts = s['poly']
        if not flat:
            for i in range(len(pts)):
                a, b = pts[i], pts[(i + 1) % len(pts)]
                polys.append(([pr(a[0], a[1], w0), pr(b[0], b[1], w0), pr(b[0], b[1], w1), pr(a[0], a[1], w1)],
                              shade(rgb, 0.65, 255)))
        tone = 0.86 if s['sub'] == 'Panel' else 1.0
        polys.append(([pr(q[0], q[1], w1) for q in pts], shade(rgb, tone, 255)))
    return polys


# ------------------------------------------------------------------ design checks (built-in rules, nothing sent out)
def suggest(spec):
    s, v = spec['settings'], spec['values']
    out = []
    if spec['category'] == 'CEILING':
        sp, bw = float(s['bays_x']), float(s['mullion_w'])
        out.append('Clear coffer between beams is about %.0f mm.' % (sp - bw))
        if v['Tray Drop'] > 200:
            out.append('Check the clear room height under a %.0f mm drop.' % v['Tray Drop'])
        if float(s['setback']) == 0:
            out.append('A light ledge of 50-75 mm gives the soft glow around each coffer.')
        out.append('Idea: a second light strip on the inner edge of the border, and a darker back panel for depth.')
        out.append('The light strip is shape and material only: add lighting fixtures for real light / lux.')
        return out
    win = spec['category'] == 'WINDOW'
    cells = [b for b in boxes(spec) if b[5] in ('Glass', 'Infill')]
    if win:
        if cells:
            cw = max(b[1][1] - b[1][0] for b in cells)
            ch = max(b[2][1] - b[2][0] for b in cells)
            if cw > 1200:
                out.append('A pane is %.0f mm wide: add a mullion (or check glass thickness with the supplier).' % cw)
            if cw * ch / 1e6 > 2.0 and v.get('Glass Thickness', 0) < 8:
                out.append('A pane is %.2f m2 with %.0f mm glass: use thicker / toughened glass.'
                           % (cw * ch / 1e6, v.get('Glass Thickness', 0)))
            if float(s.get('sill') or 900) < 800 and ch > 600:
                out.append('Sill below 800 mm: check safety glass / guard rail rules for this building.')
        if v.get('Setback From Outside', 0) < 40:
            out.append('A deeper setback (75-100 mm) gives a drip and shade at the head.')
        if v['Width'] >= 2400 and len(parse_bays(s.get('bays_x'))) < 3:
            out.append('Wide opening: three bays (fixed centre, opening sides) usually proportions better.')
        if v['Height'] > 1800 and len(parse_bays(s.get('bays_y'))) < 2:
            out.append('Tall window: a transom at about 2100 mm above floor gives a ventilator light.')
        out.append('Idea: add a projecting sill or box frame 150-250 mm deep for facade shading.')
    else:
        solids = [b for b in boxes(spec) if b[5] == 'Member' and b[0].startswith('Member V')]
        if solids:
            n = len(solids)
            gap = (v['Clear Width'] - n * v['Member Width']) / (n + 1)
            open_pc = 100.0 * gap * (n + 1) / v['Width']
            out.append('Screen is about %.0f%% open, gap %.0f mm between verticals.' % (open_pc, gap))
            if 100 <= gap <= 125:
                pass
            elif gap > 125:
                out.append('Where a screen guards a drop, gaps are usually kept at 100 mm or less.')
            if v['Member Depth'] < gap * 0.5:
                out.append('Deeper members (about %.0f mm) would give more privacy and shade at an angle.' % (gap * 0.7))
        if v['Height'] > 2700:
            out.append('Taller than 2700 mm: add a horizontal member and a fixing at mid height.')
        out.append('Idea: unequal bays (for example 1,2,1,3) give a rhythm without extra cost.')
    return out


# ------------------------------------------------------------------ DXF -> line pieces
UNIT_BY_INSUNITS = {1: 25.4, 2: 304.8, 4: 1.0, 5: 10.0, 6: 1000.0}
SKIP_LAYERS = re.compile(r'dim|text|anno|hatch|cent|grid|title|border|note|defpoints|level|axis', re.I)


def _pairs(path):
    if str is bytes:
        fh = open(path, 'r')
    else:
        import io
        fh = io.open(path, 'r', encoding='utf-8', errors='ignore')
    try:
        while True:
            c = fh.readline()
            if not c:
                return
            val = fh.readline()
            try:
                yield int(c.strip()), val.rstrip('\r\n')
            except ValueError:
                continue
    finally:
        fh.close()


def read_dxf_lines(path):
    """-> ([((x0, y0), (x1, y1), layer)], mm per drawing unit or None, curved entities skipped)"""
    ents, blocks = [], {}
    section, block, cur, unit_next, units, curves = None, None, None, False, None, 0
    poly = None                                  # old-style POLYLINE being collected

    def keep(e):
        if section == 'BLOCKS' and block is not None:
            blocks[block].append(e)
        elif section == 'ENTITIES':
            ents.append(e)

    it = _pairs(path)
    for code, val in it:
        if code == 9:
            unit_next = val.strip() == '$INSUNITS'
            continue
        if unit_next and code == 70:
            units = UNIT_BY_INSUNITS.get(int(val.strip() or 0))
            unit_next = False
            continue
        if code == 0:
            val = val.strip()
            if cur is not None:
                if cur['t'] == 'VERTEX' and poly is not None:
                    poly['pts'].append((cur.get('x', 0.0), cur.get('y', 0.0)))
                elif cur['t'] == 'POLYLINE':
                    poly = cur
                elif cur['t'] != 'BLOCK':
                    keep(cur)
                cur = None
            if val == 'SEQEND' and poly is not None:
                keep(poly)
                poly = None
            elif val == 'SECTION':
                try:
                    section = next(it)[1].strip()
                except StopIteration:
                    break
            elif val == 'ENDSEC':
                section = None
            elif val == 'ENDBLK':
                block = None
            elif section == 'BLOCKS' and val == 'BLOCK':
                cur = {'t': 'BLOCK'}
            elif section in ('ENTITIES', 'BLOCKS'):
                if val in ('LINE', 'LWPOLYLINE', 'INSERT', 'POLYLINE', 'VERTEX'):
                    cur = {'t': val, 'pts': [], 'layer': '0', 'flags': 0, 'sx': 1.0, 'sy': 1.0, 'rot': 0.0}
                elif val in ('ARC', 'CIRCLE', 'ELLIPSE', 'SPLINE'):
                    curves += 1
            continue
        if cur is None:
            continue
        try:
            if cur['t'] == 'BLOCK':
                if code == 2:
                    block = val.strip()
                    blocks.setdefault(block, [])
                    cur = None
                continue
            t = cur['t']
            if code == 8:
                cur['layer'] = val.strip()
            elif code == 10:
                if t == 'LWPOLYLINE':
                    cur['pts'].append((float(val), 0.0))
                else:
                    cur['x'] = float(val)
            elif code == 20:
                if t == 'LWPOLYLINE' and cur['pts']:
                    cur['pts'][-1] = (cur['pts'][-1][0], float(val))
                else:
                    cur['y'] = float(val)
            elif code == 11:
                cur['x1'] = float(val)
            elif code == 21:
                cur['y1'] = float(val)
            elif code == 70:
                cur['flags'] = int(val.strip())
            elif code == 2 and t == 'INSERT':
                cur['b'] = val.strip()
            elif code == 41:
                cur['sx'] = float(val)
            elif code == 42 and t == 'INSERT':
                cur['sy'] = float(val)
            elif code == 42 and t in ('LWPOLYLINE', 'VERTEX'):
                if float(val):
                    curves += 1
            elif code == 50 and t == 'INSERT':
                cur['rot'] = float(val)
        except ValueError:
            pass

    segs = []

    def emit(lst, xf, layer_in, depth):
        for e in lst:
            layer = e.get('layer', '0')
            if layer == '0' and layer_in:
                layer = layer_in
            t = e['t']
            if t == 'LINE' and 'x' in e and 'x1' in e:
                segs.append((xf(e['x'], e.get('y', 0.0)), xf(e['x1'], e.get('y1', 0.0)), layer))
            elif t in ('LWPOLYLINE', 'POLYLINE'):
                pts = e['pts']
                if e['flags'] & 1 and len(pts) > 2:
                    pts = pts + [pts[0]]
                for i in range(len(pts) - 1):
                    segs.append((xf(*pts[i]), xf(*pts[i + 1]), layer))
            elif t == 'INSERT' and depth < 4 and e.get('b') in blocks:
                c, sn = math.cos(math.radians(e['rot'])), math.sin(math.radians(e['rot']))

                def xf2(px, py, xf=xf, c=c, sn=sn, ix=e.get('x', 0.0), iy=e.get('y', 0.0), sx=e['sx'], sy=e['sy']):
                    qx, qy = px * sx, py * sy
                    return xf(ix + qx * c - qy * sn, iy + qx * sn + qy * c)
                emit(blocks[e['b']], xf2, layer, depth + 1)

    emit(ents, lambda x, y: (x, y), None, 0)
    return segs, units, curves


# ------------------------------------------------------------------ CAD elevation -> frame and divisions
def layer_names(segs):
    return sorted(set(s[2] for s in segs))


def _ortho(segs, layer_text):
    """horizontal and vertical pieces: H = (y, x0, x1), V = (x, y0, y1)"""
    want = str(layer_text or '').strip().lower()
    if want in ('', 'auto'):
        use = [s for s in segs if not SKIP_LAYERS.search(s[2])]
    else:
        keys = [k.strip() for k in want.split(',') if k.strip()]
        use = [s for s in segs if any(k in s[2].lower() for k in keys)]
    H, V, slant = [], [], 0
    for (x0, y0), (x1, y1), _l in use:
        dx, dy = abs(x1 - x0), abs(y1 - y0)
        if dx + dy < 1e-6:
            continue
        if dy <= 0.01 * dx:
            H.append(((y0 + y1) / 2.0, min(x0, x1), max(x0, x1)))
        elif dx <= 0.01 * dy:
            V.append(((x0 + x1) / 2.0, min(y0, y1), max(y0, y1)))
        else:
            slant += 1
    return H, V, slant


def _groups(H, V, tol):
    """connected pieces -> separate objects, biggest first: [(x0, y0, x1, y1, count)]"""
    rects = [(a, y, b, y) for y, a, b in H] + [(x, a, x, b) for x, a, b in V]
    n = len(rects)
    par = list(range(n))

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i

    order = sorted(range(n), key=lambda i: rects[i][0])
    for k, i in enumerate(order):
        a = rects[i]
        for j in order[k + 1:]:
            b = rects[j]
            if b[0] > a[2] + tol:
                break
            if b[1] <= a[3] + tol and a[1] <= b[3] + tol:
                par[find(i)] = find(j)
    boxes_ = {}
    for i in range(n):
        r = rects[i]
        k = find(i)
        if k not in boxes_:
            boxes_[k] = [r[0], r[1], r[2], r[3], 1]
        else:
            q = boxes_[k]
            q[0], q[1] = min(q[0], r[0]), min(q[1], r[1])
            q[2], q[3] = max(q[2], r[2]), max(q[3], r[3])
            q[4] += 1
    out = [tuple(q) for q in boxes_.values()]
    # lines lying inside a bigger object belong to it
    out.sort(key=lambda q: -((q[2] - q[0]) * (q[3] - q[1])))
    kept = []
    for q in out:
        if not any(q[0] >= k[0] - tol and q[1] >= k[1] - tol and q[2] <= k[2] + tol and q[3] <= k[3] + tol
                   for k in kept):
            kept.append(q)
    return [q for q in kept if q[2] - q[0] > 50 and q[3] - q[1] > 50]


def _long_lines(lines, lo, hi, a0, a1, share):
    """positions in [lo, hi] whose pieces cover >= share of the span a0..a1 -> sorted positions"""
    items = sorted((p, max(a, a0), min(b, a1)) for p, a, b in lines
                   if lo - 1.0 <= p <= hi + 1.0 and min(b, a1) > max(a, a0))
    clusters = []
    for p, a, b in items:
        if clusters and p - clusters[-1][-1][0] <= 1.0:
            clusters[-1].append((p, a, b))
        else:
            clusters.append([(p, a, b)])
    out = []
    for c in clusters:
        iv = sorted((a, b) for _p, a, b in c)
        total, cur = 0.0, list(iv[0])
        for a, b in iv[1:]:
            if a <= cur[1]:
                cur[1] = max(cur[1], b)
            else:
                total += cur[1] - cur[0]
                cur = [a, b]
        total += cur[1] - cur[0]
        if total >= share * (a1 - a0):
            out.append(sum(p for p, _a, _b in c) / len(c))
    return out


def _median(v):
    v = sorted(v)
    return v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2.0


def _touching(pos, lines, a0, a1):
    """lines that run into the frame at both ends: real member faces (sash outlines stop short of it)"""
    out = []
    for p in pos:
        near = [(a, b) for q, a, b in lines if abs(q - p) <= 1.5]
        if near and min(a for a, _b in near) <= a0 + 3 and max(b for _a, b in near) >= a1 - 3:
            out.append(p)
    return out


def _members(pos, inner0, inner1, notes, word):
    """lines inside the frame -> [(centre, width or None)]"""
    pos = [p for p in pos if inner0 + 2 < p < inner1 - 2]
    if len(pos) >= 2 and len(pos) % 2 == 0:                # face, face, face, face ... of equal members
        widths = [pos[i + 1] - pos[i] for i in range(0, len(pos), 2)]
        if max(widths) <= 250 and max(widths) - min(widths) <= 3:
            return [((pos[i] + pos[i + 1]) / 2.0, pos[i + 1] - pos[i]) for i in range(0, len(pos), 2)]
    cl = []
    for p in pos:
        if cl and p - cl[-1][-1] <= 160:
            cl[-1].append(p)
        else:
            cl.append([p])
    out = []
    for c in cl:
        if c[0] - inner0 <= 120 or inner1 - c[-1] <= 120:
            notes.append('%d %s line(s) close to the frame taken as sash / rebate detail and ignored.' % (len(c), word))
            continue
        if len(c) == 4:
            out.append(((c[1] + c[2]) / 2.0, c[2] - c[1]))
        elif len(c) == 1:
            out.append((c[0], None))
            notes.append('A single %s line found: taken as the centre of a member.' % word)
        else:
            if len(c) > 4:
                notes.append('Many %s lines close together: taken as one wide member - check it.' % word)
            out.append(((c[0] + c[-1]) / 2.0, c[-1] - c[0]))
    return out


def _bays(members, mw, inner0, inner1):
    sizes, at = [], inner0
    for c, _w in members:
        sizes.append(c - mw / 2.0 - at)
        at = c + mw / 2.0
    sizes.append(inner1 - at)
    return sizes


def bay_text(sizes):
    if len(sizes) == 1:
        return '1'
    if max(sizes) - min(sizes) <= max(3.0, 0.02 * max(sizes)):
        return '%d' % len(sizes)
    return ', '.join('%.0f' % v for v in sizes)


def analyse_elevation(segs, unit_mm=None, layer_text='AUTO', pick=0):
    """segments in drawing units -> {'width', 'height', 'frame_w', 'mullion_w', 'bays_x', 'bays_y', 'objects', 'notes'}"""
    notes = []
    if not segs:
        raise ValueError('No lines found in the CAD file.')
    if unit_mm is None:
        xs = [p[0] for s in segs for p in s[:2]]
        ys = [p[1] for s in segs for p in s[:2]]
        ext = max(max(xs) - min(xs), max(ys) - min(ys))
        unit_mm = 1000.0 if ext < 40 else 1.0
        notes.append('The file does not say its units: taken as %s. Change "Units" if the size is wrong.'
                     % ('metres' if unit_mm == 1000.0 else 'millimetres'))
    segs = [((a[0] * unit_mm, a[1] * unit_mm), (b[0] * unit_mm, b[1] * unit_mm), l) for a, b, l in segs]
    H, V, slant = _ortho(segs, layer_text)
    if len(H) + len(V) > 6000:
        raise ValueError('Too many lines (%d). Save only the one element to a new CAD file, or give its layer name.'
                         % (len(H) + len(V)))
    if len(H) < 2 or len(V) < 2:
        raise ValueError('No rectangle found: need horizontal and vertical lines (check the layer filter).')
    if slant:
        notes.append('%d slanted lines ignored (only horizontal / vertical lines are read).' % slant)
    objs = _groups(H, V, 1.0)
    if not objs:
        raise ValueError('No object bigger than 50 mm found - check the units.')
    pick = min(max(0, int(pick)), len(objs) - 1)
    x0, y0, x1, y1, _n = objs[pick]
    W, Hh = x1 - x0, y1 - y0
    if len(objs) > 1:
        notes.append('%d separate objects in the file; number %d (%.0f x %.0f mm) is used.'
                     % (len(objs), pick + 1, W, Hh))
    V = [l for l in V if x0 - 1 <= l[0] <= x1 + 1 and l[2] > y0 and l[1] < y1]
    H = [l for l in H if y0 - 1 <= l[0] <= y1 + 1 and l[2] > x0 and l[1] < x1]

    vx = _long_lines(V, x0, x1, y0, y1, 0.6)
    hy = _long_lines(H, y0, y1, x0, x1, 0.6)
    limit = min(300.0, 0.25 * min(W, Hh))
    sides = []
    for lst, edge, sgn in ((vx, x0, 1), (vx, x1, -1), (hy, y0, 1), (hy, y1, -1)):
        d = sorted(sgn * (p - edge) for p in lst if 5 < sgn * (p - edge) <= limit)
        if d:
            sides.append(d[0])
    if sides:
        fw = _median(sides)
        if len(sides) < 4:
            notes.append('Frame line seen on %d of 4 sides only: check the frame width.' % len(sides))
        if max(sides) - min(sides) > 3:
            notes.append('Frame sides differ (%s mm): one width %.0f is used for all four.'
                         % (', '.join('%.0f' % v for v in sides), fw))
    else:
        fw = 50.0
        notes.append('No inner frame line seen: frame width set to 50 mm - type the right value.')
    ix0, ix1, iy0, iy1 = x0 + fw, x1 - fw, y0 + fw, y1 - fw
    vin = _long_lines(V, ix0 + 2, ix1 - 2, iy0, iy1, 0.6)
    vin = _touching(vin, V, iy0, iy1) or vin
    mv = _members(vin, ix0, ix1, notes, 'vertical')
    hin = _long_lines(H, iy0 + 2, iy1 - 2, ix0, ix1, 0.6)
    hin = _touching(hin, H, ix0, ix1) or hin
    mh = _members(hin, iy0, iy1, notes, 'horizontal')
    widths = [w for _c, w in mv + mh if w]
    mw = _median(widths) if widths else min(fw, 50.0)
    if widths and max(widths) - min(widths) > 3:
        notes.append('Members have different widths: one width %.0f mm is used.' % mw)
    bx = _bays(mv, mw, ix0, ix1)
    by = _bays(mh, mw, iy0, iy1)
    if min(bx + by) <= 0:
        raise ValueError('The lines read as members overlap each other - give the layer of the frame lines only.')
    return {'width': round(W), 'height': round(Hh), 'frame_w': round(fw), 'mullion_w': round(mw),
            'bays_x': bay_text(bx), 'bays_y': bay_text(by),
            'objects': ['%d: %.0f x %.0f mm' % (i + 1, q[2] - q[0], q[3] - q[1]) for i, q in enumerate(objs[:20])],
            'notes': notes}


def family_file_name(spec):
    s = spec['settings']
    name = re.sub(r'[<>:"/\\|?*\[\]{};=`~]', '', str(s.get('name') or '').strip())
    if not name:
        if spec['category'] == 'CEILING':
            return 'SD_Ceiling_Lattice_%s' % type_name(spec).replace(' ', '')
        nx, ny = len(parse_bays(s.get('bays_x'))), len(parse_bays(s.get('bays_y')))
        name = 'SD_%s_%dx%d' % ('Window' if spec['category'] == 'WINDOW' else 'Panel', nx, ny)
    return name


def type_name(spec):
    if spec['category'] == 'CEILING':
        return '%.0f x %.0f' % spec['plan']
    return '%.0f x %.0f' % (spec['values']['Width'], spec['values']['Height'])
