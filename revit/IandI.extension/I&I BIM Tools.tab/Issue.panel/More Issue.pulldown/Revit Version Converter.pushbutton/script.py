# -*- coding: utf-8 -*-
# I&I BIM Tools licence check (added by the I&I build - do not remove)
from iilic_core import require as _iandi_require
_iandi_require('Revit Version Converter', 'E', 'Revit Version Converter')
"""Revit Version Converter: export levels, grids and basic walls in the newer Revit, import them in the older one.
BATCH does many files: upgraded copies (to this Revit), IFC export / open, the transfer files, or CAD (DWG / DXF)
saved in another AutoCAD version.
Nothing is written or changed before a Yes on the confirmation message. It never saves or syncs the open project."""
import os
import time
import traceback

import clr
clr.AddReference('System')
clr.AddReference('System.Windows.Forms')
clr.AddReference('System.Drawing')
import System
import System.Windows.Forms as WF

import rvc_batch as batch
import rvc_cad as cad
import rvc_core as core
import rvc_revit as rv
import rvc_window as window

TITLE = 'I&I BIM Tools - Revit Version Converter'


def message(text, icon=None):
    WF.MessageBox.Show(text, TITLE, WF.MessageBoxButtons.OK, icon or WF.MessageBoxIcon.Information)


def confirm(text):
    """the safe answer (No) is the default"""
    return WF.MessageBox.Show(text, TITLE + ' - please confirm', WF.MessageBoxButtons.YesNo,
                              WF.MessageBoxIcon.Question,
                              WF.MessageBoxDefaultButton.Button2) == WF.DialogResult.Yes


def documents():
    return System.Environment.GetFolderPath(System.Environment.SpecialFolder.MyDocuments)


def pick(dialog, title, file_name=None):
    dialog.Title = title
    dialog.Filter = 'Transfer file (*.json)|*.json'
    dialog.InitialDirectory = documents()
    if file_name:
        dialog.FileName = file_name
    return dialog.FileName if dialog.ShowDialog() == WF.DialogResult.OK else None


def safe_name(text):
    return ''.join('_' if c in '\\/:*?"<>|' else c for c in text).strip() or 'project'


def run_export(doc, choice):
    running = u'%s' % doc.Application.VersionNumber
    target = choice['target']
    if int(target) >= int(running) and not confirm(
            'Revit %s is not older than this Revit %s. Revit %s can open an older project directly, so a transfer '
            'is normally not needed.\n\nContinue anyway?' % (target, running, target)):
        return
    data = rv.collect(doc, target)
    path = pick(WF.SaveFileDialog(), 'Save the transfer file',
                '%s_IIBIM_transfer_for_%s.json' % (safe_name(doc.Title), target))
    if not path:
        return
    text = u'Write this transfer file?\n%s\n\nFrom Revit %s, meant for Revit %s:\n%s' % (
        path, running, target, core.counts_text(data))
    text += u'\n\nFloors, family instances and materials are listed in the file for reference only.'
    text += core.bullet('Left out or changed:', data['notices'], 8)
    text += u'\n\nThe project itself is not changed.'
    if not confirm(text):
        return
    core.write_json(path, data)
    message(u'Transfer file written:\n%s\n\nNext: open a new project in Revit %s, press this button and choose '
            u'"Step 2: Import into this project".' % (path, target))


