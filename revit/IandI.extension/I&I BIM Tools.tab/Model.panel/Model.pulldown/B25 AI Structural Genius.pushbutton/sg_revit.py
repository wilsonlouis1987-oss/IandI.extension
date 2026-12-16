# -*- coding: utf-8 -*-
# =====================================================================
#  AI STRUCTURAL GENIUS - Revit BIM modelling engine (creates NATIVE structural elements)       Revit 2022+ / IronPython 2.7 / Dynamo CPython3
#  Reused from B19 (adapted, not edited there): family pick + type duplicate by size, quiet failure handler, transaction helper,
#  column rotation convention (family depth h along the wall).  New here: footings, plinth / floor / roof / stair beams, Mark +
#  Comments tag `B25 STRUCT|<run>|<kind>|n`, structural material / usage, one TransactionGroup per run, kind-wise replace on rerun.
#  Every element is labelled PROPOSED - B25 - NOT CHECKED BY A STRUCTURAL ENGINEER in its Comments.
#  Needs sg_geometry.py (sg_tname, sg_idv, SG_MMF, sg_log) in the same namespace.
# =====================================================================
import glob

from Autodesk.Revit.DB.Structure import StructuralType      # noqa

SG_TAG = 'B25 STRUCT'
SG_PREV = 'B25 PREVIEW'
SG_KINDS = ('COL', 'PLINTH', 'FLOOR', 'ROOF', 'STAIR', 'FOOT')

try:
    import uuid as _sg_uuid

    class _SgQuiet(IFailuresPreprocessor):
        __namespace__ = 'B25_' + _sg_uuid.uuid4().hex[:10]

        def PreprocessFailures(self, fa):
            try:
                for m in fa.GetFailureMessages():
                    if m.GetSeverity() == FailureSeverity.Warning:
                        fa.DeleteWarning(m)
            except Exception:
                pass
            return FailureProcessingResult.Continue
except Exception:
    _SgQuiet = None


def sg_in_tx(doc, name, fn):
    t = Transaction(doc, name)
    if _SgQuiet is not None:
        try:
            o = t.GetFailureHandlingOptions()
            o.SetFailuresPreprocessor(_SgQuiet())
            t.SetFailureHandlingOptions(o)
        except Exception:
            pass
    t.Start()
    try:
        r = fn()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    t.Commit()
    return r


def sg_type_name(t):
    try:
        p = t.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM)
        if p is not None and p.AsString():
            return p.AsString()
    except Exception:
        pass
    try:
        return Element.Name.__get__(t)
    except Exception:
        return ''


def sg_comment(e):
    try:
        p = e.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
        return (p.AsString() or '') if p is not None else ''
    except Exception:
        return ''


def sg_set_text(e, bip, txt):
    try:
        p = e.get_Parameter(bip)
        if p is not None and not p.IsReadOnly:
            p.Set(txt)
            return True
    except Exception:
        pass
    return False


def sg_symbols(doc, bic):
    return [s for s in FilteredElementCollector(doc).OfCategory(bic).OfClass(FamilySymbol)]


# family file patterns searched when the project has NO family of a category (Revit library paths)
SG_FAMILY_FILES = {
    'column': ['*Concrete-Rectangular-Column*.rfa', '*Concrete-Rectangular Column*.rfa'],
    'beam': ['*Concrete-Rectangular Beam*.rfa', '*Concrete-Rectangular-Beam*.rfa'],
    'footing': ['*Footing-Rectangular*.rfa'],
}


def sg_try_load_family(doc, what, log):
    """load a library family when the project has none. Searches the Revit library paths + ProgramData. returns True when loaded"""
    roots = []
    try:
        for p in doc.Application.GetLibraryPaths().Values:
            roots.append(p)
    except Exception:
        pass
    pd = os.environ.get('ProgramData', r'C:\ProgramData')
    roots += glob.glob(os.path.join(pd, 'Autodesk', 'RVT *', 'Libraries', '*'))
    seen = set()
    for r in roots:
        if r in seen or not os.path.isdir(r):
            continue
        seen.add(r)
        for pat in SG_FAMILY_FILES[what]:
            for f in glob.glob(os.path.join(r, '**', pat)) + glob.glob(os.path.join(r, '*', '*', pat)):
                try:
                    ok = [False]

                    def go(f=f):
                        res = doc.LoadFamily(f)
                        ok[0] = bool(res)
                    sg_in_tx(doc, 'B25 load family', go)
                    if ok[0]:
                        log.append('Loaded family from the Revit library: %s' % f)
                        return True
                except Exception as ex:
                    sg_log('load family: ' + str(ex))
    return False


