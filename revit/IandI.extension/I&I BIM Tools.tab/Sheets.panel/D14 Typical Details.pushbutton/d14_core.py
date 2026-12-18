# -*- coding: utf-8 -*-
# =====================================================================
#  D14 TYPICAL DETAILS   (Revit 2026)   v1
#  Typical details CUT FROM THE MODEL, annotated, on new TYPICAL DETAILS sheets:
#    TD01 WALL SECTION          outer wall through a window, footing / plinth to parapet  (1:20 .. 1:50 to fit)
#    TD02 WINDOW HEAD + SILL    callout on the wall section                                (1:10)
#    TD03 FLOOR BUILD-UP        callout at an upper floor slab on the wall section          (1:10)
#    TD04 ROOF + PARAPET        callout at the top of the wall section                      (1:10)
#    TD05 STAIRCASE SECTION     along the run of a stair                                    (1:25)
#    TD06 TOILET SECTION        through a TOILET / WC / BATH room                          (1:20)
#  Annotation: layer notes with leaders (wall / slab / roof build-up from the types), dimensions (wall thickness,
#  level to level, sill / head), stair data (risers, treads, waist), sunken slab depth, level heads (datums).
#  Run again = the SD-TD views are made again and the TYPICAL DETAILS sheets refilled.  One Ctrl+Z undoes a run.
#  pyRevit (IronPython 2.7) and Dynamo CPython3.
# =====================================================================
import os, re, math, datetime

import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *                           # noqa
clr.AddReference('System')
from System.Collections.Generic import List

D14_TITLE = 'D14 Typical Details'
D14_LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'D14_details_log.txt')
MMF = 1.0 / 304.8
PREFIX = 'SD-TD '
D14_DEFAULTS = {
    'wall': True, 'window': True, 'floor': True, 'roof': True, 'stair': True, 'toilet': True,
    'notes': True, 'dims': True,
    'sheet_prefix': 'TD-',            # sheet numbers TD-01, TD-02 ..
    'sheet_name': 'TYPICAL DETAILS',
    'toilet_words': 'TOILET, WC, W.C, BATH, LAVATORY, WASH',
}
SCALES = (10, 20, 25, 50, 100)


def log14(msg):
    try:
        d = os.path.dirname(D14_LOG)
        if not os.path.isdir(d):
            os.makedirs(d)
        with open(D14_LOG, 'a') as f:
            f.write(str(msg) + '\n')
    except Exception:
        pass


def idv(eid):
    try:
        return eid.Value
    except Exception:
        return eid.IntegerValue


def cat_val(bic):
    try:
        return int(bic)
    except Exception:
        return idv(ElementId(bic))


def tname(o):
    try:
        return o.GetType().Name
    except Exception:
        return type(o).__name__


def ename(e):
    for bip in (BuiltInParameter.ROOM_NAME, BuiltInParameter.SYMBOL_NAME_PARAM, BuiltInParameter.ALL_MODEL_TYPE_NAME):
        try:
            p = e.get_Parameter(bip)
            if p is not None and p.AsString():
                return p.AsString()
        except Exception:
            pass
    try:
        return Element.Name.GetValue(e)
    except Exception:
        try:
            return e.Name
        except Exception:
            return ''


def d14_settings(s):
    r = dict(D14_DEFAULTS)
    if s:
        r.update(s)
    return r


def mm(v):
    return int(round(v / MMF))


# ----------------------------------------------------------------- what to cut
def levels_of(doc):
    return sorted(FilteredElementCollector(doc).OfClass(Level).ToElements(), key=lambda l: l.Elevation)


def wall_func(w):
    try:
        return w.WallType.Function
    except Exception:
        return None


def is_exterior(w):
    try:
        return wall_func(w) == WallFunction.Exterior
    except Exception:
        return False


def straight_wall(w):
    try:
        return tname(w.Location.Curve) == 'Line'
    except Exception:
        return False


def pick_window(doc):
    """a window in a straight outer wall, lowest level first, most common type -> (window, wall) or (None, wall)."""
    wins = []
    for e in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Windows).WhereElementIsNotElementType():
        try:
            h = e.Host
            if h is not None and tname(h) == 'Wall' and straight_wall(h):
                wins.append(e)
        except Exception:
            continue
    if wins:
        count = {}
        for e in wins:
            count[idv(e.GetTypeId())] = count.get(idv(e.GetTypeId()), 0) + 1

        def key(e):
            lv = doc.GetElement(e.LevelId)
            return (0 if is_exterior(e.Host) else 1, lv.Elevation if lv else 0, -count[idv(e.GetTypeId())])
        wins.sort(key=key)
        return wins[0], wins[0].Host
    walls = [w for w in FilteredElementCollector(doc).OfClass(Wall) if straight_wall(w)]
    if not walls:
        return None, None
    walls.sort(key=lambda w: (0 if is_exterior(w) else 1, -w.Location.Curve.Length))
    return None, walls[0]


