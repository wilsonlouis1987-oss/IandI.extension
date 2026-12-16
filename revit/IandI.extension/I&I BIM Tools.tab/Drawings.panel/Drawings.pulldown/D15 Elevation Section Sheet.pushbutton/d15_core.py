# -*- coding: utf-8 -*-
# =====================================================================
#  D15 ELEVATION SHEET   (Revit 2026)   v1
#  Elevations + sections on the ACTIVE SHEET (or the open elevation / section, or ALL of them):
#   1 SD view template  SD_ELEVATION / SD_SECTION  (made from your own view, so links / worksets stay as you had them):
#     Consistent Colours (material colour + surface hatch), solid grey poche on cut walls / slabs / roofs / columns,
#     depth cueing (elements BEHIND fade to grey), grids + levels on.  Scale, far clip and phase filter stay per view.
#   2 crop to the building (+ room for the dims), crop frame hidden, level + grid lines trimmed to the crop
#   3 level heads both ends, grid bubbles on top, level chain + overall height (left), grid chain + overall width
#     (below), spot elevations on roof / parapet tops, door + window tags and wall MATERIAL tags on the faces
#     you can SEE (ray test through a temporary 3D view)
#   4 AUTO SCALE + FIT: one scale for the sheet, the largest that fits; viewports packed inside the title block
#  Run again = D15's own dims / spots / material notes replaced, no doubles.  Everything is ONE undo (Ctrl+Z).
#  Runs on top of d11_core.py (D11 Auto Annotate) in pyRevit (IronPython 2.7) and Dynamo CPython3.
# =====================================================================
D15_TITLE = 'D15 Elevation Sheet'
D15_LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'D15_elevation_log.txt')
D15_DIM = 'SD_ELEV_DIM'
D15_SPOT = 'SD_ELEV_SPOT'
D15_MTAG = 'SD_ELEV_MATERIAL'
D15_TPL = {'Elevation': 'SD_ELEVATION', 'Section': 'SD_SECTION'}

D15_DEFAULTS = {
    'template': True,        # SD_ELEVATION / SD_SECTION view template on every view
    'colour': True,          # Consistent Colours (False = Hidden Line)
    'poche': True,           # solid grey cut pattern on walls / floors / roofs / columns / beams / stairs
    'depth': True,           # depth cueing: far elements fade to grey
    'crop': True,            # crop to the building + margin, crop frame hidden
    'margin_mm': 18,         # crop margin on PAPER (mm) - the dims sit in it
    'datums': True,          # level + grid lines trimmed to the crop, level heads both ends, grid bubbles on top
    'level_dims': True,      # level-to-level chain + overall height (left)
    'grid_dims': True,       # grid chain + overall width of the walls (below)
    'spots': True,           # spot elevations on roof / parapet tops
    'tags': True,            # door + window tags (visible ones)
    'material_tags': True,   # wall material notes (one per material you can see)
    'fit': True,             # auto scale + fit the viewports on the sheet
    'scales': '20,25,50,75,100,125,150,200,250,300,400,500',
    'max_spots': 5,
}

BUILD_CATS = ['OST_Walls', 'OST_Floors', 'OST_Roofs', 'OST_Windows', 'OST_Doors', 'OST_CurtainWallPanels',
              'OST_CurtainWallMullions', 'OST_Columns', 'OST_StructuralColumns', 'OST_StructuralFraming', 'OST_Stairs',
              'OST_StairsRailing', 'OST_GenericModel', 'OST_StructuralFoundation']
POCHE_CATS = ['OST_Walls', 'OST_Floors', 'OST_Roofs', 'OST_StructuralColumns', 'OST_Columns', 'OST_StructuralFraming',
              'OST_StructuralFoundation', 'OST_Stairs']
FREE_PARAMS = ['VIEW_SCALE_PULLDOWN_METRIC', 'VIEW_SCALE_PULLDOWN_IMPERIAL', 'VIEW_SCALE', 'VIEWER_BOUND_FAR_CLIPPING',
               'VIEWER_BOUND_OFFSET_FAR', 'VIEW_PHASE_FILTER', 'VIEWER_ANNOTATION_CROP_ACTIVE']


def log15(msg):
    try:
        d = os.path.dirname(D15_LOG)
        if not os.path.isdir(d):
            os.makedirs(d)
        with open(D15_LOG, 'a') as f:
            f.write(str(msg) + '\n')
    except Exception:
        pass


def d15_settings(s):
    r = dict(D15_DEFAULTS)
    if s:
        r.update(s)
    return r


def bics(names):
    res = List[BuiltInCategory]()
    for n in names:
        try:
            res.Add(getattr(BuiltInCategory, n))
        except Exception:
            pass
    return res


def cat_of(doc, name):
    try:
        return Category.GetCategory(doc, getattr(BuiltInCategory, name))
    except Exception:
        return None


def same_id(a, b):
    try:
        return idv(a) == idv(b)
    except Exception:
        return False


def is_es(v):
    try:
        return (not v.IsTemplate) and vtype_is(v, ('Section', 'Elevation'))
    except Exception:
        return False


def _q15(self, fa):
    for f in list(fa.GetFailureMessages()):
        try:
            if f.GetSeverity() == FailureSeverity.Warning:
                fa.DeleteWarning(f)
        except Exception:
            pass
    return FailureProcessingResult.Continue


def quiet15(t):
    try:
        import uuid
        Q = type('Q', (IFailuresPreprocessor,), {
            '__namespace__': 'SDTools.D15.r' + uuid.uuid4().hex[:8], 'PreprocessFailures': _q15})
        o = t.GetFailureHandlingOptions()
        o.SetFailuresPreprocessor(Q())
        t.SetFailureHandlingOptions(o)
    except Exception as ex:
        log15('quiet warnings: {0}'.format(ex))


# ----------------------------------------------------------------- which views
def sheet_map(doc):
    """view id -> sheet"""
    res = {}
    for vp in FilteredElementCollector(doc).OfClass(Viewport).ToElements():
        try:
            res[idv(vp.ViewId)] = doc.GetElement(vp.SheetId)
        except Exception:
            pass
    return res


