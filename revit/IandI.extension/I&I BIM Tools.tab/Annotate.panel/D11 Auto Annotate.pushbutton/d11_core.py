# -*- coding: utf-8 -*-
# =====================================================================
#  D11 AUTO ANNOTATE   (Revit 2026)   v1
#  Open plan  -> room tags with AREA, door tags + D1 D2 D3.., window tags + W1 W2.., wall tags (+ wall Type Marks),
#                grid-to-grid chain dimension + overall dimension (top + left of the grids)
#  Section / elevation -> level heads both ends, level-to-level + grid-to-grid dimensions
#  Missing tag family -> loaded from the Revit library, else copied from the Revit default template;
#  a window tag that only shows Type Mark gets an "SD_Window Tag_Mark" made from the door tag.
#  Run again = no second tag / dimension.  Everything is ONE undo (Ctrl+Z).
#  Runs in pyRevit (IronPython 2.7) and Dynamo CPython3.
# =====================================================================
import os, re, math, datetime

import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *                           # noqa
clr.AddReference('System')
from System.Collections.Generic import List

MMF = 1.0 / 304.8
LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'D11_annotate_log.txt')
TITLE = 'D11 Auto Annotate'

DEFAULTS = {
    'rooms': True,            # room tags with name, number, AREA
    'doors': True,            # door tags
    'windows': True,          # window tags
    'walls': True,            # wall tags
    'grids': True,            # grid-to-grid chain + overall dimension
    'levels': True,           # sections / elevations: level heads + level dimensions
    'number': True,           # number doors D1.. and windows W1..
    'renumber': False,        # False = keep marks you typed (only empty / plain Revit numbers get a new number)
    'number_by': 'MARK',      # MARK = every door its own number (Mark);  TYPE = one number per door type (Type Mark)
    'door_prefix': 'D',
    'window_prefix': 'W',
    'wall_prefix': 'WT',      # empty wall Type Marks get WT1, WT2..  ('' = leave wall Type Marks alone)
    'wall_mode': 'ALL',       # ALL = every wall longer than wall_min_mm;  TYPE = one tag per wall type in the view
    'wall_min_mm': 1000,
    'dim_both_sides': False,  # False = grid dims top + left;  True = also bottom + right
    'wall_dims': True,        # outside: chain to both faces of every wall + overall, 4 sides (like a hand-drawn string)
    'room_dims': True,        # inside every room: clear width and length between wall faces
    'make_rooms': True,       # place rooms in closed wall areas of the plan's level that have no room (else nothing to tag)
}

CATS = {   # key: (element category, tag category, file names in the library)
    'rooms': (BuiltInCategory.OST_Rooms, BuiltInCategory.OST_RoomTags, 'room tag'),
    'doors': (BuiltInCategory.OST_Doors, BuiltInCategory.OST_DoorTags, 'door tag'),
    'windows': (BuiltInCategory.OST_Windows, BuiltInCategory.OST_WindowTags, 'window tag'),
    'walls': (BuiltInCategory.OST_Walls, BuiltInCategory.OST_WallTags, 'wall tag'),
}
PLAN_TYPES = ('FloorPlan', 'EngineeringPlan', 'CeilingPlan', 'AreaPlan')
SECTION_TYPES = ('Section', 'Elevation', 'Detail')


# ----------------------------------------------------------------- small helpers
def log(msg):
    try:
        d = os.path.dirname(LOG)
        if not os.path.isdir(d):
            os.makedirs(d)
        with open(LOG, 'a') as f:
            f.write(str(msg) + '\n')
    except Exception:
        pass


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


def cat_val(bic):
    try:
        return int(bic)
    except Exception:
        return idv(ElementId(bic))


def pstr(e, bip):
    try:
        p = e.get_Parameter(bip)
        if p is not None:
            return p.AsString() or ''
    except Exception:
        pass
    return ''


def ename(e):
    for bip in (BuiltInParameter.SYMBOL_NAME_PARAM, BuiltInParameter.ALL_MODEL_TYPE_NAME):
        v = pstr(e, bip)
        if v:
            return v
    try:
        return Element.Name.GetValue(e)
    except Exception:
        try:
            return e.Name
        except Exception:
            return ''


def fname(sym):
    for bip in (BuiltInParameter.SYMBOL_FAMILY_NAME_PARAM, BuiltInParameter.ALL_MODEL_FAMILY_NAME):
        v = pstr(sym, bip)
        if v:
            return v
    try:
        return sym.FamilyName
    except Exception:
        return ''


def full_name(sym):
    return '{0} : {1}'.format(fname(sym), ename(sym))


def vname(v):
    try:
        return v.Name
    except Exception:
        return ename(v)


def vtype_is(view, names):
    try:
        t = view.ViewType
    except Exception:
        return False
    for n in names:
        try:
            if t == getattr(ViewType, n):
                return True
        except Exception:
            pass
    return False


def is_plan(view):
    return vtype_is(view, PLAN_TYPES)


def is_section(view):
    return vtype_is(view, SECTION_TYPES)


def set_type(el, tid):
    try:
        el.ChangeTypeId(tid)
        return True
    except Exception:
        pass
    try:
        p = el.get_Parameter(BuiltInParameter.ELEM_TYPE_PARAM)
        if p is not None and not p.IsReadOnly:
            p.Set(tid)
            return True
    except Exception:
        pass
    return False


def loc_point(e):
    try:
        loc = e.Location
        if loc is not None and tname_of(loc) == 'LocationPoint':
            return loc.Point
    except Exception:
        pass
    try:
        bb = e.get_BoundingBox(None)
        if bb is not None:
            return bb.Min.Add(bb.Max).Multiply(0.5)
    except Exception:
        pass
    return None


def flat(v):
    try:
        x = XYZ(v.X, v.Y, 0.0)
        if x.GetLength() < 1e-9:
            return None
        return x.Normalize()
    except Exception:
        return None


def level_elev(doc, e):
    for getter in (lambda: e.LevelId, lambda: e.Host.LevelId):
        try:
            lv = doc.GetElement(getter())
            if lv is not None and tname_of(lv) == 'Level':
                return lv.Elevation
        except Exception:
            pass
    return 0.0


def in_view(doc, view, bic):
    try:
        return list(FilteredElementCollector(doc, view.Id).OfCategory(bic).WhereElementIsNotElementType().ToElements())
    except Exception:
        return []


def tag_symbols(doc, tagbic):
    res = []
    for s in FilteredElementCollector(doc).OfCategory(tagbic).WhereElementIsElementType().ToElements():
        if tname_of(s) in ('FamilySymbol', 'RoomTagType', 'AreaTagType', 'SpaceTagType'):   # room tags = RoomTagType
            res.append(s)
    return res


def is_metric(doc):
    try:
        return doc.DisplayUnitSystem == DisplayUnit.METRIC
    except Exception:
        return True


def get_settings(s):
    r = dict(DEFAULTS)
    if s:
        r.update(s)
    return r


# ----------------------------------------------------------------- 1. tag families: library, then default template
def library_dirs(doc):
    dirs = []
    try:
        lp = doc.Application.GetLibraryPaths()
        for k in lp.Keys:
            dirs.append(lp[k])
    except Exception:
        pass
    ver = '2026'
    try:
        ver = doc.Application.VersionNumber
    except Exception:
        pass
    dirs.append(r'C:\ProgramData\Autodesk\RVT {0}\Libraries'.format(ver))
    out = []
    for d in dirs:
        if d and os.path.isdir(d) and d not in out:
            out.append(d)
    return out


def find_library_rfa(doc, word):
    """Tag .rfa in the Revit library whose name contains e.g. 'door tag' (metric M_ first for metric projects)."""
    hits = []
    for d in library_dirs(doc):
        for root, _dirs, files in os.walk(d):
            for f in files:
                fl = f.lower()
                if fl.endswith('.rfa') and word in fl:
                    hits.append(os.path.join(root, f))
    if not hits:
        return None
    m = is_metric(doc)

    def score(p):
        b = os.path.basename(p).lower()
        return (0 if b.startswith('m_') == m else 1, 0 if 'annotation' in p.lower() else 1, len(b))
    return sorted(hits, key=score)[0]


