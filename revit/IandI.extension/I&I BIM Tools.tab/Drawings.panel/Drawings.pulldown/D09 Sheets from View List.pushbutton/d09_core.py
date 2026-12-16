# CAD2BIM - D09 SHEETS FROM A VIEW LIST  (names, numbers, scales, several views, legends + schedules)  v2
#  STEP 1  run with "Create" = False  ->  the result lists every view that is NOT on a sheet yet (per type),
#          and a ready SHEET LIST, one line per sheet.  Copy it into input 1, edit names / numbers / scales.
#  STEP 2  "Create" = True  ->  sheets are made / updated and the views placed, legends + schedules beside them.
#
#  SHEET LIST line:   NUMBER ; SHEET NAME ; VIEW + VIEW ; SCALE ; LEGEND / SCHEDULE + ...
#     A-101 ; GROUND FLOOR PLAN ; A-00 GA PLAN - GROUND FLOOR ; 100 ; DOOR LEGEND + Door Schedule
#     A-201 ; SECTIONS ; A-ZZ SECTION A-A + A-ZZ SECTION B-B ; 100
#     A-101>A-111 ; ... renumbers sheet A-101 to A-111     # at the start = comment line
#     a view name can carry its type when two views share a name:  CeilingPlan: Level 1
#     SCALE blank = keep the view scale (or the largest scale that fits when Auto scale is on)
#  blank SHEET LIST = AUTO: every view not on a sheet (view types + name filter) gets a sheet,
#     "Views per sheet" of them on each, numbered from "First sheet number".
#  Legends and schedules may sit on many sheets; plans, sections, elevations ... only on one.
#  Existing sheet numbers are reused (name updated when "Update existing" = True), never duplicated.
#  works in Dynamo CPython3 and IronPython 2.7
import os
import re
import math
import traceback

LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'CAD2BIM_dynamo_log.txt')


def log(msg):
    try:
        with open(LOG, 'a') as fh:
            fh.write(str(msg) + '\n')
    except Exception:
        pass


log('--- D09 sheets from view list v2')
import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *

try:
    IN                                                    # noqa - Dynamo
    DYNAMO = True
except NameError:
    DYNAMO = False
if DYNAMO:
    clr.AddReference('RevitServices')
    from RevitServices.Persistence import DocumentManager
    from RevitServices.Transactions import TransactionManager
    doc = DocumentManager.Instance.CurrentDBDocument
    RAW = list(IN)
else:
    RAW = list(globals().get('D09_INPUTS', []))

MM = 1.0 / 304.8
STANDARD_SCALES = [1, 2, 5, 10, 20, 25, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500]
IMPERIAL_SCALES = [4, 8, 12, 16, 24, 32, 48, 64, 96, 128, 192, 384, 480, 600]   # 3"=1'-0" .. 1"=50'
IMPERIAL_SET = set(IMPERIAL_SCALES) - set(STANDARD_SCALES)
TYPE_ALIASES = {'plan': 'FloorPlan', 'plans': 'FloorPlan', 'floorplan': 'FloorPlan', 'floor': 'FloorPlan',
                'rcp': 'CeilingPlan', 'ceiling': 'CeilingPlan', 'ceilingplan': 'CeilingPlan',
                'structural': 'EngineeringPlan', 'structuralplan': 'EngineeringPlan', 'engineeringplan': 'EngineeringPlan',
                'area': 'AreaPlan', 'areaplan': 'AreaPlan', 'section': 'Section', 'sections': 'Section',
                'elevation': 'Elevation', 'elevations': 'Elevation', 'detail': 'Detail', 'details': 'Detail',
                '3d': 'ThreeD', 'threed': 'ThreeD', 'drafting': 'DraftingView', 'draftingview': 'DraftingView',
                'legend': 'Legend', 'legends': 'Legend', 'schedule': 'Schedule', 'schedules': 'Schedule'}
PLACEABLE = ['FloorPlan', 'CeilingPlan', 'EngineeringPlan', 'AreaPlan', 'Section', 'Elevation', 'Detail',
             'ThreeD', 'DraftingView', 'Legend', 'Schedule']
LABEL = {'FloorPlan': 'FLOOR PLANS', 'CeilingPlan': 'REFLECTED CEILING PLANS', 'EngineeringPlan': 'STRUCTURAL PLANS',
         'AreaPlan': 'AREA PLANS', 'Section': 'SECTIONS', 'Elevation': 'ELEVATIONS', 'Detail': 'DETAILS',
         'ThreeD': '3D VIEWS', 'DraftingView': 'DETAILS', 'Legend': 'LEGENDS', 'Schedule': 'SCHEDULES'}
