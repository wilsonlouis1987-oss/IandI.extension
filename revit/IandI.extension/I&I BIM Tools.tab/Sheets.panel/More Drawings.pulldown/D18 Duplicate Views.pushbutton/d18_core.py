# -*- coding: utf-8 -*-
"""D18 Duplicate Views and Place on Sheets - engine (no window code here, so it can be tested outside Revit).

Rows are plain dicts:  key, src_id, src_name, new_name, dtype (DUP / DETAIL / DEP), level, template, sheet, pos,
status, view_id, sheet_no, sheet_name, vp_pos, note
"""
import re
import time

try:
    import clr  # noqa
    from Autodesk.Revit.DB import (BuiltInParameter, ElementId, FilteredElementCollector, FamilySymbol, BuiltInCategory,  # noqa
                                   Transaction, TransactionGroup, View, ViewDuplicateOption, ViewDetailLevel, ViewSheet,
                                   Viewport, XYZ, ViewType, Phase)
except Exception:                                   # outside Revit (tests)
    pass

MM = 304.8
DTYPES = [('DUP', 'Duplicate'), ('DETAIL', 'Duplicate with Detailing'), ('DEP', 'Duplicate as Dependent')]
DTYPE_TEXT = dict(DTYPES)
KEEP = '(keep as source)'
NO_TPL = '(no change)'
SCALES = [KEEP, '1:1', '1:5', '1:10', '1:20', '1:25', '1:50', '1:75', '1:100', '1:150', '1:200', '1:250', '1:500', '1:1000']
DETAILS = [KEEP, 'Coarse', 'Medium', 'Fine']
DISCIPLINES = [KEEP, 'Architectural', 'Structural', 'Mechanical', 'Electrical', 'Coordination']
DISC_VALUE = {'Architectural': 1, 'Structural': 2, 'Mechanical': 4, 'Electrical': 8, 'Coordination': 4095}
POSITIONS = ['Centre', 'Top left', 'Top right', 'Bottom left', 'Bottom right', 'Custom X;Y (mm)']
SHEET_MODES = ['Do not place on sheets', 'New sheet for each view', 'Selected sheets - one view each, in order',
               'All views on the first selected sheet']
BAD_CHARS = '\\:{}[]|;<>?`~'
MARGIN_MM = 25.0


def eid(e):
    """element id as int, any Revit version"""
    i = e.Id if hasattr(e, 'Id') else e
    return int(i.Value) if hasattr(i, 'Value') else int(i.IntegerValue)


def mkid(i):
    """ElementId from an int - Revit 2024+ has int and long overloads, so say Int64"""
    try:
        from System import Int64
        return ElementId(Int64(i))
    except ImportError:
        return ElementId(int(i))


def el_name(e):
    try:
        return e.Name
    except Exception:
        return ''


# ---------------------------------------------------------------- pure logic (no Revit)
def bad_name(name):
    if not name or not name.strip():
        return 'empty name'
    for ch in BAD_CHARS:
        if ch in name:
            return 'the character {0} is not allowed in a view name'.format(ch)
    return ''


def number_text(n, fmt):
    """fmt '00' -> 01, '000' -> 001, '' / '0' / '1' -> 1"""
    width = len(fmt) if fmt and set(fmt) <= set('0') else (len(fmt) if fmt and fmt.isdigit() and fmt != '1' else 1)
    return str(int(n)).zfill(width)


def view_name(src_name, prefix, suffix, n, fmt):
    pre = (prefix if prefix is not None else '').replace('{src}', src_name)
    return pre + number_text(n, fmt) + (suffix or '')


def make_rows(sources, count, dtype, prefix, suffix, start, fmt, level_of=None, tpl_text=''):
    """sources = [(src_id, src_name, level_name)]"""
    rows, k = [], 0
    for src_id, src_name, lvl in sources:
        for i in range(count):
            k += 1
            rows.append({'key': 'r{0}'.format(k), 'src_id': src_id, 'src_name': src_name,
                         'new_name': view_name(src_name, prefix, suffix, start + i, fmt), 'dtype': dtype,
                         'level': lvl or '', 'template': tpl_text, 'sheet': '', 'pos': '', 'status': '',
                         'view_id': None, 'sheet_no': '', 'sheet_name': '', 'vp_pos': '', 'note': ''})
    return rows


