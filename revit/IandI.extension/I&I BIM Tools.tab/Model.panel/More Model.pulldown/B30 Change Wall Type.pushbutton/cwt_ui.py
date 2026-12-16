# -*- coding: utf-8 -*-
"""B30 Change Wall Type: the window."""
import clr
clr.AddReference('System.Windows.Forms')
clr.AddReference('System.Drawing')
import System
import System.Drawing as D
import System.Windows.Forms as WF

SCOPES = ['Selected walls', 'This floor (level of the open plan)', 'All walls']
ALL_TYPES = u'All wall types'


class Window(WF.Form):
    """walls_of(scope) -> (walls, note, types); preview(walls, only, target, mm) -> [text of each row], rows.
    After closing: .action is 'apply' or None."""

    def __init__(self, title, scopes, walls_of, preview):
        self.walls_of, self.preview = walls_of, preview
        self.action, self.rows, self.thickness = None, [], None
        self.walls, self.types, self.only_keys, self.target_keys = [], {}, [], []
        self.Text = title
        self.Font = D.Font('Segoe UI', 9.5)
        self.ClientSize = D.Size(680, 470)
        self.MinimumSize = D.Size(640, 420)
        self.StartPosition = WF.FormStartPosition.CenterScreen
        self.BackColor = D.Color.White
        anchor = WF.AnchorStyles
        top = anchor.Top | anchor.Left
        wide = top | anchor.Right
        self._label('1. Which walls', 12, 16)
        self.scope = self._combo(150, 12, 300, wide)
        for item in scopes:
            self.scope.Items.Add(item)
        self._label('Only this type', 12, 50)
        self.only = self._combo(150, 46, 518, wide)
        self.by_type = self._add(WF.RadioButton(), 12, 86, 200, 24, top)
        self.by_type.Text, self.by_type.Checked = '2. Change to this type', True
        self.target = self._combo(230, 86, 438, wide)
        self.by_size = self._add(WF.RadioButton(), 12, 120, 200, 24, top)
        self.by_size.Text = '...or to this thickness'
        self.size = self._add(WF.NumericUpDown(), 230, 120, 90, 26, top)
        self.size.Minimum, self.size.Maximum, self.size.Increment = 10, 2000, 5
        self.size.Value = 150
        self._label('mm  (materials stay; new type if needed)', 326, 123)
        self.note = self._label('', 12, 156)
        self.list = self._add(WF.ListBox(), 12, 180, 656, 230, wide | anchor.Bottom)
        self.list.HorizontalScrollbar, self.list.IntegralHeight = True, False
        low = anchor.Bottom | anchor.Left
        self.go = self._add(WF.Button(), 12, 424, 220, 32, low)
        self.go.BackColor, self.go.ForeColor = D.Color.FromArgb(26, 111, 212), D.Color.White
        self.go.FlatStyle = WF.FlatStyle.Flat
        self.close = self._add(WF.Button(), 560, 424, 108, 32, anchor.Bottom | anchor.Right)
        self.close.Text = 'Close'
        self.CancelButton = self.close
        self.go.Click += lambda s, a: self.leave('apply')
        self.close.Click += lambda s, a: self.leave(None)
        self.scope.SelectedIndexChanged += lambda s, a: self.load()
        self.only.SelectedIndexChanged += lambda s, a: self.run()
        self.target.SelectedIndexChanged += lambda s, a: self.pick(self.by_type)
        self.size.ValueChanged += lambda s, a: self.pick(self.by_size)
        self.by_type.CheckedChanged += lambda s, a: self.run()
        self.loading = True
        self.scope.SelectedIndex = 0
        self.load()

    def _add(self, control, x, y, w, h, anchor):
        control.Location, control.Size = D.Point(x, y), D.Size(w, h)
        self.Controls.Add(control)
        control.Anchor = anchor
        return control

    def _label(self, words, x, y):
        label = self._add(WF.Label(), x, y, 10, 20, WF.AnchorStyles.Top | WF.AnchorStyles.Left)
        label.AutoSize, label.Text = True, words
        return label

    def _combo(self, x, y, w, anchor):
        box = self._add(WF.ComboBox(), x, y, w, 26, anchor)
        box.DropDownStyle = WF.ComboBoxStyle.DropDownList
        return box

    def load(self):
        """the walls of the chosen scope and the two type lists"""
        if self.scope.SelectedIndex < 0:
            return
        self.loading = True
        self.walls, self.base_note, self.types = self.walls_of(str(self.scope.SelectedItem))

        def words(key):
            one = self.types[key]
            return u'%s   (%d mm)' % (one['name'], round(one['mm'])) if one['basic'] else u'%s   (stacked)' % one['name']
        order = sorted(self.types, key=lambda k: (self.types[k]['name'].lower()))
        count = {}
        for wall in self.walls:
            count[wall['type']] = count.get(wall['type'], 0) + 1
        self.only_keys = [None] + [k for k in order if k in count]
        self.only.Items.Clear()
        for key in self.only_keys:
            self.only.Items.Add(ALL_TYPES if key is None else u'%s  - %d wall(s)' % (words(key), count[key]))
        self.only.SelectedIndex = 0
        keep = self.target_keys[self.target.SelectedIndex] if self.target.SelectedIndex >= 0 else None
        self.target_keys = order
        self.target.Items.Clear()
        for key in order:
            self.target.Items.Add(words(key))
        if order:
            self.target.SelectedIndex = order.index(keep) if keep in order else 0
        self.loading = False
        self.run()

    def pick(self, radio):
        if not self.loading:
            radio.Checked = True
            self.run()

    def run(self):
        if self.loading or self.only.SelectedIndex < 0:
            return
        only = self.only_keys[self.only.SelectedIndex]
        by_type = self.by_type.Checked
        target = self.target_keys[self.target.SelectedIndex] if by_type and self.target.SelectedIndex >= 0 else None
        self.thickness = None if by_type else float(int(self.size.Value))
        texts, self.rows = self.preview(self.walls, only, target, self.thickness)
        self.list.Items.Clear()
        for line in texts:
            self.list.Items.Add(line)
        count = sum(len(r['walls']) for r in self.rows if not r['why'])
        self.note.Text = self.base_note
        self.go.Text = 'Change %d wall(s)' % count
        self.go.Enabled = count > 0

    def leave(self, action):
        self.action = action
        self.Close()