def wall_frame(w, at=None):
    """(point on the wall axis, along-wall unit dir d, normal n) - at = point to project on the axis."""
    c = w.Location.Curve
    a, b = c.GetEndPoint(0), c.GetEndPoint(1)
    d = XYZ(b.X - a.X, b.Y - a.Y, 0).Normalize()
    n = XYZ(-d.Y, d.X, 0)
    if at is None:
        p = a.Add(b).Multiply(0.5)
    else:
        t = XYZ(at.X - a.X, at.Y - a.Y, 0).DotProduct(d)
        p = XYZ(a.X + d.X * t, a.Y + d.Y * t, 0)
    return XYZ(p.X, p.Y, 0), d, n


def vft(doc, fam):
    for x in FilteredElementCollector(doc).OfClass(ViewFamilyType):
        try:
            if x.ViewFamily == fam:
                return x
        except Exception:
            continue
    return None


def fit_scale(height_ft, max_mm=480.0, low=20):
    for s in SCALES:
        if s >= low and height_ft / MMF / s <= max_mm:
            return s
    return 100


def make_section(doc, name, origin, xdir, x0, x1, z0, z1, depth, scale, out):
    """section view: horizontal axis xdir (through origin), up = Z, cut at origin, looking along xdir x Z."""
    t = Transform.Identity
    t.Origin = XYZ(origin.X, origin.Y, 0)
    t.BasisX = xdir
    t.BasisY = XYZ.BasisZ
    t.BasisZ = xdir.CrossProduct(XYZ.BasisZ)
    bb = BoundingBoxXYZ()
    bb.Transform = t
    bb.Min = XYZ(x0, z0, -0.05)
    bb.Max = XYZ(x1, z1, depth)
    v = ViewSection.CreateSection(doc, vft(doc, ViewFamily.Section).Id, bb)
    set_view(v, name, scale)
    try:
        doc.Regenerate()
        if v.RightDirection.DotProduct(xdir) < 0:      # u > 0 must be the view's right side
            xdir = xdir.Negate()
    except Exception:
        pass
    FRAMES[idv(v.Id)] = (XYZ(origin.X, origin.Y, 0), xdir)
    try:
        doc.Regenerate()
        cb = v.CropBox
        log14('{0}: asked z {1:.1f}..{2:.1f} ft, crop min ({3:.1f},{4:.1f}) max ({5:.1f},{6:.1f}), view dir {7}'.format(
            name, z0, z1, cb.Min.X, cb.Min.Y, cb.Max.X, cb.Max.Y, v.ViewDirection))
    except Exception:
        pass
    return v


def set_view(v, name, scale):
    try:
        v.Name = name
    except Exception:
        try:
            v.Name = name + ' ' + datetime.datetime.now().strftime('%H%M%S')
        except Exception:
            pass
    try:
        v.Scale = scale
    except Exception:
        pass
    try:
        v.DetailLevel = ViewDetailLevel.Fine
    except Exception:
        pass
    try:
        v.ViewTemplateId = ElementId.InvalidElementId
    except Exception:
        pass
    try:
        v.CropBoxActive = True
    except Exception:
        pass
    try:                                    # notes beside the detail must stay visible
        pa = v.get_Parameter(BuiltInParameter.VIEWER_ANNOTATION_CROP_ACTIVE)
        if pa is not None and not pa.IsReadOnly:
            pa.Set(0)
    except Exception:
        pass


FRAMES = {}     # view id -> (origin on the cut line at z = 0, horizontal direction of the section)


def view_pt(v, u, h):
    """model point on the view's cut plane: u along the section line from its origin, h = height (Z)."""
    o, x = FRAMES.get(idv(v.Id), (None, None))
    if o is None:
        o, x = v.Origin, v.RightDirection
    return XYZ(o.X + x.X * u, o.Y + x.Y * u, h)


