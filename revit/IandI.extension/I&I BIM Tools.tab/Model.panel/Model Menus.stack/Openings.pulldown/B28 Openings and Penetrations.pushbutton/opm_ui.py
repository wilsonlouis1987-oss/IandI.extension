# -*- coding: utf-8 -*-
"""Openings and Penetrations - the window: settings on top, the list of crossings, the actions below.
It changes nothing: show() returns the action the user chose."""
import clr
clr.AddReference('System.Windows.Forms')
clr.AddReference('System.Drawing')
import System.Windows.Forms as WF
from System.Drawing import Color, ContentAlignment, Font, FontStyle, Point, Size

import opm_core as core

HEADER = (38, 52, 69)
ACCENT = (0, 103, 192)
SOFT = (244, 246, 248)
TINT = {core.MISSING: (253, 232, 230), core.UPDATE: (255, 243, 214), core.GONE: (234, 234, 238),
        core.OK: (230, 244, 234), core.CUT: (228, 238, 250)}

DEFAULTS = {'pipes': True, 'ducts': True, 'trays': False, 'conduits': False, 'links': True, 'walls': True,
            'floors': True, 'round': True, 'pipe_clearance': 50, 'duct_clearance': 100, 'min_size': 0}

CHECKS = [('pipes', 'Pipes'), ('ducts', 'Ducts'), ('trays', 'Cable trays'), ('conduits', 'Conduits'),
          ('links', 'Linked models'), ('walls', 'Walls'), ('floors', 'Floors'), ('round', 'Round holes')]
NUMBERS = [('pipe_clearance', 'Pipe / conduit clearance (mm)'), ('duct_clearance', 'Duct / tray clearance (mm)'),
           ('min_size', 'Ignore smaller than (mm)')]

ACTIONS = [('check', 'Check'), ('create', 'Create missing'), ('update', 'Update sizes'), ('number', 'Number'),
           ('remove', 'Remove not needed'), ('show', 'Show in model'), ('export', 'Export schedule')]

COLUMNS = [('No', 70), ('Status', 90), ('Level', 90), ('Service', 80), ('Size', 80), ('Host', 50),
           ('Host type', 170), ('Opening x through', 130), ('From link', 100)]


def rgb(values):
    return Color.FromArgb(*values)


def cells(row):
    return [row.get('number', u''), row['status'], row.get('level', u''), row.get('service', u''),
            row.get('size', u''), row.get('host_kind', u''), row.get('host_type', u''),
            core.opening_text(row), row.get('link', u'')]


