# -*- coding: utf-8 -*-
"""Openings and Penetrations - reading the model, building the opening family, placing and updating openings.
scan() only reads. Every change function makes one transaction (one Undo)."""
from __future__ import division

import math
import os

from Autodesk.Revit import DB
from System.Collections.Generic import List

import opm_core as core

FT = 304.8
FAMILY = 'II_Penetration_Box'
FAMILIES = {'box': FAMILY, 'round_wall': 'II_Penetration_Round_Wall', 'round_floor': 'II_Penetration_Round_Floor'}
# family parameter -> row value, per kind
SIZES = {'box': (('Width', 'width'), ('Height', 'height'), ('Depth', 'depth')),
         'round_wall': (('Diameter', 'width'), ('Depth', 'depth')),
         'round_floor': (('Diameter', 'width'), ('Height', 'height'))}
TEMPLATE = 'Metric Generic Model.rft'
START = {'Width': 300.0, 'Depth': 200.0, 'Height': 300.0, 'Diameter': 200.0}      # mm, the starting sizes

SERVICES = [('pipes', 'Pipe', 'OST_PipeCurves'), ('ducts', 'Duct', 'OST_DuctCurves'),
            ('trays', 'Cable tray', 'OST_CableTray'), ('conduits', 'Conduit', 'OST_Conduit')]


class OpmError(Exception):
    """a message for the user"""


def idv(eid):
    try:
        return eid.Value
    except AttributeError:
        return eid.IntegerValue


def name_of(e):
    if e is None:
        return u''
    try:
        return DB.Element.Name.GetValue(e)
    except Exception:
        return e.Name


def xyz_mm(p):
    return (p.X * FT, p.Y * FT, p.Z * FT)


def vec(p):
    return (p.X, p.Y, p.Z)


def param_mm(e, bip_name):
    p = e.get_Parameter(getattr(DB.BuiltInParameter, bip_name))
    return p.AsDouble() * FT if (p is not None and p.HasValue) else 0.0


def text_param(e, bip_name):
    p = e.get_Parameter(getattr(DB.BuiltInParameter, bip_name))
    return (p.AsString() or u'') if p is not None else u''


def set_text(e, bip_name, value):
    p = e.get_Parameter(getattr(DB.BuiltInParameter, bip_name))
    if p is not None and not p.IsReadOnly:
        p.Set(value)


def collect(doc, cls=None, category=None):
    """a LIST, never a live collector: elements are changed while the result is used"""
    c = DB.FilteredElementCollector(doc)
    if cls is not None:
        c = c.OfClass(cls)
    if category is not None:
        c = c.OfCategory(getattr(DB.BuiltInCategory, category))
    return list(c.WhereElementIsNotElementType().ToElements())


def section(e, service):
    """('round', diameter) or ('rect', width, height) in mm, outside size plus insulation"""
    insulation = 2.0 * param_mm(e, 'RBS_REFERENCE_INSULATION_THICKNESS')
    if service == 'Pipe':
        d = param_mm(e, 'RBS_PIPE_OUTER_DIAMETER') or param_mm(e, 'RBS_PIPE_DIAMETER_PARAM')
        return ('round', d + insulation)
    if service == 'Conduit':
        return ('round', param_mm(e, 'RBS_CONDUIT_OUTER_DIAM_PARAM') or param_mm(e, 'RBS_CONDUIT_DIAMETER_PARAM'))
    if service == 'Cable tray':
        return ('rect', param_mm(e, 'RBS_CABLETRAY_WIDTH_PARAM'), param_mm(e, 'RBS_CABLETRAY_HEIGHT_PARAM'))
    w, h = param_mm(e, 'RBS_CURVE_WIDTH_PARAM'), param_mm(e, 'RBS_CURVE_HEIGHT_PARAM')
    if w > 0 and h > 0:
        return ('rect', w + insulation, h + insulation)
    return ('round', param_mm(e, 'RBS_CURVE_DIAMETER_PARAM') + insulation)


def axes(e, line, transform):
    """direction of the run and of its section's width / height, in this model"""
    d = transform.OfVector(line.Direction).Normalize()
    bx = None
    try:
        for connector in e.ConnectorManager.Connectors:
            bx = transform.OfVector(connector.CoordinateSystem.BasisX)
            break
    except Exception:
        pass
    if bx is None or abs(bx.DotProduct(d)) > 0.9:
        reference = DB.XYZ.BasisZ if abs(d.Z) < 0.9 else DB.XYZ.BasisX
        bx = reference.CrossProduct(d)
    bx = bx.Subtract(d.Multiply(bx.DotProduct(d))).Normalize()
    return vec(d), vec(bx), vec(d.CrossProduct(bx).Normalize())