def make_callout(doc, parent, name, u0, u1, h0, h1, scale):
    """callout on a section / plan: box in the parent's view coordinates (u along right, h = up / elevation)."""
    p1 = view_pt(parent, u0, h0)
    p2 = view_pt(parent, u1, h1)
    fam = ViewFamily.Detail
    t = vft(doc, fam)
    if t is None:
        t = vft(doc, ViewFamily.Section)
    v = ViewSection.CreateCallout(doc, parent.Id, t.Id, p1, p2)
    set_view(v, name, scale)
    FRAMES[idv(v.Id)] = FRAMES.get(idv(parent.Id), (parent.Origin, parent.RightDirection))
    return v


# ----------------------------------------------------------------- annotation helpers
def func_name(f):
    """layer role as a word (CPython hands .NET enums over as numbers)."""
    for nm in ('Structure', 'Substrate', 'Insulation', 'Finish1', 'Finish2', 'Membrane', 'StructuralDeck'):
        try:
            if f == getattr(MaterialFunctionAssignment, nm) or str(f) == nm:
                return {'Finish1': 'FINISH', 'Finish2': 'FINISH', 'StructuralDeck': 'STRUCTURAL DECK'}.get(nm, nm.upper())
        except Exception:
            pass
    return 'LAYER'


def layers_text(t, title):
    """'title' + one line per layer: '230  BRICK' from a compound wall / floor / roof type."""
    lines = [title]
    try:
        cs = t.GetCompoundStructure()
    except Exception:
        cs = None
    if cs is None:
        try:
            lines.append('{0} mm  {1}'.format(mm(t.Width), ename(t)))
        except Exception:
            lines.append(ename(t))
        return '\n'.join(lines)
    doc = t.Document
    for l in cs.GetLayers():
        m = doc.GetElement(l.MaterialId) if idv(l.MaterialId) > 0 else None
        nm = ename(m) if m is not None else func_name(l.Function)
        if l.Width > 1e-6:
            lines.append('{0} mm  {1}'.format(mm(l.Width), nm.upper()))
    try:
        lines.append('TOTAL {0} mm'.format(mm(cs.GetWidth())))
    except Exception:
        pass
    return '\n'.join(lines)


def note(doc, v, at, txt, leader_to=None, cnt=None):
    """text note at point 'at' (view plane) with an optional leader to 'leader_to'."""
    try:
        tt = doc.GetDefaultElementTypeId(ElementTypeGroup.TextNoteType)
        tn = TextNote.Create(doc, v.Id, at, txt, tt)
        if leader_to is not None:
            try:
                side = TextNoteLeaderTypes.TNLT_STRAIGHT_R if leader_to.Subtract(at).DotProduct(v.RightDirection) > 0 \
                    else TextNoteLeaderTypes.TNLT_STRAIGHT_L
                ld = tn.AddLeader(side)
                ld.End = leader_to
            except Exception as ex:
                log14('leader: {0}'.format(ex))
        if cnt is not None:
            cnt['notes'] = cnt.get('notes', 0) + 1
        return tn
    except Exception as ex:
        log14('note: {0}'.format(ex))
        return None


def dim(doc, v, refs, p0, p1, cnt=None):
    try:
        ra = ReferenceArray()
        for r in refs:
            ra.Append(r)
        d = doc.Create.NewDimension(v, Line.CreateBound(p0, p1), ra)
        if cnt is not None:
            cnt['dims'] = cnt.get('dims', 0) + 1
        return d
    except Exception as ex:
        log14('dim: {0}'.format(ex))
        return None


def side_face_refs(w):
    res = []
    for sh in (ShellLayerType.Exterior, ShellLayerType.Interior):
        try:
            r = list(HostObjectUtils.GetSideFaces(w, sh))
            if r:
                res.append(r[0])
        except Exception:
            pass
    return res


def floor_at(doc, p, z, tol=1.5):
    """the floor slab under point p whose top is near height z (within tol ft)."""
    best = None
    for f in FilteredElementCollector(doc).OfClass(Floor).WhereElementIsNotElementType():
        try:
            bb = f.get_BoundingBox(None)
            if not (bb.Min.X - 0.5 <= p.X <= bb.Max.X + 0.5 and bb.Min.Y - 0.5 <= p.Y <= bb.Max.Y + 0.5):
                continue
            if abs(bb.Max.Z - z) > tol:
                continue
            if best is None or abs(bb.Max.Z - z) < abs(best.get_BoundingBox(None).Max.Z - z):
                best = f
        except Exception:
            continue
    return best


