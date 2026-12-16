# -*- coding: utf-8 -*-
# =====================================================================
#  B23 COPY ELEMENTS TO LEVELS ABOVE   (Revit 2026)   v1
#  Open floor plan (or the elements you selected) -> copied up to the levels above, same X,Y, moved up by the
#  elevation difference.  You tick WHICH categories travel: walls, columns, beams, floors, stairs, railings, doors,
#  windows, facade (curtain walls), roofs, ceilings, rooms, generic models.  Optional wall type name filter.
#    * doors / windows come WITH their host wall; if the wall is not copied this run but a B23 copy of it exists on the
#      target level, they are placed on that copy; otherwise they are skipped and reported (never orphans)
#    * every copy gets Comments "B23 COPY|<source level>|<source id>|<target level>": a rerun skips what is already
#      there (or replaces it - your choice) and a copy is never copied again
#    * copies are moved to the new level (base / top level, offsets) so the Level column follows
#    * Check only = does the work, reports it, rolls everything back.  One transaction group = one Ctrl+Z.
#  Runs in pyRevit (IronPython 2.7) and Dynamo CPython3.  No XYZ operators, no f-strings.
# =====================================================================
import math, os, re

import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *                           # noqa
clr.AddReference('System')
from System.Collections.Generic import List
from Autodesk.Revit.DB.Structure import StructuralType

LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'B23_copy_log.txt')
TAG = 'B23 COPY|'
TITLE = 'B23 Copy To Levels Above'

# key, label, built-in categories, default ON
CATS = [
    ('WALLS', 'Walls', ['OST_Walls'], True),
    ('FACADE', 'Facade (curtain walls with panels + mullions)', ['OST_Walls'], True),
    ('COLUMNS', 'Columns (structural + architectural)', ['OST_StructuralColumns', 'OST_Columns'], True),
    ('BEAMS', 'Beams (structural framing)', ['OST_StructuralFraming'], True),
    ('FLOORS', 'Floors', ['OST_Floors'], False),
    ('STAIRS', 'Stairs', ['OST_Stairs'], True),
    ('RAILINGS', 'Railings', ['OST_StairsRailing'], True),
    ('DOORS', 'Doors', ['OST_Doors'], True),
    ('WINDOWS', 'Windows', ['OST_Windows'], True),
    ('ROOFS', 'Roofs', ['OST_Roofs'], False),
    ('CEILINGS', 'Ceilings', ['OST_Ceilings'], False),
    ('ROOMS', 'Rooms', ['OST_Rooms'], False),
    ('GENERIC', 'Generic models', ['OST_GenericModel'], False),
]
LABEL = dict((c[0], c[1]) for c in CATS)
DEFAULT_ON = [c[0] for c in CATS if c[3]]
ALL_KEYS = [c[0] for c in CATS]

# which parameters carry the level of each category: (base level, base offset, top level, top offset)
RELEVEL = {
    'COLUMNS': ('FAMILY_BASE_LEVEL_PARAM', 'FAMILY_BASE_LEVEL_OFFSET_PARAM', 'FAMILY_TOP_LEVEL_PARAM', 'FAMILY_TOP_LEVEL_OFFSET_PARAM'),
    'STAIRS': ('STAIRS_BASE_LEVEL_PARAM', 'STAIRS_BASE_OFFSET', 'STAIRS_TOP_LEVEL_PARAM', 'STAIRS_TOP_OFFSET'),
    'ROOFS': ('ROOF_BASE_LEVEL_PARAM', 'ROOF_LEVEL_OFFSET_PARAM', None, None),
    'FLOORS': ('LEVEL_PARAM', 'FLOOR_HEIGHTABOVELEVEL_PARAM', None, None),
    'CEILINGS': ('LEVEL_PARAM', 'CEILING_HEIGHTABOVELEVEL_PARAM', None, None),
    'BEAMS': ('INSTANCE_REFERENCE_LEVEL_PARAM', None, None, None),
    'GENERIC': ('FAMILY_LEVEL_PARAM', None, None, None),
}
LEVEL_BIPS = ['WALL_BASE_CONSTRAINT', 'FAMILY_BASE_LEVEL_PARAM', 'INSTANCE_REFERENCE_LEVEL_PARAM', 'STAIRS_BASE_LEVEL_PARAM',
              'ROOF_BASE_LEVEL_PARAM', 'LEVEL_PARAM', 'FAMILY_LEVEL_PARAM', 'SCHEDULE_LEVEL_PARAM']
HOST_KEYS = ('WALLS', 'FACADE', 'FLOORS', 'ROOFS', 'CEILINGS', 'STAIRS')


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(str(msg) + '\n')
    except Exception:
        pass


