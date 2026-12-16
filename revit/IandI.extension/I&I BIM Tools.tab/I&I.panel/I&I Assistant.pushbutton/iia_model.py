# -*- coding: utf-8 -*-
"""I&I Assistant - reading the open model by words: list levels and plans, open a plan, select by category, name
or level ('select lift', 'select walls on level 2'), count, project summary, rooms, sheets, temporary hide /
isolate, and group / ungroup. Only grouping changes model elements (one transaction, one Undo); hide / isolate is
Revit's temporary view mode and 'show all' ends it."""
import difflib
import re

import iia_match

ASK_FILLER = set('show list read see tell get all the my me please pls plz what are is of in this model project '
                 'can you she also'.split())
GROUP_TAIL = re.compile(r'(?:\s+|^)(?:and\s+|then\s+)?(?:(?:make|create)\s+)?(?:a\s+|them\s+|it\s+)?group'
                        r'(?:\s+(?:it|them|selected|selection))?(?:\s+(?:named|name|called)\s+(?P<name>.+))?\s*$', re.I)
LEVEL = re.compile(r'(?:\b(?:on|in|at|from)\s+)?(?:the\s+)?\blevel\s+(?P<level>[a-z0-9\-]+)', re.I)
SKIP = set('named name called'.split())


def tokens(value):
    return re.findall(r'[a-z0-9]+', (u'%s' % value).lower())


SUMMARY_WORDS = set('read project model summary info about tell me my the this show please pls'.split())


MAKE_WORDS = set('create crete creat craete make new add'.split())
SHEET_FILLER = set('create crete creat craete make new add a an one the sheet sheets num number no it with and please pls she also '
                   'can do me i want need called named name title'.split())


def parse_sheet(said, all_words):
    """'create sheet 0001 [named Ground Floor Plan]'; 'create sheets' without a number stays a tool search"""
    have = set(all_words)
    if not have & MAKE_WORDS or not have & set(['sheet', 'sheets']):
        return None
    name, head = u'', said
    named = re.search(r'\b(?:named|called|name|title)\b\s*[:=]?\s*(.+)$', said, re.I)
    if named:
        name, head = named.group(1).strip(u' "\''), said[:named.start()]
    pieces = [p.strip(u'.,;:"\'#=') for p in head.split()]
    numbers = [p for p in pieces if re.search(r'\d', p)]
    others = [w for p in pieces if p and not re.search(r'\d', p) for w in tokens(p) if w not in SHEET_FILLER]
    if others:
        return None
    if len(numbers) == 1:
        return {'do': 'newsheet', 'number': numbers[0], 'name': name}
    if numbers or 'sheet' in have:
        return {'do': 'sheethelp'}
    return None


def parse_more(said, all_words, asked):
    """summary, rooms, sheets, count, hide / isolate / show all"""
    sheet = parse_sheet(said, all_words)
    if sheet is not None:
        return sheet
    have = set(all_words)
    if not have - SUMMARY_WORDS and (have & set(['summary', 'info'])
                                     or 'read' in have and have & set(['project', 'model'])):
        return {'do': 'summary'}
    if asked == ['rooms'] or asked == ['room']:
        return {'do': 'rooms'}
    if asked == ['sheets'] or asked == ['sheet']:
        return {'do': 'sheets'}
    if all_words[:2] == ['open', 'sheet'] and len(all_words) > 2:
        return {'do': 'opensheet', 'words': all_words[2:]}
    if u' '.join(all_words) in ('show all', 'unhide', 'unhide all', 'unisolate', 'reset view', 'reset isolate'):
        return {'do': 'showall'}
    count = re.match(r'^\s*(?:how many|count)\s+(.+?)(?:\s+(?:are there|do we have|in .*model))?\??\s*$', said, re.I)
    if count:
        job = parse(u'select ' + count.group(1))
        if job and job['do'] == 'select':
            job.update({'do': 'count', 'whole': True, 'group': None})
            return job
        return None
    if all_words[0] in ('isolate', 'hide') and len(all_words) > 1:
        if all_words[1:] in (['selected'], ['selection'], ['them'], ['it']):
            return {'do': all_words[0], 'selected': True}
        job = parse(u'select ' + u' '.join(said.split()[1:]))
        if job and job['do'] == 'select':
            job.update({'do': all_words[0], 'selected': False, 'group': None})
            return job
    return None


