# -*- coding: utf-8 -*-
# =====================================================================
#  A12 VIEWS - organise the Project Browser, create views, rename views, check views   (Revit 2026)   v2
#  ORGANISE: every view gets a group in the view parameter "Sub-Discipline" (the same one A10 uses), so the
#    Project Browser shows  Discipline > group > view type > views in name order:
#      "Sheet Views"     = placed on a sheet          "Working Views" = not on a sheet
#      "Review - Copies" = not on a sheet and the name ends in Copy / Copy 2 / (2)  -> candidates to tidy by hand
#    Views that already have a group of their own (Lighting, HVAC ...) stay where they are.
#    Nothing is deleted, renamed or moved in the model - only that one text parameter is written.
#  CHECK:   report only - counts, views not on sheets, copies, views without a group.
#  CREATE:  pick a view type, how many, and the name(s).
#    Types:  FLOOR plan, CEILING plan, STRUCTURAL plan (on the level(s) you give),  3D,  DRAFTING,
#            SECTION (parallel cuts across the model),  ELEVATION (markers at the model centre),
#            LEGEND (copies of an existing legend),  COPY (copies of the current view with detailing).
#    Names:  one name + quantity 3  ->  "Name 01", "Name 02", "Name 03"
#            or one name per view, separated by ;   (extra views carry on with numbers)
#            a name that already exists gets the next free number - nothing is overwritten.
#  RENAME:  "OLD NAME > NEW NAME ; OLD NAME > NEW NAME"   (or find / replace, prefix, suffix, renumber from the button)
#  PREVIEW (make = False) lists what would happen and changes nothing.  One undo (Ctrl+Z) per run.
#  Runs in pyRevit (IronPython 2.7) and Dynamo CPython3.
# =====================================================================
import os

import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *                           # noqa

LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'A12_views_log.txt')
BAD_CHARS = '\\:{}[]|;<>?`~'
MAX_QTY = 200

# key -> (label, default name, ViewFamily name, needs a level)
KINDS = [
    ('FLOOR', 'Floor plan', 'Floor Plan', 'FloorPlan', True),
    ('CEILING', 'Ceiling plan', 'Ceiling Plan', 'CeilingPlan', True),
    ('STRUCTURAL', 'Structural plan', 'Structural Plan', 'StructuralPlan', True),
    ('3D', '3D view', '3D View', 'ThreeDimensional', False),
    ('DRAFTING', 'Drafting view', 'Detail', 'Drafting', False),
    ('SECTION', 'Section', 'Section', 'Section', False),
    ('ELEVATION', 'Elevation', 'Elevation', 'Elevation', False),
    ('LEGEND', 'Legend (copy of an existing legend)', 'Legend', None, False),
    ('COPY', 'Copy of the current view', '', None, False),
]
KIND_KEYS = [k[0] for k in KINDS]
# view types that can be renamed by this tool (ViewType enum names)
RENAMEABLE = ['FloorPlan', 'CeilingPlan', 'EngineeringPlan', 'AreaPlan', 'ThreeD', 'DraftingView', 'Section',
              'Elevation', 'Detail', 'Legend', 'Walkthrough', 'Rendering']
TYPE_LABEL = {'FloorPlan': 'Floor Plan', 'CeilingPlan': 'Ceiling Plan', 'EngineeringPlan': 'Structural Plan',
              'AreaPlan': 'Area Plan', 'ThreeD': '3D View', 'DraftingView': 'Drafting View', 'Section': 'Section',
              'Elevation': 'Elevation', 'Detail': 'Detail View', 'Legend': 'Legend', 'Walkthrough': 'Walkthrough',
              'Rendering': 'Rendering'}


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(str(msg) + '\n')
    except Exception:
        pass


# ---------------------------------------------------------------- small helpers
def _ev(x):
    """enum -> int in IronPython and in Dynamo CPython3 (where enums already arrive as numbers)"""
    try:
        return int(x)
    except Exception:
        return x


def _same(a, b):
    return _ev(a) == _ev(b)


def el_name(e):
    try:
        n = Element.Name.__get__(e)
        if n:
            return n
    except Exception:
        pass
    try:
        return e.Name
    except Exception:
        return ''


def id_int(eid):
    try:
        return int(eid.Value)
    except Exception:
        return int(eid.IntegerValue)


def vtype_name(v):
    """ViewType enum name of a view, the same in IronPython and CPython3"""
    vt = _ev(v.ViewType)
    for nm in RENAMEABLE + ['DrawingSheet', 'Schedule', 'ProjectBrowser', 'SystemBrowser', 'Internal', 'Undefined',
                            'Report', 'CostReport', 'LoadsReport', 'PresureLossReport', 'PanelSchedule',
                            'ColumnSchedule', 'SystemsAnalysisReport']:
        try:
            if _ev(getattr(ViewType, nm)) == vt:
                return nm
        except Exception:
            pass
    return str(vt)