def template_paths(doc):
    ver = '2026'
    try:
        ver = doc.Application.VersionNumber
    except Exception:
        pass
    base = r'C:\ProgramData\Autodesk\RVT {0}\Templates'.format(ver)
    met = [r'English\DefaultMetric.rte', r'Default_M_ENU.rte', r'English\Default-Multi-Discipline_Metric.rte',
           r'English\DefaultGBRENU.rte', r'Default_M_ENG.rte']
    imp = [r'English\DefaultUS-Canada.rte', r'Default_I_ENU.rte', r'English-Imperial\DefaultUS-Canada.rte']
    names = met + imp if is_metric(doc) else imp + met
    try:
        dt = doc.Application.DefaultProjectTemplate
        if dt:
            names.insert(0, dt)
    except Exception:
        pass
    out = []
    for n in names:
        p = n if os.path.isabs(n) else os.path.join(base, n)
        if os.path.isfile(p) and p not in out:
            out.append(p)
    return out


_HANDLER = None
try:
    class _UseDestTypes(IDuplicateTypeNamesHandler):
        __namespace__ = 'SD_D11_v1'

        def OnDuplicateTypeNamesFound(self, args):
            return DuplicateTypeAction.UseDestinationTypes
    _HANDLER = _UseDestTypes()
except Exception:
    _HANDLER = None


def copy_from_template(doc, wants, out):
    """wants: list of (key, tagbic, only_area).  Opens the default template in memory (not on screen),
    copies the tag types into this project and closes it again."""
    paths = template_paths(doc)
    if not paths:
        out.append('CHECK no Revit default template found to copy tags from')
        return
    app = doc.Application
    for path in paths:
        tdoc = None
        try:
            tdoc = app.NewProjectDocument(path)
        except Exception as ex:
            log('template {0}: {1}'.format(path, ex))
            continue
        try:
            ids = List[ElementId]()
            got = []
            for key, tagbic, only_area in wants:
                for s in tag_symbols(tdoc, tagbic):
                    if only_area and 'area' not in ename(s).lower():
                        continue
                    ids.Add(s.Id)
                    got.append(full_name(s))
            if ids.Count == 0:
                continue
            t = Transaction(doc, 'D11 load tags from template')
            t.Start()
            try:
                opts = CopyPasteOptions()
                if _HANDLER is not None:
                    opts.SetDuplicateTypeNamesHandler(_HANDLER)
                ElementTransformUtils.CopyElements(tdoc, ids, doc, Transform.Identity, opts)
                t.Commit()
                out.append('LOADED from template {0}: {1}'.format(os.path.basename(path), ', '.join(sorted(set(got)))))
                return
            except Exception as ex:
                if t.HasStarted() and not t.HasEnded():
                    t.RollBack()
                out.append('CHECK copy tags from {0} failed: {1}'.format(os.path.basename(path), ex))
        finally:
            try:
                tdoc.Close(False)
            except Exception:
                pass
    out.append('CHECK the tags could not be copied from a Revit template')


def ensure_tag_families(doc, s, out):
    """'If there is no tag, make it': load the missing tag families (library first, then the default template)."""
    wants = []
    for key in ('rooms', 'doors', 'windows', 'walls'):
        if not s.get(key):
            continue
        _ebic, tagbic, word = CATS[key]
        syms = tag_symbols(doc, tagbic)
        if key == 'rooms' and syms and not any('area' in ename(x).lower() for x in syms):
            wants.append((key, tagbic, True))            # room tag without area -> fetch the area type
            continue
        if syms:
            continue
        rfa = find_library_rfa(doc, word)
        if rfa:
            t = Transaction(doc, 'D11 load ' + word)
            t.Start()
            ok = False
            try:
                ok = doc.LoadFamily(rfa)
                if isinstance(ok, tuple):
                    ok = ok[0]
                t.Commit()
            except Exception as ex:
                t.RollBack()
                log('load {0}: {1}'.format(rfa, ex))
            if ok and tag_symbols(doc, tagbic):
                out.append('LOADED {0} from the library ({1})'.format(word, rfa))
                continue
        wants.append((key, tagbic, False))
    if wants:
        copy_from_template(doc, wants, out)
    for key, tagbic, only_area in wants:
        if not tag_symbols(doc, tagbic):
            out.append('CHECK no {0} family found in the library or the templates - load one (Insert > Load Family)'.format(
                CATS[key][2]))


# ----------------------------------------------------------------- 2. which tag type: does it show Mark or Type Mark?
def tag_point(doc, view, e):
    p = loc_point(e)
    if p is not None:
        return p
    try:
        c = e.Location.Curve
        return c.Evaluate(0.5, True)
    except Exception:
        return XYZ(0, 0, 0)


def new_tag(doc, view, sym, e, pt):
    if not sym.IsActive:
        sym.Activate()
    try:
        return IndependentTag.Create(doc, sym.Id, view.Id, Reference(e), False, TagOrientation.Horizontal, pt)
    except Exception:
        tg = IndependentTag.Create(doc, view.Id, Reference(e), False, TagMode.TM_ADDBY_CATEGORY,
                                   TagOrientation.Horizontal, pt)
        set_type(tg, sym.Id)
        return tg


def probe_label(doc, view, sym, e):
    """'MARK' / 'TYPE' / 'OTHER' - what the tag type shows. Test tag with test values, rolled back."""
    t = Transaction(doc, 'D11 probe')
    t.Start()
    txt = ''
    try:
        pm = e.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)
        if pm is not None and not pm.IsReadOnly:
            pm.Set('ZQM7')
        et = doc.GetElement(e.GetTypeId())
        pt = et.get_Parameter(BuiltInParameter.ALL_MODEL_TYPE_MARK) if et is not None else None
        if pt is not None and not pt.IsReadOnly:
            pt.Set('ZQT7')
        tg = new_tag(doc, view, sym, e, tag_point(doc, view, e))
        doc.Regenerate()
        txt = tg.TagText or ''
    except Exception as ex:
        log('probe {0}: {1}'.format(full_name(sym), ex))
        txt = None
    finally:
        t.RollBack()
    if txt is None:
        return None
    if 'ZQM7' in txt:
        return 'MARK'
    if 'ZQT7' in txt:
        return 'TYPE'
    return 'OTHER'


def first_family_symbols(syms):
    seen, res = set(), []
    for s in syms:
        f = fname(s)
        if f not in seen:
            seen.add(f)
            res.append(s)
    return res


def make_mark_tag(doc, src_sym, target_tagbic, new_name, out):
    """Copy of a tag family that shows Mark (e.g. the door tag), switched to another tag category."""
    path = os.path.join(os.environ.get('TEMP', os.environ.get('TMP', '.')), new_name + '.rfa')
    fdoc = None
    try:
        fdoc = doc.EditFamily(src_sym.Family)
        t = Transaction(fdoc, 'D11 tag category')
        t.Start()
        fdoc.OwnerFamily.FamilyCategory = Category.GetCategory(fdoc, target_tagbic)
        t.Commit()
        so = SaveAsOptions()
        so.OverwriteExistingFile = True
        fdoc.SaveAs(path, so)
    except Exception as ex:
        out.append('CHECK could not make {0}: {1}'.format(new_name, ex))
        return False
    finally:
        try:
            if fdoc is not None:
                fdoc.Close(False)
        except Exception:
            pass
    t = Transaction(doc, 'D11 load ' + new_name)
    t.Start()
    try:
        ok = doc.LoadFamily(path)
        if isinstance(ok, tuple):
            ok = ok[0]
        t.Commit()
    except Exception as ex:
        t.RollBack()
        out.append('CHECK could not load {0}: {1}'.format(new_name, ex))
        return False
    if ok:
        out.append('MADE tag family "{0}" (copy of {1}, shows Mark)'.format(new_name, fname(src_sym)))
    return bool(ok)