def d15_views(doc, uidoc, scope='CURRENT'):
    """-> [(sheet or None, [elevations / sections])]"""
    T = (scope or 'CURRENT').strip().upper()
    if T in ('ALL', 'ALL ELEVATIONS', 'PROJECT'):
        sm = sheet_map(doc)
        groups, order = {}, []
        for v in FilteredElementCollector(doc).OfClass(ViewSection).ToElements():
            if not is_es(v):
                continue
            sh = sm.get(idv(v.Id))
            key = idv(sh.Id) if sh is not None else 0
            if key not in groups:
                groups[key] = (sh, [])
                order.append(key)
            groups[key][1].append(v)
        order.sort(key=lambda k: (k == 0, groups[k][0].SheetNumber if groups[k][0] is not None else ''))
        return [groups[k] for k in order]
    v = None
    try:
        v = uidoc.ActiveView if uidoc is not None else doc.ActiveView
    except Exception:
        v = doc.ActiveView
    if T not in ('', 'CURRENT', 'ACTIVE', 'SHEET'):
        names = [w.strip().lower() for w in re.split(r'[,;\n]+', scope) if w.strip()]
        sm = sheet_map(doc)
        hit = [x for x in FilteredElementCollector(doc).OfClass(ViewSection).ToElements()
               if is_es(x) and vname(x).lower() in names]
        sheets = [x for x in FilteredElementCollector(doc).OfClass(ViewSheet).ToElements()
                  if x.SheetNumber.lower() in names or vname(x).lower() in names]
        res = [(sh, [doc.GetElement(i) for i in sh.GetAllPlacedViews() if is_es(doc.GetElement(i))]) for sh in sheets]
        for x in hit:
            res.append((sm.get(idv(x.Id)), [x]))
        return [r for r in res if r[1]]
    if v is None:
        return []
    if tname_of(v) == 'ViewSheet':
        vs = [doc.GetElement(i) for i in v.GetAllPlacedViews()]
        vs = [x for x in vs if x is not None and is_es(x)]
        return [(v, vs)] if vs else []
    if is_es(v):
        return [(sheet_map(doc).get(idv(v.Id)), [v])]
    return []


# ----------------------------------------------------------------- 1. view template
def solid_fill(doc):
    for fp in FilteredElementCollector(doc).OfClass(FillPatternElement).ToElements():
        try:
            if fp.GetFillPattern().IsSolidFill:
                return fp.Id
        except Exception:
            pass
    return None


def find_template(doc, name):
    for v in FilteredElementCollector(doc).OfClass(View).ToElements():
        try:
            if v.IsTemplate and vname(v) == name:
                return v
        except Exception:
            pass
    return None


def configure_template(doc, tpl, s, out):
    bad = []
    try:
        tpl.DetailLevel = ViewDetailLevel.Medium
    except Exception as ex:
        bad.append('detail level ({0})'.format(ex))
    try:
        tpl.DisplayStyle = DisplayStyle.FlatColors if s['colour'] else DisplayStyle.HLR
    except Exception as ex:
        bad.append('visual style ({0})'.format(ex))
    if s['depth']:
        try:
            dc = tpl.GetDepthCueing()
            dc.EnableDepthCueing = True
            dc.SetStartEndPercentages(25, 100)
            dc.FadeTo = 35
            tpl.SetDepthCueing(dc)
        except Exception as ex:
            bad.append('depth cueing ({0})'.format(ex))
    for n in ('OST_Grids', 'OST_Levels'):
        c = cat_of(doc, n)
        try:
            if c is not None and tpl.GetCategoryHidden(c.Id):
                tpl.SetCategoryHidden(c.Id, False)
        except Exception as ex:
            bad.append('{0} on ({1})'.format(n[4:], ex))
    sf = solid_fill(doc) if s['poche'] else None
    for n in POCHE_CATS:
        c = cat_of(doc, n)
        if c is None:
            continue
        try:
            ogs = tpl.GetCategoryOverrides(c.Id)
            if sf is not None:
                ogs.SetCutForegroundPatternId(sf)
                ogs.SetCutForegroundPatternColor(Color(110, 110, 110))
                ogs.SetCutForegroundPatternVisible(True)
            elif not s['poche']:
                ogs.SetCutForegroundPatternId(ElementId.InvalidElementId)
            tpl.SetCategoryOverrides(c.Id, ogs)
        except Exception as ex:
            log15('poche {0}: {1}'.format(n, ex))
    try:                                                   # scale / far clip / phase filter stay per view
        want = set()
        for n in FREE_PARAMS:
            try:
                want.add(idv(ElementId(getattr(BuiltInParameter, n))))
            except Exception:
                pass
        ids = list(tpl.GetTemplateParameterIds())
        nc = List[ElementId]()
        for i in ids:
            if idv(i) in want:
                nc.Add(i)
        tpl.SetNonControlledTemplateParameterIds(nc)
    except Exception as ex:
        bad.append('free scale ({0})'.format(ex))
    if bad:
        out.append('  CHECK template {0}: {1}'.format(vname(tpl), '; '.join(bad)))


def ensure_template(doc, view, s, out, cache):
    kind = 'Elevation' if vtype_is(view, ('Elevation',)) else 'Section'
    if kind in cache:
        return cache[kind]
    name = D15_TPL[kind]
    tpl = find_template(doc, name)
    if tpl is None:
        tpl = view.CreateViewTemplate()
        tpl.Name = name
        out.append('Template {0} made from "{1}"'.format(name, vname(view)))
    else:
        out.append('Template {0} updated'.format(name))
    configure_template(doc, tpl, s, out)
    cache[kind] = tpl
    return tpl


# ----------------------------------------------------------------- 2. crop to the building
def content_box(doc, view):
    """building extents in crop coordinates (x0, y0, x1, y1) + the lowest level y."""
    cb = view.CropBox
    Ti = cb.Transform.Inverse
    xs, ys = [], []
    f = ElementMulticategoryFilter(bics(BUILD_CATS))
    for e in FilteredElementCollector(doc, view.Id).WherePasses(f).WhereElementIsNotElementType().ToElements():
        try:
            bb = e.get_BoundingBox(None)
        except Exception:
            bb = None
        if bb is None:
            continue
        if (bb.Max.X - bb.Min.X) > 3000 or (bb.Max.Y - bb.Min.Y) > 3000:      # > ~900 m: broken element
            continue
        for x in (bb.Min.X, bb.Max.X):
            for y in (bb.Min.Y, bb.Max.Y):
                for z in (bb.Min.Z, bb.Max.Z):
                    q = Ti.OfPoint(XYZ(x, y, z))
                    xs.append(q.X)
                    ys.append(q.Y)
    if not xs:
        return None
    return [min(xs), min(ys), max(xs), max(ys)]


def view_levels(doc, view):
    """[(y in crop coords, level)] sorted, one per elevation"""
    cb = view.CropBox
    T = cb.Transform
    Ti = T.Inverse
    res = []
    for l in FilteredElementCollector(doc, view.Id).OfClass(Level).ToElements():
        y = Ti.OfPoint(XYZ(T.Origin.X, T.Origin.Y, l.Elevation)).Y
        if all(abs(y - r[0]) > 3 * MMF for r in res):
            res.append((y, l))
    res.sort(key=lambda r: r[0])
    return res


