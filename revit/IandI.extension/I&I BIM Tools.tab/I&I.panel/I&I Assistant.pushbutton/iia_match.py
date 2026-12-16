# -*- coding: utf-8 -*-
"""I&I Assistant - finds the I&I tool that fits a typed request. Offline; no Revit calls."""
import difflib
import io
import math
import os
import re

import iia_catalog
import iia_learn

SELF_NAME = 'I&I Assistant'
MY_WORDS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'iia_my_words.txt')

# words that say nothing about which tool is meant
STOP = set('a an the my our your this that these those i we me you it is are be of for in on at with and or '
           'please pls plz can could will would want need like help give show get do run open start use using tool '
           'make create add new all some how now just also into does do work works'.split())
# spelling slips and short forms people type
FIX = {'dimention': 'dimension', 'dimentions': 'dimension', 'dimenson': 'dimension', 'dim': 'dimension',
       'dims': 'dimension', 'dimensioning': 'dimension', 'automaci': 'automatic', 'automatice': 'automatic',
       'auto': 'automatic', 'automatically': 'automatic', 'colum': 'column', 'coloum': 'column', 'celling': 'ceiling',
       'cieling': 'ceiling', 'shedule': 'schedule', 'schdule': 'schedule', 'qty': 'quantity', 'quntity': 'quantity',
       'windos': 'window', 'wal': 'wall', 'flor': 'floor', 'lable': 'tag', 'label': 'tag', 'tagging': 'tag',
       'staircase': 'stair', 'colour': 'color', 'colours': 'color', 'organize': 'organise', 'meter': 'metre',
       'image': 'picture', 'photo': 'picture'}
SMALL = {'to': 0.3, 'from': 0.3, 'automatic': 0.5}      # these matter, but only a little


SYNC_WORDS = set('sync syn synch syncing synchronize synchronise synchronizing synchronization '
                 'synchronisation syncronize syncronise'.split())
SAVE_FILLER = set('and then the my this please pls plz file project model now with to central it revit do only '
                  'just also can could you i we need want'.split())


WARNING_WORDS = set('warning warnings waring warings warring warrings worning'.split())
WARNING_FILLER = set('show see list tell read check give get any all the my this is are there have has in of on me '
                     'model project revit file please pls plz do does and what how many with open current'.split())


def warning_report(items, limit=8):
    """items: [(warning text, number of elements)] -> what the assistant says"""
    if not items:
        return u'No warnings in this model.'
    groups = {}
    for message, elements in items:
        count, total = groups.get(message, (0, 0))
        groups[message] = (count + 1, total + elements)
    ordered = sorted(groups.items(), key=lambda g: (-g[1][0], g[0]))
    lines = [u'This model has %d warning(s):' % len(items)]
    for message, (count, total) in ordered[:limit]:
        lines.append(u'- %d x  %s  (%d element(s))' % (count, iia_learn.short(message, 110), total))
    if len(ordered) > limit:
        lines.append(u'- and %d more kind(s)' % (len(ordered) - limit))
    return u'\n'.join(lines)


# a fixed list: only these, and only when the request says nothing else ('create 3d view' stays a tool search)
COMMANDS = {
    'undo': ('undo', 'undo last', 'undo it', 'go back'),
    '3d': ('3d', '3d view', 'open 3d', 'open 3d view', 'show 3d', 'show 3d view', 'default 3d view'),
    'fit': ('zoom fit', 'fit view', 'zoom all', 'zoom extents', 'fit screen'),
    'closeviews': ('close views', 'close hidden views', 'close other views', 'close inactive views'),
    'vg': ('vg', 'visibility', 'visibility graphics', 'open visibility graphics', 'visibility settings'),
    'print': ('print', 'open print', 'print window'),
}
TALK = {
    'help': ('help', 'menu', 'commands', 'what can you do', 'what you can do', 'what do you do'),
    'hello': ('hi', 'hello', 'hey', 'good morning', 'good afternoon', 'good evening'),
    'thanks': ('thanks', 'thank you', 'ok thanks', 'thanks a lot'),
}
POLITE = set('please pls plz the my a can could you now just do only i want need to me'.split())


def revit_command(text):
    said = re.findall(r'[a-z0-9]+', (u'%s' % text).lower())
    whole = u' '.join(said)
    for key, phrases in TALK.items():
        if whole in phrases:
            return key
    kept = u' '.join(w for w in said if w not in POLITE)
    for key, phrases in COMMANDS.items():
        if kept in phrases:
            return key
    return None