def norm_kind(kind):
    k = str(kind or '').strip().upper().replace('_', ' ')
    if k in KIND_KEYS:
        return k
    if k.startswith('FLOOR') or k in ('PLAN', 'FP'):
        return 'FLOOR'
    if k.startswith('CEIL') or k in ('RCP', 'REFLECTED CEILING PLAN'):
        return 'CEILING'
    if k.startswith('STRUCT') or k.startswith('ENGINEER'):
        return 'STRUCTURAL'
    if k.startswith('3') or k.startswith('THREE'):
        return '3D'
    if k.startswith('DRAFT') or k.startswith('DETAIL'):
        return 'DRAFTING'
    if k.startswith('SEC'):
        return 'SECTION'
    if k.startswith('ELEV'):
        return 'ELEVATION'
    if k.startswith('LEG'):
        return 'LEGEND'
    if k.startswith('COPY') or k.startswith('DUP'):
        return 'COPY'
    raise Exception('View type "{0}" not known - use {1}'.format(kind, ' / '.join(KIND_KEYS)))


def kind_info(key):
    return [k for k in KINDS if k[0] == key][0]


def clean_name(name):
    """Revit does not allow  \\ : { } [ ] | ; < > ? ` ~  in view names"""
    s = str(name or '').strip()
    for ch in BAD_CHARS:
        s = s.replace(ch, '-')
    return ' '.join(s.split())


def split_names(text):
    """'A ; B ; C' or lines -> ['A', 'B', 'C'] (a list is passed through)"""
    if text is None:
        return []
    if isinstance(text, (list, tuple)):
        parts = [str(p) for p in text]
    else:
        parts = str(text).replace('\r', '\n').replace('\n', ';').split(';')
    return [clean_name(p) for p in parts if clean_name(p)]


def to_int(v, default):
    try:
        return int(float(str(v).strip()))
    except Exception:
        return default


# ---------------------------------------------------------------- reading the model
def all_views(doc):
    """every view the user can rename (no templates, sheets, schedules, browsers)"""
    out = []
    for v in FilteredElementCollector(doc).OfClass(View).ToElements():
        try:
            if v.IsTemplate:
                continue
            tn = vtype_name(v)
            if tn not in RENAMEABLE:
                continue
            out.append(v)
        except Exception:
            pass
    out.sort(key=lambda x: (TYPE_LABEL.get(vtype_name(x), ''), el_name(x).lower()))
    return out


def view_label(v):
    return '{0}:  {1}'.format(TYPE_LABEL.get(vtype_name(v), vtype_name(v)), el_name(v))


def name_index(doc):
    """{view type name: set of lower-case view names}"""
    idx = {}
    for v in FilteredElementCollector(doc).OfClass(View).ToElements():
        try:
            if v.IsTemplate:
                continue
            idx.setdefault(vtype_name(v), set()).add(el_name(v).lower())
        except Exception:
            pass
    return idx


def levels(doc):
    lv = list(FilteredElementCollector(doc).OfClass(Level).ToElements())
    lv.sort(key=lambda l: l.Elevation)
    return lv


def pick_levels(doc, level_text, active_view=None):
    """'' -> level of the current plan (else the lowest level);  ALL -> every level;  'A ; B' -> those levels"""
    lv = levels(doc)
    if not lv:
        raise Exception('The project has no levels - a plan view needs a level.')
    if isinstance(level_text, (list, tuple)):
        want = [str(x).strip() for x in level_text if str(x).strip()]
    else:
        want = [w.strip() for w in str(level_text or '').replace('\n', ';').split(';') if w.strip()]
    if len(want) == 1 and want[0].upper() == 'ALL':
        return lv
    if not want:
        try:
            gl = active_view.GenLevel
            if gl is not None:
                return [gl]
        except Exception:
            pass
        return [lv[0]]
    out, missing = [], []
    for w in want:
        hit = [l for l in lv if el_name(l).lower() == w.lower()] or [l for l in lv if w.lower() in el_name(l).lower()]
        if hit:
            if hit[0] not in out:
                out.append(hit[0])
        else:
            missing.append(w)
    if missing:
        raise Exception('Level not found: {0}.  Levels in this project: {1}'.format(
            ', '.join(missing), ', '.join(el_name(l) for l in lv)))
    return out


def view_family_type(doc, family_name):
    want = _ev(getattr(ViewFamily, family_name))
    for t in FilteredElementCollector(doc).OfClass(ViewFamilyType).ToElements():
        try:
            if _ev(t.ViewFamily) == want:
                return t
        except Exception:
            pass
    return None


