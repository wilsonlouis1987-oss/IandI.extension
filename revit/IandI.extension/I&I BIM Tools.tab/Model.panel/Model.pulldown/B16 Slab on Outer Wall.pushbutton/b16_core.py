# -*- coding: utf-8 -*-
# =====================================================================
#  B16 SLAB ON THE OUTER PERIMETER OF THE WALLS   (Revit 2026)   v1
#  Open plan -> outline from WALLS (outer face perimeter of the walls of its level, Revit joins the footprints)
#                       or CAD (biggest closed polyline / lines in a linked CAD, closed loops inside = holes) -> floor slab
#    thickness you set (type A_SLB_<mat>_<mm>), top offset, edge offset (+ = beyond the outer face)
#    copy to levels above: '' = none, ALL = every level above, or names "L2, L3"
#  Run again = the B16 slabs on those levels are replaced.  Runs in pyRevit (IronPython 2.7) and Dynamo CPython3.
# =====================================================================
import math, os, re

import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *                           # noqa
clr.AddReference('System')
from System.Collections.Generic import List

MMF = 1.0 / 304.8
LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'B16_slab_log.txt')
TAG = 'B16 SLAB|'


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(str(msg) + '\n')
    except Exception:
        pass


def tname_of(o):
    try:
        return o.GetType().Name
    except Exception:
        return type(o).__name__


def ename(e):
    for bip in (BuiltInParameter.SYMBOL_NAME_PARAM, BuiltInParameter.ALL_MODEL_TYPE_NAME):
        try:
            p = e.get_Parameter(bip)
            if p is not None and p.AsString():
                return p.AsString()
        except Exception:
            pass
    try:
        return Element.Name.GetValue(e)
    except Exception:
        return ''


def idv(eid):
    try:
        return eid.Value
    except Exception:
        return eid.IntegerValue


def plan_view(doc, uidoc):
    try:
        v = uidoc.ActiveView if uidoc is not None else doc.ActiveView
    except Exception:
        v = doc.ActiveView
    if v is not None and tname_of(v) == 'ViewPlan' and not v.IsTemplate and v.GenLevel is not None:
        return v
    try:
        for uv in uidoc.GetOpenUIViews():
            ov = doc.GetElement(uv.ViewId)
            if ov is not None and tname_of(ov) == 'ViewPlan' and not ov.IsTemplate and ov.GenLevel is not None:
                return ov
    except Exception:
        pass
    return None


def levels_of(doc):
    return sorted(FilteredElementCollector(doc).OfClass(Level), key=lambda l: l.Elevation)


def copy_levels(doc, base, text):
    t = str(text or '').strip()
    if not t or t.upper() in ('NONE', 'NO', 'FALSE'):
        return []
    above = [l for l in levels_of(doc) if l.Elevation > base.Elevation + 1e-6]
    if t.upper() in ('ALL', 'ALL ABOVE', 'YES', 'TRUE'):
        return above
    out = []
    for n in re.split(r'[,;|]+', t):
        n = n.strip()
        if not n:
            continue
        hit = [l for l in levels_of(doc) if l.Name.strip().upper() == n.upper()] or \
              [l for l in levels_of(doc) if n.upper() in l.Name.upper()]
        if not hit:
            raise Exception('No level "{0}". Levels: {1}'.format(n, ', '.join(l.Name for l in levels_of(doc))))
        if hit[0].Id != base.Id and hit[0] not in out:
            out.append(hit[0])
    return out


# ------------------------------------------------------------------ outer perimeter of the walls
def walls_on(doc, view, level):
    ws = [w for w in FilteredElementCollector(doc, view.Id).OfClass(Wall) if w.LevelId == level.Id]
    if not ws:
        ws = [w for w in FilteredElementCollector(doc).OfClass(Wall) if w.LevelId == level.Id]
    return [w for w in ws if w.Location is not None and hasattr(w.Location, 'Curve') and w.WallType.Kind != WallKind.Curtain] + \
           [w for w in ws if w.Location is not None and hasattr(w.Location, 'Curve') and w.WallType.Kind == WallKind.Curtain]


def _centre_curve(w):
    """the wall's centre line (Location Line may be a face)"""
    c = w.Location.Curve
    t = w.Width
    key = 0
    try:
        key = w.get_Parameter(BuiltInParameter.WALL_KEY_REF_PARAM).AsInteger()
    except Exception:
        pass
    shift = {2: -t / 2.0, 4: -t / 2.0, 3: t / 2.0, 5: t / 2.0}.get(key, 0.0)   # face of exterior / interior
    if abs(shift) < 1e-9:
        return c
    o = w.Orientation                                     # points to the exterior side
    if w.Flipped:
        o = o.Negate()
    try:
        return c.CreateTransformed(Transform.CreateTranslation(o.Multiply(shift)))
    except Exception:
        return c


