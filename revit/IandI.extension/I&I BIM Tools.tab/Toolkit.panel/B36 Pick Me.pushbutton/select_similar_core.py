# -*- coding: utf-8 -*-
"""Pick Me - core (Revit API only, no pyRevit, no transaction: it only reads the model).

Pick one element -> find every element that matches it (same family + type, same type name,
same family, or same category), in the current view or the whole model, optionally on the same level.
"""
from Autodesk.Revit import DB

MODES = [
    ('type', 'Same family + type'),
    ('type_name', 'Same type name (any family)'),
    ('family', 'Same family (all its types)'),
    ('category', 'Same category (everything of this kind)'),
]

_LEVEL_PARAMS = []
for _name in ('FAMILY_LEVEL_PARAM', 'INSTANCE_REFERENCE_LEVEL_PARAM', 'SCHEDULE_LEVEL_PARAM',
              'WALL_BASE_CONSTRAINT', 'STAIRS_BASE_LEVEL_PARAM', 'ROOF_BASE_LEVEL_PARAM',
              'INSTANCE_SCHEDULE_ONLY_LEVEL_PARAM', 'LEVEL_PARAM'):
    _bip = getattr(DB.BuiltInParameter, _name, None)
    if _bip is not None:
        _LEVEL_PARAMS.append(_bip)


def idv(eid):
    """ElementId -> int (Revit 2024+ .Value, older .IntegerValue)"""
    try:
        return eid.Value
    except AttributeError:
        return eid.IntegerValue


def type_of(doc, el):
    tid = el.GetTypeId()
    if tid is None or tid == DB.ElementId.InvalidElementId:
        return None
    return doc.GetElement(tid)


def type_name(doc, el):
    t = type_of(doc, el)
    if t is None:
        return ''
    try:
        return DB.Element.Name.GetValue(t) or ''
    except Exception:
        return getattr(t, 'Name', '') or ''


def family_name(doc, el):
    if isinstance(el, DB.FamilyInstance):
        try:
            return el.Symbol.Family.Name
        except Exception:
            pass
    t = type_of(doc, el)
    if t is not None:
        try:
            return t.FamilyName or ''
        except Exception:
            pass
    return ''


def category_name(el):
    try:
        return el.Category.Name if el.Category is not None else ''
    except Exception:
        return ''


def level_id(doc, el):
    """level the element sits on, as int, or None"""
    try:
        lid = el.LevelId
        if lid is not None and lid != DB.ElementId.InvalidElementId:
            return idv(lid)
    except Exception:
        pass
    for bip in _LEVEL_PARAMS:
        try:
            p = el.get_Parameter(bip)
        except Exception:
            p = None
        if p is not None and p.StorageType == DB.StorageType.ElementId:
            lid = p.AsElementId()
            if lid is not None and lid != DB.ElementId.InvalidElementId and isinstance(doc.GetElement(lid), DB.Level):
                return idv(lid)
    return None


def level_name(doc, el):
    lid = level_id(doc, el)
    if lid is None:
        return ''
    lvl = doc.GetElement(DB.ElementId(lid))
    return lvl.Name if lvl is not None else ''


def describe(doc, el):
    """one line: Category | Family : Type | Level"""
    parts = [category_name(el) or '?']
    fam, typ = family_name(doc, el), type_name(doc, el)
    if fam or typ:
        parts.append('{} : {}'.format(fam, typ) if fam and typ and fam != typ else (fam or typ))
    lvl = level_name(doc, el)
    if lvl:
        parts.append(lvl)
    return ' | '.join(parts)


def view_can_collect(view):
    """True if FilteredElementCollector(doc, view.Id) works for this view (not schedules, browser...)"""
    if view is None:
        return False
    if isinstance(view, (DB.ViewSchedule,)) or view.IsTemplate:
        return False
    return view.ViewType not in (DB.ViewType.ProjectBrowser, DB.ViewType.SystemBrowser, DB.ViewType.Internal,
                                 DB.ViewType.Undefined, DB.ViewType.Schedule, DB.ViewType.PanelSchedule,
                                 DB.ViewType.ColumnSchedule)