def parse(text):
    """None, or a job: {'do': 'levels' | 'plans' | 'open' | 'group' | 'ungroup' | 'select' | 'help', ...}"""
    said = u' '.join((u'%s' % text).split())
    low = said.lower()
    all_words = tokens(low)
    if not all_words:
        return None
    asked = [w for w in all_words if w not in ASK_FILLER]
    more = parse_more(said, all_words, asked)
    if more is not None:
        return more
    if asked in (['levels'], ['level']):
        return {'do': 'levels'}
    if asked in (['plans'], ['plan'], ['floor', 'plans'], ['views'], ['plans', 'levels'], ['levels', 'plans']):
        return {'do': 'plans'}
    if all_words[0] == 'open':
        rest = [w for w in all_words[1:] if w not in ('the', 'a', 'my', 'view')]
        if rest and ('level' in rest or 'plan' in rest) and rest != ['plan']:
            return {'do': 'open', 'words': [w for w in rest if w != 'plan']}
        return None
    if asked in (['ungroup'], ['un', 'group'], ['ungroup', 'it'], ['ungroup', 'selected']):
        return {'do': 'ungroup'}
    selecting = bool(set(all_words) & iia_match.SELECT_VERBS)
    tail = GROUP_TAIL.search(said)
    group = None
    if tail:
        group = {'name': (tail.group('name') or u'').strip()}
        before = said[:tail.start()].strip()
        if not selecting:
            if [w for w in tokens(before) if w not in ASK_FILLER and w not in ('make', 'create', 'a')]:
                return None                          # 'drawings group' etc: not ours
            return {'do': 'group', 'name': group['name']}
        said = before
    if not selecting:
        return None
    level = None
    found = LEVEL.search(said)
    if found:
        level = found.group('level').lower()
        said = said[:found.start()] + u' ' + said[found.end():]
    names, categories, whole, unknown = iia_match.select_command(said) or ([], [], False, [])
    # words left over are a name to look for ('lift'); digits count too ('select lift 2')
    extra = [w for w in tokens(said) if w.isdigit()]
    unknown = [w for w in unknown if w not in SKIP and w not in ('with', 'from', 'by', 'type', 'family', 'make',
                                                                 'then', 'group')] + extra
    if not names and not unknown and level is None:
        return {'do': 'help'}
    return {'do': 'select', 'kinds': names, 'categories': categories, 'whole': whole, 'named': unknown,
            'level': level, 'group': group}


# ------------------------------------------------------------------ in Revit
def _name(DB, element):
    try:
        return element.Name or u''
    except Exception:
        try:
            return DB.Element.Name.__get__(element) or u''
        except Exception:
            return u''


def _names(DB, doc, element):
    """every word of the element, type and family name"""
    words = tokens(_name(DB, element))
    try:
        kind = doc.GetElement(element.GetTypeId())
        if kind is not None:
            words += tokens(_name(DB, kind)) + tokens(getattr(kind, 'FamilyName', u''))
    except Exception:
        pass
    return words


def _levels(DB, doc):
    return sorted(DB.FilteredElementCollector(doc).OfClass(DB.Level).ToElements(), key=lambda l: l.Elevation)


def _plans(DB, doc):
    kinds = (DB.ViewType.FloorPlan, DB.ViewType.CeilingPlan, DB.ViewType.EngineeringPlan, DB.ViewType.AreaPlan)
    return sorted([v for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan).ToElements()
                   if not v.IsTemplate and v.ViewType in kinds], key=lambda v: (str(v.ViewType), _name(DB, v)))


def list_levels(DB, doc):
    levels = _levels(DB, doc)
    if not levels:
        return u'This model has no levels.'
    return u'%d level(s):\n' % len(levels) + u'\n'.join(
        u'- %s  (%d mm)' % (_name(DB, l), round(l.Elevation * 304.8)) for l in levels)


def list_plans(DB, doc, limit=30):
    plans = _plans(DB, doc)
    if not plans:
        return u'This model has no plan views.'
    lines = [u'- %s  [%s]' % (_name(DB, v), v.ViewType) for v in plans[:limit]]
    if len(plans) > limit:
        lines.append(u'- and %d more' % (len(plans) - limit))
    return u'%d plan view(s):\n' % len(plans) + u'\n'.join(lines) + u'\n\nSay "open plan <name>" to open one.'


