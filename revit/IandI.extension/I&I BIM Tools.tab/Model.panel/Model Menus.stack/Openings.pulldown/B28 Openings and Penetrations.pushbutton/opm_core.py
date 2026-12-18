# -*- coding: utf-8 -*-
"""Openings and Penetrations - the rules: opening size, matching, status, numbering, schedule.
No Revit calls. Lengths in mm, angles in degrees, points / directions are (x, y, z) tuples."""
from __future__ import division

import math

TAG = 'IIOP'
B11_TAG = 'CAD2BIM-OPENING'
PREFIX = 'OP-'
EXTRA = 20.0                    # the marker shows 10 mm on each face of the wall / slab
MATCH = 500.0                   # a marker further than this from a crossing is not "its" marker

MISSING, OK, UPDATE, GONE, CUT = 'Missing', 'OK', 'Update size', 'Not needed', 'Cut by B11'
ORDER = [MISSING, UPDATE, GONE, OK, CUT]

HEADER = ['No', 'Status', 'Level', 'Service', 'Service size', 'Host', 'Host type', 'Shape', 'Opening W / dia (mm)', 'Opening H / L (mm)',
          'Through (mm)', 'Centre X (mm)', 'Centre Y (mm)', 'Centre Z (mm)', 'From link']


class Skip(Exception):
    """a crossing that must not get an opening, with the reason"""


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def unit(a):
    n = math.sqrt(dot(a, a))
    if n < 1e-9:
        raise Skip('a direction has no length')
    return mul(a, 1.0 / n)


