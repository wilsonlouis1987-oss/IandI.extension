# -*- coding: utf-8 -*-
"""I&I Revit Working-Time Monitor - the Tracker window (BIM Manager password first).
Shows Working Time and Pause Time per project, staff member and Revit model: today / this week / this month,
and daily, weekly or monthly lists; Incomplete Sessions can be corrected; Export to Excel."""
import datetime
import os
import re

import clr
clr.AddReference('System')
clr.AddReference('System.Windows.Forms')
clr.AddReference('System.Drawing')
import System
import System.Windows.Forms as WF
from System.Drawing import Point, Size

import iitk_core as kcore
import iitk_ui as ui
import iitr_core as core

TITLE = 'Tracker - Revit Working Time'
TRIES = 3


# ------------------------------------------------------------------ password box
def ask_password(prompt='BIM Manager password'):
    f = WF.Form()
    f.Text = '%s - %s' % (ui.BRAND, 'Tracker')
    f.FormBorderStyle = WF.FormBorderStyle.FixedDialog
    f.StartPosition = WF.FormStartPosition.CenterScreen
    f.MinimizeBox = f.MaximizeBox = False
    f.ShowIcon = False
    f.ClientSize = Size(330, 118)
    lab = WF.Label()
    lab.Text = prompt
    lab.Location = Point(14, 14)
    lab.Size = Size(300, 20)
    box = WF.TextBox()
    box.UseSystemPasswordChar = True
    box.Location = Point(14, 38)
    box.Size = Size(300, 24)
    ok = WF.Button()
    ok.Text = 'Open'
    ok.DialogResult = WF.DialogResult.OK
    ok.Location = Point(146, 76)
    ok.Size = Size(80, 28)
    cancel = WF.Button()
    cancel.Text = 'Cancel'
    cancel.DialogResult = WF.DialogResult.Cancel
    cancel.Location = Point(234, 76)
    cancel.Size = Size(80, 28)
    for c in (lab, box, ok, cancel):
        f.Controls.Add(c)
    f.AcceptButton, f.CancelButton = ok, cancel
    answer = box.Text if f.ShowDialog() == WF.DialogResult.OK else None
    if answer is not None:
        answer = box.Text
    f.Dispose()
    return answer


def unlock():
    for i in range(TRIES):
        pw = ask_password('BIM Manager password' if i == 0 else 'Wrong password - try again (%d left)' % (TRIES - i))
        if pw is None:
            return False
        if core.check_password(pw):
            return True
    ui.warn('Wrong password. The Tracker stays locked.', 'Tracker')
    core.log('Tracker: wrong password %d times' % TRIES)
    return False


# ------------------------------------------------------------------ helpers
def parse_hm(text):
    """'1.50' / '1.50 hrs' / '6:35' / '6 h 35 m' -> seconds"""
    t = re.sub(r'\s*hrs?$', '', (text or '').strip().lower())
    m = re.match(r'^(\d+)\s*[:h]\s*(\d{1,2})\s*m?$', t)
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60
    try:
        return int(round(float(t.replace(',', '.')) * 3600))
    except ValueError:
        raise kcore.UserError('Type the Working Time in hours, for example 1.50 (or 1:30)')


PERIODS = [('now', 'Today / week / month'), ('day', 'Daily'), ('week', 'Weekly'), ('month', 'Monthly')]


def tables_for(rows, project, now):
    """the same lists as the window, ready for Excel"""
    t = []
    head = ['Project', 'Staff', 'Revit model', 'Today Working Time', 'This week Working Time', 'This month Working Time']
    t.append(('Summary', 'Revit Working Time - %s' % now.strftime('%d-%m-%Y'), head,
              [[p, s, m, core.hm(a), core.hm(b), core.hm(c)] for p, s, m, a, b, c in
               core.today_week_month(rows, now, project)]))
    head = ['Period', 'Project', 'Staff', 'Revit model', 'Working Time', 'Pause Time', 'Sessions', 'Incomplete Session']
    for key, name in (('day', 'Daily'), ('week', 'Weekly'), ('month', 'Monthly')):
        t.append((name, '%s Working Time and Pause Time' % name, head,
                  [[k, p, s, m, core.hm(w), core.hm(pa), n, inc] for k, p, s, m, w, pa, n, inc in
                   core.summarise(rows, key, project)]))
    head = ['Project', 'Revit model', 'Staff', 'PC', 'Work date', 'Start time', 'Stop time', 'Working Time',
            'Pause Time', 'Status', 'Note', 'Session ID', 'Revit opened']
    srt = sorted([r for r in rows if not project or r.get('Project') == project], key=lambda r: r['_start'])
    t.append(('Sessions', 'Every session', head,
              [[r.get('Project'), r.get('Model'), r.get('Staff'), r.get('PC'), r.get('WorkDate'), core.ts(r['_start']),
                core.ts(r['_stop']), core.hm(r['_work']), core.hm(r['_pause']), r['_status'], r.get('Note', ''),
                r.get('SessionID'), r.get('RevitStart', '')] for r in srt]))
    return t


