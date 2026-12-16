# -*- coding: utf-8 -*-
"""I&I Assistant - drawing from a typed size: 'draw a line 1000x1000', '1200 sqft box', '2000x2000 wall',
'wall 3000'. parse() reads the words; draw() asks for one point and draws on the open plan. Nothing is drawn
unless the point is clicked, and one Undo removes it. Sizes without a unit are millimetres."""
import math
import re

FOOT = 304.8
UNITS = {'mm': 1.0, 'cm': 10.0, 'm': 1000.0, 'mtr': 1000.0, 'meter': 1000.0, 'meters': 1000.0, 'metre': 1000.0,
         'metres': 1000.0, 'ft': FOOT, 'feet': FOOT, 'foot': FOOT, "'": FOOT, 'inch': 25.4, 'inches': 25.4, '"': 25.4}
# a unit may be followed by the x of '10ftx12ft', but by no other letter
UNIT = r'(?:(mm|cm|metres|meters|metre|meter|mtr|m|feet|foot|ft|inches|inch|\'|")(?![a-wyz]))?'
NUMBER = r'(\d+(?:\.\d+)?)\s*' + UNIT
PAIR = re.compile(NUMBER + u'\\s*(?:x|\\*|×|by)\\s*' + NUMBER)
SQFT = r'(?:sq\.?\s*(?:feet|foot|ft)|sqfeet|sqft|sft|square\s*(?:feet|foot|ft))'
SQM = r'(?:sq\.?\s*(?:metres|meters|metre|meter|mtr|m)|sqm|m2|square\s*(?:metres|meters|metre|meter|m))'
AREA = re.compile(r'(\d+(?:\.\d+)?)\s*(' + SQFT + r'|' + SQM + r')(?![a-z])')
# 'height 3600' is looked for first: in '3000 height 3600' the 3000 is not the height
HEIGHT = (re.compile(r'(?:height|high|ht)\s*(?:of\s*)?' + NUMBER), re.compile(NUMBER + r'\s*high(?![a-z])'))

LINE_WORDS = set('line lines'.split())
WALL_WORDS = set('wall walls'.split())
BOX_WORDS = set('box boxes rectangle square room shape'.split())
VERBS = set('draw drow make create add place'.split())
FILLER = set('a an the of on in please pls plz she also do me i want need to size sized with by and or long length '
             'high height ht thick can you like this type sample for x area one new'.split())

SMALLEST, LARGEST = 10.0, 500000.0                  # mm


def _mm(value, unit, default=u''):
    return float(value) * UNITS.get(unit or default or u'mm', 1.0)


def parse(text):
    """None: not a drawing request. {'problem': words} when it is one but cannot be drawn as said.
    else {'what': 'lines' | 'walls', 'width', 'depth' (None = a single straight one), 'height', 'note'}"""
    said = u' '.join((u'%s' % text).lower().replace(u',', u'').split())
    height = None
    m = HEIGHT[0].search(said) or HEIGHT[1].search(said)
    if m:
        height = _mm(m.group(1), m.group(2))
        said = said[:m.start()] + u' ' + said[m.end():]
    width = depth = None
    note, rest = u'', said
    area, pair = AREA.search(said), PAIR.search(said)
    if area:
        square_feet = re.match(SQFT, area.group(2)) is not None
        square_mm = float(area.group(1)) * (FOOT * FOOT if square_feet else 1.0e6)
        width = depth = math.sqrt(square_mm)
        note = u'%s %s as a square' % (area.group(1), u'sq ft' if square_feet else u'sq m')
        rest = said[:area.start()] + u' ' + said[area.end():]
    elif pair:
        one, unit_one, two, unit_two = pair.groups()
        width, depth = _mm(one, unit_one, unit_two), _mm(two, unit_two, unit_one)
        rest = said[:pair.start()] + u' ' + said[pair.end():]
    else:
        single = re.search(NUMBER, said)
        if single:
            width = _mm(single.group(1), single.group(2))
            rest = said[:single.start()] + u' ' + said[single.end():]
    if width is None:
        return None
    found = set(re.findall(r'[a-z]+', rest))
    things = found & (LINE_WORDS | WALL_WORDS | BOX_WORDS)
    if not things and not found & VERBS:
        return None
    if found - LINE_WORDS - WALL_WORDS - BOX_WORDS - VERBS - FILLER:
        return None                                  # something else is meant: leave it to the tool search
    if re.search(r'\d', rest):
        return {'problem': u'Say one size at a time, for example "line 1000x1000" or "1200 sqft box".'}
    if found & LINE_WORDS and found & WALL_WORDS:
        return {'problem': u'You said line and wall. Say one of them, for example "2000x2000 wall".'}
    if depth is None and not things & (LINE_WORDS | WALL_WORDS):
        return {'problem': u'Give two sizes for a box, for example "box 3000x4000".'}
    for side in (width, depth, height):
        if side is not None and not SMALLEST <= side <= LARGEST:
            return {'problem': u'That size is outside what I draw (10 mm to 500 m). Check the unit.'}
    return {'what': 'walls' if found & WALL_WORDS else 'lines', 'width': width, 'depth': depth,
            'height': height or 3000.0, 'note': note}