def choose_tags(doc, views, s, out):
    """-> {key: (symbol, shows)}  shows = MARK / TYPE / OTHER / None."""
    res = {}
    plan_views = [v for v in views if is_plan(v)]
    want = 'TYPE' if str(s['number_by']).upper().startswith('T') else 'MARK'
    for key in ('rooms', 'doors', 'windows', 'walls'):
        if not s.get(key):
            continue
        ebic, tagbic, word = CATS[key]
        syms = tag_symbols(doc, tagbic)
        if not syms:
            continue
        if key == 'rooms':
            area = [x for x in syms if 'area' in ename(x).lower()]
            res[key] = ((area or syms)[0], 'AREA' if area else 'OTHER')
            if not area:
                out.append('CHECK no room tag type with area - rooms tagged with "{0}" (no area shown)'.format(full_name(syms[0])))
            continue
        sample, sview = None, None
        for v in plan_views:
            els = in_view(doc, v, ebic)
            if els:
                sample, sview = els[0], v
                break
        if sample is None:
            res[key] = (syms[0], None)
            continue
        shows = [(x, probe_label(doc, sview, x, sample)) for x in first_family_symbols(syms)]
        log('{0} tags: {1}'.format(key, [(full_name(x), w) for x, w in shows]))
        target = 'TYPE' if key == 'walls' else want
        pick = next(((x, w) for x, w in shows if w == target), None)
        if pick is None and key == 'windows' and target == 'MARK':
            # the window tag shows Type Mark only -> make one from a tag that shows Mark (the door tag)
            src = None
            door, dview = None, None
            for v in plan_views:
                els = in_view(doc, v, BuiltInCategory.OST_Doors)
                if els:
                    door, dview = els[0], v
                    break
            for d in first_family_symbols(tag_symbols(doc, BuiltInCategory.OST_DoorTags)):
                if door is not None and probe_label(doc, dview, d, door) == 'MARK':
                    src = d
                    break
            if src is not None and make_mark_tag(doc, src, tagbic, 'SD_Window Tag_Mark', out):
                for x in first_family_symbols(tag_symbols(doc, tagbic)):
                    if fname(x) == 'SD_Window Tag_Mark':
                        w = probe_label(doc, sview, x, sample)
                        if w == 'MARK':
                            pick = (x, w)
                        break
        if pick is None:
            pick = shows[0]
        res[key] = pick
    return res


# ----------------------------------------------------------------- 3. numbering D1.. W1..
def sort_key(doc, e):
    p = loc_point(e) or XYZ(0, 0, 0)
    band = 2000 * MMF
    return (round(level_elev(doc, e), 3), -int(math.floor(p.Y / band + 0.5)), round(p.X, 3), idv(e.Id))


def _next_free(used, n):
    while n in used:
        n += 1
    return n


def number_instances(doc, bic, prefix, renumber):
    els = [e for e in FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType().ToElements()
           if tname_of(e) == 'FamilyInstance']
    els.sort(key=lambda e: sort_key(doc, e))
    pat = re.compile(r'^' + re.escape(prefix) + r'(\d+)$', re.I)
    used, todo, kept = set(), [], 0
    for e in els:
        m = pstr(e, BuiltInParameter.ALL_MODEL_MARK).strip()
        if renumber or not m or m.isdigit():
            todo.append(e)
        else:
            kept += 1
            mm = pat.match(m)
            if mm:
                used.add(int(mm.group(1)))
    n, done, failed, first, last = 1, 0, 0, None, None
    for e in todo:
        n = _next_free(used, n)
        val = prefix + str(n)
        try:
            p = e.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)
            if p is None or p.IsReadOnly:
                raise Exception('read only')
            if (p.AsString() or '') != val:
                p.Set(val)
            done += 1
            used.add(n)
            first = first or val
            last = val
            n += 1
        except Exception:
            failed += 1
    return {'total': len(els), 'numbered': done, 'kept': kept, 'failed': failed, 'first': first, 'last': last}


def number_types(doc, bic, prefix, renumber, types=None):
    """One number per TYPE (Type Mark), types sorted by width, height, name."""
    if types is None:
        tids = {}
        for e in FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType().ToElements():
            try:
                tids[idv(e.GetTypeId())] = e.GetTypeId()
            except Exception:
                pass
        types = [doc.GetElement(t) for t in tids.values()]
    types = [t for t in types if t is not None]

    def size(t):
        vals = []
        for bip in (BuiltInParameter.WALL_ATTR_WIDTH_PARAM, BuiltInParameter.DOOR_WIDTH, BuiltInParameter.WINDOW_WIDTH,
                    BuiltInParameter.FAMILY_WIDTH_PARAM, BuiltInParameter.DOOR_HEIGHT, BuiltInParameter.WINDOW_HEIGHT,
                    BuiltInParameter.FAMILY_HEIGHT_PARAM):
            try:
                p = t.get_Parameter(bip)
                if p is not None and p.HasValue:
                    vals.append(round(p.AsDouble(), 4))
            except Exception:
                pass
        return (vals[:2] + [0, 0])[:2] + [fname(t) if tname_of(t) == 'FamilySymbol' else '', ename(t)]
    types.sort(key=size)
    pat = re.compile(r'^' + re.escape(prefix) + r'(\d+)$', re.I)
    used, todo, kept = set(), [], 0
    for t in types:
        m = pstr(t, BuiltInParameter.ALL_MODEL_TYPE_MARK).strip()
        if renumber or not m or m.isdigit():
            todo.append(t)
        else:
            kept += 1
            mm = pat.match(m)
            if mm:
                used.add(int(mm.group(1)))
    n, done, first, last = 1, 0, None, None
    for t in todo:
        n = _next_free(used, n)
        val = prefix + str(n)
        try:
            p = t.get_Parameter(BuiltInParameter.ALL_MODEL_TYPE_MARK)
            if p is not None and not p.IsReadOnly:
                if (p.AsString() or '') != val:
                    p.Set(val)
                done += 1
                used.add(n)
                first = first or val
                last = val
                n += 1
        except Exception:
            pass
    return {'total': len(types), 'numbered': done, 'kept': kept, 'failed': 0, 'first': first, 'last': last}


def num_line(label, r, what):
    if r['numbered'] == 0:
        return '{0}: {1} {2}, all kept ({3} with your own mark)'.format(label, r['total'], what, r['kept'])
    return '{0}: {1} {2} numbered {3}..{4}{5}{6}'.format(
        label, r['numbered'], what, r['first'], r['last'],
        ', {0} kept'.format(r['kept']) if r['kept'] else '',
        ', {0} FAILED (in a group / read only)'.format(r['failed']) if r['failed'] else '')


# ----------------------------------------------------------------- 4. tags in a view
def tagged_ids(doc, view, tagbic):
    want = (cat_val(tagbic), cat_val(BuiltInCategory.OST_MultiCategoryTags))
    res = set()
    for t in FilteredElementCollector(doc, view.Id).OfClass(IndependentTag).ToElements():
        try:
            if t.Category is None or idv(t.Category.Id) not in want:
                continue
        except Exception:
            continue
        ids = []
        try:
            ids = list(t.GetTaggedLocalElementIds())
        except Exception:
            try:
                ids = [t.TaggedLocalElementId]
            except Exception:
                pass
        for i in ids:
            res.add(idv(i))
    return res


def room_point(r):
    """Point inside the room, as close as possible to the middle of its box (not on a wall)."""
    p = loc_point(r)
    try:
        bb = r.get_BoundingBox(None)
        z = (p.Z if p is not None else bb.Min.Z) + 0.5
        cx, cy = (bb.Min.X + bb.Max.X) / 2.0, (bb.Min.Y + bb.Max.Y) / 2.0
        dx, dy = (bb.Max.X - bb.Min.X), (bb.Max.Y - bb.Min.Y)
        best, bd = None, 1e18
        n = 8
        for i in range(n + 1):
            for j in range(n + 1):
                x = bb.Min.X + dx * (0.08 + 0.84 * i / float(n))
                y = bb.Min.Y + dy * (0.08 + 0.84 * j / float(n))
                d = (x - cx) ** 2 + (y - cy) ** 2
                if d < bd and r.IsPointInRoom(XYZ(x, y, z)):
                    # keep clear of walls: all 4 neighbours 600 mm away must be in the room too
                    m = 600 * MMF
                    if all(r.IsPointInRoom(XYZ(x + ox, y + oy, z)) for ox, oy in ((m, 0), (-m, 0), (0, m), (0, -m))):
                        best, bd = XYZ(x, y, z - 0.5), d
        if best is not None:
            return best
    except Exception:
        pass
    return p