def wall_prism(w, z, h, extend):
    """plan footprint of the wall as a thin prism (ends stretched to close corners)"""
    c = _centre_curve(w)
    t = max(w.Width, 10 * MMF)
    p0, p1 = c.GetEndPoint(0), c.GetEndPoint(1)
    flat = Transform.CreateTranslation(XYZ(0, 0, z - p0.Z))
    if tname_of(c) == 'Line':
        d = p1.Subtract(p0).Normalize()                   # no XYZ + / - operators: Dynamo CPython3 has none
        a = XYZ(p0.X, p0.Y, z).Subtract(d.Multiply(extend))
        b = XYZ(p1.X, p1.Y, z).Add(d.Multiply(extend))
        n = XYZ(-d.Y, d.X, 0).Multiply(t / 2.0)
        pts = [a.Add(n), b.Add(n), b.Subtract(n), a.Subtract(n)]
        cl = CurveLoop()
        for i in range(4):
            cl.Append(Line.CreateBound(pts[i], pts[(i + 1) % 4]))
    else:
        cc = c.CreateTransformed(flat)
        o1 = cc.CreateOffset(t / 2.0, XYZ.BasisZ)
        o2 = cc.CreateOffset(-t / 2.0, XYZ.BasisZ)
        cl = CurveLoop()
        cl.Append(o1)
        cl.Append(Line.CreateBound(o1.GetEndPoint(1), o2.GetEndPoint(1)))
        cl.Append(o2.CreateReversed())
        cl.Append(Line.CreateBound(o2.GetEndPoint(0), o1.GetEndPoint(0)))
    loops = List[CurveLoop]()
    loops.Add(cl)
    return GeometryCreationUtilities.CreateExtrusionGeometry(loops, XYZ.BasisZ, h)


def _loop_area(loop):
    pts = []
    for c in loop:
        pts.extend(list(c.Tessellate())[:-1])
    a = 0.0
    for i in range(len(pts)):
        p, q = pts[i], pts[(i + 1) % len(pts)]
        a += p.X * q.Y - q.X * p.Y
    return a / 2.0


def _merge_collinear(curves, z):
    """flatten to z and join straight pieces in one line"""
    flat = []
    for c in curves:
        p0, p1 = c.GetEndPoint(0), c.GetEndPoint(1)
        if tname_of(c) == 'Line':
            flat.append(Line.CreateBound(XYZ(p0.X, p0.Y, z), XYZ(p1.X, p1.Y, z)))
        else:
            flat.append(c.CreateTransformed(Transform.CreateTranslation(XYZ(0, 0, z - p0.Z))))
    out = []
    for c in flat:
        if out and tname_of(c) == 'Line' and tname_of(out[-1]) == 'Line':
            a, b = out[-1], c
            da, db = a.Direction, b.Direction
            if abs(da.X * db.Y - da.Y * db.X) < 1e-6 and da.DotProduct(db) > 0:
                out[-1] = Line.CreateBound(a.GetEndPoint(0), b.GetEndPoint(1))
                continue
        out.append(c)
    if len(out) > 2 and tname_of(out[0]) == 'Line' and tname_of(out[-1]) == 'Line':
        a, b = out[-1], out[0]
        da, db = a.Direction, b.Direction
        if abs(da.X * db.Y - da.Y * db.X) < 1e-6 and da.DotProduct(db) > 0:
            out[0] = Line.CreateBound(a.GetEndPoint(0), b.GetEndPoint(1))
            out.pop()
    cl = CurveLoop()
    for c in out:
        cl.Append(c)
    return cl


