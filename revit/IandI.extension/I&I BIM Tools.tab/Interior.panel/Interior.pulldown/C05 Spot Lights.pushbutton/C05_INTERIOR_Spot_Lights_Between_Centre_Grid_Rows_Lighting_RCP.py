# Dynamo Python Script node (CPython3) - Revit 2026 / Dynamo 3.6
# Svarda Design - Hall lighting: makes the lighting ceiling plan and places
# one line of spot lights midway between the two centre rows of a grid ceiling.
#
# Inputs:
#   IN[0]  Ceiling        -> "Select Model Element": the grid ceiling, OR the model group that holds it
#   IN[1]  Light          -> text: family or type name of the spot light (part of the name is fine),
#                            or a "Family Types" node
#   IN[2]  Bay size mm    -> ceiling grid module, e.g. 600
#   IN[3]  Angle deg      -> light line direction: 0 = along X, 90 = along Y, 45 = diagonal
#   IN[4]  Offset mm      -> shift the line sideways from the ceiling centre (0 = centre)
#   IN[5]  Run            -> False = preview only, True = create
#
# OUT: [report text, placed elements or preview points]. Any error is written into the report.

import clr, math, traceback
clr.AddReference('RevitAPI')
clr.AddReference('RevitServices')
from Autodesk.Revit.DB import *
from Autodesk.Revit.DB.Structure import StructuralType
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager

doc = DocumentManager.Instance.CurrentDBDocument
MM = 1.0 / 304.8
VIEW_NAME = 'FFL 0 - HALL FLOOR - LIGHTING'
SOURCE_VIEW = 'FFL 0 - HALL FLOOR (RL 100.256 TBC)'
report = []
result = []


def first(x):
    while isinstance(x, (list, tuple)):
        if not x:
            return None
        x = x[0]
    return x


def flat_bottom(el):
    """Largest downward-facing planar face of an element (None if none)."""
    opt = Options()
    opt.ComputeReferences = True
    best = None
    geo = el.get_Geometry(opt)
    if geo is None:
        return None
    for g in geo:
        solids = []
        if isinstance(g, Solid):
            solids = [g]
        elif isinstance(g, GeometryInstance):
            solids = [s for s in g.GetInstanceGeometry() if isinstance(s, Solid)]
        for s in solids:
            for f in s.Faces:
                if isinstance(f, PlanarFace) and f.FaceNormal.Z < -0.99:
                    if best is None or f.Area > best.Area:
                        best = f
    return best


def resolve_ceiling(el):
    """Accept a Ceiling, or a Group containing ceilings: return (ceiling, bottom face)."""
    cands = []
    # a ceiling picked inside a model group -> use the whole group (largest ceiling wins)
    if not isinstance(el, Group) and el.GroupId is not None and \
            not el.GroupId.Equals(ElementId.InvalidElementId):
        report.append('Picked ceiling %s is inside a model group - using the largest ceiling of that group.'
                      % el.Id)
        el = doc.GetElement(el.GroupId)
    if isinstance(el, Group):
        for mid in el.GetMemberIds():
            m = doc.GetElement(mid)
            if m is not None and m.Category is not None and \
                    m.Category.Id.Equals(ElementId(BuiltInCategory.OST_Ceilings)):
                cands.append(m)
        report.append('Selected a model group "%s" with %d ceiling(s) inside.' % (el.Name, len(cands)))
    else:
        cands = [el]
    best = (None, None)
    for c in cands:
        f = flat_bottom(c)
        if f is not None and (best[1] is None or f.Area > best[1].Area):
            best = (c, f)
    return best


def type_name(s):
    """Type name that works in CPython3 (Element.Name.GetValue fails there)."""
    for bip in (BuiltInParameter.SYMBOL_NAME_PARAM, BuiltInParameter.ALL_MODEL_TYPE_NAME):
        prm = s.get_Parameter(bip)
        if prm is not None and prm.AsString():
            return prm.AsString()
    try:
        return s.Name
    except Exception:
        return '?'


def el_type(el):
    """Type name of an instance, safe in CPython3."""
    try:
        t = doc.GetElement(el.GetTypeId())
        return type_name(t) if t is not None else '?'
    except Exception:
        return '?'