def tag_rooms(doc, view, sym, out, fresh=None):
    have = set()
    retyped = 0
    fresh = fresh or set()
    new_auto = 0
    area_ok = sym is not None and 'area' in ename(sym).lower()
    for t in in_view(doc, view, BuiltInCategory.OST_RoomTags):
        for getter in (lambda: t.Room.Id, lambda: t.TaggedLocalRoomId):
            try:
                have.add(idv(getter()))
                break
            except Exception:
                pass
        if idv(t.Id) in fresh:
            new_auto += 1
            continue
        try:   # existing room tag without area -> the area tag type (no second tag)
            tt = doc.GetElement(t.GetTypeId())
            if area_ok and tt is not None and 'area' not in ename(tt).lower():
                if not sym.IsActive:
                    sym.Activate()
                if set_type(t, sym.Id):
                    retyped += 1
        except Exception:
            pass
    made = skip = bad = 0
    for r in in_view(doc, view, BuiltInCategory.OST_Rooms):
        try:
            if r.Area <= 1e-6:
                bad += 1
                continue
        except Exception:
            continue
        if idv(r.Id) in have:
            skip += 1
            continue
        p = room_point(r)
        try:
            tg = doc.Create.NewRoomTag(LinkElementId(r.Id), UV(p.X, p.Y), view.Id)
            if tg is not None and sym is not None:
                if not sym.IsActive:
                    sym.Activate()
                if idv(tg.GetTypeId()) != idv(sym.Id):
                    set_type(tg, sym.Id)
            made += 1
        except Exception as ex:
            bad += 1
            log('room tag {0}: {1}'.format(idv(r.Id), ex))
    made += new_auto
    skip -= new_auto
    out.append('  Rooms: {0} tagged (name, number, area){1}{2}{3}'.format(made, ', {0} already tagged'.format(skip) if skip else '',
                                                     ', {0} tags switched to the AREA type'.format(retyped) if retyped else '',
                                                     ', {0} not placed / not enclosed'.format(bad) if bad else ''))
    return made


def room_at(doc, view, p):
    try:
        z = view.GenLevel.Elevation + 3.0
    except Exception:
        z = p.Z + 3.0
    try:
        return doc.GetRoomAtPoint(XYZ(p.X, p.Y, z))
    except Exception:
        return None


def hosted_side(doc, view, e, p, f, dist, key):
    """Unit vector: doors -> the side the swing is drawn on;  windows -> the outside (side without a room)."""
    neg = f.Negate()
    if key == 'doors':
        try:
            bb = e.get_BoundingBox(view)
            c = bb.Min.Add(bb.Max).Multiply(0.5)
            d = XYZ(c.X - p.X, c.Y - p.Y, 0).DotProduct(f)
            if abs(d) > 0.05:
                return f if d > 0 else neg
        except Exception:
            pass
    ra = room_at(doc, view, p.Add(f.Multiply(dist)))
    rb = room_at(doc, view, p.Add(neg.Multiply(dist)))
    if (ra is None) != (rb is None):
        outside = f if ra is None else neg
        return outside if key == 'windows' else outside.Negate()
    try:
        o = flat(e.Host.Orientation)                   # wall exterior side
        if o is not None:
            return o if key == 'windows' else o.Negate()
    except Exception:
        pass
    return f


def tag_hosted(doc, view, key, sym, out):
    ebic, tagbic, word = CATS[key]
    have = tagged_ids(doc, view, tagbic)
    k = view.Scale * MMF
    made = skip = bad = 0
    for e in in_view(doc, view, ebic):
        if tname_of(e) != 'FamilyInstance':
            continue
        if idv(e.Id) in have:
            skip += 1
            continue
        p = loc_point(e)
        if p is None:
            bad += 1
            continue
        half = 0.0
        try:
            half = e.Host.Width / 2.0
        except Exception:
            pass
        f = None
        try:
            f = flat(e.FacingOrientation)
        except Exception:
            pass
        if f is not None:
            side = hosted_side(doc, view, e, p, f, half + 4.0 * k, key)
            p = p.Add(side.Multiply(half + (5.0 if key == 'doors' else 4.0) * k))
        try:
            new_tag(doc, view, sym, e, p)
            made += 1
        except Exception as ex:
            bad += 1
            log('{0} tag {1}: {2}'.format(key, idv(e.Id), ex))
    out.append('  {0}: {1} tagged{2}{3}'.format(key.capitalize(), made,
                                                ', {0} already tagged'.format(skip) if skip else '',
                                                ', {0} FAILED'.format(bad) if bad else ''))
    return made


def wall_tag_point(doc, w, k, view=None):
    c = w.Location.Curve
    inserts = []
    try:
        for i in w.FindInserts(True, False, False, False):
            p = loc_point(doc.GetElement(i))
            if p is not None:
                inserts.append(p)
    except Exception:
        pass
    best, bestd = 0.5, -1.0
    for t in (0.5, 0.35, 0.65, 0.25, 0.75, 0.15, 0.85):
        p = c.Evaluate(t, True)
        d = min([XYZ(p.X - q.X, p.Y - q.Y, 0).GetLength() for q in inserts]) if inserts else 1e9
        if d > bestd + 1e-6:
            best, bestd = t, d
        if d > 1500 * MMF:
            break
    p = c.Evaluate(best, True)
    try:
        der = c.ComputeDerivatives(best, True).BasisX
        n = flat(XYZ(-der.Y, der.X, 0))
    except Exception:
        n = None
    try:
        o = flat(w.Orientation)
        if n is not None and o is not None and n.DotProduct(o) > 0:
            n = n.Negate()                          # tag on the inner side
    except Exception:
        pass
    if n is not None and view is not None:          # outer wall: tag on the side with the room
        d = w.Width / 2.0 + 3.5 * k
        ra, rb = room_at(doc, view, p.Add(n.Multiply(d))), room_at(doc, view, p.Add(n.Negate().Multiply(d)))
        if ra is None and rb is not None:
            n = n.Negate()
    if n is not None:
        p = p.Add(n.Multiply(w.Width / 2.0 + 3.5 * k))
    return p


def tag_walls(doc, view, sym, s, out):
    ebic, tagbic, word = CATS['walls']
    have = tagged_ids(doc, view, tagbic)
    k = view.Scale * MMF
    minlen = float(s.get('wall_min_mm') or 0) * MMF
    walls = []
    for w in in_view(doc, view, ebic):
        if tname_of(w) != 'Wall':
            continue
        try:
            c = w.Location.Curve
            if c.Length < minlen:
                continue
        except Exception:
            continue
        walls.append(w)
    per_type = str(s.get('wall_mode', 'ALL')).upper().startswith('T')
    if per_type:
        tagged_types = set(idv(w.GetTypeId()) for w in walls if idv(w.Id) in have)
        best = {}
        for w in walls:
            t = idv(w.GetTypeId())
            if t in tagged_types:
                continue
            if t not in best or w.Location.Curve.Length > best[t].Location.Curve.Length:
                best[t] = w
        todo = list(best.values())
        skip = len(tagged_types)
    else:
        todo = [w for w in walls if idv(w.Id) not in have]
        skip = len(walls) - len(todo)
    made = bad = 0
    for w in todo:
        try:
            new_tag(doc, view, sym, w, wall_tag_point(doc, w, k, view))
            made += 1
        except Exception as ex:
            bad += 1
            log('wall tag {0}: {1}'.format(idv(w.Id), ex))
    out.append('  Walls: {0} tagged{1}{2}{3}'.format(made, ' (one per wall type)' if per_type else '',
                                                     ', {0} already tagged'.format(skip) if skip else '',
                                                     ', {0} FAILED'.format(bad) if bad else ''))
    return made


# ----------------------------------------------------------------- 5. grid / level dimensions
def _v2(view):
    return view.Origin, view.RightDirection, view.UpDirection


def _to2(p, O, R, U):
    d = p.Subtract(O)
    return (d.DotProduct(R), d.DotProduct(U))


def _to3(x, y, O, R, U):
    return O.Add(R.Multiply(x)).Add(U.Multiply(y))


