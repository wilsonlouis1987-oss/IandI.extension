# -*- coding: utf-8 -*-
"""B29 Connect Walls: reading and changing walls in Revit."""
from Autodesk.Revit import DB

import cw_core as core

MM = 1.0 / 304.8                       # Revit works in feet
EPS, LINE_EPS, MIN_LENGTH = 2 * MM, 10 * MM, 100 * MM


def number(element_id):
    return element_id.Value if hasattr(element_id, 'Value') else element_id.IntegerValue


def level_name(doc, wall):
    level = doc.GetElement(wall.LevelId)
    return level.Name if level is not None else u'?'


def read(doc, wanted):
    """all straight walls of the model; wanted(wall) says which ones may be changed.
    Returns the walls for the geometry, the Revit walls by number and the numbers of the skipped walls."""
    walls, elements, skipped = [], {}, {'curved': 0, 'curtain': 0, 'in a group': 0, 'pinned': 0}
    for wall in DB.FilteredElementCollector(doc).OfClass(DB.Wall).WhereElementIsNotElementType().ToElements():
        location, box = wall.Location, wall.get_BoundingBox(None)
        if not isinstance(location, DB.LocationCurve) or box is None:
            continue
        if wall.IsStackedWallMember:       # the stacked wall itself is in the list
            continue
        curve = location.Curve
        if not isinstance(curve, DB.Line):
            skipped['curved'] += 1
            continue
        move = bool(wanted(wall))
        if move and wall.WallType.Kind == DB.WallKind.Curtain:
            skipped['curtain'] += 1       # others may connect to it, it is not changed
            move = False
        if move and number(wall.GroupId) > 0:
            skipped['in a group'] += 1
            move = False
        if move and wall.Pinned:
            skipped['pinned'] += 1
            move = False
        a, b, key = curve.GetEndPoint(0), curve.GetEndPoint(1), number(wall.Id)
        walls.append({'id': key, 'p0': (a.X, a.Y), 'p1': (b.X, b.Y), 'width': wall.Width,
                      'z0': box.Min.Z, 'z1': box.Max.Z, 'move': move,
                      'off0': not DB.WallUtils.IsWallJoinAllowedAtEnd(wall, 0),
                      'off1': not DB.WallUtils.IsWallJoinAllowedAtEnd(wall, 1)})
        elements[key] = wall
    return walls, elements, skipped


def find(doc, wanted, gap_mm):
    walls, elements, skipped = read(doc, wanted)
    problems = core.find(walls, gap_mm * MM, EPS, LINE_EPS, MIN_LENGTH)
    for p in problems:
        p['level'] = level_name(doc, elements[p['wall']])
        p['mm'] = int(round(p['move'] / MM))
    problems.sort(key=lambda p: (p['level'], p['kind'], p['wall']))
    return problems, elements, skipped


def corners(doc, wanted):
    """the wall ends that already meet another wall, and the Revit walls by number"""
    walls, elements, skipped = read(doc, wanted)
    return core.corners(walls, EPS), elements


def rejoin(doc, ends, elements):
    """switch the join off and on again at these ends; all or nothing, one Undo.
    Returns the numbers of the walls whose line ends moved."""
    def line_of(key):
        curve = elements[key].Location.Curve
        return [curve.GetEndPoint(0), curve.GetEndPoint(1)]

    before = dict((key, line_of(key)) for key, end in ends)
    transaction = DB.Transaction(doc, 'I&I: re-join wall corners')
    transaction.Start()
    try:
        for key, end in ends:
            DB.WallUtils.DisallowWallJoinAtEnd(elements[key], end)
        doc.Regenerate()
        for key, end in ends:
            DB.WallUtils.AllowWallJoinAtEnd(elements[key], end)
        doc.Regenerate()
        moved = [key for key in sorted(before)
                 if any(a.DistanceTo(b) > EPS for a, b in zip(before[key], line_of(key)))]
        transaction.Commit()
    except Exception:
        transaction.RollBack()
        raise
    return moved


def fix(doc, problems, elements):
    """one transaction = one Undo; a wall that Revit refuses is left as it was. Returns (walls changed, errors)."""
    moves = core.new_ends(problems)
    ends = {}
    for p in problems:
        ends.setdefault(p['wall'], set()).add(p['end'])
    done, errors = 0, []
    transaction = DB.Transaction(doc, 'I&I: connect walls')
    transaction.Start()
    try:
        for key in sorted(ends):
            wall = elements[key]
            part = DB.SubTransaction(doc)
            part.Start()
            try:
                if key in moves:
                    curve = wall.Location.Curve
                    points = [curve.GetEndPoint(0), curve.GetEndPoint(1)]
                    for end, xy in moves[key].items():
                        points[end] = DB.XYZ(xy[0], xy[1], points[end].Z)
                        DB.WallUtils.DisallowWallJoinAtEnd(wall, end)    # or the old join pulls the end back
                    wall.Location.Curve = DB.Line.CreateBound(points[0], points[1])
                for end in ends[key]:
                    DB.WallUtils.AllowWallJoinAtEnd(wall, end)
                part.Commit()
                done += 1
            except Exception as ex:
                part.RollBack()
                errors.append(u'wall %s: %s' % (key, ex))
        transaction.Commit()
    except Exception:
        transaction.RollBack()
        raise
    return done, errors
