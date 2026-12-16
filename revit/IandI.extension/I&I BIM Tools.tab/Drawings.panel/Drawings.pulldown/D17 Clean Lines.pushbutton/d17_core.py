# -*- coding: utf-8 -*-
# =====================================================================
#  D17 CLEAN LINES   (Revit 2022 - 2026)   v1
#  Removes unwanted LINES only - nothing else:
#    1 CURRENT VIEW  - Detail Lines of the active view
#    2 VISIBLE VIEWS - Detail Lines of every view that is OPEN (a tab in Revit's drawing area)
#    3 ALL VIEWS     - Detail Lines of every view of the project (plans, sections, drafting views, legends, sheets)
#    4 MODEL LINES   - Model Lines of the project (separate option)
#  PREVIEW counts what would go, DELETE asks for confirmation, then reports the deleted total.
#  Only elements of the Revit category "Lines" that are DetailLine / ModelLine type are touched. Walls, doors, windows,
#  dimensions, text, grids, room / area separation lines, stair / railing paths ... are never selected.
#  Lines that are pinned, or members of a group, are skipped and reported (never forced).
#  Works in pyRevit (IronPython 2.7) and Dynamo (CPython3); ElementId.Value / IntegerValue both handled.
# =====================================================================
import clr
import traceback
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import (FilteredElementCollector, BuiltInCategory, CurveElement, DetailCurve, ModelCurve, Transaction,
                               TransactionGroup, SubTransaction, ElementId, View)
from System.Collections.Generic import List

D17_TITLE = 'D17 Clean Lines'


def idv(eid):
    try:
        return int(eid.Value)
    except Exception:
        return int(eid.IntegerValue)


LINES_CAT = int(BuiltInCategory.OST_Lines)


def _is_line_category(e):
    try:
        c = e.Category
        return c is not None and idv(c.Id) == LINES_CAT
    except Exception:
        return False


def _kind(e):
    """'DETAIL' / 'MODEL' / None - the Revit line classes only (a DetailLine, DetailArc ... or a ModelLine, ModelArc ...)"""
    if not _is_line_category(e):
        return None
    if isinstance(e, DetailCurve):
        return 'DETAIL'
    if isinstance(e, ModelCurve):
        n = e.GetType().Name
        if n in ('SymbolicCurve',):
            return None
        return 'MODEL'
    return None


def _in_group(e):
    try:
        return e.GroupId is not None and idv(e.GroupId) > 0
    except Exception:
        return False


def _pinned(e):
    try:
        return bool(e.Pinned)
    except Exception:
        return False


def view_of(doc, e):
    try:
        v = doc.GetElement(e.OwnerViewId)
        return v
    except Exception:
        return None


def collect(doc, uidoc, S):
    """-> {'detail_view': [...], 'detail_all': [...], 'model': [...], 'skipped': [...], 'views': n}  (de-duplicated by id)"""
    out = {'detail': {}, 'model': {}, 'skipped': [], 'views': set(), 'view_name': '', 'visible_n': 0}
    want_cv = S['current_view']
    want_av = S['all_views']
    want_vv = S['visible_views']
    want_ml = S['model_lines']
    active = None
    try:
        active = uidoc.ActiveView if uidoc is not None else doc.ActiveView
    except Exception:
        active = doc.ActiveView
    if want_cv:
        if active is None or active.IsTemplate:
            out['skipped'].append('Current view: no usable active view.')
        else:
            out['view_name'] = active.Name
            for e in FilteredElementCollector(doc, active.Id).OfClass(CurveElement):
                if _kind(e) == 'DETAIL' and idv(e.OwnerViewId) == idv(active.Id):
                    out['detail'][idv(e.Id)] = e
                    out['views'].add(idv(active.Id))
    if want_vv:
        open_ids = []
        try:
            for uv in uidoc.GetOpenUIViews():
                open_ids.append(idv(uv.ViewId))
        except Exception:
            pass
        if not open_ids and active is not None:
            open_ids.append(idv(active.Id))
        seen = set(open_ids)
        for e in FilteredElementCollector(doc).OfClass(CurveElement):
            if _kind(e) == 'DETAIL' and idv(e.OwnerViewId) in seen:
                out['detail'][idv(e.Id)] = e
                out['views'].add(idv(e.OwnerViewId))
        out['visible_n'] = len(seen)
    if want_av:
        for e in FilteredElementCollector(doc).OfClass(CurveElement):
            if _kind(e) == 'DETAIL':
                out['detail'][idv(e.Id)] = e
                out['views'].add(idv(e.OwnerViewId))
    if want_ml:
        for e in FilteredElementCollector(doc).OfClass(CurveElement):
            if _kind(e) == 'MODEL':
                out['model'][idv(e.Id)] = e
    # what cannot be deleted
    for key in ('detail', 'model'):
        for i in list(out[key].keys()):
            e = out[key][i]
            if _pinned(e):
                out['skipped'].append('%s line id %d is pinned - skipped' % (key.title(), i))
                del out[key][i]
            elif _in_group(e):
                out['skipped'].append('%s line id %d is inside a group - skipped' % (key.title(), i))
                del out[key][i]
    return out


