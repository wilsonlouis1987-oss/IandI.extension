# -*- coding: utf-8 -*-
"""I&I Revit Working-Time Monitor - records Revit Working Time by itself, in the background.

Counts time only while: a project model is the active document, Revit is the window in front, the person used the
computer in the last IDLE minutes, the PC is not asleep / locked.  Nothing else is recorded (no keys, no screen,
no other programs).  One CSV per staff member and PC inside a folder per project -> records never mix or double.
A session that was still open when Revit stopped (crash, power off) becomes an 'Incomplete Session'.
A record file that is open in another program (Excel / WPS) cannot be written: the rows then go to a spare file
beside it (<record>.csv.pending) and are merged back by themselves; a session is never counted twice.

Pure logic (Tracker, files, report, password) runs in any Python; the Revit / Windows wiring is in start()."""
import datetime
import hashlib
import io
import json
import os
import random
import re
import tempfile
import traceback

VERSION = '2026.12.04'
TICK_SECONDS = 30            # how often the clock looks
SAVE_SECONDS = 60            # how often the open session is written to disk
MAX_GAP_SECONDS = 15 * 60    # a longer gap between two looks is never counted (Revit frozen, clock jump)
STALE_SECONDS = 10 * 60      # an Open session not written for this long is shown as Incomplete Session
DEFAULT_IDLE_MINUTES = 5

OPEN, CLOSED, INCOMPLETE, CORRECTED = 'Open', 'Closed', 'Incomplete Session', 'Corrected'
FIELDS = ['SessionID', 'Project', 'ProjectNumber', 'Model', 'Staff', 'PC', 'WorkDate', 'StartTime', 'LastActive',
          'EndTime', 'WorkingSeconds', 'Status', 'Note', 'RevitStart', 'RevitPID']
FMT = '%Y-%m-%d %H:%M:%S'

# starting key of shared copies = salted, repeated SHA-256 (the key itself is not stored anywhere)
DEFAULT_SALT = '9fd81d187fd65e84291c7374cea72f0c'
DEFAULT_ROUNDS = 20000
DEFAULT_HASH = '1579c20fbc23f617854a50bd5ae48fc4006eff40064b162a07ad1eb7289a5d96'  # starting key of shared copies (a PC's own key lives in its settings files)

APPDATA = os.environ.get('APPDATA', tempfile.gettempdir())
LOG = os.path.join(APPDATA, 'pyRevit', 'IITR_tracker_log.txt')
LOCAL_SETTINGS = os.path.join(APPDATA, 'pyRevit', 'iitr_local.json')     # only: where the records folder is


# ------------------------------------------------------------------ small helpers
def log(msg):
    try:
        d = os.path.dirname(LOG)
        if not os.path.isdir(d):
            os.makedirs(d)
        with io.open(LOG, 'a', encoding='utf-8') as f:
            f.write(u'%s  %s\n' % (datetime.datetime.now().strftime(FMT), msg))
    except Exception:
        pass


def log_error(where):
    log(u'%s FAILED\n%s' % (where, traceback.format_exc()))


def u(text):
    try:
        return text if isinstance(text, type(u'')) else text.decode('utf-8')
    except Exception:
        return u'%s' % text


def ts(dt):
    return dt.strftime(FMT) if dt else u''


def parse_ts(text):
    try:
        return datetime.datetime.strptime(text.strip(), FMT) if text and text.strip() else None
    except Exception:
        return None


def safe_name(text, fallback='Unnamed'):
    t = re.sub(r'[\\/:*?"<>|\r\n\t]+', '_', u(text or u'')).strip(' ._')
    return t[:80] or fallback


def hm(seconds):
    """decimal hours: 1 hour 30 minutes -> '1.50 hrs'"""
    return u'%.2f hrs' % (max(0, seconds or 0) / 3600.0)


def tz_name():
    try:
        import System
        return u'%s' % System.TimeZoneInfo.Local.DisplayName
    except Exception:
        import time
        return u(time.tzname[0])


# ------------------------------------------------------------------ password
def hash_password(password, salt, rounds):
    h = (salt + u(password)).encode('utf-8')
    for _ in range(int(rounds)):
        h = hashlib.sha256(h + salt.encode('utf-8')).digest()
    return ''.join('%02x' % (ord(c) if isinstance(c, str) else c) for c in h)


def new_salt():
    return ''.join(random.choice('0123456789abcdef') for _ in range(32))