def templates(doc):
    return [v for v in FilteredElementCollector(doc).OfClass(View).ToElements() if v.IsTemplate]


def find_template(doc, name):
    n = str(name or '').strip()
    if not n or n.upper() in ('NONE', '<NONE>', '-'):
        return None
    tp = templates(doc)
    hit = [t for t in tp if el_name(t).lower() == n.lower()] or [t for t in tp if n.lower() in el_name(t).lower()]
    if not hit:
        raise Exception('View template "{0}" not found.'.format(n))
    return hit[0]


def model_box(doc):
    """(min XYZ, max XYZ) of the building in feet; a 10 m box at the origin when the model is empty"""
    lo, hi = None, None
    cats = [BuiltInCategory.OST_Walls, BuiltInCategory.OST_Floors, BuiltInCategory.OST_Roofs,
            BuiltInCategory.OST_Columns, BuiltInCategory.OST_StructuralColumns]
    for bic in cats:
        try:
            els = FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType().ToElements()
        except Exception:
            continue
        for e in els:
            try:
                bb = e.get_BoundingBox(None)
            except Exception:
                bb = None
            if bb is None:
                continue
            a, b = bb.Min, bb.Max
            if lo is None:
                lo, hi = [a.X, a.Y, a.Z], [b.X, b.Y, b.Z]
            else:
                lo = [min(lo[0], a.X), min(lo[1], a.Y), min(lo[2], a.Z)]
                hi = [max(hi[0], b.X), max(hi[1], b.Y), max(hi[2], b.Z)]
    if lo is None:
        r = 5000.0 / 304.8
        lv = levels(doc)
        z0 = lv[0].Elevation if lv else 0.0
        z1 = lv[-1].Elevation + 3000.0 / 304.8 if lv else 3000.0 / 304.8
        lo, hi = [-r, -r, z0], [r, r, z1]
    return lo, hi


# ---------------------------------------------------------------- names
def make_names(names_text, qty, default_base, taken):
    """qty names.  One name -> numbered 01, 02 ... (not numbered when qty is 1).  Several names -> used in order,
    then the last one carries on numbered.  `taken` = lower-case names already used for this view type."""
    given = split_names(names_text)
    used = set(taken)
    out = []

    def free(n):
        return n.lower() not in used

    def numbered(base, start):
        i = start
        while True:
            n = '{0} {1:02d}'.format(base, i)
            if free(n):
                return n, i + 1
            i += 1

    if len(given) <= 1:
        base = given[0] if given else default_base
        if qty == 1 and free(base):
            out.append(base)
        else:
            nxt = 1
            for _ in range(qty):
                n, nxt = numbered(base, nxt)
                out.append(n)
                used.add(n.lower())
        return out
    nxt = 1
    for i in range(qty):
        if i < len(given):
            n = given[i]
            if not free(n):
                n, _x = numbered(given[i], 2)
        else:
            n, nxt = numbered(given[-1], max(nxt, 2))
        out.append(n)
        used.add(n.lower())
    return out


def rename_plan(views, mode, a='', b='', index=None):
    """[(view, old name, new name)] for the button's rename modes.
    mode: REPLACE (a -> b), PREFIX (a), SUFFIX (a), NUMBER (a = base name -> a 01, a 02 ...), LIST (a = names ; ...)"""
    mode = str(mode).upper()
    rows = []
    names = split_names(a) if mode == 'LIST' else []
    for i, v in enumerate(views):
        old = el_name(v)
        if mode == 'REPLACE':
            new = old.replace(a, b) if a else old
        elif mode == 'PREFIX':
            new = str(a) + old
        elif mode == 'SUFFIX':
            new = old + str(a)
        elif mode == 'NUMBER':
            new = '{0} {1:02d}'.format(str(a).strip(), i + 1)
        elif mode == 'LIST':
            new = names[i] if i < len(names) else old
        elif mode == 'LEVEL':                             # plans: "Level 1 - <name>" so they sort by level
            lv = ''
            try:
                lv = el_name(v.GenLevel) if v.GenLevel is not None else ''
            except Exception:
                pass
            new = old if (not lv or old.lower().startswith(lv.lower())) else '{0} - {1}'.format(lv, old)
        else:
            raise Exception('Rename mode "{0}" not known.'.format(mode))
        rows.append((v, old, clean_name(new)))
    return rows