# ===================================================================== pure logic (tested with a fake model)
def parse_levels(text, levels, src):
    """text: ALL | names 'L2, L3' | range 'L2..L5' (also 'L2 to L5').  levels: sorted objects with Name + Elevation.
    Returns (targets above src sorted by elevation, notes)."""
    t = str(text or '').strip()
    if not t:
        raise Exception('Type the target levels: ALL, or names like L2, L3, or a range L2..L5.')
    eps = 1e-6
    above = [l for l in levels if l.Elevation > src.Elevation + eps]
    if t.upper() in ('ALL', 'ALL ABOVE', 'ABOVE', 'YES', 'TRUE'):
        return list(above), []

    def find(n):
        n = n.strip()
        hit = [l for l in levels if l.Name.strip().upper() == n.upper()]
        if not hit:
            hit = [l for l in levels if n.upper() in l.Name.upper()]
            if len(hit) > 1:
                raise Exception('"{0}" matches more than one level ({1}) - type the full name.'.format(
                    n, ', '.join(l.Name for l in hit)))
        if not hit:
            raise Exception('No level "{0}". Levels: {1}'.format(n, ', '.join(l.Name for l in levels)))
        return hit[0]

    out, notes, names = [], [], set()
    rng_re = re.compile(r'\s*(?:\.\.|\bto\b)\s*', re.I)
    for part in re.split(r'[,;|]+', t):
        part = part.strip()
        if not part:
            continue
        ends = rng_re.split(part)
        if len(ends) == 2 and ends[0].strip() and ends[1].strip():
            a, b = find(ends[0]), find(ends[1])
            lo, hi = min(a.Elevation, b.Elevation), max(a.Elevation, b.Elevation)
            picked = [l for l in levels if lo - eps <= l.Elevation <= hi + eps]
        else:
            picked = [find(part)]
        for l in picked:
            if l.Elevation <= src.Elevation + eps:
                note = 'level {0} is not above {1} - ignored'.format(l.Name, src.Name)
                if note not in notes:
                    notes.append(note)
            elif l.Name not in names:
                names.add(l.Name)
                out.append(l)
    out.sort(key=lambda l: l.Elevation)
    return out, notes


def name_matches(name, text):
    """wall type name filter: 'EXTERNAL' / 'EXTERNAL, 300' (any) / '!INTERNAL' (exclude).  blank = all."""
    t = str(text or '').strip()
    if not t:
        return True
    n = str(name or '').upper()
    inc, exc = [], []
    for p in re.split(r'[,;|]+', t):
        p = p.strip()
        if not p:
            continue
        if p.startswith('!'):
            if p[1:].strip():
                exc.append(p[1:].strip().upper())
        else:
            inc.append(p.upper())
    if any(x in n for x in exc):
        return False
    return (not inc) or any(x in n for x in inc)


def make_tag(src_name, src_id, tgt_name):
    return '{0}{1}|{2}|{3}'.format(TAG, src_name, src_id, tgt_name)


def parse_tag(text):
    """-> (src level, src id, target level) or None"""
    s = str(text or '')
    if not s.startswith(TAG):
        return None
    parts = s[len(TAG):].split('|')
    if len(parts) < 3:
        return None
    try:
        return parts[0], int(parts[1]), parts[2]
    except Exception:
        return None


def plan_target(items, existing, tgt_name, rerun):
    """items: dicts with id, key, host (source id of the host or None).  existing: {(src id, target name): [new ids]}.
    rerun SKIP = leave what is already copied, REPLACE = delete the old copy and copy again.
    -> dict(copy=[items], rehost=[items], skip=[(item, reason)], replace=[items])"""
    skip, replace, cand = [], [], []
    for it in items:
        if existing.get((it['id'], tgt_name)):
            if str(rerun).upper() == 'REPLACE':
                cand.append(it)
            else:
                skip.append((it, 'already copied by an earlier run'))
        else:
            cand.append(it)
    cand_ids = set(i['id'] for i in cand)
    copy, rehost = [], []
    for it in cand:
        h = it.get('host')
        if h is None or h in cand_ids:
            copy.append(it)
        elif it['key'] in ('DOORS', 'WINDOWS') and existing.get((h, tgt_name)) and it.get('host_key') in ('WALLS', 'FACADE'):
            rehost.append(it)
        else:
            skip.append((it, 'host {0} not copied (tick it / check the type filter)'.format(
                LABEL.get(it.get('host_key'), 'element').lower())))
    # REPLACE: an old copy is only deleted when the element really gets copied again
    for it in copy + rehost:
        if existing.get((it['id'], tgt_name)):
            replace.append(it)
    return {'copy': copy, 'rehost': rehost, 'skip': skip, 'replace': replace}


def _xyd(a, b, dz, use_z):
    dx, dy = b[0] - a[0], b[1] - a[1]
    dzz = (b[2] - (a[2] + dz)) if use_z else 0.0
    return math.sqrt(dx * dx + dy * dy + dzz * dzz)


