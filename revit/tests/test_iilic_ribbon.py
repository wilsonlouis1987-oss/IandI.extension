# -*- coding: utf-8 -*-
"""Offline checks for lib/iilic_ribbon.py (fake ribbon objects) and the watermark PNG.  Run: python -I revit/tests/test_iilic_ribbon.py"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, '..', 'IandI.extension', 'lib')
sys.path.insert(0, LIB)
import iilic_ribbon as r


class Src(object):
    def __init__(self, Title):
        self.Title = Title


class Panel(object):
    def __init__(self, title):
        self.Source = Src(title)
        self.CustomPanelBackground = None


class Tab(object):
    def __init__(self, Title, Panels):
        self.Title = Title
        self.Panels = Panels


class Ribbon(object):
    def __init__(self, tabs):
        self.Tabs = tabs


class Frozen(object):  # refuses the property, like an AdWindows without it
    __slots__ = ('Source',)

    def __init__(self, title):
        self.Source = Src(title)


mine = Panel('Annotate')
other = Panel('Annotate')
assert r.find_panel(Ribbon([Tab('Other', [other]), Tab(r.TAB_TITLE, [Panel('Model'), mine])])) is mine
assert r.find_panel(Ribbon([Tab('Other', [other])])) is None
assert r.find_panel(Ribbon([Tab(r.TAB_TITLE, [Panel('Model')])])) is None
assert r.find_panel(None) is None
assert r.find_panel(Ribbon([Tab('I&&I BIM Tools', [mine])])) is mine  # a menu-escaped title still matches

brush = object()
assert r.step(Ribbon([Tab(r.TAB_TITLE, [mine])]), lambda: brush) == 'painted'
assert mine.CustomPanelBackground is brush

# pyRevit Reload: tab missing, then rebuilt
tabs = []
rb = Ribbon(tabs)
fresh = Panel('Annotate')
assert r.step(rb, lambda: brush) == 'waiting'
tabs.append(Tab(r.TAB_TITLE, [fresh]))
assert r.step(rb, lambda: brush) == 'painted' and fresh.CustomPanelBackground is brush


def boom():
    raise RuntimeError('no brush')


assert r.step(Ribbon([Tab(r.TAB_TITLE, [Panel('Annotate')])]), boom) == 'failed'
assert r.step(Ribbon([Tab(r.TAB_TITLE, [Frozen('Annotate')])]), lambda: brush) == 'failed'

png = os.path.join(LIB, 'iilic_watermark.png')
assert os.path.isfile(png), 'iilic_watermark.png missing'
with open(png, 'rb') as f:
    d = f.read(33)
assert d[:8] == b'\x89PNG\r\n\x1a\n' and d[12:16] == b'IHDR'
w, h, depth, ctype = struct.unpack('>IIBB', d[16:26])
assert ctype == 6, 'watermark needs an alpha channel'
assert 1.6 <= w / float(h) <= 2.4, 'watermark should be about 2:1'

print('iilic_ribbon: all checks passed')