def parse_pairs(text):
    """'OLD > NEW ; OLD > NEW'  ->  [(old, new)]"""
    out = []
    if isinstance(text, (list, tuple)):
        chunks = [str(t) for t in text]
    else:
        chunks = str(text or '').replace('\r', '\n').replace('\n', ';').split(';')
    for ch in chunks:
        if '>' not in ch:
            continue
        old, new = ch.split('>', 1)
        if old.strip() and new.strip():
            out.append((old.strip(), new.strip()))
    return out


def pairs_to_rows(doc, pairs):
    """[(old, new)] -> ([(view, old, new)], [names not found])"""
    views = all_views(doc)
    rows, missing = [], []
    for old, new in pairs:
        hit = [v for v in views if el_name(v).lower() == old.lower()]
        if not hit:
            hit = [v for v in views if view_label(v).lower() == old.lower()]
        if not hit:
            missing.append(old)
            continue
        many = len(hit) > 1
        for v in hit:
            rows.append((v, el_name(v), clean_name(new)))
        if many:
            missing.append('{0} (name used by {1} views of different types - all renamed)'.format(old, len(hit)))
    return rows, missing


# ---------------------------------------------------------------- creating
def _section_box(lo, hi, i, qty):
    """section i of qty: cut planes spread along Y, looking along the Y axis, covering the model width + height"""
    margin = 1000.0 / 304.8
    w = (hi[0] - lo[0]) + 2 * margin
    h = (hi[2] - lo[2]) + 2 * margin
    span = hi[1] - lo[1]
    y = lo[1] + span * (i + 1.0) / (qty + 1.0)
    cx = (lo[0] + hi[0]) / 2.0
    cz = (lo[2] + hi[2]) / 2.0
    t = Transform.Identity
    t.Origin = XYZ(cx, y, cz)
    t.BasisX = XYZ(1, 0, 0)
    t.BasisY = XYZ(0, 0, 1)
    t.BasisZ = XYZ(0, -1, 0)                              # X cross Y
    box = BoundingBoxXYZ()
    box.Transform = t
    depth = max(span, 2 * margin) + margin
    box.Min = XYZ(-w / 2.0, -h / 2.0, 0)
    box.Max = XYZ(w / 2.0, h / 2.0, depth)
    return box


def _plan_for_markers(doc, active_view):
    try:
        if active_view is not None and vtype_name(active_view) == 'FloorPlan' and not active_view.IsTemplate:
            return active_view
    except Exception:
        pass
    for v in FilteredElementCollector(doc).OfClass(ViewPlan).ToElements():
        try:
            if not v.IsTemplate and vtype_name(v) == 'FloorPlan':
                return v
        except Exception:
            pass
    return None


def _new_views(doc, key, qty, lvls, active_view):
    """make the views (inside an open transaction) -> [(view, note)]"""
    label, base, fam, need_level = kind_info(key)[1:]
    made = []
    if key in ('FLOOR', 'CEILING', 'STRUCTURAL'):
        vft = view_family_type(doc, fam)
        if vft is None:
            raise Exception('This project has no "{0}" view type.'.format(label))
        for lv in lvls:
            for _ in range(qty):
                made.append((ViewPlan.Create(doc, vft.Id, lv.Id), el_name(lv)))
    elif key == '3D':
        vft = view_family_type(doc, fam)
        if vft is None:
            raise Exception('This project has no 3D view type.')
        for _ in range(qty):
            made.append((View3D.CreateIsometric(doc, vft.Id), ''))
    elif key == 'DRAFTING':
        vft = view_family_type(doc, fam)
        if vft is None:
            raise Exception('This project has no drafting view type.')
        for _ in range(qty):
            made.append((ViewDrafting.Create(doc, vft.Id), ''))
    elif key == 'SECTION':
        vft = view_family_type(doc, fam)
        if vft is None:
            raise Exception('This project has no section view type.')
        lo, hi = model_box(doc)
        for i in range(qty):
            made.append((ViewSection.CreateSection(doc, vft.Id, _section_box(lo, hi, i, qty)), ''))
    elif key == 'ELEVATION':
        vft = view_family_type(doc, fam)
        if vft is None:
            raise Exception('This project has no elevation view type.')
        plan = _plan_for_markers(doc, active_view)
        if plan is None:
            raise Exception('Elevations need a floor plan in the project to hold the elevation marker.')
        lo, hi = model_box(doc)
        z = 0.0
        try:
            z = plan.GenLevel.Elevation
        except Exception:
            pass
        step = 3000.0 / 304.8
        left = qty
        m = 0
        while left > 0:
            pt = XYZ((lo[0] + hi[0]) / 2.0 + m * step, (lo[1] + hi[1]) / 2.0, z)
            marker = ElevationMarker.CreateElevationMarker(doc, vft.Id, pt, 100)
            slots = 4
            try:
                slots = min(4, int(marker.MaximumViewCount))
            except Exception:
                pass
            got = 0
            for s in range(slots):
                if left <= 0:
                    break
                made.append((marker.CreateElevation(doc, plan.Id, s), 'marker {0}'.format(m + 1)))
                left -= 1
                got += 1
            if got == 0:
                raise Exception('The elevation marker gave no views.')
            m += 1
    elif key == 'LEGEND':
        src = None
        try:
            if active_view is not None and vtype_name(active_view) == 'Legend':
                src = active_view
        except Exception:
            pass
        if src is None:
            for v in FilteredElementCollector(doc).OfClass(View).ToElements():
                try:
                    if not v.IsTemplate and vtype_name(v) == 'Legend':
                        src = v
                        break
                except Exception:
                    pass
        if src is None:
            raise Exception('Revit can only copy a legend. Make one legend first (View > Legends > Legend), then run again.')
        for _ in range(qty):
            nid = src.Duplicate(ViewDuplicateOption.WithDetailing)
            made.append((doc.GetElement(nid), 'copy of ' + el_name(src)))
    elif key == 'COPY':
        src = active_view
        if src is None or vtype_name(src) not in RENAMEABLE:
            raise Exception('Open the view you want copied first (a plan, section, elevation, 3D, drafting view or legend).')
        opt = ViewDuplicateOption.WithDetailing
        try:
            if not src.CanViewBeDuplicated(opt):
                opt = ViewDuplicateOption.Duplicate
        except Exception:
            pass
        for _ in range(qty):
            nid = src.Duplicate(opt)
            made.append((doc.GetElement(nid), 'copy of ' + el_name(src)))
    return made


