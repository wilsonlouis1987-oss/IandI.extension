# CAD2BIM - A00 NEW PROJECT START  (ISO 19650, all disciplines)  v3
#  run once on a new / blank project after the levels exist (A02).  Safe to run again: only missing items are made.
#  1 WORKSETS       Role-Zone-Content  A-ZZ-Walls External ... S-ZZ-Columns ... M/E/P ... Z-ZZ-Shared Levels and Grids
#  2 VIEW TEMPLATES per discipline and view kind (plan, RCP, section, elevation, 3D)  X-ZZ-VT-...
#  3 VIEWS          per building-storey level and discipline   A-00 GA PLAN - GROUND FLOOR, S-B1 FOUNDATION PLAN ...
#                   building sections A-A / B-B, N S E W elevations, 3D views, site plan, drawing register
#  4 SHEETS         Project-Originator-Volume-Level-Type-Role-Number   2524-SD-ZZ-00-DR-A-1001
#                   0001 cover  0002 register  0101 site  1001 GA  1101 RCP  1201 framing  1301 foundation
#                   1401 furniture  1501 floor finish  1601 HVAC  1701 lighting  1801 power  1901 plumbing  1951 fire
#                   2001 sections  3001-3002 elevations      one view per sheet, centred in the title block
#  works in Dynamo CPython3 and IronPython 2.7 (no f-strings, no nonlocal)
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


log('--- A00 new project start v3')
import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *
clr.AddReference('System')
from System.Collections.Generic import List

try:
    IN                                                    # noqa - defined by Dynamo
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
    RAW = list(globals().get('A00_INPUTS', []))           # test harness (pyRevit / connector) passes doc + A00_INPUTS

BIC = BuiltInCategory
MM = 1.0 / 304.8
out = []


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
    """name of an element / type that works in CPython3 too"""
    for bip in (BuiltInParameter.SYMBOL_NAME_PARAM, BuiltInParameter.ALL_MODEL_TYPE_NAME):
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
    try:
        return t.FamilyName
    except Exception:
        return ''


def setp(e, bip, val):
    try:
        p = e.get_Parameter(bip)
        if p is not None and not p.IsReadOnly:
            p.Set(val)
            return True
    except Exception:
        pass
    return False


def set_named(e, names, val):
    for n in names:
        p = e.LookupParameter(n)
        if p is not None and not p.IsReadOnly and p.StorageType == StorageType.String:
            p.Set(val)
            return True
    return False


# ======================================================================== inputs
pi = doc.ProjectInformation
PROJ = txt(0, (pi.Number or '').strip() if pi is not None else '')
if not PROJ or PROJ.upper() in ('PROJECT NUMBER', '0001'):
    PROJ = 'XXXX'
ORIG = txt(1, 'SD').upper()
VOL = txt(2, 'ZZ').upper()
DISC = [d.strip().upper() for d in txt(3, 'A,S,I,M,E,P').replace(';', ',').split(',') if d.strip()]
DO_WS = flag(4, True)
DO_TPL = flag(5, True)
DO_VIEWS = flag(6, True)
DO_SHEETS = flag(7, True)
TB_PATH = txt(8, '')
STATUS = txt(9, 'S0').upper()
REV = txt(10, 'P01').upper()
try:
    SCALE = int(float(txt(11, '100').replace('1:', '')))
except Exception:
    SCALE = 100
try:
    MARGINS = [float(x) for x in txt(12, '20, 130, 20, 20').replace(';', ',').split(',')][:4]
except Exception:                                         # 'auto' or a typo -> the A1 default
    MARGINS = [20.0, 130.0, 20.0, 20.0]
while len(MARGINS) < 4:
    MARGINS.append(20.0)
VP_TYPE = txt(13, 'Title w Line')
if 'A' not in DISC:
    DISC.insert(0, 'A')                                   # architecture is the base of the set
log('inputs {0} {1} {2} {3} ws {4} tpl {5} views {6} sheets {7} tb "{8}" {9} {10} 1:{11}'.format(
    PROJ, ORIG, VOL, DISC, DO_WS, DO_TPL, DO_VIEWS, DO_SHEETS, TB_PATH, STATUS, REV, SCALE))

# ======================================================================== 1  WORKSETS
WORKSETS = {
    'Z': ['Z-ZZ-Shared Levels and Grids', 'Z-ZZ-General', 'Z-ZZ-Links Revit', 'Z-ZZ-Links CAD',
          'Z-ZZ-Scope Boxes and Reference Planes'],
    'A': ['A-ZZ-Walls External', 'A-ZZ-Walls Internal', 'A-ZZ-Curtain Walls and Facade', 'A-ZZ-Doors', 'A-ZZ-Windows',
          'A-ZZ-Floor Finishes', 'A-ZZ-Roof Finishes', 'A-ZZ-Stairs and Railings', 'A-ZZ-Rooms', 'A-ZZ-Generic',
          'A-ZZ-Site'],
    'S': ['S-ZZ-Foundations', 'S-ZZ-Columns', 'S-ZZ-Beams Plinth', 'S-ZZ-Beams Floor', 'S-ZZ-Slabs', 'S-ZZ-Walls',
          'S-ZZ-Roof', 'S-ZZ-Stairs'],
    'I': ['I-ZZ-Ceilings', 'I-ZZ-Furniture', 'I-ZZ-Casework', 'I-ZZ-Equipment', 'I-ZZ-Wall Finishes'],
    'M': ['M-ZZ-Ducts', 'M-ZZ-Equipment', 'M-ZZ-Piping HVAC'],
    'E': ['E-ZZ-Containment', 'E-ZZ-Lighting', 'E-ZZ-Power', 'E-ZZ-ELV and Security', 'E-ZZ-Fire Alarm'],
    'P': ['P-ZZ-Pipes', 'P-ZZ-Sanitary', 'P-ZZ-Drainage', 'P-ZZ-Water Supply', 'P-ZZ-Fire'],
    'C': ['C-ZZ-External Works', 'C-ZZ-Roads and Drainage'],
    'L': ['L-ZZ-Landscape', 'L-ZZ-Hardscape'],
}


def enable_worksharing():
    """must run outside a transaction"""
    if doc.IsWorkshared:
        return 'already on'
    try:
        if DYNAMO:
            TransactionManager.Instance.ForceCloseTransaction()
        doc.EnableWorksharing('Z-ZZ-Shared Levels and Grids', 'Z-ZZ-General')
        return 'switched on'
    except Exception as ex:
        log('enable worksharing: ' + str(ex))
        return 'could not switch on (' + str(ex) + ') - Collaborate > Worksets, then run again'


