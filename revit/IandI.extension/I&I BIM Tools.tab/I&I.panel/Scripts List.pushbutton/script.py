# -*- coding: utf-8 -*-
# I&I BIM Tools licence check (added by the I&I build - do not remove)
from iilic_core import require as _iandi_require
_iandi_require('Scripts List', 'F', 'Scripts List')
"""Scripts List - every button of this tab (and the Dynamo library) in one searchable list. Run any of them from here.

The list is read from the button folders each time you click, so new scripts / buttons appear by themselves.
Reads files only; Run starts the chosen button exactly as its ribbon button does.
"""
import os
import sys
import time

HERE = os.path.dirname(__file__)
sys.path.insert(0, HERE)

import clr
clr.AddReference('System')
clr.AddReference('AdWindows')
from System.Diagnostics import Process, ProcessStartInfo
from System.Windows import Visibility
from System.Windows.Input import Key
from Autodesk.Windows import ComponentManager
from Autodesk.Revit import UI
from pyrevit import forms

import scripts_list_core as core

SELF_NAME = os.path.basename(HERE)[:-len('.pushbutton')]
LIB_DIR = os.path.join(os.environ.get('USERPROFILE', ''), 'Desktop', 'wilson', '03_DYNAMO_SCRIPTS')


def tab_folder(path):
    while path and not path.lower().endswith('.tab'):
        parent = os.path.dirname(path)
        if parent == path:
            return None
        path = parent
    return path


TAB_DIR = tab_folder(HERE)
TAB_NAME = os.path.basename(TAB_DIR)[:-len('.tab')] if TAB_DIR else u'?'
uiapp = __revit__          # noqa: F821  (pyRevit gives the UIApplication)


def ribbon_ids():
    """{button folder name / shown text: ribbon command id} of this tab as Revit has it loaded now"""
    out = {}

    def walk(item):
        children = getattr(item, 'Items', None)
        if children is None:
            source = getattr(item, 'Source', None)
            children = getattr(source, 'Items', None) if source is not None else None
        if children is not None and len(list(children)):
            for child in children:
                walk(child)
            return
        ident = getattr(item, 'Id', None)
        if ident:
            out[ident.split('%')[-1]] = ident
            shown = u' '.join((getattr(item, 'Text', None) or u'').split())
            if shown:
                out.setdefault(shown, ident)

    for tab in ComponentManager.Ribbon.Tabs:
        if (tab.Title or u'').replace('&&', '&') == TAB_NAME:
            for panel in tab.Panels:
                for item in panel.Source.Items:
                    walk(item)
    return out


def open_path(path, select=False):
    try:
        if select:
            Process.Start(ProcessStartInfo('explorer.exe', u'/select,"%s"' % path))
        else:
            info = ProcessStartInfo(path)
            info.UseShellExecute = True             # needed in Revit 2025+ (.NET 8)
            Process.Start(info)
    except Exception as ex:
        forms.alert(u'Could not open:\n%s\n\n%s' % (path, ex), title='Scripts List')


class Row(object):
    """one line of a list (properties so WPF can bind to them)"""
    def __init__(self, data, code, name, panel, kind, tip):
        self.data = data
        self._v = (code, name, panel, kind, tip)

    @property
    def Code(self):
        return self._v[0]

    @property
    def Name(self):
        return self._v[1]

    @property
    def Panel(self):
        return self._v[2]

    @property
    def Kind(self):
        return self._v[3]

    @property
    def Tip(self):
        return self._v[4]

    @property
    def NewVisible(self):
        return 'Visible' if self.data.get('new') else 'Collapsed'