# what can be selected: (shown name, words for it, Revit categories)
SELECTABLE = (
    ('walls', 'wall', ('OST_Walls',)),
    ('columns', 'column colum coloum pillar', ('OST_Columns', 'OST_StructuralColumns')),
    ('slabs / floors', 'slab floor', ('OST_Floors',)),
    ('beams', 'beam framing', ('OST_StructuralFraming',)),
    ('footings', 'footing foundation', ('OST_StructuralFoundation',)),
    ('roofs', 'roof', ('OST_Roofs',)),
    ('ceilings', 'ceiling celling', ('OST_Ceilings',)),
    ('doors', 'door', ('OST_Doors',)),
    ('windows', 'window', ('OST_Windows',)),
    ('stairs', 'stair staircase', ('OST_Stairs',)),
    ('railings', 'railing handrail', ('OST_StairsRailing',)),
    ('rooms', 'room', ('OST_Rooms',)),
    ('grids', 'grid', ('OST_Grids',)),
    ('levels', 'level', ('OST_Levels',)),
    ('pipes', 'pipe', ('OST_PipeCurves',)),
    ('ducts', 'duct', ('OST_DuctCurves',)),
    ('cable trays', 'tray', ('OST_CableTray',)),
    ('conduits', 'conduit', ('OST_Conduit',)),
    ('furniture', 'furniture', ('OST_Furniture',)),
    ('generic models', 'generic', ('OST_GenericModel',)),
    ('dimensions', 'dimension', ('OST_Dimensions',)),
    ('text notes', 'text', ('OST_TextNotes',)),
)
SELECT_VERBS = set('select selet selct slect'.split())
SELECT_FILLER = set('all the and only please pls plz element elements name names like this of in on i want need me '
                    'can you she also do my view current open note model models cable'.split())
WHOLE_WORDS = set('project whole entire everywhere'.split())


def select_command(text):
    """None if it is not a 'select ...' request; else (names, categories, whole project, words not understood)"""
    said = re.findall(r'[a-z]+', (u'%s' % text).lower())
    if not set(said) & SELECT_VERBS:
        return None
    names, categories, unknown = [], [], []
    for w in said:
        one = w[:-1] if w.endswith('s') and len(w) > 3 else w
        hit = [s for s in SELECTABLE if one in s[1].split() or w in s[1].split()]
        if hit:
            if hit[0][0] not in names:
                names.append(hit[0][0])
                categories.extend(hit[0][2])
        elif w not in SELECT_VERBS and w not in SELECT_FILLER and w not in WHOLE_WORDS:
            unknown.append(w)
    return names, categories, bool(set(said) & WHOLE_WORDS), unknown


def file_command(text):
    """'save', 'sync' or 'warnings' only when the request says nothing else ('save as pdf' stays a search)"""
    said = set(re.findall(r'[a-z]+', (u'%s' % text).lower()))
    if said & WARNING_WORDS and not said - WARNING_WORDS - WARNING_FILLER:
        return 'warnings'
    if re.search(r'\d', u'%s' % text) or said - SAVE_FILLER - SYNC_WORDS - set(['save']):
        return None
    if said & SYNC_WORDS:
        return 'sync'
    return 'save' if 'save' in said else None


def words(text):
    """request or phrase -> meaningful words, spelling and plurals evened out"""
    out = []
    for w in re.findall(r'[a-z0-9]+', (u'%s' % text).lower()):
        w = FIX.get(w, w)
        if len(w) > 3 and w.endswith('s') and not w.endswith('ss'):
            w = w[:-1]
        w = FIX.get(w, w)
        if w not in STOP:
            out.append(w)
    return out


def code_of(name):
    m = re.match(r'^([A-F]\d\d[a-z]?)\b', name)
    return m.group(1) if m else u''


def find_buttons(tab_dir):
    """-> [{'name', 'code', 'panel', 'graph'}] for every ribbon button of the tab"""
    out = []
    for folder, dirs, files in os.walk(tab_dir):
        if not folder.endswith('.pushbutton'):
            continue
        name = os.path.basename(folder)[:-len('.pushbutton')]
        if name == SELF_NAME:
            continue
        panel = os.path.relpath(folder, tab_dir).split(os.sep)[0].replace('.panel', '')
        out.append({'name': name, 'code': code_of(name), 'panel': panel, 'folder': folder,
                    'graph': 'script.dyn' in files and 'script.py' not in files})
    return sorted(out, key=lambda t: t['name'])


TEACH = re.compile(r'^\s*teach\s+(?P<words>[^=]+?)\s*=\s*(?P<target>.+?)\s*$', re.I)


def teach(words_taught, target, path=MY_WORDS):
    """keeps 'words = what they mean' at the end of the user's own file"""
    phrase = u' '.join(words_taught.split())
    old = u''
    if os.path.exists(path):
        with io.open(path, encoding='utf-8-sig', errors='replace') as f:
            old = f.read()
    with io.open(path, 'a', encoding='utf-8') as f:
        f.write(u'%s%s = %s\n' % (u'' if not old or old.endswith(u'\n') else u'\n', phrase, target.strip()))


def taught(request, pairs):
    """the request, or what the user taught it to mean (the newest lesson wins)"""
    asked = u' '.join((u'%s' % request).lower().split())
    for phrase, target in reversed(list(pairs)):
        if u' '.join(phrase.lower().split()) == asked:
            return target
    return request