def sg_pick_symbol(doc, bic, what, log):
    syms = sg_symbols(doc, bic)
    if not syms:
        if sg_try_load_family(doc, what, log):
            syms = sg_symbols(doc, bic)
    if not syms:
        raise Exception('No %s family in this project (and none found in the Revit library paths). Load one: Insert > Load Autodesk Family > %s' % (
            what, {'column': 'Structural Columns > Concrete > Concrete-Rectangular-Column', 'beam': 'Structural Framing > Concrete > Concrete-Rectangular Beam',
                   'footing': 'Structural Foundations > Footings > Footing-Rectangular'}[what]))

    def score(s):
        fn = (s.Family.Name or '').upper()
        return (('CONCRETE' in fn) * 2 + ('RECT' in fn) * 2 + ('B25' in sg_type_name(s).upper()) + ('B19' in sg_type_name(s).upper()) * 0.5, fn)
    return sorted(syms, key=score, reverse=True)[0]


SG_DIMS = {'column': [('b', 'h'), ('Width', 'Depth'), ('Width', 'Length')],
           'beam': [('b', 'h'), ('Width', 'Depth'), ('Width', 'Height')],
           'footing': [('Length', 'Width', 'Foundation Thickness'), ('Length', 'Width', 'Thickness'), ('Length', 'Width', 'Depth'), ('L', 'B', 'h')]}


def sg_sized_type(doc, base, what, dims, log):
    """type 'B25 <what> <dims>' of the base family. dims = (b, h) or footing (L, B, D) in mm. returns (symbol, name, sized?)"""
    nm = 'B25 %s %s' % ({'column': 'C', 'beam': 'B', 'footing': 'F'}[what], 'x'.join('%.0f' % d for d in dims))
    for sid in base.Family.GetFamilySymbolIds():
        e = doc.GetElement(sid)
        if sg_type_name(e) == nm:
            return e, nm, True
    pair = None
    for cand in SG_DIMS[what]:
        if all(base.LookupParameter(c) is not None for c in cand):
            pair = cand
            break
    if pair is None:
        log.append('WARNING: the %s family has no parameters %s - elements get the size the family was loaded with (%s)' % (
            what, ' / '.join('+'.join(c) for c in SG_DIMS[what]), sg_type_name(base)))
        return base, sg_type_name(base), False
    t = base.Duplicate(nm)
    for pn, v in zip(pair, dims):
        p = t.LookupParameter(pn)
        if p is not None and not p.IsReadOnly:
            p.Set(v * SG_MMF)
    return t, nm, True


def sg_concrete_material(doc):
    best = None
    for m in FilteredElementCollector(doc).OfClass(Material):
        n = (m.Name or '').lower()
        if 'concrete' in n:
            if 'cast' in n or 'in-place' in n or 'in situ' in n:
                return m.Id
            if best is None:
                best = m.Id
    return best


def sg_label(e, run, kind, n, mark, note):
    sg_set_text(e, BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS,
                '%s|%s|%s|%d | PROPOSED - B25 %s - NOT CHECKED BY A STRUCTURAL ENGINEER %s' % (SG_TAG, run, kind, n, run, note))
    sg_set_text(e, BuiltInParameter.ALL_MODEL_MARK, mark)


def sg_old_elements(doc, kinds):
    """ids of B25 STRUCT elements of these kinds (collected first, deleted later - never delete inside a collector loop)"""
    out = []
    for bic in (BuiltInCategory.OST_StructuralColumns, BuiltInCategory.OST_StructuralFraming, BuiltInCategory.OST_StructuralFoundation):
        for e in FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType():
            c = sg_comment(e)
            if c.startswith(SG_TAG):
                parts = c.split('|')
                if len(parts) > 2 and parts[2].split(' ')[0] in kinds:
                    out.append(e.Id)
    return out


def sg_level_by_name(levels, name):
    for l in levels:
        if l.Name == name:
            return l
    return None


