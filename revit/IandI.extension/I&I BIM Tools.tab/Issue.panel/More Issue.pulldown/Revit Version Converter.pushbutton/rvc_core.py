# -*- coding: utf-8 -*-
"""Revit Version Converter - transfer file and import rules. No Revit calls (testable outside Revit)."""
import io
import json

FORMAT = 'IIBIM-XFER-1'
OLDEST = 2020                    # lowest version offered as a destination
DEFAULT_TARGET = '2024'
TOL = 0.003                      # feet, about 1 mm
LISTS = ['levels', 'grids', 'walls', 'floors', 'family_instances', 'materials']


class UserError(Exception):
    """a message for the user - shown as it is"""


def targets(running):
    """-> every version older than the running one, newest first (2027, 2028 and later need no change here)"""
    return [str(year) for year in range(int(running) - 1, OLDEST - 1, -1)] or [str(OLDEST)]


def default_target(versions):
    return DEFAULT_TARGET if DEFAULT_TARGET in versions else versions[0]


def write_json(path, data):
    text = json.dumps(data, indent=2, ensure_ascii=False)
    write_text(path, text)


def write_text(path, text):
    with io.open(path, 'w', encoding='utf-8') as f:
        f.write(u'%s' % text)


def read_json(path):
    try:
        with io.open(path, 'r', encoding='utf-8-sig') as f:
            data = json.loads(f.read())
    except (IOError, OSError) as ex:
        raise UserError('The file could not be read:\n%s\n\n%s' % (path, ex))
    except ValueError as ex:
        raise UserError('This is not a readable transfer file (JSON):\n%s\n\n%s' % (path, ex))
    if not isinstance(data, dict) or data.get('format') != FORMAT:
        raise UserError('This file was not made by the Version Converter export (format %s).' % FORMAT)
    for key in LISTS:
        value = data.get(key, [])
        if not isinstance(value, list):
            raise UserError('The transfer file is damaged: "%s" is not a list.' % key)
        data[key] = value
    return data


def number(value):
    """-> float, or ValueError for anything that is not a normal number"""
    if value is None or isinstance(value, bool):      # IronPython: float(None) is not a TypeError
        raise ValueError('a number is missing')
    v = float(value)
    if v != v or abs(v) > 1e7:
        raise ValueError('not a usable number')
    return v


def point(value):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError('a point needs 3 numbers')
    return [number(v) for v in value]


def text_of(item, key):
    v = item.get(key)
    return u'%s' % v if v is not None else u''