def create_views(doc, kind='FLOOR', qty=1, names='', level_text='', template='', scale='', make=True,
                 active_view=None):
    """CREATE.  -> list of report lines"""
    if doc is None:
        raise Exception('No Revit document open.')
    key = norm_kind(kind)
    label, base, fam, need_level = kind_info(key)[1:]
    qty = to_int(qty, 1)
    if qty < 1:
        raise Exception('Quantity must be 1 or more.')
    if qty > MAX_QTY:
        raise Exception('Quantity {0} is more than the limit of {1} per run.'.format(qty, MAX_QTY))
    lvls = pick_levels(doc, level_text, active_view) if need_level else []
    tpl = find_template(doc, template)
    sc = to_int(scale, 0)
    if key == 'COPY' and active_view is not None:
        base = el_name(active_view) + ' Copy'
    total = qty * (len(lvls) if need_level else 1)
    out, rows, notes = [], [], []
    t = Transaction(doc, 'A12 Views - create {0} {1}'.format(total, label))
    t.Start()
    try:
        made = _new_views(doc, key, qty, lvls, active_view)
        idx = name_index(doc)
        groups = []                                       # plans: name each level's views as a set
        if need_level and len(lvls) > 1:
            for li, lv in enumerate(lvls):
                groups.append((made[li * qty:(li + 1) * qty], el_name(lv)))
        else:
            groups.append((made, ''))
        given = split_names(names)
        for vs, lvname in groups:
            if not vs:
                continue
            tn = vtype_name(vs[0][0])
            taken = set(idx.get(tn, set()))
            for v, _n in vs:                              # the new views' automatic names are free to reuse
                taken.discard(el_name(v).lower())
            if lvname:
                nm_text = ['{0} - {1}'.format(g, lvname) for g in given] if given else '{0} - {1}'.format(base, lvname)
            else:
                nm_text = given if given else base
            new_names = make_names(nm_text, len(vs), base, taken)
            for (v, note), nn in zip(vs, new_names):
                auto = el_name(v)
                try:
                    v.Name = nn
                    idx.setdefault(tn, set()).add(nn.lower())
                except Exception as ex:
                    notes.append('could not name "{0}" - kept "{1}" ({2})'.format(nn, auto, str(ex).splitlines()[0][:70]))
                    nn = auto
                if tpl is not None:
                    try:
                        if v.IsValidViewTemplate(tpl.Id):
                            v.ViewTemplateId = tpl.Id
                        elif 'tpl' not in [x[:3] for x in notes]:
                            notes.append('tpl: template "{0}" does not fit {1} views - not applied'.format(el_name(tpl), label))
                    except Exception:
                        pass
                if sc > 0:
                    try:
                        v.Scale = sc
                    except Exception:
                        pass
                rows.append((nn, note))
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    if make:
        t.Commit()
        out.append('CREATED {0} x {1} in "{2}"'.format(len(rows), label, doc.Title))
    else:
        t.RollBack()
        out.append('PREVIEW (RUN = False): nothing changed - would create {0} x {1}'.format(len(rows), label))
    for nn, note in rows[:40]:
        out.append('  {0}{1}'.format(nn, '   [{0}]'.format(note) if note else ''))
    if len(rows) > 40:
        out.append('  ... and {0} more'.format(len(rows) - 40))
    if tpl is not None:
        out.append('View template: ' + el_name(tpl))
    if sc > 0:
        out.append('Scale 1:{0}'.format(sc))
    for n in notes:
        out.append('NOTE: ' + (n[5:] if n.startswith('tpl: ') else n))
    if key == 'SECTION':
        out.append('Sections are parallel cuts across the model - drag each section line to where you need it.')
    if key == 'ELEVATION':
        out.append('Elevation markers sit at the middle of the model - move them in the plan as needed.')
    out.append('Ctrl+Z undoes this run.')
    log('\n'.join(out))
    return out