MULTI = ('Legend', 'Schedule')
out = []


def say(s):
    out.append(s)


def inp(i, default):
    try:
        v = RAW[i]
    except Exception:
        return default
    return default if v is None else v


def txt(i, default):
    v = str(inp(i, default)).strip()
    return v if v else default


def flag(i, default):
    v = inp(i, default)
    if isinstance(v, str):
        return v.strip().upper() in ('TRUE', 'YES', '1', 'Y')
    return bool(v)


def idv(eid):
    try:
        return eid.Value
    except Exception:
        return eid.IntegerValue


def ename(e):
    for bip in (BuiltInParameter.SYMBOL_NAME_PARAM, BuiltInParameter.ALL_MODEL_TYPE_NAME, BuiltInParameter.VIEW_NAME):
        try:
            p = e.get_Parameter(bip)
            if p is not None and p.AsString():
                return p.AsString()
        except Exception:
            pass
    try:
        return e.Name
    except Exception:
        try:
            return Element.Name.__get__(e)
        except Exception:
            return ''


def fname(t):
    for bip in (BuiltInParameter.SYMBOL_FAMILY_NAME_PARAM, BuiltInParameter.ALL_MODEL_FAMILY_NAME):
        try:
            p = t.get_Parameter(bip)
            if p is not None and p.AsString():
                return p.AsString()
        except Exception:
            pass
    return ''