def free_number(base, taken):
    """base number not in the taken set (case-insensitive); counts up the last digits"""
    low = set(t.upper() for t in taken)
    if base.upper() not in low:
        return base
    m = re.match(r'^(.*?)(\d+)$', base)
    pre, num = (m.group(1), m.group(2)) if m else (base + '-', '0')
    n = int(num)
    while True:
        n += 1
        cand = pre + str(n).zfill(len(num))
        if cand.upper() not in low:
            return cand


def assign_sheets(rows, mode, picked, sheet_prefix, sheet_start, sheet_digits, taken, pos_text):
    """fills row['sheet'] and row['pos'] by the sheet mode. picked = chosen existing sheet numbers (in order)"""
    taken = set(taken)
    n = sheet_start
    for i, r in enumerate(rows):
        r['pos'] = pos_text
        if mode == SHEET_MODES[0]:
            r['sheet'] = ''
        elif mode == SHEET_MODES[1]:
            num = free_number(sheet_prefix + str(n).zfill(sheet_digits), taken)
            taken.add(num)
            n += 1
            r['sheet'] = num
        elif mode == SHEET_MODES[2]:
            r['sheet'] = picked[i] if i < len(picked) else ''
        elif mode == SHEET_MODES[3]:
            r['sheet'] = picked[0] if picked else ''


def check_rows(rows, existing_names, sheet_numbers):
    """status per row: duplicate / invalid names, sheet that does not exist yet is flagged as new"""
    seen = {}
    low_ex = set(n.lower() for n in existing_names)
    nums = set(s.upper() for s in sheet_numbers)
    for r in rows:
        if r.get('view_id') or r['status'] == 'Skipped':
            continue
        nm = (r['new_name'] or '').strip()
        r['new_name'] = nm
        why = bad_name(nm)
        if why:
            r['status'] = 'Invalid name'
            r['note'] = why
        elif nm.lower() in low_ex:
            r['status'] = 'Name exists'
            r['note'] = 'a view called "{0}" is already in the project'.format(nm)
        elif nm.lower() in seen:
            r['status'] = 'Name twice'
            r['note'] = 'the name is used twice in this list'
        else:
            r['status'] = 'Ready'
            r['note'] = ''
        seen.setdefault(nm.lower(), r['key'])
        sh = (r.get('sheet') or '').strip()
        if r['status'] == 'Ready' and sh and sh.upper() not in nums:
            r['status'] = 'Ready - new sheet'
    return rows


def resolve_conflicts(rows, existing_names, policy):
    """policy 'rename' -> next free name, 'skip' -> row skipped. Never overwrites."""
    used = set(n.lower() for n in existing_names)
    for r in rows:
        if r.get('view_id'):
            used.add(r['new_name'].lower())
    for r in rows:
        if r.get('view_id'):
            continue
        if r['status'].startswith('Ready'):
            used.add(r['new_name'].lower())
            continue
        if r['status'] in ('Name exists', 'Name twice', 'Invalid name'):
            if policy == 'skip':
                r['status'] = 'Skipped'
                continue
            base = r['new_name']
            for ch in BAD_CHARS:
                base = base.replace(ch, '-')
            base = base.strip() or 'View'
            n = 1
            cand = base
            while cand.lower() in used:
                n += 1
                cand = '{0} ({1})'.format(base, n)
            r['new_name'] = cand
            r['status'] = 'Ready'
            r['note'] = 'renamed automatically'
            used.add(cand.lower())
    return rows


def position_center(pos_text, sheet_min, sheet_max, vw, vh):
    """centre point (feet) for a viewport of size vw x vh on a sheet outline; pos_text is a preset or 'x;y' (mm from the
    sheet's lower-left corner = centre of the viewport)"""
    (u0, v0), (u1, v1) = sheet_min, sheet_max
    m = MARGIN_MM / MM
    t = (pos_text or 'Centre').strip()
    low = t.lower()
    if re.match(r'^-?[\d.]+\s*[;,]\s*-?[\d.]+$', t):
        x, y = [float(p) for p in re.split(r'[;,]', t)]
        return (u0 + x / MM, v0 + y / MM)
    cx, cy = (u0 + u1) / 2.0, (v0 + v1) / 2.0
    if 'top' in low:
        cy = v1 - m - vh / 2.0
    elif 'bottom' in low:
        cy = v0 + m + vh / 2.0
    if 'left' in low:
        cx = u0 + m + vw / 2.0
    elif 'right' in low:
        cx = u1 - m - vw / 2.0
    return (cx, cy)


