# -*- coding: utf-8 -*-
# =====================================================================
#  B26 FLOOR COPY  -  copy the elements of one floor to other floors   (Revit 2026)   v1
#  Source level -> one or many target levels, UP (floors above) or DOWN (floors below), same X,Y, moved by the
#  level difference (+ optional vertical offset).
#  What travels: all elements, or floors / walls / doors + windows / columns + beams / structural / furniture +
#  fixtures / MEP / stairs + railings / ceilings + roofs / rooms, or only the elements you selected.
#    * doors + windows travel WITH their wall; if only the door is copied and the same wall already stands on the
#      target level, the door is placed on that wall; otherwise it is skipped and reported (never an orphan)
#    * duplicate check: same category + same type at the same place on the target = already there -> skipped
#    * copies are moved onto the target level (base / top level, offsets), then height and level are checked
#    * Check only = does the work, reports it, rolls everything back.  One transaction group = one Ctrl+Z.
#    * nothing is ever deleted and no parameter of the copy is used as a tag (Comments stay as they are)
#  Runs in pyRevit (IronPython 2.7) and Dynamo CPython3.  No XYZ operators, no f-strings.
#  Engine grown from B23 Copy To Levels Above.
# =====================================================================
import math, os, re

try:
    import clr
    clr.AddReference('RevitAPI')
    from Autodesk.Revit.DB import *                           # noqa
    clr.AddReference('System')
    import System
    from System.Collections.Generic import List
    from Autodesk.Revit.DB.Structure import StructuralType
    REVIT = True
except Exception:                                             # plain Python: only the pure logic is usable (tests)
    REVIT = False

LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'B26_floor_copy_log.txt')
TITLE = 'B26 Floor Copy'

# key, label, built-in categories
KEYCATS = [
    ('FLOORS', 'Floors', ['OST_Floors']),
    ('WALLS', 'Walls', ['OST_Walls']),
    ('DOORS', 'Doors', ['OST_Doors']),
    ('WINDOWS', 'Windows', ['OST_Windows']),
    ('COLUMNS', 'Columns (architectural)', ['OST_Columns']),
    ('SCOLUMNS', 'Structural columns', ['OST_StructuralColumns']),
    ('BEAMS', 'Beams', ['OST_StructuralFraming']),
    ('FOUND', 'Foundations', ['OST_StructuralFoundation']),
    ('STRUCT', 'Other structural', ['OST_StructuralTruss', 'OST_StructuralStiffener', 'OST_StructConnections',
                                    'OST_StructuralFramingSystem']),
    ('FURN', 'Furniture and fixtures', ['OST_Furniture', 'OST_FurnitureSystems', 'OST_Casework', 'OST_PlumbingFixtures',
                                        'OST_SpecialityEquipment', 'OST_LightingFixtures', 'OST_ElectricalFixtures',
                                        'OST_Entourage', 'OST_Planting', 'OST_FoodServiceEquipment',
                                        'OST_MedicalEquipment', 'OST_Signage', 'OST_AudioVisualDevices']),
    ('MEP', 'MEP', ['OST_DuctCurves', 'OST_DuctFitting', 'OST_DuctAccessory', 'OST_DuctTerminal', 'OST_FlexDuctCurves',
                    'OST_PipeCurves', 'OST_PipeFitting', 'OST_PipeAccessory', 'OST_FlexPipeCurves',
                    'OST_MechanicalEquipment', 'OST_PlumbingEquipment', 'OST_Sprinklers', 'OST_CableTray',
                    'OST_CableTrayFitting', 'OST_Conduit', 'OST_ConduitFitting', 'OST_ElectricalEquipment',
                    'OST_LightingDevices', 'OST_DataDevices', 'OST_FireAlarmDevices', 'OST_CommunicationDevices',
                    'OST_SecurityDevices', 'OST_NurseCallDevices', 'OST_TelephoneDevices', 'OST_FireProtection',
                    'OST_MechanicalControlDevices']),
    ('STAIRS', 'Stairs', ['OST_Stairs']),
    ('RAILINGS', 'Railings', ['OST_StairsRailing']),
    ('CEILINGS', 'Ceilings', ['OST_Ceilings']),
    ('ROOFS', 'Roofs', ['OST_Roofs']),
    ('ROOMS', 'Rooms', ['OST_Rooms']),
    ('GENERIC', 'Generic models', ['OST_GenericModel']),
    ('GROUPS', 'Model groups', ['OST_IOSModelGroups']),
    ('OTHER', 'Other model elements', []),
]
LABEL = dict((c[0], c[1]) for c in KEYCATS)
ALL_KEYS = [c[0] for c in KEYCATS]

# what the user ticks: option key, label, element keys it switches on (None = special)
OPTIONS = [
    ('ALL', 'All elements', list(ALL_KEYS)),
    ('FLOORS', 'Floors', ['FLOORS']),
    ('WALLS', 'Walls (curtain walls too)', ['WALLS']),
    ('DOORWIN', 'Doors and windows', ['DOORS', 'WINDOWS']),
    ('COLBEAM', 'Columns and beams', ['COLUMNS', 'SCOLUMNS', 'BEAMS']),
    ('STRUCT', 'Structural elements', ['SCOLUMNS', 'BEAMS', 'FOUND', 'STRUCT']),
    ('FURN', 'Furniture and fixtures', ['FURN']),
    ('MEP', 'MEP elements', ['MEP']),
    ('STAIRS', 'Stairs and railings', ['STAIRS', 'RAILINGS']),
    ('CEILROOF', 'Ceilings and roofs', ['CEILINGS', 'ROOFS']),
    ('ROOMS', 'Rooms', ['ROOMS']),
    ('SELECTED', 'Only the elements I selected', None),
]
OPTION_KEYS = [o[0] for o in OPTIONS]
OPTION_LABEL = dict((o[0], o[1]) for o in OPTIONS)