def datum_items(doc, view, elems):
    O, R, U = _v2(view)
    res = []
    for d in elems:
        c = None
        try:
            cs = d.GetCurvesInView(DatumExtentType.ViewSpecific, view)
            cs = list(cs) if cs is not None else []        # CPython3 hands IList over as a list
            if cs:
                c = cs[0]
        except Exception:
            pass
        if c is None:
            try:
                c = d.Curve
            except Exception:
                c = None
        if c is None or tname_of(c) != 'Line':
            continue
        a = _to2(c.GetEndPoint(0), O, R, U)
        b = _to2(c.GetEndPoint(1), O, R, U)
        if math.hypot(b[0] - a[0], b[1] - a[1]) < 1e-6:
            continue
        res.append((d, a, b))
    return res


def group_parallel(items):
    groups = []                                   # [ [ux, uy], [(d, a, b)] ]
    for d, a, b in items:
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        ux, uy = dx / L, dy / L
        if abs(uy) > abs(ux):
            if uy < 0:
                ux, uy = -ux, -uy
        elif ux < 0:
            ux, uy = -ux, -uy
        for g in groups:
            if abs(g[0][0] * uy - g[0][1] * ux) < 0.02 and g[0][0] * ux + g[0][1] * uy > 0:
                g[1].append((d, a, b))
                break
        else:
            groups.append([[ux, uy], [(d, a, b)]])
    return groups


def existing_dims(doc, view):
    O, R, U = _v2(view)
    res = []
    for dm in FilteredElementCollector(doc, view.Id).OfClass(Dimension).ToElements():
        if 'Spot' in tname_of(dm):                         # Revit 2021+: LinearDimension, AngularDimension..
            continue
        try:
            ids = set(idv(r.ElementId) for r in dm.References)
        except Exception:
            continue
        pos = None
        try:
            pos = _to2(dm.Origin, O, R, U)                 # single segment
        except Exception:
            try:
                pos = _to2(dm.Segments.get_Item(0).Origin, O, R, U)    # chain: a point on the dimension line
            except Exception:
                try:
                    for sg in dm.Segments:
                        pos = _to2(sg.Origin, O, R, U)
                        break
                except Exception as ex:
                    log('dim {0} position: {1}'.format(idv(dm.Id), ex))
        res.append((dm, ids, pos))
    return res


def dim_ref(d):
    try:
        return Reference(d)
    except Exception:
        return d.GetPlaneReference()


def dimension_group(doc, view, g, both, existing, out, label, bext=None, dtype=None):
    (ux, uy), items = g
    nx, ny = -uy, ux
    rows = []
    for d, a, b in items:
        pos = a[0] * nx + a[1] * ny
        e0, e1 = a[0] * ux + a[1] * uy, b[0] * ux + b[1] * uy
        rows.append((pos, d, min(e0, e1), max(e0, e1)))
    rows.sort(key=lambda r: r[0])
    clean = []
    for r in rows:
        if clean and abs(r[0] - clean[-1][0]) < 1.0 * MMF:
            continue                               # two datums on the same line
        clean.append(r)
    if len(clean) < 2:
        return 0, 0
    O, R, U = _v2(view)
    k = view.Scale * MMF
    vertical = abs(uy) > abs(ux)
    lo = min(r[2] for r in clean)
    hi = max(r[3] for r in clean)
    mid = (lo + hi) / 2.0
    # plan: vertical grids -> top, horizontal grids -> left;  section: grids -> bottom (below level 1), levels -> left
    first = 'lo' if (not vertical or is_section(view)) else 'hi'
    sides = [first]
    if both:
        sides.append('hi' if first == 'lo' else 'lo')
    all_ids = set(idv(r[1].Id) for r in clean)
    chain_ids = set(all_ids)
    over_ids = set([idv(clean[0][1].Id), idv(clean[-1][1].Id)])
    made = skipped = 0
    to_delete = []
    for side in sides:
        sign = -1.0 if side == 'hi' else 1.0
        end = hi if side == 'hi' else lo
        c_at, o_at = end + sign * 14.0 * k, end + sign * 7.0 * k
        if bext is not None:                       # keep grid dims outside the wall dimension strings
            corners = [(bext[0], bext[1]), (bext[0], bext[3]), (bext[2], bext[1]), (bext[2], bext[3])]
            along_b = [x * ux + y * uy for x, y in corners]
            if side == 'hi':
                c_at = max(c_at, max(along_b) + 30.0 * k)
                o_at = c_at + 7.0 * k
            else:
                c_at = min(c_at, min(along_b) - 30.0 * k)
                o_at = c_at - 7.0 * k
        wanted = [('chain', chain_ids, c_at, [r[1] for r in clean])]
        if len(clean) > 2:
            wanted.append(('overall', over_ids, o_at, [clean[0][1], clean[-1][1]]))
        for kind, ids, s_at, datums in wanted:
            found = False
            for dm, dids, pos in existing:
                if pos is None:
                    continue
                along = pos[0] * ux + pos[1] * uy
                on_side = (along > mid) if side == 'hi' else (along <= mid)
                if not on_side:
                    continue
                if dids == ids:
                    found = True
                    if bext is not None and abs(along - s_at) > 2.0 * k:    # our older grid dim -> move it out
                        try:
                            d2 = s_at - along
                            ElementTransformUtils.MoveElement(doc, dm.Id, R.Multiply(ux * d2).Add(U.Multiply(uy * d2)))
                        except Exception:
                            pass
                elif (kind == 'chain' and len(dids) >= 3 and dids < all_ids and abs(along - s_at) < 20.0 * k):
                    to_delete.append(dm)            # older chain from before a grid was added
            if found:
                skipped += 1
                continue
            ra = ReferenceArray()
            for d in datums:
                ra.Append(dim_ref(d))
            n0, n1 = clean[0][0], clean[-1][0]
            p0 = _to3(ux * s_at + nx * n0, uy * s_at + ny * n0, O, R, U)
            p1 = _to3(ux * s_at + nx * n1, uy * s_at + ny * n1, O, R, U)
            try:
                new_dim(doc, view, Line.CreateBound(p0, p1), ra, dtype)
                made += 1
            except Exception as ex:
                out.append('  CHECK {0} {1} dimension failed: {2}'.format(label, kind, ex))
    for dm in to_delete:
        try:
            doc.Delete(dm.Id)
        except Exception:
            pass
    return made, skipped


def dimension_datums(doc, view, s, out):
    items = []
    grids = [g for g in FilteredElementCollector(doc, view.Id).OfClass(Grid).ToElements()]
    items += [('grid', x) for x in datum_items(doc, view, grids)]
    if is_section(view) and s.get('levels'):
        lv = [l for l in FilteredElementCollector(doc, view.Id).OfClass(Level).ToElements()]
        items += [('level', x) for x in datum_items(doc, view, lv)]
    existing = existing_dims(doc, view)
    dtype = user_dim_type(doc, view)
    bext = None
    if is_plan(view) and s.get('wall_dims'):
        segs = wall_segments(doc, view)
        if segs:
            bext = building_ext(segs)
    made = skipped = 0
    for kind in ('grid', 'level'):
        for g in group_parallel([x for k2, x in items if k2 == kind]):
            m, sk = dimension_group(doc, view, g, bool(s.get('dim_both_sides')), existing, out, kind,
                                    bext if kind == 'grid' else None, dtype)
            made += m
            skipped += sk
    ng = len([1 for k2, x in items if k2 == 'grid'])
    nl = len([1 for k2, x in items if k2 == 'level'])
    out.append('  Dimensions: {0} made ({1} grids{2}){3}'.format(
        made, ng, ', {0} levels'.format(nl) if nl else '', ', {0} already there'.format(skipped) if skipped else ''))
    return made


# ----------------------------------------------------------------- 5b. wall + room dimensions (plan)
def new_dim(doc, view, line, ra, dtype=None):
    if dtype is not None:
        try:
            return doc.Create.NewDimension(view, line, ra, dtype)
        except Exception:
            pass
    return doc.Create.NewDimension(view, line, ra)