def outer_loop(walls, z, gap_mm=100.0):
    """union of the wall footprints -> its outer boundary at height z (CurveLoop)"""
    h = 1.0
    union = None
    skipped = 0
    why = ''
    for w in walls:
        try:
            s = wall_prism(w, z - 0.5, h, max(w.Width / 2.0, gap_mm * MMF))
        except Exception as ex:
            skipped += 1
            if not why:
                why = 'wall id {0}: {1}'.format(idv(w.Id), str(ex).split(chr(10))[0])
                log('wall footprint failed - ' + why)
            continue
        if union is None:
            union = s
        else:
            try:
                union = BooleanOperationsUtils.ExecuteBooleanOperation(union, s, BooleanOperationsType.Union)
            except Exception:
                skipped += 1
    if union is None:
        raise Exception('none of the {0} wall(s) on this level could be used for the outline{1}'.format(
            len(walls), ' - ' + why if why else ''))
    best = None
    for f in union.Faces:
        try:
            if tname_of(f) != 'PlanarFace' or f.FaceNormal.Z < 0.99:
                continue
        except Exception:
            continue
        for el in f.EdgeLoops:
            curves = [e.AsCurve() for e in el]
            cl = CurveLoop()
            try:
                for c in curves:
                    cl.Append(c)
            except Exception:
                cl = CurveLoop.Create(List[Curve](curves))
            a = abs(_loop_area(cl))
            if best is None or a > best[0]:
                best = (a, curves)
    if best is None:
        raise Exception('could not find the outer outline of the walls')
    loop = _merge_collinear(best[1], z)
    if _loop_area(loop) < 0:
        loop.Flip()
    return loop, best[0] * 0.092903, skipped


# ------------------------------------------------------------------ CAD outline (closed polylines / lines end to end)
def _cad_walk(doc, geo, tf, out, layer):
    for g in geo:
        n = tname_of(g)
        if n == 'GeometryInstance':
            _cad_walk(doc, g.GetSymbolGeometry(), tf.Multiply(g.Transform), out, layer)
            continue
        if layer:
            try:
                gs = doc.GetElement(g.GraphicsStyleId)
                nm = gs.GraphicsStyleCategory.Name if gs is not None else ''
                if layer.upper() not in nm.upper():
                    continue
            except Exception:
                continue
        try:
            if n in ('Line', 'Arc'):
                c = g.CreateTransformed(tf)
                if c.IsBound:
                    out.append(c)
                elif n == 'Arc':                          # full circle = a closed loop by itself (two half arcs)
                    import math as _m
                    CLOSED.append([Arc.Create(c.Center, c.Radius, 0.0, _m.pi, c.XDirection, c.YDirection),
                                   Arc.Create(c.Center, c.Radius, _m.pi, 2 * _m.pi, c.XDirection, c.YDirection)])
            elif n == 'PolyLine':
                pts = [tf.OfPoint(p) for p in g.GetCoordinates()]
                segs = [Line.CreateBound(a, b) for a, b in zip(pts, pts[1:]) if a.DistanceTo(b) > 1e-4]
                if len(pts) > 3 and pts[0].DistanceTo(pts[-1]) < 0.01 and len(segs) >= 3:
                    CLOSED.append(segs)                   # a closed polyline is a loop by itself
                else:
                    out.extend(segs)
        except Exception:
            pass


CLOSED = []


def cad_curves(doc, view, layer=''):
    del CLOSED[:]
    out = []
    opt = Options()
    opt.View = view
    for ii in FilteredElementCollector(doc, view.Id).OfClass(ImportInstance):
        try:
            _cad_walk(doc, ii.get_Geometry(opt), Transform.Identity, out, layer)
        except Exception as ex:
            log('cad: ' + str(ex))
    return out


def _flat(c, z):
    p0 = c.GetEndPoint(0)
    if tname_of(c) == 'Line':
        p1 = c.GetEndPoint(1)
        return Line.CreateBound(XYZ(p0.X, p0.Y, z), XYZ(p1.X, p1.Y, z))
    return c.CreateTransformed(Transform.CreateTranslation(XYZ(0, 0, z - p0.Z)))


def cad_loops(curves, z, tol_mm=5.0):
    """closed chains of CAD curves -> [CurveLoop] biggest first"""
    tol = tol_mm * MMF

    def key(p):
        return (int(round(p.X / tol)), int(round(p.Y / tol)))
    curves = [_flat(c, z) for c in curves if c.IsBound and c.Length > tol]
    adj = {}
    for i, c in enumerate(curves):
        for e in (0, 1):
            adj.setdefault(key(c.GetEndPoint(e)), []).append((i, e))
    used = set()
    loops = []
    for i0 in range(len(curves)):
        if i0 in used:
            continue
        chain = [curves[i0]]
        used.add(i0)
        start = key(curves[i0].GetEndPoint(0))
        cur = key(curves[i0].GetEndPoint(1))
        ok = True
        while cur != start:
            nxt = [(i, e) for i, e in adj.get(cur, []) if i not in used]
            if len(nxt) != 1 or len(adj.get(cur, [])) != 2:
                ok = False                                # open end or a branch: not a clean loop
                break
            i, e = nxt[0]
            used.add(i)
            c = curves[i] if e == 0 else curves[i].CreateReversed()
            last = chain[-1].GetEndPoint(1)
            if tname_of(c) == 'Line':                     # weld the small gap at the joint
                c = Line.CreateBound(last, c.GetEndPoint(1))
            chain.append(c)
            cur = key(c.GetEndPoint(1))
        if not ok or len(chain) < 3:
            continue
        try:
            first = chain[0].GetEndPoint(0)
            if tname_of(chain[-1]) == 'Line':
                chain[-1] = Line.CreateBound(chain[-1].GetEndPoint(0), first)
            cl = CurveLoop()
            for c in chain:
                cl.Append(c)
            if not cl.IsOpen():
                loops.append(cl)
        except Exception as ex:
            log('cad loop: ' + str(ex))
    loops.sort(key=lambda l: -abs(_loop_area(l)))
    return loops