def find_symbol(val):
    """IN[1] may be a Family Type node output or a text name (family or type, part of the name is fine)."""
    el = UnwrapElement(val)
    if isinstance(el, FamilySymbol):
        return el
    if not isinstance(val, str) or not val.strip():
        raise Exception('Input 2: type the light family name (or part of it).')
    key = ' '.join(val.lower().split())
    syms = list(FilteredElementCollector(doc).OfClass(FamilySymbol).ToElements())
    def label(s):
        return '%s : %s' % (s.Family.Name, type_name(s))
    hits = [s for s in syms if key in ' '.join(label(s).lower().split())]
    if not hits:
        lights = sorted(set(label(s) for s in syms if s.Category is not None and
                            s.Category.Id.Equals(ElementId(BuiltInCategory.OST_LightingFixtures))))
        raise Exception('No family type in this model matches "%s". It is probably not loaded: '
                        'Insert > Load Family, then run again.\nLighting fixture types loaded now:\n  %s'
                        % (val, '\n  '.join(lights) if lights else '(none)'))
    # prefer lighting fixtures, then exact type-name match
    hits.sort(key=lambda s: (not (s.Category is not None and s.Category.Id.Equals(
        ElementId(BuiltInCategory.OST_LightingFixtures))), type_name(s).lower() != key))
    report.append('Light type: ' + label(hits[0]) +
                  ('   (%d matches, used the first)' % len(hits) if len(hits) > 1 else ''))
    return hits[0]


