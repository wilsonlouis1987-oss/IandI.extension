# -*- coding: utf-8 -*-
"""B30 Change Wall Type: the rules (no Revit here). Lengths are mm."""

LEAST_LAYER = 1.0


def same(a, b):
    return abs(a - b) < 0.5


def layer_to_change(widths, first_core, last_core, target):
    """which layer takes the difference to reach 'target': the widest core layer, else the widest layer.
    -> (index, new width) or None when the other layers are already too thick for it."""
    total = sum(widths)
    core = [i for i in range(len(widths)) if first_core <= i <= last_core and widths[i] > 0]
    pool = core or [i for i in range(len(widths)) if widths[i] > 0]
    if not pool:
        return None
    index = max(pool, key=lambda i: widths[i])
    new = target - (total - widths[index])
    return None if new < LEAST_LAYER else (index, new)


def new_name(source, target, taken):
    """'Brick 200mm' at 150 -> 'Brick 150mm'; otherwise 'Name 150mm'; never a name already used"""
    import re
    size = u'%dmm' % int(round(target))
    base, n = re.subn(u'\\b\\d+(?:\\.\\d+)?\\s*mm\\b', size, source, count=1, flags=re.I)
    if not n or base == source:
        base = u'%s %s' % (source, size)
    name, number = base, 2
    while name in taken:
        name = u'%s (%d)' % (base, number)
        number += 1
    return name


def plan(walls, types, only_type, target_type=None, thickness=None):
    """walls: [{'id', 'type'}]; types: {type id: {'name', 'mm', 'basic'}}.
    Give target_type (an existing type) or thickness (mm). -> rows, one per present type:
    {'from', 'walls', 'to' (type id or None = a new type), 'new' (name of the new type or None), 'why' (skip reason)}"""
    groups = {}
    for wall in walls:
        if only_type is None or wall['type'] == only_type:
            groups.setdefault(wall['type'], []).append(wall['id'])
    taken = set(t['name'] for t in types.values())
    rows = []
    for key in sorted(groups, key=lambda k: types[k]['name'].lower()):
        source = types[key]
        row = {'from': key, 'walls': groups[key], 'to': None, 'new': None, 'why': None}
        if target_type is not None:
            if target_type == key:
                row['why'] = u'already this type'
            else:
                row['to'] = target_type
        elif not source['basic']:
            row['why'] = u'not a basic wall: choose an existing type for it'
        elif same(source['mm'], thickness):
            row['why'] = u'already %d mm' % round(thickness)
        else:
            wanted = new_name(source['name'], thickness, ())
            ready = [k for k, t in types.items() if t['basic'] and t['name'] == wanted and same(t['mm'], thickness)]
            if ready:
                row['to'] = ready[0]               # a type made earlier is used again
            else:
                row['new'] = new_name(source['name'], thickness, taken)
                taken.add(row['new'])
        rows.append(row)
    return rows


def describe(row, types, thickness=None):
    source = types[row['from']]
    left = u'%d wall(s):  %s (%d mm)' % (len(row['walls']), source['name'], round(source['mm']))
    if row['why']:
        return u'%s   -   not changed, %s' % (left, row['why'])
    if row['new']:
        return u'%s   ->   NEW type %s (%d mm)' % (left, row['new'], round(thickness))
    target = types[row['to']]
    return u'%s   ->   %s (%d mm)' % (left, target['name'], round(target['mm']))