def open_plan(DB, uidoc, words):
    doc = uidoc.Document
    plans = _plans(DB, doc)
    wanted = [w for w in words]
    exact = [v for v in plans if tokens(_name(DB, v)) == wanted]
    matches = exact or [v for v in plans if all(w in tokens(_name(DB, v)) for w in wanted)]
    if not matches and 'level' in wanted:            # by the level the plan belongs to
        matches = [v for v in plans if v.GenLevel is not None
                   and all(w in tokens(_name(DB, v.GenLevel)) for w in wanted)]
    if len(matches) > 1:
        floor = [v for v in matches if v.ViewType == DB.ViewType.FloorPlan]
        if len(floor) == 1:
            matches = floor
    if not matches:
        return u'I found no plan called "%s". Say "plans" to see them.' % u' '.join(words)
    if len(matches) > 1:
        return u'More than one plan fits. Say the full name:\n' + u'\n'.join(
            u'- %s  [%s]' % (_name(DB, v), v.ViewType) for v in matches[:12])
    uidoc.RequestViewChange(matches[0])
    return u'Opening plan: %s' % _name(DB, matches[0])


def find(DB, uidoc, job):
    """-> (elements, what, where, problem to say instead)"""
    doc = uidoc.Document
    level_ids = None
    if job['level'] is not None:
        hits = [l for l in _levels(DB, doc) if job['level'] in tokens(_name(DB, l))
                or job['level'] == u''.join(tokens(_name(DB, l)))]
        if not hits:
            return [], u'', u'', u'I found no level "%s". Say "levels" to see them.' % job['level']
        level_ids = [l.Id for l in hits]
    # a level can be asked from any view: search the whole model then
    whole = job['whole'] or level_ids is not None

    def collect(view):
        search = DB.FilteredElementCollector(doc, view) if view is not None else DB.FilteredElementCollector(doc)
        if job['categories']:
            out = []
            for category in job['categories']:
                one = DB.FilteredElementCollector(doc, view) if view is not None else DB.FilteredElementCollector(doc)
                out.extend(one.OfCategory(getattr(DB.BuiltInCategory, category))
                           .WhereElementIsNotElementType().ToElements())
            return out
        return [e for e in search.WhereElementIsNotElementType().ToElements()
                if e.Category is not None and e.Category.CategoryType == DB.CategoryType.Model]

    try:
        elements = collect(None if whole else uidoc.ActiveView.Id)
    except Exception:
        return [], u'', u'', u'This view cannot be searched. Open a plan or 3D view, or say "in project".'
    if level_ids is not None:
        elements = [e for e in elements if e.LevelId in level_ids]
    wanted = job['named']
    seen = set()
    if wanted:
        kept = []
        for e in elements:
            words = _names(DB, doc, e)
            seen.update(words)
            if all([w for w in words if w == n or (len(n) > 2 and w.startswith(n))] for n in wanted):
                kept.append(e)
        elements = kept
    what = u' and '.join(job['kinds']) or u'element(s)'
    if wanted:
        what += u' named "%s"' % u' '.join(wanted)
    where = (u'on level %s' % job['level']) if level_ids is not None else (u'in the project' if whole else u'in this view')
    if not elements:
        close = [difflib.get_close_matches(n, [w for w in seen if len(w) > 2], 1, 0.7) for n in wanted]
        if wanted and all(close):
            return [], what, where, u'I found no %s %s. Did you mean "%s"?' % (
                what, where, u' '.join(c[0] for c in close))
        hint = u'' if whole else u' Try adding "in project".'
        return [], what, where, u'I found no %s %s.%s' % (what, where, hint)
    return elements, what, where, None


def select(DB, uidoc, make_list, job):
    """selects (and then groups, if asked) -> what to say"""
    elements, what, where, problem = find(DB, uidoc, job)
    if problem:
        return problem
    ids = make_list([e.Id for e in elements])
    uidoc.Selection.SetElementIds(ids)
    message = u'Selected %d: %s %s.' % (len(elements), what, where)
    if job['group'] is None:
        return message + u' Press Esc to clear.'
    return message + u'\n' + group(DB, uidoc, job['group']['name'])