# model categories that never travel on their own (datum, links, parts of other elements ...)
DENY = ['OST_Levels', 'OST_Grids', 'OST_RvtLinks', 'OST_Cameras', 'OST_CLines', 'OST_VolumeOfInterest',
        'OST_ShaftOpening', 'OST_CurtainWallPanels', 'OST_CurtainWallMullions', 'OST_CurtainGrids', 'OST_CurtaSystem',
        'OST_StairsRuns', 'OST_StairsLandings', 'OST_StairsStringerCarriage', 'OST_StairsSupports',
        'OST_RailingTopRail', 'OST_RailingHandRail', 'OST_StairsRailingBaluster', 'OST_RailingSupport',
        'OST_RailingTermination', 'OST_Areas', 'OST_Topography', 'OST_Toposolid', 'OST_Site', 'OST_Parts', 'OST_Lines',
        'OST_ProjectBasePoint', 'OST_SharedBasePoint', 'OST_MEPSpaces', 'OST_HVAC_Zones', 'OST_DuctInsulations',
        'OST_PipeInsulations', 'OST_DuctLinings', 'OST_Rebar', 'OST_AreaRein', 'OST_PathRein', 'OST_FabricAreas',
        'OST_FabricReinforcement', 'OST_Materials', 'OST_ProjectInformation', 'OST_Sheets', 'OST_Views',
        'OST_RoomSeparationLines', 'OST_SketchLines', 'OST_SWallRectOpening', 'OST_FloorOpening', 'OST_RoofOpening',
        'OST_CeilingOpening', 'OST_ArcWallRectOpening', 'OST_DormerOpeningIncomplete', 'OST_Coordination_Model',
        'OST_PointClouds', 'OST_Mass']
DENY_CLASSES = ('ImportInstance', 'RevitLinkInstance', 'Opening', 'SketchPlane', 'Sketch', 'ModelLine', 'ModelArc',
                'ModelCurve', 'ModelNurbSpline', 'ModelEllipse', 'ModelHermiteSpline', 'CurtainGridLine')

# parameters that carry the level of a category: (base level, base offset, top level, top offset)
RELEVEL = {
    'COLUMNS': ('FAMILY_BASE_LEVEL_PARAM', 'FAMILY_BASE_LEVEL_OFFSET_PARAM', 'FAMILY_TOP_LEVEL_PARAM', 'FAMILY_TOP_LEVEL_OFFSET_PARAM'),
    'SCOLUMNS': ('FAMILY_BASE_LEVEL_PARAM', 'FAMILY_BASE_LEVEL_OFFSET_PARAM', 'FAMILY_TOP_LEVEL_PARAM', 'FAMILY_TOP_LEVEL_OFFSET_PARAM'),
    'STAIRS': ('STAIRS_BASE_LEVEL_PARAM', 'STAIRS_BASE_OFFSET', 'STAIRS_TOP_LEVEL_PARAM', 'STAIRS_TOP_OFFSET'),
    'ROOFS': ('ROOF_BASE_LEVEL_PARAM', 'ROOF_LEVEL_OFFSET_PARAM', None, None),
    'FLOORS': ('LEVEL_PARAM', 'FLOOR_HEIGHTABOVELEVEL_PARAM', None, None),
    'CEILINGS': ('LEVEL_PARAM', 'CEILING_HEIGHTABOVELEVEL_PARAM', None, None),
    'BEAMS': ('INSTANCE_REFERENCE_LEVEL_PARAM', None, None, None),
    'DOORS': ('FAMILY_LEVEL_PARAM', 'INSTANCE_SILL_HEIGHT_PARAM', None, None),
    'WINDOWS': ('FAMILY_LEVEL_PARAM', 'INSTANCE_SILL_HEIGHT_PARAM', None, None),
    'GROUPS': ('GROUP_LEVEL', 'GROUP_OFFSET_FROM_LEVEL', None, None),
}
# everything else: the first pair whose level parameter is set on the element
GENERIC_PAIRS = [('FAMILY_LEVEL_PARAM', 'INSTANCE_ELEVATION_PARAM'), ('FAMILY_LEVEL_PARAM', 'INSTANCE_FREE_HOST_OFFSET_PARAM'),
                 ('INSTANCE_SCHEDULE_ONLY_LEVEL_PARAM', 'INSTANCE_FREE_HOST_OFFSET_PARAM'),
                 ('SCHEDULE_LEVEL_PARAM', 'INSTANCE_FREE_HOST_OFFSET_PARAM'), ('RBS_START_LEVEL_PARAM', None),
                 ('LEVEL_PARAM', None)]
LEVEL_BIPS = ['WALL_BASE_CONSTRAINT', 'FAMILY_BASE_LEVEL_PARAM', 'INSTANCE_REFERENCE_LEVEL_PARAM', 'STAIRS_BASE_LEVEL_PARAM',
              'ROOF_BASE_LEVEL_PARAM', 'LEVEL_PARAM', 'FAMILY_LEVEL_PARAM', 'SCHEDULE_LEVEL_PARAM',
              'INSTANCE_SCHEDULE_ONLY_LEVEL_PARAM', 'RBS_START_LEVEL_PARAM', 'GROUP_LEVEL', 'ROOM_LEVEL_ID']
HOST_KEYS = ('WALLS', 'FLOORS', 'ROOFS', 'CEILINGS', 'STAIRS')
DUP_WHY = 'already there (same type at the same place)'


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(str(msg) + '\n')
    except Exception:
        pass


# ===================================================================== pure logic (tested with a fake model)
def keys_for(options):
    """ticked option keys -> (set of element keys, structural walls/floors too?, selection only?)"""
    opts = [str(o).upper() for o in (options or [])]
    keys, struct, selected = set(), False, False
    for o in opts:
        if o == 'SELECTED':
            selected = True
            continue
        for ok, label, ks in OPTIONS:
            if ok == o and ks:
                keys.update(ks)
        if o == 'STRUCT':
            struct = True
    if selected:
        keys = set(ALL_KEYS)
        struct = False
    elif 'ALL' in opts:
        struct = False
    return keys, struct, selected


def find_level(name, levels):
    n = str(name or '').strip()
    hit = [l for l in levels if l.Name.strip().upper() == n.upper()]
    if not hit:
        hit = [l for l in levels if n.upper() in l.Name.upper()]
        if len(hit) > 1:
            raise Exception('"{0}" matches more than one level ({1}) - type the full name.'.format(
                n, ', '.join(l.Name for l in hit)))
    if not hit:
        raise Exception('No level "{0}". Levels: {1}'.format(n, ', '.join(l.Name for l in levels)))
    return hit[0]