def services_of(doc, options):
    """{uid: run}; uid of a linked element = link uid + ':' + element uid (the same as B11)"""
    sources = [(doc, DB.Transform.Identity, u'', u'')]
    if options['links']:
        for link in collect(doc, DB.RevitLinkInstance):
            linked = link.GetLinkDocument()
            if linked is not None:
                sources.append((linked, link.GetTotalTransform(), link.UniqueId + u':', linked.Title))
    runs = {}
    for source, transform, prefix, link_name in sources:
        for key, service, category in SERVICES:
            if not options[key]:
                continue
            for e in collect(source, category=category):
                curve = getattr(e.Location, 'Curve', None)
                if not isinstance(curve, DB.Line):
                    continue
                sec = section(e, service)
                if min(sec[1:]) <= 0 or max(sec[1:]) < options['min_size']:
                    continue
                line = DB.Line.CreateBound(transform.OfPoint(curve.GetEndPoint(0)),
                                           transform.OfPoint(curve.GetEndPoint(1)))
                runs[prefix + e.UniqueId] = {'element': e, 'service': service, 'sec': sec, 'line': line,
                                             'transform': transform, 'link': link_name}
    return runs


def solids(host, cache):
    key = idv(host.Id)
    if key not in cache:
        options = DB.Options()
        options.DetailLevel = DB.ViewDetailLevel.Fine
        found = []
        geometry = host.get_Geometry(options)
        if geometry is not None:
            for g in geometry:
                if isinstance(g, DB.Solid) and g.Volume > 1e-9:
                    found.append(g)
                elif isinstance(g, DB.GeometryInstance):
                    found += [x for x in g.GetInstanceGeometry() if isinstance(x, DB.Solid) and x.Volume > 1e-9]
        cache[key] = found
    return cache[key]


def passes(host, line, cache):
    """middle points of the parts of the line inside the host"""
    points = []
    for solid in solids(host, cache):
        result = solid.IntersectWithCurve(line, DB.SolidCurveIntersectionOptions())
        for i in range(result.SegmentCount):
            segment = result.GetCurveSegment(i)
            if segment.Length > 1e-3:
                points.append(segment.Evaluate(0.5, True))
    return points


def levels_of(doc):
    return sorted(collect(doc, DB.Level), key=lambda l: l.ProjectElevation)


def level_at(levels, z_mm):
    below = [l for l in levels if l.ProjectElevation * FT <= z_mm + 1.0]
    level = below[-1] if below else (levels[0] if levels else None)
    if level is None:
        raise OpmError('The project has no level.')
    return level


def thickness_of(host, kind):
    if kind == 'wall':
        return host.Width * FT
    return param_mm(host, 'FLOOR_ATTR_THICKNESS_PARAM') or 200.0


def hosts_near(doc, options, outline):
    found = []
    box = DB.BoundingBoxIntersectsFilter(outline)
    if options['walls']:
        for w in DB.FilteredElementCollector(doc).OfClass(DB.Wall).WherePasses(box).ToElements():
            if w.WallType.Kind != DB.WallKind.Curtain:
                found.append(('wall', w))
    if options['floors']:
        for f in DB.FilteredElementCollector(doc).OfClass(DB.Floor).WherePasses(box).ToElements():
            found.append(('floor', f))
    return found


def kind_of_family(name):
    for kind, family in FAMILIES.items():
        if family == name:
            return kind
    return None


def kind_of_instance(e):
    return kind_of_family(name_of(e.Symbol.Family))


def kind_of_row(row):
    return 'round_' + row['host_kind'] if row.get('shape') == 'round' else 'box'


def below(kind, height):
    """how far the family's origin is under the middle of the opening"""
    return 0.0 if kind == 'round_wall' else height / 2.0


def family_instances(doc):
    return [e for e in collect(doc, DB.FamilyInstance)
            if e.Symbol is not None and e.Symbol.Family is not None and kind_of_instance(e) is not None]


def lookup_mm(e, name):
    p = e.LookupParameter(name)
    return p.AsDouble() * FT if p is not None else 0.0


def host_text(doc, host_uid):
    host = doc.GetElement(host_uid) if host_uid else None
    if host is None:
        return u'', u''
    kind = u'wall' if isinstance(host, DB.Wall) else u'floor'
    return kind, name_of(doc.GetElement(host.GetTypeId()))