def _confirm_default(text):
    """Yes / No question. Revit TaskDialog with two command links (no enum flags - those fail in Dynamo's CPython3);
    falls back to a Windows message box. RAISES when no box can be shown (never silently answers No)."""
    err = ''
    try:
        clr.AddReference('RevitAPIUI')
        from Autodesk.Revit.UI import TaskDialog, TaskDialogCommandLinkId, TaskDialogResult
        td = TaskDialog(D17_TITLE)
        td.MainInstruction = 'Delete these lines?'
        td.MainContent = text + '\n\nThis can be undone with Ctrl+Z.'
        td.AddCommandLink(TaskDialogCommandLinkId.CommandLink1, 'Yes - delete them')
        td.AddCommandLink(TaskDialogCommandLinkId.CommandLink2, 'No - keep everything')
        return td.Show() == TaskDialogResult.CommandLink1
    except Exception as ex:
        err = 'TaskDialog: %s' % ex
    try:
        clr.AddReference('PresentationFramework')
        from System.Windows import MessageBox, MessageBoxButton, MessageBoxResult
        r = MessageBox.Show(D17_TITLE + '\n\nDelete these lines?\n\n' + text, D17_TITLE, MessageBoxButton.YesNo)
        return r == MessageBoxResult.Yes
    except Exception as ex2:
        raise Exception('no question box could be shown (%s; MessageBox: %s)' % (err, ex2))


def d17_run(doc, uidoc, S, confirm=None):
    """S = {'current_view','all_views','model_lines': bool, 'preview': bool, 'delete': bool}. -> list of report lines.
    preview True (or delete False) = count only.  delete True = ask, then delete."""
    s = {'current_view': False, 'visible_views': False, 'all_views': False, 'model_lines': False, 'preview': True, 'delete': False,
         'ask': True}
    s.update(S or {})
    S = s
    out = ['%s  -  %s' % (D17_TITLE, doc.Title)]
    if not (S['current_view'] or S['visible_views'] or S['all_views'] or S['model_lines']):
        out.append('Nothing selected: tick Current View, Visible Views, All Views and / or Model Lines.')
        return out
    try:
        found = collect(doc, uidoc, S)
    except Exception as ex:
        out.append('FAILED while counting: %s' % ex)
        out.append(traceback.format_exc())
        return out
    nd, nm = len(found['detail']), len(found['model'])
    if S['visible_views'] and not S['all_views']:
        out.append('Detail Lines in the %d open (visible) view(s): %d  (in %d view(s) that have lines)' % (found['visible_n'], nd, len(found['views'])))
    if S['current_view'] and not S['all_views'] and not S['visible_views']:
        out.append('Detail Lines in the current view "%s": %d' % (found['view_name'], nd))
    if S['all_views']:
        out.append('Detail Lines in all views: %d  (in %d view(s))' % (nd, len(found['views'])))
    if S['model_lines']:
        out.append('Model Lines in the project: %d' % nm)
    out.append('TOTAL that will be deleted: %d' % (nd + nm))
    for x in found['skipped'][:10]:
        out.append('   skipped: ' + x)
    if len(found['skipped']) > 10:
        out.append('   ... %d more skipped' % (len(found['skipped']) - 10))
    if S['preview'] or not S['delete']:
        out.append('PREVIEW only - nothing was deleted. Set DELETE to run it.')
        return out
    total = nd + nm
    if total == 0:
        out.append('Nothing to delete.')
        return out
    text = ''
    if nd:
        text += 'Detail Lines: %d\n' % nd
    if nm:
        text += 'Model Lines: %d\n' % nm
    if S['ask']:
        ask = confirm if confirm is not None else _confirm_default
        try:
            answer = ask(text + 'Total: %d' % total)
        except Exception as ex:
            out.append('NOT DELETED - the question box could not be shown: %s' % ex)
            out.append('Set ASK BEFORE DELETE to False to delete without the question (check the count above first).')
            return out
        if not answer:
            out.append('Cancelled - you answered No (or closed the box). Nothing deleted.')
            return out
    ids = List[ElementId]()
    for e in list(found['detail'].values()) + list(found['model'].values()):
        ids.Add(e.Id)
    tg = TransactionGroup(doc, D17_TITLE)
    tg.Start()
    deleted = 0
    failed = 0
    guarded = 0
    t = None
    try:
        t = Transaction(doc, 'D17 delete lines')
        t.Start()
        res = doc.Delete(ids)
        if len(list(res)) > total:              # list() : Dynamo CPython3 returns a Python list (no .Count)
            # Revit would take other elements with the lines: undo that, then go line by line and keep only the safe ones
            t.RollBack()
            t = Transaction(doc, 'D17 delete lines (safe, one by one)')
            t.Start()
            for e in list(found['detail'].values()) + list(found['model'].values()):
                st = SubTransaction(doc)
                st.Start()
                try:
                    r = doc.Delete(e.Id)
                    if len(list(r)) > 1:
                        st.RollBack()
                        guarded += 1
                    else:
                        st.Commit()
                        deleted += 1
                except Exception:
                    try:
                        st.RollBack()
                    except Exception:
                        pass
                    failed += 1
            t.Commit()
        else:
            t.Commit()
            deleted = total
        tg.Assimilate()
    except Exception as ex:
        try:
            if t is not None and t.HasStarted() and not t.HasEnded():
                t.RollBack()                    # close the open transaction before the group
        except Exception:
            pass
        try:
            tg.RollBack()
        except Exception:
            pass
        out.append('FAILED: %s - nothing deleted.' % ex)
        out.append(traceback.format_exc())
        return out
    if guarded:
        out.append('KEPT %d line(s): deleting them would also have removed other elements (never done).' % guarded)
    out.append('DELETED: %d line(s)%s' % (deleted, ('  -  %d could not be deleted' % failed) if failed else ''))
    out.append('Ctrl+Z undoes it.')
    return out
