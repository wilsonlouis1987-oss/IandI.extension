# -*- coding: utf-8 -*-
"""I&I BIM Tools - the faint I&I watermark behind the Annotate group of the ribbon.

startup.py calls start(): a WPF timer waits until pyRevit has built the I&I BIM Tools tab, then sets the Annotate
panel's AdWindows CustomPanelBackground to the watermark picture, once.  Every failure ends the attempt quietly;
the ribbon is never touched in any other way.

Works in pyRevit IronPython 2.7; imports under CPython 3 too (WPF and AdWindows are imported inside the functions).
"""
import os

TAB_TITLE = u'I&I BIM Tools'
PANEL_TITLE = u'Annotate'
WATERMARK = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'iilic_watermark.png')

_timer = None  # keeps the running timer alive


def find_panel(ribbon, tab_title=TAB_TITLE, panel_title=PANEL_TITLE):
    """The AdWindows panel titled panel_title in the tab titled tab_title, else None."""
    if ribbon is None:
        return None
    for tab in ribbon.Tabs:
        if (tab.Title or u'').replace('&&', '&') == tab_title:
            for panel in tab.Panels:
                if panel.Source.Title == panel_title:
                    return panel
    return None


def step(ribbon, make_brush):
    """One attempt: 'painted', 'waiting' (panel not built yet) or 'failed' (anything raised)."""
    try:
        panel = find_panel(ribbon)
        if panel is None:
            return 'waiting'
        panel.CustomPanelBackground = make_brush()
        return 'painted'
    except Exception:
        return 'failed'


def watermark_brush(path=WATERMARK):
    """The watermark as a frozen WPF ImageBrush, kept to the right of the panel, centred vertically."""
    import clr
    clr.AddReference('PresentationCore')
    clr.AddReference('WindowsBase')
    from System import Uri
    from System.Windows.Media import ImageBrush, Stretch, AlignmentX, AlignmentY
    from System.Windows.Media.Imaging import BitmapImage, BitmapCacheOption
    bmp = BitmapImage()
    bmp.BeginInit()
    bmp.UriSource = Uri(path)
    bmp.CacheOption = BitmapCacheOption.OnLoad
    bmp.EndInit()
    bmp.Freeze()
    brush = ImageBrush(bmp)
    brush.Stretch = Stretch.Uniform
    brush.AlignmentX = AlignmentX.Right
    brush.AlignmentY = AlignmentY.Center
    brush.Freeze()
    return brush


def start(interval_ms=500, max_ticks=120):
    """Try every interval_ms until the panel is painted, an attempt fails, or max_ticks pass (1 minute)."""
    global _timer
    import clr
    clr.AddReference('PresentationCore')
    clr.AddReference('WindowsBase')
    clr.AddReference('AdWindows')
    from System import TimeSpan
    from System.Windows.Threading import DispatcherTimer
    from Autodesk.Windows import ComponentManager

    timer = DispatcherTimer()
    timer.Interval = TimeSpan.FromMilliseconds(interval_ms)
    state = {'ticks': 0}

    def tick(sender, args):
        state['ticks'] += 1
        try:
            result = step(ComponentManager.Ribbon, watermark_brush)
        except Exception:
            result = 'failed'
        if result != 'waiting' or state['ticks'] >= max_ticks:
            timer.Stop()

    timer.Tick += tick
    _timer = timer
    timer.Start()