def natural(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', s or '')]


VT_NAMES = {}
for _n in ['FloorPlan', 'CeilingPlan', 'EngineeringPlan', 'AreaPlan', 'Section', 'Elevation', 'Detail',
           'ThreeD', 'DraftingView', 'Legend', 'Schedule', 'DrawingSheet']:
    try:
        _e = getattr(ViewType, _n)
        VT_NAMES[str(_e)] = _n                            # IronPython: 'FloorPlan'   Dynamo CPython3: '1'
        try:
            VT_NAMES[str(int(_e))] = _n
        except Exception:
            pass
    except Exception:
        pass


def vtype(v):
    """view type name - works when Dynamo CPython3 hands enums over as numbers"""
    t = v.ViewType
    k = str(t)
    if k in VT_NAMES:
        return VT_NAMES[k]
    try:
        return VT_NAMES.get(str(int(t)), k)
    except Exception:
        return k


# ======================================================================== inputs
CREATE = flag(0, False)
SHEET_LIST = str(inp(1, '') or '')
TYPES = txt(2, 'FloorPlan, CeilingPlan, EngineeringPlan, Section, Elevation, DraftingView')
CONTAINS = txt(3, '')
FIRST = txt(4, 'A-101')
PER_SHEET = max(1, int(float(txt(5, '1'))))
ADD_LEGENDS = txt(6, '')
ADD_SCHEDULES = txt(7, '')
TB_TEXT = txt(8, '')
VP_TYPE = txt(9, 'Title w Line')
MARGIN_TXT = txt(10, 'auto')
try:
    MARGINS = None if MARGIN_TXT.lower().startswith('auto') else [float(x) for x in MARGIN_TXT.replace(';', ',').split(',')][:4]
    while MARGINS is not None and len(MARGINS) < 4:
        MARGINS.append(20.0)
except Exception:
    MARGINS = None
AUTOSCALE = flag(11, True)
UPDATE = flag(12, True)
UPPER = flag(13, True)
CROP = flag(14, True)                                     # views with Crop View off get a crop round the model
CROPPED = []
log('inputs create {0} list {1} lines types "{2}" contains "{3}" first {4} per {5} leg "{6}" sch "{7}" tb "{8}"'.format(
    CREATE, len([l for l in SHEET_LIST.splitlines() if l.strip()]), TYPES, CONTAINS, FIRST, PER_SHEET, ADD_LEGENDS, ADD_SCHEDULES, TB_TEXT))

# ======================================================================== the project
ALL_VIEWS = []
for v in FilteredElementCollector(doc).OfClass(View):
    try:
        if v.IsTemplate or vtype(v) not in PLACEABLE:
            continue
        if vtype(v) == 'Schedule' and (v.IsTitleblockRevisionSchedule or v.IsInternalKeynoteSchedule):
            continue
        if vtype(v) == 'Schedule' and v.Name.startswith('<'):
            continue
        ALL_VIEWS.append(v)
    except Exception:
        pass
SHEETS = dict((s.SheetNumber, s) for s in FilteredElementCollector(doc).OfClass(ViewSheet))
ON_SHEET = {}                                             # view id -> sheet number(s)
for vp in FilteredElementCollector(doc).OfClass(Viewport):
    sh = doc.GetElement(vp.SheetId)
    ON_SHEET.setdefault(idv(vp.ViewId), []).append(sh.SheetNumber if sh is not None else '?')
for si in FilteredElementCollector(doc).OfClass(ScheduleSheetInstance):
    try:
        if si.IsTitleblockRevisionSchedule:
            continue
    except Exception:
        pass
    sh = doc.GetElement(si.OwnerViewId)
    ON_SHEET.setdefault(idv(si.ScheduleId), []).append(sh.SheetNumber if sh is not None else '?')


def find_views(text, multi_only=False):
    """'Name' or 'Type: Name' -> (view, message)"""
    t = text.strip()
    want_type = None
    m = re.match(r'^([A-Za-z3]+)\s*:\s*(.+)$', t)
    if m and (m.group(1).lower() in TYPE_ALIASES or m.group(1) in PLACEABLE):
        want_type = TYPE_ALIASES.get(m.group(1).lower(), m.group(1))
        t = m.group(2).strip()
    hits = [v for v in ALL_VIEWS if v.Name.strip().lower() == t.lower()]
    if want_type:
        hits = [v for v in hits if vtype(v) == want_type]
    if multi_only:
        hits = [v for v in hits if vtype(v) in MULTI]
    if not hits:
        near = [v.Name for v in ALL_VIEWS if t.lower() in v.Name.lower()][:5]
        return None, 'view "{0}" not found{1}'.format(text.strip(), ('  (did you mean: ' + ', '.join(near) + ')') if near else '')
    if len(hits) > 1:
        hits.sort(key=lambda v: PLACEABLE.index(vtype(v)))
        return hits[0], 'view "{0}" exists as {1} - used the {2}; write "{2}: {0}" to choose'.format(
            t, ', '.join(vtype(v) for v in hits), vtype(hits[0]))
    return hits[0], None


def split_names(s):
    return [x.strip() for x in re.split(r'\s*\+\s*', s or '') if x.strip()]


# ======================================================================== the sheet plan
def number_gen(start, used):
    m = re.match(r'^(.*?)(\d+)([^\d]*)$', start)
    if m:
        state = {'p': m.group(1), 'n': int(m.group(2)), 'w': len(m.group(2)), 's': m.group(3)}
    else:
        state = {'p': start + '-', 'n': 1, 'w': 3, 's': ''}

    def take():
        while True:
            cand = '{0}{1}{2}'.format(state['p'], str(state['n']).zfill(state['w']), state['s'])
            state['n'] += 1
            if cand not in used:
                used.add(cand)
                return cand
    return take


def wanted_types():
    res = []
    for t in [x.strip() for x in re.split(r'[,;]', TYPES) if x.strip()]:
        k = t.lower().replace(' ', '')
        if k == 'all':
            return list(PLACEABLE)
        n = TYPE_ALIASES.get(k, t)
        if n in PLACEABLE and n not in res:
            res.append(n)
        elif n not in PLACEABLE:
            say('WARN   unknown view type "{0}" - use: {1}'.format(t, ', '.join(PLACEABLE)))
    return res


def view_title(v):
    p = v.get_Parameter(BuiltInParameter.VIEW_DESCRIPTION)
    if p is not None and p.AsString():
        return p.AsString()
    return v.Name


def auto_plan():
    types = wanted_types()
    words = [w.strip() for w in CONTAINS.split(';') if w.strip()]
    inc = [w.lower() for w in words if not w.startswith('!')]
    exc = [w[1:].lower() for w in words if w.startswith('!') and len(w) > 1]
    pool = []
    for v in ALL_VIEWS:
        t = vtype(v)
        if t not in types or (idv(v.Id) in ON_SHEET and t not in MULTI):
            continue
        if t in MULTI and idv(v.Id) in ON_SHEET:
            continue
        low = v.Name.lower()
        if inc and not any(w in low for w in inc):
            continue
        if any(w in low for w in exc):
            continue
        pool.append(v)

    def key(v):
        lvl = 0.0
        try:
            if v.GenLevel is not None:
                lvl = v.GenLevel.Elevation
        except Exception:
            pass
        return (types.index(vtype(v)), lvl, natural(v.Name))
    pool.sort(key=key)
    take = number_gen(FIRST, set(SHEETS.keys()))
    rows, group, count = [], [], {}
    for v in pool:
        if group and (len(group) >= PER_SHEET or vtype(group[0]) != vtype(v)):
            rows.append(group)
            group = []
        group.append(v)
    if group:
        rows.append(group)
    plan = []
    for g in rows:
        t = vtype(g[0])
        if len(g) == 1:
            name = view_title(g[0])
        else:
            count[t] = count.get(t, 0) + 1
            name = '{0} {1:02d}'.format(LABEL.get(t, t.upper()), count[t])
        plan.append({'number': take(), 'old': None, 'name': name, 'views': list(g), 'scale': None,
                     'extras': [], 'line': 0})
    return plan


def parse_list():
    plan, problems = [], []
    for i, raw in enumerate(SHEET_LIST.replace('\r', '').split('\n')):
        line = raw.strip()
        if not line or line.startswith('#') or line.upper().startswith('NUMBER'):
            continue
        parts = [p.strip() for p in re.split(r'\s*[;|\t]\s*', line)]
        while len(parts) < 5:
            parts.append('')
        num, name, vtxt, stxt, etxt = parts[:5]
        old = None
        if '>' in num:
            old, num = [x.strip() for x in num.split('>', 1)]
        if not num:
            problems.append('line {0}: no sheet number'.format(i + 1))
            continue
        views, extras = [], []
        for n in split_names(vtxt):
            v, msg = find_views(n)
            if msg:
                problems.append('line {0}: {1}'.format(i + 1, msg))
            if v is not None:
                (extras if vtype(v) in MULTI else views).append(v)
        for n in split_names(etxt):
            v, msg = find_views(n, multi_only=True)
            if msg:
                problems.append('line {0}: {1}'.format(i + 1, msg.replace('view "', 'legend / schedule "')))
            if v is not None:
                extras.append(v)
        if (vtxt or etxt) and not views and not extras:
            problems.append('line {0}: no view found - sheet {1} skipped'.format(i + 1, num))
            continue
        scale = None
        if stxt:
            try:
                scale = int(float(stxt.replace('1:', '')))
            except Exception:
                problems.append('line {0}: scale "{1}" is not a number (100 = 1:100)'.format(i + 1, stxt))
        plan.append({'number': num, 'old': old, 'name': name, 'views': views, 'scale': scale,
                     'extras': extras, 'line': i + 1})
    return plan, problems


def every_sheet_extras():
    ex, problems = [], []
    for n in split_names(ADD_LEGENDS) + split_names(ADD_SCHEDULES):
        v, msg = find_views(n, multi_only=True)
        if msg:
            problems.append('every sheet: ' + msg.replace('view "', 'legend / schedule "'))
        if v is not None:
            ex.append(v)
    return ex, problems


# ======================================================================== placing
def title_block():
    tbs = list(FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_TitleBlocks).WhereElementIsElementType())
    if not tbs:
        return None
    if TB_TEXT:
        for t in tbs:
            if TB_TEXT.lower() in (fname(t) + ' : ' + ename(t)).lower():
                return t
        say('WARN   no title block matches "{0}" - loaded: {1}'.format(TB_TEXT, ', '.join(fname(t) + ' : ' + ename(t) for t in tbs)))
    # the one used most on existing sheets, else the first
    use = {}
    for inst in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_TitleBlocks).WhereElementIsNotElementType():
        use[idv(inst.GetTypeId())] = use.get(idv(inst.GetTypeId()), 0) + 1
    if use:
        best = max(use, key=lambda k: use[k])
        for t in tbs:
            if idv(t.Id) == best:
                return t
    return tbs[0]


