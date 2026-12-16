# -*- coding: utf-8 -*-
"""I&I BIM Tools toolkit - one simple window style for all toolkit buttons (Windows Forms)."""
import clr
clr.AddReference('System')
clr.AddReference('System.Windows.Forms')
clr.AddReference('System.Drawing')
import System
import System.Windows.Forms as WF
from System.Drawing import Color, Font, FontStyle, Point, Size

import iitk_core as core
import iitk_rv as rv

BRAND = 'I&I BIM Tools'
WIDTH = 820
LABEL_W = 160


def info(text, title=''):
    WF.MessageBox.Show(text, '%s - %s' % (BRAND, title) if title else BRAND,
                       WF.MessageBoxButtons.OK, WF.MessageBoxIcon.Information)


def warn(text, title=''):
    WF.MessageBox.Show(text, '%s - %s' % (BRAND, title) if title else BRAND,
                       WF.MessageBoxButtons.OK, WF.MessageBoxIcon.Warning)


def confirm(question, details=''):
    """shown before every change to the model; the safe answer (No) is the default"""
    text = question + ('\n\n' + details if details else '') + '\n\nOne Undo (Ctrl+Z) reverses it.'
    return WF.MessageBox.Show(text, '%s - please confirm' % BRAND, WF.MessageBoxButtons.YesNo,
                              WF.MessageBoxIcon.Question, WF.MessageBoxDefaultButton.Button2) == WF.DialogResult.Yes


def save_path(default_name, folder=None):
    d = WF.SaveFileDialog()
    d.Title = '%s - save the Excel file' % BRAND
    d.Filter = 'Excel workbook (*.xlsx)|*.xlsx'
    d.FileName = default_name
    if folder:
        d.InitialDirectory = folder
    if d.ShowDialog() == WF.DialogResult.OK:
        return d.FileName
    return None


def save_excel(default_name, tables):
    """ask where, write, tell -> path or None"""
    import iitk_xlsx
    path = save_path(default_name)
    if not path:
        return None
    try:
        iitk_xlsx.write_tables(path, tables)
    except (IOError, OSError, System.IO.IOException):
        raise core.UserError('The file could not be written. If it is open in Excel, close it and try again.\n' + path)
    info('Excel file saved:\n' + path)
    return path


_FONT = Font('Segoe UI', 9.0)


def _text_width(text):
    return WF.TextRenderer.MeasureText(text, _FONT).Width


class Widget(object):
    def __init__(self, control, key=None, kind=None, width=None, height=None):
        self.control, self.key, self.kind = control, key, kind
        if width:
            control.Width = width
        if height:
            control.Height = height


class Section(object):
    def __init__(self, window, title):
        self.window = window
        self.box = WF.GroupBox()
        self.box.Text = title
        self.box.Font = Font(window.font, FontStyle.Bold)
        self.body = WF.Panel()
        self.body.Font = window.font
        self.body.Location = Point(8, 20)
        self.body.Width = WIDTH - 40
        self.box.Controls.Add(self.body)
        self.y = 0

    def row(self, label, *widgets):
        left = 4
        if label:
            lab = WF.Label()
            lab.Text = label
            lab.AutoSize = False
            lab.Size = Size(LABEL_W - 6, 22)
            lab.TextAlign = System.Drawing.ContentAlignment.MiddleLeft
            lab.Location = Point(left, self.y)
            self.body.Controls.Add(lab)
            left = LABEL_W
        x, line_h = left, 24
        for w in widgets:
            c = w.control
            if x > left and x + c.Width > self.body.Width - 4:
                self.y += line_h + 2
                x, line_h = left, 24
            c.Location = Point(x, self.y + (3 if isinstance(c, WF.Label) else 0))
            self.body.Controls.Add(c)
            line_h = max(line_h, c.Height)
            x += c.Width + 10
        self.y += line_h + 4

    def grid(self, columns, checkable=True, height=170, key='grid'):
        g = Grid(columns, checkable, height, self.body.Width - 8)
        g.view.Location = Point(4, self.y)
        self.body.Controls.Add(g.view)
        self.y += height + 6
        self.window.grids[key] = g
        return g

    def finish(self):
        self.body.Height = self.y
        self.box.Size = Size(WIDTH - 24, self.y + 28)