# ------------------------------------------------------------------ settings
def default_root():
    home = os.environ.get('USERPROFILE', os.path.expanduser('~'))
    wilson = os.path.join(home, 'Desktop', 'wilson')
    if os.path.isdir(wilson):
        return os.path.join(wilson, 'IandI_Time_Records')
    return os.path.join(home, 'Documents', 'IandI_Time_Records')


def _read_json(path):
    try:
        with io.open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def _write_json(path, data):
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    tmp = path + '.tmp'
    with io.open(tmp, 'w', encoding='utf-8') as f:
        f.write(u(json.dumps(data, indent=1, sort_keys=True)))
    _replace(tmp, path)


def tracking_enabled():
    """Working Time is recorded only on PCs where it was switched on (Tracker window > Settings); off by default"""
    return bool(_read_json(LOCAL_SETTINGS).get('enabled', False))


def set_tracking_enabled(flag):
    data = _read_json(LOCAL_SETTINGS)
    data['enabled'] = bool(flag)
    _write_json(LOCAL_SETTINGS, data)


def records_root():
    return _read_json(LOCAL_SETTINGS).get('records_root') or default_root()


def set_records_root(path):
    data = _read_json(LOCAL_SETTINGS)
    data['records_root'] = path
    _write_json(LOCAL_SETTINGS, data)


def settings(root=None):
    """team settings, kept beside the records: password hash + idle minutes"""
    s = {'salt': DEFAULT_SALT, 'rounds': DEFAULT_ROUNDS, 'hash': DEFAULT_HASH, 'idle_minutes': DEFAULT_IDLE_MINUTES}
    s.update(_read_json(os.path.join(root or records_root(), 'tracker_settings.json')))
    return s


def save_settings(s, root=None):
    _write_json(os.path.join(root or records_root(), 'tracker_settings.json'), s)


def check_password(password, root=None):
    s = settings(root)
    if not s.get('hash'):
        return False
    return hash_password(password, s['salt'], s['rounds']) == s['hash']


def change_password(new_password, root=None):
    s = settings(root)
    s['salt'] = new_salt()
    s['rounds'] = DEFAULT_ROUNDS
    s['hash'] = hash_password(new_password, s['salt'], s['rounds'])
    save_settings(s, root)


# ------------------------------------------------------------------ files: one CSV per project + staff + PC
SPARE = '.pending'           # <record>.csv.pending: the spare file used while the record is open in another program


def _remove(path):
    try:
        if os.path.exists(path):
            os.remove(path)
    except Exception:
        pass


def _replace(tmp, path):
    """tmp takes the place of path.  Raises when path is open in another program (Excel / WPS); tmp then stays"""
    if hasattr(os, 'replace'):
        os.replace(tmp, path)
        return
    if os.path.exists(path):
        os.remove(path)
    os.rename(tmp, path)


def csv_line(values):
    return u','.join(u'"%s"' % u(v if v is not None else u'').replace(u'"', u'""') for v in values)


def csv_parse(text):
    rows, row, cell, inq, i = [], [], [], False, 0
    n = len(text)
    while i < n:
        ch = text[i]
        if inq:
            if ch == u'"':
                if i + 1 < n and text[i + 1] == u'"':
                    cell.append(u'"')
                    i += 1
                else:
                    inq = False
            else:
                cell.append(ch)
        elif ch == u'"':
            inq = True
        elif ch == u',':
            row.append(u''.join(cell))
            cell = []
        elif ch in u'\r\n':
            if ch == u'\r' and i + 1 < n and text[i + 1] == u'\n':
                i += 1
            row.append(u''.join(cell))
            cell = []
            if any(c for c in row):
                rows.append(row)
            row = []
        else:
            cell.append(ch)
        i += 1
    if cell or row:
        row.append(u''.join(cell))
        if any(c for c in row):
            rows.append(row)
    return rows


def read_file(path, strict=False):
    """-> {SessionID: row dict}.  strict: a file that is there but cannot be read raises (never taken for empty)"""
    try:
        with io.open(path, 'r', encoding='utf-8-sig') as f:
            rows = csv_parse(f.read())
    except Exception:
        if strict and os.path.exists(path):
            raise
        return {}
    if not rows:
        return {}
    head = rows[0]
    out = {}
    for r in rows[1:]:
        d = dict((head[i], r[i] if i < len(r) else u'') for i in range(len(head)))
        if d.get('SessionID'):
            out[d['SessionID']] = d                          # same ID twice -> the last line wins, no double
    return out