def make_worksets():
    if not doc.IsWorkshared:
        return 0, []
    existing = dict((w.Name, w) for w in FilteredWorksetCollector(doc).OfKind(WorksetKind.UserWorkset))
    for old, new in (('Shared Levels and Grids', 'Z-ZZ-Shared Levels and Grids'), ('Workset1', 'Z-ZZ-General')):
        if old in existing and new not in existing:
            try:
                WorksetTable.RenameWorkset(doc, existing[old].Id, new)
            except Exception:
                pass
    existing = set(w.Name for w in FilteredWorksetCollector(doc).OfKind(WorksetKind.UserWorkset))
    made = []
    for role in ['Z'] + DISC:
        for name in WORKSETS.get(role, []):
            if name not in existing and WorksetTable.IsWorksetNameUnique(doc, name):
                Workset.Create(doc, name)
                existing.add(name)
                made.append(name)
    # levels + grids on the shared workset
    ws = [w for w in FilteredWorksetCollector(doc).OfKind(WorksetKind.UserWorkset) if w.Name == 'Z-ZZ-Shared Levels and Grids']
    if ws:
        wid = ws[0].Id.IntegerValue
        for cls in (Level, Grid, ReferencePlane):
            for e in FilteredElementCollector(doc).OfClass(cls):
                p = e.get_Parameter(BuiltInParameter.ELEM_PARTITION_PARAM)
                if p is not None and not p.IsReadOnly and p.AsInteger() != wid:
                    try:
                        p.Set(wid)
                    except Exception:
                        pass
    return len(existing), made


# ======================================================================== 2  VIEW TEMPLATES
def rgb(c):
    return Color(c[0], c[1], c[2])


_PAT = {}


def pattern(kind):
    if kind in _PAT:
        return _PAT[kind]
    fps = list(FilteredElementCollector(doc).OfClass(FillPatternElement))
    res = None
    if kind == 'solid':
        res = next((p for p in fps if p.GetFillPattern().IsSolidFill), None)
    else:
        keys = {'concrete': ('CONCRETE',), 'masonry': ('MASONRY', 'BRICK', 'BLOCK'), 'diagonal': ('DIAGONAL UP', 'DIAGONAL')}[kind]
        for k in keys:
            res = next((p for p in fps if k in p.Name.upper() and p.GetFillPattern().Target == FillPatternTarget.Drafting), None)
            if res is not None:
                break
        if res is None:
            name = {'concrete': 'CAD2BIM Concrete 45 1.5mm', 'masonry': 'CAD2BIM Masonry Cross 2mm',
                    'diagonal': 'CAD2BIM Diagonal 45 2mm'}[kind]
            res = next((p for p in fps if p.Name == name), None)
            if res is None:
                if kind == 'masonry':
                    fp = FillPattern(name, FillPatternTarget.Drafting, FillPatternHostOrientation.ToView,
                                     math.radians(45), 2.0 * MM, 2.0 * MM)
                else:
                    fp = FillPattern(name, FillPatternTarget.Drafting, FillPatternHostOrientation.ToView,
                                     math.radians(45), (1.5 if kind == 'concrete' else 2.0) * MM)
                res = FillPatternElement.Create(doc, fp)
    _PAT[kind] = res
    return res


def ogs(fill=None, hatch=None, hatch_col=(70, 70, 70), line=None, half=False, surface=None, transp=0):
    o = OverrideGraphicSettings()
    if fill is not None:
        o.SetCutBackgroundPatternId(pattern('solid').Id)
        o.SetCutBackgroundPatternColor(rgb(fill))
    if hatch is not None:
        o.SetCutForegroundPatternId(pattern(hatch).Id)
        o.SetCutForegroundPatternColor(rgb(hatch_col))
    if surface is not None:
        o.SetSurfaceBackgroundPatternId(pattern('solid').Id)
        o.SetSurfaceBackgroundPatternColor(rgb(surface))
    if line is not None:
        o.SetProjectionLineColor(rgb(line))
        o.SetCutLineColor(rgb(line))
    if half:
        o.SetHalftone(True)
    if transp:
        o.SetSurfaceTransparency(int(transp))
    return o


GREY = dict(line=(150, 150, 150), half=True)
LIGHT = dict(line=(185, 185, 185), half=True)
COL = dict(fill=(217, 83, 79), hatch='concrete')
BEAM = dict(fill=(66, 139, 202), hatch='concrete', surface=(205, 225, 245))
FTG = dict(fill=(240, 173, 78), hatch='concrete', surface=(250, 225, 185))
SLAB = dict(fill=(120, 170, 120), hatch='concrete', surface=(215, 235, 215), transp=40)
WALL_A = dict(fill=(245, 222, 179), hatch='masonry', hatch_col=(120, 100, 80))
ARCH_CATS = [BIC.OST_Walls, BIC.OST_Doors, BIC.OST_Windows, BIC.OST_Furniture, BIC.OST_Casework, BIC.OST_Stairs,
             BIC.OST_StairsRailing, BIC.OST_Ceilings, BIC.OST_PlumbingFixtures, BIC.OST_GenericModel, BIC.OST_Roofs]
STR_CATS = [BIC.OST_StructuralColumns, BIC.OST_StructuralFraming, BIC.OST_StructuralFoundation]
MEP = {'M': [(BIC.OST_DuctCurves, (52, 152, 219)), (BIC.OST_DuctFitting, (52, 152, 219)), (BIC.OST_FlexDuctCurves, (52, 152, 219)),
             (BIC.OST_DuctTerminal, (41, 128, 185)), (BIC.OST_MechanicalEquipment, (31, 97, 141))],
       'P': [(BIC.OST_PipeCurves, (39, 174, 96)), (BIC.OST_PipeFitting, (39, 174, 96)), (BIC.OST_FlexPipeCurves, (39, 174, 96)),
             (BIC.OST_PlumbingFixtures, (22, 160, 133)), (BIC.OST_Sprinklers, (192, 57, 43))],
       'E': [(BIC.OST_CableTray, (230, 126, 34)), (BIC.OST_CableTrayFitting, (230, 126, 34)), (BIC.OST_Conduit, (243, 156, 18)),
             (BIC.OST_LightingFixtures, (241, 196, 15)), (BIC.OST_ElectricalEquipment, (231, 76, 60)),
             (BIC.OST_ElectricalFixtures, (211, 84, 0))]}