def vp_type_id():
    for t in FilteredElementCollector(doc).OfClass(ElementType):
        try:
            if fname(t) == 'Viewport' and ename(t).lower() == VP_TYPE.lower():
                return t.Id
        except Exception:
            pass
    return None


def draw_area(sheet):
    tbs = list(FilteredElementCollector(doc, sheet.Id).OfCategory(BuiltInCategory.OST_TitleBlocks).WhereElementIsNotElementType())
    bb = tbs[0].get_BoundingBox(sheet) if tbs else None
    if bb is None:
        x0, y0, x1, y1 = 0, 0, 841 * MM, 594 * MM
    else:
        x0, y0, x1, y1 = bb.Min.X, bb.Min.Y, bb.Max.X, bb.Max.Y
    if MARGINS is None:                                   # auto: 20 / 130 / 20 / 20 mm on an A1, scaled to this sheet
        f = (x1 - x0) / (841 * MM)
        l, r, t, b = [m * MM * f for m in (20.0, 130.0, 20.0, 20.0)]
    else:
        l, r, t, b = [m * MM for m in MARGINS]
    return x0 + l, y0 + b, x1 - r, y1 - t


def scale_locked(v):
    try:
        if idv(v.ViewTemplateId) < 0:
            return False
        t = doc.GetElement(v.ViewTemplateId)
        ctrl = set(idv(x) for x in t.GetTemplateParameterIds())
        nonc = set(idv(x) for x in t.GetNonControlledTemplateParameterIds())
        for bip in (BuiltInParameter.VIEW_SCALE_PULLDOWN_METRIC, BuiltInParameter.VIEW_SCALE_PULLDOWN_IMPERIAL, BuiltInParameter.VIEW_SCALE):
            i = idv(ElementId(bip))
            if i in ctrl and i not in nonc:
                return True
    except Exception:
        pass
    return False


