# -*- coding: utf-8 -*-
"""Revit Version Converter - reading and writing the model. Written for Revit 2020 and newer (tested in 2026 only)."""
from Autodesk.Revit import DB

import rvc_core as core


def idv(eid):
    try:
        return eid.Value                 # Revit 2024 and newer
    except AttributeError:
        return eid.IntegerValue          # Revit 2022, 2023 (removed in 2026)


def name_of(e):
    if e is None:
        return u''
    try:
        return DB.Element.Name.GetValue(e)
    except Exception:
        return e.Name


def all_of(doc, cls):
    return DB.FilteredElementCollector(doc).OfClass(cls).WhereElementIsNotElementType().ToElements()


def wall_types(doc):
    """basic wall types only: {name: element}"""
    return dict((name_of(t), t) for t in DB.FilteredElementCollector(doc).OfClass(DB.WallType).ToElements()
                if t.Kind == DB.WallKind.Basic)


def xyz(p):
    return [round(p.X, 6), round(p.Y, 6), round(p.Z, 6)]


def par(e, name):
    return e.get_Parameter(getattr(DB.BuiltInParameter, name))


def straight_line(e):
    """-> (start, end) of a straight curve element, else None"""
    curve = getattr(e.Location, 'Curve', None)
    if not isinstance(curve, DB.Line):
        return None
    return xyz(curve.GetEndPoint(0)), xyz(curve.GetEndPoint(1))


def level_name(doc, level_id):
    lv = doc.GetElement(level_id) if level_id is not None else None
    return name_of(lv) if isinstance(lv, DB.Level) else u''


def skip_reason(doc, e):
    """walls that must not be rebuilt as plain straight walls"""
    if e.DemolishedPhaseId is not None and idv(e.DemolishedPhaseId) > 0:
        return 'demolished'
    option = e.DesignOption
    if option is not None and not option.IsPrimary:
        return 'in a secondary design option'
    t = doc.GetElement(e.GetTypeId())
    if t is None or t.Kind != DB.WallKind.Basic:
        return 'curtain wall'
    if not isinstance(getattr(e.Location, 'Curve', None), DB.Line):
        return 'curved or without a location line'
    try:
        if e.CrossSection != DB.WallCrossSection.Vertical:
            return 'slanted or tapered'
    except AttributeError:
        pass
    return None


def phase_name(doc, e):
    phase = doc.GetElement(e.CreatedPhaseId)
    return name_of(phase) if phase is not None else u''


def attached(e):
    for name in ('WALL_TOP_IS_ATTACHED', 'WALL_BOTTOM_IS_ATTACHED'):
        p = par(e, name)
        if p is not None and p.AsInteger() == 1:
            return True
    return False


def wall_data(doc, e):
    start, end = straight_line(e)
    t = doc.GetElement(e.GetTypeId())
    top_id = par(e, 'WALL_HEIGHT_TYPE').AsElementId()
    return {'type_name': name_of(t), 'width': t.Width, 'level': level_name(doc, e.LevelId),
            'base_offset': par(e, 'WALL_BASE_OFFSET').AsDouble(),
            'height': par(e, 'WALL_USER_HEIGHT_PARAM').AsDouble(),
            'top_level': level_name(doc, top_id), 'top_offset': par(e, 'WALL_TOP_OFFSET').AsDouble(),
            'location_line': par(e, 'WALL_KEY_REF_PARAM').AsInteger(), 'flipped': bool(e.Flipped),
            'structural': par(e, 'WALL_STRUCTURAL_SIGNIFICANT').AsInteger() == 1,
            'phase': phase_name(doc, e), 'start': start, 'end': end}


def collect(doc, target):
    """read only. -> the transfer data"""
    data = {'format': core.FORMAT, 'source_revit': u'%s' % doc.Application.VersionNumber,
            'destination_revit': target, 'project_title': doc.Title, 'units': 'Revit internal units (feet)',
            'notices': []}
    for key in core.LISTS:
        data[key] = []
    left_out, errors = {}, {}

    def note(what):
        left_out[what] = left_out.get(what, 0) + 1

    def each(key, cls, fn):
        """one bad element is counted and reported, it never stops the rest"""
        try:
            elements = all_of(doc, cls)
        except Exception as ex:
            data['notices'].append(u'Could not read %s: %s' % (key, ex))
            return
        for e in elements:
            try:
                row = fn(e)
                if row is not None:
                    data[key].append(row)
            except Exception as ex:
                count, first = errors.get(key, (0, ex))
                errors[key] = (count + 1, first)

    def grid(e):
        line = straight_line_of_grid(e)
        if line is None:
            note('curved grid(s)')
            return None
        return {'name': e.Name, 'start': line[0], 'end': line[1]}

    def wall(e):
        t = doc.GetElement(e.GetTypeId())
        if t is not None and t.Kind == DB.WallKind.Stacked:
            note('stacked wall(s) (they ARE exported, as their separate basic walls)')
            return None
        why = skip_reason(doc, e)
        if why:
            note('wall(s) %s' % why)
            return None
        sketch = getattr(e, 'SketchId', None)
        if sketch is not None and idv(sketch) > 0:
            note('wall(s) with an edited profile (they ARE exported, but as plain rectangles)')
        if attached(e):
            note('wall(s) attached to a roof or floor (they ARE exported, but with a plain top and base)')
        return wall_data(doc, e)

    def floor(e):
        return {'type_name': name_of(doc.GetElement(e.GetTypeId())), 'level': level_name(doc, e.LevelId),
                'id': u'%s' % idv(e.Id)}

    def instance(e):
        symbol = e.Symbol
        return {'category': e.Category.Name if e.Category else u'',
                'family': name_of(symbol.Family) if symbol else u'', 'type': name_of(symbol),
                'level': level_name(doc, e.LevelId)}

    each('levels', DB.Level, lambda e: {'name': e.Name, 'elevation': e.ProjectElevation})
    each('grids', DB.Grid, grid)
    each('walls', DB.Wall, wall)
    each('floors', DB.Floor, floor)
    each('family_instances', DB.FamilyInstance, instance)
    each('materials', DB.Material, lambda e: {'name': e.Name})

    for what in sorted(left_out):
        data['notices'].append(u'%d %s' % (left_out[what], what))
    for key in sorted(errors):
        data['notices'].append(u'%d %s could not be read (first error: %s)' % (errors[key][0], key, errors[key][1]))
    return data


