# -*- coding: utf-8 -*-
"""Revit Version Converter - the window: tasks on the left, the chosen task with only its own options on the right.
No Revit calls. ask() returns what was chosen; it changes nothing."""
import clr
clr.AddReference('System.Windows.Forms')
clr.AddReference('System.Drawing')
import System.Windows.Forms as WF
from System.Drawing import Color, ContentAlignment, Font, FontStyle, Point, Size, SizeF

import rvc_cad as cad
import rvc_core as core

HEADER = (38, 52, 69)
ACCENT = (0, 103, 192)
SIDE = (244, 246, 248)
MUTED = (96, 105, 115)

# (section, [(key, text on the left)])
MENU = [
    ('REVIT  -  HIGHER VERSION', [('up', 'Upgrade files')]),
    ('REVIT  -  LOWER VERSION (IFC)', [('ifc_export', 'Step 1:  Export IFC'),
                                       ('ifc_open', 'Step 2:  Open IFC')]),
    ('REVIT  -  LOWER (LEVELS, GRIDS, WALLS)', [('export', 'Step 1:  Export this project'),
                                                ('down_export', 'Step 1:  Export many projects'),
                                                ('import', 'Step 2:  Import into this project'),
                                                ('down_import', 'Step 2:  Make new projects')]),
    ('AUTOCAD', [('cad', 'Convert DWG / DXF')]),
]

# key: (title, run it in, what it does, good to know, options)
TASKS = {
    'up': ('Upgrade Revit files', 'Run in the HIGHER Revit (now {running})',
           'Opens older projects and families (.rvt, .rfa) and saves upgraded Revit {running} copies in a folder you '
           'choose.',
           'Central and local (workshared) files, backups and open files are skipped and listed in the report.', ()),
    'ifc_export': ('Export IFC', 'Run in the HIGHER Revit',
                   'Writes one IFC 2x3 file for each project you select. Then open those files in the lower Revit '
                   '(step 2).',
                   'IFC carries most of the 3D model. Views, sheets, dimensions and tags do not come across.', ()),
    'ifc_open': ('Open IFC as new projects', 'Run in the LOWER Revit',
                 'Opens each IFC file and saves it as a new Revit {running} project.',
                 'Some elements become fixed shapes that cannot be edited like the original. Check the result.', ()),
    'export': ('Export this project', 'Run in the HIGHER Revit',
               'Writes a transfer file with the levels, straight grids and straight basic walls of the open project.',
               'Doors, windows, floors, families, views and sheets are not recreated.', ('version',)),
    'down_export': ('Export many projects', 'Run in the HIGHER Revit',
                    'Writes one transfer file (levels, straight grids, straight basic walls) for each project you '
                    'select.',
                    'Doors, windows, floors, families, views and sheets are not recreated.', ('version',)),
    'import': ('Import into this project', 'Run in the LOWER Revit',
               'Creates the items from one transfer file in the open project. Use a new project made from your '
               'template.',
               'Walls need the same wall type names. One Undo reverses the import.', ('content',)),
    'down_import': ('Make new projects', 'Run in the LOWER Revit',
                    'Makes one new project from your template for each transfer file you select.',
                    'Walls need the same wall type names in the template.', ('content',)),
    'cad': ('Convert CAD drawings', 'Needs full AutoCAD on this PC (not LT)',
            'Saves DWG and DXF files in the AutoCAD file version you choose, higher or lower.',
            'Xrefs and images are converted only if you select them too.', ('cad',)),
}

CONTENT = [('levels', 'Create missing levels', True), ('grids', 'Create missing straight grids', True),
           ('walls', 'Create straight basic walls', False)]


def rgb(values):
    return Color.FromArgb(*values)


