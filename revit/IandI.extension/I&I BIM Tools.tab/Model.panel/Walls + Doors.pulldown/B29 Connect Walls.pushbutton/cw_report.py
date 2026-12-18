# -*- coding: utf-8 -*-
"""B29 Connect Walls: the corner report. Reads only - no transaction, nothing in the model changes.
For each corner of the chosen walls it lists the join settings, what is joined to or cuts the walls,
and every model element sitting in the corner, also the ones the open view does not show."""
import io
import os
import time

from Autodesk.Revit import DB

import cw_core as core
import cw_revit as rv

MOST = 12                              # corners in one report
FOLDER = os.path.join(os.path.expanduser('~'), 'Documents', 'IandI_Reports')


def safe(action, fallback=None):
    """one thing Revit refuses must not lose the rest of the report"""
    try:
        return action()
    except Exception as ex:
        return fallback if fallback is not None else u'(could not read: %s)' % ex


def name_of(element):
    return safe(lambda: DB.Element.Name.GetValue(element), u'?')


def heights(doc, wall):
    level, box = doc.GetElement(wall.LevelId), wall.get_BoundingBox(None)
    return u'base level %s, height %d to %d mm' % (name_of(level) if level is not None else u'?',
                                                   round(box.Min.Z / rv.MM), round(box.Max.Z / rv.MM))


def describe(doc, view, shown, element):
    """one line: what it is, and why the open view may not show it"""
    category = element.Category.Name if element.Category is not None else u'?'
    words = [u'%s "%s" id %s' % (category, name_of(element), rv.number(element.Id))]
    if category == u'Walls':
        words.append(safe(lambda: heights(doc, element)))
    if doc.IsWorkshared:
        def workset():
            one = doc.GetWorksetTable().GetWorkset(element.WorksetId)
            return u'workset %s%s' % (one.Name, u'' if one.IsOpen else u' (CLOSED)')
        words.append(safe(workset))
    if safe(lambda: rv.number(element.GroupId) > 0, False):
        words.append(u'in a group')
    option = safe(lambda: element.DesignOption, False)
    if option:
        words.append(u'design option %s' % name_of(option))
    if rv.number(element.Id) in shown:
        words.append(u'shown in this view')
    elif safe(lambda: element.IsHidden(view), False):
        words.append(u'HIDDEN in this view')
    else:
        words.append(u'NOT SHOWN in this view')
    return u', '.join(words)


def wall_facts(doc, view, shown, wall, end):
    location = wall.Location
    yield u'  Wall %s "%s", %d mm, end %d' % (rv.number(wall.Id), name_of(wall.WallType),
                                              round(wall.Width / rv.MM), end)
    yield u'    %s' % safe(lambda: heights(doc, wall))
    yield u'    join allowed: %s' % safe(lambda: u'yes' if DB.WallUtils.IsWallJoinAllowedAtEnd(wall, end) else u'NO')
    yield u'    join type: %s' % safe(lambda: u'%s' % location.get_JoinType(end))
    yield u'    walls at this join: %s' % safe(lambda: u', '.join(
        u'%s' % rv.number(e.Id) for e in location.get_ElementsAtJoin(end)) or u'none')
    yield u'    edited profile: %s' % safe(lambda: u'YES' if rv.number(wall.SketchId) > 0 else u'no')

    def joined():
        out = []
        for key in DB.JoinGeometryUtils.GetJoinedElements(doc, wall):
            other = doc.GetElement(key)
            cuts = DB.JoinGeometryUtils.IsCuttingElementInJoin(doc, other, wall)
            out.append(u'    joined: %s -> %s' % (u'IT CUTS this wall' if cuts else u'this wall cuts it',
                                                  describe(doc, view, shown, other)))
        return out or [u'    joined geometry: none']
    for line in safe(joined, [u'    joined geometry: could not read']):
        yield line

    def listed(title, ids):
        found = [u'    %s: %s' % (title, describe(doc, view, shown, doc.GetElement(k))) for k in ids()]
        return found or [u'    %s: none' % title]
    for title, ids in ((u'opening or insert', lambda: wall.FindInserts(True, True, True, True)),
                       (u'cut by void', lambda: DB.InstanceVoidCutUtils.GetCuttingVoidInstances(wall))):
        for line in safe(lambda: listed(title, ids), [u'    %s: could not read' % title]):
            yield line


def in_the_corner(doc, view, shown, point, half, z0, z1):
    """model elements whose box reaches into the small square at the corner"""
    low = DB.XYZ(point[0] - half, point[1] - half, z0 + 100 * rv.MM)
    high = DB.XYZ(point[0] + half, point[1] + half, z1 - 100 * rv.MM)
    near = DB.BoundingBoxIntersectsFilter(DB.Outline(low, high))
    lines = []
    for element in DB.FilteredElementCollector(doc).WherePasses(near).WhereElementIsNotElementType().ToElements():
        category = element.Category
        if category is None or safe(lambda: category.CategoryType != DB.CategoryType.Model, False):
            continue
        lines.append(u'    ' + describe(doc, view, shown, element))
    return sorted(lines) or [u'    nothing found']


def warnings(doc, keys):
    out = []
    for warning in doc.GetWarnings():
        hit = sorted(set(rv.number(k) for k in warning.GetFailingElements()) & keys)
        if hit:
            out.append(u'  %s (walls %s)' % (warning.GetDescriptionText(), u', '.join(u'%s' % k for k in hit)))
    return sorted(set(out)) or [u'  none']


def build(doc, view, wanted):
    """the report as a list of lines, or None when the chosen walls have no corner"""
    walls, elements, skipped = rv.read(doc, wanted)
    for one in walls:                   # report also on grouped and pinned walls: nothing is changed
        one['move'] = bool(wanted(elements[one['id']]))
    by_id = dict((w['id'], w) for w in walls)
    corners = {}
    for key, end in core.corners(walls, rv.EPS):
        point = by_id[key]['p%d' % end]
        corners.setdefault((round(point[0], 2), round(point[1], 2)), []).append((key, end))
    if not corners:
        return None
    shown = safe(lambda: set(rv.number(k) for k in DB.FilteredElementCollector(doc, view.Id).ToElementIds()), set())
    out = [u'I&I corner report - %s' % time.strftime('%d-%m-%Y %H:%M'),
           u'View: %s.  Corners found: %d%s' % (name_of(view), len(corners),
                                                u', first %d listed' % MOST if len(corners) > MOST else u''),
           u'Nothing in the model was changed.']
    used = set()
    for number, spot in enumerate(sorted(corners)[:MOST]):
        ends = corners[spot]
        first = by_id[ends[0][0]]
        point = first['p%d' % ends[0][1]]
        half = 0.45 * max(by_id[k]['width'] for k, e in ends)
        out += [u'', u'CORNER %d  (x %d, y %d mm)' % (number + 1, round(point[0] / rv.MM), round(point[1] / rv.MM))]
        for key, end in ends:
            used.add(key)
            out += list(wall_facts(doc, view, shown, elements[key], end))
        out.append(u'  Elements in the corner square:')
        out += safe(lambda: in_the_corner(doc, view, shown, point, half, first['z0'], first['z1']),
                    [u'    could not read'])
    out += [u'', u'Warnings on these walls:']
    out += safe(lambda: warnings(doc, used), [u'  could not read'])
    return out


def save(lines):
    if not os.path.isdir(FOLDER):
        os.makedirs(FOLDER)
    path = os.path.join(FOLDER, 'corner_report.txt')
    with io.open(path, 'w', encoding='utf-8') as out:
        out.write(u'\n'.join(lines) + u'\n')
    return path