def roof_over(doc, p):
    best = None
    for r in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Roofs).WhereElementIsNotElementType():
        try:
            bb = r.get_BoundingBox(None)
            if bb.Min.X - 1 <= p.X <= bb.Max.X + 1 and bb.Min.Y - 1 <= p.Y <= bb.Max.Y + 1:
                if best is None or bb.Max.Z > best.get_BoundingBox(None).Max.Z:
                    best = r
        except Exception:
            continue
    return best


# ----------------------------------------------------------------- the details
def detail_wall(doc, s, cnt, out, made):
    win, wall = pick_window(doc)
    if wall is None:
        out.append('  CHECK no straight wall in the model - no wall section / window / floor / roof details')
        return None
    lv = levels_of(doc)
    at = None
    if win is not None:
        try:
            at = win.Location.Point
        except Exception:
            at = None
    p, d, n = wall_frame(wall, at)
    th = wall.Width
    log14('levels: ' + ', '.join('{0} {1:.1f}'.format(l.Name, l.Elevation) for l in lv))
    bot = min(l.Elevation for l in lv) - 1200 * MMF
    tops = [l.Elevation for l in lv]
    try:
        tops.append(wall.get_BoundingBox(None).Max.Z)
    except Exception:
        pass
    rf = roof_over(doc, p)
    if rf is not None:
        tops.append(rf.get_BoundingBox(None).Max.Z)
    top = max(tops) + 900 * MMF
    sc = fit_scale(top - bot, 480.0, 20)
    half = th / 2.0 + 1500 * MMF
    v = make_section(doc, PREFIX + 'TD01 WALL SECTION', p, n, -half, half, bot, top, 2.0, sc, out)
    made.append(v)
    doc.Regenerate()
    info = {'view': v, 'wall': wall, 'win': win, 'p': p, 'n': n, 'th': th, 'levels': lv, 'bot': bot, 'top': top, 'roof': rf}
    # annotation
    if s['notes']:
        mid = (lv[0].Elevation + (lv[1].Elevation if len(lv) > 1 else lv[0].Elevation + 3.0)) / 2.0
        note(doc, v, view_pt(v, -half + 150 * MMF * sc / 20.0, mid + 600 * MMF), layers_text(wall.WallType, 'WALL - ' + ename(wall.WallType).upper()),
             view_pt(v, -th / 2.0, mid), cnt)
    if s['dims']:
        fr = side_face_refs(wall)
        if len(fr) == 2:
            h = lv[0].Elevation + 900 * MMF
            dim(doc, v, fr, view_pt(v, -half, h), view_pt(v, half, h), cnt)
        refs = []
        for l in lv:
            if bot < l.Elevation < top:
                try:
                    refs.append(l.GetPlaneReference())
                except Exception:
                    pass
        if len(refs) >= 2:
            u = half - 300 * MMF
            dim(doc, v, refs, view_pt(v, u, bot), view_pt(v, u, top), cnt)
        if win is not None:
            try:
                wl = doc.GetElement(win.LevelId)
                rb = list(win.GetReferences(FamilyInstanceReferenceType.Bottom))
                rt = list(win.GetReferences(FamilyInstanceReferenceType.Top))
                if wl is not None and rb and rt:
                    u = -half + 400 * MMF
                    dim(doc, v, [wl.GetPlaneReference(), rb[0], rt[0]], view_pt(v, u, bot), view_pt(v, u, top), cnt)
            except Exception as ex:
                log14('window dims: {0}'.format(ex))
    out.append('  TD01 WALL SECTION 1:{0} - wall "{1}" ({2} mm){3}'.format(
        sc, ename(wall.WallType), mm(th), ', through window "{0}"'.format(ename(doc.GetElement(win.GetTypeId()))) if win else
        ' (no window in the model - section at the middle of the longest outer wall)'))
    return info


