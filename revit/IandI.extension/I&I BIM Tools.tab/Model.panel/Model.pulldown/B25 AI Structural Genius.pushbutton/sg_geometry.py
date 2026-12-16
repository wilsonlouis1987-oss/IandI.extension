# -*- coding: utf-8 -*-
# =====================================================================
#  AI STRUCTURAL GENIUS - architectural geometry recognition (Revit -> plain dict, mm)       Revit 2022+ / IronPython 2.7 / Dynamo CPython3
#  READ ONLY: this module never changes the model.
#  Output geometry dict (see sg_layout.py): levels, walls (+ door / window openings), rooms, floors, stairs, shaft openings,
#  grids, existing columns.  Everything is for ONE plan level (the open floor plan, or the level you name); the layout engine
#  repeats that plan on the storeys above.
#  Version care: ElementId.Value (2024+) vs IntegerValue (older) is handled by sg_idv(); Floor outline from the top face
#  (works in every version); no API that exists only in 2025+ is used without a fallback.
# =====================================================================
import os
import math

import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *                           # noqa

SG_MMF = 1.0 / 304.8


def sg_tname(o):
    try:
        return o.GetType().Name
    except Exception:
        return type(o).__name__


def sg_idv(eid):
    try:
        return int(eid.Value)
    except Exception:
        try:
            return int(eid.IntegerValue)
        except Exception:
            return -1


def sg_log(msg):
    try:
        with open(os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'B25_structural_genius_log.txt'), 'a') as f:
            f.write(str(msg) + '\n')
    except Exception:
        pass


def sg_mm(p):
    return (p.X / SG_MMF, p.Y / SG_MMF)


def sg_levels_of(doc):
    return sorted(FilteredElementCollector(doc).OfClass(Level), key=lambda l: l.Elevation)


def sg_plan_view(doc, uidoc):
    """the open floor plan (or any open plan) - same rule as B19"""
    try:
        v = uidoc.ActiveView if uidoc is not None else doc.ActiveView
    except Exception:
        v = doc.ActiveView
    if v is not None and sg_tname(v) == 'ViewPlan' and not v.IsTemplate and v.GenLevel is not None:
        return v
    try:
        for uv in uidoc.GetOpenUIViews():
            ov = doc.GetElement(uv.ViewId)
            if ov is not None and sg_tname(ov) == 'ViewPlan' and not ov.IsTemplate and ov.GenLevel is not None:
                return ov
    except Exception:
        pass
    return None


def _sg_curve_pts(c, n=8):
    """polyline (mm) of a curve: line = 2 points, arc / other = tessellated"""
    try:
        if sg_tname(c) == 'Line':
            return [sg_mm(c.GetEndPoint(0)), sg_mm(c.GetEndPoint(1))]
        return [sg_mm(p) for p in c.Tessellate()]
    except Exception:
        return []


def _sg_loop_to_poly(curves):
    pts = []
    for c in curves:
        seg = _sg_curve_pts(c)
        for p in seg[:-1]:
            pts.append(p)
    return pts


def sg_wall_height(w, lvl, levels):
    try:
        p = w.get_Parameter(BuiltInParameter.WALL_USER_HEIGHT_PARAM)
        if p is not None and p.AsDouble() > 0:
            return p.AsDouble() / SG_MMF
    except Exception:
        pass
    try:
        bb = w.get_BoundingBox(None)
        return (bb.Max.Z - bb.Min.Z) / SG_MMF
    except Exception:
        return 3000.0


def sg_is_exterior(w):
    try:
        p = w.get_Parameter(BuiltInParameter.FUNCTION_PARAM)
        if p is not None:
            return int(p.AsInteger()) == 1                  # WallFunction.Exterior
    except Exception:
        pass
    try:
        return str(w.WallType.Function) in ('Exterior', '1')
    except Exception:
        return False


def sg_opening_width(fi):
    for bip in (BuiltInParameter.DOOR_WIDTH, BuiltInParameter.WINDOW_WIDTH, BuiltInParameter.FAMILY_WIDTH_PARAM):
        for src in (fi, fi.Symbol):
            try:
                p = src.get_Parameter(bip)
                if p is not None and p.AsDouble() > 0:
                    return p.AsDouble() / SG_MMF
            except Exception:
                pass
    for nm in ('Width', 'Rough Width'):
        for src in (fi, fi.Symbol):
            try:
                p = src.LookupParameter(nm)
                if p is not None and p.AsDouble() > 0:
                    return p.AsDouble() / SG_MMF
            except Exception:
                pass
    return 900.0


def sg_wall_openings(doc, w, a, b):
    """[(start offset from a mm, width mm)] of doors / windows hosted in wall w"""
    out = []
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    if L < 1.0:
        return out
    d = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
    try:
        ids = w.FindInserts(True, False, False, False)
    except Exception:
        ids = []
    for i in ids:
        try:
            fi = doc.GetElement(i)
            cat = fi.Category.Id
            if sg_idv(cat) not in (int(BuiltInCategory.OST_Doors), int(BuiltInCategory.OST_Windows)):
                continue
            lp = fi.Location.Point
            t0 = (lp.X / SG_MMF - a[0]) * d[0] + (lp.Y / SG_MMF - a[1]) * d[1]
            wd = sg_opening_width(fi)
            out.append((t0 - wd / 2.0, wd))
        except Exception:
            pass
    return out