def match_pairs(src_list, new_list, dz, tol=0.5):
    """src_list / new_list: dicts with cat, type, pt (x, y, z).  Pairs one-to-one, nearest first, in 3 stages:
    1 same category + type at (x, y, z + dz)   2 same category + type, x y only (some families report a Location z that
    ignores the offset, e.g. columns)   3 same category, x y only (type changed by Revit).
    Stacked source elements at the same x y are paired one by one.  -> {index in src_list: index in new_list}"""
    out, used = {}, set()
    for same_type, use_z in ((True, True), (True, False), (False, False)):
        cands = []
        for i, sdict in enumerate(src_list):
            if i in out:
                continue
            for j, n in enumerate(new_list):
                if j in used or sdict['cat'] != n['cat'] or (same_type and sdict['type'] != n['type']):
                    continue
                d = _xyd(sdict['pt'], n['pt'], dz, use_z)
                if d <= tol:
                    cands.append((d, i, j))
        cands.sort()
        for d, i, j in cands:
            if i in out or j in used:
                continue
            out[i] = j
            used.add(j)
    return out


def why_unmatched(s, new_list, dz):
    """text for a source element that found no partner among the new elements"""
    same = [n for n in new_list if n['cat'] == s['cat']]
    if not new_list:
        return 'Revit returned no new elements'
    if not same:
        return 'none of the {0} new elements is in its category'.format(len(new_list))
    best = min(same, key=lambda n: _xyd(s['pt'], n['pt'], dz, False))
    return 'nearest new element of its category is {0:.0f} mm away in plan, {1:.0f} mm in height, {2}'.format(
        _xyd(s['pt'], best['pt'], dz, False) * 304.8, abs(best['pt'][2] - (s['pt'][2] + dz)) * 304.8,
        'same type' if best['type'] == s['type'] else 'different type')


def pair_existing(src_list, exist_list, dz, tol_xy=0.05, tol_z=0.5):
    """untagged elements already standing where a copy would go (same category + type, x y within 15 mm, base height
    within 150 mm).  one-to-one.  -> {index in src_list: index in exist_list}"""
    cands = []
    for i, sdict in enumerate(src_list):
        for j, n in enumerate(exist_list):
            if sdict['cat'] != n['cat'] or sdict['type'] != n['type']:
                continue
            d = _xyd(sdict['pt'], n['pt'], dz, False)
            if d > tol_xy:
                continue
            if sdict.get('minz') is not None and n.get('minz') is not None and abs(n['minz'] - (sdict['minz'] + dz)) > tol_z:
                continue
            cands.append((d, i, j))
    cands.sort()
    out, used = {}, set()
    for d, i, j in cands:
        if i in out or j in used:
            continue
        out[i] = j
        used.add(j)
    return out


def shift_level(levels, lvl, shift):
    """level 'shift' places above/below lvl in the sorted list, or None"""
    if lvl is None:
        return None
    idx = None
    for k, l in enumerate(levels):
        if idv(l.Id) == idv(lvl.Id):
            idx = k
    if idx is None or idx + shift < 0 or idx + shift >= len(levels):
        return None
    return levels[idx + shift]


class Report(object):
    """counts per target level and category"""

    def __init__(self):
        self.t = {}
        self.order = []

    def _c(self, tgt, key):
        if tgt not in self.t:
            self.t[tgt] = {}
            self.order.append(tgt)
        d = self.t[tgt]
        if key not in d:
            d[key] = {'copied': 0, 'rehost': 0, 'replaced': 0, 'skip': {}, 'fail': [], 'notes': []}
        return d[key]

    def copied(self, tgt, key, n=1):
        self._c(tgt, key)['copied'] += n

    def rehosted(self, tgt, key, n=1):
        self._c(tgt, key)['rehost'] += n

    def replaced(self, tgt, key, n=1):
        self._c(tgt, key)['replaced'] += n

    def skipped(self, tgt, key, why, n=1):
        d = self._c(tgt, key)['skip']
        d[why] = d.get(why, 0) + n

    def note(self, tgt, key, text):
        n = self._c(tgt, key)['notes']
        if text not in n:
            n.append(text)

    def failed(self, tgt, key, msg):
        self._c(tgt, key)['fail'].append(msg)

    def lines(self, verb):
        out = []
        for tgt in self.order:
            out.append('{0}:'.format(tgt))
            for k in ALL_KEYS:
                c = self.t[tgt].get(k)
                if not c:
                    continue
                bits = []
                if c['copied']:
                    bits.append('{0} {1}'.format(c['copied'], verb))
                if c['rehost']:
                    bits.append('{0} of them put on the host wall copy of an earlier run'.format(c['rehost']))
                if c['replaced']:
                    bits.append('{0} old copies replaced'.format(c['replaced']))
                for why, n in sorted(c['skip'].items()):
                    bits.append('{0} skipped ({1})'.format(n, why))
                if c['fail']:
                    bits.append('{0} FAILED'.format(len(c['fail'])))
                if not bits and not c['notes']:
                    bits.append('nothing to copy')
                out.append('  {0}: {1}'.format(LABEL[k], ', '.join(bits)))
                for nt in c['notes'][:3]:
                    out.append('     note: ' + nt)
                for f in c['fail'][:4]:
                    out.append('     FAILED: ' + f)
                if len(c['fail']) > 4:
                    out.append('     ... {0} more failures'.format(len(c['fail']) - 4))
        return out


# ===================================================================== Revit helpers
def tname_of(o):
    try:
        return o.GetType().Name
    except Exception:
        return type(o).__name__


