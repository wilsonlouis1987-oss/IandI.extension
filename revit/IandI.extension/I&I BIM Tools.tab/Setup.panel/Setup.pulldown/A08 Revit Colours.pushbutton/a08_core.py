# -*- coding: utf-8 -*-
# =====================================================================
#  A08 COLOURS - four Revit colours in one click   (Revit 2026)   v2
#    Ribbon            every ribbon panel (all tabs)
#    Properties        the Properties palette
#    Project Browser   the Project Browser
#    Background        the drawing area
#  Any colour: a name (NAVY, DARKGREY ...), R,G,B or #RRGGBB.  RESET = Revit's normal colour.  Blank = keep.
#  Properties + Project Browser: only their title bar + frame are WPF; the list inside is native MFC (theme colour only).
#  Ribbon / Properties / Project Browser have no Revit setting: they are painted through their WPF controls and
#  re-applied at every Revit start (SD_Tools.extension\startup.py).  The text keeps the theme colour.
#  Runs in pyRevit (IronPython 2.7) and Dynamo CPython3.
# =====================================================================
import os

import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import Color, ColorOptions          # noqa

APPDIR = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit')
LOG = os.path.join(APPDIR, 'A08_theme_log.txt')
FILES = {'ribbon': os.path.join(APPDIR, 'A08_ribbon_colour.txt'),
         'properties': os.path.join(APPDIR, 'A08_properties_colour.txt'),
         'browser': os.path.join(APPDIR, 'A08_browser_colour.txt')}
RESET_WORDS = ('RESET', 'DEFAULT', 'NORMAL', 'THEME', 'OFF')

COLOURS = {
    'WHITE': (255, 255, 255), 'BLACK': (0, 0, 0), 'GREY': (128, 128, 128), 'LIGHTGREY': (210, 210, 210),
    'DARKGREY': (60, 60, 60), 'CREAM': (255, 250, 235), 'NAVY': (33, 40, 60), 'BLUEPRINT': (20, 45, 95),
    'BLUE': (0, 59, 189), 'GREEN': (0, 120, 60), 'ORANGE': (255, 128, 0), 'RED': (160, 30, 30),
    'MAGENTA': (200, 0, 200), 'CYAN': (0, 190, 220), 'YELLOW': (240, 200, 0), 'PURPLE': (90, 50, 140),
    'MAROON': (128, 64, 64), 'TEAL': (0, 90, 100), 'OLIVE': (80, 90, 40),
}


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(str(msg) + '\n')
    except Exception:
        pass


def is_reset(v):
    return str(v or '').strip().upper() in RESET_WORDS


def colour_of(v):
    """name / 'R,G,B' / '#RRGGBB' -> (r, g, b); None = keep (blank)"""
    t = str(v or '').strip().upper().replace(' ', '').replace('GRAY', 'GREY')
    if not t or t in ('KEEP', '-', 'NONE'):
        return None
    if t in COLOURS:
        return COLOURS[t]
    if t.startswith('#') and len(t) == 7:
        return tuple(int(t[i:i + 2], 16) for i in (1, 3, 5))
    parts = [p for p in t.replace(';', ',').split(',') if p]
    if len(parts) == 3:
        return tuple(max(0, min(255, int(float(p)))) for p in parts)
    raise Exception('Colour "{0}" - use a name ({1}), R,G,B or #RRGGBB'.format(v, ', '.join(sorted(COLOURS))))


def saved(key):
    try:
        with open(FILES[key]) as f:
            t = f.read().strip()
        return colour_of(t) if t else None
    except Exception:
        return None


def save(key, rgb):
    try:
        if rgb is None:
            if os.path.exists(FILES[key]):
                os.remove(FILES[key])
        else:
            with open(FILES[key], 'w') as f:
                f.write('{0},{1},{2}'.format(*rgb))
    except Exception as ex:
        log('save {0}: {1}'.format(key, ex))


def _wpf():
    for a in ('PresentationFramework', 'PresentationCore', 'WindowsBase'):
        clr.AddReference(a)


def _brush(rgb, k=1.0):
    from System.Windows.Media import SolidColorBrush
    from System.Windows.Media import Color as WColor
    return SolidColorBrush(WColor.FromRgb(int(rgb[0] * k), int(rgb[1] * k), int(rgb[2] * k)))