def sg_place_column(doc, sym, x, y, base, top, off_base_mm, th_h, run, n, mark, note):
    p0 = XYZ(x * SG_MMF, y * SG_MMF, base.Elevation)
    fi = doc.Create.NewFamilyInstance(p0, sym, base, StructuralType.Column)
    for bip, val in ((BuiltInParameter.FAMILY_BASE_LEVEL_PARAM, base.Id), (BuiltInParameter.FAMILY_TOP_LEVEL_PARAM, top.Id)):
        try:
            fi.get_Parameter(bip).Set(val)
        except Exception:
            pass
    try:
        fi.get_Parameter(BuiltInParameter.FAMILY_BASE_LEVEL_OFFSET_PARAM).Set(off_base_mm * SG_MMF)
        fi.get_Parameter(BuiltInParameter.FAMILY_TOP_LEVEL_OFFSET_PARAM).Set(0.0)
    except Exception:
        pass
    rot = th_h - math.pi / 2.0                       # family depth h (local Y) along th_h  (same convention as B19)
    if abs(math.sin(rot)) > 1e-6 or abs(math.cos(rot) - 1.0) > 1e-6:
        ax = Line.CreateBound(p0, XYZ(p0.X, p0.Y, p0.Z + 1.0))
        ElementTransformUtils.RotateElement(doc, fi.Id, ax, rot)
    sg_label(fi, run, 'COL', n, mark, note)
    return fi


def sg_place_beam(doc, sym, a, b, z_mm, level, kind, run, n, mark, usage, mat, note):
    z = z_mm * SG_MMF
    ln = Line.CreateBound(XYZ(a[0] * SG_MMF, a[1] * SG_MMF, z), XYZ(b[0] * SG_MMF, b[1] * SG_MMF, z))
    fi = doc.Create.NewFamilyInstance(ln, sym, level, StructuralType.Beam)
    sg_label(fi, run, kind, n, mark, note)
    if usage:
        try:
            p = fi.get_Parameter(BuiltInParameter.INSTANCE_STRUCT_USAGE_PARAM)
            if p is not None and not p.IsReadOnly:
                p.SetValueString(usage)
        except Exception:
            pass
    if mat is not None:
        try:
            p = fi.get_Parameter(BuiltInParameter.STRUCTURAL_MATERIAL_PARAM)
            if p is not None and not p.IsReadOnly:
                p.Set(mat)
        except Exception:
            pass
    return fi


def sg_place_footing(doc, sym, x, y, base, bottom_z_mm, th_h, run, n, mark, mat, note):
    """footing centred at x, y; its BOTTOM is moved to bottom_z_mm (absolute) whatever the family origin convention is"""
    p0 = XYZ(x * SG_MMF, y * SG_MMF, base.Elevation)
    fi = doc.Create.NewFamilyInstance(p0, sym, base, StructuralType.Footing)
    if abs(th_h) > 1e-6:
        ax = Line.CreateBound(p0, XYZ(p0.X, p0.Y, p0.Z + 1.0))
        ElementTransformUtils.RotateElement(doc, fi.Id, ax, th_h)
    doc.Regenerate()
    try:
        bb = fi.get_BoundingBox(None)
        dz = bottom_z_mm * SG_MMF - bb.Min.Z
        if abs(dz) > 0.001:
            ElementTransformUtils.MoveElement(doc, fi.Id, XYZ(0, 0, dz))
    except Exception as ex:
        sg_log('footing z: ' + str(ex))
    sg_label(fi, run, 'FOOT', n, mark, note)
    if mat is not None:
        try:
            p = fi.get_Parameter(BuiltInParameter.STRUCTURAL_MATERIAL_PARAM)
            if p is not None and not p.IsReadOnly:
                p.Set(mat)
        except Exception:
            pass
    return fi


def sg_parse_size(txt, default):
    t = str(txt or '').strip().lower().replace('mm', '').replace('*', 'x').replace(' ', '')
    p = [x for x in t.split('x') if x]
    try:
        if len(p) == 1:
            return (float(p[0]), float(p[0]))
        if len(p) >= 2:
            return (float(p[0]), float(p[1]))
    except Exception:
        pass
    return default