def read_markers(doc, runs, levels):
    markers = []
    for e in family_instances(doc):
        data = core.read_tag(text_param(e, 'ALL_MODEL_INSTANCE_COMMENTS'))
        if data is None:
            continue                       # placed by hand: not managed by this tool
        kind = kind_of_instance(e)
        sizes = dict((key, lookup_mm(e, name)) for name, key in SIZES[kind])
        width = sizes['width']
        height = sizes.get('height', width)
        depth = sizes.get('depth', width)
        base = xyz_mm(e.Location.Point)
        centre = (base[0], base[1], base[2] + below(kind, height))
        shape = 'rect' if kind == 'box' else 'round'
        angle = 0.0 if kind == 'round_floor' else math.degrees(e.Location.Rotation)
        level = level_at(levels, centre[2])
        run = runs.get(data['mep'])
        covered = False
        if run is not None and doc.GetElement(data['host']) is not None:
            near = run['line'].Project(DB.XYZ(centre[0] / FT, centre[1] / FT, centre[2] / FT))
            covered = near is not None and near.Distance * FT < max(25.0, min(width, height, depth) / 2.0)
        kind, type_name = host_text(doc, data['host'])
        markers.append({'id': idv(e.Id), 'shape': shape, 'mep': data['mep'], 'host': data['host'], 'centre': centre,
                        'width': width, 'height': height, 'depth': depth,
                        'angle': angle, 'number': text_param(e, 'ALL_MODEL_MARK'),
                        'covered': covered, 'service': data['service'], 'size': data['size'], 'host_kind': kind,
                        'host_type': type_name, 'level': level.Name, 'elevation': level.ProjectElevation * FT,
                        'link': run['link'] if run else u''})
    return markers


def read_b11(doc, runs, levels):
    """openings that B11 has already cut: counted, never changed"""
    natives = []
    for op in collect(doc, DB.Opening):
        parts = text_param(op, 'ALL_MODEL_INSTANCE_COMMENTS').split(u'|')
        if len(parts) < 2 or parts[0] != core.B11_TAG or parts[1] not in runs or op.Host is None:
            continue
        run = runs[parts[1]]
        box = op.get_BoundingBox(None)
        if box is None:
            continue
        centre = xyz_mm(box.Min.Add(box.Max).Multiply(0.5))
        size = (box.Max.Subtract(box.Min))
        level = level_at(levels, centre[2])
        kind, type_name = host_text(doc, op.Host.UniqueId)
        natives.append({'id': idv(op.Id), 'mep': parts[1], 'host': op.Host.UniqueId, 'centre': centre,
                        'width': max(size.X, size.Y) * FT, 'height': size.Z * FT, 'depth': min(size.X, size.Y) * FT,
                        'angle': 0.0, 'service': run['service'], 'size': core.size_text(run['sec']),
                        'host_kind': kind, 'host_type': type_name, 'level': level.Name,
                        'elevation': level.ProjectElevation * FT, 'link': run['link']})
    return natives


def scan(doc, options):
    """read only -> (rows, notes)"""
    runs = services_of(doc, options)
    levels = levels_of(doc)
    crossings, notes, cache = [], {}, {}

    def note(text):
        notes[text] = notes.get(text, 0) + 1

    for uid, run in runs.items():
        line, sec = run['line'], run['sec']
        clearance = options['pipe_clearance'] if run['service'] in ('Pipe', 'Conduit') else options['duct_clearance']
        reach = (max(sec[1:]) + clearance) / FT
        a, b = line.GetEndPoint(0), line.GetEndPoint(1)
        low = DB.XYZ(min(a.X, b.X) - reach, min(a.Y, b.Y) - reach, min(a.Z, b.Z) - reach)
        high = DB.XYZ(max(a.X, b.X) + reach, max(a.Y, b.Y) + reach, max(a.Z, b.Z) + reach)
        d, bx, by = axes(run['element'], run['element'].Location.Curve, run['transform'])
        for kind, host in hosts_near(doc, options, DB.Outline(low, high)):
            try:
                points = passes(host, line, cache)
                if not points:
                    continue
                wall_dir = None
                if kind == 'wall':
                    curve = getattr(host.Location, 'Curve', None)
                    if not isinstance(curve, DB.Line):
                        raise core.Skip('curved wall')
                    wall_dir = vec(curve.Direction)
                box = core.box_for(kind, d, bx, by, sec, clearance, thickness_of(host, kind), wall_dir,
                                   options['round'])
                for point in points:
                    centre = xyz_mm(point)
                    level = level_at(levels, centre[2])
                    row = {'mep': uid, 'host': host.UniqueId, 'centre': centre, 'service': run['service'],
                           'size': core.size_text(sec), 'host_kind': kind,
                           'host_type': name_of(doc.GetElement(host.GetTypeId())), 'level': level.Name,
                           'elevation': level.ProjectElevation * FT, 'link': run['link']}
                    row.update(box)
                    crossings.append(row)
            except core.Skip as ex:
                note(u'%s' % ex)
            except Exception as ex:
                note(u'could not be checked: %s' % ex)
    rows = core.match(crossings, read_markers(doc, runs, levels), read_b11(doc, runs, levels))
    texts = [u'%d crossing(s): %s' % (count, text) for text, count in sorted(notes.items())]
    texts.insert(0, u'%d service run(s) checked.' % len(runs))
    return rows, texts