def straight_line_of_grid(g):
    curve = g.Curve
    if not isinstance(curve, DB.Line):
        return None
    return xyz(curve.GetEndPoint(0)), xyz(curve.GetEndPoint(1))


def existing(doc):
    """what the destination project already has"""
    walls = []
    for w in all_of(doc, DB.Wall):
        line = straight_line(w)
        if line is not None:
            offset = par(w, 'WALL_BASE_OFFSET')
            walls.append((level_name(doc, w.LevelId), line[0], line[1], offset.AsDouble() if offset else 0.0))
    return {'levels': dict((l.Name, l.ProjectElevation) for l in all_of(doc, DB.Level)),
            'grids': set(g.Name for g in all_of(doc, DB.Grid)),
            'wall_types': dict((n, t.Width) for n, t in wall_types(doc).items()),
            'walls': walls,
            'phases': set(name_of(p) for p in doc.Phases)}


def set_par(e, name, value):
    p = par(e, name)
    if p is not None and not p.IsReadOnly:
        p.Set(value)


def apply_plan(doc, plan):
    """one transaction (one Undo); each item in its own sub-transaction so a failure leaves nothing half made
    -> ({'levels': n, 'grids': n, 'walls': n}, [error text])"""
    made, errors = {'levels': 0, 'grids': 0, 'walls': 0}, []

    def one(key, label, fn):
        sub = DB.SubTransaction(doc)
        sub.Start()
        try:
            fn()
            sub.Commit()
            made[key] += 1
        except Exception as ex:
            sub.RollBack()
            errors.append(u'%s: %s' % (label, ex))

    def level(item):
        lv = DB.Level.Create(doc, item['elevation'])
        lv.Name = item['name']
        difference = item['elevation'] - lv.ProjectElevation
        if abs(difference) > 1e-6:
            lv.Elevation = lv.Elevation + difference

    def grid(item):
        line = DB.Line.CreateBound(DB.XYZ(*item['start']), DB.XYZ(*item['end']))
        DB.Grid.Create(doc, line).Name = item['name']

    def wall(item, types, levels):
        lv = levels[item['level']]
        z = lv.ProjectElevation
        a, b = item['start'], item['end']
        line = DB.Line.CreateBound(DB.XYZ(a[0], a[1], z), DB.XYZ(b[0], b[1], z))
        w = DB.Wall.Create(doc, line, types[item['type_name']].Id, lv.Id, item['height'], item['base_offset'],
                           False, item['structural'])
        if item['location_line'] is not None:
            set_par(w, 'WALL_KEY_REF_PARAM', item['location_line'])
        if bool(w.Flipped) != item['flipped']:
            w.Flip()
        doc.Regenerate()
        w.Location.Curve = line          # put the location line exactly where it was in the source
        phase = phases.get(item['phase'])
        if phase is not None:
            set_par(w, 'PHASE_CREATED', phase)
        top = levels.get(item['top_level'])
        if top is not None:
            set_par(w, 'WALL_HEIGHT_TYPE', top.Id)
            set_par(w, 'WALL_TOP_OFFSET', item['top_offset'])

    phases = dict((name_of(p), p.Id) for p in doc.Phases)
    t = DB.Transaction(doc, 'I&I Version Converter import')
    t.Start()
    try:
        for item in plan['levels']:
            one('levels', u'Level %s' % item['name'], lambda: level(item))
        for item in plan['grids']:
            one('grids', u'Grid %s' % item['name'], lambda: grid(item))
        if plan['walls']:
            doc.Regenerate()
            types = wall_types(doc)
            levels = dict((l.Name, l) for l in all_of(doc, DB.Level))
            for number, item in enumerate(plan['walls'], 1):
                one('walls', u'Wall %d (%s, %s)' % (number, item['type_name'], item['level']),
                    lambda: wall(item, types, levels))
        status = t.Commit()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    if status != DB.TransactionStatus.Committed:
        raise core.UserError('Revit did not accept the change, so nothing was changed.')
    return made, errors