def crop_view(doc, view, s, info, out):
    cb = view.CropBox
    box = info.get('content')
    if box is None:
        out.append('  CHECK crop: no walls / floors / roofs found in the view - crop left as it was')
        return False
    m = float(s['margin_mm']) * view.Scale * MMF
    x0, y0, x1, y1 = box
    if vtype_is(view, ('Elevation',)):                    # elevation: no foundations below the ground level
        lv = view_levels(doc, view)
        if lv:
            y0 = max(y0, lv[0][0] - 600 * MMF)
    old = info.get('old')                                   # the crop before D15 (or None = crop was off)
    if old is not None:
        x0, y0 = max(x0 - m, old[0] - m), max(y0 - m, old[1] - m)
        x1, y1 = min(x1 + m, old[2] + m), min(y1 + m * 0.8, old[3] + m)
    else:
        x0, y0, x1, y1 = x0 - m, y0 - m, x1 + m, y1 + m * 0.8
    nb = BoundingBoxXYZ()
    nb.Transform = cb.Transform
    nb.Min = XYZ(x0, y0, cb.Min.Z)
    nb.Max = XYZ(x1, y1, cb.Max.Z)
    try:
        view.CropBoxActive = True
        view.CropBox = nb
    except Exception as ex:
        out.append('  CHECK crop could not be set ({0})'.format(ex))
        return False
    try:
        p = view.get_Parameter(BuiltInParameter.VIEWER_CROP_REGION_VISIBLE)
        if p is not None and not p.IsReadOnly:
            p.Set(0)
    except Exception:
        pass
    set_annotation_crop(view)
    info['m'] = m
    return True


def set_annotation_crop(view):
    """annotation crop ON (offsets in paper mm): level heads, grid bubbles, dims and notes fit, far-away hidden
    things (cameras, stray tags) no longer make the viewport huge."""
    try:
        p = view.get_Parameter(BuiltInParameter.VIEWER_ANNOTATION_CROP_ACTIVE)
        if p is not None and not p.IsReadOnly:
            p.Set(1)
        m = view.GetCropRegionShapeManager()
        m.LeftAnnotationCropOffset = 40 * MMF
        m.RightAnnotationCropOffset = 40 * MMF
        m.TopAnnotationCropOffset = 30 * MMF
        m.BottomAnnotationCropOffset = 15 * MMF
    except Exception as ex:
        log15('annotation crop {0}: {1}'.format(vname(view), ex))


def trim_datums(doc, view, out):
    """level lines across the crop with heads both ends; grid lines bottom..top of the crop, bubble on top."""
    cb = view.CropBox
    T, Ti = cb.Transform, cb.Transform.Inverse
    x0, y0, x1, y1 = cb.Min.X, cb.Min.Y, cb.Max.X, cb.Max.Y
    E = 24 * view.Scale * MMF                       # level heads + their text sit OUTSIDE the crop, clear of the dims
    nl = ng = fail = 0
    for d in list(FilteredElementCollector(doc, view.Id).OfClass(Level).ToElements()) + \
            list(FilteredElementCollector(doc, view.Id).OfClass(Grid).ToElements()):
        is_level = tname_of(d) == 'Level'
        try:
            cs = list(d.GetCurvesInView(DatumExtentType.ViewSpecific, view))
            if not cs or tname_of(cs[0]) != 'Line':
                continue
            a, b = Ti.OfPoint(cs[0].GetEndPoint(0)), Ti.OfPoint(cs[0].GetEndPoint(1))
            if is_level:
                if not (y0 - 1e-6 <= a.Y <= y1 + 1e-6):
                    continue
                lo, hi = (x0 - E, x1 + E) if a.X <= b.X else (x1 + E, x0 - E)
                n0, n1 = XYZ(lo, a.Y, a.Z), XYZ(hi, b.Y, b.Z)
            else:
                if abs(a.X - b.X) > abs(a.Y - b.Y) or not (x0 - 1e-6 <= a.X <= x1 + 1e-6):
                    continue
                lo, hi = (y0, y1) if a.Y <= b.Y else (y1, y0)
                n0, n1 = XYZ(a.X, lo, a.Z), XYZ(b.X, hi, b.Z)
            for end in (DatumEnds.End0, DatumEnds.End1):
                try:
                    d.SetDatumExtentType(end, view, DatumExtentType.ViewSpecific)
                except Exception:
                    pass
            d.SetCurveInView(DatumExtentType.ViewSpecific, view, Line.CreateBound(T.OfPoint(n0), T.OfPoint(n1)))
            if is_level:
                for end in (DatumEnds.End0, DatumEnds.End1):
                    try:
                        d.ShowBubbleInView(end, view)
                    except Exception:
                        pass
                nl += 1
            else:
                top, bot = (DatumEnds.End1, DatumEnds.End0) if n1.Y > n0.Y else (DatumEnds.End0, DatumEnds.End1)
                try:
                    d.ShowBubbleInView(top, view)
                    d.HideBubbleInView(bot, view)
                except Exception:
                    pass
                ng += 1
        except Exception as ex:
            fail += 1
            log15('datum {0}: {1}'.format(vname(d), ex))
    out.append('  Datums: {0} levels (heads both ends), {1} grids (bubble on top) trimmed to the crop{2}'.format(
        nl, ng, ', {0} could not be changed (scope box / borrowed?)'.format(fail) if fail else ''))


# ----------------------------------------------------------------- 3. annotations
def ensure_types15(doc, s):
    res = {'dim': None, 'spot': None}
    for t in FilteredElementCollector(doc).OfClass(DimensionType).ToElements():
        try:
            n = ename(t)
            if n == D15_DIM and t.StyleType == DimensionStyleType.Linear:
                res['dim'] = t
            elif n == D15_SPOT and t.StyleType == DimensionStyleType.SpotElevation:
                res['spot'] = t
        except Exception:
            pass
    if res['dim'] is None:
        src = None
        try:
            src = doc.GetElement(doc.GetDefaultElementTypeId(ElementTypeGroup.LinearDimensionType))
        except Exception:
            pass
        if src is None:
            for t in FilteredElementCollector(doc).OfClass(DimensionType).ToElements():
                try:
                    if t.StyleType == DimensionStyleType.Linear:
                        src = t
                        break
                except Exception:
                    pass
        if src is not None:
            res['dim'] = src.Duplicate(D15_DIM)
    if res['spot'] is None:
        src = None
        try:
            src = doc.GetElement(doc.GetDefaultElementTypeId(ElementTypeGroup.SpotElevationType))
        except Exception:
            pass
        if src is None:
            for t in FilteredElementCollector(doc).OfClass(SpotDimensionType).ToElements():
                try:
                    if t.StyleType == DimensionStyleType.SpotElevation:
                        src = t
                        break
                except Exception:
                    pass
        if src is not None:
            res['spot'] = src.Duplicate(D15_SPOT)
    return res