# ---------------------------------------------------------------- the opening family
class _Failures(DB.IFailuresPreprocessor):
    """errors roll the step back and are reported; warnings are noted and removed"""

    def __init__(self):
        self.errors, self.warnings = [], []

    def PreprocessFailures(self, accessor):
        bad = False
        for failure in list(accessor.GetFailureMessages()):
            text = failure.GetDescriptionText()
            if failure.GetSeverity() == DB.FailureSeverity.Warning:
                self.warnings.append(text)
                accessor.DeleteWarning(failure)
            else:
                self.errors.append(text)
                bad = True
        return DB.FailureProcessingResult.ProceedWithRollBack if bad else DB.FailureProcessingResult.Continue


def transaction(doc, name, work):
    t = DB.Transaction(doc, name)
    t.Start()
    failures = _Failures()
    options = t.GetFailureHandlingOptions()
    options.SetFailuresPreprocessor(failures)
    options.SetClearAfterRollback(True)
    t.SetFailureHandlingOptions(options)
    try:
        result = work()
        status = t.Commit()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    if failures.errors or status != DB.TransactionStatus.Committed:
        raise OpmError(u'%s: %s' % (name, u'; '.join(failures.errors) or u'Revit did not accept the change'))
    return result


def family_file(app, kind='box'):
    folder = os.path.join(os.environ['APPDATA'], 'pyRevit', 'II_Openings', 'R%s' % app.VersionNumber)
    return os.path.join(folder, FAMILIES[kind] + '.rfa')


def template_file(app):
    roots = []
    if app.FamilyTemplatePath:
        roots.append(app.FamilyTemplatePath)
    base = r'C:\ProgramData\Autodesk\RVT %s\Family Templates' % app.VersionNumber
    roots += [os.path.join(base, 'English'), base]
    for root in roots:
        for folder in (root, os.path.join(root, 'English')):
            path = os.path.join(folder, TEMPLATE)
            if os.path.isfile(path):
                return path
    raise OpmError(u'The family template "%s" was not found on this PC.' % TEMPLATE)