# ------------------------------------------------------------------ the window
def read_rows():
    return core.load_all(core.records_root(), datetime.datetime.now(), core.live_ids(), core.revit_alive)


def current_rows():
    """the lines of the Current Session box; reading never changes a start time"""
    st = core.status()
    if st is None:
        if not core.tracking_enabled():
            return [(u'Status', u'Working Time is not recorded on this PC')]
        return [(u'Status', u'Close Revit and open it again to see the current session')]
    core.save_now()
    now = datetime.datetime.now()
    return core.current_session(core.load_all(st['root'], now, core.live_ids(), core.revit_alive), st, now)


def build():
    now = datetime.datetime.now()
    state = {'rows': read_rows()}
    projects = sorted(set(r.get('Project', '') for r in state['rows']))
    w = ui.Window(TITLE)

    now_box = w.section('Current Session   (this Revit)')
    now_box.grid(['Item', 'Value'], checkable=False, height=282, key='now')
    now_box.row('', w.button('Refresh Current Session', lambda: show_current()))

    s = w.section('1. Revit Working Time   (recorded by itself while staff work in Revit)')
    s.row('Project', w.combo('project', [('', 'All projects')] + [(p, p) for p in projects], '', 330),
          w.button('Refresh', lambda: refresh(True)))
    s.row('Show', w.radios('period', PERIODS, 'now'), w.button('Show', lambda: refresh(False)))
    s.grid(['Project', 'Staff', 'Revit model', 'Today', 'This week', 'This month'], checkable=False, height=260,
           key='main')
    total = w.label(u' ' * 150)
    s.row('', total)

    s2 = w.section('2. Incomplete Sessions   (Revit stopped without closing the model)')
    s2.grid(['Project', 'Staff', 'Revit model', 'Date', 'Start', 'Last activity', 'Working Time'], checkable=True,
            height=120, key='inc')
    s2.row('Working Time for the ticked lines', w.text('fix', '', 80), w.label('hours, e.g. 1.50', grey=True),
           w.button('Save correction', lambda: correct()))

    st = core.settings()
    s3 = w.section('3. Settings   (BIM Manager)')
    folder = w.label(u'Records folder: %s' % core.records_root(), grey=True)
    s3.row('', folder)
    s3.row('', w.button('Change records folder...', lambda: change_folder()),
           w.button('Change password...', lambda: change_pw()),
           w.label('Pause Time starts after (minutes)'), w.text('idle', u'%s' % st.get('idle_minutes', 5), 40),
           w.button('Save', lambda: save_idle()))
    s3.row('', w.check('track', 'Record Working Time on this PC  (used after the next Revit start)',
                       core.tracking_enabled()))

    def show_current():
        w.grids['now'].set_rows([{'cells': [item, value]} for item, value in current_rows()])

    def refresh(reload_files):
        if reload_files:
            state['rows'] = read_rows()
        show_current()
        rows, project, period = state['rows'], w.get('project') or None, w.get('period')
        g = w.grids['main']
        if period == 'now':
            data = core.today_week_month(rows, datetime.datetime.now(), project)
            g.set_columns(['Project', 'Staff', 'Revit model', 'Today', 'This week', 'This month'])
            g.set_rows([{'cells': [p, sf, m, core.hm(a), core.hm(b), core.hm(c)]} for p, sf, m, a, b, c in data])
            total.control.Text = u'Total Working Time:  today %s,  this week %s,  this month %s' % (
                core.hm(sum(x[3] for x in data)), core.hm(sum(x[4] for x in data)), core.hm(sum(x[5] for x in data)))
        else:
            data = core.summarise(rows, period, project)
            g.set_columns(['Period', 'Project', 'Staff', 'Revit model', 'Working Time', 'Pause Time', 'Sessions'])
            g.set_rows([{'cells': [k, p, sf, m, core.hm(wk), core.hm(pa), n],
                         'status': 'warn' if inc else ''} for k, p, sf, m, wk, pa, n, inc in data])
            total.control.Text = u'Total Working Time %s,  Pause Time %s   (yellow = has an Incomplete Session)' % (
                core.hm(sum(x[4] for x in data)), core.hm(sum(x[5] for x in data)))
        inc = [r for r in rows if r['_status'] == core.INCOMPLETE and (not project or r.get('Project') == project)]
        w.grids['inc'].set_rows([{'cells': [r.get('Project'), r.get('Staff'), r.get('Model'), r.get('WorkDate'),
                                            core.ts(r['_start'])[11:16], core.ts(r['_stop'])[11:16], core.hm(r['_work'])],
                                  'tag': r, 'status': 'warn'} for r in sorted(inc, key=lambda r: r['_start'])])

    def correct():
        picked = w.grids['inc'].ticked()
        if not picked:
            raise kcore.UserError('Tick the Incomplete Session lines to correct first.')
        secs = parse_hm(w.get('fix'))
        if not WF.MessageBox.Show(u'Set Working Time %s for %d session(s)?' % (core.hm(secs), len(picked)),
                                  '%s - please confirm' % ui.BRAND, WF.MessageBoxButtons.YesNo,
                                  WF.MessageBoxIcon.Question, WF.MessageBoxDefaultButton.Button2) == WF.DialogResult.Yes:
            return
        n = sum(1 for r in picked if core.correct_session(r, secs))
        core.log(u'Tracker: %d Incomplete Session(s) corrected to %s' % (n, core.hm(secs)))
        refresh(True)
        ui.info(u'%d session(s) corrected.' % n, 'Tracker')

    def change_folder():
        d = WF.FolderBrowserDialog()
        d.Description = 'Folder for the Revit Working Time records (a shared team folder if all PCs should report)'
        d.SelectedPath = core.records_root()
        if d.ShowDialog() != WF.DialogResult.OK:
            return
        core.save_now()
        old = core.settings()
        core.set_records_root(d.SelectedPath)
        if not os.path.exists(os.path.join(d.SelectedPath, 'tracker_settings.json')):
            core.save_settings(old, d.SelectedPath)          # keep the password in the new folder
        folder.control.Text = u'Records folder: %s   (tracking uses it after the next Revit start)' % d.SelectedPath
        refresh(True)

    def change_pw():
        a = ask_password('New password')
        if not a:
            return
        if len(a) < 4:
            raise kcore.UserError('Use at least 4 characters.')
        if ask_password('Type the new password again') != a:
            raise kcore.UserError('The two passwords were not the same. Nothing changed.')
        core.change_password(a)
        core.log('Tracker: password changed')
        ui.info('Password changed.', 'Tracker')

    def save_idle():
        try:
            minutes = int(w.get('idle'))
        except ValueError:
            raise kcore.UserError('Type the Pause Time minutes as a whole number, for example 5.')
        if not 1 <= minutes <= 60:
            raise kcore.UserError('Use 1 to 60 minutes.')
        st2 = core.settings()
        st2['idle_minutes'] = minutes
        core.save_settings(st2)
        core.set_tracking_enabled(w.get('track'))
        ui.info('Saved. It is used after the next Revit start.', 'Tracker')

    def export():
        now2 = datetime.datetime.now()
        project = w.get('project') or None
        name = 'Revit_Working_Time_%s_%s.xlsx' % (core.safe_name(project or 'All_projects'), now2.strftime('%Y-%m-%d'))
        ui.save_excel(name, tables_for(state['rows'], project, now2))

    w.buttons(('Export to Excel', export))
    w.show(on_open=lambda: refresh(False))


def run():
    try:
        core.save_now()                                      # the open session goes into the report too
        if unlock():
            build()
    except kcore.UserError as ex:
        ui.warn(u'%s' % ex, 'Tracker')
    except Exception as ex:
        core.log_error('Tracker window')
        ui.warn('The Tracker could not open:\n\n%s\n\nDetails: %s' % (ex, core.LOG), 'Tracker')