def write_file(path, sessions):
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    rows = sorted(sessions.values(), key=lambda r: (r.get('StartTime', u''), r.get('SessionID', u'')))
    tmp = path + '.tmp'
    with io.open(tmp, 'w', encoding='utf-8') as f:
        f.write(csv_line(FIELDS) + u'\n')
        for r in rows:
            f.write(csv_line([r.get(k, u'') for k in FIELDS]) + u'\n')
    _replace(tmp, path)                                      # written whole, then swapped: a crash never half-writes


def _seconds(r):
    try:
        return int(float(r.get('WorkingSeconds') or 0))
    except Exception:
        return 0


def _rank(r):
    """which of two rows of the SAME session is kept: a BIM Manager correction, else more Working Time, else closed"""
    status = r.get('Status') or OPEN
    if status == CORRECTED:
        return (1, 0, 1)
    return (0, _seconds(r), 0 if status == OPEN else 1)


def _valid(r):
    return bool(parse_ts(r.get('StartTime'))) and r.get('Status') in (OPEN, CLOSED, INCOMPLETE, CORRECTED)


def merge_rows(into, other, newer=False):
    """rows of other go into into; the same SessionID stays ONE row (the better one; newer: other wins a tie)"""
    for sid, r in other.items():
        old = into.get(sid)
        if old is None or _rank(r) > _rank(old) or (newer and _rank(r) == _rank(old)):
            into[sid] = r
    return into


def load_rows(path):
    """-> (rows of the record file + its spare file as one, record file readable)"""
    readable = True
    try:
        rows = read_file(path, strict=True)
    except Exception:
        rows, readable = {}, False
    merge_rows(rows, read_file(path + SPARE), newer=True)   # the spare is only written while the record is locked
    return rows, readable


def save_rows(path, rows, main_ok=True):
    """-> True: rows are in the record file.  False: the record file is open in another program (Excel / WPS);
    rows are in the spare file beside it and go back by themselves at a later save or the next Revit start"""
    if main_ok:
        try:
            write_file(path, rows)
        except Exception:
            main_ok = False
    if main_ok:
        _remove(path + SPARE)
        return True
    write_file(path + SPARE, rows)
    _remove(path + '.tmp')
    return False


def file_for(root, project, staff, pc):
    return os.path.join(root, safe_name(project), u'%s__%s.csv' % (safe_name(staff, 'staff'), safe_name(pc, 'PC')))


def all_files(root):
    """every record file (also one that has only its spare file so far)"""
    out = []
    if not os.path.isdir(root):
        return out
    for name in sorted(os.listdir(root)):
        folder = os.path.join(root, name)
        if os.path.isdir(folder):
            seen = set()
            for f in sorted(os.listdir(folder)):
                if f.lower().endswith('.csv' + SPARE):
                    f = f[:-len(SPARE)]
                if f.lower().endswith('.csv') and f.lower() not in seen:
                    seen.add(f.lower())
                    out.append(os.path.join(folder, f))
    return out


def close_left_open(root, staff, pc, now, keep=(), alive=None):
    """this person's sessions on this PC that were still Open when Revit stopped -> Incomplete Session"""
    fixed = 0
    tail = (u'%s__%s.csv' % (safe_name(staff, 'staff'), safe_name(pc, 'PC'))).lower()
    for path in all_files(root):
        if not os.path.basename(path).lower() == tail:
            continue
        rows, readable = load_rows(path)
        changed = False
        for sid, r in rows.items():
            if r.get('Status') == OPEN and sid not in keep and not (alive and alive(r)):
                r['Status'] = INCOMPLETE
                r['EndTime'] = r.get('LastActive') or r.get('StartTime', u'')
                r['Note'] = u'Revit stopped without closing the model (crash / power off / forced close)'
                changed = True
                fixed += 1
        if changed:
            save_rows(path, rows, readable)
    return fixed


def recover(root, staff, pc):
    """rows waiting in a spare file, or left in a .tmp by a save that could not finish, go back into this person's
    record files.  -> number of record files that are whole again"""
    done = 0
    if not os.path.isdir(root):
        return done
    base = u'%s__%s.csv' % (safe_name(staff, 'staff'), safe_name(pc, 'PC'))
    for name in sorted(os.listdir(root)):
        path = os.path.join(root, name, base)
        left = [p for p in (path + '.tmp', path + SPARE + '.tmp') if os.path.exists(p)]
        if not left and not os.path.exists(path + SPARE):
            continue
        rows, readable = load_rows(path)
        for p in left:
            merge_rows(rows, dict((sid, r) for sid, r in read_file(p).items() if _valid(r)))
        if save_rows(path, rows, readable):
            done += 1
            for p in left:
                _remove(p)
        else:
            _remove(path + SPARE + '.tmp')
    return done