HIDE = {'S': [BIC.OST_Furniture, BIC.OST_Casework, BIC.OST_PlumbingFixtures, BIC.OST_SpecialityEquipment, BIC.OST_Ceilings],
        'M': [BIC.OST_Furniture, BIC.OST_Casework], 'E': [BIC.OST_Furniture, BIC.OST_Casework],
        'P': [BIC.OST_Furniture, BIC.OST_Casework], 'SITE': [BIC.OST_Furniture, BIC.OST_Casework, BIC.OST_Ceilings],
        'A_RCP': [BIC.OST_Furniture, BIC.OST_Casework]}

# key: (template name, view kind, discipline 1 A / 2 S / 4 M / 8 E / 16 P / 4095 coordination, detail 1-3, style)
TEMPLATES = [
    ('A_PLAN', 'A-ZZ-VT-Architectural Plan', 'FloorPlan', 1, 2, 'A'),
    ('A_RCP', 'A-ZZ-VT-Architectural RCP', 'CeilingPlan', 1, 2, 'A_RCP'),
    ('A_SITE', 'A-ZZ-VT-Site Plan', 'FloorPlan', 1, 1, 'SITE'),
    ('A_SEC', 'A-ZZ-VT-Architectural Section', 'Section', 1, 2, 'A'),
    ('A_ELE', 'A-ZZ-VT-Architectural Elevation', 'Elevation', 1, 2, 'A_ELE'),
    ('A_3D', 'A-ZZ-VT-Architectural 3D', '3D', 1, 2, 'NONE'),
    ('Z_3D', 'Z-ZZ-VT-Coordination 3D', '3D', 4095, 2, 'Z3D'),
    ('S_PLAN', 'S-ZZ-VT-Structural Plan', 'StructuralPlan', 2, 2, 'S'),
    ('S_FDN', 'S-ZZ-VT-Foundation Plan', 'StructuralPlan', 2, 2, 'S'),
    ('S_SEC', 'S-ZZ-VT-Structural Section', 'Section', 2, 2, 'S'),
    ('I_PLAN', 'I-ZZ-VT-Interior Plan', 'FloorPlan', 1, 3, 'I'),
    ('I_FIN', 'I-ZZ-VT-Interior Finish Plan', 'FloorPlan', 1, 3, 'I_FIN'),
    ('M_PLAN', 'M-ZZ-VT-Mechanical Plan', 'FloorPlan', 4, 2, 'M'),
    ('E_LTG', 'E-ZZ-VT-Electrical Lighting Plan', 'CeilingPlan', 8, 2, 'E'),
    ('E_PLAN', 'E-ZZ-VT-Electrical Plan', 'FloorPlan', 8, 2, 'E'),
    ('P_PLAN', 'P-ZZ-VT-Plumbing Plan', 'FloorPlan', 16, 2, 'P'),
]
TPL_ROLE = {'A': 'A', 'Z': 'A', 'S': 'S', 'I': 'I', 'M': 'M', 'E': 'E', 'P': 'P'}


def set_cat(v, bic, o):
    try:
        v.SetCategoryOverrides(Category.GetCategory(doc, bic).Id, o)
    except Exception:
        pass


def hide_cat(v, bic):
    try:
        cid = Category.GetCategory(doc, bic).Id
        if v.CanCategoryBeHidden(cid):
            v.SetCategoryHidden(cid, True)
    except Exception:
        pass


def style(v, st):
    for b in (BIC.OST_Grids, BIC.OST_Levels):
        set_cat(v, b, ogs(**LIGHT))
    role = st.split('_')[0]
    if st in ('A', 'A_RCP', 'A_ELE', 'SITE'):
        if st != 'A_ELE':
            set_cat(v, BIC.OST_Walls, ogs(**WALL_A))
        set_cat(v, BIC.OST_StructuralColumns, ogs(**COL))
        set_cat(v, BIC.OST_StructuralFraming, ogs(**GREY))
        set_cat(v, BIC.OST_StructuralFoundation, ogs(**GREY))
        if st == 'A_RCP':
            set_cat(v, BIC.OST_Ceilings, ogs(line=(90, 90, 90), surface=(240, 240, 250)))
    elif role == 'S':
        for b in ARCH_CATS:
            set_cat(v, b, ogs(**GREY))
        set_cat(v, BIC.OST_StructuralColumns, ogs(**COL))
        set_cat(v, BIC.OST_StructuralFraming, ogs(**BEAM))
        set_cat(v, BIC.OST_StructuralFoundation, ogs(**FTG))
        set_cat(v, BIC.OST_Floors, ogs(**SLAB))
    elif role == 'I':
        set_cat(v, BIC.OST_Walls, ogs(fill=(225, 225, 225), line=(90, 90, 90)))
        for b in STR_CATS:
            set_cat(v, b, ogs(fill=(200, 200, 200), **GREY))
        if st == 'I_FIN':
            set_cat(v, BIC.OST_Furniture, ogs(**GREY))
            set_cat(v, BIC.OST_Casework, ogs(**GREY))
            set_cat(v, BIC.OST_Floors, ogs(surface=(245, 225, 190), line=(150, 120, 80)))
        else:
            set_cat(v, BIC.OST_Furniture, ogs(line=(0, 128, 128), surface=(210, 236, 236)))
            set_cat(v, BIC.OST_Casework, ogs(line=(142, 68, 173), surface=(232, 218, 239)))
            set_cat(v, BIC.OST_Floors, ogs(surface=(245, 240, 225), line=(150, 140, 120)))
    elif role in ('M', 'E', 'P'):
        for b in ARCH_CATS + STR_CATS + [BIC.OST_Floors]:
            if b == BIC.OST_PlumbingFixtures and role == 'P':
                continue
            set_cat(v, b, ogs(**GREY))
        for r_, items in MEP.items():
            for b, c in items:
                if r_ == role:
                    set_cat(v, b, ogs(line=c, surface=tuple(min(255, int(x * 0.35 + 255 * 0.65)) for x in c)))
                else:
                    set_cat(v, b, ogs(**GREY))
    elif st == 'Z3D':                                     # coordination: every discipline its own colour
        set_cat(v, BIC.OST_Walls, ogs(surface=(235, 220, 190)))
        set_cat(v, BIC.OST_StructuralColumns, ogs(surface=(217, 83, 79)))
        set_cat(v, BIC.OST_StructuralFraming, ogs(surface=(66, 139, 202)))
        set_cat(v, BIC.OST_StructuralFoundation, ogs(surface=(240, 173, 78)))
        set_cat(v, BIC.OST_Floors, ogs(surface=(180, 210, 180)))
        for r_, items in MEP.items():
            for b, c in items:
                set_cat(v, b, ogs(surface=c, line=c))
    for b in HIDE.get(st, HIDE.get(role, [])):
        hide_cat(v, b)