def side_levels(levels, src, direction):
    """levels a copy may go to: UP = above the source, DOWN = below, ANY = every other level"""
    eps = 1e-6
    d = str(direction or 'UP').upper()
    if d.startswith('D'):
        return [l for l in levels if l.Elevation < src.Elevation - eps]
    if d.startswith('A'):
        return [l for l in levels if abs(l.Elevation - src.Elevation) > eps]
    return [l for l in levels if l.Elevation > src.Elevation + eps]


def parse_targets(spec, levels, src, direction):
    """spec: list of level names, or text  NEXT | ALL | 'L2, L3' | range 'L2..L5' ('L2 to L5').
    levels: sorted by elevation, objects with Name + Elevation.  -> (targets sorted by elevation, notes)"""
    side = side_levels(levels, src, direction)
    d = str(direction or 'UP').upper()
    word = 'below' if d.startswith('D') else ('other than' if d.startswith('A') else 'above')
    if isinstance(spec, (list, tuple)):
        parts = [str(s).strip() for s in spec if str(s).strip()]
        text = ''
    else:
        text = str(spec or '').strip()
        parts = None
    if parts is None:
        if not text:
            raise Exception('Choose the target level(s): NEXT, ALL, or names like L2, L3, or a range L2..L5.')
        up = text.upper()
        if up in ('ALL', 'ALL ABOVE', 'ALL BELOW', 'ABOVE', 'BELOW'):
            return list(side), []
        if up in ('NEXT', 'NEXT ABOVE', 'NEXT BELOW', 'ONE', '1'):
            if d.startswith('A'):
                raise Exception('NEXT needs a direction (up or down). Name the target level instead.')
            if not side:
                return [], []
            return [min(side, key=lambda l: abs(l.Elevation - src.Elevation))], []
    out, notes, names = [], [], set()
    eps = 1e-6
    side_names = set(l.Name for l in side)
    rng_re = re.compile(r'\s*(?:\.\.|\bto\b)\s*', re.I)
    if parts is None:
        parts = [p.strip() for p in re.split(r'[,;|]+', text) if p.strip()]
        ranged = True
    else:
        ranged = False
    for part in parts:
        ends = rng_re.split(part) if ranged else [part]
        if len(ends) == 2 and ends[0].strip() and ends[1].strip():
            a, b = find_level(ends[0], levels), find_level(ends[1], levels)
            lo, hi = min(a.Elevation, b.Elevation), max(a.Elevation, b.Elevation)
            picked = [l for l in levels if lo - eps <= l.Elevation <= hi + eps]
        else:
            picked = [find_level(part, levels)]
        for l in picked:
            if l.Name not in side_names:
                if abs(l.Elevation - src.Elevation) <= eps:
                    note = 'level {0} is the source level - ignored'.format(l.Name)
                else:
                    note = 'level {0} is not {1} {2} - ignored (change the copy direction)'.format(l.Name, word, src.Name)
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


def plan_target(items, dup, dup_mode):
    """items: dicts with id, key, host (source id of the host or None), host_key.
    dup: {source id: id of the same element already standing on the target}.  dup_mode SKIP | ALLOW.
    -> dict(copy=[bulk items], solo=[items copied one by one], rehost=[doors / windows put on an existing wall],
            skip=[(item, reason)])"""
    allow = str(dup_mode or 'SKIP').upper().startswith('A')
    skip, cand = [], []
    for it in items:
        if (not allow) and it['id'] in dup:
            skip.append((it, DUP_WHY))
        else:
            cand.append(it)
    cand_ids = set(i['id'] for i in cand)
    copy, solo, rehost = [], [], []
    for it in cand:
        h = it.get('host')
        hk = it.get('host_key')
        if h is None or h in cand_ids:
            copy.append(it)
        elif it['key'] in ('DOORS', 'WINDOWS'):
            if h in dup and hk == 'WALLS':
                rehost.append(it)
            else:
                skip.append((it, 'its wall is not copied and is not on the target level (tick Walls)'))
        elif it['key'] == 'RAILINGS' and hk == 'STAIRS':
            skip.append((it, 'its stair is not copied (tick Stairs and railings)'))
        elif hk == 'WALLS':
            solo.append(it)            # wall-hosted fixture without its wall: tried alone, reported if Revit refuses
        else:
            copy.append(it)            # stands on a floor / ceiling / roof: copies fine on its own
    return {'copy': copy, 'solo': solo, 'rehost': rehost, 'skip': skip}


def _xyd(a, b, dz, use_z):
    dx, dy = b[0] - a[0], b[1] - a[1]
    dzz = (b[2] - (a[2] + dz)) if use_z else 0.0
    return math.sqrt(dx * dx + dy * dy + dzz * dzz)


def _cell(v, size):
    return int(math.floor(v / size))


def _grid(lst, size, with_type):
    g = {}
    for j, n in enumerate(lst):
        k = (n['cat'], n['type'] if with_type else 0, _cell(n['pt'][0], size), _cell(n['pt'][1], size))
        g.setdefault(k, []).append(j)
    return g


def _near(grid, s, size, with_type):
    cx, cy = _cell(s['pt'][0], size), _cell(s['pt'][1], size)
    t = s['type'] if with_type else 0
    for ax in (-1, 0, 1):
        for ay in (-1, 0, 1):
            for j in grid.get((s['cat'], t, cx + ax, cy + ay), ()):
                yield j


def match_pairs(src_list, new_list, dz, tol=0.5):
    """src_list / new_list: dicts with cat, type, pt (x, y, z).  Pairs one-to-one, nearest first, in 3 stages:
    1 same category + type at (x, y, z + dz)   2 same category + type, x y only (some families report a Location z that
    ignores the offset, e.g. columns)   3 same category, x y only (type changed by Revit).
    Stacked source elements at the same x y are paired one by one.  -> {index in src_list: index in new_list}"""
    out, used = {}, set()
    g_type = _grid(new_list, tol, True)
    g_cat = _grid(new_list, tol, False)
    for same_type, use_z in ((True, True), (True, False), (False, False)):
        grid = g_type if same_type else g_cat
        cands = []
        for i, sdict in enumerate(src_list):
            if i in out:
                continue
            for j in _near(grid, sdict, tol, same_type):
                if j in used:
                    continue
                d = _xyd(sdict['pt'], new_list[j]['pt'], dz, use_z)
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
        float(_xyd(s['pt'], best['pt'], dz, False) * 304.8), float(abs(best['pt'][2] - (s['pt'][2] + dz)) * 304.8),
        'same type' if best['type'] == s['type'] else 'different type')