# ------------------------------------------------------------------ ribbon (AdWindows panels)
def apply_ribbon(rgb):
    """rgb = (r, g, b) or None = back to normal.  Returns painted panel count."""
    clr.AddReference('AdWindows')
    _wpf()
    from Autodesk.Windows import ComponentManager
    body = _brush(rgb) if rgb is not None else None
    title = _brush(rgb, 0.8) if rgb is not None else None
    n = 0
    for tab in ComponentManager.Ribbon.Tabs:
        for panel in tab.Panels:
            try:
                panel.CustomPanelBackground = body
                panel.CustomPanelTitleBarBackground = title
                panel.CustomSlideOutPanelBackground = body
                n += 1
            except Exception:
                pass
    return n


# ------------------------------------------------------------------ Properties / Project Browser (WPF inside Revit)
PANE_KEYS = {'properties': ('PROPERTIESPALETTE', 'PROPERTYPALETTE', 'PROPERTYGRID', 'ELEMENTPROPERTIES', 'PROPERTIESPANE',
                            'PROPERTIESCONTROL', 'PROPERTIESVIEW'),
             'browser': ('PROJECTBROWSER',)}            # (not 'BROWSER': Revit's web views are WebBrowserControl)
PANE_TITLES = {'properties': ('PROPERTIES',), 'browser': ('PROJECT BROWSER',)}
PAINT_TYPES = ('Border', 'Grid', 'DockPanel', 'StackPanel', 'TreeView', 'ListBox', 'ListView', 'DataGrid',
               'ScrollViewer', 'UserControl', 'ContentPresenter', 'Panel', 'ItemsPresenter', 'VirtualizingStackPanel')


def _roots():
    """every WPF visual root in Revit: normal windows AND WPF content hosted inside Revit's own (native) frame"""
    _wpf()
    from System.Windows import Application, PresentationSource
    out = []
    try:
        for src in PresentationSource.CurrentSources:
            try:
                if src.RootVisual is not None:
                    out.append(src.RootVisual)
            except Exception:
                pass
    except Exception as ex:
        log('sources: ' + str(ex))
    try:
        for w in Application.Current.Windows:
            if w not in out:
                out.append(w)
    except Exception:
        pass
    return out


def apply_pane(key, rgb):
    """paint the Properties palette ('properties') or Project Browser ('browser'); rgb None = normal.
    Returns (painted count, roots found)."""
    _wpf()
    from System.Windows.Controls import Control, Panel, Border
    from System.Windows.Media import VisualTreeHelper
    brush = _brush(rgb) if rgb is not None else None
    keys = PANE_KEYS[key]
    painted, roots, names, inner = 0, [], set(), set()
    stack = [(r, False) for r in _roots()]
    guard = 0
    while stack and guard < 400000:
        guard += 1
        v, inside = stack.pop()
        try:
            t = v.GetType()
            tn, short = (t.FullName or ''), t.Name
        except Exception:
            continue
        up = tn.upper()
        try:
            nm = (v.Name or '').upper()
        except Exception:
            nm = ''
        hit = inside or (any(k in up for k in keys) and 'WEBBROWSER' not in up)
        if not hit and short == 'LayoutAnchorableControl':    # a dock panel: find it by its title
            try:
                title = str(v.Model.Title or '').upper()
            except Exception:
                title = ''
            if any(tt in title for tt in PANE_TITLES[key]):
                hit, nm = True, title
        if hit and not inside:
            roots.append(tn + ('#' + nm if nm else ''))
        if hit and len(inner) < 70:
            inner.add(short)
        if any(w in up for w in ('BROWSER', 'PROPERT', 'PALETTE', 'DOCK')) and len(names) < 80:
            names.add(tn)
        if hit and (not inside or short in PAINT_TYPES):
            try:
                prop = Control.BackgroundProperty if isinstance(v, Control) else (
                    Panel.BackgroundProperty if isinstance(v, Panel) else (
                        Border.BackgroundProperty if isinstance(v, Border) else None))
                if prop is not None:
                    if brush is None:
                        v.ClearValue(prop)
                    else:
                        v.SetValue(prop, brush)
                    painted += 1
            except Exception:
                pass
        try:
            n = VisualTreeHelper.GetChildrenCount(v)
        except Exception:
            n = 0
        for i in range(n):
            try:
                stack.append((VisualTreeHelper.GetChild(v, i), hit))
            except Exception:
                pass
    log('{0}: painted {1}; roots {2}; inside {3}'.format(key, painted, roots[:6], sorted(inner)))
    return painted, roots