# ---------------------------------------------------------------- renaming
def rename_views(doc, rows, make=True):
    """RENAME.  rows = [(view, old name, new name)]  -> list of report lines"""
    if doc is None:
        raise Exception('No Revit document open.')
    out, done, same, failed = [], [], 0, []
    idx = name_index(doc)
    t = Transaction(doc, 'A12 Views - rename {0}'.format(len(rows)))
    t.Start()
    try:
        # park every view that changes on a temporary name first, so views can swap names within one run
        parked = set()
        for v, old, new in rows:
            if clean_name(new) and clean_name(new) != old:
                try:
                    v.Name = 'A12 temp {0}'.format(id_int(v.Id))
                    idx.get(vtype_name(v), set()).discard(old.lower())
                    parked.add(id_int(v.Id))
                except Exception as ex:
                    failed.append('{0} ({1})'.format(old, str(ex).splitlines()[0][:70]))
        for v, old, new in rows:
            new = clean_name(new)
            if not new or new == old:
                same += 1
                continue
            if id_int(v.Id) not in parked:
                continue
            tn = vtype_name(v)
            taken = idx.setdefault(tn, set())
            final = new
            if final.lower() in taken:
                i = 2
                while '{0} {1:02d}'.format(new, i).lower() in taken:
                    i += 1
                final = '{0} {1:02d}'.format(new, i)
            try:
                v.Name = final
                taken.add(final.lower())
                done.append((old, final, final != new))
            except Exception as ex:
                try:
                    v.Name = old
                except Exception:
                    pass
                taken.add(old.lower())
                failed.append('{0} ({1})'.format(old, str(ex).splitlines()[0][:70]))
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    if make:
        t.Commit()
        out.append('RENAMED {0} view(s) in "{1}"'.format(len(done), doc.Title))
    else:
        t.RollBack()
        out.append('PREVIEW (RUN = False): nothing changed - would rename {0} view(s)'.format(len(done)))
    for old, new, bumped in done[:40]:
        out.append('  {0}  ->  {1}{2}'.format(old, new, '   [name was taken - numbered]' if bumped else ''))
    if len(done) > 40:
        out.append('  ... and {0} more'.format(len(done) - 40))
    if same:
        out.append('{0} view(s) left as they were (same name).'.format(same))
    for f in failed:
        out.append('NOT renamed: ' + f)
    out.append('Ctrl+Z undoes this run.')
    log('\n'.join(out))
    return out


# ---------------------------------------------------------------- organising the Project Browser
PARAM = 'Sub-Discipline'
PARAM_GUID = 'c6b7a1d2-5f3e-4a8b-9d10-a10d15c1b001'      # the same shared parameter A10 adds
G_SHEET, G_WORK, G_COPY = 'Sheet Views', 'Working Views', 'Review - Copies'
OWN_GROUPS = [G_SHEET, G_WORK, G_COPY]
DISC_NAME = {1: 'Architectural', 2: 'Structural', 4: 'Mechanical', 8: 'Electrical', 16: 'Plumbing',
             4095: 'Coordination'}


def is_copy_name(name):
    """'Level 1 Copy', 'Level 1 Copy 2', 'Section (2)'"""
    import re
    return re.search(r'(\bcopy(\s*\d+)?|\(\d+\))\s*$', str(name or ''), re.I) is not None


def find_param(doc, name=PARAM):
    it = doc.ParameterBindings.ForwardIterator()
    it.Reset()
    while it.MoveNext():
        if it.Key is not None and it.Key.Name == name:
            return it.Key
    return None