def material_tag_symbol(doc, out):
    tb = BuiltInCategory.OST_MaterialTags
    for x in tag_symbols(doc, tb):
        if ename(x) == D15_MTAG:
            return x
    syms = tag_symbols(doc, tb)
    if not syms:
        rfa = find_library_rfa(doc, 'material tag')
        if rfa:
            t = Transaction(doc, 'D15 load material tag')
            t.Start()
            try:
                doc.LoadFamily(rfa)
                t.Commit()
                out.append('LOADED material tag from the library ({0})'.format(rfa))
            except Exception as ex:
                t.RollBack()
                log15('load material tag: {0}'.format(ex))
        syms = tag_symbols(doc, tb)
    if not syms:
        copy_from_template(doc, [('materials', tb, False)], out)
        syms = tag_symbols(doc, tb)
    if not syms:
        out.append('CHECK no material tag family found - material notes skipped (Insert > Load Family > Material Tag)')
        return None
    t = Transaction(doc, 'D15 material tag type')
    t.Start()
    try:
        new = syms[0].Duplicate(D15_MTAG)
        t.Commit()
        return new
    except Exception as ex:
        t.RollBack()
        log15('dup material tag: {0}'.format(ex))
        return syms[0]


def tag_symbol_for(doc, tagbic):
    syms = tag_symbols(doc, tagbic)
    if not syms:
        return None
    try:
        did = doc.GetDefaultFamilyTypeId(Category.GetCategory(doc, tagbic).Id)
        for x in syms:
            if same_id(x.Id, did):
                return x
    except Exception:
        pass
    return syms[0]


def clear_d15(doc, view, types, mtag):
    """remove D15's own dims / spots / material notes from an earlier run (your own items are kept)."""
    ids = set()
    for k in ('dim', 'spot'):
        if types.get(k) is not None:
            ids.add(idv(types[k].Id))
    if mtag is not None and ename(mtag) == D15_MTAG:
        ids.add(idv(mtag.Id))
    gone = List[ElementId]()
    for cls in (Dimension, IndependentTag):
        for e in FilteredElementCollector(doc, view.Id).OfClass(cls).ToElements():
            try:
                if idv(e.GetTypeId()) in ids and same_id(e.OwnerViewId, view.Id):
                    gone.Add(e.Id)
            except Exception:
                pass
    if gone.Count:
        doc.Delete(gone)
    return gone.Count


def view_edges(doc, view):
    """straight edges of walls / roofs / floors that lie in the view plane: horizontal + vertical (crop coords)."""
    Ti = view.CropBox.Transform.Inverse
    opts = Options()
    opts.ComputeReferences = True
    opts.View = view
    hor, ver = [], []
    f = ElementMulticategoryFilter(bics(['OST_Walls', 'OST_Roofs', 'OST_Floors']))
    for e in FilteredElementCollector(doc, view.Id).WherePasses(f).WhereElementIsNotElementType().ToElements():
        try:
            g = e.get_Geometry(opts)
        except Exception:
            g = None
        if g is None:
            continue
        cat = ''
        try:
            cat = 'roof' if idv(e.Category.Id) == cat_val(BuiltInCategory.OST_Roofs) else (
                'wall' if idv(e.Category.Id) == cat_val(BuiltInCategory.OST_Walls) else 'floor')
        except Exception:
            pass
        for obj in g:
            if tname_of(obj) != 'Solid':
                continue
            try:
                edges = obj.Edges
            except Exception:
                continue
            for ed in edges:
                try:
                    r = ed.Reference
                    c = ed.AsCurve()
                    if r is None or tname_of(c) != 'Line':
                        continue
                    a, b = Ti.OfPoint(c.GetEndPoint(0)), Ti.OfPoint(c.GetEndPoint(1))
                except Exception:
                    continue
                if abs(a.Z - b.Z) > 2 * MMF:                # not parallel to the view plane
                    continue
                if abs(a.Y - b.Y) < 1 * MMF and abs(a.X - b.X) > 50 * MMF:
                    hor.append({'y': (a.Y + b.Y) / 2.0, 'x0': min(a.X, b.X), 'x1': max(a.X, b.X), 'a': a, 'b': b,
                                'ref': r, 'id': idv(e.Id), 'cat': cat, 'e': e})
                elif abs(a.X - b.X) < 1 * MMF and abs(a.Y - b.Y) > 50 * MMF:
                    ver.append({'x': (a.X + b.X) / 2.0, 'y0': min(a.Y, b.Y), 'y1': max(a.Y, b.Y), 'ref': r,
                                'id': idv(e.Id), 'cat': cat})
    return hor, ver


def taken_sets(doc, view, d15ids):
    res = []
    for dm in FilteredElementCollector(doc, view.Id).OfClass(Dimension).ToElements():
        try:
            if 'Spot' in tname_of(dm) or idv(dm.GetTypeId()) in d15ids:
                continue
            res.append(frozenset(stable(doc, r) for r in dm.References))
        except Exception:
            pass
    return res


def add_dim(doc, view, refs, p0, p1, dtype, taken, cnt):
    ra = ReferenceArray()
    for r in refs:
        ra.Append(r)
    key = frozenset(stable(doc, r) for r in refs)
    if key in taken:
        cnt['skip'] = cnt.get('skip', 0) + 1
        return None
    T = view.CropBox.Transform
    try:
        d = new_dim(doc, view, Line.CreateBound(T.OfPoint(p0), T.OfPoint(p1)), ra, dtype)
        cnt['dims'] = cnt.get('dims', 0) + 1
        taken.append(key)
        return d
    except Exception as ex:
        cnt['dimfail'] = cnt.get('dimfail', 0) + 1
        log15('dim in {0}: {1}'.format(vname(view), ex))
        return None