def user_dim_type(doc, view):
    """The linear dimension type already used in this view (most common), else None = Revit default."""
    count, first = {}, {}
    for dm in FilteredElementCollector(doc, view.Id).OfClass(Dimension).ToElements():
        if tname_of(dm) != 'LinearDimension':
            continue
        try:
            t = idv(dm.GetTypeId())
            count[t] = count.get(t, 0) + 1
            first.setdefault(t, dm.GetTypeId())
        except Exception:
            pass
    if not count:
        return None
    best = max(count.items(), key=lambda kv: kv[1])[0]
    return doc.GetElement(first[best])


def stable(doc, ref):
    try:
        return ref.ConvertToStableRepresentation(doc)
    except Exception:
        return str(idv(ref.ElementId))


def dim_ref_sets(doc, view):
    res = []
    for dm in FilteredElementCollector(doc, view.Id).OfClass(Dimension).ToElements():
        if 'Spot' in tname_of(dm):
            continue
        try:
            res.append(frozenset(stable(doc, r) for r in dm.References))
        except Exception:
            pass
    return res


def outside_dims(doc, view):
    """Linear dims in the view: (number of references, unit direction 2D, a point on the line 2D)."""
    O, R, U = _v2(view)
    res = []
    for dm in FilteredElementCollector(doc, view.Id).OfClass(Dimension).ToElements():
        if tname_of(dm) != 'LinearDimension':
            continue
        try:
            kinds = set(tname_of(doc.GetElement(r.ElementId)) for r in dm.References)
            if kinds and kinds <= set(['Grid', 'Level', 'ReferencePlane']):
                continue                                   # grid / level strings are not wall strings
            n = dm.References.Size
            d3 = dm.Curve.Direction
            d2 = (d3.DotProduct(R), d3.DotProduct(U))
            pts = []                                 # both ends of every segment, along the dimension line
            nseg = 0
            try:
                nseg = dm.NumberOfSegments
            except Exception:
                pass
            if nseg > 1:
                for sg in dm.Segments:
                    v = sg.Value or 0.0
                    pts += [sg.Origin.Subtract(d3.Multiply(v / 2.0)), sg.Origin.Add(d3.Multiply(v / 2.0))]
            else:
                p = dm.Origin
                v = dm.Value or 0.0
                pts = [p.Subtract(d3.Multiply(v / 2.0)), p.Add(d3.Multiply(v / 2.0))]
            if not pts:
                continue
            p2s = [_to2(q, O, R, U) for q in pts]
            res.append((n, d2, p2s))
        except Exception:
            pass
    return res


def wall_faces(doc, view, w):
    """[(ref, (x, y) point in view 2D, (nx, ny) normal)] for the two side faces of a straight wall."""
    O, R, U = _v2(view)
    res = []
    for shell in (ShellLayerType.Exterior, ShellLayerType.Interior):
        try:
            refs = list(HostObjectUtils.GetSideFaces(w, shell))
        except Exception:
            refs = []
        for ref in refs[:1]:
            try:
                f = w.GetGeometryObjectFromReference(ref)
                bb = f.GetBoundingBox()
                uv = UV((bb.Min.U + bb.Max.U) / 2.0, (bb.Min.V + bb.Max.V) / 2.0)
                p = f.Evaluate(uv)
                n = f.ComputeNormal(uv)
                res.append((ref, _to2(p, O, R, U), (n.DotProduct(R), n.DotProduct(U))))
            except Exception as ex:
                log('wall face {0}: {1}'.format(idv(w.Id), ex))
    return res


def wall_segments(doc, view):
    """Straight walls of the plan: dict(w, a, b (view 2D), d (unit dir), wd (width))."""
    O, R, U = _v2(view)
    segs = []
    for w in in_view(doc, view, BuiltInCategory.OST_Walls):
        if tname_of(w) != 'Wall':
            continue
        try:
            c = w.Location.Curve
            if tname_of(c) != 'Line':
                continue
            a, b = _to2(c.GetEndPoint(0), O, R, U), _to2(c.GetEndPoint(1), O, R, U)
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            if L < 1e-6:
                continue
            segs.append({'w': w, 'a': a, 'b': b, 'd': ((b[0] - a[0]) / L, (b[1] - a[1]) / L), 'wd': w.Width})
        except Exception:
            pass
    return segs


def building_ext(segs):
    xs = [p[0] for g in segs for p in (g['a'], g['b'])]
    ys = [p[1] for g in segs for p in (g['a'], g['b'])]
    t = max(g['wd'] for g in segs) / 2.0
    return (min(xs) - t, min(ys) - t, max(xs) + t, max(ys) + t)


def _cross_at(g, m, pos):
    """Where wall g crosses the line coord[m] = pos -> the other coordinate, or None."""
    a, b = g['a'], g['b']
    o = 1 - m
    if (a[m] - pos) * (b[m] - pos) > 0 or abs(b[m] - a[m]) < 1e-9:
        return None
    return a[o] + (pos - a[m]) * (b[o] - a[o]) / (b[m] - a[m])


def wall_dims(doc, view, s, out, dtype=None):
    """Outside strings like a hand-drawn one, on EVERY face of the outline (stepped buildings too):
    chain to both faces of each wall that reaches that face + overall.  A string you drew yourself is kept."""
    segs = wall_segments(doc, view)
    if not segs:
        out.append('  Wall dimensions: no straight walls in this plan')
        return 0
    O, R, U = _v2(view)
    k = view.Scale * MMF
    ext = building_ext(segs)
    wmax = max(g['wd'] for g in segs)
    tol = 1.5 * wmax + 50 * MMF
    step_tol = 2000 * MMF                         # faces closer than 2 m = one face (slanted walls, small recesses)
    have = dim_ref_sets(doc, view)
    drawn = outside_dims(doc, view)
    faces_cache = {}
    made = skipped = strings = 0

    def faces_of(g, m):
        key = idv(g['w'].Id)
        if key not in faces_cache:
            faces_cache[key] = wall_faces(doc, view, g['w'])
        return [(p2[m], ref) for ref, p2, n2 in faces_cache[key] if abs(n2[m]) > 0.996]

    # (side, measured axis m, sign): bottom / top measure x, left / right measure y
    for name, m, sign in (('bottom', 0, -1), ('top', 0, 1), ('left', 1, -1), ('right', 1, 1)):
        o = 1 - m
        square = [g for g in segs if abs(g['d'][m]) <= 0.087]          # walls square to this side
        exposed = []
        for g in square:
            end = max(g['a'][o], g['b'][o]) if sign > 0 else min(g['a'][o], g['b'][o])
            pos = (g['a'][m] + g['b'][m]) / 2.0
            blocked = False
            for q in segs:
                if q is g:
                    continue
                t = _cross_at(q, m, pos)
                if t is not None and sign * (t - end) > tol:
                    blocked = True                  # another wall further out on this side
                    break
            if not blocked:
                exposed.append((end, g))
        # one string per face of the outline: group the exposed walls by how far out they end
        exposed.sort(key=lambda x: -sign * x[0])
        faces_out = []
        for end, g in exposed:
            if faces_out and sign * (faces_out[-1][0] - end) <= step_tol:
                faces_out[-1][1].append(g)
            else:
                faces_out.append([end, [g]])
        for top_end, group in faces_out:
            edge = top_end + sign * wmax / 2.0
            members = list(group)
            # corner walls: the nearest square wall on each end that runs through this face line (closes the step)
            gpos = [(g['a'][m] + g['b'][m]) / 2.0 for g in group]
            lo_p, hi_p = min(gpos), max(gpos)
            left = right = None
            for g in square:
                if g in members:
                    continue
                lo_o, hi_o = min(g['a'][o], g['b'][o]), max(g['a'][o], g['b'][o])
                if not (lo_o - 1e-6 <= edge <= hi_o + 1e-6):
                    continue
                p = (g['a'][m] + g['b'][m]) / 2.0
                if p < lo_p and (left is None or p > left[0]):
                    left = (p, g)
                if p > hi_p and (right is None or p < right[0]):
                    right = (p, g)
            for c in (left, right):
                if c is not None:
                    members.append(c[1])
            rows = []
            for g in members:
                rows += faces_of(g, m)
            rows.sort(key=lambda r: r[0])
            clean = []
            for r in rows:
                if clean and abs(r[0] - clean[-1][0]) < 1.0 * MMF:
                    continue
                clean.append(r)
            if len(clean) < 2:
                continue
            span_lo, span_hi = clean[0][0], clean[-1][0]
            strings += 1
            # strings already drawn outside this face (yours or ours) over the same stretch: keep them
            near = [n for n, d2, p2s in drawn if abs(d2[m]) > 0.996
                    and 0 < sign * (p2s[0][o] - edge) < 60.0 * k
                    and min(q[m] for q in p2s) < span_hi - 0.5 and max(q[m] for q in p2s) > span_lo + 0.5]
            has_chain = any(n >= 3 for n in near)
            has_over = any(n == 2 for n in near)
            for kind, refs, off in (('chain', [r[1] for r in clean], 12.0),
                                    ('overall', [clean[0][1], clean[-1][1]], 19.5)):
                if kind == 'overall' and len(clean) == 2:
                    continue
                if (kind == 'chain' and has_chain) or (kind == 'overall' and has_over):
                    skipped += 1
                    continue
                key = frozenset(stable(doc, r) for r in refs)
                if key in have:
                    skipped += 1
                    continue
                at = edge + sign * off * k
                p0, p1 = [0.0, 0.0], [0.0, 0.0]
                p0[m], p1[m] = span_lo, span_hi
                p0[o] = p1[o] = at
                ra = ReferenceArray()
                for r in refs:
                    ra.Append(r)
                try:
                    new_dim(doc, view, Line.CreateBound(_to3(p0[0], p0[1], O, R, U), _to3(p1[0], p1[1], O, R, U)),
                            ra, dtype)
                    have.append(key)
                    made += 1
                except Exception as ex:
                    out.append('  CHECK wall {0} {1} dimension failed: {2}'.format(name, kind, ex))
    out.append('  Wall dimensions outside: {0} made on {1} faces of the outline (chain + overall){2}'.format(
        made, strings, ', {0} already there'.format(skipped) if skipped else ''))
    return made


