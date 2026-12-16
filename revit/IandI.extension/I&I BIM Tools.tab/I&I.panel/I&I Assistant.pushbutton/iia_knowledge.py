# -*- coding: utf-8 -*-
"""I&I Assistant: modes, projects, session report, the user's documents and the replies for build requests.
Everything is read from this PC; nothing is sent anywhere."""
import io
import os
import re
import tempfile
import time
import zipfile

HOME = os.path.join(os.environ.get('USERPROFILE', tempfile.gettempdir()), 'Documents')
FOLDER = os.path.join(HOME, 'IandI_Assistant_Knowledge')       # put .docx .txt .md .csv files here
REPORTS = os.path.join(HOME, 'IandI_Assistant_Reports')
KINDS = ('.docx', '.txt', '.md', '.csv')

MODE = re.compile(u'^\\s*(ask|build|run)\\s+mode\\s*[.?!]?\\s*$|^\\s*(?:(?:show|which|choose)\\s+)?modes?\\s*[.?!]?\\s*$', re.I)
PROJECT = re.compile(u'^\\s*(?:(?:which|what|show|check|current|active|my)\\s+)*projects?(?:\\s+(?:name|names|info|is open))?'
                     u'\\s*[.?!]?\\s*$', re.I)
REPORT = re.compile(u'^\\s*(?:(show|export|save)\\s+)?(?:my\\s+|the\\s+|session\\s+|today\'?s?\\s+)?report\\s*[.?!]?\\s*$', re.I)
DOCS = re.compile(u'^\\s*(?:show\\s+)?(?:my\\s+)?(?:knowledge|documents|docs)(?:\\s+(?:files|list))?\\s*[.?!]?\\s*$', re.I)
FIND = re.compile(u'^\\s*(?:find|search|look for)\\s+(.+?)\\s+in\\s+(?:my\\s+|the\\s+)?(?:documents?|docs|knowledge|work record)'
                  u'\\s*[.?!]?\\s*$|^\\s*(?:find|search)\\s+(?:documents?|docs|knowledge|work record)\\s+(?:for\\s+)?(.+?)\\s*$',
                  re.I)
INTERIOR = re.compile(u'\\b(improve|add to|upgrade)\\b.*\\binterior\\b', re.I)
CONTOUR = re.compile(u'\\b(toposolid|topo\\s?surface|contour\\s?lines?|contours)\\b', re.I)

MODES = {u'ask': u'Ask mode: ask about a tool or a command, for example "how does B14 work". Questions I cannot '
                 u'answer: "ask online ...".',
         u'build': u'Build mode: new or changed tools. I cannot write code. Tell me what you need and I help you send it '
                   u'to Claude Code or an online AI. I change nothing.',
         u'run': u'Run mode: say the task, for example "wall tags". I show the tool and it starts only when you press '
                 u'Run.'}
ALL_MODES = u'I work in three modes:\n\n%s\n\n%s\n\n%s' % (MODES[u'ask'], MODES[u'build'], MODES[u'run'])


def mode_reply(request):
    found = MODE.match(request)
    if not found:
        return None
    return MODES[found.group(1).lower()] if found.group(1) else ALL_MODES


# ------------------------------------------------------------------ the user's documents
def read_docx(path):
    """the paragraphs of a Word file, without Word"""
    try:
        archive = zipfile.ZipFile(path)
        try:
            xml = archive.read('word/document.xml').decode('utf-8')
        finally:
            archive.close()
    except Exception:                       # IronPython may lack zlib: let .NET open it
        import clr
        clr.AddReference('System.IO.Compression')
        clr.AddReference('System.IO.Compression.FileSystem')
        from System.IO import StreamReader
        from System.IO.Compression import ZipFile
        archive = ZipFile.OpenRead(path)
        try:
            reader = StreamReader(archive.GetEntry('word/document.xml').Open())
            xml = reader.ReadToEnd()
        finally:
            archive.Dispose()
    out = []
    for part in xml.split(u'</w:p>'):
        words = u''.join(re.findall(u'<w:t(?:\\s[^>]*)?>([^<]*)</w:t>', part))
        words = words.replace(u'&lt;', u'<').replace(u'&gt;', u'>').replace(u'&quot;', u'"').replace(u'&amp;', u'&')
        if words.strip():
            out.append(words.strip())
    return out