def distance(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def size_text(sec):
    if sec[0] == 'round':
        return u'D%.0f' % sec[1]
    return u'%.0fx%.0f' % (sec[1], sec[2])


def outline(sec, clearance, bx, by):
    """section outline plus the clearance (total, as B11: 50 pipe + 50 -> 100 opening) as vectors from the centre"""
    if sec[0] == 'round':
        r = (sec[1] + clearance) / 2.0
        return [add(mul(bx, r * math.cos(i * math.pi / 8)), mul(by, r * math.sin(i * math.pi / 8))) for i in range(16)]
    w, h = (sec[1] + clearance) / 2.0, (sec[2] + clearance) / 2.0
    return [add(mul(bx, sx * w), mul(by, sy * h)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def on_plane(vectors, d, n):
    """slide each section point along the service onto the host plane with normal n"""
    dn = dot(d, n)
    return [add(v, mul(d, -dot(v, n) / dn)) for v in vectors]


def whole(v):
    return float(math.ceil(v - 0.01))


def box_for(host_kind, d, bx, by, sec, clearance, thickness, wall_dir=None, round_holes=True):
    """-> dict(shape, width, height, depth, angle) of the opening box; angle = direction of its width, about Z.
    Walls: width along the wall, height up, depth through. Floors: width and depth in plan, height through.
    A round service gets a round opening (width = the diameter) unless round_holes is off. A round service crossing at
    a slant cuts an ellipse: the circle takes its long side."""
    d = unit(d)
    points = outline(sec, clearance, bx, by)
    circle = round_holes and sec[0] == 'round'
    if host_kind == 'wall':
        u = unit((wall_dir[0], wall_dir[1], 0.0))
        n = (-u[1], u[0], 0.0)
        if abs(dot(d, n)) < 0.26:
            raise Skip('the service runs along the wall (under 15 degrees)')
        flat = on_plane(points, d, n)
        width = 2 * max(abs(dot(v, u)) for v in flat)
        height = 2 * max(abs(v[2]) for v in flat)
        if circle:
            width = height = max(width, height)
        depth = thickness + EXTRA
    else:
        if abs(d[2]) < 0.26:
            raise Skip('the service runs along the floor (under 15 degrees)')
        u = (bx[0], bx[1], 0.0)
        u = unit(u) if dot(u, u) > 1e-6 else (1.0, 0.0, 0.0)
        across = (-u[1], u[0], 0.0)
        flat = on_plane(points, d, (0.0, 0.0, 1.0))
        width = 2 * max(abs(dot(v, u)) for v in flat)
        depth = 2 * max(abs(dot(v, across)) for v in flat)
        if circle:
            width = depth = max(width, depth)
            u = (1.0, 0.0, 0.0)                    # a circle in plan has no direction
        height = thickness + EXTRA
    return {'shape': 'round' if circle else 'rect', 'width': whole(width), 'height': whole(height),
            'depth': whole(depth),
            'angle': round(math.degrees(math.atan2(u[1], u[0])), 3)}


def angle_gap(a, b):
    """a box turned by 180 degrees is the same box"""
    gap = abs(a - b) % 180.0
    return min(gap, 180.0 - gap)


def differs(crossing, marker):
    shape = crossing.get('shape', 'rect')
    turned = angle_gap(crossing['angle'], marker['angle']) > 0.5
    if shape == 'round' and crossing.get('host_kind') == u'floor':
        turned = False
    return (shape != marker.get('shape', 'rect') or turned
            or any(abs(crossing[k] - marker[k]) > 2.0 for k in ('width', 'height', 'depth'))
            or distance(crossing['centre'], marker['centre']) > 5.0)


def match(crossings, markers, natives=()):
    """-> rows. crossing: mep, host, centre, width, height, depth, angle + describing text
                marker:   the same + id, number, covered (the service still passes through it)
                native:   an opening cut by B11: id, mep, host + describing text
    One marker serves one crossing: the nearest pairs first."""
    pairs = []
    for i, c in enumerate(crossings):
        for j, m in enumerate(markers):
            if c['mep'] == m['mep'] and c['host'] == m['host']:
                gap = distance(c['centre'], m['centre'])
                if gap <= MATCH:
                    pairs.append((gap, i, j))
    used_c, used_m = {}, set()
    for _gap, i, j in sorted(pairs):
        if i not in used_c and j not in used_m:
            used_c[i] = j
            used_m.add(j)

    rows = []
    for i, c in enumerate(crossings):
        row = dict(c)
        if i in used_c:
            m = markers[used_c[i]]
            row.update(id=m['id'], number=m['number'], status=UPDATE if differs(c, m) else OK)
        else:
            row.update(id=None, number=u'', status=MISSING)
        rows.append(row)
    for j, m in enumerate(markers):
        if j not in used_m:
            row = dict(m)
            row['status'] = OK if m.get('covered') else GONE       # covered: the wall is cut there already
            rows.append(row)
    for n in natives:
        row = dict(n)
        row.update(number=u'', status=CUT)
        rows.append(row)
    return sort_rows(rows)


def sort_rows(rows):
    return sorted(rows, key=lambda r: (ORDER.index(r['status']), r.get('elevation', 0.0), r.get('level', u''),
                                       -r['centre'][1], r['centre'][0]))


def key_of(row):
    """stays the same from one check to the next, to keep the user's selection"""
    return u'%s|%s|%.0f|%.0f|%.0f' % ((row['mep'], row['host']) + tuple(row['centre']))


def number_value(text):
    text = u'%s' % (text or u'')
    if text.startswith(PREFIX) and text[len(PREFIX):].isdigit():
        return int(text[len(PREFIX):])
    return None


def numbering(rows, renumber=False):
    """-> [(row, new number)] for rows that have a marker. Existing numbers are kept unless renumber."""
    marked = [r for r in rows if r.get('id') is not None and r['status'] in (OK, UPDATE)]
    marked.sort(key=lambda r: (r.get('elevation', 0.0), r.get('level', u''), -r['centre'][1], r['centre'][0]))
    used = [] if renumber else [number_value(r.get('number')) for r in rows]
    nxt = max([v for v in used if v is not None] or [0]) + 1
    out, seen = [], set()
    for r in marked:
        if not renumber and r['number'] and r['number'] not in seen:     # kept; a copied number is replaced
            seen.add(r['number'])
            continue
        new = u'%s%03d' % (PREFIX, nxt)
        nxt += 1
        if new != r['number']:
            out.append((r, new))
    return out


def counts(rows):
    return dict((s, len([r for r in rows if r['status'] == s])) for s in ORDER)


def summary(rows):
    c = counts(rows)
    return u'   |   '.join(u'%s: %d' % (s, c[s]) for s in ORDER)


def dims(row):
    """(width, second side of the hole, depth through the host). Walls: the second side is the height;
    floors: the second side is the other plan side, the depth is the way through the slab."""
    if row.get('host_kind') == u'floor':
        return (row['width'], row['depth'], row['height'])
    return (row['width'], row['height'], row['depth'])


def opening_text(row):
    """what is shown in the list: round = diameter x through, rectangle = two sides x through"""
    if row.get('shape') == 'round':
        return u'\xd8%.0f x %.0f' % (row['width'], dims(row)[2])
    return u'%.0f x %.0f x %.0f' % dims(row)


def table(rows):
    """the schedule rows, in HEADER order"""
    out = []
    for r in rows:
        out.append([r.get('number', u''), r['status'], r.get('level', u''), r.get('service', u''), r.get('size', u''),
                    r.get('host_kind', u''), r.get('host_type', u''),
                    u'Round' if r.get('shape') == 'round' else u'Rectangle', u'%.0f' % dims(r)[0],
                    u'' if r.get('shape') == 'round' else u'%.0f' % dims(r)[1],
                    u'%.0f' % dims(r)[2], u'%.0f' % r['centre'][0], u'%.0f' % r['centre'][1],
                    u'%.0f' % r['centre'][2], r.get('link', u'')])
    return out


def tag(mep, host, service, size):
    return u'|'.join([TAG, mep, host, service, size])


def read_tag(text):
    """-> dict(mep, host, service, size) or None"""
    parts = (text or u'').split(u'|')
    if len(parts) < 5 or parts[0] != TAG:
        return None
    return {'mep': parts[1], 'host': parts[2], 'service': parts[3], 'size': parts[4]}