# ------------------------------------------------------------------ the counting clock (no Revit, no Windows)
class Tracker(object):
    """feed it tick(now, doc, revit_in_front, idle_seconds); it keeps the sessions and writes them"""

    def __init__(self, root, staff, pc, idle_minutes=DEFAULT_IDLE_MINUTES, clock=None, revit_start=u'', pid=u''):
        self.root, self.staff, self.pc = root, u(staff), u(pc)
        self.revit_start, self.pid = u(revit_start), u(pid)
        self.state = u'not started'   # 'counting' or why nothing is counted
        self.pause_since = None       # when counting stopped
        self.last_pause = None        # (from, to) of the last finished pause
        self.idle_limit = max(1, int(idle_minutes)) * 60
        self.clock = clock or datetime.datetime.now
        self.sessions = {}            # doc key -> session row (open)
        self.on_spare = set()         # record files that are open in another program right now
        self.last_tick = None
        self.last_save = None
        self.paused_reason = None     # 'sleep' / 'locked' while the PC is asleep or locked
        self.dirty = set()

    # --- power / lock
    def suspend(self, reason):
        self.paused_reason = reason
        self._state(u'PC asleep or locked', self.clock())
        self.save(force=True)

    def resume(self):
        self.paused_reason = None
        self.last_tick = self.clock()                         # the sleep / lock gap is skipped

    # --- sessions
    def _new_id(self, now):
        return u'%s-%s-%s' % (now.strftime('%Y%m%d%H%M%S'), safe_name(self.pc, 'PC')[:12], new_salt()[:8])

    def _session(self, doc, now):
        key = doc['key']
        s = self.sessions.get(key)
        if s is not None and s['WorkDate'] != now.strftime('%Y-%m-%d'):
            self._close(key, CLOSED, u'split at midnight')    # one session per day -> daily totals stay clean
            s = None
        if s is None:
            s = {'SessionID': self._new_id(now), 'Project': doc['project'], 'ProjectNumber': doc.get('number', u''),
                 'Model': doc['model'], 'Staff': self.staff, 'PC': self.pc, 'WorkDate': now.strftime('%Y-%m-%d'),
                 'StartTime': ts(now), 'LastActive': ts(now), 'EndTime': u'', 'WorkingSeconds': u'0',
                 'Status': OPEN, 'Note': u'', 'RevitStart': self.revit_start, 'RevitPID': self.pid}
            self.sessions[key] = s
            self.dirty.add(key)
        return s

    def _path(self, s):
        return file_for(self.root, s['Project'], self.staff, self.pc)

    def _write(self, s):
        path = self._path(s)
        rows, readable = load_rows(path)                      # read fresh: corrections made meanwhile are kept
        rows[s['SessionID']] = dict(s)
        self._note(path, save_rows(path, rows, readable))

    def _note(self, path, in_record):
        """one log line when a record file gets locked, one when it is free again (not one per save)"""
        if in_record and path in self.on_spare:
            self.on_spare.discard(path)
            log(u'record file free again, waiting rows merged back: %s' % path)
        elif not in_record and path not in self.on_spare:
            self.on_spare.add(path)
            log(u'record file is open in another program - saving to the spare file until it is closed: %s%s'
                % (path, SPARE))

    def _close(self, key, status, note=u''):
        s = self.sessions.pop(key, None)
        if s is None:
            return
        s['Status'] = status
        s['EndTime'] = s['LastActive']
        if note:
            s['Note'] = note
        try:
            if int(float(s['WorkingSeconds'] or 0)) > 0:
                self._write(s)
            else:
                self._drop(s)                                 # opened but never worked in -> no empty line
        except Exception:
            log_error('close session %s' % s.get('SessionID'))
        self.dirty.discard(key)

    def _drop(self, s):
        path = self._path(s)
        rows, readable = load_rows(path)
        if s['SessionID'] in rows:
            del rows[s['SessionID']]
            self._note(path, save_rows(path, rows, readable))

    # --- why time is or is not counted
    def _why(self, doc, revit_in_front, idle_seconds):
        if self.paused_reason:
            return u'PC asleep or locked'
        if not doc:
            return u'no project model is open'
        if not revit_in_front:
            return u'Revit is not the front window'
        if idle_seconds is None or idle_seconds >= self.idle_limit:
            return u'no mouse or keyboard for %d min' % (self.idle_limit // 60)
        return u'counting'

    def _state(self, state, now, since=None):
        """one log line each time counting starts or stops"""
        if state == self.state:
            return
        if state == u'counting':
            if self.pause_since:
                self.last_pause = (self.pause_since, since or now)
            self.pause_since = None
            log(u'counting Working Time (Revit %s)' % self.pid)
        else:
            self.pause_since = self.pause_since or since or now
            log(u'not counting: %s (Revit %s)' % (state, self.pid))
        self.state = state

    # --- the clock
    def tick(self, doc, revit_in_front, idle_seconds):
        """doc: {'key','project','number','model'} or None.  -> seconds counted now"""
        now = self.clock()
        last, self.last_tick = self.last_tick, now
        if self.paused_reason or last is None:
            return 0
        gap = (now - last).total_seconds()
        if gap <= 0 or gap > MAX_GAP_SECONDS:
            return 0                                          # clock jump / long freeze / missed sleep event
        counted = 0
        why = self._why(doc, revit_in_front, idle_seconds)
        self._state(why, now, last)
        if why == u'counting':
            old = self.sessions.get(doc['key'])
            if old is not None and old['WorkDate'] != now.strftime('%Y-%m-%d'):
                midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
                before = max(0, int(round((midnight - last).total_seconds())))
                if before:                                    # the part before 00:00 belongs to yesterday
                    old['WorkingSeconds'] = u'%d' % (int(float(old['WorkingSeconds'] or 0)) + before)
                    old['LastActive'] = ts(midnight - datetime.timedelta(seconds=1))
                    gap -= before
                self._close(doc['key'], CLOSED, u'split at midnight')
            s = self._session(doc, now)
            s['WorkingSeconds'] = u'%d' % (int(float(s['WorkingSeconds'] or 0)) + int(round(gap)))
            s['LastActive'] = ts(now)
            self.dirty.add(doc['key'])
            counted = int(round(gap))
        self.save()
        return counted

    def save(self, force=False):
        now = self.clock()
        if not force and self.last_save and (now - self.last_save).total_seconds() < SAVE_SECONDS:
            return
        self.last_save = now
        for key in list(self.dirty):
            s = self.sessions.get(key)
            if s is not None and int(float(s['WorkingSeconds'] or 0)) > 0:
                try:
                    self._write(s)
                except Exception:
                    log_error('save session %s' % s.get('SessionID'))
                    continue
            self.dirty.discard(key)

    def doc_closed(self, key):
        self._close(key, CLOSED)

    def stop_all(self):
        for key in list(self.sessions):
            self._close(key, CLOSED)


# ------------------------------------------------------------------ report
def load_all(root, now=None, live_ids=(), alive=None):
    """every session of every project -> list of dicts with numbers; stale Open -> Incomplete Session.
    Record file + spare file are read as one, and a SessionID is taken once -> nothing is counted twice."""
    now = now or datetime.datetime.now()
    found = {}
    for path in all_files(root):
        for sid, r in load_rows(path)[0].items():
            old = found.get(sid)
            if old is None or _rank(r) > _rank(old[0]):
                found[sid] = (r, path)
    out = []
    for sid in sorted(found, key=lambda k: (found[k][0].get('StartTime', u''), k)):
        r, path = found[sid]
        start, last, end = parse_ts(r.get('StartTime')), parse_ts(r.get('LastActive')), parse_ts(r.get('EndTime'))
        if not start:
            continue
        work = _seconds(r)
        status = r.get('Status') or OPEN
        if status == OPEN and r.get('SessionID') not in live_ids and last and \
                (now - last).total_seconds() > STALE_SECONDS and not (alive and alive(r)):
            status = INCOMPLETE
        stop = end or last or start
        span = max(0, int((stop - start).total_seconds()))
        row = dict(r)
        row.update({'_start': start, '_stop': stop, '_work': work, '_pause': max(0, span - work),
                    '_status': status, '_file': path})
        out.append(row)
    return out


def period_key(d, period):
    if period == 'week':
        y, w, _ = d.isocalendar()
        return u'%d-W%02d' % (y, w)
    if period == 'month':
        return d.strftime('%Y-%m')
    return d.strftime('%Y-%m-%d')


def summarise(rows, period, project=None):
    """-> sorted list of (period, project, staff, model, working s, pause s, sessions, incomplete)"""
    acc = {}
    for r in rows:
        if project and r.get('Project') != project:
            continue
        d = parse_ts(r.get('WorkDate', u'') + u' 00:00:00') or r['_start']
        k = (period_key(d, period), r.get('Project', u''), r.get('Staff', u''), r.get('Model', u''))
        a = acc.setdefault(k, [0, 0, 0, 0])
        a[0] += r['_work']
        a[1] += r['_pause']
        a[2] += 1
        a[3] += 1 if r['_status'] == INCOMPLETE else 0
    return sorted([k + tuple(v) for k, v in acc.items()], key=lambda x: (x[0], x[1], x[2], x[3]), reverse=False)


def today_week_month(rows, now=None, project=None):
    """-> list of (project, staff, model, today s, week s, month s) like the Tracker window"""
    now = now or datetime.datetime.now()
    tk, wk, mk = period_key(now, 'day'), period_key(now, 'week'), period_key(now, 'month')
    acc = {}
    for r in rows:
        if project and r.get('Project') != project:
            continue
        d = parse_ts(r.get('WorkDate', u'') + u' 00:00:00') or r['_start']
        k = (r.get('Project', u''), r.get('Staff', u''), r.get('Model', u''))
        a = acc.setdefault(k, [0, 0, 0])
        if period_key(d, 'day') == tk:
            a[0] += r['_work']
        if period_key(d, 'week') == wk:
            a[1] += r['_work']
        if period_key(d, 'month') == mk:
            a[2] += r['_work']
    return sorted([k + tuple(v) for k, v in acc.items() if any(v)])


def current_session(rows, status, now=None):
    """what the Tracker window shows about THIS Revit -> list of (item, value).  status: see status() below"""
    now = now or datetime.datetime.now()
    mine = [r for r in rows if r.get('RevitPID') == status['pid'] and r.get('RevitStart') == status['revit_start']]
    opened = parse_ts(status['revit_start'])
    work = sum(r['_work'] for r in mine)
    clock = lambda d: d.strftime('%d-%m-%Y %H:%M:%S') if d else u'-'
    first = min([r['_start'] for r in mine]) if mine else None
    activity = max([parse_ts(r.get('LastActive')) or r['_start'] for r in mine]) if mine else None
    open_ids = [r['SessionID'] for r in mine if r.get('Status') == OPEN]
    since, last = status.get('pause_since'), status.get('last_pause')
    state = status.get('state') or u'not started'
    return [
        (u'Status', u'Counting' if state == u'counting' else u'Not counting: %s' % state),
        (u'Working Time', hm(work)),
        (u'Pause Time (since Revit opened)', hm((now - opened).total_seconds() - work) if opened else u'-'),
        (u'Revit opened', clock(opened)),
        (u'Work start', clock(first)),
        (u'Last activity', clock(activity)),
        (u'Current time', clock(now)),
        (u'Pause now since', clock(since)),
        (u'Last pause', u'%s to %s' % (clock(last[0]), clock(last[1])) if last else u'-'),
        (u'Session ID', u', '.join(open_ids) or u'-'),
        (u'Time zone', tz_name()),
    ]


def correct_session(row, working_seconds, note=u''):
    """BIM Manager correction of an Incomplete Session (written back into that person's file)"""
    path = row['_file']
    rows, readable = load_rows(path)
    r = rows.get(row['SessionID'])
    if r is None:
        return False
    r['WorkingSeconds'] = u'%d' % max(0, int(working_seconds))
    r['Status'] = CORRECTED
    r['EndTime'] = r.get('EndTime') or r.get('LastActive') or r.get('StartTime', u'')
    r['Note'] = note or u'corrected by BIM Manager %s' % ts(datetime.datetime.now())
    save_rows(path, rows, readable)
    return True


# ------------------------------------------------------------------ Revit + Windows wiring (only inside Revit)
_LIVE = {}


def _doc_info(doc):
    """{'key','project','number','model'} for a project document, None for families / none"""
    if doc is None or doc.IsFamilyDocument:
        return None
    model = u(doc.Title or u'')
    path = u(doc.PathName or u'')
    try:
        if doc.IsWorkshared:
            from Autodesk.Revit.DB import ModelPathUtils
            central = ModelPathUtils.ConvertModelPathToUserVisiblePath(doc.GetWorksharingCentralModelPath())
            if central:
                path = u(central)
                model = os.path.splitext(os.path.basename(path))[0]
    except Exception:
        pass
    if model.lower().endswith('.rvt'):
        model = model[:-4]
    name = number = u''
    try:
        pi = doc.ProjectInformation
        name, number = u(pi.Name or u'').strip(), u(pi.Number or u'').strip()
    except Exception:
        pass
    if name.lower() in (u'', u'project name'):
        name = u''
    if number.lower() in (u'project number',):
        number = u''
    project = name or number or model or u'Unsaved model'
    if name and number and number not in name:
        project = u'%s_%s' % (number, name)
    return {'key': (path or model).lower(), 'project': project, 'number': number, 'model': model or u'Unsaved model'}


def _process_start(process):
    return datetime.datetime.strptime(process.StartTime.ToString('yyyy-MM-dd HH:mm:ss'), FMT)


def this_revit():
    """(start time as text, process number) of the Revit this code runs in"""
    try:
        from System.Diagnostics import Process
        p = Process.GetCurrentProcess()
        return ts(_process_start(p)), u'%d' % p.Id
    except Exception:
        log_error('Revit start time')
        return ts(datetime.datetime.now()), u'%d' % os.getpid()


def revit_alive(row):
    """True when the Revit that wrote this row is still running on this PC"""
    try:
        import System
        from System.Diagnostics import Process
        if row.get('PC') != u(System.Environment.MachineName):
            return False
        p = Process.GetProcessById(int(row.get('RevitPID')))
        started = parse_ts(row.get('RevitStart'))
        return p.ProcessName.lower() == 'revit' and abs((_process_start(p) - started).total_seconds()) < 5
    except Exception:
        return False                                          # no such process / an old row without the number


def _win_helpers():
    """revit_in_front(), idle_seconds() from user32 (only checks, nothing recorded); None if not available"""
    try:
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32

        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [('cbSize', wintypes.UINT), ('dwTime', wintypes.DWORD)]

        me = kernel32.GetCurrentProcessId()

        def in_front():
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(pid))
            return pid.value == me

        def idle():
            li = LASTINPUTINFO()
            li.cbSize = ctypes.sizeof(LASTINPUTINFO)
            if not user32.GetLastInputInfo(ctypes.byref(li)):
                return None
            return (((kernel32.GetTickCount() & 0xFFFFFFFF) - li.dwTime) & 0xFFFFFFFF) / 1000.0
        in_front()
        idle()
        return in_front, idle
    except Exception:
        log_error('windows helpers (falling back to Revit activity)')
        return None, None