def pair_existing(src_list, exist_list, dz, tol_xy=0.05, tol_z=0.5):
    """elements already standing where a copy would go: same category + type, x y within 15 mm, base height within
    150 mm, same length for walls / beams / pipes.  one-to-one.  -> {index in src_list: index in exist_list}"""
    size = 1.0
    grid = _grid(exist_list, size, True)
    cands = []
    for i, sdict in enumerate(src_list):
        for j in _near(grid, sdict, size, True):
            n = exist_list[j]
            d = _xyd(sdict['pt'], n['pt'], dz, False)
            if d > tol_xy:
                continue
            if sdict.get('minz') is not None and n.get('minz') is not None and abs(n['minz'] - (sdict['minz'] + dz)) > tol_z:
                continue
            if sdict.get('len') is not None and n.get('len') is not None and abs(n['len'] - sdict['len']) > tol_xy:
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
    """level 'shift' places above (+) / below (-) lvl in the sorted list, or None"""
    if lvl is None:
        return None
    idx = None
    for k, l in enumerate(levels):
        if idv(l.Id) == idv(lvl.Id):
            idx = k
    if idx is None or idx + shift < 0 or idx + shift >= len(levels):
        return None
    return levels[idx + shift]


def idv(eid):
    try:
        return eid.Value
    except Exception:
        try:
            return eid.IntegerValue
        except Exception:
            return eid


class Report(object):
    """counts per target level and element key"""

    def __init__(self):
        self.t = {}
        self.order = []

    def _c(self, tgt, key):
        if tgt not in self.t:
            self.t[tgt] = {}
            if tgt not in self.order:
                self.order.append(tgt)
        d = self.t[tgt]
        if key not in d:
            d[key] = {'copied': 0, 'rehost': 0, 'skip': {}, 'fail': [], 'notes': []}
        return d[key]

    def copied(self, tgt, key, n=1):
        self._c(tgt, key)['copied'] += n

    def rehosted(self, tgt, key, n=1):
        self._c(tgt, key)['rehost'] += n

    def skipped(self, tgt, key, why, n=1):
        d = self._c(tgt, key)['skip']
        d[why] = d.get(why, 0) + n

    def note(self, tgt, key, text):
        n = self._c(tgt, key)['notes']
        if text not in n:
            n.append(text)

    def failed(self, tgt, key, msg):
        self._c(tgt, key)['fail'].append(msg)

    def totals(self):
        """-> (copied, skipped, failed)"""
        c = s = f = 0
        for tgt in self.order:
            for k, d in self.t[tgt].items():
                c += d['copied']
                s += sum(d['skip'].values())
                f += len(d['fail'])
        return c, s, f

    def lines(self, verb):
        out = []
        for tgt in self.order:
            tc = sum(d['copied'] for d in self.t[tgt].values())
            ts = sum(sum(d['skip'].values()) for d in self.t[tgt].values())
            tf = sum(len(d['fail']) for d in self.t[tgt].values())
            out.append('{0}:  {1} {2}, {3} skipped, {4} failed'.format(tgt, tc, verb, ts, tf))
            for k in ALL_KEYS:
                c = self.t[tgt].get(k)
                if not c:
                    continue
                bits = []
                if c['copied']:
                    bits.append('{0} {1}'.format(c['copied'], verb))
                if c['rehost']:
                    bits.append('{0} of them put on the wall that already stands there'.format(c['rehost']))
                for why, n in sorted(c['skip'].items()):
                    bits.append('{0} skipped ({1})'.format(n, why))
                if c['fail']:
                    bits.append('{0} FAILED'.format(len(c['fail'])))
                if not bits and not c['notes']:
                    continue
                out.append('  {0}: {1}'.format(LABEL[k], ', '.join(bits) if bits else '-'))
                for nt in c['notes'][:4]:
                    out.append('     note: ' + nt)
                for f in c['fail'][:5]:
                    out.append('     FAILED: ' + f)
                if len(c['fail']) > 5:
                    out.append('     ... {0} more failures (see the log)'.format(len(c['fail']) - 5))
        return out


# ===================================================================== Revit helpers
def tname_of(o):
    try:
        return o.GetType().Name
    except Exception:
        return type(o).__name__


def mkid(n):
    try:
        return ElementId(System.Int64(int(n)))
    except Exception:
        return ElementId(int(n))


def same_enum(a, b):
    try:
        if a == b:
            return True
    except Exception:
        pass
    try:
        return int(a) == int(b)
    except Exception:
        return str(a) == str(b)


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
        pass
    try:
        return Element.Name.__get__(e)
    except Exception:
        return ''


def type_name(doc, e):
    try:
        te = doc.GetElement(e.GetTypeId())
        if te is not None:
            return ename(te) or ''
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


def get_int(e, name):
    p = P(e, name)
    if p is None:
        return None
    try:
        return p.AsInteger()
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
    try:
        return i is not None and idv(i) > 0
    except Exception:
        return False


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


def curve_len(e):
    try:
        loc = e.Location
        if loc is not None and tname_of(loc) == 'LocationCurve':
            return loc.Curve.Length
    except Exception:
        pass
    return None


def bbox_of(e):
    try:
        bb = e.get_BoundingBox(None)
        if bb is not None:
            return (bb.Min.X, bb.Min.Y, bb.Min.Z, bb.Max.X, bb.Max.Y, bb.Max.Z)
    except Exception:
        pass
    return None


def min_z(e):
    b = bbox_of(e)
    return b[2] if b is not None else None


_CAT, _DENY = {}, {}