_BOX = {}


def model_box():
    """(xmin, ymin, zmin, xmax, ymax, zmax) of the building, or None"""
    if 'b' in _BOX:
        return _BOX['b']
    xs, ys, zs = [], [], []
    for bic in (BuiltInCategory.OST_Walls, BuiltInCategory.OST_Floors, BuiltInCategory.OST_Roofs,
                BuiltInCategory.OST_StructuralColumns, BuiltInCategory.OST_Columns, BuiltInCategory.OST_StructuralFraming,
                BuiltInCategory.OST_StructuralFoundation, BuiltInCategory.OST_Doors, BuiltInCategory.OST_Windows,
                BuiltInCategory.OST_Stairs, BuiltInCategory.OST_Ceilings, BuiltInCategory.OST_GenericModel,
                BuiltInCategory.OST_Furniture, BuiltInCategory.OST_CurtainWallPanels):
        for e in FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType():
            bb = e.get_BoundingBox(None)
            if bb is not None:
                xs += [bb.Min.X, bb.Max.X]
                ys += [bb.Min.Y, bb.Max.Y]
                zs += [bb.Min.Z, bb.Max.Z]
    if not xs:
        for g in FilteredElementCollector(doc).OfClass(Grid):
            for q in (g.Curve.GetEndPoint(0), g.Curve.GetEndPoint(1)):
                xs.append(q.X)
                ys.append(q.Y)
    lv = [l.Elevation for l in FilteredElementCollector(doc).OfClass(Level)]
    zs += lv
    _BOX['b'] = (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)) if xs and zs else None
    return _BOX['b']


def crop_to_model(v):
    if not CROP or vtype(v) not in ('FloorPlan', 'CeilingPlan', 'EngineeringPlan', 'AreaPlan', 'Section', 'Elevation'):
        return
    try:
        if v.CropBoxActive:
            return
        b = model_box()
        if b is None:
            return
        pad = 3000 * MM
        cb = v.CropBox
        inv = cb.Transform.Inverse
        loc = [inv.OfPoint(XYZ(x, y, z)) for x in (b[0], b[3]) for y in (b[1], b[4]) for z in (b[2], b[5])]
        cb.Min = XYZ(min(q.X for q in loc) - pad, min(q.Y for q in loc) - pad, cb.Min.Z)
        cb.Max = XYZ(max(q.X for q in loc) + pad, max(q.Y for q in loc) + pad, cb.Max.Z)
        v.CropBox = cb
        v.CropBoxActive = True
        v.CropBoxVisible = False
        CROPPED.append(v.Name)
    except Exception as ex:
        log('crop {0}: {1}'.format(v.Name, ex))


def size(outline):
    return outline.MaximumPoint.X - outline.MinimumPoint.X, outline.MaximumPoint.Y - outline.MinimumPoint.Y