def idv(eid):
    try:
        return eid.Value
    except Exception:
        return eid.IntegerValue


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


def type_name(doc, e):
    try:
        te = doc.GetElement(e.GetTypeId())
        if te is not None:
            n = ename(te)
            if n:
                return n
            return Element.Name.GetValue(te)
    except Exception:
        pass
    return ''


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


def P(e, name):
    bip = getattr(BuiltInParameter, name, None)
    if bip is None:
        return None
    try:
        return e.get_Parameter(bip)
    except Exception:
        return None


def get_id(e, name):
    p = P(e, name)
    if p is None:
        return None
    try:
        return p.AsElementId()
    except Exception:
        return None


def get_dbl(e, name):
    p = P(e, name)
    if p is None:
        return None
    try:
        return p.AsDouble()
    except Exception:
        return None


def set_p(e, name, value):
    p = P(e, name)
    if p is None:
        return False
    try:
        if p.IsReadOnly:
            return False
        return bool(p.Set(value))
    except Exception:
        return False


def valid_id(i):
    return i is not None and idv(i) > 0


def level_id_of(e):
    for n in LEVEL_BIPS:
        i = get_id(e, n)
        if valid_id(i):
            return i
    try:
        i = e.LevelId
        if valid_id(i):
            return i
    except Exception:
        pass
    return None


def ref_point(e):
    try:
        loc = e.Location
        if loc is not None:
            n = tname_of(loc)
            if n == 'LocationPoint':
                p = loc.Point
                return (p.X, p.Y, p.Z)
            if n == 'LocationCurve':
                c = loc.Curve
                a, b = c.GetEndPoint(0), c.GetEndPoint(1)
                return ((a.X + b.X) / 2.0, (a.Y + b.Y) / 2.0, (a.Z + b.Z) / 2.0)
    except Exception:
        pass
    try:
        bb = e.get_BoundingBox(None)
        if bb is not None:
            return ((bb.Min.X + bb.Max.X) / 2.0, (bb.Min.Y + bb.Max.Y) / 2.0, (bb.Min.Z + bb.Max.Z) / 2.0)
    except Exception:
        pass
    return (0.0, 0.0, 0.0)


def min_z(e):
    try:
        bb = e.get_BoundingBox(None)
        if bb is not None:
            return bb.Min.Z
    except Exception:
        pass
    return None


def comments_of(e):
    p = P(e, 'ALL_MODEL_INSTANCE_COMMENTS')
    try:
        return (p.AsString() or '') if p is not None else ''
    except Exception:
        return ''


_CAT = {}


def cat_map():
    if not _CAT:
        for key, label, names, on in CATS:
            for n in names:
                bic = getattr(BuiltInCategory, n, None)
                if bic is not None and key != 'FACADE':
                    _CAT[int(bic)] = key
    return _CAT


def key_of(e):
    """category key of an element, None if it is not one we handle"""
    try:
        cat = e.Category
        if cat is None:
            return None
        k = cat_map().get(idv(cat.Id))
    except Exception:
        return None
    if k == 'WALLS':
        try:
            if e.CurtainGrid is not None:
                return 'FACADE'
        except Exception:
            pass
        try:
            if e.IsStackedWallMember:
                return None
        except Exception:
            pass
    return k


def host_of(doc, e):
    """-> (host source id, host key) of a hosted element, (None, None) when it has no element host"""
    h = None
    try:
        h = e.Host
    except Exception:
        h = None
    if h is None:
        try:
            hid = e.HostId
            if valid_id(hid):
                h = doc.GetElement(hid)
        except Exception:
            h = None
    if h is None:
        return None, None
    k = key_of(h)
    if k is None or k not in HOST_KEYS:
        return None, None
    return idv(h.Id), k


def snapshot(doc, e, key, levels):
    d = {'id': idv(e.Id), 'eid': e.Id, 'el': e, 'key': key, 'type': idv(e.GetTypeId()), 'tname': type_name(doc, e),
         'pt': ref_point(e), 'minz': min_z(e), 'cat': idv(e.Category.Id), 'host': None, 'host_key': None}
    if key in ('DOORS', 'WINDOWS', 'RAILINGS', 'GENERIC'):
        d['host'], d['host_key'] = host_of(doc, e)
    byid = dict((idv(l.Id), l) for l in levels)
    sp = {}
    if key in ('WALLS', 'FACADE'):
        bl = get_id(e, 'WALL_BASE_CONSTRAINT')
        tl = get_id(e, 'WALL_HEIGHT_TYPE')
        sp['base'] = byid.get(idv(bl)) if valid_id(bl) else None
        sp['top'] = byid.get(idv(tl)) if valid_id(tl) else None
        sp['boff'] = get_dbl(e, 'WALL_BASE_OFFSET') or 0.0
        sp['toff'] = get_dbl(e, 'WALL_TOP_OFFSET') or 0.0
        if sp['top'] is not None and sp['base'] is not None:
            sp['h'] = (sp['top'].Elevation + sp['toff']) - (sp['base'].Elevation + sp['boff'])
        else:
            sp['h'] = get_dbl(e, 'WALL_USER_HEIGHT_PARAM')
    elif key in RELEVEL:
        bl_n, bo_n, tl_n, to_n = RELEVEL[key]
        bl = get_id(e, bl_n)
        sp['base'] = byid.get(idv(bl)) if valid_id(bl) else None
        sp['boff'] = get_dbl(e, bo_n) if bo_n else None
        if tl_n:
            tl = get_id(e, tl_n)
            sp['top'] = byid.get(idv(tl)) if valid_id(tl) else None
            sp['toff'] = get_dbl(e, to_n) or 0.0
    d['spec'] = sp
    return d