def detail_window(doc, s, info, cnt, out, made):
    win = info['win']
    if win is None:
        out.append('  CHECK no window in a wall - TD02 WINDOW HEAD + SILL not made')
        return
    v0 = info['view']
    try:
        bb = win.get_BoundingBox(None)
        z0, z1 = bb.Min.Z - 400 * MMF, bb.Max.Z + 600 * MMF
    except Exception:
        out.append('  CHECK window has no size - TD02 not made')
        return
    w = info['th'] / 2.0 + 700 * MMF
    v = make_callout(doc, v0, PREFIX + 'TD02 WINDOW HEAD + SILL', -w, w, z0, z1, 10)
    made.append(v)
    doc.Regenerate()
    t = doc.GetElement(win.GetTypeId())
    if s['notes']:
        sill = head = None
        for bip, key in ((BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM, 'sill'), (BuiltInParameter.INSTANCE_HEAD_HEIGHT_PARAM, 'head')):
            try:
                val = win.get_Parameter(bip).AsDouble()
                if key == 'sill':
                    sill = val
                else:
                    head = val
            except Exception:
                pass
        txt = 'WINDOW - {0}'.format(ename(t).upper())
        if sill is not None:
            txt += '\nSILL AT {0} mm FROM FFL'.format(mm(sill))
        if head is not None:
            txt += '\nHEAD / LINTEL BOTTOM AT {0} mm FROM FFL'.format(mm(head))
        txt += '\nLINTEL + CHAJJA AS PER STRUCTURE'
        note(doc, v, view_pt(v, w - 50 * MMF, z1 - 100 * MMF), txt, view_pt(v, 0, (bb.Min.Z + bb.Max.Z) / 2.0), cnt)
    if s['dims']:
        try:
            rb = list(win.GetReferences(FamilyInstanceReferenceType.Bottom))
            rt = list(win.GetReferences(FamilyInstanceReferenceType.Top))
            if rb and rt:
                u = -w + 150 * MMF
                dim(doc, v, [rb[0], rt[0]], view_pt(v, u, z0), view_pt(v, u, z1), cnt)
        except Exception as ex:
            log14('TD02 dims: {0}'.format(ex))
    out.append('  TD02 WINDOW HEAD + SILL 1:10 - "{0}"'.format(ename(t)))


def detail_floor(doc, s, info, cnt, out, made):
    lv = info['levels']
    up = [l for l in lv if l.Elevation > lv[0].Elevation + 1.0 and l.Elevation < info['top'] - 1.0]
    l = up[0] if up else lv[0]
    f = floor_at(doc, info['p'], l.Elevation)
    if f is None:
        for l2 in lv:
            f = floor_at(doc, info['p'], l2.Elevation)
            if f is not None:
                l = l2
                break
    if f is None:
        out.append('  CHECK no floor slab at the wall section - TD03 FLOOR BUILD-UP not made')
        return
    w = info['th'] / 2.0 + 900 * MMF
    v = make_callout(doc, info['view'], PREFIX + 'TD03 FLOOR BUILD-UP', -w, w, l.Elevation - 700 * MMF, l.Elevation + 500 * MMF, 10)
    made.append(v)
    doc.Regenerate()
    t = doc.GetElement(f.GetTypeId())
    if s['notes']:
        note(doc, v, view_pt(v, w - 50 * MMF, l.Elevation + 450 * MMF), layers_text(t, 'FLOOR - ' + ename(t).upper()),
             view_pt(v, -w + 300 * MMF, l.Elevation - 50 * MMF), cnt)
    if s['dims']:
        try:
            top = list(HostObjectUtils.GetTopFaces(f))
            botf = list(HostObjectUtils.GetBottomFaces(f))
            if top and botf:
                u = -w + 200 * MMF
                dim(doc, v, [top[0], botf[0]], view_pt(v, u, l.Elevation - 600 * MMF), view_pt(v, u, l.Elevation + 400 * MMF), cnt)
        except Exception as ex:
            log14('TD03 dims: {0}'.format(ex))
    out.append('  TD03 FLOOR BUILD-UP 1:10 - "{0}" at {1}'.format(ename(t), l.Name))


def detail_roof(doc, s, info, cnt, out, made):
    lv = info['levels']
    host = info['roof']
    ztop = None
    if host is not None:
        ztop = host.get_BoundingBox(None).Max.Z
    else:
        for l in reversed(lv):
            if l.Elevation < lv[0].Elevation + 2000 * MMF:      # the ground slab is not a roof
                break
            f = floor_at(doc, info['p'], l.Elevation)
            if f is not None:
                host, ztop = f, f.get_BoundingBox(None).Max.Z
                break
    if host is None:
        out.append('  CHECK no roof / top slab at the wall section - TD04 ROOF + PARAPET not made')
        return
    w = info['th'] / 2.0 + 1000 * MMF
    v = make_callout(doc, info['view'], PREFIX + 'TD04 ROOF + PARAPET', -w, w, ztop - 900 * MMF, min(info['top'], ztop + 1500 * MMF), 10)
    made.append(v)
    doc.Regenerate()
    t = doc.GetElement(host.GetTypeId())
    if s['notes']:
        note(doc, v, view_pt(v, w - 50 * MMF, ztop + 1200 * MMF), layers_text(t, 'ROOF - ' + ename(t).upper()) +
             '\nWATERPROOFING + SLOPE TO RAIN WATER OUTLETS', view_pt(v, w - 400 * MMF, ztop - 50 * MMF), cnt)
    out.append('  TD04 ROOF + PARAPET 1:10 - "{0}"'.format(ename(t)))