def create_param(doc, name=PARAM, guid=PARAM_GUID):
    """Bind the shared text parameter "Sub-Discipline" (instance, Identity Data) to Views - same GUID as A10.
    Uses a temporary shared parameter file; the user's own shared parameter file setting is put back."""
    from System import Guid
    app = doc.Application
    orig = app.SharedParametersFilename
    tmp = os.path.join(os.environ.get('TEMP', 'C:\\Temp'), 'A12_SD_SharedParam.txt')
    with open(tmp, 'w') as f:
        f.write('')
    try:
        app.SharedParametersFilename = tmp
        dfile = app.OpenSharedParameterFile()
        grp = dfile.Groups.Create('SD A12')
        opt = ExternalDefinitionCreationOptions(name, SpecTypeId.String.Text)
        opt.GUID = Guid(guid)
        opt.Description = 'Project Browser group under Discipline (Sheet Views, Working Views, Lighting ...)'
        defn = grp.Definitions.Create(opt)
        cats = app.Create.NewCategorySet()
        cats.Insert(Category.GetCategory(doc, BuiltInCategory.OST_Views))
        ok = doc.ParameterBindings.Insert(defn, app.Create.NewInstanceBinding(cats), GroupTypeId.IdentityData)
        if not ok:
            raise Exception('Revit refused to add the view parameter "{0}".'.format(name))
    finally:
        try:
            if orig:
                app.SharedParametersFilename = orig
        except Exception:
            pass


def view_disc(v):
    """discipline name of a view, '' when the view has no Discipline (legends, schedules)"""
    try:
        p = v.get_Parameter(BuiltInParameter.VIEW_DISCIPLINE)
        if p is None:
            return ''
        return DISC_NAME.get(int(p.AsInteger()), 'Other')
    except Exception:
        return ''


def organisable_views(doc):
    return [v for v in all_views(doc) if view_disc(v)]


def placed_ids(doc):
    """ids (int) of views that are on a sheet; a view whose dependent view is on a sheet counts too"""
    ids = set()
    try:
        for vp in FilteredElementCollector(doc).OfClass(Viewport).ToElements():
            try:
                ids.add(id_int(vp.ViewId))
            except Exception:
                pass
    except Exception:
        pass
    for v in all_views(doc):
        try:
            if id_int(v.Id) in ids:
                pid = v.GetPrimaryViewId()
                if id_int(pid) > 0:
                    ids.add(id_int(pid))
        except Exception:
            pass
    return ids


def purpose_of(v, placed):
    if id_int(v.Id) in placed:
        return G_SHEET
    if is_copy_name(el_name(v)):
        return G_COPY
    return G_WORK


def group_of(v):
    try:
        s = v.LookupParameter(PARAM)
        return (s.AsString() or '') if s is not None else ''
    except Exception:
        return ''


def _org_name(bo):
    n = el_name(bo)
    if n:
        return n
    try:
        return str(clr.GetClrType(Element).GetProperty('Name').GetValue(bo, None))
    except Exception:
        return '?'


def browser_note(doc, sample, group):
    """does the current Project Browser scheme show the group folders?"""
    try:
        bo = BrowserOrganization.GetCurrentBrowserOrganizationForViews(doc)
        scheme = _org_name(bo)
        path = [fi.Name for fi in bo.GetFolderItems(sample.Id)]
    except Exception:
        return []
    if group in path:
        return ['Project Browser scheme "{0}" shows the groups ({1}).'.format(scheme, ' > '.join(path))]
    return ['NOTE: the Project Browser scheme "{0}" is not grouped by Sub-Discipline, so the groups do not show yet.'.format(scheme),
            '  One time per project: View > User Interface > Browser Organization > Views > tick "SD Discipline"',
            '  (A10 adds it), or make a scheme grouped by Discipline, then Sub-Discipline, then Family and Type.']


def _tree_lines(tree):
    out = []
    for disc in sorted(tree.keys()):
        out.append('  ' + disc)
        for grp in sorted(tree[disc].keys()):
            kinds = tree[disc][grp]
            out.append('     {0}:  {1}'.format(grp or '(no group)', ',  '.join(
                '{0} {1}'.format(kinds[k], k) for k in sorted(kinds.keys()))))
    return out