def build_family(app, path):
    """a parametric box (instance Width, Depth, Height), origin at the middle of its bottom face.
    Flex tested before it is saved."""
    fdoc = app.NewFamilyDocument(template_file(app))
    try:
        fm = fdoc.FamilyManager
        views = [v for v in DB.FilteredElementCollector(fdoc).OfClass(DB.View).ToElements() if not v.IsTemplate]
        plan = [v for v in views if v.ViewType == DB.ViewType.FloorPlan]
        front = [v for v in views if v.ViewType == DB.ViewType.Elevation and abs(v.ViewDirection.Y) > 0.9]
        levels = collect(fdoc, DB.Level)
        if not plan or not front or not levels:
            raise OpmError('The family template has no plan, front elevation or level.')
        plan, front, level = plan[0], front[0], levels[0]
        half_w, half_d, height = START['Width'] / 2 / FT, START['Depth'] / 2 / FT, START['Height'] / FT
        params, made = {}, {}

        def centre_plane(normal):
            for plane in DB.FilteredElementCollector(fdoc).OfClass(DB.ReferencePlane).ToElements():
                geometry = plane.GetPlane()
                if abs(abs(geometry.Normal.DotProduct(normal)) - 1) < 1e-6 and abs(geometry.Origin.DotProduct(normal)) < 1e-6:
                    return plane.GetReference()
            raise OpmError('The family template has no centre plane.')

        def dimension(view, start, end, references, equal=False, label=None):
            array = DB.ReferenceArray()
            for reference in references:
                array.Append(reference)
            dim = fdoc.FamilyCreate.NewLinearDimension(view, DB.Line.CreateBound(start, end), array)
            if equal:
                dim.AreSegmentsEqual = True
            if label:
                dim.FamilyLabel = params[label]

        def frame():
            if fm.CurrentType is None:
                fm.NewType(FAMILY)
            for name in ('Width', 'Depth', 'Height'):
                params[name] = fm.get_Parameter(name) or fm.AddParameter(name, DB.GroupTypeId.Geometry,
                                                                         DB.SpecTypeId.Length, True)
                fm.Set(params[name], START[name] / FT)

            def plane(p0, p1, cut, view):
                return fdoc.FamilyCreate.NewReferencePlane(p0, p1, cut, view).GetReference()
            z = DB.XYZ.BasisZ
            made['left'] = plane(DB.XYZ(-half_w, -3, 0), DB.XYZ(-half_w, 3, 0), z, plan)
            made['right'] = plane(DB.XYZ(half_w, -3, 0), DB.XYZ(half_w, 3, 0), z, plan)
            made['near'] = plane(DB.XYZ(-3, -half_d, 0), DB.XYZ(3, -half_d, 0), z, plan)
            made['far'] = plane(DB.XYZ(-3, half_d, 0), DB.XYZ(3, half_d, 0), z, plan)
            made['top'] = plane(DB.XYZ(-3, 0, level.Elevation + height), DB.XYZ(3, 0, level.Elevation + height),
                                DB.XYZ.BasisY, front)
            fdoc.Regenerate()
            cx, cy = centre_plane(DB.XYZ.BasisX), centre_plane(DB.XYZ.BasisY)
            dimension(plan, DB.XYZ(-3, 2, 0), DB.XYZ(3, 2, 0), [made['left'], cx, made['right']], equal=True)
            dimension(plan, DB.XYZ(-3, 2.5, 0), DB.XYZ(3, 2.5, 0), [made['left'], made['right']], label='Width')
            dimension(plan, DB.XYZ(2, -3, 0), DB.XYZ(2, 3, 0), [made['near'], cy, made['far']], equal=True)
            dimension(plan, DB.XYZ(2.5, -3, 0), DB.XYZ(2.5, 3, 0), [made['near'], made['far']], label='Depth')
            dimension(front, DB.XYZ(2, 0, -1), DB.XYZ(2, 0, 3), [level.GetPlaneReference(), made['top']],
                      label='Height')

        def solid():
            z0 = level.Elevation
            corners = [DB.XYZ(-half_w, -half_d, z0), DB.XYZ(half_w, -half_d, z0), DB.XYZ(half_w, half_d, z0),
                       DB.XYZ(-half_w, half_d, z0)]
            loop = DB.CurveArray()
            for i in range(4):
                loop.Append(DB.Line.CreateBound(corners[i], corners[(i + 1) % 4]))
            profile = DB.CurveArrArray()
            profile.Append(loop)
            sketch = DB.SketchPlane.Create(fdoc, DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, corners[0]))
            box = fdoc.FamilyCreate.NewExtrusion(True, profile, sketch, height)
            fdoc.Regenerate()
            options = DB.Options()
            options.ComputeReferences = True
            faces = []
            for g in box.get_Geometry(options):
                if isinstance(g, DB.Solid):
                    faces += [f for f in g.Faces if isinstance(f, DB.PlanarFace)]
            wanted = [('left', DB.XYZ.BasisX, -half_w, plan), ('right', DB.XYZ.BasisX, half_w, plan),
                      ('near', DB.XYZ.BasisY, -half_d, plan), ('far', DB.XYZ.BasisY, half_d, plan),
                      ('top', DB.XYZ.BasisZ, z0 + height, front)]
            for key, axis, where, view in wanted:
                face = [f for f in faces if abs(abs(f.FaceNormal.DotProduct(axis)) - 1) < 1e-6
                        and abs(f.Origin.DotProduct(axis) - where) < 1e-6]
                if not face:
                    raise OpmError(u'A face of the box was not found (%s).' % key)
                fdoc.FamilyCreate.NewAlignment(view, made[key], face[0].Reference)
            made['box'] = box

        def measure():
            b = made['box'].get_BoundingBox(None)
            return ((b.Max.X - b.Min.X) * FT, (b.Max.Y - b.Min.Y) * FT, (b.Max.Z - b.Min.Z) * FT)

        transaction(fdoc, 'II opening family - planes', frame)
        transaction(fdoc, 'II opening family - box', solid)
        for values in ((720.0, 350.0, 510.0), (120.0, 90.0, 150.0)):
            def flex():
                for name, value in zip(('Width', 'Depth', 'Height'), values):
                    fm.Set(params[name], value / FT)
                fdoc.Regenerate()
            transaction(fdoc, 'II opening family - flex', flex)
            got = measure()
            if any(abs(got[i] - values[i]) > 1.0 for i in range(3)):
                raise OpmError(u'The opening family did not resize correctly (asked %s, got %s). Nothing was added '
                               u'to the project.' % (values, tuple(round(v) for v in got)))
        if not os.path.isdir(os.path.dirname(path)):
            os.makedirs(os.path.dirname(path))
        save = DB.SaveAsOptions()
        save.OverwriteExistingFile = False
        fdoc.SaveAs(path, save)
    finally:
        fdoc.Close(False)


def build_round(app, path, kind):
    """a parametric cylinder: through a wall (axis along Y, origin in its middle) or through a floor (upright, origin at
    the bottom). Revit accepts the diameter dimension in more than one way, so each way is tried in a new family and
    only one that passes the flex test is saved."""
    problems = []
    for halves, use_edge in ((True, False), (False, False), (True, True), (False, True)):
        fdoc = app.NewFamilyDocument(template_file(app))
        try:
            _cylinder(fdoc, kind, halves, use_edge)
            if not os.path.isdir(os.path.dirname(path)):
                os.makedirs(os.path.dirname(path))
            save = DB.SaveAsOptions()
            save.OverwriteExistingFile = False
            fdoc.SaveAs(path, save)
            return u'%s, %s' % (u'two half circles' if halves else u'one circle', u'edge' if use_edge else u'sketch line')
        except Exception as ex:
            problems.append(u'%s' % ex)
        finally:
            fdoc.Close(False)
    raise OpmError(u'The round opening family could not be made. Nothing was added to the project.\n- '
                   + u'\n- '.join(problems))