def detail_stair(doc, s, cnt, out, made):
    st = None
    for e in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Stairs).WhereElementIsNotElementType():
        if tname(e) == 'Stairs':
            st = e
            break
    lv = levels_of(doc)
    if st is None:
        out.append('  CHECK no stair (Revit stair element) in the model - TD05 STAIRCASE not made')
        return
    bb = st.get_BoundingBox(None)
    d = None
    try:
        runs = [st.Document.GetElement(i) for i in st.GetStairsRuns()]
        path = list(runs[0].GetStairsPath())
        a, b = path[0].GetEndPoint(0), path[-1].GetEndPoint(1)
        d = XYZ(b.X - a.X, b.Y - a.Y, 0).Normalize()
        p = a.Add(b).Multiply(0.5)
    except Exception:
        dx, dy = bb.Max.X - bb.Min.X, bb.Max.Y - bb.Min.Y
        d = XYZ.BasisX if dx >= dy else XYZ.BasisY
        p = bb.Min.Add(bb.Max).Multiply(0.5)
    ext = max(bb.Max.X - bb.Min.X, bb.Max.Y - bb.Min.Y) / 2.0 + 1000 * MMF
    z0, z1 = bb.Min.Z - 800 * MMF, bb.Max.Z + 1500 * MMF
    v = make_section(doc, PREFIX + 'TD05 STAIRCASE SECTION', p, d, -ext, ext, z0, z1, 3.0, fit_scale(z1 - z0, 480.0, 25), out)
    made.append(v)
    doc.Regenerate()
    if s['notes']:
        txt = 'STAIRCASE'
        for nm, getter in (('RISER', lambda: mm(st.ActualRiserHeight)), ('TREAD', lambda: mm(st.ActualTreadDepth)),
                           ('NO. OF RISERS', lambda: st.ActualRisersNumber)):
            try:
                txt += '\n{0} {1}{2}'.format(nm, getter(), ' mm' if nm != 'NO. OF RISERS' else '')
            except Exception:
                pass
        try:
            rt = doc.GetElement(runs[0].GetTypeId())
            txt += '\nWAIST SLAB {0} mm RCC'.format(mm(rt.StructuralDepth))
            txt += '\nRUN WIDTH {0} mm'.format(mm(runs[0].ActualRunWidth))
        except Exception:
            pass
        txt += '\nHANDRAIL 900 mm HIGH'
        note(doc, v, view_pt(v, -ext + 200 * MMF, z1 - 200 * MMF), txt, None, cnt)
    if s['dims']:
        refs = []
        for l in lv:
            if z0 < l.Elevation < z1:
                refs.append(l.GetPlaneReference())
        if len(refs) >= 2:
            dim(doc, v, refs, view_pt(v, ext - 300 * MMF, z0), view_pt(v, ext - 300 * MMF, z1), cnt)
    out.append('  TD05 STAIRCASE SECTION 1:{0} - "{1}"'.format(v.Scale, ename(doc.GetElement(st.GetTypeId()))))


