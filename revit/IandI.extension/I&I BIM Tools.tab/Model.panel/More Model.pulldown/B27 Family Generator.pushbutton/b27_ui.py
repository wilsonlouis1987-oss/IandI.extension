# -*- coding: utf-8 -*-
# B27 FAMILY GENERATOR - the window (WPF). No Revit calls here: Generate / Pick CAD hand back to script.py through
# self.action, so the window can also be opened and tested outside Revit. IronPython 2.7.
from __future__ import division
import os
import clr

clr.AddReference('PresentationFramework')
clr.AddReference('PresentationCore')
clr.AddReference('WindowsBase')
from System.Windows import Point, Thickness                                       # noqa
from System.Windows.Markup import XamlReader                                      # noqa
from System.Windows.Media import Color, PointCollection, SolidColorBrush          # noqa
from System.Windows.Shapes import Polygon                                         # noqa
from System.Windows.Controls import Canvas                                        # noqa
from Microsoft.Win32 import OpenFileDialog                                        # noqa

TITLE = 'B27 Family Generator'
UNITS = [('Auto (from the file)', None), ('Millimetres', 1.0), ('Centimetres', 10.0), ('Metres', 1000.0),
         ('Inches', 25.4), ('Feet', 304.8)]
LABELS = {  # key: (window / panel text, ceiling text)
    'width': ('Width', 'Width'), 'height': ('Height', 'Length'), 'frame_w': ('Frame width', 'Border width'),
    'frame_d': ('Frame depth', 'Tray drop'), 'mullion_w': ('Member width', 'Beam width'),
    'mullion_d': ('Member depth', 'Beam depth'), 'bays_x': ('Bays across', 'Beam spacing'),
    'bays_y': ('Rows up', '(not used)'), 'infill_t': ('Glass / infill thick.', 'Panel thickness'),
    'setback': ('Setback (window)', 'Light ledge (0 = none)'), 'sill': ('Sill height (window)', 'Beam angle (deg)'),
    'mat_frame': ('Frame material', 'Border material'), 'mat_mullion': ('Member material', 'Beam material'),
    'mat_infill': ('Infill material', 'Panel material')}
HINT = 'Bays / rows: a number (3 = three equal) or the clear sizes left to right / bottom to top (600, 900, 600).'
HINT_CEILING = ('ASSUMED sizes - type your room sizes. Spacing = between beam centre lines. In the finished family only '
                'the depths and materials are parameters: for a new width, length or spacing, generate again.')
NUMBERS = ['width', 'height', 'frame_w', 'frame_d', 'mullion_w', 'mullion_d', 'infill_t', 'setback', 'sill']


def _box(key, label, row, col):
    return (u'<TextBlock x:Name="lb_%s" Grid.Row="%d" Grid.Column="%d" Text="%s" VerticalAlignment="Center"/>'
            u'<TextBox x:Name="tb_%s" Grid.Row="%d" Grid.Column="%d" Margin="0,2,10,2"/>'
            % (key, row, col, label, key, row, col + 1))


_GRID = (u'<Grid.ColumnDefinitions><ColumnDefinition Width="135"/><ColumnDefinition Width="*"/>'
         u'<ColumnDefinition Width="135"/><ColumnDefinition Width="*"/></Grid.ColumnDefinitions>')


def _rows(n):
    return u'<Grid.RowDefinitions>' + u'<RowDefinition Height="Auto"/>' * n + u'</Grid.RowDefinitions>'