def _cylinder(fdoc, kind, halves, use_edge):
    wall = kind == 'round_wall'
    through = 'Depth' if wall else 'Height'
    fm = fdoc.FamilyManager
    views = [v for v in DB.FilteredElementCollector(fdoc).OfClass(DB.View).ToElements() if not v.IsTemplate]
    plan = [v for v in views if v.ViewType == DB.ViewType.FloorPlan]
    front = [v for v in views if v.ViewType == DB.ViewType.Elevation and abs(v.ViewDirection.Y) > 0.9]
    levels = collect(fdoc, DB.Level)
    if not plan or not front or not levels:
        raise OpmError('The family template has no plan, front elevation or level.')
    plan, front, level = plan[0], front[0], levels[0]
    z0 = level.Elevation
    radius, length = START['Diameter'] / 2 / FT, START[through] / FT
    params, made = {}, {}

    def frame():
        if fm.CurrentType is None:
            fm.NewType(FAMILIES[kind])
        for name in ('Diameter', through):
            params[name] = fm.get_Parameter(name) or fm.AddParameter(name, DB.GroupTypeId.Geometry,
                                                                     DB.SpecTypeId.Length, True)
            fm.Set(params[name], START[name] / FT)

        def plane(p0, p1, cut_vector, view):
            return fdoc.FamilyCreate.NewReferencePlane(p0, p1, cut_vector, view).GetReference()

        def dimension(view, start, end, references, equal=False, label=None):
            array = DB.ReferenceArray()
            for reference in references:
                array.Append(reference)
            dim = fdoc.FamilyCreate.NewLinearDimension(view, DB.Line.CreateBound(start, end), array)
            if equal:
                dim.AreSegmentsEqual = True
            if label:
                dim.FamilyLabel = params[label]
        if wall:
            made['near'] = plane(DB.XYZ(-3, -length / 2, 0), DB.XYZ(3, -length / 2, 0), DB.XYZ.BasisZ, plan)
            made['far'] = plane(DB.XYZ(-3, length / 2, 0), DB.XYZ(3, length / 2, 0), DB.XYZ.BasisZ, plan)
            fdoc.Regenerate()
            centre = [p for p in DB.FilteredElementCollector(fdoc).OfClass(DB.ReferencePlane).ToElements()
                      if abs(abs(p.GetPlane().Normal.Y) - 1) < 1e-6 and abs(p.GetPlane().Origin.Y) < 1e-6]
            if not centre:
                raise OpmError('The family template has no centre plane.')
            dimension(plan, DB.XYZ(2, -3, 0), DB.XYZ(2, 3, 0), [made['near'], centre[0].GetReference(), made['far']],
                      equal=True)
            dimension(plan, DB.XYZ(2.5, -3, 0), DB.XYZ(2.5, 3, 0), [made['near'], made['far']], label='Depth')
        else:
            made['top'] = plane(DB.XYZ(-3, 0, z0 + length), DB.XYZ(3, 0, z0 + length), DB.XYZ.BasisY, front)
            fdoc.Regenerate()
            dimension(front, DB.XYZ(2, 0, -1), DB.XYZ(2, 0, 3), [level.GetPlaneReference(), made['top']],
                      label='Height')

    def solid():
        if wall:
            origin, axis, side, normal = DB.XYZ(0, -length / 2, z0), DB.XYZ.BasisX, DB.XYZ.BasisZ, DB.XYZ.BasisY
        else:
            origin, axis, side, normal = DB.XYZ(0, 0, z0), DB.XYZ.BasisX, DB.XYZ.BasisY, DB.XYZ.BasisZ
        loop = DB.CurveArray()
        spans = ((0.0, math.pi), (math.pi, 2 * math.pi)) if halves else ((0.0, 2 * math.pi),)
        for a, b in spans:
            loop.Append(DB.Arc.Create(origin, radius, a, b, axis, side))
        profile = DB.CurveArrArray()
        profile.Append(loop)
        sketch = DB.SketchPlane.Create(fdoc, DB.Plane.CreateByNormalAndOrigin(normal, origin))
        made['solid'] = fdoc.FamilyCreate.NewExtrusion(True, profile, sketch, length)
        fdoc.Regenerate()
        low, high = limits()
        i = 1 if wall else 2
        want = -length / 2 if wall else z0
        if abs(low[i] - want) > 1e-6:              # the extrusion went the other way
            made['solid'].StartOffset = 0.0
            made['solid'].EndOffset = -length
            fdoc.Regenerate()

    def limits():
        b = made['solid'].get_BoundingBox(None)
        return (b.Min.X, b.Min.Y, b.Min.Z), (b.Max.X, b.Max.Y, b.Max.Z)

    def lock():
        options = DB.Options()
        options.ComputeReferences = True
        solids_ = [g for g in made['solid'].get_Geometry(options) if isinstance(g, DB.Solid) and g.Volume > 0]
        axis = DB.XYZ.BasisY if wall else DB.XYZ.BasisZ
        view = plan if wall else front
        wanted = (('near', -length / 2), ('far', length / 2)) if wall else (('top', z0 + length),)
        faces = [f for s in solids_ for f in s.Faces if isinstance(f, DB.PlanarFace)
                 and abs(abs(f.FaceNormal.DotProduct(axis)) - 1) < 1e-6]
        for key, where in wanted:
            face = [f for f in faces if abs(f.Origin.DotProduct(axis) - where) < 1e-6]
            if not face:
                raise OpmError(u'A face of the cylinder was not found (%s).' % key)
            fdoc.FamilyCreate.NewAlignment(view, made[key], face[0].Reference)
        if use_edge:
            arcs = [e for s in solids_ for e in s.Edges if isinstance(e.AsCurve(), DB.Arc)]
            level_of = (lambda c: c.Center.Y) if wall else (lambda c: c.Center.Z)
            end = length / 2 if wall else z0 + length
            references = [e.Reference for e in arcs if abs(level_of(e.AsCurve()) - end) < 1e-6]
        else:
            references = [c.GeometryCurve.Reference for c in made['solid'].Sketch.GetAllElements()
                          for c in [fdoc.GetElement(c)] if isinstance(c, DB.ModelCurve)]
        references = [r for r in references if r is not None]
        if not references:
            raise OpmError('No circle to dimension.')
        r = radius * 0.7
        spot = DB.XYZ(r, length / 2, z0 + r) if wall else DB.XYZ(r, r, z0)
        dim = fdoc.FamilyCreate.NewDiameterDimension(front if wall else plan, references[0], spot)
        dim.FamilyLabel = params['Diameter']

    transaction(fdoc, 'II round opening - planes', frame)
    transaction(fdoc, 'II round opening - cylinder', solid)
    transaction(fdoc, 'II round opening - lock', lock)
    for diameter, long_ in ((520.0, 350.0), (60.0, 140.0)):
        def flex():
            fm.Set(params['Diameter'], diameter / FT)
            fm.Set(params[through], long_ / FT)
            fdoc.Regenerate()
        transaction(fdoc, 'II round opening - flex', flex)
        # measured on the true circles: a bounding box of a round solid can read a few mm short
        options = DB.Options()
        circles = [e.AsCurve() for g in made['solid'].get_Geometry(options) if isinstance(g, DB.Solid)
                   for e in g.Edges]
        circles = [c for c in circles if isinstance(c, DB.Arc)]
        if not circles:
            raise OpmError('The round shape was lost while resizing.')
        axis = 1 if wall else 2
        xyz = [(c.Center.X * FT, c.Center.Y * FT, c.Center.Z * FT) for c in circles]
        ends = sorted(point[axis] for point in xyz)
        want_ends = (-long_ / 2, long_ / 2) if wall else (z0 * FT, z0 * FT + long_)
        off_centre = [point for point in xyz if abs(point[0]) > 1.0 or (wall and abs(point[2] - z0 * FT) > 1.0)
                      or (not wall and abs(point[1]) > 1.0)]
        radii = [c.Radius * FT for c in circles]
        if (off_centre or any(abs(2 * r - diameter) > 1.0 for r in radii)
                or abs(ends[0] - want_ends[0]) > 1.0 or abs(ends[-1] - want_ends[1]) > 1.0):
            raise OpmError(u'It did not resize correctly (asked diameter %.0f length %.0f, got diameter %.0f from '
                           u'%.0f to %.0f).' % (diameter, long_, 2 * radii[0], ends[0], ends[-1]))


