# -*- coding: utf-8 -*-
"""Scripts List - core. Reads the button folders of a pyRevit tab (and the Dynamo library) every time it is called,
so new buttons / scripts show up by themselves. Plain Python (IronPython 2.7 and CPython 3), no Revit API here."""
import io
import os
import re
import time

NEW_DAYS = 3
CODE = re.compile(r'^([A-Z]\d\d[a-z]?)\b\s*(.*)$')


def _clean(text):
    return u' '.join((u'%s' % text).replace(u'\\n', u' ').split())


def read_bundle(path):
    """minimal bundle.yaml reader -> {'title': str, 'tooltip': str, 'author': str} (no PyYAML in IronPython)"""
    out = {}
    if not os.path.exists(path):
        return out
    try:
        with io.open(path, encoding='utf-8-sig', errors='replace') as f:
            lines = f.read().splitlines()
    except Exception:
        return out
    i = 0
    while i < len(lines):
        m = re.match(r'^([A-Za-z_]+):\s*(.*)$', lines[i])
        i += 1
        if not m:
            continue
        key, value = m.group(1), m.group(2).strip()
        if key not in ('title', 'tooltip', 'author'):
            continue
        block = []
        if value in ('>-', '>', '|', '|-', ''):          # block / nested (en_us: ...) value
            while i < len(lines) and (lines[i].startswith(' ') or not lines[i].strip()):
                block.append(lines[i].strip())
                i += 1
            nested = [b for b in block if re.match(r'^en_us:\s*', b)]
            if nested:                                   # localized dict: take en_us
                start = block.index(nested[0])
                first = re.sub(r'^en_us:\s*', '', block[start])
                rest = []
                if first in ('>-', '>', '|', '|-'):
                    for b in block[start + 1:]:
                        if re.match(r'^[a-z]{2}(_[a-z]{2})?:\s', b):
                            break
                        rest.append(b)
                    value = u' '.join(rest)
                else:
                    value = first
            else:
                value = u' '.join(b for b in block if b)
        elif value[:1] in ('"', "'"):
            q = value[0]
            text = value[1:]
            while not text.rstrip().endswith(q) and i < len(lines):
                text += u' ' + lines[i].strip()
                i += 1
            value = text.rstrip()[:-1] if text.rstrip().endswith(q) else text
        out[key] = _clean(value)
    return out


def split_code(name):
    m = CODE.match(name)
    return (m.group(1), m.group(2).strip()) if m else (u'', name)


def _kind(files):
    py, dyn = 'script.py' in files, 'script.dyn' in files
    if py and dyn:
        return u'Python + Dynamo'
    if dyn:
        return u'Dynamo'
    if py:
        return u'Python'
    return u'Other'


def _made(folder):
    """creation time of the button folder (Windows ctime), newest file as fallback"""
    try:
        return os.path.getctime(folder)
    except Exception:
        return 0


def scan_tab(tab_dir, self_name=None, now=None):
    """every pushbutton of the tab -> list of dicts, sorted by code then name"""
    now = now or time.time()
    rows = []
    panel_titles = {}
    for folder, dirs, files in os.walk(tab_dir):
        dirs.sort()
        if not folder.lower().endswith('.pushbutton'):
            continue
        name = os.path.basename(folder)[:-len('.pushbutton')]
        if self_name and name == self_name:
            continue
        rel = os.path.relpath(folder, tab_dir).split(os.sep)
        panel_dir = rel[0]
        if panel_dir not in panel_titles:
            meta = read_bundle(os.path.join(tab_dir, panel_dir, 'bundle.yaml'))
            panel_titles[panel_dir] = meta.get('title') or panel_dir.rsplit('.', 1)[0]
        group = u' > '.join(p.rsplit('.', 1)[0] for p in rel[1:-1] if not p.lower().endswith('.stack'))
        meta = read_bundle(os.path.join(folder, 'bundle.yaml'))
        code, plain = split_code(name)
        tip = meta.get('tooltip', u'')
        tip = re.sub(r'^[A-Z]\d\d[a-z]?\s*(\([^)]*\))?\s*:\s*', u'', tip)       # drop "B35 (Dynamo): "
        made = _made(folder)
        rows.append({
            'name': name, 'code': code, 'title': meta.get('title') or plain or name, 'plain': plain or name,
            'panel': panel_titles[panel_dir], 'group': group, 'kind': _kind(files), 'tip': tip,
            'folder': folder, 'made': made, 'new': (now - made) < NEW_DAYS * 86400,
        })
    rows.sort(key=lambda r: (r['code'] == u'', r['code'], r['plain'].lower()))
    return rows


def scan_library(lib_dir, button_rows, now=None):
    """Dynamo graphs in the library folder -> list of dicts; 'button' = codes of ribbon buttons with that code"""
    now = now or time.time()
    if not lib_dir or not os.path.isdir(lib_dir):
        return []
    by_code = {}
    for r in button_rows:
        if r['code']:
            by_code.setdefault(r['code'], []).append(r['plain'])
    out = []
    for root, dirs, files in os.walk(lib_dir):
        dirs[:] = sorted(d for d in dirs if not d.lower().endswith('.extension'))
        for f in sorted(files):
            if not f.lower().endswith('.dyn'):
                continue
            path = os.path.join(root, f)
            stem = f[:-4]
            m = re.match(r'^([A-Z]\d\d[a-z]?)[_ ](.*)$', stem)
            code, rest = (m.group(1), m.group(2)) if m else (u'', stem)
            stage = u''
            m2 = re.match(r'^(SETUP|MODEL|INTERIOR|DRAWING|DRAWINGS|ISSUE|ANNOTATE)_(.*)$', rest)
            if m2:
                stage, rest = m2.group(1).title(), m2.group(2)
            made = _made(path)
            out.append({
                'name': stem, 'code': code, 'title': rest.replace(u'_', u' '), 'stage': stage,
                'sub': os.path.relpath(root, lib_dir) if root != lib_dir else u'',
                'button': u', '.join(by_code.get(code, [])) if code else u'',
                'path': path, 'made': made, 'new': (now - made) < NEW_DAYS * 86400,
            })
    out.sort(key=lambda r: (r['code'] == u'', r['code'], r['name'].lower()))
    return out


def matches(row, words, fields):
    """True when every typed word is found in one of the fields"""
    if not words:
        return True
    hay = u' '.join(u'%s' % row.get(f, u'') for f in fields).lower()
    return all(w in hay for w in words)


def save_csv(path, rows, columns):
    """UTF-8 CSV with BOM (Excel / WPS open it with the right letters)"""
    def cell(v):
        v = u'%s' % v
        return u'"%s"' % v.replace(u'"', u'""') if any(c in v for c in u',"\n') else v
    lines = [u','.join(c[0] for c in columns)]
    for r in rows:
        lines.append(u','.join(cell(r.get(c[1], u'')) for c in columns))
    data = u'﻿' + u'\r\n'.join(lines) + u'\r\n'     # one write: IronPython adds a BOM on every write
    with io.open(path, 'w', encoding='utf-8', newline=u'') as f:
        f.write(data)
    return path
