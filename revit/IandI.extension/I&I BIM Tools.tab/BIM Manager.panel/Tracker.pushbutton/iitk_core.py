# -*- coding: utf-8 -*-
"""I&I BIM Tools toolkit - pure rules and sums (no Revit calls, so they can be tested outside Revit)."""
import re

FT_MM = 304.8
SQFT_M2 = 0.09290304
CUFT_M3 = 0.028316846592

CIRCULATION = ('CORRIDOR', 'LOBBY', 'PASSAGE', 'FOYER', 'LIFT LOBBY', 'CIRCULATION', 'WAITING')


class UserError(Exception):
    """a message for the user (wrong or missing input) - shown as it is"""


def number(text, label, minimum=None, maximum=None, blank=None):
    s = (u'%s' % text).strip().replace(',', '')
    if not s:
        if blank is not None:
            return blank
        raise UserError('"%s" is empty. Type a number.' % label)
    try:
        v = float(s)
    except ValueError:
        raise UserError('"%s" must be a number, not "%s".' % (label, text))
    if v != v or v in (float('inf'), float('-inf')):
        raise UserError('"%s" must be a number.' % label)
    if minimum is not None and v < minimum:
        raise UserError('"%s" must be at least %g.' % (label, minimum))
    if maximum is not None and v > maximum:
        raise UserError('"%s" must not be more than %g.' % (label, maximum))
    return v


def words(text):
    return [w.strip().upper() for w in (text or '').split(',') if w.strip()]


def has_word(name, wordlist):
    """a listed word starts a word of the name: TOILET matches 'TOILET 2' and 'TOILETS', not 'ATTOILET'"""
    up = (name or '').upper()
    for w in wordlist:
        if re.search(r'(^|[^A-Z0-9])' + re.escape(w), up):
            return True
    return False


def room_overrides(text):
    """'TOILET=1500, KITCHEN=1050' -> [('TOILET', 1500.0), ...]"""
    out = []
    for part in (text or '').split(','):
        if not part.strip():
            continue
        if '=' not in part:
            raise UserError('Write room values as NAME=number, e.g. TOILET=1500. Problem: "%s"' % part.strip())
        k, v = part.split('=', 1)
        out.append((k.strip().upper(), number(v, k.strip(), 0, 20000)))
    return out


def expected_sill(room_names, standard, overrides):
    for word, value in overrides:
        for name in room_names:
            if has_word(name, [word]):
                return value, word
    return standard, None


def sill_status(sill, expected, tolerance):
    """sill in mm or None -> (status, needs_change)"""
    if sill is None:
        return 'MISSING (no value)', True
    if sill < -0.5:
        return 'WRONG (below floor)', True
    if abs(sill) <= 0.5 and expected > tolerance:
        return 'MISSING (0)', True
    if abs(sill - expected) > tolerance + 0.01:
        return 'WRONG', True
    return 'OK', False


def target_side(side_a, side_b, into_room, out_words):
    """side_a = room name on the swing side now, side_b = the other side ('' = no room / outside).
    -> ('A' or 'B' = the side the door should open to, reason) or (None, why it cannot be decided)"""
    if not side_a and not side_b:
        return None, 'no room on either side'
    a_out = bool(side_a) and has_word(side_a, out_words)
    b_out = bool(side_b) and has_word(side_b, out_words)
    if a_out != b_out:                                  # a toilet / shaft: open away from it
        return ('B' if a_out else 'A'), 'opens out of %s' % (side_a if a_out else side_b)
    if a_out and b_out:
        return None, 'both rooms are in the "open OUT" list'
    a_circ = not side_a or has_word(side_a, CIRCULATION)
    b_circ = not side_b or has_word(side_b, CIRCULATION)
    if a_circ == b_circ:
        return None, 'cannot tell which side is the room'
    room = 'B' if a_circ else 'A'
    other = 'A' if room == 'B' else 'B'
    if into_room:
        return room, 'opens into the room'
    return other, 'opens out of the room'


SIZE_IN_NAME = re.compile(r'\d+(\.\d+)?\s*[xX]\s*\d+(\.\d+)?')


def column_type_name(old, family, b, h):
    size = '%gx%g' % (round(b, 1), round(h, 1))
    new = SIZE_IN_NAME.sub(size, old, 1)
    if new == old and not SIZE_IN_NAME.search(old):
        new = '%s %s' % (family, size)
    return new


def keep_shift(keep, b_old, h_old, b_new, h_new):
    """how far the column centre must move (along its own X, Y) so that the chosen face stays where it was"""
    db = (b_new - b_old) / 2.0
    dh = (h_new - h_old) / 2.0
    return {'centre': (0.0, 0.0), 'left': (db, 0.0), 'right': (-db, 0.0),
            'front': (0.0, dh), 'back': (0.0, -dh)}[keep]


def angle_delta(current, target):
    return (target - current + 180.0) % 360.0 - 180.0


def view_name(pattern, taken, level='', direction='', name='', add_number=True):
    s = pattern.replace('{level}', level).replace('{direction}', direction).replace('{name}', name)
    s = re.sub(r'[\\:{}\[\]|;<>?`~]', ' ', s)
    s = re.sub(r'\s+', ' ', s)
    s = re.sub(r'-{2,}', '-', s).strip(' -')
    if not s:
        s = 'II-VIEW'
    if s.lower() not in taken:
        taken.add(s.lower())
        return s
    if not add_number:
        return None
    i = 2
    while ('%s (%d)' % (s, i)).lower() in taken:
        i += 1
    s = '%s (%d)' % (s, i)
    taken.add(s.lower())
    return s


def next_marks(existing, prefix, count):
    used = set((m or '').strip().upper() for m in existing)
    out, i = [], 1
    while len(out) < count:
        m = '%s%d' % (prefix, i)
        if m.upper() not in used:
            out.append(m)
        i += 1
    return out


def brick_count(volume_m3, size_text, mortar_mm=10.0):
    parts = re.split(r'[xX*]', (size_text or '').strip())
    if len(parts) != 3:
        raise UserError('Brick size must be length x width x height in mm, e.g. 190x90x90.')
    l, w, h = [number(p, 'Brick size', 1, 2000) for p in parts]
    one = (l + mortar_mm) * (w + mortar_mm) * (h + mortar_mm) / 1e9
    return int(round(volume_m3 / one))


def group_sum(rows, keys, sums):
    """rows: list of dicts -> list of dicts grouped by `keys`, adding up `sums` and 'count'"""
    order, acc = [], {}
    for r in rows:
        k = tuple(r.get(x, '') for x in keys)
        if k not in acc:
            acc[k] = dict((x, r.get(x, '')) for x in keys)
            for s in sums:
                acc[k][s] = 0.0
            acc[k]['count'] = 0
            order.append(k)
        for s in sums:
            acc[k][s] += r.get(s) or 0.0
        acc[k]['count'] += r.get('count', 1)
    return [acc[k] for k in sorted(order, key=lambda t: [natural(x) for x in t])]


def natural(s):
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r'(\d+)', u'%s' % s)]


def f2(v):
    return '' if v is None else '%.2f' % v


def f0(v):
    return '' if v is None else '%.0f' % v