def _sg_floor_outline(doc, fl):
    """outer boundary of a floor from its top face (mm polygon) or the bounding box"""
    try:
        opt = Options()
        geo = fl.get_Geometry(opt)
        best, bz = None, None
        for g in geo:
            solids = [g] if sg_tname(g) == 'Solid' else []
            if sg_tname(g) == 'GeometryInstance':
                solids = [s for s in g.GetInstanceGeometry() if sg_tname(s) == 'Solid']
            for s in solids:
                for f in s.Faces:
                    if sg_tname(f) != 'PlanarFace':
                        continue
                    if f.FaceNormal.Z < 0.9:
                        continue
                    if bz is None or f.Origin.Z > bz:
                        bz, best = f.Origin.Z, f
        if best is not None:
            loops = best.GetEdgesAsCurveLoops()
            polys = []
            for lp in loops:
                polys.append(_sg_loop_to_poly(list(lp)))
            polys = [p for p in polys if len(p) >= 3]
            if polys:
                polys.sort(key=lambda p: -abs(sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p)))))
                return polys[0]
    except Exception as ex:
        sg_log('floor outline: ' + str(ex))
    try:
        bb = fl.get_BoundingBox(None)
        return [(bb.Min.X / SG_MMF, bb.Min.Y / SG_MMF), (bb.Max.X / SG_MMF, bb.Min.Y / SG_MMF), (bb.Max.X / SG_MMF, bb.Max.Y / SG_MMF), (bb.Min.X / SG_MMF, bb.Max.Y / SG_MMF)]
    except Exception:
        return []


def _sg_bbox_poly(e):
    try:
        bb = e.get_BoundingBox(None)
        return [(bb.Min.X / SG_MMF, bb.Min.Y / SG_MMF), (bb.Max.X / SG_MMF, bb.Min.Y / SG_MMF), (bb.Max.X / SG_MMF, bb.Max.Y / SG_MMF), (bb.Min.X / SG_MMF, bb.Max.Y / SG_MMF)]
    except Exception:
        return []


def _sg_on_level(e, lvl, extra_bips=()):
    for bip in extra_bips:
        try:
            p = e.get_Parameter(bip)
            if p is not None and sg_idv(p.AsElementId()) == sg_idv(lvl.Id):
                return True
        except Exception:
            pass
    try:
        return sg_idv(e.LevelId) == sg_idv(lvl.Id)
    except Exception:
        return False