def annotate_dims(doc, view, s, info, types, hor, ver, out):
    cb = view.CropBox
    x0, y0, x1, y1 = cb.Min.X, cb.Min.Y, cb.Max.X, cb.Max.Y
    m = info.get('m') or float(s['margin_mm']) * view.Scale * MMF
    dt = types.get('dim')
    d15ids = set([idv(dt.Id)]) if dt is not None else set()
    taken = taken_sets(doc, view, d15ids)
    cnt = {}
    lv = [r for r in view_levels(doc, view) if y0 - 1e-6 <= r[0] <= y1 + 1e-6]
    tops = [h for h in hor if h['cat'] in ('roof', 'wall') and x0 <= (h['x0'] + h['x1']) / 2.0 <= x1 and h['y'] <= y1]
    top = max(tops, key=lambda h: h['y']) if tops else None
    if s['level_dims'] and lv:
        if len(lv) >= 2:
            xa = x0 + 0.62 * m
            add_dim(doc, view, [dim_ref(r[1]) for r in lv], XYZ(xa, lv[0][0], 0), XYZ(xa, lv[-1][0], 0), dt, taken, cnt)
        if top is not None and top['y'] > lv[-1][0] + 100 * MMF:
            xb = x0 + 0.28 * m
            add_dim(doc, view, [dim_ref(lv[0][1]), top['ref']], XYZ(xb, lv[0][0], 0), XYZ(xb, top['y'], 0), dt, taken, cnt)
            info['height'] = (top['y'] - lv[0][0]) / MMF
        elif len(lv) > 2:
            xb = x0 + 0.28 * m
            add_dim(doc, view, [dim_ref(lv[0][1]), dim_ref(lv[-1][1])], XYZ(xb, lv[0][0], 0), XYZ(xb, lv[-1][0], 0),
                    dt, taken, cnt)
    if s['grid_dims']:
        Ti = cb.Transform.Inverse
        gl = []
        for g in FilteredElementCollector(doc, view.Id).OfClass(Grid).ToElements():
            try:
                cs = list(g.GetCurvesInView(DatumExtentType.ViewSpecific, view))
                a, b = Ti.OfPoint(cs[0].GetEndPoint(0)), Ti.OfPoint(cs[0].GetEndPoint(1))
                if abs(a.X - b.X) < 1 * MMF and x0 <= a.X <= x1 and all(abs(a.X - q[0]) > 3 * MMF for q in gl):
                    gl.append((a.X, g))
            except Exception:
                pass
        gl.sort(key=lambda q: q[0])
        if len(gl) >= 2:
            ya = y0 + 0.62 * m
            add_dim(doc, view, [dim_ref(q[1]) for q in gl], XYZ(gl[0][0], ya, 0), XYZ(gl[-1][0], ya, 0), dt, taken, cnt)
        vv = [v for v in ver if v['cat'] == 'wall' and x0 <= v['x'] <= x1 and v['y1'] > y0 and v['y0'] < y1]
        if len(vv) >= 2:
            left, right = min(vv, key=lambda v: v['x']), max(vv, key=lambda v: v['x'])
            if right['x'] - left['x'] > 500 * MMF:
                yb = y0 + (0.28 if len(gl) >= 2 else 0.62) * m
                add_dim(doc, view, [left['ref'], right['ref']], XYZ(left['x'], yb, 0), XYZ(right['x'], yb, 0), dt, taken, cnt)
                info['width'] = (right['x'] - left['x']) / MMF
    out.append('  Dimensions: {0} made{1}{2}'.format(
        cnt.get('dims', 0), ', {0} already there'.format(cnt['skip']) if cnt.get('skip') else '',
        ', CHECK {0} failed (see log)'.format(cnt['dimfail']) if cnt.get('dimfail') else ''))
    return cnt.get('dims', 0), top, lv


def add_spots(doc, view, s, types, hor, lv, out):
    cb = view.CropBox
    T = cb.Transform
    x0, y0, x1, y1 = cb.Min.X, cb.Min.Y, cb.Max.X, cb.Max.Y
    lys = [r[0] for r in lv]
    top_level = lys[-1] if lys else None
    best = {}
    for h in hor:
        if h['cat'] not in ('roof', 'wall') or h['y'] > y1 or h['y'] < y0:
            continue
        if h['x1'] < x0 or h['x0'] > x1:
            continue
        mine = [k for k in hor if k['id'] == h['id']]
        if h['y'] < max(k['y'] for k in mine) - 1 * MMF:                  # only the top edge of each element
            continue
        if h['cat'] == 'wall' and top_level is not None and h['y'] < top_level - 300 * MMF:
            continue                                                      # walls: only parapets / mumty tops
        if any(abs(h['y'] - ly) < 50 * MMF for ly in lys):
            continue
        key = int(round(h['y'] / (50 * MMF)))
        if key not in best or (h['x1'] - h['x0']) > (best[key]['x1'] - best[key]['x0']):
            best[key] = h
    picks = sorted(best.values(), key=lambda h: -h['y'])[:int(s.get('max_spots') or 5)]
    n = fail = 0
    st = types.get('spot')
    for h in picks:
        L = h['x1'] - h['x0']
        xa = max(h['x0'], min(h['x1'], x1)) - min(0.12 * L, 1000 * MMF)
        a, b = h['a'], h['b']
        t = (xa - a.X) / (b.X - a.X) if abs(b.X - a.X) > 1e-9 else 0.5
        p = T.OfPoint(XYZ(xa, a.Y + (b.Y - a.Y) * t, a.Z + (b.Z - a.Z) * t))
        try:
            sp = doc.Create.NewSpotElevation(view, h['ref'], p, p, p, p, False)
            if sp is not None and st is not None and not same_id(sp.GetTypeId(), st.Id):
                set_type(sp, st.Id)
            n += 1
        except Exception as ex:
            fail += 1
            log15('spot in {0}: {1}'.format(vname(view), ex))
    out.append('  Spot elevations: {0} on roof / parapet tops{1}'.format(n, ', CHECK {0} failed'.format(fail) if fail else ''))
    return n


def temp_3d(doc):
    vft = None
    for t in FilteredElementCollector(doc).OfClass(ViewFamilyType).ToElements():
        try:
            if t.ViewFamily == ViewFamily.ThreeDimensional:
                vft = t
                break
        except Exception:
            pass
    if vft is None:
        return None
    v3 = View3D.CreateIsometric(doc, vft.Id)
    try:
        v3.ViewTemplateId = ElementId.InvalidElementId
    except Exception:
        pass
    return v3


def match_phase(v3, view):
    try:
        p = view.get_Parameter(BuiltInParameter.VIEW_PHASE)
        q = v3.get_Parameter(BuiltInParameter.VIEW_PHASE)
        if p is not None and q is not None and not same_id(p.AsElementId(), q.AsElementId()):
            q.Set(p.AsElementId())
    except Exception:
        pass


def ray_from_plane(view, p):
    """(start on the view plane in front of p, direction towards p, distance)"""
    cb = view.CropBox
    T, Ti = cb.Transform, cb.Transform.Inverse
    q = Ti.OfPoint(p)
    s0 = T.OfPoint(XYZ(q.X, q.Y, 0.0))
    if vtype_is(view, ('Elevation',)):
        s0 = T.OfPoint(XYZ(q.X, q.Y, max(0.0, q.Z) + 1.0))    # elevation: start just in front of the element
    d = p.Subtract(s0)
    L = d.GetLength()
    if L < 1e-6:
        return None
    return s0, d.Normalize(), L


def is_seen(ri, view, p, eid, tol):
    r = ray_from_plane(view, p)
    if r is None:
        return True
    s0, d, L = r
    try:
        hit = ri.FindNearest(s0, d)
    except Exception:
        return True
    if hit is None:
        return True
    try:
        if idv(hit.GetReference().ElementId) == eid:
            return True
    except Exception:
        pass
    return hit.Proximity >= L - tol


def tag_openings(doc, view, ri, out):
    made = seen_n = hidden = 0
    have = set()
    for tg in FilteredElementCollector(doc, view.Id).OfClass(IndependentTag).ToElements():
        try:
            for i in tg.GetTaggedLocalElementIds():
                have.add(idv(i))
        except Exception:
            try:
                have.add(idv(tg.TaggedLocalElementId))
            except Exception:
                pass
    for ebic, tbic, word in ((BuiltInCategory.OST_Doors, BuiltInCategory.OST_DoorTags, 'door'),
                             (BuiltInCategory.OST_Windows, BuiltInCategory.OST_WindowTags, 'window')):
        sym = tag_symbol_for(doc, tbic)
        els = in_view(doc, view, ebic)
        if sym is None:
            if els:
                out.append('  CHECK no {0} tag family - {0}s not tagged'.format(word))
            continue
        for e in els:
            if idv(e.Id) in have:
                continue
            bb = e.get_BoundingBox(None)
            if bb is None:
                continue
            p = bb.Min.Add(bb.Max).Multiply(0.5)
            if ri is not None and not is_seen(ri, view, p, idv(e.Id), 1.6):
                hidden += 1
                continue
            seen_n += 1
            try:
                new_tag(doc, view, sym, e, p)
                made += 1
            except Exception as ex:
                log15('tag {0}: {1}'.format(idv(e.Id), ex))
    out.append('  Door / window tags: {0} made ({1} hidden behind walls skipped)'.format(made, hidden))
    return made