def sg_build(doc, R, S, approve, kinds, run_id):
    """create the approved + switched-on components in the model. kinds: set of 'COL','PLINTH','FLOOR','ROOF','STAIR','FOOT'.
    returns report lines. One TransactionGroup = one Ctrl+Z."""
    out = []
    ang = R['layout']['angle']
    levels = sg_levels_of(doc)
    lv_names = [l['name'] for l in R['levels']]
    LV = [sg_level_by_name(levels, nm) for nm in lv_names]
    if any(l is None for l in LV):
        raise Exception('Levels of the analysis are not all in the model any more - run Analyse again.')
    base = LV[0]
    n = R['n']
    note = '[M%.0f / Fe%.0f; load Pu from B25 take-down]' % (S['fck'], S['fy'])
    sw = S['switch']
    want = set(kinds)
    res = {'COL': 0, 'PLINTH': 0, 'FLOOR': 0, 'ROOF': 0, 'STAIR': 0, 'FOOT': 0, 'del': 0, 'fail': []}
    foot_ok = bool(R['footings']['ok'])
    df = float(S['soil'].get('df') or 0.0) * 1000.0
    tg = TransactionGroup(doc, 'B25 AI Structural Genius')
    tg.Start()
    try:
        def prep():
            old = sg_old_elements(doc, want)
            for i in old:
                try:
                    doc.Delete(i)
                    res['del'] += 1
                except Exception:
                    pass
            types = {}
            if 'COL' in want:
                types['colbase'] = sg_pick_symbol(doc, BuiltInCategory.OST_StructuralColumns, 'column', out)
            if want & set(['PLINTH', 'FLOOR', 'ROOF', 'STAIR']):
                types['beambase'] = sg_pick_symbol(doc, BuiltInCategory.OST_StructuralFraming, 'beam', out)
            if 'FOOT' in want and foot_ok:
                try:
                    types['footbase'] = sg_pick_symbol(doc, BuiltInCategory.OST_StructuralFoundation, 'footing', out)
                except Exception as ex:
                    out.append('FOOTINGS NOT BUILT: ' + str(ex))
                    want.discard('FOOT')
            # sized types
            cs, bs, fs = {}, {}, {}
            if 'COL' in want:
                for c in R['columns']:
                    for st in c['storeys']:
                        dims = (st['b'], st['h']) if sw.get('col_sizing', True) else sg_parse_size(S.get('col_fixed', '300x300'), (300.0, 300.0))
                        if dims not in cs:
                            cs[dims] = sg_sized_type(doc, types['colbase'], 'column', dims, out)
            if 'beambase' in types:
                for b in R['beams']:
                    for key in ('plinth', 'floor', 'roof'):
                        d = tuple(b[key])
                        if d not in bs:
                            bs[d] = sg_sized_type(doc, types['beambase'], 'beam', d, out)
            if 'footbase' in types:
                for it in R['footings']['items']:
                    d = (it['L'], it['B'], it['D'])
                    if d not in fs:
                        fs[d] = sg_sized_type(doc, types['footbase'], 'footing', d, out)
                for cb in R['footings']['combined']:
                    pass
            for tdict in (cs, bs, fs):
                for k, v in tdict.items():
                    if not v[0].IsActive:
                        v[0].Activate()
            if 'footbase' in types:
                for cb in R['footings']['combined']:
                    d = (cb['L'], cb['B'], max([it['D'] for it in R['footings']['items']] or [600.0]))
                    cb['D'] = d[2]
                    if d not in fs:
                        fs[d] = sg_sized_type(doc, types['footbase'], 'footing', d, out)
                        if not fs[d][0].IsActive:
                            fs[d][0].Activate()
            doc.Regenerate()
            return cs, bs, fs
        cs, bs, fs = sg_in_tx(doc, 'B25 types', prep)
        mat = sg_concrete_material(doc)
        if mat is None:
            out.append('NOTE: no material with "Concrete" in its name - structural material parameter left as the family default.')

        def build():
            k = {'c': 0, 'b': 0, 'f': 0}
            # footings first (their depth sets the column base)
            foot_top_off = 0.0
            if 'FOOT' in want and foot_ok:
                for it in R['footings']['items']:
                    try:
                        sym = fs[(it['L'], it['B'], it['D'])][0]
                        th = ang + (0.0 if it['h_along'] == 'Y' else math.pi / 2.0)
                        k['f'] += 1
                        sg_place_footing(doc, sym, it['x'], it['y'], base, base.Elevation / SG_MMF - df, th, run_id, k['f'], it['id'], mat, note)
                        res['FOOT'] += 1
                    except Exception as ex:
                        res['fail'].append('footing %s: %s' % (it['id'], str(ex).splitlines()[0][:90]))
                for cb in R['footings']['combined']:
                    try:
                        sym = fs[(cb['L'], cb['B'], cb['D'])][0]
                        k['f'] += 1
                        sg_place_footing(doc, sym, cb['wx'], cb['wy'], base, base.Elevation / SG_MMF - df, cb['ang'], run_id, k['f'], 'F-' + '+'.join(cb['members']), mat, note + ' combined')
                        res['FOOT'] += 1
                    except Exception as ex:
                        res['fail'].append('combined footing: ' + str(ex).splitlines()[0][:90])
            if 'COL' in want:
                fthk = dict((it['col'], it['D']) for it in R['footings']['items']) if (foot_ok and 'FOOT' in want) else {}
                for cb in R['footings']['combined']:
                    for mbr in cb['members']:
                        fthk[mbr[2:]] = cb.get('D', 600.0)
                for c in R['columns']:
                    th = ang + (0.0 if c['h_along'] == 'Y' else math.pi / 2.0)
                    for st in c['storeys']:
                        if st['storey'] == 1 and c.get('existing'):
                            res['skipcol'] = res.get('skipcol', 0) + 1          # B19 / user column already stands here: keep it, build no second one
                            continue
                        try:
                            dims = (st['b'], st['h']) if sw.get('col_sizing', True) else sg_parse_size(S.get('col_fixed', '300x300'), (300.0, 300.0))
                            sym = cs[dims][0]
                            off = 0.0
                            if st['storey'] == 1 and df > 0 and c['id'] in fthk:
                                off = -(df - fthk[c['id']])
                            k['c'] += 1
                            sg_place_column(doc, sym, c['x'], c['y'], LV[st['storey'] - 1], LV[st['storey']], off, th, run_id, k['c'], c['id'], note)
                            res['COL'] += 1
                        except Exception as ex:
                            res['fail'].append('column %s: %s' % (c['id'], str(ex).splitlines()[0][:90]))
            for b in R['beams']:
                bk = 'STAIR' if b['kind'] == 'stair' else None
                usage = 'Girder' if b['kind'] == 'primary' else ('Joist' if b['kind'] == 'secondary' else 'Other')
                plan = []
                if bk is None or True:
                    if 'PLINTH' in want and b['kind'] != 'stair':
                        plan.append(('PLINTH', 0, 'plinth', base.Elevation / SG_MMF + float(S.get('plinth_offset', 0.0))))
                    if b['kind'] == 'stair':
                        if 'STAIR' in want:
                            for j in range(1, n + 1):
                                plan.append(('STAIR', j, 'floor' if j < n else 'roof', LV[j].Elevation / SG_MMF))
                    else:
                        for j in range(1, n + 1):
                            kk = 'ROOF' if j == n else 'FLOOR'
                            if kk in want:
                                plan.append((kk, j, 'floor' if j < n else 'roof', LV[j].Elevation / SG_MMF))
                for kind, j, cls, z in plan:
                    try:
                        sym = bs[tuple(b[cls])][0]
                        k['b'] += 1
                        sg_place_beam(doc, sym, b['wa'], b['wb'], z, LV[j], kind, run_id, k['b'], '%s-%s' % (b['id'], LV[j].Name), usage, mat, note)
                        res[kind] += 1
                    except Exception as ex:
                        res['fail'].append('beam %s: %s' % (b['id'], str(ex).splitlines()[0][:90]))
        sg_in_tx(doc, 'B25 place elements', build)
    except Exception:
        tg.RollBack()
        raise
    tg.Assimilate()
    out.insert(0, 'BUILT (PROPOSED - not checked by a structural engineer): columns %d, plinth beams %d, floor beams %d, roof beams %d, stair beams %d, footings %d; %d old B25 element(s) of these kinds replaced. Run %s. Ctrl+Z undoes the whole run.' % (
        res['COL'], res['PLINTH'], res['FLOOR'], res['ROOF'], res['STAIR'], res['FOOT'], res['del'], run_id))
    if res.get('skipcol'):
        out.append('%d first-storey column position(s) already have a column of another tool (e.g. B19): kept, no second column built (upper storeys built).' % res['skipcol'])
    for f_ in res['fail'][:8]:
        out.append('FAILED ' + f_)
    if len(res['fail']) > 8:
        out.append('... %d more failures (see the log)' % (len(res['fail']) - 8))
        sg_log('\n'.join(res['fail']))
    return out