class Grid(object):
    def __init__(self, columns, checkable, height, width):
        v = WF.DataGridView()
        v.Size = Size(width, height)
        v.AllowUserToAddRows = False
        v.AllowUserToDeleteRows = False
        v.AllowUserToResizeRows = False
        v.RowHeadersVisible = False
        v.BackgroundColor = Color.White
        v.SelectionMode = WF.DataGridViewSelectionMode.FullRowSelect
        v.AutoSizeColumnsMode = WF.DataGridViewAutoSizeColumnsMode.Fill
        v.EditMode = WF.DataGridViewEditMode.EditOnEnter
        self.view, self.checkable = v, checkable
        self.tags = []
        self.set_columns(columns)

    def set_columns(self, columns):
        v = self.view
        v.Rows.Clear()
        v.Columns.Clear()
        self.columns = list(columns)
        if self.checkable:
            c = WF.DataGridViewCheckBoxColumn()
            c.HeaderText = ''
            c.FillWeight = 25
            v.Columns.Add(c)
        for name in self.columns:
            c = WF.DataGridViewTextBoxColumn()
            c.HeaderText = name
            c.ReadOnly = True
            c.SortMode = WF.DataGridViewColumnSortMode.NotSortable
            v.Columns.Add(c)

    def set_rows(self, rows):
        """rows: dicts {cells, tag, status ('bad' / 'warn' / ''), checked}"""
        v = self.view
        v.Rows.Clear()
        self.tags = []
        for r in rows:
            cells = [u'%s' % c for c in r['cells']]
            if self.checkable:
                cells = [bool(r.get('checked'))] + cells
            i = v.Rows.Add(System.Array[System.Object](cells))
            st = r.get('status')
            if st:
                v.Rows[i].DefaultCellStyle.BackColor = (Color.FromArgb(253, 226, 226) if st == 'bad'
                                                        else Color.FromArgb(255, 240, 204))
            self.tags.append(r.get('tag'))
        v.ClearSelection()

    def ticked(self):
        if not self.checkable:
            return []
        self.view.EndEdit()
        return [self.tags[i] for i in range(len(self.tags)) if self.view.Rows[i].Cells[0].Value]


