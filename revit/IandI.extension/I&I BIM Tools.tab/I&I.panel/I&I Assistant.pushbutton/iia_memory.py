# -*- coding: utf-8 -*-
"""I&I Assistant: what the user asks her to remember. Kept in a text file on this PC only (not inside the extension,
so an installer never carries one person's notes to another PC)."""
import io
import os
import re
import tempfile
import time

PATH = os.path.join(os.environ.get('APPDATA', tempfile.gettempdir()), 'pyRevit', 'iia_memory.txt')

ADD = re.compile(u'^\\s*(?:please\\s+)?(?:remember|note|keep in (?:your |her )?memory|save this note)\\b'
                 u'(?:\\s+(?:that|this))?\\s*[:\\-,]?\\s*(.*)$', re.I | re.S)
SHOW = re.compile(u'^\\s*(?:(?:show\\s+)?(?:my\\s+|your\\s+|the\\s+)?(?:memory|notes)|what do (?:you|u) remember)\\s*[?.]?\\s*$',
                  re.I)
ABOUT = re.compile(u'^\\s*what (?:do (?:you|u) remember|did i (?:say|tell you)) about\\s+(.+?)\\s*[?.]?\\s*$', re.I)
FORGET = re.compile(u'^\\s*(?:please\\s+)?forget\\b(?:\\s+(?:that|about|note))?\\s*[:\\-]?\\s*(.*)$', re.I)


def load(path=None):
    path = path or PATH
    if not os.path.isfile(path):
        return []
    with io.open(path, encoding='utf-8-sig') as saved:
        return [line.rstrip(u'\r\n') for line in saved if line.strip()]


def save(lines, path=None):
    path = path or PATH
    if not os.path.isdir(os.path.dirname(path)):
        os.makedirs(os.path.dirname(path))
    with io.open(path, 'w', encoding='utf-8') as out:
        out.write(u''.join(line + u'\n' for line in lines))


def listing(lines):
    return u'\n'.join(u'%d. %s' % (n + 1, line) for n, line in enumerate(lines))


def answer(request, path=None):
    """None when the request is not about the memory, else what to say"""
    found = ABOUT.match(request)
    if found:
        word = found.group(1).lower()
        hits = [line for line in load(path) if word in line.lower()]
        return u'About "%s" I remember:\n%s' % (word, listing(hits)) if hits else u'I have no note about "%s".' % word
    if SHOW.match(request):
        lines = load(path)
        if not lines:
            return u'My memory is empty. Say for example: remember BCX sheets start with BCX-A.'
        return u'I remember:\n%s\n\nTo remove one, say "forget 2" or "forget" and a word.' % listing(lines)
    added = ADD.match(request)
    if added:
        note = u' '.join(added.group(1).split())
        if not note:
            return u'Tell me what to remember, for example: remember BCX sheets start with BCX-A.'
        lines = load(path)
        lines.append(u'%s  (%s)' % (note, time.strftime('%d-%m-%Y')))
        save(lines, path)
        return u'I will remember: %s' % note
    gone = FORGET.match(request)
    if gone:
        what, lines = gone.group(1).strip().lower(), load(path)
        if not what:
            return u'Say what to forget: "forget 2" or "forget" and a word. "memory" shows the numbers.'
        if what.isdigit():
            hits = [int(what) - 1] if 0 < int(what) <= len(lines) else []
        else:
            hits = [n for n, line in enumerate(lines) if what in line.lower()]
        if not hits:
            return u'I found no note for "%s", so I forgot nothing.' % what
        if len(hits) > 1:
            return u'%d notes have "%s":\n%s\n\nSay "forget" and the number.' % (
                len(hits), what, u'\n'.join(u'%d. %s' % (n + 1, lines[n]) for n in hits))
        old = lines.pop(hits[0])
        save(lines, path)
        return u'Forgotten: %s' % old
    return None