XAML = u"""
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="B27 Family Generator" Width="1080" Height="760" MinWidth="900" MinHeight="560"
        WindowStartupLocation="CenterScreen" FontFamily="Segoe UI" FontSize="12">
  <Grid Margin="10">
    <Grid.ColumnDefinitions><ColumnDefinition Width="560"/><ColumnDefinition Width="*"/></Grid.ColumnDefinitions>
    <Grid.RowDefinitions><RowDefinition Height="*"/><RowDefinition Height="Auto"/></Grid.RowDefinitions>
    <ScrollViewer VerticalScrollBarVisibility="Auto" Margin="0,0,10,0">
      <StackPanel Margin="0,0,6,0">
        <GroupBox Header="1  Family category" Padding="6" Margin="0,0,0,6">
          <StackPanel>
            <ComboBox x:Name="cb_category"/>
            <DockPanel Margin="0,4,0,0">
              <TextBlock Text="Family name (empty = automatic)" Width="200" VerticalAlignment="Center"/>
              <TextBox x:Name="tb_name"/>
            </DockPanel>
          </StackPanel>
        </GroupBox>
        <GroupBox x:Name="grp_cad" Header="2  Read a CAD elevation (optional)" Padding="6" Margin="0,0,0,6">
          <StackPanel>
            <WrapPanel>
              <Button x:Name="btn_file" Content="Open DWG / DXF elevation..." Padding="8,3" Margin="0,0,6,4"/>
              <Button x:Name="btn_view" Content="Use CAD in this Revit view" Padding="8,3" Margin="0,0,6,4"/>
              <Button x:Name="btn_reread" Content="Read again" Padding="8,3" Margin="0,0,6,4"/>
            </WrapPanel>
            <TextBlock x:Name="tb_file" Text="No CAD file: type the sizes below." TextWrapping="Wrap" Foreground="#FF1F4E79"/>
            <DockPanel Margin="0,4,0,0">
              <TextBlock Text="Layer name contains" Width="130" VerticalAlignment="Center"/>
              <TextBox x:Name="tb_layer" Width="140"/>
              <TextBlock Text="  Units " VerticalAlignment="Center"/>
              <ComboBox x:Name="cb_units"/>
            </DockPanel>
            <DockPanel Margin="0,4,0,0">
              <TextBlock Text="Object in the file" Width="130" VerticalAlignment="Center"/>
              <ComboBox x:Name="cb_object"/>
            </DockPanel>
          </StackPanel>
        </GroupBox>
        <GroupBox Header="3  Dimensions in mm (check what was read)" Padding="6" Margin="0,0,0,6">
          <Grid>""" + _GRID + _rows(7) + (
    _box('width', 'Width', 0, 0) + _box('height', 'Height', 0, 2) +
    _box('frame_w', 'Frame width', 1, 0) + _box('frame_d', 'Frame depth', 1, 2) +
    _box('mullion_w', 'Member width', 2, 0) + _box('mullion_d', 'Member depth', 2, 2) +
    _box('bays_x', 'Bays across', 3, 0) + _box('bays_y', 'Rows up', 3, 2) +
    _box('infill_t', 'Glass / infill thick.', 4, 0) + _box('setback', 'Setback (window)', 4, 2) +
    _box('sill', 'Sill height (window)', 5, 0)) + u"""
            <TextBlock x:Name="tb_hint" Grid.Row="6" Grid.ColumnSpan="4" TextWrapping="Wrap" Foreground="Gray"
              Text="Bays / rows: a number (3 = three equal) or the clear sizes left to right / bottom to top (600, 900, 600)."/>
          </Grid>
        </GroupBox>
        <GroupBox Header="4  Infill and materials" Padding="6" Margin="0,0,0,6">
          <Grid>""" + _GRID + _rows(2) + u"""
            <TextBlock Text="Infill" VerticalAlignment="Center"/><ComboBox x:Name="cb_infill" Grid.Column="1" Margin="0,2,10,2"/>
            <TextBlock x:Name="lb_mat_frame" Text="Frame material" Grid.Column="2" VerticalAlignment="Center"/><ComboBox x:Name="cb_mat_frame" Grid.Column="3" Margin="0,2"/>
            <TextBlock x:Name="lb_mat_mullion" Text="Member material" Grid.Row="1" VerticalAlignment="Center"/><ComboBox x:Name="cb_mat_mullion" Grid.Row="1" Grid.Column="1" Margin="0,2,10,2"/>
            <TextBlock x:Name="lb_mat_infill" Text="Infill material" Grid.Row="1" Grid.Column="2" VerticalAlignment="Center"/><ComboBox x:Name="cb_mat_infill" Grid.Row="1" Grid.Column="3" Margin="0,2"/>
          </Grid>
        </GroupBox>
        <GroupBox Header="5  Save to" Padding="6">
          <StackPanel>
            <TextBox x:Name="tb_folder"/>
            <CheckBox x:Name="chk_load" Content="Load the family into the open project after it passes the test" Margin="0,4,0,0"/>
          </StackPanel>
        </GroupBox>
      </StackPanel>
    </ScrollViewer>
    <Grid Grid.Column="1">
      <Grid.RowDefinitions><RowDefinition Height="Auto"/><RowDefinition Height="*"/><RowDefinition Height="200"/></Grid.RowDefinitions>
      <StackPanel Orientation="Horizontal">
        <RadioButton x:Name="rb_front" Content="Front elevation" IsChecked="True" Margin="0,0,14,4"/>
        <RadioButton x:Name="rb_3d" Content="3D view"/>
      </StackPanel>
      <Border Grid.Row="1" BorderBrush="#FFBBBBBB" BorderThickness="1" Background="#FFF7F7F5">
        <Canvas x:Name="canvas" ClipToBounds="True"/>
      </Border>
      <TextBox x:Name="tb_report" Grid.Row="2" Margin="0,6,0,0" IsReadOnly="True" TextWrapping="Wrap"
               VerticalScrollBarVisibility="Auto" FontFamily="Consolas" FontSize="11"/>
    </Grid>
    <StackPanel Grid.Row="1" Grid.ColumnSpan="2" Orientation="Horizontal" HorizontalAlignment="Right" Margin="0,8,0,0">
      <Button x:Name="btn_preview" Content="Update preview" Padding="14,5" Margin="0,0,8,0"/>
      <Button x:Name="btn_generate" Content="Generate + flex test (.rfa)" Padding="14,5" Margin="0,0,8,0" FontWeight="Bold"/>
      <Button x:Name="btn_close" Content="Close" Padding="14,5"/>
    </StackPanel>
  </Grid>
</Window>
"""