def front_face(w, view, p):
    """the wall face (from the VIEW's geometry, so it can be tagged there) facing the viewer, nearest to p."""
    opts = Options()
    opts.ComputeReferences = True
    opts.View = view
    VD = view.ViewDirection
    best, bd = None, None
    try:
        g = w.get_Geometry(opts)
    except Exception:
        return None
    for obj in g:
        if tname_of(obj) != 'Solid':
            continue
        for f in obj.Faces:
            try:
                if tname_of(f) != 'PlanarFace' or f.Reference is None or f.FaceNormal.DotProduct(VD) < 0.9:
                    continue
                pr = f.Project(p)
                if pr is None:
                    continue
                if bd is None or pr.Distance < bd:
                    best, bd = f, pr.Distance
            except Exception:
                pass
    return best


MTAG_WAYS = [
    lambda doc, sym, v, ref, e, head: IndependentTag.Create(doc, sym.Id, v.Id, ref, True, TagOrientation.Horizontal, head),
    lambda doc, sym, v, ref, e, head: IndependentTag.Create(doc, v.Id, ref, True, TagMode.TM_ADDBY_MATERIAL,
                                                            TagOrientation.Horizontal, head),
    lambda doc, sym, v, ref, e, head: IndependentTag.Create(doc, v.Id, Reference(e), True, TagMode.TM_ADDBY_MATERIAL,
                                                            TagOrientation.Horizontal, head),
]


def material_notes(doc, view, ri_face, mtag, info, out):
    if mtag is None or ri_face is None:
        return 0
    cb = view.CropBox
    T = cb.Transform
    k = view.Scale * MMF
    walls = [w for w in in_view(doc, view, BuiltInCategory.OST_Walls) if tname_of(w) == 'Wall']
    walls = [w for w in walls if getattr(w, 'CurtainGrid', None) is None]

    def wlen(w):
        try:
            return w.Location.Curve.Length
        except Exception:
            return 0.0
    walls.sort(key=lambda w: -wlen(w))
    done, n = set(), 0
    ztop = T.OfPoint(XYZ(0, cb.Max.Y, 0)).Z
    for w in walls[:60]:
        if len(done) >= 6:
            break
        try:
            c = w.Location.Curve
            bb = w.get_BoundingBox(None)
            zm = (bb.Min.Z + min(bb.Max.Z, ztop)) / 2.0
            mid = c.Evaluate(0.5, True)
            p = XYZ(mid.X, mid.Y, zm)
        except Exception:
            continue
        r = ray_from_plane(view, p)
        if r is None:
            continue
        try:
            hit = ri_face.FindNearest(r[0], r[1])
        except Exception:
            hit = None
        if hit is None:
            continue
        if idv(hit.GetReference().ElementId) != idv(w.Id):
            continue
        hp = r[0].Add(r[1].Multiply(hit.Proximity))
        face = front_face(w, view, hp)
        if face is None:
            continue
        ref = face.Reference
        mat = idv(face.MaterialElementId)
        if mat in done:
            continue
        try:
            hp = face.Project(hp).XYZPoint
        except Exception:
            pass
        q = T.Inverse.OfPoint(hp)
        head = T.OfPoint(XYZ(q.X + 12 * k, q.Y + 10 * k, 0.0))
        if not mtag.IsActive:
            mtag.Activate()
        tg, err = None, ''
        for way in MTAG_WAYS:
            try:
                tg = way(doc, mtag, view, ref, w, head)
                if tg is not None:
                    if not same_id(tg.GetTypeId(), mtag.Id):
                        set_type(tg, mtag.Id)
                    break
            except Exception as ex:
                err = str(ex).splitlines()[0] if str(ex) else ''
        if tg is None:
            log15('material tag {0}: {1}'.format(idv(w.Id), err))
            continue
        try:
            tg.LeaderEndCondition = LeaderEndCondition.Free
            tg.SetLeaderEnd(tg.GetTaggedReferences()[0], hp)
        except Exception:
            pass
        done.add(mat)
        n += 1
    out.append('  Material notes: {0} (one per wall material you can see)'.format(n))
    return n


# ----------------------------------------------------------------- 4. auto scale + fit on the sheet
_TB_LINES = {}


def titleblock_lines(doc, tb):
    """straight lines of the title block family in sheet coords (family opened in memory - outside a transaction)."""
    key = idv(tb.GetTypeId())
    if key not in _TB_LINES:
        res = []
        fdoc = None
        try:
            fdoc = doc.EditFamily(tb.Symbol.Family)
            for ce in FilteredElementCollector(fdoc).OfClass(CurveElement).ToElements():
                try:
                    c = ce.GeometryCurve
                    if tname_of(c) == 'Line':
                        res.append((c.GetEndPoint(0), c.GetEndPoint(1)))
                except Exception:
                    pass
        except Exception as ex:
            log15('title block family lines: {0}'.format(ex))
        finally:
            try:
                if fdoc is not None:
                    fdoc.Close(False)
            except Exception:
                pass
        _TB_LINES[key] = res
    try:
        tr = tb.GetTransform()
    except Exception:
        tr = Transform.Identity
    return [(tr.OfPoint(a), tr.OfPoint(b)) for a, b in _TB_LINES[key]]