def _inside(pt, loop):
    pts = []
    for c in loop:
        pts.extend(list(c.Tessellate())[:-1])
    n, inside = len(pts), False
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        if (a.Y > pt.Y) != (b.Y > pt.Y) and pt.X < (b.X - a.X) * (pt.Y - a.Y) / ((b.Y - a.Y) or 1e-12) + a.X:
            inside = not inside
    return inside


def cad_outline(doc, view, z, layer=''):
    """biggest closed CAD loop = slab edge; closed loops inside it = holes"""
    loops = cad_loops(cad_curves(doc, view, layer), z)
    for segs in CLOSED:                                   # closed polylines / circles straight in
        try:
            cl = CurveLoop()
            if all(tname_of(sg) == 'Line' for sg in segs):
                pts = [sg.GetEndPoint(0) for sg in segs]
                for i in range(len(pts)):
                    a, b = pts[i], pts[(i + 1) % len(pts)]
                    cl.Append(Line.CreateBound(XYZ(a.X, a.Y, z), XYZ(b.X, b.Y, z)))
            else:
                for sg in segs:
                    cl.Append(_flat(sg, z))
            loops.append(cl)
        except Exception as ex:
            log('polyline loop: ' + str(ex))
    loops.sort(key=lambda l: -abs(_loop_area(l)))
    if not loops:
        raise Exception('no closed outline in the CAD{0} - draw the slab edge as a closed polyline'.format(
            ' (layer contains "{0}")'.format(layer) if layer else ''))
    outer = loops[0]
    if _loop_area(outer) < 0:
        outer.Flip()
    holes = []
    for l in loops[1:]:
        p = list(l)[0].GetEndPoint(0)
        if _inside(p, outer) and abs(_loop_area(l)) * 0.092903 >= 0.05:
            if _loop_area(l) > 0:
                l.Flip()
            holes.append(l)
    return outer, holes


# ------------------------------------------------------------------ slab type + slab
def material_id(doc, name):
    mats = list(FilteredElementCollector(doc).OfClass(Material))
    for m in mats:
        if m.Name.upper() == name.upper():
            return m.Id
    for m in mats:
        if name.upper() in m.Name.upper():
            return m.Id
    return Material.Create(doc, name)


def mat_code(m):
    u = m.upper()
    for k, c in (('CONCRETE', 'RCC'), ('RCC', 'RCC'), ('TIMBER', 'TMB'), ('WOOD', 'TMB'), ('STEEL', 'STL')):
        if k in u:
            return c
    return re.sub(r'[^A-Z]', '', u)[:3] or 'GEN'


def slab_type(doc, thk_mm, material, name=''):
    name = name or 'A_SLB_{0}_{1}'.format(mat_code(material), int(round(thk_mm)))
    ft = next((t for t in FilteredElementCollector(doc).OfClass(FloorType) if ename(t) == name), None)
    if ft is None:
        base = doc.GetElement(doc.GetDefaultElementTypeId(ElementTypeGroup.FloorType))
        if base is None or base.GetCompoundStructure() is None:
            base = next(t for t in FilteredElementCollector(doc).OfClass(FloorType) if t.GetCompoundStructure() is not None)
        ft = base.Duplicate(name)
    cs = ft.GetCompoundStructure()
    lay = List[CompoundStructureLayer]()
    lay.Add(CompoundStructureLayer(thk_mm * MMF, MaterialFunctionAssignment.Structure, material_id(doc, material)))
    cs.SetLayers(lay)
    for side in (ShellLayerType.Exterior, ShellLayerType.Interior):
        try:
            cs.SetNumberOfShellLayers(side, 0)
        except Exception:
            pass
    try:
        cs.StructuralMaterialIndex = 0
    except Exception:
        pass
    ft.SetCompoundStructure(cs)
    return ft