def lines_of(path):
    if path.lower().endswith('.docx'):
        return read_docx(path)
    with io.open(path, encoding='utf-8-sig', errors='replace') as source:
        return [line.strip() for line in source if line.strip()]


def documents(folder=None):
    folder = folder or FOLDER
    if not os.path.isdir(folder):
        return []
    return sorted(name for name in os.listdir(folder) if name.lower().endswith(KINDS) and not name.startswith('~'))


def docs_reply(folder=None):
    folder = folder or FOLDER
    names = documents(folder)
    if not names:
        return u'No documents yet. Put Word, text or CSV files in:\n%s' % folder
    return u'My documents (%s):\n%s\n\nSearch them: "find door in documents".' % (
        folder, u'\n'.join(u'- ' + name for name in names))


def search(words, folder=None, limit=8):
    folder = folder or FOLDER
    wanted = [w for w in words.lower().split() if w]
    hits, total, unread = [], 0, []
    for name in documents(folder):
        try:
            lines = lines_of(os.path.join(folder, name))
        except Exception:
            unread.append(name)
            continue
        for line in lines:
            if all(w in line.lower() for w in wanted):
                total += 1
                if len(hits) < limit:
                    hits.append(u'- %s\n  (%s)' % (line[:220], name))
    if not hits:
        text = u'I found no line with "%s" in %d document(s).' % (words, len(documents(folder)))
    else:
        text = u'"%s": %d line(s) found%s\n\n%s' % (words, total, u', first %d:' % limit if total > limit else u':',
                                                    u'\n'.join(hits))
    if unread:
        text += u'\n\nI could not read: %s' % u', '.join(unread)
    return text


def docs_answer(request, folder=None):
    if DOCS.match(request):
        return docs_reply(folder)
    found = FIND.match(request)
    if found:
        return search(found.group(1) or found.group(2), folder)
    return None


# ------------------------------------------------------------------ session report
def report_text(done):
    if not done:
        return u'Report: I have not changed the model in this chat.'
    return u'Report of changes made through me in this chat:\n\n%s' % u'\n\n'.join(
        u'%d. %s\n%s' % (n + 1, when, what) for n, (when, what) in enumerate(done))


def report_answer(request, done, folder=None):
    found = REPORT.match(request)
    if not found:
        return None
    if (found.group(1) or u'').lower() not in (u'export', u'save'):
        return report_text(done) + (u'\n\nTo keep it, say "export report".' if done else u'')
    folder = folder or REPORTS
    if not os.path.isdir(folder):
        os.makedirs(folder)
    path = os.path.join(folder, 'report_%s.txt' % time.strftime('%Y%m%d_%H%M%S'))
    with io.open(path, 'w', encoding='utf-8') as out:
        out.write(u'I&I Assistant  %s\n\n%s\n' % (time.strftime('%d-%m-%Y %H:%M'), report_text(done)))
    return u'Report saved:\n%s' % path


# ------------------------------------------------------------------ the office examples
def build_reply(request, tools, revit_year=None):
    """a better answer for the two example requests; None for anything else"""
    if INTERIOR.search(request):
        have = sorted(t['name'] for t in tools if t.get('panel') == 'Interior')
        return (u'Interior tools you have now:\n%s\n\nAdditions suggested in your instructions: Room Finish Manager, '
                u'Furniture Manager, Door Signage, Interior Elevations, Interior Model Checker. Check them against the '
                u'list first so nothing is made twice. I cannot write code, so I changed nothing.'
                % u'\n'.join(u'- ' + name for name in have))
    if CONTOUR.search(request):
        year = u'%s' % (revit_year or u'')
        kind = u'Toposolid' if not year.isdigit() or int(year) >= 2024 else u'Toposurface'
        return (u'I found no I&I tool that makes topography from contours.%s\nA new tool would use %s. Check first that '
                u'the CAD has 3D contours with real heights, keep the project coordinates, and show a preview before '
                u'creating. I cannot write code, so I changed nothing.'
                % (u' This is Revit %s.' % year if year else u'', kind))
    return None