REPORT_COLUMNS = [('Source View', 'src_name'), ('New View Name', 'new_name'), ('Duplication Type', 'dtype_text'),
                  ('Sheet Number', 'sheet_no'), ('Sheet Name', 'sheet_name'), ('Viewport Position', 'vp_pos'),
                  ('Created View ID', 'view_id'), ('Status', 'status'), ('Error or Warning', 'note')]


def report_lines(rows):
    out = []
    for r in rows:
        d = dict(r)
        d['dtype_text'] = DTYPE_TEXT.get(r['dtype'], r['dtype'])
        d['view_id'] = '' if r.get('view_id') is None else str(r['view_id'])
        out.append([('' if d.get(k) is None else u'{0}'.format(d.get(k))) for _h, k in REPORT_COLUMNS])
    return out


def write_report(rows, folder, name='Duplicate_Views_Report.csv'):
    """CSV for Excel (utf-8 with BOM). Returns the path written."""
    import os
    import io
    if not os.path.isdir(folder):
        os.makedirs(folder)
    lines = [[h for h, _k in REPORT_COLUMNS]] + report_lines(rows)

    def esc(c):
        c = u'{0}'.format(c).replace(u'"', u'""')
        return u'"' + c + u'"'
    text = u'\r\n'.join(u','.join(esc(c) for c in ln) for ln in lines) + u'\r\n'
    path = os.path.join(folder, name)
    try:
        with io.open(path, 'w', encoding='utf-8-sig', newline='') as fh:
            fh.write(text)
    except IOError:                                  # file open in Excel/WPS: write a second file
        path = os.path.join(folder, name.replace('.csv', '_2.csv'))
        with io.open(path, 'w', encoding='utf-8-sig', newline='') as fh:
            fh.write(text)
    return path


# ---------------------------------------------------------------- Revit part
def collect_sources(doc):
    """views that can be duplicated -> list of dict(view, id, name, label, level, vtype)"""
    out = []
    for v in FilteredElementCollector(doc).OfClass(View):
        try:
            if v.IsTemplate or isinstance(v, ViewSheet):
                continue
            if not v.CanViewBeDuplicated(ViewDuplicateOption.Duplicate):
                continue
            lvl = ''
            try:
                g = v.GenLevel
                lvl = g.Name if g else ''
            except Exception:
                pass
            vt = str(v.ViewType)
            out.append({'view': v, 'id': eid(v), 'name': v.Name, 'level': lvl, 'vtype': vt,
                        'label': u'{0}:  {1}'.format(vt, v.Name)})
        except Exception:
            continue
    out.sort(key=lambda d: (d['vtype'], d['name'].lower()))
    return out


def existing_view_names(doc):
    names = set()
    for v in FilteredElementCollector(doc).OfClass(View):
        try:
            if not isinstance(v, ViewSheet):
                names.add(v.Name)
        except Exception:
            pass
    return names


def view_templates(doc):
    out = []
    for v in FilteredElementCollector(doc).OfClass(View):
        try:
            if v.IsTemplate:
                out.append((v.Name, v))
        except Exception:
            pass
    out.sort(key=lambda t: t[0].lower())
    return out


def all_sheets(doc):
    out = []
    for s in FilteredElementCollector(doc).OfClass(ViewSheet):
        try:
            if not s.IsPlaceholder:
                out.append(s)
        except Exception:
            out.append(s)
    out.sort(key=lambda s: s.SheetNumber)
    return out


def title_blocks(doc):
    out = []
    for fs in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_TitleBlocks).WhereElementIsElementType():
        try:
            out.append(('{0} : {1}'.format(fs.FamilyName, fs.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM).AsString()), fs))
        except Exception:
            pass
    out.sort(key=lambda t: t[0].lower())
    return out