def loaded_symbol(doc, kind='box'):
    for family in DB.FilteredElementCollector(doc).OfClass(DB.Family).ToElements():
        if name_of(family) == FAMILIES[kind]:
            return doc.GetElement(list(family.GetFamilySymbolIds())[0])
    return None


def symbol(doc, kind='box'):
    """the family type in the project; builds and loads the family the first time"""
    found = loaded_symbol(doc, kind)
    if found is not None:
        return found
    app = doc.Application
    path = family_file(app, kind)
    if not os.path.isfile(path):
        if kind == 'box':
            build_family(app, path)
        else:
            build_round(app, path, kind)
    transaction(doc, 'I&I load opening family', lambda: doc.LoadFamily(path))
    found = loaded_symbol(doc, kind)
    if found is None:
        raise OpmError(u'The family could not be loaded: %s' % path)
    return found


# ---------------------------------------------------------------- changing the model
def set_box(doc, instance, row, levels):
    kind = kind_of_instance(instance)
    for name, key in SIZES[kind]:
        p = instance.LookupParameter(name)
        if p is None or p.IsReadOnly:
            raise OpmError(u'The family has no "%s" instance parameter.' % name)
        p.Set(row[key] / FT)
    doc.Regenerate()
    centre = row['centre']
    target = DB.XYZ(centre[0] / FT, centre[1] / FT, (centre[2] - below(kind, row['height'])) / FT)
    move = target.Subtract(instance.Location.Point)
    if move.GetLength() > 1e-6:
        DB.ElementTransformUtils.MoveElement(doc, instance.Id, move)
        doc.Regenerate()
    turn = math.radians(row['angle']) - instance.Location.Rotation
    if kind != 'round_floor' and abs(turn) > 1e-6:
        axis = DB.Line.CreateBound(target, target.Add(DB.XYZ.BasisZ))
        DB.ElementTransformUtils.RotateElement(doc, instance.Id, axis, turn)
        doc.Regenerate()
    if instance.Location.Point.DistanceTo(target) * FT > 5.0:
        raise OpmError('Revit did not put the opening at the crossing.')
    set_text(instance, 'ALL_MODEL_INSTANCE_COMMENTS', core.tag(row['mep'], row['host'], row['service'], row['size']))