def collect_sources(doc, uidoc, view, src, levels, cats_on, name_filter):
    """-> (items to copy, not-ticked counts, skipped-source notes, used selection?)"""
    sel = []
    if uidoc is not None:
        try:
            sel = [doc.GetElement(i) for i in uidoc.Selection.GetElementIds()]
        except Exception:
            sel = []
    sel = [e for e in sel if e is not None]
    used_sel = len(sel) > 0
    if used_sel:
        pool = sel
    else:
        bics = List[BuiltInCategory]()
        for key, label, names, on in CATS:
            for n in names:
                b = getattr(BuiltInCategory, n, None)
                if b is not None and b not in list(bics):
                    bics.Add(b)
        pool = list(FilteredElementCollector(doc).WherePasses(ElementMulticategoryFilter(bics)).WhereElementIsNotElementType())
    items, not_on, notes = [], {}, {}
    for e in pool:
        k = key_of(e)
        if k is None:
            continue
        if not used_sel:
            lid = level_id_of(e)
            if lid is None or idv(lid) != idv(src.Id):
                continue
        if k not in cats_on:
            not_on[k] = not_on.get(k, 0) + 1
            continue
        if comments_of(e).startswith(TAG):
            notes['is a B23 copy - never copied again'] = notes.get('is a B23 copy - never copied again', 0) + 1
            continue
        try:
            if valid_id(e.GroupId):
                notes['inside a group - copy the group instead'] = notes.get('inside a group - copy the group instead', 0) + 1
                continue
        except Exception:
            pass
        if k in ('WALLS', 'FACADE') and not name_matches(type_name(doc, e), name_filter):
            notes['wall type name filter'] = notes.get('wall type name filter', 0) + 1
            continue
        if k == 'ROOMS':
            try:
                if e.Location is None or e.Area <= 0:
                    notes['room not placed / not enclosed'] = notes.get('room not placed / not enclosed', 0) + 1
                    continue
            except Exception:
                continue
        items.append(snapshot(doc, e, k, levels))
    return items, not_on, notes, used_sel


def untagged_columns(doc):
    out = []
    bics = List[BuiltInCategory]()
    for n in ('OST_StructuralColumns', 'OST_Columns'):
        b = getattr(BuiltInCategory, n, None)
        if b is not None:
            bics.Add(b)
    for e in FilteredElementCollector(doc).WherePasses(ElementMulticategoryFilter(bics)).WhereElementIsNotElementType():
        if comments_of(e).startswith(TAG):
            continue
        try:
            out.append({'el': e, 'cat': idv(e.Category.Id), 'type': idv(e.GetTypeId()), 'pt': ref_point(e), 'minz': min_z(e)})
        except Exception:
            pass
    return out


def existing_copies(doc):
    """{(source id, target level name): [element ids]} for every B23 copy in the model"""
    bics = List[BuiltInCategory]()
    for key, label, names, on in CATS:
        for n in names:
            b = getattr(BuiltInCategory, n, None)
            if b is not None and b not in list(bics):
                bics.Add(b)
    ex = {}
    for e in FilteredElementCollector(doc).WherePasses(ElementMulticategoryFilter(bics)).WhereElementIsNotElementType():
        t = parse_tag(comments_of(e))
        if t is None:
            continue
        ex.setdefault((t[1], t[2]), []).append(e.Id)
    return ex


try:
    class _Cap(IFailuresPreprocessor):
        __namespace__ = 'B23_COPY'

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


def new_tx(doc, name):
    t = Transaction(doc, name)
    if _Cap is not None:
        try:
            o = t.GetFailureHandlingOptions()
            o.SetFailuresPreprocessor(_Cap())
            t.SetFailureHandlingOptions(o)
        except Exception:
            pass
    return t


def committed(status):
    try:
        return status == TransactionStatus.Committed or int(status) == int(TransactionStatus.Committed)
    except Exception:
        return 'ommitted' in str(status)


def ids_list(ids):
    lst = List[ElementId]()
    for i in ids:
        lst.Add(i)
    return lst