def detail_toilet(doc, s, cnt, out, made):
    ws = [w.strip().upper() for w in s['toilet_words'].split(',') if w.strip()]
    room = None
    rooms = [r for r in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Rooms).WhereElementIsNotElementType()
             if r.Area > 0]
    rooms.sort(key=lambda r: doc.GetElement(r.LevelId).Elevation if doc.GetElement(r.LevelId) else 0)
    for r in rooms:
        n = ' ' + re.sub(r'[^A-Z0-9.]+', ' ', ename(r).upper()) + ' '
        if any(' ' + w + ' ' in n or n.strip().startswith(w) for w in ws):
            room = r
            break
    if room is None:
        out.append('  CHECK no room named TOILET / WC / BATH - TD06 TOILET SECTION not made')
        return
    bb = room.get_BoundingBox(None)
    lvl = doc.GetElement(room.LevelId)
    dx, dy = bb.Max.X - bb.Min.X, bb.Max.Y - bb.Min.Y
    d = XYZ.BasisX if dx >= dy else XYZ.BasisY            # cut along the longer side
    p = room.Location.Point
    ext = max(dx, dy) / 2.0 + 700 * MMF
    z0, z1 = lvl.Elevation - 900 * MMF, lvl.Elevation + 3200 * MMF
    v = make_section(doc, PREFIX + 'TD06 TOILET SECTION', p, d, -ext, ext, z0, z1, 0.5, 20, out)
    made.append(v)
    doc.Regenerate()
    f = floor_at(doc, p, lvl.Elevation, tol=2.0)
    if s['notes']:
        txt = 'TOILET - {0}'.format(ename(room).upper())
        if f is not None:
            txt += '\n' + layers_text(doc.GetElement(f.GetTypeId()), 'FLOOR BUILD-UP')
            sunk = lvl.Elevation - f.get_BoundingBox(None).Max.Z
            if sunk > 20 * MMF:
                txt += '\nSUNKEN SLAB {0} mm BELOW FFL, FILLED + WATERPROOFED'.format(mm(sunk))
            else:
                txt += '\nWATERPROOFING TURNED UP 300 mm ON WALLS'
        txt += '\nWALL TILES / DADO AS PER FINISH SCHEDULE'
        note(doc, v, view_pt(v, ext - 100 * MMF, z1 - 200 * MMF), txt, view_pt(v, 0, lvl.Elevation - 50 * MMF), cnt)
    if s['dims'] and f is not None:
        try:
            top = list(HostObjectUtils.GetTopFaces(f))
            if top:
                dim(doc, v, [lvl.GetPlaneReference(), top[0]], view_pt(v, -ext + 200 * MMF, z0), view_pt(v, -ext + 200 * MMF, z1), cnt)
        except Exception as ex:
            log14('TD06 dims: {0}'.format(ex))
    out.append('  TD06 TOILET SECTION 1:20 - room "{0}" ({1})'.format(ename(room), lvl.Name))


# ----------------------------------------------------------------- sheets
def clear_old(doc, out):
    ids = [v.Id for v in FilteredElementCollector(doc).OfClass(View) if not v.IsTemplate and v.Name.startswith(PREFIX)]
    if ids:
        doc.Delete(List[ElementId](ids))
    return len(ids)


def pick_titleblock(doc):
    """the title block used most on the project's sheets, else one with A1 / A0 in its name, else the first."""
    types = list(FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_TitleBlocks).WhereElementIsElementType())
    if not types:
        return None
    count = {}
    for tbi in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_TitleBlocks).WhereElementIsNotElementType():
        count[idv(tbi.GetTypeId())] = count.get(idv(tbi.GetTypeId()), 0) + 1
    if count:
        best = max(count.items(), key=lambda kv: kv[1])[0]
        for t in types:
            if idv(t.Id) == best:
                return t
    for word in ('A1', 'A0', 'A2'):
        for t in types:
            n = (ename(t) + ' ' + (t.FamilyName or '')).upper()
            if re.search(r'(^|[^A-Z0-9])' + word + r'($|[^A-Z0-9])', n):
                return t
    return types[0]