def group(DB, uidoc, name):
    doc = uidoc.Document
    ids = uidoc.Selection.GetElementIds()
    if ids.Count == 0:
        return u'Select something first, then say "make group".'
    if doc.IsReadOnly or doc.IsFamilyDocument:
        return u'Open a project that can be changed first.'
    transaction = DB.Transaction(doc, 'I&I Assistant: make group')
    transaction.Start()
    try:
        made = doc.Create.NewGroup(ids)
        if name:
            made.GroupType.Name = name
        label = _name(DB, made.GroupType)
        transaction.Commit()
    except Exception as ex:
        transaction.RollBack()
        return u'I could not make the group, so nothing changed: %s' % ex
    return u'Made group "%s" from %d element(s). To remove it, say "undo".' % (label, ids.Count)


def ungroup(DB, uidoc):
    doc = uidoc.Document
    groups = [e for e in [doc.GetElement(i) for i in uidoc.Selection.GetElementIds()] if isinstance(e, DB.Group)]
    if not groups:
        return u'Select a group first, then say "ungroup".'
    transaction = DB.Transaction(doc, 'I&I Assistant: ungroup')
    transaction.Start()
    try:
        for one in groups:
            one.UngroupMembers()
        transaction.Commit()
    except Exception as ex:
        transaction.RollBack()
        return u'I could not ungroup, so nothing changed: %s' % ex
    return u'Ungrouped %d group(s). To bring it back, say "undo".' % len(groups)


def count(DB, uidoc, job):
    elements, what, where, problem = find(DB, uidoc, job)
    return problem or u'There are %d: %s %s.' % (len(elements), what, where)


def hide(DB, uidoc, make_list, job):
    """Revit's temporary hide / isolate in the open view"""
    view = uidoc.ActiveView
    if job['selected']:
        ids = uidoc.Selection.GetElementIds()
        if ids.Count == 0:
            return u'Select something first.'
        what = u'the selection'
    else:
        elements, what, where, problem = find(DB, uidoc, dict(job, whole=False, level=job.get('level')))
        if problem:
            return problem
        ids = make_list([e.Id for e in elements])
    transaction = DB.Transaction(uidoc.Document, 'I&I Assistant: %s' % job['do'])
    transaction.Start()
    try:
        if job['do'] == 'isolate':
            view.IsolateElementsTemporary(ids)
        else:
            view.HideElementsTemporary(ids)
        transaction.Commit()
    except Exception as ex:
        transaction.RollBack()
        return u'This view cannot do that: %s' % ex
    return u'%s (temporary): %s. Say "show all" to bring everything back.' % (
        u'Isolated' if job['do'] == 'isolate' else u'Hidden', what)


def show_all(DB, uidoc):
    transaction = DB.Transaction(uidoc.Document, 'I&I Assistant: show all')
    transaction.Start()
    try:
        uidoc.ActiveView.DisableTemporaryViewMode(DB.TemporaryViewMode.TemporaryHideIsolate)
        transaction.Commit()
    except Exception as ex:
        transaction.RollBack()
        return u'This view cannot do that: %s' % ex
    return u'Temporary hide / isolate is off. Things hidden permanently stay hidden.'


def _of(DB, doc, category):
    return list(DB.FilteredElementCollector(doc).OfCategory(getattr(DB.BuiltInCategory, category))
                .WhereElementIsNotElementType().ToElements())


def summary(DB, doc):
    lines = [u'%s%s' % (doc.Title, u'  (central model copy)' if doc.IsWorkshared else u'')]
    lines.append(u'- Levels: %d' % len(_levels(DB, doc)))
    lines.append(u'- Plan views: %d' % len(_plans(DB, doc)))
    for label, category in ((u'Sheets', 'OST_Sheets'), (u'Rooms', 'OST_Rooms'), (u'Walls', 'OST_Walls'),
                            (u'Doors', 'OST_Doors'), (u'Windows', 'OST_Windows'), (u'Floors', 'OST_Floors'),
                            (u'Columns', 'OST_StructuralColumns'), (u'Grids', 'OST_Grids')):
        lines.append(u'- %s: %d' % (label, len(_of(DB, doc, category))))
    lines.append(u'- Warnings: %d' % len(list(doc.GetWarnings())))
    return u'\n'.join(lines)


def list_rooms(DB, doc, limit=40):
    rooms = sorted(_of(DB, doc, 'OST_Rooms'), key=lambda r: (_name(DB, r.Level) if r.Level else u'', _name(DB, r)))
    if not rooms:
        return u'This model has no rooms.'
    lines = [u'- %s  [%s]  %s' % (_name(DB, r), _name(DB, r.Level) if r.Level else u'not placed',
                                  u'%.1f sq m' % (r.Area * 0.09290304) if r.Area > 0 else u'no area')
             for r in rooms[:limit]]
    if len(rooms) > limit:
        lines.append(u'- and %d more' % (len(rooms) - limit))
    return u'%d room(s):\n' % len(rooms) + u'\n'.join(lines)


