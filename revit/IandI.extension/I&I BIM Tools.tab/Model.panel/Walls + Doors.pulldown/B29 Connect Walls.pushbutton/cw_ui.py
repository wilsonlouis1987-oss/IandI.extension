# -*- coding: utf-8 -*-
"""B29 Connect Walls: the window."""
import clr
clr.AddReference('System.Windows.Forms')
clr.AddReference('System.Drawing')
import System
import System.Drawing as D
import System.Windows.Forms as WF

SCOPES = ['Selected walls', 'This floor (level of the open plan)', 'All floors']


def line(problem):
    if problem['kind'] == 'join switched off':
        change = u'switch the join on'
    elif problem['mm'] >= 0:
        change = u'make %d mm longer' % problem['mm']
    else:
        change = u'make %d mm shorter' % -problem['mm']
    return u'%s   |   %s   |   wall %s: %s' % (problem['level'], problem['kind'], problem['wall'], change)


class Window(WF.Form):
    """check(scope, gap_mm) -> (problems, note). After closing: .action is 'fix', 'show', 'rejoin', 'report' or None."""

    def __init__(self, title, scopes, start, check):
        self.check, self.action, self.problems, self.picked = check, None, [], []
        self.Text = title
        self.Font = D.Font('Segoe UI', 9.5)
        self.ClientSize = D.Size(640, 430)
        self.MinimumSize = D.Size(560, 360)
        self.StartPosition = WF.FormStartPosition.CenterScreen
        self.BackColor = D.Color.White
        anchor = WF.AnchorStyles
        top = anchor.Top | anchor.Left
        self._label('Where', 12, 16)
        self.scope = self._add(WF.ComboBox(), 100, 12, 270, 26, top)
        self.scope.DropDownStyle = WF.ComboBoxStyle.DropDownList
        for item in scopes:
            self.scope.Items.Add(item)
        self.scope.SelectedIndex = scopes.index(start)
        self._label('Biggest gap', 12, 50)
        self.gap = self._add(WF.NumericUpDown(), 100, 47, 80, 26, top)
        self.gap.Minimum, self.gap.Maximum, self.gap.Increment = 10, 1000, 50
        self.gap.Value = 300
        self._label('mm  (bigger gaps are left alone)', 186, 50)
        self.again = self._button('Check', 520, 12, top | anchor.Right, lambda s, a: self.run())
        self.again.Left, self.again.Anchor = 520, anchor.Top | anchor.Right
        self.report = self._button('Corner report', 520, 48, anchor.Top | anchor.Right,
                                   lambda s, a: self.leave('report'))
        self.report.Left, self.report.Anchor = 520, anchor.Top | anchor.Right
        self.note = self._label('', 12, 84)
        self.rows = self._add(WF.ListBox(), 12, 108, 616, 260, top | anchor.Right | anchor.Bottom)
        self.rows.SelectionMode = WF.SelectionMode.MultiExtended
        self.rows.HorizontalScrollbar = True
        self.rows.IntegralHeight = False
        low = anchor.Bottom | anchor.Left
        self.fix = self._button('Connect all', 12, 384, low, lambda s, a: self.leave('fix'))
        self.fix.Width = 220
        self.fix.BackColor, self.fix.ForeColor = D.Color.FromArgb(26, 111, 212), D.Color.White
        self.fix.FlatStyle = WF.FlatStyle.Flat
        self.show_me = self._button('Show in model', 244, 384, low, lambda s, a: self.leave('show'))
        self.rejoin = self._button('Re-join corners', 364, 384, low, lambda s, a: self.leave('rejoin'))
        self.rejoin.Width = 140
        self.close = self._button('Close', 520, 384, anchor.Bottom | anchor.Right, lambda s, a: self.leave(None))
        self.CancelButton = self.close
        self.rows.SelectedIndexChanged += lambda s, a: self.buttons()
        self.scope.SelectedIndexChanged += lambda s, a: self.run()
        self.gap.ValueChanged += lambda s, a: self.run()
        self.run()

    def _add(self, control, x, y, w, h, anchor):
        control.Location, control.Size = D.Point(x, y), D.Size(w, h)
        self.Controls.Add(control)
        control.Anchor = anchor
        return control

    def _label(self, words, x, y):
        label = self._add(WF.Label(), x, y, 10, 20, WF.AnchorStyles.Top | WF.AnchorStyles.Left)
        label.AutoSize, label.Text = True, words
        return label

    def _button(self, words, x, y, anchor, action):
        button = self._add(WF.Button(), x, y, 108, 32, anchor)
        button.Text = words
        button.Click += action
        return button

    def run(self):
        self.problems, note = self.check(str(self.scope.SelectedItem), int(self.gap.Value))
        self.rows.Items.Clear()
        for problem in self.problems:
            self.rows.Items.Add(line(problem))
        self.note.Text = note
        self.buttons()

    def buttons(self):
        some = self.rows.SelectedIndices.Count
        self.fix.Enabled = bool(self.problems)
        self.fix.Text = 'Connect the %d chosen' % some if some else 'Connect all (%d)' % len(self.problems)
        self.show_me.Enabled = bool(self.problems)

    def leave(self, action):
        self.action = action
        self.picked = [self.problems[i] for i in self.rows.SelectedIndices] or list(self.problems)
        self.Close()