def build(running):
    """-> (form, read) ; read() gives the chosen dict"""
    versions = core.targets(running)
    f = WF.Form()
    f.SuspendLayout()
    f.AutoScaleDimensions = SizeF(96.0, 96.0)
    f.AutoScaleMode = WF.AutoScaleMode.Dpi
    f.Text = 'I&I BIM Tools - Version Converter'
    f.Font = Font('Segoe UI', 9.0)
    f.ClientSize = Size(780, 520)
    f.StartPosition = WF.FormStartPosition.CenterScreen
    f.FormBorderStyle = WF.FormBorderStyle.FixedDialog
    f.MaximizeBox = False
    f.MinimizeBox = False
    f.ShowIcon = False
    f.BackColor = Color.White

    def add(parent, control, x, y, w, h, text=None, name=None):
        control.Location = Point(x, y)
        control.Size = Size(w, h)
        if text is not None:
            control.Text = text
        if name:
            control.Name = name
        parent.Controls.Add(control)
        return control

    def label(parent, x, y, w, h, text=u'', size=9.0, style=FontStyle.Regular, color=None, name=None):
        c = add(parent, WF.Label(), x, y, w, h, text, name)
        c.Font = Font('Segoe UI', size, style)
        c.UseMnemonic = False
        if color:
            c.ForeColor = rgb(color)
        return c

    head = add(f, WF.Panel(), 0, 0, 780, 64)
    head.BackColor = rgb(HEADER)
    label(head, 18, 8, 500, 28, 'Version Converter', 15.0, FontStyle.Bold).ForeColor = Color.White
    label(head, 20, 38, 500, 20, 'I&I BIM Tools   |   Revit and AutoCAD files').ForeColor = rgb((190, 202, 214))
    now = label(head, 560, 22, 200, 22, 'Running: Revit %s' % running, 9.5, FontStyle.Bold)
    now.ForeColor = Color.White
    now.TextAlign = ContentAlignment.MiddleRight

    side = add(f, WF.Panel(), 0, 64, 272, 396)
    side.BackColor = rgb(SIDE)
    buttons, y = {}, 10
    for section, items in MENU:
        label(side, 14, y, 254, 18, section, 7.5, FontStyle.Bold, MUTED)
        y += 20
        for key, text in items:
            b = add(side, WF.RadioButton(), 10, y, 252, 28, text, key)
            b.Appearance = WF.Appearance.Button
            b.FlatStyle = WF.FlatStyle.Flat
            b.FlatAppearance.BorderSize = 0
            b.FlatAppearance.CheckedBackColor = rgb(ACCENT)
            b.FlatAppearance.MouseOverBackColor = rgb((222, 232, 242))
            b.TextAlign = ContentAlignment.MiddleLeft
            buttons[key] = b
            y += 29
        y += 8

    body = add(f, WF.Panel(), 272, 64, 508, 396)
    title = label(body, 24, 16, 460, 30, size=14.0, style=FontStyle.Bold, name='title')
    where = label(body, 26, 50, 460, 20, size=9.0, style=FontStyle.Bold, color=ACCENT, name='where')
    does = label(body, 26, 82, 456, 52, name='does')
    label(body, 26, 142, 456, 18, 'GOOD TO KNOW', 7.5, FontStyle.Bold, MUTED)
    note = label(body, 26, 162, 456, 40, color=MUTED, name='note')
    rule = add(body, WF.Label(), 26, 214, 456, 2)
    rule.BorderStyle = WF.BorderStyle.Fixed3D

    groups = {}
    version_group = add(body, WF.Panel(), 26, 228, 456, 40)
    label(version_group, 0, 6, 170, 22, 'Older Revit it is meant for')
    version = add(version_group, WF.ComboBox(), 180, 3, 110, 24, name='version')
    version.DropDownStyle = WF.ComboBoxStyle.DropDownList
    for v in versions:
        version.Items.Add(v)
    version.SelectedIndex = versions.index(core.default_target(versions))
    groups['version'] = version_group

    content_group = add(body, WF.Panel(), 26, 228, 456, 100)
    label(content_group, 0, 4, 170, 22, 'What to create')
    boxes = []
    for i, (key, text, on) in enumerate(CONTENT):
        c = add(content_group, WF.CheckBox(), 180, 1 + i * 28, 270, 24, text, key)
        c.Checked = on
        boxes.append((key, c))
    groups['content'] = content_group

    cad_group = add(body, WF.Panel(), 26, 228, 456, 40)
    label(cad_group, 0, 6, 170, 22, 'Save as')
    cad_box = add(cad_group, WF.ComboBox(), 180, 3, 260, 24, name='cadformat')
    cad_box.DropDownStyle = WF.ComboBoxStyle.DropDownList
    for choice in cad.CHOICES:
        cad_box.Items.Add(cad.label(*choice))
    cad_box.SelectedIndex = cad.CHOICES.index(cad.DEFAULT)
    groups['cad'] = cad_group

    foot = add(f, WF.Panel(), 0, 460, 780, 60)
    line = add(foot, WF.Label(), 0, 0, 780, 2)
    line.BorderStyle = WF.BorderStyle.Fixed3D
    label(foot, 18, 21, 480, 20, 'Nothing is written or changed until you confirm.', color=MUTED)
    ok = add(foot, WF.Button(), 552, 15, 108, 32, 'Next', 'next')
    ok.DialogResult = WF.DialogResult.OK
    ok.FlatStyle = WF.FlatStyle.Flat
    ok.FlatAppearance.BorderSize = 0
    ok.BackColor = rgb(ACCENT)
    ok.ForeColor = Color.White
    cancel = add(foot, WF.Button(), 668, 15, 94, 32, 'Cancel', 'cancel')
    cancel.DialogResult = WF.DialogResult.Cancel
    f.AcceptButton = ok
    f.CancelButton = cancel

    def current():
        return [k for k, b in buttons.items() if b.Checked][0]

    def show(sender, args):
        if sender is not None and not sender.Checked:
            return
        key = current()
        head_text, run_in, what, know, options = TASKS[key]
        title.Text = head_text
        where.Text = run_in.format(running=running)
        does.Text = what.format(running=running)
        note.Text = know
        for name, group in groups.items():
            group.Visible = name in options
        for name, b in buttons.items():
            b.ForeColor = Color.White if name == key else Color.Black

    for b in buttons.values():
        b.CheckedChanged += show
    buttons['export'].Checked = True
    show(None, None)
    f.ResumeLayout(False)

    def read():
        key = current()
        single = key in ('export', 'import')
        result = {'mode': key if single else 'batch', 'batch': None if single else key,
                  'target': versions[version.SelectedIndex], 'cad': cad.CHOICES[cad_box.SelectedIndex]}
        for name, box in boxes:
            result[name] = box.Checked
        return result

    return f, read


def ask(running):
    """-> dict(mode, batch, target, cad, levels, grids, walls) or None"""
    f, read = build(running)
    try:
        if f.ShowDialog() != WF.DialogResult.OK:
            return None
        return read()
    finally:
        f.Dispose()