def start(uiapp=None):
    """called once from startup.py.  Safe: any problem goes to the log and Revit carries on."""
    import System
    old = System.AppDomain.CurrentDomain.GetData('IITR_STOP')
    if old is not None:
        try:
            old()                                            # pyRevit reload: stop the previous clock first
        except Exception:
            pass
    if not tracking_enabled():
        _LIVE.clear()
        System.AppDomain.CurrentDomain.SetData('IITR_API', None)
        log(u'Working Time is not recorded on this PC (switched off)')
        return None
    if uiapp is None:
        from pyrevit import HOST_APP
        uiapp = HOST_APP.uiapp
    import clr
    clr.AddReference('WindowsBase')
    clr.AddReference('System')
    from System.Windows.Threading import DispatcherTimer
    from Microsoft.Win32 import SystemEvents, PowerModes, SessionSwitchReason

    root = records_root()
    s = settings(root)
    staff = u(System.Environment.UserName)
    pc = u(System.Environment.MachineName)
    revit_start, pid = this_revit()
    tracker = Tracker(root, staff, pc, s.get('idle_minutes', DEFAULT_IDLE_MINUTES), revit_start=revit_start, pid=pid)
    try:
        n = recover(root, staff, pc)
        if n:
            log(u'%d record file(s): waiting rows merged back' % n)
    except Exception:
        log_error('merge waiting rows')
    try:
        # a second Revit must not close the sessions of one that is still running (this one: after a pyRevit reload
        # the old clock has already closed them)
        n = close_left_open(root, staff, pc, datetime.datetime.now(),
                            alive=lambda r: r.get('RevitPID') != pid and revit_alive(r))
        if n:
            log(u'%d session(s) left open last time -> Incomplete Session' % n)
    except Exception:
        log_error('close left-open sessions')
    in_front, idle = _win_helpers()
    state = {'doc': None, 'seen': None, 'activity': datetime.datetime.now()}

    def remember(doc):
        try:
            state['doc'] = _doc_info(doc)
        except Exception:
            state['doc'] = None

    def on_idling(sender, args):
        now = datetime.datetime.now()
        state['activity'] = now                              # Revit got input (fallback activity signal)
        if state['seen'] is None or (now - state['seen']).total_seconds() >= 5:
            state['seen'] = now
            try:
                ui = sender.ActiveUIDocument
                remember(ui.Document if ui is not None else None)
            except Exception:
                state['doc'] = None

    def on_view(sender, args):
        state['activity'] = datetime.datetime.now()
        try:
            remember(args.Document)
        except Exception:
            pass

    def on_closing(sender, args):
        try:
            info = _doc_info(args.Document)
            if info:
                tracker.doc_closed(info['key'])
                if state['doc'] and state['doc']['key'] == info['key']:
                    state['doc'] = None
        except Exception:
            log_error('document closing')

    def on_app_closing(sender, args):
        try:
            tracker.stop_all()
        except Exception:
            log_error('Revit closing')

    def on_tick(sender, args):
        try:
            now = datetime.datetime.now()
            front = in_front() if in_front else True
            quiet = idle() if idle else (now - state['activity']).total_seconds()
            if not in_front and (now - state['activity']).total_seconds() > tracker.idle_limit:
                front = False
            tracker.tick(state['doc'], front, quiet)
        except Exception:
            log_error('tick')

    def on_power(sender, args):
        if args.Mode == PowerModes.Suspend:
            tracker.suspend('sleep')
        elif args.Mode == PowerModes.Resume:
            tracker.resume()

    def on_switch(sender, args):
        if args.Reason in (SessionSwitchReason.SessionLock, SessionSwitchReason.ConsoleDisconnect,
                           SessionSwitchReason.RemoteDisconnect):
            tracker.suspend('locked')
        elif args.Reason in (SessionSwitchReason.SessionUnlock, SessionSwitchReason.ConsoleConnect,
                             SessionSwitchReason.RemoteConnect):
            tracker.resume()

    timer = DispatcherTimer()
    timer.Interval = System.TimeSpan.FromSeconds(TICK_SECONDS)
    timer.Tick += on_tick
    uiapp.Idling += on_idling
    uiapp.ViewActivated += on_view
    uiapp.Application.DocumentClosing += on_closing
    uiapp.ApplicationClosing += on_app_closing
    SystemEvents.PowerModeChanged += on_power
    SystemEvents.SessionSwitch += on_switch
    timer.Start()
    tracker.last_tick = datetime.datetime.now()

    def stop():
        timer.Stop()
        for ev, fn in ((uiapp.Idling, on_idling), (uiapp.ViewActivated, on_view),
                       (uiapp.Application.DocumentClosing, on_closing), (uiapp.ApplicationClosing, on_app_closing),
                       (SystemEvents.PowerModeChanged, on_power), (SystemEvents.SessionSwitch, on_switch)):
            try:
                ev -= fn
            except Exception:
                pass
        tracker.stop_all()
    System.AppDomain.CurrentDomain.SetData('IITR_STOP', stop)
    _LIVE.update({'tracker': tracker, 'state': state})
    System.AppDomain.CurrentDomain.SetData('IITR_API', _api(tracker))  # the button may run in another Python engine
    log(u'tracker started for %s on %s, records: %s, idle %d min, windows checks %s' % (
        staff, pc, root, tracker.idle_limit // 60, 'on' if in_front else 'off'))
    return tracker


def _api(tracker):
    """what the Tracker window may ask of the running clock"""
    def status():
        return {'pid': tracker.pid, 'revit_start': tracker.revit_start, 'root': tracker.root, 'state': tracker.state,
                'pause_since': tracker.pause_since, 'last_pause': tracker.last_pause}
    return {'status': status, 'save': lambda: tracker.save(force=True),
            'ids': lambda: set(s['SessionID'] for s in tracker.sessions.values())}


def _running():
    t = _LIVE.get('tracker')
    if t:
        return _api(t)
    try:
        import System
        return System.AppDomain.CurrentDomain.GetData('IITR_API')
    except Exception:
        return None


def status():
    """None when no clock of this version runs in this Revit"""
    api = _running()
    return api['status']() if api else None


def live_ids():
    """session IDs being counted right now in this Revit (not Incomplete)"""
    api = _running()
    return api['ids']() if api else set()


def save_now():
    api = _running()
    if api:
        api['save']()