class ListWindow(forms.WPFWindow):
    def __init__(self):
        forms.WPFWindow.__init__(self, os.path.join(HERE, 'ScriptsList.xaml'))
        self.Title = u'%s - Scripts List' % TAB_NAME
        self.to_run = None
        self.buttons = core.scan_tab(TAB_DIR, SELF_NAME)
        self.library = core.scan_library(LIB_DIR, self.buttons)
        self.button_rows = [Row(r, r['code'], r['plain'], r['panel'] + (u' > ' + r['group'] if r['group'] else u''),
                                r['kind'], r['tip']) for r in self.buttons]
        self.library_rows = [Row(r, r['code'], r['name'], r['stage'], r['button'] or u'- no button -',
                                 r['sub'] or u'03_DYNAMO_SCRIPTS') for r in self.library]
        self.buttons_tab.Header = u'Ribbon buttons (%d)' % len(self.buttons)
        if self.library:
            self.library_tab.Header = u'Library scripts .dyn (%d)' % len(self.library)
        else:
            self.library_tab.Visibility = Visibility.Collapsed
        self.panel_cb.ItemsSource = [u'All panels'] + sorted(set(r['panel'] for r in self.buttons))
        self.panel_cb.SelectedIndex = 0
        self.kind_cb.ItemsSource = [u'All', u'Python', u'Dynamo', u'NEW only']
        self.kind_cb.SelectedIndex = 0
        self.search_tb.TextChanged += self.refresh
        self.panel_cb.SelectionChanged += self.refresh
        self.kind_cb.SelectionChanged += self.refresh
        self.tabs.SelectionChanged += self.tab_changed
        self.buttons_lv.MouseDoubleClick += self.run
        self.library_lv.MouseDoubleClick += self.run
        self.run_b.Click += self.run
        self.folder_b.Click += self.open_folder
        self.excel_b.Click += self.save_excel
        self.close_b.Click += lambda s, e: self.Close()
        self.PreviewKeyDown += self.key
        self.refresh()
        self.search_tb.Focus()

    # ---- list ----
    def on_library(self):
        return self.tabs.SelectedIndex == 1

    def tab_changed(self, sender, args):
        if args.OriginalSource == self.tabs:
            self.run_b.IsEnabled = not self.on_library()
            self.panel_cb.IsEnabled = not self.on_library()
            self.refresh()

    def refresh(self, *args):
        text = self.search_tb.Text or u''
        self.search_hint.Visibility = Visibility.Collapsed if text else Visibility.Visible
        words = text.lower().split()
        panel = self.panel_cb.SelectedItem or u'All panels'
        kind = self.kind_cb.SelectedItem or u'All'
        def keep(row, is_button):
            d = row.data
            if is_button and panel != u'All panels' and d['panel'] != panel:
                return False
            if kind == u'NEW only' and not d.get('new'):
                return False
            if kind in (u'Python', u'Dynamo') and is_button and kind not in d['kind']:
                return False
            if kind == u'Python' and not is_button:
                return False
            fields = ('name', 'code', 'title', 'plain', 'panel', 'group', 'kind', 'tip', 'stage', 'button', 'sub')
            return core.matches(d, words, fields)
        shown_b = [r for r in self.button_rows if keep(r, True)]
        shown_l = [r for r in self.library_rows if keep(r, False)]
        self.buttons_lv.ItemsSource = shown_b
        self.library_lv.ItemsSource = shown_l
        if self.on_library():
            self.count_tb.Text = u'showing %d of %d' % (len(shown_l), len(self.library_rows))
        else:
            self.count_tb.Text = u'showing %d of %d' % (len(shown_b), len(self.button_rows))

    def chosen(self):
        lv = self.library_lv if self.on_library() else self.buttons_lv
        row = lv.SelectedItem
        if row is None and lv.Items.Count == 1:
            row = lv.Items[0]
        return row

    # ---- actions ----
    def run(self, sender, args):
        if self.on_library():
            row = self.chosen()
            if row is not None:
                self.status_tb.Text = u'Library graphs have no Run here. Use its button, or Open folder.'
            return
        row = self.chosen()
        if row is None:
            self.status_tb.Text = u'Click a row first.'
            return
        self.to_run = row.data
        self.Close()

    def open_folder(self, sender, args):
        row = self.chosen()
        if row is None:
            self.status_tb.Text = u'Click a row first.'
            return
        path = row.data.get('path') or row.data.get('folder')
        open_path(path, select=True)

    def save_excel(self, sender, args):
        lib = self.on_library()
        rows = [r.data for r in (self.library_lv if lib else self.buttons_lv).ItemsSource]
        name = u'%s_%s_%s.csv' % (TAB_NAME.replace(u'&', u'and').replace(u' ', u'_'),
                                  u'Library_scripts' if lib else u'Buttons', time.strftime('%Y-%m-%d'))
        path = forms.save_file(file_ext='csv', default_name=name, title='Save list to Excel')
        if not path:
            return
        if lib:
            cols = [(u'Code', 'code'), (u'Graph', 'name'), (u'Stage', 'stage'), (u'Button on this tab', 'button'),
                    (u'Folder', 'sub'), (u'Path', 'path')]
        else:
            cols = [(u'Code', 'code'), (u'Button', 'plain'), (u'Panel', 'panel'), (u'Group', 'group'),
                    (u'Kind', 'kind'), (u'What it does', 'tip'), (u'Folder', 'folder')]
        core.save_csv(path, rows, cols)
        self.status_tb.Text = u'Saved %d rows: %s' % (len(rows), path)
        open_path(path)

    def key(self, sender, args):
        if args.Key == Key.Escape:
            self.Close()
        elif args.Key == Key.Enter and not self.on_library():
            self.run(sender, args)
            args.Handled = True


def start(data):
    ids = ribbon_ids()
    ident = ids.get(data['name']) or ids.get(data['title'])
    command = UI.RevitCommandId.LookupCommandId(ident) if ident else None
    if command is None:
        forms.alert(u'"%s" is not on the ribbon yet.\nA new button shows after Revit is closed and opened again.'
                    % data['name'], title='Scripts List')
    elif not uiapp.CanPostCommand(command):
        forms.alert(u'Revit cannot start "%s" now.\nFinish the current command (Esc) and try again.' % data['name'],
                    title='Scripts List')
    else:
        uiapp.PostCommand(command)       # starts right after this window's command ends


if TAB_DIR is None:
    forms.alert(u'Scripts List must sit inside a .tab folder.', title='Scripts List')
else:
    window = ListWindow()
    window.ShowDialog()
    if window.to_run:
        start(window.to_run)