def place_view(sheet, v, cell, scale, vpt, notes):
    cx, cy, w, h = cell
    if not Viewport.CanAddViewToSheet(doc, sheet.Id, v.Id):
        where = ON_SHEET.get(idv(v.Id))
        notes.append('{0} not placed ({1})'.format(v.Name, 'already on sheet ' + ', '.join(where) if where else 'Revit refuses it - empty view?'))
        return False
    crop_to_model(v)
    vp = Viewport.Create(doc, sheet.Id, v.Id, XYZ(cx, cy, 0))
    if vpt is not None:
        try:
            vp.get_Parameter(BuiltInParameter.ELEM_TYPE_PARAM).Set(vpt)
        except Exception:
            pass
    perspective = False
    try:
        perspective = v.IsPerspective
    except Exception:
        pass
    can = not scale_locked(v) and not perspective
    if scale and can:
        try:
            v.Scale = scale
        except Exception:
            pass
    elif scale and not can:
        notes.append('{0}: scale kept at 1:{1} (its view template controls the scale)'.format(v.Name, v.Scale))
    doc.Regenerate()
    if not scale and AUTOSCALE and can and vtype(v) != 'Legend':
        orig = v.Scale
        fit = None
        for s in (IMPERIAL_SCALES if orig in IMPERIAL_SET else STANDARD_SCALES):
            try:
                v.Scale = s
            except Exception:
                continue
            doc.Regenerate()
            vw, vh = size(vp.GetBoxOutline())
            if vw <= w and vh <= h:
                fit = s
                break
        if fit is None:                                   # too big even at the coarsest scale: stay there (closest fit)
            notes.append('{0}: too big for its space even at 1:{1} - use fewer views per sheet, a bigger title block '
                         'or a tighter crop'.format(v.Name, v.Scale))
    doc.Regenerate()
    vp.SetBoxCenter(XYZ(cx, cy, 0))
    vw, vh = size(vp.GetBoxOutline())
    if (vw > w * 1.01 or vh > h * 1.01) and not any(n_.startswith(v.Name + ': too big') for n_ in notes):
        notes.append('{0} is bigger than its space at 1:{1}'.format(v.Name, v.Scale))
    ON_SHEET.setdefault(idv(v.Id), []).append(sheet.SheetNumber)
    return True


def place_extra(sheet, v, xr, ytop, vpt, notes, left=None):
    """legend / schedule with its top edge at ytop and its right edge at xr (or left edge at left);
    returns (width, height) - (0, 0) when it is already on this sheet"""
    if vtype(v) == 'Schedule':
        for si in FilteredElementCollector(doc, sheet.Id).OfClass(ScheduleSheetInstance):
            if idv(si.ScheduleId) == idv(v.Id):
                return None, 0.0, 0.0
        el = ScheduleSheetInstance.Create(doc, sheet.Id, v.Id, XYZ(xr, ytop, 0))
        doc.Regenerate()
        bb = el.get_BoundingBox(sheet)
        if bb is None:
            return None, 0.0, 0.0
        w, h = bb.Max.X - bb.Min.X, bb.Max.Y - bb.Min.Y
        tx = (left - bb.Min.X) if left is not None else (xr - bb.Max.X)
        ElementTransformUtils.MoveElement(doc, el.Id, XYZ(tx, ytop - bb.Max.Y, 0))
        return el, w, h
    if any(idv(i) == idv(v.Id) for i in sheet.GetAllPlacedViews()):
        return None, 0.0, 0.0
    if not Viewport.CanAddViewToSheet(doc, sheet.Id, v.Id):
        notes.append('{0} not placed (Revit refuses it - empty legend?)'.format(v.Name))
        return None, 0.0, 0.0
    vp = Viewport.Create(doc, sheet.Id, v.Id, XYZ(xr, ytop, 0))
    if vpt is not None:
        try:
            vp.get_Parameter(BuiltInParameter.ELEM_TYPE_PARAM).Set(vpt)
        except Exception:
            pass
    doc.Regenerate()
    w, h = size(vp.GetBoxOutline())
    cx = (left + w / 2.0) if left is not None else (xr - w / 2.0)
    vp.SetBoxCenter(XYZ(cx, ytop - h / 2.0, 0))
    return vp, w, h


def move_to(el, sheet, left, top):
    """move a viewport / schedule so its top-left corner is at (left, top)"""
    if el.GetType().Name == "Viewport":           # (isinstance is unreliable in Dynamo CPython3)
        o = el.GetBoxOutline()
        w, h = size(o)
        el.SetBoxCenter(XYZ(left + w / 2.0, top - h / 2.0, 0))
    else:
        bb = el.get_BoundingBox(sheet)
        ElementTransformUtils.MoveElement(doc, el.Id, XYZ(left - bb.Min.X, top - bb.Max.Y, 0))