def _bic_id(name):
    bic = getattr(BuiltInCategory, name, None)
    if bic is None:
        return None
    try:
        return idv(ElementId(bic))
    except Exception:
        try:
            return int(bic)
        except Exception:
            return None


def cat_map():
    if not _CAT:
        for key, label, names in KEYCATS:
            for n in names:
                i = _bic_id(n)
                if i is not None:
                    _CAT[i] = key
    return _CAT


def deny_map():
    if not _DENY:
        for n in DENY:
            i = _bic_id(n)
            if i is not None:
                _DENY[i] = n
        _DENY[0] = 'none'
    return _DENY


def key_of(e):
    """element key, None if it never travels on its own"""
    try:
        cat = e.Category
        if cat is None:
            return None
        cid = idv(cat.Id)
    except Exception:
        return None
    cls = tname_of(e)
    if cls in DENY_CLASSES:
        return None
    try:
        if e.ViewSpecific:
            return None
    except Exception:
        pass
    if cls == 'FamilyInstance':
        try:
            if e.SuperComponent is not None:
                return None                      # nested: comes with its parent family
        except Exception:
            pass
    k = cat_map().get(cid)
    if k == 'WALLS':
        try:
            if e.IsStackedWallMember:
                return None
        except Exception:
            pass
    if k is not None:
        return k
    if cid in deny_map():
        return None
    try:
        if not same_enum(cat.CategoryType, CategoryType.Model):
            return None
    except Exception:
        return None
    return 'OTHER'


def is_structural(e, key):
    if key == 'WALLS':
        return get_int(e, 'WALL_STRUCTURAL_SIGNIFICANT') == 1
    if key == 'FLOORS':
        return get_int(e, 'FLOOR_PARAM_IS_STRUCTURAL') == 1
    return False


def host_of(doc, e):
    """-> (host source id, host key) of a hosted element, (None, None) when it has no element host we track"""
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
         'pt': ref_point(e), 'bb': bbox_of(e), 'len': curve_len(e), 'cat': idv(e.Category.Id), 'host': None, 'host_key': None}
    d['minz'] = d['bb'][2] if d['bb'] is not None else None
    cls = tname_of(e)
    if cls == 'FamilyInstance' or key == 'RAILINGS':
        d['host'], d['host_key'] = host_of(doc, e)
    byid = dict((idv(l.Id), l) for l in levels)
    sp = {}
    if key == 'WALLS':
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
    else:
        rl = RELEVEL.get(key)
        if rl is not None and not valid_id(get_id(e, rl[0])):
            rl = None
        if rl is None:
            for ln, on in GENERIC_PAIRS:
                if valid_id(get_id(e, ln)) and (on is None or P(e, on) is not None):
                    rl = (ln, on, None, None)
                    break
        if rl is not None:
            bl_n, bo_n, tl_n, to_n = rl
            sp['rl'] = rl
            bl = get_id(e, bl_n)
            sp['base'] = byid.get(idv(bl)) if valid_id(bl) else None
            sp['boff'] = get_dbl(e, bo_n) if bo_n else None
            if tl_n:
                tl = get_id(e, tl_n)
                sp['top'] = byid.get(idv(tl)) if valid_id(tl) else None
                sp['toff'] = get_dbl(e, to_n) or 0.0
    d['spec'] = sp
    return d


def _bic_list(keys):
    bics = List[BuiltInCategory]()
    seen = set()
    for key, label, names in KEYCATS:
        if key not in keys:
            continue
        for n in names:
            b = getattr(BuiltInCategory, n, None)
            if b is not None and n not in seen:
                seen.add(n)
                bics.Add(b)
    return bics


def collect_sources(doc, src, levels, keys, struct, sel_ids, name_filter):
    """-> (items to copy, {reason: count} of what was left out)"""
    notes = {}

    def note(why):
        notes[why] = notes.get(why, 0) + 1

    used_sel = sel_ids is not None
    if used_sel:
        pool = [doc.GetElement(i) for i in sel_ids]
        pool = [e for e in pool if e is not None]
    else:
        scan = set(keys)
        if struct:
            scan.update(['WALLS', 'FLOORS'])
        if 'OTHER' in scan:
            col = FilteredElementCollector(doc).WhereElementIsNotElementType()
            try:
                col = col.WhereElementIsViewIndependent()
            except Exception:
                pass
        else:
            col = FilteredElementCollector(doc).WherePasses(ElementMulticategoryFilter(_bic_list(scan))).WhereElementIsNotElementType()
        pool = list(col)
    items = []
    sid = idv(src.Id)
    for e in pool:
        k = key_of(e)
        if k is None:
            if used_sel:
                note('cannot be copied on its own (datum, annotation, part of another element)')
            continue
        if not used_sel:
            lid = level_id_of(e)
            if lid is None or idv(lid) != sid:
                continue
            if k not in keys and not (struct and is_structural(e, k)):
                continue
        try:
            if valid_id(e.GroupId):
                note('inside a model group - the group itself is copied with "All elements"')
                continue
        except Exception:
            pass
        if k == 'WALLS' and not name_matches(type_name(doc, e), name_filter):
            note('wall type name filter')
            continue
        if k == 'ROOMS':
            try:
                if e.Location is None or e.Area <= 0:
                    note('room not placed / not enclosed')
                    continue
            except Exception:
                continue
        try:
            items.append(snapshot(doc, e, k, levels))
        except Exception as ex:
            note('could not be read')
            log('snapshot {0}: {1}'.format(idv(e.Id), ex))
    return items, notes


def find_dups(doc, items, dz):
    """{source id: id of an identical element already at the target position}"""
    boxes = [d['bb'] for d in items if d.get('bb') is not None]
    if not boxes:
        return {}
    cats = List[ElementId]()
    seen = set()
    for d in items:
        if d['cat'] not in seen:
            seen.add(d['cat'])
            cats.Add(mkid(d['cat']))
    pad = 1.0
    mn = XYZ(min(b[0] for b in boxes) - pad, min(b[1] for b in boxes) - pad, min(b[2] for b in boxes) + dz - pad)
    mx = XYZ(max(b[3] for b in boxes) + pad, max(b[4] for b in boxes) + pad, max(b[5] for b in boxes) + dz + pad)
    col = (FilteredElementCollector(doc).WherePasses(ElementMulticategoryFilter(cats))
           .WherePasses(BoundingBoxIntersectsFilter(Outline(mn, mx))).WhereElementIsNotElementType())
    own = set(d['id'] for d in items)
    exist = []
    for e in col:
        try:
            i = idv(e.Id)
            if i in own or e.Category is None:
                continue
            b = bbox_of(e)
            exist.append({'id': i, 'cat': idv(e.Category.Id), 'type': idv(e.GetTypeId()), 'pt': ref_point(e),
                          'minz': b[2] if b is not None else None, 'len': curve_len(e)})
        except Exception:
            pass
    pairs = pair_existing(items, exist, dz)
    return dict((items[i]['id'], exist[j]['id']) for i, j in pairs.items())