def drawing_box(doc, sheet):
    """free drawing area of the sheet (sheet coords): inside the border, left of the title strip."""
    tbs = list(FilteredElementCollector(doc, sheet.Id).OfCategory(BuiltInCategory.OST_TitleBlocks)
               .WhereElementIsNotElementType().ToElements())
    pad = 8 * MMF
    if not tbs:
        ol = sheet.Outline
        X0, Y0, X1, Y1 = ol.Min.U, ol.Min.V, ol.Max.U, ol.Max.V
        if X1 - X0 < 0.3:
            X0, Y0, X1, Y1 = 0.0, 0.0, 841 * MMF, 594 * MMF
        return (X0 + 0.03 * (X1 - X0), Y0 + 0.04 * (Y1 - Y0), X1 - 0.18 * (X1 - X0), Y1 - 0.03 * (Y1 - Y0)), 'no title block'
    tb = max(tbs, key=lambda t: (lambda b: (b.Max.X - b.Min.X) * (b.Max.Y - b.Min.Y) if b else 0)(t.get_BoundingBox(sheet)))
    bb = tb.get_BoundingBox(sheet)
    X0, Y0, X1, Y1 = bb.Min.X, bb.Min.Y, bb.Max.X, bb.Max.Y
    W, H = X1 - X0, Y1 - Y0
    vx, hy = [], []
    for a, b in titleblock_lines(doc, tb):           # the title block family's own lines (a sheet gives no geometry)
        if abs(a.X - b.X) < 0.5 * MMF and abs(a.Y - b.Y) >= 0.6 * H:
            vx.append(a.X)
        elif abs(a.Y - b.Y) < 0.5 * MMF and abs(a.X - b.X) >= 0.5 * W:
            hy.append(a.Y)
    left = max([x for x in vx if x < X0 + 0.1 * W] or [X0 + 0.02 * W])
    rborder = min([x for x in vx if x > X1 - 0.06 * W] or [X1 - 0.02 * W])
    strip = [x for x in vx if X0 + 0.55 * W < x < rborder - 20 * MMF]
    top = min([y for y in hy if y > Y1 - 0.1 * H] or [Y1 - 0.02 * H])
    bottom = max([y for y in hy if y < Y0 + 0.1 * H] or [Y0 + 0.02 * H])
    how = 'title block lines'
    if strip:
        right = min(strip)
    else:
        bstrip = [y for y in hy if Y0 + 0.1 * H <= y < Y0 + 0.35 * H]
        if bstrip:
            right, bottom = rborder, max(bstrip)
        elif vx:
            right = rborder - 0.16 * W
            how = 'title strip guessed (16 %)'
        else:
            right = X1 - 0.18 * W
            how = 'title strip guessed (18 %)'
    return (left + pad, bottom + pad, right - pad, top - pad), how


def vp_size(vp):
    o = vp.GetBoxOutline()
    w = o.MaximumPoint.X - o.MinimumPoint.X
    h = o.MaximumPoint.Y - o.MinimumPoint.Y
    lab = 12 * MMF
    try:
        lo = vp.GetLabelOutline()                  # title text below the box (its line length can be anything - ignore x)
        d = o.MinimumPoint.Y - lo.MinimumPoint.Y + 2 * MMF
        if 0 < d < 60 * MMF:
            lab = max(lab, d)
    except Exception:
        pass
    return w, h, lab


def pack(items, box, gap):
    """items [(vp, w, h, lab)] in reading order -> [(vp, cx, cy of the view box)] or None if it does not fit."""
    bw, bh = box[2] - box[0], box[3] - box[1]
    rows, cur, cw = [], [], 0.0
    for it in items:
        if it[1] > bw or it[2] + it[3] > bh:
            return None
        if cur and cw + gap + it[1] > bw:
            rows.append(cur)
            cur, cw = [], 0.0
        cw += (gap if cur else 0.0) + it[1]
        cur.append(it)
    if cur:
        rows.append(cur)
    hs = [max(i[2] + i[3] for i in r) for r in rows]
    if sum(hs) + gap * (len(rows) - 1) > bh:
        return None
    spare = (bh - sum(hs)) / (len(rows) + 1.0)
    y = box[3] - spare
    res = []
    for r, rh in zip(rows, hs):
        rw = sum(i[1] for i in r) + gap * (len(r) - 1)
        x = box[0] + (bw - rw) / 2.0
        for it in r:
            res.append((it[0], x + it[1] / 2.0, y - it[2] / 2.0))
            x += it[1] + gap
        y -= rh + spare
    return res


def fit_sheet(doc, sheet, views, s, out, final=False, boxinfo=None):
    """one scale for the treated views (largest that fits), then pack all viewports inside the drawing area."""
    box, how = boxinfo if boxinfo else drawing_box(doc, sheet)
    mine = set(idv(v.Id) for v in views)
    vps = [doc.GetElement(i) for i in sheet.GetAllViewports()]
    vps = [vp for vp in vps if vp is not None]
    vps.sort(key=lambda vp: (-round(vp.GetBoxCenter().Y / (40 * MMF)), vp.GetBoxCenter().X))
    try:
        scales = sorted(set(int(x) for x in re.split(r'[ ,;]+', str(s['scales'])) if x.strip()))
    except Exception:
        scales = [20, 25, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500]
    if not is_metric(doc) and str(s['scales']) == D15_DEFAULTS['scales']:
        scales = [12, 16, 24, 32, 48, 64, 96, 128, 192, 384]          # 1" = 1'-0" .. 1/32" = 1'-0"
    treated = [doc.GetElement(vp.ViewId) for vp in vps if idv(vp.ViewId) in mine]
    gap = 15 * MMF
    bw, bh = box[2] - box[0], box[3] - box[1]
    start = 0
    if not final and treated:                    # first guess from today's sizes: smallest scale whose area can fit
        model, fixed = 0.0, 0.0
        for vp in vps:
            w, h, lab = vp_size(vp)
            if idv(vp.ViewId) in mine:
                f = float(doc.GetElement(vp.ViewId).Scale)
                model += w * h * f * f                       # paper area at 1:1
            else:
                fixed += w * (h + lab)
        for i, sc in enumerate(scales):
            if model / (sc * sc) + fixed <= bw * bh * 0.9:
                start = i
                break
        else:
            start = len(scales) - 1
    else:
        cur = max([v.Scale for v in treated] or [scales[0]])
        start = max(0, max([i for i, sc in enumerate(scales) if sc <= cur] or [0]) - 1)   # try one size bigger first
    pos, used, locked = None, None, []
    for sc in scales[start:]:
        for v in treated:
            if v.Scale != sc:
                try:
                    v.Scale = sc
                except Exception:
                    if vname(v) not in locked:
                        locked.append(vname(v))
        doc.Regenerate()
        items = []
        for vp in vps:
            w, h, lab = vp_size(vp)
            items.append((vp, w, h, lab))
        pos = pack(items, box, gap)
        used = sc
        if pos is not None:
            break
    if pos is None:
        out.append('CHECK sheet {0}: the views do not fit even at 1:{1} - placed anyway, split them over two sheets'.format(
            sheet.SheetNumber, used))
        y = box[3]
        pos = []
        for it in items:
            pos.append((it[0], box[0] + it[1] / 2.0, y - it[2] / 2.0))
            y -= it[2] + it[3] + gap
    moved = 0
    for vp, cx, cy in pos:
        try:
            pin = vp.Pinned
            if pin:
                vp.Pinned = False
            c = vp.GetBoxCenter()
            o = vp.GetBoxOutline()
            oc = o.MinimumPoint.Add(o.MaximumPoint).Multiply(0.5)       # box centre vs outline centre (annotations)
            vp.SetBoxCenter(XYZ(cx + (c.X - oc.X), cy + (c.Y - oc.Y), c.Z))
            if pin:
                vp.Pinned = True
            moved += 1
        except Exception as ex:
            log15('move viewport: {0}'.format(ex))
    if final:
        out.append('SHEET {0} - {1}: scale 1:{2} for {3} view(s), {4} viewports fitted inside the title block ({5}){6}'.format(
            sheet.SheetNumber, vname(sheet), used, len(treated), moved, how,
            '; CHECK scale locked by a template in: ' + ', '.join(locked) if locked else ''))
    return used


