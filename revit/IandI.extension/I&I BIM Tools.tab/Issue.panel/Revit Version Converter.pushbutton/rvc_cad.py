# -*- coding: utf-8 -*-
"""Revit Version Converter - CAD files: save DWG / DXF in another AutoCAD file version, higher or lower.
Uses AutoCAD's background console (accoreconsole.exe, full AutoCAD, not LT). Each drawing is COPIED to a temporary
folder first, so the source file is never opened or changed. Nothing is overwritten. No Revit calls."""
import glob
import io
import os
import shutil
import tempfile

from System.Diagnostics import Process, ProcessStartInfo

import rvc_core as core

# (AutoCAD file version, header code, releases that use it)
FORMATS = [('2018', 'AC1032', '2018-2026'), ('2013', 'AC1027', '2013-2017'), ('2010', 'AC1024', '2010-2012'),
           ('2007', 'AC1021', '2007-2009'), ('2004', 'AC1018', '2004-2006'), ('2000', 'AC1015', '2000-2002')]
CHOICES = [(kind, year) for kind in ('dwg', 'dxf') for year, _code, _used in FORMATS]
DEFAULT = ('dwg', '2013')
TIMEOUT = 300                       # seconds for one drawing


def label(kind, year):
    used = dict((y, u) for y, _c, u in FORMATS)[year]
    return '%s %s  (AutoCAD %s)' % (kind.upper(), year, used)


def code_of(year):
    return dict((y, c) for y, c, _u in FORMATS)[year]


def find_console(root=None):
    """-> newest accoreconsole.exe, or None"""
    root = root or os.path.join(os.environ.get('ProgramW6432') or os.environ.get('ProgramFiles', ''), 'Autodesk')
    found = glob.glob(os.path.join(root, 'AutoCAD 20*', 'accoreconsole.exe'))
    return sorted(found)[-1] if found else None


def header(path):
    """the version code of a DWG ('AC1027'); '' for anything else"""
    with open(path, 'rb') as f:
        start = f.read(6)
    text = ''.join(chr(c) if isinstance(c, int) else c for c in start)
    return text if text.startswith('AC10') else ''


def out_name(path, kind, year):
    return u'%s_ACAD%s.%s' % (os.path.splitext(os.path.basename(path))[0], year, kind)


def prepare(files, out_dir, kind, year):
    """-> (todo [(source, destination)], skipped [(source, why)]). Changes nothing."""
    todo, skipped, taken = [], [], set()
    for path in files:
        destination = os.path.join(out_dir, out_name(path, kind, year))
        ext = os.path.splitext(path)[1].lower()
        why = None
        if ext not in ('.dwg', '.dxf'):
            why = u'not a DWG or DXF file'
        elif not os.path.isfile(path):
            why = u'the file is not there'
        elif ext == '.dwg' and not header(path):
            why = u'not a readable DWG file'
        elif ext == '.' + kind and kind == 'dwg' and header(path) == code_of(year):
            why = u'already %s %s' % (kind.upper(), year)
        elif os.path.exists(destination) or os.path.normcase(destination) in taken:
            why = u'"%s" already exists in the output folder' % os.path.basename(destination)
        if why:
            skipped.append((path, why))
            continue
        taken.add(os.path.normcase(destination))
        todo.append((path, destination))
    return todo, skipped


def script_text(kind, year, out_path):
    if kind == 'dwg':
        return u'_.SAVEAS\n%s\n"%s"\n_.QUIT\n_Y\n' % (year, out_path)
    return u'_.SAVEAS\nDXF\n_V\n%s\n16\n"%s"\n_.QUIT\n_Y\n' % (year, out_path)


def run_console(console, drawing, script, timeout):
    info = ProcessStartInfo(console, u'/i "%s" /s "%s" /l en-US' % (drawing, script))
    info.UseShellExecute = False
    info.CreateNoWindow = True
    process = Process.Start(info)
    if not process.WaitForExit(timeout * 1000):
        process.Kill()                  # only the console process this tool started
        raise Exception('AutoCAD did not finish in %d seconds' % timeout)


def written_ok(path, kind, year):
    if not os.path.isfile(path):
        return False
    if kind == 'dwg':
        return header(path) == code_of(year)
    with io.open(path, 'r', encoding='latin-1') as f:
        return code_of(year) in f.read(4000)


def convert(console, path, destination, kind, year, timeout=TIMEOUT):
    work = tempfile.mkdtemp(prefix='iibim_cad_')
    try:
        drawing = os.path.join(work, 'in' + os.path.splitext(path)[1].lower())
        made = os.path.join(work, 'out.' + kind)
        script = os.path.join(work, 'save.scr')
        shutil.copyfile(path, drawing)
        with open(script, 'w') as f:
            f.write(str(script_text(kind, year, made)))
        run_console(console, drawing, script, timeout)
        if not written_ok(made, kind, year):
            raise Exception('AutoCAD did not write the %s %s file' % (kind.upper(), year))
        if os.path.exists(destination):
            raise Exception('the output file appeared meanwhile, left as it is')
        shutil.move(made, destination)
    finally:
        shutil.rmtree(work, True)       # only the temporary folder made above


def execute(console, todo, kind, year):
    """one bad drawing never stops the rest. -> [(source, 'done' | 'failed', text)]"""
    results = []
    for path, destination in todo:
        try:
            convert(console, path, destination, kind, year)
            results.append((path, 'done', u'saved as %s' % os.path.basename(destination)))
        except Exception as ex:
            results.append((path, 'failed', u'%s' % ex))
    return results
