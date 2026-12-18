# -*- coding: utf-8 -*-
"""Revit Version Converter - many files at once.
UP          open older .rvt / .rfa files and save upgraded COPIES (this Revit's version)
DOWN_EXPORT write a transfer file from each project, for an older Revit
DOWN_IMPORT make a new project from a template for each transfer file (run in the older Revit)
IFC_EXPORT  write an IFC file from each project (run in the higher Revit)
IFC_OPEN    open each IFC file and save it as a new project (run in the lower Revit)
Source files are never saved, nothing is overwritten, workshared (central / local) files are left alone."""
import os
import re

from Autodesk.Revit import DB

import rvc_core as core
import rvc_revit as rv

UP, DOWN_EXPORT, DOWN_IMPORT = 'up', 'down_export', 'down_import'
IFC_EXPORT, IFC_OPEN = 'ifc_export', 'ifc_open'
BACKUP = re.compile(r'\.\d{4}\.(rvt|rfa)$', re.I)


class Skip(Exception):
    """why a file is left out"""


def out_name(mode, path, running, target):
    name, ext = os.path.splitext(os.path.basename(path))
    if mode == UP:
        return u'%s_R%s%s' % (name, running, ext)
    if mode == DOWN_EXPORT:
        return u'%s_IIBIM_transfer_for_%s.json' % (name, target)
    if mode == IFC_EXPORT:
        return u'%s_from_R%s.ifc' % (name, running)
    name = re.sub(r'_IIBIM_transfer_for_\d{4}$' if mode == DOWN_IMPORT else r'_from_R\d{4}$', '', name)
    return u'%s_R%s.rvt' % (name, running)


def is_open(app, path):
    want = os.path.normcase(os.path.abspath(path))
    return any(d.PathName and os.path.normcase(os.path.abspath(d.PathName)) == want for d in app.Documents)


def check(app, mode, path, running):
    """raises Skip. Reads the file header only, the file is not opened"""
    if mode in (DOWN_IMPORT, IFC_OPEN):
        return
    if BACKUP.search(path):
        raise Skip('a Revit backup file')
    if mode in (DOWN_EXPORT, IFC_EXPORT) and not path.lower().endswith('.rvt'):
        raise Skip('only projects (.rvt) can be exported')
    if is_open(app, path):
        raise Skip('it is open in Revit now - close it first')
    try:
        info = DB.BasicFileInfo.Extract(path)
        workshared, saved = info.IsWorkshared, u'%s' % info.Format
    except Exception as ex:
        raise Skip('not a readable Revit file (%s)' % ex)
    if workshared:
        raise Skip('workshared (central or local) file - batch never opens these')
    try:
        year = int(saved)
    except ValueError:
        raise Skip('its Revit version could not be read')
    if year > int(running):
        raise Skip('saved in Revit %s, which is newer than this Revit %s' % (year, running))
    if mode == UP and year == int(running):
        raise Skip('already Revit %s' % year)


def prepare(app, mode, files, out_dir, running, target=None):
    """-> (todo [(source, destination)], skipped [(source, why)]). Changes nothing."""
    todo, skipped, taken = [], [], set()
    for path in files:
        destination = os.path.join(out_dir, out_name(mode, path, running, target))
        try:
            check(app, mode, path, running)
            if os.path.exists(destination) or os.path.normcase(destination) in taken:
                raise Skip(u'"%s" already exists in the output folder' % os.path.basename(destination))
        except Skip as ex:
            skipped.append((path, u'%s' % ex))
            continue
        taken.add(os.path.normcase(destination))
        todo.append((path, destination))
    return todo, skipped


def save_new(doc, destination):
    options = DB.SaveAsOptions()
    options.OverwriteExistingFile = False
    doc.SaveAs(destination, options)


def upgrade(app, path, destination, settings):
    doc = app.OpenDocumentFile(path)
    try:
        save_new(doc, destination)
    finally:
        doc.Close(False)
    return u'upgraded copy saved'


def export(app, path, destination, settings):
    doc = app.OpenDocumentFile(path)
    try:
        data = rv.collect(doc, settings['target'])
        core.write_json(destination, data)
    finally:
        doc.Close(False)             # never saved: the source stays as it was
    text = u'%d level(s), %d grid(s), %d wall(s)' % (len(data['levels']), len(data['grids']), len(data['walls']))
    if data['notices']:
        text += u'; left out or changed: ' + u', '.join(data['notices'])
    return text


def create(app, path, destination, settings):
    data = core.read_json(path)      # before the new project, so a wrong file makes nothing
    doc = app.NewProjectDocument(settings['template'])
    try:
        plan = core.plan_import(data, rv.existing(doc), settings['levels'], settings['grids'], settings['walls'])
        if not (plan['levels'] or plan['grids'] or plan['walls']):
            raise Skip(u'nothing to create. ' + u' '.join(plan['skipped'][:5]))
        made, errors = rv.apply_plan(doc, plan)
        save_new(doc, destination)
    finally:
        doc.Close(False)
    text = u'created %d level(s), %d grid(s), %d wall(s)' % (made['levels'], made['grids'], made['walls'])
    notes = errors + plan['warnings'] + plan['skipped']
    if notes:
        text += u'; ' + u' | '.join(notes)
    return text


def ifc_export(app, path, destination, settings):
    doc = app.OpenDocumentFile(path)
    try:
        options = DB.IFCExportOptions()
        options.FileVersion = DB.IFCVersion.IFC2x3CV2        # the format older Revit reads best
        t = DB.Transaction(doc, 'I&I IFC export')            # Revit wants one open for IFC export
        t.Start()
        try:
            done = doc.Export(os.path.dirname(destination), os.path.basename(destination), options)
        finally:
            t.RollBack()
    finally:
        doc.Close(False)             # never saved: the source stays as it was
    if not done or not os.path.isfile(destination):
        raise Exception('Revit did not write the IFC file')
    return u'IFC file written'


def ifc_open(app, path, destination, settings):
    doc = app.OpenIFCDocument(path)
    try:
        save_new(doc, destination)
    finally:
        doc.Close(False)
    return u'new project saved from the IFC file - check it against the original'


def execute(app, mode, todo, settings):
    """one bad file never stops the rest. -> [(source, 'done' | 'skipped' | 'failed', text)]"""
    work = {UP: upgrade, DOWN_EXPORT: export, DOWN_IMPORT: create, IFC_EXPORT: ifc_export, IFC_OPEN: ifc_open}[mode]
    results = []
    for path, destination in todo:
        try:
            results.append((path, 'done', work(app, path, destination, settings)))
        except Skip as ex:
            results.append((path, 'skipped', u'%s' % ex))
        except Exception as ex:
            results.append((path, 'failed', u'%s' % ex))
    return results


def report(mode, running, out_dir, results, skipped):
    lines = [u'I&I Version Converter - batch (%s), Revit %s' % (mode, running), u'Output folder: %s' % out_dir, u'']
    rows = results + [(path, 'skipped', why) for path, why in skipped]
    for state in ('done', 'failed', 'skipped'):
        some = [r for r in rows if r[1] == state]
        lines += [u'%s: %d' % (state.upper(), len(some))] + [u'- %s : %s' % (r[0], r[2]) for r in some] + [u'']
    return u'\n'.join(lines)