def layout(sheet, item, extras, vpt):
    notes = []
    x0, y0, x1, y1 = draw_area(sheet)
    here = set(idv(i) for i in sheet.GetAllPlacedViews())
    main = [v for v in item['views'] if vtype(v) not in MULTI and idv(v.Id) not in here]
    extras = [v for v in item['views'] if vtype(v) in MULTI] + list(extras)
    strip, band = 0.0, 0.0
    if extras:
        # legends + schedules stacked in a column on the right edge (from the left edge when there is no other view)
        y, widest, placed = y1, 0.0, []
        for v in extras:
            el, w, h = place_extra(sheet, v, x1, y, vpt, notes, left=None if main else x0)
            if el is not None:
                placed.append((el, w, h))
                widest = max(widest, w)
                y -= h + 8 * MM
                if y < y0:
                    notes.append('{0} runs below the drawing area - split the schedule or use a bigger title block'.format(v.Name))
            if w > (x1 - x0):
                notes.append('{0} is {1:.0f} mm wide - wider than the drawing area ({2:.0f} mm)'.format(v.Name, w / MM, (x1 - x0) / MM))
        strip = widest + 10 * MM if main else 0.0
        if main and strip > (x1 - x0) * 0.6:
            # too wide for a side column: stack them along the bottom, views above
            strip = 0.0
            band = sum(h for _, _, h in placed) + 8 * MM * len(placed)
            top = y0 + band
            for el, w, h in placed:
                move_to(el, sheet, x0, top)
                top -= h + 8 * MM
            if band > (y1 - y0) * 0.7:
                notes.append('legends / schedules fill most of the sheet - put them on their own sheet')
                band = (y1 - y0) * 0.7
    n = len(main)
    if n:
        y0 = y0 + band
        ax1 = x1 - strip
        cols = int(math.ceil(math.sqrt(n))) if n > 2 else 1
        if n == 2 and (ax1 - x0) > (y1 - y0) * 1.6:
            cols = 2
        rows = int(math.ceil(float(n) / cols))
        cw, ch = (ax1 - x0) / cols, (y1 - y0) / rows
        for i, v in enumerate(main):
            r, c = divmod(i, cols)
            cell = (x0 + (c + 0.5) * cw, y1 - (r + 0.5) * ch, cw * 0.94, ch * 0.88)
            place_view(sheet, v, cell, item['scale'], vpt, notes)
    return notes


# ======================================================================== run
def summary():
    free, multi = {}, {}
    for v in ALL_VIEWS:
        t = vtype(v)
        if t in MULTI:
            multi[t] = multi.get(t, 0) + 1
        elif idv(v.Id) not in ON_SHEET:
            free[t] = free.get(t, 0) + 1
    say('Views NOT on a sheet yet: ' + (', '.join('{0} {1}'.format(k, free[k]) for k in PLACEABLE if k in free) or 'none'))
    say('Legends / schedules (can go on many sheets): ' + (', '.join('{0} {1}'.format(k, multi[k]) for k in MULTI if k in multi) or 'none'))
    say('Existing sheets: {0}'.format(len(SHEETS)))


def line_of(item):
    names = [('{0}: {1}'.format(vtype(v), v.Name) if sum(1 for x in ALL_VIEWS if x.Name == v.Name) > 1 else v.Name) for v in item['views']]
    return '{0} ; {1} ; {2} ; {3} ; {4}'.format(item['number'], item['name'].upper() if UPPER else item['name'],
                                               ' + '.join(names), item['scale'] or '',
                                               ' + '.join(v.Name for v in item['extras']))