def level_params(ne, d, src, tgt, levels, dz, wall_mode):
    """move the copy's base / top level to the new level (offsets kept).  returns list of notes."""
    notes = []
    key, sp = d['key'], d['spec']
    shift = None
    for k, l in enumerate(levels):
        if idv(l.Id) == idv(src.Id):
            si = k
        if idv(l.Id) == idv(tgt.Id):
            ti = k
    shift = ti - si
    base = sp.get('base')
    base_t = shift_level(levels, base, shift) if base is not None else None
    if key in ('WALLS', 'FACADE'):
        if base_t is None or sp.get('h') is None:
            return notes
        h = sp['h']
        top_t = shift_level(levels, sp.get('top'), shift) if (wall_mode == 'NEXT' and sp.get('top') is not None) else None
        set_p(ne, 'WALL_HEIGHT_TYPE', ElementId.InvalidElementId)
        set_p(ne, 'WALL_USER_HEIGHT_PARAM', h)
        if set_p(ne, 'WALL_BASE_CONSTRAINT', base_t.Id):
            set_p(ne, 'WALL_BASE_OFFSET', sp['boff'])
        if top_t is not None:
            if not (set_p(ne, 'WALL_HEIGHT_TYPE', top_t.Id) and set_p(ne, 'WALL_TOP_OFFSET', sp['toff'])):
                notes.append('top constraint not set (kept as height)')
        elif wall_mode == 'NEXT' and sp.get('top') is not None:
            notes.append('no level above the target for the top constraint - kept the source height')
        return notes
    if key not in RELEVEL or base_t is None:
        return notes
    bl_n, bo_n, tl_n, to_n = RELEVEL[key]
    top = sp.get('top')
    if tl_n and top is not None:
        top_t = shift_level(levels, top, shift) if wall_mode == 'NEXT' else None
        if top_t is not None:
            set_p(ne, tl_n, top_t.Id)
            set_p(ne, to_n, sp.get('toff') or 0.0)
        else:
            set_p(ne, tl_n, base_t.Id)
            set_p(ne, to_n, (top.Elevation + (sp.get('toff') or 0.0) + dz) - base_t.Elevation)
    if set_p(ne, bl_n, base_t.Id):
        if bo_n and sp.get('boff') is not None:
            set_p(ne, bo_n, sp['boff'])
    else:
        notes.append('level column not changed (Revit does not allow it) - elevation is right')
    return notes


def set_tag(ne, text):
    return set_p(ne, 'ALL_MODEL_INSTANCE_COMMENTS', text)


def copy_ids(doc, ids, dz):
    """-> list of new ElementIds"""
    res = ElementTransformUtils.CopyElements(doc, ids_list(ids), XYZ(0, 0, dz))
    return [i for i in res]


def sub_copy(doc, ids, dz):
    st = SubTransaction(doc)
    st.Start()
    try:
        new = copy_ids(doc, ids, dz)
        st.Commit()
        return new, None
    except Exception as ex:
        try:
            st.RollBack()
        except Exception:
            pass
        return [], (str(ex).splitlines() or ['?'])[0][:160]


def place_copy(doc, d_items, new_ids, src, tgt, levels, dz, wall_mode, rep, newmap, quiet_key=None):
    """match new elements to the source items, tag, move to the new level"""
    news = []
    for i in new_ids:
        ne = doc.GetElement(i)
        if ne is None or ne.Category is None:
            continue
        k = key_of(ne)
        news.append({'cat': idv(ne.Category.Id), 'type': idv(ne.GetTypeId()), 'pt': ref_point(ne), 'el': ne, 'key': k})
    pairs = match_pairs(d_items, news, dz)
    done = []
    for i, j in pairs.items():
        d, n = d_items[i], news[j]
        ne = n['el']
        set_tag(ne, make_tag(src.Name, d['id'], tgt.Name))
        newmap[d['id']] = ne.Id
        done.append((d, ne))
    for i, d in enumerate(d_items):
        if i not in pairs:
            rep.failed(tgt.Name, d['key'], '{0} {1} ({2}): copied but could not be found again, not tagged - {3} (check {4})'.format(
                d['key'].lower(), d['id'], d.get('tname') or 'type ?', why_unmatched(d, news, dz), tgt.Name))
    return done


def fix_levels(doc, done, src, tgt, levels, dz, wall_mode, rep):
    for d, ne in done:
        try:
            for note in level_params(ne, d, src, tgt, levels, dz, wall_mode):
                rep.note(tgt.Name, d['key'], note)
        except Exception as ex:
            log('level_params {0}: {1}'.format(d['id'], ex))
    try:
        doc.Regenerate()
    except Exception:
        pass
    for d, ne in done:
        try:
            if d['minz'] is None:
                continue
            z = min_z(ne)
            if z is None:
                continue
            diff = (d['minz'] + dz) - z
            if abs(diff) > 0.004:
                ElementTransformUtils.MoveElement(doc, ne.Id, XYZ(0, 0, diff))
        except Exception as ex:
            rep.failed(tgt.Name, d['key'], 'element {0}: could not correct the elevation - {1}'.format(
                d['id'], (str(ex).splitlines() or ['?'])[0][:100]))