def phases(doc):
    return [(p.Name, p) for p in doc.Phases]


def _opt(dtype):
    return {'DUP': ViewDuplicateOption.Duplicate, 'DETAIL': ViewDuplicateOption.WithDetailing,
            'DEP': ViewDuplicateOption.AsDependent}[dtype]


def _set_view_options(v, o, notes):
    """scale / detail level / discipline / phase / template - one at a time, a failure becomes a warning"""
    if o.get('scale'):
        try:
            v.Scale = int(o['scale'].split(':')[1])
        except Exception:
            notes.append('scale not changed (view or its template controls it)')
    if o.get('detail'):
        try:
            v.DetailLevel = {'Coarse': ViewDetailLevel.Coarse, 'Medium': ViewDetailLevel.Medium,
                             'Fine': ViewDetailLevel.Fine}[o['detail']]
        except Exception:
            notes.append('detail level not changed')
    if o.get('discipline') in DISC_VALUE:
        try:
            v.get_Parameter(BuiltInParameter.VIEW_DISCIPLINE).Set(DISC_VALUE[o['discipline']])
        except Exception:
            notes.append('discipline not changed')
    if o.get('phase') is not None:
        try:
            v.get_Parameter(BuiltInParameter.VIEW_PHASE).Set(o['phase'].Id)
        except Exception:
            notes.append('phase not changed')
    if o.get('template') is not None:
        try:
            if v.IsValidViewTemplate(o['template'].Id):
                v.ViewTemplateId = o['template'].Id
            else:
                notes.append('view template "{0}" does not fit this view type - not applied'.format(o['template'].Name))
        except Exception as ex:
            notes.append('view template not applied: {0}'.format(ex))
        try:
            if o.get('scale') and v.Scale != int(o['scale'].split(':')[1]):
                notes.append('the view template controls the scale - your scale was overridden')
            if o.get('detail') and str(v.DetailLevel) != o['detail']:
                notes.append('the view template controls the detail level - yours was overridden')
        except Exception:
            pass


def _view_ids(doc):
    return set(eid(v) for v in FilteredElementCollector(doc).OfClass(View))


def _duplicate(doc, src, opt):
    """copies the view; returns (view, '') or (None, reason). Revit sometimes gives back no id (seen in a
    work-shared model 2026-12-06), so the new view is also looked for by comparing the view ids before and after,
    and a plain Duplicate is tried when Duplicate with Detailing gives nothing."""
    tries = [opt]
    if opt == ViewDuplicateOption.WithDetailing and src.CanViewBeDuplicated(ViewDuplicateOption.Duplicate):
        tries.append(ViewDuplicateOption.Duplicate)
    last = ''
    for k, o in enumerate(tries):
        before = _view_ids(doc)
        try:
            nid = src.Duplicate(o)
        except Exception as ex:
            last = u'Revit refused to copy the view: {0}'.format(ex)
            continue
        v = None
        try:
            if nid is not None and nid != ElementId.InvalidElementId:
                v = doc.GetElement(nid)
        except Exception:
            v = None
        if v is None:
            new = [doc.GetElement(mkid(i)) for i in (_view_ids(doc) - before)]
            new = [n for n in new if n is not None and not isinstance(n, ViewSheet)]
            if len(new) == 1:
                v = new[0]
        if v is not None:
            return v, ('' if k == 0 else 'made as plain Duplicate - Duplicate with Detailing gave no view')
        last = ('Revit made no copy of this view (it gave back no view id). In a work-shared model the view or its '
                'tags / detail lines may be borrowed by someone else - ask them to sync, or try plain Duplicate')
    return None, last