ERRORS = []

try:
    class _Cap(IFailuresPreprocessor):
        __namespace__ = 'B26_FLOOR_COPY'

        def PreprocessFailures(self, fa):
            for f in fa.GetFailureMessages():
                try:
                    if same_enum(f.GetSeverity(), FailureSeverity.Warning):
                        fa.DeleteWarning(f)
                    else:
                        t = f.GetDescriptionText()
                        if t and t not in ERRORS:
                            ERRORS.append(t)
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
        return same_enum(status, TransactionStatus.Committed)
    except Exception:
        return 'ommitted' in str(status)


def ids_list(ids):
    lst = List[ElementId]()
    for i in ids:
        lst.Add(i)
    return lst


def level_params(ne, d, shift, levels, dz, off, wall_mode):
    """move the copy's base / top level to the new level (offsets kept, + the extra offset).  returns notes."""
    notes = []
    key, sp = d['key'], d['spec']
    base = sp.get('base')
    base_t = shift_level(levels, base, shift) if base is not None else None
    if key == 'WALLS':
        if base_t is None or sp.get('h') is None:
            return notes
        h = sp['h']
        top_t = shift_level(levels, sp.get('top'), shift) if (wall_mode == 'NEXT' and sp.get('top') is not None) else None
        set_p(ne, 'WALL_HEIGHT_TYPE', ElementId.InvalidElementId)
        set_p(ne, 'WALL_USER_HEIGHT_PARAM', h)
        if set_p(ne, 'WALL_BASE_CONSTRAINT', base_t.Id):
            set_p(ne, 'WALL_BASE_OFFSET', sp['boff'] + off)
        if top_t is not None:
            if not (set_p(ne, 'WALL_HEIGHT_TYPE', top_t.Id) and set_p(ne, 'WALL_TOP_OFFSET', sp['toff'] + off)):
                notes.append('top constraint not set (kept as height)')
        elif wall_mode == 'NEXT' and sp.get('top') is not None:
            notes.append('no level beyond the target for the top constraint - kept the source height')
        return notes
    rl = sp.get('rl')
    if rl is None or base_t is None:
        return notes
    bl_n, bo_n, tl_n, to_n = rl
    top = sp.get('top')
    if tl_n and top is not None:
        top_t = shift_level(levels, top, shift) if wall_mode == 'NEXT' else None
        if top_t is not None:
            set_p(ne, tl_n, top_t.Id)
            set_p(ne, to_n, (sp.get('toff') or 0.0) + off)
        else:
            set_p(ne, tl_n, base_t.Id)
            set_p(ne, to_n, (top.Elevation + (sp.get('toff') or 0.0) + dz) - base_t.Elevation)
    if set_p(ne, bl_n, base_t.Id):
        if bo_n and sp.get('boff') is not None:
            set_p(ne, bo_n, sp['boff'] + off)
    return notes


def copy_ids(doc, ids, dz):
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


def place_copy(doc, d_items, new_ids, tgt, dz, rep, newmap):
    """match the new elements to the source items -> [(source item, new element)]"""
    news = []
    for i in new_ids:
        ne = doc.GetElement(i)
        if ne is None or ne.Category is None:
            continue
        news.append({'cat': idv(ne.Category.Id), 'type': idv(ne.GetTypeId()), 'pt': ref_point(ne), 'el': ne})
    pairs = match_pairs(d_items, news, dz)
    done = []
    for i, j in pairs.items():
        d, ne = d_items[i], news[j]['el']
        newmap[d['id']] = ne.Id
        done.append((d, ne))
    for i, d in enumerate(d_items):
        if i not in pairs:
            rep.failed(tgt.Name, d['key'], '{0} {1} ({2}): Revit made no copy that could be found again - {3}'.format(
                LABEL[d['key']].lower(), d['id'], d.get('tname') or 'type ?', why_unmatched(d, news, dz)))
    return done


def fix_levels(doc, done, tgt, shift, levels, dz, off, wall_mode, rep):
    """levels + offsets of the copies, then height check (hosts first), then a count of what sits on the right level"""
    for d, ne in done:
        try:
            for note in level_params(ne, d, shift, levels, dz, off, wall_mode):
                rep.note(tgt.Name, d['key'], note)
        except Exception as ex:
            log('level_params {0}: {1}'.format(d['id'], ex))
    for hosts in (True, False):
        try:
            doc.Regenerate()
        except Exception:
            pass
        for d, ne in done:
            if (d['key'] in HOST_KEYS) != hosts or d['minz'] is None:
                continue
            try:
                z = min_z(ne)
                if z is None:
                    continue
                diff = (d['minz'] + dz) - z
                if abs(diff) > 0.004:
                    ElementTransformUtils.MoveElement(doc, ne.Id, XYZ(0, 0, diff))
            except Exception as ex:
                log('height fix {0}: {1}'.format(d['id'], ex))
    try:
        doc.Regenerate()
    except Exception:
        pass
    bad_z, bad_l = {}, {}
    for d, ne in done:
        try:
            if d['minz'] is not None:
                z = min_z(ne)
                if z is not None and abs((d['minz'] + dz) - z) > 0.02:
                    bad_z[d['key']] = bad_z.get(d['key'], 0) + 1
            base = d['spec'].get('base')
            want = shift_level(levels, base, shift) if base is not None else None
            if want is not None:
                lid = level_id_of(ne)
                if lid is not None and idv(lid) != idv(want.Id):
                    bad_l[d['key']] = bad_l.get(d['key'], 0) + 1
        except Exception:
            pass
    for k, n in bad_z.items():
        rep.note(tgt.Name, k, 'CHECK: {0} copies are not at the expected height'.format(n))
    for k, n in bad_l.items():
        rep.note(tgt.Name, k, '{0} copies keep their old Level name (Revit does not allow a change) - the height is right'.format(n))