def sg_delete_all(doc, kinds=None):
    """remove every B25 STRUCT element (of these kinds, default all) and every B25 PREVIEW line"""
    ids = sg_old_elements(doc, set(kinds or SG_KINDS))
    ids += sg_preview_ids(doc)

    def go():
        n = 0
        for i in ids:
            try:
                doc.Delete(i)
                n += 1
            except Exception:
                pass
        return n
    return sg_in_tx(doc, 'B25 delete', go)


def sg_preview_ids(doc):
    out = []
    for bic in (BuiltInCategory.OST_Lines,):
        for e in FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType():
            if sg_comment(e).startswith(SG_PREV):
                out.append(e.Id)
    return out


def sg_preview(doc, view, R, S, mode='PLAN'):
    """PREVIEW layout as lines (nothing structural is created): PLAN = detail lines in the open plan, 3D = model lines at the real levels.
    Columns = rectangles (red), primary beams blue, secondary green, stair orange, footings brown. Tag 'B25 PREVIEW' (Delete removes them)."""
    levels = sg_levels_of(doc)
    LV = [sg_level_by_name(levels, nm['name']) for nm in R['levels']]
    ang = R['layout']['angle']
    n = R['n']
    cnt = {'lines': 0}
    colour = {'c': Color(220, 30, 30), 'primary': Color(30, 60, 220), 'secondary': Color(20, 150, 40), 'stair': Color(240, 130, 0), 'foot': Color(130, 80, 30)}

    def rect(cx, cy, b, h, th):
        ca, sa = math.cos(th), math.sin(th)
        pts = []
        for dx, dy in ((-h / 2.0, -b / 2.0), (h / 2.0, -b / 2.0), (h / 2.0, b / 2.0), (-h / 2.0, b / 2.0)):
            pts.append((cx + dx * ca - dy * sa, cy + dx * sa + dy * ca))
        return pts

    def draw():
        old = sg_preview_ids(doc)
        for i in old:
            try:
                doc.Delete(i)
            except Exception:
                pass
        items = []
        for c in R['columns']:
            st = c['storeys'][0]
            th = ang + (0.0 if c['h_along'] == 'Y' else math.pi / 2.0)
            p = rect(c['x'], c['y'], st['b'] or 300.0, st['h'] or 300.0, th)
            items.append(('c', [(p[i], p[(i + 1) % 4]) for i in range(4)], 0))
        for b in R['beams']:
            items.append((b['kind'], [(b['wa'], b['wb'])], 1))
        for it in R['footings']['items']:
            th = ang + (0.0 if it['h_along'] == 'Y' else math.pi / 2.0)
            p = rect(it['x'], it['y'], it['B'], it['L'], th)
            items.append(('foot', [(p[i], p[(i + 1) % 4]) for i in range(4)], 2))
        for cb in R['footings']['combined']:
            p = rect(cb['wx'], cb['wy'], cb['B'], cb['L'], cb['ang'])
            items.append(('foot', [(p[i], p[(i + 1) % 4]) for i in range(4)], 2))
        for kind, segs, grp in items:
            for a, b_ in segs:
                try:
                    if mode == '3D':
                        zs = [LV[j].Elevation for j in range(1, n + 1)] if grp == 1 else [LV[0].Elevation]
                        for z in zs:
                            ln = Line.CreateBound(XYZ(a[0] * SG_MMF, a[1] * SG_MMF, z), XYZ(b_[0] * SG_MMF, b_[1] * SG_MMF, z))
                            pl = Plane.CreateByNormalAndOrigin(XYZ.BasisZ, XYZ(0, 0, z))
                            sk = SketchPlane.Create(doc, pl)
                            e = doc.Create.NewModelCurve(ln, sk)
                            sg_set_text(e, BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS, SG_PREV)
                            cnt['lines'] += 1
                    else:
                        ln = Line.CreateBound(XYZ(a[0] * SG_MMF, a[1] * SG_MMF, 0.0), XYZ(b_[0] * SG_MMF, b_[1] * SG_MMF, 0.0))
                        e = doc.Create.NewDetailCurve(view, ln)
                        sg_set_text(e, BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS, SG_PREV)
                        try:
                            ogs = OverrideGraphicsSettings()
                            ogs.SetProjectionLineColor(colour[kind])
                            ogs.SetProjectionLineWeight(5 if grp == 0 else 3)
                            view.SetElementOverrides(e.Id, ogs)
                        except Exception:
                            pass
                        cnt['lines'] += 1
                except Exception as ex:
                    sg_log('preview: ' + str(ex))
        return cnt['lines']
    return sg_in_tx(doc, 'B25 preview', draw)