def place_views(doc, s, views, out):
    """shelf-pack the detail views on TYPICAL DETAILS sheets; new sheet when one is full."""
    sheets = sorted([sh for sh in FilteredElementCollector(doc).OfClass(ViewSheet) if sh.SheetNumber.startswith(s['sheet_prefix'])],
                    key=lambda x: x.SheetNumber)
    tb = pick_titleblock(doc)

    def new_sheet(i):
        sh = ViewSheet.Create(doc, tb.Id if tb is not None else ElementId.InvalidElementId)
        sh.SheetNumber = '{0}{1:02d}'.format(s['sheet_prefix'], i)
        sh.Name = '{0} {1}'.format(s['sheet_name'], i)
        doc.Regenerate()
        return sh
    used = 0
    si = 0
    sheet = None
    x = y = rowh = 0.0
    box = None
    for v in views:
        placed = False
        for attempt in range(2):
            if sheet is None:
                si += 1
                sheet = sheets[si - 1] if si <= len(sheets) else new_sheet(si)
                ol = sheet.Outline
                W, H = ol.Max.U - ol.Min.U, ol.Max.V - ol.Min.V
                box = (ol.Min.U + 0.04 * W, ol.Min.V + 0.06 * H, ol.Max.U - 0.20 * W, ol.Max.V - 0.04 * H)   # keep the title strip free
                x, y, rowh = box[0], box[3], 0.0
            try:
                vp = Viewport.Create(doc, sheet.Id, v.Id, XYZ((box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0, 0))
            except Exception as ex:
                log14('viewport {0}: {1}'.format(v.Name, ex))
                break
            doc.Regenerate()
            ob = vp.GetBoxOutline()
            w, h = ob.MaximumPoint.X - ob.MinimumPoint.X, ob.MaximumPoint.Y - ob.MinimumPoint.Y
            bw, bh = box[2] - box[0], box[3] - box[1]
            while (w > bw or h > bh) and v.Scale < SCALES[-1]:        # too big for the sheet: next smaller scale
                bigger = [x for x in SCALES if x > v.Scale]
                try:
                    v.Scale = bigger[0]
                except Exception:
                    break
                doc.Regenerate()
                ob = vp.GetBoxOutline()
                w, h = ob.MaximumPoint.X - ob.MinimumPoint.X, ob.MaximumPoint.Y - ob.MinimumPoint.Y
            log14('place {0}: viewport {1:.0f} x {2:.0f} mm, sheet box {3:.0f} x {4:.0f} mm, at x {5:.0f} y {6:.0f}'.format(
                v.Name, w / MMF, h / MMF, (box[2] - box[0]) / MMF, (box[3] - box[1]) / MMF, (x - box[0]) / MMF, (box[3] - y) / MMF))
            if x + w > box[2] and x > box[0] + 1e-6:          # next row
                x, y, rowh = box[0], y - rowh - 0.03, 0.0
            if y - h < box[1] and (x > box[0] + 1e-6 or y < box[3] - 1e-6):   # sheet full -> next sheet
                doc.Delete(vp.Id)
                sheet = None
                continue
            c = vp.GetBoxCenter()
            vp.SetBoxCenter(XYZ(x + w / 2.0, y - h / 2.0, c.Z))
            x += w + 0.03
            rowh = max(rowh, h)
            used = max(used, si)
            placed = True
            break
        if not placed:
            out.append('  CHECK could not place {0} on a sheet'.format(v.Name))
    out.append('Sheets: {0} TYPICAL DETAILS sheet(s) ({1}01 ..)'.format(used, s['sheet_prefix']))


# ----------------------------------------------------------------- main
def d14_run(doc, uidoc=None, settings=None, preview=False):
    s = d14_settings(settings)
    head = ['{0}  -  {1}  -  {2}'.format(D14_TITLE, doc.Title, datetime.datetime.now().strftime('%Y-%m-%d %H:%M'))]
    out, made, cnt = [], [], {}
    tg = TransactionGroup(doc, D14_TITLE)
    tg.Start()
    try:
        t = Transaction(doc, 'D14 typical details')
        t.Start()
        try:
            n = clear_old(doc, out)
            if n:
                out.append('Old SD-TD views replaced: {0}'.format(n))
            info = None
            if s['wall'] or s['window'] or s['floor'] or s['roof']:
                info = detail_wall(doc, s, cnt, out, made)
            if info is not None:
                for key, fn in (('window', detail_window), ('floor', detail_floor), ('roof', detail_roof)):
                    if s[key]:
                        try:
                            fn(doc, s, info, cnt, out, made)
                        except Exception as ex:
                            out.append('  FAILED {0}: {1}'.format(key, ex))
                            log14('{0}: {1}'.format(key, ex))
            for key, fn in (('stair', detail_stair), ('toilet', detail_toilet)):
                if s[key]:
                    try:
                        fn(doc, s, cnt, out, made)
                    except Exception as ex:
                        out.append('  FAILED {0}: {1}'.format(key, ex))
                        log14('{0}: {1}'.format(key, ex))
            if made:
                place_views(doc, s, made, out)
            st = t.Commit()
            if st != TransactionStatus.Committed:
                out.append('FAILED: Revit rolled the run back (a warning was cancelled)')
        except Exception:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
            raise
        head.append('{0} detail views, {1} notes, {2} dimensions'.format(len(made), cnt.get('notes', 0), cnt.get('dims', 0)))
        if preview:
            tg.RollBack()
            head.append('PREVIEW ONLY - nothing kept (RUN = True to make it)')
        else:
            tg.Assimilate()
    except Exception:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        raise
    lines = head + [''] + out
    log14('\n=== ' + datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S') + '\n' + '\n'.join(lines))
    return lines