tx = None
try:
    say('CAD2BIM D09 SHEETS FROM VIEW LIST  -  ' + doc.Title + ('   (CREATE)' if CREATE else '   (PREVIEW - nothing changed)'))
    summary()
    common, problems = every_sheet_extras()
    if SHEET_LIST.strip():
        plan, p2 = parse_list()
        problems += p2
        source = 'your SHEET LIST'
    else:
        plan = auto_plan()
        source = 'AUTO (views not on a sheet: {0}; {1} per sheet; from {2})'.format(TYPES, PER_SHEET, FIRST)
    for it in plan:
        for v in common:
            if all(idv(v.Id) != idv(x.Id) for x in it['extras']):
                it['extras'].append(v)
    seen = {}
    for it in plan:
        for v in it['views']:
            k = idv(v.Id)
            if k in seen and seen[k] != it['number']:
                problems.append('{0} is listed on {1} and {2} - a view fits on one sheet only'.format(v.Name, seen[k], it['number']))
            seen[k] = it['number']
            if k in ON_SHEET and it['number'] not in ON_SHEET[k] and not (it['old'] and it['old'] in ON_SHEET[k]):
                problems.append('{0} is already on sheet {1} - it stays there'.format(v.Name, ', '.join(ON_SHEET[k])))
    say('Sheets from {0}: {1}'.format(source, len(plan)))
    for p in problems:
        say('CHECK  ' + p)
    say('SHEET LIST (copy into input 1, edit, run again):')
    say('NUMBER ; SHEET NAME ; VIEWS (+) ; SCALE ; LEGENDS / SCHEDULES (+)')
    for it in plan:
        say(line_of(it))
    if CREATE and plan:
        if DYNAMO:
            TransactionManager.Instance.EnsureInTransaction(doc)
        else:
            tx = Transaction(doc, 'CAD2BIM D09 sheets')
            tx.Start()
        tb = title_block()
        vpt = vp_type_id()
        made, updated, failed = 0, 0, 0
        for it in plan:
            st = SubTransaction(doc)
            st.Start()
            try:
                sh = SHEETS.get(it['number'])
                state = 'updated'
                if sh is None and it['old'] and it['old'] in SHEETS:
                    sh = SHEETS.pop(it['old'])
                    sh.SheetNumber = it['number']
                    SHEETS[it['number']] = sh
                    state = 'renumbered {0} ->'.format(it['old'])
                if sh is None:
                    sh = ViewSheet.Create(doc, tb.Id if tb is not None else ElementId.InvalidElementId)
                    sh.SheetNumber = it['number']
                    SHEETS[it['number']] = sh
                    state = 'new'
                    made += 1
                elif not UPDATE and state == 'updated':
                    st.RollBack()
                    say('SKIP   {0} exists ("Update existing" = False)'.format(it['number']))
                    continue
                else:
                    updated += 1
                name = it['name'].upper() if UPPER else it['name']
                if name and sh.Name != name:
                    sh.Name = name
                doc.Regenerate()
                notes = layout(sh, it, it['extras'], vpt)
                st.Commit()
                say('OK     {0} {1}  {2}  ({3} view(s){4})'.format(state, it['number'], name, len(it['views']),
                                                                   ', {0} legend/schedule'.format(len(it['extras'])) if it['extras'] else ''))
                for n_ in notes:
                    say('         ' + n_)
            except Exception as ex:
                failed += 1
                try:
                    st.RollBack()
                except Exception:
                    pass
                say('FAILED {0} -> {1}'.format(it['number'], ex))
                log(traceback.format_exc())
        if DYNAMO:
            TransactionManager.Instance.TransactionTaskDone()
        else:
            tx.Commit()
        say('Done: {0} new, {1} updated, {2} failed.  Title block: {3}'.format(
            made, updated, failed, (fname(tb) + ' : ' + ename(tb)) if tb is not None else 'none'))
        if CROPPED:
            say('Crop View switched on round the model for {0} view(s) that had no crop: {1}'.format(
                len(CROPPED), ', '.join(CROPPED[:12]) + (' ...' if len(CROPPED) > 12 else '')))
    elif not CREATE:
        say('Preview only. Set "Create" = True and run again to make these sheets.')
except Exception as ex:
    try:
        if DYNAMO:
            TransactionManager.Instance.ForceCloseTransaction()
        elif tx is not None and tx.HasStarted():
            tx.RollBack()
    except Exception:
        pass
    out.insert(0, 'FAILED: ' + str(ex))
    log(traceback.format_exc())
log('\n'.join(out))

if DYNAMO:
    try:
        clr.AddReference('RevitAPIUI')
        from Autodesk.Revit.UI import TaskDialog
        td = TaskDialog('CAD2BIM - D09 Sheets from View List')
        td.MainInstruction = 'Sheets created / updated' if CREATE else 'Preview - nothing changed'
        body = '\n'.join(out[1:])
        td.MainContent = body if len(body) < 1900 else body[:1900] + '\n... (full list in the Watch node)'
        td.Show()
    except Exception:
        pass
OUT = out