class FamilyWindow(object):
    def __init__(self, state, spec_mod, cad_reader):
        """state: dict kept between openings; cad_reader(path) -> (segments, mm per unit, curves skipped)"""
        self.S, self.mod, self.cad_reader = state, spec_mod, cad_reader
        self.action = None
        self.ready = False
        self.w = XamlReader.Parse(XAML)
        c = self.c
        for code, label in spec_mod.CATEGORIES:
            c('cb_category').Items.Add(label)
        for label, _v in UNITS:
            c('cb_units').Items.Add(label)
        for v in spec_mod.INFILLS:
            c('cb_infill').Items.Add(v)
        for k in ('mat_frame', 'mat_mullion', 'mat_infill'):
            for m in spec_mod.MATERIALS:
                c('cb_' + k).Items.Add(m[0])
        c('cb_units').SelectedIndex = state.get('units', 0)
        c('tb_layer').Text = state.get('layer', '')
        c('tb_folder').Text = state['folder']
        c('chk_load').IsChecked = state.get('load', False)
        codes = [x[0] for x in spec_mod.CATEGORIES]
        c('cb_category').SelectedIndex = codes.index(state['settings']['category'])
        self.show_settings(state['settings'])
        self.show_objects()
        if state.get('cad'):
            c('tb_file').Text = state['cad']
        c('cb_category').SelectionChanged += self.on_category
        c('cb_object').SelectionChanged += self.on_object
        c('btn_file').Click += self.on_file
        c('btn_view').Click += self.on_view
        c('btn_reread').Click += self.on_reread
        c('btn_preview').Click += self.on_preview
        c('btn_generate').Click += self.on_generate
        c('btn_close').Click += self.on_close
        c('rb_front').Checked += self.on_preview
        c('rb_3d').Checked += self.on_preview
        c('canvas').SizeChanged += self.on_preview
        for k in NUMBERS + ['bays_x', 'bays_y']:
            c('tb_' + k).LostFocus += self.on_preview
        for k in ('cb_infill', 'cb_mat_frame', 'cb_mat_mullion', 'cb_mat_infill'):
            c(k).SelectionChanged += self.on_preview
        self.ready = True
        self.refresh()

    def c(self, name):
        return self.w.FindName(name)

    # ---------------- settings <-> controls
    def show_settings(self, s):
        for k in NUMBERS:
            self.c('tb_' + k).Text = '%g' % float(s[k]) if _is_number(s[k]) else str(s[k])
        for k in ('bays_x', 'bays_y', 'name'):
            self.c('tb_' + k).Text = s.get(k, '')
        for k in ('infill', 'mat_frame', 'mat_mullion', 'mat_infill'):
            self.c('cb_' + k).SelectedItem = s[k]
        win = s['category'] == 'WINDOW'
        ceil = s['category'] == 'CEILING'
        self.c('tb_setback').IsEnabled = win or ceil
        self.c('tb_sill').IsEnabled = win or ceil
        self.c('tb_bays_y').IsEnabled = not ceil
        self.c('cb_infill').IsEnabled = not ceil
        self.c('grp_cad').IsEnabled = not ceil
        for key, texts in LABELS.items():
            self.c('lb_' + key).Text = texts[1 if ceil else 0]
        self.c('tb_hint').Text = HINT_CEILING if ceil else HINT
        self.c('rb_front').Content = 'Looking up (plan)' if ceil else 'Front elevation'

    def collect(self):
        s = dict(self.S['settings'])
        s['category'] = self.mod.CATEGORIES[self.c('cb_category').SelectedIndex][0]
        for k in NUMBERS + ['bays_x', 'bays_y', 'name']:
            s[k] = self.c('tb_' + k).Text.strip()
        for k in ('infill', 'mat_frame', 'mat_mullion', 'mat_infill'):
            s[k] = str(self.c('cb_' + k).SelectedItem)
        self.S['settings'] = s
        self.S['units'] = self.c('cb_units').SelectedIndex
        self.S['layer'] = self.c('tb_layer').Text.strip()
        self.S['folder'] = self.c('tb_folder').Text.strip()
        self.S['load'] = bool(self.c('chk_load').IsChecked)
        return s

    # ---------------- preview + checks
    def refresh(self, extra=''):
        if not self.ready:
            return None
        canvas = self.c('canvas')
        canvas.Children.Clear()
        lines = [extra] if extra else []
        if self.S.get('read_notes') and self.c('grp_cad').IsEnabled:
            lines.append('READ FROM CAD - please check:')
            lines += ['  - ' + n for n in self.S['read_notes']]
        try:
            spec = self.mod.build_spec(self.collect())
        except ValueError as ex:
            lines.insert(0, 'FIX THIS: %s' % ex)
            self.c('tb_report').Text = '\r\n'.join(lines)
            return None
        self.draw(spec, '3d' if self.c('rb_3d').IsChecked else 'front')
        v = spec['values']
        lines.append('%d pieces. Parameters in the family:' % len(spec['solids']))
        lines.append('  ' + ', '.join(p['name'] for p in spec['params'] if p['kind'] != 'material' and not p['formula']))
        lines.append('  ' + ', '.join(p['name'] for p in spec['params'] if p['kind'] == 'material'))
        if 'Clear Width' in v:
            lines.append('  clear opening %.0f x %.0f mm' % (v['Clear Width'], v['Clear Height']))
        else:
            lines.append('  %.0f x %.0f mm plan, %.0f mm below the ceiling. Plan layout is FIXED in the family; sizes are '
                         'assumed until you type yours.' % (spec['plan'][0], spec['plan'][1], v['Tray Drop']))
        ideas = self.mod.suggest(spec)
        if ideas:
            lines.append('Design checks and ideas (built-in rules, nothing is sent out):')
            lines += ['  - ' + n for n in ideas]
        self.c('tb_report').Text = '\r\n'.join(lines)
        return spec

    def draw(self, spec, mode):
        canvas = self.c('canvas')
        cw, ch = canvas.ActualWidth, canvas.ActualHeight
        if cw < 20 or ch < 20:
            cw, ch = 480.0, 440.0
        polys = self.mod.preview(spec, mode)
        xs = [p[0] for poly, _c in polys for p in poly]
        ys = [p[1] for poly, _c in polys for p in poly]
        k = min((cw - 30) / (max(xs) - min(xs)), (ch - 30) / (max(ys) - min(ys)))
        ox = (cw - (max(xs) - min(xs)) * k) / 2.0
        oy = (ch - (max(ys) - min(ys)) * k) / 2.0
        line = SolidColorBrush(Color.FromArgb(200, 50, 50, 50))
        for poly, rgba in polys:
            shape = Polygon()
            pts = PointCollection()
            for x, y in poly:
                pts.Add(Point(ox + (x - min(xs)) * k, ch - oy - (y - min(ys)) * k))
            shape.Points = pts
            r, g, b, a = rgba
            shape.Fill = SolidColorBrush(Color.FromArgb(a, r, g, b))
            shape.Stroke = line
            shape.StrokeThickness = 0.7
            canvas.Children.Add(shape)

    # ---------------- CAD
    def show_objects(self):
        box = self.c('cb_object')
        box.Items.Clear()
        for o in self.S.get('objects', []):
            box.Items.Add(o)
        if box.Items.Count:
            box.SelectedIndex = min(self.S.get('pick', 0), box.Items.Count - 1)

    def read_cad(self, pick=0):
        """read self.S['cad'] (file) or self.S['view_segs'] and fill the boxes"""
        self.collect()
        try:
            if self.S.get('view_segs') is not None:
                segs, unit, curves = self.S['view_segs'], 1.0, 0
            else:
                segs, unit, curves = self.cad_reader(self.S['cad'])
            chosen = UNITS[self.S['units']][1]
            if chosen is not None:
                unit = chosen
            r = self.mod.analyse_elevation(segs, unit, self.S['layer'] or 'AUTO', pick)
        except Exception as ex:
            self.S['read_notes'] = []
            self.refresh('CAD NOT READ: %s' % ex)
            return False
        notes = list(r['notes'])
        if curves:
            notes.append('%d arcs / curves / circles in the file are not read (straight frames only in this stage).'
                         % curves)
        notes.append('Depths and materials are never read from a flat elevation: type them.')
        self.S['read_notes'] = notes
        self.S['objects'] = r['objects']
        self.S['pick'] = pick
        self.ready = False
        s = self.S['settings']
        for k in ('width', 'height', 'frame_w', 'mullion_w', 'bays_x', 'bays_y'):
            s[k] = r[k]
        s['frame_d'] = s.get('frame_d') or 100
        self.show_settings(s)
        self.show_objects()
        self.ready = True
        self.refresh()
        return True

    # ---------------- events
    def on_category(self, sender, args):
        if not self.ready:
            return
        code = self.mod.CATEGORIES[self.c('cb_category').SelectedIndex][0]
        old = self.collect()
        new = self.mod.default_settings(code)
        if code != 'CEILING' and old['category'] != 'CEILING' and self.S.get('read_notes') is not None and (self.S.get('cad') or self.S.get('view_segs') is not None):
            for k in ('width', 'height', 'frame_w', 'mullion_w', 'bays_x', 'bays_y'):
                new[k] = old[k]
        new['name'] = old['name']
        self.S['settings'] = new
        self.ready = False
        self.show_settings(new)
        self.ready = True
        self.refresh()

    def on_file(self, sender, args):
        dlg = OpenFileDialog()
        dlg.Title = TITLE + ' - CAD elevation'
        dlg.Filter = 'CAD files (*.dwg;*.dxf)|*.dwg;*.dxf'
        if dlg.ShowDialog():
            self.S['cad'] = dlg.FileName
            self.S['view_segs'] = None
            self.c('tb_file').Text = dlg.FileName
            self.read_cad(0)

    def on_view(self, sender, args):
        self.collect()
        self.action = 'view_cad'
        self.w.Close()

    def on_reread(self, sender, args):
        if self.S.get('cad') or self.S.get('view_segs') is not None:
            self.read_cad(max(0, self.c('cb_object').SelectedIndex))
        else:
            self.refresh('Open a CAD file first.')

    def on_object(self, sender, args):
        i = self.c('cb_object').SelectedIndex
        if self.ready and i >= 0 and i != self.S.get('pick', 0):
            self.read_cad(i)

    def on_preview(self, sender, args):
        self.refresh()

    def on_generate(self, sender, args):
        if self.refresh() is None:
            return
        if not self.S['folder']:
            self.refresh('Give a folder to save to.')
            return
        self.action = 'generate'
        self.w.Close()

    def on_close(self, sender, args):
        self.collect()
        self.action = None
        self.w.Close()

    def show(self):
        self.w.ShowDialog()
        return self.action


def _is_number(v):
    try:
        float(v)
        return True
    except (ValueError, TypeError):
        return False