def rehost_one(doc, d, host_new_id, tgt, dz):
    e = d['el']
    host = doc.GetElement(host_new_id)
    sym = doc.GetElement(e.GetTypeId())
    p = e.Location.Point
    pt = XYZ(p.X, p.Y, p.Z + dz)
    try:
        if not sym.IsActive:
            sym.Activate()
    except Exception:
        pass
    ni = doc.Create.NewFamilyInstance(pt, sym, host, tgt, StructuralType.NonStructural)
    try:
        if e.FacingFlipped != ni.FacingFlipped:
            ni.flipFacing()
        if e.HandFlipped != ni.HandFlipped:
            ni.flipHand()
    except Exception:
        pass
    return ni


def room_copy(doc, d, src, tgt):
    e = d['el']
    p = e.Location.Point
    r = doc.Create.NewRoom(tgt, UV(p.X, p.Y))
    for n in ('ROOM_NAME', 'ROOM_NUMBER'):
        try:
            v = P(e, n).AsString()
            if v:
                set_p(r, n, v)
        except Exception:
            pass
    set_tag(r, make_tag(src.Name, d['id'], tgt.Name))
    return r


# ===================================================================== the run
def run(doc, uidoc, opts):
    """opts: targets (text), cats (keys), name_filter, wall_mode NEXT|HEIGHT, rerun SKIP|REPLACE, make (False = check only)"""
    cats_on = [k for k in opts.get('cats', DEFAULT_ON) if k in ALL_KEYS]
    make = bool(opts.get('make', True))
    wall_mode = 'HEIGHT' if str(opts.get('wall_mode', 'NEXT')).upper().startswith('H') else 'NEXT'
    rerun = 'REPLACE' if str(opts.get('rerun', 'SKIP')).upper().startswith('R') else 'SKIP'
    if not cats_on:
        raise Exception('No category is ticked - tick at least one.')
    view = plan_view(doc, uidoc)
    if view is None:
        raise Exception('Open the floor plan of the level to copy from first.')
    src = view.GenLevel
    levels = levels_of(doc)
    targets, tnotes = parse_levels(opts.get('targets', ''), levels, src)
    if not targets:
        raise Exception('There is no level above {0} to copy to.'.format(src.Name))
    items, not_on, notes, used_sel = collect_sources(doc, uidoc, view, src, levels, cats_on, opts.get('name_filter', ''))
    out = []
    head = 'CHECK ONLY - nothing is changed' if not make else 'COPY'
    out.append('{0}: {1} -> {2}'.format(head, src.Name, ', '.join(l.Name for l in targets)))
    out.append('Source: {0}, {1} element(s) in ticked categories'.format(
        'your selection' if used_sel else 'everything on ' + src.Name, len(items)))
    if used_sel and not items:
        raise Exception('Your selection has nothing in the ticked categories. Clear the selection to copy a whole level.')
    for k, n in sorted(not_on.items()):
        out.append('  not ticked, left alone: {0} {1}'.format(n, LABEL[k]))
    for why, n in sorted(notes.items()):
        out.append('  not copied: {0} ({1})'.format(n, why))
    for n in tnotes:
        out.append('  note: ' + n)
    rep = Report()
    if not items:
        out.append('Nothing to copy on this level in the ticked categories.')
        return out
    existing = existing_copies(doc)
    by_id = dict((d['id'], d) for d in items)
    tg = TransactionGroup(doc, TITLE)
    tg.Start()
    try:
        for tgt in targets:
            dz = tgt.Elevation - src.Elevation
            plan = plan_target(items, existing, tgt.Name, rerun)
            for it, why in plan['skip']:
                rep.skipped(tgt.Name, it['key'], why)
            t = new_tx(doc, 'B23 copy to ' + tgt.Name)
            t.Start()
            try:
                work_target(doc, src, tgt, dz, plan, existing, levels, wall_mode, rep, by_id)
                st = t.Commit()
                if not committed(st):
                    rep.failed(tgt.Name, plan['copy'][0]['key'] if plan['copy'] else 'WALLS',
                               'Revit rejected the changes of this level (all of them were undone)')
            except Exception as ex:
                if t.HasStarted() and not t.HasEnded():
                    t.RollBack()
                rep.failed(tgt.Name, 'WALLS', 'level failed: ' + (str(ex).splitlines() or ['?'])[0][:160])
                log('target {0}: {1}'.format(tgt.Name, ex))
            existing = existing_copies(doc)
    except Exception:
        tg.RollBack()
        raise
    if make:
        tg.Assimilate()
    else:
        tg.RollBack()
    out += rep.lines('copied' if make else 'would be copied')
    if not make:
        out.append('Nothing was changed. Run again with Check only OFF to copy.')
    else:
        out.append('Ctrl+Z undoes this whole run in one step.')
    return out