def has_type(el):
    """False for elements without a type (rooms, areas, some system elements)"""
    tid = el.GetTypeId()
    return tid is not None and tid != DB.ElementId.InvalidElementId


def _collector(doc, view):
    if view is not None:
        c = DB.FilteredElementCollector(doc, view.Id)
    else:
        c = DB.FilteredElementCollector(doc)
    return c.WhereElementIsNotElementType()


def find_matches(doc, sample, mode='type', view=None, same_level=False):
    """list of elements matching `sample`. view=None -> whole model. Never changes the model."""
    cat = sample.Category
    if cat is None:
        return [sample]
    sample_type = sample.GetTypeId()
    if not has_type(sample):
        mode = 'category'                       # rooms, areas...: no type -> match by category
    sample_tname = type_name(doc, sample)
    sample_fam = family_name(doc, sample)
    sample_lvl = level_id(doc, sample) if same_level else None

    col = _collector(doc, view)
    if mode != 'type_name':
        col = col.OfCategoryId(cat.Id)          # fast filter first
    if mode == 'type' and sample_type != DB.ElementId.InvalidElementId:
        col = col.WherePasses(DB.ElementParameterFilter(
            DB.ParameterFilterRuleFactory.CreateEqualsRule(
                DB.ElementId(DB.BuiltInParameter.ELEM_TYPE_PARAM), sample_type)))

    names = {}      # type id -> type name / family name cache
    out = []
    for el in col:
        if el.Category is None:
            continue
        if mode == 'type':
            if el.GetTypeId() != sample_type:
                continue
        elif mode == 'type_name':
            tid = el.GetTypeId()
            if tid == DB.ElementId.InvalidElementId:
                continue
            key = idv(tid)
            if key not in names:
                names[key] = type_name(doc, el)
            if names[key] != sample_tname:
                continue
        elif mode == 'family':
            tid = el.GetTypeId()
            key = idv(tid) if tid != DB.ElementId.InvalidElementId else -1
            if key not in names:
                names[key] = family_name(doc, el)
            if names[key] != sample_fam:
                continue
        # mode == 'category': the category filter already did the job
        if same_level:
            if sample_lvl is None or level_id(doc, el) != sample_lvl:
                continue
        out.append(el)
    return out


def used_types(doc):
    """[(label, sample element, count)] for every type that has at least one placed element, sorted"""
    groups = {}
    for el in DB.FilteredElementCollector(doc).WhereElementIsNotElementType():
        try:
            if el.Category is None or el.Category.CategoryType != DB.CategoryType.Model:
                continue
            if el.ViewSpecific or idv(el.Category.Id) == int(DB.BuiltInCategory.OST_Cameras):
                continue
        except Exception:
            continue
        tid = el.GetTypeId()
        if tid == DB.ElementId.InvalidElementId:
            continue
        key = idv(tid)
        if key in groups:
            groups[key][2] += 1
        else:
            groups[key] = [None, el, 1]
    rows = []
    for key, (lab, el, n) in groups.items():
        fam, typ = family_name(doc, el), type_name(doc, el)
        name = '{} : {}'.format(fam, typ) if fam and fam != typ else typ
        rows.append(('{}  |  {}   ({})'.format(category_name(el), name, n), el, n))
    rows.sort(key=lambda r: r[0].lower())
    return rows


def summary(doc, elements, top=8):
    """'Single-Flush : 900 x 2100  x 12' lines, biggest first"""
    counts = {}
    for el in elements:
        fam, typ = family_name(doc, el), type_name(doc, el)
        k = '{} : {}'.format(fam, typ) if fam and typ and fam != typ else (fam or typ or category_name(el))
        counts[k] = counts.get(k, 0) + 1
    items = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    lines = ['  {}  x {}'.format(k, n) for k, n in items[:top]]
    if len(items) > top:
        lines.append('  ... and {} more types'.format(len(items) - top))
    return lines