def vft_of(kind):
    fam = {'FloorPlan': ViewFamily.FloorPlan, 'CeilingPlan': ViewFamily.CeilingPlan,
           'StructuralPlan': ViewFamily.StructuralPlan, 'Section': ViewFamily.Section,
           'Elevation': ViewFamily.Elevation, '3D': ViewFamily.ThreeDimensional,
           'Sheet': ViewFamily.Sheet, 'Schedule': ViewFamily.Schedule}[kind]
    for t in FilteredElementCollector(doc).OfClass(ViewFamilyType):
        if t.ViewFamily == fam:
            return t
    if kind == 'StructuralPlan':
        return vft_of('FloorPlan')
    return None


def all_levels():
    return sorted(FilteredElementCollector(doc).OfClass(Level), key=lambda l: l.Elevation)


def tmp_section():
    t = Transform.Identity
    t.BasisX, t.BasisY, t.BasisZ = XYZ.BasisX, XYZ.BasisZ, XYZ.BasisY.Negate()
    bb = BoundingBoxXYZ()
    bb.Transform = t
    bb.Min, bb.Max = XYZ(-10, -10, -5), XYZ(10, 10, 0)
    return ViewSection.CreateSection(doc, vft_of('Section').Id, bb)


def tmp_view(kind):
    """(temporary view to make a template from, ids to delete afterwards)"""
    lvl = all_levels()[0]
    if kind in ('FloorPlan', 'CeilingPlan', 'StructuralPlan'):
        v = ViewPlan.Create(doc, vft_of(kind).Id, lvl.Id)
        return v, [v.Id]
    if kind == 'Section':
        v = tmp_section()
        return v, [v.Id]
    if kind == '3D':
        v = View3D.CreateIsometric(doc, vft_of('3D').Id)
        return v, [v.Id]
    if kind == 'Elevation':
        plan = ViewPlan.Create(doc, vft_of('FloorPlan').Id, lvl.Id)
        m = ElevationMarker.CreateElevationMarker(doc, vft_of('Elevation').Id, XYZ(0, 0, 0), 100)
        v = m.CreateElevation(doc, plan.Id, 0)
        return v, [v.Id, m.Id, plan.Id]
    return None, []


def free_scale(tpl):
    try:
        nc = List[ElementId]()
        for bip in ('VIEW_SCALE_PULLDOWN_METRIC', 'VIEW_SCALE_PULLDOWN_IMPERIAL', 'VIEW_SCALE'):
            if hasattr(BuiltInParameter, bip):
                nc.Add(ElementId(getattr(BuiltInParameter, bip)))
        tpl.SetNonControlledTemplateParameterIds(nc)
    except Exception as ex:
        log('scale not freed: ' + str(ex))


def make_templates():
    want = set(['A', 'Z'] + DISC)
    names = dict((v.Name, v) for v in FilteredElementCollector(doc).OfClass(View) if v.IsTemplate)
    res, made = {}, []
    trash = []
    for key, name, kind, disc, detail, st in TEMPLATES:
        if key.split('_')[0] not in want:
            continue
        tpl = names.get(name)
        if tpl is None:
            try:
                tmp, ids = tmp_view(kind)
                tpl = tmp.CreateViewTemplate()
                tpl.Name = name
                trash.extend(ids)
                made.append(name)
            except Exception as ex:
                log('template {0}: {1}'.format(name, ex))
                continue
        setp(tpl, BuiltInParameter.VIEW_DISCIPLINE, disc)
        setp(tpl, BuiltInParameter.VIEW_DETAIL_LEVEL, detail)
        if st != 'NONE':
            style(tpl, st)
        free_scale(tpl)
        res[key] = tpl
    for i in trash:
        try:
            if doc.GetElement(i) is not None:
                doc.Delete(i)
        except Exception:
            pass
    return res, made


# ======================================================================== 3  VIEWS
ORD = ['GROUND', 'FIRST', 'SECOND', 'THIRD', 'FOURTH', 'FIFTH', 'SIXTH', 'SEVENTH', 'EIGHTH', 'NINTH', 'TENTH']


def storey_levels():
    lv = []
    for l in all_levels():
        p = l.get_Parameter(BuiltInParameter.LEVEL_IS_BUILDING_STORY)
        if p is None or p.AsInteger() == 1:
            lv.append(l)
    return lv or all_levels()


def level_codes(levels):
    """ISO 19650 level field: B2 B1 00 01 02 .. RF  (from the names, else from the height order)"""
    up = [l.Name.upper() for l in levels]
    g = None
    for i, n in enumerate(up):
        if 'GROUND' in n or re.search(r'\bGF\b', n):
            g = i
            break
    if g is None:
        g = min(range(len(levels)), key=lambda i: abs(levels[i].Elevation))
    codes = []
    for i, n in enumerate(up):
        if i < g:
            codes.append('B{0}'.format(g - i))
        elif i == g:
            codes.append('00')
        else:
            codes.append('{0:02d}'.format(i - g))
    if levels and ('ROOF' in up[-1] or 'TERRACE' in up[-1]) and len(levels) - 1 > g:
        codes[-1] = 'RF'
    return codes


def level_title(l):
    n = re.sub(r'^\s*\d+\s*[-_ ]\s*', '', l.Name.strip()).upper()
    return n or l.Name.upper()


# (discipline, template key, view kind, view title, sheet title, number series, levels: all / lowest / notroof)
PLAN_SET = [
    ('A', 'A_PLAN', 'FloorPlan', 'GA PLAN', 'GENERAL ARRANGEMENT PLAN', 1001, 'all'),
    ('A', 'A_RCP', 'CeilingPlan', 'RCP', 'REFLECTED CEILING PLAN', 1101, 'notroof'),
    ('S', 'S_PLAN', 'StructuralPlan', 'FRAMING PLAN', 'STRUCTURAL FRAMING PLAN', 1201, 'all'),
    ('S', 'S_FDN', 'StructuralPlan', 'FOUNDATION PLAN', 'FOUNDATION LAYOUT PLAN', 1301, 'lowest'),
    ('I', 'I_PLAN', 'FloorPlan', 'FURNITURE LAYOUT PLAN', 'FURNITURE LAYOUT PLAN', 1401, 'notroof'),
    ('I', 'I_FIN', 'FloorPlan', 'FLOOR FINISH PLAN', 'FLOOR FINISH PLAN', 1501, 'notroof'),
    ('M', 'M_PLAN', 'FloorPlan', 'HVAC PLAN', 'HVAC LAYOUT PLAN', 1601, 'all'),
    ('E', 'E_LTG', 'CeilingPlan', 'LIGHTING PLAN', 'LIGHTING LAYOUT PLAN', 1701, 'notroof'),
    ('E', 'E_PLAN', 'FloorPlan', 'POWER PLAN', 'POWER LAYOUT PLAN', 1801, 'all'),
    ('P', 'P_PLAN', 'FloorPlan', 'PLUMBING PLAN', 'PLUMBING AND DRAINAGE PLAN', 1901, 'all'),
    ('P', 'P_PLAN', 'FloorPlan', 'FIRE FIGHTING PLAN', 'FIRE FIGHTING LAYOUT PLAN', 1951, 'all'),
]
KIND_VT = {'FloorPlan': ViewType.FloorPlan, 'CeilingPlan': ViewType.CeilingPlan, 'StructuralPlan': ViewType.EngineeringPlan,
           'Section': ViewType.Section, 'Elevation': ViewType.Elevation, '3D': ViewType.ThreeD}