def sg_read_model(doc, uidoc=None, level_name=None, use_selection=True):
    """Read the architectural model of ONE level into the geometry dict. Never modifies the model.
    level_name None = level of the open plan. use_selection: when walls / rooms / floors are selected only those are read."""
    view = sg_plan_view(doc, uidoc)
    lvls = sg_levels_of(doc)
    lvl = None
    if level_name:
        for l in lvls:
            if l.Name.strip().upper() == str(level_name).strip().upper():
                lvl = l
    if lvl is None and view is not None:
        lvl = view.GenLevel
    if lvl is None:
        raise Exception('Open the floor plan to study (or name the level).')
    geo = {'levels': [{'name': l.Name, 'elev': l.Elevation / SG_MMF} for l in lvls], 'base_level': lvl.Name, 'walls': [], 'rooms': [], 'floors': [],
           'stairs': [], 'openings': [], 'grids': [], 'existing_columns': [], 'meta': {'skipped': [], 'selection': False, 'view': view.Name if view is not None else ''}}
    sel_ids = set()
    if use_selection and uidoc is not None:
        try:
            sel_ids = set(sg_idv(i) for i in uidoc.Selection.GetElementIds())
        except Exception:
            sel_ids = set()
    chosen = {'walls': set(), 'rooms': set(), 'floors': set()}
    if sel_ids:
        for i in sel_ids:
            try:
                try:
                    import System
                    e = doc.GetElement(ElementId(System.Int64(int(i))))     # Revit 2026: ElementId(int) is ambiguous
                except Exception:
                    e = doc.GetElement(ElementId(int(i)))
                t = sg_tname(e)
                if t == 'Wall':
                    chosen['walls'].add(i)
                elif t in ('Room',):
                    chosen['rooms'].add(i)
                elif t == 'Floor':
                    chosen['floors'].add(i)
            except Exception:
                pass
        if any(chosen.values()):
            geo['meta']['selection'] = True
    selmode = geo['meta']['selection']
    # walls
    for w in FilteredElementCollector(doc).OfClass(Wall):
        try:
            wid = sg_idv(w.Id)
            if selmode and wid not in chosen['walls']:
                continue
            if not _sg_on_level(w, lvl, (BuiltInParameter.WALL_BASE_CONSTRAINT,)):
                continue
            kind = str(w.WallType.Kind)
            if kind not in ('Basic', '0') and w.WallType.Kind != WallKind.Basic:
                continue
            c = w.Location.Curve
            if sg_tname(c) != 'Line':
                geo['meta']['skipped'].append('curved wall %s' % wid)
                continue
            a, b = sg_mm(c.GetEndPoint(0)), sg_mm(c.GetEndPoint(1))
            t = w.Width / SG_MMF
            geo['walls'].append({'id': wid, 'a': a, 'b': b, 't': t, 'h': sg_wall_height(w, lvl, lvls), 'ext': sg_is_exterior(w),
                                 'openings': sg_wall_openings(doc, w, a, b)})
        except Exception as ex:
            sg_log('wall: ' + str(ex))
    # rooms
    try:
        opt = SpatialElementBoundaryOptions()
        for r in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Rooms).WhereElementIsNotElementType():
            try:
                rid = sg_idv(r.Id)
                if selmode and chosen['rooms'] and rid not in chosen['rooms']:
                    continue
                if r.Area <= 0 or not _sg_on_level(r, lvl):
                    continue
                loops = r.GetBoundarySegments(opt)
                if not loops:
                    continue
                best = None
                for lp in loops:
                    poly = _sg_loop_to_poly([s.GetCurve() for s in lp])
                    if len(poly) >= 3 and (best is None or len(poly) > len(best)):
                        best = poly
                if best:
                    nm = ''
                    try:
                        nm = r.get_Parameter(BuiltInParameter.ROOM_NAME).AsString() or ''
                    except Exception:
                        pass
                    geo['rooms'].append({'id': rid, 'name': nm, 'poly': best, 'area_m2': r.Area / (SG_MMF * SG_MMF) / 1e6})
            except Exception as ex:
                sg_log('room: ' + str(ex))
    except Exception as ex:
        sg_log('rooms: ' + str(ex))
    # floors
    for fl in FilteredElementCollector(doc).OfClass(Floor):
        try:
            fid = sg_idv(fl.Id)
            if selmode and chosen['floors'] and fid not in chosen['floors']:
                continue
            if not _sg_on_level(fl, lvl, (BuiltInParameter.LEVEL_PARAM,)):
                continue
            poly = _sg_floor_outline(doc, fl)
            if len(poly) >= 3:
                geo['floors'].append({'id': fid, 'poly': poly})
        except Exception as ex:
            sg_log('floor: ' + str(ex))
    # stairs (bounding box footprint: a rotated stair gets a larger box - noted)
    try:
        for st in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Stairs).WhereElementIsNotElementType():
            bips = [getattr(BuiltInParameter, n) for n in ('STAIRS_BASE_LEVEL_PARAM', 'STAIRS_BASELEVEL_PARAM') if hasattr(BuiltInParameter, n)]
            near = False
            try:
                bb0 = st.get_BoundingBox(None)
                near = abs(bb0.Min.Z - lvl.Elevation) <= 500.0 * SG_MMF
            except Exception:
                pass
            if _sg_on_level(st, lvl, bips) or near:
                poly = _sg_bbox_poly(st)
                if poly:
                    geo['stairs'].append({'id': sg_idv(st.Id), 'poly': poly, 'kind': 'stair'})
    except Exception as ex:
        sg_log('stairs: ' + str(ex))
    # shaft / lift openings
    try:
        for sh in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_ShaftOpening).WhereElementIsNotElementType():
            try:
                bb = sh.get_BoundingBox(None)
                if bb is None or not (bb.Min.Z - 1e-6 <= lvl.Elevation + 1e-6 and bb.Max.Z > lvl.Elevation):
                    continue
                geo['openings'].append({'id': sg_idv(sh.Id), 'poly': _sg_bbox_poly(sh), 'kind': 'shaft'})
            except Exception:
                pass
    except Exception as ex:
        sg_log('shafts: ' + str(ex))
    # grids (straight only)
    try:
        for g in FilteredElementCollector(doc).OfClass(Grid):
            c = g.Curve
            if sg_tname(c) == 'Line':
                geo['grids'].append({'name': g.Name, 'a': sg_mm(c.GetEndPoint(0)), 'b': sg_mm(c.GetEndPoint(1))})
    except Exception as ex:
        sg_log('grids: ' + str(ex))
    # existing structural columns (not ours)
    try:
        for e in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_StructuralColumns).WhereElementIsNotElementType():
            try:
                cm = e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).AsString() or ''
                if cm.startswith('B25 STRUCT'):
                    continue
                if _sg_on_level(e, lvl, (BuiltInParameter.FAMILY_BASE_LEVEL_PARAM,)):
                    geo['existing_columns'].append(sg_mm(e.Location.Point))
            except Exception:
                pass
    except Exception as ex:
        sg_log('columns: ' + str(ex))
    geo['meta']['counts'] = dict((k, len(geo[k])) for k in ('walls', 'rooms', 'floors', 'stairs', 'openings', 'grids', 'existing_columns'))
    return geo