def my_words(path=MY_WORDS):
    """-> [(phrase, code or name)] from the user's own file"""
    if not os.path.exists(path):
        return []
    out = []
    with io.open(path, encoding='utf-8-sig', errors='replace') as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                phrase, target = line.split('=', 1)
                out.append((phrase.strip(), target.strip()))
    return out


class Finder(object):
    def __init__(self, tools, extra=(), learned=None):
        self.tools = tools
        # what each tool's own code says (iia_learn); used when the listed phrases do not settle it
        self.learned = learned or {}
        self.known = dict((n, set(words(e.get('text', u'')))) for n, e in self.learned.items())
        self.known_count = {}
        for said in self.known.values():
            for w in said:
                self.known_count[w] = self.known_count.get(w, 0) + 1
        self.phrases = {}
        for t in tools:
            about, listed = iia_catalog.TOOLS.get(t['name'], (u'', u''))
            t['about'] = about
            title = t['name'][len(t['code']):].strip() if t['code'] else t['name']
            found = [words(p) for p in listed.split(';')] + [words(title)]
            self.phrases[t['name']] = [p for p in found if p]
        self.mine = {}
        for phrase, target in extra:
            for t in tools:
                if target.lower() in (t['code'].lower(), t['name'].lower()) and words(phrase):
                    self.mine[tuple(words(phrase))] = t['name']
        count = {}
        for name in self.phrases:
            for w in set(x for p in self.phrases[name] for x in p):
                count[w] = count.get(w, 0) + 1
        self.vocabulary = sorted(count)
        total = float(len(tools) or 1)
        self.weight = dict((w, SMALL.get(w, 1.0 + math.log(total / count[w]))) for w in count)
        self.by_code = dict((t['code'].lower(), t) for t in tools if t['code'])

    def _spell(self, w):
        if w in self.weight or len(w) < 4 or any(c.isdigit() for c in w):
            return w
        close = difflib.get_close_matches(w, self.vocabulary, 1, 0.8)
        return close[0] if close else w

    def _score(self, query, phrase):
        shared = set(query) & set(phrase)
        if not [w for w in shared if w not in SMALL]:
            return 0.0
        weight = lambda ws: sum(self.weight.get(w, 3.0) for w in ws)
        got = weight(shared)
        score = 0.6 * got / weight(set(query)) + 0.4 * got / weight(set(phrase))
        if query == phrase:
            score += 0.5
        else:
            n = len(phrase)
            if n > 1 and any(query[i:i + n] == phrase for i in range(len(query) - n + 1)):
                score += 0.2
        return score

    def _from_code(self, query, name):
        """how well the words are covered by what the tool's code says; never counts as 'sure'"""
        asked = set(query)
        shared = asked & self.known.get(name, set())
        if not [w for w in shared if w not in SMALL]:
            return 0.0
        total = float(len(self.known))
        weight = lambda ws: sum(SMALL.get(w, 1.0 + math.log(total / self.known_count.get(w, 1))) for w in ws)
        covered = weight(shared) / weight(asked)
        if len(asked) == 1:
            return 0.45 if self.known_count[list(shared)[0]] <= 6 else 0.0
        return 0.6 * covered if covered >= 0.7 else 0.0

    def search(self, text, limit=4):
        """-> [(score, tool)], best first"""
        codes = [self.by_code[w] for w in re.findall(r'[a-z]\d\d[a-z]?', (u'%s' % text).lower()) if w in self.by_code]
        if codes:
            return [(2.0, t) for t in codes[:limit]]
        query = [self._spell(w) for w in words(text)]
        if not query:
            return []
        mine = self.mine.get(tuple(query))
        found = []
        listed = dict((t['name'], max([self._score(query, p) for p in self.phrases[t['name']]] or [0.0]))
                      for t in self.tools)
        clear = max(list(listed.values()) or [0.0]) >= 0.75
        for t in self.tools:
            score = listed[t['name']]
            if not clear:
                score = max(score, self._from_code(query, t['name']))
            if mine == t['name']:
                score = 2.0
            if score >= 0.4:
                found.append((score, t))
        found.sort(key=lambda x: (-x[0], len(x[1]['name']), x[1]['name']))
        return found[:limit]

    def answer(self, text):
        """-> [{'asked', 'best', 'others', 'sure'}], one per step of the request"""
        whole = self.search(text)
        parts = [p.strip() for p in re.split(r'\band then\b|\bthen\b|\band\b|[,;]', u'%s' % text, flags=re.I)
                 if words(p)]
        if len(parts) > 1 and (not whole or whole[0][0] < 0.95):
            each = [self.search(p) for p in parts]
            if all(e and e[0][0] >= 0.75 for e in each) and len(set(e[0][1]['name'] for e in each)) > 1:
                return [self._step(p, e) for p, e in zip(parts, each)]
        return [self._step(text, whole)] if whole else []

    def _step(self, asked, found):
        top = found[0][0]
        others = [t for s, t in found[1:] if s >= top * 0.6]
        sure = top >= 0.75 and (len(found) == 1 or top - found[1][0] >= 0.08)
        return {'asked': asked, 'best': found[0][1], 'others': others[:3], 'sure': sure}