def views_by_name():
    d = {}
    for v in FilteredElementCollector(doc).OfClass(View):
        if not v.IsTemplate:
            d[(str(v.ViewType), v.Name)] = v
    return d


def apply_tpl(v, tpls, key):
    t = tpls.get(key)
    if t is None:
        return
    try:
        v.ViewTemplateId = t.Id
    except Exception as ex:
        log('template {0} on {1}: {2}'.format(key, v.Name, ex))


def set_scale(v, s):
    try:
        v.Scale = int(s)
    except Exception:
        pass


def crop_plan(v, box, margin_mm):
    """fixed crop round the building: empty views keep their viewport and every plan sits in the same place"""
    if v.CropBoxActive:
        return                                           # already cropped (by you) - leave it
    try:
        cb = v.CropBox
        m = margin_mm * MM
        cb.Min = XYZ(box[0] - m, box[1] - m, cb.Min.Z)
        cb.Max = XYZ(box[2] + m, box[3] + m, cb.Max.Z)
        v.CropBox = cb
        v.CropBoxActive = True
        v.CropBoxVisible = False
    except Exception as ex:
        log('crop {0}: {1}'.format(v.Name, ex))


def model_box():
    """building extents (model, then grids, else a 40 x 25 m default)"""
    xs, ys = [], []
    for bic in (BIC.OST_Walls, BIC.OST_Floors, BIC.OST_StructuralColumns, BIC.OST_Columns, BIC.OST_Roofs,
                BIC.OST_StructuralFoundation):
        for e in FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType():
            bb = e.get_BoundingBox(None)
            if bb is not None:
                xs += [bb.Min.X, bb.Max.X]
                ys += [bb.Min.Y, bb.Max.Y]
    if not xs:
        for g in FilteredElementCollector(doc).OfClass(Grid):
            c = g.Curve
            for p in (c.GetEndPoint(0), c.GetEndPoint(1)):
                xs.append(p.X)
                ys.append(p.Y)
    if not xs:
        return -20000 * MM, -12500 * MM, 20000 * MM, 12500 * MM, False
    return min(xs), min(ys), max(xs), max(ys), True


def height_range():
    lv = all_levels()
    return lv[0].Elevation - 2000 * MM, lv[-1].Elevation + 4000 * MM


def make_section(name, along_x, tplkey, tpls, box):
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    z0, z1 = height_range()
    pad = 3000 * MM
    t = Transform.Identity
    t.Origin = XYZ(cx, cy, 0)
    # tested in Revit 2026: the section cuts at Min.Z and looks along +BasisZ
    if along_x:                                            # A-A: cut along X through the middle, looking north
        t.BasisX, t.BasisY, t.BasisZ = XYZ.BasisX.Negate(), XYZ.BasisZ, XYZ.BasisY
        half_w, depth = (x1 - x0) / 2.0 + pad, (y1 - y0) / 2.0 + pad
    else:                                                  # B-B: cut along Y through the middle, looking west
        t.BasisX, t.BasisY, t.BasisZ = XYZ.BasisY.Negate(), XYZ.BasisZ, XYZ.BasisX.Negate()
        half_w, depth = (y1 - y0) / 2.0 + pad, (x1 - x0) / 2.0 + pad
    bb = BoundingBoxXYZ()
    bb.Transform = t
    bb.Min = XYZ(-half_w, z0, 0)
    bb.Max = XYZ(half_w, z1, depth)
    v = ViewSection.CreateSection(doc, vft_of('Section').Id, bb)
    v.Name = name
    apply_tpl(v, tpls, tplkey)
    set_scale(v, SCALE)
    return v


CREATED_ELEV = []
DIRS = [('NORTH', XYZ(0, 1, 0)), ('SOUTH', XYZ(0, -1, 0)), ('EAST', XYZ(1, 0, 0)), ('WEST', XYZ(-1, 0, 0))]


def facing(v):
    d = v.ViewDirection
    for n, vec in DIRS:
        if d.DotProduct(vec) > 0.9:
            return n
    return None


def elevation_marker_view(n, p, plan):
    """new marker at p with one elevation looking towards the building from side n, or None"""
    m = ElevationMarker.CreateElevationMarker(doc, vft_of('Elevation').Id, p, SCALE)
    made_here = []
    try:
        slots = int(m.MaximumViewCount)
    except Exception:
        slots = 4
    for i in range(slots):
        try:
            if m.IsAvailableIndex(i):
                made_here.append(m.CreateElevation(doc, plan.Id, i))
        except Exception as ex:
            log('elevation slot {0}: {1}'.format(i, ex))
    keep = next((v for v in made_here if facing(v) == n), None)
    if keep is None and made_here:                        # single-view markers: turn the marker the right way
        keep = made_here[0]
        want = dict(DIRS)[n]
        d = keep.ViewDirection
        ang = math.atan2(d.X * want.Y - d.Y * want.X, d.X * want.X + d.Y * want.Y)
        try:
            ElementTransformUtils.RotateElement(doc, m.Id, Line.CreateBound(p, p + XYZ.BasisZ), ang)
            doc.Regenerate()
        except Exception as ex:
            log('rotate marker {0}: {1}'.format(n, ex))
        if facing(keep) != n:
            keep = None
    for v in made_here:                                   # delete the extra views (keep one so the marker stays)
        if keep is not None and idv(v.Id) == idv(keep.Id):
            continue
        if keep is None and idv(v.Id) == idv(made_here[-1].Id):
            continue
        try:
            doc.Delete(v.Id)
        except Exception:
            pass
    if keep is None:
        log('elevation {0}: the marker of this template cannot look {0}'.format(n))
        try:
            if doc.GetElement(m.Id) is not None:
                doc.Delete(m.Id)
        except Exception:
            pass
    return keep