def build(options, rows, notes, selected_keys=()):
    """-> (form, read) ; read() -> (action, options, selected row keys)"""
    f = WF.Form()
    f.Text = 'I&I BIM Tools - Openings and Penetrations'
    f.Font = Font('Segoe UI', 9.0)
    f.ClientSize = Size(1000, 620)
    f.MinimumSize = Size(980, 520)
    f.StartPosition = WF.FormStartPosition.CenterScreen
    f.ShowIcon = False
    f.MinimizeBox = False
    f.BackColor = Color.White
    state = {'action': None}

    def add(parent, control, x, y, w, h, text=None, name=None, anchor=None):
        control.Location = Point(x, y)
        control.Size = Size(w, h)
        if text is not None:
            control.Text = text
        if name:
            control.Name = name
        if anchor is not None:
            control.Anchor = anchor
        parent.Controls.Add(control)
        return control

    top_left = WF.AnchorStyles.Top | WF.AnchorStyles.Left
    wide = top_left | WF.AnchorStyles.Right
    bottom_left = WF.AnchorStyles.Bottom | WF.AnchorStyles.Left

    head = add(f, WF.Panel(), 0, 0, 1000, 56, anchor=wide)
    head.BackColor = rgb(HEADER)
    title = add(head, WF.Label(), 16, 7, 600, 26, 'Openings and Penetrations')
    title.Font = Font('Segoe UI', 14.0, FontStyle.Bold)
    title.ForeColor = Color.White
    sub = add(head, WF.Label(), 18, 33, 700, 18, 'I&&I BIM Tools   |   pipes, ducts, trays and conduits through walls and floors')
    sub.ForeColor = rgb((190, 202, 214))

    box = add(f, WF.Panel(), 0, 56, 1000, 76, anchor=wide)
    box.BackColor = rgb(SOFT)
    checks = {}
    x = 16
    for key, text in CHECKS:
        c = add(box, WF.CheckBox(), x, 10, 110, 24, text, key)
        c.Checked = bool(options[key])
        checks[key] = c
        x += 112 if key != 'links' else 140
    numbers = {}
    x = 16
    for key, text in NUMBERS:
        add(box, WF.Label(), x, 44, 185, 20, text)
        n = add(box, WF.NumericUpDown(), x + 188, 42, 70, 24, name=key)
        n.Minimum, n.Maximum, n.Increment = 0, 2000, 10
        n.Value = options[key]
        numbers[key] = n
        x += 300

    grid = add(f, WF.DataGridView(), 12, 142, 976, 392, name='grid',
               anchor=wide | WF.AnchorStyles.Bottom)
    grid.ReadOnly = True
    grid.AllowUserToAddRows = False
    grid.AllowUserToResizeRows = False
    grid.RowHeadersVisible = False
    grid.MultiSelect = True
    grid.SelectionMode = WF.DataGridViewSelectionMode.FullRowSelect
    grid.BackgroundColor = Color.White
    grid.BorderStyle = WF.BorderStyle.FixedSingle
    grid.EnableHeadersVisualStyles = False
    grid.ColumnHeadersDefaultCellStyle.BackColor = rgb(SOFT)
    grid.ColumnHeadersDefaultCellStyle.Font = Font('Segoe UI', 9.0, FontStyle.Bold)
    grid.ColumnHeadersHeight = 30
    grid.ColumnHeadersHeightSizeMode = WF.DataGridViewColumnHeadersHeightSizeMode.DisableResizing
    grid.RowTemplate.Height = 24
    for text, width in COLUMNS:
        column = grid.Columns[grid.Columns.Add(text, text)]
        column.Width = width
        column.SortMode = WF.DataGridViewColumnSortMode.NotSortable
    shown = rows or []
    for row in shown:
        i = grid.Rows.Add()
        for j, value in enumerate(cells(row)):
            grid.Rows[i].Cells[j].Value = value
        grid.Rows[i].Cells[1].Style.BackColor = rgb(TINT[row['status']])

    if rows is None:
        text = u'Press "Check" to look through the model. Checking changes nothing.'
    else:
        text = core.summary(rows) + u'\n' + u'  '.join(notes[:3])
    info = add(f, WF.Label(), 16, 540, 968, 34, text, 'summary', anchor=bottom_left | WF.AnchorStyles.Right)

    buttons = {}
    x = 12
    for key, text in ACTIONS:
        width = 142 if key == 'remove' else 118
        b = add(f, WF.Button(), x, 580, width, 30, text, key, anchor=bottom_left)
        b.FlatStyle = WF.FlatStyle.Flat
        b.FlatAppearance.BorderColor = rgb((190, 196, 204))
        if key == 'check':
            b.BackColor = rgb(ACCENT)
            b.ForeColor = Color.White
            b.FlatAppearance.BorderSize = 0
        b.Enabled = key == 'check' or bool(shown)
        buttons[key] = b
        x += width + 4

        def pressed(sender, args):
            state['action'] = sender.Name
            f.DialogResult = WF.DialogResult.OK
        b.Click += pressed
    close = add(f, WF.Button(), 906, 580, 82, 30, 'Close', 'close',
                anchor=WF.AnchorStyles.Bottom | WF.AnchorStyles.Right)
    close.DialogResult = WF.DialogResult.Cancel
    f.CancelButton = close

    wanted = set(selected_keys)

    def reselect(sender=None, args=None):
        grid.ClearSelection()
        for i, row in enumerate(shown):
            if core.key_of(row) in wanted:
                grid.Rows[i].Selected = True
    f.Shown += reselect

    def read():
        chosen = dict((k, c.Checked) for k, c in checks.items())
        chosen.update(dict((k, int(n.Value)) for k, n in numbers.items()))
        keys = [core.key_of(shown[r.Index]) for r in grid.SelectedRows]
        return state['action'], chosen, keys

    return f, read


def show(options, rows, notes, selected_keys=()):
    f, read = build(options, rows, notes, selected_keys)
    try:
        if f.ShowDialog() != WF.DialogResult.OK:
            return None, options, []
        return read()
    finally:
        f.Dispose()