def run_import(doc, choice):
    if not (choice['levels'] or choice['grids'] or choice['walls']):
        raise core.UserError('Tick at least one thing to create.')
    if doc.IsWorkshared:
        raise core.UserError('This project is workshared (central or local). The import is only for a new, separate '
                             'project, so nothing was done.')
    if doc.IsReadOnly:
        raise core.UserError('This project is read only.')
    path = pick(WF.OpenFileDialog(), 'Open the transfer file')
    if not path:
        return
    data = core.read_json(path)
    running = u'%s' % doc.Application.VersionNumber
    plan = core.plan_import(data, rv.existing(doc), choice['levels'], choice['grids'], choice['walls'])
    plan['warnings'] = core.version_note(data.get('source_revit'), data.get('destination_revit'),
                                         running) + plan['warnings']
    total = len(plan['levels']) + len(plan['grids']) + len(plan['walls'])
    details = core.bullet('Warnings:', plan['warnings'], 5) + core.bullet('Will be skipped:', plan['skipped'], 6)
    if not total:
        message(u'There is nothing new to create. The project was not changed.' + details)
        return
    report_path = os.path.splitext(path)[0] + '_import_report.txt'
    question = (u'Add to the project "%s"?\n\n  levels: %d\n  grids: %d\n  walls: %d%s\n\n'
                u'A report is written next to the transfer file:\n%s\n\n'
                u'The project is not saved. One Undo (Ctrl+Z) reverses the import.') % (
        doc.Title, len(plan['levels']), len(plan['grids']), len(plan['walls']), details, report_path)
    if not confirm(question):
        return
    made, errors = rv.apply_plan(doc, plan)
    summary = u'Created: %d level(s), %d grid(s), %d wall(s).' % (made['levels'], made['grids'], made['walls'])
    lines = [TITLE, u'File: %s' % path, u'Project: %s (Revit %s)' % (doc.Title, running),
             u'Source: Revit %s' % data.get('source_revit'), summary]
    for heading, items in (('Errors', errors), ('Warnings', plan['warnings']), ('Skipped', plan['skipped']),
                           ('Left out by the export', data.get('notices') or [])):
        lines += [u'', heading + u':'] + [u'- %s' % t for t in items]
    try:
        core.write_text(report_path, u'\n'.join(lines))
        saved = u'Report: ' + report_path
    except (IOError, OSError) as ex:
        saved = u'The report file could not be written: %s' % ex
    message(u'%s%s\n\nNew levels have no plan views yet. Check wall joins, heights and positions before using the '
            u'project.\n\n%s' % (summary, core.bullet('Failed:', errors, 6), saved))


def pick_many(title, kind):
    dialog = WF.OpenFileDialog()
    dialog.Title = title
    dialog.Filter = kind
    dialog.Multiselect = True
    dialog.InitialDirectory = documents()
    return list(dialog.FileNames) if dialog.ShowDialog() == WF.DialogResult.OK else []


def pick_folder(text):
    dialog = WF.FolderBrowserDialog()
    dialog.Description = text
    return dialog.SelectedPath if dialog.ShowDialog() == WF.DialogResult.OK else None


def pick_template(app):
    dialog = WF.OpenFileDialog()
    dialog.Title = 'Project template for the new projects (it needs the same wall type names)'
    dialog.Filter = 'Revit template (*.rte)|*.rte'
    default = app.DefaultProjectTemplate
    if default and os.path.isfile(default):
        dialog.InitialDirectory = os.path.dirname(default)
        dialog.FileName = os.path.basename(default)
    return dialog.FileName if dialog.ShowDialog() == WF.DialogResult.OK else None


def names(rows, limit=8):
    return [os.path.basename(r[0]) + (u': ' + r[1] if r[1] else u'') for r in rows[:limit]]


def run_cad(choice):
    console = cad.find_console()
    if not console:
        raise core.UserError('CAD conversion needs full AutoCAD on this PC (accoreconsole.exe was not found; AutoCAD LT '
                             'does not have it).')
    kind, year = choice['cad']
    files = pick_many('Select the drawings to convert', 'AutoCAD drawings (*.dwg;*.dxf)|*.dwg;*.dxf')
    if not files:
        return
    out_dir = pick_folder('Folder for the converted drawings (nothing there is overwritten)')
    if not out_dir:
        return
    todo, skipped = cad.prepare(files, out_dir, kind, year)
    if not todo:
        message(u'None of the files can be done. Nothing was changed.' + core.bullet('Skipped:', names(skipped), 8))
        return
    question = u'Save %d drawing(s) as %s in:\n%s%s%s\n\nThe source files are not changed. Revit waits until done.' % (
        len(todo), cad.label(kind, year), out_dir, core.bullet('Files:', [os.path.basename(p) for p, _d in todo], 8),
        core.bullet('Will be skipped:', names(skipped), 6))
    if not confirm(question):
        return
    results = cad.execute(console, todo, kind, year)
    report_path = os.path.join(out_dir, 'IIBIM_cad_report_%s.txt' % time.strftime('%Y%m%d_%H%M%S'))
    try:
        core.write_text(report_path, batch.report(u'CAD to %s %s' % (kind.upper(), year), u'-', out_dir, results,
                                                  skipped))
        saved = u'Report: ' + report_path
    except (IOError, OSError) as ex:
        saved = u'The report file could not be written: %s' % ex
    done = len([r for r in results if r[1] == 'done'])
    bad = [(r[0], r[2]) for r in results if r[1] != 'done']
    message(u'Done: %d of %d file(s).%s\n\nXrefs and images are not converted unless you select them too.\n\n%s' % (
        done, len(files), core.bullet('Not done:', names(bad + skipped), 6), saved))