def rehost_one(doc, d, host_id, tgt, dz):
    e = d['el']
    host = doc.GetElement(host_id)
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


def room_copy(doc, d, tgt):
    e = d['el']
    p = e.Location.Point
    try:
        old = doc.GetRoomAtPoint(XYZ(p.X, p.Y, tgt.Elevation + 1.0))
    except Exception:
        old = None
    if old is not None:
        return None
    r = doc.Create.NewRoom(tgt, UV(p.X, p.Y))
    for n in ('ROOM_NAME', 'ROOM_DEPARTMENT', 'ROOM_OCCUPANCY'):
        try:
            v = P(e, n).AsString()
            if v:
                set_p(r, n, v)
        except Exception:
            pass
    return r


# ===================================================================== the run
def run(doc, uidoc, opts):
    """opts: source (level name, '' = level of the open plan), direction UP | DOWN | ANY,
    targets (list of level names, or text NEXT / ALL / 'L2, L3' / 'L2..L5'), options (list of OPTION_KEYS),
    offset_mm, dups SKIP | ALLOW, wall_mode NEXT | HEIGHT, name_filter, make (False = check only),
    sel_ids (ElementIds, else the Revit selection)"""
    make = bool(opts.get('make', True))
    wall_mode = 'HEIGHT' if str(opts.get('wall_mode', 'NEXT')).upper().startswith('H') else 'NEXT'
    dup_mode = 'ALLOW' if str(opts.get('dups', 'SKIP')).upper()[:1] in ('A', 'C') else 'SKIP'
    direction = str(opts.get('direction', 'UP')).upper()
    try:
        off = float(opts.get('offset_mm', 0) or 0) / 304.8
    except Exception:
        off = 0.0
    keys, struct, selected = keys_for(opts.get('options') or ['ALL'])
    if not keys:
        raise Exception('Nothing is ticked - tick what should be copied.')
    levels = levels_of(doc)
    sname = str(opts.get('source') or '').strip()
    if sname:
        src = find_level(sname, levels)
    else:
        view = plan_view(doc, uidoc)
        if view is None:
            raise Exception('Choose the source level, or open the floor plan of the level to copy from.')
        src = view.GenLevel
    targets, tnotes = parse_targets(opts.get('targets', 'NEXT'), levels, src, direction)
    if not targets:
        raise Exception('No target level. {0}'.format('; '.join(tnotes) if tnotes else
                                                       'There is no level in that direction from {0}.'.format(src.Name)))
    sel_ids = None
    if selected:
        sel_ids = opts.get('sel_ids')
        if sel_ids is None and uidoc is not None:
            try:
                sel_ids = [i for i in uidoc.Selection.GetElementIds()]
            except Exception:
                sel_ids = None
        if not sel_ids:
            raise Exception('"Only the elements I selected" is ticked but nothing is selected in Revit.')
    items, notes = collect_sources(doc, src, levels, keys, struct, sel_ids, opts.get('name_filter', ''))
    out = []
    out.append('{0}: {1} -> {2}'.format('COPY' if make else 'CHECK ONLY - nothing is changed', src.Name,
                                        ', '.join(l.Name for l in targets)))
    what = 'your selection' if selected else ', '.join(OPTION_LABEL[o] for o in OPTION_KEYS
                                                         if o in [str(x).upper() for x in (opts.get('options') or ['ALL'])])
    out.append('Source: {0} - {1} element(s) to copy'.format(what, len(items)))
    if abs(off) > 1e-9:
        out.append('Vertical offset: {0:.0f} mm'.format(float(off * 304.8)))
    for why, n in sorted(notes.items()):
        out.append('  left out: {0} ({1})'.format(n, why))
    for n in tnotes:
        out.append('  note: ' + n)
    if not items:
        out.append('Nothing to copy: no element of the ticked kinds belongs to level {0}.'.format(src.Name))
        out.append('RESULT: 0 copied, 0 skipped, 0 failed')
        return out
    rep = Report()
    by_id = dict((d['id'], d) for d in items)
    si = [k for k, l in enumerate(levels) if idv(l.Id) == idv(src.Id)][0]
    tg = TransactionGroup(doc, TITLE)
    tg.Start()
    try:
        for tgt in targets:
            dz = tgt.Elevation - src.Elevation + off
            ti = [k for k, l in enumerate(levels) if idv(l.Id) == idv(tgt.Id)][0]
            dup = {}
            if dup_mode == 'SKIP':
                try:
                    dup = find_dups(doc, items, dz)
                except Exception as ex:
                    rep.note(tgt.Name, items[0]['key'], 'duplicate check could not run: ' + (str(ex).splitlines() or ['?'])[0][:120])
                    log('find_dups {0}: {1}'.format(tgt.Name, ex))
            plan = plan_target(items, dup, dup_mode)
            for it, why in plan['skip']:
                rep.skipped(tgt.Name, it['key'], why)
            del ERRORS[:]
            t = new_tx(doc, 'B26 copy to ' + tgt.Name)
            t.Start()
            try:
                work_target(doc, tgt, dz, off, ti - si, plan, dup, levels, wall_mode, rep, by_id)
                st = t.Commit()
                if not committed(st):
                    rep.t.pop(tgt.Name, None)
                    rep.failed(tgt.Name, items[0]['key'], 'Revit rejected the changes of this level, nothing was copied to it{0}'.format(
                        ': ' + ' | '.join(ERRORS[:3])[:300] if ERRORS else ''))
            except Exception as ex:
                if t.HasStarted() and not t.HasEnded():
                    t.RollBack()
                rep.t.pop(tgt.Name, None)
                rep.failed(tgt.Name, items[0]['key'], 'level failed, nothing was copied to it: ' + (str(ex).splitlines() or ['?'])[0][:160])
                log('target {0}: {1}'.format(tgt.Name, ex))
    except Exception:
        tg.RollBack()
        raise
    if make:
        tg.Assimilate()
    else:
        tg.RollBack()
    out += rep.lines('copied' if make else 'would be copied')
    c, s, f = rep.totals()
    out.append('RESULT: {0} {1}, {2} skipped, {3} failed'.format(c, 'copied' if make else 'would be copied', s, f))
    if not make:
        out.append('Nothing was changed. Press COPY to do it.')
    else:
        out.append('Ctrl+Z undoes this whole run in one step.')
    return out