def _sheets(DB, doc):
    return sorted([s for s in _of(DB, doc, 'OST_Sheets')], key=lambda s: s.SheetNumber)


def list_sheets(DB, doc, limit=40):
    sheets = _sheets(DB, doc)
    if not sheets:
        return u'This model has no sheets.'
    lines = [u'- %s  %s' % (s.SheetNumber, _name(DB, s)) for s in sheets[:limit]]
    if len(sheets) > limit:
        lines.append(u'- and %d more' % (len(sheets) - limit))
    return u'%d sheet(s):\n' % len(sheets) + u'\n'.join(lines) + u'\n\nSay "open sheet <number>".'


def open_sheet(DB, uidoc, words):
    sheets = _sheets(DB, uidoc.Document)
    key = u''.join(words)
    matches = [s for s in sheets if u''.join(tokens(s.SheetNumber)) == key]
    matches = matches or [s for s in sheets if all(w in tokens(u'%s %s' % (s.SheetNumber, _name(DB, s)))
                                                   for w in words)]
    if not matches:
        return u'I found no sheet "%s". Say "sheets" to see them.' % u' '.join(words)
    if len(matches) > 1:
        return u'More than one sheet fits:\n' + u'\n'.join(
            u'- %s  %s' % (s.SheetNumber, _name(DB, s)) for s in matches[:12])
    uidoc.RequestViewChange(matches[0])
    return u'Opening sheet %s  %s' % (matches[0].SheetNumber, _name(DB, matches[0]))


def new_sheet(DB, uidoc, number, name):
    doc = uidoc.Document
    if doc.IsReadOnly or doc.IsFamilyDocument:
        return u'Open a project that can be changed first.'
    if [s for s in _sheets(DB, doc) if s.SheetNumber.lower() == number.lower()]:
        return u'Sheet %s already exists, so I made nothing. Say "open sheet %s".' % (number, number)
    blocks = list(DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_TitleBlocks)
                  .WhereElementIsElementType().ToElements())
    block = blocks[0] if blocks else None
    transaction = DB.Transaction(doc, 'I&I Assistant: create sheet')
    transaction.Start()
    try:
        if block is not None and not block.IsActive:
            block.Activate()
        sheet = DB.ViewSheet.Create(doc, block.Id if block is not None else DB.ElementId.InvalidElementId)
        sheet.SheetNumber = number
        if name:
            sheet.Name = name
        transaction.Commit()
    except Exception as ex:
        transaction.RollBack()
        return u'I could not make the sheet, so nothing changed: %s' % ex
    uidoc.RequestViewChange(sheet)
    if block is None:
        used = u'no title block (none is loaded)'
    else:
        used = u'title block "%s"%s' % (_name(DB, block),
                                        u' (the first of %d loaded)' % len(blocks) if len(blocks) > 1 else u'')
    return u'Made sheet %s%s with %s. To remove it, say "undo".' % (
        number, u'  ' + name if name else u'', used)


def run(DB, uidoc, make_list, job):
    if uidoc is None:
        return u'No project is open.'
    do = job['do']
    if do == 'levels':
        return list_levels(DB, uidoc.Document)
    if do == 'plans':
        return list_plans(DB, uidoc.Document)
    if do == 'open':
        return open_plan(DB, uidoc, job['words'])
    if do == 'select':
        return select(DB, uidoc, make_list, job)
    if do == 'group':
        return group(DB, uidoc, job['name'])
    if do == 'count':
        return count(DB, uidoc, job)
    if do in ('hide', 'isolate'):
        return hide(DB, uidoc, make_list, job)
    if do == 'showall':
        return show_all(DB, uidoc)
    if do == 'summary':
        return summary(DB, uidoc.Document)
    if do == 'rooms':
        return list_rooms(DB, uidoc.Document)
    if do == 'sheets':
        return list_sheets(DB, uidoc.Document)
    if do == 'newsheet':
        return new_sheet(DB, uidoc, job['number'], job['name'])
    if do == 'opensheet':
        return open_sheet(DB, uidoc, job['words'])
    return ungroup(DB, uidoc)