def describe(job):
    if job['depth'] is None:
        size = u'%d mm long' % round(job['width'])
        name = u'1 %s' % job['what'][:-1]
    else:
        size = u'%d x %d mm' % (round(job['width']), round(job['depth']))
        name = u'a box of %s' % job['what']
    if job['what'] == 'walls':
        size += u', %d mm high' % round(job['height'])
    if job['note']:
        size += u' (%s)' % job['note']
    return u'%s, %s' % (name, size)


def corners(job, x, y):
    """-> [((x1, y1), (x2, y2))] in feet, from the clicked lower-left point"""
    w = job['width'] / FOOT
    if job['depth'] is None:
        return [((x, y), (x + w, y))]
    d = job['depth'] / FOOT
    points = [(x, y), (x + w, y), (x + w, y + d), (x, y + d)]
    return [(points[i], points[(i + 1) % 4]) for i in range(4)]


def draw(uidoc, DB, job):
    """asks for one point, then draws in one transaction -> what to say"""
    doc = uidoc.Document
    view = uidoc.ActiveView
    level = getattr(view, 'GenLevel', None)
    if doc.IsFamilyDocument or doc.IsReadOnly:
        return u'Open a project that can be changed first.'
    if level is None:
        return u'Open a floor plan first, then say it again.'
    try:
        point = uidoc.Selection.PickPoint(u'I&I Assistant: click the %s (Esc = cancel)'
                                          % (u'start point' if job['depth'] is None else u'lower-left corner'))
    except Exception as ex:
        if 'Cancel' in type(ex).__name__ or 'cancel' in (u'%s' % ex).lower() or 'abort' in (u'%s' % ex).lower():
            return u'Cancelled. Nothing was drawn.'
        raise
    z = level.ProjectElevation
    transaction = DB.Transaction(doc, 'I&I Assistant: draw')
    transaction.Start()
    try:
        lines = [DB.Line.CreateBound(DB.XYZ(a[0], a[1], z), DB.XYZ(b[0], b[1], z))
                 for a, b in corners(job, point.X, point.Y)]
        if job['what'] == 'walls':
            kind = doc.GetDefaultElementTypeId(DB.ElementTypeGroup.WallType)
            for line in lines:
                DB.Wall.Create(doc, line, kind, level.Id, job['height'] / FOOT, 0.0, False, False)
        else:
            plane = DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, DB.XYZ(0.0, 0.0, z))
            sketch = DB.SketchPlane.Create(doc, plane)
            for line in lines:
                doc.Create.NewModelCurve(line, sketch)
        transaction.Commit()
    except Exception:
        transaction.RollBack()
        raise
    more = u' Sizes are on the wall centre lines.' if job['what'] == 'walls' else u''
    return u'Drawn on %s: %s.%s To remove it, say "undo".' % (level.Name, describe(job), more)