def marker_view_ids(m):
    ids = []
    try:
        slots = int(m.MaximumViewCount)
    except Exception:
        slots = 4
    for i in range(slots):
        try:
            vid = m.GetViewId(i)
            if vid is not None and idv(vid) > 0:
                ids.append(idv(vid))
        except Exception:
            pass
    return ids


def marker_of(view):
    for m_ in FilteredElementCollector(doc).OfClass(ElevationMarker):
        if idv(view.Id) in marker_view_ids(m_):
            return m_
    return None


def drop_view(old):
    """delete an unplaced elevation and its marker when that is left empty"""
    mk = marker_of(old)
    doc.Delete(old.Id)
    if mk is not None and doc.GetElement(mk.Id) is not None and not marker_view_ids(mk):
        doc.Delete(mk.Id)


DEFAULT_ELEV = re.compile(r'^(NORTH|SOUTH|EAST|WEST)\s*\d*(\s*-\s*(ARCHITECTURAL|ARCH))?$')


def make_elevations(tpls, plan, box, have):
    """one marker per side, 8 m outside the building.  The template's own North / South / East / West
    (also "North - Architectural") are replaced when they are not on a sheet and the new one worked;
    otherwise they are kept with the ISO name"""
    res, notes = {}, []
    for n, _ in DIRS:
        v = have.get((str(ViewType.Elevation), 'A-ZZ ELEVATION - ' + n))
        if v is not None:
            res[n] = v
    placed = on_sheet_ids()
    defaults = {}
    for (vt, nm), v in list(have.items()):
        if vt == str(ViewType.Elevation) and DEFAULT_ELEV.match(nm.strip().upper()):
            f = facing(v)
            if f:
                defaults.setdefault(f, []).append(v)

    def rename(v, n):
        try:
            del have[(str(ViewType.Elevation), v.Name)]
        except Exception:
            pass
        v.Name = 'A-ZZ ELEVATION - ' + n
        res[n] = v

    for n, vs in defaults.items():                        # defaults already on a sheet: keep, ISO name only
        for v in vs:
            if n not in res and idv(v.Id) in placed:
                rename(v, n)
    x0, y0, x1, y1 = box
    cx, cy, off = (x0 + x1) / 2.0, (y0 + y1) / 2.0, 8000 * MM
    pos = {'NORTH': XYZ(cx, y1 + off, 0), 'SOUTH': XYZ(cx, y0 - off, 0), 'EAST': XYZ(x1 + off, cy, 0), 'WEST': XYZ(x0 - off, cy, 0)}
    for n, _ in DIRS:
        if n in res or plan is None:
            continue
        v = None
        try:
            v = elevation_marker_view(n, pos[n], plan)
        except Exception as ex:
            log('new elevation {0}: {1}'.format(n, ex))
        if v is not None:
            v.Name = 'A-ZZ ELEVATION - ' + n
            res[n] = v
            CREATED_ELEV.append(v.Name)
            for old in defaults.get(n, []):               # the template's own one is no longer needed
                if idv(old.Id) in placed:
                    continue
                try:
                    del have[(str(ViewType.Elevation), old.Name)]
                except Exception:
                    pass
                nm_old = old.Name
                try:
                    drop_view(old)
                    notes.append(nm_old)
                except Exception as ex:
                    log('replace default elevation {0}: {1}'.format(nm_old, ex))
        elif defaults.get(n):                             # new one failed: keep the template's own, ISO name
            rename(defaults[n][0], n)
    for n, vs in defaults.items():                        # re-run: ISO one exists, template's own unplaced twin goes
        for old in vs:
            try:
                if n in res and idv(old.Id) != idv(res[n].Id) and idv(old.Id) not in placed and doc.GetElement(old.Id) is not None:
                    nm_old = old.Name
                    drop_view(old)
                    notes.append(nm_old)
            except Exception as ex:
                log('replace default elevation: {0}'.format(ex))
    z0, z1 = height_range()
    corners = [XYZ(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    for n, v in res.items():
        apply_tpl(v, tpls, 'A_ELE')
        set_scale(v, SCALE)
        try:                                              # crop = building width + 5 m each side, full height
            cb = v.CropBox
            inv = cb.Transform.Inverse
            loc = [inv.OfPoint(c) for c in corners]
            mx = 5000 * MM
            behind = max(q.Z for q in loc)                # < 0: whole building is behind the elevation line
            if not v.CropBoxActive or ('A-ZZ ELEVATION - ' + n) in CREATED_ELEV:
                cb.Min = XYZ(min(q.X for q in loc) - mx, min(q.Y for q in loc), cb.Min.Z)
                cb.Max = XYZ(max(q.X for q in loc) + mx, max(q.Y for q in loc), cb.Max.Z)
                v.CropBox = cb
                v.CropBoxActive = True
                v.CropBoxVisible = False
            log('elevation {0}: building front face {1:.0f} mm {2} the elevation line'.format(
                n, abs(behind) / MM, 'behind' if behind < 0 else 'IN FRONT OF'))
        except Exception as ex:
            log('crop elevation {0}: {1}'.format(n, ex))
    if notes:
        log('default elevations replaced: ' + ', '.join(notes))
    return res


def make_views(tpls):
    have = views_by_name()
    levels = storey_levels()
    codes = level_codes(levels)
    x0, y0, x1, y1, real = model_box()
    box = (x0, y0, x1, y1)
    made, items = [], []                                  # items: (role, number, level code, sheet title, [views], scale)

    def get_view(kind, name, tplkey, level=None, reuse_names=()):
        v = have.get((str(KIND_VT[kind]), name))
        if v is None and level is not None:               # rename Revit's own "Level 1" plan instead of making a twin
            for rn in reuse_names:
                c = have.get((str(KIND_VT[kind]), rn))
                if c is not None and idv(c.ViewTemplateId) < 0 and idv(c.GenLevel.Id) == idv(level.Id):
                    try:
                        c.Name = name
                        v = c
                        del have[(str(KIND_VT[kind]), rn)]
                        made.append(name + '  (renamed from ' + rn + ')')
                    except Exception:
                        v = None
                    break
        if v is None:
            if kind == '3D':
                v = View3D.CreateIsometric(doc, vft_of('3D').Id)
            else:
                v = ViewPlan.Create(doc, vft_of(kind).Id, level.Id)
            v.Name = name
            made.append(name)
        have[(str(KIND_VT[kind]), name)] = v
        apply_tpl(v, tpls, tplkey)
        return v

    for role, key, kind, vt, st, series, which in PLAN_SET:
        if role not in DISC:
            continue
        for i, (l, code) in enumerate(zip(levels, codes)):
            if which == 'lowest' and i != 0:
                continue
            if which == 'notroof' and code == 'RF':
                continue
            title = level_title(l)
            vtitle = 'ROOF PLAN' if (code == 'RF' and key == 'A_PLAN') else vt
            stitle = 'ROOF PLAN' if (code == 'RF' and key == 'A_PLAN') else st
            name = '{0}-{1} {2} - {3}'.format(role, code, vtitle, title)
            v = get_view(kind, name, key, l, (l.Name,) if role == 'A' or (role == 'S' and key == 'S_PLAN') else ())
            set_scale(v, SCALE)
            crop_plan(v, box, 5000)
            items.append((role, series + i, code, '{0} - {1}'.format(stitle, title), [v], SCALE))

    ground = levels[codes.index('00')] if '00' in codes else levels[0]
    plan = have.get((str(ViewType.FloorPlan), 'A-00 GA PLAN - ' + level_title(ground)))
    site = get_view('FloorPlan', 'A-ZZ SITE PLAN', 'A_SITE', ground, ('Site', 'SITE', 'Site Plan'))
    set_scale(site, SCALE * 2)
    crop_plan(site, box, 20000)
    items.append(('A', 101, 'ZZ', 'SITE PLAN', [site], SCALE * 2))

    for role, key in (('A', 'A_SEC'), ('S', 'S_SEC')):
        if role not in DISC:
            continue
        secs = []
        for tag, along in (('A-A', True), ('B-B', False)):
            name = '{0}-ZZ SECTION {1}'.format(role, tag)
            v = have.get((str(ViewType.Section), name))
            if v is None:
                v = make_section(name, along, key, tpls, box)
                have[(str(ViewType.Section), name)] = v
                made.append(name)
            secs.append(v)
        items.append((role, 2001, 'ZZ', 'BUILDING SECTIONS A-A AND B-B' if role == 'A' else 'STRUCTURAL SECTIONS A-A AND B-B',
                      secs, SCALE))

    try:
        elev = make_elevations(tpls, plan or site, box, have)
    except Exception as ex:                               # never lose all the views because of the elevations
        log('elevations: ' + traceback.format_exc())
        elev = {}
        made.append('(elevations skipped: {0})'.format(ex))
    made.extend(CREATED_ELEV)
    if 'NORTH' in elev or 'SOUTH' in elev:
        items.append(('A', 3001, 'ZZ', 'NORTH AND SOUTH ELEVATIONS', [elev[k] for k in ('NORTH', 'SOUTH') if k in elev], SCALE))
    if 'EAST' in elev or 'WEST' in elev:
        items.append(('A', 3002, 'ZZ', 'EAST AND WEST ELEVATIONS', [elev[k] for k in ('EAST', 'WEST') if k in elev], SCALE))

    v3a = get_view('3D', 'A-ZZ 3D ARCHITECTURE', 'A_3D')
    get_view('3D', 'Z-ZZ 3D COORDINATION', 'Z_3D')
    items.insert(0, ('A', 1, 'ZZ', 'COVER SHEET', [v3a], 0))
    return made, items, codes, levels, real


# ======================================================================== 4  SHEETS
def title_block():
    tbs = list(FilteredElementCollector(doc).OfCategory(BIC.OST_TitleBlocks).WhereElementIsElementType())
    want = os.path.splitext(os.path.basename(TB_PATH))[0].upper() if TB_PATH else ''
    if want:
        hit = [t for t in tbs if want in fname(t).upper() or want in ename(t).upper()]
        if hit:
            return hit[0], 'in project'
        if os.path.isfile(TB_PATH):
            try:
                doc.LoadFamily(TB_PATH)
                tbs = list(FilteredElementCollector(doc).OfCategory(BIC.OST_TitleBlocks).WhereElementIsElementType())
                hit = [t for t in tbs if want in fname(t).upper() or want in ename(t).upper()]
                if hit:
                    return hit[0], 'loaded from ' + TB_PATH
            except Exception as ex:
                log('load title block: ' + str(ex))
    if tbs:
        return tbs[0], 'first loaded (not found: ' + TB_PATH + ')' if want else 'first loaded'
    return None, 'none loaded - sheets without title block'


def vp_type():
    for t in FilteredElementCollector(doc).OfClass(ElementType):
        try:
            if fname(t) == 'Viewport' and ename(t) == VP_TYPE:
                return t.Id
        except Exception:
            pass
    return None


def draw_area(sheet):
    tbs = list(FilteredElementCollector(doc, sheet.Id).OfCategory(BIC.OST_TitleBlocks).WhereElementIsNotElementType())
    if tbs:
        bb = tbs[0].get_BoundingBox(sheet)
        x0, y0, x1, y1 = bb.Min.X, bb.Min.Y, bb.Max.X, bb.Max.Y
    else:
        x0, y0, x1, y1 = 0, 0, 841 * MM, 594 * MM
    l, r, t, b = [m * MM for m in MARGINS]
    return x0 + l, y0 + b, x1 - r, y1 - t


def on_sheet_ids():
    s = set()
    for sh in FilteredElementCollector(doc).OfClass(ViewSheet):
        for vid in sh.GetAllPlacedViews():
            s.add(idv(vid))
    return s


def sheet_number(role, code, number):
    return '-'.join([PROJ, ORIG, VOL, code, 'DR', role, '{0:04d}'.format(number)]).upper()


def make_sheets(items):
    tb, tbinfo = title_block()
    tbid = tb.Id if tb is not None else ElementId.InvalidElementId
    if tb is not None and not tb.IsActive:
        tb.Activate()
    vpt = vp_type()
    existing = dict((s.SheetNumber, s) for s in FilteredElementCollector(doc).OfClass(ViewSheet))
    placed = on_sheet_ids()
    made, vps, skipped = [], 0, []
    reg_sheet = None
    for role, number, code, title, views, scale in sorted(items, key=lambda r: (r[0] != 'A', r[0], r[1])):
        num = sheet_number(role, code, number)
        sh = existing.get(num)
        if sh is None:
            sh = ViewSheet.Create(doc, tbid)
            sh.SheetNumber = num
            sh.Name = title.upper()
            existing[num] = sh
            made.append(num + '  ' + title.upper())
            set_named(sh, ['Status', 'Suitability', 'Suitability Code', 'Status Code', 'Document Status'], STATUS)
            set_named(sh, ['Revision', 'Document Revision', 'Rev'], REV)
            doc.Regenerate()
        free = [v for v in views if idv(v.Id) not in placed]
        if not free:
            continue
        x0, y0, x1, y1 = draw_area(sh)
        n = len(free)
        for i, v in enumerate(free):
            cx, cy = (x0 + x1) / 2.0, y1 - (i + 0.5) * (y1 - y0) / n
            try:
                if Viewport.CanAddViewToSheet(doc, sh.Id, v.Id):
                    vp = Viewport.Create(doc, sh.Id, v.Id, XYZ(cx, cy, 0))
                    if vpt is not None:
                        setp(vp, BuiltInParameter.ELEM_TYPE_PARAM, vpt)
                    placed.add(idv(v.Id))
                    vps += 1
                else:
                    skipped.append(v.Name)
            except Exception as ex:
                skipped.append('{0} ({1})'.format(v.Name, ex))
    # 0002 drawing register = sheet list schedule
    num = sheet_number('A', 'ZZ', 2)
    sh = existing.get(num)
    if sh is None:
        sh = ViewSheet.Create(doc, tbid)
        sh.SheetNumber = num
        sh.Name = 'DRAWING REGISTER'
        set_named(sh, ['Status', 'Suitability', 'Suitability Code', 'Status Code', 'Document Status'], STATUS)
        set_named(sh, ['Revision', 'Document Revision', 'Rev'], REV)
        made.append(num + '  DRAWING REGISTER')
        doc.Regenerate()
    sched = next((s for s in FilteredElementCollector(doc).OfClass(ViewSchedule) if s.Name == 'Z-ZZ DRAWING REGISTER'), None)
    if sched is None:
        sched = ViewSchedule.CreateSheetList(doc)
        sched.Name = 'Z-ZZ DRAWING REGISTER'
        d = sched.Definition
        want = [BuiltInParameter.SHEET_NUMBER, BuiltInParameter.SHEET_NAME, BuiltInParameter.SHEET_CURRENT_REVISION,
                BuiltInParameter.SHEET_CURRENT_REVISION_DATE]
        fields = dict((idv(f.ParameterId), f) for f in d.GetSchedulableFields())
        first = None
        for bip in want:
            f = fields.get(idv(ElementId(bip)))
            if f is not None:
                sf = d.AddField(f)
                if first is None:
                    first = sf
        for n in ['Status', 'Suitability']:
            for f in d.GetSchedulableFields():
                if f.GetName(doc) == n:
                    d.AddField(f)
                    break
        if first is not None:
            d.AddSortGroupField(ScheduleSortGroupField(first.FieldId))
    if not any(idv(i) == idv(sched.Id) for i in [x.ScheduleId for x in FilteredElementCollector(doc, sh.Id).OfClass(ScheduleSheetInstance)]):
        x0, y0, x1, y1 = draw_area(sh)
        ScheduleSheetInstance.Create(doc, sh.Id, sched.Id, XYZ(x0 + 10 * MM, y1 - 10 * MM, 0))
    return made, vps, skipped, tbinfo


# ======================================================================== run
def step(title, fn):
    st = SubTransaction(doc)
    st.Start()
    try:
        r = fn()
        st.Commit()
        return r
    except Exception as ex:
        st.RollBack()
        out.append('{0}: FAILED - {1}'.format(title, ex))
        log(title + '\n' + traceback.format_exc())
        return None


tx = None
try:
    out.append('CAD2BIM A00 NEW PROJECT START (ISO 19650)  -  ' + doc.Title)
    out.append('Code: {0}-{1}-{2}-<level>-DR-<role>-<number>   status {3}  rev {4}   disciplines {5}'.format(
        PROJ, ORIG, VOL, STATUS, REV, ','.join(DISC)))
    ws_state = None
    if DO_WS:
        ws_state = enable_worksharing()                   # outside any transaction
    if DYNAMO:
        TransactionManager.Instance.EnsureInTransaction(doc)
    else:
        tx = Transaction(doc, 'CAD2BIM A00 new project start')
        tx.Start()
    if DO_WS:
        r = step('Worksets', make_worksets)
        if r is not None:
            total, made = r
            if doc.IsWorkshared:
                out.append('Worksets   : worksharing {0}; {1} made, {2} in total (Role-ZZ-Content)'.format(ws_state, len(made), total))
            else:
                out.append('Worksets   : ' + ws_state)
    tpls = {}
    if DO_TPL or DO_VIEWS:
        r = step('View templates', make_templates)
        if r is not None:
            tpls, made = r
            out.append('Templates  : {0} made, {1} in use  ({2})'.format(len(made), len(tpls), ', '.join(sorted(t.Name for t in tpls.values()))))
    items = []
    if DO_VIEWS:
        r = step('Views', lambda: make_views(tpls))
        if r is not None:
            made, items, codes, levels, real = r
            out.append('Levels     : ' + ', '.join('{0} = {1}'.format(c, l.Name) for c, l in zip(codes, levels)))
            out.append('Views      : {0} made / renamed{1}'.format(
                len(made), '' if real else '  (no model yet: sections + elevations sized 40 x 25 m round the origin - drag them later)'))
            out.extend('    ' + m for m in made[:40])
            if len(made) > 40:
                out.append('    ... {0} more'.format(len(made) - 40))
    if DO_SHEETS and items:
        r = step('Sheets', lambda: make_sheets(items))
        if r is not None:
            made, vps, skipped, tbinfo = r
            out.append('Sheets     : {0} made, {1} views placed   title block: {2}'.format(len(made), vps, tbinfo))
            out.extend('    ' + m for m in made[:60])
            if len(made) > 60:
                out.append('    ... {0} more'.format(len(made) - 60))
            if skipped:
                out.append('    not placed: ' + ', '.join(skipped[:10]))
    if DYNAMO:
        TransactionManager.Instance.TransactionTaskDone()
    else:
        tx.Commit()
    out.append('Next: Save (a new workshared project: File > Save As = central), then A01 / D01 keep working with these names.')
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
        td = TaskDialog('CAD2BIM - A00 New Project Start')
        td.MainInstruction = out[0] if out[0].startswith('FAILED') else 'New project set up (ISO 19650)'
        td.MainContent = '\n'.join(l for l in out[1:] if not l.startswith('    '))[:1900]
        td.Show()
    except Exception:
        pass
OUT = out
