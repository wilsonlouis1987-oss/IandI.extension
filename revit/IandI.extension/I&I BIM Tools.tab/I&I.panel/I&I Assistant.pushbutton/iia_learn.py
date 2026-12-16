# -*- coding: utf-8 -*-
"""I&I Assistant - learns every tool from its own files: the button tooltip, the notes at the top of script.py,
and the description, settings and notes inside script.dyn. Offline; no Revit calls; nothing of a tool is changed.

What was learned is kept in %APPDATA%\\pyRevit\\iia_learned.json. A tool is read again only when its files change,
so a new or updated button is learned the next time something is asked."""
import io
import json
import os
import re

VERSION = 1
CACHE = os.path.join(os.environ.get('APPDATA', u''), 'pyRevit', 'iia_learned.json')
READ = ('bundle.yaml', 'script.py', 'script.dyn')


def _read(path):
    with io.open(path, encoding='utf-8-sig', errors='replace') as f:
        return f.read()


def stamp(folder):
    """changes when one of the tool's files changes"""
    out = []
    for name in READ:
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            out.append('%s:%d:%d' % (name, os.path.getsize(path), int(os.path.getmtime(path))))
    return u'|'.join(out)


def _plain(value):
    return u' '.join((u'%s' % value).split())


def short(value, limit):
    value = _plain(value)
    if len(value) <= limit:
        return value
    return value[:limit].rsplit(u' ', 1)[0].rstrip(u' ,.;:-') + u' ...'


def tooltip(folder):
    path = os.path.join(folder, 'bundle.yaml')
    if not os.path.isfile(path):
        return u''
    lines = _read(path).splitlines()
    for i, line in enumerate(lines):
        m = re.match(r'^tooltip:\s*(.*)$', line)
        if not m:
            continue
        value = m.group(1).strip()
        if value[:1] not in (u'>', u'|'):
            return _plain(value.strip(u'"\''))
        block = []
        for more in lines[i + 1:]:
            if more.strip() and not more.startswith(u' '):
                break
            block.append(more)
        return _plain(u' '.join(block))
    return u''


def option_name(label):
    """'5  Wall material (Brick ...)' -> 'Wall material'"""
    label = re.sub(r'^\s*\d+[a-z]?\s+', u'', u'%s' % label)
    label = re.split(r'\s{2,}|\s\(|:\s| = ', label.strip())[0]
    return short(label, 50)


def option_value(value):
    if value is True or value is False:
        return u'on' if value else u'off'
    value = _plain(u'' if value is None else value)
    if not value:
        return u'blank'
    if value.lower().rstrip(u'.') == u'no file selected':
        return u'no file chosen'
    return short(value, 24)


def from_python(folder):
    source = _read(os.path.join(folder, 'script.py'))
    m = re.search(r'\A(?:[ \t]*#[^\n]*\n|\s*\n)*[ur]{0,2}("""|\'\'\')(.*?)\1', source, re.S)
    note = _plain(m.group(2)) if m else u''
    return {'how': note, 'options': [], 'text': note}


def from_graph(folder):
    graph = json.loads(_read(os.path.join(folder, 'script.dyn')))
    view = graph.get('View') or {}
    names = dict((v.get('Id'), v.get('Name', u'')) for v in view.get('NodeViews', []))
    options, labels = [], []
    for node in graph.get('Nodes', []):
        if not (u'%s' % node.get('NodeType', u'')).endswith(u'InputNode') and 'HintPath' not in node:
            continue
        labels.append(_plain(names.get(node.get('Id'), u'')))
        label = option_name(names.get(node.get('Id'), u''))
        if label:
            options.append([label, option_value(node.get('InputValue', node.get('HintPath')))])
    description = _plain(graph.get('Description', u''))
    titles = u' '.join(_plain(a.get('Title', u'')) for a in view.get('Annotations', []))
    return {'how': description, 'options': options,
            'text': u' '.join([description, titles] + labels)}


def learn(folder):
    """-> {'how': what the tool does, 'options': [[setting, value]], 'text': every word it says about itself}"""
    entry = {'how': u'', 'options': [], 'text': u''}
    try:
        if os.path.isfile(os.path.join(folder, 'script.py')):
            entry = from_python(folder)
        elif os.path.isfile(os.path.join(folder, 'script.dyn')):
            entry = from_graph(folder)
        tip = tooltip(folder)
        if len(entry['how']) < len(tip):
            entry['how'] = tip
        entry['text'] = u'%s %s' % (tip, entry['text'])
    except Exception:
        pass                                  # a tool that cannot be read is still found by its name
    return entry


def learn_all(tools, cache=CACHE):
    """tools: [{'name', 'folder'}] -> {name: entry}"""
    try:
        saved = json.loads(_read(cache))
        old = saved['tools'] if saved.get('version') == VERSION else {}
    except Exception:
        old = {}
    out, changed = {}, False
    for tool in tools:
        now = stamp(tool['folder'])
        entry = old.get(tool['name'])
        if not entry or entry.get('stamp') != now:
            entry = learn(tool['folder'])
            entry['stamp'] = now
            changed = True
        out[tool['name']] = entry
    if changed or len(out) != len(old):
        try:
            data = json.dumps({'version': VERSION, 'tools': out}, ensure_ascii=True)
            with io.open(cache, 'w', encoding='ascii') as f:
                f.write(u'%s' % data)
        except Exception:
            pass                              # not kept: it is simply learned again next time
    return out