def room_dims(doc, view, s, out, dtype=None):
    """Inside every room: clear width and length between the wall faces (where opposite walls are parallel)."""
    O, R, U = _v2(view)
    k = view.Scale * MMF
    have = dim_ref_sets(doc, view)
    opts = SpatialElementBoundaryOptions()
    made = skipped = notsq = 0
    faces_cache = {}
    for r in in_view(doc, view, BuiltInCategory.OST_Rooms):
        try:
            if r.Area <= 1e-6:
                continue
        except Exception:
            continue
        c3 = room_point(r)
        if c3 is None:
            continue
        c = _to2(c3, O, R, U)
        segs = []
        try:
            for loop in r.GetBoundarySegments(opts):
                for sg in loop:
                    w = doc.GetElement(sg.ElementId)
                    if w is None or tname_of(w) != 'Wall':
                        continue
                    cv = sg.GetCurve()
                    a, b = _to2(cv.GetEndPoint(0), O, R, U), _to2(cv.GetEndPoint(1), O, R, U)
                    L = math.hypot(b[0] - a[0], b[1] - a[1])
                    if L > 1e-6:
                        segs.append((w, a, b, ((b[0] - a[0]) / L, (b[1] - a[1]) / L)))
        except Exception as ex:
            log('room boundary {0}: {1}'.format(idv(r.Id), ex))
            continue
        # width (m=0): line just below the room tag;  length (m=1): line just right of the tag
        for m, shift in ((0, -9.0), (1, 12.0)):
            o = 1 - m
            line_o = c[o] + shift * k
            pt = [0.0, 0.0]
            pt[m], pt[o] = c[m], line_o
            q3 = _to3(pt[0], pt[1], O, R, U)
            try:
                if not r.IsPointInRoom(XYZ(q3.X, q3.Y, c3.Z + 0.5)):
                    line_o = c[o]
            except Exception:
                line_o = c[o]
            lo = hi = None
            for w, a, b, d in segs:
                if abs(d[m]) > 0.087:
                    continue
                if (a[o] - line_o) * (b[o] - line_o) > 0:
                    continue
                pos = (a[m] + b[m]) / 2.0
                if pos < c[m] and (lo is None or pos > lo[0]):
                    lo = (pos, w)
                if pos > c[m] and (hi is None or pos < hi[0]):
                    hi = (pos, w)
            if lo is None or hi is None:
                notsq += 1
                continue
            refs = []
            for side_pos, w, want in ((lo[0], lo[1], 1), (hi[0], hi[1], -1)):
                key = idv(w.Id)
                if key not in faces_cache:
                    faces_cache[key] = wall_faces(doc, view, w)
                best = None
                for ref, p2, n2 in faces_cache[key]:
                    if abs(n2[m]) < 0.996:
                        continue
                    dist = abs(p2[m] - side_pos)
                    if want * (p2[m] - side_pos) >= -1.0 * MMF and (best is None or dist < best[0]):
                        best = (dist, ref, p2[m])            # the face towards the room
                if best is None:
                    break
                refs.append((best[2], best[1]))
            if len(refs) < 2 or refs[1][0] - refs[0][0] < 300 * MMF:
                notsq += 1
                continue
            key = frozenset(stable(doc, x[1]) for x in refs)
            if key in have:
                skipped += 1
                continue
            p0, p1 = [0.0, 0.0], [0.0, 0.0]
            p0[m], p1[m] = refs[0][0], refs[1][0]
            p0[o] = p1[o] = line_o
            ra = ReferenceArray()
            ra.Append(refs[0][1])
            ra.Append(refs[1][1])
            try:
                new_dim(doc, view, Line.CreateBound(_to3(p0[0], p0[1], O, R, U), _to3(p1[0], p1[1], O, R, U)), ra, dtype)
                have.append(key)
                made += 1
            except Exception as ex:
                log('room dim {0}: {1}'.format(idv(r.Id), ex))
                notsq += 1
    out.append('  Room size dimensions: {0} made{1}{2}'.format(
        made, ', {0} already there'.format(skipped) if skipped else '',
        ', {0} skipped (slanted / open side)'.format(notsq) if notsq else ''))
    return made


def level_heads(doc, view, out):
    cat = Category.GetCategory(doc, BuiltInCategory.OST_Levels)
    try:
        if view.GetCategoryHidden(cat.Id):
            if view.CanCategoryBeHidden(cat.Id) and (view.ViewTemplateId == ElementId.InvalidElementId):
                view.SetCategoryHidden(cat.Id, False)
                doc.Regenerate()
                out.append('  Levels were hidden in this view - switched on')
            else:
                out.append('  CHECK levels are hidden by the view template "{0}"'.format(
                    vname(doc.GetElement(view.ViewTemplateId))))
    except Exception:
        pass
    n = 0
    lv = [l for l in FilteredElementCollector(doc, view.Id).OfClass(Level).ToElements()]
    for l in lv:
        for end in (DatumEnds.End0, DatumEnds.End1):
            try:
                if not l.IsBubbleVisibleInView(end, view):
                    l.ShowBubbleInView(end, view)
                    n += 1
            except Exception:
                pass
    out.append('  Levels: {0} in view, {1} level heads switched on'.format(len(lv), n))


# ----------------------------------------------------------------- 6. views + main
def resolve_views(doc, uidoc, txt):
    t = (txt or 'CURRENT').strip()
    T = t.upper()
    allv = [v for v in FilteredElementCollector(doc).OfClass(View).ToElements() if not v.IsTemplate]
    if T in ('', 'CURRENT', 'ACTIVE'):
        v = None
        try:
            v = uidoc.ActiveView if uidoc is not None else doc.ActiveView
        except Exception:
            v = doc.ActiveView
        return [v] if v is not None else []
    if T in ('ALL PLANS', 'ALL_PLANS', 'PLANS'):
        return sorted([v for v in allv if vtype_is(v, ('FloorPlan',))], key=vname)
    names = [w.strip().lower() for w in re.split(r'[,;\n]+', t) if w.strip()]
    return [v for v in allv if vname(v).lower() in names]