def work_target(doc, tgt, dz, off, shift, plan, dup, levels, wall_mode, rep, by_id):
    copy = plan['copy']
    newmap = {}
    plain = [d for d in copy if d['key'] not in ('STAIRS', 'ROOMS') and not (d['key'] == 'RAILINGS' and d.get('host_key') == 'STAIRS')]
    stairs = [d for d in copy if d['key'] == 'STAIRS']
    stair_rails = [d for d in copy if d['key'] == 'RAILINGS' and d.get('host_key') == 'STAIRS']
    rooms = [d for d in copy if d['key'] == 'ROOMS']
    done_all = []
    late = []                                   # doors / windows to put on a wall after the bulk copy
    # 1 one CopyElements for everything that is not a stair / room: doors + windows travel with their wall
    if plain:
        new, err = sub_copy(doc, [d['eid'] for d in plain], dz)
        if err is None:
            done = place_copy(doc, plain, new, tgt, dz, rep, newmap)
            done_all += done
            for d, ne in done:
                rep.copied(tgt.Name, d['key'])
        else:
            rep.note(tgt.Name, plain[0]['key'], 'Revit refused the copy in one go (' + err + ') - copied one by one')
            free = [d for d in plain if d.get('host') is None or d['host'] not in by_id or d.get('host_key') != 'WALLS']
            hosted = [d for d in plain if d not in free]
            for d in free:
                new1, err1 = sub_copy(doc, [d['eid']], dz)
                if err1:
                    rep.failed(tgt.Name, d['key'], '{0} {1} ({2}): {3}'.format(LABEL[d['key']].lower(), d['id'], d.get('tname') or '', err1))
                    continue
                done = place_copy(doc, [d], new1, tgt, dz, rep, newmap)
                done_all += done
                for dd, ne in done:
                    rep.copied(tgt.Name, dd['key'])
            came = {}                           # did the wall's own copy bring its doors / windows along?
            if hosted:
                try:
                    doc.Regenerate()
                    came = find_dups(doc, hosted, dz)
                except Exception as ex:
                    log('hosted check: {0}'.format(ex))
            for d in hosted:
                if newmap.get(d['host']) is None:
                    rep.failed(tgt.Name, d['key'], '{0} {1}: its wall could not be copied'.format(LABEL[d['key']].lower(), d['id']))
                elif d['id'] in came:
                    ne = doc.GetElement(mkid(came[d['id']]))
                    if ne is not None:
                        done_all.append((d, ne))
                    rep.copied(tgt.Name, d['key'])
                elif d['key'] in ('DOORS', 'WINDOWS'):
                    late.append(d)
                else:
                    rep.failed(tgt.Name, d['key'], '{0} {1}: did not come along with its wall'.format(LABEL[d['key']].lower(), d['id']))
    # 2 wall-hosted fixtures whose wall is not part of this run: one by one
    for d in plan['solo']:
        new1, err1 = sub_copy(doc, [d['eid']], dz)
        if err1:
            rep.skipped(tgt.Name, d['key'], 'needs its wall - tick Walls too')
            continue
        done = place_copy(doc, [d], new1, tgt, dz, rep, newmap)
        done_all += done
        for dd, ne in done:
            rep.copied(tgt.Name, dd['key'])
    # 3 stairs one by one (each with its railings): they have their own base / top level
    for d in stairs:
        rails = [r for r in stair_rails if r['host'] == d['id']]
        new1, err1 = sub_copy(doc, [d['eid']] + [r['eid'] for r in rails], dz)
        if err1:
            rep.failed(tgt.Name, 'STAIRS', 'stair {0}: Revit could not copy it ({1}). Copy it by hand: Paste > Aligned to Selected Levels'.format(
                d['id'], err1))
            for r in rails:
                rep.skipped(tgt.Name, 'RAILINGS', 'its stair could not be copied')
            continue
        done = place_copy(doc, [d] + rails, new1, tgt, dz, rep, newmap)
        done_all += done
        for dd, ne in done:
            rep.copied(tgt.Name, dd['key'])
    # 4 rooms: new rooms at the same X,Y (name copied, number left to Revit)
    for d in rooms:
        try:
            r = room_copy(doc, d, tgt)
            if r is None:
                rep.skipped(tgt.Name, 'ROOMS', 'a room is already there')
            else:
                rep.copied(tgt.Name, 'ROOMS')
        except Exception as ex:
            rep.failed(tgt.Name, 'ROOMS', 'room {0}: {1}'.format(d['id'], (str(ex).splitlines() or ['?'])[0][:120]))
    if rooms:
        rep.note(tgt.Name, 'ROOMS', 'room names are copied; room numbers are new - renumber them')
    fix_levels(doc, done_all, tgt, shift, levels, dz, off, wall_mode, rep)
    # 5 doors / windows onto the same wall that already stands on the target level
    for d in plan['rehost'] + late:
        hid = newmap.get(d['host'])
        if hid is None and dup.get(d['host']) is not None:
            hid = mkid(dup[d['host']])
        if hid is None or doc.GetElement(hid) is None:
            rep.failed(tgt.Name, d['key'], '{0} {1}: the wall on the target level was not found'.format(LABEL[d['key']].lower(), d['id']))
            continue
        try:
            rehost_one(doc, d, hid, tgt, dz)
            rep.copied(tgt.Name, d['key'])
            rep.rehosted(tgt.Name, d['key'])
        except Exception as ex:
            rep.failed(tgt.Name, d['key'], '{0} {1}: could not be placed on the wall - {2}'.format(
                LABEL[d['key']].lower(), d['id'], (str(ex).splitlines() or ['?'])[0][:100]))