def work_target(doc, src, tgt, dz, plan, existing, levels, wall_mode, rep, by_id):
    # 1 replace: delete old copies (collect ids first, cascade deletes may remove some already)
    gone = set()
    if plan['replace']:
        old = []
        for it in plan['replace']:
            for i in existing.get((it['id'], tgt.Name), []):
                old.append((it, i))
        for it, i in old:
            if idv(i) in gone or doc.GetElement(i) is None:
                continue
            try:
                res = doc.Delete(i)
                for r in res:
                    gone.add(idv(r))
                rep.replaced(tgt.Name, it['key'])
            except Exception as ex:
                rep.failed(tgt.Name, it['key'], 'old copy of {0} not deleted: {1}'.format(it['id'], str(ex)[:80]))
    copy = plan['copy']
    newmap = {}
    # 1b columns: an untagged identical column already stands there (copy of an earlier run that could not be tagged)
    # -> do not stack another one (the existing one is left alone, not tagged: it may be a real column of that level)
    cols = [d for d in copy if d['key'] == 'COLUMNS']
    if cols:
        pool = untagged_columns(doc)
        hit = pair_existing(cols, pool, dz)
        for i, j in hit.items():
            rep.skipped(tgt.Name, 'COLUMNS', 'an identical column already stands there (untagged) - not doubled')
        if hit:
            gone_ids = set(cols[i]['id'] for i in hit)
            copy = [d for d in copy if d['id'] not in gone_ids]
    plan['copy'] = copy
    plain = [d for d in copy if d['key'] not in ('STAIRS', 'ROOMS') and not (d['key'] == 'RAILINGS' and d.get('host_key') == 'STAIRS')]
    stairs = [d for d in copy if d['key'] == 'STAIRS']
    stair_rails = [d for d in copy if d['key'] == 'RAILINGS' and d.get('host_key') == 'STAIRS']
    rooms = [d for d in copy if d['key'] == 'ROOMS']
    done_all = []
    # 2 one CopyElements for everything that is not a stair / room: doors + windows travel with their host wall
    if plain:
        new, err = sub_copy(doc, [d['eid'] for d in plain], dz)
        if err is None:
            done = place_copy(doc, plain, new, src, tgt, levels, dz, wall_mode, rep, newmap)
            done_all += done
            for d, ne in done:
                rep.copied(tgt.Name, d['key'])
        else:
            rep.note(tgt.Name, 'WALLS', 'group copy refused by Revit (' + err + ') - copied one by one')
            free = [d for d in plain if d.get('host') is None or d['host'] not in by_id]
            hosted = [d for d in plain if d not in free]
            for d in free:
                new1, err1 = sub_copy(doc, [d['eid']], dz)
                if err1:
                    rep.failed(tgt.Name, d['key'], '{0} {1}: {2}'.format(d['key'].lower(), d['id'], err1))
                    continue
                done = place_copy(doc, [d], new1, src, tgt, levels, dz, wall_mode, rep, newmap)
                done_all += done
                rep.copied(tgt.Name, d['key'])
            for d in hosted:      # hosted ones: onto the copy of their host made just now
                hn = newmap.get(d['host'])
                if hn is None or d['key'] not in ('DOORS', 'WINDOWS'):
                    rep.failed(tgt.Name, d['key'], '{0} {1}: host was not copied'.format(d['key'].lower(), d['id']))
                    continue
                plan['rehost'].append(d)
                existing[(d['host'], tgt.Name)] = [hn]
    # 3 stairs one by one (each with its railings), they have their own base / top level
    for d in stairs:
        new1, err1 = sub_copy(doc, [d['eid']], dz)
        if err1:
            rep.failed(tgt.Name, 'STAIRS', 'stair {0}: Revit could not copy it ({1}). Make it with B18 Stairs on {2}'.format(
                d['id'], err1, tgt.Name))
            continue
        rails = [r for r in stair_rails if r['host'] == d['id']]
        done = place_copy(doc, [d] + rails, new1, src, tgt, levels, dz, wall_mode, rep, newmap)
        done_all += done
        for dd, ne in done:
            rep.copied(tgt.Name, dd['key'])
    # railings of stairs that were not copied this run are already reported as skipped by plan_target
    # 4 rooms: new rooms at the same X,Y
    for d in rooms:
        try:
            r = room_copy(doc, d, src, tgt)
            rep.copied(tgt.Name, 'ROOMS')
        except Exception as ex:
            rep.failed(tgt.Name, 'ROOMS', 'room {0}: {1}'.format(d['id'], (str(ex).splitlines() or ['?'])[0][:120]))
    fix_levels(doc, done_all, src, tgt, levels, dz, wall_mode, rep)
    # 5 doors / windows onto copies of their host walls that already exist (earlier run)
    for d in plan['rehost']:
        hid = existing.get((d['host'], tgt.Name))
        hn = newmap.get(d['host']) or (hid[0] if hid else None)
        if hn is None or doc.GetElement(hn) is None:
            rep.failed(tgt.Name, d['key'], '{0} {1}: host wall copy not found'.format(d['key'].lower(), d['id']))
            continue
        try:
            ni = rehost_one(doc, d, hn, tgt, dz)
            set_tag(ni, make_tag(src.Name, d['id'], tgt.Name))
            rep.copied(tgt.Name, d['key'])
            rep.rehosted(tgt.Name, d['key'])
        except Exception as ex:
            rep.failed(tgt.Name, d['key'], '{0} {1}: could not place on the copied wall - {2}'.format(
                d['key'].lower(), d['id'], (str(ex).splitlines() or ['?'])[0][:100]))