try:
    class _Cap(IFailuresPreprocessor):
        __namespace__ = 'B16_SLAB'

        def PreprocessFailures(self, fa):
            for f in fa.GetFailureMessages():
                try:
                    if f.GetSeverity() == FailureSeverity.Warning:
                        fa.DeleteWarning(f)
                except Exception:
                    pass
            return FailureProcessingResult.Continue
except Exception:
    _Cap = None


def in_tx(doc, name, fn):
    t = Transaction(doc, name)
    if _Cap is not None:
        try:
            o = t.GetFailureHandlingOptions()
            o.SetFailuresPreprocessor(_Cap())
            t.SetFailureHandlingOptions(o)
        except Exception:
            pass
    t.Start()
    try:
        r = fn()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    t.Commit()
    return r


def tagged_floors(doc, tag):
    res = []
    for e in FilteredElementCollector(doc).OfClass(Floor):
        try:
            c = e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
            if c is not None and (c.AsString() or '') == tag:
                res.append(e.Id)
        except Exception:
            pass
    return res


def run(doc, uidoc, thk=150.0, type_name='', material='Concrete', edge_off=0.0, top_off=0.0, copy_to='',
        structural=False, make=True, source='WALLS', layer=''):
    view = plan_view(doc, uidoc)
    if view is None:
        raise Exception('Open the floor plan of the level with the walls first.')
    level = view.GenLevel
    holes = []
    if str(source or 'WALLS').strip().upper().startswith('C'):
        loop, holes = cad_outline(doc, view, level.Elevation, layer)
        area, skipped = abs(_loop_area(loop)) * 0.092903, 0
        what = 'CAD outline{0}'.format(' (layer "{0}")'.format(layer) if layer else '')
    else:
        walls = walls_on(doc, view, level)
        if not walls:
            raise Exception('No walls on level "{0}" - or use Outline from = CAD'.format(level.Name))
        loop, area, skipped = outer_loop(walls, level.Elevation)
        what = 'outer outline of {0} wall(s)'.format(len(walls))
    if abs(edge_off) > 1e-6:
        try:
            l2 = CurveLoop.CreateViaOffset(loop, edge_off * MMF, XYZ.BasisZ)
            if (abs(_loop_area(l2)) > abs(_loop_area(loop))) != (edge_off > 0):
                l2 = CurveLoop.CreateViaOffset(loop, -edge_off * MMF, XYZ.BasisZ)
            loop = l2
            area = abs(_loop_area(loop)) * 0.092903
        except Exception as ex:
            log('offset: ' + str(ex))
    targets = [level] + copy_levels(doc, level, copy_to)
    out = ['{0} on "{1}": {2} edges, {3:.1f} m2{4}'.format(what[0].upper() + what[1:], level.Name, loop.NumberOfCurves(), area,
                                                          ', {0} hole(s)'.format(len(holes)) if holes else '')]
    if skipped:
        out.append('CHECK {0} wall(s) could not be joined into the outline'.format(skipped))
    if not make:
        out.insert(0, 'ONLY CHECK (Make it = False): slab would go on ' + ', '.join(l.Name for l in targets))
        return out
    st = {'made': [], 'fail': []}

    def work():
        ft = slab_type(doc, thk, material, type_name)
        st['type'] = ename(ft)
        for lv in targets:
            tag = TAG + lv.Name
            for i in tagged_floors(doc, tag):
                try:
                    doc.Delete(i)
                except Exception:
                    pass
            try:
                dz = lv.Elevation - level.Elevation
                mv = Transform.CreateTranslation(XYZ(0, 0, dz))
                loops = List[CurveLoop]()
                for l in [loop] + holes:
                    loops.Add(l if abs(dz) < 1e-9 else CurveLoop.CreateViaTransform(l, mv))
                f = Floor.Create(doc, loops, ft.Id, lv.Id, bool(structural), None, 0.0)
                f.get_Parameter(BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM).Set(top_off * MMF)
                f.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(tag)
                st['made'].append(lv.Name)
            except Exception as ex:
                st['fail'].append('{0}: {1}'.format(lv.Name, (str(ex).splitlines() or ['?'])[0][:100]))

    in_tx(doc, 'B16 Slab on outer wall perimeter', work)
    out.append('Slab "{0}" ({1:.0f} mm, top {2:+.0f} mm, edge {3:+.0f} mm from the outer wall face) on: {4}'.format(
        st.get('type', ''), float(thk), float(top_off), float(edge_off), ', '.join(st['made']) or 'none'))
    for f_ in st['fail']:
        out.append('CHECK ' + f_)
    out.append('Run again = the B16 slab on each of these levels is replaced (Comments = "{0}<level>")'.format(TAG))
    log('\n'.join(out))
    return out