def line_of(item):
    a, b = point(item.get('start')), point(item.get('end'))
    if (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 < 0.01 ** 2:
        raise ValueError('the line is too short')
    return a, b


def same_xy(p, q):
    return abs(p[0] - q[0]) <= TOL and abs(p[1] - q[1]) <= TOL


def same_line(a, b, c, d):
    return (same_xy(a, c) and same_xy(b, d)) or (same_xy(a, d) and same_xy(b, c))


def plan_import(data, existing, do_levels, do_grids, do_walls):
    """existing: {'levels': {name: elevation}, 'grids': set(names), 'wall_types': {name: width},
                  'walls': [(level name, start, end, base offset)]}
    -> {'levels': [...], 'grids': [...], 'walls': [...], 'skipped': [text], 'warnings': [text]}
    Nothing here changes a model."""
    plan = {'levels': [], 'grids': [], 'walls': [], 'skipped': [], 'warnings': []}
    skip, warn = plan['skipped'].append, plan['warnings'].append
    have = dict(existing['levels'])          # levels that will exist after the import
    wrong_height = set()

    for item in data['levels']:
        try:
            name, elev = text_of(item, 'name'), number(item.get('elevation'))
            if not name:
                raise ValueError('no name')
        except (ValueError, TypeError, AttributeError) as ex:
            skip(u'Level (bad data in file): %s' % ex)
            continue
        if name in existing['levels']:
            if abs(existing['levels'][name] - elev) > TOL:
                wrong_height.add(name)
                warn(u'Level "%s" is already here at another height (here %.0f mm, source %.0f mm). It is left as it '
                     u'is and its walls are skipped.' % (name, existing['levels'][name] * 304.8, elev * 304.8))
            elif do_levels:
                skip(u'Level "%s" already exists.' % name)
            continue
        if not do_levels:
            continue
        if name in have:
            skip(u'Level "%s" is twice in the file.' % name)
            continue
        twin = [n for n, e in have.items() if abs(e - elev) <= TOL]
        if twin:
            warn(u'New level "%s" will be at the same height as level "%s".' % (name, twin[0]))
        have[name] = elev
        plan['levels'].append({'name': name, 'elevation': elev})

    if do_grids:
        names = set(existing['grids'])
        for item in data['grids']:
            try:
                name = text_of(item, 'name')
                a, b = line_of(item)
            except (ValueError, TypeError, AttributeError) as ex:
                skip(u'Grid (bad data in file): %s' % ex)
                continue
            if name in names:
                skip(u'Grid "%s": a grid with this name already exists.' % name)
                continue
            names.add(name)
            plan['grids'].append({'name': name, 'start': a, 'end': b})

    if do_walls:
        missing_types, missing_phases = {}, {}
        counts = {'level': 0, 'there': 0}
        for item in data['walls']:
            try:
                type_name, level = text_of(item, 'type_name'), text_of(item, 'level')
                a, b = line_of(item)
                height = number(item.get('height', 10.0))
                offset = number(item.get('base_offset', 0.0))
                if height <= 0.01:
                    raise ValueError('the height is zero')
                width = number(item['width']) if item.get('width') is not None else None
                top_offset = number(item.get('top_offset') or 0.0)
                key_ref = item.get('location_line')
                key_ref = int(key_ref) if key_ref is not None else None
            except (ValueError, TypeError, AttributeError) as ex:
                skip(u'Wall (bad data in file): %s' % ex)
                continue
            if type_name not in existing['wall_types']:
                missing_types[type_name] = missing_types.get(type_name, 0) + 1
                continue
            if level not in have or level in wrong_height:
                counts['level'] += 1
                continue
            if any(lv == level and abs(off - offset) <= TOL and same_line(a, b, c, d)
                   for lv, c, d, off in existing['walls']):
                counts['there'] += 1
                continue
            here = existing['wall_types'][type_name]
            if width is not None and here is not None and abs(here - width) > TOL:
                text = u'Wall type "%s" is %.0f mm here but %.0f mm in the source.' % (
                    type_name, here * 304.8, width * 304.8)
                if text not in plan['warnings']:
                    warn(text)
            top = text_of(item, 'top_level')
            if top and (top not in have or top in wrong_height):
                top = u''
            phase = text_of(item, 'phase')
            if phase and phase not in existing.get('phases', ()):
                missing_phases[phase] = missing_phases.get(phase, 0) + 1
            plan['walls'].append({'phase': phase, 'type_name': type_name, 'level': level, 'start': a, 'end': b, 'height': height,
                                  'base_offset': offset, 'top_level': top, 'top_offset': top_offset,
                                  'location_line': key_ref, 'flipped': bool(item.get('flipped')),
                                  'structural': bool(item.get('structural'))})
        for name in sorted(missing_phases):
            warn(u'%d wall(s) were in phase "%s", which this project does not have: they get the default phase.' % (
                missing_phases[name], name))
        for name in sorted(missing_types):
            skip(u'%d wall(s): no basic wall type "%s" in this project (add it, then import again).' % (
                missing_types[name], name))
        if counts['level']:
            skip(u'%d wall(s): their level is missing or at another height.' % counts['level'])
        if counts['there']:
            skip(u'%d wall(s): a wall is already at the same place.' % counts['there'])
    return plan


def counts_text(data):
    return u'\n'.join(u'  %s: %d' % (k.replace('_', ' '), len(data.get(k, []))) for k in LISTS)


def bullet(title, items, limit):
    if not items:
        return u''
    shown = u'\n'.join(u'- %s' % t for t in items[:limit])
    if len(items) > limit:
        shown += u'\n- ... and %d more (see the report file)' % (len(items) - limit)
    return u'\n\n%s\n%s' % (title, shown)


def version_note(source, target, running):
    """warnings about the Revit version the import is running in"""
    notes = []
    if target and running != target:
        notes.append(u'The file was exported for Revit %s, but this is Revit %s.' % (target, running))
    try:
        if int(running) >= int(source):
            notes.append(u'This Revit (%s) can open a %s project directly, so a transfer is not needed.' % (
                running, source))
    except (ValueError, TypeError):
        pass
    return notes