def run_batch(doc, choice):
    app = doc.Application
    running = u'%s' % app.VersionNumber
    mode = choice['batch']
    if mode == 'cad':
        run_cad(choice)
        return
    if mode == batch.DOWN_IMPORT and not (choice['levels'] or choice['grids'] or choice['walls']):
        raise core.UserError('Tick at least one thing to create.')
    if mode == batch.DOWN_IMPORT:
        files = pick_many('Select the transfer files', 'Transfer file (*.json)|*.json')
    elif mode == batch.IFC_OPEN:
        files = pick_many('Select the IFC files', 'IFC file (*.ifc)|*.ifc')
    elif mode == batch.UP:
        files = pick_many('Select the older projects / families to upgrade', 'Revit files (*.rvt;*.rfa)|*.rvt;*.rfa')
    else:
        files = pick_many('Select the projects to export', 'Revit project (*.rvt)|*.rvt')  # transfer or IFC
    if not files:
        return
    out_dir = pick_folder('Folder for the new files (nothing there is overwritten)')
    if not out_dir:
        return
    settings = {'target': choice['target'], 'levels': choice['levels'], 'grids': choice['grids'],
                'walls': choice['walls'], 'template': None}
    if mode == batch.DOWN_IMPORT:
        settings['template'] = pick_template(app)
        if not settings['template']:
            return
    todo, skipped = batch.prepare(app, mode, files, out_dir, running, choice['target'])
    if not todo:
        message(u'None of the files can be done. Nothing was changed.' + core.bullet('Skipped:', names(skipped), 8))
        return
    what = {batch.UP: u'Open %d file(s) and save upgraded Revit %s copies' % (len(todo), running),
            batch.DOWN_EXPORT: u'Open %d project(s) and write transfer files for Revit %s' % (len(todo), choice['target']),
            batch.DOWN_IMPORT: u'Make %d new Revit %s project(s)' % (len(todo), running),
            batch.IFC_EXPORT: u'Open %d project(s) and export IFC files' % len(todo),
            batch.IFC_OPEN: u'Open %d IFC file(s) and save new Revit %s projects' % (len(todo), running)}[mode]
    question = u'%s in:\n%s%s%s\n\nThe source files are not saved. Revit is busy until all files are done.' % (
        what, out_dir, core.bullet('Files:', [os.path.basename(p) for p, _d in todo], 8),
        core.bullet('Will be skipped:', names(skipped), 6))
    if not confirm(question):
        return
    results = batch.execute(app, mode, todo, settings)
    report_path = os.path.join(out_dir, 'IIBIM_batch_report_%s.txt' % time.strftime('%Y%m%d_%H%M%S'))
    try:
        core.write_text(report_path, batch.report(mode, running, out_dir, results, skipped))
        saved = u'Report: ' + report_path
    except (IOError, OSError) as ex:
        saved = u'The report file could not be written: %s' % ex
    done = len([r for r in results if r[1] == 'done'])
    bad = [(r[0], r[2]) for r in results if r[1] != 'done']
    after = {batch.IFC_EXPORT: u'\n\nNext: in the lower Revit choose "Step 2: Open IFC".',
             batch.IFC_OPEN: u'\n\nCheck the new projects: views, sheets and dimensions do not come, and some items '
                             u'cannot be edited.'}.get(mode, u'') if done else u''
    message(u'Done: %d of %d file(s).%s%s\n\n%s' % (done, len(files), core.bullet('Not done:', names(bad + skipped), 6),
                                                    after, saved))


def main():
    try:
        uidoc = __revit__.ActiveUIDocument
        if uidoc is None:
            raise core.UserError('Open a project first.')
        doc = uidoc.Document
        if doc.IsFamilyDocument:
            raise core.UserError('This tool works in a project, not in the family editor.')
        choice = window.ask(u'%s' % doc.Application.VersionNumber)
        if choice is None:
            return
        if choice['mode'] == 'batch':
            run_batch(doc, choice)
        elif choice['mode'] == 'export':
            run_export(doc, choice)
        else:
            run_import(doc, choice)
    except core.UserError as ex:
        message(u'%s' % ex, WF.MessageBoxIcon.Warning)
    except Exception:
        message('The tool stopped with an error. An unfinished import is rolled back.\n\n' + traceback.format_exc(),
                WF.MessageBoxIcon.Error)


# no script.exit() here: after a change pyRevit would roll the whole command back
if __name__ == '__main__':
    main()