# ----------------------------------------------------------------- main
def d15_run(doc, uidoc=None, settings=None, preview=False, scope='CURRENT'):
    s = d15_settings(settings)
    head = ['{0}  -  {1}  -  {2}'.format(D15_TITLE, doc.Title, datetime.datetime.now().strftime('%Y-%m-%d %H:%M'))]
    groups = d15_views(doc, uidoc, scope)
    if not groups:
        return head + ['FAILED no elevation / section found - open the SHEET with the elevations (or an elevation / '
                       'section) or set VIEWS = ALL']
    out, pre = [], []
    cnt = {'views': 0, 'dims': 0, 'spots': 0, 'tags': 0, 'notes': 0}
    tg = TransactionGroup(doc, D15_TITLE)
    tg.Start()
    try:
        if s['tags']:
            ensure_tag_families(doc, {'doors': True, 'windows': True, 'rooms': False, 'walls': False}, pre)
        mtag = material_tag_symbol(doc, pre) if s['material_tags'] else None
        boxes = {}
        for sheet, views in groups:                  # title block read outside the transaction (family opened)
            if s['fit'] and sheet is not None:
                try:
                    boxes[idv(sheet.Id)] = drawing_box(doc, sheet)
                except Exception as ex:
                    log15('drawing box: {0}'.format(ex))
        t = Transaction(doc, 'D15 elevation sheet')
        t.Start()
        quiet15(t)
        try:
            types = ensure_types15(doc, s)
            cache = {}
            v3 = None
            ri = ri_face = None
            if s['tags'] or s['material_tags']:
                try:
                    v3 = temp_3d(doc)
                    doc.Regenerate()
                    flt = ElementMulticategoryFilter(bics(BUILD_CATS))
                    ri = ReferenceIntersector(flt, FindReferenceTarget.Element, v3)
                    ri_face = ReferenceIntersector(flt, FindReferenceTarget.Face, v3)
                except Exception as ex:
                    pre.append('CHECK visibility test off (no 3D view: {0}) - every door / window gets a tag'.format(ex))
            infos = {}
            for sheet, views in groups:
                # pass 1: template + crop, then a first scale for the sheet
                for v in views:
                    info = {'out': ['VIEW "{0}"  ({1})'.format(vname(v), 'elevation' if vtype_is(v, ('Elevation',)) else 'section')]}
                    infos[idv(v.Id)] = info
                    vo = info['out']
                    try:
                        if s['template']:
                            tpl = ensure_template(doc, v, s, pre, cache)
                            if not same_id(v.ViewTemplateId, tpl.Id):
                                v.ViewTemplateId = tpl.Id
                            vo.append('  Template {0} (colour {1}, poche {2}, depth cueing {3})'.format(
                                vname(tpl), 'ON' if s['colour'] else 'OFF', 'ON' if s['poche'] else 'OFF',
                                'ON' if s['depth'] else 'OFF'))
                        cb = v.CropBox
                        info['old'] = [cb.Min.X, cb.Min.Y, cb.Max.X, cb.Max.Y] if v.CropBoxActive else None
                        info['content'] = content_box(doc, v)
                        if s['crop']:
                            crop_view(doc, v, s, info, vo)
                        if s['datums']:                      # long level lines would make the viewport look huge
                            doc.Regenerate()
                            trim_datums(doc, v, [])
                    except Exception as ex:
                        vo.append('  FAILED template / crop: {0}'.format(ex))
                        log15('view {0}: {1}'.format(vname(v), ex))
                doc.Regenerate()
                if s['fit'] and sheet is not None:
                    try:
                        fit_sheet(doc, sheet, views, s, out, boxinfo=boxes.get(idv(sheet.Id)))
                    except Exception as ex:
                        out.append('CHECK fit sheet {0}: {1}'.format(sheet.SheetNumber, ex))
                # pass 2: crop again for the chosen scale, datums, annotations
                for v in views:
                    info = infos[idv(v.Id)]
                    vo = info['out']
                    try:
                        if s['crop']:
                            crop_view(doc, v, s, info, vo)
                        doc.Regenerate()
                        n_old = clear_d15(doc, v, types, mtag)
                        if s['datums']:
                            trim_datums(doc, v, vo)
                            doc.Regenerate()
                        hor, ver = view_edges(doc, v)
                        top, lv = None, view_levels(doc, v)
                        if s['level_dims'] or s['grid_dims']:
                            n, top, lv = annotate_dims(doc, v, s, info, types, hor, ver, vo)
                            cnt['dims'] += n
                        if s['spots']:
                            cnt['spots'] += add_spots(doc, v, s, types, hor, lv, vo)
                        if v3 is not None:
                            match_phase(v3, v)
                            doc.Regenerate()
                        if s['tags']:
                            cnt['tags'] += tag_openings(doc, v, ri, vo)
                        if s['material_tags']:
                            cnt['notes'] += material_notes(doc, v, ri_face, mtag, info, vo)
                        if n_old:
                            vo.append('  ({0} D15 items of the last run replaced)'.format(n_old))
                        cnt['views'] += 1
                    except Exception as ex:
                        vo.append('  FAILED annotate: {0}'.format(ex))
                        log15('annotate {0}: {1}'.format(vname(v), ex))
                doc.Regenerate()
                if s['fit'] and sheet is not None:
                    try:
                        fit_sheet(doc, sheet, views, s, out, final=True, boxinfo=boxes.get(idv(sheet.Id)))
                    except Exception as ex:
                        out.append('CHECK fit sheet {0}: {1}'.format(sheet.SheetNumber, ex))
                for v in views:
                    info = infos[idv(v.Id)]
                    info['out'][0] += '  1:{0}'.format(v.Scale)
                    if info.get('height') or info.get('width'):
                        info['out'].append('  Building: {0}{1}'.format(
                            'height {0:.0f} mm  '.format(info['height']) if info.get('height') else '',
                            'width {0:.0f} mm'.format(info['width']) if info.get('width') else ''))
                    out += info['out']
            if v3 is not None:
                try:
                    doc.Delete(v3.Id)
                except Exception:
                    pass
            st = t.Commit()
            if st != TransactionStatus.Committed:
                out.append('FAILED: Revit rolled the run back (an error was cancelled)')
        except Exception:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
            raise
        head.append('{0} view(s): {1} dimensions, {2} spot levels, {3} tags, {4} material notes'.format(
            cnt['views'], cnt['dims'], cnt['spots'], cnt['tags'], cnt['notes']))
        if preview:
            tg.RollBack()
            head.append('PREVIEW ONLY - nothing kept (RUN = True to keep it)')
        else:
            tg.Assimilate()
    except Exception:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        raise
    lines = head + [''] + pre + [''] + out
    log15('\n=== ' + datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S') + '\n' + '\n'.join(lines))
    return lines
