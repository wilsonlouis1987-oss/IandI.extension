# -*- coding: utf-8 -*-
"""B29 Connect Walls: the geometry (no Revit here).

A wall is a dict: id, p0, p1 (x, y of its location line), width, z0, z1, move (may it be changed),
off0 / off1 (is the automatic join switched off at that end). All lengths in the same unit."""
import math

CORNER, TEE, PAST, STRAIGHT, JOIN = 'open corner', 'gap before a wall', 'runs past a wall', 'gap in a straight line', \
    'join switched off'


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def length(wall):
    return math.hypot(*_sub(wall['p1'], wall['p0']))


def direction(wall):
    d, n = _sub(wall['p1'], wall['p0']), length(wall)
    return (d[0] / n, d[1] / n)


def _along(wall, point):
    """how far along the wall line (from p0) and how far beside it"""
    u, v = direction(wall), _sub(point, wall['p0'])
    return _dot(v, u), abs(_cross(u, v))


def _on(wall, point, eps):
    t, side = _along(wall, point)
    return side <= eps and -eps <= t <= length(wall) + eps


def _same_height(a, b, eps):
    return min(a['z1'], b['z1']) - max(a['z0'], b['z0']) > eps


class _Near(object):
    """the walls close enough to matter, found with a coarse grid so a big model is quick"""

    def __init__(self, walls, gap, eps):
        self.eps, self.cell = eps, max(gap * 10.0, eps * 100.0)
        self.reach = gap + max([w['width'] for w in walls] or [0.0])
        self.cells, self.known = {}, {}
        for w in walls:
            for key in self._keys(w, 0.0):
                self.cells.setdefault(key, []).append(w)

    def _keys(self, w, extra):
        (x0, y0), (x1, y1) = w['p0'], w['p1']
        for i in range(int(math.floor((min(x0, x1) - extra) / self.cell)),
                       int(math.floor((max(x0, x1) + extra) / self.cell)) + 1):
            for j in range(int(math.floor((min(y0, y1) - extra) / self.cell)),
                           int(math.floor((max(y0, y1) + extra) / self.cell)) + 1):
                yield i, j

    def __call__(self, a):
        if a['id'] not in self.known:
            found = {}
            for key in self._keys(a, self.reach):
                for b in self.cells.get(key, ()):
                    if b is not a and _same_height(a, b, self.eps):
                        found[b['id']] = b
            self.known[a['id']] = [found[k] for k in sorted(found)]
        return self.known[a['id']]


def find(walls, gap, eps, line_eps, min_length):
    """list of problems: wall, end (0/1), kind, other (wall id), point (new end), move (+ longer, - shorter).
    gap = the biggest clear gap or overshoot to repair; eps = 'touching'; line_eps = 'on the same line'."""
    walls = [w for w in walls if length(w) > eps]
    near, touching = _Near(walls, gap, eps), {}

    def met_at(wall, end):
        key = (wall['id'], end)
        if key not in touching:
            touching[key] = [b for b in near(wall) if _on(b, wall['p%d' % end], eps)]
        return touching[key]

    out = []
    for a in walls:
        if not a['move']:
            continue
        u = direction(a)
        for end in (0, 1):
            point = a['p%d' % end]
            outward = (u[0], u[1]) if end == 1 else (-u[0], -u[1])
            met = met_at(a, end)
            if met:                                  # the lines already meet: only a switched-off join is wrong
                turned = [b for b in met if abs(_cross(u, direction(b))) > 0.25]
                if a.get('off%d' % end) and turned:
                    out.append({'wall': a['id'], 'end': end, 'kind': JOIN, 'other': turned[0]['id'],
                                'point': point, 'move': 0.0})
                continue
            best = None
            for b in near(a):
                v = direction(b)
                turn = _cross(outward, v)
                if abs(turn) > 0.25:                 # more than about 15 degrees
                    move = _cross(_sub(b['p0'], point), v) / turn
                    if abs(move) > gap + b['width'] / 2.0 or length(a) + move < min_length:
                        continue
                    x = (point[0] + outward[0] * move, point[1] + outward[1] * move)
                    t = _along(b, x)[0]
                    size = length(b)
                    if -eps <= t <= size + eps:
                        corner = t <= eps or t >= size - eps
                        kind = CORNER if corner else (PAST if move < 0 else TEE)
                    else:                            # beyond b as well: b's own end must be able to come too
                        b_end = 0 if t < 0 else 1
                        short = -t if t < 0 else t - size
                        if short > gap + a['width'] / 2.0 or not b['move'] or met_at(b, b_end):
                            continue
                        kind = CORNER
                elif abs(turn) < 0.02:               # the same straight line, an end facing this end
                    move, x, kind = None, None, STRAIGHT
                    for b_end in (0, 1):
                        other = b['p%d' % b_end]
                        ahead = _dot(_sub(other, point), outward)
                        if (eps < ahead <= gap and abs(_cross(outward, _sub(other, point))) <= line_eps
                                and not met_at(b, b_end) and (a['id'] < b['id'] or not b['move'])):
                            move = ahead
                            x = (point[0] + outward[0] * ahead, point[1] + outward[1] * ahead)
                    if move is None:
                        continue
                else:
                    continue
                if abs(move) <= eps:
                    continue
                if best is None or abs(move) < abs(best['move']):
                    best = {'wall': a['id'], 'end': end, 'kind': kind, 'other': b['id'], 'point': x, 'move': move}
            if best:
                out.append(best)
    return out


def corners(walls, eps):
    """(wall id, end) of every changeable wall end that sits on the line of a wall turned to it"""
    walls = [w for w in walls if length(w) > eps]
    near, out = _Near(walls, eps, eps), []
    for a in walls:
        if not a['move']:
            continue
        u = direction(a)
        for end in (0, 1):
            if any(_on(b, a['p%d' % end], eps) and abs(_cross(u, direction(b))) > 0.25 for b in near(a)):
                out.append((a['id'], end))
    return out


def new_ends(problems):
    """wall id -> {end: point} for the ends that move"""
    out = {}
    for p in problems:
        if p['kind'] != JOIN:
            out.setdefault(p['wall'], {})[p['end']] = p['point']
    return out