def create_views(doc, rows, o):
    """creates the views of every row with status Ready* (no view yet). o = options dict. One undo step."""
    todo = [r for r in rows if not r.get('view_id') and r['status'].startswith('Ready')]
    if not todo:
        return 0
    tg = TransactionGroup(doc, 'D18 Duplicate views')
    tg.Start()
    made = 0
    try:
        for r in todo:
            src = doc.GetElement(mkid(r['src_id']))
            if src is None:
                r['status'] = 'Error'
                r['note'] = 'the source view no longer exists'
                continue
            opt = _opt(r['dtype'])
            if r['dtype'] == 'DEP':
                try:
                    if src.GetPrimaryViewId() != ElementId.InvalidElementId:
                        r['status'] = 'Not created'
                        r['note'] = 'the source is itself a dependent view - a dependent view cannot be duplicated as dependent'
                        continue
                except Exception:
                    pass
            if not src.CanViewBeDuplicated(opt):
                r['status'] = 'Not created'
                r['note'] = '{0} is not possible for this view type ({1})'.format(DTYPE_TEXT[r['dtype']], src.ViewType)
                continue
            t = Transaction(doc, 'D18 duplicate ' + r['new_name'])
            t.Start()
            try:
                v, how = _duplicate(doc, src, opt)
                if v is None:
                    raise Exception(how)
                v.Name = r['new_name']
                nid = v.Id
                notes = [how] if how else []
                _set_view_options(v, o, notes)
                t.Commit()
                r['view_id'] = eid(nid)
                r['status'] = 'Created'
                r['note'] = '; '.join(notes)
                made += 1
            except Exception as ex:
                try:
                    t.RollBack()
                except Exception:
                    pass
                r['status'] = 'Error'
                r['note'] = u'{0}'.format(ex)
        tg.Assimilate()
    except Exception:
        tg.RollBack()
        raise
    return made


def place_views(doc, rows, tb_symbol, sheet_name_from_view=True):
    """places every created view that has a target sheet. A sheet number that does not exist yet becomes a new sheet.
    A view that is already on a sheet is never placed twice. One undo step."""
    todo = [r for r in rows if r.get('view_id') and (r.get('sheet') or '').strip() and r['status'] in ('Created', 'Not placed')]
    if not todo:
        return 0
    sheets = dict((s.SheetNumber.upper(), s) for s in all_sheets(doc))
    tg = TransactionGroup(doc, 'D18 Place views on sheets')
    tg.Start()
    placed = 0
    try:
        for r in todo:
            num = r['sheet'].strip()
            v = doc.GetElement(mkid(r['view_id']))
            t = Transaction(doc, 'D18 place ' + r['new_name'])
            t.Start()
            try:
                if v is None:
                    raise Exception('the created view no longer exists')
                sh = sheets.get(num.upper())
                new_sheet = False
                if sh is None:
                    tid = tb_symbol.Id if tb_symbol is not None else ElementId.InvalidElementId
                    sh = ViewSheet.Create(doc, tid)
                    sh.SheetNumber = num
                    if sheet_name_from_view:
                        sh.Name = r['new_name']
                    sheets[num.upper()] = sh
                    new_sheet = True
                if not Viewport.CanAddViewToSheet(doc, sh.Id, v.Id):
                    raise Exception('this view is already on a sheet or cannot be placed on a sheet')
                already = len(list(sh.GetAllViewports()))
                vp = Viewport.Create(doc, sh.Id, v.Id, XYZ(0, 0, 0))
                box = vp.GetBoxOutline()
                vw = box.MaximumPoint.X - box.MinimumPoint.X
                vh = box.MaximumPoint.Y - box.MinimumPoint.Y
                ol = sh.Outline
                cx, cy = position_center(r.get('pos') or 'Centre', (ol.Min.U, ol.Min.V), (ol.Max.U, ol.Max.V), vw, vh)
                vp.SetBoxCenter(XYZ(cx, cy, 0))
                t.Commit()
                r['sheet_no'] = sh.SheetNumber
                r['sheet_name'] = sh.Name
                r['vp_pos'] = r.get('pos') or 'Centre'
                r['status'] = 'Placed'
                warn = []
                if new_sheet:
                    warn.append('new sheet created')
                if already:
                    warn.append('sheet already had {0} view(s) - check for overlap'.format(already))
                if r.get('note'):
                    warn.insert(0, r['note'])
                r['note'] = '; '.join(warn)
                placed += 1
            except Exception as ex:
                try:
                    t.RollBack()
                except Exception:
                    pass
                r['status'] = 'Not placed'
                r['note'] = u'{0}'.format(ex)
        tg.Assimilate()
    except Exception:
        tg.RollBack()
        raise
    return placed