def main():
    ceiling_in = UnwrapElement(first(IN[0]))
    symbol = find_symbol(first(IN[1]))
    if ceiling_in is None:
        raise Exception('Input 1: select the grid ceiling first.')
    bay = float(IN[2]) * MM
    ang = math.radians(float(IN[3]))
    offset = float(IN[4]) * MM
    run = bool(IN[5])
    if bay <= 0:
        raise Exception('Input 3: bay size must be more than 0.')

    ceiling, bottom = resolve_ceiling(ceiling_in)
    if bottom is None:
        raise Exception('No flat underside found on element %s (%s). Select a flat ceiling '
                        '(sloped ceilings are not supported).' % (ceiling_in.Id, el_type(ceiling_in)))
    report.append('Ceiling: id %s, type "%s", underside area %.1f m2'
                  % (ceiling.Id, el_type(ceiling), bottom.Area * 0.092903))

    # outline points of the underside (world coordinates)
    verts = []
    for loop in bottom.EdgeLoops:
        for e in loop:
            for v in e.AsCurve().Tessellate():
                verts.append(v)
    xs = [v.X for v in verts]
    ys = [v.Y for v in verts]
    z = sum(v.Z for v in verts) / len(verts)
    report.append('Underside extents: X %.0f..%.0f  Y %.0f..%.0f mm (%.1f x %.1f m)'
                  % (min(xs) / MM, max(xs) / MM, min(ys) / MM, max(ys) / MM,
                     (max(xs) - min(xs)) * 0.3048, (max(ys) - min(ys)) * 0.3048))
    d = XYZ(math.cos(ang), math.sin(ang), 0)
    n = XYZ(-math.sin(ang), math.cos(ang), 0)
    # centre line = middle of the ceiling measured across the light direction
    across = [XYZ(v.X, v.Y, 0).DotProduct(n) for v in verts]
    along = [XYZ(v.X, v.Y, 0).DotProduct(d) for v in verts]
    mid_n = (min(across) + max(across)) / 2.0 + offset
    mid_d = (min(along) + max(along)) / 2.0
    origin = d.Multiply(mid_d).Add(n.Multiply(mid_n)).Add(XYZ(0, 0, z))

    def inside(p):
        r = bottom.Project(p)
        return r is not None and r.Distance < 0.05 and bottom.IsInside(r.UVPoint)

    # scan the whole length; spots in the middle of each bay, symmetric about the centre
    half_len = (max(along) - min(along)) / 2.0
    nb = int(half_len / bay) + 2
    cand = [origin.Add(d.Multiply((k + 0.5) * bay)) for k in range(-nb, nb)]
    pts = [p for p in cand if inside(p)]
    report.append('Positions checked: %d, inside ceiling: %d' % (len(cand), len(pts)))
    pts.sort(key=lambda p: p.DotProduct(d))
    report.append('Spots found: %d  (bay %.0f mm, angle %.1f deg, underside z = %.0f mm)'
                  % (len(pts), bay / MM, math.degrees(ang), z / MM))
    if not pts:
        report.append('No spots fit. Check the angle (try 90 or 45) and the offset.')

    if not run:
        report.append('PREVIEW only. Set RUN = True and click Run to create.')
        return ['x %.0f  y %.0f mm' % (p.X / MM, p.Y / MM) for p in pts]

    TransactionManager.Instance.EnsureInTransaction(doc)
    try:
        # ---- 1. lighting view ----
        views = [v for v in FilteredElementCollector(doc).OfClass(ViewPlan).ToElements() if not v.IsTemplate]
        lv = [v for v in views if v.Name == VIEW_NAME]
        if lv:
            lv = lv[0]
            report.append('View already exists: ' + VIEW_NAME)
        else:
            src = [v for v in views if v.Name == SOURCE_VIEW and v.ViewType == ViewType.CeilingPlan]
            if not src:                                   # other project: the open ceiling plan, else any ceiling plan
                av = doc.ActiveView
                if av is not None and av.ViewType == ViewType.CeilingPlan and not av.IsTemplate:
                    src = [av]
                else:
                    src = [v for v in views if v.ViewType == ViewType.CeilingPlan]
                if src:
                    report.append('Ceiling plan "%s" is not in this project - lighting view copied from "%s".' % (SOURCE_VIEW, src[0].Name))
            if not src:
                raise Exception('No ceiling plan in this project to copy for the lighting view (looked for "' + SOURCE_VIEW + '", the open view and every ceiling plan).')
            lv = doc.GetElement(src[0].Duplicate(ViewDuplicateOption.WithDetailing))
            lv.Name = VIEW_NAME
            report.append('Created view: ' + VIEW_NAME)
        if not lv.ViewTemplateId.Equals(ElementId.InvalidElementId):
            lv.ViewTemplateId = ElementId.InvalidElementId
        p = lv.get_Parameter(BuiltInParameter.VIEW_DISCIPLINE)
        if p is not None and not p.IsReadOnly:
            p.Set(8)  # Electrical
        sd = lv.LookupParameter('Sub-Discipline')
        if sd is not None and not sd.IsReadOnly and sd.StorageType == StorageType.String:
            sd.Set('Lighting')

        solid = [fp for fp in FilteredElementCollector(doc).OfClass(FillPatternElement)
                 if fp.GetFillPattern().IsSolidFill]
        ogs = OverrideGraphicSettings()
        ogs.SetProjectionLineColor(Color(0, 112, 192))
        ogs.SetProjectionLineWeight(5)
        if solid:
            ogs.SetSurfaceForegroundPatternId(solid[0].Id)
            ogs.SetSurfaceForegroundPatternColor(Color(255, 242, 204))
        ogs.SetSurfaceTransparency(40)
        lv.SetCategoryOverrides(ElementId(BuiltInCategory.OST_Ceilings), ogs)
        lo = OverrideGraphicSettings()
        lo.SetProjectionLineColor(Color(255, 0, 0))
        lo.SetProjectionLineWeight(6)
        lv.SetCategoryOverrides(ElementId(BuiltInCategory.OST_LightingFixtures), lo)

        # ---- 2. spot lights ----
        if not symbol.IsActive:
            symbol.Activate()
            doc.Regenerate()
        level = doc.GetElement(ceiling.LevelId)
        placed = []
        how = ''
        for pt in pts:
            inst = None
            try:   # face-based: sit on the ceiling underside
                inst = doc.Create.NewFamilyInstance(bottom.Reference, pt, d, symbol)
                how = 'on ceiling face'
            except Exception:
                inst = None
            if inst is None:
                try:   # ceiling-hosted
                    inst = doc.Create.NewFamilyInstance(pt, symbol, ceiling, level, StructuralType.NonStructural)
                    how = 'hosted by ceiling'
                except Exception:
                    inst = None
            if inst is None:   # plain level-based, raised to ceiling height
                inst = doc.Create.NewFamilyInstance(XYZ(pt.X, pt.Y, level.Elevation), symbol, level,
                                                    StructuralType.NonStructural)
                off = inst.get_Parameter(BuiltInParameter.INSTANCE_ELEVATION_PARAM)
                if off is None or off.IsReadOnly:
                    off = inst.get_Parameter(BuiltInParameter.INSTANCE_FREE_HOST_OFFSET_PARAM)
                if off is not None and not off.IsReadOnly:
                    off.Set(z - level.Elevation)
                how = 'on level, offset to ceiling'
            cm = inst.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
            if cm is not None and not cm.IsReadOnly:
                cm.Set('HALL SPOT - centre line')
            placed.append(inst)
        report.append('Placed %d spot lights (%s). Comments = "HALL SPOT - centre line".' % (len(placed), how))
    finally:
        TransactionManager.Instance.TransactionTaskDone()
    return placed


try:
    result = main()
except Exception as _ex:
    if str(_ex).startswith('No family type in this model matches'):
        report.append('FAMILY MISSING - load the light family first (Insert > Load Family), or type the name of a family that is already loaded.')
        report.append(str(_ex))
    else:
        report.append('ERROR:\n' + traceback.format_exc())

try:   # also save the report as text, easier to read than the Watch node
    import os
    with open(os.path.join(os.environ.get('TEMP', 'C:\\Temp'), 'C05_lighting_report.txt'), 'w') as fh:
        fh.write('\n'.join(report) + '\n')
except Exception:
    pass

OUT = ['\n'.join(report), result]