class Window(object):
    def __init__(self, title, session=None):
        self.title = title
        self.session = session
        self.font = _FONT
        self.values = {}
        self.grids = {}
        self.sections = []
        self.footer = []
        self._pending = None
        self._signature = None
        self.form = None
        self.selected_label = None

    # ------------------------------------------------------------ controls
    def section(self, title):
        s = Section(self, title)
        self.sections.append(s)
        return s

    def label(self, text, grey=False):
        c = WF.Label()
        c.Text = text
        c.AutoSize = False
        c.Size = Size(WIDTH - 60 if not text.strip() else min(_text_width(text) + 30, WIDTH - 60), 20)
        if grey:
            c.ForeColor = Color.DimGray
        return Widget(c)

    def check(self, key, text, on=False, enabled=True):
        c = WF.CheckBox()
        c.Text = text
        c.Checked = on
        c.Enabled = enabled
        c.Size = Size(_text_width(text) + 30, 22)
        self.values[key] = lambda: c.Checked
        return Widget(c)

    def radios(self, key, options, default):
        p = WF.Panel()
        x = 0
        buttons = []
        for value, text in options:
            r = WF.RadioButton()
            r.Text = text
            r.Checked = value == default
            r.Size = Size(_text_width(text) + 30, 22)
            r.Location = Point(x, 0)
            x += r.Width + 8
            p.Controls.Add(r)
            buttons.append((value, r))
        p.Size = Size(x, 23)

        def get():
            for value, r in buttons:
                if r.Checked:
                    return value
            return default
        self.values[key] = get
        return Widget(p)

    def text(self, key, value='', width=110):
        c = WF.TextBox()
        c.Text = value
        c.Width = width
        self.values[key] = lambda: c.Text.strip()
        return Widget(c)

    def combo(self, key, options, default=None, width=200):
        """options: [(value, text)]"""
        c = WF.ComboBox()
        c.DropDownStyle = WF.ComboBoxStyle.DropDownList
        c.Width = width
        for _value, text in options:
            c.Items.Add(text)
        index = 0
        for i, (value, _text) in enumerate(options):
            if value == default:
                index = i
        c.SelectedIndex = index
        self.values[key] = lambda: options[c.SelectedIndex][0]
        return Widget(c)

    def button(self, text, handler, width=None):
        c = WF.Button()
        c.Text = text
        c.Size = Size(width or _text_width(text) + 30, 26)
        c.Click += self._safe(handler)
        return Widget(c)

    # ------------------------------------------------------------ the "Which ...?" box
    def scope(self, noun, categories, levels=True, on_pick=None):
        """categories: [(key, on)]  - a single category is shown ticked and locked"""
        s = self.section('1. Which %s?' % noun)
        count = len(self.session.selected) if self.session else 0
        sel = WF.RadioButton()
        panel = WF.Panel()
        every = WF.RadioButton()
        every.Text = 'All in project'
        every.Size = Size(_text_width(every.Text) + 30, 22)
        every.Checked = count == 0
        sel.Text = 'Selected before running (%d)' % count
        sel.Size = Size(_text_width(sel.Text) + 60, 22)
        sel.Location = Point(every.Width + 8, 0)
        sel.Checked = count > 0
        panel.Controls.Add(every)
        panel.Controls.Add(sel)
        panel.Size = Size(every.Width + sel.Width + 10, 23)
        self.selected_label = sel
        s.row('Scope', Widget(panel), self.button('Pick in model...', lambda: self._request_pick()))

        locked = len(categories) == 1
        boxes = []
        widgets = []
        for key, on in categories:
            w = self.check('cat_' + key, rv.CATEGORIES[key][0], on or locked, not locked)
            boxes.append((key, w.control))
            widgets.append(w)
        s.row('Categories', *widgets)

        level_boxes = []
        all_box = None
        if levels and self.session is not None:
            all_box = self.check('all_levels', 'All levels', True).control
            widgets = [Widget(all_box)]
            for name in self.session.level_names():
                w = self.check('lv_' + name, name, False, False)
                level_boxes.append((name, w.control))
                widgets.append(w)

            def toggle(sender, args):
                for _n, c in level_boxes:
                    c.Enabled = not all_box.Checked
            all_box.CheckedChanged += toggle
            s.row('Levels', *widgets)
        else:
            s.row('Levels', self.label('not used by this tool', grey=True))

        def get():
            lv = None
            if all_box is not None and not all_box.Checked:
                lv = [n for n, c in level_boxes if c.Checked]
            return {'selected': sel.Checked, 'cats': [k for k, c in boxes if c.Checked], 'levels': lv}
        self.values['scope'] = get
        self.on_pick = on_pick

    def _request_pick(self):
        self._pending = 'pick'
        self.form.Close()

    def _do_pick(self):
        from Autodesk.Revit.UI.Selection import ObjectType
        uidoc = self.session.uidoc
        try:
            refs = uidoc.Selection.PickObjects(ObjectType.Element,
                                               '%s: pick the elements, then press Finish (top left)' % self.title)
        except Exception as ex:                      # Esc / Cancel
            rv.log('pick cancelled: %s' % ex)
            return
        ids = [self.session.doc.GetElement(r).Id for r in refs]
        self.session.selected = ids
        uidoc.Selection.SetElementIds(rv.id_list(ids))
        self.selected_label.Text = 'Selected before running (%d)' % len(ids)
        self.selected_label.Checked = True
        self._signature = None

    # ------------------------------------------------------------ values and preview state
    def get(self, key):
        return self.values[key]()

    def signature(self):
        sel = tuple(rv.idv(i) for i in self.session.selected) if self.session else ()
        return repr([(k, self.values[k]()) for k in sorted(self.values)]) + repr(sel)

    def previewed(self):
        self._signature = self.signature()

    def preview_is_current(self):
        return self._signature == self.signature()

    # ------------------------------------------------------------ show
    def buttons(self, *buttons):
        """(text, handler) ... ; the last one is the main button"""
        self.footer = list(buttons)

    def _safe(self, handler):
        def run(sender, args):
            try:
                if self.form is not None:
                    self.form.Cursor = WF.Cursors.WaitCursor
                handler()
            except core.UserError as ex:
                warn(u'%s' % ex, self.title)
            except Exception as ex:
                rv.log_error(self.title)
                warn('Something went wrong and nothing more was done:\n\n%s\n\nDetails: %s' % (ex, rv.LOG), self.title)
            finally:
                if self.form is not None:
                    self.form.Cursor = WF.Cursors.Default
        return run

    def close(self):
        self.form.Close()

    def build(self):
        f = WF.Form()
        f.Text = '%s - %s' % (BRAND, self.title)
        f.Font = self.font
        f.StartPosition = WF.FormStartPosition.CenterScreen
        f.FormBorderStyle = WF.FormBorderStyle.Sizable
        f.MinimizeBox = False
        f.ShowIcon = False
        body = WF.Panel()
        body.Dock = WF.DockStyle.Fill
        body.AutoScroll = True
        y = 8
        for s in self.sections:
            s.finish()
            s.box.Location = Point(10, y)
            body.Controls.Add(s.box)
            y += s.box.Height + 8
        foot = WF.FlowLayoutPanel()
        foot.Dock = WF.DockStyle.Bottom
        foot.Height = 44
        foot.FlowDirection = WF.FlowDirection.RightToLeft
        foot.Padding = WF.Padding(8, 6, 8, 6)
        for i, (text, handler) in enumerate(reversed(self.footer)):
            b = self.button(text, handler).control
            if i == 0:
                b.BackColor = Color.FromArgb(0, 95, 184)
                b.ForeColor = Color.White
                b.FlatStyle = WF.FlatStyle.Flat
            foot.Controls.Add(b)
        cancel = WF.Button()
        cancel.Text = 'Close'
        cancel.Size = Size(90, 26)
        cancel.Click += lambda s, a: f.Close()
        foot.Controls.Add(cancel)
        f.CancelButton = cancel
        f.Controls.Add(body)
        f.Controls.Add(foot)
        screen = WF.Screen.PrimaryScreen.WorkingArea
        f.ClientSize = Size(WIDTH + 14, min(y + 52, screen.Height - 70))
        self.form = f
        return f

    def show(self, on_open=None):
        f = self.build()
        if on_open is not None:
            run = self._safe(on_open)
            f.Shown += run
        while True:
            self._pending = None
            f.ShowDialog()
            if self._pending == 'pick':
                self._do_pick()
                continue
            break
        f.Dispose()


def run_tool(title, uiapp, build):
    """standard start of every toolkit button: build(session) makes and shows the window"""
    try:
        session = rv.Session(uiapp)
        rv.log('--- %s started (%s)' % (title, session.doc.Title))
        build(session)
    except core.UserError as ex:
        warn(u'%s' % ex, title)
    except Exception as ex:
        rv.log_error(title)
        warn('The tool could not start:\n\n%s\n\nDetails: %s' % (ex, rv.LOG), title)