def place(doc, family_type, row, levels):
    if not family_type.IsActive:
        family_type.Activate()
        doc.Regenerate()
    level = level_at(levels, row['centre'][2])
    z = row['centre'][2] - below(kind_of_family(name_of(family_type.Family)), row['height'])
    point = DB.XYZ(row['centre'][0] / FT, row['centre'][1] / FT, z / FT)
    instance = doc.Create.NewFamilyInstance(point, family_type, level, DB.Structure.StructuralType.NonStructural)
    doc.Regenerate()
    set_box(doc, instance, row, levels)
    return instance


def each(doc, name, rows, work):
    """one transaction; every row in its own sub-transaction -> (done, errors)"""
    result = {'done': 0, 'errors': []}

    def run():
        for row in rows:
            sub = DB.SubTransaction(doc)
            sub.Start()
            try:
                work(row)
                sub.Commit()
                result['done'] += 1
            except Exception as ex:
                sub.RollBack()
                result['errors'].append(u'%s %s on %s: %s' % (row.get('service'), row.get('size'), row.get('level'), ex))
    transaction(doc, name, run)
    return result['done'], result['errors']


def create(doc, rows):
    types = dict((kind, symbol(doc, kind)) for kind in sorted(set(kind_of_row(r) for r in rows)))
    levels = levels_of(doc)
    return each(doc, 'I&I create openings', rows, lambda row: place(doc, types[kind_of_row(row)], row, levels))


def element_id(value):
    import System
    return DB.ElementId(System.Int64(value))


def update(doc, rows):
    """resize / move; a box that has the wrong shape is replaced by the right one and keeps its number"""
    levels = levels_of(doc)
    wrong = set(kind_of_row(r) for r in rows if kind_of_instance(doc.GetElement(element_id(r['id']))) != kind_of_row(r))
    types = dict((kind, symbol(doc, kind)) for kind in sorted(wrong))

    def one(row):
        old = doc.GetElement(element_id(row['id']))
        if kind_of_instance(old) == kind_of_row(row):
            set_box(doc, old, row, levels)
            return
        number = text_param(old, 'ALL_MODEL_MARK')
        doc.Delete(old.Id)
        set_text(place(doc, types[kind_of_row(row)], row, levels), 'ALL_MODEL_MARK', number)
    return each(doc, 'I&I update opening sizes', rows, one)


def write_numbers(doc, pairs):
    numbers = dict((row['id'], new) for row, new in pairs)
    return each(doc, 'I&I number openings', [row for row, _new in pairs],
                lambda row: set_text(doc.GetElement(element_id(row['id'])), 'ALL_MODEL_MARK', numbers[row['id']]))


def remove(doc, rows):
    """only markers of this family that this tool tagged"""
    mine = set(idv(e.Id) for e in family_instances(doc)
               if core.read_tag(text_param(e, 'ALL_MODEL_INSTANCE_COMMENTS')) is not None)
    rows = [r for r in rows if r.get('id') in mine]
    return each(doc, 'I&I remove openings not needed', rows, lambda row: doc.Delete(element_id(row['id'])))


def show(uidoc, rows):
    """select the openings (or, for missing ones, the host and the service) and zoom to them"""
    doc = uidoc.Document
    ids = List[DB.ElementId]()
    for row in rows:
        if row.get('id') is not None:
            ids.Add(element_id(row['id']))
        else:
            for uid in (row['host'], row['mep']):
                e = doc.GetElement(uid) if u':' not in uid else None
                if e is not None:
                    ids.Add(e.Id)
    if not ids.Count:
        raise OpmError('Nothing from these lines can be selected here (linked elements cannot).')
    uidoc.Selection.SetElementIds(ids)
    uidoc.ShowElements(ids)