def make_rooms(doc, view, out, area_sym=None):
    """Rooms in every closed wall area of the plan's level that has none.  Revit tags them itself -> area tag type."""
    try:
        lv = view.GenLevel
        if lv is None:
            return
        before = set(idv(t.Id) for t in in_view(doc, view, BuiltInCategory.OST_RoomTags))
        phase = doc.GetElement(view.get_Parameter(BuiltInParameter.VIEW_PHASE).AsElementId())
        # only closed areas that have NO room yet (NewRooms2 would put a second room in every area)
        topo = doc.get_PlanTopology(lv, phase) if phase is not None else doc.get_PlanTopology(lv)
        n = 0
        for circ in topo.Circuits:
            try:
                if circ.IsRoomLocated:
                    continue
                doc.Create.NewRoom(None, circ)
                n += 1
            except Exception as ex:
                log('new room: {0}'.format(ex))
        doc.Regenerate()
        if area_sym is not None:
            if not area_sym.IsActive:
                area_sym.Activate()
            for t in in_view(doc, view, BuiltInCategory.OST_RoomTags):
                if idv(t.Id) not in before and idv(t.GetTypeId()) != idv(area_sym.Id):
                    set_type(t, area_sym.Id)
        for t in in_view(doc, view, BuiltInCategory.OST_RoomTags):
            if idv(t.Id) in before:
                continue
            try:                                       # new tag -> clear point in the middle of the room
                q, cur = room_point(t.Room), t.Location.Point
                if q is not None:
                    t.Location.Move(XYZ(q.X - cur.X, q.Y - cur.Y, 0))
            except Exception:
                pass
        out.append('  Rooms placed in closed areas: {0}'.format(n))
        return set(idv(t.Id) for t in in_view(doc, view, BuiltInCategory.OST_RoomTags)) - before
    except Exception as ex:
        out.append('  CHECK place rooms: {0}'.format(ex))
    return set()


def run(doc, uidoc, views, settings=None, preview=False):
    """Main entry for the button and the Dynamo graph.  Returns the report lines."""
    s = get_settings(settings)
    head = ['{0}  -  {1}  -  {2}'.format(TITLE, doc.Title, datetime.datetime.now().strftime('%Y-%m-%d %H:%M'))]
    out = []
    views = [v for v in views if v is not None]
    use = [v for v in views if is_plan(v) or is_section(v)]
    for v in views:
        if v not in use:
            out.append('SKIPPED view "{0}" - open a floor plan, section or elevation'.format(vname(v)))
    if not use:
        return head + out + ['FAILED no plan / section / elevation to annotate']
    plans = [v for v in use if is_plan(v)]

    pre = []
    if plans:
        ensure_tag_families(doc, s, pre)
    tags = choose_tags(doc, plans, s, pre) if plans else {}
    want = 'TYPE' if str(s['number_by']).upper().startswith('T') else 'MARK'

    tg = TransactionGroup(doc, TITLE)
    tg.Start()
    try:
        # numbering (whole project, so D1.. runs over all levels)
        num = []
        t = Transaction(doc, 'D11 numbering')
        t.Start()
        try:
            for key, label, pfx in (('doors', 'Doors', s['door_prefix']), ('windows', 'Windows', s['window_prefix'])):
                if not (s.get('number') and s.get(key)):
                    continue
                shows = tags.get(key, (None, None))[1]
                by = want
                if want == 'MARK' and shows == 'TYPE':
                    by = 'TYPE'
                    num.append('CHECK {0} tag shows Type Mark, not Mark - {1} TYPES numbered instead'.format(
                        key[:-1], key[:-1]))
                if by == 'MARK':
                    num.append(num_line(label, number_instances(doc, CATS[key][0], pfx, s['renumber']), key))
                else:
                    num.append(num_line(label + ' (types)', number_types(doc, CATS[key][0], pfx, s['renumber']), 'types'))
            if s.get('walls') and (s.get('wall_prefix') or '').strip() and tags.get('walls', (None, None))[1] == 'TYPE':
                wtypes = {}
                for v in plans:
                    for w in in_view(doc, v, BuiltInCategory.OST_Walls):
                        if tname_of(w) == 'Wall':
                            wtypes[idv(w.GetTypeId())] = doc.GetElement(w.GetTypeId())
                if wtypes:
                    num.append(num_line('Wall types', number_types(doc, BuiltInCategory.OST_Walls, s['wall_prefix'].strip(),
                                                                   s['renumber'], list(wtypes.values())), 'types'))
            t.Commit()
        except Exception as ex:
            t.RollBack()
            num.append('FAILED numbering: {0}'.format(ex))

        made = {'tags': 0, 'dims': 0}
        for v in use:
            vout = ['VIEW "{0}"  ({1}, 1:{2})'.format(vname(v), 'plan' if is_plan(v) else 'section / elevation', v.Scale)]
            t = Transaction(doc, 'D11 annotate ' + vname(v))
            t.Start()
            try:
                if is_plan(v):
                    fresh = set()
                    if s.get('make_rooms') and s.get('rooms'):
                        fresh = make_rooms(doc, v, vout, tags.get('rooms', (None, None))[0])
                        doc.Regenerate()
                    if s.get('rooms') and not in_view(doc, v, BuiltInCategory.OST_Rooms):
                        vout.append('  CHECK Rooms: NO rooms in this plan - nothing to tag. ' + (
                            'No closed wall areas found either (walls must close the room; use Room Separation lines).'
                            if s.get('make_rooms') else 'Switch on "Place rooms" (button: 9 More > 7) or place rooms.'))
                    elif s.get('rooms') and 'rooms' in tags:
                        made['tags'] += tag_rooms(doc, v, tags['rooms'][0], vout, fresh)
                    for key in ('doors', 'windows'):
                        if s.get(key) and key in tags:
                            made['tags'] += tag_hosted(doc, v, key, tags[key][0], vout)
                    if s.get('walls') and 'walls' in tags:
                        made['tags'] += tag_walls(doc, v, tags['walls'][0], s, vout)
                    dtype = user_dim_type(doc, v)
                    if s.get('wall_dims'):
                        made['dims'] += wall_dims(doc, v, s, vout, dtype)
                    if s.get('room_dims'):
                        made['dims'] += room_dims(doc, v, s, vout, dtype)
                    for key in ('rooms', 'doors', 'windows', 'walls'):
                        if s.get(key) and key not in tags:
                            vout.append('  {0}: SKIPPED - no {1} family'.format(key.capitalize(), CATS[key][2]))
                else:
                    if s.get('levels'):
                        level_heads(doc, v, vout)
                if s.get('grids'):
                    made['dims'] += dimension_datums(doc, v, s, vout)
                elif is_section(v) and s.get('levels'):
                    made['dims'] += dimension_levels_only(doc, v, s, vout)
                st = t.Commit()
                if st != TransactionStatus.Committed:
                    vout.append('  FAILED: Revit rolled this view back (a warning was cancelled) - nothing kept here')
            except Exception as ex:
                t.RollBack()
                vout.append('  FAILED: {0}'.format(ex))
                log('view {0}: {1}'.format(vname(v), ex))
            out += vout
        tagline = []
        for key in ('rooms', 'doors', 'windows', 'walls'):
            if key in tags:
                tagline.append('{0} = {1}{2}'.format(key, full_name(tags[key][0]),
                                                     ' (shows {0})'.format(tags[key][1]) if tags[key][1] else ''))
        if preview:
            tg.RollBack()
            head.append('PREVIEW ONLY - nothing kept (RUN = True to annotate)')
        else:
            tg.Assimilate()
        head.append('{0} tags, {1} dimensions made in {2} view(s)'.format(made['tags'], made['dims'], len(use)))
    except Exception:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        raise
    lines = head + [''] + pre + num + [''] + out + ([''] + ['Tag types: '] + ['  ' + x for x in tagline] if tagline else [])
    log('\n=== ' + datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S') + '\n' + '\n'.join(lines))
    return lines


def dimension_levels_only(doc, view, s, out):
    """Sections with grid dims off: only the level-to-level dimensions."""
    lv = [l for l in FilteredElementCollector(doc, view.Id).OfClass(Level).ToElements()]
    existing = existing_dims(doc, view)
    made = skipped = 0
    for g in group_parallel(datum_items(doc, view, lv)):
        m, sk = dimension_group(doc, view, g, bool(s.get('dim_both_sides')), existing, out, 'level')
        made += m
        skipped += sk
    out.append('  Level dimensions: {0} made{1}'.format(made, ', {0} already there'.format(skipped) if skipped else ''))
    return made