# ------------------------------------------------------------------ drawing area background
def current_background(uiapp=None):
    try:
        c = uiapp.Application.BackgroundColor if uiapp is not None else ColorOptions.GetColorOptions().BackgroundColor
        return '{0},{1},{2}'.format(c.Red, c.Green, c.Blue)
    except Exception:
        return '?'


def apply_background(rgb, uiapp=None):
    """rgb None = WHITE (Revit normal)"""
    rgb = rgb if rgb is not None else (255, 255, 255)
    col = Color(rgb[0], rgb[1], rgb[2])
    ColorOptions.GetColorOptions().BackgroundColor = col
    if uiapp is not None:
        try:
            uiapp.Application.BackgroundColor = col           # the colour the views really draw with
            uiapp.ActiveUIDocument.RefreshActiveView()
        except Exception as ex:
            log('background: ' + str(ex))


def text_fit(rgb):
    """readable text: a dark colour needs Revit's DARK theme (white text), a light colour the LIGHT theme (dark text).
    Returns 'DARK' / 'LIGHT' / None (theme already right)."""
    clr.AddReference('RevitAPIUI')
    from Autodesk.Revit.UI import UIThemeManager, UITheme
    want = UITheme.Dark if (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) < 140 else UITheme.Light
    if UIThemeManager.CurrentTheme == want:
        return None
    try:
        UIThemeManager.FollowSystemColorTheme = False
    except Exception:
        pass
    UIThemeManager.CurrentTheme = want
    return 'DARK' if want == UITheme.Dark else 'LIGHT'


def current(uiapp=None):
    def txt(key):
        r = saved(key)
        return '{0},{1},{2}'.format(*r) if r else 'normal'
    return {'ribbon': txt('ribbon'), 'properties': txt('properties'), 'browser': txt('browser'),
            'background': current_background(uiapp)}


def reapply_saved():
    """startup: put the saved ribbon / Properties / Project Browser colours back"""
    for key in ('ribbon', 'properties', 'browser'):
        rgb = saved(key)
        if rgb is not None:
            try:
                apply_ribbon(rgb) if key == 'ribbon' else apply_pane(key, rgb)
            except Exception as ex:
                log('startup {0}: {1}'.format(key, ex))


def run(ribbon='', properties='', browser='', background='', uiapp=None):
    """each: colour (name / R,G,B / #RRGGBB), RESET = Revit normal, blank = keep"""
    before = current(uiapp)
    out = []
    panel_cols = [colour_of(v) for v in (ribbon, properties, browser) if str(v or '').strip() and not is_reset(v)]
    if panel_cols:                                         # theme first (it redraws the panels), then the colours
        th = text_fit(panel_cols[0])
        if th:
            out.append('  Theme set to {0} so the text stays readable on this colour'.format(th))
            for key in ('ribbon', 'properties', 'browser'):   # colours kept from before, re-applied after the redraw
                val = {'ribbon': ribbon, 'properties': properties, 'browser': browser}[key]
                if not str(val or '').strip() and saved(key) is not None:
                    try:
                        apply_ribbon(saved(key)) if key == 'ribbon' else apply_pane(key, saved(key))
                    except Exception:
                        pass
    for key, val, label in (('ribbon', ribbon, 'Ribbon'), ('properties', properties, 'Properties'),
                            ('browser', browser, 'Project Browser')):
        if not str(val or '').strip():
            continue
        rgb = None if is_reset(val) else colour_of(val)
        if key == 'ribbon':
            n = apply_ribbon(rgb)
            ok = n > 0
            what = '{0} panels'.format(n)
        else:
            n, roots = apply_pane(key, rgb)
            ok = bool(roots)
            what = '{0} parts'.format(n)
        if ok:
            save(key, rgb)
            out.append('  {0}: {1} -> {2}  ({3}, kept after a Revit restart){4}'.format(
                label, before[key], 'normal' if rgb is None else '{0},{1},{2}'.format(*rgb), what,
                '' if key == 'ribbon' else ' - title bar + frame only: the list inside is drawn by Revit itself (MFC) and keeps the theme colour'))
        else:
            out.append('  {0}: NOT CHANGED - Revit draws this panel itself, no script can reach its colour'.format(label))
    if str(background or '').strip():
        rgb = None if is_reset(background) else colour_of(background)
        apply_background(rgb, uiapp)
        out.append('  Background: {0} -> {1}'.format(before['background'], current_background(uiapp)))
    out.insert(0, 'Colours changed' if out else 'Nothing asked - colours unchanged')
    out.append('Dark colours get white text, light colours dark text.  RESET puts a part back to normal.')
    log('\n'.join(out))
    return out