def organise_views(doc, make=True, regroup=True):
    """ORGANISE.  Writes only the view parameter "Sub-Discipline".  regroup = also move views whose group is just
    their discipline name (A10's filler).  -> list of report lines"""
    if doc is None:
        raise Exception('No Revit document open.')
    views = organisable_views(doc)
    placed = placed_ids(doc)
    out, rows, notes, tree = [], [], [], {}
    kept_own = locked = same = 0
    t = Transaction(doc, 'A12 Views - organise Project Browser')
    t.Start()
    try:
        if find_param(doc) is None:
            create_param(doc)
            try:
                doc.Regenerate()
            except Exception:
                pass
            notes.append('View parameter "{0}" added to the project.'.format(PARAM))
        sample = None
        for v in views:
            disc = view_disc(v)
            kind = TYPE_LABEL.get(vtype_name(v), vtype_name(v))
            want = purpose_of(v, placed)
            final = None
            try:
                s = v.LookupParameter(PARAM)
            except Exception:
                s = None
            if s is None:
                locked += 1
                final = ''
            else:
                cur = s.AsString() or ''
                movable = (not cur) or (cur in OWN_GROUPS) or (regroup and cur.lower() == disc.lower())
                if not movable:
                    kept_own += 1
                    final = cur
                elif cur == want:
                    same += 1
                    final = cur
                elif s.IsReadOnly:
                    locked += 1
                    final = cur
                else:
                    s.Set(want)
                    rows.append((el_name(v), kind, disc, cur, want))
                    final = want
                    if sample is None:
                        sample = v
            tree.setdefault(disc, {}).setdefault(final, {})
            tree[disc][final][kind] = tree[disc][final].get(kind, 0) + 1
        if sample is not None:
            try:
                doc.Regenerate()
            except Exception:
                pass
            notes += browser_note(doc, sample, group_of(sample))
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    if make:
        t.Commit()
        out.append('ORGANISED "{0}": {1} view(s) put in a group'.format(doc.Title, len(rows)))
    else:
        t.RollBack()
        out.append('PREVIEW (RUN = False): nothing changed - {0} view(s) would be put in a group'.format(len(rows)))
    out.append('{0} views checked:  {1} moved,  {2} already right,  {3} kept in their own group,  {4} locked.'.format(
        len(views), len(rows), same, kept_own, locked))
    out.append('PROJECT BROWSER AFTER THIS RUN  (Discipline > group: view types):')
    out += _tree_lines(tree)
    if rows:
        out.append('MOVED:')
        for nm, kind, disc, old, new in rows[:25]:
            out.append('  {0}: {1}   {2} -> {3}'.format(kind, nm, old or '(no group)', new))
        if len(rows) > 25:
            out.append('  ... and {0} more'.format(len(rows) - 25))
    for n in notes:
        out.append(n)
    if locked:
        out.append('Locked = the view has no "{0}" parameter or a view template controls it.'.format(PARAM))
    out.append('No view was deleted or renamed - only the "{0}" text was written.  Ctrl+Z undoes this run.'.format(PARAM))
    out.append('Inside each group Revit sorts by name: use Rename > "level name in front" to sort plans by level.')
    log('\n'.join(out))
    return out


def check_views(doc, limit=20):
    """CHECK.  Report only - changes nothing.  -> list of report lines"""
    if doc is None:
        raise Exception('No Revit document open.')
    views = all_views(doc)
    placed = placed_ids(doc)
    by_kind, unplaced, copies, nogroup = {}, [], [], []
    for v in views:
        kind = TYPE_LABEL.get(vtype_name(v), vtype_name(v))
        on = id_int(v.Id) in placed
        d = by_kind.setdefault(kind, [0, 0])
        d[0] += 1
        if on:
            d[1] += 1
        else:
            unplaced.append(v)
            if is_copy_name(el_name(v)):
                copies.append(v)
        if view_disc(v) and not group_of(v):
            nogroup.append(v)
    out = ['CHECK of "{0}" - nothing changed.  {1} views:'.format(doc.Title, len(views))]
    for kind in sorted(by_kind.keys()):
        out.append('  {0}: {1}   ({2} on sheets)'.format(kind, by_kind[kind][0], by_kind[kind][1]))
    out.append('NOT ON A SHEET: {0}'.format(len(unplaced)))
    out.append('COPIES NOT ON A SHEET (candidates to delete by hand): {0}'.format(len(copies)))
    for v in copies[:limit]:
        out.append('  ' + view_label(v))
    if len(copies) > limit:
        out.append('  ... and {0} more'.format(len(copies) - limit))
    out.append('WITHOUT A GROUP (show under ??? in the browser): {0}'.format(len(nogroup)))
    for v in nogroup[:limit]:
        out.append('  ' + view_label(v))
    if len(nogroup) > limit:
        out.append('  ... and {0} more'.format(len(nogroup) - limit))
    if nogroup:
        out.append('Run "Organise views" to give them a group.')
    log('\n'.join(out))
    return out


def list_views(doc, limit=200):
    """lines 'Type:  Name' of the views that can be renamed"""
    vs = all_views(doc)
    out = ['{0} views in "{1}":'.format(len(vs), doc.Title)]
    for v in vs[:limit]:
        out.append('  ' + view_label(v))
    if len(vs) > limit:
        out.append('  ... and {0} more'.format(len(vs) - limit))
    return out
